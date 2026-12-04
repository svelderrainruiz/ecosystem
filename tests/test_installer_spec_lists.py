"""The installer specification's requirement lists agree (ecosystem#32): the count line of srs.md states its number of
INST-REQ rows, and rtm.csv holds exactly the rows of rtm.md's traceability table, in the same order, with the same cells."""
import csv
import re
import unittest
from pathlib import Path

SPEC = Path(__file__).resolve().parent.parent / "docs" / "installer-spec"
ROW = re.compile(r"^\| (INST-REQ-\d{3}) \|.*$", re.M)


def read(name):
    return (SPEC / name).read_text(encoding="utf-8")


def cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


class RequirementListsAgree(unittest.TestCase):
    def test_the_count_line_states_the_number_of_rows(self):
        srs = read("srs.md")
        count = re.search(r"^Requirement count: (\d+)\.$", srs, re.M)
        self.assertIsNotNone(count, "srs.md has no count line")
        ids = [m.group(1) for m in ROW.finditer(srs)]
        self.assertEqual(len(ids), len(set(ids)), "srs.md repeats a requirement")
        self.assertEqual(int(count.group(1)), len(ids))

    def test_rtm_md_and_rtm_csv_hold_the_same_rows_as_srs_md(self):
        srs = {m.group(1) for m in ROW.finditer(read("srs.md"))}
        md = [cells(m.group(0)) for m in ROW.finditer(read("rtm.md"))]
        with (SPEC / "rtm.csv").open(encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            self.assertEqual(next(reader), ["Requirement", "Decision", "Architecture", "TestID", "Status"])
            rows = list(reader)
        self.assertEqual({r[0] for r in md}, srs)
        self.assertEqual(rows, md)


if __name__ == "__main__":
    unittest.main()
