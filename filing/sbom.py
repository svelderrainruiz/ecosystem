"""The machine inventory SBOM and filing.json of the filing kit (ecosystem#106).

`inventory.cdx.json` is CycloneDX 1.5 and holds subjects 2 to 4 of the machine SBOM: the plugins copies at their pinned commits (2),
the installed-programs registry metadata (3: name, version and publisher only) and the filing kit itself (4). LBA merges it into
`machine.cdx.json` at every capture Start (labview-benchmark-actor#247); the kit never writes that file. The document has no
timestamp and a serial number derived from its content, so the same machine gives the same bytes on every rerun.

Redaction: no serial or licence-key shape, no user name and no path under a user profile reaches the inventory or the receipt.
`validate_inventory` is the structural check (the role of ProjectBuddy's Test-SbomArtifact.ps1, which this repository does not vendor).
"""
import bisect
import json
import ntpath
import os
import re
import uuid

from .detect import env_get

FILING_SCHEMA = "ecosystem-filing@1"
INVENTORY_SCHEMA = "ecosystem-inventory@1"
UNINSTALL = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall"
PROFILE_LIST = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList"
KIT_NAME = "ecosystem-filing-kit"
# CycloneDX 1.5 component.type (bom-1.5.schema.json).
COMPONENT_TYPES = frozenset({"application", "framework", "library", "container", "platform", "operating-system", "device",
                             "device-driver", "firmware", "file", "machine-learning-model", "data"})
SERIAL = re.compile(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NAMESPACE = uuid.UUID("6f1d3c52-9d0e-4c1b-8a51-0f0a6a2f1060")
REDACTED = "[redacted]"
# Either separator, mixed ones included; a forward-slash path needs its drive letter, so a URL such as https://x/users/ is kept.
_PROFILE_PATH = re.compile(r"(?i)(?:(?:\b[a-z]:)?\\|\b[a-z]:/)(?:users|documents and settings)[\\/][^\"\r\n;,|<>]*")
_PROFILE_VAR = re.compile(r"(?i)%(?:userprofile|homepath|appdata|localappdata|username)%[^\"\r\n;,|<>]*")
_PATH_TAIL = r"(?![^\\/\"\r\n;,|<>\s)])[^\"\r\n;,|<>]*"
# The licence-key shape (groups of 4 to 6 capitals and digits joined by hyphens), a long token of capitals and digits (a serial number
# or product key) and the NI serial number shape (a letter, two digits, a letter and five digits, as in M12X34567, in any case).
# Each shape ends where a letter or digit does not follow: a word boundary (\b) that also takes "_" for a separator, so a key in
# LICENSE_KEY_ABCD1-EFGH2-IJKL3 or ABCD1-EFGH2-IJKL3_activation.lic is masked and the "_" and the text beyond it stay.
_START, _END = r"(?<![^\W_])", r"(?![^\W_])"
_LICENCE_SHAPE = re.compile(_START + r"[A-Z0-9]{4,6}(?:-[A-Z0-9]{4,6}){2,}" + _END)
# A well-formed GUID, 8-4-4-4-12 hex in any case, with or without braces, stays whole (ecosystem#172): Windows writes product codes and
# registry identifiers so, and hex alone cannot hold a key with a letter beyond f. The braces are not word characters, so the same
# start and end guards hold. The cost: a licence key whose groups all happen to be hex in this shape stays whole too.
_GUID = re.compile(r"(?i)" + _START + r"\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?" + _END)
_SERIAL_SHAPE = re.compile(_START + r"(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{10,}" + _END)
_NI_SERIAL_SHAPE = re.compile(r"(?i)" + _START + r"[A-Z]\d{2}[A-Z]\d{5}" + _END)
# The same two shapes in lower or mixed case. Such a token counts only with a digit and a letter beyond f, or (the licence shape) when it
# holds an upper-case licence key, so the kit's own lower-case hex values (commits, sha256 digests, uuids) and plain hyphenated words
# are kept.
_ANY_CASE_SHAPES = (re.compile(r"(?i)" + _START + r"[A-Z0-9]{4,6}(?:-[A-Z0-9]{4,6}){2,}" + _END),
                    re.compile(r"(?i)" + _START + r"[A-Z0-9]{10,}" + _END))


def _key_like(match):
    token = match.group()
    return REDACTED if re.search(r"\d", token) and re.search(r"(?i)[G-Z]", token) else token


def _licence_like(match):
    token = match.group()
    return REDACTED if _LICENCE_SHAPE.search(token) else _key_like(match)


def _sub_outside_guids(pattern, replace, text):
    """text with pattern's matches replaced as pattern.sub(replace, text) replaces them, except a match that lies inside a well-formed
    GUID (_GUID): it is one of the GUID's groups, not a key or a serial, and stays as it is. Redactor replaces a recorded value inside
    a GUID before either pass runs, so a GUID that holds a marker is no longer well-formed and gets no such leave."""
    guid_spans = [(m.start(), m.end()) for m in _GUID.finditer(text)]
    if not guid_spans:
        return pattern.sub(replace, text)

    def outside(match):
        if any(start <= match.start() and match.end() <= end for start, end in guid_spans):
            return match.group()
        return replace(match) if callable(replace) else replace

    return pattern.sub(outside, text)


def mask_licence_keys(text):
    """text with every licence-key shape replaced by the marker: upper case always, lower or mixed case only with a digit and a letter
    beyond f (the rule of _ANY_CASE_SHAPES). One pass over the shape in any case masks a key whose groups differ in case whole
    (abcg1-ABCD-EFGH-1234), never leaving the groups an upper-case pass would skip. A well-formed GUID is kept whole, unless a
    recorded value sits inside it. installer/log.py masks its step log with this too."""
    return _sub_outside_guids(_ANY_CASE_SHAPES[0], _licence_like, text)
_SERIAL_VALUE_NAMES = {"serialno", "serialnumber", "serial", "productkey", "licensekey"}
# ProfileList SIDs that are not people: LocalSystem, LocalService, NetworkService, and service, IIS app pool, virtual machine, window
# manager and font driver accounts. Every other profile is a person's, whatever its folder is called (a relocated D:\Profiles\Public
# included), so the decision is by SID, never by folder name.
_SERVICE_SID = re.compile(r"(?i)S-1-5-(?:18|19|20|(?:80|82|83|90|96)-[\d-]+)")
# Receipt values the kit itself writes (schema names, states, reason codes, pinned ids): user names are not looked for in them, so a
# short account name such as "pro" cannot turn "vipm-not-pro" into nonsense. Shapes and profile paths are still removed everywhere.
KIT_OWNED_KEYS = frozenset({"schema", "state", "reason", "refusalReasons", "capabilities", "steps", "kit", "source", "id", "name",
                            "commit", "key", "bitness", "expected", "inputs", "label", "target", "pinned", "scope", "labviewClose",
                            "retry"})


def _loose(text):
    """A pattern for text that matches either path separator and any run of whitespace where text has one."""
    return "".join(r"[\\/]" if part in ("\\", "/") else r"\s+" if part.isspace() else re.escape(part)
                   for part in re.split(r"(\s+|[\\/])", text) if part)


def _outside_markers(pattern, text):
    """text with pattern's matches replaced by the marker, but not inside a marker already there: an account or a recorded value
    named "redacted" leaves redacted text as it is, so redacting it again changes nothing and is not taken for a leak."""
    return REDACTED.join(pattern.sub(REDACTED, part) for part in text.split(REDACTED))


def _spans_outside_markers(pattern, text):
    """The (start, end) spans in text of the matches _outside_markers would replace. For a pattern with a group, the spans are the
    group's, so a lookahead around the group finds overlapping occurrences too (#167)."""
    spans, offset, group = [], 0, 1 if pattern.groups else 0
    for part in text.split(REDACTED):
        spans.extend((offset + m.start(group), offset + m.end(group)) for m in pattern.finditer(part))
        offset += len(part) + len(REDACTED)
    return spans


def _prefix_ends(prefixes, text, spans):
    """The ends of the values in prefixes, patterns of values that begin a longer one, that start where a span in spans starts and
    end inside it. The lookahead finds only its first alternative at each place, the longest, so such a value is not found there; its
    end still bounds a key or a serial, as it does when it is recorded alone (#171 review). Its start is the span's, so only the
    ends are new, and they are kept as a set: a list of spans grew by one per prefix value at every place one is found (#173)."""
    return {found.end() for start, end in spans for q in prefixes
            if (found := q.match(text, start, end)) and found.end() < end}


# The licence-key shape in a view of the text with \x02 where a recorded value starts and \x01 where one ends (#134), in any case and in
# upper case. Inside a key the marks are passed over, so a value inside a key leaves the key as it is; at a key's edges a value's end
# may start a key and a value's start may end one, as an edge in the text does. A value joined to a key's first or last group
# (XSECRETABCD-EFGH-IJKL-MNOP) thus does not hide that group, and another value inside the same key (EFGH) does not break it.
def _key_in_view(flags):
    group = "[A-Z0-9](?:[\x01\x02]*[A-Z0-9]){3,5}"
    return re.compile(flags + r"(?<![^\W_])(?<![^\W_]\x02)" + group + "(?:[\x01\x02]*-[\x01\x02]*%s){2,}" % group
                      + r"(?![^\W_])(?!\x01[^\W_])")


_KEYS_IN_VIEW = (_key_in_view("(?i)"), _key_in_view(""))


def _key_spans(text, starts, ends):
    """The (start, end) spans in text of the licence keys mask_licence_keys takes off, where each place in starts and ends, the sets
    of where recorded values start and end, may also end and start a key. A run in the key's shape is taken whole when it has a
    digit and a letter beyond f, or a key in upper case with such edges inside it: XSECRET-abCDEF-GHIJ-KLMN, with values XSECRET-ab
    and GHIJ, holds CDEF-GHIJ-KLMN, though the run found first starts at ab.

    Runs found one after another never share characters, but a key can share one group with the run before it (#169). With values
    E-FGHI-JK and OP-QR, ABCDE-FGHI-JKLMNOP-QRST-UVWX holds the run ABCDE-FGHI-JKLMN, which ends where OP starts, and the key
    LMNOP-QRST-UVWX, which starts where JK ends. Where a run ends at a mark, a key is also tried after each mark in its last group,
    and the keys found are treated as runs too. A key that starts in an earlier group has the run's groups after it, so it cannot go
    past the run's end."""
    text = text.translate({1: 0, 2: 0})
    parts, marks, last = [], [], 0
    for pos in sorted(starts | ends):
        parts.append(text[last:pos])
        last = pos
        for mark, at in (("\x01", ends), ("\x02", starts)):
            if pos in at:
                marks.append(pos + len(marks))
                parts.append(mark)
    view = "".join(parts) + text[last:]

    def where(index):
        return index - bisect.bisect_left(marks, index)
    spans, runs, tried = [], list(_KEYS_IN_VIEW[0].finditer(view)), set()
    while runs:
        m = runs.pop()
        if _key_like(m) == REDACTED or _KEYS_IN_VIEW[1].search(view, m.start(), m.end()):
            spans.append((where(m.start()), where(m.end() - 1) + 1))
        if view[m.end():m.end() + 1] in ("\x01", "\x02"):
            for at in range(view.rfind("-", m.start(), m.end()) + 1, m.end()):
                if view[at] in "\x01\x02" and at not in tried:
                    tried.add(at)
                    key = _KEYS_IN_VIEW[0].match(view, at + 1)
                    if key and key.end() > m.end():
                        runs.append(key)
    return spans


# The serial shapes without their edges, and what a serial must hold: _serial_spans puts the edges at recorded values.
_UPPER_RUN, _ANY_CASE_RUN = re.compile("[A-Z0-9]+"), re.compile("(?i)[A-Z0-9]+")
_NI_SERIAL_BODY = re.compile(r"(?i)(?=[A-Z]\d{2}[A-Z]\d{5})")
_DIGIT, _UPPER, _BEYOND_F = re.compile("[0-9]"), re.compile("[A-Z]"), re.compile("(?i)[G-Z]")
_ALNUM_RUN = re.compile(r"[^\W_]*")


def _serial_spans(text, starts, ends):
    """The (start, end) spans in text of the serial shapes the passes after mask_licence_keys take off, where each place in starts and
    ends, the sorted lists of where recorded values start and end, may also end and start a serial, as in _key_spans (#167). A value
    inside a serial breaks the serial's shape for those passes, and values that overlap can take off the part a value's edge would
    have shown: with 1234 recorded QRSTUV1234 goes whole, and with 3cabA99A and 9da33cab recorded so does the NI serial A99A67925 in
    9da33cabA99A67925.

    Only a run of letters and digits with a value's edge inside it is looked at; the union takes any other run whole or not at all,
    so the passes see it as they do without values. Of the serials that start at the same place the longest is taken, which holds the
    others, and in one run of a shape's letters and digits it ends at the same place from every start, so the first start is tried."""
    spans, back, done = [], None, 0
    for edge in sorted({*starts, *ends}):
        if edge == 0 or edge < done or _ALNUM_RUN.match(text, edge - 1).end() <= edge:
            continue
        back = back or text[::-1]
        a = edge - (_ALNUM_RUN.match(back, len(text) - edge).end() - (len(text) - edge))
        z = done = _ALNUM_RUN.match(text, edge).end()
        if z - a < 9:  # shorter than the NI shape, so no serial
            continue
        firsts = [a] + ends[bisect.bisect_right(ends, a):bisect.bisect_left(ends, z)]
        lasts = starts[bisect.bisect_right(starts, a):bisect.bisect_left(starts, z)] + [z]
        for run, letter in ((_UPPER_RUN, _UPPER), (_ANY_CASE_RUN, _BEYOND_F)):
            for m in run.finditer(text, a, z):
                i, j = bisect.bisect_left(firsts, m.start()), bisect.bisect_right(lasts, m.end()) - 1
                if i < len(firsts) and j >= 0 and lasts[j] - firsts[i] >= 10 and _DIGIT.search(text, firsts[i], lasts[j]) \
                        and letter.search(text, firsts[i], lasts[j]):
                    spans.append((firsts[i], lasts[j]))
        firsts, lasts = set(firsts), set(lasts)
        spans += [(m.start(), m.start() + 9) for m in _NI_SERIAL_BODY.finditer(text, a, z)
                  if m.start() in firsts and m.start() + 9 in lasts]
    return spans


def _mask_spans(text, spans):
    """text with each group of overlapping spans replaced by one marker."""
    merged = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    out, pos = [], 0
    for start, end in merged:
        out += [text[pos:start], REDACTED]
        pos = end
    return "".join(out) + text[pos:]


# Name passes that change a value before it is taken off whole (Redactor.__call__): jdoe_ repeated 15 times before admin still
# comes out name by name.
_NAME_PASSES = 16


class Redactor:
    """Removes user-profile paths (under Users and every profile folder of the machine, relocated ones included), licence-key and
    serial shapes in any case, the machine's recorded serial values, and the given user names (any case, any length, where no letter or
    digit joins them: "_" separates a name as it does a shape, so jdoe_admin gives [redacted]_admin)."""

    def __init__(self, user_names=(), profile_paths=(), secrets=()):
        names = sorted({n.strip() for n in user_names if isinstance(n, str) and n.strip()}, key=len, reverse=True)
        self._names = re.compile(r"(?i)%s(?:%s)%s" % (_START, "|".join(_loose(n) for n in names), _END)) if names else None
        paths = sorted({p.strip().rstrip("\\/") for p in profile_paths if isinstance(p, str) and len(p.strip().rstrip("\\/")) > 3},
                       key=len, reverse=True)
        self._paths = re.compile(r"(?i)(?:%s)%s" % ("|".join(_loose(p) for p in paths), _PATH_TAIL)) if paths else None
        values = sorted({s.strip() for s in secrets if isinstance(s, str) and len(s.strip()) >= 4}, key=len, reverse=True)
        # A lookahead, so that occurrences that overlap are all found: AAAA twice in AAAAAA (#167).
        self._secrets = re.compile(r"(?i)(?=(%s))" % "|".join(re.escape(s) for s in values)) if values else None
        # The lookahead tries the longer value first, so a value that begins another is also looked for where the longer one is found
        # (_prefix_ends): XSECRET and XSECRETAB in XSECRETABCD-EFGH-IJKL (#171 review).
        self._prefixes = [re.compile("(?i)" + re.escape(p)) for p in values
                          if any(len(v) > len(p) and re.match("(?i)" + re.escape(p), v) for v in values)]

    @classmethod
    def for_machine(cls, reg, environ, account_name=None):
        return cls(user_names(reg, environ, account_name), profile_paths(reg, environ), machine_serials(reg))

    def __call__(self, text, names=True):
        if self._paths:
            text = self._paths.sub(REDACTED, text)
        text = _PROFILE_PATH.sub(REDACTED, text)
        text = _PROFILE_VAR.sub(REDACTED, text)
        if self._secrets:
            # Recorded values and licence keys are found in the same text and taken off together (#134). Values first left
            # ABCD-[redacted]-IJKL-MNOP when a value was one group of the key; keys first would leave the rest of a value that holds a
            # key and more. A value's start and end also bound keys (_key_spans), because a value joined to a key's first or last
            # group hides that group: in XSECRETABCD-EFGH-IJKL-MNOP the text alone has only EFGH-IJKL-MNOP, which would leave ABCD-.
            # Serials join them the same way (_serial_spans, #167), because a value inside a serial breaks its shape for the passes below.
            values = _spans_outside_markers(self._secrets, text)
            starts, ends = {s for s, _ in values}, {e for _, e in values}
            if self._prefixes:
                ends |= _prefix_ends(self._prefixes, text, values)
            keys = _key_spans(text, starts, ends)
            # _key_spans looks places up in the sets and _serial_spans walks them in order, so they are sorted here and the sets let
            # go before _serial_spans runs (#178).
            starts, ends = sorted(starts), sorted(ends)
            text = _mask_spans(text, values + keys + _serial_spans(text, starts, ends))
        text = mask_licence_keys(text)
        # A well-formed GUID's last group of 12 is in the serial shape's form, so the GUID stays whole here too (ecosystem#172).
        for shape in (_SERIAL_SHAPE, _NI_SERIAL_SHAPE):
            text = _sub_outside_guids(shape, REDACTED, text)
        text = _ANY_CASE_SHAPES[1].sub(_key_like, text)
        if names and self._names:
            # A marker is an edge, so taking one name off can end another name at it (accounts jdoe_ and admin: jdoe_jdoe_admin gives
            # jdoe_jdoe_[redacted], then jdoe_[redacted][redacted]). Names are taken off until nothing changes, for at most
            # _NAME_PASSES passes that change the text; a value that would still change is a chain built for it and is taken off
            # whole, so the work stays linear in the value's length and nothing of it is left.
            for _ in range(_NAME_PASSES):
                masked = _outside_markers(self._names, text)
                if masked == text:
                    return text
                text = masked
            return text if _outside_markers(self._names, text) == text else REDACTED
        return text

    def deep(self, obj, names=True):
        """A copy of obj with every string value redacted. Keys are the kit's own and stay as they are; under KIT_OWNED_KEYS only
        shapes, serials and profile paths are removed."""
        if isinstance(obj, dict):
            return {k: self.deep(v, names and k not in KIT_OWNED_KEYS) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.deep(v, names) for v in obj]
        return self(obj, names) if isinstance(obj, str) else obj

    def leaks(self, obj, names=True):
        """Every string in obj (keys included) that redaction would change: what would leak if written as is."""
        found = []
        if isinstance(obj, dict):
            for k, v in obj.items():
                found += self.leaks(k, names) + self.leaks(v, names)
        elif isinstance(obj, list):
            for v in obj:
                found += self.leaks(v, names)
        elif isinstance(obj, str) and self(obj, names) != obj:
            found.append(obj)
        return found

    def inventory_leaks(self, doc):
        """leaks() for the inventory: shapes, serials and profile paths anywhere; user names in the machine-sourced values (the
        installed programs' name, version and publisher), not in the kit's own identifiers such as 'application' or 'vcs'. A valid
        serialNumber is the kit's content-derived urn:uuid and is not scanned: its digit groups can look like a licence key."""
        if isinstance(doc, dict) and isinstance(doc.get("serialNumber"), str) and SERIAL.fullmatch(doc["serialNumber"]):
            doc = {k: v for k, v in doc.items() if k != "serialNumber"}
        found = self.leaks(doc, names=False)
        for c in doc.get("components", []) if isinstance(doc, dict) else []:
            if isinstance(c, dict) and _subject_of(c) == "3":
                found += [v for v in self.leaks([c.get(f) for f in ("name", "version", "publisher")]) if v not in found]
        return found


def _profiles(reg):
    """The SID and folder of every person's profile: every ProfileList entry except the system and service SIDs."""
    for sid in reg.subkeys(PROFILE_LIST, 64):
        if _SERVICE_SID.fullmatch(sid):
            continue
        path = (reg.values(f"{PROFILE_LIST}\\{sid}", 64) or {}).get("ProfileImagePath")
        if isinstance(path, str) and path.strip():
            yield sid, path.strip().rstrip("\\")


def _unsuffixed(folder, environ):
    """The account name in a profile folder Windows had to rename because a folder of that name existed: kwong.CONTOSO,
    kwong.CONTOSO.000 and kwong.000 give kwong. Only .000-style counters and the USERDOMAIN or COMPUTERNAME this process runs under
    are taken off, never any text after a dot, so j.doe stays j.doe. The kit runs elevated, so USERDOMAIN is the elevating account's
    domain: the computer name when a local administrator elevates it on a domain-joined PC, and kwong.CONTOSO then keeps its suffix
    (the SID lookup in user_names still finds kwong). None when the folder has no such suffix."""
    stem = re.sub(r"(?:\.\d{3})+$", "", folder)
    own = {v.casefold() for v in (env_get(environ, "USERDOMAIN"), env_get(environ, "COMPUTERNAME")) if v}
    head, dot, tail = stem.rpartition(".")
    if dot and head and tail.casefold() in own:
        stem = head
    return stem if stem and stem != folder else None


def user_names(reg, environ, account_name=None):
    """The account names of this PC: for each person's profile (by SID), its folder name, that name without a suffix Windows added
    (_unsuffixed) and the name Windows records for the SID (account_name, such as detect.account_name: an account renamed after its
    folder was made, or a folder with another domain's suffix); and the name this process runs under."""
    names = set()
    for sid, path in _profiles(reg):
        folder = ntpath.basename(path)
        names.update(n for n in (folder, _unsuffixed(folder, environ), account_name(sid) if account_name else None) if n)
    for var in ("USERNAME", "USER"):
        value = env_get(environ, var)
        if value:
            names.add(value)
    return sorted(names)


def profile_paths(reg, environ):
    """The full folder of every user profile (ProfileList), wherever it lives (D:\\Profiles\\x as well as C:\\Users\\x), with
    %SystemDrive%-style variables expanded. System and service profiles are left out by SID."""
    paths = set()
    for _, p in _profiles(reg):
        paths.add(p)
        expanded = re.sub(r"%([^%]+)%", lambda m: env_get(environ, m.group(1)) or m.group(0), p)
        if "%" not in expanded:
            paths.add(expanded)
    return sorted(paths)


def machine_serials(reg, depth=3):
    """The serial and licence values the machine records (NI's registry tree and the uninstall entries), redacted wherever they
    appear verbatim, whatever their shape."""
    found = set()

    def walk(path, view, level):
        for name, value in (reg.values(path, view) or {}).items():
            if isinstance(name, str) and name.casefold() in _SERIAL_VALUE_NAMES and isinstance(value, str) and value.strip():
                found.add(value.strip())
        if level < depth:
            for sub in reg.subkeys(path, view):
                walk(f"{path}\\{sub}", view, level + 1)

    for view in (64, 32):
        walk("SOFTWARE\\National Instruments", view, 0)
        walk(UNINSTALL, view, depth - 1)
    return sorted(found)


def installed_programs(reg, redact):
    """Name, version and publisher of each program in the machine's uninstall registry (both views): no install path, product
    code, owner or serial is read. System components, updates and patches are left out; equal entries are listed once."""
    seen = set()
    for view in (64, 32):
        for key in reg.subkeys(UNINSTALL, view):
            v = reg.values(f"{UNINSTALL}\\{key}", view) or {}
            name = v.get("DisplayName")
            if not isinstance(name, str) or not name.strip():
                continue
            if v.get("SystemComponent") == 1 or v.get("ParentKeyName") or v.get("ReleaseType") in ("Update", "Hotfix", "Security Update"):
                continue
            # Redacted before whitespace is collapsed, so a recorded name or path is matched as the machine wrote it.
            fields = [redact(" ".join(redact(x).split())) if isinstance(x, str) else "" for x in (name, v.get("DisplayVersion"), v.get("Publisher"))]
            seen.add(tuple(fields))
    return sorted(seen, key=lambda e: (tuple(s.casefold() for s in e), e))


def _github_purl(url, commit):
    m = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?", url)
    return f"pkg:github/{m.group(1)}/{m.group(2)}@{commit}" if m else None


def _subject(n):
    return [{"name": "ecosystem:subject", "value": str(n)}]


def _subject_of(component):
    props = component.get("properties")
    return next((p.get("value") for p in props if isinstance(p, dict) and p.get("name") == "ecosystem:subject"), None) \
        if isinstance(props, list) else None


def build_inventory(copies, programs, kit_version, kit_sha256=None):
    """copies: the ready plugins copies ({name, url, commit}); programs: (name, version, publisher) tuples."""
    components = []
    for c in copies:
        comp = {"type": "application", "bom-ref": f"plugins-copy:{c['name']}", "name": c["name"], "version": c["commit"]}
        purl = _github_purl(c["url"], c["commit"])
        if purl:
            comp["purl"] = purl
        comp["externalReferences"] = [{"type": "vcs", "url": c["url"]}]
        comp["properties"] = _subject(2)
        components.append(comp)
    for i, (name, version, publisher) in enumerate(programs, 1):
        comp = {"type": "application", "bom-ref": f"installed-program:{i}", "name": name}
        if version:
            comp["version"] = version
        if publisher:
            comp["publisher"] = publisher
        comp["properties"] = _subject(3)
        components.append(comp)
    kit = {"type": "application", "bom-ref": "filing-kit", "name": KIT_NAME, "version": kit_version}
    if kit_sha256:
        kit["hashes"] = [{"alg": "SHA-256", "content": kit_sha256}]
    kit["properties"] = _subject(4)
    components.append(kit)
    body = {
        "metadata": {
            "component": {"type": "platform", "bom-ref": "machine", "name": "ecosystem-machine-inventory"},
            "tools": {"components": [{"type": "application", "name": KIT_NAME, "version": kit_version}]},
            "properties": [{"name": "ecosystem:schema", "value": INVENTORY_SCHEMA}, {"name": "ecosystem:subjects", "value": "2,3,4"}],
        },
        "components": components,
    }
    serial = uuid.uuid5(NAMESPACE, json.dumps(body, sort_keys=True, ensure_ascii=False))
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "serialNumber": f"urn:uuid:{serial}", "version": 1, **body}


def _component_errors(where, comp, refs):
    errors = []
    if not isinstance(comp, dict):
        return [f"{where} is not an object"]
    kind = comp.get("type")
    if not isinstance(kind, str) or kind not in COMPONENT_TYPES:
        errors.append(f"{where} has no valid CycloneDX 1.5 type: {kind!r}")
    name = comp.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append(f"{where} has no name")
    ref = comp.get("bom-ref")
    if ref is not None:
        if not isinstance(ref, str) or not ref:
            errors.append(f"{where} has a bom-ref that is not a non-empty string")
        elif ref in refs:
            errors.append(f"{where} repeats the bom-ref {ref!r}")
        else:
            refs.add(ref)
    return errors


def validate_inventory(doc):
    """Structural check of a CycloneDX 1.5 document; returns the list of problems (empty when valid)."""
    if not isinstance(doc, dict):
        return ["the document is not a JSON object"]
    errors = []
    if doc.get("bomFormat") != "CycloneDX":
        errors.append(f"bomFormat is {doc.get('bomFormat')!r}, expected 'CycloneDX'")
    if doc.get("specVersion") != "1.5":
        errors.append(f"specVersion is {doc.get('specVersion')!r}, expected '1.5'")
    if "serialNumber" in doc and not (isinstance(doc["serialNumber"], str) and SERIAL.fullmatch(doc["serialNumber"])):
        errors.append("serialNumber is not a urn:uuid")
    if "version" in doc and not (type(doc["version"]) is int and doc["version"] >= 1):
        errors.append("version is not an integer of 1 or more")
    refs = set()
    metadata = doc.get("metadata")
    if not isinstance(metadata, dict):
        errors.append("metadata is not an object")
    elif "component" in metadata:
        errors += _component_errors("metadata.component", metadata["component"], refs)
    components = doc.get("components")
    if not isinstance(components, list):
        errors.append("components is not a list")
    else:
        for i, comp in enumerate(components):
            errors += _component_errors(f"components[{i}]", comp, refs)
    return errors


def filing_doc(paths, label):
    return {"schema": FILING_SCHEMA, "pluginsCopies": list(paths), "labview": label}


def _absolute(path):
    if re.match(r"[A-Za-z]:\\", path) and ntpath.isabs(path):
        return True
    return os.name != "nt" and path.startswith("/")


def validate_filing(doc, label=None):
    """filing.json: exactly schema, pluginsCopies (a non-empty list of distinct absolute paths; LBA rejects an empty one) and labview."""
    if not isinstance(doc, dict):
        return ["the document is not a JSON object"]
    errors = []
    if set(doc) != {"schema", "pluginsCopies", "labview"}:
        errors.append(f"keys are {sorted(doc)}, expected ['labview', 'pluginsCopies', 'schema']")
    if doc.get("schema") != FILING_SCHEMA:
        errors.append(f"schema is {doc.get('schema')!r}, expected {FILING_SCHEMA!r}")
    copies = doc.get("pluginsCopies")
    if not isinstance(copies, list):
        errors.append("pluginsCopies is not a list")
    elif not copies:
        errors.append("pluginsCopies is empty")
    else:
        for i, p in enumerate(copies):
            if not isinstance(p, str) or not _absolute(p):
                errors.append(f"pluginsCopies[{i}] is not an absolute path")
        paths = [p for p in copies if isinstance(p, str)]
        if len({p.casefold() for p in paths}) != len(paths):
            errors.append("pluginsCopies repeats a path")
    lv = doc.get("labview")
    if not isinstance(lv, str) or not lv.strip() or (label is not None and lv != label):
        errors.append(f"labview is {lv!r}, expected {label!r}" if label else "labview is not a non-empty string")
    return errors


def dumps(doc):
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
