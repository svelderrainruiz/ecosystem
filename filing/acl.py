"""Ownership and permissions of the kit's ProgramData folder (ecosystem#106).

The helper runs elevated. ProgramData lets standard users create folders, so a user could pre-create a plugins copy whose Git config
or hooks run commands, or plant a junction where the kit writes. So the kit:

- walks the path from %ProgramData% (itself included) down to its root folder, creating what is missing, and refuses to go on when
  a folder on the way is a reparse point, is not owned by Administrators, SYSTEM or TrustedInstaller, or lets another account delete,
  rename or re-permission what it holds; %ProgramData% is checked before anything is created below it;
- replaces the root folder's permissions with an allowlist (owner Administrators, inheritance off, Administrators and SYSTEM full
  control, Users read and execute) and checks the result, inheritable entries included;
- trusts an existing folder below the root only when it passes the same owner, write-access and reparse-point checks.

All of it is .NET called from Windows PowerShell (no Get-Acl or other module cmdlet, whose autoload can fail when a PowerShell 7
PSModulePath is inherited), bounded like every other external call.
"""
import ntpath
import os

from .detect import env_get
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
    if (-not $baseInfo.Exists -or (Get-Problem $baseInfo $replaceMask $false)) { 'refused: base'; exit 0 }
    $parts = $target.Substring($base.Length + 1).Split('\')
    $cur = $base
    for ($k = 0; $k -lt $parts.Length; $k++) {
        $cur = $cur + '\' + $parts[$k]
        $d = New-Object IO.DirectoryInfo $cur
        if (-not $d.Exists) { $d.Create(); $d.Refresh() }
        if ($k -lt $parts.Length - 1) {
            $problem = Get-Problem $d $replaceMask $false
            if ($problem) { "refused: $problem"; exit 0 }
            continue
        }
        # The root: checked before it is touched (a junction or another owner is refused, never fixed), then given the allowlist.
        if ($d.Attributes -band [IO.FileAttributes]::ReparsePoint) { 'refused: reparse-point'; exit 0 }
        $owner = $d.GetAccessControl().GetOwner([Security.Principal.SecurityIdentifier]).Value
        if ($trusted -notcontains $owner) { 'refused: owner'; exit 0 }
        $all = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
        $none = [Security.AccessControl.PropagationFlags]::None
        $s = New-Object Security.AccessControl.DirectorySecurity
        $s.SetOwner((New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'))
        $s.SetAccessRuleProtection($true, $false)
        foreach ($rule in @(@('S-1-5-32-544', 'FullControl'), @('S-1-5-18', 'FullControl'), @('S-1-5-32-545', 'ReadAndExecute'))) {
            $sid = New-Object Security.Principal.SecurityIdentifier $rule[0]
            $s.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule $sid, $rule[1], $all, $none, 'Allow'))
        }
        $d.SetAccessControl($s)
        $d.Refresh()
        $after = $d.GetAccessControl()
        if (-not $after.AreAccessRulesProtected) { 'refused: inherited'; exit 0 }
        $problem = Get-Problem $d $writeMask $true
        if ($problem) { "refused: $problem"; exit 0 }
    }
    'secured'
} catch {
    'refused: error'
}
"""


def _powershell(environ):
    return ntpath.join(env_get(environ, "SystemRoot", "C:\\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def _run_script(run, script, environ, **variables):
    env = dict(child_env(base=environ), **variables)
    r = run([_powershell(environ), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            ACL_TIMEOUT, env=env)
    if r.timed_out:
        return None, "timeout"
    out = (r.stdout or "").strip().splitlines()
    return (out[-1].strip() if out and r.exit_code == 0 else ""), None


def trust_problem(run, path, recursive=False, environ=None):
    """None when path (a folder or a file; if recursive, everything below the folder too) is admin-only; otherwise a reason code: owner, writable,
    reparse-point, unreadable or timeout."""
    environ = dict(os.environ) if environ is None else environ
    last, timeout = _run_script(run, _TRUST_SCRIPT, environ, FILING_ACL_PATH=path, FILING_ACL_RECURSE="1" if recursive else "0")
    if timeout:
        return timeout
    if last == "trusted":
        return None
    return last.partition("untrusted: ")[2] or "unreadable"


def secure_dir(run, path, environ=None):
    """Create path under %ProgramData% if needed and make it admin-only (see the module docstring). None on success; otherwise a
    reason code: outside-base, base, reparse-point, owner, writable, inherited, error or timeout."""
    environ = dict(os.environ) if environ is None else environ
    base = env_get(environ, "ProgramData", "C:\\ProgramData")
    last, timeout = _run_script(run, _SECURE_SCRIPT, environ, FILING_ACL_BASE=base, FILING_ACL_PATH=path)
    if timeout:
        return timeout
    if last == "secured":
        return None
    return last.partition("refused: ")[2] or "error"
