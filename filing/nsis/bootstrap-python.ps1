# Installs the pinned Python 3.14 for all users when the machine has none (the filing kit, ecosystem#106). The installer is downloaded
# over https, kept only if its size and sha256 match filing\pins.json, and run silently without touching PATH (ops#78: no global PATH
# rewrite). Every step is bounded. Exit codes: 0 installed, 40 bad pins, 41 download failed, 42 size or sha256 mismatch, 43 the
# installer failed, 44 the installer did not finish within -TimeoutSeconds and was ended.
param(
    [Parameter(Mandatory = $true)][string]$Pins,
    [Parameter(Mandatory = $true)][string]$Work,
    [int]$TimeoutSeconds = 1800
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

try {
    $pin = (Get-Content -LiteralPath $Pins -Raw -Encoding UTF8 | ConvertFrom-Json).python
    if (-not $pin -or $pin.url -notmatch '^https://' -or -not $pin.size -or $pin.sha256 -notmatch '^[0-9a-f]{64}$') { throw 'pins' }
} catch {
    Write-Output "The Python pin in $Pins is missing or malformed."
    exit 40
}

New-Item -ItemType Directory -Force -Path $Work | Out-Null
$exe = Join-Path $Work 'python-amd64.exe'
$ok = $false
for ($i = 1; $i -le 3 -and -not $ok; $i++) {
    try {
        Invoke-WebRequest -Uri $pin.url -OutFile $exe -UseBasicParsing -TimeoutSec 300 -MaximumRedirection 5
        $ok = $true
    } catch {
        Write-Output "Download attempt $i failed: $($_.Exception.Message)"
        Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue
    }
}
if (-not $ok) { exit 41 }

$size = (Get-Item -LiteralPath $exe).Length
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($size -ne [int64]$pin.size -or $hash -ne $pin.sha256) {
    Write-Output "The download does not match the pin (size $size, sha256 $hash)."
    Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue
    exit 42
}

Write-Output "Installing Python $($pin.version) for all users"
$p = Start-Process -FilePath $exe -ArgumentList @('/quiet', 'InstallAllUsers=1', 'PrependPath=0', 'Include_test=0', 'Include_launcher=1', 'Shortcuts=0') -PassThru
# Bounded like every other external call of the kit (INST-REQ-109): a stalled installer is ended with its whole process tree.
if (-not $p.WaitForExit($TimeoutSeconds * 1000)) {
    & "$env:SystemRoot\System32\taskkill.exe" /PID $p.Id /T /F 2>&1 | Out-Null
    Write-Output "The Python installer did not finish within $TimeoutSeconds s and was ended."
    Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue
    exit 44
}
Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue
if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) {
    Write-Output "The Python installer ended with $($p.ExitCode)."
    exit 43
}
exit 0
