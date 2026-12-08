"""INST-TC-061 and INST-TC-062 at L0: the CPython and wheel pins of installer/pins.json are complete (INST-REQ-105, 106). Offline."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PINS = json.loads((ROOT / "installer" / "pins.json").read_text(encoding="utf-8"))
CLOSURE = json.loads((ROOT / "installer" / "wheel-closure.json").read_text(encoding="utf-8"))
HEX64 = re.compile(r"[0-9a-f]{64}")
CPYTHON_URL = re.compile(r"https://www\.python\.org/ftp/python/(?P<v>[0-9.]+)/python-(?P=v)-embed-amd64\.zip")
WHEEL_URL = re.compile(r"https://files\.pythonhosted\.org/packages/[0-9a-f/]+/(?P<file>[^/]+\.whl)")
FIELDS = {"name", "version", "url", "size", "sha256"}
TAGS = {("cp314", "win_amd64"), ("none", "any")}


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def is_size(v):
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


class CPythonPin(unittest.TestCase):
    def test_the_cpython_pin_is_complete_inst_tc_061(self):
        pin = PINS["cpython"]
        self.assertEqual(set(pin), {"version", "url", "size", "sha256"})
        self.assertEqual(pin["version"], "3.14.4")
        m = CPYTHON_URL.fullmatch(pin["url"])
        self.assertIsNotNone(m, pin["url"])
        self.assertEqual(m["v"], pin["version"])
        self.assertTrue(is_size(pin["size"]), pin["size"])
        self.assertTrue(isinstance(pin["sha256"], str) and HEX64.fullmatch(pin["sha256"]), pin["sha256"])


class WheelPins(unittest.TestCase):
    def test_each_wheel_pin_is_complete_with_cp314_win_amd64_or_none_any_tags_inst_tc_062(self):
        wheels = PINS["wheels"]
        self.assertTrue(wheels)
        for w in wheels:
            with self.subTest(w.get("name")):
                self.assertEqual(set(w), FIELDS)
                m = WHEEL_URL.fullmatch(w["url"])
                self.assertIsNotNone(m, w["url"])
                parts = m["file"][:-len(".whl")].split("-")
                self.assertEqual(len(parts), 5, m["file"])
                name, version, python, abi, platform = parts
                self.assertEqual(norm(name), norm(w["name"]))
                self.assertEqual(version, w["version"])
                self.assertIn((abi, platform), TAGS)
                self.assertIn(python, {"cp314"} if abi == "cp314" else {"py3", "py2.py3"})
                self.assertTrue(is_size(w["size"]), w["size"])
                self.assertTrue(isinstance(w["sha256"], str) and HEX64.fullmatch(w["sha256"]), w["sha256"])

    def test_the_wheel_names_are_unique_inst_tc_062(self):
        names = [norm(w["name"]) for w in PINS["wheels"]]
        self.assertEqual(len(names), len(set(names)), names)

    def test_the_pinned_wheels_are_exactly_the_committed_closure_of_nptdms_inst_tc_062(self):
        self.assertEqual(norm(CLOSURE["root"]), "nptdms")
        self.assertEqual(CLOSURE["target"], {"python": "3.14", "abi": "cp314", "platform": "win_amd64"})
        packages = {norm(p["name"]): p for p in CLOSURE["packages"]}
        self.assertIn(norm(CLOSURE["root"]), packages)
        reached, todo = set(), [norm(CLOSURE["root"])]
        while todo:
            name = todo.pop()
            if name not in reached:
                reached.add(name)
                self.assertIn(name, packages, f"{name} is required but not in the closure list")
                todo.extend(norm(r) for r in packages[name]["requires_dist"])
        self.assertEqual(reached, set(packages), "the closure list holds a package nothing requires")
        self.assertEqual({(norm(w["name"]), w["version"]) for w in PINS["wheels"]},
                         {(n, p["version"]) for n, p in packages.items()})


if __name__ == "__main__":
    unittest.main()
