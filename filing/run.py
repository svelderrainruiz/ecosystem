"""Bounded, non-interactive external calls for the filing kit (ecosystem#106).

Every call has a timeout, gets no standard input and writes its output to files, not pipes: a child that leaves a grandchild holding
the output open (VIPM can hang after GUI use) cannot block the kit past its timeout. On a timeout the whole process tree is ended.
"""
import ntpath
import os
import subprocess
import tempfile
from dataclasses import dataclass

from .detect import known_folders

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
KILL_TIMEOUT = 30
# Variables that make a child load or run code the user chose, so it would run as administrator (INST-REQ-124): .NET Framework and
# .NET profilers (MITRE ATT&CK T1574.012), runtime settings and startup hooks, Python's and Node's, OpenSSL's (the file OPENSSL_CONF
# names can load any DLL, at `import hashlib` even under `python -E`), PowerShell's module path (a PowerShell child gets the System
# folder's instead) and Git's. Windows variable names ignore case.
DENIED_PREFIXES = ("COR_", "CORECLR_", "COMPLUS_", "DOTNET_", "PYTHON", "GIT_", "GCM_", "OPENSSL_")
DENIED_NAMES = ("PSMODULEPATH", "NODE_OPTIONS", "SSH_ASKPASS", "SSLKEYLOGFILE")


@dataclass(frozen=True)
class Result:
    """One call's outcome. `exit_code` is None when the program is missing, could not start or timed out."""
    exit_code: object = None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    missing: bool = False
    error: str = ""

    @property
    def ok(self):
        return self.exit_code == 0 and not self.timed_out


def child_env(extra=None, base=None):
    """The caller's environment without any denied variable, plus `extra`; VIPM_NONINTERACTIVE=1 is always set, so VIPM never waits
    for a dialog."""
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not k.upper().startswith(DENIED_PREFIXES) and k.upper() not in DENIED_NAMES}
    env.update(extra or {})
    env["VIPM_NONINTERACTIVE"] = "1"
    return env


def _kill_tree(proc, windows=None):
    if os.name == "nt" if windows is None else windows:
        try:
            # From the System folder Windows reports, not by name: the helper runs elevated with $INSTDIR as its current folder.
            taskkill = ntpath.join(known_folders()["System"], "taskkill.exe")
            subprocess.run([taskkill, "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, env=child_env(), timeout=KILL_TIMEOUT, creationflags=NO_WINDOW, check=False)
        except (OSError, KeyError, subprocess.TimeoutExpired):
            pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(KILL_TIMEOUT)
    except subprocess.TimeoutExpired:
        pass


def _read(f):
    f.seek(0)
    return f.read().decode("utf-8", errors="replace")


def run_bounded(argv, timeout, env=None, cwd=None):
    """Run argv with no console input and return a Result within about `timeout` seconds (plus the time to end the tree). An OSError
    of the helper's own temporary folder or files is returned as Result(error=...) too, as one of Popen is (ecosystem#207)."""
    try:
        with tempfile.TemporaryDirectory(prefix="filing-run-", ignore_cleanup_errors=True) as tmp:
            with open(os.path.join(tmp, "out"), "w+b") as out, open(os.path.join(tmp, "err"), "w+b") as err:
                try:
                    proc = subprocess.Popen(list(argv), stdin=subprocess.DEVNULL, stdout=out, stderr=err, env=env, cwd=cwd,
                                            creationflags=NO_WINDOW)
                except FileNotFoundError:
                    return Result(missing=True)
                except OSError as e:
                    return Result(error=type(e).__name__)
                try:
                    code = proc.wait(timeout)
                except subprocess.TimeoutExpired:
                    _kill_tree(proc)
                    return Result(timed_out=True, stdout=_read(out), stderr=_read(err))
                return Result(exit_code=code, stdout=_read(out), stderr=_read(err))
    except OSError as e:
        return Result(error=type(e).__name__)
