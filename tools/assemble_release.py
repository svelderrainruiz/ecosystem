#!/usr/bin/env python3
"""Assemble the release set of a versioned release at a commit into one folder (SYS-REQ-010 to 016).

  python -m tools.assemble_release --ref REF --kit DIR --out DIR [--checkout DIR] [--pinned DIR]

REF is a commit, a tag or a branch of the checkout; the script resolves it to a full commit and reads every
tracked file from that commit with `git cat-file`, so the working tree's state does not reach the set. The
folder --out receives the assets below and SHA256SUMS:

  installer.exe, VM-TEST.md, vm-state.ps1   the installer kit, copied from --kit: the folder that
                                            tools/build-windows.ps1 built for REF, named by the first 12 digits
                                            of REF, its vm-state.ps1 equal to the committed source and its VM-TEST.md equal to
                                            the committed source plus the last line the builder appends (SYS-REQ-010)
  verify.zip                                one archive whose files are the tracked files under verify/ at the
                                            commit, byte-identical (SYS-REQ-011)
  nsis-3.13.zip                             the pinned files of installer/pins.json at the commit, each
  python-3.14.4-embed-amd64.zip             downloaded over https from its url and kept only when its sha256
  nptdms-1.14.0-py3-none-any.whl            equals the pin and its size, when the pin gives one (SYS-REQ-012, 014, 015);
  numpy-2.5.5-cp314-cp314-win_amd64.whl    a pin without an https url, or a file whose size differs from its
                                            pin's (1 GiB at most without one), is refused; a pin whose file name is not
                                            its own (or is a file of the set), and two pins naming one file, are
                                            refused before the first byte is downloaded
  build-windows.ps1                         tools/build-windows.ps1 at the commit, its raw bytes (SYS-REQ-013)
  SHA256SUMS                                one line per other asset, the form sha256sum writes: the
                                            digest, two spaces, the name and LF, the lines sorted by name
                                            (SYS-REQ-016)

A file that is in --pinned under the pinned name is reused when its sha256 equals the pin, so a second
assembly downloads nothing. The snapshot ecosystem-requirements.json (SYS-REQ-067) is not part of the set: the
workflow requirements-snapshot.yml attaches it to the draft release and merges its line into SHA256SUMS.
verify.zip is written with a fixed time stamp, one mode and sorted entry order, so two assemblies of one commit
produce the same bytes on every platform.

Exit codes: 0 for a complete set, 1 for a refusal (one line on stderr), 2 for a usage error. --kit and --out
are absolute paths without a link or a junction on their way; the kit is an existing folder of regular files
only, and --out, when it exists, is a folder. --out must be empty: the set is built in a folder beside it and
moved in only when it is complete, then every file is read back against SHA256SUMS and the folder's entry list,
so a refused assembly leaves --out empty and overwrites nothing.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import ssl
import stat
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ("installer.exe", "VM-TEST.md", "vm-state.ps1")
KIT_SOURCES = {"VM-TEST.md": "installer/VM-TEST.md", "vm-state.ps1": "installer/guest/vm-state.ps1"}
FIXED = (*KIT, "verify.zip", "build-windows.ps1")
SUMS = "SHA256SUMS"
HEX40 = re.compile(r"[0-9a-f]{40}")
TIME = (1980, 1, 1, 0, 0, 0)
MAX_DOWNLOAD = 1 << 30


class ReleaseError(ValueError):
    pass


def pins_at(checkout, commit):
    """Return the pins file of the commit, read as a Git blob; refuse a file that lacks a pin or a field."""
    raw = blob(checkout, commit, "installer/pins.json")
    try:
        pins = json.loads(raw.decode("utf-8"))
    except ValueError as error:
        raise ReleaseError(f"installer/pins.json at {commit[:12]} is not JSON: {error}") from None
    lacking = [key for key in ("nsis", "cpython", "wheels") if not isinstance(pins, dict) or key not in pins]
    if lacking or (isinstance(pins, dict) and not isinstance(pins["wheels"], list)):
        raise ReleaseError(f"installer/pins.json at {commit[:12]} lacks {', '.join(lacking) or 'a list of wheels'}; the set is not assembled")
    entries = [pins["nsis"], pins["cpython"]] + pins["wheels"]
    for entry in entries:
        for field in ("url", "sha256"):
            if not isinstance(entry, dict) or field not in entry:
                raise ReleaseError(f"installer/pins.json at {commit[:12]}: a pinned file names no {field}; the set is not assembled")
        if not isinstance(entry["url"], str) or urllib.parse.urlsplit(entry["url"]).scheme != "https":
            raise ReleaseError(f"installer/pins.json at {commit[:12]} names no https url for every pinned file ({entry.get('name') or str(entry['url'])[:40]}); the set is not assembled")
        if not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise ReleaseError(f"installer/pins.json at {commit[:12]} names a sha256 that is not 64 hex digits for every pinned file; the set is not assembled")
        if "size" in entry and (not isinstance(entry["size"], int) or entry["size"] < 1):
            raise ReleaseError(f"installer/pins.json at {commit[:12]} names a size that is not a positive integer for every pinned file; the set is not assembled")
    return entries


def blob_chunks(checkout, commit, path):
    """Yield the bytes of PATH as Git stores them at COMMIT in chunks read from `git cat-file` (a blob, which no setting of the
    machine changes); a path the commit does not track raises ReleaseError once Git has ended."""
    git = subprocess.Popen(["git", "-c", "core.autocrlf=false", "-C", str(checkout), "cat-file", "-p", f"{commit}:{path}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while chunk := git.stdout.read(1 << 20):
            yield chunk
    finally:
        git.stdout.close()
        if git.wait():
            raise ReleaseError(f"{path} is not a tracked file of commit {commit[:12]} in {checkout}")




def blob(checkout, commit, path):
    """Return the bytes of PATH as Git stores them at COMMIT (for the small text files of the set); a file of any size is
    read through blob_chunks."""
    return b"".join(blob_chunks(checkout, commit, path))


def resolve(checkout, ref):
    if not ref:
        raise ReleaseError("no ref given")
    result = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
                            capture_output=True, text=True)
    commit = result.stdout.strip()
    if result.returncode or not HEX40.fullmatch(commit):
        raise ReleaseError(f"{ref!r} is not a commit, tag or branch of {checkout}")
    return commit


def tracked(checkout, commit, prefix):
    """Return the names of the files the commit tracks under PREFIX; a link or a submodule there is refused by name."""
    result = subprocess.run(["git", "-C", str(checkout), "ls-tree", "-r", "-z", commit, "--", prefix],
                             capture_output=True, text=True, check=True)
    names = []
    for entry in filter(None, result.stdout.split("\0")):
        head, path = entry.split("\t", 1)
        mode, kind, _ = head.split()
        if mode not in ("100644", "100755") or kind != "blob":
            raise ReleaseError(f"{path} at {commit[:12]} is not a regular file (mode {mode}); the set is not assembled")
        names.append(path)
    return sorted(names)


def sha256(path):
    """Return the SHA-256 of the file at PATH, read in chunks of 1 MiB, so a file of any size is hashed."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def pin_name(pin):
    """Return the file name of a pin: the last path segment of its url (one segment of letters, digits, dot, dash and underscore; `..`, a separator, a file of the set that the script writes itself or SHA256SUMS is refused)."""
    # The last segment of the url's path (a url separates its segments with "/" alone, on every platform; a trailing
    # "/" gives an empty name, refused by the line that follows).
    name = urllib.parse.urlparse(pin["url"]).path.rsplit("/", 1)[-1]
    if not name:
        raise ReleaseError(f"the pin {pin['url']} ends with a slash and names no file")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) or name in (SUMS, *FIXED):
        raise ReleaseError(f"the pin {pin['url']} has no file name of its own (letters, digits, dot, dash and underscore only; never the name of a file the set holds without the pins: a kit file, verify.zip, build-windows.ps1 or SHA256SUMS)")
    return name


def pin_names(pins):
    """Return the file names of the pins, checked before the first byte is downloaded; two pins naming one file are refused."""
    names = [pin_name(pin) for pin in pins]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ReleaseError(f"two pins of installer/pins.json name the same file ({', '.join(twice)}); the set is not assembled")
    return names


def fetch(pin, out, pinned):
    """Return the pinned file in OUT, reused from OUT or PINNED or downloaded; a file of another sha256 is removed."""
    name = pin_name(pin)
    size = pin.get("size")
    for folder in (pinned, out) if pinned else (out,):
        candidate = folder / name
        if candidate.is_file() and sha256(candidate) == pin["sha256"]:
            if folder != out:
                shutil.copyfile(candidate, out / name)
            return name
    request = urllib.request.Request(pin["url"], headers={"User-Agent": "tools.assemble_release"})
    limit = size if size is not None else MAX_DOWNLOAD
    partial = out / (name + ".part")
    try:
        with urllib.request.urlopen(request, timeout=120, context=ssl.create_default_context()) as answer, partial.open("wb") as target:
            received = 0
            while chunk := answer.read(1 << 16):
                received += len(chunk)
                if received > limit:
                    raise ReleaseError(f"{name} from {pin['url']} is larger than {'the size of its pin' if size is not None else f'{MAX_DOWNLOAD} bytes'}; "
                                       f"the file is removed and the set is not assembled")
                target.write(chunk)
            declared = answer.headers.get("Content-Length", "")
            # The loop above read the stream to its end (a read that returned nothing); a server that declares a length is
            # compared with it here, one that declares none is judged by the size of its pin and by its sha256 below.
            if declared.isdigit() and received != int(declared):
                raise ReleaseError(f"{name} from {pin['url']} holds {received} bytes where its server declares {declared}; "
                                   f"the file is removed and the set is not assembled")
    except OSError as error:
        partial.unlink(missing_ok=True)
        raise ReleaseError(f"{name} cannot be downloaded from {pin['url']}: {error}") from None
    except ReleaseError:
        partial.unlink(missing_ok=True)
        raise
    held = partial.stat().st_size
    if size is not None and held != size:
        partial.unlink(missing_ok=True)
        raise ReleaseError(f"{name} from {pin['url']} has {held} bytes after the download, the pin names {size}; "
                           f"the file is removed and the set is not assembled")
    if sha256(partial) != pin["sha256"]:
        partial.unlink(missing_ok=True)
        raise ReleaseError(f"{name} from {pin['url']} does not match its pin (sha256 {pin['sha256'][:12]}...); "
                           f"the file is removed and the set is not assembled")
    partial.replace(out / name)
    return name


def verify_archive(checkout, commit, out):
    """Write the tracked files under verify/ at COMMIT into OUT, one zip entry per file, every field of each entry set here.

    TIME is the earliest time a zip entry can hold and is fixed, so the archive's bytes depend on neither the clock of the
    assembly nor on a default of the machine; the unit test compares two assemblies and reads the entries' fields back.
    """
    files = tracked(checkout, commit, "verify/")
    if not files:
        raise ReleaseError(f"commit {commit[:12]} tracks no file under verify/")
    with zipfile.ZipFile(out, "w") as archive:
        for path in files:
            info = zipfile.ZipInfo(path.removeprefix("verify/"), TIME)
            # Every field of the entry is set here, so the archive's bytes depend on no default of the machine.
            info.date_time = TIME
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            # The blob is streamed from Git into the entry in chunks, so a file of any size is written (the same bytes as a
            # whole read: the unit test compares two assemblies and the entries' fields).
            with archive.open(info, "w") as entry:
                for chunk in blob_chunks(checkout, commit, path):
                    entry.write(chunk)
def link_info(info):
    """Return whether INFO, the entry os.lstat read (the entry itself, never its target), is a symbolic link, a junction or any other reparse point."""
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0)) or bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def plain(path, what, must_exist=False):
    """Refuse a relative PATH, a link or a junction on its way (PATH itself and every parent), or a PATH that exists and is not a folder (or, with MUST_EXIST, is missing); the files of the set are read where they are, not through another place."""
    if not path.is_absolute():
        raise ReleaseError(f"--{what} {path} must be an absolute path")
    for part in (path, *path.parents):
        try:
            info = os.lstat(part)
        except (FileNotFoundError, NotADirectoryError):
            if must_exist:
                raise ReleaseError(f"--{what} {path} is not a folder") from None
            continue  # a missing part, or a part below a file (Linux answers ENOTDIR where Windows answers "not found"), is no link; --out and its parents may not exist yet
        if link_info(info):
            raise ReleaseError(f"{part} on the way to the {what} folder is a link or a junction; the set is not assembled")
        if not stat.S_ISDIR(info.st_mode):
            raise ReleaseError(f"--{what} {path} is not a folder")


def check_kit(checkout, commit, kit):
    """Refuse a kit that is not the one tools/build-windows.ps1 built for COMMIT.

    installer/guest/vmkit.py names the kit folder by the first 12 digits of the commit and copies the commit's two
    text sources into it, VM-TEST.md ending with the line `built from: <commit>`; installer.exe is the builder's output,
    which a second build of one commit reproduces byte for byte, so it is checked as a Windows executable only.
    """
    plain(kit, "kit", must_exist=True)
    if kit.name != commit[:12]:
        raise ReleaseError(f"the kit folder {kit.name} is not named by the first 12 digits of commit {commit[:12]}, as tools/build-windows.ps1 names it")

    def held(name):
        try:
            return stat.S_ISREG(os.lstat(kit / name).st_mode) and (kit / name).stat().st_size > 0
        except OSError:
            return False
    missing = [name for name in KIT if not held(name)]
    if missing:
        raise ReleaseError(f"the kit {kit} lacks {', '.join(missing)} or holds it as a link (build it first: tools/build-windows.ps1 -Ref {commit})")
    # The builder copies the files of its checkout, whose line ends Git sets per machine (CRLF where core.autocrlf is true).
    sources = {name: blob(checkout, commit, path).replace(b"\r\n", b"\n") for name, path in KIT_SOURCES.items()}
    sources["VM-TEST.md"] += f"built from: {commit}\n".encode("ascii")
    for name, content in sources.items():
        if (kit / name).read_bytes().replace(b"\r\n", b"\n") != content:
            raise ReleaseError(f"the kit {kit} holds a {name} that is not the one installer/guest/vmkit.py builds for commit {commit[:12]}")
    if (kit / "installer.exe").read_bytes()[:2] != b"MZ":
        raise ReleaseError(f"the kit {kit} holds an installer.exe that is not a Windows executable")


def assemble(ref, kit, out, checkout=ROOT, pinned=None):
    """Write the release set of REF into OUT; return the commit and the names of the assets."""
    commit = resolve(checkout, ref)
    check_kit(checkout, commit, kit)
    plain(out, "out")
    out.mkdir(parents=True, exist_ok=True)
    held = sorted(p.name for p in out.iterdir())
    if held:
        raise ReleaseError(f"--out {out} is not empty ({len(held)} entries: {', '.join(held[:8])}{'; and ' + str(len(held) - 8) + ' more' if len(held) > 8 else ''}); choose an empty folder: no file is overwritten")
    work = out.parent / f"{out.name}.partial"
    if work.exists():
        raise ReleaseError(f"{work} is left by an assembly that did not end; remove it and run again")
    work.mkdir()
    try:
        pins = pins_at(checkout, commit)
        pin_names(pins)
        names = list(FIXED)
        for name in KIT:
            (work / name).write_bytes((kit / name).read_bytes())
        verify_archive(checkout, commit, work / "verify.zip")
        (work / "build-windows.ps1").write_bytes(blob(checkout, commit, "tools/build-windows.ps1"))
        for pin in pins:
            names.append(fetch(pin, work, pinned))
        lines = "".join(f"{sha256(work / name)}  {name}\n" for name in sorted(names))
        (work / SUMS).write_bytes(lines.encode("ascii"))
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    for name in sorted(names + [SUMS]):
        try:
            (work / name).replace(out / name)
        except OSError as error:
            for moved in names + [SUMS]:
                (out / moved).unlink(missing_ok=True)
            shutil.rmtree(work, ignore_errors=True)
            raise ReleaseError(f"the file {name} could not be moved into {out} ({error}); the files moved before it are removed again and the set is not assembled") from None
    expected = sorted(names + [SUMS])
    absent = [name for name in expected if not (out / name).is_file() or not (out / name).stat().st_size]
    if absent:
        raise ReleaseError(f"{len(absent)} of the {len(names) + 1} files of the set are missing or empty in {out}: {', '.join(absent)}")
    lines = dict(reversed(line.split("  ", 1)) for line in (out / SUMS).read_text(encoding="ascii").splitlines())
    wrong = [name for name in names if sha256(out / name) != lines.get(name)]
    extra = sorted({entry.name for entry in out.iterdir()} - set(expected))
    if wrong or extra:
        for name in expected:
            (out / name).unlink(missing_ok=True)
        raise ReleaseError(f"the files read back from {out} differ from SHA256SUMS ({', '.join(wrong) or 'none'}) or are not part of the set ({', '.join(extra) or 'none'}); the files are removed and the set is not assembled")
    work.rmdir()
    return commit, sorted(names)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools.assemble_release", description=__doc__.splitlines()[0])
    parser.add_argument("--ref", required=True, help="the commit, tag or branch of the released tree")
    parser.add_argument("--kit", type=Path, required=True, help="the folder holding installer.exe, VM-TEST.md and vm-state.ps1")
    parser.add_argument("--out", type=Path, required=True, help="the folder that receives the assets and SHA256SUMS")
    parser.add_argument("--checkout", type=Path, default=ROOT, help="the Git checkout the commit is read from (default: this repository)")
    parser.add_argument("--pinned", type=Path, help="a folder holding downloaded pinned files, reused when their sha256 matches")
    args = parser.parse_args(argv)
    try:
        commit, names = assemble(args.ref, args.kit, args.out, args.checkout, args.pinned)
    except (ReleaseError, OSError) as error:
        print(f"release set refused: {' '.join(str(error).split())}", file=sys.stderr)
        return 1
    for name in names:
        print(f"{name}  {(args.out / name).stat().st_size} bytes")
    print(f"{args.out / SUMS}  {len(names)} lines; the release set of {commit} is in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
