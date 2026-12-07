#!/usr/bin/env python3
"""Merge one asset's checksum line into a release's SHA256SUMS, or verify a published snapshot (SYS-REQ-016, SYS-REQ-067).

  python -m tools.release_sums [--replace-stale] SHA256SUMS ASSET
  python -m tools.release_sums --verify COMMIT SHA256SUMS ecosystem-requirements.json

The line has the format that `sha256sum` writes and the concentrator kit uses: the
64 lowercase hex digits of the asset's SHA-256, two spaces, the asset's file name and
LF. An absent SHA256SUMS is created with that line. A file that lacks the line gets
it appended; its own lines keep their bytes, and only a missing final newline is
added. A file that already has the identical line is not written. A file that names
the asset with another hash is refused with exit code 1, and nothing is written,
unless --replace-stale says that the release no longer carries the asset: then the
stale lines that name it are dropped, the other lines keep their bytes, and the new
line is appended.

--verify checks a release's snapshot and SHA256SUMS without writing anything: the
snapshot's line matches its bytes, the snapshot is valid against
requirements/ecosystem-requirements.schema.json and its scope is public, its members
are exactly the public members of requirements/sources.json in the checkout, each
appears once with a full commit and is not unknown, its builder is
svelderrainruiz/ecosystem, and both the builder commit and the
svelderrainruiz/ecosystem member's commit are COMMIT, the commit that the release
tag resolves to. It prints every failed rule and exits 1.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "requirements" / "sources.json"
BUILDER = "svelderrainruiz/ecosystem"
ENTRY = re.compile(r"([0-9A-Fa-f]{64}) [ *](.+)")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SNAPSHOT = "ecosystem-requirements.json"
REMEDY = ("if a whole-workflow rerun built new bytes (a new builtAt), delete {name} from the draft "
          "(gh release delete-asset <tag> {name}) and dispatch the workflow again; rerunning only the failed "
          "jobs reuses the built bytes")


class SumsError(ValueError):
    pass


def checksum_line(asset):
    name = asset.name
    if any(char in name for char in "\\\r\n"):
        raise SumsError("the asset name has a backslash or a line break")
    return f"{hashlib.sha256(asset.read_bytes()).hexdigest()}  {name}\n"


def read_text(sums):
    data = sums.read_bytes() if sums.exists() else b""
    try:
        return data, data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise SumsError(f"{sums.name} is not UTF-8 text") from error


def names(line, name):
    entry = ENTRY.fullmatch(line.removesuffix("\r"))
    return entry if entry and entry.group(2).removeprefix("./") == name else None


def merge(sums, asset, replace_stale=False):
    """Return "appended", "replaced" or "present"; raise SumsError, with SUMS untouched, on a conflict."""
    line = checksum_line(asset)
    digest, name = line[:64], asset.name
    data, text = read_text(sums)
    present, stale = False, False
    for existing in text.split("\n"):
        entry = names(existing, name)
        if entry and entry.group(1).lower() != digest:
            if not replace_stale:
                raise SumsError(f"{sums.name} already lists {name} with SHA-256 {entry.group(1)}, "
                                f"not {digest}; nothing was changed; " + REMEDY.format(name=name))
            stale = True
        elif entry:
            present = True
    if stale:
        data = "\n".join(part for part in text.split("\n") if not names(part, name)).encode("utf-8")
    elif present:
        return "present"
    separator = b"\n" if data and not data.endswith(b"\n") else b""
    sums.write_bytes(data + separator + line.encode("utf-8"))
    return "replaced" if stale else "appended"


def listed_members(sources):
    value = json.loads(sources.read_text(encoding="utf-8"))
    members = value.get("members") if isinstance(value, dict) else None
    if not isinstance(members, list):
        raise ValueError(f"{sources.name} has no members list")
    return {m.get("repository") for m in members if isinstance(m, dict) and m.get("visibility") == "public"}


def verify_release(sums, snapshot, release_commit, sources=SOURCES):
    """Return the failed rules of a published release's snapshot; an empty list means it passed."""
    problems = []
    if not COMMIT.fullmatch(release_commit or ""):
        problems.append(f"the release commit {release_commit!r} is not 40 or 64 lowercase hex digits")
    try:
        data, text = read_text(sums)
        if not sums.exists():
            raise SumsError(f"{sums.name} is absent")
        content = snapshot.read_bytes()
    except (SumsError, OSError) as error:
        return problems + [str(error)]
    digest = hashlib.sha256(content).hexdigest()
    lines = [entry.group(1).lower() for entry in (names(line, SNAPSHOT) for line in text.split("\n")) if entry]
    if len(lines) != 1:
        problems.append(f"{sums.name} lists {SNAPSHOT} {len(lines)} times, not once")
    elif lines[0] != digest:
        problems.append(f"{sums.name} lists {SNAPSHOT} with SHA-256 {lines[0]}, but its bytes have {digest}")
    try:
        value = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        return problems + [f"{SNAPSHOT} is not UTF-8 JSON: {error}"]
    from tests.test_requirements_schema import Validator, load
    validator = Validator(load("ecosystem-requirements.schema.json"))
    problems += [f"schema: {error}" for error in validator.errors(validator.root, value)]
    scope = value.get("scope") if isinstance(value, dict) else None
    if scope != "public":
        problems.append(f"the snapshot's scope is {scope}, not public")
    members = value.get("members") if isinstance(value, dict) else None
    members = [m for m in members if isinstance(m, dict)] if isinstance(members, list) else []
    seen = {}
    for member in members:
        repository = member.get("repository")
        seen[repository] = seen.get(repository, 0) + 1
        if not COMMIT.fullmatch(str(member.get("commit", ""))):
            problems.append(f"member {repository} has no full commit (40 or 64 hex digits)")
        if member.get("state") == "unknown" or member.get("level") == "UNKNOWN":
            reason = member.get("stateReason") or member.get("levelReason") or "no reason given"
            problems.append(f"member {repository} is unknown (state {member.get('state')}, "
                            f"level {member.get('level')}): {reason}")
    problems += [f"member {repository} appears {count} times, not once" for repository, count in seen.items() if count != 1]
    if not members:
        problems.append("the snapshot has no members")
    try:
        listed = listed_members(Path(sources))
    except (OSError, ValueError) as error:
        problems.append(f"the members of requirements/sources.json cannot be read: {error}")
    else:
        problems += [f"member {repository} listed in requirements/sources.json is missing"
                     for repository in sorted(listed - seen.keys())]
        problems += [f"member {repository} is not listed in requirements/sources.json"
                     for repository in sorted(seen.keys() - listed, key=str)]
    builder = value.get("builder") if isinstance(value, dict) else None
    builder = builder if isinstance(builder, dict) else {}
    if builder.get("repository") != BUILDER:
        problems.append(f"the snapshot names builder {builder.get('repository')}, not {BUILDER}")
    if builder.get("commit") != release_commit:
        problems.append(f"the snapshot was built from {builder.get('commit')}, not from the release commit {release_commit}")
    own = [m for m in members if m.get("repository") == BUILDER]
    if own and own[0].get("commit") != release_commit:
        problems.append(f"member {BUILDER} is at {own[0].get('commit')}, "
                        f"not at the release commit {release_commit}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools.release_sums", description=__doc__.splitlines()[0])
    parser.add_argument("sums", type=Path, help="the SHA256SUMS file; created when absent")
    parser.add_argument("asset", type=Path, help="the asset whose line is merged or verified")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--replace-stale", action="store_true",
                      help="the release no longer carries ASSET: replace a line that names it with another hash")
    mode.add_argument("--verify", metavar="COMMIT", help="verify a release's snapshot against the commit of its tag")
    args = parser.parse_args(argv)
    if args.verify is not None:
        problems = verify_release(args.sums, args.asset, args.verify)
        for problem in problems:
            print(f"release verify refused: {' '.join(problem.split())}", file=sys.stderr)
        if not problems:
            print(f"{args.asset.name}: verified against {args.sums.name} and commit {args.verify}")
        return 1 if problems else 0
    try:
        result = merge(args.sums, args.asset, args.replace_stale)
    except (SumsError, OSError) as error:
        print(f"release sums refused: {' '.join(str(error).split())}", file=sys.stderr)
        return 1
    done = {"appended": "appended", "replaced": "replaced its stale line", "present": "already listed, unchanged"}
    print(f"{args.sums.name}: {args.asset.name} {done[result]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
