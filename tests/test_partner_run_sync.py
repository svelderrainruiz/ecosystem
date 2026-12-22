"""The open run issues of the filing kit's procedure follow its test (ecosystem#216, slice 4): the procedure block of an
issue body is rewritten from the committed form, ticks are kept for steps that did not change, and the partner's own
lines survive. The tests build a small repository with two forms in its history and run the tool on it."""
import hashlib
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("partner_run_sync", ROOT / "tools" / "partner_run_sync.py")
sync = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sync)
forms = sync.forms

NEW = """# Testing the filing kit on Windows

An introduction.

## Before you start

1. **FK-0.1** Build the kit.
2. **FK-0.2** Verify the kit.

## 1. Windows Sandbox: the refusal path

1. **FK-1.1** Start Windows Sandbox with networking on.
2. **FK-1.2** Check the exit code is 0.
3. **FK-1.3** Added later.

## 2. A machine with VIPM Pro

1. **FK-2.1** Run the kit cold first.
"""
OLD = NEW.replace("3. **FK-1.3** Added later.\n", "").replace("with networking on", "") \
    + "2. **FK-2.2** Retired later.\n"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def spanish(text):
    """A Spanish sibling of a test: each step in Spanish, with its stamp of the English text."""
    lines = ["# La prueba del kit", ""]
    for section in forms.parse(text, forms.TEST):
        lines += [f"## {section['title']}", ""]
        for st in section["steps"]:
            lines += [f"{st['id'].split('.')[1]}. **{st['id']}** ES {st['text']}",
                      f"   <!-- en-sha256: {sha(st['text'])} -->"]
    return "\n".join(lines) + "\n"


def git(*args):
    return subprocess.run(["git", "-c", "core.autocrlf=false", *args], check=True, capture_output=True).stdout


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        for name in ("tools/partner_forms.py", "tools/partner_run_sync.py"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, target)
        git("init", "-q", str(self.root))
        git("-C", str(self.root), "config", "user.email", "test@example.invalid")
        git("-C", str(self.root), "config", "user.name", "Test")
        self.write(OLD, spanish(OLD))
        self.commit("the first form")
        self.old = sync.committed(self.root)[0]
        self.write(NEW, spanish(NEW).replace("ES Verify the kit.", "ES Verify the kit, please."))
        self.commit("the second form")
        self.new, self.heading, _ = sync.committed(self.root)
        self.commit_id = git("-C", str(self.root), "rev-parse", "HEAD").decode().strip()
        self.history = lambda stamp: sync.historical_block(stamp, self.root)

    def write(self, test, spanish_text):
        (self.root / "filing").mkdir(exist_ok=True)
        for name, text in ((forms.TEST, test), (forms.SPANISH, spanish_text)):
            (self.root / name).write_text(text, encoding="utf-8", newline="\n")
        (self.root / forms.FORM).parent.mkdir(parents=True, exist_ok=True)
        (self.root / forms.FORM).write_text(forms.build(self.root), encoding="utf-8", newline="\n")

    def commit(self, message):
        git("-C", str(self.root), "add", "-A")
        git("-C", str(self.root), "commit", "-q", "-m", message)

    def issue(self, block, ticks=(), notes=None, crlf=False):
        """An issue as GitHub writes it from the form: a heading and the value of each field."""
        notes = notes or {}
        placed = set()
        lines = ["### Kit folder", "", "0123456789ab", "", "### Where it ran", "", "Windows Sandbox", "", self.heading, ""]
        for i, line in enumerate(block):
            step = sync.STEP.match(line)
            if step:
                lines.append(f"- [{'x' if step.group(2) in ticks else ' '}] **{step.group(2)}** {step.group(3)}")
                if step.group(2) in notes and not (i + 1 < len(block) and block[i + 1].startswith("  ")):
                    lines += notes[step.group(2)]
                    placed.add(step.group(2))
                continue
            lines.append(line)
            above = sync.STEP.match(block[i - 1]) if i else None
            if above and above.group(2) in notes and above.group(2) not in placed:
                lines += notes[above.group(2)]
                placed.add(above.group(2))
        lines += ["", "### Privacy", "", "- [x] I agree", "A line of the partner's own, under the procedure.", ""]
        body = "\n".join(lines)
        return body.replace("\n", "\r\n") if crlf else body

    def plan(self, body):
        return sync.plan(body, self.new, self.heading, self.history, self.commit_id)

    def test_an_issue_with_the_current_stamp_is_current(self):
        self.assertEqual(self.plan(self.issue(self.new)).state, "current")

    def test_the_block_is_rewritten_and_everything_else_is_kept(self):
        body = self.issue(self.old, ticks=("FK-0.1", "FK-0.2", "FK-1.1", "FK-2.2"),
                          notes={"FK-0.1": ["  I saw the kit build."], "FK-2.2": ["  it ran cold"]}, crlf=True)
        state = self.plan(body)
        self.assertEqual(state.state, "rewrite")
        old_lines, lines = body.split("\r\n"), state.body.split("\r\n")
        start = old_lines.index("**Before you start**")
        self.assertEqual(lines[:start], old_lines[:start])
        self.assertEqual(lines[-6:], old_lines[-6:])
        self.assertEqual(lines[start], "**Before you start**")
        got = {line: i for i, line in enumerate(lines)}
        self.assertIn("- [x] **FK-0.1** Build the kit.", got)
        self.assertEqual(lines[got["- [x] **FK-0.1** Build the kit."] + 1:got["- [x] **FK-0.1** Build the kit."] + 3],
                         ["  ES Build the kit.", "  I saw the kit build."])
        self.assertIn("- [ ] **FK-1.1** Start Windows Sandbox with networking on.", got)
        self.assertIn("- [ ] **FK-1.3** Added later.", got)
        self.assertIn("- [ ] **FK-2.1** Run the kit cold first.", got)
        retired = lines.index("**Steps that are no longer in the test, with what was written under them:**")
        self.assertEqual(lines[retired + 2:retired + 6], ["- **FK-2.2**", "  it ran cold", "", self.new[-1]])
        self.assertIn("- [x] **FK-0.2** Verify the kit.", got)
        self.assertEqual(lines[got["- [x] **FK-0.2** Verify the kit."] + 1], "  ES Verify the kit, please.")
        self.assertEqual((state.changed, state.added, state.retired, state.spanish, state.kept),
                         (("FK-1.1",), ("FK-1.3",), ("FK-2.2",), ("FK-0.2",), 2))
        self.assertIn(f"(commit `{self.commit_id[:12]}`)", state.comment)
        for text in ("Changed, so unticked: FK-1.1", "Added, so unticked: FK-1.3", "No longer in the test: FK-2.2",
                     "Spanish text updated, ticks kept: FK-0.2", "The ticks of the 2 steps you ticked that did not change"):
            self.assertIn(text, state.comment)

    def test_an_unticked_changed_step_and_a_note_without_a_spanish_line(self):
        without = [line for line in self.old if line != "  ES Start Windows Sandbox."]
        state = self.plan(self.issue(without, notes={"FK-1.1": ["  no networking"]}))
        lines = state.body.split("\n")
        at = lines.index("- [ ] **FK-1.1** Start Windows Sandbox with networking on.")
        self.assertEqual(lines[at + 1:at + 3], ["  ES Start Windows Sandbox with networking on.", "  no networking"])
        self.assertEqual(state.kept, 0)

    def test_an_issue_is_left_alone_when_its_stamp_is_not_in_the_history(self):
        unknown = self.old[-1][:-1] + ("0" if self.old[-1][-1] != "0" else "1")
        state = self.plan(self.issue(self.old).replace(self.old[-1], unknown))
        self.assertEqual((state.state, state.reason), ("skip", "the stamp line of the issue is not in the history of the form"))
        self.assertIsNone(state.body)

    def test_an_issue_without_one_stamp_and_a_heading_is_left_alone(self):
        for body, reason in (("### Something else\n\nNo procedure here.\n", "the body has 0 stamp lines, not one"),
                            (self.issue(self.old) + self.old[-1] + "\n", "the body has 2 stamp lines, not one"),
                            (self.issue(self.old).replace(self.heading, "### Somewhere else"),
                             "the body has no heading of the procedure field above its stamp line")):
            state = self.plan(body)
            self.assertEqual((state.state, state.body, state.reason), ("skip", None, reason))

    def test_apply_rewrites_only_what_is_not_current(self):
        class Client:
            def __init__(self, issues):
                self.issues, self.calls = issues, []

            def open_runs(self):
                return self.issues

            def set_body(self, number, body):
                self.calls.append(("body", number))

            def add_comment(self, number, body):
                self.calls.append(("comment", number))

        client = Client([{"number": 3, "body": self.issue(self.new)}, {"number": 1, "body": self.issue(self.old)},
                        {"number": 2, "body": "no stamp line"}, {"number": 4, "body": None}])
        self.assertEqual(sync.apply(client, self.new, self.heading, self.history, self.commit_id, out=lambda *_: None),
                         (1, 2, 1, []))
        self.assertEqual(client.calls, [("body", 1), ("comment", 1)])

    def test_an_issue_is_rewritten_whole_or_not_at_all(self):
        old, log = self.issue(self.old), []

        class Client:
            def __init__(self, comment_fails, body_fails):
                self.calls, self.comment_fails, self.body_fails = [], comment_fails, body_fails

            def open_runs(self):
                return [{"number": 3, "body": old}, {"number": 1, "body": old}, {"number": 2, "body": old}]

            def set_body(self, number, body):
                self.calls.append(("body", number, body))
                if number in self.body_fails:
                    raise sync.Error("HTTP 502")

            def add_comment(self, number, body):
                self.calls.append(("comment", number, body))
                if number in self.comment_fails:
                    raise sync.Error("HTTP 502")

        client = Client(comment_fails=(1,), body_fails=(3,))
        self.assertEqual(sync.apply(client, self.new, self.heading, self.history, self.commit_id, out=log.append),
                         (1, 0, 0, [1, 3]))
        self.assertEqual([(kind, number) for kind, number, _ in client.calls],
                         [("body", 1), ("comment", 1), ("body", 1), ("body", 2), ("comment", 2), ("body", 3)])
        self.assertEqual(client.calls[2][2], old)
        self.assertEqual(client.calls[0][2], client.calls[3][2])
        self.assertNotEqual(client.calls[0][2], old)
        self.assertEqual(log[0], f"{sync.PREFIX}#1 is not rewritten: its comment could not be posted (HTTP 502); its body is "
                                 f"written back as it was; a later run rewrites it")
        self.assertEqual(log[2], f"{sync.PREFIX}#3 is not rewritten: its body could not be written (HTTP 502); a later run "
                                 f"rewrites it")
        self.assertEqual(log[-1], f"{sync.PREFIX}1 rewritten, 0 left alone, 0 current; not rewritten after an API error: 1, 3")

    def test_an_answer_that_refuses_the_token_ends_the_run_at_once(self):
        log = []
        old = self.issue(self.old)

        class Client:
            calls = 0

            def open_runs(self):
                return [{"number": 1, "body": old}, {"number": 2, "body": old}]

            def set_body(self, number, body):
                self.calls += 1
                raise sync.Refused("PATCH /repos/o/r/issues/1: HTTP 403 Forbidden")

            def add_comment(self, number, body):
                raise AssertionError("no comment is attempted")

        answers = []

        def refused(request, timeout=None):
            answers.append(urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None))
            raise answers[-1]

        with mock.patch.object(sync.urllib.request, "urlopen", refused):
            with self.assertRaisesRegex(sync.Refused, "^GET /x: HTTP 401 Unauthorized$"):
                sync.GitHub("owner/repo", "token").call("GET", "/x")
        self.assertTrue(answers[0].closed, "the refused answer is closed, so no later garbage collection reports it")
        client = Client()
        with self.assertRaisesRegex(sync.Refused, "nothing was written to issue #1$"):
            sync.apply(client, self.new, self.heading, self.history, self.commit_id, out=log.append)
        self.assertEqual(client.calls, 1)

    def test_when_the_body_cannot_be_written_back_the_log_carries_the_comment(self):
        old, log = self.issue(self.old), []

        class Client:
            bodies = 0

            def open_runs(self):
                return [{"number": 1, "body": old}]

            def set_body(self, number, body):
                self.bodies += 1
                if self.bodies > 1:
                    raise sync.Error("HTTP 502")

            def add_comment(self, number, body):
                raise sync.Error("HTTP 502")

        self.assertEqual(sync.apply(Client(), self.new, self.heading, self.history, self.commit_id, out=log.append)[-1], [1])
        self.assertEqual(len(log), 2)
        self.assertIn("issue #1 has the current steps and no comment. The comment, to post by hand:\nThe test `", log[0])
        self.assertTrue(log[0].startswith(f"{sync.PREFIX}#1 is not rewritten: its comment could not be posted (HTTP 502) and its body "
                                           "could not be written back (HTTP 502); "), log[0])

    def test_the_stamp_of_the_committed_form_is_in_its_history(self):
        new, _, _ = sync.committed()
        self.assertEqual(sync.historical_block(new[-1]), new)


class WorkflowTests(unittest.TestCase):
    """The workflow runs the tool with the token of the run, and that token gets one write scope: issues
    (the condition of the lead's acceptance of the workflow on 15 December 2026)."""

    WORKFLOW = ROOT / ".github" / "workflows" / "partner-run-sync.yml"

    @classmethod
    def setUpClass(cls):
        cls.text = cls.WORKFLOW.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()

    def permissions(self):
        """The keys under `permissions:` at the left margin and their values, read until the next key at the left margin."""
        start = self.lines.index("permissions:")
        block = {}
        for line in self.lines[start + 1:]:
            if not line.startswith("  ") or ":" not in line:
                break
            key, value = line.strip().split(":", 1)
            block[key] = value.strip()
        return block

    def test_the_token_of_the_workflow_writes_issues_and_nothing_else(self):
        """`issues: write` is the one scope beyond reading that the workflow's token gets (no `contents: write`,
        no `write-all`, no other scope)."""
        self.assertEqual(self.permissions(), {"contents": "read", "issues": "write"})

    def test_the_tool_runs_with_the_token_of_the_run_and_with_no_stored_secret(self):
        """The only credential is `github.token`, whose scopes are the block above; a stored secret could bring more."""
        self.assertIn("GH_TOKEN: ${{ github.token }}", self.text)
        self.assertNotIn("secrets.", self.text)


if __name__ == "__main__":
    unittest.main()
