# The entrypoint of the Windows images of this repository (docker/windows/<role>/Dockerfile bakes it in): the self-check a
# pulled image runs wherever it is pulled, on the laptop or on a hosted runner. It prints one JSON line -- the role and the
# base the image was built from, read from the environment the Dockerfile sets, the build of the operating system inside the
# container, the user and the PowerShell version -- and exits 0 when the role and the base are present, 1 otherwise.
# The container needs no network, no mount and no secret; nothing is read or written outside the image.
$ErrorActionPreference = 'Stop'
$role = $env:ECOSYSTEM_ROLE
$base = $env:ECOSYSTEM_BASE
$record = [ordered]@{
    role        = $role
    base        = $base
    os_build    = [System.Environment]::OSVersion.Version.ToString()
    user        = $env:USERNAME
    powershell  = [string]$PSVersionTable.PSVersion
}
$record | ConvertTo-Json -Compress
if (-not $role -or -not $base) { exit 1 }
exit 0
