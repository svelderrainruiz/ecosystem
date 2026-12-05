"""The requirements snapshot schema, its status scale and its sources (ecosystem#76; SYS-REQ-067 to SYS-REQ-070).

The CI runs the standard library only, so `Validator` implements the subset of JSON Schema 2020-12 that
requirements/ecosystem-requirements.schema.json uses, and a test keeps the schema inside that subset."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements"
SYRS = ROOT / "docs" / "installer-spec" / "syrs.md"

ANNOTATIONS = {"$schema", "$id", "$defs", "title", "description"}
ASSERTIONS = {
    "type", "enum", "const", "properties", "required", "additionalProperties", "items", "pattern", "minLength",
    "maxLength", "minimum", "uniqueItems", "$ref", "allOf", "if", "then", "else",
}
SHA1 = "0123456789abcdef0123456789abcdef01234567"
SHA256 = "89abcdef01234567" * 4


def load(name):
    return json.loads((REQUIREMENTS / name).read_text(encoding="utf-8"))


def same(a, b):
    """JSON equality: a boolean is not a number, and 1 equals 1.0."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def is_type(value, name):
    checks = {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer()),
    }
    if name not in checks:
        raise AssertionError(f"the validator does not implement the type {name}")
    return checks[name](value)


class Validator:
    def __init__(self, root):
        self.root = root

    def resolve(self, ref):
        prefix = "#/$defs/"
        if not ref.startswith(prefix) or ref[len(prefix):] not in self.root["$defs"]:
            raise AssertionError(f"unresolvable $ref {ref}")
        return self.root["$defs"][ref[len(prefix):]]

    def errors(self, schema, value, at="$"):
        if schema is True:
            return []
        if schema is False:
            return [f"{at}: not allowed"]
        out = []
        if "$ref" in schema:
            out += self.errors(self.resolve(schema["$ref"]), value, at)
        if "type" in schema and not is_type(value, schema["type"]):
            return out + [f"{at}: not of type {schema['type']}"]
        if "const" in schema and not same(value, schema["const"]):
            out.append(f"{at}: not {schema['const']!r}")
        if "enum" in schema and not any(same(value, e) for e in schema["enum"]):
            out.append(f"{at}: {value!r} is not one of {schema['enum']}")
        if isinstance(value, str):
            if len(value) < schema.get("minLength", 0):
                out.append(f"{at}: shorter than {schema['minLength']}")
            if "maxLength" in schema and len(value) > schema["maxLength"]:
                out.append(f"{at}: longer than {schema['maxLength']}")
            if "pattern" in schema and not re.search(schema["pattern"], value):
                out.append(f"{at}: {value!r} does not match {schema['pattern']}")
        if is_type(value, "integer") and "minimum" in schema and value < schema["minimum"]:
            out.append(f"{at}: below {schema['minimum']}")
        if isinstance(value, dict):
            out += [f"{at}: {key} is missing" for key in schema.get("required", []) if key not in value]
            properties = schema.get("properties", {})
            for key, item in value.items():
                if key in properties:
                    out += self.errors(properties[key], item, f"{at}.{key}")
                elif "additionalProperties" in schema:
                    out += self.errors(schema["additionalProperties"], item, f"{at}.{key}")
        if isinstance(value, list):
            if "items" in schema:
                for index, item in enumerate(value):
                    out += self.errors(schema["items"], item, f"{at}[{index}]")
            if schema.get("uniqueItems"):
                out += [f"{at}[{i}]: repeats an item" for i in range(len(value)) if any(same(value[i], value[j]) for j in range(i))]
        for sub in schema.get("allOf", []):
            out += self.errors(sub, value, at)
        if "if" in schema:
            branch = schema.get("then", True) if not self.errors(schema["if"], value, at) else schema.get("else", True)
            out += self.errors(branch, value, at)
        return out


def subschemas(schema):
    """Every schema object or boolean schema nested in `schema`, itself included."""
    yield schema
    if isinstance(schema, bool):
        return
    for key in ("properties", "$defs"):
        for sub in schema.get(key, {}).values():
            yield from subschemas(sub)
    for key in ("items", "additionalProperties", "if", "then", "else"):
        if key in schema:
            yield from subschemas(schema[key])
    for sub in schema.get("allOf", []):
        yield from subschemas(sub)


def member(**changes):
    value = {
        "repository": "svelderrainruiz/labview-benchmark-actor",
        "visibility": "public",
        "commit": SHA1,
        "tables": [{"path": "docs/requirements/rtm.csv", "format": "csv"}, {"path": "docs/requirements/syrs.md", "format": "markdown"}],
        "state": "read",
        "ci": {"state": "passed", "checkRuns": 4},
        "rows": [
            {"id": "LBA-REQ-001", "status": "Proven", "normalized": "verified", "testIds": ["T-001"]},
            {"id": "LBA-SYS-REQ-001", "status": "specified", "normalized": "specified", "testIds": ["T-118", "T-119"]},
            {"id": "LBA-REQ-117", "status": "Superseded", "normalized": "other", "testIds": []},
        ],
        "api": [
            {"id": "lba.openCapture", "kind": "command", "name": "Open Capture", "reqIds": ["LBA-REQ-001"], "testIds": ["T-001"], "level": "L3"},
            {"id": "lba.stationRoot", "kind": "setting", "reqIds": [], "testIds": [], "level": "L0"},
        ],
        "level": "L0",
        "distribution": {"L0": 1, "L1": 0, "L2": 0, "L3": 1, "L4": 0},
        "label": "heuristic",
        "alw": {"conclusion": "none"},
    }
    value.update(changes)
    return value


def no_surface_member(**changes):
    value = member(
        repository="labview-benchmark-actor-plugins/diadem-reviewer-station",
        commit=SHA256,
        tables=[{"path": "docs/requirements/rtm.csv", "format": "csv"}],
        rows=[{"id": "DRS-REQ-018", "status": "Planned", "normalized": "specified", "testIds": ["T-018"]}],
        api=[],
        level="UNKNOWN",
        levelReason="no docs/requirements/api-surface.csv at this commit",
        distribution={"L0": 0, "L1": 0, "L2": 0, "L3": 0, "L4": 0},
        alw={"conclusion": "pending"},
    )
    value.update(changes)
    return value


def unread_member(**changes):
    value = member(
        repository="svelderrainruiz/ecosystem",
        tables=[],
        state="unknown",
        stateReason="the default branch could not be read",
        ci={"state": "unknown", "checkRuns": 0},
        rows=[],
        api=[],
        level="UNKNOWN",
        levelReason="the member could not be read",
        distribution={"L0": 0, "L1": 0, "L2": 0, "L3": 0, "L4": 0},
        alw={"conclusion": "unknown"},
    )
    del value["commit"]
    value.update(changes)
    return value


def private_member(**changes):
    value = member(
        repository="svelderrainruiz/private-member",
        visibility="private",
        api=[{"id": "cli.run", "kind": "cli", "reqIds": ["PM-REQ-001"], "testIds": ["T-1"], "level": "L1"}],
        rows=[{"id": "PM-REQ-001", "status": "Implemented", "normalized": "partial", "testIds": ["T-1"]}],
        level="L1",
        distribution={"L0": 0, "L1": 1, "L2": 0, "L3": 0, "L4": 0},
        alw={"conclusion": "success"},
    )
    value.update(changes)
    return value


def snapshot(scope="public", members=None):
    return {
        "schema": "ecosystem-requirements@1",
        "scope": scope,
        "builtAt": "2026-12-05T13:00:00Z",
        "builder": {"repository": "svelderrainruiz/ecosystem", "commit": SHA1},
        "members": [member(), no_surface_member(), unread_member()] if members is None else members,
    }


class SnapshotSchema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load("ecosystem-requirements.schema.json")
        cls.validator = Validator(cls.schema)

    def assertValid(self, value):
        self.assertEqual(self.validator.errors(self.schema, value), [])

    def assertInvalid(self, value, fragment):
        errors = self.validator.errors(self.schema, value)
        self.assertTrue(any(fragment in e for e in errors), f"no error with {fragment!r} in {errors}")

    def test_the_schema_uses_only_the_keywords_that_the_validator_implements(self):
        for sub in subschemas(self.schema):
            if not isinstance(sub, bool):
                self.assertLessEqual(set(sub), ANNOTATIONS | ASSERTIONS, sub)

    def test_every_ref_resolves_and_every_pattern_is_anchored(self):
        """Python's $ also matches before a final newline and ECMA-262's does not; $(?!\\n) holds in both."""
        for sub in subschemas(self.schema):
            if isinstance(sub, bool):
                continue
            if "$ref" in sub:
                self.validator.resolve(sub["$ref"])
            if "pattern" in sub:
                self.assertTrue(sub["pattern"].startswith("^") and sub["pattern"].endswith("$(?!\\n)"), sub["pattern"])
                re.compile(sub["pattern"])

    def test_a_public_and_a_local_snapshot_validate(self):
        self.assertValid(snapshot())
        self.assertValid(snapshot("local", [member(), private_member()]))

    def test_no_object_takes_a_text_field(self):
        value = snapshot()
        value["text"] = "x"
        self.assertInvalid(value, "$.text: not allowed")
        for path, at in (([], "$.members[0].text"), (["rows", 0], "$.members[0].rows[0].text"), (["api", 0], "$.members[0].api[0].text")):
            value = snapshot()
            target = value["members"][0]
            for key in path:
                target = target[key]
            target["text"] = "The system shall ..."
            self.assertInvalid(value, f"{at}: not allowed")

    def test_a_read_member_carries_its_full_commit(self):
        value = snapshot()
        del value["members"][0]["commit"]
        self.assertInvalid(value, "$.members[0]: commit is missing")
        for commit in (SHA1[:7], SHA1.upper(), SHA1 + "\n", SHA1 + "0"):
            self.assertInvalid(snapshot(members=[member(commit=commit)]), "$.members[0].commit: ")
        self.assertValid(snapshot(members=[member(commit=SHA256)]))

    def test_an_unknown_kind_or_normalized_status_fails(self):
        value = snapshot()
        value["members"][0]["api"][0]["kind"] = "endpoint"
        self.assertInvalid(value, "$.members[0].api[0].kind: 'endpoint' is not one of")
        value = snapshot()
        value["members"][0]["rows"][0]["normalized"] = "done"
        self.assertInvalid(value, "$.members[0].rows[0].normalized: 'done' is not one of")

    def test_an_unread_member_names_its_reason_and_has_an_unknown_level(self):
        value = unread_member()
        del value["stateReason"]
        self.assertInvalid(snapshot(members=[value]), "$.members[0]: stateReason is missing")
        self.assertInvalid(snapshot(members=[unread_member(level="L0")]), "$.members[0].level: not 'UNKNOWN'")
        self.assertInvalid(snapshot(members=[member(stateReason="read")]), "$.members[0].stateReason: not allowed")

    def test_an_unread_member_reports_nothing_as_read(self):
        row = {"id": "SYS-REQ-001", "status": "Verified", "normalized": "verified", "testIds": []}
        element = {"id": "cli.run", "kind": "cli", "reqIds": [], "testIds": [], "level": "L0"}
        for changes, at in (
            ({"tables": [{"path": "docs/requirements/rtm.csv", "format": "csv"}]}, "$.members[0].tables[0]: not allowed"),
            ({"rows": [row]}, "$.members[0].rows[0]: not allowed"),
            ({"api": [element]}, "$.members[0].api[0]: not allowed"),
            ({"distribution": {"L0": 1, "L1": 0, "L2": 0, "L3": 0, "L4": 0}}, "$.members[0].distribution: not "),
            ({"ci": {"state": "passed", "checkRuns": 3}}, "$.members[0].ci.state: not 'unknown'"),
            ({"ci": {"state": "unknown", "checkRuns": 4}}, "$.members[0].ci.checkRuns: not 0"),
            ({"alw": {"conclusion": "none"}}, "$.members[0].alw.conclusion: not 'unknown'"),
        ):
            self.assertInvalid(snapshot(members=[unread_member(**changes)]), at)
        self.assertValid(snapshot(members=[member(ci={"state": "unknown", "checkRuns": 0}, alw={"conclusion": "unknown"})]))
        self.assertValid(snapshot(members=[unread_member()]))

    def test_an_unread_member_with_a_resolved_commit_reports_that_commits_checks(self):
        resolved = {"commit": SHA256, "stateReason": "docs/requirements/rtm.csv is missing at this commit"}
        self.assertValid(snapshot(members=[unread_member(ci={"state": "passed", "checkRuns": 3}, alw={"conclusion": "success"}, **resolved)]))
        self.assertValid(snapshot(members=[unread_member(alw={"conclusion": "none"}, **resolved)]))
        self.assertInvalid(snapshot(members=[unread_member(rows=[member()["rows"][0]], **resolved)]), "$.members[0].rows[0]: not allowed")

    def test_an_unknown_level_names_its_reason_on_one_line(self):
        value = no_surface_member()
        del value["levelReason"]
        self.assertInvalid(snapshot(members=[value]), "$.members[0]: levelReason is missing")
        self.assertInvalid(snapshot(members=[member(levelReason="none")]), "$.members[0].levelReason: not allowed")
        self.assertInvalid(snapshot(members=[no_surface_member(levelReason="two\nlines")]), "$.members[0].levelReason: 'two")
        self.assertInvalid(snapshot(members=[unread_member(stateReason="two\u2028lines")]), "$.members[0].stateReason: ")

    def test_only_l4_is_labelled_audited(self):
        self.assertInvalid(snapshot(members=[member(level="L3", label="audited")]), "$.members[0].label: not 'heuristic'")
        self.assertInvalid(snapshot(members=[member(level="L4", label="heuristic")]), "$.members[0].label: not 'audited'")
        self.assertValid(snapshot(members=[member(level="L4", label="audited")]))

    def test_a_public_snapshot_holds_no_private_member(self):
        self.assertInvalid(snapshot(members=[member(), private_member()]), "$.members[1].visibility: not 'public'")
        self.assertValid(snapshot("local", [private_member()]))

    def test_a_private_member_names_no_api_element(self):
        named = private_member()
        named["api"][0]["name"] = "Run"
        self.assertInvalid(snapshot("local", [named]), "$.members[0].api[0].name: not allowed")
        named = member()
        named["api"][0]["name"] = "Run\u2029command"
        self.assertInvalid(snapshot(members=[named]), "$.members[0].api[0].name: ")

    def test_each_member_shows_the_alw_judge_conclusion_and_no_other_score(self):
        value = member()
        del value["alw"]
        self.assertInvalid(snapshot(members=[value]), "$.members[0]: alw is missing")
        self.assertInvalid(snapshot(members=[member(alw={"conclusion": "High"})]), "$.members[0].alw.conclusion: 'High' is not one of")
        self.assertInvalid(snapshot(members=[member(alw={"conclusion": "success", "score": 80})]), "$.members[0].alw.score: not allowed")
        self.assertInvalid(snapshot(members=[member(rsr={"overall": "High"})]), "$.members[0].rsr: not allowed")
        for conclusion in ("success", "failure", "action_required", "pending", "none"):
            self.assertValid(snapshot(members=[member(alw={"conclusion": conclusion})]))

    def test_built_at_is_utc_to_the_second(self):
        for built_at in (
            "2026-12-05T14:00:00+01:00",
            "2026-12-05 13:00:00Z",
            "2026-12-05T13:00Z",
            "2026-12-05T13:00:00Z\n",
            "2026-99-99T99:99:99Z",
            "2026-02-29T13:00:00Z",
            "2024-02-30T13:00:00Z",
            "2024-04-31T13:00:00Z",
            "1900-02-29T13:00:00Z",
            "2100-02-29T13:00:00Z",
            "2024-13-01T13:00:00Z",
            "2024-01-01T24:00:00Z",
            "2024-01-01T23:60:00Z",
            "2024-01-01T23:59:60Z",
            "0000-01-01T00:00:00Z",
        ):
            value = snapshot()
            value["builtAt"] = built_at
            self.assertInvalid(value, "$.builtAt: ")
        for built_at in ("2024-02-29T23:59:59Z", "2000-02-29T13:00:00Z", "2400-02-29T13:00:00Z"):
            value = snapshot()
            value["builtAt"] = built_at
            self.assertValid(value)

    def test_a_written_status_preserves_tabs(self):
        value = snapshot()
        value["members"][0]["rows"][0]["status"] = "Implemented\t"
        self.assertValid(value)

    def test_status_rejects_line_breaks_and_carriage_returns(self):
        for status in (
            "Implemented\n",
            "Imple\nmented",
            "Implemented\r",
            "Implemented\u0085",
            "Imple\u2028mented",
            "Implemented\u2029",
        ):
            value = snapshot()
            value["members"][0]["rows"][0]["status"] = status
            self.assertInvalid(value, "$.members[0].rows[0].status: ")

    def test_counts_are_non_negative_integers(self):
        for count in (True, -1, 1.5, "1", -1.0):
            value = snapshot()
            value["members"][0]["distribution"]["L0"] = count
            self.assertInvalid(value, "$.members[0].distribution.L0: ")
        value = snapshot()
        value["members"][0]["distribution"]["L0"] = 1.0
        self.assertValid(value)

    def test_ids_hold_no_separator_and_repeat_nothing(self):
        value = snapshot()
        value["members"][0]["rows"][1]["testIds"] = ["T-118;T-119"]
        self.assertInvalid(value, "$.members[0].rows[1].testIds[0]: 'T-118;T-119' does not match")
        value = snapshot()
        value["members"][0]["api"][0]["reqIds"] = ["LBA-REQ-001", "LBA-REQ-001"]
        self.assertInvalid(value, "$.members[0].api[0].reqIds[1]: repeats an item")


def normalize(scale, written):
    wanted = written.strip().casefold()
    for normalized, values in scale["scale"].items():
        if wanted in {v.casefold() for v in values}:
            return normalized
    return scale["fallback"]


class StatusScale(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scale = load("status-scale.json")

    def test_the_scale_is_the_table_of_sys_req_068(self):
        row = next(line for line in SYRS.read_text(encoding="utf-8").splitlines() if line.startswith("| SYS-REQ-068 |"))
        stated = {
            normalized: re.split(r", | and ", values)
            for normalized, values in re.findall(r"`(\w+)` for ([^;`]+?)[;.]", row)
            if normalized != "other"
        }
        self.assertEqual(self.scale["schema"], "ecosystem-requirements-status-scale@1")
        self.assertEqual(self.scale["scale"], stated)
        self.assertEqual(self.scale["fallback"], "other")

    def test_written_statuses_map_ignoring_case_and_surrounding_spaces(self):
        cases = {
            "Verified": "verified", " proven ": "verified", "PARTIAL": "partial", "Implemented\t": "partial",
            "specified": "specified", "Planned": "specified", "proposed": "specified", " DRAFT": "specified",
            "Done": "other", "": "other", "Superseded": "other", "Pro ven": "other", "Verified-ish": "other",
        }
        for written, normalized in cases.items():
            self.assertEqual(normalize(self.scale, written), normalized, repr(written))

    def test_no_written_status_has_two_normalized_statuses(self):
        values = [v.casefold() for vs in self.scale["scale"].values() for v in vs]
        self.assertEqual(len(values), len(set(values)))
        self.assertNotIn(self.scale["fallback"], self.scale["scale"])


class Sources(unittest.TestCase):
    def test_the_public_first_wave_is_listed_with_its_status_tables(self):
        sources = load("sources.json")
        validator = Validator(load("ecosystem-requirements.schema.json"))
        self.assertEqual(sources["schema"], "ecosystem-requirements-sources@1")
        self.assertEqual(
            [m["repository"] for m in sources["members"]],
            ["svelderrainruiz/ecosystem", "svelderrainruiz/labview-benchmark-actor", "labview-benchmark-actor-plugins/diadem-reviewer-station"],
        )
        for entry in sources["members"]:
            self.assertEqual(set(entry), {"repository", "visibility", "tables"})
            self.assertEqual(entry["visibility"], "public")
            self.assertEqual(validator.errors({"$ref": "#/$defs/repository"}, entry["repository"]), [])
            self.assertTrue(entry["tables"])
            for table in entry["tables"]:
                self.assertEqual(set(table), {"path", "format", "columns"})
                self.assertEqual(validator.errors({"$ref": "#/$defs/table"}, {k: table[k] for k in ("path", "format")}), [])
                self.assertEqual(set(table["columns"]), {"id", "status", "testIds"})
                self.assertTrue(all(isinstance(c, str) and c for c in table["columns"].values()))

    def test_this_repositorys_listed_table_has_the_named_columns(self):
        entry = load("sources.json")["members"][0]
        for table in entry["tables"]:
            text = (ROOT / table["path"]).read_text(encoding="utf-8")
            header = next(line for line in text.splitlines() if line.startswith(f"| {table['columns']['id']} |"))
            cells = [c.strip() for c in header.strip().strip("|").split("|")]
            self.assertLessEqual(set(table["columns"].values()), set(cells))


if __name__ == "__main__":
    unittest.main()
