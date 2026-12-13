"""ecosystem#37: the host check of SYS-REQ-006, tools/check-host-python.py. Each test feeds the check recorded outputs of
`py -0p`, `where.exe`, the PEP 514 keys and `which -a` through a fake probe, as text or as the bytes the tools print, so
the tests run on any host."""
import importlib.util
import io
import os
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_script():
    spec = importlib.util.spec_from_file_location("check_host_python", ROOT / "tools" / "check-host-python.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


chp = load_script()
Reg = chp.Registration

WIN_HOME = "C:\\Users\\alice"
CORE = WIN_HOME + "\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe"
# The laptop on 4 Dec 2026, with the user folder renamed.
PY_0P = f" -V:3.14[-64] *   {CORE}\n"
WHERE = "\n".join([
    WIN_HOME + "\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe",
    WIN_HOME + "\\AppData\\Local\\Python\\bin\\python.exe",
    WIN_HOME + "\\AppData\\Local\\Microsoft\\WindowsApps\\python3.exe",
    WIN_HOME + "\\AppData\\Local\\Python\\bin\\python3.exe",
    WIN_HOME + "\\AppData\\Local\\Microsoft\\WindowsApps\\py.exe",
]) + "\n"
REG_314 = Reg("HKCU", "HKCU\\Software\\Python", "PythonCore", "3.14", WIN_HOME + "\\AppData\\Local\\Python\\pythoncore-3.14-64",
              CORE)
# A path outside the home folder whose `é` is one byte in a Windows code page and two in UTF-8 (ecosystem#58): 0x82 in
# code page 850 (and 437), 0xe9 in 1252, 0xc3 0xa9 in UTF-8, the code page 65001.
CAFE = "C:\\Tools\\café\\python.exe"
WHERE_ARGV = ("where.exe", "python", "python3", "py")
PY_0P_ARGV = ("py", "-0p")
WHERE_850 = b"C:\\Tools\\caf\x82\\python.exe\n"
WHERE_1252 = b"C:\\Tools\\caf\xe9\\python.exe\n"
WHERE_UTF8 = b"C:\\Tools\\caf\xc3\xa9\\python.exe\n"
PY_0P_1252 = b" -V:3.14[-64] *   C:\\Tools\\caf\xe9\\python.exe\n"
PY_0P_UTF8 = b" -V:3.14[-64] *   C:\\Tools\\caf\xc3\xa9\\python.exe\n"
CAFE_LINE = " -V:3.14[-64] *   " + CAFE + "\n"


class FakeProbe:
    def __init__(self, outputs, versions, registrations=(), home=WIN_HOME, names=("alice", "LAPTOP-7"), links=None,
                 path="", listing=None, long_paths=None, short_paths=None, implementations=None):
        self.outputs = dict(outputs)
        self.versions = dict(versions)
        self.regs = list(registrations)
        self._home, self._names = home, set(names)
        self.links = dict(links or {})
        self._path, self.listing = path, dict(listing or {})
        self.implementations = dict(implementations or {})
        self.errors = {}  # ("exists" or "realpath", path) -> the OSError that call raises
        self.long_paths, self.short_paths = dict(long_paths or {}), dict(short_paths or {})

    def run(self, argv):
        if argv[1:] == ["--version"]:
            return (0, self.versions[argv[0]]) if argv[0] in self.versions else (None, "FileNotFoundError")
        if argv[1:] == ["-c", chp.IMPLEMENTATION]:
            return (0, self.implementations.get(argv[0], "cpython\n")) if argv[0] in self.versions else (None, "FileNotFoundError")
        return self.outputs[tuple(argv)]

    def run_stdout(self, argv):
        return self.outputs[tuple(argv)]

    def registrations(self):
        return self.regs

    def path(self):
        return self._path

    def listdir(self, folder):
        found = self.listing.get(folder, FileNotFoundError(folder))
        if isinstance(found, OSError):
            raise found
        return found

    def realpath(self, path):
        if ("realpath", path) in self.errors:
            raise self.errors[("realpath", path)]
        return self.links.get(path, path)

    def exists(self, path):
        if ("exists", path) in self.errors:
            raise self.errors[("exists", path)]
        return path in self.versions or path in self.links

    def home(self):
        return self._home

    def long_path(self, path):
        return self.long_paths.get(path, path)

    def short_path(self, path):
        return self.short_paths.get(path, path)

    def names(self):
        return self._names


class ByteProbe(FakeProbe):
    """FakeProbe whose `py -0p` and `where.exe` answers are the bytes the tools print (raw: {tuple(argv): bytes}): they
    go through the real Probe.run_stdout, which decodes them in `pages`, what windows_code_pages() returns."""

    def __init__(self, raw, pages=(850, 1252), **answers):
        super().__init__({}, **answers)
        self.raw, self.pages = dict(raw), pages

    def run_stdout(self, argv):
        done = chp.subprocess.CompletedProcess(argv, 0, self.raw[tuple(argv)])
        with mock.patch.object(chp.subprocess, "run", return_value=done):
            return chp.Probe.run_stdout(self, argv)

    def code_pages(self):
        return self.pages


class FakeWinreg:
    """winreg over a dict tree: a key is a dict of subkeys, with its values under "=" and an OSError standing for a key
    that exists but cannot be opened; a value may be an OSError too."""
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE = "HKCU", "HKLM"
    KEY_READ, KEY_WOW64_64KEY = 1, 2

    class Key(dict):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def __init__(self, roots):
        self.roots = roots

    def OpenKey(self, key, sub, *_):
        node = self.roots.get((key, sub), FileNotFoundError(sub)) if isinstance(key, str) else key
        if not isinstance(key, str):
            for part in sub.split("\\"):
                node = node.get(part, FileNotFoundError(part)) if isinstance(node, dict) else node
        if isinstance(node, OSError):
            raise node
        return self.Key(node)

    def QueryInfoKey(self, key):
        return len([k for k in key if k != "="]), len(key.get("=", {})), 0

    def EnumKey(self, key, i):
        return [k for k in key if k != "="][i]

    def QueryValueEx(self, key, name):
        value = key.get("=", {}).get(name, FileNotFoundError(name))
        if isinstance(value, OSError):
            raise value
        return value, 1


def laptop(py_0p=PY_0P, where=WHERE, regs=(REG_314,), extra_versions=None, py_0p_exit=0, where_exit=0, raw=None,
           pages=(850, 1252)):
    versions = {p: "Python 3.14.4\n" for p in where.split()}
    versions[CORE] = "Python 3.14.4\n"
    versions.update(extra_versions or {})
    if raw is not None:  # the bytes `py -0p` and `where.exe` print, decoded in `pages`; `where` is then their text
        return ByteProbe(raw, pages, versions=versions, registrations=regs)
    return FakeProbe({("py", "-0p"): (py_0p_exit, py_0p), ("where.exe", "python", "python3", "py"): (where_exit, where)},
                     versions, regs)


def run(probe, system):
    out = io.StringIO()
    code = chp.main(probe=probe, system=system, out=out)
    return code, out.getvalue().splitlines()


class TestWindows(unittest.TestCase):
    def test_the_laptop_passes_with_paths_under_home_shortened(self):
        code, lines = run(laptop(), "win32")
        self.assertEqual(lines[-1], "RESULT: PASS")
        self.assertEqual(code, 0)
        self.assertIn("OK    py -0p -V:3.14[-64]: ~\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe: Python 3.14.4", lines)
        self.assertEqual(sum(line.startswith("OK    where.exe: ~\\AppData\\") for line in lines), 4)
        self.assertTrue(any(line.startswith("INFO  where.exe: ~\\") and "py.exe" in line for line in lines))
        self.assertFalse([line for line in lines if "alice" in line.lower() or "laptop-7" in line.lower()])

    def test_a_second_registration_fails(self):
        old = "C:\\Python312\\python.exe"
        code, lines = run(laptop(py_0p=PY_0P + f" -V:3.12 *        {old}\n", extra_versions={old: "Python 3.12.10\n"}),
                          "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  py -0p -V:3.12: C:\\Python312\\python.exe: Python 3.12.10 (exit 0), not Python 3.14.4", lines)

    def test_a_second_registration_in_the_registry_fails(self):
        old = "C:\\Program Files (x86)\\Python313-32"
        reg = Reg("HKLM", "HKLM\\Software\\WOW6432Node\\Python", "PythonCore", "3.13-32", old, None)
        code, lines = run(laptop(regs=(REG_314, reg), extra_versions={old + "\\python.exe": "Python 3.13.5\n"}), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  PEP 514 HKLM\\Software\\WOW6432Node\\Python\\PythonCore\\3.13-32: "
                      "C:\\Program Files (x86)\\Python313-32\\python.exe: Python 3.13.5 (exit 0), not Python 3.14.4", lines)

    def test_another_companys_cpython_3_14_4_passes(self):
        # PEP 514's Company names the distributor; the interpreter itself says what it is.
        conda = "C:\\conda\\python.exe"
        reg = Reg("HKLM", "HKLM\\Software\\Python", "ContinuumAnalytics", "Anaconda314-64", "C:\\conda", None)
        code, lines = run(laptop(py_0p=PY_0P + f" -V:ContinuumAnalytics/Anaconda314-64  {conda}\n", regs=(REG_314, reg),
                                 extra_versions={conda: "Python 3.14.4\n"}), "win32")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        self.assertIn("OK    py -0p -V:ContinuumAnalytics/Anaconda314-64: C:\\conda\\python.exe: Python 3.14.4", lines)
        self.assertIn("OK    PEP 514 HKLM\\Software\\Python\\ContinuumAnalytics\\Anaconda314-64: C:\\conda\\python.exe: "
                      "Python 3.14.4", lines)

    def test_an_interpreter_whose_implementation_is_pypy_fails(self):
        pypy = "C:\\pypy\\python.exe"
        probe = laptop(where=WHERE + pypy + "\n", extra_versions={pypy: "Python 3.14.4\n"})
        probe.implementations = {pypy: "pypy\n"}
        code, lines = run(probe, "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  where.exe: C:\\pypy\\python.exe: Python 3.14.4, but implementation pypy (exit 0), not cpython",
                      lines)

    def test_a_failing_py_0p_fails_even_with_entries_listed(self):
        code, lines = run(laptop(py_0p_exit=1), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("OK    py -0p -V:3.14[-64]: ~\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe: Python 3.14.4",
                      lines)
        self.assertIn("FAIL  py -0p: exit 1: -V:3.14[-64] *   ~\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe", lines)

    def test_where_exe_finding_nothing_is_normal_but_an_error_fails(self):
        code, lines = run(laptop(where="", where_exit=1), "win32")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        code, lines = run(laptop(where="", where_exit=2), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  where.exe: exit 2, not 0 (found) or 1 (none found)", lines)

    def test_a_wrong_version_on_path_fails(self):
        old = "C:\\Tools\\Python311\\python.exe"
        code, lines = run(laptop(where=old + "\n" + WHERE, extra_versions={old: "Python 3.11.9\n"}), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  where.exe: C:\\Tools\\Python311\\python.exe: Python 3.11.9 (exit 0), not Python 3.14.4", lines)

    def test_an_orphaned_key_warns_and_does_not_fail(self):
        regs = (Reg("HKCU", "HKCU\\Software\\Python", "PythonCore", "3.11", None, None), REG_314,
                Reg("HKCU", "HKCU\\Software\\Python", "PythonCore", "3.12", None, None))
        code, lines = run(laptop(regs=regs), "win32")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        self.assertIn("WARN  PEP 514 HKCU\\Software\\Python\\PythonCore\\3.11: "
                      "no InstallPath: an orphaned key, which py -0p ignores; not counted", lines)
        self.assertEqual(sum(line.startswith("WARN  PEP 514") for line in lines), 2)

    def test_an_unreadable_pep_514_key_fails_and_is_not_called_orphaned(self):
        home_py = WIN_HOME + "\\AppData\\Local\\Python\\pythoncore-3.14-64"
        winreg = FakeWinreg({
            ("HKCU", "Software\\Python"): {"PythonCore": {
                "3.11": {},
                "3.12": {"InstallPath": PermissionError("3.12")},
                "3.13": {"InstallPath": {"=": {"": "C:\\Py313", "ExecutablePath": PermissionError("ExecutablePath")}}},
                "3.14": {"InstallPath": {"=": {"": home_py, "ExecutablePath": CORE}}},
            }},
            ("HKLM", "Software\\Python"): PermissionError("Software\\Python"),
        })
        regs = chp.read_registrations(winreg)
        code, lines = run(laptop(regs=regs), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("WARN  PEP 514 HKCU\\Software\\Python\\PythonCore\\3.11: "
                      "no InstallPath: an orphaned key, which py -0p ignores; not counted", lines)
        self.assertIn("FAIL  PEP 514 HKCU\\Software\\Python\\PythonCore\\3.12: "
                      "cannot be read (PermissionError): the registrations are unknown", lines)
        self.assertIn("FAIL  PEP 514 HKCU\\Software\\Python\\PythonCore\\3.13: "
                      "cannot be read (PermissionError): the registrations are unknown", lines)
        self.assertIn("FAIL  PEP 514 HKLM\\Software\\Python: cannot be read (PermissionError): the registrations are unknown",
                      lines)
        self.assertIn("OK    PEP 514 HKCU\\Software\\Python\\PythonCore\\3.14: "
                      "~\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe: Python 3.14.4", lines)
        self.assertEqual(sum(line.startswith("WARN  PEP 514") for line in lines), 1)

    def test_a_registered_interpreter_that_cannot_be_inspected_fails(self):
        locked = "C:\\Locked\\Python314"
        reg = Reg("HKLM", "HKLM\\Software\\Python", "PythonCore", "3.14-locked", locked, None)
        probe = laptop(regs=(REG_314, reg))
        probe.errors = {("exists", locked + "\\python.exe"): PermissionError(locked)}
        code, lines = run(probe, "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  PEP 514 HKLM\\Software\\Python\\PythonCore\\3.14-locked: C:\\Locked\\Python314\\python.exe: "
                      "cannot be inspected (PermissionError), so it cannot be judged", lines)

    def test_a_pep_514_value_that_is_not_a_string_fails(self):
        winreg = FakeWinreg({("HKCU", "Software\\Python"): {"PythonCore": {
            "3.14": {"InstallPath": {"=": {"": "C:\\Py314", "ExecutablePath": 1}}}}}})
        code, lines = run(laptop(regs=chp.read_registrations(winreg)), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  PEP 514 HKCU\\Software\\Python\\PythonCore\\3.14: "
                      "cannot be read (UnexpectedValueType): the registrations are unknown", lines)

    def test_py_0p_or_where_exe_exiting_0_with_no_output_fails(self):
        code, lines = run(laptop(py_0p=""), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  py -0p: exit 0 but printed nothing, neither a registration nor that none exists", lines)
        code, lines = run(laptop(where=""), "win32")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  where.exe: exit 0 (found) but printed no path", lines)

    def test_the_8_3_alias_of_a_long_user_name_is_redacted(self):
        home = "C:\\Users\\alicewonder"
        alias = "C:\\Users\\ALICEW~1\\py\\python.exe"
        probe = laptop(where=alias + "\n", extra_versions={alias: "Python 3.14.4\n"})
        probe._home, probe._names = home, {"alicewonder"}
        code, lines = run(probe, "win32")
        self.assertEqual(code, 0)
        self.assertIn("OK    where.exe: C:\\Users\\<redacted>\\py\\python.exe: Python 3.14.4", lines)
        self.assertFalse([line for line in lines if "~1" in line])

    def test_a_user_or_host_name_outside_home_is_redacted(self):
        other = "D:\\alice\\py\\python.exe"
        share = "\\\\laptop-7\\tools\\python3.exe"
        code, lines = run(laptop(where=WHERE + other + "\n" + share + "\n",
                                 extra_versions={other: "Python 3.14.4\n", share: "Python 3.14.4\n"}), "win32")
        self.assertEqual(code, 0)
        self.assertIn("OK    where.exe: D:\\<redacted>\\py\\python.exe: Python 3.14.4", lines)
        self.assertIn("OK    where.exe: \\\\<redacted>\\tools\\python3.exe: Python 3.14.4", lines)

    def test_an_8_3_short_path_under_home_is_expanded_or_shortened_to_home(self):
        short = "C:\\Users\\ALICE~1\\APPDAT~1\\Local\\Temp\\py\\python.exe"
        gone = "C:\\Users\\ALICE~1\\gone\\python3.exe"
        probe = laptop(where=WHERE + short + "\n" + gone + "\n",
                       extra_versions={short: "Python 3.14.4\n", gone: "Python 3.14.4\n"})
        probe.long_paths = {short: WIN_HOME + "\\AppData\\Local\\Temp\\py\\python.exe"}
        probe.short_paths = {WIN_HOME: "C:\\Users\\ALICE~1"}
        code, lines = run(probe, "win32")
        self.assertEqual(code, 0)
        self.assertIn("OK    where.exe: ~\\AppData\\Local\\Temp\\py\\python.exe: Python 3.14.4", lines)
        self.assertIn("OK    where.exe: ~\\gone\\python3.exe: Python 3.14.4", lines)
        self.assertFalse([line for line in lines if "~1" in line or "ALICE" in line.upper()])

    # Only when os.name is "nt" does the check decode the bytes in a code page, whatever host the tests run on.
    @mock.patch.object(chp.os, "name", "nt")
    def test_where_exe_bytes_in_the_console_code_page_decode_to_the_path_and_pass(self):
        # The console output code page is 850: where.exe prints `é` as byte 0x82, which is not UTF-8.
        probe = laptop(raw={WHERE_ARGV: WHERE_850, PY_0P_ARGV: PY_0P.encode()}, where=CAFE + "\n")
        self.assertEqual(probe.run_stdout(WHERE_ARGV), (0, CAFE + "\n"))
        code, lines = run(probe, "win32")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        self.assertIn("OK    where.exe: C:\\Tools\\café\\python.exe: Python 3.14.4", lines)
        self.assertFalse([line for line in lines if "\ufffd" in line])

    @mock.patch.object(chp.os, "name", "nt")
    def test_where_exe_bytes_in_the_ansi_code_page_without_a_console_decode_to_the_path_and_pass(self):
        # Without a console the console output code page is 0: where.exe prints in the ANSI code page, 0xe9 for `é`.
        probe = laptop(raw={WHERE_ARGV: WHERE_1252, PY_0P_ARGV: PY_0P.encode()}, pages=(0, 1252), where=CAFE + "\n")
        self.assertEqual(probe.run_stdout(WHERE_ARGV), (0, CAFE + "\n"))
        code, lines = run(probe, "win32")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        self.assertIn("OK    where.exe: C:\\Tools\\café\\python.exe: Python 3.14.4", lines)

    @mock.patch.object(chp.os, "name", "nt")
    def test_py_0p_bytes_in_the_ansi_code_page_decode_to_the_path_and_are_a_registration(self):
        # py prints in the ANSI code page 1252, 0xe9 for `é`, whatever the console output code page, 437 here.
        probe = laptop(raw={PY_0P_ARGV: PY_0P_1252, WHERE_ARGV: WHERE.encode()}, pages=(437, 1252),
                       extra_versions={CAFE: "Python 3.14.4\n"})
        self.assertEqual(probe.run_stdout(PY_0P_ARGV), (0, CAFE_LINE))
        code, lines = run(probe, "win32")
        self.assertIn("OK    py -0p -V:3.14[-64]: C:\\Tools\\café\\python.exe: Python 3.14.4", lines)
        self.assertFalse([line for line in lines if line.startswith("FAIL")])
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))

    @mock.patch.object(chp.os, "name", "nt")
    def test_py_0p_bytes_in_utf_8_decode_to_the_path_and_are_a_registration(self):
        probe = laptop(raw={PY_0P_ARGV: PY_0P_UTF8, WHERE_ARGV: WHERE.encode()},
                       extra_versions={CAFE: "Python 3.14.4\n"})
        self.assertEqual(probe.run_stdout(PY_0P_ARGV), (0, CAFE_LINE))
        code, lines = run(probe, "win32")
        self.assertIn("OK    py -0p -V:3.14[-64]: C:\\Tools\\café\\python.exe: Python 3.14.4", lines)
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))

    @mock.patch.object(chp.os, "name", "nt")
    def test_where_exe_bytes_in_utf_8_with_console_code_page_65001_decode_to_the_path_and_pass(self):
        probe = laptop(raw={WHERE_ARGV: WHERE_UTF8, PY_0P_ARGV: PY_0P.encode()}, pages=(65001, 1252), where=CAFE + "\n")
        self.assertEqual(probe.run_stdout(WHERE_ARGV), (0, CAFE + "\n"))
        code, lines = run(probe, "win32")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        self.assertIn("OK    where.exe: C:\\Tools\\café\\python.exe: Python 3.14.4", lines)


class TestProbe(unittest.TestCase):
    def test_exists_is_false_only_for_a_missing_path_and_realpath_is_strict(self):
        missing = os.path.join(os.path.dirname(__file__), "no-such-folder", "python3")
        probe = chp.Probe()
        self.assertFalse(probe.exists(missing))
        self.assertTrue(probe.exists(__file__))
        with mock.patch.object(chp.os, "lstat", side_effect=PermissionError(13, "denied")):
            with self.assertRaises(PermissionError):
                probe.exists(__file__)
        with self.assertRaises(OSError):
            probe.realpath(missing)


class TestLinux(unittest.TestCase):
    HOME = "/home/alice"

    def probe(self, which, versions, links, minors=("python3.14",), path="/usr/local/bin:/usr/bin:/bin", listing=None,
              which_exit=1):
        names = ["python", "python3", *minors]
        return FakeProbe({("which", "-a", *names): (which_exit, which)}, versions, home=self.HOME, links=links,
                         path=path,
                         listing=listing or {"/usr/bin": [*minors, "python3", "python3.14-config"]})

    def test_the_os_owned_python3_and_the_python3_n_it_links_to_are_excluded(self):
        # The workstation: /usr/bin/python3 links to /usr/bin/python3.14; /bin links to /usr/bin.
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14", "/bin": "/usr/bin"}
        which = "/usr/bin/python3\n/bin/python3\n/usr/bin/python3.14\n/bin/python3.14\n"
        versions = {p: "Python 3.12.3\n" for p in which.split()}
        code, lines = run(self.probe(which, versions, links), "linux")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        self.assertEqual(sum(line.startswith("EXCL  which -a: ") for line in lines), 4)
        self.assertIn("EXCL  which -a: /usr/bin/python3: the OS-owned /usr/bin/python3, excluded by the criterion: "
                      "Python 3.12.3 (exit 0), not Python 3.14.4", lines)

    def test_another_python3_n_in_usr_bin_is_not_excluded(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/usr/bin/python3\n/usr/bin/python3.12\n/usr/bin/python3.14\n"
        versions = {"/usr/bin/python3": "Python 3.14.4\n", "/usr/bin/python3.14": "Python 3.14.4\n",
                    "/usr/bin/python3.12": "Python 3.12.3\n"}
        code, lines = run(self.probe(which, versions, links, minors=("python3.12", "python3.14")), "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: /usr/bin/python3.12: Python 3.12.3 (exit 0), not Python 3.14.4", lines)

    def test_a_wrong_version_elsewhere_on_path_fails_and_home_is_shortened(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/home/alice/.local/bin/python\n/usr/bin/python3\n/usr/bin/python3.14\n"
        versions = {"/home/alice/.local/bin/python": "Python 3.13.1\n", "/usr/bin/python3": "Python 3.14.4\n",
                    "/usr/bin/python3.14": "Python 3.14.4\n"}
        code, lines = run(self.probe(which, versions, links), "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: ~/.local/bin/python: Python 3.13.1 (exit 0), not Python 3.14.4", lines)

    def test_an_empty_path_entry_is_the_current_folder(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/usr/bin/python3\n/usr/bin/python3.14\n./python3.12\n"
        versions = {"/usr/bin/python3": "Python 3.14.4\n", "/usr/bin/python3.14": "Python 3.14.4\n",
                    "./python3.12": "Python 3.12.3\n"}
        listing = {"/usr/bin": ["python3", "python3.14"], ".": ["python3.12"]}
        code, lines = run(self.probe(which, versions, links, minors=("python3.12", "python3.14"), path="/usr/bin:/bin:",
                                     listing=listing), "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: ./python3.12: Python 3.12.3 (exit 0), not Python 3.14.4", lines)

    def test_an_empty_path_is_the_current_folder(self):
        which = "./python3.12\n"
        listing = {".": ["python3.12"]}
        code, lines = run(self.probe(which, {"./python3.12": "Python 3.12.3\n"}, {}, minors=("python3.12",), path="",
                                     listing=listing), "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: ./python3.12: Python 3.12.3 (exit 0), not Python 3.14.4", lines)

    def test_a_path_folder_that_cannot_be_listed_fails_and_a_missing_one_is_skipped(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/usr/bin/python3\n/usr/bin/python3.14\n"
        versions = {p: "Python 3.14.4\n" for p in which.split()}
        listing = {"/usr/bin": ["python3", "python3.14"], "/opt/locked": PermissionError("/opt/locked")}
        code, lines = run(self.probe(which, versions, links, path="/opt/missing:/opt/locked:/usr/bin", listing=listing),
                          "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  PATH: cannot list /opt/locked (PermissionError): PATH inventory incomplete", lines)
        self.assertFalse([line for line in lines if "/opt/missing" in line])

    def test_a_path_that_cannot_be_resolved_fails(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/usr/bin/python3\n/bin/python3\n/usr/bin/python3.14\n"
        versions = {p: "Python 3.14.4\n" for p in which.split()}
        probe = self.probe(which, versions, links)
        probe.errors = {("realpath", "/bin"): PermissionError("/bin")}
        code, lines = run(probe, "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: /bin/python3: cannot be resolved (PermissionError), so the criterion's exception "
                      "cannot be judged", lines)

    def test_an_os_owned_python3_that_cannot_be_inspected_fails(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/usr/bin/python3\n/usr/bin/python3.14\n"
        versions = {p: "Python 3.14.4\n" for p in which.split()}
        probe = self.probe(which, versions, links)
        probe.errors = {("exists", "/usr/bin/python3"): PermissionError("/usr/bin/python3")}
        code, lines = run(probe, "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: /usr/bin/python3: cannot be resolved (PermissionError), so the criterion's "
                      "exception cannot be applied", lines)

    def test_which_exiting_0_with_no_output_fails(self):
        code, lines = run(self.probe("", {}, {}, which_exit=0), "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: exit 0 (all found) but printed no path", lines)

    def test_which_failing_other_than_by_finding_nothing_fails(self):
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = "/usr/bin/python3\n/usr/bin/python3.14\n"
        versions = {p: "Python 3.14.4\n" for p in which.split()}
        code, lines = run(self.probe(which, versions, links, which_exit=0), "linux")
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))
        code, lines = run(self.probe(which, versions, links, which_exit=-9), "linux")
        self.assertEqual((code, lines[-1]), (1, "RESULT: FAIL"))
        self.assertIn("FAIL  which -a: killed by signal 9, not 0 (found) or 1 (some not found)", lines)

    def test_a_which_a_answer_in_utf_8_bytes_is_decoded_to_the_path(self):
        cafe = "/opt/outils/café/bin/python3"
        links = {"/usr/bin/python3": "/usr/bin/python3.14", "/usr/bin/python3.14": "/usr/bin/python3.14"}
        which = b"/usr/bin/python3\n/opt/outils/caf\xc3\xa9/bin/python3\n"
        probe = ByteProbe({("which", "-a", "python", "python3"): which},
                          versions={"/usr/bin/python3": "Python 3.14.4\n", cafe: "Python 3.14.4\n"}, links=links)
        with mock.patch.object(chp.os, "name", "posix"):
            code, lines = run(probe, "linux")
        self.assertIn(f"OK    which -a: {cafe}: Python 3.14.4", lines)
        self.assertEqual((code, lines[-1]), (0, "RESULT: PASS"))


if __name__ == "__main__":
    unittest.main()
