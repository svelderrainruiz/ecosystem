<#
Builds the installer test kit on this Windows PC (installer/BUILD-WINDOWS.md, #243). The VS Code task "Installer: build test kit" runs it.

It builds from this public repository's own tree, so a released copy builds for anyone (SYS-REQ-013, ecosystem#36). It uses a
separate clean clone, <Work>\src, made anonymously with Git's credential helpers disabled, so it needs no GitHub sign-in and edits
in the folder you have open in VS Code never block the build. It checks out -Ref (a branch, a tag such as v0.1.0, or a 40-digit
commit), writes the stand-in payload, then runs installer.build check, vmkit build and vmkit verify. If the kit for that commit
already exists and is not empty, it verifies that kit again instead of rebuilding it. It installs nothing and never starts
installer.exe. It lives outside installer/ because everything under installer/ is installer source (build file list, footprint scan).

It stops at the first failing step and exits with that step's exit code. A refusal of its own is one line and exit code 2.
#>
param(
    [Alias('Branch')]
    [string]$Ref = 'main',
    [string]$Work = '',
    [int]$Request = 0
)
# Exit codes decide; Git and Python write progress to stderr, which must not stop Windows PowerShell 5.1.
$ErrorActionPreference = 'Continue'
Set-StrictMode -Version Latest

$Url = 'https://github.com/svelderrainruiz/ecosystem.git'
# The issue forms for test runs exist only in the repository the installer was imported from; this one has none yet.
$ReportRepo = 'svelderrainruiz/ecosystem-control'
$PayloadText = 'Stand-in runner payload for a UI test build.'

function Stop-Build([string]$Line, [int]$Code) {
    Write-Host $Line
    exit $Code
}

function Invoke-Step([string]$Name, [scriptblock]$Run, [string]$Hint = 'Fix what the line above names and run the task again.') {
    Write-Host "== $Name"
    $global:LASTEXITCODE = 0
    & $Run
    if ($LASTEXITCODE -ne 0) { Stop-Build "STOPPED at $Name (exit $LASTEXITCODE). $Hint" $LASTEXITCODE }
}

if ($Ref -notmatch '^[A-Za-z0-9][A-Za-z0-9._/-]*$' -or $Ref -match '\.\.') {
    Stop-Build "Refused: ref '$Ref' is not a plain branch, tag or commit name." 2
}
if (-not $Work) {
    if (-not $env:USERPROFILE) { Stop-Build 'Refused: USERPROFILE is not set; pass -Work.' 2 }
    $Work = Join-Path $env:USERPROFILE 'installer-test'
}
$src = Join-Path $Work 'src'
$payload = Join-Path $Work 'stand-in-payload.txt'
foreach ($tool in @('git', 'python')) {
    if (-not (Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue)) { Stop-Build "Refused: $tool is not on PATH." 2 }
}
New-Item -ItemType Directory -Force -Path $Work -ErrorAction Stop | Out-Null

# Public content only: no credential helper and no prompt, so a private repository can never be reached by mistake.
$env:GIT_TERMINAL_PROMPT = '0'
if (-not (Test-Path -LiteralPath $src)) {
    Invoke-Step "clone $Url into $src" { git -c credential.helper= clone --quiet $Url $src }
}
# src must be the top of its own checkout: git -C on a plain folder inside another checkout would read that checkout's origin.
$top = (git -C $src rev-parse --show-toplevel 2>$null)
$isTop = $false
if ($LASTEXITCODE -eq 0 -and "$top") {
    $a = [IO.Path]::GetFullPath("$top").TrimEnd('\', '/')
    $b = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($src)).TrimEnd('\', '/')
    $isTop = if ([IO.Path]::DirectorySeparatorChar -eq '\') { $a -eq $b } else { $a -ceq $b }
}
if (-not $isTop) { Stop-Build "Refused: $src is not a clone of $Url (it is not the top of a Git checkout). Delete $src or pass another -Work." 2 }
$origin = (git -C $src remote get-url origin 2>$null)
if ($LASTEXITCODE -ne 0 -or "$origin" -cnotin @($Url, ($Url -replace '\.git$', ''))) {
    Stop-Build "Refused: $src is not a clone of $Url (origin '$origin'). Delete $src or pass another -Work." 2
}
Invoke-Step 'fetch origin' { git -C $src -c credential.helper= fetch --prune --prune-tags --tags origin }
$candidates = @()
if ($Ref -match '^[0-9a-f]{40}$') { $candidates += , @('commit', $Ref) }
$candidates += , @('tag', "refs/tags/$Ref")
$candidates += , @('branch', "refs/remotes/origin/$Ref")
$found = [ordered]@{}
foreach ($candidate in $candidates) {
    $id = (git -C $src rev-parse --verify --quiet "$($candidate[1])^{commit}")
    if ($LASTEXITCODE -eq 0 -and "$id" -match '^[0-9a-f]{40}$') { $found[$candidate[0]] = "$id" }
}
$ids = @($found.Values | Select-Object -Unique)
if ($ids.Count -eq 0) { Stop-Build "Refused: '$Ref' is not a branch, tag or full commit of $Url." 2 }
if ($ids.Count -gt 1) {
    $list = ($found.Keys | ForEach-Object { "$_ -> $($found[$_])" }) -join ', '
    Stop-Build "Refused: '$Ref' names more than one commit ($list); pass the 40-digit commit you mean." 2
}
Invoke-Step "check out $Ref" { git -C $src checkout --quiet --detach $ids[0] }
$head = (git -C $src rev-parse HEAD)
if ($LASTEXITCODE -ne 0 -or "$head" -notmatch '^[0-9a-f]{40}$') { Stop-Build 'Refused: could not read the commit of the checkout.' 2 }
$c = "$head".Substring(0, 12)
$kit = Join-Path (Join-Path $Work 'kit') $c

Set-Content -LiteralPath $payload -Value $PayloadText -Encoding ascii -ErrorAction Stop
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location -LiteralPath $src -ErrorAction Stop
try {
    Invoke-Step 'installer.build check' { python -m installer.build check }
    $earlier = (Test-Path -LiteralPath $kit) -and @(Get-ChildItem -LiteralPath $kit -Force -ErrorAction Stop).Count -gt 0
    if ($earlier) {
        Write-Host "Kit $c already exists; verifying it again. Delete $kit to rebuild it."
        Invoke-Step 'vmkit verify' { python -m installer.guest.vmkit verify $kit } "The kit folder is left from an earlier run that did not finish: delete $kit and run the task again."
    }
    else {
        Invoke-Step 'vmkit build' { python -m installer.guest.vmkit build --out $kit --payload $payload }
        Invoke-Step 'vmkit verify' { python -m installer.guest.vmkit verify $kit }
    }
}
finally {
    Pop-Location
}

$sums = Join-Path $kit 'SHA256SUMS'
$mentions = @(Get-Content -LiteralPath $sums -ErrorAction Stop | Where-Object { $_ -match 'installer\.exe' })
$line = @($mentions -match 'installer\.exe$')
Write-Host "KIT OK $kit"
Write-Host "Commit: $head ($Ref)"
if ($line.Count -eq 1) {
    Write-Host "installer.exe line of SHA256SUMS: $($line[0])"
    if ($mentions.Count -eq 1 -and $line[0] -cmatch '^([0-9a-f]{64})  installer\.exe$') {
        $hash = $Matches[1]
        $repoPath = ($ReportRepo.Split('/') | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/'
        $url = "https://github.com/$repoPath/issues/new?template=$([uri]::EscapeDataString('installer-test-run.yml'))"
        $url += "&built-from=$([uri]::EscapeDataString($c))&installer-sha256=$([uri]::EscapeDataString($hash))"
        if ($Request -gt 0) { $url += "&request=$([uri]::EscapeDataString("#$Request"))" }
        Write-Host "Report your run: $url"
    }
}
Write-Host 'Nothing was installed and installer.exe was not started.'
exit 0
