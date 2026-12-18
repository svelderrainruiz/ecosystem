import hashlib
import io
import subprocess
import sys
import tempfile
import unittest
import urllib.request
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools.assemble_release import KIT, SUMS, main

PINS = {"nsis": {"version": "3.13", "url": "https://pins.example.invalid/nsis-3.13.zip", "sha256": "{nsis}", "root": "nsis-3.13"},
        "runner_payload": {"sha256": None},
        "cpython": {"version": "3.14.4", "url": "https://pins.example.invalid/python-3.14.4-embed-amd64.zip", "size": 10, "sha256": "{cpython}"},
        "wheels": [{"name": "npTDMS", "version": "1.14.0", "url": "https://pins.example.invalid/nptdms-1.14.0-py3-none-any.whl", "sha256": "{nptdms}"},
                   {"name": "numpy", "version": "2.5.5", "url": "https://pins.example.invalid/numpy-2.5.5-cp314-cp314-win_amd64.whl", "sha256": "{numpy}"}]}
PINNED = {"nsis-3.13.zip": b"nsis", "python-3.14.4-embed-amd64.zip": b"0123456789",
          "nptdms-1.14.0-py3-none-any.whl": b"nptdms", "numpy-2.5.5-cp314-cp314-win_amd64.whl": b"numpy"}
TRACKED = {"verify/__init__.py": "", "verify/sub/loop.py": "print('loop')\n", "tools/build-windows.ps1": "param($Ref)\n",
           "installer/VM-TEST.md": "# VM test\nrun the test.\n", "installer/guest/vm-state.ps1": "param($Ref)\nWrite-Host 'state'\n"}
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Answer(io.BytesIO):
    """The byte stream of one download with the two parts of an https answer the script reads: read() and headers."""
    def __init__(self, data, declared):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data) + declared)}


def serve(base, declared=0):
    """Stand in for urllib.request.urlopen: every https address answers the file of BASE named by the last path segment; DECLARED is added to the length its server declares."""
    def open_(request, timeout=None, context=None):
        if context is None:
            raise AssertionError("a download must verify the server's certificate")
        return Answer((base / request.full_url.rsplit("/", 1)[-1]).read_bytes(), declared)
    return open_


def run(*args, checkout=None, kit=None, out=None, pinned=None, ref="HEAD", offline=False, declared=0):
    argv = ["--ref", ref, "--kit", str(kit), "--out", str(out), "--checkout", str(checkout)]
    if pinned:
        argv += ["--pinned", str(pinned)]
    stdout, stderr = io.StringIO(), io.StringIO()
    opener = {"side_effect": OSError("offline")} if offline else {"side_effect": serve(checkout.parent / "base", declared)}
    with redirect_stdout(stdout), redirect_stderr(stderr), patch("urllib.request.urlopen", **opener):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class AssembleRelease(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.base, self.out = root / "base", root / "out"
        for folder in (self.base, self.out):
            folder.mkdir()
        for name, data in PINNED.items():
            (self.base / name).write_bytes(data)
        def pin(entry):
            return entry | {"sha256": digest(PINNED[Path(entry["url"]).name])}
        self.pins = {"nsis": pin(PINS["nsis"]), "runner_payload": {"sha256": None}, "cpython": pin(PINS["cpython"]),
                     "wheels": [pin(wheel) for wheel in PINS["wheels"]]}
        self.checkout = root / "repo"
        files = TRACKED | {"installer/pins.json": __import__("json").dumps(self.pins)}
        for path, text in files.items():
            (self.checkout / path).parent.mkdir(parents=True, exist_ok=True)
            (self.checkout / path).write_text(text, encoding="utf-8", newline="\n")
        subprocess.run(GIT + ["init", "-q", str(self.checkout)], check=True, capture_output=True)
        subprocess.run(GIT + ["-C", str(self.checkout), "add", "-A"], check=True, capture_output=True)
        subprocess.run(GIT + ["-C", str(self.checkout), "commit", "-q", "-m", "fixture"], check=True, capture_output=True)
        self.commit = subprocess.run(["git", "-C", str(self.checkout), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        self.kit = self.build_kit()

    def build_kit(self, name=None):
        """Write the kit installer/guest/vmkit.py builds for the commit: a folder named by its first 12 digits."""
        kit = Path(self._tmp.name) / (name or self.commit[:12])
        kit.mkdir(exist_ok=True)
        (kit / "installer.exe").write_bytes(b"MZ kit")
        (kit / "VM-TEST.md").write_bytes(TRACKED["installer/VM-TEST.md"].encode() + f"built from: {self.commit}\n".encode())
        (kit / "vm-state.ps1").write_bytes(TRACKED["installer/guest/vm-state.ps1"].encode())
        return kit

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_the_set_has_nine_assets_and_one_manifest_line_each(self):
        code, stdout, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual((code, stderr), (0, ""), stdout)
        names = sorted([*KIT, "verify.zip", "build-windows.ps1", *PINNED])
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), sorted(names + [SUMS]))
        lines = (self.out / SUMS).read_text(encoding="ascii").splitlines(keepends=True)
        self.assertEqual([line.rstrip("\n").split("  ")[1] for line in lines], names)
        for line in lines:
            expected, name = line.rstrip("\n").split("  ")
            self.assertEqual(line, f"{digest((self.out / name).read_bytes())}  {name}\n")
        self.assertIn(f"the release set of {self.commit} is in", stdout)

    def test_b_the_committed_files_and_pinned_files_reach_the_set_byte_for_byte(self):
        run(checkout=self.checkout, kit=self.kit, out=self.out)
        def blob(path):
            return subprocess.run(["git", "-C", str(self.checkout), "cat-file", "-p", f"HEAD:{path}"], check=True, capture_output=True).stdout
        with zipfile.ZipFile(self.out / "verify.zip") as archive:
            self.assertEqual(sorted(archive.namelist()), ["__init__.py", "sub/loop.py"])
            self.assertEqual(archive.read("sub/loop.py"), b"print('loop')\n")
            for entry in archive.infolist():
                self.assertEqual((entry.create_system, entry.external_attr >> 16, entry.date_time, entry.compress_type), (3, 0o100644, (1980, 1, 1, 0, 0, 0), zipfile.ZIP_DEFLATED))
        self.assertEqual((self.out / "build-windows.ps1").read_bytes(), blob("tools/build-windows.ps1"))
        self.assertEqual((self.out / "nsis-3.13.zip").read_bytes(), PINNED["nsis-3.13.zip"])
        self.assertEqual((self.kit / "installer.exe").read_bytes(), (self.out / "installer.exe").read_bytes())

    def test_c_two_assemblies_of_one_commit_write_the_same_manifest(self):
        run(checkout=self.checkout, kit=self.kit, out=self.out)
        second = self.out.parent / "second"
        self.assertEqual(run(checkout=self.checkout, kit=self.kit, out=second)[0], 0)
        for name in (SUMS, "verify.zip"):
            self.assertEqual((self.out / name).read_bytes(), (second / name).read_bytes(), name)

    def test_d_a_file_of_the_pinned_folder_is_reused_and_a_download_is_refused_by_its_pin(self):
        pinned = self.out.parent / "pinned"
        pinned.mkdir()
        for name, data in PINNED.items():
            (pinned / name).write_bytes(data)
        self.assertEqual(run(checkout=self.checkout, kit=self.kit, out=self.out, pinned=pinned, offline=True)[0], 0)
        self.assertEqual((self.out / "numpy-2.5.5-cp314-cp314-win_amd64.whl").read_bytes(), b"numpy")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out.parent / "third", offline=True)
        self.assertEqual(code, 1)
        self.assertIn("cannot be downloaded", stderr)

    def test_e_a_pinned_file_of_another_sha256_is_removed_and_named(self):
        wrong = self.base / "numpy-2.5.5-cp314-cp314-win_amd64.whl"
        wrong.write_bytes(b"changed after the pin")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual(code, 1)
        self.assertIn("numpy-2.5.5-cp314-cp314-win_amd64.whl from", stderr)
        self.assertFalse(list(self.out.glob("*.part")) or list(self.out.glob("numpy*")))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [])
        self.assertEqual(list(self.out.parent.glob(self.out.name + ".partial")), [])
        self.assertFalse((self.out / SUMS).exists())

    def test_f_a_missing_kit_file_a_foreign_file_and_an_unknown_ref_are_refused(self):
        (self.kit / "vm-state.ps1").unlink()
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual((code, "vm-state.ps1" in stderr), (1, True))
        (self.out / "README.md").write_text("foreign")
        (self.kit / "vm-state.ps1").write_bytes(TRACKED["installer/guest/vm-state.ps1"].encode())
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual(code, 1)
        self.assertIn("README.md", stderr)
        (self.out / "README.md").unlink()
        (self.out / "installer.exe").write_bytes(b"an earlier installer")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual((code, "installer.exe" in stderr), (1, True))
        self.assertEqual((self.out / "installer.exe").read_bytes(), b"an earlier installer")
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["installer.exe"])
        (self.out / "installer.exe").unlink()
        leftover = self.out.parent / (self.out.name + ".partial")
        leftover.mkdir()
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual((code, "left by an assembly" in stderr), (1, True))
        leftover.rmdir()
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out.parent / "fourth", ref="refs/heads/nope")
        self.assertEqual(code, 1)
        self.assertIn("'refs/heads/nope' is not a commit, tag or branch of", stderr)
        self.assertFalse((self.out / SUMS).exists())

    def test_g_the_pins_of_the_commit_govern_not_the_working_tree(self):
        (self.checkout / "installer/pins.json").write_text('{"nsis": {"url": "x", "sha256": "0" * 64}}', encoding="utf-8")
        self.assertEqual(run(checkout=self.checkout, kit=self.kit, out=self.out)[0], 0)

    def test_h_a_kit_of_another_folder_name_or_with_other_text_files_is_refused(self):
        other = self.build_kit("kit")
        code, _, stderr = run(checkout=self.checkout, kit=other, out=self.out)
        self.assertEqual((code, "not named by the first 12 digits" in stderr), (1, True))
        (self.kit / "vm-state.ps1").write_bytes(b"param($Ref)\nWrite-Host 'other'\n")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual((code, "holds a vm-state.ps1 that is not the one" in stderr), (1, True))
        self.assertFalse((self.out / SUMS).exists())
        crlf = TRACKED["installer/guest/vm-state.ps1"].replace("\n", "\r\n").encode()
        (self.kit / "vm-state.ps1").write_bytes(crlf)
        (self.kit / "VM-TEST.md").write_bytes(TRACKED["installer/VM-TEST.md"].replace("\n", "\r\n").encode() + f"built from: {self.commit}\n".encode())
        self.assertEqual(run(checkout=self.checkout, kit=self.kit, out=self.out)[0], 0)
        (self.kit / "installer.exe").write_bytes(b"not a program")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out.parent / "fifth")
        self.assertEqual((code, "not a Windows executable" in stderr), (1, True))

    def commit_pins(self, pins):
        """Commit a changed pins file to the fixture and name the new commit."""
        (self.checkout / "installer/pins.json").write_text(__import__("json").dumps(pins), encoding="utf-8", newline="\n")
        subprocess.run(GIT + ["-C", str(self.checkout), "commit", "-q", "-am", "pins"], check=True, capture_output=True)
        self.commit = subprocess.run(["git", "-C", str(self.checkout), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

    def test_i_a_pin_without_https_and_a_download_above_its_pin_are_refused(self):
        self.commit_pins(self.pins | {"cpython": self.pins["cpython"] | {"url": "http://pins.example.invalid/python-3.14.4-embed-amd64.zip"}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "sixth")
        self.assertEqual((code, "https" in stderr), (1, True))
        self.commit_pins(self.pins | {"cpython": self.pins["cpython"] | {"size": 5}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "seventh")
        self.assertEqual((code, "larger than the size of its pin" in stderr), (1, True))
        self.assertEqual(sorted(p.name for p in (self.out.parent / "seventh").iterdir()), [])
        self.commit_pins(self.pins | {"cpython": self.pins["cpython"] | {"size": 100}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "eighth")
        self.assertEqual((code, "has 10 bytes after the download, the pin names 100" in stderr), (1, True))
        self.assertEqual(sorted(p.name for p in (self.out.parent / "eighth").iterdir()), [])
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "eighth-declared", declared=1)
        self.assertEqual((code, "bytes where its server declares" in stderr), (1, True))
        self.assertEqual(sorted(p.name for p in (self.out.parent / "eighth-declared").iterdir()), [])
        self.commit_pins(self.pins | {"cpython": self.pins["cpython"] | {"sha256": "0" * 64}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "ninth")
        self.assertEqual((code, "does not match its pin" in stderr), (1, True))
        self.commit_pins({key: value for key, value in self.pins.items() if key != "wheels"})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "tenth")
        self.assertEqual((code, "lacks wheels" in stderr), (1, True))
        self.commit_pins(self.pins | {"nsis": self.pins["nsis"] | {"url": "https://pins.example.invalid/VM-TEST.md"}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "eleventh")
        self.assertEqual((code, "no file name of its own" in stderr), (1, True))
        self.commit_pins(self.pins | {"nsis": self.pins["nsis"] | {"url": "https://pins.example.invalid/dir%2Fnsis-3.13.zip"}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "twelfth")
        self.assertEqual((code, "no file name of its own" in stderr), (1, True))
        self.commit_pins(self.pins | {"nsis": self.pins["nsis"] | {"url": "https://pins.example.invalid/verify.zip"}})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "thirteenth")
        self.assertEqual((code, "no file name of its own" in stderr), (1, True))
        self.commit_pins(self.pins | {"wheels": [*self.pins["wheels"], self.pins["nsis"]]})
        code, _, stderr = run(checkout=self.checkout, kit=self.build_kit(), out=self.out.parent / "fourteenth", offline=True)
        self.assertEqual((code, "name the same file (nsis-3.13.zip)" in stderr), (1, True))
        self.assertEqual(list((self.out.parent / "fourteenth").iterdir()), [])
        self.assertFalse((self.out.parent / "fourteenth.partial").exists())

    def test_j_a_file_that_cannot_be_moved_leaves_the_output_folder_empty(self):
        real = Path.replace
        def replace(path, target):
            if path.name == "numpy-2.5.5-cp314-cp314-win_amd64.whl":
                raise OSError("disk full")
            return real(path, target)
        with patch.object(Path, "replace", replace):
            code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out, pinned=self.base)
        self.assertEqual((code, "could not be moved into" in stderr), (1, True))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [])
        self.assertFalse((self.out.parent / "out.partial").exists())

    def test_k_a_file_read_back_with_another_digest_leaves_the_output_folder_empty(self):
        import tools.assemble_release as release
        real = release.sha256
        def sha256(path):
            return "0" * 64 if path.parent == self.out else real(path)
        with patch.object(release, "sha256", sha256):
            code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=self.out)
        self.assertEqual((code, "differ from SHA256SUMS" in stderr), (1, True))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [])

    def test_l_a_relative_path_or_a_link_to_the_kit_is_refused(self):
        code, _, stderr = run(checkout=self.checkout, kit=self.kit.name, out=self.out)
        self.assertEqual((code, "must be an absolute path" in stderr), (1, True))
        link = self.out.parent / "link"
        try:
            link.symlink_to(self.kit, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this account creates no symbolic link")
        code, _, stderr = run(checkout=self.checkout, kit=link, out=self.out)
        self.assertEqual((code, "is a link or a junction" in stderr), (1, True))

    def test_m_a_missing_kit_and_an_output_path_that_is_a_file_are_refused(self):
        missing = self.out.parent / "missing"
        code, _, stderr = run(checkout=self.checkout, kit=missing, out=self.out)
        self.assertEqual((code, f"--kit {missing} is not a folder" in stderr), (1, True))
        file = self.out.parent / "file"
        file.write_bytes(b"kept")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=file)
        self.assertEqual((code, f"--out {file} is not a folder" in stderr), (1, True))
        self.assertEqual(file.read_bytes(), b"kept")
        code, _, stderr = run(checkout=self.checkout, kit=self.kit, out=file / "under")
        self.assertEqual((code, f"--out {file / 'under'} is not a folder" in stderr), (1, True))
        self.assertFalse((self.out.parent / "file.partial").exists())


if __name__ == "__main__":
    unittest.main()
