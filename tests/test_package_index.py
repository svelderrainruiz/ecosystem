"""The package index of the repository (SYS-REQ-085): the rules of tools/package_index.py, each as one refusal."""
import contextlib
import hashlib
import io
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from tools.package_index import (
    add,
    check_entry,
    check_folder,
    check_line,
    lock_file,
    main,
    name_key,
    mount_type,
    network_share,
    refuse_share,
    written_line,
    join_rules,
    PACKAGES,
    PUBLISHER,
    render,
    take_lock,
    unlock_file,
    version_key,
)

SHA = hashlib.sha256(b"a package").hexdigest()
PREFIX = f"https://github.com/{PUBLISHER}/releases/download/"
GOOD = f'''name = "actor_framework_2024_for_2020"
github = "svelderrainruiz/ecosystem"

[[version]]
version = "2.0.0.23"
url = "{PREFIX}v1.1.0/actor_framework_2024_for_2020-2.0.0.23.vip"
sha256 = "{SHA}"
labview = ">=20.0"
'''


def write(folder, name, text):
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


class EntryFiles(unittest.TestCase):
    def check(self, text, name="actor_framework_2024_for_2020.toml"):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write(folder, name, text)
            return check_folder(folder)

    def test_a_entry_passes(self):
        self.assertEqual(self.check(GOOD), [])

    def test_b_real_folder_passes(self):
        self.assertEqual(check_folder(PACKAGES), [])

    def test_c_unknown_top_level_key(self):
        self.assertIn("unknown key 'licence'", self.check(GOOD + 'licence = "MIT"\n')[0])

    def test_d_name_and_file_name(self):
        self.assertIn("does not match the file name", self.check(GOOD, "other.toml")[0])
        self.assertEqual(name_key("Actor_Framework_2024_for_2020"), "actor_framework_2024_for_2020")

    def test_e_wrong_publisher(self):
        text = GOOD.replace(PUBLISHER, "ThatsTheEnd/Serializer")
        self.assertIn("github names", self.check(text)[0])

    def test_f_no_version_table(self):
        self.assertIn("no [[version]] table", self.check('name = "a"\ngithub = "svelderrainruiz/ecosystem"\nversion = []\n', "a.toml")[0])

    def test_g_unknown_version_key(self):
        self.assertIn("unknown key 'size'", self.check(GOOD + 'size = 1\n')[0])

    def test_h_version_not_whole(self):
        self.assertIn("is not a whole version", self.check(GOOD.replace("2.0.0.23", "v2.0"))[0])

    def test_i_version_listed_twice(self):
        second = GOOD + f'\n[[version]]\nversion = "2.0.0.23.0"\nurl = "{PREFIX}v1.1.0/a.vip"\nsha256 = "{SHA}"\n'
        self.assertIn("already listed as 2.0.0.23", self.check(second)[0])
        self.assertEqual(version_key("1.0.0"), version_key("1.0.0.0"))
        self.assertNotEqual(version_key("1.0.0"), version_key("1.0.0alpha1"))
        # lvpm's own examples (src/version.rs): -N after a tail is the pre-release's text; pieces compare, not strings
        self.assertEqual(version_key("2.3-1"), version_key("2.3.1"))
        self.assertNotEqual(version_key("0.1.0alpha1-1"), version_key("0.1.0alpha1"))
        self.assertNotEqual(version_key("1.0.0-alpha"), version_key("1.0.0-alpha-1"))
        self.assertEqual(version_key("0.1.0alpha-1"), version_key("0.1.0alpha1"))
        self.assertEqual(version_key("1.0.0ALPHA01"), version_key("1.0.0alpha1"))
        self.assertNotEqual(version_key("1.0.0alpha1-1"), version_key("1.0.0"))
        self.assertEqual(version_key("1.alpha"), version_key("1.0.alpha"))  # a component without leading digits counts as 0

    def test_j_url_rules(self):
        for url in ("https://example.com/svelderrainruiz/ecosystem/releases/download/v1.1.0/a.vip",
                    PREFIX + "v1.1.0/a/b.vip", PREFIX + "v1.1.0/actor_framework_2024_for_2020-2.0.0.23.vip/extra",
                    PREFIX + "v1.1.0/a\\b.vip", PREFIX + "v1.1.0", PREFIX + "//a.vip",
                    PREFIX + "v1.1.0/../a.vip", PREFIX + "v1.1.0/a%2Fb.vip",
                    f"https://user@github.com/{PUBLISHER}/releases/download/v1.1.0/a.vip",
                    PREFIX + "v1.1.0/a.vip?x=1", PREFIX + "v1.1.0/a.vip#f",
                    f"http://github.com/{PUBLISHER}/releases/download/v1.1.0/a.vip"):
            with self.subTest(url=url):
                self.assertIn("not a release file", self.check(GOOD.replace(PREFIX + "v1.1.0/actor_framework_2024_for_2020-2.0.0.23.vip", url))[0])
        self.assertEqual(self.check(GOOD.replace("https://github.com/", "https://GITHUB.COM/").replace(PUBLISHER, PUBLISHER.upper())), [])

    def test_k_sha256(self):
        self.assertIn("sha256 is not 64 hexadecimal digits", self.check(GOOD.replace(SHA, SHA[:63]))[0])
        self.assertEqual(self.check(GOOD.replace(SHA, SHA.upper())), [])

    def test_l_optional_keys(self):
        self.assertIn("labview is not a non-empty string", self.check(GOOD.replace('labview = ">=20.0"', 'labview = ""'))[0])
        self.assertIn("requires is not a list", self.check(GOOD.replace('labview = ">=20.0"', 'requires = "x"'))[0])

    def test_m_folder_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write(folder, "actor_framework_2024_for_2020.toml", GOOD)
            write(folder, "readme.txt", "x")
            (folder / "sub").mkdir()
            (folder / ".gitkeep").write_bytes(b"")
            problems = check_folder(folder)
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("readme.txt: not a .toml file", problems[0])
        self.assertIn("a sub-folder is not an entry file", problems[1])

    def test_n_not_toml(self):
        self.assertIn("not TOML", self.check("name = \n", "a.toml")[0])

    def test_o_assets_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, assets = Path(tmp) / "packages", Path(tmp) / "assets"
            folder.mkdir()
            assets.mkdir()
            write(folder, "actor_framework_2024_for_2020.toml", GOOD)
            self.assertIn("is not a file of the assets folder", check_folder(folder, assets)[0])
            (assets / "actor_framework_2024_for_2020-2.0.0.23.vip").write_bytes(b"another package")
            self.assertIn("the digest of", check_folder(folder, assets)[0])
            (assets / "actor_framework_2024_for_2020-2.0.0.23.vip").write_bytes(b"a package")
            self.assertEqual(check_folder(folder, assets), [])

    def test_p_add_refuses_and_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packages"
            package = Path(tmp) / "actor_framework_2024_for_2020-2.0.0.23.vip"
            package.write_bytes(b"a package")
            with self.assertRaisesRegex(ValueError, "not a whole version"):
                add(folder, "actor_framework_2024_for_2020", "v2", package, "v1.1.0")
            with self.assertRaisesRegex(ValueError, "cannot be a file name"):
                add(folder, "con", "1.0.0", package, "v1.1.0")
            for name in ("../evil", "a/b", "a\\b", "a:b"):
                with self.assertRaisesRegex(ValueError, "cannot be a file name"):
                    add(folder, name, "1.0.0", package, "v1.1.0")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()),
                             ["actor_framework_2024_for_2020-2.0.0.23.vip", "packages"])
            self.assertEqual([p.name for p in folder.iterdir()], [".lock"])  # the lock file is created before any refusal
            with self.assertRaisesRegex(ValueError, "not one path segment"):
                add(folder, "a", "1.0.0", package, "v1/x")
            path, created, _ = add(folder, "actor_framework_2024_for_2020", "2.0.0.23", package, "v1.1.0", ">=20.0")
            self.assertTrue(created)
            self.assertEqual(path.read_text(encoding="utf-8"), GOOD)
            with self.assertRaisesRegex(ValueError, "already listed"):
                add(folder, "actor_framework_2024_for_2020", "2.0.0.23.0", package, "v1.1.0")
            path, created, _ = add(folder, "actor_framework_2024_for_2020", "2.0.1", package, "v1.1.1", None, ["jki_lib_json >=1"])
            self.assertFalse(created)
            self.assertIn('requires = ["jki_lib_json >=1"]', path.read_text(encoding="utf-8"))
            self.assertEqual(check_folder(folder), [])
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [".lock", "actor_framework_2024_for_2020.toml"])
            self.assertEqual((folder / ".lock").read_bytes(), b"")  # the lock file holds no text
            self.assertEqual(check_folder(folder), [])  # and is not an entry file
            (folder / ".lock").write_bytes(b"x" * 4096)  # a lock file that grew: locked from byte 0 to beyond its end
            holder = os.open(folder / ".lock", os.O_RDWR)
            lock_file(holder)
            with self.assertRaisesRegex(ValueError, "another add command holds"):
                add(folder, "actor_framework_2024_for_2020", "2.0.2", package, "v1.1.2", dry_run=True)
            unlock_file(holder)
            os.close(holder)
            (folder / ".lock").write_bytes(b"")
            holder = os.open(folder / ".lock", os.O_RDWR)  # a second open file: what a second run holds
            lock_file(holder)
            with self.assertRaisesRegex(ValueError, "another add command holds"):
                add(folder, "actor_framework_2024_for_2020", "2.0.2", package, "v1.1.2")
            unlock_file(holder)
            os.close(holder)  # the operating system does this when a run ends, however it ended
            path, created, _ = add(folder, "actor_framework_2024_for_2020", "2.0.2", package, "v1.1.2")
            self.assertFalse(created)
            self.assertIn("2.0.2", path.read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [".lock", "actor_framework_2024_for_2020.toml"])
            holder = os.open(folder / ".lock", os.O_RDWR)
            lock_file(holder)
            with self.assertRaisesRegex(ValueError, "another add command holds"):  # a dry run takes the lock too
                add(folder, "actor_framework_2024_for_2020", "2.0.3", package, "v1.1.3", dry_run=True)
            unlock_file(holder)
            os.close(holder)
            path, created, text = add(folder, "actor_framework_2024_for_2020", "2.0.3", package, "v1.1.3", dry_run=True)
            self.assertFalse(created)
            self.assertIn('version = "2.0.3"', text)
            self.assertNotIn("2.0.3", path.read_text(encoding="utf-8"))  # a dry run writes nothing
            path.write_bytes(b"name = \n")
            with self.assertRaisesRegex(ValueError, "not TOML"):
                add(folder, "actor_framework_2024_for_2020", "2.0.2", package, "v1.1.2")
            path.write_text(GOOD.replace(PUBLISHER, "someone/else"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "github names someone/else"):  # the publisher of an existing file
                add(folder, "actor_framework_2024_for_2020", "2.0.2", package, "v1.1.2")
            self.assertNotIn("2.0.2", path.read_text(encoding="utf-8"))
            with mock.patch("tools.package_index.sha256_of", side_effect=OSError(13, "Permission denied")):
                with self.assertRaisesRegex(ValueError, r"cannot be read: Permission denied \(operating system error 13\)"):
                    add(folder, "actor_framework_2024_for_2020", "2.0.4", package, "v1.1.4", dry_run=True)

    @unittest.skipUnless(os.name == "nt", "the refusal of a replaced file that is open is a Windows rule")
    def test_t_reader_holding_the_entry_file(self):
        """On Windows a file that another program holds open cannot be replaced: the command refuses and leaves
        nothing of the refused write behind; the same add succeeds once the reader is closed."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packages"
            package = Path(tmp) / "a-1.0.0.vip"
            package.write_bytes(b"a package")
            path, _, _ = add(folder, "a", "1.0.0", package, "v1.0.0")
            reader = os.open(path, os.O_RDONLY)  # what an editor or a check running at the same time holds
            try:
                with self.assertRaisesRegex(ValueError, r"cannot be replaced \(Access is denied\)|cannot be replaced"):
                    add(folder, "a", "1.0.1", package, "v1.0.1")
            finally:
                os.close(reader)
            self.assertFalse((folder / "a.toml.pending").exists())
            self.assertNotIn("1.0.1", path.read_text(encoding="utf-8"))
            path, created, _ = add(folder, "a", "1.0.1", package, "v1.0.1")
            self.assertFalse(created)
            self.assertIn('version = "1.0.1"', path.read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [".lock", "a.toml"])

    def test_u_writer_that_takes_no_lock(self):
        """The entry file is read under the lock and replaced under the same lock; a writer that ignores the lock
        and changes the file in between is refused, so no entry is built on a file that no longer exists."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packages"
            package = Path(tmp) / "a-1.0.0.vip"
            package.write_bytes(b"a package")
            path, _, _ = add(folder, "a", "1.0.0", package, "v1.0.0")

            def writer(entry):
                path.write_bytes(path.read_bytes() + b"\n")
                return render(entry)

            with mock.patch("tools.package_index.render", side_effect=writer):
                with self.assertRaisesRegex(ValueError, "changed while the entry was built"):
                    add(folder, "a", "1.0.1", package, "v1.0.1")
            self.assertNotIn("1.0.1", path.read_text(encoding="utf-8"))
            self.assertFalse((folder / "a.toml.pending").exists())

    def test_r_written_file_is_toml(self):
        """What add writes is TOML: the standard library's parser reads the file back to the data it was built from."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            package = folder / "actor_framework_2024_for_2020-2.0.0.23.vip"
            package.write_bytes(b"a package")
            path, created, _ = add(folder, "actor_framework_2024_for_2020", "2.0.0.23", package, "v1.1.0", ">=20.0",
                                   ["jki_lib_json >=1"])
            self.assertTrue(created)
            expected = {"name": "actor_framework_2024_for_2020", "github": PUBLISHER,
                        "version": [{"version": "2.0.0.23",
                                     "url": f"{PREFIX}v1.1.0/actor_framework_2024_for_2020-2.0.0.23.vip",
                                     "sha256": SHA, "labview": ">=20.0", "requires": ["jki_lib_json >=1"]}]}
            self.assertEqual(tomllib.loads(path.read_text(encoding="utf-8")), expected)
            # the one escape an entry value can hold today: a quote in a tag (git allows one), read back by tomllib
            path, created, _ = add(folder, "quoted_tag", "1.0.0", package, 'v1.0"1')
            self.assertEqual(tomllib.loads(path.read_text(encoding="utf-8"))["version"][0]["url"], f'{PREFIX}v1.0"1/{package.name}')
            escaped = {"name": "x", "github": PUBLISHER, "versions": [{"version": "1.0", "url": 'https://h/x/a"b\\c.vip', "sha256": SHA}]}
            self.assertEqual(tomllib.loads(render(escaped))["version"], escaped["versions"])  # both escapes read back
            with self.assertRaisesRegex(ValueError, "holds a control character"):  # a rule with a new line is refused
                add(folder, "actor_framework_2024_for_2020", "2.0.2", package, "v1.1.2", None, ["a rule\nwith a new line"])
            with self.assertRaisesRegex(ValueError, "holds a control character"):
                add(folder, "actor\x7fframework", "1.0.0", package, "v1.0.0")
            with self.assertRaisesRegex(ValueError, "not a rule lvpm reads"):
                add(folder, "actor_framework_2024_for_2020", "2.0.3", package, "v1.1.3", None, ["bar =2"])
            entry = folder / "actor_framework_2024_for_2020.toml"
            entry.write_text(entry.read_text(encoding="utf-8").replace('requires = ["jki_lib_json >=1"]',
                                                                      'requires = ["jki_lib_json >=?"]'), encoding="utf-8")
            refused = [problem for problem in check_folder(folder) if problem.startswith(entry.name)]
            self.assertEqual(len(refused), 1, refused)  # the checker refuses the rule the writer would have refused
            self.assertIn("not a rule lvpm reads", refused[0])

    def test_v_assets_folder(self):
        """With a folder of the release's downloaded files the built file's digest is compared with the downloaded
        file of the same name before anything is written; a missing or differing file refuses the add."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "packages"
            assets = Path(tmp) / "download"
            assets.mkdir()
            package = Path(tmp) / "a-1.0.0.vip"
            package.write_bytes(b"a package")
            with self.assertRaisesRegex(ValueError, "downloaded file is missing"):
                add(folder, "a", "1.0.0", package, "v1.0.0", assets=assets)
            (assets / package.name).write_bytes(b"another package")
            with self.assertRaisesRegex(ValueError, "is not the file of the entry"):
                add(folder, "a", "1.0.0", package, "v1.0.0", assets=assets)
            self.assertEqual([p.name for p in folder.iterdir()], [".lock"])  # refused: no entry file, no pending file
            (assets / package.name).write_bytes(b"a package")
            path, created, _ = add(folder, "a", "1.0.0", package, "v1.0.0", assets=assets)
            self.assertTrue(created)
            self.assertEqual(check_folder(folder, assets), [])
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [".lock", "a.toml"])  # the order of a folder listing is the file system's

    @unittest.skipUnless(os.name == "nt", "the share check reads the drive type of Windows")
    def test_s_network_share_refused(self):
        """The index is written on one machine's local disk: a folder on a share is refused before a file of that
        folder is touched (the administrative share of this machine's temporary drive stands for any share). The
        drive type is read from the drive through the Windows API, so the folder is neither made nor looked up
        (a path that does not exist is refused like one that does)."""
        drive = tempfile.gettempdir()[0].upper()  # the drive of this machine's temporary folder
        share = "\\\\localhost\\" + drive + "$"
        folder = Path(share + r"\Users\public\packages")  # no folder is made or looked up: the drive is read
        self.assertFalse(folder.exists())
        self.assertEqual(network_share(folder), share)
        with self.assertRaisesRegex(ValueError, "network share"):
            refuse_share(folder)
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "a-1.0.0.vip"
            package.write_bytes(b"a package")
            with self.assertRaisesRegex(ValueError, "network share"):
                add(folder, "a", "1.0.0", package, "v1.0.0")
            self.assertFalse(folder.exists())  # refused before the folder was made

    def test_w_mount_type(self):
        """On Linux the type of the mount a folder stands on is read from /proc/self/mountinfo: the mount with the
        longest mount point that holds the folder, its name as the kernel writes it (\\040 is a space)."""
        lines = ["26 1 0:21 / / rw shared - ext4 /dev/sda1 rw",
                 "27 26 0:22 / /data rw - nfs4 server:/share rw",
                 "28 26 0:23 / /srv/with\\040space rw - ext4 /dev/sda2 rw",
                 "29 1 0:24 / /home rw shared:1 - ext4 /dev/sda3 rw"]
        self.assertEqual(mount_type("/home/lead/packages", lines), "ext4")
        self.assertEqual(mount_type("/data/packages", lines), "nfs4")
        self.assertEqual(mount_type("/srv/with space/packages", lines), "ext4")
        self.assertEqual(mount_type("/database/packages", lines), "ext4")  # /data does not hold /database
        self.assertEqual(mount_type("/", lines), "ext4")
        self.assertIsNone(mount_type("/packages", ["30 1 0:25 / rw - tmpfs tmpfs rw"]), "a line without a mount point")

    def test_check_line(self):
        """The count line of `check`: one entry file passes, zero or many pass; the clause of the digests follows
        --assets (three counts, both clauses)."""
        self.assertEqual(check_line(0, None), "packages/: 0 entry files pass; digests not compared (no --assets)")
        self.assertEqual(check_line(1, None), "packages/: 1 entry file passes; digests not compared (no --assets)")
        self.assertEqual(check_line(2, Path("assets")),
                         "packages/: 2 entry files pass; digests compared with the assets")

    def test_q_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "a-1.0.0.vip"
            package.write_bytes(b"a package")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["add", "--name", "con", "--version", "1.0.0", "--file", str(package), "--tag", "v1.0.0"]), 1)
                self.assertNotIn("created", out.getvalue())
        before = sorted(p.name for p in PACKAGES.iterdir() if p.suffix == ".toml")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["check"]), 0)
            self.assertEqual(out.getvalue(), check_line(len(before), None) + "\n")  # the folder's own count
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "dry_run_package-1.0.0.vip"
            package.write_bytes(b"a package")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                code = main(["add", "--name", "dry_run_package", "--version", "1.0.0", "--file", str(package),
                             "--tag", "v1.0.0", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), f'name = "dry_run_package"\ngithub = "{PUBLISHER}"\n\n[[version]]\nversion = "1.0.0"\n'
                                        f'url = "{PREFIX}v1.0.0/dry_run_package-1.0.0.vip"\nsha256 = "{SHA}"\n')
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "rule_package-1.0.0.vip"
            package.write_bytes(b"a package")
            for argv in (["bar >=2"], ["bar", ">=2"]):  # one rule, one or two arguments
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                    code = main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                 "--tag", "v1.0.0", "--requires", *argv, "--dry-run"])
                self.assertEqual(code, 0)
                self.assertIn('"bar >=2"', out.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                       "--tag", "v1.0.0", "--requires", ">=2", "--dry-run"]), 1)
            self.assertIn("package name is expected", err.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                       "--tag", "v1.0.0", "--requires", "bar", ">=2", ">=3", "--dry-run"]), 1)
            self.assertIn("requires holds 'bar >=2' and then '>=3': a name takes one operator and one version",
                          err.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                       "--tag", "v1.0.0", "--requires", "bar", ">=x", "--dry-run"]), 1)
            self.assertIn("'bar >=x', which is not a rule lvpm reads", err.getvalue())
            for argv in (["bar", ">", "2"], ["bar > 2"]):  # a rule of three arguments reads as one rule
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                           "--tag", "v1.0.0", "--requires", *argv, "--dry-run"]), 0)
                self.assertIn('"bar > 2"', out.getvalue())
            for argv in (["bar", ">"], ["bar", ">=", "x"], ["bar", ">=2", "bar2", ">=", "y"]):
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                           "--tag", "v1.0.0", "--requires", *argv, "--dry-run"]), 1)
                self.assertIn("which is not a rule lvpm reads", err.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                       "--tag", "v1.0.0", "--requires", ">=2", "--dry-run"]), 1)
            self.assertIn("package name is expected", err.getvalue())
            for argv in (["bar", ">"], ["bar", ">="]):  # an operator without a version
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(main(["add", "--name", "rule_package", "--version", "1.0.0", "--file", str(package),
                                           "--tag", "v1.0.0", "--requires", *argv, "--dry-run"]), 1)
                self.assertIn("which is not a rule lvpm reads", err.getvalue())
            self.assertEqual(join_rules(["bar >=2"]), ["bar >=2"])  # one argument
        self.assertEqual(sorted(p.name for p in PACKAGES.iterdir() if p.suffix == ".toml"), before)  # the dry run may leave .lock
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            assets = Path(tmp)  # the folder of the downloaded files holds the package file itself
            package = assets / "dry_run_package-1.0.0.vip"
            package.write_bytes(b"a package")
            code = main(["add", "--name", "dry_run_package", "--version", "1.0.0", "--file", str(package),
                         "--tag", "v1.0.0", "--assets", str(assets), "--dry-run"])
            self.assertEqual(code, 0, out.getvalue())
        line = written_line(PACKAGES / "dry_run_package.toml", created=True, name="dry_run_package", version="1.0.0",
                           tag="v1.0.0", assets=assets)
        self.assertIn("packages/dry_run_package.toml: created with dry_run_package 1.0.0; the release v1.0.0 was not read", line)
        self.assertIn(f"the digest of the file was compared with the downloaded file of the same name in {assets}", line)
        extended = written_line(PACKAGES / "a.toml", created=False, name="a", version="1.0.1", tag="v1.0.1", assets=None)
        self.assertIn("packages/a.toml: extended with a 1.0.1; the release v1.0.1 was not read", extended)
        self.assertIn("the file was not compared with the release's asset (no --assets)", extended)


if __name__ == "__main__":
    unittest.main()
