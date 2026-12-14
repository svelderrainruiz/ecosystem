"""The rehearsal mode of the agent for the filing kit's partner form (ecosystem#224): the agent's record on a synthetic
fixture agrees step by step with a partner's record under the same step IDs and revision, a step that was not run or is
blocked is never marked passed, and the mode reaches no network and writes only its report. The tests work on copies in a
temporary folder; the test of the committed fixture travels with it."""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SPEC = importlib.util.spec_from_file_location("partner_rehearsal", ROOT / "tools" / "partner_rehearsal.py")
ns = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ns)

TEST_SHA = "a" * 64
GENERATOR_SHA = "b" * 64
SPANISH_SHA = "c" * 64
HOST = {c: False for c in ns.CAPABILITIES}


def form(test_sha=TEST_SHA, spanish="none"):
    return "\n".join([
        "name: Filing kit run",
        "body:",
        "  - type: textarea",
        "    id: procedure",
        "    attributes:",
        "      label: \"Procedure: tick each step when it is done\"",
        "      value: |",
        "        **Before you start**",
        "",
        "        - [ ] **FK-0.1** Build the kit.",
        "        - [ ] **FK-0.2** Start Windows Sandbox.",
        "          Inicie Windows Sandbox.",
        "        - [ ] **FK-1.1** Check the log.",
        "",
        f"        procedure filing/VM-TEST.md sha256 {test_sha} · spanish sha256 {spanish} · requirements snapshot sha256 none · generator sha256 {GENERATOR_SHA}",
        "    validations:",
        "      required: true",
        "  - type: input",
        "    id: kit-folder",
        "",
    ]) + "\n"


def fixture(**changes):
    data = {
        "schema": "ecosystem/rehearsal-fixture@1",
        "notice": "A fixture for the tests.",
        "host": dict(HOST),
        "procedureSha256": TEST_SHA,
        "steps": {
            "FK-0.1": {"checks": [{"file": "filing/kit.py"}]},
            "FK-0.2": {"requires": ["windows-sandbox"]},
            "FK-1.1": {},
        },
        "partnerTicks": ["FK-0.1", "FK-1.1"],
    }
    for key, value in changes.items():
        if value is None:
            del data[key]
        else:
            data[key] = value
    return data


class FormRoot(unittest.TestCase):
    """A temporary folder with the public files the three-step test form needs."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
        (self.tmp / "filing").mkdir()
        (self.tmp / "filing" / "kit.py").write_text("x = 1\n", encoding="utf-8")
        (self.tmp / ns.FORM).write_text(form(), encoding="utf-8", newline="\n")


class Rehearsal(FormRoot):
    def run_rehearsal(self, data=None, argv=(), form_text=None, cost=None):
        if data is not None:
            (self.tmp / "synthetic.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        if form_text is not None:
            (self.tmp / ns.FORM).write_text(form_text, encoding="utf-8", newline="\n")
        out = self.tmp / "report.json"
        args = ["--fixture", "synthetic.json", "--out", str(out)] + list(argv)
        if cost is not None:
            args += ["--model-cost", cost]
        before = sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*"))
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = ns.main(args, root=self.tmp)
        after = sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*"))
        return code, buffer.getvalue(), out, before, after

    def test_an_agreeing_fixture_gives_a_report_with_three_statuses_and_no_findings(self):
        code, text, out, _, _ = self.run_rehearsal(fixture())
        self.assertEqual(code, 0, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual([s["status"] for s in report["steps"]], ["SIMULATED", "NOT RUN", "SIMULATED"])
        self.assertEqual(report["steps"][1]["reason"], "requires windows-sandbox")
        self.assertFalse(any(s["intervention"] for s in report["steps"]))
        self.assertEqual(report["counts"], {"SIMULATED": 2, "NOT RUN": 1, "BLOCKED": 0})
        self.assertEqual(report["agreement"], {"partnerRecord": "the partnerTicks of the fixture", "steps": [], "revision": True})
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["realVmValidation"], {"status": "NOT RUN", "steps": ["FK-0.2"],
                                                     "note": "The steps that need a Windows host, a VM or LabVIEW; this mode never runs them."})
        self.assertEqual(report["label"], "SIMULATED")
        self.assertEqual(report["procedure"]["revision"], {"test": TEST_SHA, "spanish": None, "published": None, "generator": GENERATOR_SHA})
        self.assertEqual(report["fixtureSha256"], hashlib.sha256((self.tmp / "synthetic.json").read_bytes()).hexdigest())
        self.assertEqual(report["host"], HOST)
        self.assertEqual(report["modelCost"], ns.NO_COST)
        self.assertIn("no disagreement", text)

    def test_a_tick_on_a_step_that_was_not_run_is_a_disagreement_that_names_the_step(self):
        code, text, out, _, _ = self.run_rehearsal(fixture(partnerTicks=["FK-0.1", "FK-0.2", "FK-1.1"]))
        self.assertEqual(code, 1, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["agreement"]["steps"], ["FK-0.2"])
        self.assertEqual(report["steps"][1]["status"], "NOT RUN")

    def test_an_unticked_simulated_step_is_a_disagreement_too(self):
        code, _, out, _, _ = self.run_rehearsal(fixture(partnerTicks=["FK-0.1"]))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["agreement"]["steps"], ["FK-1.1"])

    def test_a_missing_public_file_blocks_the_step_needs_a_person_and_is_a_finding(self):
        data = fixture()
        data["steps"]["FK-0.1"]["checks"] = [{"file": "filing/kit.py"}, {"file": "filing/pins.json"}]
        code, text, out, _, _ = self.run_rehearsal(data)
        self.assertEqual(code, 1, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["steps"][0], {"id": "FK-0.1", "status": "BLOCKED", "intervention": True,
                                             "elapsedUs": report["steps"][0]["elapsedUs"], "reason": "missing filing/pins.json"})
        self.assertEqual(report["findings"], [{"step": "FK-0.1", "kind": "missing-prerequisite", "files": ["filing/pins.json"]}])
        self.assertEqual(report["agreement"]["steps"], ["FK-0.1"])
        data["partnerTicks"] = ["FK-1.1"]
        code, text, out, _, _ = self.run_rehearsal(data)
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["realVmValidation"]["steps"], ["FK-0.1", "FK-0.2"])

    def test_a_blocked_step_is_blocked_even_when_its_capability_is_lacking_too(self):
        data = fixture()
        data["steps"]["FK-0.2"] = {"requires": ["windows-sandbox"], "checks": [{"file": "filing/absent.py"}]}
        data["partnerTicks"] = ["FK-0.1", "FK-1.1"]
        code, _, out, _, _ = self.run_rehearsal(data)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["steps"][1]["status"], "BLOCKED")

    def test_a_fixture_for_another_revision_of_the_procedure_fails_and_names_both_revisions(self):
        code, text, out, _, _ = self.run_rehearsal(fixture(procedureSha256="d" * 64))
        self.assertEqual(code, 1, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertFalse(report["agreement"]["revision"])
        self.assertEqual(report["findings"], [{"step": None, "kind": "fixture-for-another-revision", "form": TEST_SHA, "fixture": "d" * 64}])
        code, _, out, _, _ = self.run_rehearsal(fixture(), form_text=form(test_sha="e" * 64, spanish=SPANISH_SHA))
        self.assertEqual(code, 1)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["findings"][0]["form"], "e" * 64)
        self.assertEqual(report["procedure"]["revision"]["spanish"], SPANISH_SHA)

    def test_a_fixture_that_does_not_match_the_form_or_breaks_a_rule_is_an_error_that_writes_no_report(self):
        cases = {
            "no entry for a step": fixture(steps={"FK-0.1": {}, "FK-0.2": {}}),
            "an entry for a step the form lacks": fixture(steps={**fixture()["steps"], "FK-9.9": {}}),
            "a tick outside the fixture": fixture(partnerTicks=["FK-0.1", "FK-9.9"]),
            "a tick twice": fixture(partnerTicks=["FK-0.1", "FK-1.1", "FK-1.1"]),
            "an unknown capability": fixture(host={**HOST, "windows-11": True}),
            "a requirement that is not known": fixture(steps={**fixture()["steps"], "FK-0.2": {"requires": ["windows-11"]}}),
            "a file path that leaves the repository": fixture(steps={**fixture()["steps"], "FK-0.1": {"checks": [{"file": "../kit.py"}]}}),
            "a check with another key": fixture(steps={**fixture()["steps"], "FK-0.1": {"checks": [{"file": "filing/kit.py", "sha": "x"}]}}),
            "a key the fixture does not have": fixture(extra=True),
        }
        for label, data in cases.items():
            with self.subTest(label):
                code, text, out, *_ = self.run_rehearsal(data)
                self.assertEqual(code, 2, text)
                self.assertFalse(out.exists())
        code, text, out, *_ = self.run_rehearsal({"schema": "other"})
        self.assertEqual(code, 2)
        self.assertIn("synthetic.json", text)
        unstamped = "\n".join(l for l in form().split("\n") if not l.startswith("        procedure filing"))
        code, text, out, *_ = self.run_rehearsal(fixture(), form_text=unstamped)
        self.assertEqual(code, 2)
        self.assertIn("no stamp line", text)
        code, text, out, *_ = self.run_rehearsal(fixture(), form_text="name: Filing kit run\nbody: []\n")
        self.assertEqual(code, 2)
        self.assertIn("id procedure", text)

    def test_the_form_is_never_written_and_the_report_only_where_it_is_asked_for(self):
        code, _, out, before, after = self.run_rehearsal(fixture())
        self.assertEqual(code, 0)
        self.assertEqual([p for p in after if p not in before], ["report.json"])
        data = json.loads((self.tmp / "synthetic.json").read_text(encoding="utf-8"))
        (self.tmp / "report.json").unlink()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = ns.main(["--fixture", "synthetic.json"], root=self.tmp)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["counts"]["SIMULATED"], 2)
        self.assertEqual(sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*")), before)
        self.assertEqual(json.loads((self.tmp / "synthetic.json").read_text(encoding="utf-8")), data)

    def test_the_mode_imports_nothing_that_reaches_a_network_or_a_shell(self):
        tree = ast.parse((ROOT / "tools" / "partner_rehearsal.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertEqual(imported, {"argparse", "hashlib", "json", "re", "sys", "time", "pathlib"})

    def test_the_model_cost_holds_only_the_allowed_keys_and_values(self):
        cost = '{"model": "qwen3.6:35b", "provider": "company-open-webui", "promptTokens": 1200, "completionTokens": 300, "costUsd": 0}'
        code, text, out, _, _ = self.run_rehearsal(fixture(), cost=cost)
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["modelCost"],
                         {"model": "qwen3.6:35b", "provider": "company-open-webui", "promptTokens": 1200, "completionTokens": 300, "costUsd": 0})
        for bad in ('{"model": "x", "path": "C:/Users"}', '{"model": "C:/Users/x"}', '{"promptTokens": -1}', '{"promptTokens": "12"}',
                    '{"costUsd": true}', 'not json'):
            with self.subTest(bad):
                code, text, out, *_ = self.run_rehearsal(fixture(), cost=bad)
                self.assertEqual(code, 2, text)
                self.assertNotIn("C:/Users", text)


def seen(check="the exit code", expected="0", actual="0", matches=True):
    return {"check": check, "expected": expected, "actual": actual, "matches": matches}


def record(**changes):
    """A record in which the job executed and saw all three steps of the test form on a machine with a Windows VM."""
    data = {
        "schema": ns.RECORD_SCHEMA,
        "notice": "A record a job collected.",
        "procedureSha256": TEST_SHA,
        "sourceCommit": "d" * 40,
        "kitSha256": "e" * 64,
        "environment": dict(HOST, **{"windows-vm": True, "vmware-vm": True, "elevated-powershell": True}),
        "steps": {
            "FK-0.1": {"executed": True, "seen": [seen()], "elapsedMs": 1200},
            "FK-0.2": {"executed": True, "seen": [seen(), seen("the log", "git: installed", "git: installed")], "elapsedMs": 900},
            "FK-1.1": {"executed": True, "seen": [seen("the receipt", "ready", "ready")], "elapsedMs": 500},
        },
    }
    for key, value in changes.items():
        if value is None:
            del data[key]
        else:
            data[key] = value
    return data


class Observed(FormRoot):
    def run_observed(self, data=None, argv=()):
        if data is not None:
            (self.tmp / "record.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        out = self.tmp / "report.json"
        before = sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*"))
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = ns.main(["--observed", "record.json", "--out", str(out)] + list(argv), root=self.tmp)
        after = sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*"))
        return code, buffer.getvalue(), out, before, after

    def test_a_record_in_which_every_step_was_executed_and_seen_is_a_complete_run_and_never_a_pass(self):
        code, text, out, _, _ = self.run_observed(record())
        self.assertEqual(code, 0, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["mode"], "observed-run")
        self.assertEqual(report["label"], "OBSERVED")
        self.assertEqual(report["steps"], [
            {"id": "FK-0.1", "status": "OBSERVED", "executed": True, "intervention": False, "checks": 1, "failedChecks": 0, "elapsedMs": 1200},
            {"id": "FK-0.2", "status": "OBSERVED", "executed": True, "intervention": False, "checks": 2, "failedChecks": 0, "elapsedMs": 900},
            {"id": "FK-1.1", "status": "OBSERVED", "executed": True, "intervention": False, "checks": 1, "failedChecks": 0, "elapsedMs": 500},
        ])
        self.assertEqual(report["counts"], {"OBSERVED": 3, "DEVIATES": 0, "NOT RUN": 0, "BLOCKED": 0})
        self.assertEqual(report["notObserved"], [])
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["sourceCommit"], "d" * 40)
        self.assertEqual(report["kitSha256"], "e" * 64)
        self.assertEqual(report["host"], record()["environment"])
        self.assertEqual(report["host"]["vmware-vm"], True)
        self.assertEqual(report["recordSha256"], hashlib.sha256((self.tmp / "record.json").read_bytes()).hexdigest())
        self.assertNotIn("passed", text)
        self.assertIn("never marked passed", json.dumps(report))
        self.assertIn("complete", text)

    def test_the_report_shows_no_text_that_was_seen_even_when_a_step_differs(self):
        data = record()
        data["steps"]["FK-0.2"] = {"executed": True, "seen": [seen("the log", "git: installed", "git: present", matches=False)], "elapsedMs": 1}
        code, text, out, _, _ = self.run_observed(data)
        self.assertEqual(code, 1, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        step = report["steps"][1]
        self.assertEqual((step["status"], step["failedChecks"]), ("DEVIATES", 1))
        self.assertNotIn("git: present", out.read_text(encoding="utf-8"))

    def test_a_step_that_was_not_executed_stopped_or_needed_someone_is_never_observed_and_says_why(self):
        data = record()
        data["steps"]["FK-1.1"] = {"executed": False, "reason": "needs a hand in the LabVIEW Options dialog"}
        data["steps"]["FK-0.1"] = {"executed": True, "seen": [seen()], "blocked": True, "elapsedMs": 3}
        data["steps"]["FK-0.2"] = {"executed": True, "seen": [seen()], "intervention": "the agent reran the kit by hand", "elapsedMs": 4}
        code, text, out, _, _ = self.run_observed(data)
        self.assertEqual(code, 1, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual([s["status"] for s in report["steps"]], ["BLOCKED", "DEVIATES", "NOT RUN"])
        self.assertEqual(report["label"], "INCOMPLETE")
        self.assertEqual(report["counts"], {"OBSERVED": 0, "DEVIATES": 1, "NOT RUN": 1, "BLOCKED": 1})
        self.assertEqual(report["notObserved"], [{"step": "FK-0.1", "status": "BLOCKED", "reason": None},
                                                 {"step": "FK-0.2", "status": "DEVIATES", "reason": None},
                                                 {"step": "FK-1.1", "status": "NOT RUN", "reason": "needs a hand in the LabVIEW Options dialog"}])
        self.assertEqual([s["intervention"] for s in report["steps"]], [False, True, False])
        self.assertEqual(report["steps"][2], {"id": "FK-1.1", "status": "NOT RUN", "executed": False, "intervention": False,
                                             "reason": "needs a hand in the LabVIEW Options dialog"})
        self.assertIn("incomplete", text)

    def test_a_record_for_another_revision_of_the_procedure_is_incomplete_even_when_every_step_was_observed(self):
        data = record(procedureSha256="f" * 64)
        code, text, out, _, _ = self.run_observed(data)
        self.assertEqual(code, 1, text)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["counts"]["OBSERVED"], 3)
        self.assertEqual(report["label"], "INCOMPLETE")
        self.assertEqual(report["findings"], [{"step": None, "kind": "record-for-another-revision", "form": TEST_SHA, "record": "f" * 64}])

    def test_a_record_that_breaks_a_rule_is_an_error_that_names_the_place_and_writes_no_report(self):
        bad_records = [
            ("missing step", record(steps={"FK-0.1": record()["steps"]["FK-0.1"], "FK-0.2": record()["steps"]["FK-0.2"]}), "step FK-1.1 of the form"),
            ("step the form has not", record(steps=dict(record()["steps"], **{"FK-9.9": {"executed": False, "reason": "x"}})), "FK-9.9"),
            ("nothing seen", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True, "seen": []}})), "FK-0.1"),
            ("executed without what was seen", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True}})), "FK-0.1"),
            ("not executed without a reason", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": False}})), "FK-0.1"),
            ("not executed with seen", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": False, "reason": "x", "seen": [seen()]}})), "FK-0.1"),
            ("a personal folder", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True, "seen": [seen(actual="C:\\Users\\Ana\\kit")]}},
                                                    **{"FK-0.2": record()["steps"]["FK-0.2"], "FK-1.1": record()["steps"]["FK-1.1"]})), "personal folder"),
            ("a personal folder written the other way round",
             record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True, "seen": [seen(actual="D:/Users/kits/one")]}})),
             "personal folder"),
            ("a network share", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True, "seen": [seen(actual="\\\\host\\kit")]}})), "network share"),
            ("two lines", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True, "seen": [seen(actual="one\ntwo")]}})), "one line"),
            ("an unknown capability", record(environment={"labview-2019": True}), "environment"),
            ("a wrong kit hash", record(kitSha256="abc"), "kitSha256"),
            ("a short commit", record(sourceCommit="d" * 7), "sourceCommit"),
            ("another key", record(extra=1), "keys"),
            ("another schema", record(schema="ecosystem/partner-observed-record@2"), "schema"),
            ("a check without matches", record(steps=dict(record()["steps"], **{"FK-0.1": {"executed": True, "seen": [{"check": "x", "expected": "0", "actual": "0"}]}})), "check 1 of step FK-0.1"),
            ("not an object", [1, 2], "not a JSON object"),
        ]
        for label, data, needle in bad_records:
            with self.subTest(label):
                code, text, out, before, after = self.run_observed(data)
                self.assertEqual(code, 2, text)
                self.assertIn(needle, text)
                self.assertNotIn("Ana", text)
                self.assertEqual(after, before)

    def test_a_record_that_is_not_json_or_is_missing_is_an_error(self):
        (self.tmp / "record.json").write_text("{", encoding="utf-8", newline="\n")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = ns.main(["--observed", "record.json"], root=self.tmp)
            self.assertEqual(code, 2)
            self.assertIn("record.json: not JSON", buffer.getvalue())
            code = ns.main(["--observed", "missing.json"], root=self.tmp)
        self.assertEqual(code, 2)
        self.assertIn("missing.json", buffer.getvalue())

    def test_the_report_goes_only_where_it_is_asked_for_and_the_record_is_never_written(self):
        code, _, _, before, after = self.run_observed(record())
        self.assertEqual(code, 0)
        self.assertEqual([p for p in after if p not in before], ["report.json"])
        (self.tmp / "report.json").unlink()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = ns.main(["--observed", "record.json"], root=self.tmp)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["label"], "OBSERVED")
        self.assertEqual(sorted(p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*")), before)

    def test_the_two_modes_cannot_be_asked_for_together(self):
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer), self.assertRaises(SystemExit) as stopped:
            ns.main(["--fixture", "synthetic.json", "--observed", "record.json"], root=self.tmp)
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("not allowed with argument --fixture", buffer.getvalue())


_JOB = importlib.util.spec_from_file_location("partner_observed_job", ROOT / "tools" / "partner_observed_job.py")
job = importlib.util.module_from_spec(_JOB)
_JOB.loader.exec_module(job)

COMMIT = "f80cf3dbfb56295efff850c466b912552096ecce"
EXE_SHA = hashlib.sha256(b"the installer").hexdigest()
PROCEDURE = hashlib.sha256(b"x = 1\n").hexdigest()


def job_runner(commit=COMMIT, build=0, verify=0, extra_step=None):
    """A runner that makes the files the job reads, and never runs a program."""
    def run(command, cwd):
        if command[0] == "git":
            if command[1] == "clone":
                src = Path(command[-1])
                (src / "filing").mkdir(parents=True)
                (src / "filing" / "VM-TEST.md").write_bytes(b"x = 1\n")
                text = form(test_sha=PROCEDURE)
                if extra_step:
                    text = text.replace("        - [ ] **FK-1.1** Check the log.",
                                        f"        - [ ] **{extra_step}** A step without a reason.\n        - [ ] **FK-1.1** Check the log.")
                (src / ns.FORM).parent.mkdir(parents=True)
                (src / ns.FORM).write_text(text, encoding="utf-8", newline="\n")
                return 0, "", ""
            if command[1] == "rev-parse":
                return 0, commit, ""
            return 0, "", ""
        assert command[2:4] == ["filing.kit", "build"] or command[2:4] == ["filing.kit", "verify"], command
        if command[3] == "build":
            if build == 0:
                kit = Path(cwd) / command[-1]
                kit.mkdir(parents=True)
                (kit / job.EXE).write_bytes(b"the installer")
                (kit / job.SUMS).write_text(f"{EXE_SHA}  {job.EXE}\n", encoding="ascii", newline="\n")
            return build, "", "the build's own words never reach the record"
        return verify, "", ""
    return run


class HostJob(FormRoot):
    """The host job on the three-step test form, with a runner that runs no program."""

    def collect(self, run=None, work="work"):
        return job.record(COMMIT, self.tmp / work, "remote", run or job_runner())

    def status(self, data, step_id):
        return ns.observe(step_id, ns.check_record(data, "record", list(data["steps"]))[step_id])

    def test_the_record_holds_the_two_host_steps_as_seen_and_the_other_step_with_its_reason(self):
        data = self.collect()
        self.assertEqual(ns.check_record(data, "record", ["FK-0.1", "FK-0.2", "FK-1.1"])["FK-0.2"]["seen"][0]["expected"], "0")
        first = data["steps"]["FK-0.1"]
        self.assertEqual([check["check"] for check in first["seen"]], [
            "the clone is at the pinned commit", "git status of the clone prints nothing",
            "the form at the pinned commit names this revision of filing/VM-TEST.md",
            "the exit code of the build (python -m filing.kit build)",
            "the kit folder holds exactly the installer and SHA256SUMS"])
        self.assertTrue(all(check["matches"] for check in first["seen"]) and not first["blocked"])
        self.assertEqual(self.status(data, "FK-0.1"), "OBSERVED")
        self.assertEqual(self.status(data, "FK-0.2"), "OBSERVED")
        self.assertEqual(data["steps"]["FK-1.1"], {"executed": False, "reason": job.NOT_RUN["FK-1.1"]})
        self.assertEqual((data["sourceCommit"], data["kitSha256"], data["procedureSha256"]), (COMMIT, EXE_SHA, PROCEDURE))
        self.assertEqual(data["environment"], {})
        self.assertNotIn("Users", json.dumps(data))

    def test_a_failed_build_blocks_the_build_step_and_leaves_nothing_to_verify(self):
        data = self.collect(job_runner(build=1))
        first = data["steps"]["FK-0.1"]
        self.assertEqual((first["seen"][3]["actual"], first["seen"][3]["matches"]), ("1", False))
        self.assertEqual(data["steps"]["FK-0.2"], {"executed": False, "reason": "step FK-0.1 built no complete kit, so there is nothing to verify"})
        self.assertIsNone(data["kitSha256"])
        self.assertNotIn("never reach", json.dumps(data))

    def test_a_verify_that_fails_is_seen_and_blocks_the_verify_step(self):
        data = self.collect(job_runner(verify=3))
        second = data["steps"]["FK-0.2"]
        self.assertEqual(second["seen"][0]["actual"], "3")
        self.assertEqual(self.status(data, "FK-0.2"), "BLOCKED")

    def test_a_clone_that_is_not_at_the_commit_gives_no_record(self):
        with self.assertRaisesRegex(job.JobError, "not at commit"):
            self.collect(job_runner(commit="0" * 40))

    def test_a_step_of_the_form_the_job_has_no_reason_for_gives_no_record(self):
        with self.assertRaisesRegex(job.JobError, "FK-9.9"):
            self.collect(job_runner(extra_step="FK-9.9"))

    def test_the_job_has_a_reason_for_every_step_of_the_committed_form_but_its_two(self):
        form_text = ns.normal((ROOT / ns.FORM).read_bytes()).decode("utf-8")
        ids = [step_id for step_id, _ in ns.form_steps(form_text.split("\n"), ns.FORM)[0]]
        self.assertEqual(set(ids) - set(job.HOST_STEPS), set(job.NOT_RUN))
        for step_id, reason in job.NOT_RUN.items():
            ns.check_text(reason, step_id)
        self.assertEqual(len(ids), 22)

    def test_main_writes_the_record_into_the_work_folder_and_names_no_other_place(self):
        job.runner, original = job_runner(), job.runner
        self.addCleanup(setattr, job, "runner", original)
        work = self.tmp / "work"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(job.main(["host", "--commit", COMMIT, "--work", str(work)]), 0)
        data = json.loads((work / "record.json").read_text(encoding="utf-8"))
        self.assertEqual(data["sourceCommit"], COMMIT)
        self.assertTrue((work / "src" / "kit-filing" / COMMIT[:12] / job.EXE).is_file())

    def test_main_refuses_a_work_folder_that_exists_and_writes_nothing(self):
        self.tmp.mkdir(exist_ok=True)
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer), self.assertRaises(SystemExit):
            job.main(["host", "--commit", COMMIT, "--work", str(self.tmp)])
        self.assertFalse((self.tmp / "record.json").exists())


class CommittedFixture(unittest.TestCase):
    def test_the_committed_fixture_agrees_with_the_form_on_every_step_at_the_committed_revision(self):
        text = (ROOT / "filing" / "VM-TEST.md").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(text).hexdigest(), json.loads((ROOT / ns.FIXTURE).read_text(encoding="utf-8"))["procedureSha256"])
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = ns.main(["--fixture", ns.FIXTURE])
        self.assertEqual(code, 0, buffer.getvalue()[:300])
        report = json.loads(buffer.getvalue())
        self.assertEqual([s["id"] for s in report["steps"]], [f"FK-{a}.{b}" for a, n in ((0, 2), (1, 7), (2, 8), (3, 5)) for b in range(1, n + 1)])
        self.assertEqual(report["counts"], {"SIMULATED": 2, "NOT RUN": 20, "BLOCKED": 0})
        self.assertEqual([s["id"] for s in report["steps"] if s["status"] == "SIMULATED"], ["FK-0.1", "FK-0.2"])
        self.assertEqual(report["agreement"], {"partnerRecord": "the partnerTicks of the fixture", "steps": [], "revision": True})
        self.assertEqual(report["findings"], [])
        self.assertEqual(len(report["realVmValidation"]["steps"]), 20)
        self.assertEqual(report["procedure"]["revision"]["test"], hashlib.sha256(text).hexdigest())


if __name__ == "__main__":
    unittest.main()
