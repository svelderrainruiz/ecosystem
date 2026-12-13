"""Build and verify the concentrator installer kit with the pinned NSIS (3.13) of installer/pins.json (ecosystem-control#491, J1).

  python -m concentrator.kit build --out kit-concentrator\\<12-hex commit> [--release-tag concentrator-vX.Y.Z]
  python -m concentrator.kit verify kit-concentrator\\<12-hex commit>

The kit holds exactly concentrator-installer.exe and SHA256SUMS. A release's SHA256SUMS may also list ecosystem-requirements.json
after the installer's line (SYS-REQ-067): verify accepts that one line, and checks it against the file when the folder holds it.
It is built only from the checkout that holds this code, which must be clean and whose commit names the folder: the script, the pins,
the version and the build code all come from that commit, and there is no option to build another checkout. The compile uses the same
pinned zip, defines, script commands and flags as the Runner installer, with no date or time macro, plus -NOCONFIG, so no nsisconf.nsh
outside the checkout is read. The build installs nothing and never starts the installer. This module runs from a checkout; the
installer does not copy it.
"""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

from concentrator import __version__
from installer import build

EXE = "concentrator-installer.exe"
KIT_FILES = (EXE,)
# A release of this repository also lists its requirements snapshot in SHA256SUMS (SYS-REQ-067); the kit may hold it.
SNAPSHOT = "ecosystem-requirements.json"
SNAPSHOT_LINE = re.compile(rb"([0-9a-f]{64})  ecosystem-requirements\.json\n")
RUN_TIMEOUT = 600
# The checkout this code runs from: the only one the kit is built from, so its clean check and commit cover every build input.
REPO = Path(__file__).resolve().parents[1]


class KitError(Exception):
    """An expected refusal."""


def checked_run(argv, cwd):
    p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=RUN_TIMEOUT, check=False,
                       env=build.tool_env())
    if p.returncode:
        raise KitError(f"{Path(argv[0]).name} failed (exit {p.returncode}): {' '.join((p.stderr or p.stdout).split())[-400:]}")
    return p.stdout


def compile_command(makensis, pins, nsi, outfile, version):
    c = pins["compile"]
    cmd = [makensis, *c.get("flags", [])]
    cmd += [f"-D{k}={v}" for k, v in sorted(c["defines"].items())]
    cmd += [f"-DOUTFILE={outfile}", f"-DVERSION={version}"]
    cmd += [f"-X{s}" for s in c.get("script_commands", [])]
    cmd.append(str(nsi))
    if any(build.DATE_MACROS.search(a) for a in cmd):
        raise KitError("compile command contains a date or time macro")
    return cmd


def build_installer(repo, out):
    pins = build.load_pins()
    # The concentrator's installer runs per user without elevation, outside the SYSTEM context of CVE-2025-43715 and
    # CVE-2026-42171, so on a host that is not Windows an older host makensis (Ubuntu 24.04's 3.09) still builds it (ecosystem#152).
    makensis = build.fetch_nsis(pins, build.download_dir(), per_machine=False)
    nsis = Path(repo) / "concentrator" / "nsis"
    command = compile_command(makensis, pins, nsis / "concentrator.nsi", out, __version__)
    # No nsisconf.nsh from the toolchain, NSISCONFDIR or the builder's profile: only the checkout's files define the build.
    command.insert(1, "-NOCONFIG")
    checked_run(command, nsis)


def checksums(kit):
    return "".join(f"{hashlib.sha256((kit / name).read_bytes()).hexdigest()}  {name}\n" for name in KIT_FILES).encode("ascii")


def make_kit(out, repo=REPO, release_tag=None, builder=None, git=None):
    builder, git = builder or build_installer, git or checked_run
    repo, out = Path(repo).resolve(), Path(out).absolute()
    if release_tag is not None and release_tag != f"concentrator-v{__version__}":
        raise KitError(f"release tag {release_tag} does not name version {__version__} (expected concentrator-v{__version__})")
    if git(["git", "status", "--porcelain", "--untracked-files=all"], repo):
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
    names = {p.name for p in kit.iterdir()}
    if names - {SNAPSHOT} != {*KIT_FILES, "SHA256SUMS"}:
        raise KitError(f"kit must contain exactly {EXE} and SHA256SUMS, and may also hold {SNAPSHOT}")
    if any(p.is_symlink() or not p.is_file() for p in kit.iterdir()):
        raise KitError("kit members must be regular files, not links")
    sums, expected = (kit / "SHA256SUMS").read_bytes(), checksums(kit)
    if not sums.startswith(expected):
        raise KitError(f"SHA256SUMS does not match {EXE}")
    extra = sums[len(expected):]
    line = SNAPSHOT_LINE.fullmatch(extra)
    if extra and not line:
        raise KitError(f"SHA256SUMS may list only {SNAPSHOT}, once, after {EXE}")
    if SNAPSHOT in names and not line:
        raise KitError(f"SHA256SUMS does not list {SNAPSHOT}")
    if SNAPSHOT in names and hashlib.sha256((kit / SNAPSHOT).read_bytes()).hexdigest().encode() != line.group(1):
        raise KitError(f"SHA256SUMS does not match {SNAPSHOT}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="concentrator.kit", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", required=True, type=Path)
    b.add_argument("--release-tag")
    v = sub.add_parser("verify")
    v.add_argument("dir", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build":
            kit = make_kit(args.out, release_tag=args.release_tag)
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
