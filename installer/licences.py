"""Licence screens and the local licence record (INST-REQ-018, 019, 073, 074), and the redistribution check of the
pinned components (INST-REQ-107). Local only: this module opens no network."""
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

RECORD_NAME = "licence-record.json"
BOXES = ("ni_licence_held", "engine_licence_accepted")


def licence_boxes(image_chosen):
    """The two separate boxes, both initially unticked, shown only when a container image is chosen (INST-REQ-018)."""
    return [{"id": b, "ticked": False} for b in BOXES] if image_chosen else []


def may_continue(ticks):
    """Continue only when both boxes are ticked (INST-REQ-073)."""
    return all(ticks.get(b) in (True, "yes") for b in BOXES)


def require_both(values):
    from installer.schema import LicenceNotAccepted
    if not may_continue(values):
        raise LicenceNotAccepted("both licence conditions must be accepted before an image is pulled")


def record_path(state_dir):
    return Path(state_dir) / RECORD_NAME


def write_record(state_dir, now):
    """Keep the 'yes, we hold a development licence' answer with a UTC date, in a 0600 file on this PC only."""
    from installer.schema import StateNotWritable
    path = record_path(state_dir)
    body = json.dumps({"ni_development_licence_held": "yes", "utc": now.strftime("%Y-%m-%dT%H:%M:%SZ")}, sort_keys=True)
    try:
        Path(state_dir).mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body + "\n")
        os.chmod(path, 0o600)
    except OSError as e:
        raise StateNotWritable("cannot write the licence record (%s)" % e.__class__.__name__) from e
    return path


# --- Redistribution check of the pinned components (INST-REQ-107, INST-TC-063) ---
# The components are installer/pins.json: nsis, cpython and every entry of wheels. installer/redistribution.json gives
# each one's SPDX licence expression and the notices it needs; it is keyed by the same names and is not a second list.

INSTALLER = Path(__file__).resolve().parent
PINS = INSTALLER / "pins.json"
TERMS = INSTALLER / "redistribution.json"


class RedistributionError(Exception):
    """One or more failures, each naming a component or a missing notice."""

    def __init__(self, failures):
        super().__init__("; ".join(failures))
        self.failures = list(failures)


def pinned_components(pins):
    """{name: pin} for nsis, cpython and each wheel, read from pins.json only."""
    comps = {k: pins[k] for k in ("nsis", "cpython") if k in pins}
    for w in pins.get("wheels", []):
        comps[w["name"]] = w
    return comps


def asset_name(pin):
    """The file name of the pinned URL, percent-decoded."""
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m[1], 16)), PurePosixPath(pin["url"]).name)


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_terms(pins, terms):
    """Pins-only mode: every pinned component has an entry and every entry is pinned. Returns failure lines."""
    comps = pinned_components(pins)
    failures = [f"{n}: pinned in pins.json but has no entry in redistribution.json" for n in comps if n not in terms]
    failures += [f"{n}: has an entry in redistribution.json but is not pinned in pins.json" for n in terms if n not in comps]
    for n, e in terms.items():
        failures.extend(_check_entry(n, e))
    return failures


def _check_entry(n, e):
    failures = []
    if not (isinstance(e.get("licence"), str) and e["licence"].strip()):
        failures.append(f"{n}: the entry gives no SPDX licence expression")
    notices = e.get("notices") or []
    if not notices:
        failures.append(f"{n}: the entry names no notice")
    for x in notices:
        if ("member" in x) == ("file" in x):
            failures.append(f"{n}: a notice must name exactly one of member or file")
    markers = [c for x in notices for c in x.get("contains", [])]
    for b in e.get("bundled", []):
        if not any(b["name"] in c for c in markers):
            failures.append(f"{n}: bundled {b['name']} is covered by no notice")
    return failures


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _wheel_metadata(z):
    names = [m for m in z.namelist() if m.count("/") == 1 and m.endswith(".dist-info/METADATA")]
    if len(names) != 1:
        return None, {}
    head = z.read(names[0]).decode("utf-8", "replace").replace("\r\n", "\n").split("\n\n", 1)[0]
    meta = {}
    for line in head.splitlines():
        k, sep, v = line.partition(": ")
        if sep:
            meta.setdefault(k, []).append(v)
    return names[0].rsplit("/", 1)[0], meta


def _missing(text, notice):
    return [c for c in notice.get("contains", []) if c not in text]


def check_release(release, pins, terms):
    """--release mode. Returns (report lines, failure lines) for the release folder."""
    release = Path(release)
    failures = check_terms(pins, terms)
    lines = []
    for n, pin in pinned_components(pins).items():
        e = terms.get(n)
        if e is None or _check_entry(n, e):
            continue
        asset = release / asset_name(pin)
        output = release / e["output"] if e.get("output") else None
        if not asset.is_file() and not (output and output.is_file()):
            lines.append(f"{n}: not in this release")
            continue
        found = []
        z = None
        if asset.is_file():
            if _sha256(asset) != pin["sha256"]:
                failures.append(f"{n}: {asset.name} sha256 differs from its pin")
                continue
            try:
                z = zipfile.ZipFile(asset)
            except zipfile.BadZipFile:
                failures.append(f"{n}: {asset.name} is not a ZIP archive")
                continue
        with z if z else _Nothing():
            if z and asset.suffix == ".whl":
                info, meta = _wheel_metadata(z)
                if info is None:
                    failures.append(f"{n}: {asset.name} has no single dist-info/METADATA")
                else:
                    expressions = meta.get("License-Expression", [])
                    if len(expressions) != 1:
                        failures.append(f"{n}: METADATA must contain exactly one License-Expression")
                    elif expressions[0] != e["licence"]:
                        failures.append(f"{n}: METADATA License-Expression {expressions[0]!r} differs from the entry {e['licence']!r}")
                    for lf in meta.get("License-File", []):
                        if f"{info}/licenses/{lf}" not in z.namelist():
                            failures.append(f"{n}: missing notice {info}/licenses/{lf} (License-File of METADATA)")
            for x in e["notices"]:
                if "member" in x:
                    if z is None or x["member"] not in z.namelist():
                        failures.append(f"{n}: missing notice {x['member']} in {asset.name}")
                        continue
                    where, text = x["member"], z.read(x["member"]).decode("utf-8", "replace")
                else:
                    f = release / x["file"]
                    if not f.is_file():
                        failures.append(f"{n}: missing notice {x['file']} in the release folder")
                        continue
                    where, text = x["file"], f.read_text(encoding="utf-8", errors="replace")
                gone = _missing(text, x)
                if gone:
                    failures.append(f"{n}: notice {where} lacks {', '.join(repr(g) for g in gone)}")
                else:
                    found.append(where)
        lines.append(f"{n}: {e['licence']}; notices: {', '.join(found) or 'none'}")
    return lines, failures


class _Nothing:
    def __enter__(self):
        return None

    def __exit__(self, *exc):
        return False


def main(argv=None, pins_path=PINS, terms_path=TERMS):
    """python -m installer.licences check [--release <dir>]: exits 0 when every condition holds, 1 otherwise."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] != "check" or len(args) not in (1, 3) or (len(args) == 3 and args[1] != "--release"):
        print("usage: python -m installer.licences check [--release <dir>]", file=sys.stderr)
        return 2
    pins, terms = _load(pins_path), _load(terms_path)
    if len(args) == 3:
        lines, failures = check_release(args[2], pins, terms)
    else:
        failures = check_terms(pins, terms)
        lines = [f"{n}: {terms[n]['licence']}" for n in pinned_components(pins)
                 if n in terms and not _check_entry(n, terms[n])]
    for line in lines:
        print(line)
    for f in failures:
        print(f"FAIL: {f}")
    print("licence check: " + ("FAILED" if failures else "OK"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
