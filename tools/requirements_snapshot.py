#!/usr/bin/env python3
"""Build the public, commit-pinned ecosystem requirements snapshot; never publish.

  python -m tools.requirements_snapshot --out NEW_FILE
  python -m tools.requirements_snapshot --check-surface API_CSV TABLE [TABLE ...]

Only requirements/sources.json members are read. GitHub access is GET-only; it sends
GITHUB_TOKEN as a bearer token when that variable is set and is anonymous otherwise; a
token that is not visible ASCII is refused before any request is built. The token is never printed or written. Private repositories are refused. Unreadable member data is explicitly
unknown. API levels stop at L3 and remain heuristic, separate from alw-judge.
"""
import argparse
import base64
import binascii
import codecs
import csv
import http.client
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "requirements" / "ecosystem-requirements.schema.json").read_text(encoding="utf-8"))
SURFACE = "docs/requirements/api-surface.csv"
API_COLUMNS = ["ApiID", "Kind", "Name", "ReqIDs", "TestIDs"]
LEVELS = ("L0", "L1", "L2", "L3", "L4")
SUCCESS = {"success", "neutral", "skipped"}
CONCLUSIONS = set(SCHEMA["$defs"]["alw"]["properties"]["conclusion"]["enum"]) - {"none", "unknown", "pending"}
MAX_RESPONSE = 16 * 1024 * 1024
TOKEN = re.compile(r"[\x21-\x7e]+")
HTML_BLOCK_TAGS = (
    "address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|"
    "dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|"
    "iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|section|source|"
    "summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul"
)
HTML_BLOCKS = (
    (r"(?i)^ {0,3}<(?:script|pre|style)(?:\s|>|$)", r"(?i)</(?:script|pre|style)>"),
    (r"^ {0,3}<!--", r"-->"),
    (r"^ {0,3}<\?", r"\?>"),
    (r"^ {0,3}<![A-Z]", r">"),
    (r"^ {0,3}<!\[CDATA\[", r"\]\]>"),
    (rf"(?i)^ {{0,3}}</?(?:{HTML_BLOCK_TAGS})(?:\s|/?>|$)", r"^[ \t]*$"),
)
HTML_COMPLETE_TAG = (
    r"""^ {0,3}(?:<[A-Za-z][A-Za-z0-9-]*(?:\s+[A-Za-z_:][A-Za-z0-9_.:-]*"""
    r"""(?:\s*=\s*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?)*\s*/?>"""
    r"""|</[A-Za-z][A-Za-z0-9-]*\s*>)[ \t]*$"""
)


class SnapshotError(ValueError):
    pass


class TableError(SnapshotError):
    pass


class ReadError(RuntimeError):
    pass


def github_token():
    """Return GITHUB_TOKEN, or "" for an anonymous read; the refusal never contains the token."""
    token = os.environ.get("GITHUB_TOKEN", "")
    if token and not TOKEN.fullmatch(token):
        raise SnapshotError("GITHUB_TOKEN is malformed (it must be visible ASCII with no whitespace); nothing was fetched")
    return token


def local_text(path):
    data = path.read_bytes()
    try:
        # The non-incremental codec raises on a truncated BOM (EF or EF BB); the incremental one that read_text
        # uses returns "" for it. The newlines are translated as read_text translates them.
        return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as error:
        # utf-8-sig decodes the bytes after a BOM, so the error's offset excludes it.
        offset = error.start + (len(codecs.BOM_UTF8) if data.startswith(codecs.BOM_UTF8) else 0)
        raise ReadError(f"{path.name} is not UTF-8 text (byte 0x{data[offset]:02x} at offset {offset})") from None


def string(value, definition, label):
    if (not isinstance(value, str) or len(value) < definition.get("minLength", 0)
            or len(value) > definition.get("maxLength", sys.maxsize)
            or re.fullmatch(definition["pattern"], value) is None):
        raise TableError(f"invalid {label}")
    return value


def field(value, kind):
    return string(value, SCHEMA["$defs"][kind], kind)


def ids(value, kind):
    if not isinstance(value, str):
        raise TableError(f"missing {kind} cell")
    if value.strip() in {"", "-", "\u2014"}:
        return []
    values = [field(part.strip().removeprefix("`").removesuffix("`"), kind) for part in re.split("[;,]", value)]
    if len(set(values)) != len(values):
        raise TableError(f"duplicate {kind} in one cell")
    return values


def status_map(scale):
    if scale.get("schema") != "ecosystem-requirements-status-scale@1" or scale.get("fallback") != "other":
        raise SnapshotError("unsupported requirements status scale")
    result = {}
    for normalized, written in scale["scale"].items():
        if normalized not in {"verified", "partial", "specified"} or not isinstance(written, list):
            raise SnapshotError("invalid requirements status scale")
        for value in written:
            key = value.strip().casefold()
            if key in result:
                raise SnapshotError("ambiguous requirements status scale")
            result[key] = normalized
    return result


def markdown_cells(line):
    text = line.strip()
    cells, cell, escaped = [], [], False
    for char in text:
        if escaped:
            cell.extend([char] if char == "|" else ["\\", char])
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "|":
            cells.append("".join(cell).strip())
            cell = []
        else:
            cell.append(char)
    if escaped:
        cell.append("\\")
    cells.append("".join(cell).strip())
    if text.startswith("|"):
        cells.pop(0)
    if text.endswith("|") and cells[-1] == "":
        cells.pop()
    return cells


def table_rows(text, format_name, columns):
    if format_name == "csv":
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if reader.fieldnames is None or not set(columns).issubset(reader.fieldnames):
            raise TableError("requirements table is missing a declared column")
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise TableError("requirements table has duplicate columns")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise TableError("requirements table has a malformed CSV row")
            yield row
        return
    if format_name != "markdown":
        raise TableError("unsupported requirements table format")
    header, found, fence, html_end, paragraph = None, False, None, None, False
    lines = text.splitlines()
    delimiter_line = -1
    for index, line in enumerate(lines):
        if index == delimiter_line:
            continue
        if html_end is not None:
            if re.search(html_end, line):
                html_end = None
            continue
        match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence is not None:
            if (match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence)
                    and not match.group(2).strip(" \t")):
                fence = None
            continue
        if match and (match.group(1)[0] == "~" or "`" not in match.group(2)):
            header, fence, paragraph = None, match.group(1), False
            continue
        end = next((end for start, end in HTML_BLOCKS if re.match(start, line)), None)
        if end is None and not paragraph and re.fullmatch(HTML_COMPLETE_TAG, line):
            end = r"^[ \t]*$"
        if end is not None:
            header, paragraph = None, False
            html_end = None if re.search(end, line) else end
            continue
        cells = markdown_cells(line)
        # A body row may contain just one bare cell; blank lines and new blocks end the table.
        if not line.strip() or re.match(
            r"^ {0,3}(?:#{1,6}(?:\s|$)|>|`{3,}|~{3,}|(?:[-+*]|\d+[.)])(?:\s|$)|(?:[-*_][ \t]*){3,}$)",
            line,
        ):
            header, paragraph = None, False
            continue
        if header is not None:
            if len(cells) > len(header):
                raise TableError("requirements table has a malformed Markdown row")
            cells.extend([""] * (len(header) - len(cells)))
            yield dict(zip(header, cells))
        elif not line.expandtabs(4).startswith("    "):
            if set(columns).issubset(cells) and index + 1 < len(lines):
                following = lines[index + 1]
                delimiter = markdown_cells(following)
                if (not following.expandtabs(4).startswith("    ") and len(delimiter) == len(cells)
                        and all(re.fullmatch(r":?-+:?", cell) for cell in delimiter)):
                    if len(set(cells)) != len(cells):
                        raise TableError("requirements table has duplicate columns")
                    header, found, paragraph, delimiter_line = cells, True, False, index + 1
                    continue
            paragraph = True
    if not found:
        raise TableError("requirements table has no declared header")


def requirements(text, table, scale):
    columns = table["columns"]
    result, seen = [], set()
    for row in table_rows(text, table["format"], columns.values()):
        req_id = field(row[columns["id"]].strip().removeprefix("`").removesuffix("`"), "reqId")
        if req_id in seen:
            raise TableError("requirements table has duplicate requirement IDs")
        seen.add(req_id)
        written = string(row[columns["status"]], SCHEMA["$defs"]["row"]["properties"]["status"], "written status")
        result.append({
            "id": req_id, "status": written, "normalized": scale.get(written.strip().casefold(), "other"),
            "testIds": ids(row[columns["testIds"]], "testId"),
        })
    return result


def api_surface(text):
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if reader.fieldnames != API_COLUMNS:
        raise TableError("API surface header must be ApiID,Kind,Name,ReqIDs,TestIDs")
    result, seen = [], set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise TableError("API surface has a malformed CSV row")
        api_id = field(row["ApiID"].strip(), "apiId")
        if api_id in seen or row["Kind"] not in SCHEMA["$defs"]["element"]["properties"]["kind"]["enum"]:
            raise TableError("API surface has a duplicate ID or unsupported kind")
        seen.add(api_id)
        value = {"id": api_id, "kind": row["Kind"], "reqIds": ids(row["ReqIDs"], "reqId"),
                 "testIds": ids(row["TestIDs"], "testId")}
        if row["Name"]:
            value["name"] = string(row["Name"], SCHEMA["$defs"]["element"]["properties"]["name"], "API name")
        result.append(value)
    return result


class PublicGitHub:
    def __init__(self, allowed):
        self.allowed = set(allowed)

    def get(self, repository, suffix=""):
        if repository not in self.allowed:
            raise SnapshotError("repository is not in requirements/sources.json")
        field(repository, "repository")
        url = f"https://api.github.com/repos/{repository}{suffix}"
        request = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json", "User-Agent": "ecosystem-requirements-snapshot",
            "X-GitHub-Api-Version": "2022-11-28",
        }, method="GET")
        token = github_token()
        if token:
            # Unredirected: urllib does not forward it if GitHub redirects the read.
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError as error:
            error.close()
            raise ReadError(f"GitHub read failed with HTTP {error.code}") from error
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
            raise ReadError("GitHub read could not complete") from error
        if len(payload) > MAX_RESPONSE:
            raise ReadError("GitHub response exceeded the read limit")
        try:
            return json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ReadError("GitHub response is not valid JSON") from error

    def repository(self, repository):
        return self.get(repository)

    def commit(self, repository, branch):
        value = self.get(repository, "/commits/" + urllib.parse.quote(branch, safe=""))
        if not isinstance(value, dict) or not isinstance(value.get("sha"), str):
            raise ReadError("GitHub commit metadata is invalid")
        return value["sha"]

    def text(self, repository, path, commit):
        field(path, "path")
        field(commit, "commit")
        value = self.get(repository, "/contents/" + urllib.parse.quote(path, safe="/") + "?ref=" + commit)
        if not isinstance(value, dict) or value.get("type") != "file" or value.get("encoding") != "base64":
            raise ReadError("GitHub content is not a regular encoded file")
        try:
            return base64.b64decode(value["content"].replace("\n", ""), validate=True).decode("utf-8-sig")
        except (KeyError, AttributeError, binascii.Error, UnicodeDecodeError) as error:
            raise ReadError("GitHub file content cannot be decoded") from error

    def checks(self, repository, commit):
        field(commit, "commit")
        result, page = [], 1
        while True:
            value = self.get(repository, f"/commits/{commit}/check-runs?filter=all&per_page=100&page={page}")
            if not isinstance(value, dict) or not isinstance(value.get("check_runs"), list):
                raise ReadError("GitHub check runs have an invalid shape")
            batch = value["check_runs"]
            total = value.get("total_count")
            if type(total) is not int or total < 0:
                raise ReadError("GitHub check runs have an invalid count")
            result.extend(batch)
            if len(result) >= total:
                return result
            if not batch:
                raise ReadError("GitHub check run pagination ended early")
            page += 1


def check_summary(checks):
    if checks is None:
        return {"state": "unknown", "checkRuns": 0}, {"conclusion": "unknown"}
    conclusions, alw = [], []
    for check in checks:
        if not isinstance(check, dict) or type(check.get("id")) is not int or not isinstance(check.get("name"), str):
            raise ReadError("GitHub check run metadata is invalid")
        if check.get("status") == "completed" and check.get("conclusion") in CONCLUSIONS:
            conclusion = check["conclusion"]
        elif check.get("status") in {"queued", "in_progress", "waiting", "pending", "requested"}:
            conclusion = "pending"
        else:
            raise ReadError("GitHub check run state is invalid")
        conclusions.append(conclusion)
        if check["name"] == "alw-judge":
            alw.append((check["id"], conclusion))
    state = ("none" if not checks else "failed" if any(c not in SUCCESS | {"pending"} for c in conclusions)
             else "pending" if "pending" in conclusions else "passed")
    return {"state": state, "checkRuns": len(checks)}, {"conclusion": max(alw)[1] if alw else "none"}


def level_for(element, rows, ci):
    traced = element["reqIds"]
    if not traced or any(req not in rows for req in traced):
        return "L0"
    if ci["state"] != "passed" or any(not rows[req]["testIds"] for req in traced):
        return "L1"
    return "L3" if all(rows[req]["normalized"] == "verified" for req in traced) else "L2"


def source_members(sources):
    if sources.get("schema") != "ecosystem-requirements-sources@1" or not isinstance(sources.get("members"), list):
        raise SnapshotError("invalid requirements sources manifest")
    result = {}
    for source in sources["members"]:
        repository = field(source["repository"], "repository")
        if repository in result or source.get("visibility") != "public":
            raise SnapshotError("sources must name each public repository exactly once")
        if not isinstance(source.get("tables"), list) or not source["tables"]:
            raise SnapshotError("member has no requirements tables")
        for table in source["tables"]:
            field(table["path"], "path")
            if table.get("format") not in {"markdown", "csv"} or set(table["columns"]) != {"id", "status", "testIds"}:
                raise SnapshotError("invalid requirements table declaration")
        result[repository] = source
    return result


def build_member(repository, sources, client, scale):
    if repository not in sources:
        raise SnapshotError("repository is not in requirements/sources.json")
    source = sources[repository]
    member = {
        "repository": repository, "visibility": "public", "tables": [], "state": "unknown",
        "ci": {"state": "unknown", "checkRuns": 0}, "rows": [], "api": [], "level": "UNKNOWN",
        "distribution": dict.fromkeys(LEVELS, 0), "label": "heuristic", "alw": {"conclusion": "unknown"},
    }
    try:
        metadata = client.repository(repository)
        if not isinstance(metadata, dict):
            raise ReadError("repository metadata has an invalid shape")
        if metadata.get("private") is not False or metadata.get("visibility") != "public":
            raise SnapshotError("refusing a non-public repository")
        if not isinstance(metadata.get("full_name"), str) or metadata["full_name"].casefold() != repository.casefold():
            raise SnapshotError("repository metadata names a different, unlisted repository")
        branch = metadata.get("default_branch")
        if not isinstance(branch, str) or not branch:
            raise ReadError("repository has no readable default branch")
        member["commit"] = field(client.commit(repository, branch), "commit")
        rows = []
        for table in source["tables"]:
            rows.extend(requirements(client.text(repository, table["path"], member["commit"]), table, scale))
        if len({row["id"] for row in rows}) != len(rows):
            raise TableError("requirements tables repeat a requirement ID")
    except (ReadError, TableError, csv.Error) as error:
        member.update(stateReason=str(error), levelReason="the member requirements could not be read")
        return member

    member.update(state="read", rows=rows, tables=[{key: table[key] for key in ("path", "format")} for table in source["tables"]])
    try:
        member["ci"], member["alw"] = check_summary(client.checks(repository, member["commit"]))
    except ReadError as error:
        print(f"{repository}: check-run evidence unavailable: {error}", file=sys.stderr)
        member["ci"], member["alw"] = check_summary(None)
    try:
        elements = api_surface(client.text(repository, SURFACE, member["commit"]))
    except (ReadError, TableError, csv.Error) as error:
        member["levelReason"] = f"API surface unavailable: {error}"
        return member
    if not elements:
        member["levelReason"] = "the API surface declares no elements"
        return member
    by_id = {row["id"]: row for row in rows}
    for element in elements:
        element["level"] = level_for(element, by_id, member["ci"])
        member["distribution"][element["level"]] += 1
    member.update(api=elements, level=min(element["level"] for element in elements))
    return member


def build_snapshot(sources, scale, client, builder_commit, built_at):
    declared = source_members(sources)
    return {
        "schema": "ecosystem-requirements@1", "scope": "public",
        "builtAt": field(built_at, "utc"),
        "builder": {"repository": "svelderrainruiz/ecosystem", "commit": field(builder_commit, "commit")},
        "members": [build_member(repository, declared, client, status_map(scale)) for repository in declared],
    }


def check_surface(surface, table_paths, scale):
    """Check SURFACE against the rows of every table in TABLE_PATHS, merged by ID as build_member merges a member's
    tables: an ID that two tables repeat is refused."""
    tables = []
    for table_path in table_paths:
        suffix = table_path.suffix.lower()
        if suffix not in {".csv", ".md"}:
            raise SnapshotError("requirements table must be CSV or Markdown")
        tables.append((table_path, {"format": "csv" if suffix == ".csv" else "markdown",
                                    "columns": {"id": "ReqID" if suffix == ".csv" else "ID", "status": "Status",
                                                "testIds": "TestID"}}))
    rows = {}
    for table_path, table in tables:
        for row in requirements(local_text(table_path), table, status_map(scale)):
            if row["id"] in rows:
                raise TableError("requirements tables repeat a requirement ID")
            rows[row["id"]] = row
    elements = api_surface(local_text(surface))
    if any(req not in rows for element in elements for req in element["reqIds"]):
        raise SnapshotError("API surface traces a requirement absent from the table")
    return len(elements)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new local snapshot file; never uploaded")
    mode.add_argument("--check-surface", nargs="+", type=Path, metavar="PATH",
                      help="API_CSV TABLE [TABLE ...]: one local surface against the rows of every table, merged by ID")
    args = parser.parse_args(argv)
    if args.check_surface and len(args.check_surface) < 2:
        parser.error("--check-surface needs API_CSV and at least one requirements TABLE")
    try:
        scale = json.loads((ROOT / "requirements" / "status-scale.json").read_text(encoding="utf-8"))
        if args.check_surface:
            count = check_surface(args.check_surface[0], args.check_surface[1:], scale)
            print(f"requirements surface: PASS ({count} API elements)")
            return 0
        github_token()
        sources = json.loads((ROOT / "requirements" / "sources.json").read_text(encoding="utf-8"))
        client = PublicGitHub(source_members(sources))
        commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        snapshot = build_snapshot(sources, scale, client, commit, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        with args.out.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(snapshot, indent=2, sort_keys=True, ensure_ascii=True) + "\n")
        unknown = sum(member["state"] == "unknown" or member["level"] == "UNKNOWN" for member in snapshot["members"])
        print(f"requirements snapshot: {len(snapshot['members'])} public members; {unknown} with unknown data")
        return 0
    except (SnapshotError, ReadError, OSError, csv.Error, json.JSONDecodeError, subprocess.CalledProcessError) as error:
        print(f"requirements snapshot refused: {' '.join(str(error).splitlines())}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
