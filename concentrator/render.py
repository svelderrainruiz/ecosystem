"""Renders a status document as a short text summary and as the HTML page (it reloads itself every 60 s).

`public(doc, mask)` is the public view of a document, for an audience: billing keeps only its level, the handoff only its two columns
and its repository's label, the workstation and the laptop only names, up/down and versions; every private repository shows as its
alias or PRIVATE_n (see masking.py). The collectors are not involved.
"""
import html
import re

from concentrator import masking

TITLES = {"members": "Members", "handoff": "Handoff (#372)", "billing": "Copilot billing", "workstation": "Workstation",
          "laptop": "Laptop", "requirements": "Requirements"}
PUBLIC_HIDDEN = "details are hidden in the public view"
# Shown as they are in the public view; every other section is reduced or hidden.
PUBLIC_AS_IS = ("members", "requirements")
BILLING_WARN = 0.8
UP_CLASS = {"up": "ok", "down": "bad", "ok": "ok", "warn": "unknown", "over": "bad"}
LINK = re.compile(r"(?i)\b(?:https?|ssh|ftp)://\S+")
IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
# Comment and run ids are long numbers; issue and PR numbers are short and stay.
LONG_ID = re.compile(r"\b\d{7,}\b")


def scrub(text):
    return LONG_ID.sub("[id]", IPV4.sub("[address]", LINK.sub("[link]", str(text))))


def _hidden():
    return {"state": "unknown", "reason": PUBLIC_HIDDEN}


def _updown(value):
    if not isinstance(value, dict):
        return "unknown"
    return "up" if value.get("state") == "ok" else "down"


def _item(name, state, source=None):
    item = {"name": name, "state": state}
    if state == "up" and isinstance(source, dict) and source.get("version"):
        item["version"] = scrub(source["version"])
    return item


def billing_level(section):
    """over: paid beyond the included credits; warn: BILLING_WARN of them used; ok otherwise."""
    credits, included, net = (section.get(k) or 0 for k in ("credits", "included_credits", "net"))
    if net > 0 or credits > included:
        return "over"
    if included > 0 and credits >= BILLING_WARN * included:
        return "warn"
    return "ok"


def _public_billing(s):
    if s.get("state") != "ok":
        return _hidden()
    try:
        return {"state": billing_level(s)}
    except TypeError:
        return _hidden()


def _public_handoff(s):
    if s.get("state") != "ok":
        return _hidden()
    return {"state": "ok", "columns": [scrub(c) for c in (s.get("columns") or [])[:2]],
            "rows": [{"item": scrub(r.get("item", "")), "status": scrub(r.get("status", ""))} for r in s.get("rows") or []]}


def _public_workstation(s):
    web, ok = s.get("owui_http"), s.get("state") == "ok"
    if ok:
        owui = "up" if _updown(web) == "up" or _updown(s.get("owui_unit")) == "up" else "down"
        pg = s.get("postgres")
        postgres = "up" if isinstance(pg, list) and pg and all(_updown(p) == "up" for p in pg) else "down"
        ollama = _updown(s.get("ollama"))
    else:
        owui, postgres, ollama = _updown(web) if web else "unknown", "unknown", "unknown"
    out = {"state": "ok" if ok else "unknown", "components": [
        _item("Open WebUI", owui, web), _item("PostgreSQL", postgres), _item("Ollama", ollama, s.get("ollama"))]}
    if not ok:
        out["reason"] = PUBLIC_HIDDEN
    return out


def _public_laptop(s):
    ok = s.get("state") == "ok"
    sandbox = s.get("sandbox")
    sandbox = {"present": "up", "absent": "down"}.get(sandbox.get("status"), "unknown") if ok and _updown(sandbox) == "up" else "unknown"
    docker = s.get("docker")
    if ok and isinstance(docker, dict) and docker.get("state") == "ok":
        docker = "up" if docker.get("status") == "running" else "down"
    else:
        docker = "unknown"
    python = s["python"] if ok and _updown(s.get("python")) == "up" else None
    out = {"state": "ok" if ok else "unknown", "components": [
        _item("Windows Sandbox", sandbox), _item("Docker Desktop", docker),
        _item("Ollama", _updown(s.get("ollama")) if ok else "unknown", s.get("ollama")),
        _item("Python", "up" if python else "unknown", python),
        _item("Laptop Open WebUI", _updown(s.get("thirdparty_owui")) if ok else "unknown")]}
    if not ok:
        out["reason"] = PUBLIC_HIDDEN
    return out


PUBLIC = {"billing": _public_billing, "handoff": _public_handoff, "workstation": _public_workstation, "laptop": _public_laptop}


def _label_rows(section, masker):
    """A masked repository keeps its counts and states; its release shows only as `yes`, `none` or `unknown`, without a reason."""
    rows = []
    for row in section.get("rows") or []:
        if isinstance(row, dict) and "repo" in row:
            name, abstract = masker.label(row["repo"])
            masked = masker.masked(row["repo"])
            row = {**row, "repo": name, **({"abstract": abstract} if abstract else {})}
            if masked and "release" in row:
                row["release"] = row["release"] if row["release"] in ("none", "unknown") else "yes"
                row.pop("prerelease", None)
                row.pop("release_reason", None)
        rows.append(row)
    return {**section, "rows": rows}


def public(doc, mask=None):
    """A new document for an audience; `doc` is left as it is. A section this view does not know is hidden.

    `mask` is a masking.RepoMask; without one, every repository is private."""
    masker = (mask or masking.RepoMask()).masker(doc)
    out = {k: v for k, v in doc.items() if k not in ("sections", "note")}
    out["view"] = "public"
    sections = {}
    for name, section in doc.get("sections", {}).items():
        if not isinstance(section, dict):
            sections[name] = _hidden()
        elif name in PUBLIC_AS_IS:
            sections[name] = _label_rows(section, masker)
        elif name in PUBLIC:
            sections[name] = PUBLIC[name](section)
        else:
            sections[name] = _hidden()
    handoff, full = sections.get("handoff"), doc["sections"].get("handoff")
    source = full.get("source") if isinstance(full, dict) else None
    if handoff and (source or masker.handoff):
        label, abstract = masker.label(source or masker.handoff)
        sections["handoff"] = {"state": handoff["state"], "repo": label, **({"abstract": abstract} if abstract else {}),
                               **{k: v for k, v in handoff.items() if k != "state"}}
    out["sections"] = {name: masker.scrub(section) for name, section in sections.items()}
    return out


def for_display(doc, display, mask=None):
    return public(doc, mask) if display == "public" else doc


def repo_text(row):
    return f"{row['repo']} ({row['abstract']})" if row.get("abstract") else str(row["repo"])


def _item_label(item):
    version = f" {item['version']}" if item.get("version") else ""
    return f"{item['name']}{version}: {item['state']}"


def _state(value):
    if isinstance(value, dict):
        if value.get("state") == "unknown":
            return f"unknown ({value.get('reason', '')})"
        for key in ("version", "status", "http"):
            if key in value:
                return f"HTTP {value[key]}" if key == "http" else str(value[key])
        return value.get("state", "")
    return str(value)


def _value_text(value):
    """A value with a state: its reason, version, status or HTTP code, or else its other fields (the root disk's sizes)."""
    if value.get("state") == "unknown" or any(k in value for k in ("version", "status", "http")):
        return _state(value)
    return ", ".join(f"{k} {v}" for k, v in value.items() if k != "state") or value.get("state", "")


def release_label(row):
    release = row.get("release", "")
    if release == "unknown" and row.get("release_reason"):
        return f"unknown: {row['release_reason']}"
    return f"{release} (pre-release)" if row.get("prerelease") else release


def summary(section, name):
    if "components" in section:
        return ", ".join(_item_label(i) for i in section["components"])
    if section.get("state") == "unknown":
        return f"unknown: {section.get('reason', '')}"
    if name == "members":
        rows = section["rows"]
        counts = {}
        for r in rows:
            key = r.get("ci", "unknown") if r.get("state") == "ok" else "unknown"
            counts[key] = counts.get(key, 0) + 1
        return f"{len(rows)} repos: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
    if name == "handoff":
        source = section.get("source") or (repo_text(section) if section.get("repo") else "")
        return f"{len(section['rows'])} rows" + (f" from {source}" if source else "")
    if name == "billing" and "credits" not in section:
        return f"Copilot usage {section.get('state', '')}"
    if name == "billing":
        return (f"{section['period']}: {section['credits']} credits used, {section['credits_left']} left of "
                f"{section['included_credits']}; gross {section['gross']:.2f}, net {section['net']:.2f}")
    if name == "workstation":
        pg = section.get("postgres", [])
        if isinstance(pg, list):
            down = [p.get("reason", "") for p in pg if _updown(p) != "up"]
            postgres = f"{len(pg) - len(down)}/{len(pg)} active" + (f" (unknown: {'; '.join(down)})" if down else "")
        else:
            postgres = _state(pg)
        disk = section.get("disk_root", {})
        root = f"/ {disk['use']} used" if "use" in disk else f"/ {_state(disk)}"
        return (f"open-webui {_state(section.get('owui_unit'))}, postgres {postgres}, ollama {_state(section.get('ollama'))}, "
                f"{root}, web {_state(section.get('owui_http', {}))}")
    if name == "laptop":
        return (f"sandbox {_state(section['sandbox'])}, docker {_state(section['docker'])}, ollama {_state(section['ollama'])}, "
                f"python {_state(section['python'])}, third-party Open WebUI {_state(section['thirdparty_owui'])}")
    if name == "requirements":
        parts = []
        for r in section["rows"]:
            if r.get("state") != "ok":
                parts.append(f"{repo_text(r)} {r['path']}: unknown ({r.get('reason', '')})")
            else:
                found = ", ".join(f"{v} {k}" for k, v in r["counts"].items() if v) or "0 rows"
                parts.append(f"{repo_text(r)} {r['path']}: {found}")
        return "; ".join(parts)
    return section.get("state", "")


def text(doc):
    view = ", public view" if doc.get("view") == "public" else ""
    lines = [f"Ecosystem status {doc['time']} ({doc['date']}), concentrator {doc['version']}{view}"]
    if doc.get("note"):
        lines.append(f"  note: {doc['note']}")
    for name, section in doc["sections"].items():
        lines.append(f"  {name:<13}{section.get('state', ''):<9}{summary(section, name)}")
    return "\n".join(lines) + "\n"


def _e(value):
    return html.escape(str(value), quote=True)


class Raw(str):
    """A table cell that is already HTML."""


def _repo_cell(row):
    """The repository's shown name; an alias carries its abstract as small text and as a tooltip. Never a link."""
    if not row.get("abstract"):
        return row["repo"]
    return Raw(f'<span title="{_e(row["abstract"])}">{_e(row["repo"])}</span><br><small class="abstract">{_e(row["abstract"])}</small>')


def _cell(c):
    if isinstance(c, tuple):
        return f'<td class="{_e(c[1])}">{_e(c[0])}</td>'
    return f"<td>{c}</td>" if isinstance(c, Raw) else f"<td>{_e(c)}</td>"


def _table(header, rows):
    out = ["<table><thead><tr>", *(f"<th>{_e(h)}</th>" for h in header), "</tr></thead><tbody>"]
    for row in rows:
        out.append("<tr>" + "".join(_cell(c) for c in row) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _ci(row):
    if row.get("state") != "ok":
        return (f"unknown: {row.get('reason', '')}", "unknown")
    ci = row.get("ci", "unknown")
    if ci == "unknown" and row.get("ci_reason"):
        return (f"unknown: {row['ci_reason']}", "unknown")
    return (ci, {"success": "ok", "failure": "bad", "cancelled": "bad", "timed_out": "bad"}.get(ci, "unknown"))


def _body(name, s):
    if "components" in s:
        return _table(("Item", "Version", "State"), [(i["name"], i.get("version", ""), (i["state"], UP_CLASS.get(i["state"], "unknown")))
                                                    for i in s["components"]])
    if s.get("state") == "unknown" and not s.get("owui_http"):
        return f'<p class="unknown">unknown: {_e(s.get("reason", ""))}</p>'
    if name == "billing" and "credits" not in s:
        return f'<p class="{UP_CLASS.get(s.get("state"), "unknown")}">Copilot usage: {_e(s.get("state", ""))}</p>'
    if name == "members":
        rows = [(_repo_cell(r), _ci(r), r.get("ci_workflow", ""), r.get("ci_at", ""), release_label(r),
                 r.get("open_prs", ""), r.get("open_issues", "")) for r in s["rows"]]
        return _table(("Repository", "Last CI run (default branch)", "Workflow", "At (local)", "Latest release", "Open PRs",
                       "Open issues"), rows)
    if name == "handoff":
        source = f"<p>From {_e(s['source'])}.</p>" if s.get("source") else ""
        if s.get("abstract"):
            source += f'<p><small class="abstract">{_e(s["abstract"])}</small></p>'
        return source + _table(s["columns"], [(r["item"], r["status"]) for r in s["rows"]])
    if name == "requirements":
        rows = []
        for r in s["rows"]:
            if r.get("state") != "ok":
                rows.append((_repo_cell(r), r["path"], "", (f"unknown: {r.get('reason', '')}", "unknown")))
            else:
                rows.append((_repo_cell(r), r["path"], ", ".join(r.get("columns", [])),
                             ", ".join(f"{v} {k}" for k, v in r["counts"].items() if v) or "0 rows"))
        return _table(("Repository", "File", "Column", "Rows by status"), rows)
    pairs = []
    if s.get("state") == "unknown":
        pairs.append(("ssh", (f"unknown: {s.get('reason', '')}", "unknown")))
    for key, value in s.items():
        if key in ("state", "reason", "took_ms"):
            continue
        if isinstance(value, list):
            value = (", ".join(f"{v.get('unit')} {v.get('active')}" if _updown(v) == "up" else f"unknown: {v.get('reason', '')}"
                               for v in value) or "none found",
                     "ok" if value and all(_updown(v) == "up" for v in value) else "unknown")
        elif isinstance(value, dict) and "state" not in value:
            value = ", ".join(f"{k} {v}" for k, v in value.items()) or "unknown"
        elif isinstance(value, dict):
            value = (_value_text(value), "unknown" if value.get("state") == "unknown" else "ok")
        pairs.append((key.replace("_", " "), value))
    return _table(("Item", "Value"), pairs)


def page(doc):
    parts = [
        "<!DOCTYPE html>", '<html lang="en"><head><meta charset="utf-8">', '<meta http-equiv="refresh" content="60">',
        f"<title>Ecosystem status {_e(doc['time'])}</title>",
        "<style>body{font-family:Segoe UI,sans-serif;margin:1.5em;color:#222}table{border-collapse:collapse;margin:.4em 0 1.2em}"
        "th,td{border:1px solid #ccc;padding:.25em .6em;text-align:left;vertical-align:top}th{background:#f2f2f2}"
        ".unknown{color:#8a5a00}.bad{color:#b00020}.ok{color:#1b5e20}h2{margin-bottom:.2em}.abstract{color:#555}</style>",
        "</head><body>",
        f"<h1>Ecosystem status</h1><p>Collected at {_e(doc['time'])} on {_e(doc['date'])} (laptop time). "
        f"Concentrator {_e(doc['version'])}. "
        + ("Public view: billing figures, the handoff's issue, private repositories' names and every host, address, port and "
           "unit are left out. "
           if doc.get("view") == "public" else "")
        + "This page reloads every 60 s; the data stays on this laptop.</p>",
    ]
    if doc.get("note"):
        parts.append(f'<p class="unknown">{_e(doc["note"])}</p>')
    for name, section in doc["sections"].items():
        title = TITLES.get(name, name)
        if name == "handoff" and doc.get("view") == "public":
            # The full title's issue number would point into the handoff repository.
            title = f"Handoff ({section['repo']})" if section.get("repo") else "Handoff"
        parts.append(f"<h2>{_e(title)}</h2>")
        parts.append(_body(name, section))
    parts.append("</body></html>\n")
    return "\n".join(parts)
