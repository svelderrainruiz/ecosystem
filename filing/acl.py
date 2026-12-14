"""Ownership and permissions of the kit's ProgramData folder (ecosystem#106).

The helper runs elevated. ProgramData lets standard users create folders, so a user could pre-create a plugins copy whose Git config
or hooks run commands, or plant a junction where the kit writes. So the kit:

- walks the path from %ProgramData% (itself included) down to its root folder and refuses to go on when %ProgramData% is a reparse
  point, is not owned by Administrators, SYSTEM or TrustedInstaller, or lets another account delete, rename or re-permission what it
  holds (checked before anything is created below it), or when a folder below it is not admin-only: another account that can write
  to an empty folder can make it a mount point at any moment, which no check by path rules out;
- creates each missing folder with an allowlist in the same call (owner Administrators, inheritance off, Administrators and SYSTEM
  full control, Users read and execute, and an OWNER RIGHTS entry, read and execute, that everything below inherits, so that
  whoever owns a folder or file below cannot re-permission it: ecosystem#120), so it is never writable by others, and uses an
  existing root only when it already has inheritance off and is admin-only, inheritable entries included; nothing is ever
  re-permissioned;
- trusts an existing folder below the root only when it passes the same owner, write-access and reparse-point checks.

All of it is .NET called from Windows PowerShell, bounded like every other external call. Its one module cmdlet, New-Object, is loaded
from Windows PowerShell's own module folders only: `PSModulePath` names its folder under the System folder (INST-REQ-124), so neither
an inherited PowerShell 7 path nor a module in the user's Documents folder is searched. Get-Acl is not used.
"""
import ntpath
import os

from .detect import known_folders
from .run import child_env

ACL_TIMEOUT = 600

_PRELUDE = r"""
$ErrorActionPreference = 'Stop'
# Administrators, SYSTEM, TrustedInstaller.
$trusted = @('S-1-5-32-544', 'S-1-5-18', 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')
# Write-type rights: WriteData, AppendData, WriteEA, DeleteChild, WriteAttributes, Delete, WRITE_DAC, WRITE_OWNER, GENERIC_ALL,
# GENERIC_WRITE. Replace-type rights (what lets an account swap or re-permission a child): DeleteChild, Delete, WRITE_DAC,
# WRITE_OWNER, GENERIC_ALL.
$writeMask = 0x500D0156
$replaceMask = 0x100D0040
function Get-Problem($i, $mask, $inheritOnlyToo) {
    # Read again: the attributes a FileSystemInfo holds are from when it was created or enumerated.
    $i.Refresh()
    if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { return 'reparse-point' }
    $acl = $i.GetAccessControl()
    if ($trusted -notcontains $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value) { return 'owner' }
    foreach ($a in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if ($a.AccessControlType -ne 'Allow') { continue }
        $sid = $a.IdentityReference.Value
        if ($trusted -contains $sid) { continue }
        $inheritOnly = $a.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly
        # CREATOR OWNER on an inherit-only entry becomes the creator of each new child: the kit, an administrator.
        if ($inheritOnly -and (-not $inheritOnlyToo -or $sid -eq 'S-1-3-0')) { continue }
        $rights = [BitConverter]::ToUInt32([BitConverter]::GetBytes([int32]$a.FileSystemRights), 0)
        if ($rights -band $mask) { return 'writable' }
    }
    return $null
}
"""

_TRUST_SCRIPT = _PRELUDE + r"""
try {
    $p = $env:FILING_ACL_PATH
    $root = if ([IO.File]::Exists($p)) { New-Object IO.FileInfo $p } else { New-Object IO.DirectoryInfo $p }
    if (-not $root.Exists) { 'untrusted: unreadable'; exit 0 }
    $problem = Get-Problem $root $writeMask $true
    if (-not $problem -and $env:FILING_ACL_RECURSE -eq '1' -and $root -is [IO.DirectoryInfo]) {
        foreach ($i in $root.EnumerateFileSystemInfos('*', [IO.SearchOption]::AllDirectories)) {
            $problem = Get-Problem $i $writeMask $true
            if ($problem) { break }
        }
    }
    if ($problem) { "untrusted: $problem" } else { 'trusted' }
} catch {
    'untrusted: unreadable'
}
"""

_SECURE_SCRIPT = _PRELUDE + r"""
try {
    $base = [IO.Path]::GetFullPath($env:FILING_ACL_BASE).TrimEnd('\')
    $target = [IO.Path]::GetFullPath($env:FILING_ACL_PATH).TrimEnd('\')
    if (-not $target.StartsWith($base + '\', [StringComparison]::OrdinalIgnoreCase)) { 'refused: outside-base'; exit 0 }
    $baseInfo = New-Object IO.DirectoryInfo $base
    # The base gets the intermediate folders' check before anything is created below it: an owner or a replace right outside
    # Administrators, SYSTEM and TrustedInstaller would let that account swap the child the kit is about to secure.
    if (-not $baseInfo.Exists) { 'refused: base-missing'; exit 0 }
    $problem = Get-Problem $baseInfo $replaceMask $false
    if ($problem) { "refused: base-$problem"; exit 0 }
    # A folder the kit creates gets the allowlist in the call that creates it, so no other account can write to it, or turn it into
    # a mount point while it is empty, between its creation and its check.
    $all = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $none = [Security.AccessControl.PropagationFlags]::None
    $s = New-Object Security.AccessControl.DirectorySecurity
    $s.SetOwner((New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'))
    $s.SetAccessRuleProtection($true, $false)
    # OWNER RIGHTS, read and execute: everything below inherits it, and it replaces the implicit rights of whoever owns an object
    # there (READ_CONTROL and WRITE_DAC), so the owner of a file or folder below can neither re-permission it nor be given more
    # than a reader gets (ecosystem#120). The entry grants no write right, so Get-Problem never reports it.
    foreach ($rule in @(@('S-1-5-32-544', 'FullControl'), @('S-1-5-18', 'FullControl'), @('S-1-5-32-545', 'ReadAndExecute'),
                       @('S-1-3-4', 'ReadAndExecute'))) {
        $sid = New-Object Security.Principal.SecurityIdentifier $rule[0]
        $s.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule $sid, $rule[1], $all, $none, 'Allow'))
    }
    $parts = $target.Substring($base.Length + 1).Split('\')
    $cur = $base
    for ($k = 0; $k -lt $parts.Length; $k++) {
        $cur = $cur + '\' + $parts[$k]
        $d = New-Object IO.DirectoryInfo $cur
        if (-not $d.Exists) { $d.Create($s) }
        # Below the base every folder must be admin-only: one that another account can write to could be made a mount point
        # whenever it is empty, and checks by path cannot rule that out. One the kit has just created always is.
        if ($k -lt $parts.Length - 1) {
            $problem = Get-Problem $d $writeMask $false
            if ($problem) { "refused: $problem"; exit 0 }
        }
    }
    # The root is used only when it is admin-only with inheritance off, as one the kit has just created is. An existing folder that
    # is not is refused, never re-permissioned: permissions are only ever set in the call that creates a folder.
    $problem = Get-Problem $d $writeMask $true
    if ($problem) { "refused: $problem"; exit 0 }
    if (-not $d.GetAccessControl().AreAccessRulesProtected) { 'refused: inherited'; exit 0 }
    'secured'
} catch {
    'refused: error'
}
"""


def _ps_home(folders):
    """Windows PowerShell's folder under the System folder Windows reports (known_folders), not under SystemRoot, which the user can set."""
    return ntpath.join(folders["System"], "WindowsPowerShell", "v1.0")


def _powershell(folders):
    return ntpath.join(_ps_home(folders), "powershell.exe")


def _run_script(run, script, environ, folders, **variables):
    # New-Object comes from the first folder in PSModulePath that holds its module, and without the variable (or with the machine's
    # default) Windows PowerShell puts the user's Documents module folder first: only its own module folder is named (it adds Program
    # Files' admin-only one).
    env = dict(child_env(base=environ), PSModulePath=ntpath.join(_ps_home(folders), "Modules"), **variables)
    r = run([_powershell(folders), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            ACL_TIMEOUT, env=env)
    if r.timed_out:
        return None, "timeout"
    out = (r.stdout or "").strip().splitlines()
    return (out[-1].strip() if out and r.exit_code == 0 else ""), None


def trust_problem(run, path, recursive=False, environ=None, folders=None):
    """None when path (a folder or a file; if recursive, everything below the folder too) is admin-only; otherwise a reason code: owner, writable,
    reparse-point, unreadable or timeout."""
    environ = dict(os.environ) if environ is None else environ
    folders = known_folders() if folders is None else folders
    last, timeout = _run_script(run, _TRUST_SCRIPT, environ, folders, FILING_ACL_PATH=path,
                                FILING_ACL_RECURSE="1" if recursive else "0")
    if timeout:
        return timeout
    if last == "trusted":
        return None
    return last.partition("untrusted: ")[2] or "unreadable"


def secure_dir(run, path, environ=None, folders=None):
    """Create path under %ProgramData% (as Windows reports it, never the variable) if needed, each new folder with the allowlist as it
    is created, and check that every folder below %ProgramData% is admin-only (see the module docstring). None on success; otherwise a
    reason code: outside-base; base-missing, base-reparse-point, base-owner or base-writable (%ProgramData% itself); reparse-point,
    owner, writable or inherited (a folder below it); error or timeout."""
    environ = dict(os.environ) if environ is None else environ
    folders = known_folders() if folders is None else folders
    last, timeout = _run_script(run, _SECURE_SCRIPT, environ, folders, FILING_ACL_BASE=folders["ProgramData"], FILING_ACL_PATH=path)
    if timeout:
        return timeout
    if last == "secured":
        return None
    return last.partition("refused: ")[2] or "error"
