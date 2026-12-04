"""The status collectors. Each one has a timeout; a failure becomes `unknown` with a one-line reason and never stops the run.

Every outside call goes through two injectable functions, so the tests need no network, no gh and no ssh:
  run(argv, timeout) -> (returncode, stdout, stderr)   raises ToolError when the tool is missing or times out
  http_get(url, timeout, direct) -> (status, body bytes) raises ToolError when nothing answers
The workstation collector runs only read-only commands over ssh; it never writes, restarts or touches PostgreSQL's port.
"""
import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from concentrator import __version__, config

GH_TIMEOUT = 20
SSH_TIMEOUT = 25
HTTP_TIMEOUT = 5
DOCKER_TIMEOUT = 30
COLLECTOR_TIMEOUT = {"members": 120, "handoff": 30, "billing": 30, "workstation": 40, "laptop": 45, "requirements": 90}
REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+$")
SSH_ALIAS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
UNIT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9@_.:-]*$")
GH_USER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REQUIREMENT_STATES = ("Verified", "Partial", "Planned", "Implemented", "specified")
STATUS_TRIM = 200
REASON_TRIM = 160
# Tokens in the environment would override the operator's own gh login.
GH_TOKEN_VARS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
# `latestRelease` skips pre-releases, so the newest releases are listed instead and the first published one is shown.
RELEASES = "{nodes{tagName isPrerelease isDraft} pageInfo{hasNextPage endCursor}}"
MEMBER_QUERY = ("query($owner:String!,$name:String!){repository(owner:$owner,name:$name){"
                "defaultBranchRef{name} releases(first:10,orderBy:{field:CREATED_AT,direction:DESC})" + RELEASES + " "
                "pullRequests(states:OPEN){totalCount} issues(states:OPEN){totalCount}}}")
# Read only when every release listed so far is a draft.
RELEASE_QUERY = ("query($owner:String!,$name:String!,$after:String!){repository(owner:$owner,name:$name){"
                 "releases(first:100,after:$after,orderBy:{field:CREATED_AT,direction:DESC})" + RELEASES + "}}")
RELEASE_PAGES = 10
CURL_EXITS = {6: "the host name did not resolve", 7: "nothing answers on that port", 28: "it timed out",
              127: "curl is not installed"}


class ToolError(Exception):
    """An outside call failed; the message is the one-line reason."""


def one_line(text, limit=REASON_TRIM):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "\u2026"


def unknown(reason, **extra):
    return {"state": "unknown", "reason": one_line(reason), **extra}


def tool_env():
    env = {k: v for k, v in os.environ.items() if k not in GH_TOKEN_VARS}
    env.update(GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1", CLICOLOR="0")
    return env


def default_run(argv, timeout):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, env=tool_env(), creationflags=flags, check=False)
    except FileNotFoundError:
        raise ToolError(f"{argv[0]} is not installed or not on PATH") from None
    except subprocess.TimeoutExpired:
        raise ToolError(f"{argv[0]} timed out after {timeout} s") from None
    except OSError as e:
        raise ToolError(f"{argv[0]} could not start: {e}") from None
    return p.returncode, p.stdout or "", p.stderr or ""


DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def default_http_get(url, timeout, direct=False):
    """Returns (status, body). An HTTP error status is an answer, not a failure."""
    opener = DIRECT if direct else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": f"ecosystem-concentrator/{__version__}"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read(65536)
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, b""
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ToolError(f"{url}: {getattr(e, 'reason', e)}") from None


def gh_json(run, path, *extra):
    rc, out, err = run(["gh", "api", *extra, path], GH_TIMEOUT)
    if rc != 0:
        lines = [line for line in (err or out).splitlines() if line.strip()]
        raise ToolError(f"gh api {path.split('?')[0]}: " + (lines[-1] if lines else f"exit {rc}"))
    try:
        return json.loads(out)
    except ValueError:
        raise ToolError(f"gh api {path.split('?')[0]}: the answer is not JSON") from None


def local_time(stamp):
    """GitHub's UTC stamp as the laptop's local time, without Z or UTC."""
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return ""


def graphql(run, query, **variables):
    data = gh_json(run, "graphql", "-f", f"query={query}", *(a for k, v in variables.items() for a in ("-f", f"{k}={v}")))
    if data.get("errors"):
        raise ToolError(data["errors"][0].get("message", "GraphQL error"))
    return data


def newest_release(releases, next_page=None, pages=RELEASE_PAGES):
    """(tag, is a pre-release) of the newest published release, pre-releases included; ("none", False) without one.
    Pages of drafts are followed through `next_page(cursor)`, at most `pages` of them."""
    seen = 0
    for page in range(pages + 1):
        nodes = releases.get("nodes") or []
        for node in nodes:
            if isinstance(node, dict) and not node.get("isDraft") and node.get("tagName"):
                return str(node["tagName"]), bool(node.get("isPrerelease"))
        seen += len(nodes)
        info = releases.get("pageInfo") or {}
        if not (next_page and info.get("hasNextPage") and info.get("endCursor")):
            return "none", False
        if page == pages:
            break
        releases = next_page(info["endCursor"]) or {}
    raise ToolError(f"the newest {seen} releases are all drafts")


def release_page(run, owner, name, after):
    data = graphql(run, RELEASE_QUERY, owner=owner, name=name, after=after)
    return ((data.get("data") or {}).get("repository") or {}).get("releases") or {}


def collect_members(cfg, run):
    members = cfg.get("members")
    if not isinstance(members, list) or not members:
        return unknown("no members in the configuration")
    rows = []
    for repo in members:
        if not isinstance(repo, str) or not REPO.match(repo):
            rows.append({"repo": str(repo), **unknown("not an owner/repo name")})
            continue
        owner, name = repo.split("/")
        try:
            data = graphql(run, MEMBER_QUERY, owner=owner, name=name)
            r = (data.get("data") or {}).get("repository")
            if not r:
                raise ToolError("repository not found")
        except (ToolError, AttributeError, IndexError, TypeError) as e:
            rows.append({"repo": repo, **unknown(e)})
            continue
        branch = (r.get("defaultBranchRef") or {}).get("name") or ""
        row = {"repo": repo, "state": "ok", "default_branch": branch, "release": "none", "prerelease": False,
               "open_prs": r["pullRequests"]["totalCount"], "open_issues": r["issues"]["totalCount"]}
        try:
            row["release"], row["prerelease"] = newest_release(
                r.get("releases") or {}, lambda after, owner=owner, name=name: release_page(run, owner, name, after))
        except (ToolError, AttributeError, TypeError) as e:
            row.update(release="unknown", release_reason=one_line(e))
        if not branch:
            row.update(ci="unknown", ci_reason="no default branch")
        else:
            try:
                runs = gh_json(run, f"repos/{repo}/actions/runs?branch={urllib.parse.quote(branch)}&status=completed&per_page=1")
                last = (runs.get("workflow_runs") or [None])[0]
                if last is None:
                    row.update(ci="none")
                else:
                    row.update(ci=last.get("conclusion") or "unknown", ci_workflow=last.get("name") or "",
                               ci_at=local_time(last.get("updated_at")))
                    if not last.get("conclusion"):
                        row.update(ci_reason="the last completed run has no conclusion")
            except (ToolError, AttributeError, TypeError) as e:
                row.update(ci="unknown", ci_reason=one_line(e))
        rows.append(row)
    return {"state": "ok", "rows": rows}


def plain(cell):
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    return " ".join(cell.replace("**", "").replace("__", "").replace("`", "").split())


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line)]


SEPARATOR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def tables(text):
    """Yields (header cells, body rows) of every pipe table in a Markdown text."""
    lines = text.splitlines()
    i = 0
    while i < len(lines) - 1:
        if lines[i].lstrip().startswith("|") and SEPARATOR.match(lines[i + 1].strip()):
            header = [plain(c) for c in split_row(lines[i])]
            body = []
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                body.append(split_row(lines[i]))
                i += 1
            yield header, body
        else:
            i += 1


def status_column(header):
    for n, cell in enumerate(header):
        if cell.lower() in ("status", "state"):
            return n
    return None


def trim(text, limit=STATUS_TRIM):
    text = plain(text)
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "\u2026"


def collect_handoff(cfg, run):
    h = cfg.get("handoff") or {}
    repo, issue, comment = h.get("repo"), h.get("issue"), h.get("comment_id")
    if not isinstance(repo, str) or not REPO.match(repo):
        return unknown("handoff.repo is not an owner/repo name")
    if isinstance(comment, int) and not isinstance(comment, bool) and comment > 0:
        path = f"repos/{repo}/issues/comments/{comment}"
    elif isinstance(issue, int) and not isinstance(issue, bool) and issue > 0:
        path = f"repos/{repo}/issues/{issue}"
    else:
        return unknown("handoff needs an issue or a comment_id")
    try:
        body = gh_json(run, path).get("body") or ""
    except (ToolError, AttributeError) as e:
        return unknown(e)
    first = str(h.get("first_column") or "").lower()
    found = [t for t in tables(body) if status_column(t[0]) is not None]
    chosen = next((t for t in found if t[0][0].lower() == first), found[0] if found else None)
    if chosen is None:
        return unknown("the handoff text has no table with a Status or State column")
    header, body_rows = chosen
    col = status_column(header)
    rows = [{"item": trim(r[0], 80), "status": trim(r[col]) if col < len(r) else ""} for r in body_rows if r and r[0]]
    source = f"{repo}#{issue}" if issue else repo
    return {"state": "ok", "source": source, "columns": [header[0], header[col]], "rows": rows}


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def collect_billing(cfg, run, now):
    b = cfg.get("billing") or {}
    user = b.get("user")
    if not isinstance(user, str) or not GH_USER.match(user):
        return unknown("billing.user is not set")
    try:
        data = gh_json(run, f"/users/{user}/settings/billing/usage?year={now.year}&month={now.month}")
        items = data.get("usageItems")
        if not isinstance(items, list):
            raise ToolError("the answer has no usageItems")
    except (ToolError, AttributeError) as e:
        return unknown(e)
    copilot = [i for i in items if isinstance(i, dict) and re.search(r"(?i)copilot", str(i.get("product", "")))]
    credits = sum(number(i.get("quantity", i.get("grossQuantity"))) for i in copilot)
    gross = sum(number(i.get("grossAmount")) for i in copilot)
    net = sum(number(i.get("netAmount")) for i in copilot)
    included = number(b.get("included_credits"))
    return {"state": "ok", "period": f"{now.year:04d}-{now.month:02d}", "items": len(copilot),
            "credits": round(credits, 2), "gross": round(gross, 2), "net": round(net, 2),
            "included_credits": included, "credits_left": round(included - credits, 2)}


def remote_script(unit, ollama_port):
    """Read-only: is-active, list-units, one GET on the workstation's loopback (curl's exit code if it fails), df."""
    return (f"echo @@owui; systemctl is-active {unit}; "
            "echo @@pg; systemctl list-units --type=service --all --no-legend --plain 'postgresql*'; "
            f"echo @@ollama; curl -s --max-time 5 http://127.0.0.1:{ollama_port}/api/version || echo curl exit $?; echo; "
            "echo @@df; df -h /")


def ollama_answer(lines, port):
    where = f"Ollama at 127.0.0.1:{port} on the workstation"
    if lines is None:
        return unknown("the workstation's answer has no Ollama part")
    text = " ".join(lines)
    failed = re.search(r"curl exit (\d+)$", text)
    if failed:
        code = int(failed[1])
        hint = CURL_EXITS.get(code)
        return unknown(f"{where} did not answer (curl exit {code}" + (f": {hint})" if hint else ")"))
    if not text:
        return unknown(f"{where} gave an empty answer")
    try:
        version = json.loads(text).get("version")
    except (ValueError, AttributeError):
        return unknown(f"{where} did not answer with JSON: {text}")
    return {"state": "ok", "version": str(version)} if version else unknown(f"{where} gave no version")


def parse_remote(out, ollama_port=11434):
    parts, key = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            key = line[2:].strip()
            parts[key] = []
        elif key is not None and line.strip():
            parts[key].append(line.strip())
    if "owui" not in parts:
        raise ToolError("the workstation's answer has no sections")
    pg = []
    for line in parts.get("pg", []):
        cols = line.split()
        if len(cols) >= 3 and cols[0].startswith("postgresql"):
            unit, active = cols[0], cols[2]
            pg.append({"state": "ok", "unit": unit, "active": active} if active == "active"
                      else unknown(f"{unit} is {active}, not active", unit=unit, active=active))
    ollama = ollama_answer(parts.get("ollama"), ollama_port)
    disk = unknown("df -h / printed no usable line")
    df = parts.get("df", [])
    if len(df) >= 2:
        cols = df[-1].split()
        if len(cols) >= 5:
            disk = {"state": "ok", "size": cols[1], "used": cols[2], "avail": cols[3], "use": cols[4]}
    return {"owui_unit": unit_answer(parts["owui"]), "postgres": pg or unknown("no postgresql unit"), "ollama": ollama,
            "disk_root": disk}


def unit_answer(lines):
    """The Open WebUI unit is `ok` only when `systemctl is-active` printed `active`."""
    if not lines:
        return unknown("no answer from systemctl is-active")
    if lines[0] == "active":
        return {"state": "ok", "status": "active"}
    return unknown(f"systemctl is-active printed {lines[0]}, not active", status=one_line(lines[0], 60))


def owui_version(http, url, direct):
    status, body = http(url.rstrip("/") + "/api/version", HTTP_TIMEOUT, direct)
    if status != 200:
        return {"state": "unknown", "reason": f"HTTP {status}"}
    try:
        version = json.loads(body).get("version")
    except (ValueError, AttributeError):
        return {"state": "unknown", "reason": "the answer is not JSON"}
    return {"state": "ok", "version": str(version)} if version else unknown("the answer has no version")


def http_url(value):
    return isinstance(value, str) and re.match(r"^https?://[^\s/?#]+", value) is not None


def collect_workstation(cfg, run, http):
    url = cfg.get("workstation_owui_url")
    if http_url(url):
        try:
            web = owui_version(http, url, True)
        except ToolError as e:
            web = unknown(e)
    else:
        web = unknown("workstation_owui_url is not set")
    alias, unit = cfg.get("workstation_ssh_alias"), cfg.get("workstation_owui_unit")
    port = cfg.get("workstation_ollama_port")
    if not isinstance(alias, str) or not SSH_ALIAS.match(alias):
        return unknown("workstation_ssh_alias is not set", owui_http=web)
    if not isinstance(unit, str) or not UNIT.match(unit):
        return unknown("workstation_owui_unit is not a unit name", owui_http=web)
    if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
        return unknown("workstation_ollama_port is not a port", owui_http=web)
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", alias, remote_script(unit, port)]
    try:
        rc, out, err = run(argv, SSH_TIMEOUT)
        if rc == 255:
            lines = [line for line in err.splitlines() if line.strip()]
            raise ToolError("ssh: " + (lines[-1] if lines else "exit 255"))
        facts = parse_remote(out, port)
    except ToolError as e:
        return unknown(e, owui_http=web)
    return {"state": "ok", **facts, "owui_http": web}


def docker_state(out):
    m = re.search(r"(?im)^\s*status\s*[:=]?\s+(\S+)", out)
    if m:
        return m[1].strip().lower()
    lines = [line for line in out.splitlines() if line.strip()]
    return one_line(lines[0], 60) if lines else None


def collect_laptop(cfg, run, http, env=None, exists=os.path.exists):
    env = os.environ if env is None else env
    windir = env.get("windir") or env.get("SystemRoot")
    if windir:
        found = exists(os.path.join(windir, "System32", "WindowsSandbox.exe"))
        sandbox = {"state": "ok", "status": "present" if found else "absent"}
    else:
        sandbox = unknown("neither windir nor SystemRoot is set, so WindowsSandbox.exe cannot be looked up")
    try:
        rc, out, err = run(["docker", "desktop", "status"], DOCKER_TIMEOUT)
        if rc == 0:
            status = docker_state(out)
            docker = {"state": "ok", "status": status} if status else unknown("docker desktop status printed nothing")
        elif re.search(r"(?i)is docker desktop running|not running", out + err):
            docker = {"state": "ok", "status": "not running"}
        else:
            docker = unknown(f"docker desktop status: exit {rc} {err or out}")
    except ToolError as e:
        docker = unknown(e)
    try:
        ollama = owui_version(http, "http://127.0.0.1:11434", True)
    except ToolError as e:
        ollama = unknown(e)
    url = cfg.get("thirdparty_owui_url")
    if not http_url(url):
        third = unknown("thirdparty_owui_url is not set")
    else:
        try:
            status, _ = http(url, HTTP_TIMEOUT, False)
            third = {"state": "ok", "http": status} if status < 500 else unknown(f"HTTP {status}", http=status)
        except ToolError as e:
            third = unknown(e)
    return {"state": "ok", "sandbox": sandbox, "docker": docker, "ollama": ollama,
            "python": {"state": "ok", "version": sys.version.split()[0]}, "thirdparty_owui": third}


def requirement_state(cell):
    cell = plain(cell).lower()
    return next((s for s in REQUIREMENT_STATES if cell.startswith(s.lower())), None)


def requirement_column(header, rows, name="status"):
    """The column named `name` (any case); without one, the first column whose filled cells mostly start with a known state."""
    wanted = name.strip().lower()
    for n, cell in enumerate(header):
        if cell.lower() == wanted:
            return n
    for n in range(len(header)):
        cells = [r[n] for r in rows if n < len(r) and plain(r[n])]
        if cells and 2 * sum(requirement_state(c) is not None for c in cells) > len(cells):
            return n
    return None


def count_requirements(text, column="status"):
    """Returns (rows counted by state, the header names the counts came from); a table without such a column is skipped."""
    counts = dict.fromkeys(REQUIREMENT_STATES, 0)
    used = []
    for header, rows in tables(text):
        col = requirement_column(header, rows, column)
        if col is None:
            continue
        if header[col] not in used:
            used.append(header[col])
        for r in rows:
            state = requirement_state(r[col]) if col < len(r) else None
            if state:
                counts[state] += 1
    return counts, used


def collect_requirements(cfg, run):
    sources = cfg.get("requirement_sources")
    if not isinstance(sources, list) or not sources:
        return unknown("no requirement_sources in the configuration")
    rows = []
    for s in sources:
        repo = s.get("repo") if isinstance(s, dict) else None
        path = s.get("path") if isinstance(s, dict) else None
        column = s.get("status_column", "status") if isinstance(s, dict) else "status"
        if not isinstance(repo, str) or not REPO.match(repo) or not isinstance(path, str) or not path or ".." in path:
            rows.append({"repo": str(repo), "path": str(path), **unknown("needs a repo and a path")})
            continue
        if not isinstance(column, str) or not column.strip():
            rows.append({"repo": repo, "path": path, **unknown("status_column must be a column name")})
            continue
        try:
            data = gh_json(run, f"repos/{repo}/contents/{urllib.parse.quote(path.lstrip('/'))}")
            if data.get("encoding") != "base64":
                raise ToolError("the file is not returned as base64 (too large or not a file)")
            text = base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
        except (ToolError, AttributeError, ValueError) as e:
            rows.append({"repo": repo, "path": path, **unknown(e)})
            continue
        counts, used = count_requirements(text, column)
        if not used:
            rows.append({"repo": repo, "path": path,
                         **unknown(f"no table has a {column.strip()} column or a column whose cells mostly start with "
                                   + ", ".join(REQUIREMENT_STATES))})
            continue
        rows.append({"repo": repo, "path": path, "state": "ok", "columns": used, "counts": counts,
                     "total": sum(counts.values())})
    return {"state": "ok", "rows": rows}


COLLECTORS = ("members", "handoff", "billing", "workstation", "laptop", "requirements")


def bounded(call, deadline):
    """Wraps run or http_get so no call outlives the collector's deadline: an overdue collector ends instead of lingering."""
    def wrapper(target, timeout, *args, **kwargs):
        left = deadline - time.monotonic()
        if left <= 0:
            raise ToolError("the collector's time limit was reached")
        return call(target, min(timeout, left), *args, **kwargs)
    return wrapper


def collect_all(cfg, run=default_run, http=default_http_get, now=None, env=None, exists=os.path.exists, timeouts=None):
    """Runs every collector in parallel; each one is bounded by its own timeout and contained by its own try.

    The workers are daemon threads, so `status` exits once every section has an answer or has timed out.
    """
    now = now or datetime.now().astimezone()
    timeouts = timeouts or COLLECTOR_TIMEOUT
    start = time.monotonic()

    def r(name):
        return bounded(run, start + timeouts[name])

    def h(name):
        return bounded(http, start + timeouts[name])

    jobs = {
        "members": lambda: collect_members(cfg, r("members")),
        "handoff": lambda: collect_handoff(cfg, r("handoff")),
        "billing": lambda: collect_billing(cfg, r("billing"), now),
        "workstation": lambda: collect_workstation(cfg, r("workstation"), h("workstation")),
        "laptop": lambda: collect_laptop(cfg, r("laptop"), h("laptop"), env, exists),
        "requirements": lambda: collect_requirements(cfg, r("requirements")),
    }
    finished = {}

    def timed(name, job):
        try:
            result = job()
        except Exception as e:  # a collector bug must not stop the others
            result = unknown(f"{type(e).__name__}: {e}")
        done = time.monotonic()
        result["took_ms"] = int((done - start) * 1000)
        finished[name] = (result, done)

    threads = {name: threading.Thread(target=timed, args=(name, jobs[name]), name=f"collector-{name}", daemon=True)
               for name in COLLECTORS}
    for thread in threads.values():
        thread.start()
    sections = {}
    for name in COLLECTORS:
        deadline = start + timeouts[name]
        threads[name].join(max(0.0, deadline - time.monotonic()))
        result, done = finished.get(name, (None, None))
        # Each section is judged against its own deadline, whatever order the answers arrive in.
        sections[name] = result if result is not None and done <= deadline else unknown(f"timed out after {timeouts[name]} s")
    return {"schema": 1, "version": __version__, "date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M:%S"),
            "sections": sections}


def write_files(doc, html_text, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in (("status.json", json.dumps(doc, indent=2, ensure_ascii=False) + "\n"), ("status.html", html_text)):
        config.write_atomic(folder / name, data.encode("utf-8"))
    return folder
