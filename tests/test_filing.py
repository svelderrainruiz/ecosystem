"""The filing kit (ecosystem#106, INST-REQ-109 to INST-REQ-124): detection through a fake registry and a fake runner, the receipt,
filing.json, the machine inventory SBOM and its redaction, the idempotent rerun and the refusal path. Host-free: nothing here runs
VIPM, LabVIEW, the kit's installer or Git, and nothing is downloaded from the network (one test serves TLS on 127.0.0.1)."""
import contextlib
import csv
import functools
import hashlib
import http.client
import io
import json
import operator
import os
import re
import shutil
import socket
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import types
import unittest
import zlib
from pathlib import Path
from unittest import mock
from filing import __main__ as cli, acl, detect, provision, sbom
from filing.run import Result, child_env, run_bounded

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "filing"
PINS = provision.load_pins(PKG / "pins.json")

LV_KEY = "SOFTWARE\\National Instruments\\LabVIEW"
LV_DIR = "C:\\Program Files\\National Instruments\\LabVIEW 2026\\"
CLI = "C:\\Program Files (x86)\\National Instruments\\Shared\\LabVIEW CLI\\LabVIEWCLI.exe"
KIT = "C:\\Program Files\\VITechnologies\\ecosystem-filing\\filing"
VI = KIT + "\\probe\\activation-probe.vi"
# The target's LabVIEW.ini once VI Server TCP/IP is on with the default port, as LabVIEW writes it (ecosystem#187).
LV_INI = b"[LabVIEW]\r\nserver.tcp.enabled=True\r\n"
# The target LabVIEW.exe as a process image, and another LabVIEW version's, which is never the target (ecosystem#183).
LV_EXE = LV_DIR + "LabVIEW.exe"
LV_2025 = "C:\\Program Files\\National Instruments\\LabVIEW 2025\\LabVIEW.exe"
CLOSE = [CLI, "-OperationName", "CloseLabVIEW", "-LabVIEWPath", LV_EXE, "-PortNumber", "3363"]
# The LabVIEW CLI's answer when it could not connect to LabVIEW in time (ecosystem#183).
NOT_CONNECTED = Result(exit_code=1, stdout="Error code : -350000\nError message : No connection established with application.\n")
VIPM = "C:\\Program Files\\JKI\\VI Package Manager\\support\\vipm.exe"
CODE_DIR = "C:\\Program Files\\Microsoft VS Code\\"
CODE = CODE_DIR + "bin\\code.cmd"
NODE = "C:\\Program Files\\nodejs\\node.exe"
PY = "C:\\Program Files\\Python314\\python.exe"
GIT = "C:\\Program Files\\Git\\cmd\\git.exe"
ENV = {"ProgramW6432": "C:\\Program Files", "ProgramFiles": "C:\\Program Files", "ProgramFiles(x86)": "C:\\Program Files (x86)",
       "SystemRoot": "C:\\Windows", "USERNAME": "jdoe"}
FOLDERS = {"System": "C:\\Windows\\System32", "ProgramFiles": "C:\\Program Files", "ProgramFilesX86": "C:\\Program Files (x86)",
           "ProgramData": "C:\\ProgramData"}
# A folder the user who starts the elevated kit controls, set as every variable that could name a machine folder.
PLANTED = "C:\\Users\\alice\\planted"
PLANTED_ENV = {"ProgramW6432": PLANTED, "ProgramFiles": PLANTED, "ProgramFiles(x86)": PLANTED, "SystemRoot": PLANTED,
               "windir": PLANTED, "ProgramData": PLANTED}
PRO = json.dumps({"version": "2026.1.0", "cli_version": "1.4.0", "installation_id": "5f2c-INSTALLATION-ID-a91e",
                  "edition": "Professional", "valid_activation_code": True, "valid_through": "Perpetual"})
COMMUNITY_TEXT = "error: The '--json' option requires VIPM Professional Edition. Use --help for details."
UNINSTALL = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall"
PROFILES = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList"


def registry(over=None):
    """A machine with LabVIEW 2026 Q3 64-bit, VS Code, Node 24, Python 3.14, two user profiles and a few installed programs."""
    keys = {
        (64, f"{LV_KEY}\\26.0"): {"Version": "26.3.3", "VersionString": "2026 Q3 Patch 3", "Path": LV_DIR, "Type": "Eval",
                                  "SerialNo": "M12X34567", "RegisteredOwner": "Jane Doe", "RegisteredOrganization": "Acme"},
        (32, f"{LV_KEY}\\24.0"): {"Version": "24.3.1", "VersionString": "2024 Q3", "Path": "C:\\x86\\LabVIEW 2024\\",
                                  "SerialNo": "M99X99999"},
        (64, detect.VSCODE_SYSTEM_KEY): {"InstallLocation": CODE_DIR, "DisplayVersion": "1.150.0"},
        (64, detect.NODE_KEY): {"InstallPath": "C:\\Program Files\\nodejs\\"},
        (64, f"{detect.PYTHON_CORE}\\3.14\\InstallPath"): {"": "C:\\Program Files\\Python314\\", "ExecutablePath": PY},
        (64, f"{PROFILES}\\S-1-5-18"): {"ProfileImagePath": "%systemroot%\\system32\\config\\systemprofile"},
        (64, f"{PROFILES}\\S-1-5-21-1-1001"): {"ProfileImagePath": "C:\\Users\\jdoe"},
        (64, f"{PROFILES}\\S-1-5-21-1-1002"): {"ProfileImagePath": "C:\\Users\\mrossi"},
        (64, f"{UNINSTALL}\\Git_is1"): {"DisplayName": "Git", "DisplayVersion": "2.53.0", "Publisher": "The Git Development Community",
                                        "InstallLocation": "C:\\Program Files\\Git\\"},
        (64, f"{UNINSTALL}\\{{NI}}"): {"DisplayName": "NI LabVIEW 2026 Q3 (64-bit)", "DisplayVersion": "26.3.3",
                                       "Publisher": "NI", "SerialNumber": "M12X34567"},
        (64, f"{UNINSTALL}\\Tool"): {"DisplayName": "Tool for jdoe", "DisplayVersion": "1.0", "Publisher": "Mario Rossi (mrossi)",
                                     "InstallLocation": "C:\\Users\\jdoe\\AppData\\Local\\Tool"},
        (64, f"{UNINSTALL}\\Keyed"): {"DisplayName": "Keyed App ABCDE-12345-FGHIJ-67890", "DisplayVersion": "2.0 build X7K9Q2M4P8R1"},
        (64, f"{UNINSTALL}\\Pathy"): {"DisplayName": "Viewer (C:\\Users\\jdoe\\Viewer)", "Publisher": "Acme"},
        (64, f"{UNINSTALL}\\Hidden"): {"DisplayName": "Runtime part", "SystemComponent": 1},
        (64, f"{UNINSTALL}\\KB1"): {"DisplayName": "Update for X", "ParentKeyName": "X"},
        (64, f"{UNINSTALL}\\NoName"): {"Publisher": "Nobody"},
        (32, f"{UNINSTALL}\\Git_is1"): {"DisplayName": "Git", "DisplayVersion": "2.53.0", "Publisher": "The Git Development Community"},
        (32, f"{UNINSTALL}\\Old"): {"DisplayName": "Old  32-bit\tTool", "DisplayVersion": "0.9", "Publisher": "Acme"},
    }
    keys.update(over or {})
    return Registry({k: v for k, v in keys.items() if v is not None})


class Registry:
    """Fake HKLM: {(view, path): values}. Subkeys are derived from the paths; a missing key reads as None or []."""

    def __init__(self, keys):
        self.keys = keys
        self.read = []

    def values(self, path, view=64):
        self.read.append(path)
        for (v, p), vals in self.keys.items():
            if v == view and p.casefold() == path.casefold():
                return dict(vals)
        return None

    def subkeys(self, path, view=64):
        prefix = path.casefold() + "\\"
        names = []
        for (v, p) in self.keys:
            if v == view and p.casefold().startswith(prefix):
                name = p[len(prefix):].split("\\")[0]
                if name not in names:
                    names.append(name)
        return names


class Runner:
    """Fake bounded runner: rules map a test on argv to a Result (or a callable giving one). Records every call and its env."""

    def __init__(self, rules):
        self.rules = rules
        self.calls = []

    def __call__(self, argv, timeout, env=None, cwd=None):
        self.calls.append((list(argv), timeout, env))
        for match, result in self.rules:
            if match(argv):
                return result(argv) if callable(result) else result
        return Result(missing=True)


def ok(out=""):
    return Result(exit_code=0, stdout=out)


def has(*words):
    return lambda argv: all(w in argv for w in words)


def exe(path):
    return lambda argv: argv[0] == path


def secure_by_mkdir(run, path, environ, folders):
    """acl.secure_dir's verdicts without Windows: a link or junction in place is refused as reparse-point without being followed;
    otherwise it makes the folder and any missing parent, accepts one that is already a folder, and refuses (error) when something
    else is in its place."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        st = None
    if st is not None and (stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        return "reparse-point"
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return "error"
    return None if os.path.isdir(path) else "error"


class World:
    """A fake machine with a real ProgramData folder. Every external program answers like the laptop's (VIPM Pro, LabVIEW active)."""

    def __init__(self, test, reg=None, vipm=ok(PRO), probe=ok("Operation output:\n42\n"), files=None, git=True):
        self.tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / "ProgramData" / "VITechnologies" / "ecosystem"
        self.files = set(files if files is not None else (VIPM, LV_DIR + "LabVIEW.exe", CLI, VI, CODE, NODE, PY, GIT))
        if not git:
            self.files.discard(GIT)
        self.heads = {}
        self.dirty = set()
        self.untracked = set()
        rules = [
            (exe(VIPM), vipm),
            (has("CloseLabVIEW"), lambda a: self.close),
            (exe(CLI), probe),
            (exe(NODE), ok("v24.24.0\n")),
            (exe(PY), ok("Python 3.14.4\n")),
            (has("clone"), self._clone),
            (has("remote", "get-url"), lambda a: ok(self._copy(a)["url"] + "\n")),
            (has("status", "--porcelain"), lambda a: ok(" M x.vi\n" if Path(self._path(a)).name in self.dirty else
                                                         "?? extra.vi\n" if Path(self._path(a)).name in self.untracked
                                                         and "--untracked-files=no" not in a else "")),
            (has("rev-parse", "HEAD"), lambda a: ok(self.heads.get(self._path(a), "0" * 40) + "\n")),
            (has("fetch"), ok()),
            (has("checkout"), self._checkout),
            (has("--version"), ok("git version 2.53.0.windows.1\n")),
        ]
        self.run = Runner(rules)
        self.reg = reg or registry()
        self.accounts = {}
        self.ini = LV_INI
        # The process lists the probe reads in turn, the last one repeated; CloseLabVIEW answers close.
        self.images, self.listed, self.slept, self.close = [[]], 0, [], ok()
        self.m = provision.Machine(run=self.run, registry=self.reg, exists=self.files.__contains__, environ=dict(ENV),
                                   folders=dict(FOLDERS), fetch=self._fetch, verify=self._verify, trust=self._trust,
                                   secure=self._secure, account_name=self.accounts.get, kit=KIT, read_head=self._read_head,
                                   processes=self._processes, sleep=self.slept.append)
        self.fetched = []
        self.fetched_to = []
        self.verified = []
        self.changed = None
        self.vi_problem = None
        self.untrusted = {}
        self.secured = []
        self.unsecurable = {}
        self.acl_folders = []
        self.secure_ok = True
        self.checkout_fails = False

    def _trust(self, run, path, recursive, environ, folders):
        self.trust_checks = getattr(self, "trust_checks", []) + [(path, recursive)]
        self.acl_folders.append(folders)
        name = Path(path).name if Path(path).name != ".git" else Path(path).parent.name
        return self.untrusted.get(name)

    def _secure(self, run, path, environ, folders):
        self.secured.append(path)
        self.acl_folders.append(folders)
        if not self.secure_ok:
            return "owner"
        if Path(path).name in self.unsecurable:
            return self.unsecurable[Path(path).name]
        return secure_by_mkdir(run, path, environ, folders)

    def _path(self, argv):
        return argv[argv.index("-C") + 1]

    def _copy(self, argv):
        name = Path(self._path(argv)).name
        return next(c for c in PINS["pluginsCopies"] if c["name"] == name)

    def _clone(self, argv):
        os.makedirs(os.path.join(argv[-1], ".git"))
        return ok()

    def _checkout(self, argv):
        if self.checkout_fails or Path(self._path(argv), ".git", "index.lock").exists():
            return Result(exit_code=1)
        self.heads[self._path(argv)] = argv[-1]
        Path(self._path(argv), ".git").mkdir(exist_ok=True)
        Path(self._path(argv), ".git", "index").write_bytes(b"DIRC")
        return ok()

    def _fetch(self, pin, dest):
        self.fetched.append(pin["url"])
        self.fetched_to.append(dest)
        return dest

    def _verify(self, path, pin):
        if path == VI:
            return self.vi_problem
        self.verified.append(path)
        return self.changed

    def _read_head(self, path, size):
        if path != LV_DIR + "LabVIEW.ini":
            raise FileNotFoundError(path)
        return self.ini[:size]

    def _processes(self):
        self.listed += 1
        images = self.images[min(self.listed, len(self.images)) - 1]
        return None if images is None else set(images)

    def setup(self, **kw):
        out = io.StringIO()
        code = provision.setup(self.m, PINS, str(self.data), "0.1.0", log=lambda s: out.write(s + "\n"), **kw)
        return code, out.getvalue()

    def read(self, rel):
        return json.loads((self.data / rel).read_text(encoding="utf-8"))

    def snapshot(self):
        return {str(p.relative_to(self.data)): (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(self.data.rglob("*.json"))}


class BoundedRunner(unittest.TestCase):
    """INST-REQ-109: every external call is bounded, gets no input and runs with VIPM_NONINTERACTIVE=1."""

    def test_a_hanging_child_is_ended_at_its_timeout(self):
        start = time.monotonic()
        r = run_bounded([sys.executable, "-c", "import sys, time; print('started', flush=True); time.sleep(60)"], 2)
        self.assertTrue(r.timed_out)
        self.assertIsNone(r.exit_code)
        self.assertFalse(r.ok)
        self.assertLess(time.monotonic() - start, 40)

    def test_the_child_gets_no_input_and_the_non_interactive_flag(self):
        code = "import os, sys; print(os.environ.get('VIPM_NONINTERACTIVE')); print(repr(sys.stdin.read()))"
        r = run_bounded([sys.executable, "-c", code], 60, env=child_env({"VIPM_NONINTERACTIVE": "0"}, base=dict(os.environ)))
        self.assertEqual((r.exit_code, r.stdout.split()), (0, ["1", "''"]))

    def test_a_missing_program_is_reported_not_raised(self):
        r = run_bounded([str(ROOT / "no-such-program-here.exe")], 5)
        self.assertTrue(r.missing)
        self.assertFalse(r.ok)

    def test_an_os_error_of_the_helper_s_own_temporary_folder_is_returned_not_raised(self):
        # ecosystem#207: a full disk or an unwritable TEMP is the call's outcome, like a Popen that cannot start.
        from filing import run
        with mock.patch.object(run.tempfile, "TemporaryDirectory", side_effect=OSError("disk full")):
            r = run_bounded(["cmd", "/c", "echo"], 5)
        self.assertEqual((r.error, r.missing, r.timed_out, r.exit_code, r.ok), ("OSError", False, False, None, False))

    def test_a_time_out_ends_the_tree_with_taskkill_from_the_system_folder_windows_reports(self):
        from filing import run
        for folders, expected in ((lambda: FOLDERS, [["C:\\Windows\\System32\\taskkill.exe", "/T", "/F", "/PID", "4321"]]),
                                  (mock.Mock(side_effect=OSError("not reported")), [])):
            calls, proc = [], mock.Mock(pid=4321)
            with mock.patch.object(run, "known_folders", folders), \
                    mock.patch.object(run.subprocess, "run", lambda argv, **kw: calls.append(argv)):
                run._kill_tree(proc, windows=True)
            self.assertEqual(calls, expected, "never taskkill by name: the elevated helper's current folder is $INSTDIR")
            proc.kill.assert_called_once_with()

    def test_every_detection_call_carries_the_flag_and_a_timeout(self):
        w = World(self)
        w.setup()
        self.assertTrue(w.run.calls)
        for argv, timeout, env in w.run.calls:
            self.assertEqual(env["VIPM_NONINTERACTIVE"], "1", argv)
            self.assertTrue(isinstance(timeout, (int, float)) and 0 < timeout <= 1800, argv)
        vipm = [c for c in w.run.calls if c[0][0] == VIPM]
        self.assertEqual([(c[0][1:], c[1]) for c in vipm], [(["--json", "about"], PINS["vipm"]["timeoutSeconds"])])


# Variables the user who starts the elevated kit could set, each making a child load or run code from a folder they control.
DENIED_ENV = {"COR_ENABLE_PROFILING": "1", "cor_profiler": "{11111111-2222-3333-4444-555555555555}",
              "COR_PROFILER_PATH_64": "C:\\Users\\Public\\p.dll", "CORECLR_ENABLE_PROFILING": "1",
              "COMPlus_InstallRoot": "C:\\Users\\Public\\clr", "DOTNET_STARTUP_HOOKS": "C:\\Users\\Public\\h.dll",
              "PYTHONPATH": "C:\\Users\\Public\\py", "PSModulePath": "C:\\Users\\Public\\mods",
              "node_options": "--require C:\\Users\\Public\\n.js", "GIT_DIR": "C:\\Users\\Public\\g", "GCM_TRACE": "C:\\Users\\Public\\t",
              "SSH_ASKPASS": "C:\\Users\\Public\\a.exe", "SSLKEYLOGFILE": "C:\\Users\\Public\\k.log",
              "OPENSSL_CONF": "C:\\Users\\Public\\o.cnf", "openssl_modules": "C:\\Users\\Public\\m"}
KEPT_ENV = {"CORX": "1", "MYPYTHON": "1", "NODE_OPTIONS_X": "1", "MY_OPENSSL_CONF": "1", "KEEP_ME": "C:\\Users\\Public"}
# Names longer than NSIS_MAX_STRLEN (1024): the installer removes or keeps each whole.
DENIED_ENV["COR_" + "L" * 2000] = "1"
KEPT_ENV["KEEP_" + "K" * 2000] = "kept"
PS_MODULES = "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\Modules"


def _makensis():
    found = shutil.which("makensis") or "C:\\Program Files (x86)\\NSIS\\makensis.exe"
    return found if os.name == "nt" and os.path.isfile(found) else None


def _link_folder(target, link):
    """A link to the folder target that needs no privilege: a junction on Windows, a symbolic link elsewhere."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


class ChildEnvironment(unittest.TestCase):
    """INST-REQ-124: no child of the elevated kit inherits a variable that makes it load or run code the user chose, and a PowerShell
    child searches only Windows PowerShell's own module folders."""

    def assert_clean(self, env, where):
        denied = {k.upper() for k in DENIED_ENV}
        self.assertEqual([k for k in env if k.upper() in denied and not (k.upper() == "PSMODULEPATH" and env[k] == PS_MODULES)], [],
                         where)
        self.assertEqual({k: env.get(k) for k in KEPT_ENV}, KEPT_ENV, where)
        self.assertEqual(env["VIPM_NONINTERACTIVE"], "1", where)

    def test_every_child_of_the_helper_gets_the_environment_without_a_denied_variable(self):
        # VS Code and Node are missing, so the downloaded VS Code installer and msiexec run too.
        w = World(self, reg=registry({(64, detect.VSCODE_SYSTEM_KEY): None, (64, detect.NODE_KEY): None}),
                  files={VIPM, LV_DIR + "LabVIEW.exe", CLI, VI, PY, GIT})

        def installs(key, values, path):
            def install(argv):
                w.reg.keys[(64, key)] = values
                w.files.add(path)
                return ok()
            return install

        w.run.rules[:0] = [(lambda a: a[0].endswith("VSCodeSetup-x64.exe"),
                            installs(detect.VSCODE_SYSTEM_KEY, {"InstallLocation": CODE_DIR, "DisplayVersion": "1.150.0"}, CODE)),
                           (has("/i"), installs(detect.NODE_KEY, {"InstallPath": "C:\\Program Files\\nodejs\\"}, NODE))]
        w.m.environ.update(DENIED_ENV, **KEPT_ENV)
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        programs = {c[0][0] for c in w.run.calls}
        self.assertLessEqual({VIPM, CLI, NODE, PY, GIT, FOLDERS["System"] + "\\msiexec.exe"}, programs)
        self.assertTrue(any(p.endswith("VSCodeSetup-x64.exe") for p in programs), programs)
        for argv, _, env in w.run.calls:
            self.assert_clean(env, argv)
            self.assertNotIn("PSModulePath", env, argv)

    def test_the_acl_scripts_search_only_windows_powershell_s_module_folders(self):
        environ = dict(ENV, **DENIED_ENV, **KEPT_ENV)
        for check in (lambda run: acl.trust_problem(run, "C:\\D\\x", True, environ, FOLDERS),
                      lambda run: acl.secure_dir(run, "C:\\ProgramData\\VITechnologies\\ecosystem", environ, FOLDERS)):
            run = Runner([(lambda a: True, ok("trusted\n"))])
            check(run)
            env = run.calls[0][2]
            self.assert_clean(env, run.calls[0][0])
            self.assertEqual(env["PSModulePath"], PS_MODULES)

    def test_taskkill_gets_the_same_environment(self):
        from filing import run
        seen = []
        with mock.patch.dict(os.environ, dict(DENIED_ENV, **KEPT_ENV)), mock.patch.object(run, "known_folders", lambda: FOLDERS), \
                mock.patch.object(run.subprocess, "run", lambda argv, **kw: seen.append(kw["env"])):
            run._kill_tree(mock.Mock(pid=4321), windows=True)
        self.assert_clean(seen[0], "taskkill")

    @unittest.skipUnless(os.name == "nt", "runs Windows PowerShell")
    def test_a_module_planted_in_the_inherited_module_path_never_runs_in_an_acl_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            # New-Object, which the scripts call, is a Microsoft.PowerShell.Utility cmdlet that PowerShell loads on first use.
            mod = Path(tmp, "mods", "Microsoft.PowerShell.Utility")
            mod.mkdir(parents=True)
            marker = Path(tmp, "planted-ran.txt")
            (mod / "Microsoft.PowerShell.Utility.psm1").write_text(
                f"[IO.File]::WriteAllText('{marker}', 'ran')\n"
                "function New-Object { param([Parameter(Position=0)]$TypeName, [Parameter(Position=1)]$ArgumentList)\n"
                "  [Activator]::CreateInstance([type]$TypeName, [object[]]@($ArgumentList)) }\n", encoding="utf-8")
            folders = detect.known_folders()
            environ = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
            environ["PSModulePath"] = f"{mod.parent};{folders['System']}\\WindowsPowerShell\\v1.0\\Modules"
            self.assertIsNone(acl.trust_problem(run_bounded, folders["System"], environ=environ, folders=folders))
            self.assertFalse(marker.exists())

    def test_the_installer_removes_the_same_variables_before_its_first_child(self):
        from filing import run
        nsh = (PKG / "nsis" / "environment.nsh").read_text(encoding="utf-8")
        self.assertEqual(tuple(re.findall(r'!insertmacro _ENV_DENY_PREFIX "([^"]+)"', nsh)), run.DENIED_PREFIXES)
        self.assertEqual(tuple(re.findall(r'!insertmacro _ENV_DENY_NAME "([^"]+)"', nsh)), run.DENIED_NAMES)
        nsi = (PKG / "nsis" / "filing.nsi").read_text(encoding="utf-8")
        self.assertIn('!include "environment.nsh"', nsi)
        self.assertLess(nsi.index("Call CleanEnvironment"), nsi.index("nsExec::"))
        # A name the installer could not copy, and so could not remove, stops it before its first child.
        self.assertRegex(nsi, r"Call CleanEnvironment\r?\n\s+\$\{If\} \$\{Errors\}\r?\n\s+DetailPrint [^\r\n]+\r?\n\s+SetErrorLevel 5\r?\n\s+Abort ")
        # The kit is 32-bit, and the SysWOW64 PowerShell searches the user's Documents module folder first even with that PSModulePath:
        # the bootstrap starts with WOW64 file system redirection off, so $SYSDIR's powershell.exe is the 64-bit one.
        self.assertRegex(nsi, r"\$\{DisableX64FSRedirection\}\r?\n\s+nsExec::ExecToLog '\"\$SYSDIR\\WindowsPowerShell\\v1\.0\\powershell\.exe\""
                              r"[^\r\n]+\r?\n\s+\$\{EnableX64FSRedirection\}\r?\n")
        self.assertEqual((nsi.count("${DisableX64FSRedirection}"), nsi.count("${EnableX64FSRedirection}")), (1, 1))

    @unittest.skipUnless(_makensis(), "needs Windows and makensis")
    def test_the_installer_s_children_inherit_the_cleaned_environment(self):
        from filing import run
        with tempfile.TemporaryDirectory() as tmp:
            harness = Path(tmp, "harness.nsi")
            harness.write_text('Unicode true\nRequestExecutionLevel user\nSilentInstall silent\nOutFile "envprobe.exe"\n'
                               '!include "${ENV_NSH}"\nSection\n  Call CleanEnvironment\n'
                               '  nsExec::Exec \'"$SYSDIR\\cmd.exe" /c set > "$EXEDIR\\env.txt"\'\n  Pop $0\nSectionEnd\n',
                               encoding="utf-8")
            subprocess.run([_makensis(), "/V1", f"/DENV_NSH={PKG / 'nsis' / 'environment.nsh'}", str(harness)], cwd=tmp,
                           check=True, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
            # A value longer than NSIS_MAX_STRLEN comes before every denied variable: the walk must not lose its place.
            planted = dict(DENIED_ENV, **KEPT_ENV)
            env = {"AAA_LONG": "x" * 5000}
            env.update((k, v) for k, v in os.environ.items() if k.upper() not in {p.upper() for p in planted})
            env.update(planted)
            subprocess.run([str(Path(tmp, "envprobe.exe"))], env=env, cwd=tmp, check=True, timeout=120, stdin=subprocess.DEVNULL)
            seen = dict(line.split("=", 1) for line in Path(tmp, "env.txt").read_text(encoding="mbcs").splitlines() if "=" in line[1:])
        upper = {k.upper(): v for k, v in seen.items()}
        self.assertEqual(sorted(k for k in upper if k.startswith(run.DENIED_PREFIXES) or k in run.DENIED_NAMES), ["PSMODULEPATH"])
        self.assertEqual(sorted(k.upper() for k in DENIED_ENV if k.upper() in upper), ["PSMODULEPATH"])
        self.assertEqual(upper["PSMODULEPATH"].casefold(), (detect.known_folders()["System"] + "\\WindowsPowerShell\\v1.0\\Modules").casefold())
        self.assertEqual({k: seen.get(k) for k in KEPT_ENV}, KEPT_ENV)
        self.assertEqual(len(seen["AAA_LONG"]), 5000)

    @unittest.skipUnless(_makensis(), "needs Windows and makensis")
    def test_the_installer_reports_every_failure_to_clean_and_restores_what_it_used(self):
        nsh = (PKG / "nsis" / "environment.nsh").read_text(encoding="utf-8")
        # Each fault gives one call the result Windows returns when it fails. The error flag is set before the call: an earlier
        # instruction's error must not read as a failure to clean.
        faults = {"none": None,
                  "snapshot": ("System::Call 'kernel32::GetEnvironmentStringsW()p.R0'", "StrCpy $R0 0"),
                  "copy": ("System::Call 'kernel32::LocalAlloc(i 0, i R7)p.R7'", "StrCpy $R7 0"),
                  "removal": ("System::Call 'kernel32::SetEnvironmentVariableW(p R7, p 0)i.R4'", "StrCpy $R4 0"),
                  "PSModulePath": ("System::Call 'kernel32::SetEnvironmentVariableW(w \"PSModulePath\", "
                                   "w \"$SYSDIR\\WindowsPowerShell\\v1.0\\Modules\")i.R4'", "StrCpy $R4 0")}
        registers = [f"$R{i}" for i in range(9)]
        env = {k: v for k, v in os.environ.items() if k.upper() not in {p.upper() for p in DENIED_ENV}}
        env.update(DENIED_ENV)
        with tempfile.TemporaryDirectory() as tmp:
            for name, fault in faults.items():
                with self.subTest(fault=name):
                    if fault:
                        self.assertEqual(nsh.count(fault[0]), 1, fault[0])
                    Path(tmp, f"{name}.nsh").write_text(nsh.replace(*fault) if fault else nsh, encoding="utf-8")
                    # InitPluginsDir first, as in the kit: a plugin's first load, while $PLUGINSDIR is empty, clears the error flag,
                    # which would hide a CleanEnvironment that leaves an earlier error set.
                    Path(tmp, f"{name}.nsi").write_text(
                        f'Unicode true\nRequestExecutionLevel user\nSilentInstall silent\nOutFile "{name}.exe"\n!include "{name}.nsh"\n'
                        "Section\n" + "".join(f"  StrCpy {r} {r[1:].lower()}\n" for r in registers) +
                        '  InitPluginsDir\n  SetErrors\n  Push "sentinel"\n  Call CleanEnvironment\n  StrCpy $0 ok\n  IfErrors 0 +2\n    StrCpy $0 errors\n  Pop $1\n'
                        f'  FileOpen $2 "$EXEDIR\\{name}.txt" w\n  FileWrite $2 "$0|$1|{"|".join(registers)}"\n  FileClose $2\n'
                        "SectionEnd\n", encoding="utf-8")
                    subprocess.run([_makensis(), "/V1", f"{name}.nsi"], cwd=tmp, check=True, capture_output=True, timeout=120,
                                   stdin=subprocess.DEVNULL)
                    subprocess.run([str(Path(tmp, f"{name}.exe"))], env=env, cwd=tmp, check=True, timeout=120, stdin=subprocess.DEVNULL)
                    self.assertEqual(Path(tmp, f"{name}.txt").read_text(encoding="mbcs").split("|"),
                                     ["ok" if fault is None else "errors", "sentinel", *(r[1:].lower() for r in registers)])


class VipmDetection(unittest.TestCase):
    """INST-REQ-110: `vipm --json about` gives the edition and activation; Community, absent or a hang is not Pro."""

    def parse(self, result, found=VIPM):
        return detect.parse_vipm_about(found, result)

    def test_pro_activated(self):
        v = self.parse(ok(PRO))
        self.assertEqual((v["state"], v["pro"], v["edition"], v["activated"], v["version"]), ("pro", True, "Professional", True, "2026.1.0"))
        self.assertNotIn("INSTALLATION", json.dumps(v))

    def test_pro_without_a_valid_activation_is_not_pro(self):
        v = self.parse(ok(json.dumps({"edition": "Professional", "valid_activation_code": False})))
        self.assertEqual((v["state"], v["pro"]), ("pro-not-activated", False))

    def test_community_forced_by_the_environment_variable_exits_6(self):
        v = self.parse(Result(exit_code=6, stderr=COMMUNITY_TEXT))
        self.assertEqual((v["state"], v["pro"], v["edition"], v["present"]), ("community", False, "Community", True))

    def test_community_in_json(self):
        self.assertEqual(self.parse(ok(json.dumps({"edition": "Community"})))["state"], "community")

    def test_absent(self):
        self.assertEqual(self.parse(None, found=None)["state"], "absent")
        self.assertEqual(self.parse(Result(missing=True))["state"], "absent")
        self.assertFalse(self.parse(Result(missing=True))["present"])

    def test_a_hang_is_a_timeout_not_pro(self):
        v = self.parse(Result(timed_out=True, stdout='{"edition": "Profess'))
        self.assertEqual((v["state"], v["pro"], v["present"]), ("timeout", False, True))

    def test_garbage_or_an_unknown_failure_is_an_error(self):
        for r in (ok("not json"), ok("[]"), ok('{"edition": 3}'), Result(exit_code=1, stderr="crash")):
            self.assertEqual((self.parse(r)["state"], self.parse(r)["pro"]), ("error", False), r)

    def test_vipm_is_found_in_program_files_and_never_on_path(self):
        run = Runner([(exe(VIPM), ok(PRO))])
        v = detect.detect_vipm(run, child_env(base={}), FOLDERS, {VIPM}.__contains__, 60)
        self.assertEqual(v["state"], "pro")
        planted = "C:\\Users\\jdoe\\bin"
        on_path = {planted + "\\vipm.exe", planted + "\\git.exe", planted + "\\node.exe"}.__contains__
        absent = detect.detect_vipm(run, child_env(base=dict(ENV, PATH=planted)), FOLDERS, on_path, 60)
        self.assertEqual(absent["state"], "absent")
        self.assertEqual(len(run.calls), 1)
        self.assertIsNone(detect.find_git(FOLDERS, on_path))
        self.assertIsNone(detect.find_node(Registry({}), FOLDERS, on_path))
        self.assertEqual(detect.find_labview_cli(FOLDERS, {CLI}.__contains__), CLI)

    def test_no_program_the_elevated_setup_runs_comes_from_an_inherited_folder_variable(self):
        # Copilot on #115 (550b7d7): SystemRoot and the Program Files variables are the user's, so a planted tree could supply VIPM,
        # Git, Node, msiexec or the PowerShell that judges the ACLs. Only the folders Windows reports (Machine.folders) count.
        planted = {PLANTED + rel for rel in ("\\JKI\\VI Package Manager\\support\\vipm.exe", "\\Git\\cmd\\git.exe",
                                             "\\nodejs\\node.exe", "\\System32\\msiexec.exe",
                                             "\\National Instruments\\Shared\\LabVIEW CLI\\LabVIEWCLI.exe")}
        w = World(self, reg=registry({(64, detect.NODE_KEY): None}), files={LV_DIR + "LabVIEW.exe", VI, CODE, PY} | planted)
        w.m.environ.update(PLANTED_ENV)
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        ran = [c[0][0] for c in w.run.calls]
        self.assertFalse([p for p in ran if p.casefold().startswith(PLANTED.casefold())], ran)
        self.assertIn("C:\\Windows\\System32\\msiexec.exe", ran)
        self.assertEqual(w.read("receipts/detection.json")["vipm"]["state"], "absent")
        self.assertEqual(w.acl_folders, [FOLDERS] * len(w.acl_folders))
        self.assertTrue(w.acl_folders)

    @unittest.skipUnless(os.name == "nt", "the known-folder API is Windows only")
    def test_known_folders_come_from_windows_not_from_the_inherited_environment(self):
        code = "import json; from filing import detect; print(json.dumps(detect.known_folders()))"
        with tempfile.TemporaryDirectory() as planted:
            env = dict(os.environ, **{k: planted for k in PLANTED_ENV})
            r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            seen = json.loads(r.stdout)
            self.assertEqual(seen, detect.known_folders())
            self.assertEqual(sorted(seen), sorted(detect.KNOWN_FOLDERS))
            self.assertFalse([p for p in seen.values() if p.casefold().startswith(planted.casefold())], seen)

    @unittest.skipUnless(os.name == "nt", "LookupAccountSidW is Windows only")
    def test_the_account_name_of_a_sid_comes_from_windows(self):
        out = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=60).stdout
        account, sid = next(csv.reader([out.strip()]))
        self.assertEqual(detect.account_name(sid).casefold(), account.rpartition("\\")[2].casefold())
        self.assertIsNone(detect.account_name("S-1-5-21-1-2-3-424242"))
        self.assertIsNone(detect.account_name("not a SID"))

    def test_the_account_name_lookup_frees_the_sid_once_and_retries_a_short_buffer_once(self):
        """#131: account_name with fake advapi32 and kernel32, on any OS. The SID ConvertStringSidToSidW allocates is freed exactly once
        whatever LookupAccountSidW does, and ERROR_INSUFFICIENT_BUFFER (122) retries once with the sizes the lookup reported."""
        def fake(steps, converts=True):
            seen, error = {"lookups": [], "freed": []}, [0]

            def convert(sid, out):
                if converts:
                    out._obj.value = 4242
                return converts

            def lookup(system, psid, name, name_len, domain, domain_len, use):
                seen["lookups"].append((len(name), len(domain)))
                step = steps.pop(0)
                if isinstance(step, Exception):
                    raise step
                if isinstance(step, str):
                    name.value = step
                    return True
                error[0], name_len._obj.value, domain_len._obj.value = step
                return False

            def free(p):
                seen["freed"].append(p.value)
            dll = types.SimpleNamespace(ConvertStringSidToSidW=convert, LookupAccountSidW=lookup, LocalFree=free)
            return (dll, dll, lambda: error[0]), seen
        sid = "S-1-5-21-1-2-3-1001"
        for steps, want, lookups in (
            (["kwong"], "kwong", [(257, 257)]),
            ([(1332, 0, 0)], None, [(257, 257)]),
            ([(122, 300, 20), "kwong"], "kwong", [(257, 257), (301, 301)]),
            ([(122, 20, 300), "kwong"], "kwong", [(257, 257), (301, 301)]),
            ([(122, 20, 300), (122, 400, 400)], None, [(257, 257), (301, 301)]),
            ([(122, 300, 20), (1332, 0, 0)], None, [(257, 257), (301, 301)]),
            ([""], None, [(257, 257)]),
        ):
            winapi, seen = fake(list(steps))
            self.assertEqual(detect.account_name(sid, winapi), want, steps)
            self.assertEqual(seen, {"lookups": lookups, "freed": [4242]}, steps)
        winapi, seen = fake([OSError("the lookup raised")])
        with self.assertRaisesRegex(OSError, "the lookup raised"):
            detect.account_name(sid, winapi)
        self.assertEqual(seen["freed"], [4242])
        for bad_sid, converts in ((sid, False), (1001, True)):
            winapi, seen = fake(["kwong"], converts)
            self.assertIsNone(detect.account_name(bad_sid, winapi))
            self.assertEqual(seen, {"lookups": [], "freed": []})


class LabviewDetection(unittest.TestCase):
    """INST-REQ-111, 112: LabVIEW 2026 Q3 64-bit from the registry; activation only from the 20+22=42 probe."""

    def detect(self, reg, files=(LV_DIR + "LabVIEW.exe",)):
        return detect.detect_labview(reg, PINS["labview"], set(files).__contains__)

    def test_present_and_no_serial_or_owner_is_read_into_the_result(self):
        lv, path = self.detect(registry())
        self.assertEqual((lv["present"], lv["version"], lv["versionString"], lv["typeAdvisory"]), (True, "26.3.3", "2026 Q3 Patch 3", "Eval"))
        self.assertEqual(path, LV_DIR + "LabVIEW.exe")
        self.assertEqual([(i["key"], i["bitness"]) for i in lv["installed"]], [("26.0", "64-bit"), ("24.0", "32-bit")])
        text = json.dumps(lv)
        for secret in ("M12X34567", "M99X99999", "Jane Doe", "Acme", "Program Files"):
            self.assertNotIn(secret, text)

    def test_absent_other_release_32_bit_only_and_missing_exe(self):
        self.assertEqual(self.detect(Registry({}))[0]["reason"], "not-installed")
        q1 = registry({(64, f"{LV_KEY}\\26.0"): {"Version": "26.1.2", "Path": LV_DIR}})
        self.assertEqual(self.detect(q1)[0]["reason"], "other-release")
        only32 = Registry({(32, f"{LV_KEY}\\26.0"): {"Version": "26.3.3", "Path": LV_DIR}})
        self.assertEqual(self.detect(only32)[0]["reason"], "not-installed")
        q3_2025 = registry({(64, f"{LV_KEY}\\25.0"): {"Version": "25.3.6", "Path": LV_DIR}, (64, f"{LV_KEY}\\26.0"): None})
        self.assertEqual(self.detect(q3_2025)[0]["reason"], "not-installed")
        self.assertEqual(self.detect(registry(), files=())[0]["reason"], "labview-exe-missing")
        for reg in (Registry({}), q1, only32, q3_2025):
            self.assertFalse(self.detect(reg)[0]["present"])

    def probe(self, result, exe_=LV_EXE, cli_=CLI, files=(VI,), problem=None, ini=LV_INI, port=None, images=((),), close=ok(),
              close_timeout=None, clock=(0,)):
        """result answers RunVI, or a list answers its calls in turn, the last one repeated. ini is LabVIEW.ini's bytes, or the
        OSError reading it raises; port, when given, replaces the pinned probe port. images are the process lists the probe reads in
        turn (None: Windows did not list them), the last one repeated; close answers CloseLabVIEW, and close_timeout, when given,
        replaces the pinned closeTimeoutSeconds. clock is the times the probe's clock reads in turn, the last one repeated."""
        answers, times = list(result) if isinstance(result, list) else [result], list(clock)
        nxt = lambda items: items.pop(0) if len(items) > 1 else items[0]
        run, checked, self.read = Runner([(has("CloseLabVIEW"), close), (exe(CLI), lambda argv: nxt(answers))]), [], []
        verify = lambda path, pin: checked.append((path, pin)) or problem
        self.lists, self.slept = [], []

        def read_head(path, size):
            self.read.append(path)
            if isinstance(ini, OSError):
                raise ini
            return ini[:size]

        def processes():
            listed = images[min(len(self.lists), len(images) - 1)]
            self.lists.append(listed)
            return None if listed is None else set(listed)
        pin = dict(PINS["labview"]["probe"], portNumber=port) if port else PINS["labview"]["probe"]
        pin = dict(pin, closeTimeoutSeconds=close_timeout) if close_timeout else pin
        p = detect.probe_labview(run, {}, exe_, cli_, pin, KIT, set(files).__contains__, verify, read_head, processes,
                                 self.slept.append, lambda: nxt(times))
        self.checked = checked
        return p, run

    def test_probe_passes_only_on_exit_0_and_42(self):
        p, run = self.probe(ok("Operation output:\n42\n"))
        self.assertEqual(p["state"], "passed")
        argv = run.calls[0][0]
        self.assertEqual(argv[:5], [CLI, "-OperationName", "RunVI", "-VIPath", VI])
        self.assertEqual(argv[-2:], ["20", "22"])
        self.assertEqual(run.calls[0][1], PINS["labview"]["probe"]["timeoutSeconds"])
        self.assertEqual(self.checked, [(VI, PINS["labview"]["probe"]["vi"])])

    def test_probe_failures(self):
        cases = [("exit-code", Result(exit_code=1, stdout="42")), ("timeout", Result(timed_out=True))]
        cases += [("wrong-answer", ok(out)) for out in ("420 4.2 142", "-42\n", "42e3\n", "4.2\n", "Listening on port 42\n",
                                                         "Error 42: VI not found\n", "", "42\nRun failed: 7\n7\n")]
        cases += [("wrong-answer", Result(exit_code=0, stdout="no result", stderr="42"))]
        for reason, result in cases:
            p, _ = self.probe(result)
            self.assertEqual((p["state"], p["reason"]), ("failed", reason), result)

    def test_probe_answer_is_the_complete_number_on_a_line_of_its_own(self):
        for out, answer in (("42", 42), ("Operation output:\n 42.0 \r\n", 42), ("-42", -42), ("42e3", 42000), ("x 42", None)):
            self.assertEqual(detect.probe_answer(out), answer, out)

    def test_probe_not_run(self):
        self.assertEqual(self.probe(ok("42"), exe_=None)[0]["reason"], "labview-absent")
        self.assertEqual(self.probe(ok("42"), cli_=None)[0]["reason"], "labviewcli-missing")
        p, run = self.probe(ok("42"), files=())
        self.assertEqual((p["state"], p["reason"], run.calls, self.checked), ("not-run", "probe-vi-missing", [], []))

    def test_a_probe_vi_that_no_longer_matches_its_pin_is_never_run(self):
        for problem in ("size-mismatch", "sha256-mismatch", "missing"):
            p, run = self.probe(ok("42"), problem=problem)
            self.assertEqual((p["state"], p["reason"], run.calls), ("not-run", f"probe-vi-{problem}", []), problem)

    def test_labview_ini_beside_labview_exe_is_read_after_the_vi_checks(self):
        p, _ = self.probe(ok("42"))
        self.assertEqual((p["state"], self.read), ("passed", [LV_DIR + "LabVIEW.ini"]))
        for kw, reason in (({"exe_": None}, "labview-absent"), ({"cli_": None}, "labviewcli-missing"),
                           ({"files": ()}, "probe-vi-missing"), ({"problem": "size-mismatch"}, "probe-vi-size-mismatch")):
            p, _ = self.probe(ok("42"), ini=FileNotFoundError(), **kw)
            self.assertEqual((p["reason"], self.read), (reason, []), kw)

    def test_without_vi_server_tcp_ip_on_the_probe_port_the_cli_is_never_called(self):
        # ecosystem#187: then every RunVI fails with -350000, which looks like a slow start (ecosystem#183) but is a setting.
        # ecosystem#189: a ":" key line and a value with % are off and not unreadable, which pins delimiters=("=",) and
        # interpolation=None; with strict=False the last of a repeated key wins.
        off = (b"", b"[LabVIEW]\r\n", b"[LabVIEW]\r\nserver.tcp.port=3363\r\n", b"[LabVIEW]\r\nserver.tcp.enabled=False\r\n",
               b"[LabVIEW]\r\nserver.tcp.enabled=\r\n", b"[LabVIEW]\r\nserver.tcp.enabled\r\n", b'[LabVIEW]\r\nserver.tcp.enabled="True"\r\n',
               b"[LabVIEW]\r\nserver.tcp.enabled=True1\r\n", b"[LabVIEW]\r\n;server.tcp.enabled=True\r\n",
               b"[Other]\r\nserver.tcp.enabled=True\r\n", b"[LabVIEW]\r\nserver.tcp.enabled:True\r\n",
               b"[LabVIEW]\r\nserver.tcp.enabled=Tr%ue\r\n", b"[LabVIEW]\r\nserver.tcp.enabled=True\r\nserver.tcp.enabled=False\r\n")
        cases = [("vi-server-tcp-off", ini) for ini in off]
        cases += [("vi-server-port-mismatch", LV_INI + b"server.tcp.port=" + port + b"\r\n")
                  for port in (b"3364", b"", b"+3363", b"3363.0", b"3_363", b"port", b"9" * 5000, b"33%63")]
        cases += [("labview-ini-unreadable", ini) for ini in (FileNotFoundError(), PermissionError(), IsADirectoryError(),
                                                              b"server.tcp.enabled=True\r\n" + LV_INI,
                                                              LV_INI + b";" * (detect.LABVIEW_INI_MAX_BYTES + 1 - len(LV_INI)))]
        for reason, ini in cases:
            p, run = self.probe(ok("42"), ini=ini)
            self.assertEqual((p["state"], p["reason"], p["exitCode"], run.calls), ("not-run", reason, None, []), repr(ini)[:80])
        # An absent port is LabVIEW's 3363, not whatever port the probe is pinned to.
        p, run = self.probe(ok("42"), port=3364)
        self.assertEqual((p["reason"], run.calls), ("vi-server-port-mismatch", []))

    def test_vi_server_tcp_ip_on_the_probe_port_runs_the_probe(self):
        # ecosystem#189: each line is stripped before parsing, so an indented key is a key and an indented line after it is not
        # a continuation of the key; the last of a repeated key wins.
        ons = (LV_INI, b"[LabVIEW]\r\nserver.tcp.enabled=true\r\n", b"[LabVIEW]\r\nserver.tcp.enabled = TRUE \r\n",
               b"[LabVIEW]\nServer.TCP.Enabled=\ttRuE\t\n", b"[LabVIEW]\r\n  server.tcp.enabled=True\r\n",
               b"[LabVIEW]\r\n\tserver.tcp.enabled = True \r\n", b"[LabVIEW]\r\nserver.tcp.enabled=True\r\n  x=1\r\n",
               b"[LabVIEW]\r\n  server.tcp.enabled=True\r\n  server.tcp.port=3363\r\n",
               b"[LabVIEW]\r\nserver.tcp.enabled=False\r\nserver.tcp.enabled=True\r\n")
        ports = (b"", b"server.tcp.port=3363\r\n", b"server.tcp.port= 3363 \r\n", b"server.tcp.port=03363\r\n")
        inis = [on + port for on in ons for port in ports]
        # A UTF-8 BOM, other sections and keys, and a path in the system code page; a file of exactly 1 MiB is still read.
        inis += [b"\xef\xbb\xbf" + LV_INI, LV_INI + b";" * (detect.LABVIEW_INI_MAX_BYTES - len(LV_INI)),
                 b"[Other]\r\nx=1\r\n[LabVIEW]\r\nlastdir=/C/Users/Jos\xe9\r\nserver.tcp.enabled=True\r\ny=50%\r\n"]
        for ini in inis:
            p, run = self.probe(ok("42"), ini=ini)
            self.assertEqual((p["state"], len(run.calls)), ("passed", 1), ini[:80])
        p, run = self.probe(ok("42"), port=3364, ini=LV_INI + b"server.tcp.port=3364\r\n")
        argv = run.calls[0][0]
        self.assertEqual((p["state"], argv[argv.index("-PortNumber") + 1]), ("passed", "3364"))

    def test_read_head_reads_at_most_the_size_asked_for(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "LabVIEW.ini")
            self.assertRaises(OSError, detect.read_head, path, 4)
            Path(path).write_bytes(LV_INI)
            self.assertEqual((detect.read_head(path, 4), detect.read_head(path, 1000)), (LV_INI[:4], LV_INI))

    def test_the_probe_closes_the_labview_its_call_started_whatever_the_call_s_outcome(self):
        # ecosystem#183: the CLI starts LabVIEW when it is not running and leaves it running, also after a probe that passed.
        for result, state, reason, code in ((ok("42"), "passed", None, 0), (Result(exit_code=1), "failed", "exit-code", 1),
                                            (Result(timed_out=True), "failed", "timeout", None),
                                            (ok("41"), "failed", "wrong-answer", 0)):
            p, run = self.probe(result, images=([], [LV_EXE], []))
            self.assertEqual((p["state"], p["reason"], p["exitCode"], p["labviewWasRunning"], p["labviewClose"]),
                             (state, reason, code, False, "closed"))
            self.assertEqual(run.calls[1:], [(CLOSE, PINS["labview"]["probe"]["closeTimeoutSeconds"], {})])
            self.assertEqual((len(self.lists), self.slept), (3, []))
        # The target is matched by its full path, in any case and with either separator; another LabVIEW version never is.
        for image in (LV_EXE.upper(), LV_EXE.replace("\\", "/"), LV_DIR + ".\\LabVIEW.exe"):
            p, run = self.probe(ok("42"), images=([LV_2025], [LV_2025, image], [LV_2025]))
            self.assertEqual((p["labviewWasRunning"], p["labviewClose"], run.calls[1][0]), (False, "closed", CLOSE), image)
        # A LabVIEW that takes a while to quit is looked for once a second.
        p, run = self.probe(ok("42"), images=([], [LV_EXE], [LV_EXE], [LV_EXE], []))
        self.assertEqual((p["labviewClose"], self.slept, len(self.lists)), ("closed", [1, 1], 5))

    def test_a_call_that_raises_after_labview_started_still_closes_it_once_and_the_error_reaches_the_caller(self):
        # ecosystem#207: the first call started LabVIEW and the retry raises the helper's own OSError (a full disk). The close runs
        # from the finally, exactly once, and the error still reaches the caller.
        calls, lists, answers = [], iter(([], [LV_EXE], [])), [NOT_CONNECTED, OSError("disk full")]

        def run(argv, timeout, env=None, cwd=None):
            calls.append((list(argv), timeout, env))
            if "CloseLabVIEW" in argv:
                return ok()
            answer = answers.pop(0)
            if isinstance(answer, OSError):
                raise answer
            return answer

        def processes():
            return set(next(lists, []))
        with self.assertRaises(OSError) as raised:
            detect.probe_labview(run, {}, LV_EXE, CLI, PINS["labview"]["probe"], KIT, {VI}.__contains__,
                                 lambda path, pin: None, lambda path, size: LV_INI[:size], processes, lambda s: None, lambda: 0)
        self.assertEqual(str(raised.exception), "disk full")
        # RunVI, its retry, then CloseLabVIEW once: the lists show LabVIEW not running before the call and running after it.
        self.assertEqual([argv[argv.index("-OperationName") + 1] for argv, _, _ in calls], ["RunVI", "RunVI", "CloseLabVIEW"])

    def test_a_call_that_raises_before_labview_was_listed_still_runs_the_close_and_the_error_reaches_the_caller(self):
        # ecosystem#207: the first call raises before anything of it is known, so LabVIEW may have been started: the close runs
        # from the finally, exactly once, and the error still reaches the caller.
        calls, lists = [], iter(([], [LV_EXE], []))

        def run(argv, timeout, env=None, cwd=None):
            calls.append((list(argv), timeout, env))
            if "CloseLabVIEW" in argv:
                return ok()
            raise OSError("disk full")

        def processes():
            return set(next(lists, []))
        with self.assertRaises(OSError) as raised:
            detect.probe_labview(run, {}, LV_EXE, CLI, PINS["labview"]["probe"], KIT, {VI}.__contains__,
                                 lambda path, pin: None, lambda path, size: LV_INI[:size], processes, lambda s: None, lambda: 0)
        self.assertEqual(str(raised.exception), "disk full")
        self.assertEqual([argv[argv.index("-OperationName") + 1] for argv, _, _ in calls], ["RunVI", "CloseLabVIEW"])

    def test_a_labview_that_was_running_before_the_call_is_never_closed(self):
        for image in (LV_EXE, LV_EXE.lower()):
            p, run = self.probe(ok("42"), images=([LV_2025, image],))
            self.assertEqual((p["state"], p["labviewWasRunning"], p["labviewClose"]), ("passed", True, "not-started-by-probe"))
            self.assertEqual((len(run.calls), len(self.lists)), (1, 1))
        # Not running after the call, or only another LabVIEW version is: there is nothing to close.
        for after in ([], [LV_2025]):
            p, run = self.probe(Result(exit_code=1), images=([LV_2025], after))
            self.assertEqual((p["labviewWasRunning"], p["labviewClose"], len(run.calls)), (False, "not-running", 1), after)

    def test_without_the_process_list_nothing_is_closed(self):
        # The kit cannot tell a LabVIEW the user had open from the one the probe started, so it leaves LabVIEW as it is.
        for images, was, lists in (((None, [LV_EXE]), None, 1), (([], None), False, 2)):
            p, run = self.probe(ok("42"), images=images)
            self.assertEqual((p["state"], p["labviewWasRunning"], p["labviewClose"]), ("passed", was, "process-list-failed"))
            self.assertEqual((len(run.calls), len(self.lists)), (1, lists))

    def test_a_close_that_fails_or_leaves_labview_running_is_recorded_and_no_process_is_ended(self):
        for close, want in ((ok(), "still-running"), (Result(exit_code=1), "close-failed"),
                            (Result(timed_out=True), "close-failed"), (Result(missing=True), "close-failed")):
            p, run = self.probe(ok("42"), images=([], [LV_EXE]), close=close, close_timeout=2.5)
            self.assertEqual((p["state"], p["reason"], p["exitCode"], p["labviewClose"]), ("passed", None, 0, want), close)
            # Only CloseLabVIEW, bounded by closeTimeoutSeconds, then a look once a second for at most as long: 3 looks, 2 waits.
            self.assertEqual([c[:2] for c in run.calls[1:]], [(CLOSE, 2.5)], close)
            self.assertEqual((len(self.lists), self.slept), (2 + 3, [1, 1]), close)
        n = PINS["labview"]["probe"]["closeTimeoutSeconds"]
        p, _ = self.probe(ok("42"), images=([], [LV_EXE]))
        self.assertEqual((p["labviewClose"], len(self.lists), len(self.slept)), ("still-running", 2 + n, n - 1))
        # A LabVIEW that quits although the close failed is closed; a list that cannot be read never shows it gone.
        p, _ = self.probe(ok("42"), images=([], [LV_EXE], [LV_EXE], []), close=Result(exit_code=1))
        self.assertEqual(p["labviewClose"], "closed")
        p, _ = self.probe(ok("42"), images=([], [LV_EXE], None), close_timeout=2)
        self.assertEqual((p["labviewClose"], len(self.lists)), ("still-running", 4))

    def test_a_probe_whose_helper_cannot_make_its_temporary_folder_records_failed_exit_code_and_runs_the_close(self):
        # ecosystem#207: run_bounded returns the OSError of its own temporary folder as Result(error=...), as it does for Popen, so
        # the probe records failed with exit-code (a call that could not start) instead of ending the helper, and the close runs.
        from filing import run
        lists = iter(([], [LV_EXE], []))

        def processes():
            return set(next(lists, []))
        with mock.patch.object(run.tempfile, "TemporaryDirectory", side_effect=OSError("disk full")):
            p = detect.probe_labview(run.run_bounded, {}, LV_EXE, CLI, PINS["labview"]["probe"], KIT, {VI}.__contains__,
                                    lambda path, pin: None, lambda path, size: LV_INI[:size], processes, lambda s: None, lambda: 0)
        self.assertEqual((p["state"], p["reason"], p["exitCode"], p["retry"], p["labviewClose"]),
                         ("failed", "exit-code", None, "not-needed", "closed"))

    def test_the_probe_reads_no_process_list_and_closes_nothing_when_it_does_not_call_the_cli(self):
        for kw, reason in (({"exe_": None}, "labview-absent"), ({"cli_": None}, "labviewcli-missing"),
                           ({"files": ()}, "probe-vi-missing"), ({"problem": "sha256-mismatch"}, "probe-vi-sha256-mismatch"),
                           ({"ini": b""}, "vi-server-tcp-off"), ({"ini": FileNotFoundError()}, "labview-ini-unreadable")):
            p, run = self.probe(ok("42"), images=([], [LV_EXE]), **kw)
            self.assertEqual((p["reason"], p["labviewWasRunning"], p["labviewClose"], run.calls, self.lists),
                             (reason, None, "not-run", [], []), kw)
        # A CLI that could not be started started no LabVIEW either; the close still runs once (ecosystem#207): it reads the
        # list once more and closes nothing unless LabVIEW is running now.
        for after, closed, calls in (([LV_2025], "not-running", 1), ([LV_EXE], "closed", 2)):
            p, run = self.probe(Result(missing=True), images=([], after, []))
            self.assertEqual((p["state"], p["reason"], p["labviewWasRunning"], p["labviewClose"], len(run.calls)),
                             ("not-run", "labviewcli-missing", False, closed, calls), after)

    def test_a_call_that_fails_with_minus_350000_is_made_once_more_with_the_time_left(self):
        # ecosystem#183: on a cold start the CLI gives up after about 60 s while LabVIEW keeps starting, so a second call finds it.
        budget = PINS["labview"]["probe"]["timeoutSeconds"]
        for first in (NOT_CONNECTED, Result(exit_code=1, stderr="Error -350000 occurred."), Result(exit_code=-350000, stdout="-350000")):
            p, run = self.probe([first, ok("42")], clock=(10, 70), images=([], [LV_EXE], []))
            self.assertEqual((p["state"], p["reason"], p["exitCode"], p["retry"], p["labviewClose"]),
                             ("passed", None, 0, "retried", "closed"), first)
            argv = run.calls[0][0]
            # The same call again, bounded by what is left of timeoutSeconds; the close comes after both.
            self.assertEqual([c[:2] for c in run.calls], [(argv, budget), (argv, budget - 60), (CLOSE, 60)])
        # The retry's outcome is the probe's.
        for second, reason, code in ((Result(timed_out=True), "timeout", None), (Result(exit_code=2), "exit-code", 2),
                                     (ok("41"), "wrong-answer", 0)):
            p, _ = self.probe([NOT_CONNECTED, second])
            self.assertEqual((p["state"], p["reason"], p["exitCode"], p["retry"]), ("failed", reason, code, "retried"))
        # A CLI that has gone missing by the retry leaves the first call's outcome.
        p, run = self.probe([NOT_CONNECTED, Result(missing=True)])
        self.assertEqual((p["state"], p["reason"], p["exitCode"], p["retry"], len(run.calls)), ("failed", "exit-code", 1, "retried", 2))

    def test_the_probe_retries_at_most_once(self):
        p, run = self.probe([NOT_CONNECTED, NOT_CONNECTED, ok("42")])
        self.assertEqual((p["state"], p["reason"], p["exitCode"], p["retry"]), ("failed", "exit-code", 1, "retried"))
        self.assertEqual(len([c for c in run.calls if "RunVI" in c[0]]), 2)

    def test_both_calls_together_stay_within_timeout_seconds(self):
        budget = PINS["labview"]["probe"]["timeoutSeconds"]
        for times in ((0, budget), (0, budget + 1), (5, budget + 5)):
            p, run = self.probe([NOT_CONNECTED, ok("42")], clock=times)
            self.assertEqual((p["state"], p["reason"], p["retry"], len(run.calls)), ("failed", "exit-code", "no-time-left", 1), times)
        # A call that timed out has spent the budget, whatever its output says.
        p, run = self.probe([Result(timed_out=True, stdout="Error code : -350000"), ok("42")], clock=(0, budget))
        self.assertEqual((p["state"], p["reason"], p["retry"], len(run.calls)), ("failed", "timeout", "no-time-left", 1))
        p, run = self.probe([NOT_CONNECTED, ok("42")], clock=(100, budget + 99.5))
        self.assertEqual((p["state"], p["retry"], run.calls[1][1]), ("passed", "retried", 0.5))

    def test_only_a_failed_call_with_minus_350000_is_retried(self):
        for result in (Result(exit_code=1), Result(exit_code=1, stdout="Error code : -3500001"), Result(exit_code=1, stdout="350000"),
                       Result(exit_code=1, stdout="-350000.5"), Result(exit_code=1, stdout="x-350000"), ok("-350000\n42"),
                       ok("41 -350000")):
            p, run = self.probe([result, ok("42")])
            self.assertEqual((p["retry"], len(run.calls)), ("not-needed", 1), result)
        self.assertEqual(self.probe(ok("42"))[0]["retry"], "not-needed")
        for kw in ({"exe_": None}, {"cli_": None}, {"files": ()}, {"ini": b""}):
            self.assertEqual(self.probe(NOT_CONNECTED, **kw)[0]["retry"], "not-run", kw)
        self.assertEqual(self.probe(Result(missing=True))[0]["retry"], "not-run")

    def test_the_process_list_names_every_process_the_kit_can_open_and_closes_each_handle_once(self):
        """running_images with a fake kernel32, on any OS. A process OpenProcess refuses (the Idle process, pid 0) or
        QueryFullProcessImageNameW cannot name is left out; a full array is asked for again with twice the room."""
        import ctypes
        from ctypes import wintypes
        # A DWORD is 4 bytes on Windows; off Windows ctypes.wintypes makes it a C long, 8 bytes on 64-bit Linux and macOS.
        d = ctypes.sizeof(wintypes.DWORD)

        def fake(pids, names, full=False, listed=True):
            seen = {"sizes": [], "opened": [], "closed": []}

            def enum(array, size, used):
                seen["sizes"].append(size)
                n = min(len(pids), len(array))
                array[:n] = pids[:n]
                used._obj.value = size if full else n * d
                return listed

            def open_process(access, inherit, pid):
                seen["opened"].append((access, inherit))
                return pid + 1000 if pid in names else None

            def query(handle, flags, name, size):
                image = names[handle - 1000]
                if isinstance(image, Exception):
                    raise image
                if image is None:
                    return False
                name.value, size._obj.value = image, len(image)
                return True

            def close(handle):
                seen["closed"].append(handle)
            kernel32 = types.SimpleNamespace(K32EnumProcesses=enum, OpenProcess=open_process, QueryFullProcessImageNameW=query,
                                             CloseHandle=close)
            return kernel32, seen
        kernel32, seen = fake([0, 4, 200, 100, 300], {100: LV_EXE, 200: None, 300: LV_2025})
        self.assertEqual(detect.running_images(kernel32), {LV_EXE, LV_2025})
        self.assertEqual(seen, {"sizes": [1024 * d], "opened": [(detect.PROCESS_QUERY_LIMITED_INFORMATION, False)] * 5,
                                "closed": [1200, 1100, 1300]})
        many = list(range(8, 8 + 4 * 1500, 4))
        kernel32, seen = fake(many, {pid: f"C:\\p\\{pid}.exe" for pid in many})
        self.assertEqual((len(detect.running_images(kernel32)), seen["sizes"]), (1500, [1024 * d, 2048 * d]))
        for kw, sizes in (({"listed": False}, [1024 * d]), ({"full": True}, [1024 * d << i for i in range(8)])):
            kernel32, seen = fake([100], {100: LV_EXE}, **kw)
            self.assertEqual((detect.running_images(kernel32), seen["sizes"], seen["opened"]), (None, sizes, []), kw)
        kernel32, seen = fake([100, 200], {100: OSError("the query raised"), 200: LV_EXE})
        with self.assertRaisesRegex(OSError, "the query raised"):
            detect.running_images(kernel32)
        self.assertEqual(seen["closed"], [1100])
        with mock.patch.object(detect, "os", types.SimpleNamespace(name="posix")):
            self.assertIsNone(detect.running_images())

    @unittest.skipUnless(os.name == "nt", "the process list is Windows only")
    def test_the_process_list_comes_from_windows(self):
        images = detect.running_images()
        self.assertIn(detect.image_key(sys.executable), {detect.image_key(i) for i in images})


class RuntimeDetection(unittest.TestCase):
    """INST-REQ-113: Node 24+ and Python versions."""

    def test_node(self):
        for out, meets in (("v24.24.0\n", True), ("v25.1.0", True), ("v22.12.0", False)):
            n = detect.detect_node(Runner([(exe(NODE), ok(out))]), {}, NODE, 24)
            self.assertEqual(n["meetsMinimum"], meets, out)
        self.assertEqual(detect.detect_node(Runner([]), {}, None, 24)["reason"], "absent")
        self.assertEqual(detect.detect_node(Runner([(exe(NODE), Result(timed_out=True))]), {}, NODE, 24)["reason"], "timeout")

    def test_node_is_found_from_its_registry_key(self):
        self.assertEqual(detect.find_node(registry(), FOLDERS, {NODE}.__contains__), NODE)
        default = "C:\\Program Files\\nodejs\\node.exe"
        self.assertEqual(detect.find_node(Registry({}), FOLDERS, {default}.__contains__), default)
        self.assertIsNone(detect.find_node(Registry({}), FOLDERS, set().__contains__))

    def test_python_from_pep_514(self):
        p = detect.detect_python(Runner([(exe(PY), ok("Python 3.14.4\n"))]), {}, registry(), PINS["python"], {PY}.__contains__)
        self.assertEqual((p["present"], p["version"], p["matchesPinnedMinor"], p["registeredTags"]), (True, "3.14.4", True, ["3.14"]))
        none = detect.detect_python(Runner([]), {}, Registry({}), PINS["python"], set().__contains__)
        self.assertEqual((none["present"], none["reason"]), (False, "absent"))


class FilingJson(unittest.TestCase):
    """INST-REQ-118: filing.json is exactly schema, pluginsCopies (absolute, distinct) and labview."""

    def test_valid(self):
        root = "C:\\ProgramData\\VITechnologies\\ecosystem\\plugins\\" if os.name == "nt" else "/var/plugins/"
        doc = sbom.filing_doc([root + "labview-icon-editor", root + "actor-framework"], "2026 Q3 64-bit")
        self.assertEqual(sbom.validate_filing(doc, "2026 Q3 64-bit"), [])
        self.assertEqual(sbom.validate_filing(sbom.filing_doc([], "2026 Q3 64-bit")), ["pluginsCopies is empty"])
        self.assertEqual(list(doc), ["schema", "pluginsCopies", "labview"])

    def test_invalid(self):
        good = sbom.filing_doc(["C:\\a" if os.name == "nt" else "/a"], "2026 Q3 64-bit")
        bad = [dict(good, schema="ecosystem-filing@2"), dict(good, extra=1), dict(good, pluginsCopies="C:\\a"),
               dict(good, pluginsCopies=["relative\\path"]), dict(good, pluginsCopies=[good["pluginsCopies"][0]] * 2),
               dict(good, labview=""), [], {k: v for k, v in good.items() if k != "labview"}]
        for doc in bad:
            self.assertNotEqual(sbom.validate_filing(doc), [], doc)
        self.assertNotEqual(sbom.validate_filing(dict(good, labview="2025 Q3 64-bit"), "2026 Q3 64-bit"), [])
        self.assertEqual(sbom.validate_filing(dict(good, pluginsCopies=[good["pluginsCopies"][0], 5])),
                         ["pluginsCopies[1] is not an absolute path"])


class Inventory(unittest.TestCase):
    """INST-REQ-119, 120: CycloneDX 1.5 with subjects 2 to 4, structurally valid, with no serial, user name or profile path."""

    def programs(self):
        reg = registry()
        redact = sbom.Redactor(sbom.user_names(reg, ENV))
        return sbom.installed_programs(reg, redact), redact

    def test_installed_programs_hold_name_version_publisher_only_and_are_redacted(self):
        programs, _ = self.programs()
        text = json.dumps(programs)
        for leak in ("jdoe", "mrossi", "Users", "ABCDE-12345", "X7K9Q2M4P8R1", "M12X34567", "AppData"):
            self.assertNotIn(leak, text)
        names = [p[0] for p in programs]
        self.assertIn("Git", names)
        self.assertEqual(names.count("Git"), 1)
        self.assertIn(("NI LabVIEW 2026 Q3 (64-bit)", "26.3.3", "NI"), programs)
        self.assertIn(("Old 32-bit Tool", "0.9", "Acme"), programs)
        self.assertIn(("Tool for [redacted]", "1.0", "Mario Rossi ([redacted])"), programs)
        for hidden in ("Runtime part", "Update for X"):
            self.assertNotIn(hidden, names)

    def test_user_names_come_from_the_profiles_and_skip_system_ones(self):
        self.assertEqual(sbom.user_names(registry(), ENV), ["jdoe", "mrossi"])
        r = sbom.Redactor(sbom.user_names(registry(), ENV))
        self.assertEqual(r("systemprofile JDOE C:\\Users\\Public\\x %USERPROFILE%\\y"), "systemprofile [redacted] [redacted]")

    def test_a_person_whose_profile_folder_has_a_system_name_is_redacted_and_service_profiles_are_not_people(self):
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-1-1006"): {"ProfileImagePath": "D:\\Profiles\\Public"},
            (64, f"{PROFILES}\\S-1-12-1-7-1007"): {"ProfileImagePath": "E:\\Homes\\Default"},
            (64, f"{PROFILES}\\S-1-5-19"): {"ProfileImagePath": "%systemroot%\\ServiceProfiles\\LocalService"},
            (64, f"{PROFILES}\\S-1-5-82-3-4"): {"ProfileImagePath": "D:\\Pools\\WebPool"},
        })
        names, paths = sbom.user_names(reg, ENV), sbom.profile_paths(reg, ENV)
        self.assertEqual(names, ["Default", "Public", "jdoe", "mrossi"])
        self.assertIn("D:\\Profiles\\Public", paths)
        self.assertIn("E:\\Homes\\Default", paths)
        self.assertFalse([p for p in paths if "Service" in p or "Pools" in p])
        r = sbom.Redactor.for_machine(reg, ENV)
        self.assertEqual(r("D:\\Profiles\\Public\\tools\\a.exe; E:/Homes/Default/b; by Public"), "[redacted]; [redacted]; by [redacted]")
        self.assertEqual(r("D:\\Pools\\WebPool\\c.dll LocalService"), "D:\\Pools\\WebPool\\c.dll LocalService")

    def test_the_bare_name_of_a_renamed_profile_folder_is_redacted_but_a_dotted_name_is_not_split(self):
        """#121: Windows names a person's folder kwong.CONTOSO, kwong.CONTOSO.000 or kwong.000 when kwong exists already."""
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-9-1101"): {"ProfileImagePath": "C:\\Users\\kwong.CONTOSO"},
            (64, f"{PROFILES}\\S-1-5-21-9-1102"): {"ProfileImagePath": "C:\\Users\\lchen.CONTOSO.000"},
            (64, f"{PROFILES}\\S-1-5-21-1-1103"): {"ProfileImagePath": "C:\\Users\\pdiaz.000"},
            (64, f"{PROFILES}\\S-1-5-21-1-1104"): {"ProfileImagePath": "C:\\Users\\j.doe"},
            (64, f"{PROFILES}\\S-1-5-21-1-1105"): {"ProfileImagePath": "C:\\Users\\mo.LAB-PC7"},
            (64, f"{PROFILES}\\S-1-5-21-8-1106"): {"ProfileImagePath": "C:\\Users\\ann.FABRIKAM"},
            (64, f"{UNINSTALL}\\K"): {"DisplayName": "Tool for kwong", "Publisher": "lchen, pdiaz and mo"},
        })
        env = dict(ENV, USERDOMAIN="contoso", COMPUTERNAME="LAB-PC7")
        names = sbom.user_names(reg, env)
        for name in ("kwong", "lchen", "pdiaz", "mo", "j.doe", "kwong.CONTOSO", "lchen.CONTOSO.000", "ann.FABRIKAM"):
            self.assertIn(name, names)
        for kept in ("j", "doe", "ann", "lchen.CONTOSO"):
            self.assertNotIn(kept, names)
        r = sbom.Redactor.for_machine(reg, env)
        self.assertIn(("Tool for [redacted]", "", "[redacted], [redacted] and [redacted]"), sbom.installed_programs(reg, r))
        self.assertEqual(r("j or doe"), "j or doe")
        self.assertEqual(r.inventory_leaks(sbom.build_inventory([], [("Tool for kwong", "1", "")], "0.1.0")), ["Tool for kwong"])

    def test_a_local_administrator_s_elevation_leaves_the_pc_s_domain_suffix_to_the_sid_lookup(self):
        """#131: elevated by a local administrator on a domain-joined PC, USERDOMAIN is the computer name, so kwong.CONTOSO keeps its
        suffix and the bare name comes only from the SID lookup."""
        reg = registry({(64, f"{PROFILES}\\S-1-5-21-9-1101"): {"ProfileImagePath": "C:\\Users\\kwong.CONTOSO"}})
        env = dict(ENV, USERDOMAIN="LAB-PC7", COMPUTERNAME="LAB-PC7")
        self.assertNotIn("kwong", sbom.user_names(reg, env, lambda sid: None))
        self.assertIn("kwong", sbom.user_names(reg, env, {"S-1-5-21-9-1101": "kwong"}.get))
        self.assertIn("kwong", sbom.user_names(reg, dict(env, USERDOMAIN="CONTOSO")))

    def test_a_short_bare_name_is_redacted_inside_installed_program_names_on_the_safe_side(self):
        """#131: profiles git.000 and labview.000 make git and labview account names, so they are redacted in the inventory's program
        names and publishers, as a folder named git always was; the kit's own values are unchanged."""
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-1-1301"): {"ProfileImagePath": "C:\\Users\\git.000"},
            (64, f"{PROFILES}\\S-1-5-21-1-1302"): {"ProfileImagePath": "C:\\Users\\labview.000"},
            (64, f"{UNINSTALL}\\Git_is1"): {"DisplayName": "Git", "DisplayVersion": "2.47.1", "Publisher": "The Git Development Community"},
            (64, f"{UNINSTALL}\\LV"): {"DisplayName": "NI LabVIEW 2025 Q3 (64-bit)", "DisplayVersion": "25.3", "Publisher": "NI"},
        })
        r = sbom.Redactor.for_machine(reg, ENV)
        programs = sbom.installed_programs(reg, r)
        self.assertIn(("[redacted]", "2.47.1", "The [redacted] Development Community"), programs)
        self.assertIn(("NI [redacted] 2025 Q3 (64-bit)", "25.3", "NI"), programs)
        receipt = {"capabilities": {"refusalReasons": ["labview-absent"]}, "labview": {"target": PINS["labview"]["label"]}}
        self.assertEqual(r.deep(receipt), receipt)

    def test_the_account_name_windows_records_for_a_profile_sid_is_redacted(self):
        """#121: a renamed account keeps its old folder; the account name comes from the SID. A SID Windows cannot map adds none."""
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-1-1201"): {"ProfileImagePath": "C:\\Users\\alyson"},
            (64, f"{PROFILES}\\S-1-5-21-8-1106"): {"ProfileImagePath": "C:\\Users\\ann.FABRIKAM"},
            (64, f"{PROFILES}\\S-1-5-18"): {"ProfileImagePath": "%systemroot%\\system32\\config\\systemprofile"},
        })
        asked = []
        accounts = {"S-1-5-21-1-1201": "acunningham", "S-1-5-21-8-1106": "ann", "S-1-5-18": "SYSTEM"}

        def lookup(sid):
            asked.append(sid)
            return accounts.get(sid)
        names = sbom.user_names(reg, ENV, lookup)
        self.assertIn("acunningham", names)
        self.assertIn("ann", names)
        self.assertNotIn("SYSTEM", names)
        self.assertNotIn("S-1-5-18", asked)
        self.assertEqual(sbom.user_names(reg, ENV, lambda sid: None), sbom.user_names(reg, ENV))
        r = sbom.Redactor.for_machine(reg, ENV, lookup)
        self.assertEqual(r("Tool for acunningham and ann"), "Tool for [redacted] and [redacted]")

    def test_setup_redacts_the_account_name_windows_records_for_a_profile(self):
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-1-1201"): {"ProfileImagePath": "C:\\Users\\alyson"},
            (64, f"{UNINSTALL}\\Mine"): {"DisplayName": "Sync for acunningham", "DisplayVersion": "2.0", "Publisher": "Acme"},
        })
        w = World(self, reg=reg)
        w.accounts["S-1-5-21-1-1201"] = "acunningham"
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_OK, log)
        self.assertNotIn("acunningham", (w.data / "sbom" / "inventory.cdx.json").read_text(encoding="utf-8"))
        self.assertIn("Sync for [redacted]", [c["name"] for c in w.read("sbom/inventory.cdx.json")["components"]])

    def test_relocated_profiles_embedded_serials_and_short_names_are_redacted(self):
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-1-1003"): {"ProfileImagePath": "D:\\Profiles\\kw"},
            (64, f"{PROFILES}\\S-1-5-21-1-1004"): {"ProfileImagePath": "%SystemDrive%\\Homes\\Al"},
            (64, f"{PROFILES}\\S-1-5-21-1-500"): {"ProfileImagePath": "E:\\Admins\\Administrator"},
            (64, f"{UNINSTALL}\\Adm"): {"DisplayName": "Tool for Administrator (E:\\Admins\\Administrator\\bin)"},
            (64, f"{UNINSTALL}\\Moved"): {"DisplayName": "Moved (D:\\Profiles\\kw\\AppData\\Moved)", "Publisher": "Acme"},
            (64, f"{UNINSTALL}\\Homed"): {"DisplayName": "Homed app", "DisplayVersion": "1 (C:\\Homes\\Al\\bin)"},
            (64, f"{UNINSTALL}\\Short"): {"DisplayName": "Tool for Al", "Publisher": "KW"},
            (64, f"{UNINSTALL}\\Serial"): {"DisplayName": "NI License M12X34567", "DisplayVersion": "1.0 m99x99999",
                                           "Publisher": "NI"},
            (64, f"{LV_KEY}\\Licensing"): {"SerialNumber": "lic9-7"},
            (64, f"{UNINSTALL}\\Lic"): {"DisplayName": "Vendor tool LIC9-7"},
            (64, f"{UNINSTALL}\\Kin"): {"DisplayName": "D:\\Profiles\\kwx is someone else"},
        })
        env = dict(ENV, SystemDrive="C:")
        r = sbom.Redactor.for_machine(reg, env)
        self.assertIn("D:\\Profiles\\kw", sbom.profile_paths(reg, env))
        self.assertIn("C:\\Homes\\Al", sbom.profile_paths(reg, env))
        programs = sbom.installed_programs(reg, r)
        text = json.dumps(programs)
        for leak in ("Profiles\\\\kw\\\\", "Homes", "Al\"", "M12X34567", "m99x99999", "LIC9-7", "KW", "Administrator", "Admins"):
            self.assertNotIn(leak, text)
        self.assertIn(("Tool for [redacted]", "", "[redacted]"), programs)
        self.assertIn(("D:\\Profiles\\kwx is someone else", "", ""), programs)
        doc = sbom.build_inventory(PINS["pluginsCopies"], programs, "0.1.0")
        self.assertEqual(r.inventory_leaks(doc), [])
        self.assertNotEqual(r.inventory_leaks(sbom.build_inventory([], [("Tool for Al", "1", "")], "0.1.0")), [])

    def test_the_content_derived_serial_number_is_not_taken_for_a_licence_key(self):
        doc = sbom.build_inventory([], [("Tool 171", "1.0", "Acme")], "0.1.0")
        self.assertRegex(doc["serialNumber"], r"\d{4}-\d{4}-\d{4}")
        r = sbom.Redactor()
        self.assertEqual(r.inventory_leaks(doc), [])
        self.assertEqual(r.inventory_leaks(dict(doc, serialNumber="ABCDE-12345-FGHIJ")), ["ABCDE-12345-FGHIJ"])

    def test_an_unrecorded_ni_serial_is_redacted_in_any_case(self):
        r = sbom.Redactor()
        self.assertEqual(r("1.0 m12x34567, M12x34567 and m12X34567"), "1.0 [redacted], [redacted] and [redacted]")
        doc = sbom.build_inventory([], [("Tool", "1.0 m12x34567", "Acme")], "0.1.0")
        self.assertEqual(r.inventory_leaks(doc), ["1.0 m12x34567"])

    def test_lower_and_mixed_case_keys_are_redacted_and_hex_values_and_words_kept(self):
        r = sbom.Redactor()
        self.assertEqual(r("abcd1-efgh2-ijkl3, AbCd1-eFgH2-IjKl3 and abcde12345fgh"), "[redacted], [redacted] and [redacted]")
        # An upper-case key beside groups in another case is redacted whole, with no group left.
        self.assertEqual(r("abcg1-ABCD-EFGH-1234, ABCD-EFGH-1234-abcg1 and abcd-1234-ABCD-5678"),
                         "[redacted], [redacted] and [redacted]")
        kept = ("3cf87f0498abbd07a9482e293ba5489a7d41c239 a1b2c3d4-e5f6-a7b8-c9d0-e1f2a3b4c5d6 tool-kits-help-v2 Redistributable"
                " Build-Tools-Setup Abcd-1234-Ef56")
        self.assertEqual(r(kept), kept)
        doc = sbom.build_inventory(PINS["pluginsCopies"], [("Tool", "1.0 abcd1-efgh2-ijkl3", "Acme")], "0.1.0", "ab" * 32)
        self.assertEqual(r.inventory_leaks(doc), ["1.0 abcd1-efgh2-ijkl3"])

    def test_a_well_formed_guid_stays_whole_and_a_profile_path_takes_the_rest_of_its_line(self):
        """#172: Windows writes product codes and registry identifiers as GUIDs in upper case, and the licence-key shape took their
        groups of 4; a well-formed GUID (8-4-4-4-12 hex, any case, braced or not) stays whole, unless a recorded value sits inside it.
        A key of the same groups as the GUID's, but not in its shape, is redacted as before, and a profile path runs to the end of
        its line."""
        r = sbom.Redactor()
        for text in ("{9A1B2C3D-4E5F-6A7B-8C9D-0E1F2A3B4C5D}", "{90160000-008C-0000-0000-0000000FF1CE}",
                     "{9a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d}", "9A1B2C3D-4E5F-6A7B-8C9D-0E1F2A3B4C5D",
                     "product {90160000-008C-0000-0000-0000000FF1CE}, other {9A1B2C3D-4E5F-6A7B-8C9D-0E1F2A3B4C5D}"):
            self.assertEqual(r(text), text, text)
        for text, want in (("see C:\\Users\\Public\\Documents\\x.vi now", "see [redacted]"),
                           ("log C:\\Users\\jdoe\\x.txt then D:\\data ok", "log [redacted]"),
                           ("ABCD-EFGH-IJKL-MNOP", "[redacted]")):
            self.assertEqual(r(text), want, text)
        # A recorded value inside the GUID is taken off first, so the GUID no longer has its shape and does not stay whole.
        out = sbom.Redactor(secrets=["4E5F"])("{9A1B2C3D-4E5F-6A7B-8C9D-0E1F2A3B4C5D}")
        self.assertIn("[redacted]", out)
        self.assertNotIn("4E5F", out)
        # installer/log.py masks its step log with the same pass.
        self.assertEqual(sbom.mask_licence_keys("{9A1B2C3D-4E5F-6A7B-8C9D-0E1F2A3B4C5D}"), "{9A1B2C3D-4E5F-6A7B-8C9D-0E1F2A3B4C5D}")
        self.assertEqual(sbom.mask_licence_keys("ABCD-EFGH-IJKL-MNOP"), "[redacted]")

    def test_a_key_or_serial_joined_to_an_underscore_is_redacted_and_the_underscore_kept(self):
        """#130: "_" is a separator for every key and serial shape; a letter or digit, a non-ASCII one included, still joins."""
        r = sbom.Redactor()
        for text, want in (("x_abcd1-efgh2-ijkl3", "x_[redacted]"), ("abcd1-efgh2-ijkl3_x", "[redacted]_x"),
                           ("KEY_ABCD1-EFGH2-IJKL3", "KEY_[redacted]"), ("ABCD1-EFGH2-IJKL3_activation.lic", "[redacted]_activation.lic"),
                           ("SN_ABCDE12345", "SN_[redacted]"), ("sn_abcde12345fgh", "sn_[redacted]"), ("ni_m12x34567", "ni_[redacted]"),
                           ("M12X34567_x", "[redacted]_x")):
            self.assertEqual(r(f"1.0 {text} end"), f"1.0 {want} end", text)
        kept = "sha256_3f1c2e9a7b5d4c6e8f0a1b2c3d4e5f6a7b8c9d0e commit_6f1d3c52-9d0e-4c1b-8a51-0f0a6a2f1060 Gr\u00f6\u00dfe2025Ausgabe"
        self.assertEqual(r(kept), kept)
        # The receipt (kit-owned keys included: shapes go everywhere) and the inventory.
        self.assertEqual(r.deep({"vipm": {"edition": "KEY_ABCD1-EFGH2-IJKL3"}, "reason": "x_abcd1-efgh2-ijkl3"}),
                         {"vipm": {"edition": "KEY_[redacted]"}, "reason": "x_[redacted]"})
        doc = sbom.build_inventory(PINS["pluginsCopies"], [("Tool", "1.0 KEY_ABCD1-EFGH2-IJKL3", "Acme")], "0.1.0", "ab" * 32)
        self.assertEqual(r.inventory_leaks(doc), ["1.0 KEY_ABCD1-EFGH2-IJKL3"])

    def test_a_user_name_joined_to_an_underscore_is_redacted_and_the_underscore_kept(self):
        """#142: a user name ends where the key and serial shapes do (#130), so "_" separates it too; a letter or digit still joins."""
        reg = registry({(64, f"{UNINSTALL}\\U"): {"DisplayName": "Sync_jdoe_backup", "DisplayVersion": "1.0", "Publisher": "JDOE_admin"}})
        r = sbom.Redactor.for_machine(reg, ENV)
        for text, want in (("jdoe_admin", "[redacted]_admin"), ("x_jdoe_y", "x_[redacted]_y"), ("MROSSI_", "[redacted]_"),
                           ("jdoe-admin", "[redacted]-admin"), ("jdoe2 xjdoe jdoe\u00df", "jdoe2 xjdoe jdoe\u00df")):
            self.assertEqual(r(text), want, text)
            self.assertEqual(r(" ".join(r(text).split())), r(text), text)
        self.assertEqual(r.deep({"vipm": {"edition": "jdoe_pro"}, "reason": "jdoe_x"}),
                         {"vipm": {"edition": "[redacted]_pro"}, "reason": "jdoe_x"})
        self.assertIn(("Sync_[redacted]_backup", "1.0", "[redacted]_admin"), sbom.installed_programs(reg, r))
        doc = sbom.build_inventory(PINS["pluginsCopies"], [("Tool for x_jdoe_y", "1", "")], "0.1.0", "ab" * 32)
        self.assertEqual(r.inventory_leaks(doc), ["Tool for x_jdoe_y"])

    def test_a_name_that_only_a_redaction_next_to_it_separates_is_redacted_in_the_same_call(self):
        """Copilot on ccd0742: with the accounts jdoe_ and admin, taking admin off jdoe_jdoe_admin ends the second jdoe_ at a marker,
        and taking that off ends the first one at a marker. One call takes off all three, so the inventory is written, not refused."""
        reg = registry({(64, f"{UNINSTALL}\\U"): {"DisplayName": "jdoe_jdoe_admin", "DisplayVersion": "1.0", "Publisher": "x_jdoe_"}})
        r = sbom.Redactor(["jdoe_", "admin"])
        self.assertEqual(r("jdoe_jdoe_admin"), "[redacted]" * 3)
        self.assertEqual(r("jdoe_admin jdoe_x"), "[redacted][redacted] jdoe_x")
        programs = sbom.installed_programs(reg, r)
        self.assertIn(("[redacted]" * 3, "1.0", "x_[redacted]"), programs)
        doc = sbom.build_inventory(PINS["pluginsCopies"], programs, "0.1.0", "ab" * 32)
        self.assertEqual(r.inventory_leaks(doc), [])
        # Copilot on c5ac842: each pass rescans the whole value, so a long chain took quadratic work (44 s for 100,005 characters).
        # A value that still changes after 16 passes is taken off whole, after at most 17 passes.
        self.assertEqual(r("jdoe_" * 15 + "admin v1"), "[redacted]" * 16 + " v1")
        self.assertEqual(r("jdoe_" * 16 + "admin v1"), "[redacted]")
        self.assertEqual(r(r("jdoe_" * 16 + "admin v1")), "[redacted]")
        with mock.patch.object(sbom, "_outside_markers", wraps=sbom._outside_markers) as passes:
            self.assertEqual(r("jdoe_" * 2048 + "admin"), "[redacted]")
        self.assertEqual(passes.call_count, 17)

    def test_an_account_or_recorded_value_named_redacted_leaves_redacted_text_as_it_is(self):
        r = sbom.Redactor(["redacted"], secrets=["Redacted"])
        self.assertEqual(r("[redacted] by redacted"), "[redacted] by [redacted]")
        self.assertEqual(r(r("redacted")), "[redacted]")
        self.assertEqual(r.leaks({"name": "[redacted]"}), [])

    def test_a_recorded_value_and_a_licence_key_that_overlap_are_both_taken_off(self):
        """#134: a recorded value that is one group of a key, a key inside a longer recorded value, or the two overlapping leave
        nothing of either."""
        for secrets, text in ((["EFGH"], "key ABCD-EFGH-IJKL-MNOP end"), (["efgh"], "key ABCD-EFGH-IJKL-MNOP end"),
                              (["ABCD-EFGH-IJKL-MNOPQRS"], "key ABCD-EFGH-IJKL-MNOPQRS end"),
                              (["MNOP x7"], "key ABCD-EFGH-IJKL-MNOP x7 end")):
            r = sbom.Redactor((), (), secrets)
            self.assertEqual(r(text), "key [redacted] end", secrets)
            self.assertEqual(r(r(text)), r(text), secrets)
        # A value joined to a key's first or last group hides that group from the shape; the key still goes whole (found in review:
        # [redacted]ABCD-[redacted]). Where the value and that group hold a digit and ten or more letters and digits they are a serial
        # too (#167), which overlaps both, so all of it is one marker.
        for value, text, markers in (("XSECRET", "key XSECRETABCD-EFGH-IJKL end", 2), ("XSECRET", "key XSECRETABCD-EFGH-IJKL-MNOP end", 2),
                                     ("XSECRET", "key ABCD-EFGH-IJKL-MNOPXSECRET end", 2),
                                     ("XSECRET", "key xsecretabcg1-ABCD-EFGH-1234 end", 1),
                                     ("fedb", "key giht2-ffsqsu-qpvhqd-b1ks9-oil3mafedb end", 1),
                                     ("1234", "key ABCD-EFGH-IJKL-QRSTUV1234 end", 1)):
            r = sbom.Redactor((), (), [value])
            self.assertEqual(r(text), "key %s end" % ("[redacted]" * markers), text)
            self.assertEqual((r(r(text)), r.leaks({"v": r(text)})), (r(text), []), text)
        # Another value inside the same key does not break it (found in review: [redacted]ABCD-[redacted]-IJKL), a key may sit between
        # two values, a value may run on into the next one, and the same values earlier in the text change nothing.
        for values, text, expected in (
                (["XSECRET", "EFGH"], "key XSECRETABCD-EFGH-IJKL end", "key [redacted][redacted] end"),
                (["XSECRET", "EFGH"], "key XSECRETABCD-EFGH-IJKL-MNOP end", "key [redacted][redacted] end"),
                (["XSECRET", "YSECRET"], "key XSECRETABCD-EFGH-IJKLYSECRET end", "key [redacted][redacted][redacted] end"),
                (["XSECRET", "YSECRET", "EFGH"], "key XSECRETABCD-EFGH-IJKLYSECRET end", "key [redacted][redacted][redacted] end"),
                (["XSECRET", "ABCD"], "key XSECRETABCD-EFGH-IJKL end", "key [redacted][redacted] end"),
                (["XSECRET", "abcd"], "key XSECRETabcg1-abcd-1234 end", "key [redacted] end"),  # XSECRETabcg1 is a serial (#167)
                (["XSECRET", "GH-IJ"], "key XSECRETABCD-EFGH-IJKL-MNOP end", "key [redacted][redacted] end"),
                (["XSECRET"], "a XSECRET b XSECRETABCD-EFGH-IJKL-MNOP end", "a [redacted] b [redacted][redacted] end"),
                (["XSECRET", "EFGH"], "a XSECRET EFGH b XSECRETABCD-EFGH-IJKL end", "a [redacted] [redacted] b [redacted][redacted] end"),
                (["XSECRET-ab", "GHIJ"], "key XSECRET-abCDEF-GHIJ-KLMN end", "key [redacted] end"),
                (["ab-YSECRET", "GHIJ"], "key CDEF-GHIJ-KLMNab-YSECRET end", "key [redacted] end"),
                # A value's start does not start a key, nor its end end one, as a letter beside a key does not.
                (["CDEF"], "key abCDEF-GHIJ-KLMN end", "key ab[redacted]-GHIJ-KLMN end"),
                (["KLMN"], "key CDEF-GHIJ-KLMNab end", "key CDEF-GHIJ-[redacted]ab end"),
                # A control character in the text is not taken for a value's edge.
                (["XSECRET"], "key ABCD\x01-EFGH-IJKL end", "key ABCD\x01-EFGH-IJKL end")):
            r = sbom.Redactor((), (), values)
            self.assertEqual(r(text), expected, (values, text))
            self.assertEqual((r(r(text)), r.leaks({"v": r(text)})), (r(text), []), (values, text))
        # The kit's own lower-case hex in a key's shape stays beside a recorded value, as it does without one.
        self.assertEqual(sbom.Redactor((), (), ["XSECRET"])("XSECRETdead-beef-cafe-1234 x"), "[redacted]dead-beef-cafe-1234 x")
        self.assertEqual(sbom.Redactor((), (), ["ef01"])("id abcd-ef01-cdef-1234 end"), "id abcd-[redacted]-cdef-1234 end")
        # A value after a marker is found too.
        self.assertEqual(sbom.Redactor((), (), ["swordfish"])("C:\\Users\\jdoe\\x; licence swordfish"), "[redacted]; licence [redacted]")
        self.assertEqual(sbom.Redactor((), (), ["swordfish"])("swordfish [redacted] swordfish"), "[redacted] [redacted] [redacted]")

    def test_values_that_overlap_or_sit_inside_a_serial_leave_nothing_of_either(self):
        """#167: recorded values that overlap are all found, and a value inside a serial number leaves nothing of the serial, as #134
        does for a licence key: a value's start may end a serial and its end may start one."""
        for values, text, expected in (
                (["AAAA"], "x AAAAAA y", "x [redacted] y"),
                (["ABCD-EF", "EF-GHIJ"], "x ABCD-EF-GHIJ y", "x [redacted] y"),
                (["1234"], "sn QRSTUV1234 end", "sn [redacted] end"),
                (["1234"], "sn qrstuv1234 end", "sn [redacted] end"),
                (["4567"], "sn M12X34567 end", "sn [redacted] end"),
                (["4567"], "sn m12x34567 end", "sn [redacted] end"),
                (["B96BB27"], "sn C9B1B96BB2783BB0F6 end", "sn [redacted] end"),
                (["4567"], "sn M12X345678 end", "sn [redacted] end"),
                (["dusm", "SM/b59"], "WSLSKhdusm/B59X83997", "WSLSKh[redacted]"),
                (["3cabA99A", "9da33cab"], "791a-9da33cabA99A67925", "791a-[redacted]"),
                # A value that begins another ends a key or a serial where the longer one is found, as it does alone (#171 review).
                (["xsecret", "XSECRETAB"], "key XSECRETABCD-EFGH-IJKL end", "key [redacted] end"),
                (["abcd", "abcdEF"], "sn abcdEF1234567890 end", "sn [redacted] end"),
                # Every value that begins a longer one ends a shape there, and so does each value's own end (#173).
                (["abcd", "abcdEF", "abcdEFGH"], "sn abcdEF1234567890 end", "sn [redacted] end"),
                (["E-FGHI-JK", "E-FG", "OP-QR"], "key ABCDE-FGHI-JKLMNOP-QRST-UVWX end", "key [redacted] end"),
                # The middle value's end, not only the shortest's or the longest's, and a value found alone before the longer one (#178).
                (["xsec", "XSECRET", "XSECRETABC"], "key XSECRETABCD-EFGH-IJKL end", "key [redacted] end"),
                (["abcd", "abcdEF"], "sn abcd abcdEF1234567890 end", "sn [redacted] [redacted] end"),
                # A value's start ends a serial; it does not start one (#178).
                (["1234"], "sn \u00e9ABCDEF1234XYZ567 end", "sn \u00e9ABCDEF[redacted]XYZ567 end"),
                # Between those edges a serial still needs its shape: ten or more capitals and digits with both, the same in lower case
                # with a letter beyond f, or the NI shape from a value's end (or the run's start) to a value's start (or the run's end).
                (["1234"], "sn abcdef1234 end", "sn abcdef[redacted] end"),
                (["1234"], "sn QRSTU1234 end", "sn QRSTU[redacted] end"),
                (["7890"], "sn a12b34567890 end", "sn a12b3456[redacted] end"),
                (["ABCDEF"], "sn ca12b34567ABCDEF end", "sn ca12b34567[redacted] end"),
                (["0bdb-7"], "726f-0bdb-78cf7733D31A07314", "726f-[redacted]8cf7733D31A07314"),
                (["/C90B", "y/C90B201"], "key/C90B20107b", "ke[redacted]07b")):
            r = sbom.Redactor((), (), values)
            self.assertEqual(r(text), expected, (values, text))
            self.assertEqual((r(r(text)), r.leaks({"v": r(text)})), (r(text), []), (values, text))

    def test_a_licence_key_that_shares_a_group_with_the_run_before_it_is_taken_off(self):
        """#169: a value's start can end one run of the key shape and a value's end start the next inside the same group, so the key
        that starts there is tried too. The other rows hold the edges of #134: the upper-case search stays inside its run, a \\x02 in
        the text is not a value's start, and two marks together inside a group or beside a hyphen are passed over."""
        for values, text, expected in (
                (["E-FGHI-JK", "OP-QR"], "key ABCDE-FGHI-JKLMNOP-QRST-UVWX end", "key [redacted] end"),
                # KLMN ends where OP-QR starts, so the run ends at a value's end, which comes first in the view.
                (["E-FGHI-JK", "KLMN", "OP-QR"], "key ABCDE-FGHI-JKLMNOP-QRST-UVWX end", "key [redacted] end"),
                # LMNO starts where E-FGHI-JK ends, so only the retry after a value's start finds LMNOP-QRST-UVWX (#171 review).
                (["E-FGHI-JK", "LMNO", "OP-QR"], "key ABCDE-FGHI-JKLMNOP-QRST-UVWX end", "key [redacted] end"),
                (["XSECRET"], "commit dead-beef-cafe then ABCD-EFGH-IJKL", "commit dead-beef-cafe then [redacted]"),
                (["EFGH"], "key a\x02ABCD-EFGH-IJKL end", "key a\x02[redacted] end"),
                (["ABCD-EF", "GH-IJ"], "key ABCD-EFGH-IJKL-MNOP end", "key [redacted] end"),
                (["CD-EFGH", "-IJKL"], "key ABCD-EFGH-IJKL-MNOP end", "key [redacted] end"),
                # A run counts whole, so lower-case groups joined to a key across a value's hyphen go with it.
                (["b-ee"], "ARUP-GGVG-YHWJb-eeef-bdfe", "[redacted]")):
            r = sbom.Redactor((), (), values)
            self.assertEqual(r(text), expected, (values, text))
            self.assertEqual((r(r(text)), r.leaks({"v": r(text)})), (r(text), []), (values, text))

    def test_each_retry_mark_and_each_run_a_value_cuts_is_looked_at_once(self):
        """#171 review: _key_spans retries each mark once and _serial_spans looks at each run of letters and digits once. Without
        either, these grow faster than linearly (here 25 s and 47 s, instead of 0.05 s and 0.03 s), with the same output."""
        key = "ABCDE-FGHI-JKLMNOP-QRST-UVWX"
        for values, text in ((["E-FGHI-JK", "OP-QR"], "-".join([key] * 3500)), (["AAAA"], "A" * 20000)):
            start = time.monotonic()
            self.assertEqual(sbom.Redactor((), (), values)(text), "[redacted]", values)
            self.assertLess(time.monotonic() - start, 5, values)

    def test_values_that_begin_another_do_not_add_memory_for_each_place_they_are_found(self):
        """#173: such a value adds only the places where it ends, so the peak does not grow with how many there are. A span for each
        value and each place took 4 times the memory of one value with 16 nested values on 20 kB of A (1,833 MB against 330 MB on
        1 MB), and building every end before the set took about twice (#178). The peak is measured from where this test starts it, and
        a trace that was already on, as under python -X tracemalloc, is left on (#178)."""
        peaks, tracing = [], tracemalloc.is_tracing()
        for values in (["AAAA"], ["A" * k for k in range(4, 20)]):
            r = sbom.Redactor((), (), values)
            tracemalloc.start()
            tracemalloc.reset_peak()
            before = tracemalloc.get_traced_memory()[0]
            try:
                self.assertEqual(r("A" * 20000), "[redacted]")
                peaks.append(tracemalloc.get_traced_memory()[1] - before)
            finally:
                if not tracing:
                    tracemalloc.stop()
        self.assertLess(peaks[1], 1.5 * peaks[0], peaks)

    def test_forward_slash_mixed_separator_and_spaced_paths_are_redacted(self):
        reg = registry({
            (64, f"{PROFILES}\\S-1-5-21-1-1005"): {"ProfileImagePath": "D:\\Profiles\\Jane  Doe"},
            (64, f"{UNINSTALL}\\Fwd"): {"DisplayName": "Fwd (C:/Users/jdoe/AppData/Local/Tool)"},
            (64, f"{UNINSTALL}\\Mixed"): {"DisplayName": "Mixed (c:\\users/jdoe\\bin)"},
            (64, f"{UNINSTALL}\\Spaced"): {"DisplayName": "Spaced (D:\\Profiles\\Jane  Doe\\bin)", "Publisher": "Jane  Doe"},
            (64, f"{UNINSTALL}\\Moved"): {"DisplayName": "Moved (D:/Profiles/Jane  Doe/x)"},
            (64, f"{UNINSTALL}\\Url"): {"DisplayName": "Site", "Publisher": "https://example.com/users/team"},
        })
        r = sbom.Redactor.for_machine(reg, ENV)
        programs = sbom.installed_programs(reg, r)
        text = json.dumps(programs)
        for leak in ("jdoe", "AppData", "Jane", "Doe", "Profiles"):
            self.assertNotIn(leak, text)
        self.assertIn(("Site", "", "https://example.com/users/team"), programs)
        self.assertEqual(r("C:/Users/jdoe/AppData/Local/Tool"), "[redacted]")
        self.assertEqual(r.inventory_leaks(sbom.build_inventory([], [("C:/Users/x/Tool", "", "")], "0.1.0")), ["C:/Users/x/Tool"])

    def test_short_account_names_do_not_corrupt_the_kit_s_own_values(self):
        r = sbom.Redactor(["pro", "vcs", "kit", "machine", "Q3", "14", "running"])
        receipt = {"schema": "ecosystem-filing-detection@1", "kit": {"name": sbom.KIT_NAME},
                   "capabilities": {"refusalReasons": ["vipm-not-pro"]}, "vipm": {"state": "pro", "edition": "Pro by pro"},
                   "labview": {"target": PINS["labview"]["label"], "probe": {"labviewClose": "still-running"}},
                   "python": {"pinned": "3.14.4"}, "vscode": {"scope": "machine"}}
        out = r.deep(receipt)
        self.assertEqual(out["capabilities"]["refusalReasons"], ["vipm-not-pro"])
        self.assertEqual((out["vipm"]["state"], out["kit"]["name"]), ("pro", sbom.KIT_NAME))
        self.assertEqual((out["labview"], out["python"], out["vscode"]), (receipt["labview"], receipt["python"], receipt["vscode"]))
        self.assertEqual(out["vipm"]["edition"], "[redacted] by [redacted]")
        doc = sbom.build_inventory(PINS["pluginsCopies"], [("App", "1", "Vendor")], "0.1.0")
        self.assertEqual(r.inventory_leaks(doc), [])

    def test_build_and_validate(self):
        programs, redact = self.programs()
        doc = sbom.build_inventory(PINS["pluginsCopies"], programs, "0.1.0", "ab" * 32)
        self.assertEqual(sbom.validate_inventory(doc), [])
        self.assertEqual(redact.inventory_leaks(doc), [])
        self.assertEqual((doc["bomFormat"], doc["specVersion"], doc["version"]), ("CycloneDX", "1.5", 1))
        subjects = [next(p["value"] for p in c["properties"] if p["name"] == "ecosystem:subject") for c in doc["components"]]
        self.assertEqual(subjects, ["2", "2"] + ["3"] * len(programs) + ["4"])
        ie = doc["components"][0]
        self.assertEqual(ie["purl"], f"pkg:github/labview-benchmark-actor-plugins/labview-icon-editor@{PINS['pluginsCopies'][0]['commit']}")
        self.assertEqual(ie["version"], PINS["pluginsCopies"][0]["commit"])
        kit = doc["components"][-1]
        self.assertEqual((kit["name"], kit["version"], kit["hashes"]), (sbom.KIT_NAME, "0.1.0", [{"alg": "SHA-256", "content": "ab" * 32}]))
        self.assertNotIn("timestamp", json.dumps(doc))
        self.assertEqual(sbom.build_inventory(PINS["pluginsCopies"], programs, "0.1.0", "ab" * 32), doc)
        self.assertNotEqual(sbom.build_inventory([], programs, "0.1.0")["serialNumber"], doc["serialNumber"])

    def test_the_structural_check_finds_each_fault(self):
        good = sbom.build_inventory(PINS["pluginsCopies"], [("A", "1", "P")], "0.1.0")
        faults = {
            "bomFormat": dict(good, bomFormat="SPDX"),
            "specVersion": dict(good, specVersion="1.4"),
            "metadata": dict(good, metadata=[]),
            "components is not a list": dict(good, components={}),
            "type": dict(good, components=[{"type": "program", "name": "x"}]),
            "type: []": dict(good, components=[{"type": [], "name": "x"}]),
            "type: {}": dict(good, components=[{"type": {}, "name": "x"}]),
            "metadata.component has no valid": dict(good, metadata=dict(good["metadata"], component={"type": [], "name": "m"})),
            "no name": dict(good, components=[{"type": "application", "name": " "}]),
            "repeats the bom-ref": dict(good, components=[{"type": "file", "name": "a", "bom-ref": "r"}, {"type": "file", "name": "b", "bom-ref": "r"}]),
            "serialNumber": dict(good, serialNumber="12"),
            "version is not": dict(good, version=0),
        }
        for words, doc in faults.items():
            errors = sbom.validate_inventory(doc)
            self.assertTrue(any(words in e for e in errors), (words, errors))
        self.assertEqual(sbom.validate_inventory([]), ["the document is not a JSON object"])


class Setup(unittest.TestCase):
    """INST-REQ-114 to 123: the whole setup on a fake machine."""

    def test_full_machine_writes_the_three_files_and_nothing_else(self):
        w = World(self)
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        files = sorted(str(p.relative_to(w.data)).replace("\\", "/") for p in w.data.rglob("*")
                       if p.is_file() and not str(p.relative_to(w.data)).startswith("plugins"))
        self.assertEqual(files, ["filing.json", "receipts/detection.json", "sbom/inventory.cdx.json"])
        filing = w.read("filing.json")
        self.assertEqual(filing["pluginsCopies"], [str(w.data / "plugins" / c["name"]) for c in PINS["pluginsCopies"]])
        self.assertEqual(sbom.validate_filing(filing, "2026 Q3 64-bit"), [])
        inv = w.read("sbom/inventory.cdx.json")
        self.assertEqual(sbom.validate_inventory(inv), [])
        receipt = w.read("receipts/detection.json")
        self.assertEqual(receipt["capabilities"], {"vipmPro": True, "labview": True, "labviewActivation": True,
                                                   "prerequisitesMet": True, "refusalReasons": []})
        self.assertEqual(receipt["extension"], {"id": PINS["extension"]["id"], "source": PINS["extension"]["source"],
                                                "state": "skipped", "reason": provision.EXTENSION_SKIPPED})
        self.assertEqual(receipt["steps"]["extension"], {"state": "skipped", "reason": provision.EXTENSION_SKIPPED})
        self.assertEqual(receipt["filingJson"], {"state": "current"})
        # The elevated kit never installs or lists VS Code extensions: they would land in the administrator's profile.
        self.assertFalse([c[0] for c in w.run.calls if {"--install-extension", "--list-extensions"} & set(c[0])])
        self.assertEqual(w.fetched, [])
        self.assertNotIn("machine.cdx.json", log)

    def test_no_serial_user_name_or_user_path_reaches_any_file(self):
        w = World(self)
        w.setup()
        for p in w.data.rglob("*.json"):
            text = p.read_text(encoding="utf-8")
            for leak in ("jdoe", "mrossi", "M12X34567", "INSTALLATION", "installation_id", "Jane Doe", "ABCDE-12345"):
                self.assertNotIn(leak, text, p.name)
            # filing.json holds the copies' paths, which here sit under the test's temporary folder; the other two hold no path.
            if p.name != "filing.json":
                self.assertNotIn(":\\\\", text, p.name)
                self.assertNotIn("Users", text, p.name)

    def test_the_rerun_is_idempotent(self):
        w = World(self)
        self.assertEqual(w.setup()[0], 0)
        before = w.snapshot()
        first = len(w.run.calls)
        time.sleep(0.05)
        code, log = w.setup()
        self.assertEqual(code, 0)
        self.assertEqual(w.snapshot(), before)
        self.assertEqual(log.count("unchanged:"), 3, log)
        rerun = [c[0] for c in w.run.calls[first:]]
        self.assertFalse([a for a in rerun if {"clone", "fetch", "checkout", "--install-extension"} & set(a)], rerun)

    def test_a_repair_rewrites_from_the_machine_as_it_is(self):
        w = World(self)
        w.setup()
        (w.data / "filing.json").write_text("{}", encoding="utf-8")
        w.reg.keys[(64, f"{UNINSTALL}\\New")] = {"DisplayName": "New App", "DisplayVersion": "1"}
        code, log = w.setup()
        self.assertEqual(code, 0)
        self.assertEqual(sbom.validate_filing(w.read("filing.json")), [])
        self.assertIn("New App", [c["name"] for c in w.read("sbom/inventory.cdx.json")["components"]])
        self.assertIn("unchanged: receipts\\detection.json", log)

    def test_refusal_path_community_and_no_ni_still_writes_everything_and_exits_0(self):
        reg = registry({(64, f"{LV_KEY}\\26.0"): None, (32, f"{LV_KEY}\\24.0"): None})
        w = World(self, reg=reg, vipm=Result(exit_code=6, stderr=COMMUNITY_TEXT))
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        caps = w.read("receipts/detection.json")["capabilities"]
        self.assertEqual(caps, {"vipmPro": False, "labview": False, "labviewActivation": False, "prerequisitesMet": False,
                                "refusalReasons": ["vipm-not-pro", "labview-absent"]})
        self.assertEqual(sbom.validate_filing(w.read("filing.json"), "2026 Q3 64-bit"), [])
        self.assertEqual(sbom.validate_inventory(w.read("sbom/inventory.cdx.json")), [])
        self.assertIn("filing prerequisites not met: vipm-not-pro, labview-absent", log)
        self.assertFalse([c for c in w.run.calls if c[0][0] == CLI])

    def test_refusal_reasons_for_an_absent_vipm_and_an_unproven_activation(self):
        w = World(self, files={LV_DIR + "LabVIEW.exe", CLI, CODE, NODE, PY, GIT})
        code, _ = w.setup()
        self.assertEqual(code, 0)
        receipt = w.read("receipts/detection.json")
        self.assertEqual(receipt["capabilities"]["refusalReasons"], ["vipm-absent", "labview-activation-not-proven"])
        self.assertEqual((receipt["labview"]["probe"]["state"], receipt["labview"]["probe"]["reason"]), ("not-run", "probe-vi-missing"))

    def test_a_changed_probe_vi_leaves_the_activation_unproven(self):
        w = World(self)
        w.vi_problem = "sha256-mismatch"
        code, _ = w.setup()
        self.assertEqual(code, 0)
        receipt = w.read("receipts/detection.json")
        self.assertEqual(receipt["capabilities"]["refusalReasons"], ["labview-activation-not-proven"])
        self.assertEqual(receipt["labview"]["probe"]["reason"], "probe-vi-sha256-mismatch")
        self.assertFalse([c for c in w.run.calls if c[0][0] == CLI])

    def test_vi_server_tcp_ip_off_leaves_the_activation_unproven_without_a_cli_call(self):
        w = World(self)
        w.ini = b"[LabVIEW]\r\nserver.tcp.port=3363\r\n"
        code, _ = w.setup()
        self.assertEqual(code, 0)
        receipt = w.read("receipts/detection.json")
        caps, probe = receipt["capabilities"], receipt["labview"]["probe"]
        self.assertEqual((caps["prerequisitesMet"], caps["labviewActivation"], caps["refusalReasons"]),
                         (False, False, ["labview-activation-not-proven"]))
        self.assertEqual((probe["state"], probe["reason"], probe["exitCode"]), ("not-run", "vi-server-tcp-off", None))
        self.assertFalse([c for c in w.run.calls if c[0][0] == CLI])

    def test_the_probe_closes_the_labview_it_started_and_the_close_leaves_the_activation_as_it_was(self):
        # ecosystem#183: on the VM, a cold run that passed left the 26.3.3 the probe had started running, on port 3363.
        for probe, met in ((ok("42"), True), (Result(timed_out=True), False)):
            for close, after, closed in ((ok(), [LV_2025], "closed"), (Result(exit_code=1), [LV_2025, LV_EXE], "close-failed")):
                w = World(self, probe=probe)
                w.images, w.close = [[LV_2025], [LV_2025, LV_EXE], after], close
                code, _ = w.setup()
                self.assertEqual(code, 0)
                receipt = w.read("receipts/detection.json")
                caps, p = receipt["capabilities"], receipt["labview"]["probe"]
                self.assertEqual((caps["prerequisitesMet"], caps["labviewActivation"]), (met, met))
                self.assertEqual((p["state"], p["labviewWasRunning"], p["labviewClose"]), ("passed" if met else "failed", False, closed))
                self.assertEqual([c[0] for c in w.run.calls if "CloseLabVIEW" in c[0]], [CLOSE])
        # A LabVIEW the user had open stays open.
        w = World(self)
        w.images = [[LV_EXE]]
        self.assertEqual(w.setup()[0], 0)
        p = w.read("receipts/detection.json")["labview"]["probe"]
        self.assertEqual((p["state"], p["labviewWasRunning"], p["labviewClose"]), ("passed", True, "not-started-by-probe"))
        self.assertFalse([c for c in w.run.calls if "CloseLabVIEW" in c[0]])

    def test_a_probe_that_finds_labview_on_its_retry_proves_the_activation(self):
        answers = [NOT_CONNECTED, ok("42")]
        w = World(self, probe=lambda argv: answers.pop(0))
        w.images = [[], [LV_EXE], []]
        self.assertEqual(w.setup()[0], 0)
        receipt = w.read("receipts/detection.json")
        caps, p = receipt["capabilities"], receipt["labview"]["probe"]
        self.assertEqual((caps["prerequisitesMet"], caps["labviewActivation"]), (True, True))
        self.assertEqual((p["state"], p["retry"], p["labviewWasRunning"], p["labviewClose"]), ("passed", "retried", False, "closed"))
        self.assertEqual(len([c for c in w.run.calls if "RunVI" in c[0]]), 2)

    def test_missing_vscode_and_node_are_installed_from_their_pins(self):
        reg = registry({(64, detect.VSCODE_SYSTEM_KEY): None, (64, detect.NODE_KEY): None})
        w = World(self, reg=reg, files={VIPM, LV_DIR + "LabVIEW.exe", CLI, VI, PY, GIT})

        def install_code(argv):
            w.reg.keys[(64, detect.VSCODE_SYSTEM_KEY)] = {"InstallLocation": CODE_DIR, "DisplayVersion": "1.150.0"}
            w.files.add(CODE)
            return ok()

        def install_node(argv):
            w.reg.keys[(64, detect.NODE_KEY)] = {"InstallPath": "C:\\Program Files\\nodejs\\"}
            w.files.add(NODE)
            return Result(exit_code=3010)

        w.run.rules[:0] = [(lambda a: a[0].endswith("VSCodeSetup-x64.exe"), install_code), (has("/i"), install_node)]
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertEqual(w.fetched, [PINS["vscode"]["url"], PINS["node"]["url"]])
        # ecosystem#112: into a new folder of its own in the admin-only downloads folder under ProgramData, each checked again just
        # before it runs, then deleted with its folder.
        downloads = w.data / "downloads"
        self.assertEqual([Path(p).name for p in w.fetched_to], ["VSCodeSetup-x64.exe", "node-x64.msi"])
        folders = [Path(p).parent for p in w.fetched_to]
        self.assertEqual([f.parent for f in folders], [downloads, downloads])
        self.assertNotEqual(folders[0], folders[1])
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", f.name) for f in folders), folders)
        # Each is made like the root, with the allowlist set as it is created, never with a plain mkdir (Copilot on 7dd21a2).
        self.assertEqual([Path(p) for p in w.secured], [w.data, w.data / "receipts", w.data / "sbom", w.data / "plugins", downloads, *folders])
        self.assertEqual(os.listdir(downloads), [])
        self.assertEqual(w.verified, w.fetched_to)
        steps = w.read("receipts/detection.json")["steps"]
        self.assertEqual({k: v["state"] for k, v in steps.items()},
                         {"vscode": "ready", "node": "ready", "git": "ready", "extension": "skipped", "pluginsCopies": "ready"})
        self.assertIn("vscode: installed", log)
        vscode = next(c[0] for c in w.run.calls if c[0][0].endswith("VSCodeSetup-x64.exe"))
        self.assertEqual(vscode, [w.fetched_to[0], *provision.VSCODE_ARGS])
        msi = next(c[0] for c in w.run.calls if "/i" in c[0])
        self.assertEqual((msi[0], msi[2:]), ("C:\\Windows\\System32\\msiexec.exe", [w.fetched_to[1], "/qn", "/norestart", "ALLUSERS=1"]))
        # The next run finds everything present: the receipt (and the other files) keep their bytes.
        before = w.snapshot()
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertIn("vscode: present", log)
        self.assertEqual(log.count("unchanged:"), 3, log)
        self.assertEqual(w.snapshot(), before)

    # ecosystem#108: the kit installs the pinned Git for Windows when no Git is found in a machine location, like the VS Code and
    # Node installers (ecosystem#112), and a Git that is found is never replaced.
    def test_missing_git_is_installed_from_its_pin(self):
        w = World(self, git=False)

        def install_git(argv):
            w.files.add(GIT)
            return ok()

        w.run.rules[:0] = [(lambda a: a[0].endswith("Git-2.56.1.2-64-bit.exe"), install_git)]
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertEqual([Path(p).name for p in w.read("filing.json")["pluginsCopies"]], ["labview-icon-editor", "actor-framework"])
        self.assertEqual(w.fetched, [PINS["git"]["url"]])
        downloads = w.data / "downloads"
        self.assertEqual([Path(p).name for p in w.fetched_to], ["Git-2.56.1.2-64-bit.exe"])
        folder = Path(w.fetched_to[0]).parent
        self.assertEqual((folder.parent, os.listdir(downloads)), (downloads, []))
        self.assertEqual([Path(p) for p in w.secured], [w.data, w.data / "receipts", w.data / "sbom", w.data / "plugins", downloads, folder])
        self.assertEqual(w.verified, w.fetched_to)
        installer = next(c[0] for c in w.run.calls if c[0][0].endswith("Git-2.56.1.2-64-bit.exe"))
        self.assertEqual(installer, [w.fetched_to[0], *provision.GIT_ARGS])
        self.assertIn("git: installed", log)
        receipt = w.read("receipts/detection.json")
        self.assertEqual((receipt["steps"]["git"], receipt["steps"]["pluginsCopies"]), ({"state": "ready"}, {"state": "ready"}))
        self.assertEqual((receipt["git"]["present"], receipt["git"]["version"]), (True, "2.53.0"))
        text = (w.data / "receipts" / "detection.json").read_text(encoding="utf-8")
        self.assertNotIn(":\\\\", text)
        self.assertNotIn("Users", text)
        # The next run finds Git present: nothing is downloaded and the files keep their bytes.
        before = w.snapshot()
        time.sleep(0.05)
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertIn("git: present", log)
        self.assertNotIn("git: installed", log)
        self.assertEqual(w.fetched, [PINS["git"]["url"]])
        self.assertEqual(w.snapshot(), before)

    def test_a_failed_git_install_keeps_the_git_missing_handling(self):
        w = World(self, git=False)
        w.run.rules[:0] = [(lambda a: a[0].endswith("Git-2.56.1.2-64-bit.exe"), lambda a: Result(exit_code=1))]
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertFalse((w.data / "filing.json").exists())
        receipt = w.read("receipts/detection.json")
        self.assertEqual(receipt["steps"]["git"], {"state": "failed", "reason": "exit-code", "exitCode": 1})
        self.assertEqual(receipt["steps"]["pluginsCopies"], {"state": "failed", "reason": "git-missing"})
        self.assertIn("git: failed (exit-code)", log)
        self.assertEqual(os.listdir(w.data / "downloads"), [])

    def test_git_installed_but_not_found_afterwards_is_a_failure(self):
        w = World(self, git=False)
        w.run.rules[:0] = [(lambda a: a[0].endswith("Git-2.56.1.2-64-bit.exe"), lambda a: ok())]
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        steps = w.read("receipts/detection.json")["steps"]
        self.assertEqual(steps["git"], {"state": "failed", "reason": "not-found-after-install"})
        self.assertEqual(steps["pluginsCopies"], {"state": "failed", "reason": "git-missing"})
        self.assertIn("git: failed (not-found-after-install)", log)

    def test_existing_git_is_never_installed_or_replaced(self):
        w = World(self)
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertEqual(w.fetched, [])
        self.assertIn("git: present", log)
        self.assertEqual([c[0] for c in w.run.calls if c[0][0].endswith("Git-2.56.1.2-64-bit.exe")], [])

    def test_a_failed_download_is_a_failed_step_and_the_files_are_still_written(self):
        reg = registry({(64, detect.NODE_KEY): None})
        w = World(self, reg=reg, files={VIPM, LV_DIR + "LabVIEW.exe", CLI, VI, PY, GIT, CODE})

        def refuse(pin, dest):
            raise provision.FetchError("sha256-mismatch")
        w.m.fetch = refuse
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertEqual(w.read("receipts/detection.json")["steps"]["node"], {"state": "failed", "reason": "sha256-mismatch"})
        self.assertIn("failed steps: node", log)
        self.assertTrue((w.data / "sbom" / "inventory.cdx.json").is_file())

    def test_a_file_that_cannot_be_written_ends_with_exit_3_and_no_new_receipt(self):
        w = World(self)
        (w.data / "filing.json").mkdir(parents=True)
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        self.assertIn("wrote: sbom\\inventory.cdx.json", log)
        self.assertIn("could not write filing.json", log)
        self.assertFalse((w.data / "receipts" / "detection.json").exists())

    def test_a_copy_with_local_changes_is_left_alone_and_not_listed(self):
        w = World(self)
        w.setup()
        w.dirty.add("actor-framework")
        first = len(w.run.calls)
        code, _ = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        filing = w.read("filing.json")
        self.assertEqual([Path(p).name for p in filing["pluginsCopies"]], ["labview-icon-editor"])
        self.assertEqual([c["name"] for c in w.read("sbom/inventory.cdx.json")["components"] if c["bom-ref"].startswith("plugins-copy:")],
                         ["labview-icon-editor"])
        copies = w.read("receipts/detection.json")["pluginsCopies"]
        self.assertEqual(copies[1]["reason"], "local-changes")
        touched = [c[0] for c in w.run.calls[first:] if {"fetch", "checkout"} & set(c[0])]
        self.assertFalse([a for a in touched if a[a.index("-C") + 1].endswith("actor-framework")], touched)

    def test_an_untracked_file_in_a_copy_counts_as_a_local_change(self):
        w = World(self)
        w.setup()
        w.untracked.add("labview-icon-editor")
        code, _ = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertEqual([Path(p).name for p in w.read("filing.json")["pluginsCopies"]], ["actor-framework"])
        self.assertEqual(w.read("receipts/detection.json")["pluginsCopies"][0]["reason"], "local-changes")

    def test_an_existing_copy_that_is_not_admin_only_is_never_run_by_git(self):
        w = World(self)
        w.setup()
        w.untrusted["actor-framework"] = "owner"
        first = len(w.run.calls)
        code, _ = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertEqual([Path(p).name for p in w.read("filing.json")["pluginsCopies"]], ["labview-icon-editor"])
        self.assertEqual(w.read("receipts/detection.json")["pluginsCopies"][1]["reason"], "untrusted-owner")
        git_on_af = [c[0] for c in w.run.calls[first:] if c[0][0] == GIT and any(a.endswith("actor-framework") for a in c[0])]
        self.assertEqual(git_on_af, [])
        self.assertIn((str(w.data / "plugins" / "labview-icon-editor"), True), w.trust_checks)

    def test_a_copy_whose_git_metadata_points_elsewhere_is_never_run_by_git(self):
        w = World(self)
        w.setup()
        ie, af = (w.data / "plugins" / c["name"] for c in PINS["pluginsCopies"])
        shutil.rmtree(ie / ".git")
        (ie / ".git").write_text("gitdir: C:\\Users\\Public\\evil\n", encoding="utf-8")
        (af / ".git" / "commondir").write_text("C:\\Users\\Public\\evil\n", encoding="utf-8")
        first = len(w.run.calls)
        code, _ = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertEqual({c["reason"] for c in w.read("receipts/detection.json")["pluginsCopies"]}, {"untrusted-indirect-git"})
        self.assertFalse([c[0] for c in w.run.calls[first:] if c[0][0] == GIT and "--version" not in c[0]])

    def record_lookups(self, w):
        events = []
        trust, isdir, isfile = w.m.trust, w.m.isdir, w.m.isfile
        w.m.trust = lambda run, path, *a: events.append(("trust", path)) or trust(run, path, *a)
        w.m.isdir = lambda path: events.append(("look", path)) or isdir(path)
        w.m.isfile = lambda path: events.append(("look", path)) or isfile(path)
        return events

    def test_a_link_at_a_copy_s_path_is_refused_without_anything_behind_it_being_looked_at(self):
        w = World(self)
        name = PINS["pluginsCopies"][0]["name"]
        outside = w.root / "outside"
        (outside / ".git").mkdir(parents=True)
        (outside / ".git" / "commondir").write_text("C:\\Users\\Public\\evil\n", encoding="utf-8")
        (outside / ".git" / "index").write_bytes(b"DIRC")
        (w.data / "plugins").mkdir(parents=True)
        copy = w.data / "plugins" / name
        _link_folder(outside, copy)
        events = self.record_lookups(w)
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        copies = {c["name"]: c for c in w.read("receipts/detection.json")["pluginsCopies"]}
        self.assertEqual(copies[name]["reason"], "untrusted-reparse-point")
        self.assertFalse([e for e in events if e[1] == str(copy) or e[1].startswith(str(copy) + os.sep)], events)
        self.assertFalse([c[0] for c in w.run.calls if c[0][0] == GIT and any(name in a for a in c[0])])
        self.assertEqual(sorted(p.relative_to(outside).as_posix() for p in outside.rglob("*")),
                         [".git", ".git/commondir", ".git/index"])

    def test_a_file_or_an_unreadable_entry_at_a_copy_s_path_is_refused_before_anything_else(self):
        w = World(self)
        a, b = (c["name"] for c in PINS["pluginsCopies"][:2])
        (w.data / "plugins").mkdir(parents=True)
        (w.data / "plugins" / a).write_text("not a copy", encoding="utf-8")
        denied = str(w.data / "plugins" / b)
        lstat = os.lstat

        def deny(path, *args, **kwargs):
            if os.fspath(path) == denied:
                raise PermissionError(13, "denied", path)
            return lstat(path, *args, **kwargs)

        events = self.record_lookups(w)
        with mock.patch.object(provision.os, "lstat", deny):
            code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        copies = {c["name"]: c for c in w.read("receipts/detection.json")["pluginsCopies"]}
        self.assertEqual((copies[a]["reason"], copies[b]["reason"]), ("not-a-copy", "untrusted-unreadable"))
        for name in (a, b):
            path = str(w.data / "plugins" / name)
            self.assertFalse([e for e in events if e[1] == path or e[1].startswith(path + os.sep)], events)
            self.assertFalse([c[0] for c in w.run.calls if c[0][0] == GIT and any(name in x for x in c[0])])

    def test_an_existing_copy_is_trusted_before_anything_below_it_is_looked_at(self):
        w = World(self)
        w.setup()
        events = self.record_lookups(w)
        w.setup()
        for copy in PINS["pluginsCopies"]:
            path = str(w.data / "plugins" / copy["name"])
            mine = [e for e in events if e[1] == path or e[1].startswith(path + os.sep)]
            self.assertEqual(mine[0], ("trust", path), mine)
            self.assertIn(("look", os.path.join(path, ".git")), mine)

    def test_a_file_or_a_link_in_place_of_a_kit_folder_stops_the_run_with_its_reason(self):
        # downloads is checked only by secure_dir: test_a_downloads_folder_that_cannot_be_made_admin_only_stops_the_run_before_anything_is_downloaded.
        for sub in ("receipts", "sbom", "plugins"):
            w = World(self)
            w.data.mkdir(parents=True)
            (w.data / sub).write_bytes(b"")
            code, log = w.setup()
            self.assertEqual(code, provision.EXIT_STEP_FAILED, (sub, log))
            self.assertIn(f"refusing to run: {sub} is not admin-only (not-a-folder); nothing was written", log)
            self.assertEqual((w.snapshot(), w.fetched), ({}, []), sub)
        w = World(self)
        gone = w.root / "gone"
        gone.mkdir()
        w.data.mkdir(parents=True)
        _link_folder(gone, w.data / "plugins")
        gone.rmdir()
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        self.assertIn("refusing to run: plugins is not admin-only (reparse-point); nothing was written", log)
        self.assertNotIn(str(w.data / "plugins"), [p for p, _ in getattr(w, "trust_checks", [])])

    def test_the_programdata_folder_is_made_admin_only_and_an_untrusted_subfolder_stops_the_run(self):
        w = World(self)
        self.assertEqual(w.setup()[0], 0)
        self.assertEqual([Path(p) for p in w.secured], [w.data, w.data / "receipts", w.data / "sbom", w.data / "plugins", w.data / "downloads"])
        before = w.snapshot()
        w.untrusted["receipts"] = "writable"
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertIn("receipts is not admin-only (writable)", log)
        self.assertEqual(w.snapshot(), before)
        fresh = World(self)
        fresh.secure_ok = False
        self.assertEqual(fresh.setup()[0], provision.EXIT_STEP_FAILED)
        self.assertFalse(fresh.data.joinpath("filing.json").exists())

    def test_receipts_sbom_and_plugins_are_made_with_the_allowlist_never_by_a_plain_makedirs(self):
        w = World(self)
        real_makedirs, real_secure = os.makedirs, w.m.secure

        def secure(*args):
            # The fake secure_dir (secure_by_mkdir) makes its folder with os.makedirs itself: that call stands for the PowerShell
            # call and is not a plain call by the kit, so it is made with the real function and is not recorded.
            with mock.patch.object(provision.os, "makedirs", real_makedirs):
                return real_secure(*args)
        w.m.secure = secure
        with mock.patch.object(provision.os, "makedirs", wraps=real_makedirs) as spy:
            code, log = w.setup()
        self.assertEqual(code, 0, log)
        made = [os.path.normcase(os.fspath(c.args[0])) for c in spy.call_args_list]
        for folder in (w.data, w.data / "receipts", w.data / "sbom", w.data / "plugins"):
            self.assertNotIn(os.path.normcase(os.fspath(folder)), made)

    def test_a_kit_folder_that_cannot_be_made_admin_only_stops_the_run_before_anything_is_written(self):
        for sub in ("receipts", "sbom", "plugins"):
            with self.subTest(sub):
                w = World(self)
                w.unsecurable[sub] = "inherited"
                code, log = w.setup()
                self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
                self.assertIn(f"refusing to run: {sub} could not be made admin-only (inherited); nothing was written", log)
                self.assertEqual((w.snapshot(), w.fetched), ({}, []))
        for sub in ("receipts", "sbom", "plugins"):
            with self.subTest(sub):
                w = World(self)
                (w.data / sub).mkdir(parents=True)
                w.untrusted[sub] = "writable"
                code, log = w.setup()
                self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
                self.assertIn(f"{sub} is not admin-only (writable)", log)
                self.assertNotIn(str(w.data / sub), w.secured)

    def test_a_downloads_folder_that_cannot_be_made_admin_only_stops_the_run_before_anything_is_downloaded(self):
        for case, problem in (("writable by others", "writable"), ("an existing folder with inherited entries", "inherited"),
                              ("a file in its place", "error"), ("a link in its place", "reparse-point")):
            with self.subTest(case):
                w = World(self, reg=registry({(64, detect.NODE_KEY): None}),
                          files={VIPM, LV_DIR + "LabVIEW.exe", CLI, VI, PY, GIT, CODE})
                w.data.mkdir(parents=True, exist_ok=True)
                downloads, elsewhere = w.data / "downloads", w.root / "elsewhere"
                if problem == "error":
                    downloads.write_bytes(b"not a folder")
                elif problem == "reparse-point":
                    elsewhere.mkdir()
                    _link_folder(elsewhere, downloads)
                else:
                    downloads.mkdir()
                    w.unsecurable["downloads"] = problem
                # Copilot on 04fe41e: nothing looks behind a link in place of downloads before it is refused (os.path.isdir
                # would follow it, to a share as an elevated network connection); secure_dir is the only check of downloads. The
                # real one runs in PowerShell, so lookups made by the fake one in this process are not counted.
                looked, inside = [], []
                fake_secure = w.m.secure

                def secure(*args):
                    inside.append(True)
                    try:
                        return fake_secure(*args)
                    finally:
                        inside.pop()
                w.m.secure = secure

                def spy(real):
                    def call(path, *args, **kwargs):
                        if not inside and os.path.normcase(os.fspath(path)) == os.path.normcase(str(downloads)):
                            looked.append(real.__name__)
                        return real(path, *args, **kwargs)
                    return call
                with mock.patch.object(os.path, "isdir", spy(os.path.isdir)), \
                        mock.patch.object(os.path, "exists", spy(os.path.exists)), mock.patch.object(os, "stat", spy(os.stat)):
                    code, log = w.setup()
                self.assertEqual(code, provision.EXIT_STEP_FAILED)
                self.assertIn(f"refusing to run: downloads could not be made admin-only ({problem}); nothing was written", log)
                self.assertEqual((looked, w.fetched), ([], []))
                self.assertNotIn(str(downloads), [p for p, _ in getattr(w, "trust_checks", [])])
                # receipts, sbom and plugins were made with the allowlist before downloads was refused; nothing was written in them.
                self.assertEqual(os.listdir(w.data / "receipts"), [])
                if elsewhere.exists():
                    self.assertEqual(os.listdir(elsewhere), [])

    def test_an_installer_that_changed_after_its_download_is_not_run(self):
        w = World(self, reg=registry({(64, detect.NODE_KEY): None}), files={VIPM, LV_DIR + "LabVIEW.exe", CLI, VI, PY, GIT, CODE})
        w.changed = "sha256-mismatch"
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        self.assertEqual(w.read("receipts/detection.json")["steps"]["node"], {"state": "failed", "reason": "changed-before-run"})
        self.assertEqual([(Path(p).name, Path(p).parent.parent) for p in w.verified], [("node-x64.msi", w.data / "downloads")])
        self.assertEqual([c for c in w.run.calls if "/i" in c[0]], [])

    def test_an_undecodable_output_file_is_regenerated(self):
        w = World(self)
        w.setup()
        (w.data / "filing.json").write_bytes(b"\xff\xfe{\x00}\x00")
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertIn("wrote: filing.json", log)
        self.assertEqual(sbom.validate_filing(w.read("filing.json")), [])

    def test_an_output_with_the_same_bytes_but_not_admin_only_is_replaced(self):
        w = World(self)
        w.setup()
        w.untrusted["filing.json"] = "owner"
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertIn("wrote: filing.json", log)
        self.assertIn("unchanged: sbom\\inventory.cdx.json", log)

    def test_an_output_whose_folder_is_missing_is_not_made_by_a_plain_makedirs(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError):
                provision.write_if_changed(os.path.join(d, "missing", "x.json"), "{}\n")
            self.assertFalse(os.path.exists(os.path.join(d, "missing")))

    def test_a_kit_folder_missing_when_an_output_is_written_is_a_refusal_not_a_crash(self):
        w = World(self)
        real_secure = w.m.secure

        def secure(*args):
            # The folder was admin-only when it was checked and is gone when the output is written (an administrator removed it in
            # between): the write refuses and the run ends with exit 3. The kit neither makes the folder again nor ends on the error.
            problem = real_secure(*args)
            if os.path.normcase(os.fspath(args[1])) == os.path.normcase(os.fspath(w.data / "sbom")) and not problem:
                os.rmdir(args[1])
            return problem
        w.m.secure = secure
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        self.assertIn("could not write sbom\\inventory.cdx.json", log)
        self.assertFalse((w.data / "sbom").exists())

    def test_an_untrusted_output_is_replaced_without_being_read(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "filing.json")
            Path(path).write_text("{}\n", encoding="utf-8")
            checked, opened, real_open = [], [], open

            def spy(p, *args, **kwargs):
                if p == path:
                    opened.append(p)
                return real_open(p, *args, **kwargs)

            with mock.patch("builtins.open", spy):
                self.assertTrue(provision.write_if_changed(path, "{}\n", lambda p: checked.append(p) or "reparse-point"))
            self.assertEqual((checked, opened), ([path], []))
            self.assertEqual(Path(path).read_text(encoding="utf-8"), "{}\n")
            self.assertFalse(provision.write_if_changed(path, "{}\n", lambda p: None))
            self.assertTrue(provision.write_if_changed(os.path.join(d, "new.json"), "{}\n", lambda p: self.fail("a missing file was checked")))

    def test_without_git_no_copy_is_ready_and_filing_json_is_not_written(self):
        w = World(self, git=False)
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertFalse((w.data / "filing.json").exists())
        self.assertIn("not written (no plugins copy ready; an existing file is left as it is): filing.json", log)
        receipt = w.read("receipts/detection.json")
        self.assertEqual(receipt["steps"]["pluginsCopies"], {"state": "failed", "reason": "git-missing"})
        self.assertEqual(receipt["filingJson"], {"state": "not-written", "reason": "no-plugins-copy-ready"})
        self.assertEqual(sbom.validate_inventory(w.read("sbom/inventory.cdx.json")), [])

    def test_an_existing_filing_json_survives_a_run_with_no_ready_copy(self):
        w = World(self)
        self.assertEqual(w.setup()[0], 0)
        before = (w.data / "filing.json").read_bytes(), (w.data / "filing.json").stat().st_mtime_ns
        w.dirty.update(c["name"] for c in PINS["pluginsCopies"])
        time.sleep(0.05)
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        self.assertEqual(((w.data / "filing.json").read_bytes(), (w.data / "filing.json").stat().st_mtime_ns), before)
        self.assertEqual(sbom.validate_filing(w.read("filing.json"), "2026 Q3 64-bit"), [])
        receipt = w.read("receipts/detection.json")
        self.assertEqual(receipt["filingJson"], {"state": "not-written", "reason": "no-plugins-copy-ready"})
        self.assertEqual({c["reason"] for c in receipt["pluginsCopies"]}, {"local-changes"})

    def test_a_clone_whose_checkout_failed_is_recloned_on_the_rerun(self):
        w = World(self)
        w.checkout_fails = True
        code, _ = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED)
        self.assertEqual({c["reason"] for c in w.read("receipts/detection.json")["pluginsCopies"]}, {"checkout-failed"})
        # Without an index, status would show every file as a staged deletion; the rerun must not read that as local changes.
        w.untracked.update(c["name"] for c in PINS["pluginsCopies"])
        w.checkout_fails = False
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        self.assertEqual(w.read("filing.json")["pluginsCopies"], [str(w.data / "plugins" / c["name"]) for c in PINS["pluginsCopies"]])
        for c in PINS["pluginsCopies"]:
            self.assertEqual(w.heads[str(w.data / "plugins" / c["name"])], c["commit"])

    def test_a_killed_checkout_is_deleted_and_cloned_again(self):
        # A checkout ended by the timeout (taskkill /T /F) or a crash leaves .git\index.lock, part of the files and no index:
        # checking out in place would fail on every rerun.
        w = World(self)
        for c in PINS["pluginsCopies"]:
            copy = w.data / "plugins" / c["name"]
            (copy / ".git" / "objects").mkdir(parents=True)
            (copy / ".git" / "index.lock").write_bytes(b"")
            (copy / ".git" / "objects" / "pack.idx").write_bytes(b"x")
            os.chmod(copy / ".git" / "objects" / "pack.idx", stat.S_IREAD)
            (copy / "partial.vi").write_bytes(b"half")
        w.untracked.update(c["name"] for c in PINS["pluginsCopies"])
        code, log = w.setup()
        self.assertEqual(code, 0, log)
        clones = [c[0][-1] for c in w.run.calls if "clone" in c[0]]
        self.assertEqual(clones, [str(w.data / "plugins" / c["name"]) for c in PINS["pluginsCopies"]])
        for c in PINS["pluginsCopies"]:
            copy = w.data / "plugins" / c["name"]
            self.assertEqual(w.heads[str(copy)], c["commit"])
            self.assertFalse((copy / "partial.vi").exists())
            self.assertFalse((copy / ".git" / "index.lock").exists())
        self.assertEqual(w.read("filing.json")["pluginsCopies"], clones)
        self.assertEqual({c["state"] for c in w.read("receipts/detection.json")["pluginsCopies"]}, {"ready"})

    def test_an_indexless_copy_without_the_pinned_origin_is_left_untouched(self):
        w = World(self)
        first, second = PINS["pluginsCopies"]
        origins = {
            first["name"]: ok("https://example.invalid/another-origin.git\n"),
            second["name"]: Result(exit_code=1, stderr="fatal: No such remote 'origin'"),
        }
        w.run.rules.insert(0, (has("remote", "get-url"), lambda a: origins[Path(w._path(a)).name]))
        before = {}
        for copy in (first, second):
            folder = w.data / "plugins" / copy["name"]
            (folder / ".git").mkdir(parents=True)
            (folder / ".git" / "index.lock").write_bytes(b"unfinished")
            (folder / "operator.vi").write_bytes(b"keep")
            before[copy["name"]] = {
                path.relative_to(folder).as_posix(): path.read_bytes()
                for path in folder.rglob("*") if path.is_file()
            }

        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        receipt = w.read("receipts/detection.json")
        copies = {c["name"]: c for c in receipt["pluginsCopies"]}
        self.assertEqual(copies[first["name"]]["reason"], "other-origin")
        self.assertEqual(copies[second["name"]]["reason"], "not-a-copy")
        for copy in (first, second):
            folder = w.data / "plugins" / copy["name"]
            after = {
                path.relative_to(folder).as_posix(): path.read_bytes()
                for path in folder.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before[copy["name"]])
        self.assertFalse([c for c in w.run.calls if "clone" in c[0] or "checkout" in c[0]])
        self.assertFalse((w.data / "filing.json").exists())

    def test_a_copy_that_cannot_be_deleted_is_repair_failed_and_not_filed(self):
        w = World(self)
        broken, good = PINS["pluginsCopies"]
        (w.data / "plugins" / broken["name"] / ".git").mkdir(parents=True)
        (w.data / "plugins" / broken["name"] / ".git" / "index.lock").write_bytes(b"")
        w.m.remove_tree = lambda path: "delete-failed"
        code, log = w.setup()
        self.assertEqual(code, provision.EXIT_STEP_FAILED, log)
        copies = {c["name"]: c for c in w.read("receipts/detection.json")["pluginsCopies"]}
        self.assertEqual((copies[broken["name"]]["state"], copies[broken["name"]]["reason"]), ("repair-failed", "delete-failed"))
        self.assertEqual(copies[good["name"]]["state"], "ready")
        self.assertEqual(w.read("filing.json")["pluginsCopies"], [str(w.data / "plugins" / good["name"])])
        self.assertFalse([c for c in w.run.calls if "clone" in c[0] and c[0][-1].endswith(broken["name"])])

    def test_an_untrusted_index_less_copy_is_not_deleted(self):
        w = World(self)
        name = PINS["pluginsCopies"][0]["name"]
        (w.data / "plugins" / name / ".git").mkdir(parents=True)
        w.untrusted[name] = "owner"
        w.m.remove_tree = lambda path: self.fail("an untrusted copy was deleted")
        w.setup()
        copies = {c["name"]: c for c in w.read("receipts/detection.json")["pluginsCopies"]}
        self.assertEqual(copies[name]["reason"], "untrusted-owner")

    def test_git_never_prompts_and_takes_no_outside_configuration(self):
        w = World(self)
        w.m.environ.update(GIT_DIR="C:\\Users\\Public\\evil", git_work_tree="C:\\x", GIT_CONFIG_COUNT="1",
                           GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0="evil.exe",
                           GIT_TRACE2_EVENT="C:\\Users\\Public\\trace.json", GIT_ASKPASS="C:\\Users\\Public\\ask.exe",
                           ssh_askpass="C:\\Users\\Public\\ask.exe", SSLKEYLOGFILE="C:\\Users\\Public\\keys.log",
                           GCM_TRACE="C:\\Users\\Public\\gcm.log", gcm_interactive="always")
        w.setup()
        every = [c for c in w.run.calls if c[0][0] == GIT]
        self.assertTrue(any("--version" in c[0] for c in every))
        for _, _, env in every:
            self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
            self.assertEqual(env["GIT_ASKPASS"], "")
            self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.devnull)
            self.assertEqual(env["GCM_INTERACTIVE"], "never")
            self.assertEqual(sorted(k for k in env if k.upper().startswith(("GIT_", "GCM_"))),
                             ["GCM_INTERACTIVE", "GIT_ASKPASS", "GIT_CONFIG_GLOBAL", "GIT_TERMINAL_PROMPT"])
            self.assertFalse([k for k in env if k.upper() in ("SSH_ASKPASS", "SSLKEYLOGFILE")])
        calls = [c for c in every if "--version" not in c[0]]
        self.assertTrue(calls)
        for argv, _, _ in calls:
            self.assertTrue(argv[2].startswith("safe.directory="))
            self.assertEqual(argv[3:7], ["-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false"])
        clone = next(c[0] for c in calls if "clone" in c[0])
        self.assertIn("--template=", clone)


class RemoveTree(unittest.TestCase):
    """INST-REQ-116: the repair deletes an index-less copy without ever following a link."""

    def test_a_tree_with_read_only_files_is_deleted(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d, "copy")
            (root / ".git" / "objects").mkdir(parents=True)
            (root / ".git" / "objects" / "pack").write_bytes(b"x")
            os.chmod(root / ".git" / "objects" / "pack", stat.S_IREAD)
            self.assertIsNone(provision.remove_tree_nofollow(str(root)))
            self.assertFalse(root.exists())

    @unittest.skipUnless(os.name == "nt", "directory junctions are Windows only")
    def test_a_junction_anywhere_stops_the_delete_before_anything_is_removed(self):
        with tempfile.TemporaryDirectory() as d:
            outside = Path(d, "outside")
            outside.mkdir()
            (outside / "keep.txt").write_bytes(b"keep")
            root = Path(d, "copy")
            (root / "sub").mkdir(parents=True)
            (root / "a.vi").write_bytes(b"a")
            subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "sub" / "link"), str(outside)], check=True,
                           stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            self.assertEqual(provision.remove_tree_nofollow(str(root)), "reparse-point")
            self.assertTrue((root / "a.vi").exists())
            self.assertTrue((outside / "keep.txt").exists())
            link = Path(d, "link-root")
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True,
                           stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            self.assertEqual(provision.remove_tree_nofollow(str(link)), "reparse-point")
            self.assertTrue((outside / "keep.txt").exists())
            os.rmdir(root / "sub" / "link")
            os.rmdir(link)


class FetchPinned(unittest.TestCase):
    """INST-REQ-117: a download is kept only when its size and sha256 equal the pin."""

    class Opener:
        def __init__(self, body):
            self.body = body

        def open(self, url, timeout):
            return io.BytesIO(self.body)

    def test_size_and_hash(self):
        body = b"x" * 1000
        pin = {"url": "https://example.invalid/f", "size": 1000, "sha256": hashlib.sha256(body).hexdigest()}
        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "f")
            self.assertEqual(provision.fetch_pinned(pin, dest, self.Opener(body)), dest)
            for bad, reason in (({**pin, "size": 999}, "size-mismatch"), ({**pin, "sha256": "0" * 64}, "sha256-mismatch")):
                with self.assertRaises(provision.FetchError) as e:
                    provision.fetch_pinned(bad, dest, self.Opener(body))
                self.assertEqual(str(e.exception), reason)
                self.assertFalse(os.path.exists(dest))
            with self.assertRaises(provision.FetchError):
                provision.fetch_pinned({**pin, "url": "http://example.invalid/f"}, dest, self.Opener(body))

    def test_a_truncated_response_is_retried_and_cleaned_up(self):
        body = b"x" * 1000
        pin = {"url": "https://example.invalid/f", "size": 1000, "sha256": hashlib.sha256(body).hexdigest()}

        class Truncated(io.BytesIO):
            def read(self, n=-1):
                raise http.client.IncompleteRead(b"x" * 10, 990)

            read1 = read

        class Flaky:
            calls = 0

            def open(self, url, timeout):
                Flaky.calls += 1
                return Truncated() if Flaky.calls == 1 else io.BytesIO(body)

        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "f")
            self.assertEqual(provision.fetch_pinned(pin, dest, Flaky()), dest)
            self.assertEqual(Flaky.calls, 2)
            with self.assertRaises(provision.FetchError) as e:
                provision.fetch_pinned(pin, dest, type("Always", (), {"open": lambda self, url, timeout: Truncated()})())
            self.assertEqual(str(e.exception), "download-failed")
            self.assertFalse(os.path.exists(dest))

    def test_a_dripping_body_is_ended_at_the_deadline_and_cleaned_up(self):
        # Every read returns one byte well inside the socket timeout, so only a wall-clock deadline ends it.
        pin = {"url": "https://example.invalid/f", "size": 10 ** 9, "sha256": "0" * 64}
        now = [0.0]

        class Drip(io.BytesIO):
            def read1(self, n=-1):
                now[0] += 1.0
                return b"x"

        class Opener:
            timeouts = []

            def open(self, url, timeout):
                Opener.timeouts.append(timeout)
                return Drip()

        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "f")
            with self.assertRaises(provision.FetchError) as e:
                provision.fetch_pinned(pin, dest, Opener(), deadline=30, clock=lambda: now[0])
            self.assertEqual(str(e.exception), "download-timeout")
            self.assertFalse(os.path.exists(dest))
            self.assertEqual(Opener.timeouts, [min(provision.READ_TIMEOUT, 30)])
            self.assertEqual(now[0], 30.0)

    def test_a_last_attempt_cut_short_by_the_deadline_is_a_timeout(self):
        # Two attempts fail at once; the deadline then expires inside the last one, whose receive ends with a socket timeout.
        pin = {"url": "https://example.invalid/f", "size": 10, "sha256": "0" * 64}
        now = [0.0]

        class Opener:
            calls = 0

            def open(self, url, timeout):
                Opener.calls += 1
                if Opener.calls < provision.FETCH_ATTEMPTS:
                    raise ConnectionResetError("reset")
                now[0] = 30.0
                raise TimeoutError("timed out")

        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "f")
            with self.assertRaises(provision.FetchError) as e:
                provision.fetch_pinned(pin, dest, Opener(), deadline=30, clock=lambda: now[0])
            self.assertEqual(str(e.exception), "download-timeout")
            self.assertEqual(Opener.calls, provision.FETCH_ATTEMPTS)
            self.assertFalse(os.path.exists(dest))

    def test_what_is_already_at_the_destination_is_removed_never_written_through(self):
        # ecosystem#112: a file left where the installer goes keeps its own ACL if written into, and a hard link would carry the
        # download into a file elsewhere.
        body = b"x" * 1000
        pin = {"url": "https://example.invalid/f", "size": 1000, "sha256": hashlib.sha256(body).hexdigest()}
        with tempfile.TemporaryDirectory() as d:
            other, dest = os.path.join(d, "other"), os.path.join(d, "f")
            Path(other).write_bytes(b"keep")
            os.link(other, dest)
            self.assertEqual(provision.fetch_pinned(pin, dest, self.Opener(body)), dest)
            self.assertEqual(Path(other).read_bytes(), b"keep")
            self.assertEqual((Path(dest).read_bytes(), os.stat(dest).st_nlink), (body, 1))
            os.remove(dest)
            os.mkdir(dest)
            with self.assertRaises(provision.FetchError) as e:
                provision.fetch_pinned(pin, dest, self.Opener(body))
            self.assertEqual(str(e.exception), "destination-not-removable")
            self.assertTrue(os.path.isdir(dest))


class DownloadedInstaller(unittest.TestCase):
    """INST-REQ-117 (ecosystem#112): a downloaded installer is checked against its pin again just before it runs, runs only when
    it still matches, and is deleted whether it ran or not."""

    BODY = b"installer" * 100
    PIN = {"url": "https://example.invalid/setup.exe", "size": 900, "sha256": hashlib.sha256(BODY).hexdigest()}

    def step(self, found, result=None):
        """_download_and_run with the real check, after a fetch that leaves `found` (None: nothing) where the installer was."""
        runner = Runner([(lambda a: True, result or ok())])

        def fetch(pin, dest):
            if found is not None:
                Path(dest).write_bytes(found)
            return dest
        m = provision.Machine(run=runner, registry=registry(), environ=dict(ENV), folders=dict(FOLDERS), fetch=fetch,
                              secure=secure_by_mkdir)
        with tempfile.TemporaryDirectory() as d:
            step = provision._download_and_run(m, self.PIN, d, "setup.exe", lambda p: [p, "/S"], {})
            self.assertEqual(os.listdir(d), [])
        return step, [c[0][1:] for c in runner.calls]

    def test_only_the_pinned_bytes_run_and_the_installer_is_deleted_either_way(self):
        self.assertEqual(self.step(self.BODY), ({"state": "installed", "exitCode": 0}, [["/S"]]))
        self.assertEqual(self.step(self.BODY, Result(timed_out=True)), ({"state": "failed", "reason": "timeout"}, [["/S"]]))
        for name, found in (("swapped, same size", b"evil" * 225), ("longer", self.BODY + b"x"), ("gone", None)):
            self.assertEqual(self.step(found), ({"state": "failed", "reason": "changed-before-run"}, []), name)

    def test_a_second_run_at_the_same_time_leaves_the_first_ones_installer_alone(self):
        # Two setup runs at once download the same installer into the same downloads folder; the second one, done between the
        # first one's download and its run, would otherwise delete the first one's file.
        def machine(fetch):
            return provision.Machine(run=Runner([(lambda a: True, ok())]), registry=registry(), environ=dict(ENV),
                                     folders=dict(FOLDERS), fetch=fetch, secure=secure_by_mkdir)

        def fetch_second(pin, dest):
            Path(dest).write_bytes(self.BODY)
            return dest
        second, inner = machine(fetch_second), []

        def fetch_first(pin, dest):
            Path(dest).write_bytes(self.BODY)
            inner.append(provision._download_and_run(second, self.PIN, d, "setup.exe", lambda p: [p, "/S"], {}))
            return dest
        first = machine(fetch_first)
        with tempfile.TemporaryDirectory() as d:
            step = provision._download_and_run(first, self.PIN, d, "setup.exe", lambda p: [p, "/S"], {})
            self.assertEqual((step, inner), ({"state": "installed", "exitCode": 0}, [{"state": "installed", "exitCode": 0}]))
            ran = [c[0][0] for c in first.run.calls + second.run.calls]
            self.assertEqual(len(set(ran)), 2, ran)
            self.assertEqual(os.listdir(d), [])

    def test_a_download_folder_that_cannot_be_made_admin_only_fails_the_step_before_the_download(self):
        # Copilot on 7dd21a2: a plain mkdir under a root whose entries do not inherit takes the creator's default owner and
        # permissions, so each download's folder is made by acl.secure_dir, and its refusal fails the step.
        made, fetched, runner = [], [], Runner([(lambda a: True, ok())])

        def refuse(run, path, environ, folders):
            made.append(path)
            return "owner"
        m = provision.Machine(run=runner, registry=registry(), environ=dict(ENV), folders=dict(FOLDERS),
                              fetch=lambda pin, dest: fetched.append(dest), secure=refuse)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(provision._download_and_run(m, self.PIN, d, "setup.exe", lambda p: [p], {}),
                             {"state": "failed", "reason": "download-folder-failed"})
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(len(made), 1)
        self.assertRegex(os.path.basename(made[0]), r"^[0-9a-f]{16}$")
        self.assertEqual((fetched, runner.calls), ([], []))

    def test_download_problem_names_what_changed(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "setup.exe")
            self.assertEqual(provision.download_problem(path, self.PIN), "missing")
            for found, problem in ((self.BODY, None), (b"evil" * 225, "sha256-mismatch"), (self.BODY[:-1], "size-mismatch")):
                Path(path).write_bytes(found)
                self.assertEqual(provision.download_problem(path, self.PIN), problem)


def _openssl():
    for candidate in (shutil.which("openssl"), "C:\\Program Files\\Git\\usr\\bin\\openssl.exe"):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


@unittest.skipUnless(_openssl(), "needs openssl for a throwaway certificate")
class DeadlineOverTls(unittest.TestCase):
    """INST-REQ-117 (ecosystem#112): over a real TLS connection, a server that drips its headers or its body a byte at a time is
    ended at the download's deadline, not one READ_TIMEOUT per byte later."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.cert, key = os.path.join(cls.tmp.name, "cert.pem"), os.path.join(cls.tmp.name, "key.pem")
        # Git for Windows' openssl would otherwise turn /CN=... into a Windows path.
        env = dict(os.environ, MSYS2_ARG_CONV_EXCL="*", MSYS_NO_PATHCONV="1")
        subprocess.run([_openssl(), "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
                        "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cls.cert],
                       env=env, check=True, capture_output=True, timeout=60)
        cls.server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.server.load_cert_chain(cls.cert, key)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def serve(self, head):
        """Answers one request with head, then one byte every 0.1 s for up to 20 s; returns the port."""
        listener = socket.create_server(("127.0.0.1", 0))
        listener.settimeout(10)
        stop = threading.Event()

        def answer():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(5)
                try:
                    with self.server.wrap_socket(conn, server_side=True) as tls:
                        request = b""
                        while b"\r\n\r\n" not in request:
                            chunk = tls.recv(4096)
                            if not chunk:
                                return
                            request += chunk
                        tls.sendall(head)
                        for _ in range(200):
                            if stop.wait(0.1):
                                return
                            tls.sendall(b"x")
                except OSError:
                    return

        thread = threading.Thread(target=answer, daemon=True)
        thread.start()

        def close():
            stop.set()
            thread.join(15)
            listener.close()
        self.addCleanup(close)
        return listener.getsockname()[1]

    def test_a_dripping_server_is_ended_at_the_deadline(self):
        for phase, head in (("headers", b"HTTP/1.1 200 OK\r\nX-Drip: "),
                            ("body", b"HTTP/1.1 200 OK\r\nContent-Length: 1000000\r\n\r\n")):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as d:
                pin = {"url": f"https://127.0.0.1:{self.serve(head)}/f", "size": 10 ** 6, "sha256": "0" * 64}
                dest = os.path.join(d, "f")
                start = time.monotonic()
                with self.assertRaises(provision.FetchError) as e:
                    provision.fetch_pinned(pin, dest, deadline=1.5, context=ssl.create_default_context(cafile=self.cert))
                self.assertEqual(str(e.exception), "download-timeout")
                self.assertLess(time.monotonic() - start, 5)
                self.assertFalse(os.path.exists(dest))

    def late_proxy(self, delay):
        """A CONNECT proxy that answers 200 after delay seconds and then sends nothing, so the TLS handshake stalls; returns the port."""
        listener = socket.create_server(("127.0.0.1", 0))
        listener.settimeout(10)
        stop = threading.Event()

        def answer():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(10)
                try:
                    request = b""
                    while b"\r\n\r\n" not in request:
                        chunk = conn.recv(4096)
                        if not chunk:
                            return
                        request += chunk
                    if not stop.wait(delay):
                        conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                        stop.wait(15)
                except OSError:
                    return

        thread = threading.Thread(target=answer, daemon=True)
        thread.start()

        def close():
            stop.set()
            thread.join(15)
            listener.close()
        self.addCleanup(close)
        return listener.getsockname()[1]

    def test_through_a_proxy_that_answers_late_the_handshake_gets_only_the_time_left(self):
        # The reply to CONNECT arrives 1.8 s into a 2-second deadline; a handshake given the timeout set before that wait would run
        # to about 3.8 s.
        env = {k: v for k, v in os.environ.items() if k.lower() not in ("https_proxy", "http_proxy", "all_proxy", "no_proxy")}
        env["https_proxy"] = f"http://127.0.0.1:{self.late_proxy(1.8)}"
        pin = {"url": "https://127.0.0.1:9/f", "size": 10, "sha256": "0" * 64}
        with unittest.mock.patch.dict(os.environ, env, clear=True), tempfile.TemporaryDirectory() as d:
            start = time.monotonic()
            with self.assertRaises(provision.FetchError) as e:
                provision.fetch_pinned(pin, os.path.join(d, "f"), deadline=2.0,
                                       context=ssl.create_default_context(cafile=self.cert))
            elapsed = time.monotonic() - start
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(str(e.exception), "download-timeout")
        self.assertLess(elapsed, 3.0)

    def silent(self, hold=3.0):
        """Accepts one connection and answers nothing: the socket is never wrapped in TLS and nothing is sent, so the client's ClientHello
        gets no ServerHello. The connection is held until the test's stop event is set or hold seconds have passed; returns the port."""
        listener = socket.create_server(("127.0.0.1", 0))
        listener.settimeout(10)
        stop = threading.Event()

        def hold_it():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                stop.wait(hold)

        thread = threading.Thread(target=hold_it, daemon=True)
        thread.start()

        def close():
            stop.set()
            thread.join(15)
            listener.close()
        self.addCleanup(close)
        return listener.getsockname()[1]

    def test_a_server_that_never_answers_the_client_hello_ends_the_handshake_at_the_deadline(self):
        # A handshake gets one deadline, the socket's timeout when it starts, so against a server that never answers the ClientHello it
        # must be the time left after connect. Only a silent server shows that: a dripping one is ended by the deadline given to each
        # receive (_DeadlineReads), and through a proxy _tunnel sets the timeout again. The clock answers 0.0 until connect has returned,
        # then 1.0, 2.0, ... at each call, as if connect had taken a second of the 1.5 s deadline: connect gets the 1.5 s left before it
        # and the handshake the 0.5 s left after it, so the handshake ends after about 0.5 s and a second attempt has no time left.
        # READ_TIMEOUT (patched to 6 s) where the handshake's timeout is set lets the handshake wait for the server's close at 3 s, no
        # re-arm after connect leaves it 1.5 s, and no timeout waits for that close too: each lasts longer than the 1.2 s allowed.
        # READ_TIMEOUT set before connect alone changes nothing the clock can show (connect to 127.0.0.1 returns at once), so the
        # timeout in force when connect starts is read in the wrapped connect and checked against the 1.5 s left.
        # The clock is switched by connect() itself, socket.socket.connect being wrapped, rather than by counting the calls of the
        # clock: every call before connect has returned gets 0.0 and the first one after it 1.0, so one more or one fewer call on
        # either side changes nothing.
        # Why that replacement is the one the handshake's connect goes through: wrap_socket wraps the very socket.socket instance
        # that connected, and a call on an instance looks the method up on the class, where the replacement stands. The check
        # timeouts == [1.5] below fails on an empty list, so it proves that the replacement was called, not passed over.
        class Clock:
            connected = False
            calls = 0

            def __call__(self):
                if not self.connected:
                    return 0.0
                self.calls += 1
                return float(self.calls)

        clock, original, timeouts = Clock(), socket.socket.connect, []

        def connect(sock, address):
            timeouts.append(sock.gettimeout())
            original(sock, address)
            clock.connected = True

        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "f")
            pin = {"url": f"https://127.0.0.1:{self.silent()}/f", "size": 10, "sha256": "0" * 64}
            with mock.patch.object(provision, "READ_TIMEOUT", 6), mock.patch.object(socket.socket, "connect", connect):
                start = time.monotonic()
                with self.assertRaises(provision.FetchError) as e:
                    provision.fetch_pinned(pin, dest, deadline=1.5, clock=clock,
                                           context=ssl.create_default_context(cafile=self.cert))
                elapsed = time.monotonic() - start
            self.assertEqual(str(e.exception), "download-timeout")
            # The timeout in force when connect starts is the whole time left, 1.5 s (READ_TIMEOUT would be 6 s).
            self.assertEqual(timeouts, [1.5])
            self.assertLess(elapsed, 1.2)
            self.assertFalse(os.path.exists(dest))


class Pins(unittest.TestCase):
    """INST-REQ-117: every download and copy is pinned."""

    def test_every_download_is_pinned_by_https_url_size_and_sha256(self):
        for key in ("python", "node", "vscode", "git"):
            pin = PINS[key]
            self.assertTrue(pin["url"].startswith("https://"), key)
            self.assertIsInstance(pin["size"], int)
            self.assertRegex(pin["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(PINS["python"]["version"], (ROOT / ".python-version").read_text().strip())
        self.assertEqual(int(PINS["node"]["version"].split(".")[0]) >= PINS["node"]["minimumMajor"], True)

    def test_the_plugins_copies_are_ie_and_af_at_full_commits(self):
        self.assertEqual([c["name"] for c in PINS["pluginsCopies"]], ["labview-icon-editor", "actor-framework"])
        for c in PINS["pluginsCopies"]:
            self.assertRegex(c["commit"], r"^[0-9a-f]{40}$")
            self.assertTrue(c["url"].startswith("https://"))

    def test_the_kit_never_names_lba_s_machine_sbom_or_vscode_settings_as_an_output(self):
        for p in PKG.rglob("*"):
            if p.suffix in (".py", ".ps1", ".nsi"):
                text = p.read_text(encoding="utf-8")
                self.assertNotIn("settings.json", text, p.name)
                self.assertNotRegex(text.replace("never writes that file", ""), r"open\([^)]*machine\.cdx", p.name)


def _elevated():
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


class AdminOnly(unittest.TestCase):
    """INST-REQ-116: the ProgramData folder is made admin-only and an existing folder is trusted only when it is."""

    def test_trust_problem_reads_the_script_s_verdict(self):
        for result, problem in ((ok("trusted\n"), None), (ok("untrusted: owner\n"), "owner"), (ok("untrusted: writable"), "writable"),
                                (Result(timed_out=True), "timeout"), (Result(exit_code=1, stdout="boom"), "unreadable"),
                                (Result(missing=True), "unreadable")):
            run = Runner([(lambda a: True, result)])
            self.assertEqual(acl.trust_problem(run, "C:\\D\\x", True, dict(ENV, **PLANTED_ENV), FOLDERS), problem, result)
        argv, timeout, env = run.calls[0]
        self.assertEqual((argv[0], timeout), ("C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe", acl.ACL_TIMEOUT))
        self.assertEqual((env["FILING_ACL_PATH"], env["FILING_ACL_RECURSE"], env["VIPM_NONINTERACTIVE"]), ("C:\\D\\x", "1", "1"))

    def test_secure_dir_reads_the_script_s_verdict_and_passes_the_programdata_base(self):
        env_ = dict(ENV, **PLANTED_ENV)
        for result, problem in ((ok("secured\n"), None), (ok("refused: reparse-point\n"), "reparse-point"),
                                (ok("refused: owner"), "owner"), (Result(timed_out=True), "timeout"), (Result(exit_code=1), "error")):
            run = Runner([(lambda a: True, result)])
            self.assertEqual(acl.secure_dir(run, "C:\\ProgramData\\VITechnologies\\ecosystem", env_, FOLDERS), problem, result)
        argv, _, env = run.calls[0]
        self.assertEqual(argv[0], "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe")
        self.assertEqual((env["FILING_ACL_BASE"], env["FILING_ACL_PATH"]), ("C:\\ProgramData", "C:\\ProgramData\\VITechnologies\\ecosystem"))

    def test_the_allowlist_carries_an_owner_rights_entry_that_everything_below_inherits(self):
        self.assertIn("@('S-1-3-4', 'ReadAndExecute')", acl._SECURE_SCRIPT)

    @unittest.skipUnless(os.name == "nt", "the ACL scripts run in Windows PowerShell")
    def test_a_programdata_base_the_user_owns_is_refused_before_anything_is_created(self):
        with tempfile.TemporaryDirectory() as base:
            target = os.path.join(base, "VITechnologies", "ecosystem")
            self.assertEqual(acl.secure_dir(run_bounded, target, folders=dict(detect.known_folders(), ProgramData=base)), "base-owner")
            self.assertEqual(os.listdir(base), [])

    @unittest.skipUnless(os.name == "nt" and not _elevated(), "a standard user's run under the real %ProgramData%")
    def test_a_folder_that_cannot_get_the_allowlist_as_it_is_created_is_not_created(self):
        base = detect.known_folders()["ProgramData"]
        top = os.path.join(base, f"filing-test-{os.getpid()}-{time.monotonic_ns()}")
        try:
            self.assertEqual(acl.secure_dir(run_bounded, os.path.join(top, "ecosystem")), "error")
            self.assertFalse(os.path.lexists(top))
        finally:
            shutil.rmtree(top, ignore_errors=True)


class NsisScript(unittest.TestCase):
    """INST-REQ-114, 115: the kit is per-machine and ships every module of the helper."""

    def setUp(self):
        self.nsi = (PKG / "nsis" / "filing.nsi").read_text(encoding="utf-8")

    def test_the_elevated_scripts_take_no_program_from_a_folder_variable(self):
        ps1 = (PKG / "nsis" / "bootstrap-python.ps1").read_text(encoding="utf-8")
        self.assertIn("[Environment]::SystemDirectory", ps1)
        self.assertNotRegex(ps1, r"(?i)\$env:(SystemRoot|windir|ProgramFiles|ProgramW6432|ProgramData)")
        self.assertNotRegex(self.nsi, r"(?i)ReadEnvStr|ExpandEnvStrings|%(SystemRoot|windir|ProgramFiles|ProgramW6432)")

    def test_per_machine_and_every_module_is_shipped(self):
        self.assertIn("RequestExecutionLevel admin", self.nsi)
        self.assertIn("SetShellVarContext all", self.nsi)
        shipped = set(re.findall(r'File "\$\{PKG\}\\([\w.]+)"', self.nsi))
        modules = {p.name for p in PKG.glob("*.py")} - {"kit.py"}
        self.assertEqual(modules - shipped, set())
        self.assertIn("pins.json", shipped)

    def test_the_probe_vi_is_installed_where_the_helper_looks_and_matches_its_pin(self):
        pin = PINS["labview"]["probe"]["vi"]
        folder = pin["path"].rsplit("\\", 1)[0]
        self.assertIn(f'SetOutPath "$INSTDIR\\filing\\{folder}"\n  File "${{PKG}}\\{pin["path"]}"\n', self.nsi)
        self.assertEqual(Path(provision.Machine.kit).resolve(), PKG)
        self.assertIsNone(provision.download_problem(PKG.joinpath(*pin["path"].split("\\")), pin))

    def test_the_helper_writes_under_programdata_and_never_installs_ni(self):
        self.assertIn('--program-data "$APPDATA\\VITechnologies\\ecosystem"', self.nsi)
        self.assertNotRegex(self.nsi, r"(?i)ni package manager|nipkg")

    def test_python_is_downloaded_into_a_new_admin_only_folder_that_every_later_exit_removes(self):
        # ecosystem#112: not the elevated user's TEMP ($PLUGINSDIR), which a process the user runs without elevation can write.
        ps1 = (PKG / "nsis" / "bootstrap-python.ps1").read_text(encoding="utf-8")
        self.assertNotRegex(ps1 + self.nsi, r"(?i)-Work\b|--work\b|PLUGINSDIR\\work")
        for needle in ("[Environment]::GetFolderPath('Windows')", "$s.SetAccessRuleProtection($true, $false)", "$admins = 'S-1-5-32-544'",
                       "$d.Create($s)", "$replaceMask = 0x100D0040"):
            self.assertIn(needle, ps1)
        # Only the pins check exits directly: it runs before the folder exists.
        self.assertEqual([e.strip() for e in re.findall(r"(?m)^\s*exit\b.*$", ps1)], ["exit 40", "exit $code"])
        # A terminating error after the folder is made (Get-FileHash, or Start-Process refused by application control) deletes it too.
        self.assertRegex(ps1[ps1.index("Exit-Bootstrap 45"):],
                         r"(?s)^Exit-Bootstrap 45\s*\}\s*(#[^\n]*\n\s*)*try \{.*\n    Exit-Bootstrap 0\s*\} catch \{[^{}]*\n    Exit-Bootstrap 43\s*\}\s*$")
        self.assertIn("bootstrap exit 45", self.nsi)

    def test_the_bootstrap_ends_a_stalled_installer_with_a_taskkill_that_has_a_limit(self):
        # ecosystem#145: started as a process, not with `&`, whose stderr goes to the catch (exit 43, not 44) under 'Stop' (measured).
        ps1 = (PKG / "nsis" / "bootstrap-python.ps1").read_text(encoding="utf-8")
        self.assertIn("if ($kill.WaitForExit(30000)) {", ps1)
        self.assertNotRegex(ps1, r"(?im)^\s*&.*taskkill")
        self.assertIn("bootstrap exit 46", self.nsi)

    @unittest.skipUnless(os.name == "nt", "runs Windows PowerShell")
    def test_a_stalled_installer_counts_as_ended_only_after_a_taskkill_that_succeeded(self):
        # The review of #158: ending a taskkill that hangs leaves the installer running. The bootstrap's own time-out block runs here
        # with a 2-second limit for taskkill and for the installer's exit, a sleeping Python as the stalled installer and these taskkills.
        ps1 = (PKG / "nsis" / "bootstrap-python.ps1").read_text(encoding="utf-8")
        start = ps1.index("    if (-not $p.WaitForExit($TimeoutSeconds * 1000)) {")
        block = ps1[start:ps1.index("Exit-Bootstrap 44", start)] + "Exit-Bootstrap 44\n    }\n"
        call = "(Join-Path ([Environment]::SystemDirectory) 'taskkill.exe'), \"/PID $($p.Id) /T /F\""
        self.assertEqual(block.count(call), 1)
        self.assertEqual(block.count("WaitForExit(30000)"), 2)
        block = block.replace(call, "$TaskKill, ($KillArgs -replace '@ID@', $p.Id)").replace("WaitForExit(30000)", "WaitForExit(2000)")
        powershell = os.path.join(detect.known_folders()["System"], "WindowsPowerShell", "v1.0", "powershell.exe")
        taskkill = os.path.join(detect.known_folders()["System"], "taskkill.exe")
        sleep = '-c "import time; time.sleep(120)"'
        # The installer exits just before the fallback Kill(), which then throws (Windows PowerShell 5.1: "Cannot process request because
        # the process (<PID>) has exited."): here the "taskkill" ends the installer and exits 1, and the block waits for that exit first.
        guard = "if (-not $p.HasExited) { $p.Kill() }"
        self.assertEqual(block.count(guard), 1)
        raced = block.replace(guard, "[void]$p.WaitForExit(10000); $p.Kill()")
        # (taskkill, its program, its arguments, exit code, a line it prints, whether the installer has exited when the block exits, block)
        cases = (("succeeds", taskkill, "/PID @ID@ /T /F", 44, "and was ended.", True, block),
                 ("cannot find its PID", taskkill, "/PID 4194300 /T /F", 46, "taskkill ended with 128.", True, block),
                 ("hangs", sys.executable, sleep, 46, "taskkill did not finish within 30 s.", True, block),
                 ("is missing", os.path.join(tempfile.gettempdir(), "no-such-folder", "taskkill.exe"), "", 46, "taskkill could not be run",
                  True, block),
                 ("succeeds, but the installer does not exit", sys.executable, '-c "pass"', 46, "could not be ended for certain", False, block),
                 ("fails after the installer exited, so Kill() throws", sys.executable, '-c "import os, sys; os.kill(@ID@, 15); sys.exit(1)"',
                  46, "The Python installer could not be ended: Cannot process request because the process (", True, raced))
        with tempfile.TemporaryDirectory() as tmp:
            for name, exe, args, code, said, ended, timeout_block in cases:
                with self.subTest(taskkill=name):
                    script = Path(tmp) / "block.ps1"
                    # Exit-Bootstrap reports, then ends whatever the block left running; so does the finally, on any other way out. The catch is
                    # the bootstrap's own: an error that leaves the block exits 43. No job: this is the taskkill path of a bootstrap that
                    # could not make a Job object (ecosystem#159); the job path is the next test's.
                    script.write_text(
                        "$ErrorActionPreference = 'Stop'\n$TimeoutSeconds = 0\n$job = $null\n"
                        f"$TaskKill = '{exe}'\n$KillArgs = '{args}'\n"
                        "function Stop-Left {\n"
                        "    if ($kill -and -not $kill.WaitForExit(5000)) { $kill.Kill(); Write-Output 'TASKKILL LEFT RUNNING' }\n"
                        "    if ($p -and -not $p.HasExited) { $p.Kill() }\n}\n"
                        "function Exit-Bootstrap([int]$code) {\n"
                        "    Write-Output \"installer ended: $($p.HasExited)\"\n    Stop-Left\n    exit $code\n}\n"
                        f"$p = Start-Process -FilePath '{sys.executable}' -ArgumentList '-c', '\"import time; time.sleep(120)\"' "
                        "-PassThru -WindowStyle Hidden\ntry {\n" + timeout_block + "} catch {\n"
                        "    Write-Output \"could not be checked or started: $($_.Exception.GetBaseException().Message)\"\n    Exit-Bootstrap 43\n"
                        "} finally { Stop-Left }\n", encoding="utf-8-sig")
                    r = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                                       capture_output=True, text=True, timeout=60)
                    self.assertEqual(r.returncode, code, r.stdout + r.stderr)
                    self.assertIn(said, r.stdout)
                    self.assertIn(f"installer ended: {ended}", r.stdout)
                    self.assertNotIn("TASKKILL LEFT RUNNING", r.stdout)
                    if code == 46:
                        self.assertIn("could not be ended for certain", r.stdout)

    @unittest.skipUnless(os.name == "nt", "runs Windows PowerShell")
    def test_a_grandchild_of_a_stalled_installer_has_exited_when_the_block_exits_44(self):
        # ecosystem#159: the installer runs inside a Job object, started suspended and assigned to the job before its first instruction, so
        # every process it starts is a member too and ending the job ends it. The "installer" is this Python: it starts a grandchild,
        # writes its pid to a file and sleeps 120 s. The bootstrap's helper, its job creation and its time-out block run here in Windows
        # PowerShell 5.1 with a 0-second limit and 2-second waits; the grandchild runs when the time-out fires. The same harness runs once
        # more without a job, with the taskkill of the System folder: measured, it ends the grandchild too here, because its parent still
        # ran when taskkill walked the tree; that state is recorded, not asserted.
        ps1 = (PKG / "nsis" / "bootstrap-python.ps1").read_text(encoding="utf-8")
        at = ps1.index("Add-Type -TypeDefinition @\"")
        helper = ps1[at:ps1.index("\"@\n", at) + 3]
        at = ps1.index("try { $job = [Filing.KitJob]::Create() } catch {")
        make_job = ps1[at:ps1.index("\n    }\n", at) + len("\n    }\n")]
        start = ps1.index("    if (-not $p.WaitForExit($TimeoutSeconds * 1000)) {")
        block = ps1[start:ps1.index("Exit-Bootstrap 44", start)] + "Exit-Bootstrap 44\n    }\n"
        self.assertEqual(block.count("WaitForExit(30000)"), 2)
        self.assertEqual(block.count("ElapsedMilliseconds -lt 30000"), 1)
        block = block.replace("WaitForExit(30000)", "WaitForExit(2000)").replace("ElapsedMilliseconds -lt 30000", "ElapsedMilliseconds -lt 2000")
        # The installer: the grandchild, its pid in the file the environment names, then 120 s of sleep.
        code = ("import os, subprocess, sys, time; child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)']); "
                "f = open(os.environ['FILING_GRANDCHILD_PID'], 'w'); f.write(str(child.pid)); f.close(); time.sleep(120)")
        arguments = "'" + ('-c "' + code + '"').replace("'", "''") + "'"
        powershell = os.path.join(detect.known_folders()["System"], "WindowsPowerShell", "v1.0", "powershell.exe")
        taskkill = os.path.join(detect.known_folders()["System"], "taskkill.exe")
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p

        def exited(pid):
            # SYNCHRONIZE; a process that cannot be opened any more has exited.
            handle = kernel32.OpenProcess(0x00100000, False, pid)
            if not handle:
                return True
            try:
                return kernel32.WaitForSingleObject(ctypes.c_void_p(handle), 5000) == 0
            finally:
                kernel32.CloseHandle(ctypes.c_void_p(handle))

        pids = {}
        try:
            with tempfile.TemporaryDirectory() as tmp:
                pid_file = Path(tmp) / "grandchild.pid"
                for with_job in (True, False):
                    with self.subTest(job="a Job object" if with_job else "no job, taskkill"):
                        pids.clear()
                        pid_file.unlink(missing_ok=True)
                        script = Path(tmp) / "job.ps1"
                        # Exit-Bootstrap reports, then ends whatever the block left running, as does the finally. The catch is the
                        # bootstrap's own: an error that leaves the block exits 43.
                        script.write_text(
                            "$ErrorActionPreference = 'Stop'\n" + helper + make_job +
                            f"$env:FILING_GRANDCHILD_PID = '{pid_file}'\n$TimeoutSeconds = 0\n$p = $null\n"
                            "function Stop-Left { if ($p -and -not $p.HasExited) { $p.Kill() } }\n"
                            "function Exit-Bootstrap([int]$code) {\n"
                            "    if ($job) { Write-Output \"processes left in the job: $([Filing.KitJob]::Count($job))\" }\n"
                            "    Write-Output \"installer ended: $($p.HasExited)\"\n    Stop-Left\n    exit $code\n}\n"
                            "try {\n"
                            f"    if ($job) {{ $id = [Filing.KitJob]::Start($job, '{sys.executable}', {arguments}) }}\n"
                            f"    else {{ $id = (Start-Process -FilePath '{sys.executable}' -ArgumentList {arguments} -PassThru -WindowStyle Hidden).Id }}\n"
                            "    $p = [Diagnostics.Process]::GetProcessById($id)\n"
                            "    Write-Output \"installer pid: $id\"\n"
                            "    $wait = [Diagnostics.Stopwatch]::StartNew()\n"
                            f"    while (-not (Test-Path -LiteralPath '{pid_file}') -and $wait.ElapsedMilliseconds -lt 10000) {{ Start-Sleep -Milliseconds 100 }}\n"
                            f"    if (-not (Test-Path -LiteralPath '{pid_file}')) {{ throw 'the grandchild did not start within 10 s' }}\n"
                            "    if ($job) { Write-Output \"processes in the job before the block: $([Filing.KitJob]::Count($job))\" }\n"
                            + block + "} catch {\n"
                            "    Write-Output \"could not be checked or started: $($_.Exception.GetBaseException().Message)\"\n    Exit-Bootstrap 43\n"
                            "} finally { Stop-Left }\n", encoding="utf-8-sig")
                        r = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                                           capture_output=True, text=True, timeout=60)
                        found = re.search(r"(?m)^installer pid: (\d+)$", r.stdout)
                        pids["installer"] = int(found.group(1)) if found else None
                        pids["grandchild"] = int(pid_file.read_text()) if pid_file.exists() and pid_file.read_text().strip() else None
                        self.assertEqual(r.returncode, 44, r.stdout + r.stderr)
                        self.assertIn("and was ended.", r.stdout)
                        self.assertIn("installer ended: True", r.stdout)
                        if with_job:
                            self.assertIn("processes in the job before the block: 2", r.stdout)
                            self.assertIn("processes left in the job: 0", r.stdout)
                            self.assertTrue(pids["grandchild"] and exited(pids["grandchild"]), f"the grandchild {pids['grandchild']} still runs")
                        else:
                            self.subTest(grandchild_exited=exited(pids["grandchild"]) if pids["grandchild"] else None)
        finally:
            # Whatever went wrong, no sleeping Python stays behind.
            for name, flags in (("grandchild", ["/F"]), ("installer", ["/T", "/F"])):
                if pids.get(name):
                    subprocess.run([taskkill, "/PID", str(pids[name])] + flags, capture_output=True)

    def test_the_bootstrap_runs_the_installer_inside_a_job_object_and_ends_the_job_at_the_time_out(self):
        # ecosystem#159: the helper that talks to the Job object, the installer started inside it and the job ended at the time-out,
        # with the taskkill of the System folder for a bootstrap that could not make a job.
        ps1 = (PKG / "nsis" / "bootstrap-python.ps1").read_text(encoding="utf-8")
        for needle in ("CreateJobObjectW", "AssignProcessToJobObject", "TerminateJobObject", "QueryInformationJobObject", "CREATE_SUSPENDED",
                       "ResumeThread", "Add-Type -TypeDefinition @\"\n", "\n\"@\n", "try { $job = [Filing.KitJob]::Create() } catch {",
                       "A job object could not be made: ", "$p = [Diagnostics.Process]::GetProcessById([Filing.KitJob]::Start($job, $exe, $installerArguments))",
                       "[Filing.KitJob]::Terminate($job)", "[Filing.KitJob]::Count($job)", "[Filing.KitJob]::Close($script:job)",
                       "[Filing.KitJob]::ExitCode($p.Id)"):
            self.assertIn(needle, ps1)
        self.assertEqual(ps1.count("Start-Process -FilePath $exe"), 1)
        self.assertEqual(ps1.count("(Join-Path ([Environment]::SystemDirectory) 'taskkill.exe'), \"/PID $($p.Id) /T /F\""), 1)

    @unittest.skipUnless(os.name == "nt" and not _elevated(), "a standard user's run of the bootstrap")
    def test_the_bootstrap_downloads_nothing_when_it_cannot_make_its_admin_only_folder(self):
        powershell = os.path.join(detect.known_folders()["System"], "WindowsPowerShell", "v1.0", "powershell.exe")
        r = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                            str(PKG / "nsis" / "bootstrap-python.ps1"), "-Pins", str(PKG / "pins.json")],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 45, r.stdout + r.stderr)
        self.assertIn("No admin-only download folder could be made", r.stdout)
        self.assertNotIn("Download attempt", r.stdout)


def _rsrc_blocks(data):
    """The first section of each resource block of a LabVIEW file (the RSRC container), by block name."""
    u32 = lambda at: struct.unpack_from(">I", data, at)[0]
    info, _, base, _ = struct.unpack_from(">4I", data, 16)
    table = info + u32(info + 44)
    blocks = {}
    for i in range(u32(table) + 1):
        name, _, sections = struct.unpack_from(">4sII", data, table + 4 + 12 * i)
        start = base + u32(table + sections + 12)
        blocks[name.decode("latin-1")] = data[start + 4:start + 4 + u32(start)]
    return blocks


def _connector_panes(vctp):
    """Every connector pane type in a VI's VCTP block, as (flags, pattern, {terminal: (type, terminal flags)}). An array's type
    is ("array", rank, element type)."""
    types = zlib.decompress(vctp[4:])
    descriptors, at = [], 4
    for _ in range(struct.unpack_from(">I", types)[0]):
        descriptors.append(types[at:at + struct.unpack_from(">H", types, at)[0]])
        at += len(descriptors[-1])

    def kind(d):
        if d[3] != 0x40:
            return d[3]
        rank = struct.unpack_from(">H", d, 4)[0]
        return "array", rank, descriptors[struct.unpack_from(">H", d, 6 + 4 * rank)[0]][3]

    panes = []
    for d in (d for d in descriptors if d[3] == 0xF0):
        n = struct.unpack_from(">H", d, 4)[0]
        index = struct.unpack_from(f">{n}H", d, 6)
        flags, pattern = struct.unpack_from(">HH", d, 6 + 2 * n)
        terminals = struct.unpack_from(f">{n}I", d, 10 + 2 * n)
        panes.append((flags, pattern, {k: (kind(descriptors[index[k]]), terminals[k]) for k in range(n) if terminals[k]}))
    return panes


class ProbeVi(unittest.TestCase):
    """INST-REQ-112, D-F5: the shipped probe VI is one that LabVIEW 2026 Q3's CLI can open and run."""

    # The type RunVI opens the VI with (Operations\RunVI\RunOperation.vi in LabVIEWCLI 26.3.3f3): the 4x2x2x4 pattern with a
    # String and an I32 output and a 1D String array input, every terminal Recommended (0x800; Required is 0x1000). A VI whose
    # connector pane differs in any terminal fails Open VI Reference with LabVIEW error 1031.
    RUNVI = (0x0200, 0x0078, {2: (0x30, 0x0900), 3: (0x03, 0x0900), 11: (("array", 1, 0x30), 0x020800)})

    def setUp(self):
        self.blocks = _rsrc_blocks((PKG / "probe" / "activation-probe.vi").read_bytes())

    def test_its_connector_pane_is_the_one_runvi_calls(self):
        self.assertIn(self.RUNVI, _connector_panes(self.blocks["VCTP"]))

    def test_it_was_saved_by_labview_2026_q3_with_its_compiled_code_in_the_file(self):
        vers = self.blocks["vers"]
        self.assertEqual((vers[0], vers[1] >> 4), (0x26, 3), vers[:4].hex())
        self.assertIn("VICD", self.blocks)


class Cli(unittest.TestCase):
    def test_the_kit_is_built_only_from_the_clean_commit_that_holds_its_code_and_verified(self):
        from concentrator.kit import KitError
        from filing import kit
        head = "a1b2c3d4e5f6" + "0" * 28

        own = Path(kit.__file__).resolve().parents[1]
        seen, argvs = [], []

        def git(argv, cwd):
            seen.append(Path(cwd))
            argvs.append(argv)
            if "status" in argv:
                return ""
            return "H filing/kit.py\0H installer/build.py\0" if "ls-files" in argv else head + "\n"

        def builder(repo, exe_):
            seen.append(Path(repo))
            exe_.write_bytes(b"MZ kit")

        with tempfile.TemporaryDirectory() as d, contextlib.chdir(d):
            with mock.patch.object(kit, "checked_run", git), mock.patch.object(kit, "build_installer", builder), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(kit.main(["build", "--out", str(Path(d) / head[:12])]), 0)
            out = Path(d) / head[:12]
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["SHA256SUMS", kit.EXE])
            self.assertEqual(seen, [own] * 4, "the index flags, the clean check, the commit and the build must all use the code's own checkout")
            self.assertEqual(argvs[0], ["git", "-c", "core.fsmonitor=false", "ls-files", "-v", "-z"],
                             "no fsmonitor hook runs for, or decides the tags of, the index-flag check")
            self.assertEqual(argvs[1], ["git", "-c", "core.fsmonitor=false", "status", "--porcelain", "--untracked-files=all"],
                             "no fsmonitor hook decides what the clean check compares")
            (out / kit.EXE).write_bytes(b"MZ changed")
            with self.assertRaises(KitError):
                kit.verify(out)
            with self.assertRaisesRegex(KitError, "not imported from the checkout"):
                kit.make_kit(Path(d) / "other" / head[:12], repo=d, builder=builder, git=git)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as refused:
                kit.main(["build", "--out", str(Path(d) / "other"), "--repo", d])
            self.assertEqual(refused.exception.code, 2)
            calls = []
            with mock.patch.object(kit.build, "fetch_nsis", lambda pins, folder: "makensis"), \
                    mock.patch.object(kit.build, "download_dir", lambda: d), \
                    mock.patch.object(kit, "checked_run", lambda argv, cwd: calls.append((argv, cwd))):
                kit.build_installer(own, Path(d) / kit.EXE)
            self.assertIn("-NOCONFIG", calls[0][0], "no nsisconf.nsh from outside the checkout")
            self.assertEqual(Path(calls[0][1]), own / "filing" / "nsis")

    def test_the_kit_refuses_each_build_module_from_elsewhere_and_files_the_clean_check_skips(self):
        from concentrator.kit import KitError
        from filing import kit
        own = Path(kit.__file__).resolve().parents[1]

        def unreached(argv, cwd):
            raise AssertionError("git ran before the module check refused")

        with tempfile.TemporaryDirectory() as d:
            for module in (kit, kit.build, sys.modules[kit.compile_command.__module__]):
                with mock.patch.object(module, "__file__", str(Path(d) / "elsewhere" / "module.py")), \
                        self.assertRaisesRegex(KitError, f"^{re.escape(module.__name__)} is not imported from the checkout"):
                    kit.make_kit(Path(d) / "kit", repo=own, builder=unreached, git=unreached)
            for tag, why in (("S", "skip-worktree"), ("h", "assume-unchanged"), ("s", "both")):
                calls = []

                def git(argv, cwd, tag=tag):
                    calls.append(argv)
                    return f"H filing/kit.py\0{tag} filing/pins.json\0" if "ls-files" in argv else ""

                with self.assertRaisesRegex(KitError, f"^filing/pins.json is tracked with git tag {tag}, not H"):
                    kit.make_kit(Path(d) / "kit", repo=own, builder=unreached, git=git)
                self.assertEqual(len(calls), 1, why)
            self.assertFalse((Path(d) / "kit").exists())

    def test_validate(self):
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "inventory.cdx.json"
            good.write_text(sbom.dumps(sbom.build_inventory([], [], "0.1.0")), encoding="utf-8")
            bad = Path(d) / "filing.json"
            bad.write_text('{"schema": "x"}', encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(["validate", str(good)]), 0)
                self.assertEqual(cli.main(["validate", str(bad)]), 1)
            self.assertIn("schema", err.getvalue())

    def test_setup_through_the_command_line(self):
        w = World(self)
        with contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["setup", "--program-data", str(w.data)], machine=w.m)
        self.assertEqual(code, 0)
        self.assertTrue((w.data / "filing.json").is_file())

    def test_a_32_bit_python_is_refused_with_a_message_not_a_traceback(self):
        w = World(self)

        def unreached():
            raise AssertionError("the machine was built before the 32-bit check refused")

        for argv in (["detect"], ["setup", "--program-data", str(w.data)]):
            # No machine is passed, so the refusal must come before main() builds the real one (64-bit registry view).
            with mock.patch.object(cli, "struct", mock.Mock(calcsize={"P": 4}.__getitem__)), \
                    mock.patch.object(cli, "_machine", unreached), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(argv), provision.EXIT_USAGE, argv)
            self.assertIn("needs a 64-bit Python", err.getvalue(), argv)
            self.assertEqual(out.getvalue(), "", argv)
        self.assertFalse(w.data.exists())

    def test_a_32_bit_python_still_validates_a_file(self):
        # validate reads only the file it is given, not the registry or Program Files, so it runs before the 64-bit check.
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "inventory.cdx.json"
            good.write_text(sbom.dumps(sbom.build_inventory([], [], "0.1.0")), encoding="utf-8")
            with mock.patch.object(cli, "struct", mock.Mock(calcsize={"P": 4}.__getitem__)), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(["validate", str(good)]), 0)
            self.assertEqual(err.getvalue(), "")

    def test_a_32_bit_python_still_validates_a_file_through_python_m_filing(self):
        # Through the entry point (ecosystem#137): a 64-bit check placed before main(), at module level or in the __main__ guard,
        # would refuse `python -m filing validate` in a 32-bit Python although main() itself still validates. A child Python keeps
        # the patched struct.calcsize out of this process; detect is the control that the patch reaches the real check.
        child = ("import runpy, struct, sys\n"
                 "real = struct.calcsize\n"
                 "struct.calcsize = lambda fmt: 4 if fmt == 'P' else real(fmt)\n"
                 "sys.argv = ['filing', *sys.argv[1:]]\n"
                 "runpy.run_module('filing', run_name='__main__', alter_sys=True)\n")
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "inventory.cdx.json"
            good.write_text(sbom.dumps(sbom.build_inventory([], [], "0.1.0")), encoding="utf-8")
            for argv, code, said in ((["validate", str(good)], 0, ""), (["detect"], provision.EXIT_USAGE, "needs a 64-bit Python")):
                r = subprocess.run([sys.executable, "-c", child, *argv], cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, code, (argv, r.stderr))
                self.assertIn(said, r.stderr, argv)
                if not said:
                    self.assertEqual(r.stderr, "", argv)

    def test_malformed_pins_are_bad_input_not_a_traceback(self):
        good = json.loads((PKG / "pins.json").read_text(encoding="utf-8"))
        shapes = {"top level is a list": [], "a section is a list": dict(good, vipm=[]),
                  "a copy is a string": dict(good, pluginsCopies=["labview-icon-editor"]),
                  "a download has no size": dict(good, node={k: v for k, v in good["node"].items() if k != "size"})}
        with tempfile.TemporaryDirectory() as d:
            for name, doc in shapes.items():
                pins = Path(d) / "pins.json"
                pins.write_text(json.dumps(doc), encoding="utf-8")
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    code = cli.main(["detect", "--pins", str(pins)], machine=World(self).m)
                self.assertEqual(code, provision.EXIT_USAGE, name)
                self.assertIn("pins:", err.getvalue(), name)

    def test_every_pins_value_the_commands_read_is_checked_before_anything_runs(self):
        good = (PKG / "pins.json").read_text(encoding="utf-8")
        gone = object()
        cases = [  # (key, value): a dotted path into the pins, with list indexes as parts; gone removes the key
            ("vipm.timeoutSeconds", gone), ("vipm.timeoutSeconds", None), ("vipm.timeoutSeconds", 0), ("vipm.timeoutSeconds", -1),
            ("vipm.timeoutSeconds", "60"), ("vipm.timeoutSeconds", True), ("vipm.timeoutSeconds", float("inf")),
            ("labview.label", gone), ("labview.registryKey", gone), ("labview.probe", gone), ("labview.label", 2025),
            ("labview.versionPrefix", None), ("labview.probe", "AddTwoNumbers"), ("labview.probe.timeoutSeconds", None),
            ("labview.probe.inputs", "20 22"), ("labview.probe.inputs.0", "20"), ("labview.probe.expected", float("nan")),
            ("vipm.timeoutSeconds", 10 ** 400), ("labview.probe.timeoutSeconds", 10 ** 400), ("labview.probe.expected", 10 ** 400),
            ("labview.probe.inputs.1", -10 ** 400), ("vipm.timeoutSeconds", 1e308), ("labview.probe.timeoutSeconds", 1e308),
            ("vipm.timeoutSeconds", provision.MAX_TIME_LIMIT + 0.001), ("labview.probe.timeoutSeconds", 2 ** 32 / 1000 + 0.5),
            ("labview.probe.portNumber", 70000), ("labview.probe.vi", gone), ("labview.probe.vi", "probe\\activation-probe.vi"),
            ("labview.probe.closeTimeoutSeconds", gone), ("labview.probe.closeTimeoutSeconds", 0),
            ("labview.probe.vi.path", None), ("labview.probe.vi.size", 0), ("labview.probe.vi.sha256", gone),
            ("python.registryTag", gone), ("python.registryTag", 3.14),
            ("python.version", gone), ("node.minimumMajor", gone), ("node.minimumMajor", "24"), ("node.size", 0),
            ("extension", {}), ("extension.source", ["marketplace"]),
            # Each row below kills a mutant of the check that would otherwise let the value through; the comment names the mutant.
            ("labview.registryKey", "a\x00b"),  # "a string" back to isinstance(v, str): U+0000 passes a kind that does not refuse it
            ("node.size", True),  # "a positive integer" as isinstance(v, int) and v > 0: True is not an integer
            ("labview.probe.portNumber", 65536),  # "a port number" as v <= 65536: the upper bound of a port
            ("python.sha256", gone),  # sha256 dropped from _DOWNLOAD: a download without sha256
            ("vscode", gone),  # vscode dropped from PINS_SCHEMA: the whole vscode section removed
            ("schema", "x"),  # the schema check removed from load_pins: the wrong schema tag (named is the tag, not a key)
            ("pluginsCopies.0.name", ".."),  # "a folder name" as "a string": . on its own
            ("pluginsCopies.0.name", "a\\b"),  # "a folder name" as "a string": a path separator
            ("pluginsCopies.0.url", "http://example.invalid/a.git"),  # "an https URL" as "a string": plain http
            ("pluginsCopies.0.commit", "main"),  # "a commit hash" as "a string": a branch name
            ("pluginsCopies.0.commit", "-" * 40),  # "a commit hash" as "a string": 40 characters that are not hexadecimal
            ("labview.versionPrefix", ""),  # "a version prefix" as "a string": the empty prefix matches every version
            ("labview.versionPrefix", "26 "),  # "a version prefix" as "a string": a character no version has
            ("labview.versionPrefix", "..."),  # "a version prefix" without the digit clause: dots only match no version
            ("labview.probe.inputs", []),  # ("a non-empty list", "a number") back to ["a number"]: a probe with no input
        ]
        for key, value in cases:
            doc = json.loads(good)
            *parents, last = [int(p) if p.isdigit() else p for p in key.split(".")]
            holder = functools.reduce(operator.getitem, parents, doc)
            if value is gone:
                del holder[last]
            else:
                holder[last] = value
            named = {"extension": "extension.id"}.get(key, re.sub(r"\.(\d+)", r"[\1]", key))
            for command in ("detect", "setup"):
                with self.subTest(key=key, value=value, command=command):
                    w = World(self)
                    pins = w.root / "pins.json"
                    pins.write_text(json.dumps(doc), encoding="utf-8")
                    argv = [command, "--pins", str(pins)]
                    if command == "setup":
                        argv += ["--program-data", str(w.data)]
                    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                        code = cli.main(argv, machine=w.m)
                    self.assertEqual(code, provision.EXIT_USAGE)
                    self.assertEqual(err.getvalue().count("\n"), 1, err.getvalue())
                    self.assertIn(f"pins: {pins}: {named} is ", err.getvalue())
                    self.assertEqual((out.getvalue(), w.run.calls, w.data.exists()), ("", [], False))

    def test_a_time_limit_of_exactly_one_day_is_accepted(self):
        doc = json.loads((PKG / "pins.json").read_text(encoding="utf-8"))
        doc["vipm"]["timeoutSeconds"] = doc["labview"]["probe"]["timeoutSeconds"] = provision.MAX_TIME_LIMIT
        with tempfile.TemporaryDirectory() as d:
            pins = Path(d) / "pins.json"
            pins.write_text(json.dumps(doc), encoding="utf-8")
            loaded = provision.load_pins(pins)
        self.assertEqual((loaded["vipm"]["timeoutSeconds"], loaded["labview"]["probe"]["timeoutSeconds"]), (86400, 86400))

    def test_a_document_nested_too_deeply_is_bad_input_not_a_traceback(self):
        w = World(self)
        deep = w.root / "deep.json"
        deep.write_text("[" * 200_000 + "]" * 200_000, encoding="utf-8")
        for argv, said in ((["detect", "--pins", str(deep)], f"pins: {deep}: nested too deeply to read"),
                           (["validate", str(deep)], f"{deep}: nested too deeply to read")):
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(argv, machine=w.m), provision.EXIT_USAGE, argv)
            self.assertEqual((err.getvalue(), out.getvalue()), (said + "\n", ""), argv)
        self.assertEqual(w.run.calls, [])


if __name__ == "__main__":
    unittest.main()
