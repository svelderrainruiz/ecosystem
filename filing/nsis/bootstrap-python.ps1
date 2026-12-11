# Installs the pinned Python 3.14 for all users when the machine has none (the filing kit, ecosystem#106). The installer is downloaded
# over https, kept only if its size and sha256 match filing\pins.json, and run silently without touching PATH (ops#78: no global PATH
# rewrite). Every step is bounded: all download attempts together get -DownloadTimeoutSeconds (each wait for the headers or for one
# read gets only the time that is left, so a server that sends a byte now and then cannot hold the kit), and the installer gets
# -TimeoutSeconds. Exit codes: 0 installed, 40 bad pins, 41 download failed or not done within -DownloadTimeoutSeconds, 42 size or
# sha256 mismatch, 43 the installer failed, 44 the installer did not finish within -TimeoutSeconds and was ended.
param(
    [Parameter(Mandatory = $true)][string]$Pins,
    [Parameter(Mandatory = $true)][string]$Work,
    [int]$TimeoutSeconds = 1800,
    [int]$DownloadTimeoutSeconds = 1800
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Net.Http

try {
    $pin = (Get-Content -LiteralPath $Pins -Raw -Encoding UTF8 | ConvertFrom-Json).python
    if (-not $pin -or $pin.url -notmatch '^https://' -or -not $pin.size -or $pin.sha256 -notmatch '^[0-9a-f]{64}$') { throw 'pins' }
} catch {
    Write-Output "The Python pin in $Pins is missing or malformed."
    exit 40
}

New-Item -ItemType Directory -Force -Path $Work | Out-Null
$exe = Join-Path $Work 'python-amd64.exe'
$clock = [Diagnostics.Stopwatch]::StartNew()
function Get-LeftMs { [int][Math]::Max([int64]0, [int64]$DownloadTimeoutSeconds * 1000 - $clock.ElapsedMilliseconds) }
$ok = $false
$size = [int64]0
for ($i = 1; $i -le 3 -and -not $ok; $i++) {
    if ((Get-LeftMs) -le 0) { break }
    $client = $null; $response = $null; $out = $null
    try {
        $handler = New-Object System.Net.Http.HttpClientHandler
        $handler.MaxAutomaticRedirections = 5
        $client = New-Object System.Net.Http.HttpClient($handler)
        # The waits below bound every step against the shared clock; disposing the client aborts whatever is still pending.
        $client.Timeout = [Threading.Timeout]::InfiniteTimeSpan
        $pending = $client.GetAsync($pin.url, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead)
        if (-not $pending.Wait((Get-LeftMs))) { throw "no response within $DownloadTimeoutSeconds s" }
        $response = $pending.Result
        if ($response.RequestMessage.RequestUri.Scheme -ne 'https') { throw 'redirected away from https' }
        [void]$response.EnsureSuccessStatusCode()
        $body = $response.Content.ReadAsStreamAsync()
        if (-not $body.Wait((Get-LeftMs))) { throw "no body within $DownloadTimeoutSeconds s" }
        $stream = $body.Result
        $out = [IO.File]::Create($exe)
        $buffer = New-Object byte[] 65536
        $size = [int64]0
        while ($true) {
            $read = $stream.ReadAsync($buffer, 0, $buffer.Length)
            if (-not $read.Wait((Get-LeftMs))) { throw "the download did not finish within $DownloadTimeoutSeconds s" }
            if ($read.Result -le 0) { break }
            $size += $read.Result
            if ($size -gt [int64]$pin.size) { break }
            $out.Write($buffer, 0, $read.Result)
        }
        $ok = $true
    } catch {
        Write-Output "Download attempt $i failed: $($_.Exception.GetBaseException().Message)"
    } finally {
        if ($out) { $out.Dispose() }
        if ($response) { $response.Dispose() }
        if ($client) { $client.Dispose() }
    }
    if (-not $ok) { Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue }
}
if (-not $ok) {
    if ((Get-LeftMs) -le 0) { Write-Output "The download did not finish within $DownloadTimeoutSeconds s." }
    exit 41
}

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
    # The System folder from Windows itself, not the SystemRoot variable, which the user who starts the elevated kit can set.
    & (Join-Path ([Environment]::SystemDirectory) 'taskkill.exe') /PID $p.Id /T /F 2>&1 | Out-Null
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
