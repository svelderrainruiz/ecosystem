"""python -m concentrator status [--json] [--html PATH] | serve [--port N] | stop | shortcuts [--remove] | sandbox | persona
| canonical --run DIR --verdict FILE --dett-events FILE [--utc-offset +HH:MM]"""
import argparse
import json
import os
import sys
from pathlib import Path

from concentrator import __version__, canonical, collectors, config, masking, persona, render, server, shortcuts


def _print(text, out):
    try:
        out.write(text)
        out.flush()
    except (AttributeError, OSError, ValueError):
        pass


def collect(cfg, note, collect_all=collectors.collect_all):
    doc = collect_all(cfg)
    if note:
        doc["note"] = note
    return doc


DRIVE_REMOTE = 4
SHOWN_PATH = 120
ONEDRIVE_VARS = ("OneDrive", "OneDriveCommercial", "OneDriveConsumer")


def drive_type(root):
    """Windows' GetDriveTypeW of a drive root such as `Z:\\`; elsewhere every drive counts as local (0)."""
    if os.name != "nt":
        return 0
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(root)


DEVICE_PREFIXES = ("\\\\?\\", "\\\\.\\", "\\??\\")


def _device_rest(text):
    """What follows a `\\\\?\\`, `\\\\.\\` or `\\??\\` prefix, or None when `text` has none of them."""
    text = text.replace("/", "\\")
    for prefix in DEVICE_PREFIXES:
        if text.startswith(prefix):
            return text[len(prefix):]
    return None


def _letter(text):
    return text[:2].upper() if len(text) >= 2 and text[1] == ":" and text[0].isalpha() else ""


def _unc(text):
    rest = _device_rest(text)
    if rest is None:
        return text.replace("/", "\\").startswith("\\\\")
    return rest.upper().startswith("UNC\\")


def _device(text):
    """A `\\\\?\\`, `\\\\.\\` or `\\??\\` path that does not name a drive letter, such as `\\??\\GLOBALROOT\\Device\\Mup\\…`."""
    rest = _device_rest(text)
    return rest is not None and not _letter(rest)


def _drive(text):
    rest = _device_rest(text)
    return _letter(text.replace("/", "\\") if rest is None else rest)


def _plain(path):
    rest = _device_rest(path)
    return rest if rest is not None and _letter(rest) else path


def _resolve(text):
    """`text` resolved as a plain path: a `\\\\?\\C:\\…`, `\\\\.\\C:\\…` or `\\??\\C:\\…` path becomes `C:\\…` before and after
    `realpath`, so that it compares with a OneDrive root. `realpath` gets the path as given, not `abspath` of it, so that
    on POSIX a `..` after a symlink climbs from the link's target, as the write will. A missing file is allowed; a symlink
    loop or another resolution error raises."""
    return _plain(os.path.realpath(_plain(text), strict=os.path.ALLOW_MISSING))


def _inside(child, root):
    child, root = os.path.normcase(child), os.path.normcase(root)
    try:
        return os.path.commonpath([child, root]) == root
    except ValueError:
        return False


def html_refusal(target, env=None):
    """Why `status --html` may not write `target`, or None: a UNC path, a network drive or a OneDrive folder would take the
    page off the laptop (SYS-REQ-056)."""
    return html_destination(target, env)[0]


def html_destination(target, env=None):
    """`(why, None)` as `html_refusal` explains it, or `(None, resolved)`: `target` resolved once, so that the write goes to
    the destination these checks passed even if a link on the way is retargeted while the status is collected."""
    env = os.environ if env is None else env
    shown = collectors.one_line(target, SHOWN_PATH)
    if _unc(target):
        return f"--html {shown} is a UNC path (\\\\server\\share), so the page would leave the laptop", None
    if _device(target):
        return f"--html {shown} is a device path that names no drive letter, so it may reach a network share", None
    drive = _drive(target)
    if drive and drive_type(drive + "\\") == DRIVE_REMOTE:
        return f"--html {shown} is on {drive}, a network drive, so the page would leave the laptop", None
    try:
        resolved = _resolve(target)
    except (OSError, ValueError) as exc:
        return f"--html {shown} cannot be resolved ({type(exc).__name__}), so where it would go is unknown", None
    if _unc(resolved):
        return f"--html {shown} resolves to a UNC path (\\\\server\\share), so the page would leave the laptop", None
    if _device(resolved):
        return f"--html {shown} resolves to a device path that names no drive letter, so it may reach a network share", None
    drive = _drive(resolved)
    if drive and drive_type(drive + "\\") == DRIVE_REMOTE:
        return f"--html {shown} resolves to {drive}, a network drive, so the page would leave the laptop", None
    for name in ONEDRIVE_VARS:
        root = env.get(name)
        if not root:
            continue
        try:
            root = _resolve(root)
        except (OSError, ValueError):
            continue
        if _inside(resolved, root):
            return f"--html {shown} is inside the OneDrive folder of %{name}%, which syncs it off the laptop", None
    return None, resolved


def html_destination_problem(target, resolved=None):
    """Why the page cannot be written at `target` once `html_refusal` passed it, or None: the resolved destination is a
    folder, its folder does not exist, or the target exists but is not a file (a junction to a folder that is gone). The
    folder is also checked exactly as the write will open it, prefix included, because `realpath` drops `missing/..` on
    POSIX, and `..` or a trailing dot or space on Windows, as text, while opening the path as given fails.
    A `\\\\?\\` or `\\??\\` path with a `.` or `..` part is refused: the check drops it, but Windows opens it as written.
    Asked before anything is collected, so a refusal leaves nothing written."""
    shown = collectors.one_line(target, SHOWN_PATH)
    rest = _device_rest(target)
    if rest is not None and any(part in (".", "..") for part in rest.split("\\")):
        return f"--html {shown} is a device path with a . or .. part, which Windows does not remove in that form"
    resolved = _resolve(target) if resolved is None else resolved
    if os.path.isdir(resolved):
        return f"--html {shown} is a folder, not a file"
    if not os.path.isdir(os.path.dirname(resolved)) or not os.path.isdir(os.path.dirname(target) or os.curdir):
        return f"--html {shown} is in a folder that does not exist"
    if os.path.lexists(_plain(target)) and not os.path.isfile(resolved):
        return f"--html {shown} exists but is not a file, such as a link to a folder that is gone"
    return None


def cmd_status(args, cfg, note, path, out, collect_all, visibility):
    if args.html:
        why, destination = html_destination(args.html)
        why = why or html_destination_problem(args.html, destination)
        if why:
            _print(f"HtmlPathError: {collectors.one_line(why, 300)}; nothing was written\n", sys.stderr)
            return 2
    doc = render.for_display(collect(cfg, note, collect_all), cfg["display"], masking.RepoMask(cfg, visibility))
    page = render.page(doc)
    if args.html:
        try:
            config.write_atomic(destination, page.encode("utf-8"))
        except (OSError, ValueError) as exc:
            why = f"--html {collectors.one_line(args.html, SHOWN_PATH)} could not be written ({type(exc).__name__}: {getattr(exc, 'strerror', None) or 'invalid path'})"
            _print(f"HtmlPathError: {collectors.one_line(why, 300)}; nothing was written\n", sys.stderr)
            return 2
    folder = collectors.write_files(doc, page, config.status_dir(path))
    if args.json:
        _print(json.dumps(doc, indent=2) + "\n", out)
    else:
        _print(render.text(doc) + f"  wrote {folder / 'status.json'} and {folder / 'status.html'}\n", out)
    return 0


def cmd_serve(args, cfg, note, path, out, collect_all, visibility):
    port = args.port or cfg["serve_port"]
    folder = config.status_dir(path)
    display = cfg["display"]
    mask = masking.RepoMask(cfg, visibility)

    def write(doc):
        shown = render.for_display(doc, display, mask)
        collectors.write_files(shown, render.page(shown), folder)

    cache = server.StatusCache(lambda: collect(cfg, note, collect_all), on_collect=write)
    # The working folder of a process cannot be removed, so the server leaves the install folder an uninstall removes.
    folder.parent.mkdir(parents=True, exist_ok=True)
    os.chdir(folder.parent)
    return server.serve(port, cache, cfg["owui_origins"], out, config.server_state(path), display, mask)


def cmd_stop(path, out):
    rc, line = server.stop(config.server_state(path))
    _print(line + "\n", out if rc == 0 else sys.stderr)
    return rc


def cmd_shortcuts(args, cfg, note, path, out, ps):
    if args.remove:
        for line in shortcuts.remove(path):
            _print(line + "\n", out)
        return 0
    if note:
        _print(f"note: {note}\n", out)
    try:
        lines, errors = shortcuts.refresh(cfg, path, ps=ps)
    except (shortcuts.ShortcutError, OSError) as e:
        _print(f"ShortcutError: {e}\n", sys.stderr)
        return 2
    for line in lines:
        _print(line + "\n", out)
    for error in errors:
        _print(f"ShortcutError: {error}\n", sys.stderr)
    return 1 if errors else 0


def cmd_sandbox(cfg, path, out, sandbox):
    try:
        return sandbox(cfg, path, say=lambda line: _print(line + "\n", out))
    except (persona.PersonaError, persona.KitError, shortcuts.ShortcutError, OSError) as e:
        _print(f"SandboxError: {' '.join(str(e).split())}\n", sys.stderr)
        return 2


def cmd_persona(args, cfg, note, path, out, run_persona, pause):
    if note:
        _print(f"note: {note}\n", out)
    rc = run_persona(cfg, path, out=lambda line: _print(line + "\n", out))
    if not args.no_pause:
        try:
            pause("Press Enter to close ")
        except (EOFError, OSError, KeyboardInterrupt):
            pass
    return rc


def cmd_canonical(args, path, out):
    folder = config.canonical_dir(path)
    try:
        manifest = canonical.build(args.run, args.verdict, args.dett_events, folder, args.utc_offset)
    except (canonical.CanonicalError, OSError) as e:
        _print(f"CanonicalError: {' '.join(str(e).split())}\n", sys.stderr)
        return 2
    _print(f"wrote {folder} (capture {manifest['capture']}, UTC{manifest['utcOffset']})\n", out)
    for entry in manifest["files"]:
        _print(f"  {entry['name']}  {entry['bytes']} bytes  SHA-256 {entry['sha256']}\n", out)
    return 0


def port_number(text):
    try:
        port = int(text)
    except ValueError:
        port = 0
    if not 1024 <= port <= 65535:
        raise argparse.ArgumentTypeError("the port must be a whole number from 1024 to 65535")
    return port


def parser():
    ap = argparse.ArgumentParser(prog="python -m concentrator", description="The ecosystem concentrator (laptop-only status).")
    ap.add_argument("--version", action="version", version=f"concentrator {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="collect the status, print a summary, write status.json and status.html")
    s.add_argument("--json", action="store_true", help="print the status document as JSON")
    s.add_argument("--html", metavar="PATH",
                   help="also write the HTML page to PATH, on a local drive only: a UNC path, a network drive or a OneDrive "
                        "folder is refused")
    v = sub.add_parser("serve", help="serve the page, /status.json and /openapi.json on 127.0.0.1")
    v.add_argument("--port", type=port_number, metavar="N", help="the port (default: serve_port)")
    sub.add_parser("stop", help="stop the server this configuration started (the installer and uninstaller run it)")
    h = sub.add_parser("shortcuts", help="write or refresh the Start Menu and Startup entries")
    h.add_argument("--remove", action="store_true",
                   help="remove the entries, the generated files, the sandbox kit and exchange and the canonical folder; "
                        "keep the configuration and secrets")
    sub.add_parser("sandbox", help="write the .wsb and open the workstation's Open WebUI in Windows Sandbox (with the LBA kit if cached)")
    p = sub.add_parser("persona", help="run the Benchmark Actor persona in Windows Sandbox and print its receipts and PASS/FAIL")
    p.add_argument("--no-pause", action="store_true", help="do not wait for Enter at the end")
    c = sub.add_parser("canonical", help="build the persona's canonical folder from one capture (ecosystem#24)")
    c.add_argument("--run", required=True, metavar="DIR", help="the capture's run folder (resources.jsonl, gpu.jsonl, NITraces)")
    c.add_argument("--verdict", required=True, metavar="FILE", help="the capture's stage6-verdict.json")
    c.add_argument("--dett-events", required=True, metavar="FILE",
                   help="what the Benchmark Actor's dett-events.mjs printed for the run's NITraces .det")
    c.add_argument("--utc-offset", metavar="+HH:MM", help="the laptop clock's UTC offset during the capture (default: this PC's)")
    return ap


def main(argv=None, out=None, collect_all=collectors.collect_all, ps=shortcuts.default_ps, sandbox=persona.open_sandbox,
         run_persona=persona.run_persona, pause=input, visibility=None):
    out = out if out is not None else sys.stdout
    if hasattr(out, "reconfigure"):
        try:
            out.reconfigure(errors="replace")
        except (OSError, ValueError):
            pass
    args = parser().parse_args(argv)
    path = config.config_path()
    if args.cmd == "stop":
        return cmd_stop(path, out)
    try:
        cfg, note = config.load(path)
    except config.ConfigError as e:
        if args.cmd == "shortcuts" and args.remove:
            cfg, note = dict(config.DEFAULTS), ""
        else:
            _print(f"ConfigError: {e}\n", sys.stderr)
            return 2
    visibility = visibility or masking.Visibility()
    if args.cmd == "status":
        return cmd_status(args, cfg, note, path, out, collect_all, visibility)
    if args.cmd == "serve":
        return cmd_serve(args, cfg, note, path, out, collect_all, visibility)
    if args.cmd == "sandbox":
        return cmd_sandbox(cfg, path, out, sandbox)
    if args.cmd == "persona":
        return cmd_persona(args, cfg, note, path, out, run_persona, pause)
    if args.cmd == "canonical":
        return cmd_canonical(args, path, out)
    return cmd_shortcuts(args, cfg, note, path, out, ps)
