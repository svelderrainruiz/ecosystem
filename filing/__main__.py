"""python -m filing setup|detect|validate: the filing kit helper (ecosystem#106)."""
import argparse
import json
import os
import struct
import sys

from . import __version__, provision, sbom

DEFAULT_PINS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pins.json")


def _machine():
    from .detect import WinRegistry
    return provision.Machine(registry=WinRegistry())


def main(argv=None, machine=None):
    p = argparse.ArgumentParser(prog="python -m filing", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("setup", help="detect, install, clone and write the receipt, filing.json and the inventory")
    s.add_argument("--program-data", required=True, help="%%ProgramData%%\\VITechnologies\\ecosystem")
    s.add_argument("--work", required=True, help="scratch folder for downloads")
    s.add_argument("--pins", default=DEFAULT_PINS)
    s.add_argument("--kit-exe", help="the kit's own exe, hashed into subject 4")
    s.add_argument("--kit-version", default=__version__)
    d = sub.add_parser("detect", help="print the VIPM and LabVIEW detection (no install, no files)")
    d.add_argument("--pins", default=DEFAULT_PINS)
    v = sub.add_parser("validate", help="check a filing.json or an inventory.cdx.json")
    v.add_argument("file")
    args = p.parse_args(argv)

    if args.command == "validate":
        try:
            with open(args.file, encoding="utf-8") as f:
                doc = json.load(f)
        except RecursionError:
            print(f"{args.file}: nested too deeply to read", file=sys.stderr)
            return provision.EXIT_USAGE
        except (OSError, ValueError) as e:
            print(f"{args.file}: {e}", file=sys.stderr)
            return provision.EXIT_USAGE
        errors = sbom.validate_inventory(doc) if isinstance(doc, dict) and "bomFormat" in doc else sbom.validate_filing(doc)
        for e in errors:
            print(f"{args.file}: {e}", file=sys.stderr)
        return 1 if errors else 0

    if struct.calcsize("P") != 8:
        # The known folders include the 64-bit Program Files, which Windows does not report to a 32-bit process.
        print("the filing kit needs a 64-bit Python: it reads the 64-bit registry view and the 64-bit Program Files", file=sys.stderr)
        return provision.EXIT_USAGE
    try:
        pins = provision.load_pins(args.pins)
    except (OSError, ValueError) as e:
        print(f"pins: {e}", file=sys.stderr)
        return provision.EXIT_USAGE
    m = machine or _machine()
    if args.command == "detect":
        vipm, labview = provision.detect_all(m, pins, provision.child_env(base=m.environ))
        print(json.dumps({"vipm": vipm, "labview": labview}, indent=2))
        return 0
    return provision.setup(m, pins, os.path.abspath(args.program_data), os.path.abspath(args.work), args.kit_version, args.kit_exe)


if __name__ == "__main__":
    sys.exit(main())
