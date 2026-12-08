# Program record: DIAdem adoption

- Status: Proposed. Decisions D12 to D15 on [ecosystem discussion #25](https://github.com/svelderrainruiz/ecosystem/discussions/25) settle it.
- Date: 2026-12-05.
- Owner: the laptop commander, under the operator's grant G25 (ecosystem-ops#56).
- Requirements: SYS-REQ-067 to SYS-REQ-074 in [syrs.md](./syrs.md), section 12, and SYS-REQ-075 to SYS-REQ-078, which take in DRS's released interfaces at its `v0.2.0` tag (ecosystem#52).
- Member records: LabVIEW Benchmark Actor (LBA) ADR-0097; DIAdem Reviewer Station (DRS) ADR-0017 and ADR-0018.

## Context

- G25 asks for a major revision of LBA and of the ecosystem. The revision brings DRS to DIAdem license holders through LBA. It also lets a reviewer see each member repository's requirements status and API confidence level.
- DRS converts LBA captures to TDMS and lays them out in DIAdem VIEW. It runs on the operator's laptop (DRS ADR-0013). It signs nothing and gates no LBA release (DRS ADR-0016).
- Each member writes its requirement status in its own words: LBA `Proven`, DRS `Implemented`, this SyRS `Verified`. The concentrator counts the statuses per member on the laptop (SYS-REQ-053). Nothing shows them per requirement, and nothing says how far a member's API is specified, tested or verified.
- assurance-learning-workbench (ALW) reviews the ecosystem's repositories on the workstation.
  - Its judge reads the requirement tables that a repository names in its `alw-judge.json`. It posts its verdict on each change as the check run `alw-judge`, concluded `success`, `failure` or `action_required`.
  - ALW's design admits a reviewer tier, which would audit claims, only after calibrating it against labels from two independent blind strong-reviewer passes and a third pass that settles their disagreements. No reviewer tier exists yet.
  - repo-standards-review (RSR) stays the repository standard that the members' consumer kit follows. ALW runs a pinned RSR inside its own gates.

## Decision

1. **Entry through LBA.** LBA 3.0.0 looks for an installed 64-bit DIAdem release that DRS supports. Only when it finds one does it show two commands:
   - open a capture in the station;
   - review the ecosystem's requirements.

   Without one, LBA 3.0.0 shows neither command and asks nothing (SYS-REQ-071).
2. **Licensing stays with NI.** LBA only detects DIAdem; DIAdem and the NI License Manager enforce the license. No ecosystem component ships, unlocks, checks or bypasses it. None carries an NI binary, help file, manual or licensed example (SYS-REQ-071).
3. **One pinned station.** LBA 3.0.0 carries one DRS release, named by version and SHA-256, and checks that SHA-256 before it runs the station (SYS-REQ-073).
   - DRS keeps its own repository, its own releases and DRS ADR-0016: it reads LBA's files and writes only under its station root.
   - Each license holder runs the station on their own machine. Their captures and the station's output stay there, and the station publishes nothing (SYS-REQ-074, DRS ADR-0017).
4. **One snapshot schema, two builders.** The `ecosystem-requirements@1` JSON snapshot holds, per repository, the commit it was read at, every requirement row's ID, statuses and TestIDs, and the declared API with its confidence levels. It holds no requirement text.
   - **Public builder:** each release of this repository carries a snapshot built in CI. It covers the public members that `requirements/sources.json` lists, at named commits, and its SHA-256 is in `SHA256SUMS` (SYS-REQ-067).
   - **Release workflow:** `.github/workflows/requirements-snapshot.yml` builds and validates the snapshot with a read-only token on each pull request that changes it and on dispatch. A dispatch with `release_tag` attaches the file to that draft release, whose target must be the run's commit, and merges its line into `SHA256SUMS`; a read-only job verifies the release once it is published (ecosystem#89).
   - **Local builder:** the concentrator builds a snapshot on the operator's laptop. It covers every repository in the concentrator's `requirement_sources`, private ones included, and never leaves the laptop (SYS-REQ-070). For a private repository it also leaves out the API element names, so it holds only metadata, as SYS-REQ-056 requires of the concentrator.

   DRS turns a snapshot into `requirements.tdms` and shows it in a "DRS Ecosystem Review" VIEW layout (DRS ADR-0018).
5. **One status scale** (SYS-REQ-068). Each row keeps its status as written and gets one normalized status. Matching ignores case and surrounding spaces.

   | Normalized | Written as |
   |---|---|
   | `verified` | Verified, Proven |
   | `partial` | Partial, Implemented |
   | `specified` | specified, Planned, Proposed, Draft |
   | `other` | any other value, kept verbatim |

6. **API confidence level** (D12, SYS-REQ-069). The snapshot gives each declared API element one level:

   | Level | Name | The element has |
   |---|---|---|
   | L0 | Unspecified | no traced requirement, or a traced ID that is not a row of the member's requirements table |
   | L1 | Specified | at least one traced requirement, and every traced ID is a row of that table |
   | L2 | Tested | L1; every traced requirement names a TestID, and every check run on the snapshot commit concluded `success`, `neutral` or `skipped` |
   | L3 | Evidenced | L2, and every traced requirement's normalized status is `verified` |
   | L4 | Audited | L3, and an ALW audit of the element by at least two independent model families is recorded |

   - **Member level:** the member's level is the lowest level of its elements, shown with the number of elements at each level.
   - **No surface file:** a member with no readable API surface file is `UNKNOWN`, with the reason.
   - **Heuristic label:** every level below L4 is labelled `heuristic`, so no level below L4 is called verified, although L3 needs every traced requirement to be `verified`. Until ALW's audit record format exists (phase 2), no element reaches L4.
   - **Two model families:** D12 keeps the rule that an audit needs at least two independent model families. ALW is to run and record such audits.
   - **ALW's conclusion:** each member also shows the conclusion of the `alw-judge` check run on its snapshot commit, or `none` when there is no such run. It is shown beside the member's level, never merged into it. L2 already counts the run, as it counts every check run.
7. **The API surface file.** Each member declares its API in `docs/requirements/api-surface.csv`, with the header `ApiID,Kind,Name,ReqIDs,TestIDs`.
   - `Kind` is one of `command`, `setting`, `mcp-tool`, `cli`, `file-format`, `http` or `library`.
   - `ReqIDs` and `TestIDs` hold IDs separated by `;`.
   - Phase 2 proposes the file to ALW's repository file `alw-judge.json`, so that ALW's judge checks it on each change.
8. **No DIAdem gate.** No release gate of any member needs DIAdem. A check that needs DIAdem runs by hand on a license holder's machine and is recorded without data (SYS-REQ-072).

## Phases and release order

| Phase | Work | Where it runs |
|---|---|---|
| 0, design | This record; SYS-REQ-067 to SYS-REQ-074; LBA ADR-0097 and its rows; DRS ADR-0017, ADR-0018 and their rows; D12 to D15 | the laptop commander |
| 1, build | The public snapshot builder and its release asset | the workstation |
| 1, build | `api-surface.csv` in each public member | the workstation |
| 1, build | The concentrator's local snapshot | the laptop |
| 1, build | DRS's snapshot converter, whose tests run in CI | the laptop |
| 1, build | DRS's Ecosystem Review VIEW layout | the laptop, with DIAdem |
| 1, build | LBA's DIAdem detection and commands | the laptop, with DIAdem |
| 2, audit | The audit record format, proposed to ALW; ALW's audits; L4 | the workstation |

The work packages, their hosts and their checks are in the commander's private delegation plan.

Release order: DRS v0.1.0, then LBA 3.0.0, which pins it, then a release of this repository. That release carries the public snapshot, and the concentrator's partner choice moves its LBA pin to 3.0.0. Each release is a deployment that needs the operator's own approval (G2).

### Public builder

From a clean checkout, `python -m tools.requirements_snapshot --out ecosystem-requirements.json` writes a new
local snapshot; it will not overwrite an existing file. It makes anonymous, GET-only GitHub reads for the public
members in [sources.json](../../requirements/sources.json), resolves each default branch once, and reads every
table, API surface and check run at that full commit. It uploads nothing and refuses a repository reported as
non-public or outside the allowlist.

`python -m tools.requirements_snapshot --check-surface API_CSV TABLE [TABLE ...]` checks one local surface
against one or more CSV or Markdown requirements tables without network access. It merges the tables' rows by ID,
as the snapshot merges a member's tables, and refuses an ID that two tables repeat. Each table uses `ReqID` (CSV)
or `ID` (Markdown), `Status` and `TestID` columns. Markdown headers need an immediately following delimiter row with
the same cell count. Fenced or indented code and raw HTML blocks are not requirement evidence; unclosed
literal blocks exclude the remaining content. Indented body rows of an already-open table remain rows.
These block and delimiter rules follow the [GFM specification](https://github.github.com/gfm/); this is a
requirements-table reader, not a general Markdown renderer.

Missing or malformed member data stays explicitly unknown. Absent, pending or unreadable CI evidence cannot
raise an element above L1. A failed `alw-judge` run counts against L2 like any other failed check, but its
separately reported conclusion is not an API level and a successful run cannot grant L4. CI aggregation includes
all runs on the commit, including earlier failed attempts; a successful rerun does not erase them. Only the
separate ALW conclusion selects the newest `alw-judge` run.

The builder's [fixture approval baseline](../../tests/approvals/snapshot-fixtures.approved.json) covers
L0-L3, a mixed member, a missing surface and an unrecognized written status. Tests replace only `builtAt`
with `<now>` and compare canonical JSON. Missing or different baselines fail and write an ignored received
file; a baseline change requires an explicit PR explaining and reviewing the difference. Publication,
member surface declarations and the concentrator's private local snapshot remain separate work.

## Consequences

- An LBA 3.0.0 user without DIAdem sees no new command. The version is major because the operator scoped the revision as major; no command or setting is removed.
- Every confidence that the station shows is heuristic until phase 2 records audits. L4 also waits for ALW to have a calibrated reviewer tier.
- A member without `api-surface.csv` shows `UNKNOWN`. The gap stays visible instead of being guessed.
- The public snapshot names no private repository. The local snapshot names private repositories only on the operator's laptop.
- DIAdem checks are manual, so DRS's VIEW layouts will be proven by hand, as T-015 will be (its success path is not yet verified).

## Alternatives

- **Make DRS a third LBA reviewer station.** Rejected: DRS ADR-0016 keeps it out of LBA's signing, and a gate on licensed software would hold every release on one machine.
- **Download DRS on first use instead of carrying it.** Rejected: it needs the network at first use and adds a second trust path for the same bytes.
- **Compute the levels inside DIAdem.** Rejected: one builder in CI is testable on hosted runners; DIAdem only shows the result.
- **Use ALW's conclusion as the level.** Rejected: it judges one change to a whole repository, not each API element. The snapshot shows it beside the level instead.
- **Let RSR review the members and record the audits.** Rejected by the operator on 2026-12-05: ALW is the ecosystem's review workbench, and RSR stays the standard that ALW pins. ALW's farm design still says that in an RSR semantic audit RSR keeps the judgment and ALW supplies only retrieval; phase 2's proposal to ALW has to change that note.

## Open

- D15 is the operator's, because it touches the data boundary (SYS-REQ-032, SYS-REQ-050). He ticked both boxes on ecosystem discussion #25 (reply 20164992, recorded again in reply 20175759): a release may carry the public snapshot, and the concentrator may build the local snapshot.
- The developer-experience drafts DX-SYS-001 to DX-SYS-005 (ecosystem#74) stay drafts until the operator's feedback on using DIAdem and LBA. They enter the SyRS before the release of this repository.
