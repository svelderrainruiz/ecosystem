"""Ownership and permissions of the kit's ProgramData folder (ecosystem#106).

The helper runs elevated. ProgramData lets standard users create folders, so a user could pre-create a plugins copy whose Git config
or hooks run commands, or plant a junction where the kit writes. The kit therefore makes its root folder admin-only (owner
Administrators; Administrators and SYSTEM full control, Users read and execute) and trusts an existing folder only when it is owned by
Administrators, SYSTEM or TrustedInstaller, grants no other account write access, and is not a reparse point.
"""
import ntpath
import os

from .run import child_env

ADMINS, SYSTEM, USERS = "S-1-5-32-544", "S-1-5-18", "S-1-5-32-545"
ACL_TIMEOUT = 600

# Write-type rights: WriteData, AppendData, WriteEA, DeleteChild, WriteAttributes, Delete, WRITE_DAC, WRITE_OWNER, GENERIC_ALL,
# GENERIC_WRITE (0x2 | 0x4 | 0x10 | 0x40 | 0x100 | 0x10000 | 0x40000 | 0x80000 | 0x10000000 | 0x40000000).
_TRUST_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$trusted = @('S-1-5-32-544', 'S-1-5-18', 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')
function Test-Item($i) {
    if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { return 'reparse-point' }
    $acl = $i.GetAccessControl()
    if ($trusted -notcontains $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value) { return 'owner' }
    foreach ($a in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if ($a.AccessControlType -ne 'Allow') { continue }
        if ($a.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) { continue }
        if ($trusted -contains $a.IdentityReference.Value) { continue }
        $rights = [BitConverter]::ToUInt32([BitConverter]::GetBytes([int32]$a.FileSystemRights), 0)
        if ($rights -band 0x500D0156) { return 'writable' }
    }
    return $null
}
try {
    # .NET only (no Get-Acl): the module autoload of an inherited PowerShell 7 PSModulePath must not decide the verdict.
    $root = New-Object IO.DirectoryInfo $env:FILING_ACL_PATH
    if (-not $root.Exists) { 'untrusted: unreadable'; exit 0 }
    $problem = Test-Item $root
    if (-not $problem -and $env:FILING_ACL_RECURSE -eq '1') {
        foreach ($i in $root.EnumerateFileSystemInfos('*', [IO.SearchOption]::AllDirectories)) {
            $problem = Test-Item $i
            if ($problem) { break }
        }
    }
    if ($problem) { "untrusted: $problem" } else { 'trusted' }
} catch {
    'untrusted: unreadable'
}
"""


def _powershell(environ):
    root = next((environ[k] for k in environ if k.casefold() == "systemroot"), "C:\\Windows")
    return ntpath.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def trust_problem(run, path, recursive=False, environ=None):
    """None when path (and, if recursive, everything below it) is admin-only; otherwise a reason code: owner, writable,
    reparse-point, unreadable or timeout."""
    environ = dict(os.environ) if environ is None else environ
    env = dict(child_env(base=environ), FILING_ACL_PATH=path, FILING_ACL_RECURSE="1" if recursive else "0")
    r = run([_powershell(environ), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _TRUST_SCRIPT],
            ACL_TIMEOUT, env=env)
    if r.timed_out:
        return "timeout"
    out = (r.stdout or "").strip().splitlines()
    last = out[-1].strip() if out else ""
    if r.exit_code == 0 and last == "trusted":
        return None
    return last.partition("untrusted: ")[2] or "unreadable"


def secure_dir(run, path, environ=None):
    """Make path admin-only: owner Administrators, inheritance off, Administrators and SYSTEM full control, Users read and execute.
    What already lies below keeps its owner and any explicit entries, so trust_problem still checks it. Returns True on success."""
    environ = dict(os.environ) if environ is None else environ
    root = next((environ[k] for k in environ if k.casefold() == "systemroot"), "C:\\Windows")
    icacls = ntpath.join(root, "System32", "icacls.exe")
    env = child_env(base=environ)
    for args in (["/setowner", f"*{ADMINS}", "/Q"],
                 ["/inheritance:r", "/grant:r", f"*{ADMINS}:(OI)(CI)F", f"*{SYSTEM}:(OI)(CI)F", f"*{USERS}:(OI)(CI)RX", "/Q"]):
        r = run([icacls, path, *args], ACL_TIMEOUT, env=env)
        if not r.ok:
            return False
    return True
