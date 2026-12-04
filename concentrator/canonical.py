"""The persona's canonical folder (ecosystem#24): derived files of one canonical capture, built on this laptop.

The operator approved each derived file on ecosystem discussion #25 (D1, D2 (a), D3b): the DETT events as the Benchmark Actor's
`dett-events.mjs` prints them from the run's `.det`, `stage6-verdict.json`, `resources.jsonl` with each disk named by its position,
`gpu.jsonl`, and the calls of the run's NI I/O Trace `.xml` export with only their type, name, thread ID, VISA resource name, status
and start and end time. Each derived file except the verdict keeps only listed keys, and every kept value must be a number or a plain
token. The verdict is copied as it is, after every field is checked to be one a stage 6 verdict has and every text to be one it can
hold. So no path, machine or application name, window title, process ID or serial buffer reaches the folder; anything else stops the
build. Sources are named by fixed labels, and the run folder must be the Benchmark Actor's `run-<UUID>`, so no file name reaches it.

The DETT events are what `dett-events.mjs` printed, checked event by event against the `.det`'s own MessageInformation records.

`summary.txt` is the persona's question material: counts and times computed from the derived files alone. `manifest.json` lists
every file with its size and SHA-256 and the size and SHA-256 of the canonical source it came from, so a finding cites the source.
"""
import contextlib
import hashlib
import json
import math
import re
import shutil
import struct
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import msvcrt
except ImportError:
    msvcrt = None
    import fcntl

MANIFEST = "manifest.json"
SUMMARY = "summary.txt"
DETT_EVENTS = "dett-events.json"
NI_CALLS = "ni-io-trace-calls.jsonl"
VERDICT = "stage6-verdict.json"
RESOURCES = "resources.jsonl"
GPU = "gpu.jsonl"
FILES = (DETT_EVENTS, NI_CALLS, VERDICT, RESOURCES, GPU, SUMMARY, MANIFEST)
MANIFEST_SCHEMA = "ecosystem/persona-canonical@1"
DETT_SCHEMA = "labview-benchmark-actor/dett-events@1"
VERDICT_SCHEMA = "labview-benchmark-actor/dett-timing-verdict@1"
EVENT_INTEGERS = ("index", "eventType", "evtSubType", "threadID", "callChainID")
RUN = (25, 27, 28, 26)  # one benchmark run in DETT, as dett-events.mjs counts it; 26 is the VI's close
RESOURCE_KEYS = ("ms", "cpuPct", "diskPct", "ramMb")
DISK_KEYS = ("readMBs", "writeMBs")
GPU_KEYS = ("index", "utilizationPct", "memoryUsedMb", "memoryTotalMb", "powerW", "temperatureC")
RESOURCE_PARAMETERS = ("VISA resource name", "rsrcName")
VISA_RESOURCE = re.compile(r"^(COM\d{1,3}|ASRL\d{1,3}::INSTR)\Z")
TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9 _-]{0,63}\Z")
STATUS = re.compile(r"^[A-Z][A-Z0-9_]{0,63}\Z")
THREAD = re.compile(r"^0x[0-9A-Fa-f]{1,16}\Z")
TIME_OF_DAY = re.compile(r"^([01]\d|2[0-3]):([0-5]\d):([0-5]\d)(?:\.(\d{1,6}))?\Z")
TIMESTAMP = re.compile(r"^\d{1,29}(\.\d{1,28})?\Z")
DIGITS = re.compile(r"^\d{1,20}\Z")
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,99}\Z")
RUN_NAME = re.compile(r"^run-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
OFFSET = re.compile(r"^([+-])(0\d|1[0-4]):([0-5]\d)\Z")
SUMMARY_TEXT = re.compile(r"^[ -!#-\[\]-~\n]*\Z")  # printable ASCII and newlines, without a double quote or a backslash
DAY_US = 86_400_000_000
CHUNK = 1 << 20
# Each source by a fixed label, so no file name reaches the folder.
SOURCE_LABELS = {DETT_EVENTS: "NITraces/*.det", NI_CALLS: "NITraces/*.xml", VERDICT: VERDICT, RESOURCES: RESOURCES, GPU: GPU}

# The DETT message class as the .det defines it (.NET binary serialization, MS-NRBF): its 15 members, 13 primitive and 2 strings,
# the primitives 4 UInt16 then 9 UInt32. dett-events.mjs reads the same records.
MESSAGE_MEMBERS = ("eventType", "evtSubType", "threadID", "cpuID", "a", "b", "c", "d", "e", "f", "g", "callChainID", "dataSpaceID",
                   "description", "TimeStamp")
MESSAGE_CLASS = (b"\x22DETT.DataServer.MessageInformation" + struct.pack("<i", len(MESSAGE_MEMBERS))
                 + b"".join(bytes([len(m)]) + m.encode("ascii") for m in MESSAGE_MEMBERS)
                 + bytes([0] * 13 + [1, 1]) + bytes([14] * 4 + [15] * 9))
NRBF_CLASS_WITH_MEMBERS_AND_TYPES, NRBF_CLASS_WITH_ID = 0x05, 0x01
NRBF_STRING, NRBF_REFERENCE, NRBF_NULL = 0x06, 0x09, 0x0A

# Every field a stage 6 verdict (crosscheck.mjs, ext-v2.0.1) has: "number" is a number, true, false or null; "text" a string that
# must match VERDICT_TEXT at that path; "#" any event-type number. Any other field, or a duplicate one, stops the build.
NUMBER, TEXT = "number", "text"
TILE = [NUMBER]
STATS = {k: NUMBER for k in ("minMs", "p5Ms", "p50Ms", "p95Ms", "maxMs", "spreadMs")}
VERDICT_SHAPE = {
    "schema": TEXT, "verdict": TEXT, "reasons": [TEXT], "fps": NUMBER, "fpsSource": TEXT, "frameClock": TEXT,
    "thresholds": {k: NUMBER for k in ("frameIntervalMs", "clockP50Ms", "clockP95Ms", "indicatorP95Ms")},
    "capture": {"windowMs": [NUMBER], **{k: NUMBER for k in ("frames", "framesInWindow", "framesUsed", "spanMs", "tileRows",
                                                               "tileCols", "sizeChanges")}},
    "events": {"total": NUMBER, "byType": {"#": NUMBER}, "runClose": NUMBER, "runCloseInFrames": NUMBER},
    "clock": {"selection": TEXT, "autoTiles": [TILE], "pass": NUMBER,
              "tiles": [{"tile": TILE, **{k: NUMBER for k in ("changes", "changesPerSecond", "matched", "expected", "coverage",
                                                              "meetsRule", "pass")}, **STATS,
                         "everyChange": {k: NUMBER for k in ("count", "minMs", "p50Ms", "p95Ms", "maxMs")}}]},
    "indicator": {"selection": TEXT, "autoTile": TILE, "tile": TILE, **STATS,
                  **{k: NUMBER for k in ("changes", "matched", "expected", "nearEventShare", "pass")}},
    "candidates": {
        "clock": [{"tile": TILE, **{k: NUMBER for k in ("changes", "changesPerSecond", "coverage", "spreadMs", "p50Ms", "meetsRule")}}],
        "indicator": [{"tile": TILE, **{k: NUMBER for k in ("changes", "matched", "expected", "nearEventShare", "spreadMs", "p50Ms",
                                                              "meetsRule")}}]},
}
SELECTION = re.compile(r"^(auto|override)\Z")
VERDICT_TEXT = {
    "schema": re.compile(r"^labview-benchmark-actor/dett-timing-verdict@1\Z"),
    "verdict": re.compile(r"^(PASS|FAIL)\Z"),
    "reasons[]": re.compile(r"^(clock|indicator) tile \d{1,7},\d{1,7}: [a-z0-9 .>+-]{1,80}\Z"),
    "fpsSource": re.compile(r"^[A-Za-z][A-Za-z0-9.-]{0,63}\Z"),
    "frameClock": TOKEN,
    "clock.selection": SELECTION,
    "indicator.selection": SELECTION,
}


class CanonicalError(Exception):
    """A source is missing or is not what the operator approved; the folder is left as it was."""


def file_digest(path):
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
            n += len(chunk)
    return n, h.hexdigest()


def one(folder, pattern):
    found = sorted(p for p in Path(folder).glob(pattern) if p.is_file()) if Path(folder).is_dir() else []
    if len(found) != 1:
        raise CanonicalError(f"{folder} must hold exactly one {pattern} file, not {len(found)}")
    if not FILE_NAME.match(found[0].name):
        raise CanonicalError(f"the name of the {pattern} file in {folder} is not a plain file name")
    return found[0]


def number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)):
        raise CanonicalError(f"{what} is not a number")
    return value


def integer(value, what):
    if isinstance(value, bool) or not isinstance(value, int):
        raise CanonicalError(f"{what} is not a whole number")
    return value


def token(value, pattern, what):
    if not isinstance(value, str) or not pattern.match(value):
        raise CanonicalError(f"{what} is not a plain value")
    return value


def load_json(raw, what, pairs=None):
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs)
    except (UnicodeDecodeError, ValueError) as e:
        raise CanonicalError(f"{what} is not JSON: {e}") from None


def unique_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("a field appears twice")
    return dict(pairs)


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def jsonl_bytes(rows):
    return "".join(compact(row) + "\n" for row in rows).encode("ascii")


# ---- the .det ------------------------------------------------------------------------------------------------------------------

def nrbf_string(det, at, seen, what):
    """A string member at `at`: (bytes or None, the position after it). Inline strings are remembered by object ID, so a later
    reference to one resolves; a reference to any other object, or a null, gives None."""
    if at >= len(det) or (det[at] == NRBF_REFERENCE and at + 5 > len(det)):
        raise CanonicalError(f"the .det ends inside {what}")
    kind = det[at]
    if kind == NRBF_STRING:
        oid, length, shift, at = det[at + 1:at + 5], 0, 0, at + 5
        while True:
            if at >= len(det) or shift > 28:
                raise CanonicalError(f"the .det ends inside {what}")
            byte = det[at]
            length, shift, at = length | (byte & 0x7F) << shift, shift + 7, at + 1
            if byte < 0x80:
                break
        text = det[at:at + length]
        if len(text) != length:
            raise CanonicalError(f"the .det ends inside {what}")
        seen[oid] = text
        return text, at + length
    if kind == NRBF_REFERENCE:
        return seen.get(det[at + 1:at + 5]), at + 5
    if kind == NRBF_NULL:
        return None, at + 1
    raise CanonicalError(f"{what} in the .det is not laid out as dett-events.mjs reads it")


def det_messages(det):
    """Each DETT message the .det holds, in its order: (eventType, evtSubType, threadID, callChainID, TimeStamp bytes). The class is
    defined once with the first message's values; each further slot is a record of that class, one after another. The trace's buffer
    is saved whole, so the slots after the last message are empty: every value 0, and no description or TimeStamp."""
    at = det.find(MESSAGE_CLASS)
    if at < 5 or det[at - 5] != NRBF_CLASS_WITH_MEMBERS_AND_TYPES or det.find(MESSAGE_CLASS, at + 1) != -1:
        raise CanonicalError("the .det does not define DETT.DataServer.MessageInformation once, as dett-events.mjs reads it")
    class_id, at, seen, found, slots = det[at - 4:at], at + len(MESSAGE_CLASS) + 4, {}, [], 0
    while True:
        if slots:
            if at >= len(det) or det[at] != NRBF_CLASS_WITH_ID or det[at + 5:at + 9] != class_id:
                return found
            at += 9
        what = f"DETT message slot {slots}"
        if at + 44 > len(det):
            raise CanonicalError(f"the .det ends inside {what}")
        values = struct.unpack_from("<4H9I", det, at)
        description, at = nrbf_string(det, at + 44, seen, f"{what} description")
        stamp, at = nrbf_string(det, at, seen, f"{what} TimeStamp")
        if stamp is not None and slots == len(found):
            found.append((values[0], values[1], values[2], values[11], stamp))
        elif stamp is not None or description is not None or any(values):
            raise CanonicalError(f"{what} in the .det is neither a message nor an empty slot after the last message")
        slots += 1


# ---- the derived files ---------------------------------------------------------------------------------------------------------

def dett_events(raw, det):
    """Each event's index, type and subtype, thread and call chain IDs and time, as dett-events.mjs printed them from this .det:
    every printed event must be the .det's message at the same position, with the same five values."""
    doc = load_json(raw, "the DETT events")
    if not isinstance(doc, dict) or doc.get("schema") != DETT_SCHEMA:
        raise CanonicalError(f"the DETT events must be what dett-events.mjs prints ({DETT_SCHEMA})")
    if doc.get("totalBytes") != len(det) or doc.get("consumedBytes") != len(det):
        raise CanonicalError("the DETT events were not read in full from this .det (its size differs)")
    if doc.get("isOverflowed") is not False:
        raise CanonicalError("the DETT trace overflowed")
    events = doc.get("events")
    if not isinstance(events, list) or not events or doc.get("messageCount") != len(events):
        raise CanonicalError("the DETT events do not match their messageCount")
    messages = det_messages(det)
    if len(messages) != len(events):
        raise CanonicalError(f"the .det holds {len(messages)} DETT messages, and the DETT events list {len(events)}")
    kept = []
    for i, e in enumerate(events):
        if not isinstance(e, dict):
            raise CanonicalError(f"DETT event {i} is not an object")
        ev = {k: integer(e.get(k), f"DETT event {i} {k}") for k in EVENT_INTEGERS}
        if ev["index"] != i:
            raise CanonicalError(f"DETT event {i} is out of order")
        ev["timeStamp"] = token(e.get("timeStamp"), TIMESTAMP, f"DETT event {i} timeStamp")
        ev["epochUs"] = token(e.get("epochUs"), DIGITS, f"DETT event {i} epochUs")
        ev["epochMs"] = number(e.get("epochMs"), f"DETT event {i} epochMs")
        printed = (ev["eventType"], ev["evtSubType"], ev["threadID"], ev["callChainID"], ev["timeStamp"].encode("ascii"))
        if printed != messages[i]:
            raise CanonicalError(f"DETT event {i} is not the .det's message {i}: the events come from another trace")
        kept.append(ev)
    return {"schema": DETT_SCHEMA, "messageCount": len(kept), "events": kept}


def check_shape(value, shape, path):
    """`value` has only the fields `shape` lists, each of its kind (VERDICT_SHAPE); null is allowed everywhere, and a number may be
    true or false."""
    where = path or "its top level"
    if value is None:
        return
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            raise CanonicalError(f"{VERDICT} {where} is not an object")
        for key, item in value.items():
            if "#" in shape and DIGITS.match(key):
                check_shape(item, shape["#"], f"{path}.#".lstrip("."))
            elif key in shape and "#" not in shape:
                check_shape(item, shape[key], f"{path}.{key}".lstrip("."))
            else:
                raise CanonicalError(f"{VERDICT} {where} holds a field a stage 6 verdict does not have")
    elif isinstance(shape, list):
        if not isinstance(value, list):
            raise CanonicalError(f"{VERDICT} {where} is not a list")
        for item in value:
            check_shape(item, shape[0], f"{path}[]")
    elif shape == TEXT:
        if not isinstance(value, str) or not VERDICT_TEXT[path].match(value):
            raise CanonicalError(f"{VERDICT} {where} is not a value a stage 6 verdict holds")
    elif not isinstance(value, (bool, int)) and not (isinstance(value, float) and math.isfinite(value)):
        raise CanonicalError(f"{VERDICT} {where} is not a number")


def verdict(raw):
    """stage6-verdict.json is copied as it is, once every field is checked to be one a stage 6 verdict has (none twice), every
    number finite, and every text one a stage 6 verdict holds; so nothing else, such as a path or a name, can ride along."""
    doc = load_json(raw, VERDICT, unique_keys)
    if not isinstance(doc, dict) or doc.get("schema") != VERDICT_SCHEMA:
        raise CanonicalError(f"{VERDICT} must be a stage 6 verdict ({VERDICT_SCHEMA})")
    check_shape(doc, VERDICT_SHAPE, "")
    return doc


def samples(raw, name):
    rows = []
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        raise CanonicalError(f"{name} is not UTF-8 text") from None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise CanonicalError(f"{name} line {n} is not JSON") from None
        if not isinstance(row, dict):
            raise CanonicalError(f"{name} line {n} is not an object")
        rows.append((n, row))
    if not rows:
        raise CanonicalError(f"{name} holds no sample")
    return rows


def resources(raw):
    """CPU and disk busy, RAM in use and each disk's read and write MB/s; each disk is named by its position."""
    kept = []
    for n, row in samples(raw, RESOURCES):
        out = {k: number(row.get(k), f"{RESOURCES} line {n} {k}") for k in RESOURCE_KEYS}
        disks = row.get("disks")
        if not isinstance(disks, list):
            raise CanonicalError(f"{RESOURCES} line {n} has no disk list")
        out["disks"] = [{"name": i, **{k: number(d.get(k) if isinstance(d, dict) else None, f"{RESOURCES} line {n} disk {i} {k}")
                                       for k in DISK_KEYS}} for i, d in enumerate(disks)]
        kept.append(out)
    return kept


def gpus(raw):
    """Each GPU's utilization, memory, power and temperature."""
    kept = []
    for n, row in samples(raw, GPU):
        listed = row.get("gpus")
        if not isinstance(listed, list):
            raise CanonicalError(f"{GPU} line {n} has no GPU list")
        kept.append({"ms": number(row.get("ms"), f"{GPU} line {n} ms"),
                     "gpus": [{k: number(g.get(k) if isinstance(g, dict) else None, f"{GPU} line {n} GPU {i} {k}") for k in GPU_KEYS}
                              for i, g in enumerate(listed)]})
    return kept


def ni_calls(path):
    """Each call of the NI I/O Trace .xml export: its type, name, thread ID, VISA resource name, status, and start and end time."""
    calls, root = [], None
    try:
        for event, el in ET.iterparse(str(path), events=("start", "end")):
            if root is None:
                root = el
            if event != "end" or el.tag != "call":
                continue
            n = len(calls) + 1
            status, given, done = el.find("status"), el.find("input"), el.find("output")
            if status is None or given is None or done is None:
                raise CanonicalError(f"NI I/O Trace call {n} lacks its status, input or output")
            resource = None
            for parameter in given.iter("parameter"):
                value = (parameter.text or "").strip()
                if parameter.get("name") in RESOURCE_PARAMETERS and VISA_RESOURCE.match(value):
                    resource = value
                    break
            calls.append({"type": token(el.get("type"), TOKEN, f"NI I/O Trace call {n} type"),
                          "name": token(el.get("description"), TOKEN, f"NI I/O Trace call {n} name"),
                          "thread": token(el.get("thread"), THREAD, f"NI I/O Trace call {n} thread"),
                          "resource": resource,
                          "status": token(status.get("name"), STATUS, f"NI I/O Trace call {n} status"),
                          "start": token(given.get("time"), TIME_OF_DAY, f"NI I/O Trace call {n} start"),
                          "end": token(done.get("time"), TIME_OF_DAY, f"NI I/O Trace call {n} end")})
            root.clear()
    except ET.ParseError as e:
        raise CanonicalError(f"the NI I/O Trace export is not XML: {e}") from None
    if not calls:
        raise CanonicalError("the NI I/O Trace export holds no call")
    return calls


# ---- the summary ---------------------------------------------------------------------------------------------------------------

def pick(values, q):
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def fmt(value):
    if isinstance(value, bool) or value is None:
        return "none" if value is None else str(value).lower()
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    return value if isinstance(value, str) and TOKEN.match(value) else "?"


def spread(values):
    if not values:
        return "none"
    if min(values) == max(values):
        return f"always {fmt(values[0])}"
    return f"min {fmt(min(values))}, p50 {fmt(pick(values, 0.5))}, p95 {fmt(pick(values, 0.95))}, max {fmt(max(values))}"


def clock(us):
    """Microseconds since local midnight as HH:MM:SS.mmm, on whichever day they fall."""
    h, rest = divmod(us % DAY_US, 3_600_000_000)
    m, rest = divmod(rest, 60_000_000)
    s, rest = divmod(rest, 1_000_000)
    return f"{h:02}:{m:02}:{s:02}.{rest // 1000:03}"


def time_of_day_us(text):
    h, m, s, fraction = TIME_OF_DAY.match(text).groups()
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1_000_000 + int((fraction or "").ljust(6, "0"))


def ni_times(calls, window):
    """Each call's (start, end) on the DETT timeline: microseconds since the local midnight of the first DETT event. The export
    holds only times of day, in call order. A start more than 12 hours before the previous one is on the next day, and an end more
    than 12 hours before its start is on the day after it. The whole series then moves by the whole day, back or forward, that
    puts it nearest the DETT events."""
    times, day, previous = [], 0, None
    for c in calls:
        start = time_of_day_us(c["start"]) + day
        if previous is not None and start < previous - DAY_US // 2:
            day += DAY_US
            start += DAY_US
        end = start - start % DAY_US + time_of_day_us(c["end"])
        if end < start - DAY_US // 2:
            end += DAY_US
        times.append((start, end))
        previous = start
    first, last = window
    low, high = min(s for s, _ in times), max(e for _, e in times)
    shift = min((0, -DAY_US, DAY_US), key=lambda d: max(0, low + d - last, first - (high + d)))
    return [(s + shift, e + shift) for s, e in times]


def quiet_time(times, window):
    """The longest stretch of `window` in which no call runs (each call runs from its start to its end): (length, its start)."""
    first, last = window
    longest, at, cursor = 0, first, first
    for start, end in sorted((max(s, first), min(e, last)) for s, e in times if e >= first and s <= last):
        if start - cursor > longest:
            longest, at = start - cursor, cursor
        cursor = max(cursor, end)
    if last - cursor > longest:
        longest, at = last - cursor, cursor
    return longest, at


def ms(us):
    return us / 1000


def source_text(name, entry):
    return f"{name}, from {entry['source']['name']} (SHA-256 {entry['source']['sha256']})"


def dett_line(entry, events, local):
    types = [e["eventType"] for e in events]
    epoch = [int(e["epochUs"]) for e in events]
    runs = [i for i in range(len(types) - 3) if tuple(types[i:i + 4]) == RUN]
    starts, closes = [local(epoch[i]) for i in runs], [local(epoch[i + 3]) for i in runs]
    gaps = [ms(closes[k + 1] - closes[k]) for k in range(len(closes) - 1)]
    threads = Counter(e["threadID"] for e in events)
    line = (f"{source_text(DETT_EVENTS, entry)}: {len(events)} events; by thread ID "
            f"{', '.join(f'{t}: {c}' for t, c in sorted(threads.items()))}; by event type "
            f"{', '.join(f'{t}: {c}' for t, c in sorted(Counter(types).items()))}; {len(runs)} complete runs "
            f"(types 25, 27, 28, 26 in order); first event {clock(local(epoch[0]))}, last {clock(local(epoch[-1]))}. "
            f"Run length, 25 to 26: {spread([ms(c - s) for s, c in zip(starts, closes)])}. Time between run closes: {spread(gaps)}")
    if gaps:
        widest = max(range(len(gaps)), key=gaps.__getitem__)
        line += f"; the max follows run {widest + 1}, closed at {clock(closes[widest])}"
    return line + ".", starts, (local(epoch[0]), local(epoch[-1]))


def ni_line(entry, calls, starts, window):
    first, last = window
    times = ni_times(calls, window)
    begin = [s for s, _ in times]
    names, statuses = Counter(c["name"] for c in calls), Counter(c["status"] for c in calls)
    per_resource = Counter(c["resource"] for c in calls if c["resource"])
    line = (f"{source_text(NI_CALLS, entry)}: {len(calls)} calls from {clock(min(begin))} to {clock(max(begin))}; status "
            f"{', '.join(f'{s}: {n}' for s, n in statuses.most_common())}; most frequent "
            f"{', '.join(f'{n}: {c}' for n, c in names.most_common(6))}; per resource "
            f"{', '.join(f'{r}: {c}' for r, c in sorted(per_resource.items())) or 'none'}.")
    for name in ("VISA Write", "VISA Read"):
        at = [t for t, c in zip(times, calls) if c["name"] == name]
        if not at:
            continue
        inside = [b for b, _ in at if first <= b <= last]
        line += (f" {name}: {len(at)}, of which {len(inside)} between the first and last DETT event, "
                 f"{sum(b < first for b, _ in at)} before and {sum(b > last for b, _ in at)} after; duration {spread([ms(e - b) for b, e in at])}.")
        if name == "VISA Write":
            if len(inside) == len(starts):
                line += (f" Start of the k-th VISA Write in that span minus the start (25) of the k-th DETT run: "
                         f"{spread([ms(w - s) for w, s in zip(sorted(inside), starts)])}.")
            else:
                line += f" Those {len(inside)} VISA Writes do not pair with the {len(starts)} DETT runs."
    quiet, at = quiet_time(times, window)
    return line + (f" Longest time with no call running between the first and last DETT event: {fmt(ms(quiet))} ms, "
                   f"from {clock(at)}.")


def verdict_line(entry, doc):
    capture, events, indicator = (doc.get(k) if isinstance(doc.get(k), dict) else {} for k in ("capture", "events", "indicator"))
    thresholds = doc.get("thresholds") if isinstance(doc.get("thresholds"), dict) else {}
    line = (f"{VERDICT} (SHA-256 {entry['source']['sha256']}): verdict {fmt(doc.get('verdict'))}; {fmt(doc.get('fps'))} fps, "
            f"{fmt(capture.get('frames'))} frames over {fmt(capture.get('spanMs'))} ms; DETT events {fmt(events.get('total'))}, "
            f"run closes {fmt(events.get('runClose'))}, of which {fmt(events.get('runCloseInFrames'))} inside the frames; thresholds "
            f"clock p50 {fmt(thresholds.get('clockP50Ms'))}, clock p95 {fmt(thresholds.get('clockP95Ms'))}, indicator p95 "
            f"{fmt(thresholds.get('indicatorP95Ms'))}")
    clock_doc = doc.get("clock") if isinstance(doc.get("clock"), dict) else {}
    for tile in clock_doc.get("tiles") or []:
        if isinstance(tile, dict):
            line += (f"; clock tile {','.join(fmt(x) for x in tile.get('tile') or [])}: {fmt(tile.get('changes'))} changes, p50 "
                     f"{fmt(tile.get('p50Ms'))}, p95 {fmt(tile.get('p95Ms'))}, max {fmt(tile.get('maxMs'))}")
    if indicator:
        line += (f"; indicator tile {','.join(fmt(x) for x in indicator.get('tile') or [])}: {fmt(indicator.get('changes'))} changes, "
                 f"{fmt(indicator.get('matched'))} of {fmt(indicator.get('expected'))} runs matched, p50 {fmt(indicator.get('p50Ms'))}, "
                 f"p95 {fmt(indicator.get('p95Ms'))}, max {fmt(indicator.get('maxMs'))}")
    return line + "."


def resources_line(entry, rows, local):
    times = [local(int(r["ms"] * 1000)) for r in rows]
    line = (f"{RESOURCES} (SHA-256 {entry['source']['sha256']}): {len(rows)} samples from {clock(min(times))} to {clock(max(times))}; "
            f"cpuPct {spread([r['cpuPct'] for r in rows])}; diskPct {spread([r['diskPct'] for r in rows])}; ramMb "
            f"{spread([r['ramMb'] for r in rows])}")
    for i in range(max(len(r["disks"]) for r in rows)):
        disk = [r["disks"][i] for r in rows if len(r["disks"]) > i]
        line += (f"; disk {i} readMBs {spread([d['readMBs'] for d in disk])}, writeMBs {spread([d['writeMBs'] for d in disk])}")
    return line + "."


def gpu_line(entry, rows, local):
    times = [local(int(r["ms"] * 1000)) for r in rows]
    line = f"{GPU} (SHA-256 {entry['source']['sha256']}): {len(rows)} samples from {clock(min(times))} to {clock(max(times))}"
    for index in sorted({g["index"] for r in rows for g in r["gpus"]}):
        seen = [g for r in rows for g in r["gpus"] if g["index"] == index]
        line += (f"; GPU {fmt(index)} utilizationPct {spread([g['utilizationPct'] for g in seen])}, memoryUsedMb "
                 f"{spread([g['memoryUsedMb'] for g in seen])} of {fmt(max(g['memoryTotalMb'] for g in seen))}, powerW "
                 f"{spread([g['powerW'] for g in seen])}, temperatureC {spread([g['temperatureC'] for g in seen])}")
    return line + "."


def summary(capture, offset_text, offset_us, entries, dett, calls, verdict_doc, resource_rows, gpu_rows):
    epoch0 = int(dett["events"][0]["epochUs"])
    day_start = (epoch0 + offset_us) // DAY_US * DAY_US

    def local(epoch_us):
        return epoch_us + offset_us - day_start
    date = (datetime(1970, 1, 1) + timedelta(microseconds=day_start)).date().isoformat()
    dett_text, starts, window = dett_line(entries[DETT_EVENTS], dett["events"], local)
    lines = [f"Capture {capture}, recorded on {date}; times are the laptop clock (UTC{offset_text}) and durations are in ms.",
             dett_text, ni_line(entries[NI_CALLS], calls, starts, window), verdict_line(entries[VERDICT], verdict_doc),
             resources_line(entries[RESOURCES], resource_rows, local), gpu_line(entries[GPU], gpu_rows, local)]
    text = "\n".join(lines) + "\n"
    if not SUMMARY_TEXT.match(text):
        raise CanonicalError(f"{SUMMARY} would hold a character that cannot be passed to the persona")
    return text


# ---- the build -----------------------------------------------------------------------------------------------------------------

def utc_offset(text, first_epoch_us):
    """`text` is +HH:MM or -HH:MM; without it, this PC's offset at the first DETT event."""
    if text is None:
        delta = datetime.fromtimestamp(first_epoch_us / 1_000_000, timezone.utc).astimezone().utcoffset()
    else:
        found = OFFSET.match(text)
        if not found:
            raise CanonicalError("the UTC offset must look like +01:00")
        delta = timedelta(hours=int(found[2]), minutes=int(found[3])) * (-1 if found[1] == "-" else 1)
    minutes = int(delta.total_seconds()) // 60
    return f"{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02}:{abs(minutes) % 60:02}", minutes * 60_000_000


def build(run_dir, verdict_path, dett_events_path, out_dir, offset=None):
    """Builds the folder beside `out_dir` and then swaps it in, so a failed build leaves the previous folder. One build at a time:
    another one stops at once. Returns the manifest."""
    run_dir, out_dir = Path(run_dir), Path(out_dir)
    capture = run_dir.name
    if not RUN_NAME.match(capture):
        raise CanonicalError("the run folder must be a Benchmark Actor run, named run-<UUID>")
    with build_lock(out_dir):
        return build_locked(run_dir, capture, verdict_path, dett_events_path, out_dir, offset)


def build_locked(run_dir, capture, verdict_path, dett_events_path, out_dir, offset):
    traces = run_dir / "NITraces"
    det, xml = one(traces, "*.det"), one(traces, "*.xml")
    sources = {DETT_EVENTS: det, NI_CALLS: xml, VERDICT: Path(verdict_path), RESOURCES: run_dir / RESOURCES, GPU: run_dir / GPU}
    try:
        det_bytes = det.read_bytes()
        digests = {name: file_digest(path) for name, path in sources.items() if name != DETT_EVENTS}
        digests[DETT_EVENTS] = len(det_bytes), hashlib.sha256(det_bytes).hexdigest()
        raw_events = Path(dett_events_path).read_bytes()
        raw_verdict = sources[VERDICT].read_bytes()
        raw_resources, raw_gpu = sources[RESOURCES].read_bytes(), sources[GPU].read_bytes()
    except OSError as e:
        raise CanonicalError(f"cannot read a source: {e}") from None
    dett = dett_events(raw_events, det_bytes)
    verdict_doc = verdict(raw_verdict)
    resource_rows, gpu_rows = resources(raw_resources), gpus(raw_gpu)
    calls = ni_calls(xml)
    data = {DETT_EVENTS: (compact(dett) + "\n").encode("ascii"), NI_CALLS: jsonl_bytes(calls), VERDICT: raw_verdict,
            RESOURCES: jsonl_bytes(resource_rows), GPU: jsonl_bytes(gpu_rows)}
    entries = {}
    for name, blob in data.items():
        size, sha = digests[name]
        entries[name] = {"name": name, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
                         "source": {"name": SOURCE_LABELS[name], "bytes": size, "sha256": sha}}
    entries[DETT_EVENTS]["reader"] = {"schema": DETT_SCHEMA, "bytes": len(raw_events), "sha256": hashlib.sha256(raw_events).hexdigest()}
    try:
        offset_text, offset_us = utc_offset(offset, int(dett["events"][0]["epochUs"]))
        text = summary(capture, offset_text, offset_us, entries, dett, calls, verdict_doc, resource_rows, gpu_rows).encode("ascii")
    except (ArithmeticError, TypeError, ValueError, KeyError, IndexError, OSError) as e:
        raise CanonicalError(f"a source holds a value the summary cannot use ({type(e).__name__}: {e})") from None
    data[SUMMARY] = text
    entries[SUMMARY] = {"name": SUMMARY, "bytes": len(text), "sha256": hashlib.sha256(text).hexdigest(),
                        "derivedFrom": [DETT_EVENTS, NI_CALLS, VERDICT, RESOURCES, GPU]}
    manifest = {"schema": MANIFEST_SCHEMA, "capture": capture, "utcOffset": offset_text, "files": list(entries.values())}
    data[MANIFEST] = (json.dumps(manifest, indent=1, ensure_ascii=True) + "\n").encode("ascii")
    publish(out_dir, data)
    return manifest


def lock_path(out_dir):
    return Path(out_dir).with_name(Path(out_dir).name + ".lock")


@contextlib.contextmanager
def build_lock(out_dir):
    """Holds `<folder>.lock` beside the folder for one build, so two builds never share its .new and .old folders. The system frees
    the lock when the build's process ends, however it ends."""
    path = lock_path(out_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, "a+b")
    except OSError as e:
        raise CanonicalError(f"cannot open {path}: {e}") from None
    try:
        handle.seek(0)
        if msvcrt:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise CanonicalError("another canonical build is running; run this one again when it ends") from None
    try:
        yield
    finally:
        if msvcrt:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        handle.close()


def publish(out_dir, data):
    """Writes `data` to `<folder>.new` and swaps it in; if the swap fails, the previous folder is put back and the failure says what
    holds it (an open sandbox maps the folder). Callers hold build_lock."""
    staging, old = out_dir.with_name(out_dir.name + ".new"), out_dir.with_name(out_dir.name + ".old")
    for folder in (staging, old):
        if folder.exists():
            shutil.rmtree(folder)
    staging.mkdir(parents=True)
    try:
        for name, blob in data.items():
            (staging / name).write_bytes(blob)
        try:
            if out_dir.exists():
                out_dir.rename(old)
            try:
                staging.rename(out_dir)
            except OSError:
                if old.exists() and not out_dir.exists():
                    old.rename(out_dir)
                raise
        except OSError as e:
            kept = f"{out_dir} is unchanged" if out_dir.exists() or not old.exists() else f"the previous folder is in {old}"
            raise CanonicalError(f"could not replace {out_dir}, so {kept}; close the Windows Sandbox or any window that has it "
                                 f"open, then run again ({e})") from None
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)


def read_manifest(folder):
    """The manifest of a built folder, or None; used by the persona to find the summary's SHA-256."""
    try:
        doc = json.loads((Path(folder) / MANIFEST).read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != MANIFEST_SCHEMA or not isinstance(doc.get("files"), list):
        return None
    return doc


def summary_sha256(manifest):
    for entry in manifest.get("files", []):
        if isinstance(entry, dict) and entry.get("name") == SUMMARY and isinstance(entry.get("sha256"), str):
            if re.match(r"^[0-9a-f]{64}\Z", entry["sha256"]):
                return entry["sha256"]
    return None
