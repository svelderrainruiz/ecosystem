# Installer framework specification

Private until the operator publishes it.

## Purpose

This folder specifies the installer framework of issue #36 so completely that an agent given only `docs/installer-spec/` can reproduce the installer's intended behaviour without asking anyone. Contributors and partners build an NSIS installer from source and run it interactively or silently, giving the inputs it needs, against a curated design in the shape of the repo-standards-review packet. A sentence that cannot be written precisely is a design gap and is recorded as an open question, never guessed.

## Status

Specification only (issue #48). No installer code, no build script and no extension change exist in this slice. Discovery rounds 1 to 5 are recorded in #36, #39 and #40.

## Document map

| File | Content |
|------|---------|
| [syrs.md](./syrs.md) | System requirements `SYS-REQ-NNN` of the ecosystem as a whole (ecosystem-control#480): members, hosts and CI, releases, site, personas, zero-overage goal; `CodeRef` traces to `INST-REQ`. Draft. |
| [diadem-adoption.md](./diadem-adoption.md) | Program record of the DIAdem adoption (grant G25): the requirements snapshot, the API confidence levels L0 to L4, and the release order; section 12 of the SyRS. Proposed. |
| [api-surface.csv](../requirements/api-surface.csv) | The API surface of this repository: one row per public command-line element of the concentrator, its installer and the Ecosystem Runner installer, traced only to rows of [syrs.md](./syrs.md); an element with no supported trace stays untraced. Checked by `python -m tools.requirements_snapshot --check-surface docs/requirements/api-surface.csv docs/installer-spec/syrs.md`. |
| [decisions.md](./decisions.md) | Decision register `D-R<round>-<n>` plus D17 from ecosystem-control#480 and D-F1 to D-F4 of the filing kit (ecosystem#106), with the changes between rounds flagged. |
| [srs.md](./srs.md) | Requirements `INST-REQ-NNN`: one testable sentence, rationale, priority, method, test case. |
| [architecture.md](./architecture.md) | Context, building blocks, install flow with the elevation moment, trust chain, data boundary, update, rollback, repair and uninstall flows, the extension's role. |
| [test-plan.md](./test-plan.md) | Levels, what each environment can and cannot prove, test cases `INST-TC-NNN`. |
| [rtm.md](./rtm.md) | Traceability: requirement to decision, architecture element and test case; decision to requirement. |
| [slice-plan.md](./slice-plan.md) | Plan of the installer code: slices SL-1 to SL-8 with requirements, dependencies, proof needs and first tests; checked by `tests/test_installer_slice_plan.py`. |
| [risks-and-open-questions.md](./risks-and-open-questions.md) | Accepted risks, UNVERIFIED claims, and the open questions with their three choices, recommendation and the operator's answer. |

## How to read it

Start with decisions, then requirements, then architecture. Evidence tags: OBSERVED (seen in a named source), INFERRED (reasoning), UNVERIFIED (not checked). A requirement marked INFERRED rests on a reviewer's reasoning, not on a decision. The standards named (ISO/IEC/IEEE 29148, 29119-2, 29119-3, 42010) come from the repo-standards-review standards map; no clause number is cited.

## Definition of done for the specification

1. Every requirement has a decision, an architecture element and at least one test case (rtm.md).
2. Every decision maps to a requirement or says why not.
3. Every gap is an open question with three choices, or an accepted risk with a decision.
4. `python3 -m unittest tests.test_installer_spec` passes: traceability, links, forbidden content, titles.
5. An independent review finds no unrecorded gap, and the operator has answered or deferred each open question.

Item 5: the operator has answered all thirteen open questions (OQ-001 to OQ-013, answered 2026-11-21): 13 resolved, 0 open. The independent review of the finished set is not recorded in this folder.

## Shape (repo-standards-review)

Governed requirement row format in srs.md: `Id | Requirement | Decision | Prio | Method | Test`. The Decision cell holds decision ids, or INFERRED when no decision exists. Singular rule: every row has exactly one `shall`, one behaviour per row (ISO/IEC/IEEE 29148 singular and no and/or splitting). Ids need not be in numeric order: ids 067 and up are rows split out for the singular rule, or added later by the operator's answers, and sit at the end of their section.

Checker: `python3 ~/work/rsr-m2b/scripts/requirements_quality_check.py <repo> --spec-path docs/installer-spec/srs.md --json`. Result: `ok: true`, 101 requirement rows checked, 0 findings. The in-repo test `tests/test_installer_spec.py` enforces the one-`shall` rule with a negative control, because CI cannot run the external checker.

Not done: (1) the skill's preflight and the docs workbench, which need the governed GitLab setup; (2) clause numbers, which were not checked in the skill's references, so none are cited.

## Before publishing

1. Replace issue links by decision ids.
2. Remove account names.
3. Review every verbatim quote in decisions.md.

## Publication rules

Private until the operator publishes it. The folder holds no secrets, hosts, customer names, personal details, money amounts or personal-PC names; the machine check enforces part of this. Short verbatim quotes appear only in decisions.md.

## Change log

| Date | Change |
|------|--------|
| 2026-12-11 | Account-name redaction follow-ups (ecosystem#131): `filing/README.md` now says the suffix taken off a profile folder is the `USERDOMAIN` or `COMPUTERNAME` the kit runs under, which is the computer name when a local administrator elevates the kit on a domain-joined PC, so a bare name behind the PC's own domain then comes only from the SID lookup; that the lookup may wait for a network time-out on a PC away from its domain (not measured yet); and that short bare names (`git.000`, `labview.000`) are redacted inside installed programs' names, on the safe side. `detect.account_name` takes the Windows API as an optional argument, so a host-free test drives it with a fake `advapi32` and `kernel32`. INST-TC-074 names `VipmDetection`, where the SID lookup is tested, and gains those cases and an unmappable SID. 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-11 | Follow-ups to the #132 reviews (ecosystem#137): the build notes now say a clean filter also hides any edit to a file committed empty, since git reads such a file through the filter even when its size changed, and that the racily-clean test is in whole seconds unless git was built with `USE_NSEC`, which git's own build files at 2.53 do not set, Git for Windows' included; the 32-bit `validate` test also runs through `python -m filing`, so a 64-bit check placed before `main()` fails it; 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-11 | A licence key or serial joined to `_` (ecosystem#130): the key and serial shapes end where no letter or digit follows and take `_` for a separator, so a key in `LICENSE_KEY_ABCD1-EFGH2-IJKL3` or `ABCD1-EFGH2-IJKL3_activation.lic` is redacted from the receipt, the inventory and the step log, and the `_` and the text beyond it stay; a part of a name joined by `_` is judged on its own (`MB_DEFBUTTON2` gives `MB_[redacted]`); INST-TC-074 gains the case; 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-11 | Follow-ups to the #126 review (ecosystem#129): the exit-code-3 pre-filing check now requires both the log line that shows this run wrote the receipt (else even a `current` state in it can be stale) and either no `not written (no plugins copy ready…)` line in the log or a receipt `filingJson.state` of `current`, since with no copy ready the receipt is new but `filing.json` is the previous run's (labview-benchmark-actor#263 makes LBA refuse those copies); the build notes now say git status trusts each file's cached stat data and reads the content, through any clean filter, only when that data changed or the entry is racily clean, so a clean filter can hide an edit that keeps the size, and so can a same-size edit with a restored modification time (on Windows with git's default settings, since git's change time there is the file's creation time, which an edit in place keeps; elsewhere with `core.trustctime=false` or `core.checkStat=minimal`, which in git 2.53's code drops the change time despite git's config documentation and also hides a file replaced by a rename), and an untracked self-ignoring `.gitignore` can shadow a module like `.git\info\exclude`; the host's Python and git are named as build inputs; the helper's docstring says a later LBA with listed copies and no inventory reads no receipt, and that LBA takes copies from `filing.json` only when the receipt says it is current (written or found unchanged); 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-11 | Account names behind a suffixed or renamed profile folder (ecosystem#121): INST-TC-074 now also covers a folder Windows suffixed because it existed already (`kwong.CONTOSO`, `kwong.000`; only `.000`-style counters and this PC's own `USERDOMAIN` or `COMPUTERNAME` are taken off, so `j.doe` stays whole), the account name Windows records for the profile's SID (an account renamed after its folder was made, or a folder behind another domain's suffix), and a SID Windows cannot map; a sign-in name that is not the account name, such as an Entra ID user principal name, is not looked for; 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-11 | Follow-ups to the filing-kit review (ecosystem#125): D-F4 is implemented by labview-benchmark-actor#259, so LBA after 3.1.0 reads the receipt whenever it uses the kit's files and refuses filing unless every prerequisite is met; the receipt is still checked by hand with LBA 3.1.0 and earlier, or when a `machineSbomCopies` setting lists the copies and no inventory exists; the build notes now say the kit's checks catch the builder's own edits, not anyone else who can write to the checkout (git status compares stat and size, so a clean filter in `.git` can hide a same-size edit, and an excluded file can shadow a module), and name the host's `makensis` as a build input off Windows; exit code 3 no longer promises that an old receipt is never left beside newer files (the receipt is written last, so a failed write of `filing.json` or the receipt leaves the previous receipt); 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-11 | Review of the filing kit (ecosystem#107): INST-REQ-109 now also bounds every download as a whole, however slowly its data arrives, and INST-TC-065 gains the dripping-download case; INST-REQ-116 and INST-TC-070 also cover the Git version probe, `GIT_TRACE2_EVENT`, an inherited askpass program (`GIT_ASKPASS` is now empty and `SSH_ASKPASS` dropped), `SSLKEYLOGFILE` and `GCM_*`; INST-TC-073 covers a `type` that is not a string; INST-TC-074 covers an NI serial in lower case that no registry value records, licence keys and serials in lower or mixed case (lower-case hex values and plain words kept) and an account or recorded value named `redacted`; INST-REQ-116 and INST-TC-070 also say that an output file that is not admin-only is replaced without being read, and INST-TC-070 checks a `%ProgramData%` base the user owns; INST-REQ-116 now has the kit create each folder of its ProgramData chain with the allowlist in the same call and refuse, never re-permission, an existing folder that is not admin-only (an empty folder that others can write to could become a mount point), and INST-TC-070 covers a standard user's run and, at L2, a root pre-created with inherited permissions; INST-TC-074 also covers a person whose relocated profile folder has a system name (`Public`, `Default`), now told apart from system and service profiles by SID, not by folder name, and the kit's own LabVIEW target, pinned Python version and VS Code scope in the receipt; D-F4 notes that LBA does not read the receipt yet and checks only the VIPM edition, so refusing on the receipt's LabVIEW reasons and on an unactivated Pro edition is labview-benchmark-actor#259 and the receipt is checked by hand before every filing; ARCH-16 no longer says the kit installs the LBA extension (D-F2 as narrowed); the filing kit is built only from the checkout that holds its code (no `--repo` option), so every tracked build input comes from the commit that names the kit; it refuses build modules imported from another folder and tracked files its clean check would not compare (skip-worktree, assume-unchanged), runs that check without fsmonitor and passes `-NOCONFIG`; files git ignores, such as bytecode caches, are not covered, so the kit is built from a checkout no one else can write to; the §8 intro names every receipt reason labview-benchmark-actor#259 adds; INST-REQ-109 and INST-TC-065 now also say that Program Files, the System folder (PowerShell, msiexec, taskkill) and ProgramData are the folders Windows reports, never environment variables the user who starts the elevated kit can set, and INST-TC-065 checks that a time-out starts taskkill from that System folder, never by name; 123 requirements, 77 test cases, 54 decisions (unchanged). |
| 2026-12-10 | Filing kit (ecosystem#106, installer side; the LBA side is labview-benchmark-actor#247): section 8 of the SRS, INST-REQ-109 to 123 with INST-TC-065 to 077, decisions D-F1 to D-F4 and block ARCH-16, specified only; 123 requirements, 77 test cases, 54 decisions. The host-free cases run in `tests/test_filing.py`; the Windows Sandbox and own-PC runs are not done. |
| 2026-12-08 | Software requirements for SYS-REQ-014, 015, 017 and 049 (ecosystem#100): INST-REQ-105 to 108 with INST-TC-061 to 064, specified only; 108 requirements, 64 test cases. The test plan's count was one short before this change (60 rows, stated 59). |
| 2026-11-21 | Operator answers folded in (third slice): OQ-002, 006, 007, 008, 009, 010, 011, 012 resolved as D-R6-6 to D-R6-13; 101 requirements, 57 test cases, 49 decisions, 13 open questions resolved and 0 open; repository rules row 101 with INST-TC-057; OQ-010 single-reviewer exposure recorded as AR-3. |
| 2026-11-21 | Operator answers folded in (second slice): OQ-001, 003, 004, 005, 013 resolved as D-R6-1 to D-R6-5; 100 requirements, 56 test cases, 41 decisions, 8 open questions; GitLab mode rows 091 to 096 tied to INST-REQ-036. |
| 2026-11-21 | Singular-shall rewrite: 97 requirements, 54 test cases, shape section, publishing checklist. |
| 2026-11-21 | First version written from discovery rounds 1 to 5 (issue #48). |
