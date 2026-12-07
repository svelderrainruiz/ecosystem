"""tools/release_sums.py: merging the snapshot's line into a release's SHA256SUMS (ecosystem#89; SYS-REQ-067)."""
import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from tools.release_sums import main

ASSET = "ecosystem-requirements.json"
CONTENT = b'{"schema": "ecosystem-requirements@1"}\n'
LINE = f"{hashlib.sha256(CONTENT).hexdigest()}  {ASSET}\n".encode()
OTHER = b"2cfff1ebd32b4fdc3f022e7b275f5628e87ef708c05ee4bf74697da2ba7fed16  concentrator-installer.exe\n"


class ReleaseSumsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.sums = self.root / "SHA256SUMS"
        (self.root / ASSET).write_bytes(CONTENT)

    def merge(self, before):
        if before is not None:
            self.sums.write_bytes(before)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(self.sums), str(self.root / ASSET)])
        return code, out.getvalue(), err.getvalue()

    def test_absent_file_is_created_with_the_sha256sum_line(self):
        code, out, _ = self.merge(None)
        self.assertEqual((code, self.sums.read_bytes()), (0, LINE))
        self.assertEqual(out, f"SHA256SUMS: {ASSET} appended\n")

    def test_line_is_appended_and_the_other_lines_keep_their_bytes(self):
        for before in (OTHER, OTHER + b"bad line kept as it is\r\n"):
            with self.subTest(before=before):
                self.assertEqual(self.merge(before)[0], 0)
                self.assertEqual(self.sums.read_bytes(), before + LINE)

    def test_file_without_a_final_newline_gets_one_before_the_line(self):
        self.assertEqual(self.merge(OTHER.rstrip(b"\n"))[0], 0)
        self.assertEqual(self.sums.read_bytes(), OTHER + LINE)

    def test_identical_line_is_a_no_op(self):
        for before in (OTHER + LINE, LINE + OTHER.rstrip(b"\n"), OTHER + LINE.replace(b"  ", b" *").upper()
                       .replace(ASSET.upper().encode(), ASSET.encode())):
            with self.subTest(before=before):
                code, out, _ = self.merge(before)
                self.assertEqual((code, self.sums.read_bytes()), (0, before))
                self.assertEqual(out, f"SHA256SUMS: {ASSET} already listed, unchanged\n")

    def test_conflicting_line_is_refused_and_nothing_is_written(self):
        wrong = b"0" * 64 + f"  {ASSET}\n".encode()
        for before in (OTHER + wrong, OTHER + LINE + wrong, b"0" * 64 + f"  ./{ASSET}".encode()):
            with self.subTest(before=before):
                code, out, err = self.merge(before)
                self.assertEqual((code, out, self.sums.read_bytes()), (1, "", before))
                self.assertIn(f"already lists {ASSET} with SHA-256 {'0' * 64}", err)
                self.assertIn("nothing was changed", err)

    def test_a_similar_name_is_not_the_asset(self):
        before = OTHER + b"0" * 64 + f"  {ASSET}.sha256\n".encode()
        self.assertEqual(self.merge(before)[0], 0)
        self.assertEqual(self.sums.read_bytes(), before + LINE)


if __name__ == "__main__":
    unittest.main()
