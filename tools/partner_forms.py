"""The procedure form of the filing kit, generated from its test file (ecosystem#216).

This script writes the GitHub issue form ``.github/ISSUE_TEMPLATE/partner-filing.yml`` from the filing kit's test
``filing/VM-TEST.md``. Every numbered step of the test becomes one task-list item of the form's procedure field, under its
step ID, so that a person and an agent that follow the same steps tick the same IDs in one issue. When the Spanish sibling
``filing/VM-TEST.es.md`` exists, each item also carries its Spanish text.

The form is generated. Never edit it by hand: change the test file, or this script, and run the script again.

    python3 tools/partner_forms.py            writes the form when its content differs from the file
    python3 tools/partner_forms.py --check    exit status 1 when the committed form differs from the generated one
    python3 tools/partner_forms.py --ids      prints the step IDs of the test file, one per line
    python3 tools/partner_forms.py --stamps   prints each step ID with the SHA-256 of its English text, for the Spanish file

A file that does not have the expected shape gives a message that names the file and the line or the step ID; nothing is
written and the exit status is 2. Standard library only, no network access, and the same files give the same bytes.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST = "filing/VM-TEST.md"
SPANISH = "filing/VM-TEST.es.md"
FORM = ".github/ISSUE_TEMPLATE/partner-filing.yml"
OTHER_FORM = ".github/ISSUE_TEMPLATE/installer-test-run.yml"
PUBLISHED = "requirements/published.json"
SELF = "tools/partner_forms.py"

STEP = re.compile(r"^(\d+)\. \*\*(FK-(\d+)\.(\d+))\*\* (.+)$")
HEADING = re.compile(r"^## (\d+)\. (.+)$")
NUMBERED = re.compile(r"^\d+\. ")
BOLD_ID = re.compile(r"\*\*(FK-\d+\.\d+)\*\*")
STAMP = re.compile(r"^   <!-- en-sha256: ([0-9a-f]{64}) -->$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class FormError(Exception):
    """A file does not have the shape this script needs. The message names the file and the line, or the step ID."""


def normal(data):
    """File bytes with CRLF changed to LF: every hash of a file is taken over these."""
    return data.replace(b"\r\n", b"\n")


def read(path):
    return normal(path.read_bytes()).decode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def text_sha(text):
    return sha256(text.encode("utf-8"))


def file_sha(path):
    """The SHA-256 of a file's bytes with CRLF changed to LF, or None when the file does not exist."""
    return sha256(normal(path.read_bytes())) if path.is_file() else None


def canonical(parts):
    """A step's text: the parts joined with one space, runs of spaces collapsed, the ends stripped."""
    return re.sub(r"[ \t]+", " ", " ".join(p for p in parts if p)).strip()


def parse(text, name, spanish=False):
    """The sections of a test file, each with its title and its steps (id, text and line; a Spanish step adds its stamp)."""
    sections = []
    section = None
    step = None
    parts = None
    fence = None
    stamp_at = None
    seen = {}
    for n, line in enumerate(text.split("\n"), 1):
        if stamp_at == n:
            m = STAMP.match(line)
            if not m:
                raise FormError(f"{name}:{n}: the line under the Spanish step {step['id']} is not its stamp "
                                f"(expected:   <!-- en-sha256: <64 lowercase hex> -->)")
            step["stamp"] = m.group(1)
            stamp_at = None
            continue
        if line.startswith("## "):
            if fence is not None:
                raise FormError(f"{name}:{n}: the code block opened at line {fence} has no closing fence")
            title = line[3:].strip()
            m = HEADING.match(line)
            if title == "Before you start":
                number = 0
            elif m:
                number = int(m.group(1))
            else:
                raise FormError(f"{name}:{n}: the heading is not a section of the procedure: {title}")
            section = {"number": number, "title": title, "steps": []}
            sections.append(section)
            step = parts = None
            continue
        m = STEP.match(line)
        if m:
            if fence is not None:
                raise FormError(f"{name}:{n}: the code block opened at line {fence} has no closing fence")
            if section is None:
                raise FormError(f"{name}:{n}: the step {m.group(2)} stands before the first section")
            step_id, step_number = m.group(2), int(m.group(1))
            if int(m.group(3)) != section["number"]:
                raise FormError(f"{name}:{n}: the step {step_id} is in section {section['number']}, but its ID says "
                                f"section {m.group(3)}")
            if int(m.group(4)) != step_number:
                raise FormError(f"{name}:{n}: the step {step_id} is item {step_number}, but its ID says step "
                                f"{m.group(4)}")
            if step_id in seen:
                raise FormError(f"{name}:{n}: the step {step_id} is already at line {seen[step_id]}")
            seen[step_id] = n
            step = {"id": step_id, "line": n, "parts": [m.group(5)]}
            parts = step["parts"]
            section["steps"].append(step)
            if spanish:
                stamp_at = n + 1
            continue
        if NUMBERED.match(line) and section is not None:
            raise FormError(f"{name}:{n}: a numbered item that is not a step line (a step line starts `1. "
                            f"**FK-<section>.<step>** `)")
        if BOLD_ID.search(line) and section is not None:
            raise FormError(f"{name}:{n}: a bold step ID on a line that is not a numbered step: {BOLD_ID.search(line).group(1)}")
        if line.startswith(" ") or not line.strip():
            trimmed = line.strip()
            if trimmed == "```":
                fence = None if fence is not None else n
            elif fence is not None and step is not None:
                parts.append(f"`{trimmed}`")
            elif trimmed and step is not None:
                parts.append(trimmed)
    if fence is not None:
        raise FormError(f"{name}: the code block opened at line {fence} has no closing fence")
    if stamp_at is not None:
        raise FormError(f"{name}: the Spanish step {step['id']} has no stamp line under it")
    for s in sections:
        for st in s["steps"]:
            st["text"] = canonical(st.pop("parts"))
    return sections


def steps(sections):
    return [st for s in sections for st in s["steps"]]


def pair(english, spanish_sections):
    """The Spanish text of each English step ID, after checking the Spanish file against the English one."""
    spanish = steps(spanish_sections)
    en_ids = [st["id"] for st in english]
    es_ids = [st["id"] for st in spanish]
    texts = {}
    for st in english:
        texts[st["id"]] = None
    for st in spanish:
        if st["id"] not in texts:
            raise FormError(f"{SPANISH}: the Spanish step {st['id']} has no English step")
        if st["stamp"] is None:
            raise FormError(f"{SPANISH}: the Spanish step {st['id']} has no en-sha256 stamp")
    for st in english:
        if st["id"] not in es_ids:
            raise FormError(f"{SPANISH}: the English step {st['id']} has no Spanish step")
    expected = [i for i in en_ids if i in es_ids]
    for n, step_id in enumerate(es_ids):
        if step_id != expected[n]:
            raise FormError(f"{SPANISH}: the Spanish step {step_id} is out of order (after {es_ids[n - 1] if n else 'nothing'}, "
                            f"the English file has {expected[n] if n < len(expected) else 'no step'} there)")
    for st in spanish:
        en = next(e for e in english if e["id"] == st["id"])
        if st["stamp"] != text_sha(en["text"]):
            raise FormError(f"{SPANISH}: the stamp of the Spanish step {st['id']} is not the SHA-256 of the English "
                            f"step (stamp {st['stamp']}, expected {text_sha(en['text'])})")
        texts[st["id"]] = st["text"]
    return texts


def published_sha(root):
    """The newest entry's sha256 in requirements/published.json (a JSON list, the newest entry last), or None."""
    path = root / PUBLISHED
    if not path.is_file():
        return None
    try:
        data = json.loads(read(path))
    except ValueError as e:
        raise FormError(f"{PUBLISHED}: not JSON ({e})")
    if not isinstance(data, list) or not data or not isinstance(data[-1], dict) or not HEX64.match(str(data[-1].get("sha256", ""))):
        raise FormError(f"{PUBLISHED}: not a list of entries whose last one holds a lowercase 64-hex sha256")
    return data[-1]["sha256"]


def privacy_block(other_form):
    """The checkboxes block with id privacy of the other procedure form, word for word."""
    lines = other_form.split("\n")
    for i, line in enumerate(lines):
        if line == "  - type: checkboxes" and i + 1 < len(lines) and lines[i + 1] == "    id: privacy":
            block = []
            for l in lines[i:]:
                if block and l.startswith("  - type:"):
                    break
                block.append(l)
            while block and not block[-1]:
                block.pop()
            labels = [n for n, l in enumerate(block) if l.startswith("        - label:")]
            if not labels or any(n + 1 == len(block) or block[n + 1] != "          required: true" for n in labels):
                raise FormError(f"{OTHER_FORM}: the privacy block has an option that is not required")
            return block
    raise FormError(f"{OTHER_FORM}: it has no checkboxes block with id privacy")


def quoted(text):
    """A double-quoted YAML scalar (JSON string quoting is valid YAML)."""
    return json.dumps(text, ensure_ascii=False)


def render(sections, spanish, hashes, privacy):
    out = []

    def block(lines, indent=8):
        out.extend((" " * indent + l) if l else "" for l in lines)

    out += [
        "name: Filing kit run",
        f"description: {quoted('One run of the filing kit (filing/VM-TEST.md). The steps of the test are ticked in the issue.')}",
        'title: "Filing kit run: "',
        'labels: ["partner-run", "procedure:filing"]',
        "body:",
        "  - type: markdown",
        "    attributes:",
        "      value: |",
    ]
    block([
        "One issue per run. Run the kit only in Windows Sandbox or in a VM you can throw away, never on your real system.",
        "Tick each step as you do it. The steps are the test `filing/VM-TEST.md`, and they are the same for a person and "
        "for an agent.",
        "Never post user names, host names, paths, serial numbers or customer data.",
    ])
    inputs = [
        ("input", "kit-folder", "Kit folder", "The kit folder name: 12 lowercase hex digits.", "0123456789ab"),
        ("input", "setup-sha256", "ecosystem-filing-setup.exe sha256", "The `ecosystem-filing-setup.exe` line of the kit's SHA256SUMS.", None),
        (None, "where", "Where it ran", None, None),
        ("input", "windows", "Windows edition and build", "From `winver` inside the sandbox or the VM.", "Windows 11 Pro 26100"),
        ("input", "labview", "LabVIEW", "The LabVIEW version and bitness, or \"none\" in Windows Sandbox.", None),
        ("input", "vipm", "VIPM", "The VIPM edition, or \"none\" in Windows Sandbox.", None),
    ]
    for kind, ident, label, description, placeholder in inputs:
        if kind is None:
            out += ["  - type: dropdown", f"    id: {ident}", "    attributes:", f"      label: {quoted(label)}", "      options:",
                    "        - Windows Sandbox", "        - Windows VM", "        - Other"]
        else:
            out += [f"  - type: {kind}", f"    id: {ident}", "    attributes:", f"      label: {quoted(label)}",
                    f"      description: {quoted(description)}"]
            if placeholder:
                out.append(f"      placeholder: {quoted(placeholder)}")
        out += ["    validations:", "      required: true"]
    out += ["  - type: textarea", "    id: procedure", "    attributes:",
            f"      label: {quoted('Procedure: tick each step when it is done')}",
            f"      description: {quoted('The steps of `filing/VM-TEST.md`, each with its step ID. Tick a step when it is done; '
                                          'write what you saw, if anything, under its line.')}",
            "      value: |"]
    lines = []
    for section in sections:
        lines += [f"**{section['title']}**", ""]
        for st in section["steps"]:
            lines.append(f"- [ ] **{st['id']}** {st['text']}")
            if spanish.get(st["id"]):
                lines.append("  " + spanish[st["id"]])
        lines.append("")
    out_stamp = (f"procedure {TEST} sha256 {hashes['test']} · spanish sha256 {hashes['spanish'] or 'none'} · "
                 f"requirements snapshot sha256 {hashes['published'] or 'none'} · generator sha256 {hashes['generator']}")
    lines.append(out_stamp)
    block(lines)
    out += ["    validations:", "      required: true"]
    out += privacy
    return "\n".join(out) + "\n"


def build(root):
    """The form's text, generated from the files under root."""
    sections = parse(read(root / TEST), TEST)
    spanish_path = root / SPANISH
    spanish = pair(steps(sections), parse(read(spanish_path), SPANISH, spanish=True)) if spanish_path.is_file() else {}
    if not (root / SELF).is_file():
        raise FormError(f"{SELF}: the file is missing")
    return render(sections, spanish, {
        "test": file_sha(root / TEST),
        "spanish": file_sha(spanish_path),
        "published": published_sha(root),
        "generator": file_sha(root / SELF),
    }, privacy_block(read(root / OTHER_FORM)))


def main(argv=None, root=ROOT):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Writes the filing kit's partner form from filing/VM-TEST.md.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare the committed form with the generated one; exit 1 on a difference")
    mode.add_argument("--ids", action="store_true", help="print the step IDs, one per line")
    mode.add_argument("--stamps", action="store_true", help="print each step ID with the SHA-256 of its English text")
    args = parser.parse_args(argv)
    try:
        if args.ids or args.stamps:
            for st in steps(parse(read(root / TEST), TEST)):
                print(st["id"] if args.ids else f"{st['id']} {text_sha(st['text'])}")
            return 0
        text = build(root)
        path = root / FORM
        current = normal(path.read_bytes()) if path.is_file() else None
        data = text.encode("utf-8")
        if args.check:
            if current == data:
                print("partner forms: up to date")
                return 0
            state = "is missing" if current is None else "differs from what this script generates"
            print(f"partner forms: {FORM} {state}; run: python3 {SELF}")
            return 1
        if current != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"partner forms: written {FORM}")
        else:
            print("partner forms: up to date")
        return 0
    except FormError as e:
        print(f"partner forms: error: {e}", file=sys.stderr)
        return 2
    except (OSError, UnicodeDecodeError) as e:
        name = getattr(e, "filename", None)
        try:
            name = Path(name).relative_to(root).as_posix()
        except (TypeError, ValueError):
            name = name or "a file"
        print(f"partner forms: error: {name}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
