# The guest half of the job of the observed run of the filing kit's partner form (ecosystem#224), in the guest of the
# clean-room clone and nowhere else. The clean-room runner copies this folder flat into the guest, writes run.cmd and
# job.log beside it and starts job.cmd elevated. Two jobs share these files; expected.json names the one job.cmd starts:
#   -Job install     steps FK-2.2, FK-2.3 and FK-2.4 (the starter job.cmd); step FK-2.8 is not in this job.
#   -Job slow-start  step FK-2.8, the forced slow start (the starter slow-start.cmd, copied as job.cmd).
# job.cmd starts this script with -File, so the guest's execution policy decides whether it runs (the job bypasses no
# policy). This script starts no program but the kit, ends no process, changes no policy and writes only guest-record.json
# beside itself. The slow-start job changes one file, the LabVIEW CLI's LabVIEWCLI.ini: it keeps the file's bytes and
# writes them back whatever happens. The record holds no path, no user name, no program list and no command output: exit
# codes, counts, hashes and states only. Windows PowerShell 5.1 and nothing newer.
param([ValidateSet('install', 'slow-start')][string]$Job = 'install')
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
. (Join-Path $here 'cli-ini.ps1')
$recordPath = Join-Path $here 'guest-record.json'
$kit = Join-Path $here 'ecosystem-filing-setup.exe'
$sums = Join-Path $here 'SHA256SUMS'
$data = Join-Path $env:ProgramData 'VITechnologies\ecosystem'
$files = @('sbom\inventory.cdx.json', 'filing.json', 'receipts\detection.json')
$steps = [ordered]@{}
$environment = [ordered]@{}
$covered = @(if ($Job -eq 'slow-start') { 'FK-2.8' } else { 'FK-2.2', 'FK-2.3', 'FK-2.4', 'FK-2.8' })

function Check($name, $expected, $actual, $matches) {
    return [ordered]@{ check = $name; expected = [string]$expected; actual = [string]$actual; matches = [bool]$matches }
}
function NotRun($id, $reason) { $steps[$id] = [ordered]@{ executed = $false; reason = $reason } }
function NotRunAll($reason) { foreach ($id in $covered) { NotRun $id $reason } }
function Executed($id, $seen, $watch, $blocked) {
    $steps[$id] = [ordered]@{ executed = $true; seen = @($seen); blocked = [bool]$blocked; elapsedMs = [int]$watch.ElapsedMilliseconds }
}
function State($value) { if ($null -eq $value) { return 'nothing' } return [string]$value }
function Hash($path) { return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower() }
function ReadJson($path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
    try { return Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $null }
}
function InData($relative) { return Join-Path $data $relative }
function FileHashOr($relative) {
    $path = InData $relative
    if (Test-Path -LiteralPath $path -PathType Leaf) { return Hash $path }
    return 'no file'
}
function Run-Kit {
    # The kit with the silent switch of its own installer (/S): the same work, no window to close by hand. Its exit code, or
    # 'not run' when the kit did not start or did not end (the error's text is not copied: it could hold a path).
    try { return (Start-Process -FilePath $kit -ArgumentList '/S' -PassThru -Wait).ExitCode } catch { return 'not run' }
}
function Write-Record {
    $record = [ordered]@{
        schema = 'ecosystem/partner-observed-guest@1'
        sourceCommit = [string]$exp.sourceCommit
        procedureSha256 = [string]$exp.procedureSha256
        kitSha256 = [string]$exp.kitSha256
        environment = $environment
        steps = $steps
    }
    [IO.File]::WriteAllText($recordPath, ($record | ConvertTo-Json -Depth 8), (New-Object Text.UTF8Encoding $false))
}
function Count($items, $subject) {
    return @($items | Where-Object { @($_.properties | Where-Object { $_.name -eq 'ecosystem:subject' -and $_.value -eq $subject }).Count -gt 0 }).Count
}

try {
    $exp = ReadJson (Join-Path $here 'expected.json')
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $environment['elevated-powershell'] = [bool]([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    $maker = [string](Get-CimInstance -ClassName Win32_ComputerSystem).Manufacturer
    $environment['vmware-vm'] = ($maker -match 'VMware')
    $environment['windows-vm'] = $environment['vmware-vm']

    # The kit in the guest must be the one the host job built and verified; nothing runs when it is not.
    $line = ''
    if (Test-Path -LiteralPath $sums -PathType Leaf) { $line = (Get-Content -LiteralPath $sums -Raw).Trim() }
    $hash = if (Test-Path -LiteralPath $kit -PathType Leaf) { Hash $kit } else { 'no kit file' }
    $expected = if ($exp) { [string]$exp.kitSha256 } else { 'no expected.json' }
    $lineHash = if ($line -match '^([0-9a-f]{64})\s') { $Matches[1] } else { 'no SHA-256 line' }
    $theKit = ($hash -eq $expected) -and ($lineHash -eq $expected)
    # The job the folder was built for: a folder of the other job started under this starter would run the wrong steps.
    $named = 'install'
    if ($exp -and (@($exp.PSObject.Properties.Name) -contains 'job')) { $named = [string]$exp.job }
    # A kit, LabVIEW or VIPM that is already running: a second installer would collide with it, and the job ends no process.
    $running = @(Get-Process -Name 'LabVIEW', 'vipm', 'ecosystem-filing-setup' -ErrorAction SilentlyContinue)
    if ($named -ne $Job) {
        NotRunAll ('the folder was built for the ' + $named + ' job but this starter runs the ' + $Job + ' job; nothing ran')
    } elseif (-not $theKit) {
        NotRunAll 'the kit in the guest is not the one the host job built (its file, its SHA256SUMS line or expected.json differs); nothing ran'
    } elseif ($running.Count -gt 0) {
        NotRunAll 'the kit, LabVIEW or VIPM is already running in the guest: the job ends no process and waits for no one; nothing ran'
    } elseif ($Job -eq 'slow-start') {
        # FK-2.8: the forced slow start of the LabVIEW CLI. With no LabVIEW running, the job sets the CLI's launch wait to 2
        # seconds in LabVIEWCLI.ini, runs the kit once (the probe must retry, then pass, and close the LabVIEW it started),
        # writes the kept bytes back and checks that the file is as it was; then one more run of the kit must need no retry.
        # The kit was checked above (its file, its SHA-256 and its SHA256SUMS line): only here is a file of the guest changed.
        $cli = Find-Cli
        $ini = if ($cli) { Join-Path (Split-Path -Parent $cli) 'LabVIEWCLI.ini' } else { $null }
        if (-not $ini -or -not (Test-Path -LiteralPath $ini -PathType Leaf)) {
            NotRun 'FK-2.8' 'the LabVIEW CLI the kit uses, or the LabVIEWCLI.ini beside it, was not found in the guest; nothing ran'
        } else {
            $original = [IO.File]::ReadAllBytes($ini)
            $kept = HashBytes $original
            $patch = Set-CliWait $original '2'
            if (-not $patch) {
                NotRun 'FK-2.8' 'LabVIEWCLI.ini has no [LabVIEWCLI] section the job could read; nothing ran'
            } else {
                $seen = @()
                $blocked = $false
                $receipt = $null
                $logs = $null
                $forced = $null
                $watch = [Diagnostics.Stopwatch]::StartNew()
                $since = Get-Date
                try {
                    [IO.File]::WriteAllBytes($ini, $patch.Bytes)
                    $changed = (Hash $ini) -ne $kept
                    $seen += Check 'LabVIEWCLI.ini before the forced run (the job set the launch wait to 2 in every [LabVIEWCLI] section)' 'changed' $(if ($changed) { 'changed' } else { 'unchanged' }) $changed
                    $forced = Run-Kit
                    $until = Get-Date
                    $receipt = ReadJson (InData 'receipts\detection.json')
                    $logs = Count-CliErrors $since $until
                    $left = @(Get-Process -Name 'LabVIEW' -ErrorAction SilentlyContinue).Count
                    $errors = if (-not $logs) { 'not counted' } elseif ($logs.Found -eq 0) { 'no CLI log found' } else { [string]$logs.Errors }
                    $retry = State $receipt.labview.probe.retry
                    $state = State $receipt.labview.probe.state
                    $closed = State $receipt.labview.probe.labviewClose
                    $wasRunning = State $receipt.labview.probe.labviewWasRunning
                    $seen += @(
                        (Check 'the exit code of the kit in the forced run' '0' $forced ($forced -eq 0)),
                        (Check 'the LabVIEW CLI''s own logs of the forced run that show -350000 (its first call waits no longer than 2 seconds for LabVIEW)' '1' $errors ($errors -eq '1')),
                        (Check 'labview.probe.retry after the forced run' 'retried' $retry ($retry -eq 'retried')),
                        (Check 'labview.probe.state after the forced run' 'passed' $state ($state -eq 'passed')),
                        (Check 'labview.probe.labviewClose after the forced run' 'closed' $closed ($closed -eq 'closed')),
                        (Check 'labview.probe.labviewWasRunning after the forced run' 'False' $wasRunning ($wasRunning -eq 'False')),
                        (Check 'LabVIEW processes running after the forced run (none was running before)' '0' $left ($left -eq 0))
                    )
                    $blocked = ($forced -ne 0) -or (-not $receipt)
                } finally {
                    # The file goes back from the kept bytes whatever happened above.
                    [IO.File]::WriteAllBytes($ini, $original)
                }
                $back = (Hash $ini) -eq $kept
                $seen += Check 'LabVIEWCLI.ini after the forced run: back from the kept bytes (its SHA-256 is the one kept)' 'back' $(if ($back) { 'back' } else { 'differs' }) $back
                if ($back -and $receipt) {
                    # The control run: with the file as it was, the probe needs no retry.
                    $control = Run-Kit
                    $after = ReadJson (InData 'receipts\detection.json')
                    $retry = State $after.labview.probe.retry
                    $state = State $after.labview.probe.state
                    $keptStill = (Hash $ini) -eq $kept
                    $seen += @(
                        (Check 'the exit code of the kit in the control run (LabVIEWCLI.ini as it was)' '0' $control ($control -eq 0)),
                        (Check 'labview.probe.retry after the control run' 'not-needed' $retry ($retry -eq 'not-needed')),
                        (Check 'labview.probe.state after the control run' 'passed' $state ($state -eq 'passed')),
                        (Check 'LabVIEWCLI.ini after the control run: still the file it was (its SHA-256 is the one kept)' 'kept' $(if ($keptStill) { 'kept' } else { 'differs' }) $keptStill)
                    )
                    $blocked = $blocked -or ($control -ne 0) -or (-not $after)
                }
                Executed 'FK-2.8' $seen $watch $blocked
            }
        }
    } else {
        # FK-2.2: the cold run. No LabVIEW was running, so the kit's probe starts it and must close it again.
        # The kit runs with the silent switch of its own installer (/S): the same work, no window to close by hand.
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $first = Run-Kit
        $receipt = ReadJson (InData 'receipts\detection.json')
        $wasRunning = State $receipt.labview.probe.labviewWasRunning
        $seen = @(
            (Check 'the exit code of the first run of the kit (cold: no LabVIEW was running)' '0' $first ($first -eq 0)),
            (Check 'the kit wrote its receipt (receipts/detection.json)' 'yes' $(if ($receipt) { 'yes' } else { 'no' }) [bool]$receipt),
            (Check 'labview.probe.labviewWasRunning after the cold run' 'False' $wasRunning ($wasRunning -eq 'False'))
        )
        Executed 'FK-2.2' $seen $watch ($first -ne 0 -or -not $receipt)
        if ($receipt) {
            # FK-2.3: what the form asks to check after the cold run.
            $watch.Restart()
            $inventory = ReadJson (InData 'sbom\inventory.cdx.json')
            $components = if ($inventory) { @($inventory.components) } else { @() }
            $kitComponent = @($components | Where-Object { $_.'bom-ref' -eq 'filing-kit' })
            $kitHash = if ($kitComponent.Count -gt 0 -and $kitComponent[0].hashes) { [string]$kitComponent[0].hashes[0].content } else { 'no kit component' }
            $left = @(Get-Process -Name 'LabVIEW' -ErrorAction SilentlyContinue).Count
            $version = [string]$receipt.labview.version
            $environment['vipm-pro'] = ((State $receipt.vipm.state) -eq 'pro')
            $seen = @(
                (Check 'vipm.state' 'pro' (State $receipt.vipm.state) ((State $receipt.vipm.state) -eq 'pro')),
                (Check 'labview.present' 'True' (State $receipt.labview.present) ((State $receipt.labview.present) -eq 'True')),
                (Check 'labview.version starts with 26.3.' '26.3.' $version ($version -match '^26\.3\.')),
                (Check 'labview.probe.state' 'passed' (State $receipt.labview.probe.state) ((State $receipt.labview.probe.state) -eq 'passed')),
                (Check 'capabilities.prerequisitesMet' 'True' (State $receipt.capabilities.prerequisitesMet) ((State $receipt.capabilities.prerequisitesMet) -eq 'True')),
                (Check 'labview.probe.labviewWasRunning' 'False' $wasRunning ($wasRunning -eq 'False')),
                (Check 'labview.probe.labviewClose' 'closed' (State $receipt.labview.probe.labviewClose) ((State $receipt.labview.probe.labviewClose) -eq 'closed')),
                (Check 'LabVIEW processes running after the cold run (none was running before)' '0' $left ($left -eq 0)),
                (Check 'components of subject 2 (the two plugins copies) in the inventory' '2' (Count $components '2') ((Count $components '2') -eq 2)),
                (Check 'components of subject 3 (the installed programs) in the inventory' '1 or more' (Count $components '3') ((Count $components '3') -ge 1)),
                (Check 'components of subject 4 (the kit) in the inventory' '1' (Count $components '4') ((Count $components '4') -eq 1)),
                (Check "the kit component's hash in the inventory is the kit's SHA-256" $expected $kitHash ($kitHash -eq $expected))
            )
            Executed 'FK-2.3' $seen $watch $false

            # FK-2.4: the second run leaves the kit's three files as they were.
            $watch.Restart()
            $before = @{}
            foreach ($relative in $files) { $before[$relative] = FileHashOr $relative }
            $second = Run-Kit
            $seen = @(Check 'the exit code of the second run of the kit' '0' $second ($second -eq 0))
            foreach ($relative in $files) {
                $now = FileHashOr $relative
                $same = $now -eq $before[$relative]
                $seen += Check "the SHA-256 of $relative after the second run" 'same as before' $(if ($same) { 'same as before' } else { 'changed or missing' }) $same
            }
            Executed 'FK-2.4' $seen $watch ($second -ne 0)
        } else {
            NotRun 'FK-2.3' 'the cold run of FK-2.2 wrote no receipt, so there is nothing to check'
            NotRun 'FK-2.4' 'the cold run of FK-2.2 wrote no receipt, so a second run would show nothing'
        }
        NotRun 'FK-2.8' 'not in this job: the forced slow start of the LabVIEW CLI is the second guest job (slow-start), which changes LabVIEWCLI.ini and puts it back'
    }
    Write-Record
    exit 0
} catch {
    # The job ends before it wrote its record: each step it did not record is not observed, whatever ran before it ended
    # (the slow-start job has written the kept bytes back before it got here). The error's text is not copied: it could hold a path.
    $reason = 'the guest job ended before it wrote its record (an error whose text is not copied); the step is not observed'
    foreach ($id in $covered) { if (-not $steps.Contains($id)) { NotRun $id $reason } }
    try {
        Write-Record
        Write-Output 'the guest job ended before it finished: its record marks the steps it did not observe'
    } catch {
        Write-Output ('the guest job wrote no record: ' + $_.Exception.Message)
    }
    exit 2
}
