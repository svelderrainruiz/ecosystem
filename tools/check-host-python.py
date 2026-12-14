#!/usr/bin/env python3
"""The host check of SYS-REQ-006: an ecosystem host has no Python interpreter other than CPython 3.14.4 on its PATH or
registered under PEP 514 (docs/installer-spec/syrs.md).

  python tools/check-host-python.py

It applies the row's fit criterion as written:

- On Windows, `py -0p` (the PEP 514 registrations) lists only CPython 3.14.4, and every `python.exe` and `python3.exe`
  that `where.exe` finds on PATH prints `Python 3.14.4` for `--version`. The PEP 514 keys under HKCU and HKLM
  Software\\Python, and HKLM Software\\WOW6432Node\\Python, are read too: a key with an InstallPath is a registration and
  its interpreter must print `Python 3.14.4`; a key without one (an orphaned key, left by an uninstall) is a WARN line
  and does not fail, because `py -0p` ignores it.
- On Linux, every `python`, `python3` and `python3.N` on PATH (`which -a`) prints `Python 3.14.4`, except the OS-owned
  `/usr/bin/python3` and the `/usr/bin/python3.N` it links to. An empty PATH entry is the current folder.

Each interpreter judged must also be CPython: `sys.implementation.name` must be `cpython`. A PEP 514 Company names the
distributor, not the implementation, so it is not judged. `py -0p` failing, or `where.exe` or `which` failing other than
by finding nothing (exit 1), is a FAIL line, and so is a PEP 514 key or value, a PATH folder or an interpreter's file
that exists but cannot be read or resolved: only one that does not exist is skipped. Output a tool should never give
(`py -0p`, `where.exe` or `which` exiting 0 and printing nothing, a line of `py -0p` not understood) is a FAIL too.

It prints one line per interpreter found, with its version, then `RESULT: PASS` or `RESULT: FAIL`. Paths in the user's
home folder start with `~`, and the user name and host name are never printed. On Windows a path is expanded to its long
form first, and the home folder's 8.3 short form (`C:\\Users\\ALICE~1`) is shortened to `~` too. Exit 0 on PASS, 1 on FAIL.

Everything the check reads from the host goes through a Probe, so tests feed it recorded outputs instead. On Windows the
bytes `where.exe` and `py` print are decoded in the code page they write in (the console output code page, or the ANSI
one without a console, for `where.exe`; UTF-8, otherwise the ANSI code page, for `py`), so that a non-ASCII path is read
correctly on a host whose console code page is not 65001.
"""
import ntpath
import os
import posixpath
import re
import socket
import subprocess
import sys
from collections import namedtuple

# SYS-REQ-006's fit criterion names the version itself; it is the content of .python-version (SYS-REQ-005).
WANTED = "Python 3.14.4"
TIMEOUT = 30
SHOWN = 120
IMPLEMENTATION = "import sys; print(sys.implementation.name)"

Line = namedtuple("Line", "level source path detail")
# One PEP 514 key: hive label ("HKCU", "HKLM", "HKLM (32-bit)"), its root, company, tag, and the InstallPath key's
# default value and ExecutablePath value; install_path is None when the key has no InstallPath subkey. error names the
# exception when a key that exists cannot be read; company and tag are then "" if the failure is above them.
Registration = namedtuple("Registration", "hive root company tag install_path executable error", defaults=(None,))

# `py -0p`: " -V:3.14[-64] *   C:\...\python.exe" (install manager), " -V:3.14 *        C:\...\python.exe"
# (the 3.11+ launcher), " -3.9-64        C:\...\python.exe" (older launchers).
PY_LINE = re.compile(r"^\s*-(?:V:)?(?P<tag>[^\s\[]+)(?P<arch>\[[^\]]*\])?(?:\s+\*)?\s+(?P<path>\S.*?)\s*$")
PYTHON3_N = re.compile(r"python3\.[0-9]+")
OS_OWNED = "/usr/bin/python3"
PEP514_ROOTS = (
    ("HKCU", "HKEY_CURRENT_USER", r"Software\Python"),
    ("HKLM", "HKEY_LOCAL_MACHINE", r"Software\Python"),
    ("HKLM", "HKEY_LOCAL_MACHINE", r"Software\WOW6432Node\Python"),
)


class Probe:
    """The real host. Each method is replaced in tests."""

    def run(self, argv):
        """(exit code, stdout and stderr joined), or (None, reason) when the program cannot be started."""
        try:
            done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, type(exc).__name__
        return done.returncode, (done.stdout or "") + (done.stderr or "")

    def run_stdout(self, argv):
        """Like run, but stdout only, for tools whose stderr is a note (`where.exe`, `which`); the bytes of `where.exe`
        and `py` are decoded in the code page they write in (decode_native)."""
        try:
            done = subprocess.run(argv, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, type(exc).__name__
        return done.returncode, decode_native(argv[0], done.stdout or b"", self.code_pages())

    def code_pages(self):
        """(console output code page, ANSI code page), which decode_native decodes `where.exe` and `py` in."""
        return windows_code_pages()

    def registrations(self):
        import winreg

        return read_registrations(winreg)

    def path(self):
        return os.environ.get("PATH", os.defpath)

    def listdir(self, folder):
        return os.listdir(folder)

    def realpath(self, path):
        """The resolved path; OSError when a part of it is missing, cannot be read or loops."""
        return os.path.realpath(path, strict=True)

    def exists(self, path):
        """False only when the path does not exist; any other error inspecting it (PermissionError) propagates."""
        try:
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            return False
        return True

    def home(self):
        return os.path.expanduser("~")

    def long_path(self, path):
        """The path with its 8.3 short names expanded (Windows), or the path unchanged when it cannot be expanded."""
        return _win_path("GetLongPathNameW", path)

    def short_path(self, path):
        """The path's 8.3 short form (Windows), or the path unchanged when it has none or cannot be read."""
        return _win_path("GetShortPathNameW", path)

    def names(self):
        """The user name and host name, which the output must never show."""
        names = {os.environ.get(v, "") for v in ("USERNAME", "USER", "LOGNAME", "COMPUTERNAME", "HOSTNAME")}
        try:
            import getpass
            names.add(getpass.getuser())
        except Exception:  # getpass raises OSError or KeyError where no user name is known
            pass
        names.add(socket.gethostname())
        names.add(socket.gethostname().split(".")[0])
        names.add(posixpath.basename(self.home().replace("\\", "/").rstrip("/")))
        return {n for n in names if n and n not in ("~", ".", "/")}


def _win_path(function, path):
    if not path or sys.platform != "win32":
        return path
    try:
        import ctypes

        call = getattr(ctypes.windll.kernel32, function)
        size = call(path, None, 0)
        if not size:
            return path
        buf = ctypes.create_unicode_buffer(size)
        got = call(path, buf, size)
    except (OSError, AttributeError, ValueError):
        return path
    return buf.value if 0 < got < size and buf.value else path


def windows_code_pages():
    """(console output code page, ANSI code page), the code pages `where.exe` and `py` write in; (0, 0) off Windows,
    where there is none to read."""
    if sys.platform != "win32":
        return 0, 0
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetConsoleOutputCP.restype = ctypes.c_uint
    kernel32.GetACP.restype = ctypes.c_uint
    return kernel32.GetConsoleOutputCP() or 0, kernel32.GetACP()


def decode_native(program, data, pages):
    """The text of the bytes `program` printed, which a Windows tool writes in a code page rather than UTF-8:
    `where.exe` in the console output code page, or the ANSI one when the process has no console (pages[0] is then 0),
    and `py` in the ANSI code page unless its bytes are valid UTF-8. pages is what windows_code_pages() returns. Any
    other program, and everything off Windows, is UTF-8. Bytes a code page cannot decode become U+FFFD."""
    name = ntpath.basename(program).lower() if os.name == "nt" else ""
    codec = "utf-8"
    if name == "where.exe":
        codec = f"cp{pages[0] or pages[1]}"
    elif name == "py":
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            codec = f"cp{pages[1]}"
    try:
        return data.decode(codec, errors="replace")
    except LookupError:
        return data.decode("mbcs", errors="replace")


class UnexpectedValueType(OSError):
    """A PEP 514 value that is not a string."""


def read_registrations(winreg):
    """The PEP 514 keys, read through winreg (or a stand-in). Only a key or value that does not exist
    (FileNotFoundError) is skipped or makes an orphaned key; any other error reading one is a Registration with error."""
    found = []
    for hive, root, path in PEP514_ROOTS:
        where = f"{hive}\\{path}"
        try:
            top = winreg.OpenKey(getattr(winreg, root), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        except FileNotFoundError:
            continue
        except OSError as exc:
            found.append(Registration(hive, where, "", "", None, None, type(exc).__name__))
            continue
        with top:
            try:
                companies = _subkeys(winreg, top)
            except OSError as exc:
                found.append(Registration(hive, where, "", "", None, None, type(exc).__name__))
                continue
            for company in companies:
                try:
                    with winreg.OpenKey(top, company) as ckey:
                        tags = _subkeys(winreg, ckey)
                        for tag in tags:
                            try:
                                install_path, executable = _install_path(winreg, ckey, tag)
                            except OSError as exc:
                                found.append(Registration(hive, where, company, tag, None, None, type(exc).__name__))
                            else:
                                found.append(Registration(hive, where, company, tag, install_path, executable))
                except OSError as exc:
                    found.append(Registration(hive, where, company, "", None, None, type(exc).__name__))
    return found


def _install_path(winreg, ckey, tag):
    """(InstallPath's default value, its ExecutablePath); (None, None) when the tag has no InstallPath key."""
    try:
        ikey = winreg.OpenKey(ckey, tag + r"\InstallPath")
    except FileNotFoundError:
        return None, None
    with ikey:
        return _value(winreg, ikey, "") or "", _value(winreg, ikey, "ExecutablePath")


def _subkeys(winreg, key):
    """The names of a key's subkeys; any error reading them propagates."""
    count = winreg.QueryInfoKey(key)[0]
    return [winreg.EnumKey(key, i) for i in range(count)]


def _value(winreg, key, name):
    try:
        value, _ = winreg.QueryValueEx(key, name)
    except FileNotFoundError:
        return None
    if not isinstance(value, str):
        raise UnexpectedValueType(name or "(default)")
    return value


def path_dirs(path, sep=":"):
    """The folders of a PATH value. An empty entry, and so an empty PATH, is the current folder, as the shell has it."""
    return [d or "." for d in path.split(sep)]


def first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            line = line.strip()
            return line if len(line) <= SHOWN else line[:SHOWN - 1] + "…"
    return ""


def version_line(probe, source, path):
    """The line of one interpreter that the criterion judges: OK when `--version` prints exactly WANTED."""
    code, text = probe.run([path, "--version"])
    if code is None:
        return Line("FAIL", source, path, f"cannot be started ({text})")
    version = first_line(text)
    if code != 0 or version != WANTED:
        return Line("FAIL", source, path, f"{version or 'prints nothing'} (exit {code}), not {WANTED}")
    code, text = probe.run([path, "-c", IMPLEMENTATION])
    if code is None:
        return Line("FAIL", source, path, f"{version}, but its implementation cannot be read ({text})")
    implementation = first_line(text)
    if code != 0 or implementation != "cpython":
        return Line("FAIL", source, path, f"{version}, but implementation {implementation or 'unknown'} (exit {code}), not cpython")
    return Line("OK", source, path, version)


def exit_status(code):
    return f"killed by signal {-code}" if code < 0 else f"exit {code}"


def check_windows(probe):
    lines = []
    code, text = probe.run_stdout(["py", "-0p"])
    if code is None:
        lines.append(Line("FAIL", "py -0p", "", f"py cannot be started ({text}), so the PEP 514 registrations are unknown"))
    else:
        for raw in text.splitlines():
            if not raw.strip() or "no installed python" in raw.lower():
                continue
            m = PY_LINE.match(raw)
            if not m:
                lines.append(Line("FAIL", "py -0p", "", f"line not understood: {first_line(raw)}"))
                continue
            lines.append(version_line(probe, f"py -0p -V:{m['tag']}{m['arch'] or ''}", m["path"]))
        if code != 0:
            lines.append(Line("FAIL", "py -0p", "", f"{exit_status(code)}: {first_line(text) or 'no output'}"))
        elif not text.strip():
            lines.append(Line("FAIL", "py -0p", "", "exit 0 but printed nothing, neither a registration nor that none exists"))

    code, text = probe.run_stdout(["where.exe", "python", "python3", "py"])
    if code is None:
        lines.append(Line("FAIL", "where.exe", "", f"where.exe cannot be started ({text})"))
    elif code not in (0, 1):
        lines.append(Line("FAIL", "where.exe", "", f"{exit_status(code)}, not 0 (found) or 1 (none found)"))
    if code == 0 and not text.strip():
        lines.append(Line("FAIL", "where.exe", "", "exit 0 (found) but printed no path"))
    for raw in (text.splitlines() if code is not None else []):
        path = raw.strip()
        if not path:
            continue
        name = ntpath.basename(path).lower()
        if name in ("python.exe", "python3.exe"):
            lines.append(version_line(probe, "where.exe", path))
        elif name == "py.exe":
            got = version_line(probe, "where.exe", path)
            lines.append(Line("INFO", "where.exe", path, f"the launcher, not judged by the criterion: {got.detail}"))
        else:
            lines.append(Line("INFO", "where.exe", path, "not python.exe or python3.exe, not judged by the criterion"))

    for reg in probe.registrations():
        source = "PEP 514 " + "\\".join(part for part in (reg.root, reg.company, reg.tag) if part)
        if reg.error:
            lines.append(Line("FAIL", source, "", f"cannot be read ({reg.error}): the registrations are unknown"))
            continue
        if reg.company == "PyLauncher":
            continue  # PEP 514 reserves this company for py.exe's own settings; it registers no interpreter
        if reg.install_path is None:
            lines.append(Line("WARN", source, "", "no InstallPath: an orphaned key, which py -0p ignores; not counted"))
            continue
        exe = reg.executable or (ntpath.join(reg.install_path, "python.exe") if reg.install_path else "")
        if not exe:
            lines.append(Line("WARN", source, "", "InstallPath names no folder, which py -0p ignores; not counted"))
        else:
            try:
                present = probe.exists(exe)
            except OSError as exc:
                lines.append(Line("FAIL", source, exe, f"cannot be inspected ({type(exc).__name__}), so it cannot be judged"))
                continue
            if present:
                lines.append(version_line(probe, source, exe))
            else:
                lines.append(Line("WARN", source, exe, "the registered interpreter does not exist; not counted"))
    return lines


def _version_key(name):
    return int(name.rsplit(".", 1)[1])


def check_linux(probe):
    lines = []
    minors = set()
    for folder in path_dirs(probe.path()):
        try:
            minors.update(n for n in probe.listdir(folder) if PYTHON3_N.fullmatch(n))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            lines.append(Line("FAIL", "PATH", "", f"cannot list {folder} ({type(exc).__name__}): PATH inventory incomplete"))
    names = ["python", "python3", *sorted(minors, key=_version_key)]
    code, text = probe.run_stdout(["which", "-a", *names])
    if code is None:
        return lines + [Line("FAIL", "which -a", "", f"which cannot be started ({text})")]
    if code not in (0, 1):
        lines.append(Line("FAIL", "which -a", "", f"{exit_status(code)}, not 0 (found) or 1 (some not found)"))
    if code == 0 and not text.strip():
        lines.append(Line("FAIL", "which -a", "", "exit 0 (all found) but printed no path"))
    try:
        os_target = probe.realpath(OS_OWNED) if probe.exists(OS_OWNED) else None
    except OSError as exc:
        os_target = None
        lines.append(Line("FAIL", "which -a", OS_OWNED, f"cannot be resolved ({type(exc).__name__}), so the criterion's "
                          "exception cannot be applied"))
    for raw in text.splitlines():
        path = raw.strip()
        if not path:
            continue
        name = posixpath.basename(path)
        try:
            # The folder is resolved, the file is not: /bin/python3 is /usr/bin/python3 where /bin links to /usr/bin.
            placed = posixpath.join(probe.realpath(posixpath.dirname(path) or "."), name)
            excluded = bool(os_target) and (placed == OS_OWNED or (
                posixpath.dirname(placed) == "/usr/bin" and PYTHON3_N.fullmatch(name) is not None
                and probe.realpath(placed) == os_target))
        except OSError as exc:
            lines.append(Line("FAIL", "which -a", path, f"cannot be resolved ({type(exc).__name__}), so the criterion's "
                              "exception cannot be judged"))
            continue
        if excluded:
            got = version_line(probe, "which -a", path)
            what = "the OS-owned /usr/bin/python3" if placed == OS_OWNED else "the /usr/bin/python3.N it links to"
            lines.append(Line("EXCL", "which -a", path, f"{what}, excluded by the criterion: {got.detail}"))
        else:
            lines.append(version_line(probe, "which -a", path))
    return lines


def redact(text, homes, names, windows):
    """Shorten each form of the home folder to `~`, then replace each user or host name with `<redacted>`."""
    for home in sorted({h.rstrip("\\/") for h in homes if h and h.rstrip("\\/")}, key=len, reverse=True):
        pattern = re.escape(home) + r"(?=[\\/]|$)"
        text = re.sub(pattern, "~", text, flags=re.I if windows else 0)
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", "<redacted>", text, flags=re.I)
        if windows:
            # A name's 8.3 alias (ALICEW~1 for alicewonder), in case a path could be neither expanded nor shortened.
            stem = re.sub(r"[\s.]", "", name)[:6]
            if stem:
                text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(stem)}~[0-9]+(?![A-Za-z0-9])", "<redacted>", text, flags=re.I)
    return text


def main(argv=None, probe=None, system=None, out=None):
    probe = probe or Probe()
    system = system or sys.platform
    out = out or sys.stdout
    windows = system == "win32"
    if windows:
        lines = check_windows(probe)
    elif system.startswith("linux"):
        lines = check_linux(probe)
    else:
        lines = [Line("FAIL", "host", "", f"no check for {system}; SYS-REQ-006 has one for Windows and Linux")]
    home, names = probe.home(), probe.names()
    homes = [home]
    if windows:
        # An 8.3 path (C:\Users\ALICE~1\...) is expanded; one that cannot be (the file is gone) still loses the home.
        homes += [probe.long_path(home), probe.short_path(home)]
        lines = [line._replace(path=probe.long_path(line.path)) if line.path else line for line in lines]
    print(f"SYS-REQ-006 host check ({'Windows' if windows else system}): each interpreter must print {WANTED}", file=out)
    for line in lines:
        where = f"{line.path}: " if line.path else ""
        print(redact(f"{line.level:<4}  {line.source}: {where}{line.detail}", homes, names, windows), file=out)
    failed = any(line.level == "FAIL" for line in lines)
    print(f"RESULT: {'FAIL' if failed else 'PASS'}", file=out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
