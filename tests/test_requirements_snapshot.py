import copy
import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_requirements_schema import Validator, load
from tools.requirements_snapshot import (
    ROOT, SURFACE, PublicGitHub, ReadError, SnapshotError, api_surface, build_member,
    build_snapshot, check_summary, main, requirements, source_members, status_map,
)

SHA = "1" * 40
BUILDER = "b" * 40
NOW = "2026-01-01T00:00:00Z"
TOKEN = "ghs_fixtureTokenThatMustNeverBeShown0123"
TABLE = {"path": "docs/requirements.csv", "format": "csv",
         "columns": {"id": "ReqID", "status": "Status", "testIds": "TestID"}}
REQUIREMENTS = "ReqID,Statement,Status,TestID\nDEMO-REQ-1,Not exported,Proven,T-1\nDEMO-REQ-2,Not exported,Planned,\nDEMO-REQ-3,Not exported,Implemented,T-3\nDEMO-REQ-4,Not exported,Retired,\n"
API_HEADER = "ApiID,Kind,Name,ReqIDs,TestIDs\n"
SURFACES = {
    "L0": API_HEADER + "command.zero,command,Public zero,DEMO-REQ-404,\n",
    "L1": API_HEADER + "command.one,command,Public one,DEMO-REQ-2,\n",
    "L2": API_HEADER + "command.two,command,Public two,DEMO-REQ-3,T-3\n",
    "L3": API_HEADER + "command.three,command,Public three,DEMO-REQ-1,T-1\n",
}


def sources(*names):
    return {"schema": "ecosystem-requirements-sources@1", "members": [
        {"repository": f"fixture/{name}", "visibility": "public", "tables": [copy.deepcopy(TABLE)],
         "commit": "this is deliberately not the snapshot commit"} for name in names
    ]}


def check(name="unit", conclusion="success", status="completed", id=1):
    return {"id": id, "name": name, "status": status, "conclusion": conclusion}


class StubGitHub:
    def __init__(self):
        self.calls = []
        self.surface = dict(SURFACES)
        self.check_runs = [check()]
        self.private = False
        self.metadata_error = False
        self.table_error = False

    def repository(self, repository):
        self.calls.append(("metadata", repository))
        if self.metadata_error:
            raise ReadError("default branch could not be read")
        return {"private": self.private, "visibility": "private" if self.private else "public",
                "full_name": repository, "default_branch": "default-branch-from-github"}

    def commit(self, repository, branch):
        self.calls.append(("commit", repository, branch))
        return SHA

    def text(self, repository, path, commit):
        self.calls.append(("text", repository, path, commit))
        if path == TABLE["path"]:
            if self.table_error:
                raise ReadError("requirements file not readable")
            return REQUIREMENTS
        if path != SURFACE:
            raise AssertionError("unexpected file read")
        name = repository.split("/")[1]
        if name not in self.surface:
            raise ReadError("no API surface at this commit")
        return self.surface[name]

    def checks(self, repository, commit):
        self.calls.append(("checks", repository, commit))
        if isinstance(self.check_runs, Exception):
            raise self.check_runs
        return self.check_runs


class RequirementsSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.scale = load("status-scale.json")
        self.validator = Validator(load("ecosystem-requirements.schema.json"))

    def snapshot(self, names, client=None):
        client = client or StubGitHub()
        value = build_snapshot(sources(*names), self.scale, client, BUILDER, NOW)
        self.assertEqual(self.validator.errors(self.validator.root, value), [])
        return value

    def test_levels_default_branch_pins_and_reviewed_fixture_snapshot(self):
        client = StubGitHub()
        client.surface["mixed"] = API_HEADER + "".join(value.split("\n", 1)[1] for value in SURFACES.values())
        value = self.snapshot(["L0", "L1", "L2", "L3", "mixed", "missing"], client)
        self.assertEqual([m["level"] for m in value["members"]], ["L0", "L1", "L2", "L3", "L0", "UNKNOWN"])
        self.assertEqual(value["members"][4]["distribution"], {"L0": 1, "L1": 1, "L2": 1, "L3": 1, "L4": 0})
        self.assertEqual(value["members"][5]["state"], "read")
        self.assertNotIn("Not exported", json.dumps(value))
        self.assertEqual(value["members"][0]["rows"][-1]["normalized"], "other")
        self.assertEqual(value["members"][0]["rows"][-1]["status"], "Retired")
        for member in value["members"]:
            self.assertEqual(member["commit"], SHA)
            self.assertEqual(member["label"], "heuristic")
            self.assertEqual(member["distribution"]["L4"], 0)
        for call in client.calls:
            if call[0] == "commit":
                self.assertEqual(call[-1], "default-branch-from-github")
            if call[0] in {"text", "checks"}:
                self.assertEqual(call[-1], SHA)
        value["builtAt"] = "<now>"
        actual = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        approved = ROOT / "tests" / "approvals" / "snapshot-fixtures.approved.json"
        received = approved.with_name("snapshot-fixtures.received.json")
        expected = approved.read_text(encoding="utf-8") if approved.exists() else ""
        if actual != expected:
            received.parent.mkdir(parents=True, exist_ok=True)
            received.write_text(actual, encoding="utf-8", newline="\n")
            before, after = expected.splitlines(), actual.splitlines()
            first = next((i for i in range(max(len(before), len(after)))
                          if (before[i:i + 1] != after[i:i + 1])), 0)
            self.fail(f"snapshot fixtures: first difference at line {first + 1}; review the received file")
        received.unlink(missing_ok=True)

    def test_a_sha256_repository_keeps_its_64_hex_commit(self):
        sha256 = "89abcdef01234567" * 4
        client = StubGitHub()
        client.commit = lambda repository, branch: sha256 if repository.endswith("/L1") else SHA
        value = build_snapshot(sources("L0", "L1"), self.scale, client, sha256, NOW)
        self.assertEqual(self.validator.errors(self.validator.root, value), [])
        self.assertEqual([m["commit"] for m in value["members"]], [SHA, sha256])
        self.assertEqual(value["builder"]["commit"], sha256)
        self.assertIn(("checks", "fixture/L1", sha256), client.calls)
        with self.assertRaises(ValueError):
            build_snapshot(sources("L0"), self.scale, client, sha256[:63], NOW)

    def test_missing_and_pending_ci_cannot_promote_tested_claims(self):
        for runs, expected_ci, expected_level in [
            ([], "none", "L1"), ([check(status="in_progress", conclusion=None)], "pending", "L1"),
            ([check(conclusion="failure")], "failed", "L1"),
            ([check(conclusion="neutral"), check(name="optional", conclusion="skipped", id=2)], "passed", "L3"),
        ]:
            with self.subTest(runs=runs):
                client = StubGitHub()
                client.check_runs = runs
                member = self.snapshot(["L3"], client)["members"][0]
                self.assertEqual(member["ci"]["state"], expected_ci)
                self.assertEqual(member["level"], expected_level)
        client = StubGitHub()
        client.check_runs = ReadError("check evidence unavailable")
        error_output = io.StringIO()
        with redirect_stderr(error_output):
            member = self.snapshot(["L3"], client)["members"][0]
        self.assertEqual(member["ci"], {"state": "unknown", "checkRuns": 0})
        self.assertEqual(member["level"], "L1")
        self.assertIn("check evidence unavailable", error_output.getvalue())

    def test_alw_is_separate_but_its_check_counts_in_ci_and_cannot_grant_l4(self):
        client = StubGitHub()
        client.check_runs = [check(), check("alw-judge", "failure", id=2)]
        member = self.snapshot(["L3"], client)["members"][0]
        self.assertEqual(member["alw"], {"conclusion": "failure"})
        self.assertEqual(member["ci"], {"state": "failed", "checkRuns": 2})
        self.assertEqual(member["level"], "L1")
        client.check_runs = [check(), check("alw-judge", "success", id=3)]
        member = self.snapshot(["L3"], client)["members"][0]
        self.assertEqual(member["alw"], {"conclusion": "success"})
        self.assertEqual(member["level"], "L3")
        client.check_runs = [check("alw-judge")]
        member = self.snapshot(["L3"], client)["members"][0]
        self.assertEqual(member["ci"], {"state": "passed", "checkRuns": 1})
        self.assertEqual(member["level"], "L3")

    def test_unreadable_requirements_and_metadata_are_explicitly_unknown(self):
        for failure in ("table_error", "metadata_error"):
            client = StubGitHub()
            setattr(client, failure, True)
            member = self.snapshot(["L3"], client)["members"][0]
            self.assertEqual((member["state"], member["level"]), ("unknown", "UNKNOWN"))
            self.assertTrue(member["stateReason"])
            self.assertEqual(member["rows"], [])
            self.assertEqual("commit" in member, failure == "table_error")

    def test_empty_malformed_and_untraced_surfaces_are_not_promoted(self):
        for content in (API_HEADER, "wrong,header\n", API_HEADER + 'command.bad,command,Bad,DEMO-REQ-1,"T-1'):
            with self.subTest(content=content):
                client = StubGitHub()
                client.surface["L3"] = content
                member = self.snapshot(["L3"], client)["members"][0]
                self.assertEqual((member["state"], member["level"]), ("read", "UNKNOWN"))
                self.assertTrue(member["levelReason"])
        client = StubGitHub()
        client.surface["L0"] = API_HEADER + "command.untraced,command,Untraced,,\n"
        self.assertEqual(self.snapshot(["L0"], client)["members"][0]["level"], "L0")

    def test_unlisted_and_private_members_are_refused_before_file_reads(self):
        client = StubGitHub()
        with self.assertRaisesRegex(SnapshotError, "not in"):
            build_member("fixture/unlisted", source_members(sources("L3")), client, status_map(self.scale))
        self.assertEqual(client.calls, [])
        client.private = True
        with self.assertRaisesRegex(SnapshotError, "non-public"):
            self.snapshot(["L3"], client)
        self.assertEqual(client.calls, [("metadata", "fixture/L3")])
        declared = sources("L3")
        declared["members"][0]["visibility"] = "private"
        with self.assertRaisesRegex(SnapshotError, "public"):
            build_snapshot(declared, self.scale, client, BUILDER, NOW)

    def test_statuses_and_declared_columns_preserve_only_required_metadata(self):
        table = {**TABLE, "columns": {"id": "ID", "status": "Written", "testIds": "Tests"}}
        parsed = requirements('ID,Written,Tests\nDEMO-REQ-1,"  pRoVeN  ","T-1;T-2"\nDEMO-REQ-2,Retired,\n',
                              table, status_map(self.scale))
        self.assertEqual(parsed, [
            {"id": "DEMO-REQ-1", "status": "  pRoVeN  ", "normalized": "verified", "testIds": ["T-1", "T-2"]},
            {"id": "DEMO-REQ-2", "status": "Retired", "normalized": "other", "testIds": []},
        ])
        markdown = "| ID | Statement | Status | TestID |\n|---|---|---|---|\n| DEMO-REQ-3 | Never export \\| this | Implemented | `T-3` |\n"
        rows = requirements(markdown, {"format": "markdown", "columns": {"id": "ID", "status": "Status", "testIds": "TestID"}},
                            status_map(self.scale))
        self.assertEqual(rows, [{"id": "DEMO-REQ-3", "status": "Implemented", "normalized": "partial", "testIds": ["T-3"]}])
        with self.assertRaisesRegex(SnapshotError, "duplicate"):
            api_surface(API_HEADER + "same,cli,First,,\nsame,cli,Second,,\n")

    def test_transport_is_anonymous_get_only_and_pages_all_checks(self):
        client = PublicGitHub({"fixture/L3"})
        with patch.dict(os.environ), patch("tools.requirements_snapshot.urllib.request.urlopen",
                                           return_value=io.BytesIO(b'{"public":true}')) as opened:
            os.environ.pop("GITHUB_TOKEN", None)
            self.assertEqual(client.get("fixture/L3"), {"public": True})
        request = opened.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.data)
        self.assertIsNone(request.get_header("Authorization"))
        with patch.object(client, "get", side_effect=[
            {"total_count": 101, "check_runs": [check(id=i) for i in range(100)]},
            {"total_count": 101, "check_runs": [check(id=100)]},
        ]) as getter:
            self.assertEqual(check_summary(client.checks("fixture/L3", SHA))[0]["checkRuns"], 101)
        self.assertTrue(getter.call_args_list[1].args[1].endswith("page=2"))
        with patch("tools.requirements_snapshot.urllib.request.urlopen") as opened:
            with self.assertRaisesRegex(SnapshotError, "not in"):
                client.get("fixture/unlisted")
            opened.assert_not_called()

    def test_transport_sends_github_token_as_bearer_only_when_it_is_set(self):
        for environment, expected in [({"GITHUB_TOKEN": TOKEN}, f"Bearer {TOKEN}"), ({"GITHUB_TOKEN": ""}, None),
                                      ({}, None)]:
            with self.subTest(environment=environment):
                with patch.dict(os.environ, environment), patch(
                        "tools.requirements_snapshot.urllib.request.urlopen", return_value=io.BytesIO(b"{}")) as opened:
                    if not environment:
                        os.environ.pop("GITHUB_TOKEN", None)
                    PublicGitHub({"fixture/L3"}).get("fixture/L3")
                    with self.assertRaisesRegex(SnapshotError, "not in"):
                        PublicGitHub({"fixture/L3"}).get("fixture/unlisted")
                self.assertEqual(opened.call_count, 1)
                request = opened.call_args.args[0]
                self.assertEqual(request.get_method(), "GET")
                self.assertIsNone(request.data)
                self.assertEqual(request.get_header("Authorization"), expected)
                self.assertNotIn("Authorization", request.headers, "a redirect must not carry the token")

    def test_a_malformed_token_is_refused_before_any_request_and_is_never_shown(self):
        malformed = "requirements snapshot refused: GITHUB_TOKEN is malformed (it must be visible ASCII with no whitespace); nothing was fetched\n"
        for token in (TOKEN + "\n", TOKEN[:8] + " " + TOKEN[8:], TOKEN[:8] + "\u00e9" + TOKEN[8:]):
            with self.subTest(token=token), tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "ecosystem-requirements.json"
                stdout, stderr = io.StringIO(), io.StringIO()
                with patch.dict(os.environ, {"GITHUB_TOKEN": token}), redirect_stdout(stdout), redirect_stderr(stderr), \
                        patch("tools.requirements_snapshot.urllib.request.urlopen") as opened:
                    self.assertEqual(main(["--out", str(out)]), 1)
                    with self.assertRaises(SnapshotError) as refused:
                        PublicGitHub({"fixture/L3"}).get("fixture/L3")
                opened.assert_not_called()
                self.assertFalse(out.exists())
                self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", malformed))
                for text in (stdout.getvalue(), stderr.getvalue(), str(refused.exception)):
                    self.assertNotIn(TOKEN[8:], text)

    def test_token_never_reaches_output_errors_or_the_snapshot(self):
        seen = []

        def urlopen(request, timeout):
            seen.append(request.get_header("Authorization"))
            path = urllib.parse.urlsplit(request.full_url).path
            repository = "/".join(path.split("/")[2:4])
            if path == f"/repos/{repository}":
                return io.BytesIO(json.dumps({"private": False, "visibility": "public", "full_name": repository,
                                              "default_branch": "main"}).encode())
            if path.endswith("/commits/main"):
                return io.BytesIO(json.dumps({"sha": SHA}).encode())
            if repository == "svelderrainruiz/ecosystem":
                raise urllib.error.URLError(f"proxy refused {TOKEN}")
            raise urllib.error.HTTPError(request.full_url, 401, f"Bad credentials {TOKEN}", {},
                                         io.BytesIO(TOKEN.encode()))

        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "ecosystem-requirements.json"
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, {"GITHUB_TOKEN": TOKEN}), redirect_stdout(stdout), redirect_stderr(stderr), \
                    patch("tools.requirements_snapshot.urllib.request.urlopen", side_effect=urlopen):
                self.assertEqual(main(["--out", str(out)]), 0)
            written = out.read_text(encoding="utf-8")
        self.assertTrue(seen)
        self.assertEqual(set(seen), {f"Bearer {TOKEN}"})
        members = json.loads(written)["members"]
        self.assertEqual([member["state"] for member in members], ["unknown"] * 3)
        self.assertEqual({member["stateReason"] for member in members},
                         {"GitHub read could not complete", "GitHub read failed with HTTP 401"})
        self.assertIn("3 with unknown data", stdout.getvalue())
        for text in (stdout.getvalue(), stderr.getvalue(), written):
            self.assertNotIn(TOKEN, text)

    def test_successful_reruns_do_not_hide_earlier_failed_checks(self):
        transport = PublicGitHub({"fixture/L3"})
        runs = [check(conclusion="failure", id=1), check(id=2),
                check("alw-judge", "failure", id=3), check("alw-judge", id=4)]

        def response(repository, suffix):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(suffix).query)
            visible = runs if query.get("filter") == ["all"] else runs[1::2]
            return {"total_count": len(visible), "check_runs": visible}

        client = StubGitHub()
        client.checks = transport.checks
        with patch.object(transport, "get", side_effect=response):
            member = self.snapshot(["L3"], client)["members"][0]
        self.assertEqual(member["ci"], {"state": "failed", "checkRuns": 4})
        self.assertEqual(member["level"], "L1")
        self.assertEqual(member["alw"], {"conclusion": "success"})

    def test_markdown_boundary_pipes_are_optional_and_do_not_drop_following_rows(self):
        table = {"format": "markdown", "columns": {"id": "ID", "status": "Status", "testIds": "TestID"}}
        for left, right in [("|", "|"), ("|", ""), ("", "|"), ("", "")]:
            with self.subTest(left=left, right=right):
                markdown = (
                    f"{left} ID | Statement | Status | TestID {right}\n"
                    f"{left} --- | --- | --- | --- {right}\n"
                    f"{left} DEMO-REQ-1 | Escaped \\| pipe | Proven | T-1\n"
                    "| DEMO-REQ-2 | Another row | Planned | - |\n"
                    "DEMO-REQ-3 | Final row | Implemented | T-3\n"
                    f"{left} DEMO-REQ-4 | Omitted trailing test cell | Planned {right}\n"
                )
                rows = requirements(markdown, table, status_map(self.scale))
                self.assertEqual([row["id"] for row in rows], ["DEMO-REQ-1", "DEMO-REQ-2", "DEMO-REQ-3", "DEMO-REQ-4"])
                self.assertEqual([row["testIds"] for row in rows], [["T-1"], [], ["T-3"], []])
        self.assertEqual(
            requirements("| ID | Status | TestID |\n| --- | --- | --- |\n| DEMO-REQ-1 |\n", table, status_map(self.scale)),
            [{"id": "DEMO-REQ-1", "status": "", "normalized": "other", "testIds": []}],
        )

    def test_bare_single_cell_rows_survive_until_a_markdown_block_boundary(self):
        table = {"format": "markdown", "columns": {"id": "ID", "status": "Status", "testIds": "TestID"}}
        markdown = "| ID | Status | TestID |\n| --- | --- | --- |\nDEMO-REQ-1\n| DEMO-REQ-2 | Planned | T-2 |\n"
        for boundary in ["", "# Following section", "> Quote", "- List item", "```text", "---", "<div>"]:
            with self.subTest(boundary=boundary):
                rows = requirements(markdown + boundary + "\nNot a requirement\n", table, status_map(self.scale))
                self.assertEqual(rows, [
                    {"id": "DEMO-REQ-1", "status": "", "normalized": "other", "testIds": []},
                    {"id": "DEMO-REQ-2", "status": "Planned", "normalized": "specified", "testIds": ["T-2"]},
                ])

    def test_non_table_examples_cannot_supply_or_duplicate_requirement_evidence(self):
        example = "| ReqID | Status | TestID |\n| --- | --- | --- |\n| DEMO-REQ-1 | Proven | T-1 |\n"
        examples = [
            f"{opening}\n{example}{closing}\n"
            for opening, closing in [("```markdown", "```"), ("~~~markdown", "~~~~"),
                                     ("   ````text", "   ````")]
        ] + [
            "".join(indent + line + "\n" for line in example.splitlines())
            for indent in ["    ", "\t", "   \t"]
        ] + [
            example.replace("| --- | --- | --- |\n", delimiter)
            for delimiter in ["", "\n| --- | --- | --- |\n", "| --- | --- |\n",
                              "| --- | --- | --- | --- |\n", "| --- | invalid | --- |\n",
                              "    | --- | --- | --- |\n"]
        ] + [
            f"{opening}\n\n{example}\n{closing}\n"
            for opening, closing in [("<!--", "-->"), ("<pre>", "</pre>"), ("<SCRIPT>", "</SCRIPT>"),
                                     ("<style>", "</style>"), ("<?instruction", "?>"),
                                     ("<!DECLARATION", ">"), ("<![CDATA[", "]]>")]
        ] + [
            f"{opening}\n{example}{closing}\n"
            for opening, closing in [("<div>", "</div>"), ('<custom title="a > b">', "</custom>")]
        ]
        for non_table in examples:
            for actual_id, level in [("DEMO-REQ-1", "L1"), ("DEMO-REQ-2", "L0")]:
                with self.subTest(non_table=non_table, actual_id=actual_id):
                    client = StubGitHub()
                    original_text = client.text
                    actual = example.replace("DEMO-REQ-1", actual_id).replace("Proven | T-1", "Planned | -")
                    text = non_table + "\n" + actual
                    declaration = sources("L3")
                    declaration["members"][0]["tables"][0]["format"] = "markdown"
                    with patch.object(client, "text", side_effect=lambda repo, path, commit:
                                      text if path == TABLE["path"] else original_text(repo, path, commit)):
                        member = build_snapshot(declaration, self.scale, client, BUILDER, NOW)["members"][0]
                    self.assertEqual(member["level"], level)
                    self.assertEqual([row["id"] for row in member["rows"]], [actual_id])
                    self.assertEqual(member["rows"][0]["testIds"], [])

    def test_markdown_delimiter_and_indentation_rules_preserve_real_table_rows(self):
        table = {"format": "markdown", "columns": {"id": "ID", "status": "Status", "testIds": "TestID"}}
        header = "| ID | Status | TestID |\n"
        row = "| DEMO-REQ-1 | Proven | T-1 |\n"
        for indent in ["", "   "]:
            for body_indent in ["", "    ", "\t"]:
                text = indent + header + indent + "| :- | -: | :-: |\n" + body_indent + row
                with self.subTest(indent=indent, body_indent=body_indent):
                    self.assertEqual(requirements(text, table, status_map(self.scale)), [
                        {"id": "DEMO-REQ-1", "status": "Proven", "normalized": "verified", "testIds": ["T-1"]},
                    ])
        for delimiter in ["", "\n|---|---|---|\n", "|---|---|\n", "|---|invalid|---|\n"]:
            with self.subTest(delimiter=delimiter):
                with self.assertRaisesRegex(SnapshotError, "no declared header"):
                    requirements(header + delimiter + row, table, status_map(self.scale))
        with self.assertRaisesRegex(SnapshotError, "invalid reqId"):
            requirements(header + "|---|---|---|\n" + row + "|---|---|---|\n", table, status_map(self.scale))
        text = "A paragraph\n<custom>\n" + header + "|---|---|---|\n" + row
        self.assertEqual(len(requirements(text, table, status_map(self.scale))), 1,
                         "a complete custom tag cannot interrupt a paragraph")

    def test_fences_require_matching_length_kind_and_bare_closing_line(self):
        table = {"format": "markdown", "columns": {"id": "ID", "status": "Status", "testIds": "TestID"}}
        example = "| ID | Status | TestID |\n| --- | --- | --- |\n| DEMO-REQ-1 | Proven | T-1 |\n"
        for false_close in ["```", "~~~~", "````not-a-close"]:
            with self.subTest(false_close=false_close):
                text = f"````markdown\n{false_close}\n{example}````\n\n{example}"
                self.assertEqual(len(requirements(text, table, status_map(self.scale))), 1)
        with self.assertRaisesRegex(SnapshotError, "no declared header"):
            requirements("```markdown\n" + example, table, status_map(self.scale))

    def test_transport_closes_http_error_responses_before_reporting_failure(self):
        response = io.BytesIO(b"not found")
        error = urllib.error.HTTPError("https://api.github.com/repos/fixture/L3", 404, "Not Found", {}, response)
        try:
            with patch("tools.requirements_snapshot.urllib.request.urlopen", side_effect=error):
                with self.assertRaisesRegex(ReadError, "HTTP 404"):
                    PublicGitHub({"fixture/L3"}).get("fixture/L3")
            self.assertTrue(response.closed)
        finally:
            error.close()

    def test_interrupted_http_response_is_unreadable_evidence_and_is_closed(self):
        class InterruptedResponse(io.BytesIO):
            def read(self, size=-1):
                raise http.client.IncompleteRead(b"{", 10)

        response = InterruptedResponse()
        with patch("tools.requirements_snapshot.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(ReadError, "could not complete"):
                PublicGitHub({"fixture/L3"}).get("fixture/L3")
        self.assertTrue(response.closed)

    def test_surface_lint_mode_checks_trace_ids_without_network_or_output_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            table, surface = root / "requirements.csv", root / "api.csv"
            table.write_text(REQUIREMENTS, encoding="utf-8")
            surface.write_text(SURFACES["L3"], encoding="utf-8")
            with patch("tools.requirements_snapshot.urllib.request.urlopen") as opened:
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(main(["--check-surface", str(surface), str(table)]), 0)
                surface.write_text(SURFACES["L0"], encoding="utf-8")
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(main(["--check-surface", str(surface), str(table)]), 1)
                opened.assert_not_called()
            self.assertEqual({p.name for p in root.iterdir()}, {"requirements.csv", "api.csv"})

    def test_surface_lint_mode_merges_every_table_by_id_and_refuses_an_id_that_two_tables_repeat(self):
        markdown = "| ID | Status | TestID |\n|---|---|---|\n| DEMO-SYS-1 | Verified | T-9 |\n"
        refused = "requirements snapshot refused: "
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rtm, syrs, surface = root / "rtm.csv", root / "syrs.md", root / "api.csv"
            rtm.write_text(REQUIREMENTS, encoding="utf-8")
            syrs.write_text(markdown, encoding="utf-8")

            def lint(text, *tables):
                surface.write_text(text, encoding="utf-8")
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    return main(["--check-surface", str(surface), *map(str, tables)]), out.getvalue()

            mixed = API_HEADER + "command.one,command,One,DEMO-REQ-1,T-1\ncommand.two,command,Two,DEMO-SYS-1,\n"
            self.assertEqual(lint(mixed, rtm, syrs), (0, "requirements surface: PASS (2 API elements)\n"))
            absent = (1, refused + "API surface traces a requirement absent from the table\n")
            self.assertEqual(lint(mixed, rtm), absent)
            self.assertEqual(lint(mixed, syrs), absent)
            self.assertEqual(lint(API_HEADER + "command.zero,command,Zero,DEMO-SYS-404,\n", rtm, syrs), absent)
            syrs.write_text(markdown + "| DEMO-REQ-1 | Verified | T-1 |\n", encoding="utf-8")
            self.assertEqual(lint(mixed, rtm, syrs), (1, refused + "requirements tables repeat a requirement ID\n"))
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as usage:
                main(["--check-surface", str(surface)])
            self.assertEqual(usage.exception.code, 2)

    def test_surface_lint_mode_refuses_a_surface_or_table_that_is_not_utf8_and_names_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            table, surface = root / "requirements.csv", root / "api.csv"
            for bad, content, offset in ((surface, b"A\xffB\n", 1), (table, b"A\xffB\n", 1),
                                         (surface, b"\xef\xbb\xbfA\xffB\n", 4), (surface, b"\xef", 0),
                                         (surface, b"\xef\xbb", 0), (table, b"\xef\xbb", 0)):
                table.write_text(REQUIREMENTS, encoding="utf-8")
                surface.write_text(SURFACES["L3"], encoding="utf-8")
                bad.write_bytes(content)
                with self.subTest(bad=bad.name, content=content):
                    run = subprocess.run([sys.executable, "-m", "tools.requirements_snapshot", "--check-surface",
                                          str(surface), str(table)], cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual((run.returncode, run.stdout), (1, ""))
                    self.assertEqual(run.stderr, f"requirements snapshot refused: {bad.name} is not UTF-8 text "
                                                 f"(byte 0x{content[offset]:02x} at offset {offset})\n")
            table.write_bytes(b"\xef\xbb\xbf" + REQUIREMENTS.replace("\n", "\r\n").encode())
            surface.write_text(SURFACES["L3"], encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["--check-surface", str(surface), str(table)]), 0)
            self.assertEqual(out.getvalue(), "requirements surface: PASS (1 API elements)\n")


if __name__ == "__main__":
    unittest.main()
