"""OPBUILD-2 (#243): the VS Code build task and tools/build-windows.ps1. The real script runs under pwsh with stub git and python
on a PATH that holds only the stubs, so no real clone, build or network call happens, and no gh is there to sign in with: the build
uses only this public repository (ecosystem#36). The stubs are extensionless /bin/sh scripts, so the script tests run only with
pwsh on a POSIX host: on Windows, pwsh would hand each stub to the "Pick an app" dialog (ecosystem#111). The tasks.json and guide
checks always run."""
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "build-windows.ps1"
TASKS = ROOT / ".vscode" / "tasks.json"
GUIDE = ROOT / "installer" / "BUILD-WINDOWS.md"
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"
PWSH = shutil.which("pwsh")
HEAD = "0123456789abcdef0123456789abcdef01234567"
OTHER = "fedcba9876543210fedcba9876543210fedcba98"
URL = "https://github.com/svelderrainruiz/ecosystem.git"
PAYLOAD = "Stand-in runner payload for a UI test build."
SUMS_LINE = "abcd0123" * 8 + "  installer.exe"
REPORT_LINE = ("Report your run: https://github.com/svelderrainruiz/ecosystem/issues/new"
               f"?template=installer-test-run.yml&built-from={HEAD[:12]}&installer-sha256=" + "abcd0123" * 8)

STUB_HEAD = "#!/bin/sh\nPATH=/usr/bin:/bin; export PATH\nprintf '%s|%s|%s\\n' \"$(basename \"$0\")\" \"$PWD\" \"$*\" >> \"$STUB_LOG\"\n"
STUBS = {
    "gh": STUB_HEAD + 'exit 9\n',
    "git": STUB_HEAD + """echo "GIT_TERMINAL_PROMPT=$GIT_TERMINAL_PROMPT" >> "$STUB_LOG"
for a; do last=$a; done
dir=$PWD
while [ $# -gt 0 ]; do case "$1" in -C) dir=$2; shift 2 ;; -c) shift 2 ;; *) break ;; esac; done
not_git() { echo "fatal: not a git repository (or any of the parent directories): .git" >&2; exit 128; }
case "$1" in
  clone) mkdir -p "$last"; exit "${STUB_CLONE_RC:-0}" ;;
  remote) [ -n "$STUB_NOT_GIT" ] && not_git
    [ -n "$STUB_NO_ORIGIN" ] && { echo "error: No such remote 'origin'" >&2; exit 2; }
    echo "${STUB_ORIGIN-@URL@}"; exit 0 ;;
  fetch) echo "From https://github.com/svelderrainruiz/ecosystem" >&2; exit "${STUB_FETCH_RC:-0}" ;;
  checkout) exit "${STUB_CHECKOUT_RC:-0}" ;;
  rev-parse)
    [ "$2" = --show-toplevel ] && { [ -n "$STUB_NOT_GIT" ] && not_git; echo "${STUB_TOPLEVEL:-$dir}"; exit 0; }
    [ "$2" = HEAD ] && { echo "@HEAD@"; exit 0; }
    for k in ${STUB_COMMITS-@HEAD@}; do [ "$4" = "$k^{commit}" ] && { echo "$k"; exit 0; }; done
    for t in $STUB_TAGS; do [ "$4" = "refs/tags/$t^{commit}" ] && { echo "${STUB_TAG_COMMIT:-@HEAD@}"; exit 0; }; done
    for b in ${STUB_BRANCHES-main}; do [ "$4" = "refs/remotes/origin/$b^{commit}" ] && { echo "@HEAD@"; exit 0; }; done
    exit 1 ;;
esac
exit 9
""".replace("@HEAD@", HEAD).replace("@URL@", URL),
    "python": STUB_HEAD + """echo "PYTHONDONTWRITEBYTECODE=$PYTHONDONTWRITEBYTECODE" >> "$STUB_LOG"
case "$2 $3" in
  "installer.build check") exit "${STUB_CHECK_RC:-0}" ;;
  "installer.guest.vmkit build") mkdir -p "$5"; printf '%%s\\n' "%s" > "$5/SHA256SUMS"; cp "$7" "$STUB_LOG.payload"; echo OK
     exit "${STUB_BUILD_RC:-0}" ;;
  "installer.guest.vmkit verify") echo OK; exit "${STUB_VERIFY_RC:-0}" ;;
esac
exit 9
""" % SUMS_LINE,
}


@unittest.skipUnless(PWSH and os.name == "posix", "needs pwsh on a POSIX host: the stubs are /bin/sh scripts")
class BuildScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.work = self.tmp / "work"
        self.log = self.tmp / "calls.log"
        self.src = self.work / "src"
        self.kit = self.work / "kit" / HEAD[:12]

    def run_script(self, ref="main", stubs=("git", "python"), request=None, flag="-Ref", **rcs):
        for old in self.bin.iterdir():
            old.unlink()
        for name in stubs:
            path = self.bin / name
            path.write_text(STUBS[name], encoding="ascii")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        env = {**os.environ, "PATH": str(self.bin), "STUB_LOG": str(self.log)}
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        env.update({k: str(v) for k, v in rcs.items()})
        args = [PWSH, "-NoProfile", "-NonInteractive", "-File", str(SCRIPT), flag, ref, "-Work", str(self.work)]
        if request is not None:
            args += ["-Request", str(request)]
        r = subprocess.run(args, capture_output=True, text=True, env=env, cwd=self.tmp, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def calls(self):
        if not self.log.exists():
            return []
        return [line.split("|") for line in self.log.read_text().splitlines() if "|" in line]

    def commands(self):
        return [f"{name} {args}" for name, _, args in self.calls()]

    def test_fresh_build_clones_this_public_repository_without_credentials(self):
        rc, out = self.run_script()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.commands(), [
            f"git -c credential.helper= clone --quiet {URL} {self.src}",
            f"git -C {self.src} rev-parse --show-toplevel",
            f"git -C {self.src} remote get-url origin",
            f"git -C {self.src} -c credential.helper= fetch --prune --prune-tags --tags origin",
            f"git -C {self.src} rev-parse --verify --quiet refs/tags/main^{{commit}}",
            f"git -C {self.src} rev-parse --verify --quiet refs/remotes/origin/main^{{commit}}",
            f"git -C {self.src} checkout --quiet --detach {HEAD}",
            f"git -C {self.src} rev-parse HEAD",
            "python -m installer.build check",
            f"python -m installer.guest.vmkit build --out {self.kit} --payload {self.work / 'stand-in-payload.txt'}",
            f"python -m installer.guest.vmkit verify {self.kit}",
        ])
        self.assertEqual({cwd for name, cwd, _ in self.calls() if name == "python"}, {str(self.src)})
        self.assertNotIn("PYTHONDONTWRITEBYTECODE=\n", self.log.read_text())
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", self.log.read_text())
        self.assertNotIn("GIT_TERMINAL_PROMPT=\n", self.log.read_text())
        self.assertIn("GIT_TERMINAL_PROMPT=0", self.log.read_text())
        self.assertEqual(Path(str(self.log) + ".payload").read_text().strip(), PAYLOAD)
        self.assertIn(f"KIT OK {self.kit}", out)
        self.assertIn(f"Commit: {HEAD} (main)", out)
        lines = out.splitlines()
        self.assertEqual(lines[lines.index(f"installer.exe line of SHA256SUMS: {SUMS_LINE}") + 1], REPORT_LINE)
        self.assertEqual(out.count("Report your run:"), 1)
        self.assertIn("installer.exe was not started", out)

    def test_report_link_encodes_request_issue(self):
        rc, out = self.run_script(request=261)
        self.assertEqual(rc, 0, out)
        self.assertIn(REPORT_LINE + "&request=%23261", out.splitlines())

    def test_no_report_link_without_one_valid_installer_checksum(self):
        self.kit.mkdir(parents=True)
        for case, sums in [
            ("no installer", "f" * 64 + "  VM-TEST.md"),
            ("two installers", SUMS_LINE + "\n" + SUMS_LINE),
            ("non-hex hash", "g" * 64 + "  installer.exe"),
            ("short hash", "a" * 63 + "  installer.exe"),
            ("uppercase hash", "A" * 64 + "  installer.exe"),
            ("binary marker", "f" * 64 + " *installer.exe"),
            ("extra field", "f" * 64 + "  extra  installer.exe"),
            ("prefixed name", "f" * 64 + "  old-installer.exe"),
            ("backup name", "f" * 64 + "  installer.exe.bak"),
            ("subdirectory", "f" * 64 + "  sub/installer.exe"),
            ("valid plus backup", SUMS_LINE + "\n" + "f" * 64 + "  installer.exe.bak"),
        ]:
            with self.subTest(case=case):
                (self.kit / "SHA256SUMS").write_text(sums + "\n")
                rc, out = self.run_script()
                self.assertEqual(rc, 0, out)
                self.assertIn(f"KIT OK {self.kit}", out)
                self.assertNotIn("Report your run:", out)

    def test_existing_clone_builds_the_named_branch_given_by_the_old_branch_flag(self):
        self.src.mkdir(parents=True)
        rc, out = self.run_script(ref="feature/ui1-239", flag="-Branch", STUB_BRANCHES="feature/ui1-239")
        self.assertEqual(rc, 0, out)
        cmds = self.commands()
        self.assertFalse([c for c in cmds if " clone " in c])
        self.assertIn(f"git -C {self.src} -c credential.helper= fetch --prune --prune-tags --tags origin", cmds)
        self.assertIn(f"git -C {self.src} rev-parse --verify --quiet refs/remotes/origin/feature/ui1-239^{{commit}}", cmds)
        self.assertIn(f"git -C {self.src} checkout --quiet --detach {HEAD}", cmds)
        self.assertIn("(feature/ui1-239)", out)

    def test_a_tag_or_a_full_commit_is_built(self):
        for ref, env in [("v0.1.0", {"STUB_TAGS": "v0.1.0"}), (HEAD, {"STUB_BRANCHES": ""})]:
            with self.subTest(ref=ref):
                shutil.rmtree(self.work, ignore_errors=True)
                self.log.unlink(missing_ok=True)
                rc, out = self.run_script(ref=ref, **env)
                self.assertEqual(rc, 0, out)
                if ref == HEAD:
                    self.assertIn(f"git -C {self.src} rev-parse --verify --quiet {HEAD}^{{commit}}", self.commands())
                self.assertIn(f"git -C {self.src} checkout --quiet --detach {HEAD}", self.commands())
                self.assertIn(f"Commit: {HEAD} ({ref})", out)

    def test_an_unknown_or_ambiguous_ref_is_refused_before_checkout(self):
        for case, ref, env, line in [
            ("unknown", "nope", {}, "Refused: 'nope' is not a branch, tag or full commit of " + URL + "."),
            ("short commit", HEAD[:12], {}, f"Refused: '{HEAD[:12]}' is not a branch, tag or full commit of {URL}."),
            ("unknown full commit", OTHER, {}, f"Refused: '{OTHER}' is not a branch, tag or full commit of {URL}."),
            ("branch and tag", "main", {"STUB_TAGS": "main", "STUB_TAG_COMMIT": OTHER},
             f"Refused: 'main' names more than one commit (tag -> {OTHER}, branch -> {HEAD}); pass the 40-digit commit you mean."),
        ]:
            with self.subTest(case=case):
                shutil.rmtree(self.work, ignore_errors=True)
                self.log.unlink(missing_ok=True)
                rc, out = self.run_script(ref=ref, **env)
                self.assertEqual(rc, 2, out)
                self.assertIn(line, out)
                self.assertFalse([c for c in self.commands() if " checkout " in c or c.startswith("python")])

    def test_an_existing_clone_of_another_repository_is_refused(self):
        self.src.mkdir(parents=True)
        for origin in ("https://github.com/svelderrainruiz/ecosystem-control.git", ""):
            with self.subTest(origin=origin):
                self.log.unlink(missing_ok=True)
                rc, out = self.run_script(STUB_ORIGIN=origin)
                self.assertEqual(rc, 2, out)
                self.assertIn(f"Refused: {self.src} is not a clone of {URL}", out)
                self.assertEqual(self.commands(), [f"git -C {self.src} rev-parse --show-toplevel",
                                                   f"git -C {self.src} remote get-url origin"])

    def test_a_src_that_is_not_its_own_checkout_is_refused_in_one_line(self):
        self.src.mkdir(parents=True)
        for case, env in [("not a git checkout", {"STUB_NOT_GIT": "1"}),
                          ("nested in another checkout", {"STUB_TOPLEVEL": str(self.work)}),
                          ("no origin", {"STUB_NO_ORIGIN": "1"})]:
            with self.subTest(case=case):
                self.log.unlink(missing_ok=True)
                rc, out = self.run_script(**env)
                self.assertEqual(rc, 2, out)
                self.assertEqual(len(out.splitlines()), 1, out)
                self.assertTrue(out.startswith(f"Refused: {self.src} is not a clone of {URL} ("), out)
                self.assertFalse([c for c in self.commands() if " fetch " in c])

    def test_existing_kit_is_verified_not_rebuilt(self):
        self.src.mkdir(parents=True)
        self.kit.mkdir(parents=True)
        (self.kit / "SHA256SUMS").write_text(SUMS_LINE + "\n")
        rc, out = self.run_script()
        self.assertEqual(rc, 0, out)
        cmds = self.commands()
        self.assertFalse([c for c in cmds if "vmkit build" in c])
        self.assertEqual(cmds[-1], f"python -m installer.guest.vmkit verify {self.kit}")
        self.assertIn("already exists; verifying it again", out)

    def test_empty_kit_folder_from_a_failed_run_is_built(self):
        self.src.mkdir(parents=True)
        self.kit.mkdir(parents=True)
        rc, out = self.run_script()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"python -m installer.guest.vmkit build --out {self.kit} --payload {self.work / 'stand-in-payload.txt'}", self.commands())
        self.assertNotIn("already exists", out)
        self.assertIn(f"KIT OK {self.kit}", out)

    def test_partial_kit_that_fails_verify_says_to_delete_it(self):
        self.src.mkdir(parents=True)
        self.kit.mkdir(parents=True)
        (self.kit / "nsis-3.10.zip.part").write_text("x")
        rc, out = self.run_script(STUB_VERIFY_RC=2)
        self.assertEqual(rc, 2, out)
        self.assertFalse([c for c in self.commands() if "vmkit build" in c])
        self.assertIn("STOPPED at vmkit verify (exit 2)", out)
        self.assertIn(f"delete {self.kit} and run the task again", out)
        self.assertNotIn("KIT OK", out)

    def test_fetch_progress_on_stderr_does_not_stop_the_build(self):
        rc, out = self.run_script()
        self.assertEqual(rc, 0, out)
        self.assertIn("From https://github.com/svelderrainruiz/ecosystem", out)
        self.assertNotIn("STOPPED", out)

    def test_each_failing_step_stops_the_build_with_its_exit_code(self):
        cases = [("STUB_CLONE_RC", 128, f"clone {URL} into {self.src}", "fetch"),
                 ("STUB_FETCH_RC", 128, "fetch origin", "checkout"),
                 ("STUB_CHECKOUT_RC", 1, "check out main", "rev-parse HEAD"),
                 ("STUB_CHECK_RC", 2, "installer.build check", "vmkit"),
                 ("STUB_BUILD_RC", 2, "vmkit build", "vmkit verify"),
                 ("STUB_VERIFY_RC", 2, "vmkit verify", None)]
        for var, code, step, never in cases:
            with self.subTest(step=step):
                shutil.rmtree(self.work, ignore_errors=True)
                self.log.unlink(missing_ok=True)
                rc, out = self.run_script(**{var: code})
                self.assertEqual(rc, code, out)
                self.assertIn(f"STOPPED at {step} (exit {code})", out)
                self.assertNotIn("KIT OK", out)
                if never:
                    self.assertFalse([c for c in self.commands() if never in c], self.commands())

    def test_bad_ref_is_refused_before_any_command(self):
        for ref in ("x;rm", "a..b", "a b", "/x", "x$y"):
            with self.subTest(ref=ref):
                rc, out = self.run_script(ref=ref)
                self.assertEqual(rc, 2, out)
                self.assertIn("Refused: ref", out)
                self.assertEqual(self.calls(), [])
                self.assertFalse(self.work.exists())

    def test_missing_tool_is_refused_before_any_command(self):
        for stubs, tool in ((("gh", "git"), "python"), (("gh", "python"), "git")):
            with self.subTest(tool=tool):
                rc, out = self.run_script(stubs=stubs)
                self.assertEqual(rc, 2, out)
                self.assertIn(f"Refused: {tool} is not on PATH.", out)
                self.assertEqual(self.calls(), [])


class TaskAndGuideTests(unittest.TestCase):
    def test_task_runs_the_script_as_the_default_build_task(self):
        data = json.loads(TASKS.read_text(encoding="utf-8"))
        tasks = [t for t in data["tasks"] if t["label"] == "Installer: build test kit"]
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertEqual(task["group"], {"kind": "build", "isDefault": True})
        self.assertEqual(task["type"], "process")
        self.assertEqual(task["command"], "powershell.exe")
        args = task["args"]
        self.assertEqual(args[args.index("-File") + 1], "${workspaceFolder}\\tools\\build-windows.ps1")
        self.assertEqual(args[args.index("-Ref") + 1], "${input:installerRef}")
        inputs = {i["id"]: i for i in data["inputs"]}
        self.assertEqual(inputs["installerRef"]["default"], "main")
        self.assertTrue(SCRIPT.is_file())
        self.assertTrue(SCRIPT.read_bytes().isascii())

    def test_guide_names_the_task_and_matches_the_script(self):
        guide = GUIDE.read_text(encoding="utf-8")
        self.assertIn("Installer: build test kit", guide)
        self.assertIn("build-windows.ps1", guide)
        self.assertIn("No build task to run found", guide)
        self.assertIn("{ code -n $r } else", guide)
        self.assertIn(f"-Value '{PAYLOAD}'", guide)
        self.assertIn(f"$PayloadText = '{PAYLOAD}'", SCRIPT.read_text(encoding="ascii"))

    def test_report_links_open_the_forms_of_this_repository(self):
        """ecosystem#95: every report link of the script and the guides opens an issue form of this public repository."""
        self.assertIn("$ReportRepo = 'svelderrainruiz/ecosystem'\n", SCRIPT.read_text(encoding="ascii").replace("\r\n", "\n"))
        self.assertIn("'installer-test-run.yml'", SCRIPT.read_text(encoding="ascii"))
        self.assertTrue((FORMS / "installer-test-run.yml").is_file())
        links = []
        for doc in (GUIDE, ROOT / "installer" / "VM-TEST.md", FORMS / "config.yml"):
            links += re.findall(r"https://github\.com/svelderrainruiz/[^\s>)'\"`]+", doc.read_text(encoding="utf-8"))
        self.assertTrue(links)
        for link in links:
            with self.subTest(link=link):
                self.assertRegex(link, r"^https://github\.com/svelderrainruiz/ecosystem(\.git)?([/?#]|$)")
                template = re.search(r"[?&]template=([^&]+)", link)
                if template:
                    self.assertTrue((FORMS / template.group(1)).is_file())
        for form in FORMS.iterdir():
            with self.subTest(form=form.name):
                text = form.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"ecosystem-(control|ops)")
                if form.name != "config.yml":
                    self.assertRegex(text, r"(?m)^name: \S")
                    self.assertRegex(text, r"(?m)^description: \S")
                    self.assertRegex(text, r"(?m)^body:$")


if __name__ == "__main__":
    unittest.main()
