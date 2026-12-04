"""The persona's canonical folder (ecosystem#24): only the listed keys of each approved source reach it, the manifest names every
source by a fixed label and SHA-256, and a source that is not what was approved stops the build and leaves the previous folder."""
import hashlib
import io
import json
import os
import struct
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from concentrator import canonical, cli, config

UTC = timezone.utc
START = datetime(2026, 12, 4, 6, 15, 13, 638000, tzinfo=UTC)  # 07:15:13.638 at UTC+01:00
SECRET = "C:\\Users\\someone\\customer project\\Main.vi"
RUN_NAME = "run-0123abcd-0000-4000-8000-0123456789ab"
DAY = canonical.DAY_US
LABVIEW_EPOCH_S = 2_082_844_800  # seconds from 1904-01-01 to 1970-01-01


def epoch_us(moment):
    return (moment - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)


def local(moment):
    return (moment + timedelta(hours=1)).strftime("%H:%M:%S.%f")[:13]


def nrbf_text(oid, text):
    data, length, prefix = text.encode("ascii"), len(text), b""
    while True:
        prefix += bytes([(length & 0x7F) | (0x80 if length > 0x7F else 0)])
        length >>= 7
        if not length:
            return b"\x06" + struct.pack("<i", oid) + prefix + data


def det_bytes(messages, empty=3):
    """A .det laid out as DETT saves its buffer: the message class defined with the first message's values, each further slot a
    record of that class, the unused slots empty, then the next record. `messages`: (eventType, evtSubType, threadID, callChainID,
    TimeStamp) or raw bytes for a slot."""
    class_id, oid = struct.pack("<i", 3), 100
    out = bytearray(b"\x00\x01\x00\x00\x00\xff\xff\xff\xff\x01\x00\x00\x00\x00\x00\x00\x00\x05" + class_id + canonical.MESSAGE_CLASS)
    out += struct.pack("<i", 2)
    for i, message in enumerate(list(messages) + [None] * empty):
        if i:
            out += b"\x01" + struct.pack("<i", oid) + class_id
            oid += 1
        if message is None:
            out += bytes(44) + b"\x0a\x0a"
        elif isinstance(message, bytes):
            out += message
        else:
            event_type, sub_type, thread, chain, stamp = message
            out += struct.pack("<4H9I", event_type, sub_type, thread, 1, 0, 0, 0, 0, 0, 0, 0, chain, 0)
            out += nrbf_text(1, "") if i == 0 else b"\x09" + struct.pack("<i", 1)
            out += nrbf_text(oid + 1000, stamp)
    return bytes(out + b"\x07\x04\x00\x00\x00TAIL\x0b")


def message_of(event):
    return event["eventType"], event["evtSubType"], event["threadID"], event["callChainID"], event["timeStamp"]


def call_xml(name, at, resource=None, parameter="VISA resource name", process="customer.exe"):
    given = f'<parameter name="{parameter}">{resource}</parameter>' if resource else ""
    return (f'<call type="NI-VISA" description="{name}" process="{process}" thread="0x00001A2B">'
            '<status type="ViStatus" code="0x00000000" name="VI_SUCCESS"/>'
            f'<input time="{local(at)}">{given}<parameter name="buffer"><buffer>SECRETBUFFER</buffer></parameter></input>'
            f'<output time="{local(at + timedelta(microseconds=100))}"><parameter name="return count">5</parameter></output></call>')


VERDICT_DOC = {
    "schema": canonical.VERDICT_SCHEMA, "verdict": "PASS", "reasons": [], "fps": 12, "fpsSource": "frame-clock",
    "frameClock": "auto", "capture": {"frames": 12, "framesInWindow": 12, "framesUsed": 12, "windowMs": [0, 1000], "spanMs": 1000,
                                      "tileRows": 8, "tileCols": 8, "sizeChanges": 0},
    "events": {"total": 12, "byType": {"25": 3, "26": 3, "27": 3, "28": 3}, "runClose": 3, "runCloseInFrames": 3},
    "thresholds": {"frameIntervalMs": 83.333, "clockP50Ms": 100, "clockP95Ms": 143.333, "indicatorP95Ms": 233.333},
    "clock": {"selection": "auto", "autoTiles": [[18, 89]], "pass": True,
              "tiles": [{"tile": [18, 89], "changes": 1, "p50Ms": 63.318, "p95Ms": 63.318, "maxMs": 63.318, "meetsRule": True,
                         "everyChange": {"count": 1, "minMs": 63.318, "p50Ms": 63.318, "p95Ms": 63.318, "maxMs": 63.318}}]},
    "indicator": {"selection": "auto", "autoTile": [4, 3], "tile": [4, 3], "changes": 3, "matched": 3, "expected": 3, "p50Ms": 105.973,
                  "p95Ms": 226.16, "maxMs": 226.16, "nearEventShare": None, "pass": True},
    "candidates": {"clock": [{"tile": [18, 89], "changes": 1, "coverage": 0.5, "meetsRule": False}],
                   "indicator": [{"tile": [4, 3], "changes": 3, "matched": 3, "expected": 3, "p50Ms": 105.973}]},
}


class Capture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(os.path.realpath(tmp.name))
        self.run_dir = self.dir / RUN_NAME
        traces = self.run_dir / "NITraces"
        traces.mkdir(parents=True)
        self.det = traces / "Main Application Instance.det"
        self.events = []
        for run in range(3):
            begin = START + timedelta(milliseconds=50 * run + (900 if run == 2 else 0))
            for event_type, after in ((25, 0), (27, 10), (28, 20), (26, 40)):
                at = epoch_us(begin + timedelta(milliseconds=after))
                since_1904 = at + LABVIEW_EPOCH_S * 1_000_000
                self.events.append({"index": len(self.events), "eventType": event_type, "evtSubType": 0, "threadID": 23,
                                    "callChainID": 7, "timeStamp": f"{since_1904 // 1_000_000}.{since_1904 % 1_000_000:06}",
                                    "epochUs": str(at), "epochMs": at / 1000, "message": SECRET, "vi": "Main.vi"})
        self.dett_doc = {"schema": canonical.DETT_SCHEMA, "isOverflowed": False, "rootClass": "DETT.DataServer.TraceData",
                         "messageCount": len(self.events), "events": self.events}
        self.dett_path = self.dir / "dett-events.raw.json"
        self.write_det([message_of(e) for e in self.events])
        calls = [call_xml("viOpenDefaultRM", START - timedelta(seconds=3))]
        for event in self.events[::4]:
            at = datetime.fromtimestamp(int(event["epochUs"]) / 1e6, UTC)
            calls += [call_xml("VISA Write", at + timedelta(milliseconds=3), "COM5"),
                      call_xml("VISA Read", at + timedelta(milliseconds=30), "COM5", parameter="rsrcName")]
        calls.append(call_xml("VISA Close", START + timedelta(milliseconds=1001), "\\\\secret-host\\share"))
        (traces / "NI IO Trace Capture.xml").write_text(f'<?xml version="1.0"?>\n<iotracelog>{"".join(calls)}</iotracelog>\n',
                                                         encoding="utf-8")
        (traces / "DETT Trace.txt").write_text(SECRET, encoding="utf-8")
        rows = [{"ms": epoch_us(START) // 1000 + 250 * i, "cpuPct": 10.5 + i, "diskPct": 1.25 * i, "ramMb": 28000,
                 "host": "CUSTOMER-PC", "disks": [{"name": "0 C:", "readMBs": 0.5, "writeMBs": 2.0 * i},
                                                  {"name": "1 D:", "readMBs": 0, "writeMBs": 0}]} for i in range(5)]
        (self.run_dir / "resources.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        self.gpus = [{"ms": epoch_us(START) // 1000 + 250 * i, "gpus": [{"index": 0, "name": "GPU of CUSTOMER-PC",
                      "memoryTotalMb": 8151, "memoryUsedMb": 0, "powerW": 5.0 + i, "temperatureC": 50, "utilizationPct": 0}]}
                     for i in range(5)]
        (self.run_dir / "gpu.jsonl").write_text("".join(json.dumps(g) + "\n" for g in self.gpus), encoding="utf-8")
        self.verdict = self.dir / "stage6-verdict.json"
        self.verdict.write_text(json.dumps(VERDICT_DOC), encoding="utf-8")
        self.out = self.dir / "data" / "canonical"

    def write_det(self, messages, empty=3):
        self.write_raw_det(det_bytes(messages, empty))

    def write_raw_det(self, data):
        self.det.write_bytes(data)
        self.dett_doc["totalBytes"] = self.dett_doc["consumedBytes"] = len(data)
        self.write_dett()

    def write_dett(self):
        self.dett_path.write_text(json.dumps(self.dett_doc), encoding="utf-8")

    def build(self, offset="+01:00"):
        return canonical.build(self.run_dir, self.verdict, self.dett_path, self.out, offset)

    def read(self, name):
        return (self.out / name).read_bytes()


class TestBuild(Capture):
    def test_only_the_listed_keys_reach_the_folder(self):
        self.build()
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), sorted(canonical.FILES))
        everything = b"".join(self.read(name) for name in canonical.FILES)
        for secret in (b"customer", b"Main.vi", b"SECRETBUFFER", b"CUSTOMER-PC", b"secret-host", b"C:", b"D:", b"\\",
                       b"Main Application Instance", b"NI IO Trace Capture"):
            self.assertNotIn(secret, everything)
        events = json.loads(self.read(canonical.DETT_EVENTS))["events"]
        self.assertEqual(set(events[0]), set(canonical.EVENT_INTEGERS) | {"timeStamp", "epochUs", "epochMs"})
        calls = [json.loads(line) for line in self.read(canonical.NI_CALLS).splitlines()]
        self.assertEqual(calls[1], {"type": "NI-VISA", "name": "VISA Write", "thread": "0x00001A2B", "resource": "COM5",
                                    "status": "VI_SUCCESS", "start": local(START + timedelta(milliseconds=3)),
                                    "end": local(START + timedelta(milliseconds=3, microseconds=100))})
        self.assertEqual(calls[2]["resource"], "COM5", "rsrcName names the resource too")
        self.assertIsNone(calls[-1]["resource"], "a resource that is not a VISA serial name becomes null")
        resources = json.loads(self.read(canonical.RESOURCES).splitlines()[1])
        self.assertEqual([d["name"] for d in resources["disks"]], [0, 1])
        self.assertEqual(self.read(canonical.VERDICT), self.verdict.read_bytes())

    def test_the_manifest_names_each_file_and_its_source_by_a_fixed_label_and_sha256(self):
        manifest = self.build()
        self.assertEqual(json.loads(self.read(canonical.MANIFEST)), manifest)
        self.assertEqual((manifest["schema"], manifest["capture"], manifest["utcOffset"]),
                         (canonical.MANIFEST_SCHEMA, RUN_NAME, "+01:00"))
        sources = {canonical.DETT_EVENTS: self.det, canonical.NI_CALLS: self.run_dir / "NITraces" / "NI IO Trace Capture.xml",
                   canonical.VERDICT: self.verdict, canonical.RESOURCES: self.run_dir / "resources.jsonl",
                   canonical.GPU: self.run_dir / "gpu.jsonl"}
        for entry in manifest["files"]:
            data = self.read(entry["name"])
            self.assertEqual((entry["bytes"], entry["sha256"]), (len(data), hashlib.sha256(data).hexdigest()))
            if entry["name"] == canonical.SUMMARY:
                self.assertEqual(entry["derivedFrom"], list(sources))
                continue
            source = sources[entry["name"]].read_bytes()
            self.assertEqual(entry["source"], {"name": canonical.SOURCE_LABELS[entry["name"]], "bytes": len(source),
                                               "sha256": hashlib.sha256(source).hexdigest()})
        self.assertEqual(canonical.summary_sha256(canonical.read_manifest(self.out)),
                         hashlib.sha256(self.read(canonical.SUMMARY)).hexdigest())

    def test_the_summary_states_counts_and_times_and_cites_each_source(self):
        manifest = self.build()
        text = self.read(canonical.SUMMARY).decode("ascii")
        self.assertNotIn('"', text)
        lines = text.splitlines()
        self.assertEqual(len(lines), 6)
        self.assertIn("recorded on 2026-12-04; times are the laptop clock (UTC+01:00)", lines[0])
        for line, entry in zip(lines[1:], manifest["files"]):
            self.assertIn(f"SHA-256 {entry['source']['sha256']}", line)
        self.assertIn("3 complete runs (types 25, 27, 28, 26 in order); first event 07:15:13.638, last 07:15:14.678", lines[1])
        self.assertIn("dett-events.json, from NITraces/*.det (SHA-256", lines[1])
        self.assertIn("Run length, 25 to 26: always 40. Time between run closes: min 50, p50 50, p95 950, max 950; "
                      "the max follows run 2, closed at 07:15:13.728.", lines[1])
        self.assertIn("VISA Write: 3, of which 3 between the first and last DETT event, 0 before and 0 after", lines[2])
        self.assertIn("minus the start (25) of the k-th DETT run: always 3.", lines[2])
        self.assertIn("per resource COM5: 6.", lines[2])
        # The VISA Read of run 2 ends at 13.718100; the VISA Close starts at 14.639.
        self.assertIn("Longest time with no call running between the first and last DETT event: 920.9 ms, from 07:15:13.718.", lines[2])
        self.assertIn("4,3: 3 changes, 3 of 3 runs matched", lines[3])
        self.assertIn("disk 1 readMBs always 0, writeMBs always 0", lines[4])
        self.assertIn("GPU 0 utilizationPct always 0", lines[5])

    def test_another_utc_offset_moves_the_local_times(self):
        self.assertEqual(self.build("-07:00")["utcOffset"], "-07:00")
        self.assertIn("first event 23:15:13.638", self.read(canonical.SUMMARY).decode("ascii"))
        with self.assertRaisesRegex(canonical.CanonicalError, "UTC offset"):
            self.build("1:00")


class TestRefusals(Capture):
    def assert_refused(self, pattern):
        with self.assertRaisesRegex(canonical.CanonicalError, pattern):
            self.build()

    def test_dett_events_not_read_in_full_from_this_det_are_refused_and_the_old_folder_stays(self):
        self.build()
        before = {name: self.read(name) for name in canonical.FILES}
        self.dett_doc["consumedBytes"] -= 1
        self.write_dett()
        self.assert_refused("not read in full from this .det")
        self.assertEqual({name: self.read(name) for name in canonical.FILES}, before)
        self.assertEqual(sorted(p.name for p in self.out.parent.iterdir()), ["canonical", "canonical.lock"])

    def test_an_overflowed_or_miscounted_trace_is_refused(self):
        self.dett_doc["isOverflowed"] = True
        self.write_dett()
        self.assert_refused("overflowed")
        self.dett_doc["isOverflowed"] = False
        self.dett_doc["messageCount"] = 11
        self.write_dett()
        self.assert_refused("messageCount")

    def test_dett_events_that_are_not_this_dets_messages_are_refused(self):
        messages = [message_of(e) for e in self.events]
        for field, value in (("eventType", 99), ("callChainID", 8), ("threadID", 24), ("timeStamp", "3847200913.000000")):
            self.events[5][field] = value
            self.write_dett()
            self.assert_refused("DETT event 5 is not the .det's message 5: the events come from another trace")
            self.events[5][field] = messages[5][("eventType", "evtSubType", "threadID", "callChainID", "timeStamp").index(field)]
        self.write_det(messages[:11])
        self.assert_refused("the .det holds 11 DETT messages, and the DETT events list 12")

    def test_a_det_that_is_not_laid_out_as_dett_saves_it_is_refused(self):
        messages = [message_of(e) for e in self.events]
        self.write_det(messages[:6] + [None] + messages[6:], empty=0)
        self.assert_refused("slot 7 in the .det is neither a message nor an empty slot")
        unknown_stamp = struct.pack("<4H9I", 25, 0, 23, 1, 0, 0, 0, 0, 0, 0, 0, 7, 0) + b"\x0a" + b"\x09\x05\x00\x00\x00"
        self.write_det(messages[:6] + [unknown_stamp] + messages[7:])
        self.assert_refused("slot 6 in the .det is neither a message nor an empty slot")
        self.write_det(messages[:6] + [b"\x00" * 44 + b"\x0a\x0b"])
        self.assert_refused("slot 6 TimeStamp in the .det is not laid out")
        data = det_bytes(messages)
        self.write_raw_det(data.replace(canonical.MESSAGE_CLASS, canonical.MESSAGE_CLASS[:-1] + b"\x10"))
        self.assert_refused("does not define DETT.DataServer.MessageInformation once")
        self.write_raw_det(data[:-200])
        self.assert_refused("the .det ends inside DETT message slot 11 description")

    def test_a_value_that_is_not_plain_stops_the_build(self):
        xml = self.run_dir / "NITraces" / "NI IO Trace Capture.xml"
        xml.write_text(xml.read_text(encoding="utf-8").replace('description="VISA Close"', 'description="C:\\x\\y.vi"'),
                       encoding="utf-8")
        self.assert_refused("call 8 name is not a plain value")
        self.assertFalse(self.out.exists())

    def test_a_verdict_field_or_text_a_stage6_verdict_does_not_hold_is_refused(self):
        for change, pattern in (
                (lambda d: d.update(source=SECRET), "its top level holds a field a stage 6 verdict does not have"),
                (lambda d: d["capture"].update(file="x"), "capture holds a field a stage 6 verdict does not have"),
                (lambda d: d["events"]["byType"].update(name=1), "events.byType holds a field"),
                (lambda d: d.update(fpsSource="//secret-host/share/Main.vi"), "fpsSource is not a value a stage 6 verdict holds"),
                (lambda d: d.update(reasons=["clock tile 1,2: ../customer/Main.vi"]), r"reasons\[\] is not a value"),
                (lambda d: d.update(reasons=["clock tile 1,2: p95 150 > 143.333\n"]), r"reasons\[\] is not a value"),
                (lambda d: d["clock"].update(selection="C:/Users"), "clock.selection is not a value"),
                (lambda d: d["clock"].update(tiles=3), "clock.tiles is not a list"),
                (lambda d: d["clock"]["tiles"][0].update(p50Ms="63"), r"clock.tiles\[\].p50Ms is not a number"),
                (lambda d: d.update(fps=float("nan")), "fps is not a number")):
            doc = json.loads(json.dumps(VERDICT_DOC))
            change(doc)
            self.verdict.write_text(json.dumps(doc), encoding="utf-8")
            self.assert_refused(f"{canonical.VERDICT} {pattern}")
        self.verdict.write_text(json.dumps(VERDICT_DOC)[:-1] + ', "verdict": "FAIL"}', encoding="utf-8")
        self.assert_refused("a field appears twice")
        self.assertFalse(self.out.exists())

    def test_a_run_folder_not_named_by_the_benchmark_actor_is_refused(self):
        for name in ("run-0123abcd", "Customer Project", RUN_NAME.upper(), RUN_NAME + "\n"):
            self.run_dir = self.dir / name
            self.assert_refused("must be a Benchmark Actor run, named run-<UUID>")

    def test_a_malformed_source_stops_the_build_instead_of_crashing_it(self):
        resources = self.run_dir / "resources.jsonl"
        original = resources.read_bytes()
        resources.write_text('{"ms": 1}\n', encoding="utf-16")
        self.assert_refused(f"{canonical.RESOURCES} is not UTF-8 text")
        resources.write_bytes(original)
        self.gpus[2]["ms"] = 1e306
        (self.run_dir / "gpu.jsonl").write_text("".join(json.dumps(g) + "\n" for g in self.gpus), encoding="utf-8")
        self.assert_refused(r"a source holds a value the summary cannot use \(OverflowError")
        self.assertFalse(self.out.exists())

    def test_a_second_det_is_refused(self):
        (self.run_dir / "NITraces" / "older.det").write_bytes(b"x")
        self.assert_refused(r"exactly one \*\.det file, not 2")


class TestPublish(Capture):
    def test_a_second_build_stops_while_one_holds_the_lock(self):
        with canonical.build_lock(self.out):
            with self.assertRaisesRegex(canonical.CanonicalError, "another canonical build is running"):
                self.build()
            self.assertFalse(self.out.exists())
        self.build()
        self.assertTrue((self.out / canonical.SUMMARY).is_file())

    def test_a_failed_swap_puts_the_previous_folder_back(self):
        self.build()
        before = {name: self.read(name) for name in canonical.FILES}
        rename = Path.rename
        for held in ("canonical", "canonical.new"):
            def failing(path, target):
                if path.name == held:
                    raise PermissionError("held by another process")
                return rename(path, target)
            self.gpus[0]["powerW"] = 9.5
            (self.run_dir / "gpu.jsonl").write_text("".join(json.dumps(g) + "\n" for g in self.gpus), encoding="utf-8")
            with patch.object(Path, "rename", failing), self.assertRaisesRegex(
                    canonical.CanonicalError, r"canonical is unchanged; close the Windows Sandbox .*held by another process"):
                self.build()
            self.assertEqual({name: self.read(name) for name in canonical.FILES}, before, held)
            self.assertEqual(sorted(p.name for p in self.out.parent.iterdir()), ["canonical", "canonical.lock"], held)

    def test_a_failed_swap_whose_rollback_fails_says_where_the_previous_folder_is(self):
        self.build()
        before = self.read(canonical.SUMMARY)
        rename = Path.rename

        def failing(path, target):
            if path.name in ("canonical.new", "canonical.old"):
                raise PermissionError("held by another process")
            return rename(path, target)
        with patch.object(Path, "rename", failing), self.assertRaisesRegex(
                canonical.CanonicalError, r"so the previous folder is in .*canonical\.old; close the Windows Sandbox"):
            self.build()
        self.assertEqual((self.out.parent / "canonical.old" / canonical.SUMMARY).read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.out.parent.iterdir()), ["canonical.lock", "canonical.old"])


class TestTimeline(unittest.TestCase):
    def calls(self, *pairs):
        return [{"start": start, "end": end} for start, end in pairs]

    def test_calls_across_midnight_stay_in_order(self):
        times = canonical.ni_times(self.calls(("23:59:59.900", "23:59:59.950"), ("23:59:59.990", "00:00:00.010"),
                                              ("00:00:00.100", "00:00:00.200")), (DAY - 200_000, DAY + 300_000))
        self.assertEqual(times, [(DAY - 100_000, DAY - 50_000), (DAY - 10_000, DAY + 10_000), (DAY + 100_000, DAY + 200_000)])
        self.assertEqual(canonical.clock(times[2][0]), "00:00:00.100")

    def test_calls_before_a_dett_window_after_midnight_move_back_a_day(self):
        times = canonical.ni_times(self.calls(("23:59:58.000", "23:59:58.001"), ("00:00:01.000", "00:00:01.001")), (1_000, 5_000_000))
        self.assertEqual(times, [(-2_000_000, -1_999_000), (1_000_000, 1_001_000)])
        self.assertEqual(canonical.clock(times[0][0]), "23:59:58.000")

    def test_quiet_time_counts_a_call_from_its_start_to_its_end(self):
        self.assertEqual(canonical.quiet_time([(1_000, 5_000), (2_000, 3_000), (7_000, 8_000)], (0, 10_000)), (2_000, 5_000))
        self.assertEqual(canonical.quiet_time([(-5_000, 9_500)], (0, 10_000)), (500, 9_500))
        self.assertEqual(canonical.quiet_time([], (0, 10_000)), (10_000, 0))


class TestCli(Capture):
    def test_builds_into_the_data_folder_and_reports_a_refusal(self):
        cfg_path = self.out.parent / config.CONFIG_NAME
        argv = ["canonical", "--run", str(self.run_dir), "--verdict", str(self.verdict), "--dett-events", str(self.dett_path),
                "--utc-offset", "+01:00"]
        out, err = io.StringIO(), io.StringIO()
        with patch.dict("os.environ", {config.CONFIG_ENV: str(cfg_path)}), patch("sys.stderr", err):
            self.assertEqual(cli.main(argv, out=out), 0)
            self.assertIn(f"wrote {config.canonical_dir(cfg_path)} (capture {RUN_NAME}, UTC+01:00)", out.getvalue())
            sha = hashlib.sha256(self.read(canonical.SUMMARY)).hexdigest()
            self.assertIn(f"  summary.txt  {len(self.read(canonical.SUMMARY))} bytes  SHA-256 {sha}", out.getvalue())
            self.dett_doc["totalBytes"] = 1
            self.write_dett()
            self.assertEqual(cli.main(argv, out=io.StringIO()), 2)
        self.assertIn("CanonicalError: the DETT events were not read in full", err.getvalue())


if __name__ == "__main__":
    unittest.main()
