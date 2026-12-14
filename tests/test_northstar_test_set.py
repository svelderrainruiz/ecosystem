"""The north-star test set of testdata/northstar is built by tools/northstar_test_set.py from the wei05 golden
fixture (ecosystem#61). The tests hold the writer to the bytes of the golden split, the rules of the layout, and the
agreement of the committed files and labels with a fresh build."""
import contextlib
import hashlib
import importlib.util
import io
import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SET = ROOT / "testdata" / "northstar"
_SPEC = importlib.util.spec_from_file_location("northstar_test_set", ROOT / "tools" / "northstar_test_set.py")
ns = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ns)

# The values the fixture's golden.json records for the split and the three selected frames' pixels.
SPLIT_SHA256 = "eb79d94580eff092149df2418ddd7bf94e6beed1a9f12fce74b678314256c1f2"
PIXEL_SHA256 = ["c353945cbb797ea630d7338761e66c89edcc9ad28b0bd5c895dc9d57843b1256",
                "b8cd5bd7c99179b5ecf49a3e6b8f07b62a0c7f8f9b0becc5e4ba7838b84948ac",
                "8ffb31d9d50a092d4c727a11a6873cca7737c0811b72cfac7b32ac17b0495f76"]


def labels():
    return json.loads(ns.LABELS.read_text(encoding="utf-8"))


class Writer(unittest.TestCase):
    def test_the_first_image_segment_is_rebuilt_byte_for_byte(self):
        golden = ns.SPLIT.read_bytes()
        self.assertEqual(hashlib.sha256(golden).hexdigest(), SPLIT_SHA256)
        first_length = 28 + struct.unpack("<Q", golden[12:20])[0]
        ms, _, _, pixels = ns.read_split(ns.SPLIT)[0]
        segment = ns.Segment()
        segment.object("/")
        segment.object("/'Images'")
        segment.object(f"/'Images'/'Frame_{ms}'", ns.Segment.U32, struct.unpack("<15I", pixels),
                       [("NI_ChannelName", ns.Segment.STRING, f"Frame_{ms}")])
        self.assertEqual(segment.bytes(), golden[:first_length])

    def test_every_indexed_frame_is_the_split_and_the_png_it_names(self):
        index = json.loads(ns.INDEX.read_text(encoding="utf-8"))
        golden = ns.SPLIT.read_bytes()
        self.assertEqual([f["CaptureMs"] for f in index["Frames"]], [1700000000017, 1700000001017, 1700000002999])
        for frame, (ms, offset, size, pixels) in zip(index["Frames"], ns.read_split(ns.SPLIT)):
            self.assertEqual((frame["AbsoluteByteOffset"], frame["ByteLength"]), (offset, size))
            self.assertEqual(pixels, golden[offset:offset + size])
            self.assertEqual(hashlib.sha256(pixels).hexdigest(), frame["PixelSha256Hex"].lower())
            self.assertEqual(hashlib.sha256((SET / frame["PngPath"]).read_bytes()).hexdigest(), frame["PngSha256Hex"].lower())
            self.assertEqual((frame["Width"], frame["Height"]), ns.png_size((SET / frame["PngPath"]).read_bytes()))
        self.assertEqual([f["PixelSha256Hex"].lower() for f in index["Frames"]], PIXEL_SHA256)


class Rules(unittest.TestCase):
    def test_resampling_is_linear_between_raw_samples_and_holds_the_ends(self):
        self.assertEqual(ns.resample([0, 250, 500, 1000], [10, 20, 40, 80], 0, 11),
                         [10, 14, 18, 24, 32, 40, 48, 56, 64, 72, 80])

    def test_a_hit_is_a_run_strictly_above_the_threshold(self):
        self.assertEqual(ns.crossings([0, 100, 200, 300, 400], [5, 9, 10, 5, 11], 9), [[(200, 10)], [(400, 11)]])


class Committed(unittest.TestCase):
    def test_the_committed_files_and_labels_agree_with_a_fresh_build(self):
        northstar, index, resampled = ns.build()
        self.assertEqual(ns.NORTHSTAR.read_bytes(), northstar)
        self.assertEqual(ns.INDEX.read_bytes(), (json.dumps(index, indent=2) + "\n").encode("utf-8"))
        self.assertEqual(ns.check_labels(labels(), index, resampled), [])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ns.main(["--check"]), 0)

    def test_a_label_that_disagrees_with_the_set_is_reported(self):
        _, index, resampled = ns.build()
        changed = labels()
        changed["chartPoints"][1]["Value"] = 89.0
        self.assertEqual(len(ns.check_labels(changed, index, resampled)), 1)
        changed = labels()
        changed["chartPoints"][2]["Value"] = 8120.0000000001  # rounding only
        self.assertEqual(ns.check_labels(changed, index, resampled), [])
        changed = labels()
        changed["chartPoints"][0]["Value"] -= 0.01  # a last digit that differs is not rounding
        self.assertEqual(len(ns.check_labels(changed, index, resampled)), 1)
        changed = labels()
        changed["expectedHits"][2]["FirstAboveMs"] = 1700000001800
        self.assertEqual(len(ns.check_labels(changed, index, resampled)), 1)

    def test_the_index_holds_the_layout(self):
        _, index, _ = ns.build()
        self.assertEqual(index["metricGrid"], {"StartMs": 1700000000000, "StepMs": 100, "Count": 36})
        self.assertEqual([(h["Channel"], h["StartMs"], h["EndMs"]) for h in index["Hits"]],
                         [("CpuPct", 1700000001500, 1700000002300), ("RamMb", 1700000001300, 1700000001900)])
        self.assertEqual([h["RepresentativeFrames"] for h in index["Hits"]], [[1700000000017, 1700000001017, 1700000002999]] * 2)
        split = index["Splits"][0]
        self.assertEqual((split["FileName"], split["ByteSize"], split["Sha256"].lower()), ("images-00001.tdms", 690, SPLIT_SHA256))
        self.assertEqual(sorted(ns.METRICS), ["CpuPct", "DiskPct", "Disk_0_C__ReadMBs", "Disk_0_C__WriteMBs", "RamMb"])

    def test_nptdms_reads_the_north_star(self):
        try:
            import nptdms
        except ImportError:
            self.skipTest("npTDMS is not installed")
        _, index, resampled = ns.build()
        tdms = nptdms.TdmsFile(str(ns.NORTHSTAR))
        self.assertEqual([g.name for g in tdms.groups()], ["Laptop", "ImageIndex", "Splits", "Hits"])
        for name in ns.METRICS:
            self.assertEqual(list(tdms["Laptop"][name][:]), resampled[name])
            self.assertEqual(tdms["Laptop"][name].properties["NI_ChannelName"], name)
        frame = index["Frames"][1]
        self.assertEqual(list(tdms["ImageIndex"][f"Frame_{frame['CaptureMs']}_Meta"][:]),
                         [frame["CaptureMs"], frame["AbsoluteByteOffset"], frame["ByteLength"], frame["TdmsValueOffset"], frame["Width"], frame["Height"]])
        self.assertEqual(bytes(tdms["ImageIndex"][f"Frame_{frame['CaptureMs']}_PixelSha256"][:]).hex().upper(), frame["PixelSha256Hex"])


if __name__ == "__main__":
    unittest.main()
