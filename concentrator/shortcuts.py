"""The per-user entry points: four Start Menu entries, the Startup entry that runs `serve` hidden at logon, and the .wsb.

No administrator rights and no scheduled task: everything lives in the user's own Start Menu and Startup folders. The .lnk files are
written by Windows PowerShell's WScript.Shell object, with every value passed in the environment, never in the command text.
"""
import base64
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from concentrator import config

START_MENU_ENV = "ECOSYSTEM_START_MENU_DIR"
STARTUP_ENV = "ECOSYSTEM_STARTUP_DIR"
FOLDER = "Ecosystem"
# The Start Menu entry names the operator sees (ecosystem-control#491); every file name below is built from them.
SANDBOX_ENTRY = "Workstation Open WebUI (Sandbox)"  # `concentrator sandbox`: writes the .wsb, then opens it
LAPTOP_ENTRY = "Laptop Open WebUI"  # a .url to thirdparty_owui_url
STATUS_ENTRY = "Ecosystem Status"  # a .url to http://127.0.0.1:<serve_port>/, served by `concentrator serve`
PERSONA_ENTRY = "Benchmark Actor Persona (Sandbox)"  # `concentrator persona` in a visible console (ecosystem-control#498)
START_MENU_ENTRIES = (SANDBOX_ENTRY, LAPTOP_ENTRY, STATUS_ENTRY, PERSONA_ENTRY)
SANDBOX_NAME = SANDBOX_ENTRY + ".lnk"
PERSONA_NAME = PERSONA_ENTRY + ".lnk"
LAPTOP_NAME = LAPTOP_ENTRY + ".url"
STATUS_NAME = STATUS_ENTRY + ".url"
STARTUP_NAME = "Ecosystem Concentrator.lnk"
WSB_NAME = "workstation-owui.wsb"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
# The LogonCommand runs under cmd.exe, so a URL may hold no character that cmd.exe or XML would read.
SAFE_URL = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?(/[A-Za-z0-9._~/%-]*)?$")
LNK_SCRIPT = """$ErrorActionPreference = 'Stop'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ECO_LNK_PATH)
$s.TargetPath = $env:ECO_LNK_TARGET
$s.Arguments = $env:ECO_LNK_ARGS
$s.WorkingDirectory = $env:ECO_LNK_DIR
$s.Description = $env:ECO_LNK_DESC
$s.WindowStyle = [int]$env:ECO_LNK_STYLE
$s.Save()
"""
PS_TIMEOUT = 60


class ShortcutError(Exception):
    """An entry point cannot be written; the message names it."""


def safe_url(url):
    return isinstance(url, str) and SAFE_URL.match(url) is not None


def wsb_xml(url):
    """The configuration the commander validated in Windows Sandbox: networking on, no mapped folder, five redirections off."""
    if not safe_url(url):
        raise ShortcutError("workstation_owui_url must be a plain http(s) URL")
    target = url if urlsplit(url).path else url + "/"
    lines = [
        "<Configuration>",
        "  <Networking>Default</Networking>",
        "  <vGPU>Disable</vGPU>",
        "  <ClipboardRedirection>Disable</ClipboardRedirection>",
        "  <PrinterRedirection>Disable</PrinterRedirection>",
        "  <AudioInput>Disable</AudioInput>",
        "  <VideoInput>Disable</VideoInput>",
        "  <ProtectedClient>Enable</ProtectedClient>",
        "  <MemoryInMB>4096</MemoryInMB>",
        "  <LogonCommand>",
        f'    <Command>cmd.exe /c start "" "{EDGE}" --no-first-run {escape(target)}</Command>',
        "  </LogonCommand>",
        "</Configuration>",
    ]
    # Byte for byte the file validated in Windows Sandbox on 2026-12-01: LF between the lines, CRLF after the last one.
    return "\n".join(lines) + "\r\n"


def url_file(url):
    if not safe_url(url):
        raise ShortcutError(f"not a plain http(s) URL: {url!r}")
    return f"[InternetShortcut]\r\nURL={url}\r\n"


def _appdata_dir(env, *parts):
    appdata = env.get("APPDATA")
    if not appdata:
        raise ShortcutError("APPDATA is not set, so the Start Menu folder is unknown")
    return Path(appdata, "Microsoft", "Windows", "Start Menu", "Programs", *parts)


def start_menu_dir(env):
    return Path(env[START_MENU_ENV]) if env.get(START_MENU_ENV) else _appdata_dir(env, FOLDER)


def startup_dir(env):
    return Path(env[STARTUP_ENV]) if env.get(STARTUP_ENV) else _appdata_dir(env, "Startup")


def windows_dir(env):
    return Path(env.get("SystemRoot") or env.get("windir") or r"C:\Windows")


def install_dir():
    return Path(__file__).resolve().parent.parent


def pythonw():
    exe = Path(sys.executable)
    hidden = exe.with_name("pythonw.exe")
    return hidden if hidden.is_file() else exe


def python_console():
    exe = Path(sys.executable)
    console = exe.with_name("python.exe")
    return console if exe.name.lower() == "pythonw.exe" and console.is_file() else exe


def default_ps(env, values):
    """Runs LNK_SCRIPT once; returns (returncode, output)."""
    ps = windows_dir(env) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    encoded = base64.b64encode(LNK_SCRIPT.encode("utf-16-le")).decode("ascii")
    child = {**os.environ, **values}
    try:
        p = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded], capture_output=True, text=True,
                           errors="replace", stdin=subprocess.DEVNULL, env=child, timeout=PS_TIMEOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, (p.stderr or p.stdout or "").strip()


MINIMIZED, NORMAL = 7, 1


def write_lnk(ps, env, path, target, args, workdir, desc, style=MINIMIZED):
    rc, out = ps(env, {"ECO_LNK_PATH": str(path), "ECO_LNK_TARGET": str(target), "ECO_LNK_ARGS": args,
                       "ECO_LNK_DIR": str(workdir), "ECO_LNK_DESC": desc, "ECO_LNK_STYLE": str(style)})
    if rc != 0 or not Path(path).is_file():
        raise ShortcutError(f"{Path(path).name}: PowerShell exit {rc}: {' '.join(out.split())[-200:]}")


def _write(path, text):
    config.write_atomic(path, text.encode("utf-8"))


def _remove(path, done):
    path = Path(path)
    if path.is_file():
        path.unlink()
        done.append(f"removed {path}")


def refresh(cfg, cfg_path, env=None, ps=default_ps):
    """Writes or refreshes every entry. Returns (lines, errors); an entry whose setting is missing is removed and reported."""
    env = os.environ if env is None else env
    data = Path(cfg_path).parent
    menu, startup = start_menu_dir(env), startup_dir(env)
    lines, errors = [], []
    for folder in (data, menu, startup):
        folder.mkdir(parents=True, exist_ok=True)

    status = menu / STATUS_NAME
    _write(status, url_file(f"http://127.0.0.1:{cfg['serve_port']}/"))
    lines.append(f"wrote {status}")

    laptop = menu / LAPTOP_NAME
    if safe_url(cfg.get("thirdparty_owui_url")):
        _write(laptop, url_file(cfg["thirdparty_owui_url"]))
        lines.append(f"wrote {laptop}")
    else:
        _remove(laptop, lines)
        lines.append(f"skipped {LAPTOP_ENTRY}: thirdparty_owui_url is not a plain http(s) URL")

    # Both sandbox entries open this one file; each rewrites it when it runs, with the LBA kit once that is cached.
    wsb, sandbox, persona = data / WSB_NAME, menu / SANDBOX_NAME, menu / PERSONA_NAME
    if safe_url(cfg.get("workstation_owui_url")):
        _write(wsb, wsb_xml(cfg["workstation_owui_url"]))
        lines.append(f"wrote {wsb}")
        for path, target, args, desc, style in (
                (sandbox, pythonw(), "-m concentrator sandbox", "Open the workstation's Open WebUI in Windows Sandbox", MINIMIZED),
                (persona, python_console(), "-m concentrator persona",
                 "Run the Benchmark Actor persona in Windows Sandbox and show its receipts", NORMAL)):
            try:
                write_lnk(ps, env, path, target, args, install_dir(), desc, style)
                lines.append(f"wrote {path}")
            except ShortcutError as e:
                errors.append(str(e))
    else:
        for path in (wsb, sandbox, persona):
            _remove(path, lines)
        lines.append(f"skipped {SANDBOX_ENTRY} and {PERSONA_ENTRY}: workstation_owui_url is not a plain http(s) URL")

    login = startup / STARTUP_NAME
    try:
        write_lnk(ps, env, login, pythonw(), "-m concentrator serve", install_dir(), "Serve the ecosystem status on 127.0.0.1")
        lines.append(f"wrote {login}")
    except ShortcutError as e:
        errors.append(str(e))
    return lines, errors


def remove(cfg_path, env=None):
    """Removes every entry and every generated file, including a staging file left by a killed write, the sandbox kit, the exchange
    and the canonical folder and its build lock; the configuration and secrets stay."""
    env = os.environ if env is None else env
    data = Path(cfg_path).parent
    menu, startup = start_menu_dir(env), startup_dir(env)
    done = []
    canonical = config.canonical_dir(cfg_path)
    for path in (menu / STATUS_NAME, menu / LAPTOP_NAME, menu / SANDBOX_NAME, menu / PERSONA_NAME, startup / STARTUP_NAME,
                 data / WSB_NAME, canonical.with_name(canonical.name + ".lock")):
        _remove(path, done)
    for folder in (config.sandbox_kit_dir(cfg_path), config.sandbox_exchange_dir(cfg_path), canonical,
                   canonical.with_name(canonical.name + ".new"), canonical.with_name(canonical.name + ".old")):
        if folder.is_dir() and not folder.is_symlink():
            shutil.rmtree(folder, ignore_errors=True)
            done.append(f"removed {folder}" if not folder.exists() else f"could not remove all of {folder}")
    status = config.status_dir(cfg_path)
    # A write killed before its rename leaves its staging file (config.write_atomic) beside the file it was replacing.
    for folder in (menu, data, status):
        if folder.is_dir():
            for path in sorted(folder.glob(config.STAGING_PREFIX + "*" + config.STAGING_SUFFIX)):
                _remove(path, done)
    if status.is_dir():
        for path in sorted(status.iterdir()):
            if path.is_file() and (path.name.startswith("status.") or path.name == config.SERVER_STATE_NAME):
                _remove(path, done)
    for folder in (menu, status):
        try:
            folder.rmdir()
            done.append(f"removed {folder}")
        except OSError:
            pass
    return done
