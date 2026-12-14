#!/usr/bin/env python3
"""The host job of the observed run of the filing kit's partner form (ecosystem#224; ecosystem-site#48).

The job executes the steps a job can run on no test machine, at one commit it pins: FK-0.1 builds the kit from a fresh
clone of the remote, and FK-0.2 verifies it. Every other step of the form is written as not executed, with the reason
the job cannot run it. The job installs nothing, starts no machine and writes only inside the work folder it is given
(the clone, the kit and the record). The record has the schema `ecosystem/partner-observed-record@1` and holds no
command output: exit codes, hashes and file names only. `tools/partner_rehearsal.py --observed <record>` labels it.

    python tools/partner_observed_job.py host --commit <40 hex digits> [--remote <url>] [--work <folder>] [--out <record.json>]

Exit status: 0 when the record is written, whatever the statuses of its steps; 2 when there is no record, with the reason.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from partner_rehearsal import FORM, form_steps, normal  # noqa: E402

DEFAULT_REMOTE = "https://github.com/svelderrainruiz/ecosystem.git"
EXE = "ecosystem-filing-setup.exe"
SUMS = "SHA256SUMS"
SCHEMA = "ecosystem/partner-observed-record@1"
COMMIT = re.compile(r"^[0-9a-f]{40}$")
HOST_STEPS = ("FK-0.1", "FK-0.2")
NOTICE = ("Collected by the host job at one pinned commit: only the build and the verify of the kit ran, on no test machine. "
          "It is not installer acceptance and not a partner's completed run.")
NOT_RUN = {
    "FK-1.1": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-1.2": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-1.3": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-1.4": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-1.5": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-1.6": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-1.7": "Windows Sandbox step: this job has no Sandbox host (the clean-room clone is a VMware guest, the laptop is not a test machine)",
    "FK-2.1": "needs the LabVIEW Options dialog by hand: the kit never turns the VI Server setting on itself",
    "FK-2.2": "runs in the guest of the clean-room clone: the guest job executes it, not this host job",
    "FK-2.3": "runs in the guest of the clean-room clone: the guest job executes it, not this host job",
    "FK-2.4": "runs in the guest of the clean-room clone: the guest job executes it, not this host job",
    "FK-2.5": "runs as the machine's user, not elevated, in VS Code: the clean-room runner starts a job elevated",
    "FK-2.6": "needs a capture started in the LBA window by hand",
    "FK-2.7": "a report on an issue is a publication: the job publishes nothing",
    "FK-2.8": "runs in the guest of the clean-room clone: the guest job executes it, not this host job",
    "FK-3.1": "takes a snapshot of the VM before the run: a job cannot snapshot the machine it runs on",
    "FK-3.2": "sets a policy value and restarts the VM: a job cannot restart the machine it runs on",
    "FK-3.3": "runs after the restart of step FK-3.2, in a second job the runner has not started yet",
    "FK-3.4": "runs after the restart of step FK-3.2, in a second job the runner has not started yet",
    "FK-3.5": "sets the policy value back and restarts the VM: a job cannot restart the machine it runs on",
}


class JobError(Exception):
    """The job writes no record and names why."""


def runner(command, cwd):
    """A command with its exit code and output; the job copies none of the output into the record."""
    proc = subprocess.run(command, cwd=cwd, capture_output=True, text=True, errors="replace")
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text_sha256(path):
    """The SHA-256 of a text file as the form's stamp takes it: with line feeds only, whichever separator the clone wrote."""
    return hashlib.sha256(normal(Path(path).read_bytes())).hexdigest()


def seen(check, expected, actual, matches):
    return {"check": check, "expected": expected, "actual": actual, "matches": bool(matches)}


def kit_hashes(kit):
    """The installer's SHA-256 as the job computes it, and the line SHA256SUMS holds (None when either file is missing)."""
    exe, sums = kit / EXE, kit / SUMS
    if not exe.is_file() or not sums.is_file():
        return None, None
    return file_sha256(exe), normal(sums.read_bytes()).decode("utf-8", errors="replace").strip()


def host_record(commit, work, remote, run, clock=time.monotonic):
    """The record of the two host steps at `commit`, built in `work` (a folder that does not exist yet)."""
    work = Path(work)
    src, kit = work / "src", work / "src" / "kit-filing" / commit[:12]
    steps = {}
    started = clock()
    code, _, _ = run(["git", "clone", "--quiet", remote, str(src)], work)
    if code == 0:
        code, _, _ = run(["git", "checkout", "--quiet", "--detach", commit], src)
    head = ""
    if code == 0:
        code, head, _ = run(["git", "rev-parse", "HEAD"], src)
    at_commit = code == 0 and head.strip() == commit
    if not at_commit:
        raise JobError(f"the clone of {remote} is not at commit {commit[:12]} (exit {code}); no record")
    _, status, _ = run(["git", "status", "--porcelain", "--untracked-files=all"], src)
    checks = [seen("the clone is at the pinned commit", commit, head.strip(), head.strip() == commit),
              seen("git status of the clone prints nothing", "nothing", "nothing" if not status else "at least one line", not status)]
    procedure = text_sha256(src / "filing" / "VM-TEST.md")
    form = normal((src / FORM).read_bytes()).decode("utf-8")
    items, stamp = form_steps(form.split("\n"), FORM)
    if stamp["test"] != procedure:
        raise JobError("the form at the pinned commit names another revision of filing/VM-TEST.md; no record")
    checks.append(seen("the form at the pinned commit names this revision of filing/VM-TEST.md", stamp["test"], procedure, True))
    code, _, _ = run([sys.executable, "-m", "filing.kit", "build", "--out", kit.relative_to(src).as_posix()], src)
    checks.append(seen("the exit code of the build (python -m filing.kit build)", "0", str(code), code == 0))
    names = sorted(p.name for p in kit.iterdir()) if kit.is_dir() else []
    checks.append(seen("the kit folder holds exactly the installer and SHA256SUMS", f"{SUMS}, {EXE}", ", ".join(names) or "no kit folder",
                       names == [SUMS, EXE]))
    steps["FK-0.1"] = {"executed": True, "seen": checks, "blocked": code != 0, "elapsedMs": int((clock() - started) * 1000)}
    exe_sha, line = kit_hashes(kit)
    if code != 0 or exe_sha is None:
        steps["FK-0.2"] = {"executed": False, "reason": "step FK-0.1 built no complete kit, so there is nothing to verify"}
        return steps, procedure, exe_sha
    started = clock()
    code, _, _ = run([sys.executable, "-m", "filing.kit", "verify", kit.relative_to(src).as_posix()], src)
    checks = [seen("the exit code of the verify (python -m filing.kit verify)", "0", str(code), code == 0),
              seen("the line of SHA256SUMS is the installer's SHA-256 as this job computes it", f"{exe_sha}  {EXE}", line or "",
                   line == f"{exe_sha}  {EXE}")]
    steps["FK-0.2"] = {"executed": True, "seen": checks, "blocked": code != 0, "elapsedMs": int((clock() - started) * 1000)}
    return steps, procedure, exe_sha


def record(commit, work, remote, run, clock=time.monotonic):
    """The whole record: the host steps as the job saw them and every other step of the form with its reason."""
    host, procedure, kit_sha = host_record(commit, work, remote, run, clock)
    form = normal((Path(work) / "src" / FORM).read_bytes()).decode("utf-8")
    ids = [step_id for step_id, _ in form_steps(form.split("\n"), FORM)[0]]
    unknown = [step_id for step_id in ids if step_id not in host and step_id not in NOT_RUN]
    if unknown:
        raise JobError(f"the form has a step this job has no reason for ({', '.join(unknown)}); no record")
    steps = {}
    for step_id in ids:
        steps[step_id] = host[step_id] if step_id in host else {"executed": False, "reason": NOT_RUN[step_id]}
    return {
        "schema": SCHEMA,
        "notice": NOTICE,
        "procedureSha256": procedure,
        "sourceCommit": commit,
        "kitSha256": kit_sha,
        "environment": {},
        "steps": steps,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    host = commands.add_parser("host", help="build and verify the kit at a pinned commit and write the record")
    host.add_argument("--commit", required=True, help="the 40 hex digits of the commit the run pins")
    host.add_argument("--remote", default=DEFAULT_REMOTE, help="the repository the job clones (default: %(default)s)")
    host.add_argument("--work", required=True, help="a folder that does not exist yet: the clone, the kit and the record go here")
    host.add_argument("--out", help="the record (default: <work>\\record.json)")
    args = parser.parse_args(argv)
    if not COMMIT.match(args.commit):
        parser.error("--commit must be 40 lowercase hex digits")
    work = Path(args.work).absolute()
    if work.exists():
        parser.error("--work must be a folder that does not exist yet")
    work.mkdir(parents=True)
    out = Path(args.out).absolute() if args.out else work / "record.json"
    try:
        data = record(args.commit, work, args.remote, runner)
    except JobError as e:
        print(f"observed job: {e}", file=sys.stderr)
        return 2
    out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"observed job: record written to {out.name} at {args.commit[:12]}; label it with tools/partner_rehearsal.py --observed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
