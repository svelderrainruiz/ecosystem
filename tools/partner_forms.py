"""The procedure forms of the partner procedures, generated from their test files (ecosystem#216).

This script writes one GitHub issue form for each partner procedure from its test file:

    filing    filing/VM-TEST.md       .github/ISSUE_TEMPLATE/partner-filing.yml
    runner    installer/VM-TEST.md    .github/ISSUE_TEMPLATE/partner-runner.yml
    choice    concentrator/PARTNER-TEST.md   .github/ISSUE_TEMPLATE/partner-choice.yml

Every step of a test becomes one task-list item of its form's procedure field, under its step ID, so that a person and an
agent that follow the same steps tick the same IDs in one issue. When the Spanish sibling of a test exists, each item also
carries its Spanish text.

The forms are generated. Never edit them by hand: change a test file, or this script, and run the script again.

    python3 tools/partner_forms.py                          writes every form whose content differs from the file
    python3 tools/partner_forms.py --check                  exit status 1 when a committed form differs from the generated one
    python3 tools/partner_forms.py --ids                    prints the step IDs of every test file, one per line
    python3 tools/partner_forms.py --stamps                 prints each step ID with the SHA-256 of its English text, for the Spanish files
    python3 tools/partner_forms.py --procedure <name> ...   the same for one procedure (filing, runner or choice)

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
PUBLISHED = "requirements/published.json"
SELF = "tools/partner_forms.py"

HEADING = re.compile(r"^## (.+)$")
NUMBERED = re.compile(r"^\d+\. ")
STAMP = re.compile(r"^   <!-- en-sha256: ([0-9a-f]{64}) -->$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# The checkboxes block that ends every form: what a partner confirms before submitting. Every option is required.
PRIVACY = [
    "  - type: checkboxes",
    "    id: privacy",
    "    attributes:",
    "      label: Before you submit",
    "      options:",
    "        - label: I ran the kit in Windows Sandbox or a VM I can throw away, not on my real system.",
    "          required: true",
    "        - label: This report has no customer data, and no user names, host names or paths from my real PC.",
    "          required: true",
    "        - label: I typed only made-up values (like `dummy token`), never a real secret.",
    "          required: true",
]

NEVER = ["Never post user names, host names, paths, serial numbers or customer data."]


class FormError(Exception):
    """A file does not have the shape this script needs. The message names the file and the line, or the step ID."""


class Procedure:
    """One procedure: its test file, its Spanish sibling, its form, and the shape of its steps and its sections.

    ``number`` says how a step line names its step: "item" in the filing kit (a numbered item of a numbered section, with the
    section and the item in its ID); "kit" in the Runner installer and in the test of the concentrator's partner choice (one bullet
    line per step, with the number of the step in
    the kit in its ID). A part heading opens a part of the kit's procedure, in English (``Part A: ...``) or in
    Spanish (``Parte A: ...``). ``intros`` says that a section may hold text of its own before its first step, which the
    form shows. ``privacy`` is the checkboxes block that ends the form (``PRIVACY`` by default).
    """

    def __init__(self, key, test, spanish, form, step, bold_id, number, intros, name, title, label, description, intro,
                 inputs, procedure_label, procedure_description, privacy=PRIVACY):
        self.key, self.test, self.spanish, self.form = key, test, spanish, form
        self.step = re.compile(step)
        self.bold_id = re.compile(bold_id)
        self.number = number
        self.intros = intros
        self.name, self.title, self.label = name, title, label
        self.description, self.intro, self.inputs = description, intro, inputs
        self.procedure_label, self.procedure_description = procedure_label, procedure_description
        self.privacy = privacy

    def section(self, title):
        """(key, True) for a heading that opens a section of the procedure, (None, False) for one that ends it."""
        if self.number == "item":
            if title == "Before you start":
                return 0, True
            m = re.match(r"(\d+)\. (.+)$", title)
            if m:
                return int(m.group(1)), True
            return None, False
        m = re.match(r"Parte? ([A-Z]): .+$", title)
        return (m.group(1), True) if m else (None, False)

    def step_line(self):
        if self.number == "item":
            return "`<item>. **<ID>** `"
        return "`- **<ID>** `"


FILING = Procedure(
    "filing", "filing/VM-TEST.md", "filing/VM-TEST.es.md", ".github/ISSUE_TEMPLATE/partner-filing.yml",
    r"^(\d+)\. \*\*(FK-(\d+)\.(\d+))\*\* (.+)$", r"\*\*(FK-\d+\.\d+)\*\*", "item", False,
    "Filing kit run", "Filing kit run: ", "procedure:filing",
    "One run of the filing kit (filing/VM-TEST.md). The steps of the test are ticked in the issue.",
    ["One issue per run. Run the kit only in Windows Sandbox or in a VM you can throw away, never on your real system.",
     "Tick each step as you do it. The steps are the test `filing/VM-TEST.md`, and they are the same for a person and for an agent."]
    + NEVER,
    [
        ("input", "kit-folder", "Kit folder", "The kit folder name: 12 lowercase hex digits.", "0123456789ab"),
        ("input", "setup-sha256", "ecosystem-filing-setup.exe sha256", "The `ecosystem-filing-setup.exe` line of the kit's SHA256SUMS.", None),
        ("dropdown", "where", "Where it ran", ["Windows Sandbox", "Windows VM", "Other"], None),
        ("input", "windows", "Windows edition and build", "From `winver` inside the sandbox or the VM.", "Windows 11 Pro 26100"),
        ("input", "labview", "LabVIEW", "The LabVIEW version and bitness, or \"none\" in Windows Sandbox.", None),
        ("input", "vipm", "VIPM", "The VIPM edition, or \"none\" in Windows Sandbox.", None),
    ],
    "Procedure: tick each step when it is done",
    "The steps of `filing/VM-TEST.md`, each with its step ID. Tick a step when it is done; write what you saw, if anything, "
    "under its line.",
)
RUNNER = Procedure(
    "runner", "installer/VM-TEST.md", "installer/VM-TEST.es.md", ".github/ISSUE_TEMPLATE/partner-runner.yml",
    r"^- \*\*(RI-T(\d+))\*\* (.+)$", r"\*\*(RI-T\d+)\*\*", "kit", True,
    "Runner installer run", "Runner installer run: ", "procedure:runner",
    "One run of the Ecosystem Runner installer test (installer/VM-TEST.md). The steps of the test are ticked in the issue.",
    ["One issue per run. Run the kit only in Windows Sandbox or in a VM you can throw away, never on your real system.",
     "Tick each step as you do it. The steps are the test `installer/VM-TEST.md`, and they are the same for a person and "
     "for an agent.",
     "File each bug with the **Installer UI bug** form too, and name those issues below."] + NEVER,
    [
        ("input", "built-from", "Built from",
         "The kit folder name (12 hex digits), the first 12 digits of the \"built from:\" line at the end of the kit's VM-TEST.md.",
         "0123456789ab"),
        ("input", "installer-sha256", "installer.exe sha256", "The installer.exe line of the kit's SHA256SUMS.", None),
        ("input", "request", "Test request", "The number of the test request issue you ran, or \"none\".", "#N or none"),
        ("dropdown", "where", "Where it ran", ["Windows Sandbox", "Windows VM", "Other"], None),
        ("input", "windows", "Windows edition and build", "From `winver` inside the VM.", "Windows 11 Pro 26100"),
        ("dropdown", "result", "Result", ["Every step I ran matched VM-TEST.md", "Some steps differ (each one is in an Installer UI bug issue)",
                                         "I stopped before the end"], None),
        ("input", "bugs", "Installer UI bug issues", "The numbers of the bug issues you filed for this run, or \"none\".", "#N, #N or none"),
        ("input", "minutes", "Minutes spent", "From opening the kit to your last step. It tells us what a test run costs.", "45"),
        ("optional", "capture", "Capture marks",
         "If you recorded the run with the Frame Correlator, the number of frames you marked. Leave it empty if you did not record.", "12"),
    ],
    "Procedure: tick each step when it is done",
    "The steps of `installer/VM-TEST.md`, each with its step ID. Tick a step when it is done; write what you saw, if anything, "
    "under its line. Part C has no step ID: write what its block printed under its heading.",
)
# The privacy block of the partner choice form. Only its first option differs from PRIVACY: a partner runs the partner choice on
# the PC where they use VS Code (PARTNERS.md, "How a partner joins" and "The operator's own run"), so this form cannot ask
# for a run in Windows Sandbox or in a VM only. The other two options are PRIVACY's.
CHOICE_PRIVACY = [
    "  - type: checkboxes",
    "    id: privacy",
    "    attributes:",
    "      label: Before you submit",
    "      options:",
    "        - label: I ran the installer on the PC where I use VS Code, or in Windows Sandbox or in a VM I can throw away. "
    "I know that the partner choice downloads the pinned LabVIEW Benchmark Actor from GitHub and installs it into VS Code for my user.",
    "          required: true",
    "        - label: This report has no customer data, and no user names, host names or paths from my real PC.",
    "          required: true",
    "        - label: I typed only made-up values (like `dummy token`), never a real secret.",
    "          required: true",
]
CHOICE = Procedure(
    "choice", "concentrator/PARTNER-TEST.md", "concentrator/PARTNER-TEST.es.md", ".github/ISSUE_TEMPLATE/partner-choice.yml",
    r"^- \*\*(LC-T(\d+))\*\* (.+)$", r"\*\*(LC-T\d+)\*\*", "kit", True,
    "Partner choice run", "Partner choice run: ", "procedure:choice",
    "One run of the concentrator installer's partner choice (concentrator/PARTNER-TEST.md). The steps of the test are ticked in "
    "the issue.",
    ["One issue per run. A partner runs the partner choice on the PC where they use VS Code (PARTNERS.md); the repository's own "
     "test runs are made in Windows Sandbox or in a VM that is thrown away afterwards. Use the installer of the release that your "
     "kickoff issue names, or the one PARTNERS.md names under \"Before the first partner\".",
     "Tick each step as you do it. The steps are the test `concentrator/PARTNER-TEST.md`, and they are the same for a person and "
     "for an agent."] + NEVER,
    [
        ("input", "release", "Release", "The release whose installer you ran, from its tag (step LC-T4).", "concentrator-v0.2.0"),
        ("input", "installer-sha256", "concentrator-installer.exe sha256",
         "The concentrator-installer.exe line of the release's SHA256SUMS (step LC-T4).", None),
        ("input", "kickoff", "Kickoff issue",
         "Your kickoff issue (PARTNERS.md, \"How a partner joins\", step 1): owner/repo#N, or \"none\".", "owner/repo#N or none"),
        ("dropdown", "where", "Where it ran", ["The PC where I use VS Code", "Windows Sandbox", "Windows VM", "Other"], None),
        ("input", "windows", "Windows edition and build", "From `winver` on the PC where you ran the installer (step LC-T2).",
         "Windows 11 Pro 26100"),
        ("input", "vscode", "VS Code version", "The first line that `code.cmd --version` prints (step LC-T3).", "1.102.0"),
        ("dropdown", "result", "Result", ["Every step I ran matched PARTNER-TEST.md",
                                         "Some steps differ (write what you saw under each of them)",
                                         "The installer stopped with an exit code (write it and its last line under LC-T13)",
                                         "I stopped before the end"], None),
        ("input", "minutes", "Minutes spent", "From LC-T1 to your last step. It tells us what a run costs.", "20"),
    ],
    "Procedure: tick each step when it is done",
    "The steps of `concentrator/PARTNER-TEST.md`, each with its step ID. Tick a step when it is done; write what you saw, if "
    "anything, under its line. Never paste the line of step LC-T7: it shows a path of your PC.",
    privacy=CHOICE_PRIVACY,
)
PROCEDURES = {"filing": FILING, "runner": RUNNER, "choice": CHOICE}

# Kept names of the filing procedure, used by other tools and tests.
TEST, SPANISH, FORM = FILING.test, FILING.spanish, FILING.form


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


def parse(text, name, spanish=False, proc=None):
    """The sections of a test file, each with its title and its steps (id, text and line; a Spanish step adds its stamp).

    A section of a procedure with intros may also carry ``intro`` (its own paragraphs before its first step) and ``blocks``
    (the number of code blocks among them)."""
    proc = proc or FILING
    sections = []
    section = None
    step = None
    parts = None
    fence = None
    stamp_at = None
    ended = False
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
            key, inside = proc.section(title)
            if key is None and proc.number == "item":
                raise FormError(f"{name}:{n}: the heading is not a section of the procedure: {title}")
            ended = not inside
            section = None if ended else {"key": key, "title": title, "steps": [], "intro": [], "blocks": 0}
            if not ended:
                sections.append(section)
            step = parts = None
            continue
        m = proc.step.match(line)
        if m:
            if fence is not None:
                raise FormError(f"{name}:{n}: the code block opened at line {fence} has no closing fence")
            if ended:
                raise FormError(f"{name}:{n}: the step {m.group(2) if proc.number == 'item' else m.group(1)} stands after the "
                                f"last section of the procedure")
            if section is None:
                raise FormError(f"{name}:{n}: the step {m.group(2) if proc.number == 'item' else m.group(1)} stands before "
                                f"the first section")
            if proc.number == "item":
                step_id, item = m.group(2), int(m.group(1))
                if int(m.group(3)) != section["key"]:
                    raise FormError(f"{name}:{n}: the step {step_id} is in section {section['key']}, but its ID says "
                                    f"section {m.group(3)}")
                if int(m.group(4)) != item:
                    raise FormError(f"{name}:{n}: the step {step_id} is item {item}, but its ID says step {m.group(4)}")
            else:
                step_id = m.group(1)
                if int(m.group(2)) != len(seen) + 1:
                    raise FormError(f"{name}:{n}: the step {step_id} is not step {len(seen) + 1} of the kit (the numbers rise "
                                    f"by one from 1)")
            if step_id in seen:
                raise FormError(f"{name}:{n}: the step {step_id} is already at line {seen[step_id]}")
            seen[step_id] = n
            step = {"id": step_id, "line": n, "parts": [m.group(5) if proc.number == "item" else m.group(3)]}
            parts = step["parts"]
            section["steps"].append(step)
            if spanish:
                stamp_at = n + 1
            continue
        if not ended and section is not None:
            if proc.number == "item" and NUMBERED.match(line):
                raise FormError(f"{name}:{n}: a numbered item that is not a step line (a step line starts {proc.step_line()})")
            if proc.number == "kit" and line.startswith("- "):
                raise FormError(f"{name}:{n}: a bullet that is not a step line (a step line starts {proc.step_line()})")
            if proc.bold_id.search(line):
                raise FormError(f"{name}:{n}: a bold step ID on a line that is not a step: {proc.bold_id.search(line).group(1)}")
        trimmed = line.strip()
        if line.startswith(" ") or not trimmed:
            if trimmed == "```":
                fence = None if fence is not None else n
            elif fence is not None and step is not None:
                parts.append(f"`{trimmed}`")
            elif trimmed and step is not None:
                parts.append(trimmed)
            continue
        if proc.intros and not ended and section is not None and step is None and trimmed != "---":
            if trimmed.startswith("```"):
                if fence is None:
                    section["blocks"] += 1
                fence = None if fence is not None else n
            elif fence is None:
                section["intro"].append(trimmed)
    for s in sections:
        for st in s["steps"]:
            st["text"] = canonical(st.pop("parts"))
    return sections
def steps(sections):
    return [st for s in sections for st in s["steps"]]


def pair(english, spanish_sections, name=SPANISH):
    """The Spanish text of each English step ID, after checking the Spanish file against the English one."""
    spanish = steps(spanish_sections)
    en_ids = [st["id"] for st in english]
    es_ids = [st["id"] for st in spanish]
    texts = {}
    for st in english:
        texts[st["id"]] = None
    for st in spanish:
        if st["id"] not in texts:
            raise FormError(f"{name}: the Spanish step {st['id']} has no English step")
        if st["stamp"] is None:
            raise FormError(f"{name}: the Spanish step {st['id']} has no en-sha256 stamp")
    for st in english:
        if st["id"] not in es_ids:
            raise FormError(f"{name}: the English step {st['id']} has no Spanish step")
    expected = [i for i in en_ids if i in es_ids]
    for n, step_id in enumerate(es_ids):
        if step_id != expected[n]:
            raise FormError(f"{name}: the Spanish step {step_id} is out of order (after {es_ids[n - 1] if n else 'nothing'}, "
                            f"the English file has {expected[n] if n < len(expected) else 'no step'} there)")
    for st in spanish:
        en = next(e for e in english if e["id"] == st["id"])
        if st["stamp"] != text_sha(en["text"]):
            raise FormError(f"{name}: the stamp of the Spanish step {st['id']} is not the SHA-256 of the English "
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


def quoted(text):
    """A double-quoted YAML scalar (JSON string quoting is valid YAML)."""
    return json.dumps(text, ensure_ascii=False)


def render(sections, spanish, hashes, proc):
    """The text of one procedure's form."""
    out = []

    def block(lines, indent=8):
        out.extend((" " * indent + l) if l else "" for l in lines)

    out += [
        f"name: {proc.name}",
        f"description: {quoted(proc.description)}",
        f'title: "{proc.title}"',
        f'labels: ["partner-run", "{proc.label}"]',
        "body:",
        "  - type: markdown",
        "    attributes:",
        "      value: |",
    ]
    block(proc.intro)
    for kind, ident, label, description, placeholder in proc.inputs:
        out += [f"  - type: {'dropdown' if kind == 'dropdown' else 'input'}", f"    id: {ident}", "    attributes:",
                f"      label: {quoted(label)}"]
        if kind == "dropdown":
            out += ["      options:"] + [f"        - {option}" for option in description]
        else:
            out.append(f"      description: {quoted(description)}")
            if placeholder:
                out.append(f"      placeholder: {quoted(placeholder)}")
        if kind != "optional":
            out += ["    validations:", "      required: true"]
    out += ["  - type: textarea", "    id: procedure", "    attributes:",
            f"      label: {quoted(proc.procedure_label)}",
            f"      description: {quoted(proc.procedure_description)}",
            "      value: |"]
    lines = []
    for section in sections:
        lines += [f"**{section['title']}**", ""]
        if not section["steps"] and (section["intro"] or section["blocks"]):
            lines += section["intro"]
            if section["blocks"]:
                lines.append("(This part has no step ID: run its block as the test file shows it, and write what it printed here.)")
            lines.append("")
        for st in section["steps"]:
            lines.append(f"- [ ] **{st['id']}** {st['text']}")
            if spanish.get(st["id"]):
                lines.append("  " + spanish[st["id"]])
        lines.append("")
    lines.append(f"procedure {proc.test} sha256 {hashes['test']} · spanish sha256 {hashes['spanish'] or 'none'} · "
                 f"requirements snapshot sha256 {hashes['published'] or 'none'} · generator sha256 {hashes['generator']}")
    block(lines)
    out += ["    validations:", "      required: true"]
    out += proc.privacy
    return "\n".join(out) + "\n"


def build(root, proc=None):
    """The text of one procedure's form, generated from the files under root."""
    proc = proc or FILING
    sections = parse(read(root / proc.test), proc.test, proc=proc)
    spanish_path = root / proc.spanish
    spanish = (pair(steps(sections), parse(read(spanish_path), proc.spanish, spanish=True, proc=proc), proc.spanish)
               if spanish_path.is_file() else {})
    if not (root / SELF).is_file():
        raise FormError(f"{SELF}: the file is missing")
    return render(sections, spanish, {
        "test": file_sha(root / proc.test),
        "spanish": file_sha(spanish_path),
        "published": published_sha(root),
        "generator": file_sha(root / SELF),
    }, proc)


def main(argv=None, root=ROOT):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Writes the partner procedure forms from their test files.")
    parser.add_argument("--procedure", choices=["all"] + sorted(PROCEDURES), default="all",
                        help="one procedure, or every procedure (the default)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare each committed form with the generated one; exit 1 on a difference")
    mode.add_argument("--ids", action="store_true", help="print the step IDs, one per line")
    mode.add_argument("--stamps", action="store_true", help="print each step ID with the SHA-256 of its English text")
    args = parser.parse_args(argv)
    procs = list(PROCEDURES.values()) if args.procedure == "all" else [PROCEDURES[args.procedure]]
    try:
        if args.ids or args.stamps:
            for proc in procs:
                for st in steps(parse(read(root / proc.test), proc.test, proc=proc)):
                    ident = st["id"] if len(procs) == 1 else f"{proc.key} {st['id']}"
                    print(ident if args.ids else f"{ident} {text_sha(st['text'])}")
            return 0
        rc = 0
        reports = []
        for proc in procs:
            data = build(root, proc).encode("utf-8")
            path = root / proc.form
            current = normal(path.read_bytes()) if path.is_file() else None
            run = f"python3 {SELF} --procedure {proc.key}"
            if current == data:
                pass
            elif args.check:
                state = "is missing" if current is None else "differs from what this script generates"
                reports.append(f"partner forms: {path.relative_to(root).as_posix()} {state}; run: {run}")
                rc = 1
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                reports.append(f"partner forms: written {path.relative_to(root).as_posix()}")
        reports = [r for r in reports if r]
        for line in reports or ["partner forms: up to date"]:
            print(line)
        return rc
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
