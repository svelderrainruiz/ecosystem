"""ecosystem-control#491: the concentrator's configuration, collectors, rendering and command line. Every outside call is a fake:
no gh, ssh, docker, network or stub executable is ever started."""
import base64
import contextlib
import json
import os
import re
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from concentrator import cli, collectors, config, masking, render

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "concentrator" / "concentrator.example.json"
NOW = datetime(2026, 12, 1, 15, 4, 5).astimezone()


class FakeRun:
    """Answers by the first rule whose needle is in the joined argv; records every call."""

    def __init__(self, *rules):
        self.rules = list(rules)
        self.calls = []

    def __call__(self, argv, timeout):
        self.calls.append((list(argv), timeout))
        joined = " ".join(argv)
        for needle, answer in self.rules:
            if needle in joined:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise AssertionError(f"unexpected command {argv}")


class FakeHttp:
    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, url, timeout, direct=False):
        self.calls.append((url, direct))
        answer = self.answers.get(url, collectors.ToolError(f"{url}: refused"))
        if isinstance(answer, Exception):
            raise answer
        return answer


def ok(data):
    return 0, json.dumps(data), ""


def gh_fail(message="HTTP 404: Not Found (https://api.github.com/x)"):
    return 1, "", f"gh: {message}\n"


def cfg(**over):
    c = json.loads(json.dumps(config.DEFAULTS))
    c.update(over)
    return c


MEMBER = {"data": {"repository": {"defaultBranchRef": {"name": "main"},
                                  "releases": {"nodes": [{"tagName": "v1.2.0", "isPrerelease": False, "isDraft": False}]},
                                  "pullRequests": {"totalCount": 2}, "issues": {"totalCount": 5}}}}
RUNS = {"workflow_runs": [{"conclusion": "failure", "name": "ci", "updated_at": "2026-12-01T13:00:00Z"}]}


class TestConfig(unittest.TestCase):
    def test_missing_file_gives_defaults_and_a_note(self):
        with tempfile.TemporaryDirectory() as d:
            c, note = config.load(Path(d) / "concentrator.json")
        self.assertEqual(c["serve_port"], 8765)
        self.assertEqual(c["display"], "full")
        self.assertIn("using defaults", note)

    def test_values_merge_over_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps({"serve_port": 9000, "billing": {"user": "someone"}}), encoding="utf-8")
            c, note = config.load(p)
        self.assertEqual((c["serve_port"], c["billing"]["user"], c["billing"]["included_credits"], note), (9000, "someone", 0, ""))

    def test_bad_port_and_bad_json_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            for text in ('{"serve_port": 80}', '{"serve_port": "8765"}', "[1]", "{not json", '{"owui_origins": "https://a"}',
                         '{"display": "demo"}', '{"persona_canonical": "yes"}', '{"persona_canonical": 1}'):
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(config.ConfigError):
                    config.load(p)

    def test_paths_are_absolute_and_follow_localappdata_and_the_override(self):
        self.assertEqual(config.config_path({"LOCALAPPDATA": "/la"}), Path(os.path.abspath("/la/Ecosystem/concentrator.json")))
        self.assertEqual(config.config_path({"LOCALAPPDATA": "/la", config.CONFIG_ENV: "/t/c.json"}), Path(os.path.abspath("/t/c.json")))
        self.assertEqual(config.config_path({config.CONFIG_ENV: os.path.join("custom", "c.json")}), Path.cwd() / "custom" / "c.json")
        self.assertEqual(config.status_dir(Path("/la/Ecosystem/concentrator.json")), Path("/la/Ecosystem/status"))
        self.assertEqual(config.server_state(Path("/la/Ecosystem/concentrator.json")), Path("/la/Ecosystem/status/server.json"))

    def test_concurrent_writers_never_share_a_staging_file(self):
        real, inner = os.replace, []

        def replace(src, dst):
            if not inner:
                inner.append(dst)
                collectors.write_files({"n": "inner"}, "inner", folder)
            real(src, dst)

        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            with patch.object(config.os, "replace", replace):
                collectors.write_files({"n": "outer"}, "outer", folder)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["status.html", "status.json"])
            self.assertEqual(json.loads((folder / "status.json").read_text(encoding="utf-8")), {"n": "outer"})
            self.assertEqual((folder / "status.html").read_text(encoding="utf-8"), "outer")

    def test_example_config_has_every_key_and_no_real_host(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        data = json.loads(text)
        self.assertLessEqual(set(config.DEFAULTS), set(data))
        hosts = re.findall(r"https?://([^/:\"]+)", text)
        self.assertTrue(hosts)
        for host in hosts:
            self.assertTrue(host.endswith(".example") or host == "127.0.0.1", host)
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text))
        self.assertNotIn("@", text)
        self.assertNotIn("\\", text)
        self.assertTrue(all(m.startswith("example-owner/") for m in data["members"]))
        config.load(EXAMPLE)


class TestMembers(unittest.TestCase):
    def test_success_reads_ci_release_and_counts(self):
        run = FakeRun(("graphql", ok(MEMBER)), ("actions/runs", ok(RUNS)))
        s = collectors.collect_members(cfg(members=["o/r"]), run)
        row = s["rows"][0]
        self.assertEqual((s["state"], row["state"], row["ci"], row["release"], row["prerelease"], row["open_prs"],
                          row["open_issues"]), ("ok", "ok", "failure", "v1.2.0", False, 2, 5))
        self.assertNotIn("Z", row["ci_at"])
        self.assertRegex(row["ci_at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        argv = run.calls[1][0]
        self.assertIn("repos/o/r/actions/runs?branch=main&status=completed&per_page=1", argv)
        self.assertEqual(argv[:2], ["gh", "api"])

    def test_the_newest_release_counts_even_as_a_pre_release(self):
        member = json.loads(json.dumps(MEMBER))
        member["data"]["repository"]["releases"]["nodes"] = [
            {"tagName": "v9.9.9", "isPrerelease": False, "isDraft": True},
            {"tagName": "concentrator-v0.1.0", "isPrerelease": True, "isDraft": False},
            {"tagName": "v0.1.0", "isPrerelease": False, "isDraft": False}]
        run = FakeRun(("graphql", ok(member)), ("actions/runs", ok(RUNS)))
        row = collectors.collect_members(cfg(members=["o/r"]), run)["rows"][0]
        self.assertEqual((row["release"], row["prerelease"]), ("concentrator-v0.1.0", True))
        query = next(a for a in run.calls[0][0] if a.startswith("query="))
        self.assertIn("releases(first:10,orderBy:{field:CREATED_AT,direction:DESC}){nodes{tagName isPrerelease isDraft}", query)
        self.assertNotIn("latestRelease", query)
        doc = sample_doc()
        doc["sections"]["members"]["rows"][0].update(release="concentrator-v0.1.0", prerelease=True)
        self.assertIn("<td>concentrator-v0.1.0 (pre-release)</td>", render.page(doc))
        member["data"]["repository"]["releases"]["nodes"] = []
        row = collectors.collect_members(cfg(members=["o/r"]), FakeRun(("graphql", ok(member)), ("actions/runs", ok(RUNS))))["rows"][0]
        self.assertEqual((row["release"], row["prerelease"]), ("none", False))

    def test_pages_of_drafts_are_read_until_a_published_release(self):
        def page(cursor, *tags, more=True):
            nodes = [{"tagName": t.lstrip("~"), "isPrerelease": False, "isDraft": t.startswith("~")} for t in tags]
            return {"nodes": nodes, "pageInfo": {"hasNextPage": more, "endCursor": cursor}}

        member = json.loads(json.dumps(MEMBER))
        member["data"]["repository"]["releases"] = page("c1", *["~d"] * 10)
        older = {"data": {"repository": {"releases": page("c2", "~d", "v0.9.0", "v0.8.0")}}}
        run = FakeRun(("after=c1", ok(older)), ("graphql", ok(member)), ("actions/runs", ok(RUNS)))
        row = collectors.collect_members(cfg(members=["o/r"]), run)["rows"][0]
        self.assertEqual((row["state"], row["release"], row["prerelease"], row["open_prs"]), ("ok", "v0.9.0", False, 2))
        argv = run.calls[1][0]
        self.assertTrue({"owner=o", "name=r", "after=c1"} <= set(argv))
        self.assertIn("releases(first:100,after:$after,orderBy:{field:CREATED_AT,direction:DESC})",
                      next(a for a in argv if a.startswith("query=")))

        older = {"data": {"repository": {"releases": page(None, "~d", more=False)}}}
        run = FakeRun(("after=c1", ok(older)), ("graphql", ok(member)), ("actions/runs", ok(RUNS)))
        row = collectors.collect_members(cfg(members=["o/r"]), run)["rows"][0]
        self.assertEqual(row["release"], "none")

        endless = {"data": {"repository": {"releases": page("c1", *["~d"] * 100)}}}
        run = FakeRun(("after=c1", ok(endless)), ("graphql", ok(member)), ("actions/runs", ok(RUNS)))
        row = collectors.collect_members(cfg(members=["o/r"]), run)["rows"][0]
        self.assertEqual((row["state"], row["release"]), ("ok", "unknown"))
        self.assertEqual(row["release_reason"], f"the newest {10 + 100 * collectors.RELEASE_PAGES} releases are all drafts")
        self.assertEqual(sum("after=c1" in c[0] for c in run.calls), collectors.RELEASE_PAGES)
        self.assertEqual(render.release_label(row), f"unknown: {row['release_reason']}")

        run = FakeRun(("after=c1", gh_fail("Something went wrong")), ("graphql", ok(member)), ("actions/runs", ok(RUNS)))
        row = collectors.collect_members(cfg(members=["o/r"]), run)["rows"][0]
        self.assertEqual((row["state"], row["release"], row["open_issues"]), ("ok", "unknown", 5))
        self.assertIn("Something went wrong", row["release_reason"])

    def test_gh_failure_is_unknown_with_a_reason(self):
        s = collectors.collect_members(cfg(members=["o/r", "not a repo"]), FakeRun(("graphql", gh_fail("Could not resolve"))))
        self.assertEqual([r["state"] for r in s["rows"]], ["unknown", "unknown"])
        self.assertIn("Could not resolve", s["rows"][0]["reason"])
        self.assertIn("owner/repo", s["rows"][1]["reason"])

    def test_graphql_error_and_failed_runs_call(self):
        s = collectors.collect_members(cfg(members=["o/r"]), FakeRun(("graphql", ok({"errors": [{"message": "no access"}]}))))
        self.assertEqual(s["rows"][0]["reason"], "no access")
        s = collectors.collect_members(cfg(members=["o/r"]), FakeRun(("graphql", ok(MEMBER)), ("actions", gh_fail())))
        self.assertEqual((s["rows"][0]["state"], s["rows"][0]["ci"]), ("ok", "unknown"))

    def test_no_members_is_unknown(self):
        self.assertEqual(collectors.collect_members(cfg(), FakeRun())["state"], "unknown")

    def test_gh_runs_with_the_operators_login_not_a_token(self):
        with patch.dict("os.environ", {"GH_TOKEN": "t", "GITHUB_TOKEN": "t"}):
            env = collectors.tool_env()
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertEqual(env["GH_PROMPT_DISABLED"], "1")


HANDOFF = """intro
| Time | Item | Status |
|---|---|---|
| 16:30 | x | On track |

| Stream | Owner | State | Next step |
|---|---|---|---|
| wei04 | Laptop | **Done** | Merged |
| [ecosystem](https://e) | Laptop | """ + "long " * 80 + """| next |
| a \\| b | o | ok | n |
"""


class TestHandoff(unittest.TestCase):
    def test_success_picks_the_stream_table_and_trims_the_state(self):
        run = FakeRun(("issues/comments/7", ok({"body": HANDOFF})))
        s = collectors.collect_handoff(cfg(handoff={"repo": "o/c", "issue": 372, "comment_id": 7, "first_column": "Stream"}), run)
        self.assertEqual(s["state"], "ok")
        self.assertEqual(s["columns"], ["Stream", "State"])
        self.assertEqual([r["item"] for r in s["rows"]], ["wei04", "ecosystem", "a | b"])
        self.assertEqual(s["rows"][0]["status"], "Done")
        self.assertLessEqual(len(s["rows"][1]["status"]), 200)
        self.assertTrue(s["rows"][1]["status"].endswith("\u2026"))
        self.assertEqual(s["source"], "o/c#372")

    def test_issue_body_when_no_comment(self):
        run = FakeRun(("repos/o/c/issues/372", ok({"body": HANDOFF})))
        s = collectors.collect_handoff(cfg(handoff={"repo": "o/c", "issue": 372, "comment_id": 0, "first_column": "Nope"}), run)
        self.assertEqual(s["rows"][0]["item"], "16:30")

    def test_failures_are_unknown(self):
        h = {"repo": "o/c", "issue": 372, "comment_id": 7}
        self.assertIn("404", collectors.collect_handoff(cfg(handoff=h), FakeRun(("comments", gh_fail())))["reason"])
        self.assertIn("no table", collectors.collect_handoff(cfg(handoff=h), FakeRun(("comments", ok({"body": "none"}))))["reason"])
        self.assertEqual(collectors.collect_handoff(cfg(), FakeRun())["state"], "unknown")
        bad = collectors.collect_handoff(cfg(handoff=h), FakeRun(("comments", (0, "not json", ""))))
        self.assertIn("not JSON", bad["reason"])


USAGE = {"usageItems": [
    {"product": "Copilot", "sku": "premium", "quantity": 120.5, "grossAmount": 4.82, "netAmount": 0.0},
    {"product": "copilot_agent", "sku": "x", "quantity": 10, "grossAmount": 0.4, "netAmount": 0.4},
    {"product": "Actions", "sku": "linux", "quantity": 999, "grossAmount": 9.0, "netAmount": 9.0},
]}


class TestBilling(unittest.TestCase):
    def test_success_sums_copilot_products_only(self):
        run = FakeRun(("billing/usage", ok(USAGE)))
        s = collectors.collect_billing(cfg(billing={"user": "someone", "included_credits": 300}), run, NOW)
        self.assertEqual((s["state"], s["items"], s["credits"], s["gross"], s["net"], s["credits_left"], s["period"]),
                         ("ok", 2, 130.5, 5.22, 0.4, 169.5, "2026-12"))
        self.assertEqual(run.calls[0][0], ["gh", "api", "/users/someone/settings/billing/usage?year=2026&month=12"])

    def test_failures_are_unknown(self):
        self.assertIn("not set", collectors.collect_billing(cfg(), FakeRun(), NOW)["reason"])
        b = {"user": "someone", "included_credits": 1}
        self.assertIn("403", collectors.collect_billing(cfg(billing=b), FakeRun(("billing", gh_fail("HTTP 403"))), NOW)["reason"])
        self.assertIn("usageItems", collectors.collect_billing(cfg(billing=b), FakeRun(("billing", ok({}))), NOW)["reason"])


REMOTE = """@@owui
active
@@pg
postgresql.service loaded active exited PostgreSQL RDBMS
postgresql@16-main.service loaded active running PostgreSQL Cluster 16-main
@@ollama
{"version":"0.12.3"}
@@df
Filesystem      Size  Used Avail Use% Mounted on
/dev/nvme0n1p2  1.8T  700G  1.1T  40% /
"""
WS = {"workstation_ssh_alias": "ws", "workstation_owui_url": "http://workstation.example:8080"}


class TestWorkstation(unittest.TestCase):
    def test_success_parses_every_read_only_fact(self):
        run = FakeRun(("ssh", (0, REMOTE, "")))
        http = FakeHttp({"http://workstation.example:8080/api/version": (200, b'{"version":"0.13.4"}')})
        s = collectors.collect_workstation(cfg(**WS), run, http)
        self.assertEqual((s["state"], s["owui_unit"], s["ollama"], s["disk_root"]["use"], s["owui_http"]["version"]),
                         ("ok", {"state": "ok", "status": "active"}, {"state": "ok", "version": "0.12.3"}, "40%", "0.13.4"))
        self.assertEqual([(p["state"], p["active"]) for p in s["postgres"]], [("ok", "active"), ("ok", "active")])
        self.assertEqual(s["disk_root"], {"state": "ok", "size": "1.8T", "used": "700G", "avail": "1.1T", "use": "40%"})
        argv = run.calls[0][0]
        self.assertEqual(argv[:6], ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "ws"])
        self.assertEqual(http.calls, [("http://workstation.example:8080/api/version", True)])

    def test_the_remote_command_only_reads(self):
        script = collectors.remote_script("open-webui.service", 11434)
        self.assertNotIn("55432", script)
        for word in ("restart", "start ", "stop", "enable", "disable", "rm ", ">", "psql", "tee", "kill", "sudo", "-X POST"):
            self.assertNotIn(word, script.replace("is-active", ""))
        self.assertIn("systemctl is-active open-webui.service", script)
        self.assertIn("curl -s --max-time 5 http://127.0.0.1:11434/api/version || echo curl exit $?", script)
        self.assertIn("df -h /", script)

    def test_an_unanswered_ollama_and_disk_are_unknown_with_a_reason(self):
        cases = [("curl exit 7", "Ollama at 127.0.0.1:11435 on the workstation did not answer (curl exit 7: nothing answers on that port)"),
                 ("curl exit 99", "Ollama at 127.0.0.1:11435 on the workstation did not answer (curl exit 99)"),
                 ("404 page not found", "Ollama at 127.0.0.1:11435 on the workstation did not answer with JSON: 404 page not found"),
                 ("{}", "Ollama at 127.0.0.1:11435 on the workstation gave no version")]
        for answer, reason in cases:
            remote = f"@@owui\n@@pg\n@@ollama\n{answer}\n@@df\n"
            s = collectors.collect_workstation(cfg(**WS, workstation_ollama_port=11435), FakeRun(("ssh", (0, remote, ""))), FakeHttp({}))
            self.assertEqual((s["state"], s["ollama"]), ("ok", {"state": "unknown", "reason": reason}))
        self.assertEqual(s["disk_root"], {"state": "unknown", "reason": "df -h / printed no usable line"})
        self.assertEqual(s["owui_unit"], {"state": "unknown", "reason": "no answer from systemctl is-active"})
        s = collectors.collect_workstation(cfg(**WS), FakeRun(("ssh", (0, "@@owui\nactive\n", ""))), FakeHttp({}))
        self.assertEqual(s["ollama"]["reason"], "the workstation's answer has no Ollama part")
        self.assertIn("ollama unknown (the workstation's answer has no Ollama part)", render.summary(s, "workstation"))

    def test_an_inactive_unit_and_a_missing_postgresql_are_unknown_with_a_reason(self):
        remote = ("@@owui\ninactive\n@@pg\npostgresql.service loaded active exited PostgreSQL RDBMS\n"
                  "postgresql@16-main.service loaded failed failed PostgreSQL Cluster 16-main\n@@ollama\n{\"version\":\"0.12.3\"}\n@@df\n")
        s = collectors.collect_workstation(cfg(**WS), FakeRun(("ssh", (0, remote, ""))), FakeHttp({}))
        self.assertEqual(s["owui_unit"], {"state": "unknown", "reason": "systemctl is-active printed inactive, not active",
                                          "status": "inactive"})
        self.assertEqual(s["postgres"], [{"state": "ok", "unit": "postgresql.service", "active": "active"},
                                         {"state": "unknown", "reason": "postgresql@16-main.service is failed, not active",
                                          "unit": "postgresql@16-main.service", "active": "failed"}])
        text, page = render.summary(s, "workstation"), render.page({**sample_doc(), "sections": {"workstation": s}})
        self.assertIn("open-webui unknown (systemctl is-active printed inactive, not active), postgres 1/2 active "
                      "(unknown: postgresql@16-main.service is failed, not active)", text)
        self.assertIn('<td>owui unit</td><td class="unknown">unknown (systemctl is-active printed inactive, not active)</td>', page)
        self.assertIn('<td class="unknown">postgresql.service active, unknown: postgresql@16-main.service is failed, not active</td>', page)
        self.assertEqual([(i["name"], i["state"]) for i in render.public({"sections": {"workstation": s}})["sections"]["workstation"]
                          ["components"]], [("Open WebUI", "down"), ("PostgreSQL", "down"), ("Ollama", "up")])
        s = collectors.collect_workstation(cfg(**WS), FakeRun(("ssh", (0, "@@owui\nactive\n@@pg\n", ""))), FakeHttp({}))
        self.assertEqual(s["postgres"], {"state": "unknown", "reason": "no postgresql unit"})
        self.assertIn("postgres unknown (no postgresql unit)", render.summary(s, "workstation"))
        self.assertIn('<td>postgres</td><td class="unknown">unknown (no postgresql unit)</td>',
                      render.page({**sample_doc(), "sections": {"workstation": s}}))

    def test_ssh_failure_is_unknown_but_keeps_the_web_check(self):
        run = FakeRun(("ssh", (255, "", "ssh: connect to host ws port 22: Connection timed out\n")))
        s = collectors.collect_workstation(cfg(**WS), run, FakeHttp({}))
        self.assertEqual((s["state"], s["owui_http"]["state"]), ("unknown", "unknown"))
        self.assertIn("Connection timed out", s["reason"])
        s = collectors.collect_workstation(cfg(**WS), FakeRun(("ssh", collectors.ToolError("ssh timed out after 25 s"))), FakeHttp({}))
        self.assertIn("timed out", s["reason"])
        self.assertIn("no sections", collectors.collect_workstation(cfg(**WS), FakeRun(("ssh", (0, "", ""))), FakeHttp({}))["reason"])

    def test_an_alias_that_could_be_an_option_is_refused(self):
        for alias in ("", "-oProxyCommand=x", "a b"):
            run = FakeRun()
            s = collectors.collect_workstation(cfg(workstation_ssh_alias=alias), run, FakeHttp({}))
            self.assertEqual((s["state"], run.calls), ("unknown", []))


class TestLaptop(unittest.TestCase):
    ENV = {"windir": "C:\\Windows"}

    def test_success(self):
        run = FakeRun(("docker desktop status", (0, "Name   Value\nStatus running\n", "")))
        http = FakeHttp({"http://127.0.0.1:11434/api/version": (200, b'{"version":"0.40.16"}'), "https://chat.example": (200, b"")})
        s = collectors.collect_laptop(cfg(thirdparty_owui_url="https://chat.example"), run, http, self.ENV, lambda p: True)
        self.assertEqual((s["sandbox"], s["docker"]["status"], s["ollama"]["version"], s["thirdparty_owui"]["http"]),
                         ({"state": "ok", "status": "present"}, "running", "0.40.16", 200))
        self.assertEqual(s["python"]["state"], "ok")
        self.assertRegex(s["python"]["version"], r"^\d+\.\d+\.\d+")
        self.assertIn(("https://chat.example", False), http.calls)

    def test_docker_not_running_is_a_state_and_never_a_start(self):
        run = FakeRun(("docker desktop status", (1, "", "Could not retrieve status. Is Docker Desktop running?\n")))
        s = collectors.collect_laptop(cfg(), run, FakeHttp({}), self.ENV, lambda p: False)
        self.assertEqual((s["sandbox"], s["docker"]["status"]), ({"state": "ok", "status": "absent"}, "not running"))
        self.assertEqual([c[0] for c in run.calls], [["docker", "desktop", "status"]])

    def test_failures_are_unknown(self):
        run = FakeRun(("docker", collectors.ToolError("docker is not installed or not on PATH")))
        s = collectors.collect_laptop(cfg(thirdparty_owui_url="https://chat.example"), run, FakeHttp({}), {}, lambda p: True)
        self.assertEqual((s["sandbox"]["state"], s["docker"]["state"], s["ollama"]["state"], s["thirdparty_owui"]["state"]),
                         ("unknown", "unknown", "unknown", "unknown"))
        self.assertIn("windir", s["sandbox"]["reason"])
        self.assertIn("refused", s["thirdparty_owui"]["reason"])
        s = collectors.collect_laptop(cfg(), FakeRun(("docker", (3, "", "boom"))), FakeHttp({}), self.ENV, lambda p: True)
        self.assertIn("exit 3", s["docker"]["reason"])
        self.assertIn("not set", s["thirdparty_owui"]["reason"])

    def test_odd_answers_are_unknown_with_a_reason(self):
        http = FakeHttp({"http://127.0.0.1:11434/api/version": (200, b"{}"), "https://chat.example": (503, b"")})
        s = collectors.collect_laptop(cfg(thirdparty_owui_url="https://chat.example"), FakeRun(("docker", (0, "", ""))), http,
                                      self.ENV, lambda p: True)
        self.assertEqual(s["docker"], {"state": "unknown", "reason": "docker desktop status printed nothing"})
        self.assertEqual(s["ollama"], {"state": "unknown", "reason": "the answer has no version"})
        self.assertEqual(s["thirdparty_owui"], {"state": "unknown", "reason": "HTTP 503", "http": 503})


SRS = """| ID | Requirement | Status |
|---|---|---|
| R-1 | a | specified |
| R-2 | b | `Verified` 2026 |
| R-3 | c | Partial (x) |
| R-4 | d | rejected |
| R-5 | e | **Implemented** |
| R-6 | f | Planned |

| Other | Columns |
|---|---|
| specified | x |
| a note | y |
| another note | z |
"""
# Shaped like the member repositories' requirement tables, whose state is in a Verification column.
WEI = """| ID | Requirement | Rationale | Acceptance | Verification |
|---|---|---|---|---|
| WEI-REQ-001 | a | r | x | Verified: WEI-TEST-001 passes |
| WEI-REQ-002 | b | r | x | Partial: WEI-TEST-002 |
| WEI-REQ-003 | c | r | x | Planned: WEI-TEST-001 |
| WEI-REQ-004 | d | r | x | **Planned**: WEI-TEST-003 |
| WEI-REQ-005 | e | r | x | |
"""
# Shaped like the ecosystem's docs/installer-spec/rtm.md: a Status column and a table without states.
RTM = """| Requirement | Decision | Architecture | Test case | Status |
|-------------|----------|--------------|-----------|--------|
| INST-REQ-001 | D-R4-1 | ARCH-1 | INST-TC-001 | specified |
| INST-REQ-002 | D-R4-1 | ARCH-1 | INST-TC-002 | Implemented |
| INST-REQ-003 | D-R4-2 | ARCH-2 | INST-TC-003 | specified |

| Decision | Requirements, or why none |
|----------|---------------------------|
| D-R1-1 | INST-REQ-033, INST-REQ-034 |
"""


def contents(text):
    return ok({"encoding": "base64", "content": base64.b64encode(text.encode()).decode()})


class TestRequirements(unittest.TestCase):
    def test_success_counts_rows_by_status(self):
        run = FakeRun(("contents/docs/srs.md", contents(SRS)))
        s = collectors.collect_requirements(cfg(requirement_sources=[{"repo": "o/r", "path": "docs/srs.md"}]), run)
        row = s["rows"][0]
        self.assertEqual(row["counts"], {"Verified": 1, "Partial": 1, "Planned": 1, "Implemented": 1, "specified": 1})
        self.assertEqual((row["total"], row["columns"]), (5, ["Status"]))

    def test_a_verification_column_is_found_by_name_or_by_its_states(self):
        run = FakeRun(("contents/wei.md", contents(WEI)), ("contents/rtm.md", contents(RTM)))
        sources = [{"repo": "o/wei", "path": "wei.md", "status_column": "verification"}, {"repo": "o/wei", "path": "wei.md"},
                   {"repo": "o/eco", "path": "rtm.md"}, {"repo": "o/eco", "path": "rtm.md", "status_column": "Verification"}]
        rows = collectors.collect_requirements(cfg(requirement_sources=sources), run)["rows"]
        wei = {"Verified": 1, "Partial": 1, "Planned": 2, "Implemented": 0, "specified": 0}
        rtm = {"Verified": 0, "Partial": 0, "Planned": 0, "Implemented": 1, "specified": 2}
        self.assertEqual([(r["state"], r["columns"], r["counts"], r["total"]) for r in rows],
                         [("ok", ["Verification"], wei, 4), ("ok", ["Verification"], wei, 4),
                          ("ok", ["Status"], rtm, 3), ("ok", ["Status"], rtm, 3)])
        page = render.page({**sample_doc(), "sections": {"requirements": {"state": "ok", "rows": rows[:1]}}})
        self.assertIn("<td>Verification</td><td>1 Verified, 1 Partial, 2 Planned</td>", page)

    def test_a_file_without_a_state_column_is_unknown(self):
        run = FakeRun(("contents", contents("| Decision | Note |\n|---|---|\n| D1 | Planned later? no |\n| D2 | x |\n| D3 | y |\n")))
        src = [{"repo": "o/r", "path": "a.md", "status_column": "Verification"}, {"repo": "o/r", "path": "a.md", "status_column": " "}]
        rows = collectors.collect_requirements(cfg(requirement_sources=src), run)["rows"]
        self.assertEqual([r["state"] for r in rows], ["unknown", "unknown"])
        self.assertTrue(rows[0]["reason"].startswith("no table has a Verification column or a column whose cells mostly start with"))
        self.assertEqual(rows[1]["reason"], "status_column must be a column name")

    def test_failures_are_unknown(self):
        src = [{"repo": "o/r", "path": "a.md"}, {"repo": "o/r", "path": "../x"}, "junk"]
        s = collectors.collect_requirements(cfg(requirement_sources=src), FakeRun(("contents", gh_fail())))
        self.assertEqual([r["state"] for r in s["rows"]], ["unknown"] * 3)
        big = collectors.collect_requirements(cfg(requirement_sources=src[:1]), FakeRun(("contents", ok({"encoding": "none"}))))
        self.assertIn("base64", big["rows"][0]["reason"])
        self.assertEqual(collectors.collect_requirements(cfg(), FakeRun())["state"], "unknown")


class TestCollectAll(unittest.TestCase):
    def test_a_crash_and_a_hang_become_unknown_and_never_stop_the_run(self):
        def run(argv, timeout):
            if argv[0] == "docker":
                time.sleep(0.6)
            raise RuntimeError("collector bug")
        doc = collectors.collect_all(cfg(members=["o/r"], handoff={"repo": "o/c", "issue": 1}), run=run, http=FakeHttp({}),
                                     now=NOW, env={}, exists=lambda p: False,
                                     timeouts=dict.fromkeys(collectors.COLLECTORS, 0.3))
        s = doc["sections"]
        self.assertEqual(list(s), list(collectors.COLLECTORS))
        self.assertIn("RuntimeError: collector bug", s["handoff"]["reason"])
        self.assertIn("timed out after 0.3 s", s["laptop"]["reason"])
        self.assertTrue(all(v["state"] in ("ok", "unknown") for v in s.values()))
        # The hung worker is a daemon thread, so `status` can exit without waiting for it.
        hung = [t for t in threading.enumerate() if t.name == "collector-laptop"]
        self.assertTrue(hung and all(t.daemon for t in hung))
        time.sleep(0.4)

    def test_a_result_after_its_own_deadline_is_a_timeout(self):
        def slow(seconds):
            def collect(*args):
                time.sleep(seconds)
                return {"state": "ok"}
            return collect

        limits = {**dict.fromkeys(collectors.COLLECTORS, 2.0), "handoff": 0.05}
        with patch.object(collectors, "collect_members", slow(0.3)), patch.object(collectors, "collect_handoff", slow(0.15)):
            doc = collectors.collect_all(cfg(), run=FakeRun(("docker", (1, "", "Is Docker Desktop running?"))), http=FakeHttp({}),
                                         now=NOW, env={}, exists=lambda p: False, timeouts=limits)
        self.assertEqual(doc["sections"]["members"]["state"], "ok")
        self.assertEqual(doc["sections"]["handoff"], {"state": "unknown", "reason": "timed out after 0.05 s"})

    def test_an_overdue_collector_stops_calling_out(self):
        timeouts = []

        def run(argv, timeout):
            timeouts.append(timeout)
            time.sleep(0.1)
            raise collectors.ToolError("down")

        doc = collectors.collect_all(cfg(members=[f"o/r{i}" for i in range(30)]), run=run, http=FakeHttp({}), now=NOW, env={},
                                     exists=lambda p: False, timeouts=dict.fromkeys(collectors.COLLECTORS, 0.25))
        self.assertIn("timed out after 0.25 s", doc["sections"]["members"]["reason"])
        for t in threading.enumerate():
            if t.name.startswith("collector-"):
                t.join(1)
        self.assertFalse([t.name for t in threading.enumerate() if t.name.startswith("collector-")])
        self.assertTrue(all(0 < t <= 0.25 for t in timeouts), timeouts)
        self.assertLess(len(timeouts), 10)

    def test_every_unknown_carries_a_reason(self):
        no_conclusion = {"workflow_runs": [{"conclusion": None, "name": "ci", "updated_at": "2026-12-01T13:00:00Z"}]}
        drafts = json.loads(json.dumps(MEMBER))
        drafts["data"]["repository"]["releases"] = {"nodes": [{"tagName": "d", "isDraft": True}],
                                                    "pageInfo": {"hasNextPage": True, "endCursor": "c1"}}
        run = FakeRun(("after=c1", gh_fail()), ("graphql", ok(drafts)), ("actions/runs", ok(no_conclusion)),
                      ("docker desktop status", (0, "", "")),
                      ("ssh", (0, "@@owui\n@@pg\n@@ollama\ncurl exit 7\n@@df\n", "")),
                      ("issues/comments", ok({"body": "no table"})), ("contents", contents("no table either")))
        http = FakeHttp({"http://workstation.example:8080/api/version": (200, b"{}"), "http://127.0.0.1:11434/api/version": (200, b"{}"),
                         "https://chat.example": (502, b"")})
        c = cfg(**WS, members=["o/r"], handoff={"repo": "o/c", "issue": 372, "comment_id": 7}, thirdparty_owui_url="https://chat.example",
                requirement_sources=[{"repo": "o/r", "path": "a.md"}])
        doc = collectors.collect_all(c, run=run, http=http, now=NOW, env={}, exists=lambda p: False)

        def bare(value, where):
            if isinstance(value, dict):
                found = [where] if value.get("state") == "unknown" and not value.get("reason") else []
                for k, v in value.items():
                    if k == "state":
                        continue
                    if v == "unknown":
                        found += [] if value.get(f"{k}_reason") else [f"{where}.{k}"]
                    else:
                        found += bare(v, f"{where}.{k}")
                return found
            if isinstance(value, list):
                return [p for i, v in enumerate(value) for p in bare(v, f"{where}[{i}]")]
            return [where] if value == "unknown" else []

        text = json.dumps(doc)
        self.assertGreaterEqual(text.count('"unknown"'), 10)
        self.assertEqual(doc["sections"]["members"]["rows"][0]["release"], "unknown")
        self.assertEqual(bare(doc["sections"], "sections"), [])
        self.assertNotIn("unknown ()", render.text(doc))
        self.assertNotIn("unknown: <", render.page(doc))

    def test_every_value_of_every_section_is_ok_or_unknown_with_a_one_line_reason(self):
        figures = {"billing": {"period", "items", "credits", "gross", "net", "included_credits", "credits_left"},
                   "handoff": {"source", "columns", "rows"}}

        def stated(value, where):
            self.assertIsInstance(value, dict, where)
            self.assertIn(value.get("state"), ("ok", "unknown"), where)
            if value["state"] == "unknown":
                self.assertRegex(value.get("reason", ""), r"^\S[^\r\n]*$", where)
            for k, v in value.items():
                if v == "unknown" and k != "state":
                    self.assertRegex(value.get(f"{k}_reason", ""), r"^\S[^\r\n]*$", f"{where}.{k}")

        def walk(doc):
            self.assertEqual(list(doc["sections"]), list(collectors.COLLECTORS))
            for name, section in doc["sections"].items():
                stated(section, name)
                values = {k: v for k, v in section.items() if k not in ("state", "reason", "took_ms")}
                if name in figures:
                    # Read from the section's one answer, so they are there only when the section is ok.
                    self.assertEqual(set(values), figures[name] if section["state"] == "ok" else set(), name)
                    continue
                if section["state"] == "ok":
                    self.assertTrue(values, name)
                for key, value in values.items():
                    for i, item in enumerate(value if isinstance(value, list) else [value]):
                        stated(item, f"{name}.{key}[{i}]")
                    if isinstance(value, list):
                        self.assertTrue(value, f"{name}.{key}")

        http = {"http://workstation.example:8080/api/version": (200, b'{"version":"0.13.4"}'),
                "http://127.0.0.1:11434/api/version": (200, b'{"version":"0.12.3"}'), "https://chat.example": (200, b"")}
        c = cfg(**WS, members=["o/r"], handoff={"repo": "o/c", "issue": 372, "comment_id": 7}, thirdparty_owui_url="https://chat.example",
                billing={"user": "someone", "included_credits": 300}, requirement_sources=[{"repo": "o/r", "path": "docs/srs.md"}])
        up = FakeRun(("graphql", ok(MEMBER)), ("actions/runs", ok(RUNS)), ("issues/comments", ok({"body": HANDOFF_372})),
                     ("billing/usage", ok(USAGE)), ("ssh", (0, REMOTE, "")), ("docker desktop status", (0, "Status running\n", "")),
                     ("contents", contents(SRS)))
        doc = collectors.collect_all(c, run=up, http=FakeHttp(http), now=NOW, env={"windir": "W"}, exists=lambda p: True)
        self.assertEqual({n: s["state"] for n, s in doc["sections"].items()}, dict.fromkeys(collectors.COLLECTORS, "ok"))
        walk(doc)
        remotes = ("@@owui\ninactive\n@@pg\npostgresql.service loaded failed failed x\n@@ollama\ncurl exit 7\n@@df\n",
                   "@@owui\n@@pg\n@@ollama\n{\"version\":\"0.9\"}\n@@df\nFilesystem Size Used Avail Use% Mounted\n"
                   "/dev/sda1 100G 50G 50G 50% /\n")
        for remote in remotes:
            down = FakeRun(("graphql", gh_fail()), ("issues/comments", gh_fail()), ("billing/usage", gh_fail("HTTP 403")),
                           ("ssh", (0, remote, "")), ("docker", (3, "", "boom")), ("contents", gh_fail()))
            doc = collectors.collect_all(c, run=down, http=FakeHttp({}), now=NOW, env={}, exists=lambda p: False)
            ws = doc["sections"]["workstation"]
            self.assertEqual((ws["state"], ws["owui_unit"]["state"], ws["postgres"]["state"] if remote.startswith("@@owui\n@@")
                              else ws["postgres"][0]["state"]), ("ok", "unknown", "unknown"))
            walk(doc)
        doc = collectors.collect_all(c, run=FakeRun(("ssh", (255, "", "ssh: timed out\n")), ("docker", (3, "", "boom")),
                                                    ("", gh_fail())), http=FakeHttp({}), now=NOW, env={}, exists=lambda p: False)
        self.assertEqual(doc["sections"]["workstation"]["state"], "unknown")
        walk(doc)

    def test_times_are_local_hh_mm_ss_without_z_or_utc(self):
        doc = collectors.collect_all(cfg(), run=FakeRun(("docker", (1, "", "Is Docker Desktop running?"))), http=FakeHttp({}),
                                     env={}, exists=lambda p: False)
        self.assertRegex(doc["time"], r"^\d\d:\d\d:\d\d$")
        text = json.dumps(doc)
        self.assertNotIn("UTC", text)
        self.assertIsNone(re.search(r"\d\dZ", text))
        self.assertEqual(collectors.local_time("2026-12-01T13:00:00Z"),
                         datetime.fromisoformat("2026-12-01T13:00:00+00:00").astimezone().strftime("%Y-%m-%d %H:%M:%S"))


def sample_doc():
    return {"schema": 1, "version": "0.1.0", "date": "2026-12-01", "time": "15:04:05", "sections": {
        "members": {"state": "ok", "rows": [{"repo": "o/r", "state": "ok", "ci": "success", "release": "v1", "open_prs": 1,
                                             "open_issues": 2, "ci_workflow": "ci", "ci_at": "2026-12-01 14:00:00"},
                                            {"repo": "o/x", "state": "unknown", "reason": "gone"}]},
        "handoff": {"state": "ok", "source": "o/c#372", "columns": ["Stream", "State"],
                    "rows": [{"item": "<script>alert(1)</script>", "status": "Done & dusted"}]},
        "billing": {"state": "ok", "period": "2026-12", "items": 2, "credits": 130.5, "gross": 5.22, "net": 0.4,
                    "included_credits": 300, "credits_left": 169.5},
        "workstation": {"state": "unknown", "reason": "ssh: timed out", "owui_http": {"state": "ok", "version": "0.13.4"}},
        "laptop": {"state": "ok", "sandbox": {"state": "ok", "status": "present"}, "docker": {"state": "ok", "status": "not running"},
                   "ollama": {"state": "unknown", "reason": "refused"}, "python": {"state": "ok", "version": "3.14.4"},
                   "thirdparty_owui": {"state": "ok", "http": 200}},
        "requirements": {"state": "unknown", "reason": "no requirement_sources in the configuration"}}}


class TestRender(unittest.TestCase):
    def test_text_has_one_line_per_section(self):
        out = render.text(sample_doc())
        self.assertTrue(out.startswith("Ecosystem status 15:04:05 (2026-12-01)"))
        for name in collectors.COLLECTORS:
            self.assertRegex(out, rf"\n  {name}\s+(ok|unknown)\s")
        self.assertIn("1 success, 1 unknown", out)
        self.assertIn("130.5 credits used, 169.5 left of 300", out)
        self.assertIn("unknown: ssh: timed out", out)

    def test_html_escapes_reloads_and_shows_local_time(self):
        page = render.page(sample_doc())
        self.assertIn('<meta http-equiv="refresh" content="60">', page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertNotIn("<script>", page)
        self.assertIn("Done &amp; dusted", page)
        self.assertIn("Collected at 15:04:05", page)
        self.assertIn("0.13.4", page)
        self.assertNotIn("UTC", page)


NEXT_STEP = "Rotate the workstation key before the private review"
HANDOFF_372 = """| Stream | Owner | State | Next step |
|---|---|---|---|
| runner | Laptop | PR merged, see https://github.com/o/c/issues/372#issuecomment-4756775101 | """ + NEXT_STEP + """ |
| docs | Workstation | waiting on 203.0.113.7 (comment 4756775101) | Ask the operator |
"""
PRIVATE = {"workstation_ssh_alias": "ws-private", "workstation_owui_url": "http://203.0.113.7:8080", "workstation_ollama_port": 11435,
           "thirdparty_owui_url": "https://chat.example/"}
IPV4 = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")


def full_doc(up=True):
    """A full document from the real collectors, fed with private-looking answers."""
    c = cfg(**PRIVATE, handoff={"repo": "o/c", "issue": 372, "comment_id": 7}, billing={"user": "someone", "included_credits": 300})
    answers = {"http://203.0.113.7:8080/api/version": (200, '{"version":"0.13.4"}'),
               "http://127.0.0.1:11434/api/version": (200, '{"version":"0.12.3"}'), "https://chat.example/": (200, "")} if up else {}
    ssh = (0, REMOTE, "") if up else (255, "", "ssh: connect to host 203.0.113.7 port 22: Connection timed out\n")
    docker = (0, "Name  Docker Desktop\nStatus  running\n", "") if up else collectors.ToolError("docker: not found")
    doc = sample_doc()
    doc["sections"].update(
        handoff=collectors.collect_handoff(c, FakeRun(("issues/comments/7", ok({"body": HANDOFF_372})))),
        billing=collectors.collect_billing(c, FakeRun(("billing/usage", ok(USAGE))), NOW),
        workstation=collectors.collect_workstation(c, FakeRun(("ssh", ssh)), FakeHttp(answers)),
        laptop=collectors.collect_laptop(c, FakeRun(("docker", docker)), FakeHttp(answers), {"windir": "W"}, lambda p: up))
    return doc


class TestPublicView(unittest.TestCase):
    def outputs(self, doc, mask=None):
        shown = render.public(doc, mask)
        return shown, (json.dumps(shown), render.page(shown), render.text(shown))

    def test_public_output_holds_no_address_figure_next_step_or_private_name(self):
        for up in (True, False):
            doc = full_doc(up)
            self.assertRegex(json.dumps(doc) + render.page(doc), IPV4 if not up else "credits")
            shown, outs = self.outputs(doc)
            self.assertEqual(shown["view"], "public")
            for out in outs:
                self.assertIsNone(IPV4.search(out), out)
                for word in ("credits", "gross", "$", NEXT_STEP, "o/c#372", "4756775101", "github.com/o/c", "203.0.113",
                             "workstation.example", "chat.example", "ws-private", "postgresql@", "postgresql.service",
                             "open-webui.service", ":8080", "11435", "127.0.0.1"):
                    self.assertNotIn(word.lower(), out.lower(), (up, word))

    def test_public_keeps_names_up_down_versions_and_the_two_handoff_columns(self):
        everything_public = masking.RepoMask(visibility=masking.Visibility(FakeRun(("--jq .visibility", (0, "public\n", "")))))
        shown, (data, page, text) = self.outputs(full_doc(True), everything_public)
        self.assertIn("Open WebUI 0.13.4: up, PostgreSQL: up, Ollama 0.12.3: up", text)
        self.assertIn("Windows Sandbox: up, Docker Desktop: up, Ollama 0.12.3: up, Python ", text)
        self.assertIn("<td>Open WebUI</td><td>0.13.4</td><td class=\"ok\">up</td>", page)
        self.assertEqual(shown["sections"]["handoff"]["columns"], ["Stream", "State"])
        self.assertEqual([r["item"] for r in shown["sections"]["handoff"]["rows"]], ["runner", "docs"])
        self.assertEqual(shown["sections"]["handoff"]["rows"][1]["status"], "waiting on [address] (comment [id])")
        self.assertEqual(shown["sections"]["billing"], {"state": "over"})
        self.assertEqual(shown["sections"]["members"], sample_doc()["sections"]["members"])
        self.assertEqual(shown["sections"]["handoff"]["repo"], "o/c")
        self.assertIn("<h2>Handoff (o/c)</h2>", page)
        self.assertIn("Public view", page)

    def test_a_failed_check_is_unknown_or_down_without_its_reason(self):
        shown, (_, _, text) = self.outputs(full_doc(False))
        ws, lap = shown["sections"]["workstation"], shown["sections"]["laptop"]
        self.assertEqual((ws["state"], ws["reason"]), ("unknown", render.PUBLIC_HIDDEN))
        self.assertEqual([(i["name"], i["state"]) for i in ws["components"]],
                         [("Open WebUI", "down"), ("PostgreSQL", "unknown"), ("Ollama", "unknown")])
        self.assertEqual([(i["name"], i["state"]) for i in lap["components"]],
                         [("Windows Sandbox", "down"), ("Docker Desktop", "unknown"), ("Ollama", "down"), ("Python", "up"),
                          ("Laptop Open WebUI", "down")])
        self.assertEqual(render.public({"sections": {"handoff": {"state": "unknown", "reason": "gh: o/c#372"}, "new": {"x": 1}}})
                         ["sections"], {"handoff": render._hidden(), "new": render._hidden()})

    def test_billing_shows_only_its_level(self):
        for credits, net, level in ((100, 0, "ok"), (240, 0, "warn"), (301, 0, "over"), (10, 0.4, "over")):
            s = {"state": "ok", "credits": credits, "net": net, "gross": 9.0, "included_credits": 300}
            self.assertEqual(render.public({"sections": {"billing": s}})["sections"]["billing"], {"state": level})
        self.assertEqual(render.billing_level({"credits": 5, "included_credits": 0, "net": 0}), "over")

    def test_full_view_is_the_document_as_it_was(self):
        doc = full_doc(True)
        before = json.dumps(doc)
        self.assertIs(render.for_display(doc, "full"), doc)
        render.public(doc)
        self.assertEqual(json.dumps(doc), before)
        page, text = render.page(doc), render.text(doc)
        self.assertIn("130.5 credits used, 169.5 left of 300; gross 5.22, net 0.40", text)
        self.assertIn("2 rows from o/c#372", text)
        self.assertIn("From o/c#372.", page)
        self.assertNotIn("Public view", page + text)


ALIASES = {"acme/secret-one": {"name": "PROJECT_0", "abstract": "A benchmark example for the audience"},
           "acme/secret-control": {"name": "PROJECT_3", "abstract": "Coordination example"}}
PRIVATE_WORDS = ("secret-one", "secret-two", "hidden-ops", "secret-control", "github.com/acme", "#372", "#14", "#20", "4756775101",
                 "v2.0")
MASK_CFG = {"members": ["acme/open-site", "acme/secret-one", "acme/secret-two", "acme/hidden-ops"],
            "handoff": {"repo": "acme/secret-control", "issue": 372, "comment_id": 0, "first_column": "Stream"},
            "requirement_sources": [{"repo": "acme/secret-one", "path": "docs/req.md"}, {"repo": "acme/open-site", "path": "docs/syrs.md"}],
            "public_aliases": ALIASES}
HANDOFF_MASK = """| Stream | State |
|---|---|
| secret-one | merged acme/secret-two#14, see https://github.com/acme/secret-control/issues/372 |
| open-site | released; waiting on secret-control#372 and hidden-ops. |
| secret-two | secret-two PR #20 merged; Secret-Two.Data moved to acme/secret-two (comment 4756775101), see issue 12 |
"""


def visibility_run():
    """open-site is public, secret-two private, hidden-ops answers with an error; the aliased ones are never asked."""
    return FakeRun(("repos/acme/open-site --jq", (0, "public\n", "")), ("repos/acme/secret-two --jq", (0, "private\n", "")),
                   ("repos/acme/hidden-ops --jq", gh_fail()), ("--jq .visibility", collectors.ToolError("gh timed out")))


def masked_doc():
    c = cfg(**MASK_CFG)
    doc = sample_doc()
    member = lambda repo, **kw: {"repo": repo, "state": "ok", "ci": "success", "release": "v1", "open_prs": 1, "open_issues": 2, **kw}
    doc["sections"]["members"] = {"state": "ok", "rows": [
        member("acme/open-site"), member("acme/secret-one", release="secret-one-v2.0", ci_workflow="secret-one ci"),
        {"repo": "acme/secret-two", "state": "unknown",
         "reason": "gh api repos/acme/secret-two/actions/runs: HTTP 404 (https://api.github.com/repos/acme/secret-two)"},
        member("acme/hidden-ops")]}
    doc["sections"]["handoff"] = collectors.collect_handoff(c, FakeRun(("issues/372", ok({"body": HANDOFF_MASK}))))
    doc["sections"]["requirements"] = {"state": "ok", "rows": [
        {"repo": "acme/secret-one", "path": "docs/req.md", "state": "ok", "columns": ["Verification"],
         "counts": {"Verified": 3, "Planned": 1}, "total": 4},
        {"repo": "acme/open-site", "path": "docs/syrs.md", "state": "ok", "columns": ["Status"], "counts": {"specified": 9}, "total": 9}]}
    return c, doc


class TestPublicAliases(unittest.TestCase):
    """ecosystem-control#501: the public view names a private repository only by its alias or PRIVATE_n."""

    def shown(self, run=None):
        c, doc = masked_doc()
        shown = render.public(doc, masking.RepoMask(c, masking.Visibility(run or visibility_run())))
        return doc, shown, (json.dumps(shown), render.page(shown), render.text(shown))

    def test_no_private_name_or_link_in_any_public_output(self):
        _, shown, outs = self.shown()
        for out in outs:
            for word in PRIVATE_WORDS:
                self.assertNotIn(word, out, word)
            self.assertNotIn("<a ", out)

    def test_aliases_and_abstracts_appear_and_counts_stay(self):
        _, shown, (data, page, text) = self.shown()
        members, reqs, handoff = (shown["sections"][k] for k in ("members", "requirements", "handoff"))
        self.assertEqual(members["rows"][1]["repo"], "PROJECT_0")
        self.assertEqual(members["rows"][1]["abstract"], ALIASES["acme/secret-one"]["abstract"])
        self.assertEqual((members["rows"][1]["release"], members["rows"][1]["ci_workflow"]), ("yes", "PROJECT_0 ci"))
        self.assertEqual([r.get("release") for r in members["rows"]], ["v1", "yes", None, "yes"])
        self.assertEqual((reqs["rows"][0]["repo"], reqs["rows"][0]["counts"]), ("PROJECT_0", {"Verified": 3, "Planned": 1}))
        self.assertEqual((handoff["repo"], handoff["abstract"]), ("PROJECT_3", "Coordination example"))
        self.assertEqual([r["item"] for r in handoff["rows"]], ["PROJECT_0", "open-site", "PRIVATE_1"])
        self.assertEqual(handoff["rows"][0]["status"], "merged PRIVATE_1, see [link]")
        self.assertEqual(handoff["rows"][1]["status"], "released; waiting on PROJECT_3 and PRIVATE_2.")
        self.assertEqual(handoff["rows"][2]["status"],
                         "PRIVATE_1 PR [number] merged; PRIVATE_1.Data moved to PRIVATE_1 (comment [id]), see issue [number]")
        self.assertIn("<h2>Handoff (PROJECT_3)</h2>", page)
        self.assertNotIn("Handoff (#", page)
        self.assertIn('<span title="A benchmark example for the audience">PROJECT_0</span><br><small class="abstract">', page)
        self.assertIn("PROJECT_0 (A benchmark example for the audience) docs/req.md: 3 Verified, 1 Planned", text)
        self.assertIn("3 rows from PROJECT_3 (Coordination example)", text)

    def test_a_masked_release_shows_only_as_yes_none_or_unknown(self):
        """ecosystem#46: `none` and `unknown` stay as they are, `unknown` without its reason; any tag becomes `yes`."""
        c, doc = masked_doc()
        releases = ["none", "unknown", "v1", "v2.3.0-rc.1"]
        reason = "gh api repos/acme/secret-two/releases/latest: HTTP 502 tag secret-two-v9.1"
        doc["sections"]["members"]["rows"] = [
            {"repo": "acme/secret-two", "state": "ok", "release": r, "prerelease": r.endswith("rc.1"),
             **({"release_reason": reason} if r == "unknown" else {})} for r in releases]
        shown = render.public(doc, masking.RepoMask(c, masking.Visibility(visibility_run())))
        rows = shown["sections"]["members"]["rows"]
        self.assertEqual([(r["repo"], r["release"]) for r in rows], [("PRIVATE_1", "none"), ("PRIVATE_1", "unknown"),
                                                                    ("PRIVATE_1", "yes"), ("PRIVATE_1", "yes")])
        self.assertFalse(any("prerelease" in r or "release_reason" in r for r in rows))
        self.assertEqual([render.release_label(r) for r in rows], ["none", "unknown", "yes", "yes"])
        self.assertNotIn("502", render.page(shown) + json.dumps(shown))
        self.assertEqual([r["release"] for r in doc["sections"]["members"]["rows"]], releases)
        self.assertEqual(doc["sections"]["members"]["rows"][1]["release_reason"], reason)

    def test_a_hidden_handoff_still_has_no_issue_number_in_its_heading(self):
        c, doc = masked_doc()
        doc["sections"]["handoff"] = {"state": "unknown", "reason": "gh api repos/acme/secret-control/issues/372: HTTP 502"}
        shown = render.public(doc, masking.RepoMask(c, masking.Visibility(visibility_run())))
        page = render.page(shown)
        self.assertIn("<h2>Handoff (PROJECT_3)</h2>", page)
        self.assertNotIn("372", page + json.dumps(shown))
        self.assertIn("<h2>Handoff (#372)</h2>", render.page(doc))

    def test_an_unlisted_private_or_unknown_repository_is_private_n_and_a_public_one_stays_named(self):
        _, shown, _ = self.shown()
        rows = shown["sections"]["members"]["rows"]
        self.assertEqual([r["repo"] for r in rows], ["acme/open-site", "PROJECT_0", "PRIVATE_1", "PRIVATE_2"])
        self.assertEqual(rows[2]["reason"], "gh api repos/PRIVATE_1/actions/runs: HTTP 404 ([link])")
        self.assertNotIn("abstract", rows[2])
        self.assertEqual(shown["sections"]["requirements"]["rows"][1]["repo"], "acme/open-site")
        # Every lookup failing, or no lookup at all, leaves only the aliases: nothing is named.
        for mask in (masking.RepoMask(masked_doc()[0], masking.Visibility(FakeRun(("--jq", collectors.ToolError("offline")))),),
                     masking.RepoMask(masked_doc()[0]), None):
            rows = render.public(masked_doc()[1], mask[0] if isinstance(mask, tuple) else mask)["sections"]["members"]["rows"]
            self.assertNotIn("acme/open-site", [r["repo"] for r in rows])
            self.assertTrue(rows[0]["repo"].startswith("PRIVATE_"), rows[0])

    def test_the_visibility_answers_are_cached(self):
        run, clock = visibility_run(), [0.0]
        vis = masking.Visibility(run, clock=lambda: clock[0])
        repos = ["acme/open-site", "acme/secret-two", "acme/hidden-ops", "acme/other"]
        self.assertEqual(vis.public(repos), {"acme/open-site"})
        self.assertEqual(vis.public(repos), {"acme/open-site"})
        self.assertEqual(len(run.calls), 4)
        self.assertEqual(run.calls[0][0][:2], ["gh", "api"])
        clock[0] = masking.ERROR_TTL + 1
        vis.public(repos)
        self.assertEqual(len(run.calls), 6, "only the failed lookups are asked again")

    def test_an_expired_public_answer_is_not_reused_while_its_refresh_is_late(self):
        gate, clock = threading.Event(), [0.0]

        def run(argv, timeout):
            if clock[0]:
                gate.wait(5)
            return 0, "public\n", ""

        vis = masking.Visibility(run, clock=lambda: clock[0], timeout=0)
        self.assertEqual(vis.public(["acme/open-site"]), {"acme/open-site"})
        clock[0] = masking.PUBLIC_TTL + 1
        try:
            self.assertEqual(vis.public(["acme/open-site"]), set())
        finally:
            gate.set()

    def test_a_repository_of_another_owner_in_the_handoff_is_masked_unless_public(self):
        c, doc = masked_doc()
        doc["sections"]["handoff"]["rows"][1]["status"] = ("waits on partner-org/secret-dashboard#14 and partner-org/tools; tools "
                                                           "are fine; see acme/open-site#7")
        shown = render.public(doc, masking.RepoMask(c, masking.Visibility(visibility_run())))
        self.assertEqual(shown["sections"]["handoff"]["rows"][1]["status"],
                         "waits on PRIVATE_3 and PRIVATE_4; tools are fine; see acme/open-site[number]")

    def test_shown_names_and_fields_the_renderer_reads_are_not_rewritten(self):
        aliases = {"acme/project": {"name": "PROJECT_0"}, "acme/back": {"name": "PROJECT\\1"}}
        c = cfg(members=["acme/project", "acme/back", "acme/unknown"], requirement_sources=[], public_aliases=aliases,
                handoff={"repo": "acme/project", "issue": 1, "comment_id": 0, "first_column": "Stream"})
        doc = sample_doc()
        doc["sections"]["members"] = {"state": "ok", "rows": [{"repo": r, "state": "unknown", "reason": "offline"}
                                                              for r in c["members"]]}
        doc["sections"]["handoff"] = {"state": "unknown", "reason": "project is late"}
        shown = render.public(doc, masking.RepoMask(c, masking.Visibility(visibility_run())))
        self.assertEqual([(r["repo"], r["state"]) for r in shown["sections"]["members"]["rows"]],
                         [("PROJECT_0", "unknown"), ("PROJECT\\1", "unknown"), ("PRIVATE_1", "unknown")])
        self.assertEqual((shown["sections"]["handoff"]["state"], shown["sections"]["handoff"]["repo"]),
                         (render._hidden()["state"], "PROJECT_0"))
        page = render.page(shown)
        self.assertIn("<h2>Handoff (PROJECT_0)</h2>", page)
        self.assertIn("PROJECT\\1", page)
        self.assertNotIn("PROJECT_0_0", page + json.dumps(shown))

    def test_the_full_view_is_unchanged(self):
        c, doc = masked_doc()
        before = json.dumps(doc)
        mask = masking.RepoMask(c, masking.Visibility(visibility_run()))
        self.assertIs(render.for_display(doc, "full", mask), doc)
        render.public(doc, mask)
        self.assertEqual(json.dumps(doc), before)
        page = render.page(doc)
        self.assertIn("acme/secret-two", page)
        self.assertIn("From acme/secret-control#372.", page)
        self.assertNotIn("PROJECT_0", page + render.text(doc))

    def test_the_cli_and_both_files_hold_no_private_name(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "concentrator.json"
            path.write_text(json.dumps({**MASK_CFG, "display": "public"}), encoding="utf-8")
            with patch.dict("os.environ", {config.CONFIG_ENV: str(path)}):
                outs = []
                for argv in (["status", "--json"], ["status"]):
                    out = Out()
                    self.assertEqual(cli.main(argv, out=out, collect_all=lambda c: masked_doc()[1],
                                              visibility=masking.Visibility(visibility_run())), 0)
                    outs.append(out.text)
                outs += [(Path(d) / "status" / n).read_text(encoding="utf-8") for n in ("status.json", "status.html")]
        for out in outs:
            for word in PRIVATE_WORDS:
                self.assertNotIn(word, out, word)
        self.assertIn("PROJECT_0", outs[0])
        self.assertIn("acme/open-site", outs[3])

    def test_public_aliases_must_have_the_documented_shape(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "concentrator.json"
            for bad in ([], {"not-a-repo": {"name": "P"}}, {"a/b": {"name": " "}}, {"a/b": "P"}, {"a/b": {"name": "P", "abstract": 1}}):
                path.write_text(json.dumps({"public_aliases": bad}), encoding="utf-8")
                with self.assertRaises(config.ConfigError, msg=bad):
                    config.load(path)
            path.write_text(json.dumps({"public_aliases": {"a/b": {"name": "P"}}}), encoding="utf-8")
            self.assertEqual(config.load(path)[0]["public_aliases"], {"a/b": {"name": "P"}})


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cfg = self.dir / "concentrator.json"
        self.cfg.write_text(json.dumps({"serve_port": 8799}), encoding="utf-8")
        env = patch.dict("os.environ", {config.CONFIG_ENV: str(self.cfg)})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_status_json_writes_both_files(self):
        out = Out()
        rc = cli.main(["status", "--json", "--html", str(self.dir / "copy.html")], out=out, collect_all=lambda c: sample_doc())
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.text)["time"], "15:04:05")
        self.assertEqual(json.loads((self.dir / "status" / "status.json").read_text(encoding="utf-8"))["date"], "2026-12-01")
        self.assertIn("refresh", (self.dir / "status" / "status.html").read_text(encoding="utf-8"))
        self.assertTrue((self.dir / "copy.html").is_file())
        self.assertEqual(sorted(p.name for p in (self.dir / "status").iterdir()), ["status.html", "status.json"])

    def refused(self, target, **env):
        """Runs `status --html target`; returns its one stderr line after checking that nothing was collected or written."""
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        calls = []
        with patch.dict("os.environ", {**clean, **env}, clear=True), patch("sys.stderr", Out()) as err:
            rc = cli.main(["status", "--html", str(target)], out=Out(), collect_all=lambda c: calls.append(c) or sample_doc())
        self.assertEqual((rc, calls), (2, []))
        self.assertFalse((self.dir / "status").exists())
        self.assertEqual(len(err.text.splitlines()), 1, err.text)
        self.assertTrue(err.text.startswith("HtmlPathError: --html ") and err.text.endswith("; nothing was written\n"), err.text)
        return err.text

    def test_html_on_a_unc_path_is_refused_and_nothing_is_written(self):
        for target in ("\\\\server\\share\\status.html", "//server/share/status.html", "\\\\?\\UNC\\server\\share\\s.html"):
            self.assertIn("is a UNC path", self.refused(target))
        local = self.dir / "linked" / "copy.html"
        real = os.path.realpath
        unc = lambda path, *a, **k: "\\\\server\\share\\copy.html" if path == os.path.abspath(local) else real(path, *a, **k)
        with patch.object(cli.os.path, "realpath", unc):
            self.assertIn("resolves to a UNC path", self.refused(local))
        self.assertFalse(local.exists())

    def test_html_on_a_device_path_is_refused_and_nothing_is_written(self):
        for target in ("\\??\\UNC\\server\\share\\s.html", "\\\\.\\UNC\\server\\share\\s.html"):
            self.assertIn("is a UNC path", self.refused(target))
        for target in ("\\??\\GLOBALROOT\\Device\\Mup\\server\\share\\s.html",
                       "\\\\?\\GLOBALROOT\\Device\\Mup\\server\\share\\s.html", "//./GLOBALROOT/Device/Mup/server/share/s.html"):
            self.assertIn("is a device path that names no drive letter", self.refused(target))
        with patch.object(cli, "drive_type", lambda root: cli.DRIVE_REMOTE if root == "Z:\\" else 3):
            self.assertIn("is on Z:, a network drive", self.refused("\\??\\Z:\\reports\\status.html"))
            self.assertIn("is on Z:, a network drive", self.refused("\\\\.\\z:\\reports\\status.html"))

    def test_html_that_cannot_be_resolved_is_refused_with_one_line(self):
        local = self.dir / "unresolvable" / "copy.html"

        def broken(path, *a, **k):
            raise OSError(6, "The handle is invalid")
        with patch.object(cli.os.path, "realpath", broken):
            self.assertIn("cannot be resolved (OSError)", self.refused(local))
        self.assertFalse(local.exists())

    def test_html_through_a_symlink_loop_is_refused_before_anything_is_written(self):
        loop = self.dir / "loop"
        try:
            os.symlink(loop, loop, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create a symlink here: {exc}")
        self.assertIn("cannot be resolved", self.refused(loop / "copy.html"))

    def test_html_refusal_keeps_its_reason_for_a_long_path(self):
        target = "\\\\?\\UNC\\server\\share\\" + "\\".join(["deep" * 8] * 10) + "\\s.html"
        self.assertGreater(len(target), 300)
        line = self.refused(target)
        self.assertIn("is a UNC path", line)
        self.assertIn("\u2026", line)

    def test_html_into_a_missing_folder_is_refused_before_anything_is_written(self):
        self.assertIn("is in a folder that does not exist", self.refused(self.dir / "missing" / "copy.html"))
        self.assertFalse((self.dir / "missing").exists())
        (self.dir / "existing").mkdir()
        self.assertIn("is a folder, not a file", self.refused(self.dir / "existing"))
        if os.name != "nt":
            target = str(self.dir / "missing") + os.sep + ".." + os.sep + "copy.html"
            self.assertIn("is in a folder that does not exist", self.refused(target))
            self.assertFalse((self.dir / "copy.html").exists())

    @unittest.skipUnless(os.name == "nt", "the \\??\\ form of a drive path exists only on Windows")
    def test_html_through_nt_prefix_into_an_existing_folder_is_written(self):
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        (self.dir / "out").mkdir()
        target = "\\??\\" + str((self.dir / "out").resolve()) + "\\nt.html"
        with patch.dict("os.environ", clean, clear=True), patch.object(cli, "drive_type", lambda root: 3):
            rc = cli.main(["status", "--html", target], out=Out(), collect_all=lambda c: sample_doc())
        self.assertEqual(rc, 0)
        self.assertEqual([p.name for p in (self.dir / "out").iterdir()], ["nt.html"])

    @unittest.skipUnless(os.name == "nt", "a drive-letter device path exists only on Windows")
    def test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written(self):
        (self.dir / "existing").mkdir()
        plain = str(self.dir.resolve())
        for target in ("\\\\?\\" + plain + "\\nosuch\\..\\a.html", "\\??\\" + plain + "\\existing\\..\\b.html",
                       "\\\\?\\" + plain + "\\.\\c.html"):
            self.assertIn("a device path with a . or .. part", self.refused(target))
        for target in ("\\\\?\\" + plain + "\\existing.\\d.html", "\\\\?\\" + plain + "\\existing \\e.html",
                       "\\??\\" + plain + "\\existing.\\f.html"):
            self.assertIn("is in a folder that does not exist", self.refused(target))
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["concentrator.json", "existing"])

    @unittest.skipUnless(os.name == "nt", "a junction exists only on Windows")
    def test_html_naming_a_junction_to_a_missing_folder_is_refused(self):
        import _winapi
        gone = self.dir / "gone"
        gone.mkdir()
        junction = self.dir / "junction"
        _winapi.CreateJunction(str(gone), str(junction))
        gone.rmdir()
        self.assertIn("exists but is not a file", self.refused(junction))

    def test_html_that_fails_to_write_is_refused_and_keeps_the_old_page(self):
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        (self.dir / "existing").mkdir()
        old = self.dir / "existing" / "x.html"
        old.write_text("old page", encoding="utf-8")
        failing = patch.object(cli.config.os, "replace", side_effect=PermissionError(13, "Access is denied"))
        cases = [(old, failing)]
        if os.name == "nt":
            locked = self.dir / "existing" / "locked.html"
            locked.write_text("old page", encoding="utf-8")
            os.chmod(locked, 0o444)
            self.addCleanup(os.chmod, locked, 0o644)
            cases.append((locked, contextlib.nullcontext()))
        for target, context in cases:
            with self.subTest(target=target.name), patch.dict("os.environ", clean, clear=True), \
                    patch.object(cli, "drive_type", lambda root: 3), patch("sys.stderr", Out()) as err, context:
                rc = cli.main(["status", "--html", str(target)], out=Out(), collect_all=lambda c: sample_doc())
                self.assertEqual(rc, 2)
                self.assertEqual(len(err.text.splitlines()), 1, err.text)
                self.assertIn("could not be written (PermissionError: ", err.text)
                self.assertTrue(err.text.endswith("; nothing was written\n"), err.text)
                self.assertFalse((self.dir / "status").exists())
                self.assertEqual(target.read_text(encoding="utf-8"), "old page")
        self.assertEqual(sorted(p.name for p in (self.dir / "existing").iterdir()), [p.name for p, _ in sorted(cases)])

    @unittest.skipUnless(os.name == "nt", "a name:stream target and the 255-character name limit are Windows behaviour")
    def test_html_staging_name_does_not_borrow_the_target_name(self):
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        (self.dir / "out").mkdir()
        long_name = "x" * 239 + ".html"
        for name in (long_name, "ads.html:s"):
            with self.subTest(name=name[:12]), patch.dict("os.environ", clean, clear=True), \
                    patch.object(cli, "drive_type", lambda root: 3), patch("sys.stderr", Out()) as err:
                rc = cli.main(["status", "--html", str(self.dir / "out" / name)], out=Out(), collect_all=lambda c: sample_doc())
                listing = sorted(p.name for p in (self.dir / "out").iterdir())
                if name == long_name:
                    self.assertEqual((rc, listing), (0, [long_name]), err.text)
                else:
                    self.assertEqual((rc, listing), (2, [long_name]), err.text)
                    self.assertIn("could not be written (OSError: ", err.text)

    def test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link(self):
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        real = self.dir / "real.html"
        real.write_text("old page", encoding="utf-8")
        link = self.dir / "link.html"
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create a symlink here: {exc}")
        with patch.dict("os.environ", clean, clear=True), patch.object(cli, "drive_type", lambda root: 3):
            rc = cli.main(["status", "--html", str(link)], out=Out(), collect_all=lambda c: sample_doc())
        self.assertEqual(rc, 0)
        self.assertTrue(link.is_symlink())
        self.assertIn("refresh", real.read_text(encoding="utf-8"))

    def test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked(self):
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        synced = self.dir / "Sync retarget"
        synced.mkdir()
        (synced / "copy.html").write_text("synced page", encoding="utf-8")
        local = self.dir / "local.html"
        local.write_text("old page", encoding="utf-8")
        link = self.dir / "link.html"
        try:
            os.symlink(local, link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create a symlink here: {exc}")

        def retarget(c):
            link.unlink()
            os.symlink(synced / "copy.html", link)
            return sample_doc()
        with patch.dict("os.environ", {**clean, "OneDrive": str(synced)}, clear=True), \
                patch.object(cli, "drive_type", lambda root: 3):
            rc = cli.main(["status", "--html", str(link)], out=Out(), collect_all=retarget)
        self.assertEqual(rc, 0)
        self.assertEqual((synced / "copy.html").read_text(encoding="utf-8"), "synced page")
        self.assertIn("refresh", local.read_text(encoding="utf-8"))

    def test_html_through_a_symlink_into_a_missing_folder_is_refused(self):
        link = self.dir / "copy.html"
        try:
            os.symlink(self.dir / "missing" / "copy.html", link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create a symlink here: {exc}")
        self.assertIn("is in a folder that does not exist", self.refused(link))

    def test_html_on_a_network_drive_is_refused_and_nothing_is_written(self):
        roots = []
        remote = lambda root: roots.append(root) or (cli.DRIVE_REMOTE if root == "Z:\\" else 3)
        with patch.object(cli, "drive_type", remote):
            self.assertIn("is on Z:, a network drive", self.refused("Z:\\reports\\status.html"))
            self.assertIn("is on Z:, a network drive", self.refused("z:/reports/status.html"))
            local = self.dir / "mapped" / "copy.html"
            real = os.path.realpath
            mapped = lambda path, *a, **k: "Z:\\reports\\copy.html" if path == os.path.abspath(local) else real(path, *a, **k)
            with patch.object(cli.os.path, "realpath", mapped):
                self.assertIn("resolves to Z:, a network drive", self.refused(local))
            self.assertIsNone(cli.html_refusal("C:\\reports\\status.html", env={}))
        self.assertIn("Z:\\", roots)
        self.assertIn("C:\\", roots)
        self.assertFalse(local.exists())

    def test_html_inside_a_onedrive_folder_is_refused_and_nothing_is_written(self):
        for name in cli.ONEDRIVE_VARS:
            synced = self.dir / f"Sync {name}"
            target = synced / "Documents" / "status.html"
            target.parent.mkdir(parents=True)
            self.assertIn(f"inside the OneDrive folder of %{name}%", self.refused(target, **{name: str(synced)}))
            self.assertIn(f"%{name}%", self.refused(synced / "x" / ".." / "status.html", **{name: str(synced) + os.sep}))
            self.assertEqual([p.name for p in synced.rglob("*")], ["Documents"])

    @unittest.skipIf(os.name == "nt", "Windows applies `..` before following links, so the write stays beside the link")
    def test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused(self):
        synced = self.dir / "Sync link"
        (synced / "nested").mkdir(parents=True)
        (self.dir / "local").mkdir()
        try:
            os.symlink(synced / "nested", self.dir / "local" / "link", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create a symlink here: {exc}")
        target = str(self.dir / "local" / "link") + os.sep + ".." + os.sep + "copy.html"
        self.assertIn("%OneDrive%", self.refused(target, OneDrive=str(synced)))
        self.assertEqual(sorted(p.name for p in synced.iterdir()), ["nested"])
        self.assertEqual([p.name for p in (self.dir / "local").iterdir()], ["link"])

    @unittest.skipUnless(os.name == "nt", "the \\\\?\\ and \\??\\ forms of a drive path exist only on Windows")
    def test_html_into_a_onedrive_folder_through_a_device_path_is_refused(self):
        synced = self.dir / "Sync device"
        synced.mkdir()
        plain = str(synced.resolve())
        for target in ("\\\\?\\" + plain + "\\long.html", "\\??\\" + plain + "\\nt.html",
                       "//?/" + plain.replace("\\", "/") + "/slash.html"):
            self.assertIn("inside the OneDrive folder of %OneDrive%", self.refused(target, OneDrive=plain))
        self.assertIn("%OneDrive%", self.refused(os.path.join(plain, "root.html"), OneDrive="\\\\?\\" + plain))
        self.assertEqual(list(synced.iterdir()), [])

    def test_html_on_a_local_drive_outside_onedrive_is_written(self):
        clean = {k: v for k, v in os.environ.items() if k not in cli.ONEDRIVE_VARS}
        roots = []
        (self.dir / "OneDrive-not").mkdir()
        with patch.dict("os.environ", {**clean, "OneDrive": str(self.dir / "OneDrive")}, clear=True), \
             patch.object(cli, "drive_type", lambda root: roots.append(root) or 3):
            rc = cli.main(["status", "--html", str(self.dir / "OneDrive-not" / ".." / "copy.html")], out=Out(),
                          collect_all=lambda c: sample_doc())
        self.assertEqual(rc, 0)
        self.assertIn("refresh", (self.dir / "copy.html").read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in (self.dir / "status").iterdir()), ["status.html", "status.json"])
        if os.name == "nt":
            self.assertEqual(set(roots), {str(self.dir)[:2].upper() + "\\"})

    def test_a_public_display_reaches_the_output_and_both_files(self):
        self.cfg.write_text(json.dumps({"serve_port": 8799, "display": "public"}), encoding="utf-8")
        out = Out()
        self.assertEqual(cli.main(["status", "--json"], out=out, collect_all=lambda c: full_doc(True),
                                  visibility=masking.Visibility(FakeRun(("--jq .visibility", (0, "public\n", ""))))), 0)
        written = (self.dir / "status" / "status.json").read_text(encoding="utf-8")
        page = (self.dir / "status" / "status.html").read_text(encoding="utf-8")
        self.assertEqual(json.loads(out.text), json.loads(written))
        self.assertEqual(json.loads(written)["sections"]["billing"], {"state": "over"})
        self.assertNotIn("credits", written + page)
        self.assertIn("Public view", page)

    def test_status_text_and_a_bad_config(self):
        out = Out()
        self.assertEqual(cli.main(["status"], out=out, collect_all=lambda c: sample_doc()), 0)
        self.assertIn("wrote", out.text)
        self.cfg.write_text("{bad", encoding="utf-8")
        with patch("sys.stderr", Out()) as err:
            self.assertEqual(cli.main(["status"], out=Out(), collect_all=lambda c: sample_doc()), 2)
        self.assertIn("ConfigError", err.text)


class Out:
    def __init__(self):
        self.text = ""

    def write(self, s):
        self.text += s

    def flush(self):
        pass


if __name__ == "__main__":
    unittest.main()
