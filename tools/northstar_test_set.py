#!/usr/bin/env python3
"""The north-star test set built from the four synthetic frames of the wei05 golden fixture.

ecosystem#61 (SYS-REQ-030, SYS-REQ-033 to SYS-REQ-039). The set is public and holds no customer
data. Its four frames are the `wei05-golden` fixture of the labview-benchmark-actor repository:
5x3 pixels made by a formula. The split `wei05-series/images-00001.tdms` is what wei05 `build`
wrote for three of them; it is kept here unchanged, with its SHA-256 in the tests.

The north star follows wei05's TDMS layout (`docs/formats/tdms-layout.md` in that private
repository, cited by name): one file, `northstar.tdms`, with the groups

- `Laptop`: the metric group. Each metric has a raw-timestamp channel (`_raw_ts`, epoch
  milliseconds), a raw value channel (`_raw`) and a resampled channel on the one 10 Hz grid
  of the group;
- `ImageIndex`: for each indexed frame a `Frame_<ms>_Meta` channel of six doubles, and a
  `Frame_<ms>_PngSha256` and a `Frame_<ms>_PixelSha256` channel of 32 bytes;
- `Splits` and `Hits`: properties only, no channels.

`index.json` holds the same three groups' data as JSON, and `labels.json` holds the labels.
The standard library writes every byte of the TDMS file, so `--check` rebuilds the files in
memory and compares them with the committed ones.

    python tools/northstar_test_set.py           write northstar.tdms and index.json
    python tools/northstar_test_set.py --check   compare the committed files with a fresh build
"""
import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "testdata" / "northstar"
SPLIT = ROOT / "wei05-series" / "images-00001.tdms"
NORTHSTAR = ROOT / "northstar.tdms"
INDEX = ROOT / "index.json"
LABELS = ROOT / "labels.json"

MACHINE = "Laptop"
CAPTURE_META = {"workload": "synthetic: the wei05 golden frames", "plane": "test", "source": "labview-benchmark-actor/wei05-golden",
                "frameIntervalSeconds": 1.0}
FIRST_MS, STEP_MS, SAMPLES = 1700000000000, 250, 15
# One raw sample every 250 ms; the frames were captured between the first and the last sample.
METRICS = {
    "CpuPct": ("%", (12, 15, 20, 34, 55, 78, 96, 99, 97, 93, 88, 70, 45, 30, 22)),
    "RamMb": ("MB", (4100, 4300, 5200, 6100, 7000, 8400, 8600, 8500, 8000, 7200, 6500, 6000, 5800, 5600, 5500)),
    "DiskPct": ("%", (41, 41, 41.5, 42, 42, 43, 43, 44, 44, 44.5, 45, 45, 45, 45.5, 46)),
    "Disk_0_C__WriteMBs": ("MB/s", (0.5, 1.2, 2.4, 6.1, 9.8, 12.4, 8.7, 5.5, 3.9, 2.2, 1.8, 1.1, 0.9, 0.7, 0.6)),
    "Disk_0_C__ReadMBs": ("MB/s", (3.2, 4.1, 5.0, 7.4, 8.2, 9.9, 7.1, 5.3, 4.4, 3.8, 3.1, 2.9, 2.4, 2.2, 2.1)),
}
DISK_NAME_RAW = "0 C:"  # the disk's name as the capture recorded it; the channel name keeps [A-Za-z0-9_] only
THRESHOLDS = {"CpuPct": 90, "RamMb": 8192, "DiskPct": 80}
GRID_MS = 100
SECONDS_1904_TO_1970 = 2082844800


def u32(n):
    return struct.pack("<I", n)


def u64(n):
    return struct.pack("<Q", n)


def tdms_timestamp(ms):
    """A TDMS TIMESTAMP (16 bytes) for an epoch-millisecond value: seconds since 1904-01-01 UTC and the fraction in 2^-64 units."""
    seconds, rest = divmod(int(ms), 1000)
    return struct.pack("<Qq", (rest << 64) // 1000, seconds + SECONDS_1904_TO_1970)


class Segment:
    """One TDMS segment: a lead-in, the objects with their properties, and the raw data, each object's data in a row."""
    STRING, DOUBLE, U8, U32, TIMESTAMP, NONE = 0x20, 0x0A, 0x05, 0x07, 0x44, 0xFFFFFFFF
    FORMATS = {DOUBLE: "<%dd", U32: "<%dI"}
    INDEX_LENGTH = 20  # the raw data index: its own length, the data type, the array dimension 1 and the number of values

    def __init__(self):
        self.objects = []  # (path, data type, values, [(property name, property type, value)])

    def object(self, path, data_type=NONE, values=(), props=()):
        self.objects.append((path, data_type, values, list(props)))

    @staticmethod
    def string(text):
        """A TDMS string: a u32 length and the UTF-8 bytes."""
        raw = text.encode("utf-8")
        return u32(len(raw)) + raw

    @staticmethod
    def property(name, data_type, value):
        head = Segment.string(name) + u32(data_type)
        if data_type == Segment.STRING:
            return head + Segment.string(value)
        if data_type == Segment.DOUBLE:
            return head + struct.pack("<d", value)
        if data_type == Segment.TIMESTAMP:
            return head + value
        raise ValueError(f"a property of type {data_type:#x}: {name}")

    def entry(self, path, data_type, values, props):
        """An object's entry: its name, its raw data index, and its properties."""
        out = self.string(path) + u32(self.INDEX_LENGTH if data_type != self.NONE else self.NONE)
        if data_type != self.NONE:
            out += u32(data_type) + u32(1) + u64(len(values))
        return out + u32(len(props)) + b"".join(self.property(*prop) for prop in props)

    def raw(self, data_type, values):
        if data_type == Segment.U8:
            return bytes(values)
        return struct.pack(self.FORMATS[data_type] % len(values), *values)

    def bytes(self):
        metadata = u32(len(self.objects)) + b"".join(self.entry(*obj) for obj in self.objects)
        raw = b"".join(self.raw(data_type, values) for _, data_type, values, _ in self.objects if data_type != Segment.NONE)
        # ToC 0x0E: metadata, a new object list and raw data; the lead-in's offsets count from the end of the lead-in.
        return b"TDSm" + u32(0x0E) + u32(4712) + u64(len(metadata) + len(raw)) + u64(len(metadata)) + metadata + raw


def read_split(path):
    """The frame channels of a split file: (capture ms, absolute byte offset, byte length, pixel bytes) for each, in file order."""
    frames, data, offset = [], Path(path).read_bytes(), 0
    while offset < len(data):
        if data[offset:offset + 4] != b"TDSm":
            raise ValueError(f"{path}: no segment lead-in at byte {offset}")
        if data[offset:offset + 28][4:8] != u32(0x0E):
            raise ValueError(f"{path}: a segment lead-in with another table of contents at byte {offset}")
        _, _, _, next_offset, raw_offset = struct.unpack("<4sIIQQ", data[offset:offset + 28])
        count = struct.unpack("<I", data[offset + 28:offset + 32])[0]
        pos, raw_pos = offset + 32, offset + 28 + raw_offset
        for _ in range(count):
            name_len = struct.unpack("<I", data[pos:pos + 4])[0]
            name = data[pos + 4:pos + 4 + name_len].decode("utf-8")
            index_header = struct.unpack("<I", data[pos + 4 + name_len:pos + 8 + name_len])[0]
            pos += 8 + name_len
            if index_header != Segment.NONE:
                # The index after its length: the data type, the array dimension and the number of values.
                data_type, _, values = struct.unpack("<IIQ", data[pos:pos + 16])
                pos += index_header - 4
                if name.startswith("/'Images'/"):
                    if data_type != Segment.U32:
                        raise ValueError(f"{path}: {name} is not a u32 channel")
                    size = values * 4
                    frames.append((int(name.rsplit("_", 1)[1].rstrip("'")), raw_pos, size, data[raw_pos:raw_pos + size]))
                    raw_pos += size
            prop_count = struct.unpack("<I", data[pos:pos + 4])[0]
            pos += 4
            for _ in range(prop_count):
                plen = struct.unpack("<I", data[pos:pos + 4])[0]
                ptype = struct.unpack("<I", data[pos + 4 + plen:pos + 8 + plen])[0]
                pos += 8 + plen
                if ptype == Segment.STRING:
                    pos += 4 + struct.unpack("<I", data[pos:pos + 4])[0]
                elif ptype == Segment.DOUBLE:
                    pos += 8
                else:
                    raise ValueError(f"{path}: a property of type {ptype:#x} on {name}")
        offset += 28 + next_offset
    return frames


def png_size(png):
    """(width, height) from a PNG's IHDR chunk."""
    return struct.unpack(">II", png[16:24])


def grid(times):
    """The group's one grid: its first time, floored to the grid step, and its number of points."""
    start = min(times) // GRID_MS * GRID_MS
    return start, (max(times) - start) // GRID_MS + 1


def resample(times, values, start, count):
    """The values on the grid: linear interpolation between bracketing samples; the first or last raw value is held outside their range."""
    out = []
    for k in range(count):
        g = start + GRID_MS * k
        if g <= times[0]:
            out.append(values[0])
        elif g >= times[-1]:
            out.append(values[-1])
        else:
            i = next(n for n, t in enumerate(times) if t > g)
            t0, t1, v0, v1 = times[i - 1], times[i], values[i - 1], values[i]
            out.append(v0 if t1 == t0 else v0 + (v1 - v0) * (g - t0) / (t1 - t0))
    return out


def crossings(times, values, threshold):
    """The runs of values strictly above a threshold (a rising edge starts a run; one hit per run)."""
    hits, run = [], []
    for t, v in zip(times, values):
        if v > threshold:
            run.append((t, v))
        elif run:
            hits.append(run)
            run = []
    if run:
        hits.append(run)
    return hits


def build():
    """(north star bytes, index dict)."""
    times = [FIRST_MS + STEP_MS * k for k in range(SAMPLES)]
    start, count = grid(times)
    grid_times = [start + GRID_MS * k for k in range(count)]
    segment = Segment()
    segment.object("/")
    segment.object(f"/'{MACHINE}'", props=[(k, Segment.STRING if isinstance(v, str) else Segment.DOUBLE, v) for k, v in CAPTURE_META.items()])
    resampled = {}
    for name, (unit, values) in METRICS.items():
        resampled[name] = resample(times, values, start, count)
        disk = [(("disk_name_raw", Segment.STRING, DISK_NAME_RAW))] if name.startswith("Disk_") else []
        for suffix, data, unit_string in (("_raw_ts", times, "ms"), ("_raw", values, unit), ("", resampled[name], unit)):
            props = [("NI_ChannelName", Segment.STRING, name + suffix), ("unit_string", Segment.STRING, unit_string)] + disk
            if not suffix:
                props += [("wf_increment", Segment.DOUBLE, GRID_MS / 1000), ("wf_start_time", Segment.TIMESTAMP, tdms_timestamp(start))]
            segment.object(f"/'{MACHINE}'/'{name}{suffix}'", Segment.DOUBLE, data, props)

    frames = []
    for n, (ms, offset, size, pixels) in enumerate(read_split(SPLIT), 1):
        png = (ROOT / "input" / f"frame-{n:05d}.png").read_bytes()
        width, height = png_size(png)
        frames.append({"CaptureMs": ms, "SplitPath": SPLIT.relative_to(ROOT).as_posix(), "AbsoluteByteOffset": offset, "ByteLength": size,
                       "TdmsValueOffset": 0, "Width": width, "Height": height, "PngPath": f"input/frame-{n:05d}.png",
                       "PngSha256Hex": hashlib.sha256(png).hexdigest().upper(), "PixelSha256Hex": hashlib.sha256(pixels).hexdigest().upper()})
    segment.object("/'ImageIndex'")
    for f in frames:
        meta = [f["CaptureMs"], f["AbsoluteByteOffset"], f["ByteLength"], f["TdmsValueOffset"], f["Width"], f["Height"]]
        segment.object(f"/'ImageIndex'/'Frame_{f['CaptureMs']}_Meta'", Segment.DOUBLE, meta)
        for field in ("PngSha256", "PixelSha256"):
            segment.object(f"/'ImageIndex'/'Frame_{f['CaptureMs']}_{field}'", Segment.U8, bytes.fromhex(f[f"{field}Hex"]))
    split_bytes = SPLIT.read_bytes()
    splits = [{"FileName": SPLIT.name, "StartMs": frames[0]["CaptureMs"], "EndMs": frames[-1]["CaptureMs"], "ByteSize": len(split_bytes),
               "Sha256": hashlib.sha256(split_bytes).hexdigest().upper()}]
    segment.object("/'Splits'", props=[(f"Split_{i}_{k}", Segment.STRING if isinstance(v, str) else Segment.DOUBLE, v)
                                      for i, s in enumerate(splits, 1) for k, v in s.items()])
    hits = []
    for name, threshold in THRESHOLDS.items():
        for run in crossings(grid_times, resampled[name], threshold):
            ms = [f["CaptureMs"] for f in frames if run[0][0] - 5000 <= f["CaptureMs"] <= run[-1][0] + 5000]
            hits.append({"StartMs": run[0][0], "EndMs": run[-1][0], "Channel": name, "Value": max(v for _, v in run),
                         "Analysis": "threshold-crossing", "RepresentativeFrames": ms})
    segment.object("/'Hits'", props=[(f"Hit_{i}_{k}", Segment.STRING if isinstance(v, (str, list)) else Segment.DOUBLE,
                                     ",".join(map(str, v)) if isinstance(v, list) else v)
                                    for i, h in enumerate(hits, 1) for k, v in h.items()])
    index = {"schema": "ecosystem/northstar-index@1", "northstar": NORTHSTAR.name, "machine": MACHINE,
             "metricGrid": {"StartMs": start, "StepMs": GRID_MS, "Count": count}, "Frames": frames, "Splits": splits, "Hits": hits}
    return segment.bytes(), index, resampled


def check_labels(labels, index, resampled):
    """The labels name the built set exactly; a difference is returned as a list of lines."""
    problems = []
    indexed = {f["CaptureMs"]: f for f in index["Frames"]}
    labelled = [f["CaptureMs"] for f in labels["frames"]]
    if sorted(labelled) != sorted(indexed):
        problems.append(f"frames labelled {labelled} but indexed {sorted(indexed)}")
    for pair in labels["framePairs"]:
        if pair["Before"] not in indexed or pair["After"] not in indexed:
            problems.append(f"a pair names a frame that is not indexed: {pair}")
    grid = index["metricGrid"]
    for point in labels["chartPoints"]:
        value = None
        if point["Channel"] in resampled and (point["Ms"] - grid["StartMs"]) % grid["StepMs"] == 0 and grid["StartMs"] <= point["Ms"] < grid["StartMs"] + grid["StepMs"] * grid["Count"]:
            value = resampled[point["Channel"]][(point["Ms"] - grid["StartMs"]) // grid["StepMs"]]
        # A label is typed by hand, so it may differ from the built value by float rounding only (an absolute 1e-9); a digit that differs is reported.
        if value is None or not math.isclose(value, point["Value"], rel_tol=0.0, abs_tol=1e-9) or (value > point["Threshold"]) != (point["Side"] == "above"):
            problems.append(f"a chart point is not a value of its channel on the grid, on the stated side of its threshold: {point}")
    times = [grid["StartMs"] + grid["StepMs"] * k for k in range(grid["Count"])]
    for hit in labels["expectedHits"]:
        first = next((t for t, v in zip(times, resampled[hit["Channel"]]) if v > hit["Threshold"]), None)
        if first != hit["FirstAboveMs"]:
            problems.append(f"the first time above the threshold is {first}, not {hit['FirstAboveMs']}: {hit}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="compare the committed files with a fresh build; write nothing")
    args = parser.parse_args(argv)
    northstar, index, resampled = build()
    fresh = {NORTHSTAR: northstar, INDEX: (json.dumps(index, indent=2) + "\n").encode("utf-8")}
    if args.check:
        stale = [path.name for path, data in fresh.items() if not path.exists() or path.read_bytes() != data]
        problems = check_labels(json.loads(LABELS.read_text(encoding="utf-8")), index, resampled)
        for line in problems:
            print(line)
        if stale:
            print("stale, run python tools/northstar_test_set.py: " + ", ".join(stale))
        if stale or problems:
            return 1
        print("north star: up to date")
        return 0
    for path, data in fresh.items():
        path.write_bytes(data)
        print(f"written {path.relative_to(ROOT.parent.parent).as_posix()}")
    return 0



if __name__ == "__main__":
    sys.exit(main())
