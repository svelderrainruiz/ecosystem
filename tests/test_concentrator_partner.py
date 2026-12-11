"""labview-benchmark-actor discussion #151, K1: the concentrator installer's partner choice. Its NSIS functions run in the test
interpreter; its Windows PowerShell script runs under pwsh with a stub code.cmd and a release served from 127.0.0.1, so nothing is
installed and nothing leaves the machine. The stub is a /bin/sh script, so the script tests run only with pwsh on a POSIX host
(ecosystem#111): under Windows, cmd.exe would run its sh text as batch commands. The syntax check starts no stub and needs only pwsh."""
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from tests.guest_pwsh import PWSH, requires_pwsh
from tests.nsis_interp import Program, World, tokens

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "concentrator"
SCRIPT = PKG / "partner" / "install-lba.ps1"
TEXT = (PKG / "nsis" / "concentrator.nsi").read_text(encoding="utf-8")
PROGRAM = Program(files={"concentrator.nsi": TEXT})
PARTNER = TEXT[TEXT.index('Section /o "-Partner" SecPartner'):]
FULL = TEXT.split('Section "Install" SecFull')[1].split("SectionEnd")[0]
PLUGINS = "C:\\Users\\p\\AppData\\Local\\Temp\\nsq1.tmp"
FULL_FLAGS = {"${SecFull}": "${SF_SELECTED}", "${SecPartner}": "0"}
PARTNER_FLAGS = {"${SecFull}": "0", "${SecPartner}": "${SF_SELECTED}"}

ID = "svelderrainruiz.labview-benchmark-actor"
VERSION = "9.8.7"
NAME = f"labview-benchmark-actor-{VERSION}.vsix"
ASSET = f"/svelderrainruiz/labview-benchmark-actor/releases/download/ext-v{VERSION}/{NAME}"
BODY = bytes(range(256)) * 40 + b"a stand-in VSIX"
SHA = hashlib.sha256(BODY).hexdigest()
PROXIES = ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
KEPT = ["install-lba.ps1", "sandbox-kit.json"]
STUB = """#!/bin/sh
PATH=/usr/bin:/bin; export PATH
printf '%s\\n' "$*" >> "$CODE_LOG"
case "$1" in
  --install-extension) cp "$2" "$CODE_CAPTURE"; echo "Extension was successfully installed."; echo "a warning on stderr" >&2
    exit "${CODE_INSTALL_RC:-0}" ;;
  --list-extensions) printf '%s\\n' "$CODE_LIST"; exit "${CODE_LIST_RC:-0}" ;;
esac
exit 9
"""


class PartnerWorld(World):
    """Records section flags, checked radio buttons, extracted files and the PowerShell command; `codes` are its exit codes."""

    def __init__(self, cmdline="", codes=(), **k):
        super().__init__(cmdline, program=PROGRAM, **k)
        self.var.update({"SYSDIR": "C:\\WINDOWS\\system32", "PLUGINSDIR": PLUGINS})
        self.flags, self.checked, self.extracted, self.commands = {}, [], [], []
        self.codes = list(codes)

    def step(self, t, labels):
        op = t[0].lower()
        if op == "sectionsetflags":
            self.flags[t[1]] = t[2]
        elif op == "${nsd_check}":
            self.checked.append(t[1].lstrip("$"))
        elif op == "initpluginsdir":
            self.trace.append(t[0])
        elif op == "file":
            self.extracted.append((self.expand(t[1]).removeprefix("/oname="), t[2]))
        elif op == "nsexec::exectolog":
            self.commands.append(tokens(self.expand(t[1])))
            self.stack.append(str(self.codes.pop(0)))
        elif op == "seterrorlevel":
            self.exit_code = int(self.expand(t[1]))
        else:
            return super().step(t, labels)
        return None


def partner(cmdline, **k):
    w = PartnerWorld(cmdline, **k)
    w.run("Partner_ReadCmdline")
    return w.var["Partner"]


def install(code):
    w = PartnerWorld("/S /PARTNER", silent=True, codes=[code])
    return w, w.run("Partner_Install")


class TestPartnerChoice(unittest.TestCase):
    def test_the_switch_is_a_whole_argument_after_the_program_path(self):
        cases = [("", "0"), ("/S", "0"), ("/S /PARTNER", "1"), ("/PARTNER /S", "1"), ("/s /partner", "1"), ('/S "/PARTNER"', "1"),
                 ("/S\t/PARTNER", "1"), ("/PARTNERS", "0"), ("/PARTNER=1", "0"), ("-PARTNER", "0"), ('"/S /PARTNER"', "0")]
        for cmdline, want in cases:
            with self.subTest(cmdline=cmdline):
                self.assertEqual(partner(cmdline), want)
        # ${GetOptions} would take the apostrophe for a quote and miss the switch.
        self.assertEqual(partner("/S /PARTNER", exe="C:\\Users\\O'Brien\\Downloads\\concentrator-installer.exe"), "1")
        self.assertEqual(partner("/S /PARTNER", exe='"C:\\Users\\Ann Lee\\concentrator-installer.exe"'), "1")
        self.assertEqual(partner("/PARTNER", exe=None), "0")
        self.assertEqual(partner("setup.exe /PARTNER", exe=None), "1")

    def test_a_silent_install_installs_the_full_concentrator_unless_partner_is_given(self):
        for cmdline, flags in (("/S", FULL_FLAGS), ("", FULL_FLAGS), ("/S /PARTNER", PARTNER_FLAGS)):
            with self.subTest(cmdline=cmdline):
                w = PartnerWorld(cmdline, silent=True)
                self.assertIsNone(w.run(".onInit"))
                self.assertEqual(w.flags, flags)
        self.assertRegex(TEXT, r'(?m)^Section "Install" SecFull$')
        self.assertRegex(TEXT, r'(?m)^Section /o "-Partner" SecPartner\n  Call Partner_Install\nSectionEnd$')

    def test_the_choice_page_preselects_the_current_choice_and_applies_the_chosen_one(self):
        for cmdline, checked in (("/S", "ChoiceFull"), ("/PARTNER", "ChoicePartner")):
            with self.subTest(cmdline=cmdline):
                w = PartnerWorld(cmdline)
                w.run(".onInit")
                self.assertIsNone(w.run("Page_choice"))
                self.assertEqual((w.checked, w.stack), ([checked], []))
                self.assertIn("${NSD_CreateFirstRadioButton}", w.trace)
                self.assertEqual(w.trace[-1], "nsDialogs::Show")
        self.assertIn('"Partner: install LabVIEW Benchmark Actor into VS Code only"', TEXT)
        for cmdline, radios, flags, folder_page in (("/PARTNER", {"ChoiceFull": True}, FULL_FLAGS, None),
                                                    ("", {"ChoicePartner": True}, PARTNER_FLAGS, "abort")):
            with self.subTest(radios=radios):
                w = PartnerWorld(cmdline, radios=radios)
                w.run(".onInit")
                self.assertIsNone(w.run("Page_choice_Leave"))
                self.assertEqual(w.flags, flags)
                self.assertEqual(w.run("Page_directory_Pre"), folder_page)

    def test_the_partner_section_runs_the_script_with_windows_powershell_from_the_plugins_folder(self):
        w, result = install(0)
        self.assertEqual((result, w.exit_code), (None, 0))
        self.assertEqual(w.trace[0], "InitPluginsDir")
        self.assertEqual(w.extracted, [(PLUGINS + "\\install-lba.ps1", "${PKG}\\partner\\install-lba.ps1"),
                                       (PLUGINS + "\\sandbox-kit.json", "${PKG}\\sandbox-kit.json")])
        for _, source in w.extracted:
            self.assertTrue((PKG / source[len("${PKG}\\"):].replace("\\", "/")).is_file())
        self.assertEqual(w.commands, [["C:\\WINDOWS\\system32\\WindowsPowerShell\\v1.0\\powershell.exe", "-NoProfile", "-NonInteractive",
                                       "-InputFormat", "None", "-ExecutionPolicy", "Bypass", "-File", PLUGINS + "\\install-lba.ps1",
                                       "-Manifest", PLUGINS + "\\sandbox-kit.json"]])
        self.assertEqual(w.details[-1], "LabVIEW Benchmark Actor is installed into VS Code. Reload VS Code to use it.")

    def test_a_failure_ends_the_installer_with_the_script_exit_code(self):
        for code in range(20, 28):
            with self.subTest(code=code):
                w, result = install(code)
                self.assertEqual((result, w.exit_code), ("abort", code))
                self.assertEqual(w.details[-1], f"LabVIEW Benchmark Actor was not installed (exit code {code}). The lines above say why.")
        for code in ("error", 1, 19, 28, -1):
            with self.subTest(code=code):
                w, result = install(code)
                self.assertEqual((result, w.exit_code), ("abort", 28))
                self.assertIn(f"Windows PowerShell did not run the partner script to its end (result {code}).", w.details)

    def test_the_partner_choice_writes_only_into_the_plugins_folder(self):
        ops = {tokens(line.strip())[0] for line in PARTNER.splitlines() if line.strip() and not line.strip().startswith(";")}
        allowed = {"Section", "SectionEnd", "Function", "FunctionEnd", "Call", "Return", "StrCpy", "IntOp", "Pop", "Abort", "DetailPrint",
                   "SetErrorLevel", "SectionSetFlags", "InitPluginsDir", "File", "nsExec::ExecToLog", "nsDialogs::Create",
                   "nsDialogs::Show", "${If}", "${ElseIf}", "${Else}", "${EndIf}", "${AndIf}", "${OrIf}", "${Do}", "${Loop}", "${ExitDo}",
                   "${NSD_CreateLabel}", "${NSD_CreateFirstRadioButton}", "${NSD_CreateAdditionalRadioButton}", "${NSD_Check}",
                   "${NSD_GetState}"}
        self.assertEqual(ops - allowed, set())
        self.assertEqual(re.findall(r'(?m)^\s*File "([^"]*)"', PARTNER),
                         ["/oname=$PLUGINSDIR\\install-lba.ps1", "/oname=$PLUGINSDIR\\sandbox-kit.json"])
        self.assertNotIn("$INSTDIR", PARTNER)
        self.assertNotRegex(FULL, r"Partner|PLUGINSDIR|install-lba")

    def test_the_script_is_ascii_and_touches_no_concentrator_entry(self):
        text = SCRIPT.read_bytes().decode("ascii")
        self.assertNotRegex(text, r"(?i)HKCU|HKLM|Registry::|Startup|Start-Process|Stop-Process|-Service\b|ScheduledTask|ecosystem-status"
                                  r"|concentrator\.json|\.wsb")


def pin(**change):
    vsix = {"role": "vsix", "name": NAME, "url": "https://github.com" + ASSET, "size": len(BODY), "sha256": SHA, **change}
    other = {"role": "openssh", "name": "OpenSSH-Win64.zip", "url": "https://github.com/a/b/releases/download/c/OpenSSH-Win64.zip",
             "size": 1, "sha256": "0" * 64}
    return {"schema": "ecosystem-sandbox-kit/1", "files": [vsix, other]}


def ok(body=BODY):
    return 200, body, None, None


def status(code, reason=None):
    return code, b"", None, reason


def redirect(location, code=302):
    return code, b"", location, None


def steps(out):
    return re.findall(r"(?m)^\[\d\d:\d\d:\d\d\] (.*)$", out)


def snapshot(*folders):
    return {str(p): p.read_bytes() if p.is_file() else None for folder in folders for p in sorted(folder.rglob("*"))}


def powershell_flags():
    """The flags the installer gives Windows PowerShell, so the tests start the script as the installer does."""
    w, _ = install(0)
    command = w.commands[0]
    return command[1:command.index("-File")]


class Release(http.server.ThreadingHTTPServer):
    """The GitHub release on 127.0.0.1. Each GET takes the next answer, (status, body, location, reason); the last one repeats."""
    daemon_threads = False

    def __init__(self, answers):
        super().__init__(("127.0.0.1", 0), Asset)
        self.answers, self.paths, self.lock = list(answers), [], threading.Lock()
        self.base = "http://127.0.0.1:%d" % self.server_address[1]

    def answer(self, path):
        with self.lock:
            self.paths.append(path)
            return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def handle_error(self, request, client_address):
        pass


class Asset(http.server.BaseHTTPRequestHandler):
    timeout = 30

    def do_GET(self):
        code, body, location, reason = self.server.answer(self.path)
        self.send_response(code, reason)
        if location:
            self.send_header("Location", location.format(base=self.server.base))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(PWSH and os.name == "posix", "needs pwsh on a POSIX host: the code.cmd stub is a /bin/sh script")
class TestPartnerScript(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.plugins, self.stub, self.bin = self.tmp / "nsq1.tmp", self.tmp / "stub", self.tmp / "bin"
        self.local, self.x86, self.x64 = self.tmp / "Local AppData", self.tmp / "Program Files (x86)", self.tmp / "Program Files"
        for folder in (self.plugins, self.stub, self.bin, self.local, self.x86, self.x64):
            folder.mkdir()
        self.places = {"user": self.local / "Programs" / "Microsoft VS Code" / "bin", "system64": self.x64 / "Microsoft VS Code" / "bin",
                       "system": self.x86 / "Microsoft VS Code" / "bin", "path": self.bin}

    def serve(self, *answers):
        release = Release(answers)
        thread = threading.Thread(target=release.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()

        def stop():
            release.shutdown()
            release.server_close()
            thread.join()
        self.addCleanup(stop)
        return release

    def prepare(self, kit=None, vscode=("user",)):
        for folder in (self.plugins, self.stub):
            for p in folder.iterdir():
                p.unlink()
        for place in self.places.values():
            (place / "code.cmd").unlink(missing_ok=True)
        shutil.copyfile(SCRIPT, self.plugins / "install-lba.ps1")
        text = kit if isinstance(kit, str) else json.dumps(pin() if kit is None else kit)
        (self.plugins / "sandbox-kit.json").write_text(text, encoding="utf-8")
        for place in vscode:
            self.places[place].mkdir(parents=True, exist_ok=True)
            (self.places[place] / "code.cmd").write_text(STUB, encoding="ascii")
            (self.places[place] / "code.cmd").chmod(0o755)

    def execute(self, base, **env):
        full = {k: v for k, v in os.environ.items() if k.lower() not in PROXIES}
        full.update({"PATH": str(self.bin), "LOCALAPPDATA": str(self.local), "ProgramFiles": str(self.x86), "ProgramW6432": str(self.x64),
                     "NO_PROXY": "127.0.0.1", "CODE_LOG": str(self.stub / "code.log"), "CODE_CAPTURE": str(self.stub / "installed.vsix"),
                     "CODE_LIST": f"ms-python.python@2026.1.0\n{ID}@{VERSION}", "POWERSHELL_TELEMETRY_OPTOUT": "1",
                     "POWERSHELL_UPDATECHECK": "Off", **env})
        args = [PWSH, *powershell_flags(), "-File", str(self.plugins / "install-lba.ps1"), "-Manifest", str(self.plugins / "sandbox-kit.json"),
                "-TestDownloadBase", base]
        r = subprocess.run(args, capture_output=True, text=True, env=full, cwd=self.tmp, stdin=subprocess.DEVNULL, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def run_script(self, base, kit=None, vscode=("user",), **env):
        self.prepare(kit, vscode)
        return self.execute(base, **env)

    def calls(self):
        log = self.stub / "code.log"
        return log.read_text().splitlines() if log.exists() else []

    def kept(self):
        return sorted(p.name for p in self.plugins.iterdir())

    def test_installs_the_pinned_vsix_into_vs_code_and_changes_nothing_else(self):
        release = self.serve(ok())
        self.prepare(vscode=("user", "system64", "path"))
        before = snapshot(self.plugins, self.bin, self.local, self.x86, self.x64)
        rc, out = self.execute(release.base)
        self.assertEqual(rc, 0, out)
        lines = steps(out)
        self.assertEqual([line for line in lines if not line.startswith("code: ")], [
            f"Pinned: {NAME}, {len(BODY)} bytes, SHA-256 {SHA}",
            f"VS Code command line: {self.places['user'] / 'code.cmd'}",
            f"Downloading {release.base}{ASSET} (attempt 1 of 3)",
            "The size and SHA-256 match the pin. Installing it into VS Code",
            f"VS Code lists {ID}@{VERSION}. Reload VS Code to use it.",
            f"Deleted the download {NAME}"])
        self.assertIn("code: Extension was successfully installed.", lines)
        self.assertIn("code: a warning on stderr", lines)
        self.assertEqual(release.paths, [ASSET])
        self.assertEqual(self.calls(), [f"--install-extension {self.plugins / NAME} --force", "--list-extensions --show-versions"])
        self.assertEqual((self.stub / "installed.vsix").read_bytes(), BODY)
        self.assertEqual(snapshot(self.plugins, self.bin, self.local, self.x86, self.x64), before)

    def test_finds_vs_code_for_all_users_then_on_path(self):
        release = self.serve(ok())
        for vscode in (("system64", "system", "path"), ("system", "path"), ("path",)):
            with self.subTest(vscode=vscode):
                rc, out = self.run_script(release.base, vscode=vscode)
                self.assertEqual(rc, 0, out)
                self.assertIn(f"VS Code command line: {self.places[vscode[0]] / 'code.cmd'}", steps(out))

    def test_without_vs_code_it_stops_before_downloading(self):
        release = self.serve(ok())
        real = (PKG / "sandbox-kit.json").read_text(encoding="utf-8")
        entry = next(f for f in json.loads(real)["files"] if f["role"] == "vsix")
        for kit, name in ((None, NAME), (real, entry["name"])):
            with self.subTest(name=name):
                rc, out = self.run_script(release.base, kit=kit, vscode=())
                self.assertEqual(rc, 21, out)
                self.assertIn(f"Pinned: {name}, {entry['size'] if kit else len(BODY)} bytes", out)
                self.assertIn("ERROR: VS Code was not found", out)
                self.assertIn("Nothing was downloaded.", out)
        self.assertEqual(release.paths, [])
        self.assertEqual(self.kept(), KEPT)

    def test_follows_redirects_within_the_release_only(self):
        release = self.serve(redirect("{base}/hop"), redirect("/hop2", 307), ok())
        rc, out = self.run_script(release.base)
        self.assertEqual(rc, 0, out)
        self.assertEqual(release.paths, [ASSET, "/hop", "/hop2"])
        for answer, requests, why in ((redirect("http://localhost:9/elsewhere"), 1, "HTTP 302 redirects away from https; the redirect was refused"),
                                      (redirect("{base}/again", 301), 6, "more than 5 redirects")):
            with self.subTest(why=why):
                release = self.serve(answer)
                rc, out = self.run_script(release.base)
                self.assertEqual(rc, 22, out)
                self.assertIn(f"ERROR: The download failed: {why}", out)
                self.assertEqual(len(release.paths), requests)
                self.assertEqual((self.calls(), self.kept()), ([], KEPT))

    def test_retries_a_transient_failure_but_not_a_permanent_one(self):
        cases = [((status(503), ok()), 0, 2), ((status(403, "jwt:expired"), ok()), 0, 2), ((status(429),), 22, 3), ((status(404),), 22, 1),
                 ((status(403),), 22, 1)]
        for answers, code, requests in cases:
            with self.subTest(answers=answers[0][0], code=code):
                release = self.serve(*answers)
                rc, out = self.run_script(release.base)
                self.assertEqual(rc, code, out)
                self.assertEqual(len(release.paths), requests)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        rc, out = self.run_script(f"http://127.0.0.1:{port}")
        self.assertEqual(rc, 22, out)
        self.assertEqual(len(re.findall(r"\(attempt \d of 3\)", out)), 3)
        self.assertEqual((self.calls(), self.kept()), ([], KEPT))

    def test_a_download_that_does_not_match_its_pin_is_deleted_and_never_installed(self):
        for body, code in ((BODY[:-1], 23), (BODY + b"!", 23), (bytes(reversed(BODY)), 24)):
            with self.subTest(size=len(body), code=code):
                release = self.serve(ok(body))
                rc, out = self.run_script(release.base)
                self.assertEqual(rc, code, out)
                self.assertEqual(len(release.paths), 1)
                self.assertIn(f"Deleted the download {NAME}", steps(out))
                self.assertEqual((self.calls(), self.kept()), ([], KEPT))

    def test_an_install_or_listing_failure_has_its_own_code(self):
        release = self.serve(ok())
        cases = [({"CODE_INSTALL_RC": "1"}, 25, 1, "VS Code did not install the extension (code.cmd exit code 1)"),
                 ({"CODE_LIST": "ms-python.python@2026.1.0"}, 26, 2, f"VS Code does not list {ID}@{VERSION}"),
                 ({"CODE_LIST": f"{ID}@9.8.6"}, 26, 2, f"VS Code does not list {ID}@{VERSION}"),
                 ({"CODE_LIST_RC": "2"}, 26, 2, f"VS Code does not list {ID}@{VERSION}")]
        for env, code, calls, why in cases:
            with self.subTest(env=env):
                rc, out = self.run_script(release.base, **env)
                self.assertEqual(rc, code, out)
                self.assertIn(f"ERROR: {why}", out)
                self.assertEqual((len(self.calls()), self.kept()), (calls, KEPT))

    def test_an_invalid_pin_or_download_base_stops_before_anything_else(self):
        release = self.serve(ok())
        vsix = pin()["files"][0]
        kits = ["not json", {"files": []}, {"files": [vsix, vsix]}, pin(name="lba-9.8.7.vsix"), pin(url=vsix["url"].replace("https:", "http:")),
                pin(url=vsix["url"].replace("/" + NAME, "/other.vsix")), pin(sha256=SHA.upper()), pin(size=0)]
        for kit in kits:
            with self.subTest(kit=kit):
                rc, out = self.run_script(release.base, kit=kit)
                self.assertEqual(rc, 20, out)
        for base in (release.base.replace("127.0.0.1", "localhost"), release.base.replace("http:", "https:"), release.base + "/x"):
            with self.subTest(base=base):
                rc, out = self.run_script(base)
                self.assertEqual(rc, 20, out)
                self.assertIn("ERROR: TestDownloadBase must be http://127.0.0.1:<port>", out)
        self.assertEqual((release.paths, self.calls()), ([], []))


@requires_pwsh
class TestPartnerScriptSyntax(unittest.TestCase):
    """Parses the script with pwsh and starts no stub, so it runs on Windows too."""

    def test_uses_no_syntax_newer_than_windows_powershell_5_1(self):
        check = ("$t = $null; $e = $null; "
                 "[void][System.Management.Automation.Language.Parser]::ParseFile($env:PARTNER_SCRIPT, [ref]$t, [ref]$e); "
                 "if ($e.Count) { exit 1 }; $t | ForEach-Object { $_.Kind.ToString() } | Sort-Object -Unique")
        r = subprocess.run([PWSH, "-NoProfile", "-NonInteractive", "-Command", check], capture_output=True, text=True,
                           env={**os.environ, "PARTNER_SCRIPT": str(SCRIPT)}, stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        newer = {"QuestionQuestion", "QuestionQuestionEquals", "QuestionDot", "QuestionLBracket", "AndAnd", "OrOr", "QuestionMark"}
        self.assertEqual(set(r.stdout.split()) & newer, set())


if __name__ == "__main__":
    unittest.main()
