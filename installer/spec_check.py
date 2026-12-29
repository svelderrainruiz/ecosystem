"""Machine-checked specification validator for docs/installer-spec/ (ARCH-15; INST-REQ-065, INST-REQ-090).

Verifies:
  1. Titles, relative links & forbidden tokens across every Markdown document in docs/installer-spec/ (INST-REQ-065).
  2. Unique requirement rows in srs.md with normative modal verbs (`shall` / `must`) and singular rule hygiene (INST-REQ-065).
  3. Complete bidirectional traceability across srs.md, rtm.csv, rtm.md, test-plan.md, and decisions.md (INST-REQ-090).
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
import re
import sys

DEFAULT_SPEC_DIR = Path(__file__).resolve().parent.parent / "docs" / "installer-spec"
REQ_ROW_RE = re.compile(r"^\|\s*(INST-REQ-\d{3})\s*\|(.+)$")
TC_ID_RE = re.compile(r"\bINST-TC-\d{3}\b")
DEC_ID_RE = re.compile(r"\bD-(?:R\d+-\d+|F\d+|A\d+|\d+)\b")
MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)#\s]+)(?:#[^)]+)?\)")
NORMATIVE_RE = re.compile(r"\b(?:shall|must)\b", re.I)
FORBIDDEN_TOKENS = ("TODO_REPLACE_ME", "FIXME_UNRESOLVED", "BEGIN RSA PRIVATE KEY", "ghp_")


class SpecCheckError(Exception):
    """Raised when docs/installer-spec/ violates INST-REQ-065 or INST-REQ-090."""


def _strip_fenced_code(md_text: str) -> str:
    out: list[str] = []
    in_fence = False
    for ln in md_text.splitlines():
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(ln)
    return "\n".join(out)


def check_spec_folder(spec_dir: Path = DEFAULT_SPEC_DIR) -> dict[str, int]:
    spec_dir = Path(spec_dir)
    if not spec_dir.is_dir():
        raise SpecCheckError(f"missing specification directory: {spec_dir}")

    md_files = sorted(spec_dir.glob("*.md"))
    if not md_files:
        raise SpecCheckError("specification directory contains no Markdown files")

    for md_p in md_files:
        raw_text = md_p.read_text(encoding="utf-8")
        first_non_empty = next((ln.strip() for ln in raw_text.splitlines() if ln.strip()), "")
        if not first_non_empty.startswith("# "):
            raise SpecCheckError(f"{md_p.name} lacks a top-level '# ' title heading")
        for tok in FORBIDDEN_TOKENS:
            if tok in raw_text:
                raise SpecCheckError(f"{md_p.name} contains forbidden token {tok!r}")
        prose_text = _strip_fenced_code(raw_text)
        for m in MD_LINK_RE.finditer(prose_text):
            target = m.group(1).strip()
            if not target or target.startswith(("http" + "://", "https" + "://", "mailto:")):
                continue
            resolved = (md_p.parent / target).resolve()
            if not resolved.exists():
                raise SpecCheckError(f"{md_p.name} has broken relative link {target!r}")

    srs_p = spec_dir / "srs.md"
    rtm_csv_p = spec_dir / "rtm.csv"
    rtm_md_p = spec_dir / "rtm.md"
    tp_p = spec_dir / "test-plan.md"
    dec_p = spec_dir / "decisions.md"
    for req_p in (srs_p, rtm_csv_p, rtm_md_p, tp_p, dec_p):
        if not req_p.is_file():
            raise SpecCheckError(f"missing required specification artifact: {req_p.name}")

    srs_reqs: dict[str, str] = {}
    for ln in srs_p.read_text(encoding="utf-8").splitlines():
        m = REQ_ROW_RE.match(ln)
        if m:
            rid = m.group(1)
            body = m.group(2)
            if rid in srs_reqs:
                raise SpecCheckError(f"duplicate requirement ID in srs.md: {rid}")
            if not NORMATIVE_RE.search(body):
                raise SpecCheckError(f"{rid} in srs.md lacks a normative 'shall' clause")
            srs_reqs[rid] = body

    if not srs_reqs:
        raise SpecCheckError("no INST-REQ-* rows found in srs.md")

    rtm_rows = list(csv.DictReader(io.StringIO(rtm_csv_p.read_text(encoding="utf-8"))))
    rtm_reqs = [r["Requirement"].strip() for r in rtm_rows]
    if set(rtm_reqs) != set(srs_reqs.keys()) or len(rtm_reqs) != len(srs_reqs):
        diff = set(rtm_reqs) ^ set(srs_reqs.keys())
        raise SpecCheckError(f"srs.md and rtm.csv requirement sets diverge: {sorted(diff)}")

    rtm_md_reqs = [m.group(1) for ln in rtm_md_p.read_text(encoding="utf-8").splitlines() if (m := REQ_ROW_RE.match(ln))]
    if rtm_md_reqs != rtm_reqs:
        raise SpecCheckError("rtm.md and rtm.csv requirement order or membership diverges")

    tp_tcs = set(TC_ID_RE.findall(tp_p.read_text(encoding="utf-8")))
    rtm_tcs: set[str] = set()
    for r in rtm_rows:
        tcs = set(TC_ID_RE.findall(r.get("TestID", "")))
        if not tcs:
            raise SpecCheckError(f"{r['Requirement']} in rtm.csv has no traced INST-TC-* TestID")
        missing_tp = tcs - tp_tcs
        if missing_tp:
            raise SpecCheckError(f"{r['Requirement']} references undefined test case(s): {sorted(missing_tp)}")
        rtm_tcs.update(tcs)

    untraced_tcs = tp_tcs - rtm_tcs
    if untraced_tcs:
        raise SpecCheckError(f"test-plan.md contains untraced INST-TC-* IDs: {sorted(untraced_tcs)}")

    dec_defined = set(DEC_ID_RE.findall(dec_p.read_text(encoding="utf-8")))
    srs_decs = set(DEC_ID_RE.findall(srs_p.read_text(encoding="utf-8")))
    missing_decs = srs_decs - dec_defined
    if missing_decs:
        raise SpecCheckError(f"srs.md cites decisions missing from decisions.md: {sorted(missing_decs)}")

    return {
        "markdown_files": len(md_files),
        "requirements": len(srs_reqs),
        "test_cases": len(tp_tcs),
        "decisions_traced": len(srs_decs),
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if args and args[0] not in ("check",):
        print("usage: python -m installer.spec_check [check]", file=sys.stderr)
        return 2
    try:
        check_spec_folder()
    except SpecCheckError as exc:
        print(f"spec_check error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
