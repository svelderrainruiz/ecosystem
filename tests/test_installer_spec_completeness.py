"""Unit and refusal tests for installer.spec_check (INST-REQ-065, INST-REQ-090; INST-TC-052, INST-TC-053)."""

from __future__ import annotations

from pathlib import Path
import shutil
import tempfile
import unittest

from installer import spec_check


class TestInstallerSpecCompleteness(unittest.TestCase):
    def test_live_specification_folder_passes_machine_checks(self) -> None:
        """INST-REQ-065, INST-REQ-090 (INST-TC-052, INST-TC-053): live docs/installer-spec/ passes all checks."""
        summary = spec_check.check_spec_folder()
        self.assertEqual(summary["requirements"], 125)
        self.assertGreaterEqual(summary["test_cases"], 75)
        self.assertGreater(summary["decisions_traced"], 10)
        self.assertEqual(spec_check.main(["check"]), 0)

    def test_refuses_broken_link_missing_title_non_normative_or_untraced_id(self) -> None:
        """INST-REQ-065, INST-REQ-090: negative checks refuse broken links, missing titles, non-normative rows, and untraced IDs."""
        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "installer-spec"
            shutil.copytree(spec_check.DEFAULT_SPEC_DIR, copy_dir)

            srs_p = copy_dir / "srs.md"
            orig_srs = srs_p.read_text(encoding="utf-8")

            srs_p.write_text(orig_srs + "\nSee [missing](does-not-exist.md).\n", encoding="utf-8")
            with self.assertRaises(spec_check.SpecCheckError):
                spec_check.check_spec_folder(copy_dir)

            srs_p.write_text("No heading on line one\n" + orig_srs, encoding="utf-8")
            with self.assertRaises(spec_check.SpecCheckError):
                spec_check.check_spec_folder(copy_dir)

            srs_p.write_text(orig_srs.replace("shall", "might"), encoding="utf-8")
            with self.assertRaises(spec_check.SpecCheckError):
                spec_check.check_spec_folder(copy_dir)

            srs_p.write_text(orig_srs, encoding="utf-8")
            tp_p = copy_dir / "test-plan.md"
            tp_p.write_text(tp_p.read_text(encoding="utf-8") + "\n| INST-TC-999 | orphan |\n", encoding="utf-8")
            with self.assertRaises(spec_check.SpecCheckError):
                spec_check.check_spec_folder(copy_dir)


if __name__ == "__main__":
    unittest.main()
