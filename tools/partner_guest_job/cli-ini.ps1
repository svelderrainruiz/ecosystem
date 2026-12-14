# The forced slow start of step FK-2.8, the second guest job of the observed run (ecosystem#224): the functions that find the
# LabVIEW CLI the kit uses, set its launch wait in LabVIEWCLI.ini and count the errors in the CLI's own logs. guest.ps1
# dot-sources this file. Nothing here starts a program: the job keeps the file's bytes, writes the changed ones, and writes
# the kept ones back. Windows PowerShell 5.1 and nothing newer.

function HashBytes($bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '').ToLower() } finally { $sha.Dispose() }
}
function Find-Cli {
    # The same search as find_labview_cli in the kit (filing/detect.py): the 32-bit Program Files first, then the 64-bit one.
    foreach ($root in @(${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
        if ($root) {
            $exe = Join-Path $root 'National Instruments\Shared\LabVIEW CLI\LabVIEWCLI.exe'
            if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
        }
    }
    return $null
}
function Set-CliWait($bytes, $value) {
    # The bytes of an INI file with AfterLaunchOpenAppReferenceTimeoutInSecond set to value in every [LabVIEWCLI] section:
    # a section that has the key gets it replaced, one without it gets it after its last line, and every other byte stays as
    # it is (line endings and bytes outside those values included; behind a last line that has no line ending, the file gets
    # the one line ending the new line needs, the ending of the line above it). $null when the file is not text this can read, or
    # when it has no [LabVIEWCLI] section.
    $encoding = [Text.Encoding]::GetEncoding(28591)
    $start = 0
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        $encoding = New-Object System.Text.UTF8Encoding($false, $true)
        $start = 3
    } elseif ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) {
        $encoding = New-Object System.Text.UnicodeEncoding($false, $true, $true)
        $start = 2
    } elseif ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFE -and $bytes[1] -eq 0xFF) {
        $encoding = New-Object System.Text.UnicodeEncoding($true, $true, $true)
        $start = 2
    }
    try { $text = $encoding.GetString($bytes, $start, $bytes.Length - $start) } catch { return $null }
    $out = New-Object 'System.Collections.Generic.List[string]'
    $target = $false
    $changed = 0
    $setHere = 0
    $headerAt = -1
    $lastKeyAt = -1
    foreach ($line in $text.Split([char]10)) {
        if ($line -match '^\s*\[([^\]]*)\]') {
            if ($target -and $setHere -eq 0) {
                $changed++
                $behindAt = if ($lastKeyAt -ge 0) { $lastKeyAt } else { $headerAt }
                $out.Insert($behindAt + 1, (InsertLine $out $behindAt $value $false))
            }
            $target = ($Matches[1].Trim() -eq 'LabVIEWCLI')
            $setHere = 0
            $lastKeyAt = -1
            $headerAt = $out.Count
        } elseif ($target -and $line -match '^(\s*AfterLaunchOpenAppReferenceTimeoutInSecond\s*=\s*)') {
            $ending = if ($line.EndsWith("`r")) { "`r" } else { '' }
            $line = $Matches[1] + [string]$value + $ending
            $setHere++
            $changed++
        } elseif ($target -and $line -match '^[^;][^=]*=') {
            $lastKeyAt = $out.Count
        }
        $out.Add($line)
    }
    if ($target -and $setHere -eq 0) {
        $changed++
        $behindAt = if ($lastKeyAt -ge 0) { $lastKeyAt } else { $headerAt }
        $out.Insert($behindAt + 1, (InsertLine $out $behindAt $value ($behindAt -eq $out.Count - 1)))
    }
    if ($changed -eq 0) { return $null }
    $head = @()
    if ($start -gt 0) { $head = @($bytes[0..($start - 1)]) }
    $body = $encoding.GetBytes([string]::Join("`n", $out.ToArray()))
    return [pscustomobject]@{ Changed = $changed; Bytes = [byte[]]($head + $body) }
}
function InsertLine($out, $behindAt, $value, $last) {
    # The key line to add after the line at behindAt. It takes the ending of the line behind it. Behind the last line of the
    # file, which has no line ending ($last), the new line has none either, as that last line had none; the one line ending
    # the insertion needs is the ending of the line above, when there is one and it ends with CR.
    $behind = $out[$behindAt]
    if ($last) {
        $above = if ($behindAt -gt 0) { $out[$behindAt - 1] } else { '' }
        if ($above.EndsWith("`r") -and -not $behind.EndsWith("`r")) { $out[$behindAt] = $behind + "`r" }
        return 'AfterLaunchOpenAppReferenceTimeoutInSecond=' + [string]$value
    }
    return 'AfterLaunchOpenAppReferenceTimeoutInSecond=' + [string]$value + $(if ($behind.EndsWith("`r")) { "`r" } else { '' })
}
function Count-CliErrors($since, $until) {
    # The LabVIEW CLI writes a log of each of its calls into the temporary folder (the top folder only). How many such logs
    # written between since and until were found, and how many of them show error -350000 as a whole number. A log the job
    # cannot read counts as found, not as an error.
    $found = 0
    $errors = 0
    foreach ($folder in @($env:TEMP, (Join-Path $env:windir 'Temp') | Select-Object -Unique)) {
        if (-not $folder -or -not (Test-Path -LiteralPath $folder -PathType Container)) { continue }
        foreach ($file in @(Get-ChildItem -LiteralPath $folder -File -Filter 'LabVIEW*CLI*' -ErrorAction SilentlyContinue)) {
            if ($file.LastWriteTime -lt $since -or $file.LastWriteTime -gt $until.AddSeconds(5)) { continue }
            $found++
            try {
                if ([IO.File]::ReadAllText($file.FullName) -match '(?<![\w.])-350000(?!\w|\.\d)') { $errors++ }
            } catch { }
        }
    }
    return [pscustomobject]@{ Found = $found; Errors = $errors }
}
