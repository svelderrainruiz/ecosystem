#!/usr/bin/env python3
"""Check the package index of this repository.

  python -m tools.package_index check [--assets <folder of a release's files>]

`check` reads and writes nothing.

The index is the folder `packages/` of this repository, read by lvpm as the source
`github:svelderrainruiz/ecosystem`: one TOML file per package name, in the format of the entry
files of labview-package-manager/package-index. The rules below are the ones lvpm applies to
such a file when it reads an index (crates/lvpm-core/src/community.rs, project.rs, version.rs
and fetch.rs at lvpm 6e70699e); this script applies them without a network: it reads files
only, in `packages/`, the folder beside `tools/` (this file's folder), a path taken from no
argument and no environment variable.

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
  non-empty strings.


`check` reads every file of the folder and exits 0 when each one passes; any other result
prints every refused file with its cause and exits 1. The folder may hold no entry file
(then `check` reports 0 entry files) and may hold only `.toml` files besides `.gitkeep`;
a sub-folder or a file of another name is refused. With `--assets`, the folder of a release's
downloaded files, each version's url must name a file of the folder whose SHA-256 equals the
entry's `sha256`; without it the digests are not compared.

"""

import argparse
import hashlib
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit



ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ROOT / "packages"
PUBLISHER = "svelderrainruiz/ecosystem"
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
    """lvpm `is_release_file`: the publisher's download prefix, one tag and one file segment, neither empty, `.` or `..`."""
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
        if "requires" in row and (not isinstance(row["requires"], list) or not all(isinstance(r, str) and r for r in row["requires"])):
            raise Refused(f"{where}: requires is not a list of non-empty strings")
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
        if path.name == ".gitkeep" and path.is_file():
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


def entry_count(folder):
    return sum(1 for p in folder.iterdir() if p.is_file() and p.name.endswith(".toml"))


def main(argv=None):
    """The command line. Every problem is printed to stderr; the return value is the exit status (0: passes,
    1: refused, 2: a usage error, by argparse), and the guard at the end of this file ends the process with it,
    as the other tools of this repository do."""
    parser = argparse.ArgumentParser(prog="tools.package_index", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check every entry file of the packages folder")
    check.add_argument("--assets", type=Path, help="a folder of a release's downloaded files: each sha256 is compared with its file")
    args = parser.parse_args(argv)
    if args.command == "check":
        problems = check_folder(PACKAGES, args.assets)
        for problem in problems:
            print(f"package index refused: {' '.join(problem.split())}", file=sys.stderr)
        if not problems:
            count = entry_count(PACKAGES)
            print(f"packages/: {count} entry file{'s' if count != 1 else ''} pass"
                  f"{'; digests compared with the assets' if args.assets else '; digests not compared (no --assets)'}")
        return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())  # the process ends with the status main returned
