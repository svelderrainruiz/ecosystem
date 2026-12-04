"""The Benchmark Actor persona in Windows Sandbox (ecosystem-control#498).

Both sandbox entries open one .wsb, generated when the entry runs. With the kit cached and VS Code and Node found on this machine,
the sandbox maps the kit cache and those two program folders read-only and only the exchange folder read-write; its LogonCommand
opens the workstation's Open WebUI in Edge exactly as v0.1.1 did, then starts the kit's logon script. Otherwise the file is the
v0.1.1 one, with no mapped folder. With persona_canonical, the canonical folder is mapped read-only as well and the persona run
asks one more question about it (ecosystem#24; see canonical.py).

The kit (sandbox-kit.json) comes from official GitHub release assets only, pinned by size and SHA-256: a mismatch deletes the file
and stops (fail closed). Nothing third-party ships in the installer or the repository.
"""
import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from concentrator import __version__, canonical, config, shortcuts

MANIFEST = Path(__file__).with_name("sandbox-kit.json")
SCRIPTS_DIR = Path(__file__).with_name("sandbox")
SCRIPTS = ("sandbox-logon.ps1", "open-viewer.ps1", "series-probe.js")
ROLES = {"vsix", "openssh", "lbabus"}
KEY_NAME = "sandbox_ed25519"
AUTHORIZED_KEY = "authorized_key.pub"
KNOWN_HOSTS = "known_hosts.laptop"
# What a sandbox writes into the exchange folder; a sandbox this entry starts begins with none of them.
EXCHANGE_FILES = ("ip.txt", "hostkey.pub", "logon.log", "heartbeat.txt", KNOWN_HOSTS)
SANDBOX_PROCESSES = {"windowssandbox.exe", "windowssandboxclient.exe", "windowssandboxremotesession.exe"}
SANDBOX_KIT, SANDBOX_CODE, SANDBOX_NODE, SANDBOX_EXCHANGE = r"C:\kit", r"C:\Tools\VSCode", r"C:\Tools\node", r"C:\exchange"
SANDBOX_CANONICAL = r"C:\canonical"
LOGON = r'start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\kit\sandbox-logon.ps1'
LBABUS = r"C:\lba\bin\lbabus.exe"
NODE = r"C:\Tools\node\node.exe"
EXTENSIONS = r"C:\lba\extensions"
EXTENSION_GLOB = "svelderrainruiz.labview-benchmark-actor-*"
PROMPT = "Show the benchmark series"
# ecosystem#24: asked with summary.txt appended. It is passed in single quotes, and PowerShell 5.1 passes a native argument's
# double quotes unescaped, so it holds neither quote nor a backslash.
CANONICAL_PROMPT = ("The lines below are facts about one LabVIEW benchmark capture; each line names a file and the SHA-256 of its "
                    "canonical source. Using only these facts, report up to three findings: a disagreement between files, or a value "
                    "that looks wrong for a benchmark that repeats the same short run. For each finding give the files, their SHA-256, "
                    "the values and why, in at most 3 lines. Do not call any tool.")
DEFAULT_MODEL = "qwen3:8b"
MODEL = re.compile(r"^[A-Za-z0-9._:/-]{1,100}$")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
HOST_KEY = re.compile(r"^(ssh-ed25519|ecdsa-sha2-nistp256|ssh-rsa) [A-Za-z0-9+/=]+")
OFFICIAL = "https://github.com/"
HEARTBEAT_WINDOW = 75  # seconds; with the process check, a sandbox that is not ours fails well within 90 s
HEARTBEAT_POLL = 3
READY_TIMEOUT = 300
SSH_TIMEOUT = 300
DOWNLOAD_TIMEOUT = 60
DOWNLOAD_ATTEMPTS = 3
CHUNK = 1 << 20


class KitError(Exception):
    """The kit cannot be fetched or does not match its pins; nothing unverified is used."""


class TransientDownloadError(KitError):
    """A fresh request to the original release URL may succeed."""


class PersonaError(Exception):
    """The persona run cannot go on; the message says why in one line."""


def now():
    return datetime.now().astimezone().strftime("%H:%M:%S")


# ---- the kit -------------------------------------------------------------------------------------------------------------------

def load_manifest(path=MANIFEST):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        files = data["files"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise KitError(f"cannot read the kit manifest {Path(path).name}: {e}") from None
    if not isinstance(files, list) or {f.get("role") for f in files if isinstance(f, dict)} != ROLES or len(files) != len(ROLES):
        raise KitError(f"the kit manifest must list exactly one file for each of {sorted(ROLES)}")
    for f in files:
        name, url, sha, size = f.get("name"), f.get("url"), f.get("sha256"), f.get("size")
        if not (isinstance(name, str) and NAME.match(name)):
            raise KitError(f"kit file name {name!r} is not a plain file name")
        if not (isinstance(url, str) and url.startswith(OFFICIAL) and "/releases/download/" in url and safe_text(url)):
            raise KitError(f"{name}: only official GitHub release assets are allowed, not {url!r}")
        if not (isinstance(sha, str) and SHA256.match(sha)):
            raise KitError(f"{name}: the pin must be a lower-case SHA-256")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise KitError(f"{name}: the pinned size must be a positive whole number")
    return files


def safe_text(text):
    return all(33 <= ord(c) < 127 for c in text)


def by_role(files):
    return {f["role"]: f for f in files}


def digest(path):
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
            n += len(chunk)
    return n, h.hexdigest()


def matches(path, entry):
    path = Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size != entry["size"]:
        return False
    return digest(path) == (entry["size"], entry["sha256"])


class HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses a redirect to anything but https before it is followed, so no hop is ever sent in plain text."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme.lower() != "https":
            if fp is not None:
                fp.close()
            raise KitError(f"{Path(urlsplit(req.full_url).path).name}: the download was redirected away from https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_open(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": f"ecosystem-concentrator/{__version__}"})
    return urllib.request.build_opener(HttpsOnlyRedirect).open(req, timeout=timeout)


def _network_call(name, operation, *args):
    try:
        return operation(*args)
    except urllib.error.HTTPError as e:
        e.close()
        transient = e.code in (408, 425, 429, 618) or 500 <= e.code < 600 or "jwt:expired" in str(e.reason).lower()
        error = TransientDownloadError if transient else KitError
        raise error(f"{name}: download failed: HTTP {e.code}") from None
    except (OSError, http.client.HTTPException) as e:
        reason = getattr(e, "reason", e)
        permanent = (ssl.SSLCertVerificationError, http.client.InvalidURL)
        error = KitError if isinstance(e, permanent) or isinstance(reason, permanent) else TransientDownloadError
        raise error(f"{name}: download failed: {reason}") from None


def download(entry, dest, opener=default_open, timeout=DOWNLOAD_TIMEOUT):
    """Streams the asset into dest + '.part', checks size and SHA-256, then renames. Any mismatch deletes the partial file."""
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    name, size = entry["name"], entry["size"]
    h, n = hashlib.sha256(), 0
    try:
        try:
            with _network_call(name, opener, entry["url"], timeout) as r:
                final = r.geturl() if hasattr(r, "geturl") else entry["url"]
                if not str(final).startswith("https://"):
                    raise KitError(f"{name}: the download was redirected away from https")
                with open(part, "wb") as f:
                    while True:
                        chunk = _network_call(name, r.read, CHUNK)
                        if not chunk:
                            break
                        n += len(chunk)
                        if n > size:
                            raise KitError(f"{name}: more than the pinned {size} bytes")
                        h.update(chunk)
                        f.write(chunk)
        except (OSError, ValueError) as e:
            raise KitError(f"{name}: download failed: {e}") from None
        if n != size or h.hexdigest() != entry["sha256"]:
            raise KitError(f"{name}: got {n} bytes with SHA-256 {h.hexdigest()}; the pin is {size} bytes with {entry['sha256']}")
        os.replace(part, dest)
    except BaseException:
        try:
            part.unlink()
        except OSError:
            pass
        raise


def ensure_kit(kit, files, opener=None, say=print):
    """True when every pinned file is in the cache and verified. With no opener nothing is downloaded (the Open WebUI entry)."""
    kit = Path(kit)
    kit.mkdir(parents=True, exist_ok=True)
    for entry in files:
        path, name = kit / entry["name"], entry["name"]
        if matches(path, entry):
            say(f"kit {name}: SHA-256 {entry['sha256']} verified (cached)")
            continue
        if path.exists() or path.is_symlink():
            path.unlink()
            say(f"kit {name}: the cached file does not match its pin; deleted")
        if opener is None:
            return False
        for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
            say(f"kit {name}: download attempt {attempt}/{DOWNLOAD_ATTEMPTS} ({entry['size']} bytes)")
            try:
                download(entry, path, opener)
                break
            except TransientDownloadError as e:
                if attempt == DOWNLOAD_ATTEMPTS:
                    raise
                say(f"{e}; retrying in {attempt} s")
                time.sleep(attempt)
        say(f"kit {name}: SHA-256 {entry['sha256']} verified (downloaded)")
    return True


# ---- this machine --------------------------------------------------------------------------------------------------------------

def _real(path):
    return Path(os.path.realpath(path))


def _within(child, parent):
    child, parent = os.path.normcase(str(_real(child))), os.path.normcase(str(_real(parent)))
    return child == parent or child.startswith(parent.rstrip("\\/") + os.sep)


def mappable(folder, data, env):
    """A program folder may be mapped unless it is a drive root, a profile-level folder, or holds the concentrator's data."""
    folder = _real(folder)
    if folder.parent == folder or _within(data, folder):
        return False
    for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "ProgramFiles", "ProgramFiles(x86)", "SystemRoot", "TEMP", "TMP"):
        if env.get(key) and _within(env[key], folder):
            return False
    return True


def vscode_dir(env, data):
    bases = []
    if env.get("LOCALAPPDATA"):
        bases.append(Path(env["LOCALAPPDATA"], "Programs", "Microsoft VS Code"))
    bases.append(Path(env.get("ProgramFiles") or r"C:\Program Files", "Microsoft VS Code"))
    for base in bases:
        if (base / "Code.exe").is_file() and (base / "bin" / "code.cmd").is_file() and mappable(base, data, env):
            return _real(base)
    return None


def node_dir(env, data, which=shutil.which):
    candidates = []
    found = which("node", path=env.get("PATH"))
    if found:
        candidates.append(_real(found).parent)
    candidates.append(Path(env.get("ProgramFiles") or r"C:\Program Files", "nodejs"))
    for folder in candidates:
        if (folder / "node.exe").is_file() and mappable(folder, data, env):
            return _real(folder)
    return None


def tool(env, name):
    path = shortcuts.windows_dir(env) / "System32" / "OpenSSH" / name
    return str(path) if path.is_file() else name


def default_run(argv, timeout):
    """Returns (returncode, stdout, stderr); never raises for a non-zero exit."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except FileNotFoundError:
        raise PersonaError(f"{argv[0]} is not installed") from None
    except subprocess.TimeoutExpired:
        raise PersonaError(f"{Path(argv[0]).name} did not finish within {timeout} s") from None
    except OSError as e:
        raise PersonaError(f"{argv[0]} could not start: {e}") from None
    return p.returncode, p.stdout or "", p.stderr or ""


def default_launch(argv):
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                     creationflags=flags)


def default_processes(env=None):
    env = os.environ if env is None else env
    tasklist = shortcuts.windows_dir(env) / "System32" / "tasklist.exe"
    try:
        _, out, _ = default_run([str(tasklist), "/FO", "CSV", "/NH"], 30)
    except PersonaError:
        return set()
    return {line.split('","')[0].strip('"').lower() for line in out.splitlines() if line.startswith('"')}


def sandbox_open(processes):
    return bool(SANDBOX_PROCESSES & {p.lower() for p in processes()})


def ensure_key(secrets, env, run=default_run):
    """Creates the per-user key only when it is missing, with an empty passphrase; an existing key is reused as it is."""
    key = Path(secrets) / KEY_NAME
    pub = key.with_name(KEY_NAME + ".pub")
    keygen = tool(env, "ssh-keygen.exe")
    if not key.is_file():
        key.parent.mkdir(parents=True, exist_ok=True)
        rc, out, err = run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", "ecosystem-sandbox", "-f", str(key)], 60)
        if rc != 0 or not key.is_file():
            raise PersonaError(f"ssh-keygen could not create the sandbox key (exit {rc}): {' '.join((err or out).split())[:200]}")
    if not pub.is_file():
        rc, out, err = run([keygen, "-y", "-f", str(key)], 60)
        if rc != 0 or not out.strip():
            raise PersonaError(f"ssh-keygen could not read the sandbox key (exit {rc}): {' '.join(err.split())[:200]}")
        config.write_atomic(pub, (out.strip() + "\n").encode("ascii"))
    return key, pub


# ---- the .wsb ------------------------------------------------------------------------------------------------------------------

def lba_wsb_xml(url, kit, code, node, exchange, canonical_folder=None):
    """The v0.1.1 file plus four mapped folders (three read-only, the exchange read-write) and the kit's logon script; with
    persona_canonical, a fifth, read-only: the canonical folder (ecosystem#24)."""
    base = shortcuts.wsb_xml(url).rstrip("\r\n").split("\n")
    at = base.index("  <LogonCommand>")
    mapped = ["  <MappedFolders>"]
    folders = [(kit, SANDBOX_KIT, True), (code, SANDBOX_CODE, True), (node, SANDBOX_NODE, True), (exchange, SANDBOX_EXCHANGE, False)]
    if canonical_folder is not None:
        folders.append((canonical_folder, SANDBOX_CANONICAL, True))
    for host, inside, read_only in folders:
        mapped += ["    <MappedFolder>", f"      <HostFolder>{escape(str(host))}</HostFolder>",
                   f"      <SandboxFolder>{inside}</SandboxFolder>", f"      <ReadOnly>{'true' if read_only else 'false'}</ReadOnly>",
                   "    </MappedFolder>"]
    mapped.append("  </MappedFolders>")
    # Edge opens the workstation's Open WebUI exactly as in v0.1.1; the logon script follows it.
    command = base[at + 1].replace("</Command>", f" &amp; {escape(LOGON)}</Command>")
    return "\n".join(base[:at] + mapped + [base[at], command] + base[at + 2:]) + "\r\n"


def write_if_changed(path, data):
    """Writes `path` only when its content differs; True when it wrote. A failed write leaves no staging file (write_atomic)."""
    path = Path(path)
    try:
        if path.read_bytes() == data:
            return False
    except FileNotFoundError:
        pass
    config.write_atomic(path, data)
    return True


def stage(kit, pub, manifest=MANIFEST, running=False):
    """Copies the logon scripts, the manifest and the public key into the kit folder the sandbox sees.

    An identical file is never written. An open sandbox holds the kit files through its read-only mapping, so while one runs a
    changed file is not replaced either: the run stops and asks for the sandbox to be closed."""
    kit = Path(kit)
    wanted = {name: (SCRIPTS_DIR / name).read_bytes() for name in SCRIPTS}
    wanted["sandbox-kit.json"] = Path(manifest).read_bytes()
    wanted[AUTHORIZED_KEY] = Path(pub).read_bytes()
    changed = [name for name, data in wanted.items() if (kit / name).is_file() and (kit / name).read_bytes() != data]
    if running and changed:
        raise PersonaError(f"close the sandbox and run again; kit scripts changed ({', '.join(changed)}), "
                           "and the open sandbox holds the old ones")
    for name, data in wanted.items():
        write_if_changed(kit / name, data)


def clear_exchange(exchange):
    exchange = Path(exchange)
    exchange.mkdir(parents=True, exist_ok=True)
    for name in EXCHANGE_FILES:
        try:
            (exchange / name).unlink()
        except FileNotFoundError:
            pass


def canonical_folder(cfg, cfg_path, env):
    """(folder, summary SHA-256) when persona_canonical is true, else (None, None). The folder must be the one `python -m
    concentrator canonical` built in the data folder: a real folder, not a link, with a readable manifest."""
    if cfg.get("persona_canonical") is not True:
        return None, None
    folder, data = config.canonical_dir(cfg_path), Path(cfg_path).parent
    manifest = canonical.read_manifest(folder) if folder.is_dir() and not folder.is_symlink() else None
    sha = canonical.summary_sha256(manifest) if manifest else None
    if not sha:
        raise PersonaError(f"persona_canonical is true but {folder} holds no canonical folder; "
                           "build it with python -m concentrator canonical")
    if not _within(folder, data) or not mappable(folder, data, env):
        raise PersonaError(f"{folder} cannot be mapped into the sandbox (it leads outside {data})")
    return _real(folder), sha


def prepare(cfg, cfg_path, env, *, fetch, opener=default_open, run=default_run, which=shutil.which, say=print,
            manifest=MANIFEST, running=False, canonical_required=True):
    """Writes the one .wsb both entries open. Returns (path, lba, reason): lba is False when the plain v0.1.1 file was written.
    `running`: a Windows Sandbox is open, so neither the kit files nor the folders it maps may change (see stage): if they would,
    this stops and asks for the sandbox to be closed. `canonical_required`: False for the Workstation entry, which then opens the
    sandbox without the canonical folder when that folder cannot be mapped, instead of failing."""
    url = cfg.get("workstation_owui_url")
    if not shortcuts.safe_url(url):
        raise PersonaError("workstation_owui_url must be a plain http(s) URL")
    data = Path(cfg_path).parent
    kit, exchange = config.sandbox_kit_dir(cfg_path), config.sandbox_exchange_dir(cfg_path)
    wsb = data / shortcuts.WSB_NAME
    data.mkdir(parents=True, exist_ok=True)
    files = load_manifest(manifest)
    reason = ""
    if not ensure_kit(kit, files, opener if fetch else None, say):
        reason = "the sandbox kit is not cached yet (run Benchmark Actor Persona (Sandbox) once)"
    code = vscode_dir(env, data) if not reason else None
    node = node_dir(env, data, which) if not reason else None
    if not reason and code is None:
        reason = "VS Code was not found (Microsoft VS Code under Programs)"
    if not reason and node is None:
        reason = "Node.js was not found (node on PATH, or nodejs under Program Files)"
    if reason:
        write_if_changed(wsb, shortcuts.wsb_xml(url).encode("utf-8"))
        return wsb, False, reason
    try:
        folder, _ = canonical_folder(cfg, cfg_path, env)
    except PersonaError as e:
        if canonical_required:
            raise
        say(f"opening the sandbox without the canonical folder: {' '.join(str(e).split())}")
        folder = None
    _, pub = ensure_key(config.secrets_dir(cfg_path), env, run)
    xml = lba_wsb_xml(url, kit, code, node, exchange, folder).encode("utf-8")
    if running and wsb.is_file() and wsb.read_bytes() != xml:
        raise PersonaError("close the sandbox and run again; the folders it maps changed, and the open sandbox maps the old ones")
    stage(kit, pub, manifest, running)
    exchange.mkdir(parents=True, exist_ok=True)
    write_if_changed(wsb, xml)
    return wsb, True, ""


def sandbox_exe(env):
    return str(shortcuts.windows_dir(env) / "System32" / "WindowsSandbox.exe")


def open_sandbox(cfg, cfg_path, env=None, *, launch=default_launch, processes=None, run=default_run, which=shutil.which,
                 say=print, manifest=MANIFEST):
    """The "Workstation Open WebUI (Sandbox)" entry: never downloads; without the kit it opens the v0.1.1 sandbox, and without a
    canonical folder it opens the sandbox without that mapping."""
    env = os.environ if env is None else env
    processes = processes or (lambda: default_processes(env))
    running = sandbox_open(processes)
    wsb, lba, reason = prepare(cfg, cfg_path, env, fetch=False, run=run, which=which, say=say, manifest=manifest, running=running,
                               canonical_required=False)
    say(f"wrote {wsb} ({'with the LBA kit' if lba else 'Open WebUI only: ' + reason})")
    if lba and not running:
        clear_exchange(config.sandbox_exchange_dir(cfg_path))
    launch([sandbox_exe(env), str(wsb)])
    return 0


# ---- the persona run -----------------------------------------------------------------------------------------------------------

def persona_settings(cfg):
    url = cfg.get("persona_ollama_url") or ""
    if not url:
        ws = cfg.get("workstation_owui_url")
        port = cfg.get("workstation_ollama_port")
        if not shortcuts.safe_url(ws) or isinstance(port, bool) or not isinstance(port, int):
            raise PersonaError("set persona_ollama_url, or workstation_owui_url and workstation_ollama_port")
        url = f"http://{urlsplit(ws).hostname}:{port}"
    if not shortcuts.safe_url(url):
        raise PersonaError("persona_ollama_url must be a plain http(s) URL")
    model = cfg.get("persona_model") or DEFAULT_MODEL
    if not isinstance(model, str) or not MODEL.match(model):
        raise PersonaError("persona_model must be a plain model name such as qwen3:8b")
    return url.rstrip("/"), model


def read_text(path):
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return None
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def heartbeat(exchange, clock, sleep, window=HEARTBEAT_WINDOW):
    """True once the sandbox's heartbeat file changes; a sandbox this entry did not start never writes one."""
    path = Path(exchange) / "heartbeat.txt"
    first, end = read_text(path), clock() + window
    while clock() < end:
        sleep(HEARTBEAT_POLL)
        beat = read_text(path)
        if beat and beat != first:
            return True
    return False


def logon_error(exchange):
    text = read_text(Path(exchange) / "logon.log") or ""
    found = re.search(r"\] ERROR: ([^\r\n]*)", text)
    return found.group(1).strip() if found else ""


def wait_ready(exchange, deadline, clock, sleep, processes, started):
    """Waits for the IP and host key the sandbox publishes once sshd runs."""
    exchange = Path(exchange)
    while True:
        ip, key = read_text(exchange / "ip.txt"), read_text(exchange / "hostkey.pub")
        if ip and key:
            ip, key = ip.strip(), key.strip()
            if not IPV4.match(ip) or not HOST_KEY.match(key):
                raise PersonaError("the sandbox published an IP or host key in an unexpected form")
            return ip, " ".join(key.split()[:2])
        error = logon_error(exchange)
        if error:
            raise PersonaError(f"the sandbox setup failed: {error} (see {exchange / 'logon.log'})")
        if clock() > deadline:
            raise PersonaError(f"the sandbox did not publish its IP within {READY_TIMEOUT} s (see {exchange / 'logon.log'})")
        if clock() - started > 30 and not sandbox_open(processes):
            raise PersonaError("Windows Sandbox closed before it was ready")
        sleep(2)


def ssh_argv(env, key, known_hosts, ip):
    return [tool(env, "ssh.exe"), "-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f'UserKnownHostsFile="{known_hosts}"', "-o", "GlobalKnownHostsFile=NUL", "-o", "PasswordAuthentication=no",
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "LogLevel=ERROR", f"WDAGUtilityAccount@{ip}"]


def remote_script(command):
    return (f"$env:LBA_LBABUS_PATH = '{LBABUS}'\n$env:PATH = '{Path(LBABUS).parent};' + $env:PATH\n"
            f"$ext = (Get-ChildItem {EXTENSIONS} -Directory -Filter '{EXTENSION_GLOB}' | Select-Object -First 1).FullName\n"
            f"Set-Location $ext\n{command}\nexit $LASTEXITCODE\n")


def remote(run, argv, command):
    encoded = base64.b64encode(remote_script(command).encode("utf-16-le")).decode("ascii")
    rc, out, err = run(argv + [f"powershell -NoProfile -NonInteractive -EncodedCommand {encoded}"], SSH_TIMEOUT)
    return rc, (out or "").strip(), (err or "").strip()


def last_json(text):
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    return None


def bridge(model, ollama):
    return f"& {NODE} out\\mcp\\ollamaMcpBridge.js --model '{model}' --ollama '{ollama}'"


CANONICAL_MATCH = "matches the manifest"


def canonical_command(model, ollama, sha):
    """Checks the mapped summary.txt against the manifest's SHA-256, then asks the persona about it (ecosystem#24)."""
    summary = f"{SANDBOX_CANONICAL}\\{canonical.SUMMARY}"
    return (f"$summary = '{summary}'\n"
            "if (-not (Test-Path -LiteralPath $summary)) { "
            f"Write-Output 'canonical: {summary} is missing in this sandbox; close the sandbox and run again'; exit 4 }}\n"
            "$sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $summary).Hash.ToLowerInvariant()\n"
            f"if ($sha -ne '{sha}') {{ Write-Output \"canonical: summary.txt SHA-256 $sha differs from the manifest; "
            "close the sandbox and run again\"; exit 3 }\n"
            f"Write-Output \"canonical: summary.txt SHA-256 $sha {CANONICAL_MATCH}\"\n"
            f"$prompt = '{CANONICAL_PROMPT}' + [char]10 + [IO.File]::ReadAllText($summary)\n"
            f"{bridge(model, ollama)} --prompt $prompt")


def canonical_answer(text):
    """The persona's answer: what the bridge printed after the hash line."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("canonical: summary.txt SHA-256") and line.rstrip().endswith(CANONICAL_MATCH):
            return "\n".join(lines[i + 1:]).strip()
    return ""


def run_persona(cfg, cfg_path, env=None, *, opener=default_open, run=default_run, launch=default_launch, processes=None,
                which=shutil.which, clock=time.monotonic, sleep=time.sleep, out=print, manifest=MANIFEST):
    """Fetches and verifies the kit, attaches to our sandbox or starts one, runs the persona over SSH and prints its receipts.
    Returns 0 for PASS and 1 for FAIL."""
    env = os.environ if env is None else env
    processes = processes or (lambda: default_processes(env))

    def say(line):
        out(f"[{now()}] {line}")

    result = "FAIL"
    say(f"Benchmark Actor Persona (Sandbox), concentrator {__version__}")
    try:
        ollama, model = persona_settings(cfg)
        running = sandbox_open(processes)
        wsb, lba, reason = prepare(cfg, cfg_path, env, fetch=True, opener=opener, run=run, which=which, say=say, manifest=manifest,
                                   running=running)
        if not lba:
            raise PersonaError(reason)
        exchange = config.sandbox_exchange_dir(cfg_path)
        started = clock()
        if running:
            say("a Windows Sandbox is already open; checking that it is ours (heartbeat)")
            if not heartbeat(exchange, clock, sleep):
                raise PersonaError("a Windows Sandbox is open that this entry did not start (no heartbeat from it). "
                                   "Only one sandbox can run: close it, then run this entry again.")
            say("using the open sandbox (heartbeat seen)")
            fresh = False
        else:
            clear_exchange(exchange)
            say(f"starting Windows Sandbox ({wsb.name})")
            launch([sandbox_exe(env), str(wsb)])
            fresh = True
        deadline = clock() + READY_TIMEOUT
        ip, host_key = wait_ready(exchange, deadline, clock, sleep, processes, started)
        known = exchange / KNOWN_HOSTS
        write_if_changed(known, f"{ip} {host_key}\n".encode("ascii"))
        key = config.secrets_dir(cfg_path) / KEY_NAME
        argv = ssh_argv(env, key, known, ip)
        say(f"sandbox IP: {ip}")
        while run(argv + ["exit 0"], 30)[0] != 0:
            if clock() > deadline:
                raise PersonaError("ssh to the sandbox never became ready")
            sleep(2)
        say("ssh ready")
        if fresh:
            say(f"sandbox start -> ssh ready: {clock() - started:.0f} s")
        say(f"persona self-test (model {model})")
        rc1, text1, err1 = remote(run, argv, f"{bridge(model, ollama)} --self-test --json")
        out(text1 or err1)
        say(f"self-test exit code: {rc1}")
        say(f'persona prompt: "{PROMPT}"')
        rc2, text2, err2 = remote(run, argv, f"{bridge(model, ollama)} --prompt '{PROMPT}' --json")
        out(text2 or err2)
        say(f"prompt exit code: {rc2}")
        receipt = last_json(text2) or {}
        calls = receipt.get("toolCalls") if isinstance(receipt.get("toolCalls"), list) else []
        acquired = any(isinstance(c, dict) and c.get("name") == "get_benchmark_series" and c.get("ok") is True for c in calls)
        say(f"persona called get_benchmark_series: {acquired}")
        rc3, text3, err3 = remote(run, argv, f"& {NODE} {SANDBOX_KIT}\\series-probe.js $ext")
        probe = last_json(text3) or {}
        direct = probe.get("direct") if isinstance(probe.get("direct"), dict) else {}
        match = rc3 == 0 and probe.get("match") is True and bool(direct.get("seriesHash"))
        say(f"seriesHash get_benchmark_series={direct.get('seriesHash')} viewer={probe.get('viewerSourceSha256')} match={match}")
        if not probe:
            out(text3 or err3)
        asked = True
        _, summary_sha = canonical_folder(cfg, cfg_path, env)
        if summary_sha:
            say(f"canonical question (summary.txt SHA-256 {summary_sha})")
            rc4, text4, err4 = remote(run, argv, canonical_command(model, ollama, summary_sha))
            out(text4 or err4)
            answered = bool(canonical_answer(text4))
            say(f"canonical question exit code: {rc4}; answered: {answered}")
            asked = rc4 == 0 and answered
        if rc1 == 0 and rc2 == 0 and acquired and match and asked:
            result = "PASS"
    except (PersonaError, KitError, shortcuts.ShortcutError, OSError) as e:
        say(f"error: {' '.join(str(e).split())}")
    out("")
    out(f"RESULT: {result}")
    return 0 if result == "PASS" else 1
