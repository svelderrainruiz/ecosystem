#!/usr/bin/env python3
"""The guest job of the observed run of the filing kit's partner form (ecosystem#224; ecosystem-site#48).

The host job (tools/partner_observed_job.py) builds and verifies the kit and writes every step of the guest as not executed.
This tool makes the job the clean-room runner (ecosystem-ops#177) starts in the guest of the clone, and merges what comes
back into the host's record:

    python tools/partner_guest_job.py build --host <record.json> --kit <kit folder> --out <new folder>
    python tools/partner_guest_job.py merge --host <record.json> --guest <returned folder> --out <record.json>

`build` copies the kit the host job verified (its installer and SHA256SUMS, whose SHA-256 must be the one the host record
names), the job's files and expected.json flat into one new folder; the runner copies that folder into the guest and
starts job.cmd elevated. job.cmd starts guest.ps1 with -File under the guest's own execution policy: the job changes and
bypasses no policy, so under a blocking policy the script does not run. There are two jobs, and expected.json names the
one the folder was built for (`--job`, default install); the starter of that job is copied as job.cmd:

    install      steps FK-2.2, FK-2.3 and FK-2.4 (the starter job.cmd); step FK-2.8 is not in this job
    slow-start   step FK-2.8, the forced slow start (the starter slow-start.cmd): the job sets the LabVIEW CLI's launch
                 wait in LabVIEWCLI.ini to 2 seconds, runs the kit, writes the file's kept bytes back and runs the kit once more

The script writes guest-record.json. `merge` checks the guest record against the host record (same commit, procedure and
kit; exactly the steps of one job; no personal path) and writes one record of every step of the form, which
`tools/partner_rehearsal.py --observed <record>` labels. When no guest record came back, the steps of the guest stay not
executed, with a reason that copies no text from the returned folder.

Exit status: 0 when the folder or the record is written; 2 when it is not, with the reason. This tool starts no machine,
no installer and no program in any guest.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from partner_observed_job import EXE, SUMS, file_sha256  # noqa: E402
from partner_rehearsal import CAPABILITIES, HEX64, RECORD_SCHEMA, RehearsalError, check_record  # noqa: E402

HERE = Path(__file__).resolve().parent / "partner_guest_job"
JOB_FILES = ("job.cmd", "guest.ps1", "cli-ini.ps1")
JOBS = {"install": "steps FK-2.2, FK-2.3 and FK-2.4 (the kit installed cold, checked, and installed once more)",
        "slow-start": "step FK-2.8, the forced slow start of the LabVIEW CLI (LabVIEWCLI.ini changed for one run, then as it was)"}
STARTERS = {"install": "job.cmd", "slow-start": "slow-start.cmd"}
EXPECTED = "expected.json"
RECORD = "guest-record.json"
POLICY = "policy.txt"
SCHEMA = "ecosystem/partner-observed-guest@1"
KEYS = {"schema", "sourceCommit", "procedureSha256", "kitSha256", "environment", "steps"}
JOB_STEPS = {"install": ("FK-2.2", "FK-2.3", "FK-2.4", "FK-2.8"), "slow-start": ("FK-2.8",)}
GUEST_STEPS = ("FK-2.2", "FK-2.3", "FK-2.4", "FK-2.8")
NOTICE = ("Collected by the host job and the guest jobs at one pinned commit: the build and the verify of the kit on the host, "
          "and steps FK-2.2, FK-2.3, FK-2.4 and FK-2.8 in the clone's guest. Not installer acceptance, not a partner's completed run.")
POLICY_REASON = ("the guest job wrote no record in the guest: its script did not run or ended before the record "
                 "(policy.txt lists the execution-policy scopes at the time; the job bypasses no policy)")
NO_RECORD_REASON = "the guest job returned no record and no policy.txt: it did not run in the guest, or nothing of it came back"


class JobError(Exception):
    """The tool writes nothing and names why."""


def read_json(path, name):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise JobError(f"{name} is not a JSON file: {e.__class__.__name__}") from e
    if not isinstance(data, dict):
        raise JobError(f"{name} is not a JSON object")
    return data


def host_identity(host, name):
    """The commit, the procedure and the kit the host record pins; a host record without a kit has nothing to carry."""
    if host.get("schema") != RECORD_SCHEMA:
        raise JobError(f"{name}: not a record with schema {RECORD_SCHEMA}")
    steps = host.get("steps")
    try:
        entries = {step_id: clean(entry) for step_id, entry in check_record(host, name, list(steps) if isinstance(steps, dict) else []).items()}
    except RehearsalError as e:
        raise JobError(str(e)) from e
    if host["kitSha256"] is None:
        raise JobError(f"{name}: the host job verified no kit, so there is no kit to carry into the guest")
    return {key: host[key] for key in ("sourceCommit", "procedureSha256", "kitSha256")}, entries


def clean(entry):
    """A checked entry without the keys it has no value for (no intervention, no elapsed time)."""
    return {key: value for key, value in entry.items() if value is not None}


def build(host_path, kit, out, job="install"):
    """The flat job folder `out` (new) for the kit `kit`, the host record `host_path` and the job `job`."""
    identity, _ = host_identity(read_json(host_path, "the host record"), "the host record")
    if job not in STARTERS:
        raise JobError(f"the job {job!r} is not one of: {', '.join(STARTERS)}")
    kit = Path(kit)
    exe, sums = kit / EXE, kit / SUMS
    if not exe.is_file() or not sums.is_file():
        raise JobError(f"the kit folder does not hold exactly {EXE} and {SUMS}")
    exe_sha = file_sha256(exe)
    line = sums.read_text(encoding="ascii", errors="replace").strip()
    if exe_sha != identity["kitSha256"] or line != f"{exe_sha}  {EXE}":
        raise JobError("the kit folder does not hold the installer the host record names (its SHA-256 or its SHA256SUMS line differs)")
    out = Path(out)
    out.mkdir(parents=False)
    for name in (EXE, SUMS):
        shutil.copyfile(kit / name, out / name)
    for name in JOB_FILES:
        shutil.copyfile(HERE / name, out / name)
    shutil.copyfile(HERE / STARTERS[job], out / "job.cmd")
    if file_sha256(out / EXE) != exe_sha:
        raise JobError("the installer copied into the job folder is not the one the host record names")
    (out / EXPECTED).write_text(json.dumps(dict(identity, job=job), indent=2) + "\n", encoding="utf-8", newline="\n")
    return out


def guest_entries(guest, identity, name):
    """The steps and the environment of the guest record, checked against the host record and the record's rules."""
    if set(guest) != KEYS:
        raise JobError(f"{name}: its keys are not exactly {', '.join(sorted(KEYS))}")
    if guest["schema"] != SCHEMA:
        raise JobError(f"{name}: not a record with schema {SCHEMA}")
    for key, value in identity.items():
        if guest[key] != value:
            raise JobError(f"{name}: its {key} is not the one of the host record")
    steps = guest["steps"]
    wanted = [", ".join(job_steps) for job_steps in JOB_STEPS.values()]
    if not isinstance(steps, dict) or not any(set(steps) == set(job_steps) for job_steps in JOB_STEPS.values()):
        raise JobError(f"{name}: its steps are not exactly the steps of one job ({'; '.join(wanted)})")
    try:
        probe = dict(identity, schema=RECORD_SCHEMA, notice="checked", environment=guest["environment"], steps=steps)
        entries = check_record(probe, name, list(steps))
    except RehearsalError as e:
        raise JobError(str(e)) from e
    return {step_id: clean(entry) for step_id, entry in entries.items()}, dict(guest["environment"])


def merge(host_path, guest_folder, out):
    """The record of every step of the form: the host's steps, and the steps of the guest as the guest job saw them."""
    host = read_json(host_path, "the host record")
    identity, host_entries = host_identity(host, "the host record")
    ids = list(host_entries)
    steps = dict(host_entries)
    environment = dict(host["environment"])
    folder = Path(guest_folder)
    record_path = folder / RECORD
    name = "the guest record"
    if record_path.is_file():
        entries, guest_environment = guest_entries(read_json(record_path, name), identity, name)
        if set(entries) - set(ids):
            raise JobError(f"{name}: it has a step the host record does not have ({', '.join(sorted(set(entries) - set(ids)))})")
        steps.update(entries)
        environment.update(guest_environment)
    else:
        reason = POLICY_REASON if (folder / POLICY).is_file() else NO_RECORD_REASON
        for step_id in GUEST_STEPS:
            if step_id in steps:
                steps[step_id] = {"executed": False, "reason": reason}
    merged = {"schema": RECORD_SCHEMA, "notice": NOTICE, **identity, "environment": environment, "steps": steps}
    try:
        check_record(merged, "the merged record", ids)
    except RehearsalError as e:
        raise JobError(str(e)) from e
    return merged


def write_json(data, out):
    out = Path(out).absolute()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="make the flat job folder for the clean-room runner from a host record and its kit")
    builder.add_argument("--host", required=True, help="the record of the host job")
    builder.add_argument("--kit", required=True, help="the kit folder the host job verified (the installer and SHA256SUMS)")
    builder.add_argument("--out", required=True, help="a folder that does not exist yet: the job")
    builder.add_argument("--job", choices=sorted(STARTERS), default="install",
                         help="the job the folder is built for (default install): " + "; ".join(f"{name}: {text}" for name, text in JOBS.items()))
    merger = commands.add_parser("merge", help="merge what came back from the guest into the host record")
    merger.add_argument("--host", required=True, help="the record of the host job")
    merger.add_argument("--guest", required=True, help="the folder the clean-room runner copied back from the guest")
    merger.add_argument("--out", required=True, help="the merged record")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            out = build(args.host, args.kit, args.out, args.job)
            print(f"guest job: {out.name} built for the {args.job} job; the clean-room runner starts job.cmd in the guest of the clone")
        else:
            out = write_json(merge(args.host, args.guest, args.out), args.out)
            print(f"guest job: merged record written to {out.name}; label it with tools/partner_rehearsal.py --observed")
    except (JobError, OSError) as e:
        print(f"guest job: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
