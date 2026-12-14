"""The open run issues of the filing kit's procedure follow its test (ecosystem#216, slice 4).

A partner opens a run issue from the generated form ``.github/ISSUE_TEMPLATE/partner-filing.yml``. The issue carries the
steps of the test as a task list under the heading of the form's procedure field, and the form's stamp line under the
last step. When a change to the test merges, the form and its stamp change with it, and the run issues that are still
open carry the steps of the old test. This script rewrites them.

For every open issue labelled ``partner-run`` and ``procedure:filing`` whose stamp line differs from the committed form,
it replaces the procedure block (the lines from the heading of the procedure field to the stamp line) with the block the
committed form generates. A tick is kept for a step whose line did not change; a changed, an added or a retired step is
unticked. Every other line of the issue is kept as it is, and so are the partner's own lines under a step (what they
saw): they are found by comparing the issue's block with the form the run was opened from, which is read from the git
history of the form file at the commit whose stamp line is the one in the issue. An issue whose stamp line is not in that
history, or whose block cannot be located, is left alone and reported. Each rewritten issue gets one comment that lists
the changed, the added and the retired step IDs.

    python3 tools/partner_run_sync.py --check      exit 1 when the stamp line of the committed form is not in its history
    python3 tools/partner_run_sync.py --apply      rewrites the open run issues of GITHUB_REPOSITORY (the token is GH_TOKEN)
    python3 tools/partner_run_sync.py --show FILE  prints how the issue body in FILE is rewritten, or why it is left alone

Standard library only. A run writes nothing but the body of a rewritten issue and one comment on it. An issue is
rewritten whole or not at all, and an API error on one issue does not stop the others: the run ends with exit
code 2 and names the issues a later run has to rewrite. An answer that refuses the token (401, 403) ends the run
at once.
"""
import argparse
import difflib
import importlib.util
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("partner_forms", ROOT / "tools" / "partner_forms.py")
forms = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(forms)

FORM = forms.FORM
TEST = forms.TEST
LABELS = "partner-run,procedure:filing"
PREFIX = "partner run sync: "
INDENT = " " * 8
STAMP = re.compile(r"^procedure \S+ sha256 [0-9a-f]{64} · spanish sha256 (?:none|[0-9a-f]{64}) · "
                   r"requirements snapshot sha256 (?:none|[0-9a-f]{64}) · generator sha256 [0-9a-f]{64}$")
STEP = re.compile(r"^- \[([ xX])\] \*\*(FK-\d+\.\d+)\*\* (.*)$")
UNTICKED = re.compile(r"^- \[[ xX]\] ")


class Skip(Exception):
    """The issue is left alone. The message says why."""


class Error(Exception):
    """A file, the git history or the API does not have what this script needs."""


class Refused(Error):
    """The API answered 401 or 403: the token is not accepted, or not allowed what it asked for. No later call of
    the run is made."""


class Plan:
    """What happens to one issue: ``state`` is "current", "rewrite" or "skip"."""

    def __init__(self, state, reason="", body=None, comment="", changed=(), added=(), retired=(), spanish=(), kept=0):
        self.state, self.reason, self.body, self.comment = state, reason, body, comment
        self.changed, self.added, self.retired, self.spanish, self.kept = tuple(changed), tuple(added), tuple(retired), \
            tuple(spanish), kept


def form_block(text):
    """The lines of the form's procedure field: the value of the textarea with id procedure, without its indent."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line != "  - type: textarea" or lines[i + 1:i + 3] != ["    id: procedure", "    attributes:"]:
            continue
        for j in range(i + 3, len(lines)):
            if lines[j] == "      value: |":
                break
        else:
            raise Error(f"{FORM}: the procedure field has no value")
        block = []
        for line in lines[j + 1:]:
            if line and not line.startswith(INDENT):
                break
            block.append(line[len(INDENT):])
        if not block or not STAMP.match(block[-1]):
            raise Error(f"{FORM}: the procedure field does not end with a stamp line")
        return block
    raise Error(f"{FORM}: it has no textarea with id procedure")


def heading(text):
    """The heading GitHub writes for the procedure field in an issue opened from the form: ### and the field's label."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line == "  - type: textarea" and lines[i + 1:i + 3] == ["    id: procedure", "    attributes:"] \
                and lines[i + 3].startswith("      label: "):
            return "### " + json.loads(lines[i + 3][len("      label: "):])
    raise Error(f"{FORM}: it has no textarea with id procedure")


def committed(root=ROOT):
    """(the procedure block of the committed form, the heading of the procedure field, the form's text)."""
    text = forms.read(root / FORM)
    return form_block(text), heading(text), text


def git(*args, root=ROOT):
    return subprocess.run(["git", "--no-pager", "-C", str(root), *args], check=True, capture_output=True).stdout


def historical_block(stamp, root=ROOT):
    """The procedure block of the form at the newest first-parent commit whose stamp line is ``stamp``, or None.

    The history is read, not the generator of that time: the form at that commit is the one the partner saw.
    """
    commits = git("log", "--first-parent", "--format=%H", "HEAD", "--", FORM, root=root).decode("ascii").split()
    for commit in commits:
        try:
            text = forms.normal(git("show", f"{commit}:{FORM}", root=root)).decode("utf-8")
        except (subprocess.CalledProcessError, UnicodeDecodeError):
            continue
        try:
            block = form_block(text)
        except Error:
            continue
        if block[-1] == stamp:
            return block
    return None


def untick(line):
    return UNTICKED.sub("- [ ] ", line)


def split_body(body, heading_line):
    """(head, block, tail): the block is the procedure, from the line under the heading to the stamp line."""
    lines = body.split("\n")
    stamps = [i for i, line in enumerate(lines) if STAMP.match(line.rstrip())]
    if len(stamps) != 1:
        raise Skip(f"the body has {len(stamps)} stamp lines, not one")
    last = stamps[0]
    heads = [i for i in range(last) if lines[i] == heading_line]
    if not heads:
        raise Skip("the body has no heading of the procedure field above its stamp line")
    first = heads[-1] + 1
    while first < last and not lines[first].strip():
        first += 1
    return lines[:first], lines[first:last + 1], lines[last + 1:]


def partner_lines(issue, old):
    """The lines of the issue's block that the form the run was opened from did not have, under the ID of the step
    above each of them (None before the first step): what the partner wrote, and a step line they changed by hand."""
    kept = {}
    above = None
    matcher = difflib.SequenceMatcher(None, old, [untick(line) for line in issue], autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for line in old[i1:i2]:
                m = STEP.match(untick(line))
                if m:
                    above = m.group(2)
            continue
        if tag == "delete":
            continue
        for line in issue[j1:j2]:
            kept.setdefault(above, []).append(line)
            m = STEP.match(line)
            if m:
                above = m.group(2)
    return kept


def generated_steps(block):
    """The generated step lines of a block by ID, each with the lines the form puts under it (its Spanish text)."""
    out = {}
    lines = block[:-1]
    for i, line in enumerate(lines):
        m = STEP.match(line)
        if m:
            under = []
            for follower in lines[i + 1:]:
                if follower.startswith("  "):
                    under.append(follower)
                else:
                    break
            out[m.group(2)] = (line, under)
    return out


def ticks(issue):
    out = {}
    for line in issue:
        m = STEP.match(line)
        if m and m.group(2) not in out:
            out[m.group(2)] = m.group(1) != " "
    return out


def rewrite(block, old, new):
    """(the new lines of the block, a Plan's summary): the committed form's block ``new`` with the partner's ticks
    and lines carried over from ``block``, the issue's block, against ``old``, the block the run was opened from."""
    was, now = generated_steps(old), generated_steps(new)
    notes = partner_lines(block, old)
    marks = ticks(block)
    changed = [i for i in now if i in was and was[i][0] != now[i][0]]
    added = [i for i in now if i not in was]
    retired = [i for i in was if i not in now]
    spanish = [i for i in now if i in was and was[i][0] == now[i][0] and was[i][1] != now[i][1]]
    out = []
    lines = new[:-1]
    i = 0
    while i < len(lines):
        line = lines[i]
        m = STEP.match(line)
        if not m:
            out.append(line)
            i += 1
            continue
        step_id = m.group(2)
        keep = marks.get(step_id, False) and step_id not in changed and step_id not in added
        out.append(f"- [{'x' if keep else ' '}] **{step_id}** {m.group(3)}")
        i += 1
        while i < len(lines) and lines[i].startswith("  "):
            out.append(lines[i])
            i += 1
        out += notes.pop(step_id, [])
    if notes:
        while out and not out[-1]:
            out.pop()
        out += ["", "**Steps that are no longer in the test, with what was written under them:**", ""]
        for step_id, lines_under in notes.items():
            out.append(f"- **{step_id or 'before the first step'}**")
            out += lines_under
        out.append("")
    out.append(new[-1])
    kept = sum(1 for i in now if i in was and i not in changed and i not in added and marks.get(i, False))
    return out, Plan("rewrite", changed=changed, added=added, retired=retired, spanish=spanish, kept=kept)


def comment(plan, commit):
    """The one comment of a rewritten issue."""
    lines = [f"The test `{TEST}` changed on `main` (commit `{commit[:12]}`), so the steps in this issue are now the "
             f"current ones."]
    for title, ids in (("Changed, so unticked", plan.changed), ("Added, so unticked", plan.added),
                       ("No longer in the test", plan.retired), ("Spanish text updated, ticks kept", plan.spanish)):
        if ids:
            lines.append(f"- {title}: {', '.join(ids)}")
    if not (plan.changed or plan.added or plan.retired or plan.spanish):
        lines.append("- No step changed: only the stamp line under the steps is updated.")
    lines.append(f"The ticks of the {plan.kept} step{'s' if plan.kept != 1 else ''} you ticked that did not change are "
                 f"kept, and so is what you wrote under the steps.")
    return "\n".join(lines) + "\n"


def plan(body, new, heading_line, old_block_of, commit):
    """What happens to an issue with this body when the committed form's block is ``new``."""
    crlf = "\r\n" in body
    try:
        head, block, tail = split_body(body.replace("\r\n", "\n"), heading_line)
    except Skip as e:
        return Plan("skip", str(e))
    if block[-1].rstrip() == new[-1]:
        return Plan("current")
    old = old_block_of(block[-1].rstrip())
    if old is None:
        return Plan("skip", "the stamp line of the issue is not in the history of the form")
    lines, summary = rewrite(block, old, new)
    body = "\n".join(head + lines + tail)
    return Plan("rewrite", body=body if not crlf else body.replace("\n", "\r\n"), comment=comment(summary, commit),
                changed=summary.changed, added=summary.added, retired=summary.retired, spanish=summary.spanish,
                kept=summary.kept)


class GitHub:
    """What this script needs from the REST API: the open run issues, an issue's body, a comment on an issue."""

    def __init__(self, repo, token, base="https://api.github.com"):
        self.repo, self.token, self.base = repo, token, base

    def call(self, method, path, payload=None):
        """(the JSON of the answer, the path of the next page or None)."""
        request = urllib.request.Request(
            self.base + path, method=method, data=None if payload is None else json.dumps(payload).encode("utf-8"),
            headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {self.token}",
                     "User-Agent": "partner-run-sync", "X-GitHub-Api-Version": "2022-11-28"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = None if response.status == 204 else json.loads(response.read().decode("utf-8"))
                link = response.headers.get("Link") or ""
        except urllib.error.HTTPError as e:
            kind = Refused if e.code in (401, 403) else Error
            e.close()  # the answer is not read: its connection ends here, not when the garbage collector finds it
            raise kind(f"{method} {path}: HTTP {e.code} {e.reason}") from None
        return data, next((m.group(1) for m in re.finditer(r"<([^>]+)>;\s*rel=\"next\"", link)), None)

    def open_runs(self):
        """The open issues with both labels, pull requests excepted."""
        path = f"/repos/{urllib.parse.quote(self.repo, safe='')}/issues?state=open&labels={urllib.parse.quote(LABELS)}&per_page=100"
        out = []
        while path:
            data, path = self.call("GET", path)
            out += [issue for issue in data if "pull_request" not in issue]
            path = path.removeprefix(self.base) if path else None
        return out

    def set_body(self, number, body):
        self.call("PATCH", f"/repos/{self.repo}/issues/{number}", {"body": body})

    def add_comment(self, number, body):
        self.call("POST", f"/repos/{self.repo}/issues/{number}/comments", {"body": body})


def write(client, issue, state):
    """Writes one issue: its body, then its comment on it.

    Raises Refused when the API refuses the token: nothing more is written in that run. Raises Error when the issue
    is not rewritten; the message says whether its body is as it was.
    """
    number, body = issue["number"], issue.get("body") or ""
    later = "a later run rewrites it"
    try:
        client.set_body(number, state.body)
    except Refused as e:
        raise Refused(f"{e}; nothing was written to issue #{number}") from None
    except Error as e:
        raise Error(f"its body could not be written ({e}); {later}") from None
    try:
        client.add_comment(number, state.comment)
    except Refused as e:
        raise Refused(f"{e}; issue #{number} has the current steps and no comment, which a later run does not add. "
                      f"The comment, to post by hand:\n{state.comment}") from None
    except Error as e:
        try:
            client.set_body(number, body)
        except Error as e2:
            raise Error(f"its comment could not be posted ({e}) and its body could not be written back ({e2}); issue "
                        f"#{number} has the current steps and no comment. The comment, to post by hand:\n{state.comment}") from None
        raise Error(f"its comment could not be posted ({e}); its body is written back as it was; {later}") from None


def apply(client, new, heading_line, old_block_of, commit, out=print):
    """Rewrites the open run issues that are not current. Returns (rewritten, left alone, current, failed).

    An issue is rewritten whole or not at all: when its comment cannot be posted, its body is written back as it
    was. An API error on one issue does not stop the others: the numbers of the issues not rewritten are in the
    last line of the log, and a later run rewrites them. An answer that refuses the token (401, 403) ends the run
    at once, since no later call can succeed.
    """
    counts = [0, 0, 0]
    failed = []
    for issue in sorted(client.open_runs(), key=lambda issue: issue["number"]):
        state = plan(issue.get("body") or "", new, heading_line, old_block_of, commit)
        number = issue["number"]
        if state.state == "current":
            counts[2] += 1
            out(f"{PREFIX}#{number} is current")
            continue
        if state.state == "skip":
            counts[1] += 1
            out(f"{PREFIX}#{number} is left alone: {state.reason}")
            continue
        try:
            write(client, issue, state)
        except Refused:
            raise
        except Error as e:
            failed.append(number)
            out(f"{PREFIX}#{number} is not rewritten: {e}")
            continue
        counts[0] += 1
        out(f"{PREFIX}#{number} rewritten: changed {', '.join(state.changed) or 'none'}; "
            f"added {', '.join(state.added) or 'none'}; retired {', '.join(state.retired) or 'none'}")
    out(f"{PREFIX}{counts[0]} rewritten, {counts[1]} left alone, {counts[2]} current"
        + (f"; not rewritten after an API error: {', '.join(str(n) for n in failed)}" if failed else ""))
    return (*counts, failed)


def main(argv=None, root=ROOT):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="The open run issues of the filing kit follow its test.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="exit 1 when the stamp line of the committed form is not in its history")
    mode.add_argument("--apply", action="store_true", help="rewrite the open run issues of GITHUB_REPOSITORY")
    mode.add_argument("--show", metavar="FILE", help="print how the issue body in FILE is rewritten")
    args = parser.parse_args(argv)
    try:
        new, heading_line, _ = committed(root)
        if args.check:
            found = historical_block(new[-1], root) is not None
            print(f"{PREFIX}the stamp line of {FORM} {'is' if found else 'is not'} found in the history of the form")
            return 0 if found else 1
        commit = os.environ.get("GITHUB_SHA") or git("rev-parse", "HEAD", root=root).decode("ascii").strip()
        if args.show:
            state = plan(Path(args.show).read_bytes().decode("utf-8"), new, heading_line,
                         lambda stamp: historical_block(stamp, root), commit)
            if state.body is not None:
                print(state.body)
                print("--- the comment ---")
                print(state.comment, end="")
            print(f"{PREFIX}{state.state}{': ' + state.reason if state.reason else ''}")
            return 0
        token = os.environ.get("GH_TOKEN")
        repo = os.environ.get("GITHUB_REPOSITORY")
        if not token or not repo:
            raise Error("--apply needs GH_TOKEN and GITHUB_REPOSITORY in the environment")
        failed = apply(GitHub(repo, token), new, heading_line, lambda stamp: historical_block(stamp, root), commit)[-1]
        if failed:
            raise Error(f"{len(failed)} issue{'s' if len(failed) != 1 else ''} not rewritten (the lines above say which)")
        return 0
    except (Error, forms.FormError, OSError, UnicodeDecodeError, subprocess.CalledProcessError) as e:
        print(f"{PREFIX}error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
