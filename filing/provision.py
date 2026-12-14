"""The filing setup itself (ecosystem#106): detect, install what is missing, clone the plugins copies, then write the detection receipt,
filing.json and the machine inventory SBOM under %ProgramData%\\VITechnologies\\ecosystem.

The kit installs VS Code (system installer), Node 24+ (MSI, all users), Git for Windows when no Git is found in a machine location
(ecosystem#108) and the IE and AF plugins copies at their pinned commits; Python is bootstrapped by the NSIS kit before this helper
runs. Each installer is downloaded into a new folder of its own in the admin-only downloads folder under ProgramData, checked against
its pin again just before it runs and deleted with its folder afterwards (ecosystem#112). NI products are only
detected. The LBA extension is neither installed
nor checked: VS Code extensions are per user, and this helper runs elevated (it would land in the administrator's profile).
Without VIPM Pro, without LabVIEW or without a passing probe, the receipt says so and the kit still writes all three files. LBA after
3.1.0 reads the receipt whenever it uses the kit's files and refuses filing unless every prerequisite is met
(labview-benchmark-actor#259), and for copies it takes from filing.json also unless the receipt says filing.json is current (this run
wrote it or found it unchanged; labview-benchmark-actor#263). With copies listed in its machineSbomCopies setting and no inventory
here, it uses none of the kit's files and reads no receipt; earlier LBA versions check only the VIPM edition they read themselves.
When no plugins copy is ready, filing.json is neither written nor replaced (LBA rejects an empty list): an existing one is left as
it is and the receipt says why. The kit never writes LBA's machine.cdx.json nor VS Code user settings.

Exit codes: 0 when every step is ready (the refusal path included); 3 when a step failed (the receipt and inventory are still
written), when the helper refused to write (a folder that is not admin-only, an inventory that fails its check) or when a file could
not be written (the log names each file that was written); 2 for bad input (pins or arguments).
"""
import hashlib
import http.client
import io
import json
import math
import ntpath
import os
import socket
import ssl
import stat
import tempfile
import time
import urllib.request
from dataclasses import dataclass, field

from . import __version__, acl, detect, sbom
from .run import child_env, run_bounded

RECEIPT_SCHEMA = "ecosystem-filing-detection@1"
INSTALL_TIMEOUT = 1800
GIT_TIMEOUT = 600
EXTENSION_SKIPPED = "VS Code extensions are per user; install LBA from the user's own VS Code session"
MSI_OK = (0, 3010)
FETCH_ATTEMPTS = 3
FETCH_DEADLINE = 1800
READ_TIMEOUT = 120
VSCODE_ARGS = ("/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/MERGETASKS=!runcode")
# Inno Setup, run elevated: Git for Windows installs for all users into Program Files, the only place find_git looks.
GIT_ARGS = ("/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/NOCANCEL", "/SP-")
EXIT_OK, EXIT_USAGE, EXIT_STEP_FAILED = 0, 2, 3


class FetchError(Exception):
    pass


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise FetchError("redirect-not-https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _time_left(end, clock):
    left = end - clock()
    if left <= 0:
        raise TimeoutError("the download's deadline has passed")
    return min(READ_TIMEOUT, left)


class _DeadlineReads(io.RawIOBase):
    """A response's receives, each given only the time left before the download's deadline, so a server that drips its status line,
    headers or body a byte at a time is ended at the deadline, not after one READ_TIMEOUT per byte."""

    def __init__(self, raw, sock, end, clock):
        super().__init__()
        self._raw, self._sock, self._end, self._clock = raw, sock, end, clock

    def readable(self):
        return True

    def readinto(self, b):
        self._sock.settimeout(_time_left(self._end, self._clock))
        return self._raw.readinto(b)

    def close(self):
        if not self.closed:
            self._raw.close()
        super().close()


def _connect_within(address, end, clock, source_address=None):
    """socket.create_connection, but every address gets only the time left (a name may resolve to many), and so does the TLS
    handshake that follows: CPython gives a handshake one deadline, the socket's timeout when it starts."""
    error = OSError(f"no address for {address[0]}")
    for family, kind, proto, _, sockaddr in socket.getaddrinfo(*address, 0, socket.SOCK_STREAM):
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(_time_left(end, clock))
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
            sock.settimeout(_time_left(end, clock))
            return sock
        except OSError as e:
            error = e
            sock.close()
    raise error


def _deadline_opener(end, clock, context):
    """An https-only opener in which connecting, a proxy's reply to CONNECT, the TLS handshake and every receive of each response (a
    redirect's too) wait at most for the time left before end."""

    class Response(http.client.HTTPResponse):
        def __init__(self, sock, *args, **kwargs):
            super().__init__(sock, *args, **kwargs)
            self.fp = io.BufferedReader(_DeadlineReads(self.fp.detach(), sock, end, clock))

    class Connection(http.client.HTTPSConnection):
        response_class = Response

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._create_connection = lambda address, timeout, source_address=None: \
                _connect_within(address, end, clock, source_address)

        def _tunnel(self):
            # Through a proxy, the reply to CONNECT comes before the TLS handshake. Its last receive may have waited out most of the
            # time left, so the handshake gets only what remains.
            super()._tunnel()
            self.sock.settimeout(_time_left(end, clock))

    class Handler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(Connection, req, context=context)

    return urllib.request.build_opener(_HttpsOnly, Handler(context=context))


def fetch_pinned(pin, dest, opener=None, deadline=FETCH_DEADLINE, clock=time.monotonic, context=None):
    """Download pin['url'] to dest and keep it only if its size and sha256 match the pin.

    All attempts together get `deadline` seconds, however slowly the server answers: a socket timeout bounds one receive only, so a
    server that sends a byte now and then would otherwise hold the kit forever. Connecting to each address, a proxy's reply to CONNECT,
    the TLS handshake and every receive of the status line, the headers and the body wait at most for the time left (ecosystem#112), so
    only resolving the name, which Windows bounds itself, is outside the deadline. Whatever is at dest is removed first, so the download
    is always a new file. context is the TLS context: None for the default trust store."""
    if not pin["url"].lower().startswith("https://"):
        raise FetchError("url-not-https")
    end = clock() + deadline
    opener = opener or _deadline_opener(end, clock, context or ssl.create_default_context())
    last = "download-failed"
    for _ in range(FETCH_ATTEMPTS):
        left = end - clock()
        if left <= 0:
            raise FetchError("download-timeout")
        # A file already at dest may have its own ACL or be a hard link to a file elsewhere; writing into it would keep either. So it
        # is removed, and the download is a new file, which takes the folder's ACL.
        _clear(dest)
        digest, size = hashlib.sha256(), 0
        try:
            with opener.open(pin["url"], timeout=min(READ_TIMEOUT, left)) as response, open(dest, "xb") as out:
                read = getattr(response, "read1", response.read)
                while True:
                    if clock() >= end:
                        raise FetchError("download-timeout")
                    chunk = read(1 << 20)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > pin["size"]:
                        break
                    digest.update(chunk)
                    out.write(chunk)
        except FetchError:
            _remove(dest)
            raise
        except (OSError, http.client.HTTPException):
            # HTTPException covers protocol failures such as a truncated chunked response (IncompleteRead).
            _remove(dest)
            # A receive cut short by the deadline is a timeout, also on the last attempt, which would otherwise end the loop with
            # download-failed or an earlier attempt's mismatch.
            if clock() >= end:
                raise FetchError("download-timeout") from None
            continue
        if size != pin["size"]:
            last = "size-mismatch"
        elif digest.hexdigest() != pin["sha256"].lower():
            last = "sha256-mismatch"
        else:
            return dest
        _remove(dest)
    raise FetchError(last)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _new_folder(m, parent):
    """A new, empty folder with a random name in parent, made like the root (acl.secure_dir): the allowlist with owner Administrators
    and inheritance off is set in the call that creates it, so it never takes the creator's default owner or permissions, which
    happens when parent's entries do not inherit. None when none can be made."""
    join = ntpath.join if os.name == "nt" else os.path.join
    for _ in range(8):
        path = join(parent, os.urandom(8).hex())
        if os.path.lexists(path):
            continue
        return path if m.secure(m.run, path, m.environ, m.folders) is None else None
    return None


def _clear(path):
    """Remove what is at path (a link itself, never its target); FetchError("destination-not-removable") when something stays."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        raise FetchError("destination-not-removable") from None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_problem(path, pin):
    """None when the file at path still has the pin's size and sha256, otherwise why not: missing, size-mismatch or
    sha256-mismatch."""
    try:
        if os.path.getsize(path) != pin["size"]:
            return "size-mismatch"
        return None if sha256_file(path) == pin["sha256"].lower() else "sha256-mismatch"
    except OSError:
        return "missing"


_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_READONLY = getattr(stat, "FILE_ATTRIBUTE_READONLY", 0x1)


def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & _REPARSE)


def _entry(path):
    """What is at path, read without following anything: None when nothing is, "folder" for a real folder, otherwise the reason it
    is not one: reparse-point (a symbolic link, junction or other reparse point, whatever it points to), not-a-folder (a file) or
    unreadable."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        return "unreadable"
    if _is_link(st):
        return "reparse-point"
    return "folder" if stat.S_ISDIR(st.st_mode) else "not-a-folder"


def remove_tree_nofollow(path):
    """Delete the folder path and everything below it without ever following a link: None when done, otherwise a reason code
    (reparse-point when path or anything below it is a symbolic link, junction or other reparse point, so nothing is deleted;
    delete-failed when the delete itself failed, possibly part way)."""
    try:
        if _is_link(os.lstat(path)):
            return "reparse-point"
        dirs, files, todo = [path], [], [path]
        while todo:
            with os.scandir(todo.pop()) as it:
                for e in it:
                    st = e.stat(follow_symlinks=False)
                    if _is_link(st):
                        return "reparse-point"
                    (dirs if stat.S_ISDIR(st.st_mode) else files).append(e.path)
                    if stat.S_ISDIR(st.st_mode):
                        todo.append(e.path)
        # Git writes its objects read-only; a read-only entry is made writable before it is removed.
        for f in files:
            if getattr(os.lstat(f), "st_file_attributes", 0) & _READONLY:
                os.chmod(f, stat.S_IWRITE)
            os.remove(f)
        for d in reversed(dirs):
            if getattr(os.lstat(d), "st_file_attributes", 0) & _READONLY:
                os.chmod(d, stat.S_IWRITE)
            os.rmdir(d)
    except OSError:
        return "delete-failed"
    return None


@dataclass
class Machine:
    """What the setup touches outside its own files; the tests replace every member."""
    run: object = run_bounded
    registry: object = None
    exists: object = os.path.exists
    isdir: object = os.path.isdir
    isfile: object = os.path.isfile
    environ: dict = field(default_factory=lambda: dict(os.environ))
    # The System, Program Files and ProgramData folders as Windows reports them: programs are never found through the environment.
    folders: dict = field(default_factory=detect.known_folders)
    fetch: object = fetch_pinned
    # Checks a downloaded installer, or the probe VI, against its pin again just before it runs (download_problem).
    verify: object = download_problem
    # The installed filing package ($INSTDIR\filing), which holds the probe VI the kit ships (ecosystem#181).
    kit: str = os.path.dirname(os.path.abspath(__file__))
    # Reads the start of a file: the probe reads LabVIEW.ini beside LabVIEW.exe with it, and never writes it (ecosystem#187).
    read_head: object = detect.read_head
    # The image paths of the running processes, or None: the probe closes only a LabVIEW its call started (ecosystem#183).
    processes: object = detect.running_images
    sleep: object = time.sleep
    # Measures the probe's timeoutSeconds across its call and its one retry after -350000 (ecosystem#183).
    clock: object = time.monotonic
    trust: object = acl.trust_problem
    secure: object = acl.secure_dir
    remove_tree: object = remove_tree_nofollow
    # The account name Windows records for a profile's SID, or None (detect.account_name).
    account_name: object = detect.account_name


def _trust(m, path, recursive=False):
    return m.trust(m.run, path, recursive, m.environ, m.folders)


# --- pins -----------------------------------------------------------------------------------------------------------------------------

def _finite(v):
    """A number is a JSON number that is a finite float: NaN and Infinity, which Python's json reads, are not, nor is an integer too
    large for a float (1 followed by 400 zeros), for which isfinite raises OverflowError; true and false are not numbers either."""
    try:
        return type(v) in (int, float) and math.isfinite(v)
    except OverflowError:
        return False


# Each leaf names what the value must be. A time limit is a positive number of seconds so that every child process stays bounded
# (INST-REQ-109), and at most a day: on Windows, Popen.wait passes int(seconds * 1000) to WaitForSingleObject as a 32-bit count of
# milliseconds, so 2**32 - 1 ms means no limit at all, larger limits wrap (2**32 / 1000 + 0.5 seconds waits half a second) and 1e308
# raises OverflowError after the child has started.
MAX_TIME_LIMIT = 86400
TIME_LIMIT = f"a positive number of seconds up to {MAX_TIME_LIMIT}"
_KINDS = {
    "a string": lambda v: isinstance(v, str) and "\x00" not in v,
    "a number": _finite,
    TIME_LIMIT: lambda v: _finite(v) and 0 < v <= MAX_TIME_LIMIT,
    "a positive integer": lambda v: type(v) is int and v > 0,
    "a port number": lambda v: type(v) is int and 0 < v < 65536,
    # Each kind below stops a value that "a string" lets through and that a reader then takes as something it is not:
    # a version prefix stops the empty prefix, which matches every LabVIEW version, and one holding a character no version has;
    # LabVIEW versions are numbers (`26.3`), so a letter or a space in a prefix is a typo, never a version, and a prefix
    # of dots only matches no version at all, so at least one digit is required;
    # a commit hash stops a branch name and a short or upper-case hash, which git would resolve to a moving or ambiguous commit;
    # a pin names one fixed commit, so a short hash, which git resolves when it runs, is refused;
    # an https URL stops a plain-http URL, one that holds whitespace or U+0000, and https:// followed by nothing but slashes;
    # a URL that ends in a slash passes: only `https://` followed by nothing but slashes is refused;
    # a folder name stops a path, a drive or stream colon, the names . and .., and a character Windows refuses in a folder name;
    # a non-empty list stops a probe with no input, which would run the VI with no argument.
    "a version prefix": lambda v: (isinstance(v, str) and v and all(c in "0123456789." for c in v)
                                   and any(c in "0123456789" for c in v)),
    "a commit hash": lambda v: isinstance(v, str) and len(v) == 40 and all(c in "0123456789abcdef" for c in v),
    "an https URL": lambda v: (isinstance(v, str) and v.startswith("https://") and not any(c.isspace() or c == "\x00" for c in v)
                               and any(c != "/" for c in v[8:])),
    "a folder name": lambda v: (isinstance(v, str) and v and v not in (".", "..")
                               and not any(c in '/\\<>"|?*:' or ord(c) < 32 for c in v)),
    "a non-empty list": lambda v: isinstance(v, list) and len(v) > 0,
}
_DOWNLOAD = {"url": "a string", "size": "a positive integer", "sha256": "a string"}

# Every value the commands read, and nothing else: a dict is a JSON object with at least these keys, a one-item list is a list whose
# every item matches that item, a tuple lists the allowed strings, and ("a non-empty list", item) is a non-empty list whose every item
# matches item. python.url, python.size and python.sha256 are read only by the script filing/nsis/bootstrap-python.ps1, which the pins
# therefore check as well.
PINS_SCHEMA = {
    "labview": {"label": "a string", "registryKey": "a string", "versionPrefix": "a version prefix",
                "probe": {"inputs": ("a non-empty list", "a number"), "expected": "a number", "timeoutSeconds": TIME_LIMIT,
                          "closeTimeoutSeconds": TIME_LIMIT, "portNumber": "a port number",
                          "vi": {"path": "a string", "size": "a positive integer", "sha256": "a string"}}},
    "vipm": {"timeoutSeconds": TIME_LIMIT},
    "python": {"version": "a string", "registryTag": "a string", **_DOWNLOAD},
    "node": {"minimumMajor": "a positive integer", **_DOWNLOAD},
    "vscode": _DOWNLOAD,
    "git": {"version": "a string", **_DOWNLOAD},
    "extension": {"id": "a string", "source": "a string"},
    "pluginsCopies": [{"name": "a folder name", "url": "an https URL", "commit": "a commit hash"}],
}


def _pins_fault(value, spec, where):
    """The first value that does not match spec, as one line naming its key (labview.probe.inputs[0]), or None."""
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            return f"{where} is not a JSON object"
        for key, inner in spec.items():
            name = f"{where}.{key}" if where else key
            fault = f"{name} is missing" if key not in value else _pins_fault(value[key], inner, name)
            if fault:
                return fault
        return None
    if isinstance(spec, list):
        if not isinstance(value, list):
            return f"{where} is not a list"
        return next(filter(None, (_pins_fault(v, spec[0], f"{where}[{i}]") for i, v in enumerate(value))), None)
    if isinstance(spec, tuple) and spec[0] == "a non-empty list":
        if not _KINDS[spec[0]](value):
            return f"{where} is not {spec[0]}"
        return next(filter(None, (_pins_fault(v, spec[1], f"{where}[{i}]") for i, v in enumerate(value))), None)
    if isinstance(spec, tuple):
        return None if isinstance(value, str) and value in spec else f"{where} is not one of {', '.join(spec)}"
    return None if _KINDS[spec](value) else f"{where} is not {spec}"


def load_pins(path):
    """Read the pins and check every value the commands read against PINS_SCHEMA; any fault, a file nested too deeply to parse
    included, is a ValueError (exit code 2) naming the key, never a traceback later on."""
    try:
        with open(path, encoding="utf-8") as f:
            pins = json.load(f)
    except RecursionError:
        raise ValueError(f"{path}: nested too deeply to read") from None
    if not isinstance(pins, dict) or pins.get("schema") != "ecosystem-filing-pins@1":
        raise ValueError(f"{path}: schema is not ecosystem-filing-pins@1")
    fault = _pins_fault(pins, PINS_SCHEMA, "")
    if fault:
        raise ValueError(f"{path}: {fault}")
    return pins


# --- steps ----------------------------------------------------------------------------------------------------------------------------

def _download_and_run(m, pin, downloads, name, argv_for, env, ok_codes=(0,)):
    """Fetch a pinned installer into a new folder of its own in the admin-only downloads folder, check it against its pin again just
    before it runs, run it silently and delete it and its folder; returns a step dict. With a folder of its own, two setup runs at
    once never remove or replace each other's installer."""
    folder = _new_folder(m, downloads)
    if folder is None:
        return {"state": "failed", "reason": "download-folder-failed"}
    dest = ntpath.join(folder, name) if os.name == "nt" else os.path.join(folder, name)
    try:
        try:
            m.fetch(pin, dest)
        except FetchError as e:
            return {"state": "failed", "reason": str(e)}
        if m.verify(dest, pin):
            return {"state": "failed", "reason": "changed-before-run"}
        r = m.run(argv_for(dest), INSTALL_TIMEOUT, env=env)
    finally:
        _remove(dest)
        try:
            os.rmdir(folder)
        except OSError:
            pass
    if r.timed_out:
        return {"state": "failed", "reason": "timeout"}
    if r.exit_code not in ok_codes:
        return {"state": "failed", "reason": "exit-code", "exitCode": r.exit_code}
    return {"state": "installed", "exitCode": r.exit_code}


def ensure_vscode(m, pins, downloads, env):
    found, cli = detect.detect_vscode(m.registry, m.exists)
    if cli:
        return {"state": "present"}, found, cli
    step = _download_and_run(m, pins["vscode"], downloads, "VSCodeSetup-x64.exe", lambda p: [p, *VSCODE_ARGS], env)
    found, cli = detect.detect_vscode(m.registry, m.exists)
    if step["state"] == "installed" and not cli:
        step = {"state": "failed", "reason": "not-registered"}
    return step, found, cli


def ensure_node(m, pins, downloads, env):
    pin = pins["node"]
    found = detect.detect_node(m.run, env, detect.find_node(m.registry, m.folders, m.exists), pin["minimumMajor"])
    if found["meetsMinimum"]:
        return {"state": "present"}, found
    msiexec = ntpath.join(m.folders["System"], "msiexec.exe")
    step = _download_and_run(m, pin, downloads, "node-x64.msi", lambda p: [msiexec, "/i", p, "/qn", "/norestart", "ALLUSERS=1"], env,
                             MSI_OK)
    found = detect.detect_node(m.run, env, detect.find_node(m.registry, m.folders, m.exists), pin["minimumMajor"])
    if step["state"] == "installed" and not found["meetsMinimum"]:
        step = {"state": "failed", "reason": "not-detected-after-install"}
    return step, found


def ensure_git(m, pins, downloads, env):
    """Git from a machine location as it is (a Git that is found is never replaced), or the pinned Git for Windows installed for all
    users (ecosystem#108)."""
    if detect.find_git(m.folders, m.exists):
        return {"state": "present"}
    pin = pins["git"]
    step = _download_and_run(m, pin, downloads, pin["url"].rsplit("/", 1)[-1], lambda p: [p, *GIT_ARGS], env)
    if step["state"] == "installed" and not detect.find_git(m.folders, m.exists):
        step = {"state": "failed", "reason": "not-found-after-install"}
    return step


def extension_receipt(pins):
    """The elevated kit never installs or checks the LBA extension: VS Code extensions are per user."""
    return {"id": pins["extension"]["id"], "source": pins["extension"]["source"], "state": "skipped", "reason": EXTENSION_SKIPPED}


# Hooks and an fsmonitor command would run as administrator: none is taken from any configuration.
GIT_ISOLATION = ("-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false")


def git_env(env):
    """The environment of every provisioning Git call: no inherited GIT_* variable (GIT_DIR, GIT_WORK_TREE, GIT_CONFIG_*, GIT_TEMPLATE_DIR
    and the like could redirect it outside the checked copy or add configuration), no global (user) configuration, no prompt.
    GIT_ASKPASS is empty, so Git consults neither core.askPass nor SSH_ASKPASS on an authentication challenge (either would run a
    program as administrator); SSH_ASKPASS, SSLKEYLOGFILE (TLS secrets written to a chosen file) and every GCM_* variable (GCM_TRACE
    writes a chosen file) are dropped as well."""
    out = {k: v for k, v in env.items()
           if not k.upper().startswith(("GIT_", "GCM_")) and k.upper() not in ("SSH_ASKPASS", "SSLKEYLOGFILE")}
    out.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GCM_INTERACTIVE="never", GIT_CONFIG_GLOBAL=os.devnull)
    return out


def _git(m, git, path, args, env):
    return m.run([git, "-c", f"safe.directory={path}", *GIT_ISOLATION, "-C", path, *args], GIT_TIMEOUT, env=env)


def _existing_copy(m, git, copy, path, env):
    """Decide what to do with a folder already at a copy's path: a final step dict, "checkout" (fetched, move it to the pin) or
    "clone" (it was an unfinished clone and is now deleted)."""
    # The helper runs elevated: Git config and hooks in a copy a standard user could have planted or changed would run as
    # administrator, so an existing copy is used only when its metadata is its own .git folder (not a .git file or a commondir
    # pointing elsewhere) and the whole copy, worktree and .git, is admin-only (safe.directory below relies on this). A tracked
    # file a user can still write would let the accepted pinned build change afterwards. The trust check comes before any lookup
    # below the copy: until it passes, a link there could make a lookup reach a folder or host outside the secured root.
    problem = _trust(m, path, recursive=True)
    if problem:
        return {"state": "failed", "reason": f"untrusted-{problem}"}
    dot_git = os.path.join(path, ".git")
    if not m.isdir(dot_git):
        return {"state": "failed", "reason": "untrusted-indirect-git" if m.isfile(dot_git) else "not-a-copy"}
    if m.isfile(os.path.join(dot_git, "commondir")):
        return {"state": "failed", "reason": "untrusted-indirect-git"}
    r = _git(m, git, path, ["remote", "get-url", "origin"], env)
    if not r.ok:
        return {"state": "failed", "reason": "not-a-copy"}
    if r.stdout.strip().removesuffix(".git").casefold() != copy["url"].removesuffix(".git").casefold():
        return {"state": "failed", "reason": "other-origin"}
    if not m.isfile(os.path.join(dot_git, "index")):
        # No index: the pinned clone never finished its first checkout (it failed, timed out or was killed, possibly leaving
        # .git\index.lock and part of the files). Only after verifying its origin and the admin-only trust above can this copy
        # be treated as an unfinished clone and deleted, without following any link, before cloning it again.
        reason = m.remove_tree(path)
        if reason or m.isdir(path):
            return {"state": "repair-failed", "reason": reason or "delete-failed"}
        return "clone"
    # Untracked files count as local changes too: an extra VI in the copy would otherwise be filed as the pinned commit.
    r = _git(m, git, path, ["status", "--porcelain", "--untracked-files=all"], env)
    if not r.ok:
        return {"state": "failed", "reason": "status-failed"}
    if r.stdout.strip():
        return {"state": "failed", "reason": "local-changes"}
    r = _git(m, git, path, ["rev-parse", "HEAD"], env)
    if r.ok and r.stdout.strip() == copy["commit"]:
        return {"state": "ready", "commit": copy["commit"]}
    r = _git(m, git, path, ["fetch", "--quiet", "origin", copy["commit"]], env)
    if not r.ok:
        return {"state": "failed", "reason": "timeout" if r.timed_out else "fetch-failed"}
    return "checkout"


def ensure_copy(m, git, copy, path, env):
    """Clone or move one plugins copy to its pinned commit (detached). A copy with local changes or another origin is left alone."""
    if not git:
        return {"state": "skipped", "reason": "git-missing"}
    # What is at the copy's path is read from the entry itself, without following it: a link or junction is refused before the
    # trust check or anything else looks at the path, with the same reason on every OS; a file there is not a copy.
    kind = _entry(path)
    if kind not in (None, "folder"):
        return {"state": "failed", "reason": "not-a-copy" if kind == "not-a-folder" else f"untrusted-{kind}"}
    action = _existing_copy(m, git, copy, path, env) if kind else "clone"
    if isinstance(action, dict):
        return action
    if action == "clone":
        parent = ntpath.dirname(path) if os.name == "nt" else os.path.dirname(path)
        r = m.run([git, "-c", f"safe.directory={path}", *GIT_ISOLATION, "-C", parent, "clone", "--no-checkout", "--template=",
                   copy["url"], path], GIT_TIMEOUT, env=env)
        if not r.ok:
            return {"state": "failed", "reason": "timeout" if r.timed_out else "clone-failed"}
    r = _git(m, git, path, ["checkout", "--quiet", "--detach", copy["commit"]], env)
    if not r.ok:
        return {"state": "failed", "reason": "checkout-failed"}
    r = _git(m, git, path, ["rev-parse", "HEAD"], env)
    if not r.ok or r.stdout.strip() != copy["commit"]:
        return {"state": "failed", "reason": "commit-mismatch"}
    return {"state": "ready", "commit": copy["commit"]}


# --- files ----------------------------------------------------------------------------------------------------------------------------

def write_if_changed(path, text, trust=None):
    """Atomic write that leaves the file (and its time stamp) alone when the content is already the same and trust(path) finds no
    problem. trust(path) runs before an existing file is opened, so a file that is not admin-only (another owner, a write grant, a
    reparse point such as a link out of the folder) is replaced without being read by a new one, which takes the admin-only
    permissions of its folder. Returns True if written."""
    same = False
    if os.path.lexists(path) and (trust is None or trust(path) is None):
        try:
            with open(path, "rb") as f:
                same = f.read() == text.encode("utf-8")
        except OSError:
            pass
    if same:
        return False
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        # The kit never makes a folder here: each is made with the allowlist as it is created (setup, acl.secure_dir), so a
        # missing one is a fault to stop on, not a folder to take the creator's default owner and permissions (ecosystem#120).
        raise FileNotFoundError(folder)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        _remove(tmp)
        raise
    return True


def capabilities(vipm, labview, probe):
    reasons = []
    if not vipm["pro"]:
        reasons.append("vipm-absent" if not vipm["present"] else "vipm-not-pro")
    if not labview["present"]:
        reasons.append("labview-absent")
    elif probe["state"] != "passed":
        reasons.append("labview-activation-not-proven")
    return {"vipmPro": vipm["pro"], "labview": labview["present"], "labviewActivation": probe["state"] == "passed",
            "prerequisitesMet": not reasons, "refusalReasons": reasons}


def detect_all(m, pins, env):
    """Detection only (no install): the NI and VIPM part of the receipt."""
    vipm = detect.detect_vipm(m.run, env, m.folders, m.exists, pins["vipm"]["timeoutSeconds"])
    labview, exe = detect.detect_labview(m.registry, pins["labview"], m.exists)
    cli = detect.find_labview_cli(m.folders, m.exists)
    labview["probe"] = detect.probe_labview(m.run, env, exe, cli, pins["labview"]["probe"], m.kit, m.exists, m.verify, m.read_head,
                                            m.processes, m.sleep, m.clock)
    return vipm, labview


def _readiness(step):
    """The receipt records where the machine ended up, not what this run did ('installed' this time, 'present' the next), so a rerun
    on an unchanged machine writes the same bytes (INST-REQ-121). The action itself goes to the log."""
    return {"state": "ready"} if step["state"] in ("present", "installed") else step


def setup(m, pins, program_data, kit_version=__version__, kit_exe=None, log=print):
    """Run the whole setup; returns the exit code. program_data is %ProgramData%\\VITechnologies\\ecosystem."""
    env = child_env(base=m.environ)
    # The folder chain is checked and the root made admin-only before anything follows or writes into it.
    problem = m.secure(m.run, program_data, m.environ, m.folders)
    if problem:
        log(f"refusing to run: the ProgramData folder could not be made admin-only ({problem}); nothing was written")
        return EXIT_STEP_FAILED
    # receipts, sbom and plugins are made and checked here, each through secure_dir after its own check; downloads is checked only
    # by secure_dir below, which refuses a file, a link or a folder that is not admin-only there without following a link (to a
    # share, that would be an elevated network connection).
    for sub in ("receipts", "sbom", "plugins"):
        # A file or a link there (dangling or not) stops the run too: only a real folder is checked and used.
        folder = os.path.join(program_data, sub)
        kind = _entry(folder)
        problem = _trust(m, folder) if kind == "folder" else kind
        if problem:
            log(f"refusing to run: {sub} is not admin-only ({problem}); nothing was written")
            return EXIT_STEP_FAILED
        # Made like the root, in the call that creates it: an explicit owner Administrators and the allowlist, never the creator's
        # default owner and permissions (ecosystem#120). An existing folder is used only when it is admin-only with inheritance
        # off; one whose entries are inherited is refused, never re-permissioned.
        problem = m.secure(m.run, folder, m.environ, m.folders)
        if problem:
            log(f"refusing to run: {sub} could not be made admin-only ({problem}); nothing was written")
            return EXIT_STEP_FAILED
    # Installers are downloaded and run here, not in the user's temporary folder, where a process the user runs without elevation
    # could replace one between its check and its run. downloads and each download's folder are made like the root, with the
    # allowlist set as each is created: a folder made without it would take the creator's default owner and permissions whenever the
    # root's entries do not inherit. An existing downloads must be admin-only with inheritance off; a file or a link in its place fails.
    downloads = os.path.join(program_data, "downloads")
    problem = m.secure(m.run, downloads, m.environ, m.folders)
    if problem:
        log(f"refusing to run: downloads could not be made admin-only ({problem}); nothing was written")
        return EXIT_STEP_FAILED
    steps = {}

    vipm, labview = detect_all(m, pins, env)
    log(f"VIPM: {vipm['state']}; LabVIEW {pins['labview']['label']}: {'present' if labview['present'] else labview['reason']}; "
        f"probe: {labview['probe']['state']}")

    steps["vscode"], vscode, _ = ensure_vscode(m, pins, downloads, env)
    steps["node"], node = ensure_node(m, pins, downloads, env)
    extension = extension_receipt(pins)
    steps["extension"] = {"state": "skipped", "reason": EXTENSION_SKIPPED}
    python = detect.detect_python(m.run, env, m.registry, pins["python"], m.exists)
    steps["git"] = ensure_git(m, pins, downloads, env)
    git_exe = detect.find_git(m.folders, m.exists)
    genv = git_env(env)
    git = detect.detect_git(m.run, genv, git_exe)

    # plugins was made with the allowlist above; the kit never makes it by a plain call.
    root = os.path.join(program_data, "plugins")
    copies, ready = [], []
    for copy in pins["pluginsCopies"]:
        path = os.path.join(root, copy["name"])
        state = ensure_copy(m, git_exe if git["present"] else None, copy, path, genv)
        copies.append({"name": copy["name"], "commit": copy["commit"], **{k: v for k, v in state.items() if k != "commit"}})
        if state["state"] == "ready":
            ready.append((copy, path))
        log(f"plugins copy {copy['name']}: {state['state']}{' (' + state['reason'] + ')' if state.get('reason') else ''}")
    steps["pluginsCopies"] = {"state": "ready"} if len(ready) == len(copies) else \
        {"state": "failed", "reason": "copies-not-ready" if git["present"] else "git-missing"}
    for name in ("vscode", "node", "git", "extension"):
        log(f"{name}: {steps[name]['state']}{' (' + steps[name]['reason'] + ')' if steps[name].get('reason') else ''}")

    redact = sbom.Redactor.for_machine(m.registry, m.environ, m.account_name)
    programs = sbom.installed_programs(m.registry, redact)
    kit_sha = sha256_file(kit_exe) if kit_exe and os.path.isfile(kit_exe) else None
    inventory = sbom.build_inventory([c for c, _ in ready], programs, kit_version, kit_sha)
    filing = sbom.filing_doc([p for _, p in ready], pins["labview"]["label"]) if ready else None
    receipt = redact.deep({
        "schema": RECEIPT_SCHEMA,
        "kit": {"name": sbom.KIT_NAME, "version": kit_version, "sha256": kit_sha},
        "capabilities": capabilities(vipm, labview, labview["probe"]),
        "vipm": vipm, "labview": labview, "node": node, "python": python, "git": git, "vscode": vscode, "extension": extension,
        "pluginsCopies": copies, "steps": {k: _readiness(v) for k, v in steps.items()},
        # Why filing.json was not written this run: no copy ready (each copy's own reason is under pluginsCopies).
        "filingJson": {"state": "current"} if filing else {"state": "not-written", "reason": "no-plugins-copy-ready"},
    })

    errors = sbom.validate_inventory(inventory) + (sbom.validate_filing(filing, pins["labview"]["label"]) if filing else [])
    leaks = redact.inventory_leaks(inventory)
    if errors or leaks:
        # Never write an inventory that fails its own check or would carry a user name, serial or profile path.
        log(f"refusing to write: {len(errors)} structural problem(s), {len(leaks)} value(s) to redact")
        for e in errors:
            log(f"  {e}")
        return EXIT_STEP_FAILED

    # The receipt goes last, so a new receipt never precedes the files it describes. A failed write stops here and leaves the
    # previous receipt, which can then be older than the inventory (and filing.json) written before it.
    files = (("sbom\\inventory.cdx.json", inventory), ("filing.json", filing), ("receipts\\detection.json", receipt))
    for rel, doc in files:
        if doc is None:
            log(f"not written (no plugins copy ready; an existing file is left as it is): {rel}")
            continue
        path = os.path.join(program_data, *rel.split("\\"))
        try:
            written = write_if_changed(path, sbom.dumps(doc), lambda p: _trust(m, p))
        except OSError as e:
            log(f"could not write {rel} ({e.strerror or e}); the files not named as written above are left as they were")
            return EXIT_STEP_FAILED
        log(f"{'wrote' if written else 'unchanged'}: {rel}")
    caps = receipt["capabilities"]
    log("filing prerequisites met" if caps["prerequisitesMet"] else f"filing prerequisites not met: {', '.join(caps['refusalReasons'])}")
    failed = [k for k, v in steps.items() if v["state"] == "failed"]
    if failed:
        log(f"failed steps: {', '.join(failed)}")
        return EXIT_STEP_FAILED
    return EXIT_OK
