"""ecosystem#166: the pinned compile flags carry -NOCONFIG. Without it, makensis reads a nsisconf.nsh from the builder's own profile
(%APPDATA% on Windows, the home folder elsewhere) before the script, so a command in that file would reach installer.exe, the filing kit,
the concentrator kit and the guest pack harness. With the flag in installer/pins.json, no nsisconf.nsh outside the checkout is read.
Real makensis: the class is skipped without one; a host whose makensis does not read the profile's nsisconf.nsh fails the test."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tests.nsis_interp import NSIS


@unittest.skipUnless(shutil.which("makensis"), "makensis not installed")
class UserConfig(unittest.TestCase):
    def test_a_user_config_file_does_not_reach_the_compile_with_noconfig_166(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        # The two names makensis looks for in the profile: nsisconf.nsh on Windows (%APPDATA%), .nsisconf.nsh elsewhere (the home folder).
        for name in ("nsisconf.nsh", ".nsisconf.nsh"):
            (tmp / name).write_text('!error "nsisconf.nsh from the builder\'s profile reached the compile"\n', encoding="utf-8", newline="\n")
        # The environment of the build's tools: NSISDIR and NSISCONFDIR dropped, whatever their case (installer/build.py), and the profile is the temp folder.
        env = {k: v for k, v in os.environ.items() if k.upper() not in ("NSISDIR", "NSISCONFDIR")}
        env.update(HOME=str(tmp), APPDATA=str(tmp), USERPROFILE=str(tmp))
        r = subprocess.run(["makensis", "-V2", "-WX", "-INPUTCHARSET", "UTF8", f"-DOUTFILE={tmp / 'a.exe'}", str(NSIS / "main.nsi")],
                          cwd=REPO, env=env, capture_output=True, text=True)
        output = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, output)
        self.assertIn("reached the compile", output, "the nsisconf.nsh probe did not reach makensis on this host, so this host cannot prove -NOCONFIG")
        r = subprocess.run(["makensis", "-V2", "-WX", "-NOCONFIG", "-INPUTCHARSET", "UTF8", f"-DOUTFILE={tmp / 'b.exe'}", str(NSIS / "main.nsi")],
                          cwd=REPO, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("reached the compile", r.stdout + r.stderr)
        self.assertTrue((tmp / "b.exe").is_file() and (tmp / "b.exe").stat().st_size > 0)
