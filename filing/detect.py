"""Detection for the filing kit (ecosystem#106): VIPM edition and activation, LabVIEW 2026 Q3 64-bit and its known-answer probe, Node,
Python, Git and VS Code. NI products are only detected, never installed.

Every external program runs through a bounded runner (filing.run.run_bounded) with VIPM_NONINTERACTIVE=1, and every registry read
goes through a small reader, so the tests drive both with fakes. The account-name lookup (account_name) is a call into Windows in this
process, not a program, so the runner does not bound it: for a domain account Windows may ask the domain controller, and the lookup
then waits as long as Windows' own network time-out (ecosystem#145). The process list the probe reads (running_images) is such a call
too. A result holds versions, editions, states and reasons only: no serial, no installation id, no user name and no path.
"""
import codecs
import configparser
import json
import math
import ntpath
import os
import re
import uuid

VIPM_RELATIVE = ("JKI\\VI Package Manager\\support\\vipm.exe",)
LABVIEW_ROOT = "SOFTWARE\\National Instruments\\LabVIEW"
LABVIEW_CLI_RELATIVE = "National Instruments\\Shared\\LabVIEW CLI\\LabVIEWCLI.exe"
NODE_KEY = "SOFTWARE\\Node.js"
PYTHON_CORE = "SOFTWARE\\Python\\PythonCore"
GIT_RELATIVE = ("Git\\cmd\\git.exe",)
NODE_RELATIVE = ("nodejs\\node.exe",)
# VS Code's system installer (Inno Setup) always registers under this AppId; the user installer uses another one, in HKCU.
VSCODE_SYSTEM_KEY = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{EA457B21-F73E-494C-ACAB-524FDE069978}_is1"
VERSION_TIMEOUT = 30
COMMUNITY_MESSAGE = "requires VIPM Professional"
VIPM_ENTITLEMENT_EXIT = 6
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
# LabVIEW's VI Server port when LabVIEW.ini sets none, and the most of that file the probe reads (ecosystem#187).
VI_SERVER_DEFAULT_PORT = 3363
LABVIEW_INI_MAX_BYTES = 1 << 20
# The access right that reads a process's image path, also of another account's process, and how often the probe looks whether the
# LabVIEW it closed has gone (ecosystem#183).
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CLOSE_CHECK_SECONDS = 1
# The LabVIEW CLI's error when it could not connect to LabVIEW in time, as a whole number: not -3500001, 350000 or -350000.5.
CLI_NOT_CONNECTED = re.compile(r"(?<![\w.])-350000(?!\w|\.\d)")
# KNOWNFOLDERIDs of the machine folders the elevated helper runs programs from or writes below (ProgramFiles is FOLDERID_ProgramFilesX64).
KNOWN_FOLDERS = {"System": "1AC14E77-02E7-4E5D-B744-2EB1AE5198B7", "ProgramFiles": "6D809377-6AF0-444B-8957-A3773F02200E",
                 "ProgramFilesX86": "7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E", "ProgramData": "62AB5D82-FDC1-4DC3-A9DD-070D1D495D97"}


def known_folders():
    """The System, 64-bit and 32-bit Program Files and ProgramData folders as Windows reports them (SHGetKnownFolderPath), never from
    the environment: the helper runs elevated, and SystemRoot, ProgramW6432, ProgramFiles and ProgramData are variables the user who
    starts it can set, so a planted folder could supply a program it runs as administrator. Empty on a host that is not Windows."""
    if os.name != "nt":
        return {}
    import ctypes
    from ctypes import wintypes
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    get = shell32.SHGetKnownFolderPath
    get.argtypes = (ctypes.c_char_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p))
    get.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
    found = {}
    for name, folder_id in KNOWN_FOLDERS.items():
        path = ctypes.c_void_p()
        try:
            if get(uuid.UUID(folder_id).bytes_le, 0, None, ctypes.byref(path)) != 0 or not path.value:
                raise OSError(f"Windows did not report the {name} folder")
            found[name] = ctypes.wstring_at(path.value)
        finally:
            ole32.CoTaskMemFree(path)
    return found


def account_name(sid, winapi=None):
    """The account name Windows records for a SID (LookupAccountSidW), without its domain, or None: off Windows, for a malformed SID,
    or when Windows cannot map it (a deleted account, or a domain account Windows has no cached name for and cannot ask the domain
    controller about). For a domain account Windows may ask the domain controller; nothing else leaves the PC. winapi is
    (advapi32, kernel32, get_last_error), Windows' own by default; the tests pass fakes, so this runs on any OS."""
    if not isinstance(sid, str) or (winapi is None and os.name != "nt"):
        return None
    import ctypes
    from ctypes import wintypes
    advapi32, kernel32, last_error = winapi or (ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32"),
                                                ctypes.get_last_error)
    convert = advapi32.ConvertStringSidToSidW
    convert.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))
    convert.restype = wintypes.BOOL
    lookup = advapi32.LookupAccountSidW
    lookup.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR,
                       ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(ctypes.c_int))
    lookup.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.LocalFree.restype = ctypes.c_void_p
    psid = ctypes.c_void_p()
    if not convert(sid, ctypes.byref(psid)):
        return None
    try:
        size = 257
        for _ in range(2):
            name, domain = ctypes.create_unicode_buffer(size), ctypes.create_unicode_buffer(size)
            name_len, domain_len, use = wintypes.DWORD(size), wintypes.DWORD(size), ctypes.c_int()
            if lookup(None, psid, name, ctypes.byref(name_len), domain, ctypes.byref(domain_len), ctypes.byref(use)):
                return name.value or None
            if last_error() != 122:  # ERROR_INSUFFICIENT_BUFFER; the lengths now hold the sizes needed
                return None
            size = max(size, name_len.value, domain_len.value) + 1
        return None
    finally:
        kernel32.LocalFree(psid)


def running_images(winapi=None):
    """The full image paths of the processes running now (K32EnumProcesses, then QueryFullProcessImageNameW), or None when Windows
    does not list them, and off Windows. A process the kit cannot open or name (the Idle process, one that has just exited) is left
    out; PROCESS_QUERY_LIMITED_INFORMATION is enough for another account's process. winapi is kernel32, Windows' own by default;
    the tests pass a fake, so this runs on any OS."""
    if winapi is None and os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    kernel32 = winapi or ctypes.WinDLL("kernel32", use_last_error=True)
    enum, open_process, query, close = (kernel32.K32EnumProcesses, kernel32.OpenProcess, kernel32.QueryFullProcessImageNameW,
                                        kernel32.CloseHandle)
    enum.argtypes = (ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    enum.restype = wintypes.BOOL
    open_process.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    open_process.restype = wintypes.HANDLE
    query.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    query.restype = wintypes.BOOL
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL
    # A full array may have cut the list short: it is asked for again with twice the room.
    for count in (1024 << i for i in range(8)):
        pids, used = (wintypes.DWORD * count)(), wintypes.DWORD()
        if not enum(pids, ctypes.sizeof(pids), ctypes.byref(used)):
            return None
        if used.value < ctypes.sizeof(pids):
            break
    else:
        return None
    images, name = set(), ctypes.create_unicode_buffer(32768)
    for pid in pids[:used.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = open_process(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            continue
        try:
            size = wintypes.DWORD(len(name))
            if query(handle, 0, name, ctypes.byref(size)):
                images.add(name.value)
        finally:
            close(handle)
    return images


class WinRegistry:
    """Read-only HKLM reader. view 64 is the native view, view 32 is WOW6432Node. A missing key reads as None (values) or [] (subkeys)."""

    def __init__(self):
        import winreg
        self._w = winreg

    def _open(self, path, view):
        w = self._w
        flag = w.KEY_WOW64_64KEY if view == 64 else w.KEY_WOW64_32KEY
        return w.OpenKey(w.HKEY_LOCAL_MACHINE, path, 0, w.KEY_READ | flag)

    def subkeys(self, path, view=64):
        try:
            with self._open(path, view) as k:
                names, i = [], 0
                while True:
                    try:
                        names.append(self._w.EnumKey(k, i))
                    except OSError:
                        return names
                    i += 1
        except OSError:
            return []

    def values(self, path, view=64):
        try:
            with self._open(path, view) as k:
                found, i = {}, 0
                while True:
                    try:
                        name, data, _ = self._w.EnumValue(k, i)
                    except OSError:
                        return found
                    found[name] = data
                    i += 1
        except OSError:
            return None


def env_get(environ, name, default=None):
    """Windows variable names ignore case, and a copy of os.environ there holds them in capitals."""
    if name in environ:
        return environ[name]
    folded = name.casefold()
    return next((v for k, v in environ.items() if k.casefold() == folded), default)


def program_roots(folders):
    """The 64-bit Program Files first, then the 32-bit one, from known_folders()."""
    roots = []
    for name in ("ProgramFiles", "ProgramFilesX86"):
        value = folders.get(name)
        if value and value not in roots:
            roots.append(value)
    return roots


def find_program(relatives, folders, exists):
    """The program in a machine location (Program Files, as Windows reports it) only. The helper runs elevated, so neither PATH, which
    a user can extend with a folder of their own, nor an inherited Program Files variable is ever used."""
    for root in program_roots(folders):
        for rel in relatives:
            path = ntpath.join(root, rel)
            if exists(path):
                return path
    return None


def _version(text):
    m = VERSION.search(text or "")
    return ".".join(m.groups()) if m else None


# --- VIPM -----------------------------------------------------------------------------------------------------------------------------

def parse_vipm_about(found, result):
    """`vipm --json about` -> edition and activation. Community (exit 6, `--json` needs Pro) or absent is not Pro."""
    out = {"state": "absent", "present": False, "edition": None, "activated": None, "version": None, "pro": False}
    if not found or result is None or result.missing:
        return out
    out["present"] = True
    if result.timed_out:
        out["state"] = "timeout"
        return out
    text = f"{result.stdout}\n{result.stderr}"
    if result.exit_code == VIPM_ENTITLEMENT_EXIT or COMMUNITY_MESSAGE in text:
        out.update(state="community", edition="Community")
        return out
    if result.exit_code != 0:
        out["state"] = "error"
        return out
    try:
        data = json.loads(result.stdout)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("edition"), str):
        out["state"] = "error"
        return out
    edition = data["edition"].strip()
    activated = data.get("valid_activation_code") is True
    version = data.get("version")
    out.update(edition=edition, activated=activated, version=version if isinstance(version, str) else None)
    if edition.casefold() == "professional":
        out.update(state="pro" if activated else "pro-not-activated", pro=activated)
    elif edition.casefold() in ("community", "free"):
        out["state"] = "community"
    else:
        out["state"] = "not-pro"
    return out


def detect_vipm(run, env, folders, exists, timeout):
    vipm = find_program(VIPM_RELATIVE, folders, exists)
    result = run([vipm, "--json", "about"], timeout, env=env) if vipm else None
    return parse_vipm_about(vipm, result)


# --- LabVIEW --------------------------------------------------------------------------------------------------------------------------

def detect_labview(reg, pin, exists):
    """LabVIEW installs from the registry (both views), and whether the target (2026 Q3, 64-bit) is present. Only Version and
    VersionString are copied; SerialNo, RegisteredOwner and RegisteredOrganization are never read into the result. `Type` (Pro or
    Eval) is undocumented and kept as advisory only. Returns (result, the target's LabVIEW.exe or None)."""
    installed = []
    for view, bitness in ((64, "64-bit"), (32, "32-bit")):
        for key in sorted(reg.subkeys(LABVIEW_ROOT, view)):
            if not re.fullmatch(r"\d+\.0", key):
                continue
            v = reg.values(f"{LABVIEW_ROOT}\\{key}", view) or {}
            installed.append({"key": key, "bitness": bitness, "version": _str(v.get("Version")),
                              "versionString": _str(v.get("VersionString"))})
    out = {"target": pin["label"], "present": False, "version": None, "versionString": None, "typeAdvisory": None,
           "reason": "not-installed", "installed": installed}
    v = reg.values(f"{LABVIEW_ROOT}\\{pin['registryKey']}", 64)
    if v is None:
        return out, None
    version, folder = _str(v.get("Version")), _str(v.get("Path"))
    out.update(version=version, versionString=_str(v.get("VersionString")), typeAdvisory=_str(v.get("Type")))
    if not version or not version.startswith(pin["versionPrefix"]):
        out["reason"] = "other-release"
        return out, None
    exe = ntpath.join(folder, "LabVIEW.exe") if folder else None
    if not exe or not exists(exe):
        out["reason"] = "labview-exe-missing"
        return out, None
    out.update(present=True, reason=None)
    return out, exe


def _str(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def find_labview_cli(folders, exists):
    for root in reversed(program_roots(folders)):
        path = ntpath.join(root, LABVIEW_CLI_RELATIVE)
        if exists(path):
            return path
    return None


_NUMBER_LINE = re.compile(r"\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*")


def probe_answer(stdout):
    """The VI's result: the complete number on the last stdout line that holds nothing but a number, or None. A number inside other
    text (a port, a version, a diagnostic) is never taken as the answer, and -42, 42e3 or 420 are not 42."""
    for line in reversed((stdout or "").splitlines()):
        m = _NUMBER_LINE.fullmatch(line)
        if m:
            value = float(m.group(1))
            return int(value) if value.is_integer() else value
    return None


def read_head(path, size):
    """The first size bytes of the file at path, or all of it when it is shorter. Raises OSError when it is missing or unreadable."""
    with open(path, "rb") as f:
        return f.read(size)


def vi_server_problem(read_head, exe, port):
    """Why LabVIEW's VI Server cannot answer the probe on port, from LabVIEW.ini beside exe, or None (ecosystem#187). The CLI reaches
    LabVIEW only through VI Server TCP/IP, and when that is off every call fails with -350000, which looks like a slow start
    (ecosystem#183) but is a setting. The INI's [LabVIEW] section must set server.tcp.enabled to True (in any case, spaces around
    it ignored), and server.tcp.port, 3363 when absent, must be port: otherwise vi-server-tcp-off or vi-server-port-mismatch. Each
    line is stripped before it is parsed, so an indented key is a key and an indented line after it is not read as part of the
    line before; a key that is repeated keeps its last value. An
    INI that is missing, unreadable, larger than 1 MiB or not an INI is labview-ini-unreadable. The kit only reads the file: it is
    LabVIEW's own configuration, outside the kit's footprint, and the kit never edits it."""
    try:
        data = read_head(ntpath.join(ntpath.dirname(exe), "LabVIEW.ini"), LABVIEW_INI_MAX_BYTES + 1)
    except OSError:
        return "labview-ini-unreadable"
    if len(data) > LABVIEW_INI_MAX_BYTES:
        return "labview-ini-unreadable"
    # LabVIEW writes its INI in the system code page: Latin-1 reads every byte, and the two keys and their values are ASCII.
    ini = configparser.ConfigParser(delimiters=("=",), interpolation=None, strict=False, allow_no_value=True)
    try:
        # configparser already ignores the spaces around keys, values and section names, and it joins an indented line to the value
        # before it; stripping every line changes only that join, which LabVIEW.ini never writes, so no value loses or gains a character
        # and an indented key is read as a key. Only the two server.tcp keys are read from the result.
        text = "\n".join(line.strip() for line in data.removeprefix(codecs.BOM_UTF8).decode("latin-1").splitlines())
        ini.read_string(text)
    except configparser.Error:
        return "labview-ini-unreadable"
    section = ini["LabVIEW"] if ini.has_section("LabVIEW") else {}
    if (section.get("server.tcp.enabled") or "").strip().casefold() != "true":
        return "vi-server-tcp-off"
    found = (section.get("server.tcp.port", str(VI_SERVER_DEFAULT_PORT)) or "").strip()
    # Compared as digits, so that no number of any length is converted.
    if not re.fullmatch(r"[0-9]+", found) or found.lstrip("0") != str(port):
        return "vi-server-port-mismatch"
    return None


def image_key(path):
    """path as the probe compares an image path: normalised and in one case, as Windows compares paths."""
    return ntpath.normcase(ntpath.normpath(path))


def close_started_labview(run, env, exe, cli, probe, was_running, processes, sleep):
    """What became of a LabVIEW the probe's call may have started (labviewClose, ecosystem#183). The CLI starts LabVIEW when it is
    not running and leaves it running, so after the call the kit closes the target LabVIEW.exe when it was not running before the
    call (was_running False) and is running now, and only then: with the CLI's CloseLabVIEW, bounded by closeTimeoutSeconds, after
    which it looks once a second, for at most closeTimeoutSeconds more, whether the process has gone (closed). Otherwise it records
    close-failed when the close did not exit 0 and still-running when it did. The kit never ends a process itself: a LabVIEW the
    close leaves running stays running. A LabVIEW that was running before is the user's (not-started-by-probe), one that is not
    running after the call needs nothing (not-running), and without the process list before or after the call the kit cannot tell
    the user's LabVIEW from the probe's and closes nothing (process-list-failed)."""
    if was_running:
        return "not-started-by-probe"
    images = processes() if was_running is False else None
    if images is None:
        return "process-list-failed"
    target = image_key(exe)
    if target not in {image_key(i) for i in images}:
        return "not-running"
    limit = probe["closeTimeoutSeconds"]
    r = run([cli, "-OperationName", "CloseLabVIEW", "-LabVIEWPath", exe, "-PortNumber", str(probe["portNumber"])], limit, env=env)
    for check in range(math.ceil(limit / CLOSE_CHECK_SECONDS)):
        if check:
            sleep(CLOSE_CHECK_SECONDS)
        images = processes()
        if images is not None and target not in {image_key(i) for i in images}:
            return "closed"
    return "still-running" if r.ok else "close-failed"


def cli_not_connected(result):
    """Whether a CLI call failed with error -350000 in its output: the CLI could not connect to LabVIEW in time (ecosystem#183). On
    a cold start it gives up after AfterLaunchOpenAppReferenceTimeoutInSecond (NI's default is 60 s) while LabVIEW keeps starting,
    so a second call finds it."""
    return not result.ok and bool(CLI_NOT_CONNECTED.search(f"{result.stdout}\n{result.stderr}"))


def probe_labview(run, env, exe, cli, probe, kit, exists, verify, read_head, processes, sleep, clock):
    """The known-answer probe: LabVIEWCLI RunVI adds 20 and 22 and must print 42 and exit 0. The VI is the kit's own
    (probe\\activation-probe.vi in the installed filing package, ecosystem#181): no LabVIEW or LabVIEW CLI on Windows ships one. It
    runs only when it still has its pinned size and sha256 (verify is provision.download_problem); otherwise the probe is not run,
    with the reason probe-vi-missing, probe-vi-size-mismatch or probe-vi-sha256-mismatch. Then LabVIEW.ini beside exe must have VI
    Server TCP/IP on the probe's port (vi_server_problem); otherwise the probe is not run either, with the reason
    vi-server-tcp-off, vi-server-port-mismatch or labview-ini-unreadable. Just before the call the kit reads the process list
    (processes, running_images) and records whether the target LabVIEW.exe, matched by its full path, is running (labviewWasRunning,
    None without the list); after the call, whatever its outcome and also when a call raised the helper's own error (the close then
    runs from a finally, exactly once), close_started_labview closes it only when the call started it (ecosystem#207) (labviewClose,
    not-run when the probe did not reach its call). The close changes neither the state nor the reason.

    A call that fails with -350000 in its output (cli_not_connected) is made exactly once more, with what is left of
    timeoutSeconds, which bounds both calls together (clock is time.monotonic): retry records retried, no-time-left when nothing is
    left, not-needed when the first call did not fail that way, and not-run when the CLI was not called. The second call's outcome
    is the probe's; a CLI that has gone missing by then leaves the first call's."""
    out = {"state": "not-run", "reason": None, "exitCode": None, "inputs": list(probe["inputs"]), "expected": probe["expected"],
           "labviewWasRunning": None, "labviewClose": "not-run", "retry": "not-run"}
    if not exe:
        out["reason"] = "labview-absent"
        return out
    if not cli:
        out["reason"] = "labviewcli-missing"
        return out
    vi = ntpath.join(kit, probe["vi"]["path"])
    problem = verify(vi, probe["vi"]) if exists(vi) else "missing"
    if problem:
        out["reason"] = f"probe-vi-{problem}"
        return out
    reason = vi_server_problem(read_head, exe, probe["portNumber"])
    if reason:
        out["reason"] = reason
        return out
    argv = [cli, "-OperationName", "RunVI", "-VIPath", vi, "-LabVIEWPath", exe, "-PortNumber", str(probe["portNumber"]),
            *(str(i) for i in probe["inputs"])]
    before = processes()
    out["labviewWasRunning"] = None if before is None else image_key(exe) in {image_key(i) for i in before}
    # ecosystem#207: the close runs from the finally exactly once, also when a call raised the helper's own error.
    try:
        budget, start = probe["timeoutSeconds"], clock()
        r = run(argv, budget, env=env)
        if r.missing:
            out["reason"] = "labviewcli-missing"
            return out
        out["retry"] = "not-needed"
        if cli_not_connected(r):
            left = budget - (clock() - start)
            if left > 0:
                out["retry"] = "retried"
                again = run(argv, left, env=env)
                r = r if again.missing else again
            else:
                out["retry"] = "no-time-left"
        out["exitCode"] = r.exit_code
        if r.timed_out:
            out.update(state="failed", reason="timeout")
        elif r.exit_code != 0:
            out.update(state="failed", reason="exit-code")
        elif probe_answer(r.stdout) != probe["expected"]:
            out.update(state="failed", reason="wrong-answer")
        else:
            out["state"] = "passed"
        return out
    finally:
        out["labviewClose"] = close_started_labview(run, env, exe, cli, probe, out["labviewWasRunning"], processes, sleep)


# --- Node, Python, Git, VS Code -------------------------------------------------------------------------------------------------------

def _tool_version(run, env, exe, args=("--version",)):
    if not exe:
        return None, "absent"
    r = run([exe, *args], VERSION_TIMEOUT, env=env)
    if r.missing:
        return None, "absent"
    if r.timed_out:
        return None, "timeout"
    if r.exit_code != 0:
        return None, "error"
    version = _version(r.stdout)
    return version, None if version else "unparsable"


def find_node(reg, folders, exists):
    """Node from its machine-wide registration (HKLM, written by the elevated MSI), else from Program Files; never from PATH."""
    v = reg.values(NODE_KEY, 64) or {}
    folder = _str(v.get("InstallPath"))
    if folder and exists(ntpath.join(folder, "node.exe")):
        return ntpath.join(folder, "node.exe")
    return find_program(NODE_RELATIVE, folders, exists)


def detect_node(run, env, node, minimum_major):
    version, reason = _tool_version(run, env, node)
    meets = bool(version) and int(version.split(".")[0]) >= minimum_major
    return {"present": bool(version), "version": version, "minimumMajor": minimum_major, "meetsMinimum": meets,
            "reason": reason if reason else (None if meets else "below-minimum")}


def find_python(reg, tag, exists):
    v = reg.values(f"{PYTHON_CORE}\\{tag}\\InstallPath", 64) or {}
    exe = _str(v.get("ExecutablePath"))
    if not exe and _str(v.get("")):
        exe = ntpath.join(v[""].strip(), "python.exe")
    return exe if exe and exists(exe) else None


def detect_python(run, env, reg, pin, exists):
    exe = find_python(reg, pin["registryTag"], exists)
    version, reason = _tool_version(run, env, exe)
    tags = sorted(t for t in reg.subkeys(PYTHON_CORE, 64) if re.fullmatch(r"\d+\.\d+(-32|-arm64)?", t))
    return {"present": bool(version), "version": version, "pinned": pin["version"], "registeredTags": tags,
            "matchesPinnedMinor": bool(version) and version.startswith(pin["registryTag"] + "."), "reason": reason}


def find_git(folders, exists):
    return find_program(GIT_RELATIVE, folders, exists)


def detect_git(run, env, git):
    version, reason = _tool_version(run, env, git)
    return {"present": bool(version), "version": version, "reason": reason}


def detect_vscode(reg, exists):
    """The system-wide VS Code: (result, its code.cmd or None)."""
    v = reg.values(VSCODE_SYSTEM_KEY, 64) or {}
    folder = _str(v.get("InstallLocation"))
    cli = ntpath.join(folder, "bin", "code.cmd") if folder else None
    if not cli or not exists(cli):
        return {"present": False, "version": None, "scope": None}, None
    return {"present": True, "version": _str(v.get("DisplayVersion")), "scope": "machine"}, cli
