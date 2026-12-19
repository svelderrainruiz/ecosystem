#!/usr/bin/env python3
"""Check the package index of this repository, or list a built package in it (SYS-REQ-085, a row the same pull request adds).

  python -m tools.package_index check [--assets <folder of a release's files>]
  python -m tools.package_index add --name NAME --version VERSION --file PACKAGE --tag TAG
                                      [--labview GATE] [--requires RULE ...] [--assets FOLDER] [--dry-run]

`check` reads and writes nothing. `add` writes one entry file (the step of a release that ships a
package, run by the one who makes the release); `--dry-run` takes the same steps without the write (the lock
is taken and released, the entry is built and checked) and prints that file.

The index is the folder `packages/` of this repository, read by lvpm as the source
`github:svelderrainruiz/ecosystem`: one TOML file per package name, in the format of the entry
files of labview-package-manager/package-index. The rules below are the ones lvpm applies to
such a file when it reads an index (crates/lvpm-core/src/community.rs, project.rs, version.rs
and fetch.rs at lvpm 6e70699e); this script applies them without a network: it reads files
only, and `add` writes one file into `packages/`, the folder beside `tools/` (this file's folder), a path
taken from no argument and no environment variable; a name with a path separator or a colon is refused.

An entry file:
- is `packages/<key>.toml`, where `key` is the package name with its ASCII capital letters in
  lower case (`name_key`) and can be a file name lvpm accepts (`listable_key`: the name is not
  empty, does not end in a dot, and its stem is not a Windows device name);
- holds the keys `name`, `github` and `version` and no other key; `github` is `owner/repo`
  (one slash, two parts) and, in this index, names this repository,
  `svelderrainruiz/ecosystem` (the comparison ignores ASCII case);
- holds at least one `[[version]]` table whose keys are among `version`, `url`, `sha256`,
  `labview` and `requires`: `version` is a whole version as lvpm reads one (digits and dots, an
  optional alphanumeric tail such as `0.1.0alpha1`, an optional trailing `-N`; `is_version`)
  and no two tables name the same version (by lvpm's reading: `1.0.0` and `1.0.0.0` are one);
  `url` is `https://github.com/<publisher>/releases/download/<tag>/<file>`: exactly one tag
  segment and one file segment, neither empty, `.` or `..`, no `%`, no user information, no
  query and no fragment and no control character (`is_release_file`; the file's extension is
  not part of the rule; this index also refuses a backslash, which is no file name character
  where its packages are built); `sha256` is 64 hexadecimal digits, the digest of the file the url
  names; `labview` (optional) is a non-empty string; `requires` (optional) is a list of
  rules, each a package name alone or followed by `>` or `>=` and a version whose first
  character is a digit, the form lvpm reads (`bar`, `bar >=2`; `parse_requirement`).

`check` reads every file of the folder and exits 0 when each one passes; any other result
prints every refused file with its cause and exits 1. The folder may hold no entry file
(then `check` reports 0 entry files) and may hold only `.toml` files besides `.gitkeep` and the
lock file `.lock`; a sub-folder or a file of another name is refused. With `--assets`, the folder of a release's
downloaded files, each version's url must name a file of the folder whose SHA-256 equals the
entry's `sha256`; without it the digests are not compared.

`add` lists one package file: it computes the file's SHA-256, writes the entry file of its
name or extends an existing one that passes `check`, refuses a version the file already
lists, and writes the file with LF line ends. The url is built from the tag and the file's
name; nothing is read from the network and the package file itself is not opened beyond the
digest. Exit 0 is a written file, 1 a refusal that names its cause, 2 a usage error.

Two `add` runs never overwrite one another. On one checkout, `add` holds the lock file
`packages/.lock` while it runs (created exclusively; a second `add` is refused while the first
one runs and says so), reads the entry file it extends from disk under the lock, writes the new
text to a temporary file and renames it over the entry file in one step, so that no reader sees
a half-written file. The lock is one held by the operating system on the lock file, so it is
released when the process ends, however it ended (a normal end, an error, an interrupt from the
keyboard, a kill), and a run that ended never blocks the next one; the lock file itself stays in
the folder, empty, and is ignored by git and by `check` (by name). The temporary file is never an
entry file (`check` refuses it by name) and is ignored by git (the
root `.gitignore` names both). Two checkouts that list packages at the same time are reconciled
by git: an entry file is a file of the repository, so two different texts of one entry file are
a merge conflict, never a silent overwrite. An extended entry file is written whole, with every
digest in lower-case (lvpm reads either case), so a digest written in capital letters in the
extended file comes back in lower-case.
"""
import argparse
import ctypes
import hashlib
import json
import os
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ROOT / "packages"
PUBLISHER = "svelderrainruiz/ecosystem"
LOCK_NAME = ".lock"
PREFIX_PATH = f"/{PUBLISHER}/releases/download/"
PREFIX = f"https://github.com{PREFIX_PATH}"
TOP_LEVEL_KEYS = {"name", "github", "version"}
VERSION_KEYS = {"version", "url", "sha256", "labview", "requires"}
REQUIRED_VERSION_KEYS = {"version", "url", "sha256"}
HEX = re.compile(r"[0-9A-Fa-f]{64}")
DEVICE_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
CONTROL = {chr(i) for i in range(32)} | {chr(127)}


class Refused(ValueError):
    pass


def name_key(name):
    """The file key of a package name: ASCII capital letters in lower case, the rest unchanged (lvpm `name_key`)."""
    return "".join(c.lower() if "A" <= c <= "Z" else c for c in name)


def installable(name):
    """Whether the name can be a file name lvpm accepts: not empty, not ending in a dot, its stem not a device name;
    this index also refuses a path separator, a colon and the names `.` and `..`, so that a name never leaves the folder."""
    stem = name.split(".")[0]
    return (bool(name) and not name.endswith(".") and stem.lower() not in DEVICE_NAMES
            and name not in (".", "..") and not any(c in name for c in "/\\:"))


RULE = re.compile(r"([^><\s]+)(?:\s*(>=|>)\s*(\S+))?", re.ASCII)
VERSION_START = re.compile(r"\d[0-9a-z.\-]*", re.I | re.ASCII)


def rule_form(rule):
    """Whether `rule` is one requirement as lvpm reads an item of `requires` (src-community.rs,
    `parse_requirement`): a package name that can be listed, alone or followed by `>` or `>=` and a
    version whose first character is an ASCII digit (`bar`, `bar >=2`, `bar>=2.0`). Anything else
    (`bar =2`, `bar >=?`, an empty name) is refused there as unreadable, so it is refused here. The
    whole rule must match: an operator without a version (`bar >`, `bar >=`) and a version that does
    not start with a digit (`bar >=x`) are refused."""
    found = RULE.fullmatch(rule)
    if found is None or not installable(found[1]):
        return False
    return found[2] is None or bool(VERSION_START.fullmatch(found[3]))


def whole_version(version):
    """lvpm `is_version`: digits and dots, an optional alphanumeric tail, an optional trailing `-N` of digits."""
    core = version
    if "-" in version:
        head, tail = version.rsplit("-", 1)
        if tail and tail.isdigit() and tail.isascii():
            core = head
    return bool(core) and core[0].isascii() and core[0].isdigit() and all(c.isascii() and (c.isalnum() or c == ".") for c in core)


def version_key(version):
    """lvpm `Version::parse` and its equality (src/version.rs): `-` and `.` both separate components; the release
    numbers are the leading digits of the components up to and including the first one with a non-numeric tail
    (a component without leading digits counts as 0 there, as in lvpm, so `1.alpha` and `1.0.alpha` are one), and
    that tail and every component after it are the pre-release text, in pieces of letters (text, case ignored)
    and digits (integers), anything else only separating; two versions are one when their release numbers are
    equal (a missing trailing component counts as 0) and their pre-release pieces are equal or both absent."""
    components = version.replace("-", ".").split(".")
    digits = [re.match(r"\d*", component, re.ASCII).group(0) for component in components]
    tailed = next((i for i, component in enumerate(components) if len(digits[i]) != len(component)), len(components))
    numbers = [int(d or 0) for d in digits[:tailed + 1]]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    pre = None
    if tailed < len(components):
        tail = ".".join([components[tailed][len(digits[tailed]):], *components[tailed + 1:]])
        pre = tuple(("text", piece.lower()) if piece[0].isalpha() else ("number", int(piece))
                    for piece in re.findall(r"[a-z]+|\d+", tail, re.I | re.ASCII))
    return tuple(numbers), pre


def release_file(url):
    """lvpm `is_release_file`: the publisher's download prefix, one tag and one file segment, neither empty, `.` or `..`.

    A rule on the text of the url only: no request is made, so it says nothing about the release or the file."""
    if any(c in CONTROL for c in url):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https" or parts.netloc.lower() != "github.com" or parts.username or parts.password:
        return False
    if parts.query or parts.fragment:
        return False
    if not parts.path.lower().startswith(PREFIX_PATH.lower()):
        return False
    rest = parts.path[len(PREFIX_PATH):]
    if "%" in rest or "\\" in url or rest.count("/") != 1:
        return False
    tag, _, file = rest.partition("/")
    return tag not in ("", ".", "..") and file not in ("", ".", "..")


def read_entry(key, path):
    """The entry file at `path`, read against the rules; raises Refused naming the first cause."""
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{path.name}: cannot be read ({error.__class__.__name__})") from None
    try:
        table = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise Refused(f"{path.name}: not TOML ({' '.join(str(error).split())})") from None
    unknown = sorted(set(table) - TOP_LEVEL_KEYS)
    if unknown:
        raise Refused(f"{path.name}: unknown key {unknown[0]!r}")
    for key_ in ("name", "github"):
        if key_ not in table:
            raise Refused(f"{path.name}: {key_} is missing")
    name, github = table["name"], table["github"]
    if not isinstance(name, str) or not name:
        raise Refused(f"{path.name}: name is not a non-empty string")
    if not installable(name):
        raise Refused(f"{path.name}: {name!r} cannot be a file name")
    if name_key(name) != key:
        raise Refused(f"{path.name}: the name {name!r} does not match the file name")
    if not isinstance(github, str) or "/" not in github or any(not part for part in github.split("/", 1)):
        raise Refused(f"{path.name}: github is not owner/repo")
    if github.lower() != PUBLISHER:
        raise Refused(f"{path.name}: github names {github}, not {PUBLISHER}")
    versions = table.get("version", [])
    if not isinstance(versions, list) or not versions:
        raise Refused(f"{path.name}: no [[version]] table")
    seen = {}
    for index, row in enumerate(versions, 1):
        where = f"{path.name}: version {index}"
        if not isinstance(row, dict):
            raise Refused(f"{where}: not a table")
        unknown = sorted(set(row) - VERSION_KEYS)
        if unknown:
            raise Refused(f"{where}: unknown key {unknown[0]!r}")
        missing = sorted(REQUIRED_VERSION_KEYS - set(row))
        if missing:
            raise Refused(f"{where}: {missing[0]} is missing")
        version, url, digest = row["version"], row["url"], row["sha256"]
        if not isinstance(version, str) or not whole_version(version):
            raise Refused(f"{where}: {version!r} is not a whole version")
        if version_key(version) in seen:
            raise Refused(f"{where}: the version {version} is already listed as {seen[version_key(version)]}")
        seen[version_key(version)] = version
        if not isinstance(url, str) or not release_file(url):
            raise Refused(f"{where}: the url is not a release file of {PUBLISHER}")
        if not isinstance(digest, str) or not HEX.fullmatch(digest):
            raise Refused(f"{where}: sha256 is not 64 hexadecimal digits")
        if "labview" in row and (not isinstance(row["labview"], str) or not row["labview"]):
            raise Refused(f"{where}: labview is not a non-empty string")
        rules = row.get("requires", [])
        if "requires" in row and (not isinstance(rules, list) or not all(isinstance(r, str) and r for r in rules)):
            raise Refused(f"{where}: requires is not a list of non-empty strings")
        if any(not rule_form(rule) for rule in rules):
            raise Refused(f"{where}: requires holds {next(r for r in rules if not rule_form(r))!r}, which is not a "
                          "rule lvpm reads: a package name, or a name, > or >= and a version")
    return {"name": name, "github": github, "versions": versions}


def sha256_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_folder(folder, assets=None):
    """Every entry file of `folder` (a copy of `packages/`); returns the list of problems."""
    problems = []
    if not folder.is_dir():
        return [f"{folder.name}: not a folder"]
    try:
        paths = sorted(folder.iterdir())
    except OSError as error:
        return [f"{folder.name}: cannot be read ({error.strerror or error.__class__.__name__})"]
    for path in paths:
        if path.name in (".gitkeep", LOCK_NAME) and path.is_file():
            continue
        if path.is_dir():
            problems.append(f"{path.name}: a sub-folder is not an entry file")
        elif not path.is_file():
            problems.append(f"{path.name}: not a regular file")
        elif not path.name.endswith(".toml"):
            problems.append(f"{path.name}: not a .toml file")
        else:
            problems.extend(check_entry(path, assets))
    return problems


def check_entry(path, assets=None):
    key = path.name[: -len(".toml")]
    try:
        entry = read_entry(key, path)
    except Refused as error:
        return [str(error)]
    problems = []
    if assets is not None:
        for row in entry["versions"]:
            file = Path(assets) / row["url"].rsplit("/", 1)[1]
            if not file.is_file():
                problems.append(f"{path.name}: version {row['version']}: {file.name} is not a file of the assets folder")
            else:
                try:
                    digest = sha256_of(file)
                except OSError as error:
                    digest = None
                    problems.append(f"{path.name}: version {row['version']}: {file.name} cannot be read "
                                    f"({error.strerror or error.__class__.__name__})")
                if digest is not None and digest != row["sha256"].lower():
                    problems.append(f"{path.name}: version {row['version']}: the digest of {file.name} is not sha256")
    return problems


def render(entry):
    """The entry as TOML text with LF line ends (the same data, written in one fixed order).

    A basic string of TOML is escaped like a string of JSON (the quote, the backslash and the control characters),
    so `json.dumps` writes it; the tests read every written file back with `tomllib`, rules with a quote, a new
    line and a backslash among them."""
    quote = lambda text: json.dumps(text, ensure_ascii=False)
    lines = [f"name = {quote(entry['name'])}", f"github = {quote(entry['github'])}"]
    for row in entry["versions"]:
        lines += ["", "[[version]]", f"version = {quote(row['version'])}", f"url = {quote(row['url'])}",
                  f"sha256 = {quote(row['sha256'].lower())}"]
        if "labview" in row:
            lines.append(f"labview = {quote(row['labview'])}")
        if "requires" in row:
            lines.append(f"requires = [{', '.join(quote(r) for r in row['requires'])}]")
    return "\n".join(lines) + "\n"


def index_path(folder, name):
    """The entry file of `name` in the index folder (lvpm reads one file per name, named by the lower-case name)."""
    return folder / f"{name_key(name)}.toml"


def build_entry(folder, name, version, file, tag, labview=None, requires=()):
    """The entry file `add` would write: every refusal checked, nothing written; returns (path, created, entry).

    The url is built from the tag and the file name and checked as text by `release_file`; whether the release
    holds the file is not read here (the command reads nothing from the network): `check --assets` compares
    each sha256 with the downloaded files of the release."""
    if not installable(name):
        raise Refused(f"{name!r} cannot be a file name lvpm accepts")
    if not whole_version(version):
        raise Refused(f"{version!r} is not a whole version")
    if tag in ("", ".", "..") or "/" in tag or "\\" in tag:
        raise Refused(f"the tag {tag!r} is not one path segment")
    if file.name in ("", ".", "..") or "/" in file.name or "\\" in file.name:
        raise Refused(f"the file name {file.name!r} is not one path segment")
    if not file.is_file():
        raise Refused(f"{file} is not a file")
    for text in (name, version, tag, file.name, labview, *requires):
        if text is not None and any(ord(c) < 32 or ord(c) == 127 for c in text):
            raise Refused(f"{text!r} holds a control character")
    for rule in requires:  # after the control characters: every rule has the form lvpm reads
        if not rule_form(rule):
            raise Refused(f"{rule!r} is not a rule lvpm reads: a package name, or a name, > or >= and a version")
    try:
        digest = sha256_of(file)
    except OSError as error:
        raise Refused(f"{file} cannot be read: {error.strerror} (operating system error {error.errno})") from None
    url = f"{PREFIX}{tag}/{file.name}"
    if not release_file(url):
        raise Refused(f"{url} is not a release file of {PUBLISHER}")
    key = name_key(name)
    path = index_path(folder, name)
    if path.parent.resolve() != folder.resolve():
        raise Refused(f"{name!r} does not name a file of the index folder")
    created = not path.exists()
    if created:
        entry = {"name": name, "github": PUBLISHER, "versions": []}
    else:
        entry = read_entry(key, path)  # an existing file is extended only when it passes the rules
        if entry["name"] != name:
            raise Refused(f"{path.name} lists the package {entry['name']!r}, not {name!r}")
    if any(version_key(row["version"]) == version_key(version) for row in entry["versions"]):
        listed = next(row["version"] for row in entry["versions"] if version_key(row["version"]) == version_key(version))
        raise Refused(f"{path.name}: the version {version} is already listed as {listed}")
    row = {"version": version, "url": url, "sha256": digest}
    if labview is not None:
        row["labview"] = labview
    if requires:
        row["requires"] = list(requires)
    entry["versions"].append(row)
    return path, created, entry


LOCK_RANGE = 0x7FFFFFFF  # Windows locks a range of bytes: this one reaches beyond any size of the lock file


def lock_file(descriptor):
    """Lock the open lock file for this process alone, without waiting; raises OSError when another open file holds
    it. On Windows the range starts at byte 0 and covers any size the file can take, so no byte of it is left
    unlocked; on the other systems the whole open file is locked."""
    if os.name == "nt":
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, LOCK_RANGE)
    else:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock_file(descriptor):
    """Release the lock of `lock_file` on the same open file."""
    if os.name == "nt":
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, LOCK_RANGE)
    else:
        fcntl.flock(descriptor, fcntl.LOCK_UN)


NETWORK_FILESYSTEMS = ("nfs", "nfs4", "cifs", "smbfs", "ncpfs", "sshfs", "fuse.sshfs", "glusterfs", "afs", "9p")


def mount_type(path, lines):
    """The file system type of the mount that holds `path` on a Linux system, read from the lines of
    /proc/self/mountinfo: the mount point is the fifth field of the line (spaces are written \\040), the type the
    first field after " - "; of the mounts that hold the path, the one with the longest mount point is taken
    ("/data" does not hold "/database"). None when no line holds the path."""
    best = None
    for line in lines:
        head, separator, tail = line.partition(" - ")
        fields = head.split()
        if not separator or len(fields) < 5 or not tail.split():
            continue
        mount = fields[4].replace("\\040", " ")
        if path == mount or path.startswith(mount.rstrip("/") + "/"):
            if best is None or len(mount) > len(best[0]):
                best = (mount, tail.split()[0])
    return None if best is None else best[1]


def network_share(folder):
    """Where the resolved `folder` stands on a network share, the name of that share; None on a local disk, and
    on a system whose answer is not read.

    Windows: the drive type of the kernel (DRIVE_REMOTE for a UNC path or a mapped drive). Linux: the type of
    the mount, from /proc/self/mountinfo; the file systems that are reached over a network are named in
    NETWORK_FILESYSTEMS. Other systems (macOS and the rest): None, as the standard library reads no mount
    table there."""
    path = folder.resolve()
    if os.name != "nt":
        try:
            with open("/proc/self/mountinfo", encoding="utf-8") as table:
                kind = mount_type(str(path).replace("\\", "/"), table.read().splitlines())
        except OSError as error:
            if sys.platform.startswith("linux"):  # the kernel's table exists there; unreadable is not "no share"
                raise Refused(f"the mount table /proc/self/mountinfo cannot be read ({error.strerror}), so whether "
                               f"{folder} is on a network share is unknown") from None
            return None
        return kind if kind in NETWORK_FILESYSTEMS else None
    kernel = getattr(ctypes, "windll", None)  # the Windows API; absent when the module has none
    if kernel is None:
        return None
    drive = os.path.splitdrive(path)[0]
    return drive if kernel.kernel32.GetDriveTypeW(drive + "\\") == 4 else None  # DRIVE_REMOTE


def refuse_share(folder):
    """Raise Refused when the folder stands on a network share, where an operating system's lock is not assured;
    `add` calls it before the folder is made, so nothing of the folder is created or touched on a share."""
    share = network_share(folder)
    if share is not None:
        raise Refused(f"{folder} is on a network share ({share}); the index is written on one machine's local disk")


def take_lock(folder):
    """Open the lock file of the index folder and lock it for this process alone; returns the open descriptor.

    The lock guards runs on one machine: the operating system releases it when the process ends, however it
    ended, and a second run is refused at once (no waiting, so no deadlock). `add` refuses a folder on a
    network share before it makes the folder, so the lock file is never opened on a share."""
    lock = folder / LOCK_NAME
    descriptor = os.open(lock, os.O_CREAT | os.O_RDWR)
    try:
        lock_file(descriptor)
    except OSError:
        os.close(descriptor)
        raise Refused(f"another add command holds {lock.name} of the index folder") from None
    return descriptor


def release_lock(descriptor):
    """Release the lock and close the file; the lock file stays in the folder, empty."""
    try:
        unlock_file(descriptor)
    finally:
        os.close(descriptor)


def compare_asset(assets, file, digest):
    """Compare the built file's digest with the file of the same name in `assets`, the folder of a release's
    downloaded files; raises Refused when that file is missing or differs, so nothing is written."""
    asset = assets / file.name
    if not asset.is_file():
        raise Refused(f"{asset} is not a file: the release's downloaded file is missing from {assets}")
    try:
        found = sha256_of(asset)
    except OSError as error:
        raise Refused(f"{asset} cannot be read: {error.strerror} (operating system error {error.errno})") from None
    if found != digest:
        raise Refused(f"{asset} is not the file of the entry: its sha256 is {found}, the built file's is {digest}")


def add(folder, name, version, file, tag, labview=None, requires=(), dry_run=False, assets=None):
    """List one package file in the index folder (the step of a release that ships a package); returns (path, created, text).

    With `dry_run` the command does everything but the write: the lock is taken and released and the entry is
    built, so a locked folder is refused the same way; `text` is the entry file as it would be written.
    With `assets` (a folder of the release's downloaded files) the built file's digest is compared with the
    downloaded file of the same name before anything is written; the release itself is never read."""
    refuse_share(folder)  # before the folder is made: nothing is written on a share, not even a folder
    folder.mkdir(parents=True, exist_ok=True)
    descriptor = take_lock(folder)  # held from the read of the existing file to its replacement
    try:
        path = index_path(folder, name)
        before = path.read_bytes() if path.exists() else None  # read under the lock, before the entry is built
        # A refusal of the build writes nothing and releases the lock; the next run reads the file again.
        path, created, entry = build_entry(folder, name, version, file, tag, labview, requires)
        text = render(entry)
        if assets is not None:
            compare_asset(assets, file, entry["versions"][-1]["sha256"])
        if not dry_run:
            if before is not None and path.read_bytes() != before:
                raise Refused(f"{path.name} changed while the entry was built (a writer that takes no lock); "
                              "run the command again")
            pending = folder / f"{path.name}.pending"
            pending.write_bytes(text.encode("utf-8"))
            try:
                os.replace(pending, path)  # the entry file is never seen half written
            except OSError as error:
                pending.unlink(missing_ok=True)
                raise Refused(f"{path.name} cannot be replaced ({error.strerror}): another program has the file "
                              "open; run the command again when it is closed") from None
    finally:
        release_lock(descriptor)
    return path, created, text


def entry_count(folder):
    return sum(1 for p in folder.iterdir() if p.is_file() and p.name.endswith(".toml"))


def written_line(path, created, name, version, tag, assets):
    """The line `add` prints after a write: what was written, and what was compared. The command reads nothing
    from the release: with a folder of the release's downloaded files the digest of the built file was compared
    with the downloaded file of the same name; without it the file is not compared at all."""
    compared = (f"the digest of the file was compared with the downloaded file of the same name in {assets}"
                 if assets else "the file was not compared with the release's asset (no --assets)")
    return (f"{path.relative_to(ROOT).as_posix()}: {'created with' if created else 'extended with'} {name} {version}; "
            f"the release {tag} was not read by this command, so whether it holds the file is unchecked; {compared}")


def check_line(count, assets):
    """The line `check` prints when no entry file is refused: how many entry files passed and whether their
    digests were compared with the release's downloaded files. One file passes; zero files or many pass."""
    noun = "entry file" if count == 1 else "entry files"
    verb = "passes" if count == 1 else "pass"
    compared = "; digests compared with the assets" if assets else "; digests not compared (no --assets)"
    return f"packages/: {count} {noun} {verb}{compared}"


def join_rules(items):
    """The rules of `--requires` as the shell passed them: a rule is one argument (`--requires "bar >=2"`), two
    (`--requires bar >=2`) or three (`--requires bar > 2`): a name, then an operator that starts with `>`,
    then a version that starts with a digit, each an argument of its own or joined already. Every rule is
    checked by the rule of the written file (`rule_form`) as soon as it is complete."""
    rules, parts = [], []  # parts: the name, the operator and the version of the rule being read
    for item in items:
        if item.startswith(">"):
            if not parts:
                raise Refused(f"requires holds {item!r} where a package name is expected")
            if len(parts) != 1:
                raise Refused(f"requires holds {' '.join(parts)!r} and then {item!r}: a name takes one operator "
                              "and one version")
            parts.append(item)
        elif parts and len(parts) == 2 and VERSION_START.match(item):
            parts.append(item)
        else:  # a name: the rule before is complete
            if parts:
                rules.append(" ".join(parts))
            parts = [item]
    if parts:
        rules.append(" ".join(parts))
    for rule in rules:
        if not rule_form(rule):
            raise Refused(f"requires holds {rule!r}, which is not a rule lvpm reads: a package name, or a name, "
                          "> or >= and a version")
    return rules


def main(argv=None):
    """The command line. Every problem is printed to stderr; the return value is the exit status (0: passes,
    1: refused, 2: a usage error, by argparse), and the guard at the end of this file ends the process with it,
    as the other tools of this repository do."""
    parser = argparse.ArgumentParser(prog="tools.package_index", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check every entry file of the packages folder")
    check.add_argument("--assets", type=Path, help="a folder of a release's downloaded files: each sha256 is compared with its file")
    add_ = commands.add_parser("add", help="list one built package file")
    add_.add_argument("--name", required=True, help="the package name, as VIPM spells it")
    add_.add_argument("--version", required=True)
    add_.add_argument("--file", type=Path, required=True, help="the built package file")
    add_.add_argument("--tag", required=True, help="the release tag the file is an asset of")
    add_.add_argument("--labview")
    add_.add_argument("--requires", nargs="+", metavar="RULE", default=[],
                      help='one or more rules, each a package name or a name, > or >= and a version; a rule is one '
                           'argument (--requires "bar >=2") or two (--requires bar >=2); omit the flag for none')
    add_.add_argument("--assets", type=Path,
                      help="a folder of the release's downloaded files: the digest is compared with the downloaded file")
    add_.add_argument("--dry-run", action="store_true", help="print the entry file as it would be written; write nothing")
    args = parser.parse_args(argv)
    if args.command == "check":
        problems = check_folder(PACKAGES, args.assets)
        for problem in problems:
            print(f"package index refused: {' '.join(problem.split())}", file=sys.stderr)
        if not problems:
            print(check_line(entry_count(PACKAGES), args.assets))
        return 1 if problems else 0
    try:
        requires = join_rules(args.requires)
        path, created, text = add(PACKAGES, args.name, args.version, args.file, args.tag, args.labview, requires,
                                  args.dry_run, args.assets)
    except (Refused, OSError) as error:
        print(f"package index refused: {' '.join(str(error).split())}", file=sys.stderr)
        return 1
    if args.dry_run:
        print(text, end="")
        return 0
    print(written_line(path, created, args.name, args.version, args.tag, args.assets))
    return 0


if __name__ == "__main__":
    sys.exit(main())  # the process ends with the status main returned
