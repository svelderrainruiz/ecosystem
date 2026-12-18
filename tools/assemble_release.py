#!/usr/bin/env python3
"""The parts of the release set of a versioned release at a commit (SYS-REQ-010 to 016), with the rule that refuses a bad part.

The command that assembles the set from them (--ref, --kit and --out; the next commit of this series) calls these functions:

  blob, tracked, sha256  the files of the commit as Git stores them (`git cat-file`, `git ls-tree`): bytes that no setting of
                         the machine (core.autocrlf, filters) changes, read in chunks so a file of any size is handled; a link
                         or a submodule under the prefix is refused by name
  pins_at                installer/pins.json at the commit: nsis, cpython and the wheels, each naming an https url and a sha256
                         of 64 hex digits, its size (when given) a positive integer (SYS-REQ-012, 014, 015)
  pin_name, pin_names    the file name of a pin, the last path segment of its url (letters, digits, dot, dash and underscore;
                         `..`, a separator, a file of the set or SHA256SUMS is refused); two pins naming one file are refused
                         before the first byte is downloaded
  fetch                  the pinned file, reused from --pinned or the work folder when its sha256 equals the pin, else downloaded
                         over https with a size limit read during the download, compared with the length its server declares and
                         with the pin's size, kept only when its sha256 equals the pin; a refused file is removed
  verify_archive         verify.zip: the tracked files under verify/ at the commit, one entry per file, every field of each entry
                         set here and each blob streamed from Git into its entry in chunks, so two assemblies of one commit
                         write the same bytes on every platform (SYS-REQ-011)

Every refusal raises ReleaseError with one line that names the part and its rule.
"""
import hashlib
import json
import re
import shutil
import ssl
import subprocess
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ("installer.exe", "VM-TEST.md", "vm-state.ps1")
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
