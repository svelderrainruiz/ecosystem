"""INST-TC-063 at L0: the redistribution check of the pinned components (INST-REQ-107). Offline: synthetic assets only."""
import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from installer import licences

ROOT = Path(__file__).resolve().parent.parent
PINS = json.loads((ROOT / "installer" / "pins.json").read_text(encoding="utf-8"))
TERMS = json.loads((ROOT / "installer" / "redistribution.json").read_text(encoding="utf-8"))


def notice_text(notice):
    return "\n".join(["synthetic notice"] + notice.get("contains", [])) + "\n"


class Release:
    """A synthetic release folder and pins file whose sha256s are computed here, built from the committed terms."""

    def __init__(self, folder, terms=None, drop_member=None, expressions=None):
        self.dir = Path(folder)
        self.release = self.dir / "release"
        self.release.mkdir()
        self.terms = copy.deepcopy(TERMS if terms is None else terms)
        self.pins = copy.deepcopy(PINS)
        for name, pin in licences.pinned_components(self.pins).items():
            entry = self.terms.get(name)
            if entry is None:
                continue
            if name == "nsis":
                (self.release / entry["output"]).write_bytes(b"MZ synthetic NSIS output")
            else:
                pin.update(self.write_asset(pin, name, entry, drop_member, expressions))
            for n in entry["notices"]:
                if "file" in n:
                    (self.release / n["file"]).write_text(notice_text(n), encoding="utf-8")
        self.pins_path = self.dir / "pins.json"
        self.terms_path = self.dir / "redistribution.json"
        self.pins_path.write_text(json.dumps(self.pins), encoding="utf-8")
        self.terms_path.write_text(json.dumps(self.terms), encoding="utf-8")

    def write_asset(self, pin, name, entry, drop_member, expressions):
        path = self.release / licences.asset_name(pin)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("payload.txt", f"synthetic {name}\n")
            for n in entry["notices"]:
                if "member" in n and n["member"] != drop_member:
                    z.writestr(n["member"], notice_text(n))
            if path.suffix == ".whl":
                info = f"{pin['name'].lower()}-{pin['version']}.dist-info"
                lic = [n["member"].split("/licenses/", 1)[1] for n in entry["notices"] if n.get("member", "").startswith(info + "/licenses/")]
                exprs = expressions if name == "npTDMS" and expressions is not None else [entry["licence"]]
                meta = [f"Name: {pin['name']}", f"Version: {pin['version']}"]
                meta += [f"License-Expression: {expr}" for expr in exprs]
                z.writestr(f"{info}/METADATA", "\n".join(meta + [f"License-File: {f}" for f in lic]) + "\n\nbody\n")
        data = path.read_bytes()
        return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def run(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = licences.main(["check", *args], pins_path=self.pins_path, terms_path=self.terms_path)
        return code, out.getvalue()

    def run_release(self):
        return self.run("--release", str(self.release))


class RedistributionCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def test_the_committed_terms_cover_exactly_the_pinned_components_inst_tc_063(self):
        self.assertEqual(licences.check_terms(PINS, TERMS), [])
        self.assertEqual(set(TERMS), {"nsis", "cpython"} | {w["name"] for w in PINS["wheels"]})

    def test_a_release_naming_nsis_cpython_nptdms_and_numpy_with_their_licences_passes_inst_tc_063(self):
        code, out = Release(self.tmp).run_release()
        self.assertEqual(code, 0, out)
        for name in ("nsis", "cpython", "npTDMS", "numpy"):
            self.assertIn(f"{name}: {TERMS[name]['licence']}; notices: ", out)
        self.assertIn("licence check: OK", out)

    def test_a_pinned_component_without_an_entry_fails_naming_it(self):
        terms = copy.deepcopy(TERMS)
        del terms["numpy"]
        rel = Release(self.tmp, terms=terms)
        for code, out in (rel.run(), rel.run_release()):
            self.assertEqual(code, 1, out)
            self.assertIn("FAIL: numpy: pinned in pins.json but has no entry in redistribution.json", out)

    def test_a_notice_removed_from_an_asset_fails_naming_it(self):
        member = next(n["member"] for n in TERMS["npTDMS"]["notices"] if "member" in n)
        code, out = Release(self.tmp, drop_member=member).run_release()
        self.assertEqual(code, 1, out)
        self.assertIn(f"FAIL: npTDMS: missing notice {member}", out)

    def test_wheel_requires_one_matching_licence_expression(self):
        cases = [
            ([], "METADATA must contain exactly one License-Expression"),
            ([TERMS["npTDMS"]["licence"]] * 2, "METADATA must contain exactly one License-Expression"),
            (["MIT"], "METADATA License-Expression 'MIT' differs from the entry"),
        ]
        for expressions, failure in cases:
            with self.subTest(expressions=expressions), tempfile.TemporaryDirectory() as folder:
                code, out = Release(folder, expressions=expressions).run_release()
                self.assertEqual(code, 1, out)
                self.assertIn(f"FAIL: npTDMS: {failure}", out)

    def test_invalid_entries_fail_without_processing_them_in_both_modes(self):
        for field, failure in (("licence", "the entry gives no SPDX licence expression"),
                               ("notices", "the entry names no notice")):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as folder:
                rel = Release(folder)
                del rel.terms["npTDMS"][field]
                rel.terms_path.write_text(json.dumps(rel.terms), encoding="utf-8")
                for code, out in (rel.run(), rel.run_release()):
                    self.assertEqual(code, 1, out)
                    self.assertIn(f"FAIL: npTDMS: {failure}", out)
                    self.assertIn("licence check: FAILED", out)
                    self.assertIn("cpython: ", out)

    def test_an_entry_for_an_unpinned_component_fails_naming_it(self):
        terms = copy.deepcopy(TERMS)
        terms["scipy"] = copy.deepcopy(TERMS["numpy"])
        rel = Release(self.tmp, terms=terms)
        for code, out in (rel.run(), rel.run_release()):
            self.assertEqual(code, 1, out)
            self.assertIn("FAIL: scipy: has an entry in redistribution.json but is not pinned in pins.json", out)

    def test_an_asset_whose_sha256_differs_from_its_pin_fails_naming_it(self):
        rel = Release(self.tmp)
        asset = rel.release / licences.asset_name(PINS["cpython"])
        with zipfile.ZipFile(asset, "a") as z:
            z.writestr("extra.txt", "changed\n")
        code, out = rel.run_release()
        self.assertEqual(code, 1, out)
        self.assertIn(f"FAIL: cpython: {asset.name} sha256 differs from its pin", out)

    def test_a_missing_release_notice_file_fails_naming_it(self):
        rel = Release(self.tmp)
        (rel.release / "NSIS-COPYING.txt").unlink()
        code, out = rel.run_release()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL: nsis: missing notice NSIS-COPYING.txt in the release folder", out)

    def test_a_bundled_library_dropped_from_a_notice_fails_naming_it(self):
        terms = copy.deepcopy(TERMS)
        terms["numpy"]["notices"][0]["contains"].remove("Name: OpenBLAS")
        code, out = Release(self.tmp, terms=terms).run()
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL: numpy: bundled OpenBLAS is covered by no notice", out)


if __name__ == "__main__":
    unittest.main()
