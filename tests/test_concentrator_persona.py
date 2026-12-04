"""The Benchmark Actor persona entry (ecosystem-control#498): the pinned kit, the generated .wsb, the key and the persona run.
Windows Sandbox, ssh, ssh-keygen and the network are fakes; nothing here opens a connection, and the only process started is a local
PowerShell, when one is installed, running the canonical summary check."""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, call, patch

from concentrator import canonical, cli, config, persona, shortcuts

PKG = Path(__file__).resolve().parent.parent / "concentrator"
WS_URL = "http://workstation.example:8080"
SERIES = "7ad1c75d" * 8
HOST_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeHostKeyForTests0000000000000000000000"


class FakeResponse(io.BytesIO):
    def __init__(self, data, url="https://objects.example/asset"):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


class InterruptedResponse(FakeResponse):
    def read(self, size):
        if self.tell():
            raise ConnectionResetError("connection lost after first chunk")
        return super().read(size)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


def entry(role, name, data):
    return {"role": role, "name": name, "url": f"https://github.com/example-owner/{role}/releases/download/v1/{name}",
            "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def make_canonical(cfg_path, text=b"dett-events.json: 4 events.\n"):
    """A built canonical folder as far as the persona reads it: the manifest and summary.txt."""
    folder = config.canonical_dir(cfg_path)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / canonical.SUMMARY).write_bytes(text)
    sha = hashlib.sha256(text).hexdigest()
    (folder / canonical.MANIFEST).write_text(json.dumps({"schema": canonical.MANIFEST_SCHEMA, "files": [
        {"name": canonical.SUMMARY, "bytes": len(text), "sha256": sha}]}), encoding="ascii")
    return folder, sha


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(os.path.realpath(tmp.name))
        self.cfg_path = self.dir / "data" / "concentrator.json"
        self.cfg_path.parent.mkdir()
        self.cfg = dict(config.DEFAULTS, workstation_owui_url=WS_URL, workstation_ollama_port=11435)
        self.blobs = {"vsix": b"vsix bytes", "openssh": b"zip bytes", "lbabus": b"exe bytes"}
        self.files = [entry(role, f"{role}.bin", data) for role, data in self.blobs.items()]
        self.manifest = self.dir / "sandbox-kit.json"
        self.manifest.write_text(json.dumps({"files": self.files}), encoding="utf-8")
        self.kit = config.sandbox_kit_dir(self.cfg_path)
        self.exchange = config.sandbox_exchange_dir(self.cfg_path)
        local = self.dir / "local"
        self.code = local / "Programs" / "Microsoft VS Code"
        (self.code / "bin").mkdir(parents=True)
        (self.code / "Code.exe").write_bytes(b"")
        (self.code / "bin" / "code.cmd").write_bytes(b"")
        self.node = self.dir / "nodejs"
        self.node.mkdir()
        (self.node / "node.exe").write_bytes(b"")
        self.env = {"LOCALAPPDATA": str(local), "ProgramFiles": str(self.dir / "pf"), "SystemRoot": str(self.dir / "win"),
                    "PATH": ""}
        self.which = lambda name, path=None: str(self.node / "node.exe")
        self.keygen_calls = []

    def opener(self, url, timeout):
        name = url.rsplit("/", 1)[1]
        return FakeResponse(self.blobs[name.split(".")[0]])

    def cache_kit(self):
        self.kit.mkdir(parents=True, exist_ok=True)
        for f in self.files:
            (self.kit / f["name"]).write_bytes(self.blobs[f["role"]])

    def keygen(self, argv, timeout):
        self.keygen_calls.append(argv)
        key = Path(argv[argv.index("-f") + 1])
        key.write_text("PRIVATE", encoding="ascii")
        key.with_name(key.name + ".pub").write_text("ssh-ed25519 AAAAlaptop ecosystem-sandbox\n", encoding="ascii")
        return 0, "", ""

    def prepare(self, fetch=False, opener=None):
        return persona.prepare(self.cfg, self.cfg_path, self.env, fetch=fetch, opener=opener or self.opener, run=self.keygen,
                               which=self.which, say=lambda line: None, manifest=self.manifest)


class TestKit(Base):
    def test_the_committed_manifest_pins_official_release_assets(self):
        files = persona.load_manifest()
        self.assertEqual({f["role"] for f in files}, persona.ROLES)
        for f in files:
            self.assertRegex(f["url"], r"^https://github\.com/[\w.-]+/[\w.-]+/releases/download/[^/]+/" + re.escape(f["name"]) + "$")

    def test_a_manifest_outside_github_releases_or_without_a_full_pin_is_refused(self):
        for change in ({"url": "https://example.com/x.exe"}, {"url": "http://github.com/o/r/releases/download/v1/x"},
                       {"sha256": "ABC"}, {"size": 0}, {"name": "..\\x"}):
            bad = [dict(self.files[0], **change)] + self.files[1:]
            self.manifest.write_text(json.dumps({"files": bad}), encoding="utf-8")
            with self.assertRaises(persona.KitError, msg=change):
                persona.load_manifest(self.manifest)

    def test_download_verifies_size_and_sha256(self):
        dest = self.dir / "vsix.bin"
        persona.download(self.files[0], dest, self.opener)
        self.assertEqual(dest.read_bytes(), self.blobs["vsix"])

    def test_a_mismatch_fails_closed_and_leaves_nothing(self):
        dest = self.dir / "vsix.bin"
        for data in (b"vsix bytez", b"vsix bytes and more", b"vsix"):
            opener = Mock(return_value=FakeResponse(data))
            with self.assertRaises(persona.KitError):
                persona.ensure_kit(self.dir, self.files[:1], opener, lambda line: None)
            opener.assert_called_once()
            self.assertEqual(list(self.dir.glob("vsix.bin*")), [])
        with self.assertRaisesRegex(persona.KitError, "https"):
            persona.download(self.files[0], dest, lambda url, timeout: FakeResponse(self.blobs["vsix"], "http://x.example/a"))

    def test_three_interrupted_downloads_stop_without_leaving_a_partial_file(self):
        f = self.files[0]
        opener = Mock(side_effect=[InterruptedResponse(b"part") for _ in range(3)])
        with patch.object(persona.time, "sleep") as sleep, self.assertRaisesRegex(persona.KitError, "connection lost"):
            persona.ensure_kit(self.kit, [f], opener, lambda line: None)
        self.assertEqual(opener.call_args_list, [call(f["url"], persona.DOWNLOAD_TIMEOUT)] * 3)
        self.assertEqual(sleep.call_args_list, [call(1), call(2)])
        self.assertEqual(list(self.kit.iterdir()), [])

    def test_read_error_then_success_publishes_only_complete_pinned_bytes(self):
        f = self.files[0]
        dest = self.kit / f["name"]
        part = dest.with_name(dest.name + ".part")
        opener = Mock(side_effect=[InterruptedResponse(b"bad"), FakeResponse(self.blobs[f["role"]])])
        with patch.object(persona.time, "sleep") as sleep:
            sleep.side_effect = lambda _: self.assertFalse(part.exists())
            self.assertTrue(persona.ensure_kit(self.kit, [f], opener, lambda line: None))
        self.assertEqual(list(self.kit.iterdir()), [dest])
        self.assertEqual(dest.read_bytes(), self.blobs[f["role"]])
        self.assertEqual(opener.call_args_list, [call(f["url"], persona.DOWNLOAD_TIMEOUT)] * 2)

    def test_permanent_http_and_certificate_errors_are_not_retried(self):
        f = self.files[0]
        cert = ssl.SSLCertVerificationError("untrusted certificate")
        cert.reason = "CERTIFICATE_VERIFY_FAILED"
        for error in (urllib.error.HTTPError(f["url"], 404, "Not Found", {}, io.BytesIO()), cert, urllib.error.URLError(cert)):
            with self.subTest(error=error):
                opener = Mock(side_effect=error)
                with patch.object(persona.time, "sleep") as sleep, self.assertRaises(persona.KitError):
                    persona.ensure_kit(self.kit, [f], opener, lambda line: None)
                opener.assert_called_once()
                sleep.assert_not_called()
                self.assertEqual(list(self.kit.iterdir()), [])

    def test_a_redirect_away_from_https_is_refused_before_it_is_followed(self):
        handler = persona.HttpsOnlyRedirect()
        req = urllib.request.Request("https://github.com/o/r/releases/download/t/OpenSSH-Win64.zip")
        fp = io.BytesIO(b"")
        with self.assertRaisesRegex(persona.KitError, "OpenSSH-Win64.zip: the download was redirected away from https"):
            handler.redirect_request(req, fp, 302, "Found", {}, "http://objects.example/a.zip")
        self.assertTrue(fp.closed)
        follow = handler.redirect_request(req, io.BytesIO(b""), 302, "Found", {}, "https://objects.example/a.zip")
        self.assertEqual(follow.full_url, "https://objects.example/a.zip")

    def test_a_cached_file_that_no_longer_matches_is_deleted_then_fetched_again(self):
        self.cache_kit()
        (self.kit / "lbabus.bin").write_bytes(b"exe bytez")
        self.assertFalse(persona.ensure_kit(self.kit, self.files, None, lambda line: None))
        self.assertFalse((self.kit / "lbabus.bin").exists())
        lines = []
        self.assertTrue(persona.ensure_kit(self.kit, self.files, self.opener, lines.append))
        self.assertEqual((self.kit / "lbabus.bin").read_bytes(), self.blobs["lbabus"])
        self.assertIn("lbabus.bin: SHA-256 " + self.files[2]["sha256"] + " verified (downloaded)", lines[-1])


class TestWsb(Base):
    def test_maps_the_kit_and_program_folders_read_only_and_only_the_exchange_read_write(self):
        self.cache_kit()
        wsb, lba, reason = self.prepare()
        self.assertTrue(lba, reason)
        text = wsb.read_text(encoding="utf-8")
        root = ET.fromstring(text)
        mapped = [(m.findtext("HostFolder"), m.findtext("SandboxFolder"), m.findtext("ReadOnly")) for m in root.iter("MappedFolder")]
        self.assertEqual(mapped, [(str(self.kit), r"C:\kit", "true"), (str(self.code), r"C:\Tools\VSCode", "true"),
                                  (str(self.node), r"C:\Tools\node", "true"), (str(self.exchange), r"C:\exchange", "false")])
        self.assertEqual((root.findtext("Networking"), root.findtext("ProtectedClient"), root.findtext("MemoryInMB")),
                         ("Default", "Enable", "4096"))
        for tag in ("vGPU", "ClipboardRedirection", "PrinterRedirection", "AudioInput", "VideoInput"):
            self.assertEqual(root.findtext(tag), "Disable", tag)
        # Edge opens the workstation's Open WebUI exactly as in v0.1.1, then the kit's logon script runs.
        v011 = ET.fromstring(shortcuts.wsb_xml(WS_URL)).findtext("LogonCommand/Command")
        self.assertEqual(root.findtext("LogonCommand/Command"), v011 + " & " + persona.LOGON)
        self.assertNotIn(str(config.secrets_dir(self.cfg_path)), text)
        self.assertEqual(sorted(p.name for p in self.kit.iterdir()),
                         sorted([f["name"] for f in self.files] + list(persona.SCRIPTS) + ["sandbox-kit.json", "authorized_key.pub"]))
        self.assertTrue(wsb.read_bytes().endswith(b"</Configuration>\r\n"))

    def mapped(self, wsb):
        return [(m.findtext("HostFolder"), m.findtext("SandboxFolder"), m.findtext("ReadOnly"))
                for m in ET.fromstring(wsb.read_text(encoding="utf-8")).iter("MappedFolder")]

    def test_persona_canonical_maps_the_canonical_folder_read_only_and_only_while_it_is_true(self):
        self.cache_kit()
        folder, _ = make_canonical(self.cfg_path)
        wsb, lba, reason = self.prepare()
        self.assertTrue(lba, reason)
        self.assertNotIn(r"C:\canonical", [m[1] for m in self.mapped(wsb)], "persona_canonical defaults to false")
        self.cfg["persona_canonical"] = True
        wsb, lba, reason = self.prepare()
        mapped = self.mapped(wsb)
        self.assertEqual(len(mapped), 5)
        self.assertEqual(mapped[-1], (str(folder), r"C:\canonical", "true"))

    def test_persona_canonical_without_a_built_folder_fails_plainly(self):
        self.cache_kit()
        self.cfg["persona_canonical"] = True
        with self.assertRaisesRegex(persona.PersonaError, "build it with python -m concentrator canonical"):
            self.prepare()
        folder, _ = make_canonical(self.cfg_path)
        (folder / canonical.MANIFEST).write_text("{}", encoding="ascii")
        with self.assertRaisesRegex(persona.PersonaError, "holds no canonical folder"):
            self.prepare()

    def test_without_the_kit_the_file_is_the_v011_one_and_nothing_is_downloaded(self):
        wsb, lba, reason = self.prepare(opener=lambda url, timeout: self.fail("downloaded"))
        self.assertFalse(lba)
        self.assertIn("not cached", reason)
        self.assertEqual(wsb.read_bytes(), shortcuts.wsb_xml(WS_URL).encode("utf-8"))
        self.assertEqual(self.keygen_calls, [])

    def test_without_vs_code_or_node_the_file_is_the_v011_one(self):
        self.cache_kit()
        self.which = lambda name, path=None: None
        wsb, lba, reason = self.prepare()
        self.assertFalse(lba)
        self.assertIn("Node.js", reason)
        self.assertEqual(wsb.read_bytes(), shortcuts.wsb_xml(WS_URL).encode("utf-8"))

    def test_a_folder_holding_the_data_or_a_profile_is_never_mapped(self):
        data = self.cfg_path.parent
        self.assertFalse(persona.mappable(self.dir, data, self.env))
        self.assertFalse(persona.mappable(Path(self.dir.anchor), data, self.env))
        self.assertFalse(persona.mappable(self.dir / "local", self.dir / "elsewhere", self.env))
        self.assertTrue(persona.mappable(self.node, data, self.env))

    def test_the_key_is_created_once_with_an_empty_passphrase_and_then_reused(self):
        self.cache_kit()
        self.prepare()
        self.prepare()
        self.assertEqual(len(self.keygen_calls), 1)
        argv = self.keygen_calls[0]
        self.assertEqual(argv[argv.index("-N") + 1], "")
        self.assertEqual(argv[argv.index("-f") + 1], str(config.secrets_dir(self.cfg_path) / persona.KEY_NAME))
        self.assertEqual((self.kit / "authorized_key.pub").read_text(encoding="ascii"), "ssh-ed25519 AAAAlaptop ecosystem-sandbox\n")

    def test_the_sandbox_scripts_name_no_host(self):
        for path in (PKG / "sandbox").iterdir():
            text = path.read_text(encoding="ascii")
            self.assertEqual(set(re.findall(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text)) - {"0.0.0.0"}, set(), path.name)
            self.assertNotIn("http", text, path.name)
        logon = (PKG / "sandbox" / "sandbox-logon.ps1").read_text(encoding="ascii")
        self.assertIn("$env:LBA_LBABUS_PATH", logon)
        self.assertIn("Get-FileHash", logon)


class TestOpenSandbox(Base):
    def test_writes_the_wsb_then_opens_it(self):
        launched = []
        persona.open_sandbox(self.cfg, self.cfg_path, self.env, launch=launched.append, processes=set, run=self.keygen,
                             which=self.which, say=lambda line: None, manifest=self.manifest)
        wsb = self.cfg_path.parent / shortcuts.WSB_NAME
        self.assertEqual(launched, [[str(Path(self.env["SystemRoot"]) / "System32" / "WindowsSandbox.exe"), str(wsb)]])
        self.assertEqual(wsb.read_bytes(), shortcuts.wsb_xml(WS_URL).encode("utf-8"))

    def test_persona_canonical_without_a_built_folder_opens_the_sandbox_without_it(self):
        self.cache_kit()
        self.cfg["persona_canonical"] = True
        launched, said = [], []
        rc = persona.open_sandbox(self.cfg, self.cfg_path, self.env, launch=launched.append, processes=set, run=self.keygen,
                                  which=self.which, say=said.append, manifest=self.manifest)
        wsb = self.cfg_path.parent / shortcuts.WSB_NAME
        self.assertEqual((rc, launched), (0, [[str(Path(self.env["SystemRoot"]) / "System32" / "WindowsSandbox.exe"), str(wsb)]]))
        sandbox_folders = [m.findtext("SandboxFolder") for m in ET.fromstring(wsb.read_text(encoding="utf-8")).iter("MappedFolder")]
        self.assertEqual(sandbox_folders, [r"C:\kit", r"C:\Tools\VSCode", r"C:\Tools\node", r"C:\exchange"])
        self.assertTrue(any(line.startswith("opening the sandbox without the canonical folder: persona_canonical is true")
                            for line in said), said)

    def test_cli_wires_the_sandbox_and_persona_commands(self):
        self.cfg_path.write_text(json.dumps({"workstation_owui_url": WS_URL}), encoding="utf-8")
        seen, paused = [], []
        from unittest.mock import patch
        with patch.dict("os.environ", {config.CONFIG_ENV: str(self.cfg_path)}):
            rc = cli.main(["sandbox"], out=io.StringIO(), sandbox=lambda cfg, path, say: seen.append(("sandbox", path)) or 0)
            self.assertEqual(rc, 0)
            fake = lambda cfg, path, out: seen.append(("persona", cfg["persona_model"])) or 1
            self.assertEqual(cli.main(["persona"], out=io.StringIO(), run_persona=fake, pause=paused.append), 1)
            self.assertEqual(cli.main(["persona", "--no-pause"], out=io.StringIO(), run_persona=fake, pause=paused.append), 1)
        self.assertEqual(seen, [("sandbox", self.cfg_path), ("persona", "qwen3:8b"), ("persona", "qwen3:8b")])
        self.assertEqual(len(paused), 1)


class TestPersonaRun(Base):
    def setUp(self):
        super().setUp()
        self.cache_kit()
        self.clock = Clock()
        self.open = False
        self.launched, self.ssh, self.lines = [], [], []
        self.probe = {"direct": {"seriesHash": SERIES, "points": 3}, "viewerSourceSha256": SERIES, "match": True}
        self.canonical_scripts = []
        self.canonical_reply = (0, "canonical: summary.txt SHA-256 x matches the manifest\n1. Run 355 is followed by a 6264 ms stall.", "")

    def launch(self, argv):
        self.launched.append(argv)
        self.open = True
        (self.exchange / "hostkey.pub").write_text(HOST_KEY + " root@sandbox\n", encoding="ascii")
        (self.exchange / "ip.txt").write_text("203.0.113.7\r\n", encoding="ascii")

    def fake_run(self, argv, timeout):
        if "ssh-keygen" in argv[0]:
            return self.keygen(argv, timeout)
        self.ssh.append(argv)
        command = argv[-1]
        if command == "exit 0":
            return 0, "", ""
        script = base64.b64decode(command.rsplit(" ", 1)[1]).decode("utf-16-le")
        if persona.SANDBOX_CANONICAL in script:
            self.canonical_scripts.append(script)
            return self.canonical_reply
        if "--self-test" in script:
            return 0, json.dumps({"toolCalls": [{"name": "get_host_capabilities", "ok": True}], "exitCode": 0}), ""
        if "--prompt" in script:
            return 0, json.dumps({"toolCalls": [{"name": "get_benchmark_series", "ok": True}], "exitCode": 0}), ""
        return (0 if self.probe["match"] else 1), json.dumps(self.probe), ""

    def persona(self, processes=None):
        return persona.run_persona(self.cfg, self.cfg_path, self.env, opener=self.opener, run=self.fake_run, launch=self.launch,
                                   processes=processes or (lambda: {"WindowsSandbox.exe"} if self.open else set()),
                                   which=self.which, clock=self.clock, sleep=self.clock.sleep, out=self.lines.append,
                                   manifest=self.manifest)

    def test_starts_the_sandbox_runs_the_persona_and_passes_on_a_matching_series(self):
        self.cache_kit()
        (self.kit / "sandbox-logon.ps1").write_bytes(b"an older script")
        self.assertEqual(self.persona(), 0)
        self.assertEqual((self.kit / "sandbox-logon.ps1").read_bytes(), (persona.SCRIPTS_DIR / "sandbox-logon.ps1").read_bytes(),
                         "with no sandbox open, a changed script is replaced")
        self.assertEqual(self.lines[-1], "RESULT: PASS")
        text = "\n".join(self.lines)
        self.assertIn("sandbox IP: 203.0.113.7", text)
        self.assertIn(f"seriesHash get_benchmark_series={SERIES} viewer={SERIES} match=True", text)
        self.assertIn('"get_host_capabilities"', text)
        self.assertIn('"get_benchmark_series"', text)
        self.assertEqual(len(self.launched), 1)
        known = self.exchange / persona.KNOWN_HOSTS
        self.assertEqual(known.read_text(encoding="ascii"), "203.0.113.7 " + HOST_KEY + "\n")
        argv = self.ssh[0]
        for option in ("StrictHostKeyChecking=yes", f'UserKnownHostsFile="{known}"', "PasswordAuthentication=no", "BatchMode=yes"):
            self.assertIn(option, argv)
        self.assertEqual(argv[argv.index("-i") + 1], str(config.secrets_dir(self.cfg_path) / persona.KEY_NAME))
        self.assertEqual(argv[-2], "WDAGUtilityAccount@203.0.113.7")
        script = base64.b64decode(self.ssh[1][-1].rsplit(" ", 1)[1]).decode("utf-16-le")
        self.assertIn(r"$env:LBA_LBABUS_PATH = 'C:\lba\bin\lbabus.exe'", script)
        self.assertIn("--model 'qwen3:8b' --ollama 'http://workstation.example:11435'", script)

    def test_a_series_mismatch_fails(self):
        self.probe = {"direct": {"seriesHash": SERIES}, "viewerSourceSha256": "0" * 64, "match": False}
        self.assertEqual(self.persona(), 1)
        self.assertIn("match=False", "\n".join(self.lines))
        self.assertEqual(self.lines[-1], "RESULT: FAIL")

    def test_without_persona_canonical_no_canonical_question_is_asked(self):
        make_canonical(self.cfg_path)
        self.assertEqual(self.persona(), 0, self.lines)
        self.assertEqual(self.canonical_scripts, [])

    def test_the_canonical_question_checks_the_summary_hash_and_prints_the_answer(self):
        self.cfg["persona_canonical"] = True
        _, sha = make_canonical(self.cfg_path)
        self.assertEqual(self.persona(), 0, self.lines)
        self.assertEqual(self.lines[-1], "RESULT: PASS")
        text = "\n".join(self.lines)
        self.assertIn(f"canonical question (summary.txt SHA-256 {sha})", text)
        self.assertIn("1. Run 355 is followed by a 6264 ms stall.", text)
        self.assertIn("canonical question exit code: 0; answered: True", text)
        script = self.canonical_scripts[0]
        self.assertIn(r"$summary = 'C:\canonical\summary.txt'", script)
        self.assertIn(f"if ($sha -ne '{sha}')", script)
        self.assertIn(f"$prompt = '{persona.CANONICAL_PROMPT}' + [char]10 + [IO.File]::ReadAllText($summary)", script)
        self.assertIn("--model 'qwen3:8b' --ollama 'http://workstation.example:11435' --prompt $prompt\nexit $LASTEXITCODE", script)
        self.assertLess(script.index("Get-FileHash"), script.index("ollamaMcpBridge.js"))

    def test_a_canonical_hash_mismatch_an_empty_answer_or_a_failed_bridge_fails(self):
        self.cfg["persona_canonical"] = True
        make_canonical(self.cfg_path)
        for reply, answered in (
                ((3, "canonical: summary.txt SHA-256 0000 differs from the manifest; close the sandbox and run again", ""), False),
                ((0, "canonical: summary.txt SHA-256 x matches the manifest\n\n", ""), False),
                ((1, "canonical: summary.txt SHA-256 x matches the manifest\nsome text", ""), True)):
            self.lines.clear()
            self.open = False
            self.canonical_reply = reply
            self.assertEqual(self.persona(), 1, reply)
            self.assertIn(f"canonical question exit code: {reply[0]}; answered: {answered}", "\n".join(self.lines))
            self.assertEqual(self.lines[-1], "RESULT: FAIL")

    @unittest.skipUnless(shutil.which("powershell") or shutil.which("pwsh"), "needs PowerShell")
    def test_the_canonical_check_exits_4_when_the_summary_is_missing_and_3_when_it_differs(self):
        summary = self.dir / "summary.txt"
        summary.write_bytes(b"the summary\n")
        sha = hashlib.sha256(b"the summary\n").hexdigest()
        script = persona.canonical_command("qwen3:8b", "http://workstation.example:11435", sha)
        check = script[:script.index("$prompt")].replace(f"{persona.SANDBOX_CANONICAL}\\{canonical.SUMMARY}", str(summary))
        ps1 = self.dir / "check.ps1"
        ps1.write_text(check, encoding="utf-8")
        clean = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}

        def run():
            done = subprocess.run([shutil.which("powershell") or shutil.which("pwsh"), "-NoProfile", "-NonInteractive",
                                   "-ExecutionPolicy", "Bypass", "-File", str(ps1)], capture_output=True, text=True, timeout=120,
                                  env=clean)
            return done.returncode, done.stdout
        self.assertEqual(run(), (0, f"canonical: summary.txt SHA-256 {sha} {persona.CANONICAL_MATCH}\n"))
        summary.write_bytes(b"another summary\n")
        rc, text = run()
        self.assertEqual(rc, 3, text)
        self.assertIn("differs from the manifest; close the sandbox and run again", text)
        summary.unlink()
        rc, text = run()
        self.assertEqual(rc, 4, text)
        self.assertIn("is missing in this sandbox; close the sandbox and run again", text)

    def test_attaching_after_the_mapped_folders_changed_fails_plainly_and_rewrites_nothing(self):
        self.prepare()
        wsb = self.cfg_path.parent / shortcuts.WSB_NAME
        before = wsb.read_bytes()
        self.cfg["persona_canonical"] = True
        make_canonical(self.cfg_path)
        self.exchange.mkdir(parents=True, exist_ok=True)
        rc = self.persona(processes=lambda: {"WindowsSandbox.exe"})
        self.assertEqual(rc, 1)
        self.assertIn("close the sandbox and run again; the folders it maps changed", "\n".join(self.lines))
        self.assertEqual(wsb.read_bytes(), before)
        self.assertEqual((self.launched, self.ssh), ([], []))

    def test_the_canonical_prompt_survives_powershell_quoting(self):
        for character in ("'", '"', "\\", "\n"):
            self.assertNotIn(character, persona.CANONICAL_PROMPT)

    def test_expired_asset_redirect_is_retried_from_original_url_then_persona_passes(self):
        f = self.files[0]
        (self.kit / f["name"]).unlink()
        expired = urllib.error.HTTPError("https://objects.example/expired", 618, "jwt:expired", {}, io.BytesIO())
        with patch.object(self, "opener", side_effect=[expired, FakeResponse(self.blobs[f["role"]])]) as opener, \
                patch.object(persona.time, "sleep") as sleep:
            self.assertEqual(self.persona(), 0, self.lines)
        self.assertTrue(expired.closed)
        self.assertEqual(opener.call_args_list, [call(f["url"], persona.DOWNLOAD_TIMEOUT)] * 2)
        sleep.assert_called_once_with(1)
        for n in (1, 2):
            self.assertRegex("\n".join(self.lines), rf"(?m)^\[\d\d:\d\d:\d\d\] kit vsix\.bin: download attempt {n}/3\b")
        self.assertEqual(self.lines[-1], "RESULT: PASS")

    def test_a_sandbox_that_is_not_ours_fails_plainly_within_90_seconds(self):
        self.assertEqual(self.persona(processes=lambda: {"WindowsSandboxRemoteSession.exe"}), 1)
        self.assertLessEqual(self.clock(), 90)
        self.assertEqual(self.launched, [])
        self.assertEqual(self.ssh, [])
        self.assertIn("a Windows Sandbox is open that this entry did not start", "\n".join(self.lines))
        self.assertEqual(self.lines[-1], "RESULT: FAIL")

    def test_our_open_sandbox_is_reused_once_its_heartbeat_moves(self):
        self.exchange.mkdir(parents=True)
        (self.exchange / "hostkey.pub").write_text(HOST_KEY, encoding="ascii")
        (self.exchange / "ip.txt").write_text("203.0.113.8", encoding="ascii")
        beat = self.exchange / "heartbeat.txt"

        def sleep(seconds):
            self.clock.t += seconds
            beat.write_text(str(self.clock.t), encoding="ascii")
        self.clock.sleep = sleep
        self.assertEqual(self.persona(processes=lambda: {"WindowsSandbox.exe"}), 0)
        self.assertEqual(self.launched, [])
        self.assertIn("using the open sandbox (heartbeat seen)", "\n".join(self.lines))

    def attach(self):
        """Our sandbox is open (its heartbeat moves) on a kit an earlier run staged; returns every path written meanwhile."""
        self.prepare()
        self.exchange.mkdir(parents=True, exist_ok=True)
        (self.exchange / "hostkey.pub").write_text(HOST_KEY, encoding="ascii")
        (self.exchange / "ip.txt").write_text("203.0.113.8", encoding="ascii")

        def sleep(seconds):
            self.clock.t += seconds
            (self.exchange / "heartbeat.txt").write_text(str(self.clock.t), encoding="ascii")
        self.clock.sleep = sleep
        written, write = [], config.write_atomic

        def recording(path, data):
            written.append(Path(path))
            return write(path, data)
        with patch.object(config, "write_atomic", recording):
            rc = self.persona(processes=lambda: {"WindowsSandbox.exe"})
        return rc, written

    def test_attaching_with_identical_kit_files_writes_none_of_them(self):
        rc, written = self.attach()
        self.assertEqual(rc, 0, self.lines)
        self.assertEqual(self.launched, [])
        self.assertEqual([p for p in written if p.parent == self.kit or p.suffix == ".wsb"], [])

    def test_attaching_with_a_changed_kit_script_fails_plainly_and_replaces_nothing(self):
        self.prepare()
        logon = self.kit / "sandbox-logon.ps1"
        logon.write_bytes(b"# the script the open sandbox started with\r\n")
        self.exchange.mkdir(parents=True, exist_ok=True)
        with patch.object(persona, "write_if_changed", wraps=persona.write_if_changed) as writes:
            rc = self.persona(processes=lambda: {"WindowsSandbox.exe"})
        self.assertEqual(rc, 1)
        self.assertIn("close the sandbox and run again; kit scripts changed (sandbox-logon.ps1)", "\n".join(self.lines))
        self.assertEqual(self.lines[-1], "RESULT: FAIL")
        self.assertEqual(logon.read_bytes(), b"# the script the open sandbox started with\r\n")
        self.assertFalse([c for c in writes.call_args_list if Path(c.args[0]).parent == self.kit])
        self.assertEqual(list(self.kit.glob("*.tmp")), [])

    def test_a_locked_target_fails_and_leaves_no_staging_file(self):
        self.cache_kit()
        (self.kit / "open-viewer.ps1").write_bytes(b"old")

        def locked(src, dst):
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        with patch("os.replace", locked):
            self.assertEqual(self.persona(), 1)
        self.assertIn("being used by another process", "\n".join(self.lines))
        self.assertEqual(self.launched, [])
        self.assertEqual([p.name for p in self.kit.iterdir() if p.name.endswith(".tmp")], [])
        self.assertEqual((self.kit / "open-viewer.ps1").read_bytes(), b"old")

    def test_a_failed_sandbox_setup_is_reported_from_its_log(self):
        def launch(argv):
            self.open = True
            (self.exchange / "logon.log").write_text("[18:00:00] ERROR: kit file x does not match its pin\n", encoding="utf-8")
        self.assertEqual(persona.run_persona(self.cfg, self.cfg_path, self.env, opener=self.opener, run=self.fake_run, launch=launch,
                                             processes=lambda: {"WindowsSandbox.exe"} if self.open else set(), which=self.which,
                                             clock=self.clock, sleep=self.clock.sleep, out=self.lines.append,
                                             manifest=self.manifest), 1)
        self.assertIn("the sandbox setup failed: kit file x does not match its pin", "\n".join(self.lines))

    def test_the_ollama_url_defaults_to_the_workstation_host_and_port(self):
        self.assertEqual(persona.persona_settings(self.cfg), ("http://workstation.example:11435", "qwen3:8b"))
        self.cfg.update(persona_ollama_url="http://other.example:9/", persona_model="m:1")
        self.assertEqual(persona.persona_settings(self.cfg), ("http://other.example:9", "m:1"))
        for bad in ({"persona_model": "x' ; calc"}, {"persona_ollama_url": "http://a.example/'x"}):
            with self.assertRaises(persona.PersonaError):
                persona.persona_settings(dict(self.cfg, **bad))


if __name__ == "__main__":
    unittest.main()
