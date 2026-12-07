"""tools/release_sums.py: merging the snapshot's line into a release's SHA256SUMS (ecosystem#89; SYS-REQ-067)."""
import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from tests.test_requirements_schema import SHA1, SHA256, member, no_surface_member, snapshot, unread_member
from tools.release_sums import ROOT, main, verify_release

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

    def merge(self, before, *options):
        if before is not None:
            self.sums.write_bytes(before)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([*options, str(self.sums), str(self.root / ASSET)])
        return code, out.getvalue(), err.getvalue()

    def test_absent_file_is_refused_and_not_created(self):
        for options in ((), ("--replace-stale",)):
            with self.subTest(options=options):
                code, out, err = self.merge(None, *options)
                self.assertEqual((code, out, self.sums.exists()), (1, "", False))
                self.assertIn("SHA256SUMS is absent: the draft must carry its kit's SHA256SUMS", err)
                self.assertIn("restore it from that attempt's log and rerun the failed jobs", err)

    def test_only_a_versioned_release_tag_is_accepted(self):
        for tag, code in (("v1.2.3", 0), ("concentrator-v0.3.0", 0), ("v0.0.0-dryrun.2", 0),
                          ("installer-test-d15f56810fb7", 1), ("v1.2", 1), ("v1.2.3#x", 1), ("v1.2.3%2F", 1),
                          ("concentrator-1.2.3", 1), ("", 1), ("v1.2.3\n", 1)):
            with self.subTest(tag=tag):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(main(["--check-tag", tag]), code)
                if code:
                    self.assertIn("not a versioned release tag; installer-test-* kits do not carry the snapshot",
                                  err.getvalue())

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
                self.assertIn(f"delete {ASSET} from the draft (gh release delete-asset <tag> {ASSET}) and dispatch", err)

    def test_replace_stale_drops_only_the_lines_that_name_the_asset(self):
        wrong = b"0" * 64 + f"  {ASSET}\n".encode()
        for before, after in ((OTHER + wrong, OTHER + LINE), (wrong + OTHER, OTHER + LINE),
                              (OTHER + wrong.rstrip(b"\n"), OTHER + LINE), (wrong + OTHER + wrong, OTHER + LINE)):
            with self.subTest(before=before):
                code, out, _ = self.merge(before, "--replace-stale")
                self.assertEqual((code, self.sums.read_bytes()), (0, after))
                self.assertEqual(out, f"SHA256SUMS: {ASSET} replaced its stale line\n")
        for before, after in ((OTHER, OTHER + LINE), (OTHER + LINE, OTHER + LINE)):
            with self.subTest(before=before):
                self.assertEqual(self.merge(before, "--replace-stale")[0], 0)
                self.assertEqual(self.sums.read_bytes(), after)

    def test_a_similar_name_is_not_the_asset(self):
        before = OTHER + b"0" * 64 + f"  {ASSET}.sha256\n".encode()
        self.assertEqual(self.merge(before)[0], 0)
        self.assertEqual(self.sums.read_bytes(), before + LINE)


LISTED = ["svelderrainruiz/labview-benchmark-actor", "svelderrainruiz/ecosystem",
          "labview-benchmark-actor-plugins/diadem-reviewer-station"]


def release_snapshot():
    return snapshot(members=[member(), member(repository="svelderrainruiz/ecosystem"),
                             member(repository="labview-benchmark-actor-plugins/diadem-reviewer-station", commit=SHA256)])


class VerifyReleaseTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.sums, self.snapshot = self.root / "SHA256SUMS", self.root / ASSET
        self.sources = self.root / "sources.json"
        listed = [{"repository": name, "visibility": "public", "tables": []} for name in LISTED]
        listed.append({"repository": "svelderrainruiz/private-member", "visibility": "private", "tables": []})
        self.sources.write_text(json.dumps({"schema": "ecosystem-requirements-sources@1", "members": listed}),
                                encoding="utf-8")

    def verify(self, value, commit=SHA1, sums=None):
        content = json.dumps(value).encode() if isinstance(value, dict) else value
        self.snapshot.write_bytes(content)
        line = f"{hashlib.sha256(content).hexdigest()}  {ASSET}\n".encode()
        self.sums.write_bytes(OTHER + line if sums is None else sums(line))
        return verify_release(self.sums, self.snapshot, commit, self.sources)

    def refused(self, fragment, value=None, **options):
        problems = self.verify(release_snapshot() if value is None else value, **options)
        self.assertTrue(any(fragment in problem for problem in problems), problems)

    def test_a_published_snapshot_passes_every_rule(self):
        self.assertEqual(self.verify(release_snapshot()), [])
        value = release_snapshot()
        value["builder"]["commit"] = value["members"][1]["commit"] = SHA256
        self.assertEqual(self.verify(value, SHA256), [])

    def test_the_line_must_match_the_bytes_once(self):
        self.refused("with SHA-256 " + "0" * 64, sums=lambda line: OTHER + b"0" * 64 + f"  {ASSET}\n".encode())
        self.refused(f"lists {ASSET} 0 times", sums=lambda line: OTHER)
        self.refused(f"lists {ASSET} 2 times", sums=lambda line: line + OTHER + line)

    def test_the_snapshot_must_be_valid_against_the_schema(self):
        value = release_snapshot()
        value["scope"] = "laptop"
        self.refused("schema: ", value)
        self.refused("is not UTF-8 JSON", b"{not json")

    def test_the_snapshot_scope_is_public(self):
        value = release_snapshot()
        value["scope"] = "local"
        self.refused("the snapshot's scope is local, not public", value)

    def test_the_members_are_the_public_members_of_sources_json(self):
        value = release_snapshot()
        del value["members"][2]
        self.refused(f"member {LISTED[2]} listed in requirements/sources.json is missing", value)
        value = release_snapshot()
        value["members"].append(member(repository="svelderrainruiz/unlisted-member"))
        self.refused("member svelderrainruiz/unlisted-member is not listed in requirements/sources.json", value)

    def test_each_member_appears_once_with_a_full_commit(self):
        value = release_snapshot()
        value["members"].append(copy.deepcopy(value["members"][0]))
        self.refused("labview-benchmark-actor appears 2 times", value)
        value = release_snapshot()
        value["members"][2]["commit"] = SHA256[:40].upper()
        self.refused("diadem-reviewer-station has no full commit", value)
        value = release_snapshot()
        del value["members"][0]["commit"]
        self.refused("labview-benchmark-actor has no full commit", value)

    def test_no_member_is_unknown(self):
        self.refused("svelderrainruiz/ecosystem is unknown (state unknown, level UNKNOWN): the default branch could not be read",
                     snapshot(members=[member(), unread_member()]))
        self.refused("no docs/requirements/api-surface.csv at this commit",
                     snapshot(members=[member(), no_surface_member()]))

    def test_the_snapshot_was_built_from_the_release_commit(self):
        self.refused(f"was built from {SHA1}, not from the release commit {SHA256}", commit=SHA256)
        value = release_snapshot()
        value["members"][1]["commit"] = SHA256
        self.refused(f"member svelderrainruiz/ecosystem is at {SHA256}", value)
        self.refused("is not 40 or 64 lowercase hex digits", commit=SHA1[:12])

    def test_the_builder_is_this_repository_and_its_own_member_is_checked_by_name(self):
        value = release_snapshot()
        value["builder"]["repository"] = "svelderrainruiz/labview-benchmark-actor"
        value["members"][1]["commit"] = SHA256
        problems = self.verify(value)
        self.assertIn("the snapshot names builder svelderrainruiz/labview-benchmark-actor, not svelderrainruiz/ecosystem",
                      problems)
        self.assertIn(f"member svelderrainruiz/ecosystem is at {SHA256}, not at the release commit {SHA1}", problems)

    def test_a_member_without_a_repository_name_is_refused_without_a_traceback(self):
        for name in (["x"], {}):
            value = release_snapshot()
            value["members"][2]["repository"] = name
            self.verify(value)
            with self.subTest(repository=name):
                run = subprocess.run([sys.executable, "-m", "tools.release_sums", "--verify", SHA1, str(self.sums),
                                      str(self.snapshot)], cwd=ROOT, capture_output=True, text=True)
                self.assertEqual((run.returncode, run.stdout), (1, ""))
                self.assertIn("release verify refused: member #3 has no repository name\n", run.stderr)
                self.assertNotIn("Traceback", run.stderr)

    def test_the_cli_prints_every_refusal_and_writes_nothing(self):
        value = release_snapshot()
        value["members"][0]["state"] = "unknown"
        self.verify(value, sums=lambda line: OTHER)
        before = (self.sums.read_bytes(), self.snapshot.read_bytes())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["--verify", SHA256, str(self.sums), str(self.snapshot)])
        self.assertEqual((code, out.getvalue()), (1, ""))
        self.assertTrue(all(line.startswith("release verify refused: ") for line in err.getvalue().splitlines()))
        for fragment in (f"lists {ASSET} 0 times", "schema: ", "labview-benchmark-actor is unknown", "not from the release commit"):
            self.assertIn(fragment, err.getvalue())
        self.assertEqual((self.sums.read_bytes(), self.snapshot.read_bytes()), before)
        self.verify(release_snapshot())
        with redirect_stdout(out):
            self.assertEqual(main(["--verify", SHA1, str(self.sums), str(self.snapshot)]), 0)
        self.assertIn(f"verified against SHA256SUMS and commit {SHA1}", out.getvalue())


if __name__ == "__main__":
    unittest.main()
