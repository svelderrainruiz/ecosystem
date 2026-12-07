#!/usr/bin/env python3
"""Merge one asset's checksum line into a release's SHA256SUMS (SYS-REQ-016, SYS-REQ-067).

  python -m tools.release_sums SHA256SUMS ASSET

The line has the format that `sha256sum` writes and the concentrator kit uses: the
64 lowercase hex digits of the asset's SHA-256, two spaces, the asset's file name and
LF. An absent SHA256SUMS is created with that line. A file that lacks the line gets
it appended; its own lines keep their bytes, and only a missing final newline is
added. A file that already has the identical line is not written. A file that names
the asset with another hash is refused with exit code 1, and nothing is written.
"""
import argparse
import hashlib
import re
import sys
from pathlib import Path

ENTRY = re.compile(r"([0-9A-Fa-f]{64}) [ *](.+)")


class SumsError(ValueError):
    pass


def checksum_line(asset):
    name = asset.name
    if any(char in name for char in "\\\r\n"):
        raise SumsError("the asset name has a backslash or a line break")
    return f"{hashlib.sha256(asset.read_bytes()).hexdigest()}  {name}\n"


def merge(sums, asset):
    """Return "appended" or "present"; raise SumsError, with SUMS untouched, on a conflict."""
    line = checksum_line(asset)
    digest, name = line[:64], asset.name
    data = sums.read_bytes() if sums.exists() else b""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise SumsError(f"{sums.name} is not UTF-8 text") from error
    present = False
    for existing in text.split("\n"):
        entry = ENTRY.fullmatch(existing.removesuffix("\r"))
        if entry and entry.group(2).removeprefix("./") == name:
            if entry.group(1).lower() != digest:
                raise SumsError(f"{sums.name} already lists {name} with SHA-256 {entry.group(1)}, "
                                f"not {digest}; nothing was changed")
            present = True
    if present:
        return "present"
    separator = b"\n" if data and not data.endswith(b"\n") else b""
    sums.write_bytes(data + separator + line.encode("utf-8"))
    return "appended"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools.release_sums", description=__doc__.splitlines()[0])
    parser.add_argument("sums", type=Path, help="the SHA256SUMS file; created when absent")
    parser.add_argument("asset", type=Path, help="the asset whose line is merged")
    args = parser.parse_args(argv)
    try:
        result = merge(args.sums, args.asset)
    except (SumsError, OSError) as error:
        print(f"release sums refused: {' '.join(str(error).split())}", file=sys.stderr)
        return 1
    print(f"{args.sums.name}: {args.asset.name} {'appended' if result == 'appended' else 'already listed, unchanged'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
