"""ecosystem-control#491: the concentrator's surfaces (127.0.0.1 server, OpenAPI, CORS), its entry points (.wsb, .url, .lnk), the
per-user NSIS script and the kit. PowerShell, Windows Sandbox and makensis are never started: their calls are fakes."""
import argparse
import contextlib
import hashlib
import http.client
import inspect
import io
import json
import re
import socket
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from concentrator import __version__, cli, collectors, config, kit, masking, render, server, shortcuts

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "concentrator"
NSI = PKG / "nsis" / "concentrator.nsi"
ORIGIN = "https://chat.example"
DOC = {"schema": 1, "version": __version__, "date": "2026-12-01", "time": "15:04:05", "sections": {}}
TOKEN = "0123456789abcdef0123456789abcdef"


class Out:
    def __init__(self):
        self.text = ""

    def write(self, s):
        self.text += s

    def flush(self):
        pass


class TestServer(unittest.TestCase):
    def setUp(self):
        self.collected = 0

        def collect():
            self.collected += 1
            return DOC

        self.cache = server.StatusCache(collect)
        self.srv = server.make_server(0, self.cache, [ORIGIN + "/"], TOKEN)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(5)

    def request(self, method, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, headers=headers or {})
            r = conn.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            conn.close()

    def test_binds_the_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        self.assertEqual(server.HOST, "127.0.0.1")
        self.assertNotIn("host", inspect.signature(server.make_server).parameters)
        self.assertEqual(self.srv.socket.getsockname()[0], "127.0.0.1")

    def test_page_json_and_404(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn(b'<meta http-equiv="refresh" content="60">', body)
        status, headers, body = self.request("GET", "/status.json")
        self.assertEqual((status, json.loads(body)["time"]), (200, "15:04:05"))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.request("GET", "/other")[0], 404)
        self.assertEqual(self.collected, 1)

    def test_openapi_has_the_one_operation(self):
        status, _, body = self.request("GET", "/openapi.json")
        spec = json.loads(body)
        self.assertEqual(status, 200)
        self.assertTrue(spec["openapi"].startswith("3."))
        self.assertEqual(spec["servers"], [{"url": f"http://127.0.0.1:{self.port}"}])
        ops = [(path, method, op["operationId"]) for path, item in spec["paths"].items() for method, op in item.items()]
        self.assertEqual(ops, [("/status.json", "get", "getEcosystemStatus")])
        self.assertIn("application/json", spec["paths"]["/status.json"]["get"]["responses"]["200"]["content"])

    def test_cors_only_for_the_configured_origins(self):
        _, headers, _ = self.request("GET", "/status.json", {"Origin": ORIGIN})
        self.assertEqual(headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(headers["Vary"], "Origin")
        _, headers, _ = self.request("GET", "/openapi.json", {"Origin": "https://other.example"})
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        status, headers, _ = self.request("OPTIONS", "/status.json", {"Origin": ORIGIN, "Access-Control-Request-Method": "GET"})
        self.assertEqual((status, headers["Access-Control-Allow-Origin"]), (204, ORIGIN))
        self.assertEqual(headers["Access-Control-Allow-Methods"], "GET, OPTIONS")
        self.assertEqual(self.request("OPTIONS", "/status.json", {"Origin": "https://other.example"})[0], 403)
        self.assertEqual(self.request("OPTIONS", "/status.json", {"Origin": "null"})[0], 403)

    def test_a_foreign_host_name_is_refused(self):
        self.assertEqual(self.request("GET", "/status.json", {"Host": f"localhost:{self.port}"})[0], 200)
        status, _, body = self.request("GET", "/status.json", {"Host": f"rebound.example:{self.port}"})
        self.assertEqual((status, body), (403, b"forbidden host\n"))
        self.assertEqual(self.collected, 1)

    def test_a_port_in_use_is_a_clear_refusal(self):
        err = Out()
        with patch("sys.stderr", err):
            rc = server.serve(self.port, server.StatusCache(lambda: DOC), [], Out())
        self.assertEqual(rc, 2)
        self.assertIn(f"cannot listen on 127.0.0.1:{self.port}", err.text)

    def test_only_the_token_stops_the_server(self):
        _, headers, _ = self.request("OPTIONS", "/stop", {"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
        self.assertNotIn("POST", headers["Access-Control-Allow-Methods"])
        self.assertNotIn(server.STOP_HEADER.lower(), headers["Access-Control-Allow-Headers"].lower())
        self.assertEqual(self.request("POST", "/stop")[0], 403)
        self.assertEqual(self.request("POST", "/stop", {server.STOP_HEADER: "wrong"})[0], 403)
        self.assertEqual(self.request("POST", "/status.json", {server.STOP_HEADER: TOKEN})[0], 403)
        self.assertEqual(self.request("POST", "/stop", {server.STOP_HEADER: TOKEN, "Host": f"rebound.example:{self.port}"})[0], 403)
        self.assertEqual(self.request("GET", "/status.json")[0], 200)
        self.assertEqual(self.request("POST", "/stop", {server.STOP_HEADER: TOKEN})[0], 204)
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())


class TestServerViews(unittest.TestCase):
    """`?view=public` narrows the page and the JSON; a public display cannot be widened by the query."""
    FULL = {**DOC, "note": "no configuration at a private path", "sections": {
        "handoff": {"state": "ok", "source": "o/c#372", "columns": ["Stream", "State"], "rows": [{"item": "a", "status": "b"}]},
        "billing": {"state": "ok", "period": "2026-12", "items": 1, "credits": 10, "gross": 0.4, "net": 0.0,
                    "included_credits": 300, "credits_left": 290}}}

    def start(self, display, mask=None):
        srv = server.make_server(0, server.StatusCache(lambda: self.FULL), [ORIGIN], TOKEN, display, mask)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def get(self, port, path):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", path)
            return conn.getresponse().read().decode("utf-8")
        finally:
            conn.close()

    def test_the_query_narrows_a_full_display(self):
        port = self.start("full")
        self.assertEqual(json.loads(self.get(port, "/status.json")), self.FULL)
        self.assertEqual(self.get(port, "/"), render.page(self.FULL))
        public = json.loads(self.get(port, "/status.json?view=public"))
        self.assertEqual((public["view"], public["sections"]["billing"]), ("public", {"state": "ok"}))
        self.assertNotIn("note", public)
        page = self.get(port, "/?view=public")
        self.assertEqual(page, render.page(render.public(self.FULL)))
        self.assertNotIn("credits", page)
        self.assertNotIn("o/c#372", page)
        self.assertEqual(json.loads(self.get(port, "/openapi.json"))["paths"]["/status.json"]["get"]["operationId"], "getEcosystemStatus")

    def test_the_public_query_masks_a_private_repository(self):
        def run(argv, timeout):
            if argv[2] == "repos/o/c":
                return 0, "private\n", ""
            raise collectors.ToolError("unexpected")

        aliases = {"public_aliases": {"o/c": {"name": "PROJECT_9", "abstract": "Example abstract"}}}
        for cfg in ({"handoff": {"repo": "o/c"}}, aliases):
            port = self.start("full", masking.RepoMask(cfg, masking.Visibility(run)))
            shown = self.get(port, "/status.json?view=public") + self.get(port, "/?view=public")
            self.assertNotIn("o/c", shown)
            self.assertIn("PROJECT_9" if cfg is aliases else "PRIVATE_1", shown)
            self.assertIn("o/c#372", self.get(port, "/status.json"))

    def test_a_public_display_stays_public(self):
        port = self.start("public")
        for path in ("/status.json", "/status.json?view=full"):
            self.assertEqual(json.loads(self.get(port, path)), render.public(self.FULL), path)
        for path in ("/", "/?view=full", "/index.html?view=public"):
            self.assertEqual(self.get(port, path), render.page(render.public(self.FULL)), path)


class TestStop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.state = self.dir / "status" / "server.json"

    def test_stop_ends_the_server_this_configuration_started(self):
        rcs = []
        thread = threading.Thread(target=lambda: rcs.append(server.serve(0, server.StatusCache(lambda: DOC), [], Out(), self.state)),
                                  daemon=True)
        thread.start()
        for _ in range(100):
            if self.state.exists():
                break
            time.sleep(0.05)
        port = json.loads(self.state.read_text(encoding="utf-8"))["port"]
        rc, line = server.stop(self.state)
        thread.join(5)
        self.assertEqual((rc, line, rcs), (0, f"stopped the concentrator server on 127.0.0.1:{port}", [0]))
        self.assertFalse(self.state.exists())
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1).close()

    def test_no_server_a_stale_record_and_a_foreign_token(self):
        self.assertEqual(server.stop(self.state), (0, "no concentrator server is running"))
        self.state.parent.mkdir()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            closed = s.getsockname()[1]
        self.state.write_text(json.dumps({"port": closed, "token": TOKEN}), encoding="utf-8")
        rc, line = server.stop(self.state)
        self.assertEqual(rc, 0)
        self.assertIn("removed the stale server.json", line)
        self.assertFalse(self.state.exists())
        self.state.write_text("{bad", encoding="utf-8")
        self.assertEqual(server.stop(self.state)[0], 0)
        self.assertFalse(self.state.exists())
        srv = server.make_server(0, server.StatusCache(lambda: DOC), [], TOKEN)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            self.state.write_text(json.dumps({"port": srv.server_address[1], "token": "other"}), encoding="utf-8")
            rc, line = server.stop(self.state)
            self.assertEqual((rc, thread.is_alive()), (1, True))
            self.assertIn("refused to stop (HTTP 403)", line)
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(5)

    def test_cli_stop_needs_no_valid_configuration(self):
        cfg = self.dir / "concentrator.json"
        cfg.write_text("{bad", encoding="utf-8")
        out = Out()
        with patch.dict("os.environ", {config.CONFIG_ENV: str(cfg)}):
            self.assertEqual(cli.main(["stop"], out=out), 0)
        self.assertEqual(out.text, "no concentrator server is running\n")


class TestStatusCache(unittest.TestCase):
    def test_stale_readers_get_the_last_document_while_one_refresh_runs(self):
        now = [100.0]
        written, workers = [], []
        started, release = threading.Event(), threading.Event()

        def collect():
            if written:
                workers.append(threading.current_thread())
                started.set()
                if not release.wait(5):
                    raise TimeoutError("stale reader waited for the collector")
            return {"n": now[0]}

        cache = server.StatusCache(collect, clock=lambda: now[0], on_collect=written.append)
        self.assertEqual(cache.get(), {"n": 100.0})
        now[0] = 159.9
        self.assertEqual(cache.get(), {"n": 100.0})
        self.assertFalse(started.is_set())
        now[0] = 160.0
        try:
            self.assertEqual(cache.get(), {"n": 100.0})
            self.assertTrue(started.wait(5))
            self.assertEqual(cache.get(), {"n": 100.0})
        finally:
            release.set()
        workers[0].join(5)
        self.assertEqual(cache.get(), {"n": 160.0})
        self.assertEqual((cache.collections, len(written), len(workers)), (2, 2, 1))

    def test_a_failed_write_keeps_serving(self):
        def fail(doc):
            raise OSError("disk full")
        with self.assertLogs("concentrator.server", level="WARNING") as logged:
            self.assertEqual(server.StatusCache(lambda: DOC, on_collect=fail).get(), DOC)
        self.assertIn("disk full", logged.output[0])

    def test_failed_background_refresh_retains_document_until_next_attempt(self):
        now = [0]
        started = threading.Event()
        workers = []

        def collect():
            if now[0]:
                workers.append(threading.current_thread())
                started.set()
                if now[0] == 60:
                    raise OSError("offline")
            return {"n": now[0]}

        cache = server.StatusCache(collect, clock=lambda: now[0])
        self.assertEqual(cache.get(), {"n": 0})
        now[0] = 60
        with self.assertLogs("concentrator.server", level="WARNING") as logged:
            self.assertEqual(cache.get(), {"n": 0})
            self.assertTrue(started.wait(5))
            workers[0].join(5)
        self.assertIn("offline", logged.output[0])
        now[0] = 119
        self.assertEqual(cache.get(), {"n": 0})
        self.assertEqual(len(workers), 1)
        started.clear()
        now[0] = 120
        self.assertEqual(cache.get(), {"n": 0})
        self.assertTrue(started.wait(5))
        workers[-1].join(5)
        self.assertEqual(cache.get(), {"n": 120})


WS_URL = "http://workstation.example:8080"


class TestWsb(unittest.TestCase):
    def test_matches_the_validated_sandbox_configuration(self):
        text = shortcuts.wsb_xml(WS_URL)
        self.assertEqual(text, (
            "<Configuration>\n"
            "  <Networking>Default</Networking>\n"
            "  <vGPU>Disable</vGPU>\n"
            "  <ClipboardRedirection>Disable</ClipboardRedirection>\n"
            "  <PrinterRedirection>Disable</PrinterRedirection>\n"
            "  <AudioInput>Disable</AudioInput>\n"
            "  <VideoInput>Disable</VideoInput>\n"
            "  <ProtectedClient>Enable</ProtectedClient>\n"
            "  <MemoryInMB>4096</MemoryInMB>\n"
            "  <LogonCommand>\n"
            '    <Command>cmd.exe /c start "" "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" --no-first-run '
            "http://workstation.example:8080/</Command>\n"
            "  </LogonCommand>\n"
            "</Configuration>\r\n"))

    def test_xml_content(self):
        root = ET.fromstring(shortcuts.wsb_xml(WS_URL + "/app"))
        self.assertEqual(root.tag, "Configuration")
        self.assertIsNone(root.find("MappedFolders"))
        self.assertEqual(root.findtext("Networking"), "Default")
        for tag in ("vGPU", "ClipboardRedirection", "PrinterRedirection", "AudioInput", "VideoInput"):
            self.assertEqual(root.findtext(tag), "Disable", tag)
        self.assertEqual((root.findtext("ProtectedClient"), root.findtext("MemoryInMB")), ("Enable", "4096"))
        self.assertTrue(root.findtext("LogonCommand/Command").endswith("--no-first-run http://workstation.example:8080/app"))
        self.assertEqual(len(root), 9)

    def test_unsafe_urls_are_refused(self):
        for url in ("", "file:///c:/x", "http://a.example/x?y=1&z", 'http://a.example/" & calc', "http://a.example/<x>",
                    "javascript:alert(1)", "http://a.example/%x^y", None):
            with self.assertRaises(shortcuts.ShortcutError):
                shortcuts.wsb_xml(url)


class FakePs:
    def __init__(self, rc=0, write=True):
        self.rc, self.write, self.calls = rc, write, []

    def __call__(self, env, values):
        self.calls.append(values)
        if self.write:
            Path(values["ECO_LNK_PATH"]).write_bytes(b"lnk")
        return self.rc, "" if self.rc == 0 else "Exception calling CreateShortcut"


class TestShortcuts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cfg_path = self.dir / "data" / "concentrator.json"
        self.cfg_path.parent.mkdir()
        self.cfg_path.write_text("{}", encoding="utf-8")
        self.menu, self.startup = self.dir / "menu" / "Ecosystem", self.dir / "startup"
        self.env = {shortcuts.START_MENU_ENV: str(self.menu), shortcuts.STARTUP_ENV: str(self.startup), "SystemRoot": "C:\\Windows"}
        self.cfg = dict(config.DEFAULTS, serve_port=8799, thirdparty_owui_url="https://chat.example",
                        workstation_owui_url=WS_URL)

    def test_writes_every_entry_point(self):
        ps = FakePs()
        lines, errors = shortcuts.refresh(self.cfg, self.cfg_path, self.env, ps)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(p.name for p in self.menu.iterdir()),
                         ["Benchmark Actor Persona (Sandbox).lnk", "Ecosystem Status.url", "Laptop Open WebUI.url",
                          "Workstation Open WebUI (Sandbox).lnk"])
        self.assertEqual((self.menu / "Ecosystem Status.url").read_bytes(), b"[InternetShortcut]\r\nURL=http://127.0.0.1:8799/\r\n")
        self.assertEqual((self.menu / "Laptop Open WebUI.url").read_bytes(), b"[InternetShortcut]\r\nURL=https://chat.example\r\n")
        wsb = self.cfg_path.parent / "workstation-owui.wsb"
        self.assertEqual(wsb.read_bytes(), shortcuts.wsb_xml(WS_URL).encode("utf-8"))
        self.assertEqual([p.name for p in self.startup.iterdir()], ["Ecosystem Concentrator.lnk"])
        sandbox, persona, login = ps.calls
        # The sandbox entry rewrites the .wsb when it runs (hidden); the persona entry runs in a visible console.
        self.assertEqual((sandbox["ECO_LNK_ARGS"], sandbox["ECO_LNK_STYLE"]), ("-m concentrator sandbox", "7"))
        self.assertEqual(Path(sandbox["ECO_LNK_TARGET"]), shortcuts.pythonw())
        self.assertEqual((persona["ECO_LNK_ARGS"], persona["ECO_LNK_STYLE"]), ("-m concentrator persona", "1"))
        self.assertEqual(Path(persona["ECO_LNK_TARGET"]), shortcuts.python_console())
        self.assertNotEqual(Path(persona["ECO_LNK_TARGET"]).name.lower(), "pythonw.exe")
        self.assertEqual(login["ECO_LNK_ARGS"], "-m concentrator serve")
        for call in ps.calls:
            self.assertEqual(call["ECO_LNK_DIR"], str(PKG.parent))
            self.assertIn("python", Path(call["ECO_LNK_TARGET"]).name.lower())
        self.assertEqual(len(lines), 6)

    def test_the_start_menu_names_are_the_agreed_ones(self):
        self.assertEqual(shortcuts.START_MENU_ENTRIES, ("Workstation Open WebUI (Sandbox)", "Laptop Open WebUI", "Ecosystem Status",
                                                        "Benchmark Actor Persona (Sandbox)"))
        shortcuts.refresh(self.cfg, self.cfg_path, self.env, FakePs())
        self.assertEqual({p.stem: p.suffix for p in self.menu.iterdir()},
                         {"Workstation Open WebUI (Sandbox)": ".lnk", "Laptop Open WebUI": ".url", "Ecosystem Status": ".url",
                          "Benchmark Actor Persona (Sandbox)": ".lnk"})
        nsi = NSI.read_text(encoding="utf-8")
        for name in (shortcuts.SANDBOX_NAME, shortcuts.LAPTOP_NAME, shortcuts.STATUS_NAME, shortcuts.PERSONA_NAME):
            self.assertIn(f'Delete "$SMPROGRAMS\\Ecosystem\\{name}"', nsi)

    def test_entries_without_a_setting_are_removed(self):
        shortcuts.refresh(self.cfg, self.cfg_path, self.env, FakePs())
        self.cfg.update(thirdparty_owui_url="", workstation_owui_url="http://a.example/?x=1")
        lines, errors = shortcuts.refresh(self.cfg, self.cfg_path, self.env, FakePs())
        self.assertEqual(errors, [])
        self.assertEqual([p.name for p in self.menu.iterdir()], ["Ecosystem Status.url"])
        self.assertFalse((self.cfg_path.parent / "workstation-owui.wsb").exists())
        self.assertTrue(any(line.startswith("skipped Laptop Open WebUI") for line in lines))

    def test_a_powershell_failure_is_reported_and_the_rest_is_written(self):
        lines, errors = shortcuts.refresh(self.cfg, self.cfg_path, self.env, FakePs(rc=1, write=False))
        self.assertEqual(len(errors), 3)
        self.assertIn("PowerShell exit 1", errors[0])
        self.assertTrue((self.menu / "Ecosystem Status.url").is_file())

    def test_remove_keeps_the_configuration(self):
        shortcuts.refresh(self.cfg, self.cfg_path, self.env, FakePs())
        status = config.status_dir(self.cfg_path)
        status.mkdir()
        (status / "status.json").write_text("{}", encoding="utf-8")
        (status / "status.html").write_text("", encoding="utf-8")
        (status / "server.json").write_text("{}", encoding="utf-8")
        leftovers = [folder / ".concentrator-k1ll3d.tmp" for folder in (status, self.menu, self.cfg_path.parent)]
        for path in leftovers:
            path.write_text("half", encoding="utf-8")
        canonical_dir = config.canonical_dir(self.cfg_path)
        for folder in (config.sandbox_kit_dir(self.cfg_path), config.sandbox_exchange_dir(self.cfg_path), config.secrets_dir(self.cfg_path),
                       canonical_dir, canonical_dir.with_name("canonical.new")):
            folder.mkdir()
            (folder / "file").write_text("x", encoding="utf-8")
        canonical_dir.with_name("canonical.lock").write_bytes(b"")
        done = shortcuts.remove(self.cfg_path, self.env)
        self.assertEqual(len([d for d in done if d.startswith("removed")]), 19)
        self.assertTrue(all(f"removed {path}" in done for path in leftovers))
        self.assertFalse(self.menu.exists())
        self.assertEqual(list(self.startup.iterdir()), [])
        # The kit cache, the exchange, the canonical folder and its build lock go; the configuration and the sandbox key stay.
        self.assertEqual(sorted(p.name for p in self.cfg_path.parent.iterdir()), ["concentrator.json", "secrets"])
        self.assertTrue((config.secrets_dir(self.cfg_path) / "file").is_file())

    def test_remove_takes_only_the_concentrators_own_staging_files(self):
        status = config.status_dir(self.cfg_path)
        status.mkdir(parents=True)
        names = [".concentrator-x.tmp", "other.tmp", ".concentrator-x.txt", "concentrator-x.tmp"]
        for name in names:
            (status / name).write_text("x", encoding="utf-8")
        shortcuts.remove(self.cfg_path, self.env)
        self.assertEqual(sorted(p.name for p in status.iterdir()), sorted(names[1:]))

    def test_default_folders_are_the_users_own(self):
        start = Path("/a", "Microsoft", "Windows", "Start Menu", "Programs")
        self.assertEqual(shortcuts.start_menu_dir({"APPDATA": "/a"}), start / "Ecosystem")
        self.assertEqual(shortcuts.startup_dir({"APPDATA": "/a"}), start / "Startup")
        with self.assertRaises(shortcuts.ShortcutError):
            shortcuts.startup_dir({})
        source = (PKG / "shortcuts.py").read_text(encoding="utf-8")
        for word in ("schtasks", "ScheduledTask", "HKLM", "RunAs", "ProgramData", "CommonStartMenu"):
            self.assertNotIn(word, source)

    def test_cli_shortcuts_reports_a_failure_with_exit_1(self):
        with patch.dict("os.environ", {config.CONFIG_ENV: str(self.cfg_path), **self.env}), \
                patch("sys.stderr", Out()) as err:
            rc = cli.main(["shortcuts"], out=Out(), ps=FakePs(rc=1, write=False))
            self.assertEqual(rc, 1)
            self.assertIn("ShortcutError", err.text)
            self.assertEqual(cli.main(["shortcuts", "--remove"], out=Out()), 0)
        self.assertFalse(self.menu.exists())


class TestNsis(unittest.TestCase):
    def setUp(self):
        self.text = NSI.read_text(encoding="utf-8")

    def test_installs_every_runtime_file_per_user(self):
        files = set(re.findall(r'^\s*File "\$\{PKG\}\\([^"]+)"', self.text, re.M))
        runtime = {p.name for p in PKG.glob("*.py") if p.name != "kit.py"}
        scripts = {f"sandbox\\{p.name}" for p in (PKG / "sandbox").iterdir()}
        self.assertEqual(files, runtime | scripts | {"concentrator.example.json", "sandbox-kit.json", "README.md"})
        self.assertTrue(all((PKG / f.replace("\\", "/")).is_file() for f in files))
        self.assertIn("RequestExecutionLevel user", self.text)
        self.assertIn(r'InstallDir "$LOCALAPPDATA\Programs\EcosystemConcentrator"', self.text)
        self.assertNotIn("HKLM", self.text)
        self.assertIn(f'!define VERSION "{__version__}"', self.text)

    def test_runs_shortcuts_and_keeps_the_configuration(self):
        self.assertIn('ecosystem-status.cmd" shortcuts"', self.text)
        self.assertIn('ecosystem-status.cmd" shortcuts --remove"', self.text)
        self.assertIn('DeleteRegKey HKCU "${UNINST_KEY}"', self.text)
        self.assertNotIn("concentrator.json", self.text)
        self.assertNotRegex(self.text, r"(Delete|RMDir)[^\n]*secrets")
        removed = re.findall(r'RMDir /r "\$LOCALAPPDATA\\Ecosystem([^"]*)"', self.text)
        self.assertEqual(removed, ["\\sandbox-kit", "\\sandbox-exchange", "\\canonical"])
        self.assertIn('Delete "$LOCALAPPDATA\\Ecosystem\\canonical.lock"', self.text)
        staging = re.findall(r'Delete "([^"]*)\\\.concentrator-\*\.tmp"', self.text)
        self.assertEqual(staging, ["$SMPROGRAMS\\Ecosystem", "$LOCALAPPDATA\\Ecosystem", "$LOCALAPPDATA\\Ecosystem\\status"])

    def test_stops_the_server_before_its_files_change(self):
        install, uninstall = self.text.split('Section "Install"')[1].split('Section "Uninstall"')
        stop = 'ecosystem-status.cmd" stop"'
        self.assertLess(install.index(stop), install.index('RMDir /r "$INSTDIR\\concentrator"'))
        self.assertLess(uninstall.index(stop), uninstall.index("shortcuts --remove"))
        self.assertIn('Delete "$LOCALAPPDATA\\Ecosystem\\status\\server.json"', uninstall)

    def test_the_uninstall_entry_is_written_once_the_install_is_done(self):
        install = self.text.split('Section "Install"')[1].split("SectionEnd")[0]
        version = install.index('"DisplayVersion" "${VERSION}"')
        self.assertLess(install.index('ecosystem-status.cmd" shortcuts"'), version)
        self.assertLess(install.index('WriteUninstaller "$INSTDIR\\uninstall.exe"'), version)
        self.assertLess(version, install.index("ExecShell"))

    def test_a_test_install_never_starts_the_real_startup_entry(self):
        install = self.text.split('Section "Install"')[1].split("SectionEnd")[0]
        start = install[install.index(f"ReadEnvStr $1 {shortcuts.STARTUP_ENV}"):]
        self.assertRegex(start, r'^ReadEnvStr \$1 \w+\s+\$\{If\} \$1 == ""\s+\$\{AndIf\} \$\{FileExists\} "\$SMSTARTUP\\Ecosystem Concentrator\.lnk"'
                                r'\s+ExecShell "open" "\$SMSTARTUP\\Ecosystem Concentrator\.lnk"\s+\$\{EndIf\}')
        self.assertEqual(install.count("ExecShell"), 1)

    def test_the_launcher_sets_pythonpath_to_its_folder(self):
        cmd = (PKG / "nsis" / "ecosystem-status.cmd").read_text(encoding="utf-8")
        self.assertIn('set "PYTHONPATH=%~dp0."', cmd)
        self.assertIn("python -m concentrator %*", cmd)


PINS = {"compile": {"defines": {"B": "2", "A": "1"}, "script_commands": ["Unicode true", "SetDateSave off"], "flags": ["-V2"]}}
HEAD = "0123456789ab" + "c" * 28


class TestKit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def git(self, dirty=""):
        def run(argv, cwd):
            return dirty if argv[1] == "status" else HEAD + "\n"
        return run

    @staticmethod
    def builder(repo, out):
        Path(out).write_bytes(b"MZ installer")

    def test_compile_command_uses_the_pins(self):
        cmd = kit.compile_command("makensis", PINS, Path("c.nsi"), "o.exe", "0.1.0")
        self.assertEqual(cmd, ["makensis", "-V2", "-DA=1", "-DB=2", "-DOUTFILE=o.exe", "-DVERSION=0.1.0", "-XUnicode true",
                               "-XSetDateSave off", "c.nsi"])
        with self.assertRaises(kit.KitError):
            kit.compile_command("makensis", PINS, Path("c.nsi"), "o.exe", "__DATE__")

    def test_build_writes_the_exe_and_its_sha256sums(self):
        out = kit.make_kit(self.base / "kit-concentrator" / HEAD[:12], self.base, f"concentrator-v{__version__}",
                           self.builder, self.git())
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["SHA256SUMS", "concentrator-installer.exe"])
        digest = hashlib.sha256(b"MZ installer").hexdigest()
        self.assertEqual((out / "SHA256SUMS").read_bytes(), f"{digest}  concentrator-installer.exe\n".encode())
        kit.verify(out)
        (out / "concentrator-installer.exe").write_bytes(b"MZ changed")
        with self.assertRaises(kit.KitError):
            kit.verify(out)

    def test_the_command_line_builds_only_the_checkout_that_holds_the_code(self):
        # With the old default, Path("."), the clean check, the commit and the builder record the temporary folder three times.
        seen = []

        def git(argv, cwd):
            seen.append(Path(cwd))
            return "" if argv[1] == "status" else HEAD + "\n"

        def builder(repo, out):
            seen.append(Path(repo))
            Path(out).write_bytes(b"MZ installer")

        with tempfile.TemporaryDirectory() as d, contextlib.chdir(d), contextlib.redirect_stdout(io.StringIO()):
            with patch.object(kit, "checked_run", git), patch.object(kit, "build_installer", builder):
                self.assertEqual(kit.main(["build", "--out", str(Path(d) / HEAD[:12])]), 0)
            self.assertEqual({p.name for p in (Path(d) / HEAD[:12]).iterdir()}, {"SHA256SUMS", "concentrator-installer.exe"})
        self.assertEqual(seen, [kit.REPO, kit.REPO, kit.REPO],
                         "the clean check, the commit and the builder must all be given the checkout that holds the code")
        self.assertEqual(kit.REPO, Path(kit.__file__).resolve().parents[1])

    def test_a_repo_option_is_refused(self):
        # With a --repo argument back on the parser, this command line is accepted and no SystemExit is raised.
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as refused:
            kit.main(["build", "--out", str(self.base / "other"), "--repo", str(self.base)])
        self.assertEqual(refused.exception.code, 2)
        self.assertIn("--repo", err.getvalue())

    def test_the_compile_runs_makensis_with_noconfig_once(self):
        # The pinned flags carry -NOCONFIG (ecosystem#166). A second -NOCONFIG inserted by the kit makes the count 2; dropped from
        # the pins, it is missing.
        calls = []
        with patch.object(kit.build, "fetch_nsis", lambda pins, folder, per_machine=True: "makensis"), \
                patch.object(kit.build, "download_dir", lambda: self.base), \
                patch.object(kit, "checked_run", lambda argv, cwd: calls.append((argv, cwd))):
            kit.build_installer(kit.REPO, self.base / "out.exe")
        argv = calls[0][0]
        self.assertEqual(argv[0], "makensis")
        self.assertEqual(argv.count("-NOCONFIG"), 1, "no nsisconf.nsh from outside the checkout")
        self.assertLess(argv.index("-NOCONFIG"), min(i for i, a in enumerate(argv) if a.startswith(("-D", "-X"))))
        self.assertEqual(Path(calls[0][1]), kit.REPO / "concentrator" / "nsis")

    def test_refusals(self):
        good = self.base / HEAD[:12]
        cases = [(good, None, self.git(" M x")), (self.base / "000000000000", None, self.git()), (good, "v0.1.0", self.git()),
                 (good, "concentrator-v9.9.9", self.git())]
        for out, tag, git in cases:
            with self.assertRaises(kit.KitError):
                kit.make_kit(out, self.base, tag, self.builder, git)
        good.mkdir()
        (good / "x").write_text("", encoding="utf-8")
        with self.assertRaises(kit.KitError):
            kit.make_kit(good, self.base, None, self.builder, self.git())
        with self.assertRaises(kit.KitError):
            kit.verify(good)

    def snapshot_kit(self):
        out = kit.make_kit(self.base / "kit-concentrator" / HEAD[:12], self.base, None, self.builder, self.git())
        installer = (out / "SHA256SUMS").read_bytes()
        snapshot = b'{"schema": "ecosystem-requirements@1"}\n'
        line = f"{hashlib.sha256(snapshot).hexdigest()}  ecosystem-requirements.json\n".encode()
        (out / "SHA256SUMS").write_bytes(installer + line)
        return out, installer, snapshot, line

    def test_verify_accepts_the_release_snapshot_line_with_or_without_its_file(self):
        out, _, snapshot, _ = self.snapshot_kit()
        kit.verify(out)
        (out / "ecosystem-requirements.json").write_bytes(snapshot)
        kit.verify(out)

    def test_verify_refuses_any_other_extra_line_or_file(self):
        out, installer, snapshot, line = self.snapshot_kit()
        refusals = [(installer + line, b"changed", "SHA256SUMS does not match ecosystem-requirements.json"),
                    (installer + line + b"0" * 64 + b"  notes.txt\n", snapshot, "may list only"),
                    (installer + line + line, snapshot, "may list only"),
                    (installer, snapshot, "does not list ecosystem-requirements.json")]
        for sums, content, message in refusals:
            with self.subTest(message=message):
                (out / "SHA256SUMS").write_bytes(sums)
                (out / "ecosystem-requirements.json").write_bytes(content)
                with self.assertRaisesRegex(kit.KitError, message):
                    kit.verify(out)
        (out / "SHA256SUMS").write_bytes(installer + line)
        (out / "ecosystem-requirements.json").write_bytes(snapshot)
        (out / "notes.txt").write_bytes(b"")
        with self.assertRaisesRegex(kit.KitError, "kit must contain exactly"):
            kit.verify(out)


class TestPortArgument(unittest.TestCase):
    def test_serve_port_is_checked(self):
        self.assertEqual(cli.port_number("8765"), 8765)
        for bad in ("80", "70000", "x"):
            with self.assertRaises(argparse.ArgumentTypeError):
                cli.port_number(bad)


if __name__ == "__main__":
    unittest.main()
