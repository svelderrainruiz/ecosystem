# Installs the pinned Python 3.14 for all users when the machine has none (the filing kit, ecosystem#106). The installer is downloaded
# over https into a new folder only Administrators and SYSTEM can use, kept only if its size and sha256 match filing\pins.json,
# checked again just before it runs, and run silently without touching PATH (ops#78: no global PATH rewrite); the folder is deleted
# afterwards. Every step is bounded: all download attempts together get -DownloadTimeoutSeconds (each wait for the headers or for one
# read gets only the time that is left, so a server that sends a byte now and then cannot hold the kit), and the installer gets
# -TimeoutSeconds inside a Windows Job object, whose every process is ended at the time-out, then 30 s to confirm that the installer
# and every process it started have exited (without a job: taskkill 30 s to end its tree and the installer 30 s more to exit).
# Exit codes: 0 installed, 40 bad pins, 41
# download failed or not done within -DownloadTimeoutSeconds, 42 size or sha256 mismatch, 43 the installer could not be checked or
# started, or failed, 44 the installer did not finish within -TimeoutSeconds and was ended, 45 no admin-only download folder could be
# made, 46 the installer did not finish within -TimeoutSeconds and could not be ended for certain (taskkill did not succeed, or the
# installer still ran).
param(
    [Parameter(Mandatory = $true)][string]$Pins,
    [int]$TimeoutSeconds = 1800,
    [int]$DownloadTimeoutSeconds = 1800
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Net.Http
# The installer runs inside a Windows Job object (ecosystem#159): a process started suspended is in the job before it runs its first
# instruction, so every process it starts is a member too, and ending the job ends them all, those started after the time-out included.
# Windows PowerShell 5.1 has no cmdlet for one, so the helper is compiled here; when it cannot be, the installer runs as before.
try {
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.InteropServices;

namespace Filing {
    public static class KitJob {
        [StructLayout(LayoutKind.Sequential)]
        private struct STARTUPINFO {
            public int cb;
            public string lpReserved;
            public string lpDesktop;
            public string lpTitle;
            public int dwX;
            public int dwY;
            public int dwXSize;
            public int dwYSize;
            public int dwXCountChars;
            public int dwYCountChars;
            public int dwFillAttribute;
            public int dwFlags;
            public short wShowWindow;
            public short cbReserved2;
            public IntPtr lpReserved2;
            public IntPtr hStdInput;
            public IntPtr hStdOutput;
            public IntPtr hStdError;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct PROCESS_INFORMATION {
            public IntPtr hProcess;
            public IntPtr hThread;
            public int dwProcessId;
            public int dwThreadId;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct JOBOBJECT_BASIC_ACCOUNTING_INFORMATION {
            public long TotalUserTime;
            public long TotalKernelTime;
            public long ThisPeriodTotalUserTime;
            public long ThisPeriodTotalKernelTime;
            public int TotalPageFaultCount;
            public int TotalProcesses;
            public int ActiveProcesses;
            public int TotalTerminatedProcesses;
        }

        private const uint CREATE_SUSPENDED = 0x00000004;
        private const int JobObjectBasicAccountingInformation = 1;

        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        private static extern IntPtr CreateJobObjectW(IntPtr lpJobAttributes, string lpName);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);
        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        private static extern bool CreateProcessW(string lpApplicationName, string lpCommandLine, IntPtr lpProcessAttributes,
            IntPtr lpThreadAttributes, bool bInheritHandles, uint dwCreationFlags, IntPtr lpEnvironment, string lpCurrentDirectory,
            ref STARTUPINFO lpStartupInfo, out PROCESS_INFORMATION lpProcessInformation);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern uint ResumeThread(IntPtr hThread);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool TerminateJobObject(IntPtr hJob, uint uExitCode);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool TerminateProcess(IntPtr hProcess, uint uExitCode);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GetExitCodeProcess(IntPtr hProcess, out uint lpExitCode);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool QueryInformationJobObject(IntPtr hJob, int infoClass,
            ref JOBOBJECT_BASIC_ACCOUNTING_INFORMATION info, int length, IntPtr returnLength);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr handle);

        // The process handle of every process Start started, by pid, open until Close: a Process object found by its pid cannot give the
        // exit code of a process it did not start (.NET Framework: "Process was not started by this object"), and a process that has
        // exited takes its exit code with it once no handle is open on it.
        private static Dictionary<int, IntPtr> processes = new Dictionary<int, IntPtr>();

        private static Win32Exception Refused(string call) {
            int code = Marshal.GetLastWin32Error();
            return new Win32Exception(code, call + " refused: " + new Win32Exception(code).Message);
        }

        public static IntPtr Create() {
            IntPtr job = CreateJobObjectW(IntPtr.Zero, null);
            if (job == IntPtr.Zero) throw Refused("CreateJobObjectW");
            return job;
        }

        public static int Start(IntPtr job, string exe, string arguments) {
            if (job == IntPtr.Zero) throw new ArgumentException("no job", "job");
            STARTUPINFO startup = new STARTUPINFO();
            startup.cb = Marshal.SizeOf(typeof(STARTUPINFO));
            PROCESS_INFORMATION process;
            string commandLine = arguments.Length == 0 ? "\"" + exe + "\"" : "\"" + exe + "\" " + arguments;
            if (!CreateProcessW(exe, commandLine, IntPtr.Zero, IntPtr.Zero, false, CREATE_SUSPENDED, IntPtr.Zero,
                                System.IO.Path.GetDirectoryName(exe), ref startup, out process)) throw Refused("CreateProcessW");
            try {
                if (!AssignProcessToJobObject(job, process.hProcess)) throw Refused("AssignProcessToJobObject");
                if (ResumeThread(process.hThread) == 0xFFFFFFFF) throw Refused("ResumeThread");
            } catch {
                // Started suspended, it has not run: end it, so that nothing of it stays.
                TerminateProcess(process.hProcess, 1);
                CloseHandle(process.hProcess);
                throw;
            } finally {
                CloseHandle(process.hThread);
            }
            processes.Add(process.dwProcessId, process.hProcess);
            return process.dwProcessId;
        }

        public static int ExitCode(int pid) {
            IntPtr process;
            if (!processes.TryGetValue(pid, out process)) throw new ArgumentException("no process " + pid, "pid");
            uint code;
            if (!GetExitCodeProcess(process, out code)) throw Refused("GetExitCodeProcess");
            return (int)code;
        }

        public static void Terminate(IntPtr job) {
            if (!TerminateJobObject(job, 1)) throw Refused("TerminateJobObject");
        }

        public static int Count(IntPtr job) {
            if (job == IntPtr.Zero) throw new ArgumentException("no job", "job");
            JOBOBJECT_BASIC_ACCOUNTING_INFORMATION info = new JOBOBJECT_BASIC_ACCOUNTING_INFORMATION();
            if (!QueryInformationJobObject(job, JobObjectBasicAccountingInformation, ref info, Marshal.SizeOf(info), IntPtr.Zero))
                throw Refused("QueryInformationJobObject");
            return info.ActiveProcesses;
        }

        public static void Close(IntPtr job) {
            CloseHandle(job);
            foreach (IntPtr process in processes.Values) CloseHandle(process);
            processes.Clear();
        }
    }
}
"@
} catch {
    Write-Output "A job object could not be made: $($_.Exception.GetBaseException().Message -replace '[\r\n]+', ' '); a stalled installer is ended with taskkill instead."
}

try {
    $pin = (Get-Content -LiteralPath $Pins -Raw -Encoding UTF8 | ConvertFrom-Json).python
    if (-not $pin -or $pin.url -notmatch '^https://' -or -not $pin.size -or $pin.sha256 -notmatch '^[0-9a-f]{64}$') { throw 'pins' }
} catch {
    Write-Output "The Python pin in $Pins is missing or malformed."
    exit 40
}

# The download folder (ecosystem#112). The elevated kit's TEMP is the user's own, where a process the user runs without elevation
# could replace the installer between its check and its run. So the folder is new, has a random name, sits in Windows' own Temp
# folder (from Windows, not from a variable) and gets Administrators and SYSTEM as its only entries in the call that creates it.
# Users may add entries to Windows' Temp folder but not rename, delete or re-permission another account's: that is checked first.
$admins = 'S-1-5-32-544'
$system = 'S-1-5-18'
# Administrators, SYSTEM, TrustedInstaller, as in acl.py.
$trusted = @($admins, $system, 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')
# DeleteChild, Delete, WRITE_DAC, WRITE_OWNER, GENERIC_ALL: what lets an account swap or re-permission a child.
$replaceMask = 0x100D0040
function New-DownloadFolder {
    $parent = New-Object IO.DirectoryInfo ([IO.Path]::Combine([Environment]::GetFolderPath('Windows'), 'Temp'))
    # Read again, as acl.py does, so the attributes are from now.
    $parent.Refresh()
    if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "$($parent.FullName) is a reparse point" }
    $acl = $parent.GetAccessControl()
    if ($trusted -notcontains $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value) { throw "$($parent.FullName) has another owner" }
    foreach ($a in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if ($a.AccessControlType -ne 'Allow' -or $trusted -contains $a.IdentityReference.Value) { continue }
        # An inherit-only entry does not apply to the folder itself, and the new folder inherits nothing.
        if ($a.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) { continue }
        $rights = [BitConverter]::ToUInt32([BitConverter]::GetBytes([int32]$a.FileSystemRights), 0)
        if ($rights -band $replaceMask) { throw "$($parent.FullName) lets $($a.IdentityReference.Value) replace what it holds" }
    }
    $s = New-Object Security.AccessControl.DirectorySecurity
    $s.SetOwner((New-Object Security.Principal.SecurityIdentifier $admins))
    $s.SetAccessRuleProtection($true, $false)
    foreach ($sid in $admins, $system) {
        $s.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule (New-Object Security.Principal.SecurityIdentifier $sid),
            'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow'))
    }
    $d = New-Object IO.DirectoryInfo ([IO.Path]::Combine($parent.FullName, 'ecosystem-filing-' + [guid]::NewGuid().ToString('N')))
    if ($d.Exists) { throw "$($d.FullName) already exists" }
    $d.Create($s)
    $script:folder = $d.FullName
    # Create returns a folder that already exists as it is, so the result is checked: owned by Administrators, inheriting nothing,
    # and no entry but the two above.
    $d.Refresh()
    $acl = $d.GetAccessControl()
    $others = @($acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]) |
        Where-Object { @($admins, $system) -notcontains $_.IdentityReference.Value })
    if (($d.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $others.Count -or -not $acl.AreAccessRulesProtected -or
        $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $admins) { throw "$($d.FullName) is not admin-only" }
    return $d.FullName
}

function Exit-Bootstrap([int]$code) {
    if ($script:job) { try { [Filing.KitJob]::Close($script:job) } catch { } }
    if ($script:folder) {
        try { [IO.Directory]::Delete($script:folder, $true) } catch { Write-Output "Could not delete $($script:folder)." }
    }
    exit $code
}

$script:folder = $null
try {
    $Work = New-DownloadFolder
} catch {
    Write-Output "No admin-only download folder could be made: $($_.Exception.GetBaseException().Message)"
    Exit-Bootstrap 45
}
# From here on the folder exists. A terminating error (Get-FileHash, or Start-Process refused by application control) ends in
# the catch below, which deletes the folder like every other exit; exit itself passes through a catch.
try {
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
        Exit-Bootstrap 41
    }

    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($size -ne [int64]$pin.size -or $hash -ne $pin.sha256) {
        Write-Output "The download does not match the pin (size $size, sha256 $hash)."
        Exit-Bootstrap 42
    }

    Write-Output "Installing Python $($pin.version) for all users"
    # A Job object holds the installer and every process it starts (ecosystem#159); when Windows gives none, the installer runs as before.
    $job = $null
    try { $job = [Filing.KitJob]::Create() } catch {
        Write-Output "A job object could not be made: $($_.Exception.GetBaseException().Message -replace '[\r\n]+', ' '); a stalled installer is ended with taskkill instead."
    }
    $installerArguments = '/quiet InstallAllUsers=1 PrependPath=0 Include_test=0 Include_launcher=1 Shortcuts=0'
    if ($job) { $p = [Diagnostics.Process]::GetProcessById([Filing.KitJob]::Start($job, $exe, $installerArguments)) }
    else { $p = Start-Process -FilePath $exe -ArgumentList @('/quiet', 'InstallAllUsers=1', 'PrependPath=0', 'Include_test=0', 'Include_launcher=1', 'Shortcuts=0') -PassThru }
    # Bounded like every other external call of the kit (INST-REQ-109): a stalled installer is ended with its whole process tree. The
    # installer runs inside the Job object, and at the time-out the job is ended, which ends the installer and every process it started,
    # those that started after the time-out included (ecosystem#159); without a job, the taskkill path runs.
    if (-not $p.WaitForExit($TimeoutSeconds * 1000)) {
        $tree = $false
        if ($job) {
            # TerminateJobObject ends every member of the job. The job gets 30 s to be empty, polled every 100 ms (a process leaves its job
            # when it exits), and the installer 30 s more, below, as the taskkill and the installer do without a job.
            try {
                [Filing.KitJob]::Terminate($job)
                $wait = [Diagnostics.Stopwatch]::StartNew()
                while ($wait.ElapsedMilliseconds -lt 30000 -and [Filing.KitJob]::Count($job) -gt 0) { Start-Sleep -Milliseconds 100 }
                $tree = [Filing.KitJob]::Count($job) -eq 0
            } catch { Write-Output "The job of the Python installer could not be ended: $($_.Exception.GetBaseException().Message)" }
        } else {
            # The System folder from Windows itself, not the SystemRoot variable, which the user who starts the elevated kit can set.
            # taskkill has a limit too (ecosystem#145) and is started as a process, not with &: under 'Stop', a line it writes to stderr
            # (a process of the tree that ended first) would end in the catch below with exit 43, not 44.
            $psi = New-Object Diagnostics.ProcessStartInfo (Join-Path ([Environment]::SystemDirectory) 'taskkill.exe'), "/PID $($p.Id) /T /F"
            $psi.UseShellExecute = $false
            $psi.CreateNoWindow = $true
            try {
                $kill = [Diagnostics.Process]::Start($psi)
                if ($kill.WaitForExit(30000)) {
                    $tree = $kill.ExitCode -eq 0
                    if (-not $tree) { Write-Output "taskkill ended with $($kill.ExitCode)." }
                } else {
                    Write-Output 'taskkill did not finish within 30 s.'
                    try { $kill.Kill() } catch { }
                }
            } catch { Write-Output "taskkill could not be run: $($_.Exception.GetBaseException().Message)" }
            # Ending taskkill does not end the installer. So unless taskkill ended the whole tree, the installer itself is ended, as in
            # run.py's _kill_tree, and either way it is waited for, with a limit. It counts as ended only after a taskkill of its whole tree
            # that succeeded; otherwise it, or a process it started, may still be running, and the kit says so (exit 46).
            if (-not $tree) {
                try { if (-not $p.HasExited) { $p.Kill() } } catch { Write-Output "The Python installer could not be ended: $($_.Exception.GetBaseException().Message)" }
            }
        }
        # Either way the installer is waited for, with a limit. It counts as ended only when its whole tree was ended: by the job, which
        # then has no process left, or by a taskkill that succeeded; otherwise it, or a process it started, may still be running, and the
        # kit says so (exit 46).
        $ended = $false
        try { $ended = $p.WaitForExit(30000) } catch { }
        if (-not ($tree -and $ended)) {
            Write-Output "The Python installer did not finish within $TimeoutSeconds s and could not be ended for certain: it, or a process it started, may still be running."
            Exit-Bootstrap 46
        }
        Write-Output "The Python installer did not finish within $TimeoutSeconds s and was ended."
        Exit-Bootstrap 44
    }
    # A Process found by its pid cannot give the exit code of a process it did not start itself (measured in Windows PowerShell 5.1: it
    # gives nothing), so inside the job the helper reads it from the handle it keeps of the installer.
    $exitCode = if ($job) { [Filing.KitJob]::ExitCode($p.Id) } else { $p.ExitCode }
    if ($exitCode -ne 0 -and $exitCode -ne 3010) {
        Write-Output "The Python installer ended with $exitCode."
        Exit-Bootstrap 43
    }
    Exit-Bootstrap 0
} catch {
    Write-Output "The Python installer could not be checked or started: $($_.Exception.GetBaseException().Message)"
    Exit-Bootstrap 43
}
