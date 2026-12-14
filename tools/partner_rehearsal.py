"""The bounded rehearsal mode of the existing free-model agent for the filing kit's procedure form (ecosystem#224).

The agent follows the checklist a partner receives, the generated form ``.github/ISSUE_TEMPLATE/partner-filing.yml``, in
order, under its step IDs and at its procedure revision, and records what a public synthetic fixture makes available at
each step. The rehearsal is a scripted, non-mutating walkthrough: it reads the form and the fixture, checks that the
public files a step needs are in the checkout, and compares its record with the record of a partner on the same fixture.
It calls no model and nothing on a network, writes only the report it is asked for, and never submits or ticks an issue:
it has no way to.

    python3 tools/partner_rehearsal.py --fixture testdata/rehearsal/synthetic.json
    python3 tools/partner_rehearsal.py --fixture <fixture.json> --out <report.json> [--model-cost '{"model": "..."}']
    python3 tools/partner_rehearsal.py --observed <record.json> --out <report.json>

Every result is labelled SIMULATED. A step is SIMULATED when the public files it needs are present and it needs nothing
the synthetic host has not got; NOT RUN when it needs a capability the synthetic host lacks (Windows, a VM, LabVIEW,
an elevated shell); BLOCKED when a public file it needs is missing, which takes a person. A skipped or blocked step is
never marked passed: there is no such status. The fixture states the steps a partner ticked on the same synthetic run;
that record must agree with the agent's record step by step, and the fixture must name the revision of the procedure it
was written for. Any disagreement ends with exit status 1 and names the step. A file that does not have the expected shape
gives a message that names the file and the step or the line, and exit status 2.

A synthetic pass is not installer acceptance and not a partner's completed run: it shows that the form's steps can be
followed and recorded the same way by a partner and by the agent. The steps that need a real host stay NOT RUN here and
are listed for the real-VM validation, which this mode never does.

The observed mode turns the record a job collected on a real machine into a labelled report, step by step under the
form's step IDs. A step is OBSERVED only when the job executed it and saw every declared check with the expected result
and no one intervened; DEVIATES when a seen check differs or someone intervened; BLOCKED when the job stopped at it;
NOT RUN when the job did not execute it, with its reason. Nothing is ever marked passed: the run is complete only when
every step of the form is OBSERVED, and a complete run is still not installer acceptance and not a partner's completed
run. The record must be written for the revision of the procedure the form names, and may hold no local path, no user
name and no review text; the report copies none of the seen text, only counts.

The report holds step IDs, statuses, whether a person was needed, elapsed times, the revision hashes and model-cost
metadata. It holds no log, no local path, no user name and no review text; the only file names in it are those of public
files of this repository.
"""
import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORM = ".github/ISSUE_TEMPLATE/partner-filing.yml"
FIXTURE = "testdata/rehearsal/synthetic.json"
SELF = "tools/partner_rehearsal.py"

STATUSES = ("SIMULATED", "NOT RUN", "BLOCKED")
OBSERVED_STATUSES = ("OBSERVED", "DEVIATES", "NOT RUN", "BLOCKED")
RECORD_SCHEMA = "ecosystem/partner-observed-record@1"
RECORD_KEYS = {"schema", "notice", "procedureSha256", "sourceCommit", "kitSha256", "environment", "steps"}
STEP_KEYS = {"executed", "seen", "intervention", "blocked", "reason", "elapsedMs"}
CAPABILITIES = ("windows-sandbox", "windows-vm", "vmware-vm", "elevated-powershell", "vipm-pro", "vipm-community",
                "labview-2026-q3-64", "vi-server-tcp-3363")
COST_KEYS = {"model": str, "provider": str, "promptTokens": int, "completionTokens": int, "costUsd": (int, float)}
NO_COST = {"model": "none", "provider": "none", "promptTokens": 0, "completionTokens": 0, "costUsd": 0}
NAME = re.compile(r"^[A-Za-z0-9_.:@-]{1,64}$")
ITEM = re.compile(r"^- \[ \] \*\*(FK-\d+\.\d+)\*\* (.+)$")
STEP_ID = re.compile(r"^FK-(\d+)\.(\d+)$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
PERSONAL = re.compile(r"[A-Za-z]:[\\/]Users[\\/](?!Public[\\/])|[\\/]{2}[A-Za-z0-9.-]+[\\/]", re.IGNORECASE)
TEXT = re.compile(r"^[^\x00-\x1f]{1,240}$")
STAMP = re.compile(r"^procedure filing/VM-TEST\.md sha256 ([0-9a-f]{64}) · spanish sha256 ([0-9a-f]{64}|none) · "
                   r"requirements snapshot sha256 ([0-9a-f]{64}|none) · generator sha256 ([0-9a-f]{64})$")
FILE = re.compile(r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")
INDENT = " " * 8


class RehearsalError(Exception):
    """The form or the fixture does not have the shape this script needs. The message names the file and the step or line."""


def normal(data):
    """File bytes with CRLF changed to LF: every hash of a file is taken over these."""
    return data.replace(b"\r\n", b"\n")


def form_steps(lines, name):
    """The task items of the procedure field of the form, in order (step ID and text), and the stamp line as its four hashes."""
    start = None
    for n, line in enumerate(lines):
        if line == "  - type: textarea" and n + 2 < len(lines) and lines[n + 1] == "    id: procedure":
            for k in range(n + 2, min(n + 8, len(lines))):
                if lines[k] == "      value: |":
                    start = k + 1
                    break
            if start is None:
                raise RehearsalError(f"{name}:{n + 1}: the procedure field has no value block (`value: |`)")
            break
    if start is None:
        raise RehearsalError(f"{name}: it has no textarea field with id procedure")
    items, stamp, seen = [], None, {}
    for n in range(start, len(lines)):
        line = lines[n]
        if line and not line.startswith(INDENT):
            break
        text = line[len(INDENT):] if line.startswith(INDENT) else line.lstrip()
        m = ITEM.match(text)
        if m:
            if m.group(1) in seen:
                raise RehearsalError(f"{name}:{n + 1}: the step {m.group(1)} is already at line {seen[m.group(1)]}")
            seen[m.group(1)] = n + 1
            items.append((m.group(1), m.group(2)))
            continue
        m = STAMP.match(text)
        if m:
            if stamp is not None:
                raise RehearsalError(f"{name}:{n + 1}: a second stamp line in the procedure field")
            stamp = {"test": m.group(1), "spanish": None if m.group(2) == "none" else m.group(2),
                     "published": None if m.group(3) == "none" else m.group(3), "generator": m.group(4)}
    if not items:
        raise RehearsalError(f"{name}:{start}: the procedure field has no task item (`- [ ] **FK-<section>.<step>** ...`)")
    if stamp is None:
        raise RehearsalError(f"{name}: the procedure field has no stamp line (`procedure filing/VM-TEST.md sha256 ...`)")
    return items, stamp


def check_fixture(fixture, name, ids):
    """The fixture with its host, its entries per step ID and its partner's ticks, after checking every rule the fixture has."""
    if not isinstance(fixture, dict) or fixture.get("schema") != "ecosystem/rehearsal-fixture@1":
        raise RehearsalError(f"{name}: not a JSON object with schema ecosystem/rehearsal-fixture@1")
    for key in ("host", "procedureSha256", "steps", "partnerTicks"):
        if key not in fixture:
            raise RehearsalError(f"{name}: it has no {key}")
    if set(fixture) != {"schema", "notice", "host", "procedureSha256", "steps", "partnerTicks"}:
        raise RehearsalError(f"{name}: it has a key other than schema, notice, host, procedureSha256, steps and partnerTicks")
    host = fixture["host"]
    if not isinstance(host, dict) or any(k not in CAPABILITIES or not isinstance(v, bool) for k, v in host.items()):
        raise RehearsalError(f"{name}: host is not an object of the known capabilities and true or false")
    if not isinstance(fixture["procedureSha256"], str) or not HEX64.match(fixture["procedureSha256"]):
        raise RehearsalError(f"{name}: procedureSha256 is not a lowercase 64-hex SHA-256")
    steps = fixture["steps"]
    if not isinstance(steps, dict):
        raise RehearsalError(f"{name}: steps is not an object keyed by step ID")
    entries = {}
    for step_id, entry in steps.items():
        if not STEP_ID.match(step_id):
            raise RehearsalError(f"{name}: the step key {step_id!r} is not a step ID (FK-<section>.<step>)")
        if not isinstance(entry, dict) or set(entry) - {"requires", "checks"}:
            raise RehearsalError(f"{name}: the entry of step {step_id} holds a key other than requires and checks")
        requires = entry.get("requires", [])
        checks = entry.get("checks", [])
        if not isinstance(requires, list) or any(r not in CAPABILITIES for r in requires) or len(set(requires)) != len(requires):
            raise RehearsalError(f"{name}: step {step_id} requires a capability that is not known, or one twice")
        if not isinstance(checks, list) or any(not isinstance(c, dict) or set(c) != {"file"} for c in checks):
            raise RehearsalError(f"{name}: the checks of step {step_id} are not a list of objects with one key, file")
        for c in checks:
            f = c["file"]
            if not isinstance(f, str) or not FILE.match(f) or ".." in f.split("/"):
                raise RehearsalError(f"{name}: step {step_id} checks a file that is not a repository path: {f!r}")
        entries[step_id] = {"requires": requires, "checks": [c["file"] for c in checks]}
    for step_id in ids:
        if step_id not in entries:
            raise RehearsalError(f"{name}: it has no entry for step {step_id} of the form")
    for step_id in entries:
        if step_id not in ids:
            raise RehearsalError(f"{name}: it has an entry for step {step_id}, which the form does not have")
    ticks = fixture["partnerTicks"]
    if not isinstance(ticks, list) or any(t not in entries for t in ticks) or len(set(ticks)) != len(ticks):
        raise RehearsalError(f"{name}: partnerTicks is not a list of step IDs of the fixture, each once")
    return host, entries, set(ticks)


def walk(step_id, entry, host, root):
    """The status of one step, its reason and its findings: BLOCKED when a public file it needs is missing (that takes a
    person), else NOT RUN when it needs a capability the synthetic host lacks, else SIMULATED."""
    missing = [f for f in entry["checks"] if not (root / f).is_file()]
    if missing:
        return "BLOCKED", "missing " + ", ".join(missing), [{"step": step_id, "kind": "missing-prerequisite", "files": missing}]
    lacking = [c for c in entry["requires"] if not host.get(c, False)]
    if lacking:
        return "NOT RUN", "requires " + ", ".join(lacking), []
    return "SIMULATED", None, []


def rehearse(root, fixture_path, cost):
    """The report of one synthetic walkthrough, and the IDs on which the partner's record and the agent's record disagree."""
    try:
        form = normal((root / FORM).read_bytes()).decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise RehearsalError(f"{FORM}: {e}")
    items, stamp = form_steps(form.split("\n"), FORM)
    name = fixture_path.relative_to(root).as_posix() if root in fixture_path.parents or fixture_path.parent == root else "the fixture"
    try:
        data = normal(fixture_path.read_bytes())
        fixture = json.loads(data.decode("utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        raise RehearsalError(f"{name}: {e}")
    except ValueError as e:
        raise RehearsalError(f"{name}: not JSON ({e})")
    host, entries, ticks = check_fixture(fixture, name, [i for i, _ in items])
    findings = []
    steps = []
    t0 = time.perf_counter()
    for step_id, _ in items:
        s0 = time.perf_counter()
        status, reason, found = walk(step_id, entries[step_id], host, root)
        record = {"id": step_id, "status": status, "intervention": status == "BLOCKED",
                  "elapsedUs": int((time.perf_counter() - s0) * 1_000_000)}
        if reason:
            record["reason"] = reason
        steps.append(record)
        findings += found
    same_revision = stamp["test"] == fixture["procedureSha256"]
    if not same_revision:
        findings.append({"step": None, "kind": "fixture-for-another-revision", "form": stamp["test"], "fixture": fixture["procedureSha256"]})
    disagree = [s["id"] for s in steps if (s["id"] in ticks) != (s["status"] == "SIMULATED")]
    counts = {status: sum(1 for s in steps if s["status"] == status) for status in STATUSES}
    report = {
        "schema": "ecosystem/partner-rehearsal@1",
        "mode": "synthetic-walkthrough",
        "label": "SIMULATED",
        "procedure": {"form": FORM, "revision": stamp},
        "fixtureSha256": hashlib.sha256(data).hexdigest(),
        "host": host,
        "steps": steps,
        "counts": counts,
        "agreement": {"partnerRecord": "the partnerTicks of the fixture", "steps": disagree, "revision": same_revision},
        "findings": findings,
        "realVmValidation": {"status": "NOT RUN", "steps": [s["id"] for s in steps if s["status"] != "SIMULATED"],
                             "note": "The steps that need a Windows host, a VM or LabVIEW; this mode never runs them."},
        "modelCost": cost,
        "elapsedMs": round((time.perf_counter() - t0) * 1000, 3),
        "notice": "A synthetic pass is not installer acceptance and not a partner's completed run.",
    }
    return report, disagree or not same_revision


def check_text(value, where):
    """A line of the record's text: one line of at most 240 characters with no personal path and no network share."""
    if not isinstance(value, str) or not TEXT.match(value):
        raise RehearsalError(f"{where}: not one line of 1 to 240 printable characters")
    if PERSONAL.search(value):
        raise RehearsalError(f"{where}: it holds a personal folder or a network share, which a public report must never show")


def check_record(record, name, ids):
    """The collected record after checking every rule it has: its environment as the capabilities the job verified, and per
    step either what was executed and seen, or the reason it was not."""
    if not isinstance(record, dict) or record.get("schema") != RECORD_SCHEMA:
        raise RehearsalError(f"{name}: not a JSON object with schema {RECORD_SCHEMA}")
    if set(record) != RECORD_KEYS:
        raise RehearsalError(f"{name}: its keys are not exactly {', '.join(sorted(RECORD_KEYS))}")
    if not isinstance(record["procedureSha256"], str) or not HEX64.match(record["procedureSha256"]):
        raise RehearsalError(f"{name}: procedureSha256 is not a lowercase 64-hex SHA-256")
    if not isinstance(record["sourceCommit"], str) or not HEX40.match(record["sourceCommit"]):
        raise RehearsalError(f"{name}: sourceCommit is not a lowercase 40-hex commit")
    kit = record["kitSha256"]
    if kit is not None and (not isinstance(kit, str) or not HEX64.match(kit)):
        raise RehearsalError(f"{name}: kitSha256 is not a lowercase 64-hex SHA-256 or null")
    environment = record["environment"]
    if not isinstance(environment, dict) or any(k not in CAPABILITIES or not isinstance(v, bool) for k, v in environment.items()):
        raise RehearsalError(f"{name}: environment is not an object of the known capabilities and true or false")
    check_text(record["notice"], f"{name}: notice")
    steps = record["steps"]
    if not isinstance(steps, dict):
        raise RehearsalError(f"{name}: steps is not an object keyed by step ID")
    entries = {}
    for step_id, entry in steps.items():
        if not STEP_ID.match(step_id):
            raise RehearsalError(f"{name}: the step key {step_id!r} is not a step ID (FK-<section>.<step>)")
        if not isinstance(entry, dict) or set(entry) - STEP_KEYS:
            raise RehearsalError(f"{name}: the entry of step {step_id} holds a key other than {', '.join(sorted(STEP_KEYS))}")
        if "executed" not in entry or not isinstance(entry["executed"], bool):
            raise RehearsalError(f"{name}: step {step_id} has no executed true or false")
        allowed = {"executed", "seen", "intervention", "blocked", "elapsedMs"} if entry["executed"] else {"executed", "reason"}
        extra = sorted(set(entry) - allowed)
        if extra:
            raise RehearsalError(f"{name}: step {step_id} holds {', '.join(extra)}, which an "
                                 f"{'executed' if entry['executed'] else 'unexecuted'} step has no use for")
        if not entry["executed"]:
            if "reason" not in entry:
                raise RehearsalError(f"{name}: step {step_id} was not executed and has no reason")
            check_text(entry["reason"], f"{name}: the reason of step {step_id}")
            entries[step_id] = {"executed": False, "reason": entry["reason"]}
            continue
        seen = entry.get("seen")
        if not isinstance(seen, list) or not seen:
            raise RehearsalError(f"{name}: step {step_id} was executed and must hold what was seen (seen), at least one check")
        for n, check in enumerate(seen, 1):
            where = f"{name}: check {n} of step {step_id}"
            if not isinstance(check, dict) or set(check) != {"check", "expected", "actual", "matches"} \
                    or not isinstance(check["matches"], bool):
                raise RehearsalError(f"{where}: not an object with check, expected, actual and matches true or false")
            for key in ("check", "expected", "actual"):
                check_text(check[key], f"{where}: {key}")
        if "blocked" in entry and not isinstance(entry["blocked"], bool):
            raise RehearsalError(f"{name}: the blocked of step {step_id} is not true or false")
        if "intervention" in entry:
            check_text(entry["intervention"], f"{name}: the intervention of step {step_id}")
        if "elapsedMs" in entry and (isinstance(entry["elapsedMs"], bool) or not isinstance(entry["elapsedMs"], int) or entry["elapsedMs"] < 0):
            raise RehearsalError(f"{name}: the elapsedMs of step {step_id} is not a whole number of 0 or more")
        entries[step_id] = {"executed": True, "seen": seen, "intervention": entry.get("intervention"),
                            "blocked": entry.get("blocked", False), "elapsedMs": entry.get("elapsedMs")}
    for step_id in ids:
        if step_id not in entries:
            raise RehearsalError(f"{name}: it has no entry for step {step_id} of the form")
    for step_id in entries:
        if step_id not in ids:
            raise RehearsalError(f"{name}: it has an entry for step {step_id}, which the form does not have")
    return entries


def observe(step_id, entry):
    """The status of one step of the record. Only a step the job executed, whose every check it saw with the expected result and
    at which no one intervened, is OBSERVED; a seen check that differs or an intervention makes it DEVIATES; a step the job
    stopped at is BLOCKED; a step the job did not execute is NOT RUN. No status says passed."""
    if not entry["executed"]:
        return "NOT RUN"
    if entry["blocked"]:
        return "BLOCKED"
    if entry["intervention"] or not all(check["matches"] for check in entry["seen"]):
        return "DEVIATES"
    return "OBSERVED"


def observe_run(root, record_path, cost):
    """The report of one collected record against the form at its revision, and whether the run is incomplete or of another revision."""
    try:
        form = normal((root / FORM).read_bytes()).decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise RehearsalError(f"{FORM}: {e}")
    items, stamp = form_steps(form.split("\n"), FORM)
    name = record_path.relative_to(root).as_posix() if root in record_path.parents or record_path.parent == root else "the record"
    try:
        data = normal(record_path.read_bytes())
        record = json.loads(data.decode("utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        raise RehearsalError(f"{name}: {e}")
    except ValueError as e:
        raise RehearsalError(f"{name}: not JSON ({e})")
    entries = check_record(record, name, [i for i, _ in items])
    steps = []
    for step_id, _ in items:
        entry = entries[step_id]
        record_step = {"id": step_id, "status": observe(step_id, entry), "executed": entry["executed"],
                       "intervention": bool(entry.get("intervention"))}
        if entry["executed"]:
            record_step["checks"] = len(entry["seen"])
            record_step["failedChecks"] = sum(1 for check in entry["seen"] if not check["matches"])
            record_step["elapsedMs"] = entry["elapsedMs"]
        else:
            record_step["reason"] = entry["reason"]
        steps.append(record_step)
    same_revision = stamp["test"] == record["procedureSha256"]
    findings = [] if same_revision else [{"step": None, "kind": "record-for-another-revision", "form": stamp["test"],
                                         "record": record["procedureSha256"]}]
    complete = same_revision and all(s["status"] == "OBSERVED" for s in steps)
    counts = {status: sum(1 for s in steps if s["status"] == status) for status in OBSERVED_STATUSES}
    report = {
        "schema": "ecosystem/partner-observed-run@1",
        "mode": "observed-run",
        "label": "OBSERVED" if complete else "INCOMPLETE",
        "procedure": {"form": FORM, "revision": stamp},
        "recordSha256": hashlib.sha256(data).hexdigest(),
        "sourceCommit": record["sourceCommit"],
        "kitSha256": record["kitSha256"],
        "host": record["environment"],
        "steps": steps,
        "counts": counts,
        "findings": findings,
        "notObserved": [{"step": s["id"], "status": s["status"], "reason": s.get("reason")} for s in steps if s["status"] != "OBSERVED"],
        "modelCost": cost,
        "notice": "An observed run is what the agent executed and saw at one revision. It is not installer acceptance and not a "
                  "partner's completed run; a step that was not executed, that stopped or that differs from its expected result is "
                  "never marked passed.",
    }
    return report, not complete or not same_revision


def check_cost(cost):
    """The model-cost metadata with every allowed key, or an error naming the key that is not allowed or not of its type."""
    if not isinstance(cost, dict) or set(cost) - set(COST_KEYS):
        raise RehearsalError(f"--model-cost: holds a key other than {', '.join(COST_KEYS)}")
    out = dict(NO_COST)
    for key, kind in COST_KEYS.items():
        if key in cost:
            value = cost[key]
            if isinstance(value, bool) or not isinstance(value, kind) or (kind is str and not NAME.match(value)) \
                    or (kind is not str and value < 0):
                raise RehearsalError(f"--model-cost: {key} is not {'a name of at most 64 characters' if kind is str else 'a number of 0 or more'}")
            out[key] = value
    return out


def main(argv=None, root=ROOT):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Walks the filing kit's partner form step by step on a synthetic fixture, or labels the "
                                                 "record a job collected on a real machine.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--fixture", default=FIXTURE, help="the fixture, relative to the root of the repository (default: %(default)s)")
    source.add_argument("--observed", help="the record a job collected on a real machine, relative to the root of the repository or absolute: "
                       "label each step OBSERVED only when the job executed it and saw its expected result")
    parser.add_argument("--out", help="write the report to this file; without it the report goes to standard output")
    parser.add_argument("--model-cost", help="JSON with the model-cost metadata of the agent that runs this mode: model, provider, "
                        "promptTokens, completionTokens, costUsd")
    args = parser.parse_args(argv)
    try:
        cost = NO_COST
        if args.model_cost:
            try:
                cost = check_cost(json.loads(args.model_cost))
            except ValueError as e:
                raise RehearsalError(f"--model-cost: not JSON ({e})")
        if args.observed:
            record_path = (root / args.observed) if not Path(args.observed).is_absolute() else Path(args.observed)
            report, failed = observe_run(root, record_path, cost)
            summary, state = "partner observed run", "complete" if not failed else "incomplete"
        else:
            fixture_path = (root / args.fixture) if not Path(args.fixture).is_absolute() else Path(args.fixture)
            report, failed = rehearse(root, fixture_path, cost)
            summary, state = "partner rehearsal", "no disagreement" if not failed else "a disagreement"
        text = json.dumps(report, indent=2) + "\n"
        if args.out:
            Path(args.out).write_bytes(text.encode("utf-8"))
            print(f"{summary}: {len(report['steps'])} steps, {state} ({', '.join(f'{k} {v}' for k, v in report['counts'].items())}); "
                  "report written")
        else:
            sys.stdout.write(text)
        return 1 if failed else 0
        fixture_path = (root / args.fixture) if not Path(args.fixture).is_absolute() else Path(args.fixture)
        report, failed = rehearse(root, fixture_path, cost)
        text = json.dumps(report, indent=2) + "\n"
        if args.out:
            Path(args.out).write_bytes(text.encode("utf-8"))
            print(f"partner rehearsal: {len(report['steps'])} steps, {'no disagreement' if not failed else 'a disagreement'} "
                  f"({', '.join(f'{k} {v}' for k, v in report['counts'].items())}); report written")
        else:
            sys.stdout.write(text)
        return 1 if failed else 0
    except (RehearsalError, OSError) as e:
        where = f"{getattr(e, 'filename', None) or 'a file'}: " if isinstance(e, OSError) else ""
        print(f"partner {'observed run' if args.observed else 'rehearsal'}: error: {where}{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
