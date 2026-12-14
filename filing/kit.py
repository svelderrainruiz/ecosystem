"""Build and verify the filing kit (ecosystem#106) with the pinned NSIS (3.13) of installer/pins.json.

  python -m filing.kit build --out kit-filing\\<12-hex commit>
  python -m filing.kit verify kit-filing\\<12-hex commit>

The kit holds exactly ecosystem-filing-setup.exe and SHA256SUMS. It is built only from the checkout that holds this code, which must
be clean and whose commit names the folder: the script, the packaged helper, the NSIS pins, the version and the build code then all
come from that one commit (there is no option to build another checkout, and the build refuses when its modules are imported from
elsewhere). The clean check runs without fsmonitor, and the build refuses tracked files that git status does not compare
(skip-worktree or assume-unchanged). These checks catch the builder's own edits, not anyone else who can write to the checkout.
git status trusts each file's cached stat data (size, times, and the inode and owner where the system reports them) and reads its
content, through any clean filter, only when those changed or when the entry is racily clean (its cached modification time is not
older than the index file, in whole seconds unless git was built with USE_NSEC, which git's own build files at 2.53 do not set, Git
for Windows' included). So a clean filter set in .git/config or .git/info/attributes can hide an edit that keeps the size, or any
edit to a file whose cached size is 0, such as one committed empty (git reads such a file through the filter even when its size
changed), and so can an edit that keeps the size and restores the modification time (to the second: without USE_NSEC the stat
comparison itself is in whole seconds). On Windows, git's change time is the file's creation time,
which an edit in place leaves as it is, so Git for Windows hides such an edit with its default settings; where any write sets the
change time, it takes core.trustctime=false or core.checkStat=minimal. In git 2.53's code (statinfo.c), minimal stops comparing the
change time even when core.trustctime is true, although git's config documentation says it keeps the whole seconds, and it stops
comparing the inode, so it also hides a file replaced by a rename.
Files git ignores are not checked: bytecode caches in __pycache__, or a file that shadows a module and is hidden by .git/info/exclude
or by an untracked .gitignore that also ignores itself (installer/build/.gitignore holding *). And code imported from the checkout
runs before any check. So build only from a fresh clone that no one else can write to. It uses the same pinned zip, defines, script
commands and flags as the Runner and concentrator installers, plus -NOCONFIG, so no nsisconf.nsh outside the checkout is read. The
build installs nothing. The host's Python and git are build inputs too; on a host that is not Windows, the pinned zip is checked but
the host's makensis compiles (installer/build.py), so that makensis is a build input as well, and the build refuses one older than
NSIS 3.12 (CVE-2025-43715 and CVE-2026-42171; the kit's setup runs elevated, ecosystem#152).
"""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

from concentrator.kit import KitError, checked_run, compile_command
from filing import __version__
from installer import build

EXE = "ecosystem-filing-setup.exe"
# The checkout this code runs from: the only one the kit is built from, so its clean check and commit cover every build input.
REPO = Path(__file__).resolve().parents[1]


def build_installer(repo, out):
    pins = build.load_pins()
    makensis = build.fetch_nsis(pins, build.download_dir())
    nsis = Path(repo) / "filing" / "nsis"
    command = compile_command(makensis, pins, nsis / "filing.nsi", out, __version__)
    # No nsisconf.nsh from the toolchain, NSISCONFDIR or the builder's profile: only the checkout's files define the build.
    command.insert(1, "-NOCONFIG")
    checked_run(command, nsis)


def checksums(kit):
    return f"{hashlib.sha256((kit / EXE).read_bytes()).hexdigest()}  {EXE}\n".encode("ascii")


def make_kit(out, repo=REPO, builder=None, git=None):
    builder, git = builder or build_installer, git or checked_run
    repo, out = Path(repo).resolve(), Path(out).absolute()
    # The pins and the build code are imported, so the clean check and the commit cover them only when they are imported from repo.
    for module in (sys.modules[__name__], build, sys.modules[compile_command.__module__]):
        if not Path(module.__file__).resolve().is_relative_to(repo):
            raise KitError(f"{module.__name__} is not imported from the checkout being built")
    # git status does not compare a skip-worktree or assume-unchanged file with the index, so an edit to it would not make it dirty.
    for entry in filter(None, git(["git", "-c", "core.fsmonitor=false", "ls-files", "-v", "-z"], repo).split("\0")):
        if not entry.startswith("H "):
            raise KitError(f"{entry[2:]} is tracked with git tag {entry[0]}, not H: skip-worktree, assume-unchanged and unmerged files "
                           "escape the clean check")
    if git(["git", "-c", "core.fsmonitor=false", "status", "--porcelain", "--untracked-files=all"], repo):
        raise KitError("checkout is dirty")
    head = git(["git", "rev-parse", "HEAD"], repo).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise KitError("HEAD must be a 40-digit git commit")
    if out.name != head[:12]:
        raise KitError("output folder name must equal the first 12 hex digits of HEAD")
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise KitError("output folder must be absent or empty")
    out.mkdir(parents=True, exist_ok=True)
    builder(repo, out / EXE)
    if not (out / EXE).is_file():
        raise KitError(f"the build wrote no {EXE}")
    (out / "SHA256SUMS").write_bytes(checksums(out))
    verify(out)
    return out


def verify(kit):
    kit = Path(kit).absolute()
    if not kit.is_dir():
        raise KitError("kit is not a directory")
    if not re.fullmatch(r"[0-9a-f]{12}", kit.name):
        raise KitError("kit folder name must be 12 hex digits of the commit")
    if {p.name for p in kit.iterdir()} != {EXE, "SHA256SUMS"}:
        raise KitError(f"kit must contain exactly {EXE} and SHA256SUMS")
    if any(p.is_symlink() or not p.is_file() for p in kit.iterdir()):
        raise KitError("kit members must be regular files, not links")
    if (kit / "SHA256SUMS").read_bytes() != checksums(kit):
        raise KitError(f"SHA256SUMS does not match {EXE}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="filing.kit", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", required=True, type=Path)
    v = sub.add_parser("verify")
    v.add_argument("dir", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build":
            kit = make_kit(args.out)
            print((kit / "SHA256SUMS").read_text(encoding="ascii").strip())
        else:
            verify(args.dir)
    except (KitError, build.BuildError, OSError, subprocess.TimeoutExpired) as error:
        print(f"{type(error).__name__}: {' '.join(str(error).split())}", file=sys.stderr)
        return 2
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
