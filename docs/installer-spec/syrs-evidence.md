# Ecosystem: system requirements verification evidence, batches 1 to 3 and 5

This page records the evidence for batches 1 to 3 and 5 of [ecosystem#33](https://github.com/svelderrainruiz/ecosystem/issues/33). Batch 1 is 23 rows of the [SyRS](./syrs.md) (SYS-REQ-004, 005, 020, 021, 046, 047, 048 and 051 to 066), checked against commit `9c772d6` (`9c772d672bbe5eb9a68ffc726dbbc6eb78130ab6`) on 2026-12-04. Batch 2 is SYS-REQ-001, 002, 003, 008, 009 and 022 to 025, checked on 2026-12-04 against the same commit, ecosystem-site `de1f62d` and the reference checker at `946469e`; its sources are listed under "Batch 2 sources". SYS-REQ-007 is checked on the first push to `main` after [#41](https://github.com/svelderrainruiz/ecosystem/pull/41) merged (`c4dfe8d`). Each row's fit criterion is split into its conditions, in the criterion's own words. A condition counts as shown only by a test that asserts it (file, class, method and the asserting line at `9c772d6`), by a one-command inspection with its exact output, or by the CI run on `9c772d6`. As #33 requires, a row becomes `Verified` only when every condition has evidence, `Partial` when some do (the missing conditions are listed under "Not shown"), and a row whose check fails stays `specified` with a linked issue. A demonstration (D) counts only when it is recorded on GitHub; it is linked where it is used. Test paths are relative to `tests/`.

A re-check on 2026-12-04 covers SYS-REQ-002, 051, 057, 058 and 060, after the text fixes of [#46](https://github.com/svelderrainruiz/ecosystem/issues/46), [#45](https://github.com/svelderrainruiz/ecosystem/issues/45) (part 1) and [#47](https://github.com/svelderrainruiz/ecosystem/issues/47) and the operator's persona run K18; its commits and runs are listed under [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs). Those five sections cite the line numbers of the commit they name. A second re-check on 2026-12-04 covers SYS-REQ-053 at `aa95153` and SYS-REQ-056 at `3806900`, after the code fixes of [#49](https://github.com/svelderrainruiz/ecosystem/issues/49) and [#50](https://github.com/svelderrainruiz/ecosystem/issues/50); it is listed under the same heading. The SYS-REQ-053 section cites the lines of `aa95153`, and the SYS-REQ-056 section those of `3806900`. After the re-checks, of the SyRS's 66 rows 21 are `Verified`, 3 are `Partial` and 42 are `specified`.

Batch 3 ([ecosystem#37](https://github.com/svelderrainruiz/ecosystem/issues/37)) checks SYS-REQ-006 and SYS-REQ-050 on 2026-12-05 against `422cfaa` and ecosystem-site `de1f62d`; its runs are listed under [Batch 3 runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#batch-3-runs), and its sections cite the lines of those commits. SYS-REQ-006 is `Verified`: the new host check passes on the laptop (Windows) and the workstation (Linux). SYS-REQ-050 fails and stays `specified`, because three inputs of the releases and the site are not public ([#56](https://github.com/svelderrainruiz/ecosystem/issues/56), [ecosystem-site#44](https://github.com/svelderrainruiz/ecosystem-site/issues/44), [ecosystem-site#45](https://github.com/svelderrainruiz/ecosystem-site/issues/45)). After batch 3, of the SyRS's 66 rows 22 are `Verified`, 3 are `Partial` and 41 are `specified`.

Batch 5 ([ecosystem#38](https://github.com/svelderrainruiz/ecosystem/issues/38)) inventories the first persona, SYS-REQ-026 to SYS-REQ-045, on the laptop and the workstation on 2026-12-05 against `7b7a088`; its runs are listed under [Batch 5 runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#batch-5-runs). Every inspection only reads, and from the laptop only names, counts, versions, ports and hashes are recorded. Neither machine runs the first persona, no bake-off record, labelled test set, `owui-doc-sync` job or challenge record exists, and no passing install is recorded, so all 20 rows stay `specified`; SYS-REQ-026 and SYS-REQ-040 fail outright. Each gap has its own issue, [#59](https://github.com/svelderrainruiz/ecosystem/issues/59) to [#67](https://github.com/svelderrainruiz/ecosystem/issues/67). After batch 5, of the SyRS's 66 rows 22 are `Verified`, 3 are `Partial` and 41 are `specified`.

The DRS intake ([ecosystem#52](https://github.com/svelderrainruiz/ecosystem/issues/52)) adds SYS-REQ-075 to SYS-REQ-078, which take in the released interfaces of the DIAdem Reviewer Station (DRS). They are checked on 2026-12-08 against DRS `v0.2.0`, published at 05:44:15Z as an immutable release, with tag commit `d6daafdfe034ea9376426bc4a9fe0f4803c2116b739444c83a4348f0f89ab714`: the RTM and the SRS at the tag, the release asset, and the tests at the tag. Nothing on DRS's `develop` branch counts as evidence. SYS-REQ-078 is `Verified`. SYS-REQ-075, SYS-REQ-076 and SYS-REQ-077 are `Partial`: every condition of their fit criteria is shown, but each cites a DRS row that is `Partial` at the tag, whose open conditions it keeps. Of the 84 rows, 25 are `Verified`, 7 are `Partial` and 52 are `specified`. The runs are listed under [DRS intake runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#drs-intake-runs).

The status view rows ([ecosystem-ops#106](https://github.com/svelderrainruiz/ecosystem-ops/issues/106)) add SYS-REQ-079 to SYS-REQ-084 on 2026-12-17, on the operator's word of 16:28:31+01:00 of that day: the lead of ecosystem-ops wrote them from the six rows it had proposed for the twelve software requirements of its lane without a parent on main. They are checked on 2026-12-17 against ecosystem-ops `6f1fdd9` and ecosystem-ui `2d5f874`; their evidence is under [SYS-REQ-079](#sys-req-079).

## Batch 1 runs

All runs use CPython 3.14.4.

| Where | Command | Result lines |
|-------|---------|--------------|
| The workstation, a clone at `9c772d6` | `python3 -m unittest discover -s tests -t . -v` | `Ran 1785 tests in 102.619s`, `OK` (no skip: `makensis` v3.10-2 and `pwsh` 7.6.1 are present) |
| The workstation, same clone | `python3 -m unittest tests.test_loop tests.test_loop_writer_verifier tests.test_quote_check -v` | `Ran 25 tests in 0.006s`, `OK` |
| CI run [47314029684](https://github.com/svelderrainruiz/ecosystem/actions/runs/47314029684) on `9c772d6`, job `unit tests` | the workflow's test step | `Successfully set up CPython (3.14.4)`; `Ran 1785 tests in 185.858s`, `OK (skipped=19)`; the 19 skips are installer `makensis` tests; `makensis -WX concentrator.nsi` succeeded (CI installs `nsis` 3.09 from apt) |
| CI run [47310725675](https://github.com/svelderrainruiz/ecosystem/actions/runs/47310725675), job `partner files`, on the head of [#29](https://github.com/svelderrainruiz/ecosystem/pull/29) (`b928f2b2`, the tree of `9c772d6`) | the workflow's partner check | `Successfully set up CPython (3.14.4)`; the step "The interpreter is the pinned patch version" succeeded |

Each inspection is linked to its complete script, command and output under [Inspection scripts](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#inspection-scripts). They were re-run on 2026-12-04 in a fresh clone of the repository at `9c772d6` on the workstation (Python 3.14.4, PowerShell 7.6.1), from the clone's root with the scripts in `../inspect/`; I-002 and I-022 ran on the laptop, where the site commands of batch 2 ran.

## Re-check runs

The re-check ran on 2026-12-04 on these commits on top of `main` `56e53ee`; the others on the branch change only the documents:

- `d5f48e5`: SYS-REQ-060's fit criterion says a private release shows only as `yes`, `none` or `unknown`; the docstring of `concentrator/render.py` (line 112) says the same, and the new test `test_concentrator.py::TestPublicAliases::test_a_masked_release_shows_only_as_yes_none_or_unknown` (770–780) asserts it ([#46](https://github.com/svelderrainruiz/ecosystem/issues/46)).
- `321cac3`: a masked `unknown` release drops its `release_reason`, which can name the private repository's tag (`render.py` line 122); the test now gives the `unknown` row a real reason and asserts that neither the page nor `status.json` shows it (770–786).
- `7f239d3`: SYS-REQ-057's uninstaller leaves the configuration file and the `secrets` folder with the persona's SSH key ([#45](https://github.com/svelderrainruiz/ecosystem/issues/45), part 1).
- `30d0d00`: SYS-REQ-002 names the fields a private member shows, and its fit criterion the two allowlists of ecosystem-site's `scripts/check-site.mjs` ([#47](https://github.com/svelderrainruiz/ecosystem/issues/47)).

From `9c772d6` to `30d0d00`, `concentrator/` changed only in that docstring, `test_concentrator_surfaces.py` and `test_concentrator_persona.py` did not change, and `test_concentrator.py` changed only by the new test, so its lines after 768 moved down by 12. `321cac3` changed only `render.py` (line 122 and the docstring) and that test, which moved the lines after 780 down by 6 more.

| Where | Command | Result lines |
|-------|---------|--------------|
| The workstation, a fresh clone of `main` with the three commits applied (`30d0d00`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t . -v` (CI's command) | `Ran 1788 tests in 101.559s`, `OK` (no skip: `makensis` v3.10-2 and `pwsh` 7.6.1 are present); `test_a_masked_release_shows_only_as_yes_none_or_unknown … ok` |
| The laptop, the new test against three changes of `render.py` line 120 (`unknown` becomes `yes`; `unknown` becomes `none`; `none` becomes `yes`), each restored afterwards | `python -m unittest tests.test_concentrator.TestPublicAliases.test_a_masked_release_shows_only_as_yes_none_or_unknown` | `FAILED (failures=1)` for each of the three |
| The laptop, the same test at `321cac3` with `render.py` line 122 (`row.pop("release_reason", None)`) removed, then restored | `python -m unittest tests.test_concentrator.TestPublicAliases.test_a_masked_release_shows_only_as_yes_none_or_unknown` | `FAILED (failures=1)`, `AssertionError: True is not false` |
| The laptop, at `321cac3` with line 122 in place | `python -m unittest tests.test_concentrator` | `Ran 58 tests in 3.418s`, `OK` |
| The workstation, a fresh clone of `main` with the branch's six commits up to `e908c07` applied (`e908c07`, whose code is that of `321cac3`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command, without `-v`) | `Ran 1788 tests in 99.196s`, `OK` |
| The laptop, a fresh clone of ecosystem-site | `git -c core.autocrlf=false clone -q https://github.com/svelderrainruiz/ecosystem-site.git <temp>`, then `git log -1 --format='%H %ci %s'` | `de1f62d411d7abba89dbbe10c5780267c2fdbbc0 2026-12-04 05:29:26 -0700 Merge pull request #42 from svelderrainruiz/agent/41-member-note-refresh`: `main` has not moved since batch 2, and its latest `pages` run on `main` is still [47334717086](https://github.com/svelderrainruiz/ecosystem-site/actions/runs/47334717086) (`de1f62d`, success) |
| The operator's laptop, [K18](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20134581) on discussion #25 | the five steps of K18, ticked by the operator | see below |

K18 ([#30](https://github.com/svelderrainruiz/ecosystem/issues/30) step 4) asked the operator to: (1) download `concentrator-installer.exe` from [concentrator-v0.3.0](https://github.com/svelderrainruiz/ecosystem/releases/tag/concentrator-v0.3.0), whose tag is commit `9c772d6`, and check that its SHA-256 is `2CFFF1EBD32B4FDC3F022E7B275F5628E87EF708C05EE4BF74697DA2BA7FED16`; (2) run it with the first choice, *Ecosystem Concentrator*, over the laptop's 0.1.4, and check that `ecosystem-status.cmd --version` prints `concentrator 0.3.0`; (3) set `"persona_canonical": true` in `concentrator.json`; (4) close any open persona Sandbox and build the canonical folder, whose last line must read `summary.txt  2856 bytes  SHA-256 e601a2cc24c59a0df5993a67507bfebde42cfc86411523afe752cfb2dffa4ca6`; (5) open Start Menu → *Ecosystem* → *Benchmark Actor Persona (Sandbox)*, whose console must show `canonical: summary.txt SHA-256 e601a2cc24c59a0df5993a67507bfebde42cfc86411523afe752cfb2dffa4ca6 matches the manifest` and end with `RESULT: PASS`. The operator ticked its box "**Done:** the persona run ended with `RESULT: PASS`, and its canonical line says "matches the manifest"." at 15:19:49 Amsterdam:

```
$ gh api graphql -f query='query{repository(owner:"svelderrainruiz",name:"ecosystem"){discussion(number:25){comments(last:60){nodes{databaseId lastEditedAt editor{login} userContentEdits(first:10){nodes{editedAt editor{login}}}}}}}}' --jq '.data.repository.discussion.comments.nodes[] | select(.databaseId==20134581)'
{"databaseId":20134581,"editor":{"login":"svelderrainruiz"},"lastEditedAt":"2026-12-04T14:19:49Z","userContentEdits":{"nodes":[{"editedAt":"2026-12-04T14:19:49Z","editor":{"login":"svelderrainruiz"}},{"editedAt":"2026-12-04T10:46:17Z","editor":{"login":"ecosystem-laptop-commander"}}]}}
```

The tick records the result of step 5 only: it quotes no other console line, and K18 neither opens the *Workstation Open WebUI (Sandbox)* entry nor uninstalls.

The second re-check ran on 2026-12-04 on these commits on top of `main` `7413821`; the other commits on the branch change only the documents:

- `b12cc68`: each value inside a section has its own state ([#49](https://github.com/svelderrainruiz/ecosystem/issues/49)). In `concentrator/collectors.py`, `parse_remote` (322–347) makes each PostgreSQL unit `ok` only when it is `active` and otherwise `unknown` with a reason, makes an empty list `unknown` ("no postgresql unit"), and gives `disk_root` the state `ok` with its figures; `unit_answer` (350–356) makes `owui_unit` `ok` only when `systemctl is-active` printed `active`. The laptop's `sandbox` and `python` values, bare strings before, become `{"state": "ok", …}` too. `concentrator/render.py` shows the new shapes: an inactive unit or a failed PostgreSQL unit shows as `unknown` with its reason on the page and the command line, and as `down` in the public view. New tests: `TestWorkstation::test_an_inactive_unit_and_a_missing_postgresql_are_unknown_with_a_reason` and `TestCollectAll::test_every_value_of_every_section_is_ok_or_unknown_with_a_one_line_reason`.
- `aa95153`: `status --html PATH` refuses a path that would take the page off the laptop ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). In `concentrator/cli.py` (line numbers as at `3806900`), `html_refusal` (95–98), through `html_destination` (101–134), refuses a UNC path, a path on a drive whose Windows `GetDriveTypeW` is `DRIVE_REMOTE` (4) (`drive_type`, 32–37, which counts every drive as local off Windows), the same two after the path is resolved, and a path inside the folder that `%OneDrive%`, `%OneDriveCommercial%` or `%OneDriveConsumer%` names; `cmd_status` (158) asks it before it collects (159–164), prints one `HtmlPathError: …; nothing was written` line and returns 2. Four new `TestCli` tests; `concentrator/README.md` line 10 documents the restriction.
- `9b9f042`: the independent review of `aa95153` found two holes, fixed here ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). First, `\??\UNC\host\share\x.html` and `\??\GLOBALROOT\Device\Mup\…` passed `html_refusal` and wrote to a share through the SMB redirector. Now `_device_rest` (43–49), `_letter` (52–53), `_unc` (56–60), `_device` (63–66) and `_drive` (69–71) treat the prefixes `\\?\`, `\\.\` and `\??\` alike (`DEVICE_PREFIXES`, 40): `\??\UNC\…` counts as UNC (107), `\??\Z:\…` goes through the drive-type check (110–112), and a device path that names no drive letter is refused (108–109, and 119–120 after resolving). Second, when `os.path.realpath` raised `OSError` (for example on `\\?\GLOBALROOT\Device\Mup\server\share\s.html`), the command printed a traceback and exited 1; now it refuses in one line, "cannot be resolved (OSError), so where it would go is unknown" (113–116), and a OneDrive root that cannot be resolved is skipped (128–131). New tests: `TestCli::test_html_on_a_device_path_is_refused_and_nothing_is_written` (1030–1038) and `TestCli::test_html_that_cannot_be_resolved_is_refused_with_one_line` (1040–1047); they move the later `TestCli` tests down by 19 lines. `9b9f042` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `3806900`.
- `9d753eb`: the delta review of `972503f` found that `\\?\<OneDrive>\x.html` and `\??\<OneDrive>\x.html` were written into a OneDrive folder ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)): `os.path.realpath` kept the `\\?\` prefix, so `_inside` (87–92) raised a different-drive `ValueError`, and `os.path.abspath` rooted `\??\C:\…` as `C:\??\C:\…`. The new `_resolve` (79–84) turns a `\\?\`, `\\.\` or `\??\` path that names a drive letter into a plain drive path before `abspath` and `realpath` and again after; `html_refusal`, now through `html_destination`, uses it for the target (114) and for each OneDrive root (129). New test: `TestCli::test_html_into_a_onedrive_folder_through_a_device_path_is_refused` (1233–1242), which runs only on Windows (`skipUnless(os.name == "nt")`, 1233), so the workstation suite skips it and the laptop run is its evidence; it moves `test_html_on_a_local_drive_outside_onedrive_is_written` down by 11 lines. `9d753eb` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `3806900`.
- `ef41e0c`: a Copilot review of the pull request found that `os.path.realpath`'s default `strict=False` leaves a symlink loop unresolved, so `html_refusal` passed, the status files were written, and the write of the page then raised `OSError` ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). `_resolve` (79–84) now calls `os.path.realpath(…, strict=os.path.ALLOW_MISSING)` (84): a missing file is still allowed, and a loop raises, which `html_refusal` turns into its "cannot be resolved" refusal (113–116) before anything is collected or written. `os.path.ALLOW_MISSING` exists in Python 3.14.4, which `.python-version`, CI, the laptop and the workstation all use. New test: `TestCli::test_html_through_a_symlink_loop_is_refused_before_anything_is_written` (1049–1055), which skips where a symlink cannot be created (1053–1054), as under the laptop's account, so the workstation run is its evidence; it moves the later `TestCli` tests down by 8 lines. `ef41e0c` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `3806900`.
- `95ea148`: two more findings ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). A Copilot review found that cutting the whole `HtmlPathError` line at 300 characters dropped the reason for a long path; `html_refusal` now shows the path through `collectors.one_line(target, SHOWN_PATH)` (96), with `SHOWN_PATH = 120` (28), so the reason always stays on the line. The independent review found that an `--html` path in a folder that does not exist passed the check, so `status.json` and `status.html` were written before the copy raised `FileNotFoundError`; `cmd_status` (128) now refuses it, "is in a folder that does not exist" (131–132), before anything is collected or written. New tests: `TestCli::test_html_refusal_keeps_its_reason_for_a_long_path` (1056–1061) and `TestCli::test_html_into_a_missing_folder_is_refused_before_anything_is_written` (1063–1065); they move the later `TestCli` tests down by 11 lines. `95ea148` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `95ea148`; `b445b6b` replaces its folder check.
- `b445b6b`: a Copilot review and the independent review found that `95ea148`'s folder check looked at the path as given, not where it resolves ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)): `\??\C:\<existing folder>\x.html` was refused, a symlink into a missing folder passed, and a target that is itself a folder passed; the last two then failed after the status files were written. The new `html_destination_problem` (128–137) checks the `_resolve`d destination (132): it refuses "is a folder, not a file" (133–134) and "is in a folder that does not exist" (135–136). `cmd_status` (140) asks it after `html_refusal` (143), before anything is collected or written (141–146). `TestCli::test_html_into_a_missing_folder_is_refused_before_anything_is_written` (1063–1067) now also refuses a folder target (1066–1067). New tests: `TestCli::test_html_through_nt_prefix_into_an_existing_folder_is_written` (1069–1077), which runs only on Windows (`skipUnless(os.name == "nt")`, 1069), so the laptop run is its evidence, and `TestCli::test_html_through_a_symlink_into_a_missing_folder_is_refused` (1079–1085), which skips where a symlink cannot be created (1083–1084), as under the laptop's account, so the workstation run is its evidence; they move the later `TestCli` tests down by 20 lines. `b445b6b` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `b445b6b`.
- `fc7d32b`: the independent review gave `--html` a junction to a folder that no longer exists ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)): it resolved to a missing path inside an existing folder, so the checks passed, and the copy failed after the status files were written. `_plain` (74–76) is split out of `_resolve` (79–83), and `html_destination_problem` (130–142) gains a third check after the missing-folder check (138–139): a target that, with any drive-letter device prefix removed, exists (`os.path.lexists`) but did not resolve to a file is refused, "exists but is not a file, such as a link to a folder that is gone" (140–141). `cmd_status` (145) asks it (148) before anything is collected or written (146–151). New test: `TestCli::test_html_naming_a_junction_to_a_missing_folder_is_refused` (1079–1087), which runs only on Windows (`skipUnless(os.name == "nt")`, 1079), so the workstation suite skips it and the laptop run is its evidence; it moves the later `TestCli` tests down by 10 lines. `fc7d32b` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `fc7d32b`.
- `2ced973`: a Copilot review of the pull request, at `48edd2f`, found that on POSIX `os.path.abspath` removed a `..` as text before `os.path.realpath` followed the link ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)): `local/link/../copy.html`, with `link` pointing to `OneDrive/nested`, was checked as `local/copy.html`, while the write reached `OneDrive/copy.html`. `_resolve` (79–84) now gives `realpath` the path as given, `_plain(os.path.realpath(_plain(text), strict=os.path.ALLOW_MISSING))` (84), and its docstring says why; `html_destination_problem`'s third check (141) is now `os.path.lexists(_plain(target))`. New test: `TestCli::test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` (1122–1134), which is skipped on Windows (`skipIf(os.name == "nt")`, 1122), because Windows applies `..` before following links, so the write stays beside the link, and skips where a symlink cannot be created (1129–1130); the workstation run is its evidence. It moves the later `TestCli` tests down by 14 lines. `2ced973` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `2ced973`.
- `bf7a831`: the independent review of `2ced973` found that on POSIX `nosuch/../x.html` passed the check, because `os.path.realpath` with `ALLOW_MISSING` drops `missing/..` as text, while the kernel fails the open, so the write raised `FileNotFoundError` after the status files were written ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)); `fc7d32b` had this too. In `html_destination_problem` (131–144) the missing-folder check (140–141) now also refuses when the folder of the path as given, `os.path.dirname(_plain(target)) or os.curdir`, does not exist, with the same "is in a folder that does not exist", and the docstring (132–135) says why. `TestCli::test_html_into_a_missing_folder_is_refused_before_anything_is_written` (1063–1071) gains a branch that runs only off Windows (1068–1071): `--html <folder>/missing/../copy.html` is refused through `refused` with "is in a folder that does not exist", and `<folder>/copy.html` is not written; the workstation run is its evidence. It moves the later `TestCli` tests down by 4 lines. `bf7a831` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `bf7a831`.
- `65ecea8`: the independent review of `bf7a831` found that on Windows a `\\?\` or `\??\` path with a `.` or `..` part passed the check, because `_plain` drops the prefix and the `..` is then removed as text, while Windows opens such a path as written, so the write raised `FileNotFoundError` or `OSError` 22 after the status files were written ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)); no such path could reach a OneDrive folder, and `2ced973` had this too. `html_destination_problem` (131–148) now first refuses a target whose `_device_rest` has a `.` or `..` part (138–140), "is a device path with a . or .. part, which Windows does not remove in that form", and the docstring (132–136) says so. New test: `TestCli::test_html_device_path_with_a_dot_part_is_refused_before_anything_is_written` (1083–1090), which runs only on Windows (`skipUnless(os.name == "nt")`, 1083), so the workstation suite skips it and the laptop run is its evidence; it moves the later `TestCli` tests down by 9 lines. `65ecea8` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `65ecea8`.
- `065db2a`: the independent review of `65ecea8` found that a `\\?\` or `\??\` path whose folder name ends in a dot or a space passed the check, because resolving the path drops the trailing dot or space as text while Windows opens the name literally, so the write raised after the status files were written ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). The check of the folder as given (145–146) now uses `os.path.dirname(target)` with the prefix included, so the folder is checked exactly as the write opens it, and such a path is refused with "is in a folder that does not exist"; the docstring (132–137) says so. `TestCli::test_html_device_path_with_a_dot_part_is_refused_before_anything_is_written` is renamed `TestCli::test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` (1083–1093) and also refuses `\\?\<folder>\existing.\d.html`, `\\?\<folder>\existing \e.html` and `\??\<folder>\existing.\f.html` (1090–1092); it runs only on Windows, so the laptop run is its evidence, and it moves the later `TestCli` tests down by 3 more lines. `065db2a` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `065db2a`.
- `5aa0fcb`: the review of `065db2a` found that on Windows a folder name ending in a space (`existing \x.html`) and reserved names such as `COM9` or `LPT1` passed the checks, so the write raised after the status files were written ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)); neither could take the page off the laptop. For the whole class, `cmd_status` (152–173) now writes the `--html` page (163) before the status files (168) and catches `OSError` (164): it prints one line, `HtmlPathError: --html <path> could not be written (<Type>: <strerror>); nothing was written`, and returns 2 (165–167). Collecting only reads, so nothing is written for any failure of the write itself; the checks before collecting (153–158) stay as the early refusals. New test: `TestCli::test_html_that_fails_to_write_is_refused_before_the_status_files_are_written` (1106–1122), which runs on every platform with a simulated `PermissionError` on the write and, on Windows, also with a real `existing \y.html` and `COM9`; its `import base64` (line 4) moves every later line of the test file down by 1, and the tests after it by 19. `5aa0fcb` changes only `concentrator/cli.py` and `tests/test_concentrator.py`. Line numbers in this bullet are those of `5aa0fcb`.
- `56faf8b`: the review of `5aa0fcb` showed that `write_text` emptied an existing file before a failed write, while the line said "nothing was written" ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). `cmd_status` now writes the page with `config.write_atomic(_resolve(args.html), …)` (169), which stages it in a file of its own beside the target and replaces the target with it (`concentrator/config.py` 88–102), so a failed write keeps the old page and leaves no staging file; it catches `OSError` and `ValueError` (170), and the line gives the error's `strerror` or "invalid path" (171). Writing to the resolved path puts the page exactly where the checks looked, and a symlink to a file stays a link. A folder name ending in a space and `COM9` are now written locally, where `realpath` puts them, instead of failing. `TestCli::test_html_that_fails_to_write_is_refused_before_the_status_files_are_written` became `TestCli::test_html_that_fails_to_write_is_refused_and_keeps_the_old_page` (1106–1129), with a simulated `os.replace` `PermissionError` on every platform and a real read-only file on Windows; new test `TestCli::test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link` (1147–1160), which needs symlinks, so its evidence is the workstation; the later tests move down by 22 lines. `56faf8b` also carried the document changes of the re-check at `5aa0fcb`, which were meant for a commit of their own, so the commit after `5aa0fcb` changed code too. `eafd40d` changes only `tests/test_concentrator.py`: it moves the assertions inside each subtest. Line numbers in this bullet are those of `3806900`.
- `ab3fb40`: the review of `eafd40d` found that `write_atomic`'s staging name borrowed the target's name ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)): a valid name of 243 to 255 characters was refused, because the staging name grew past the limit, and `ads.html:s` made the staging file a stream of a new, empty `ads.html`, which was left behind. `concentrator/config.py`'s `write_atomic` (88–102) now stages as `.concentrator-*.tmp` (92), and its docstring says why (89–90). New Windows-only test `TestCli::test_html_staging_name_does_not_borrow_the_target_name` (1131–1145); the later tests move down by 16 lines. The commit after `eafd40d`, `55befac`, changes only the documents; `ab3fb40` changes code again. Line numbers in this bullet are those of `3806900`.
- `3806900`: a Copilot review of `9af809e` found that `cmd_status` resolved the `--html` path a second time for the write, after collecting, so a link on the way that was retargeted into a OneDrive folder while the status was collected took the page there ([#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). The checks now live in `html_destination` (101–134), which returns either the refusal or the path it resolved once (134); `html_refusal` (95–98) wraps it, `html_destination_problem` (137–155) takes that path (148), and `cmd_status` (158–179) gets it before collecting (160) and writes to it (169). New test `TestCli::test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked` (1162–1184), which needs symlinks, so its evidence is the workstation; the later tests move down by 24 lines. The commit after `ab3fb40`, `9af809e`, changes only the documents; `3806900` changes code again. Line numbers in this bullet are those of `3806900`.

| Where | Command | Result lines |
|-------|---------|--------------|
| The laptop (Windows, Python 3.14.4), the branch at `aa95153` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 100 tests in 13.591s`, `OK` |
| The workstation, a fresh clone of `main` with the two commits applied (`aa95153`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1794 tests in 99.470s`, `OK` |
| The laptop, at `aa95153` with `concentrator/collectors.py` and `concentrator/render.py` as at `7413821` (`git show 7413821:<file>`), then restored | `python -m unittest tests.test_concentrator.TestCollectAll.test_every_value_of_every_section_is_ok_or_unknown_with_a_one_line_reason` | `AssertionError: 'active' is not an instance of <class 'dict'> : workstation.owui_unit[0]`, `FAILED (failures=1)` |
| The same | `python -m unittest tests.test_concentrator.TestWorkstation.test_an_inactive_unit_and_a_missing_postgresql_are_unknown_with_a_reason` | `AssertionError: 'inactive' != {'state': 'unknown', 'reason': 'systemctl[58 chars]ive'}`, `FAILED (failures=1)` |
| The laptop (Windows, Python 3.14.4), the branch at `9b9f042` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 102 tests in 13.605s`, `OK` |
| The workstation, a fresh clone of `main` with the branch's commits up to the docs commit after `9b9f042` applied (its code is that of `9b9f042`; its tree differs from this page only in this cell) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1796 tests in 103.085s`, `OK` |
| The laptop, at `9b9f042` with `concentrator/cli.py` as at `b999c95` (`git show b999c95:concentrator/cli.py`, whose code is that of `aa95153`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_on_a_device_path_is_refused_and_nothing_is_written` | `FileNotFoundError: [Errno 2] No such file or directory: '\\??\\UNC\\server\\share\\s.html'`, `FAILED (errors=1)`: the device path is not refused |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_that_cannot_be_resolved_is_refused_with_one_line` | `OSError: [Errno 6] The handle is invalid`, `FAILED (errors=1)`: the error escapes as a traceback |
| The laptop, at `3806900` with the early checks (`concentrator/cli.py` 159–164) replaced by `destination = _resolve(args.html)` in `cmd_status` (158), so the page goes where the path resolves, unchecked, then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_on_a_unc_path_is_refused_and_nothing_is_written` | `AssertionError: Tuples differ: (2, [{'workstation_ssh_alias': '', 'workstatio[455 chars]se}]) != (2, [])`, `FAILED (failures=1)`: the write to the share fails and the command exits 2, but only after it has collected, where the refusal collects nothing |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_on_a_device_path_is_refused_and_nothing_is_written` | `OSError: [WinError 123] The filename, directory name, or volume label syntax is incorrect: 'C:\\??\\UNC\\server\\share\\s.html'`, `FAILED (errors=1)`: resolving the path, now outside the write's `try`, raises |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_that_cannot_be_resolved_is_refused_with_one_line` | `OSError: [Errno 6] The handle is invalid`, `FAILED (errors=1)`: resolving the path, now outside the write's `try`, raises |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_loop_is_refused_before_anything_is_written` | `OK (skipped=1)`: the laptop's account cannot create a symlink; the workstation's negative run for this test is below |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_refusal_keeps_its_reason_for_a_long_path` | `AssertionError: Tuples differ: (2, [{'workstation_ssh_alias': '', 'workstatio[455 chars]se}]) != (2, [])`, `FAILED (failures=1)` |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_into_a_missing_folder_is_refused_before_anything_is_written` | `AssertionError: Tuples differ: (2, [{'workstation_ssh_alias': '', 'workstatio[455 chars]se}]) != (2, [])`, `FAILED (failures=1)` |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_through_nt_prefix_into_an_existing_folder_is_written` | `OK`: the path is allowed with or without the refusal |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` | `AssertionError: Tuples differ: (0, [{'workstation_ssh_alias': '', 'workst[459 chars]se}]) != (2, [])`, `FAILED (failures=1)`: the page is written where the path resolves |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_naming_a_junction_to_a_missing_folder_is_refused` | `AssertionError: Tuples differ: (0, [{'workstation_ssh_alias': '', 'workst[459 chars]se}]) != (2, [])`, `FAILED (failures=1)`: the page is written where the path resolves |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_into_a_missing_folder_is_refused` | `OK (skipped=1)`: the laptop's account cannot create a symlink; the workstation's negative run for this test is below |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_on_a_network_drive_is_refused_and_nothing_is_written` | `AssertionError: Tuples differ: (2, [{'workstation_ssh_alias': '', 'workstatio[455 chars]se}]) != (2, [])`, `FAILED (failures=1)` |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_inside_a_onedrive_folder_is_refused_and_nothing_is_written` | `AssertionError: Tuples differ: (0, [{'workstation_ssh_alias': '', 'workst[459 chars]se}]) != (2, [])`, `FAILED (failures=1)` |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` | `OK (skipped=1)`: the test is skipped on Windows; the workstation's negative run for this test is below |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_into_a_onedrive_folder_through_a_device_path_is_refused` | `AssertionError: Tuples differ: (0, [{'workstation_ssh_alias': '', 'workst[459 chars]se}]) != (2, [])`, `FAILED (failures=1)` |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_on_a_local_drive_outside_onedrive_is_written` | `AssertionError: Items in the second set but not the first:`, `FAILED (failures=1)`: no drive type was looked up |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_that_fails_to_write_is_refused_and_keeps_the_old_page` | `OK`: the write-first order alone refuses its failed writes, with or without the checks before collecting |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link` | `OK (skipped=1)`: the laptop's account cannot create a symlink; the workstation's run of this test is below |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_staging_name_does_not_borrow_the_target_name` | `OK`: the staging name, not the early refusals, decides this test |
| The same | `python -m unittest tests.test_concentrator.TestCli.test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked` | `OK (skipped=1)`: the laptop's account cannot create a symlink; the workstation's run of this test is below |
| The laptop (Windows, Python 3.14.4), the branch at `9d753eb` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 103 tests in 13.727s`, `OK` |
| The workstation, a fresh clone of `main` with the branch's commits up to `9d753eb` applied (`9d753eb`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1797 tests in 103.881s`, `OK (skipped=1)`: the skip is `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, which runs only on Windows |
| The laptop, at `9d753eb` with `concentrator/cli.py` as at `972503f` (`git show 972503f:concentrator/cli.py`, whose code is that of `9b9f042`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_into_a_onedrive_folder_through_a_device_path_is_refused` | `AssertionError: Tuples differ: (0, [{'workstation_ssh_alias': '', 'workst[459 chars]se}]) != (2, [])`, `FAILED (failures=1)`: exit 0, and the page is written into the OneDrive folder |
| The workstation, at `ef41e0c` | `python3 -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_loop_is_refused_before_anything_is_written` | `Ran 1 test in 0.001s`, `OK` |
| The workstation, at `ef41e0c` with `concentrator/cli.py` as at `a294878` (whose code is that of `9d753eb`) | the same | `OSError: [Errno 40] Too many levels of symbolic links: '/tmp/<tmp>/loop/copy.html'`, `FAILED (errors=1)`: the refusal passes and the write of the page raises |
| The workstation, a fresh clone of `main` with the branch's commits up to `ef41e0c` applied (`ef41e0c`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1798 tests in 98.894s`, `OK (skipped=1)`: the skip is `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, which runs only on Windows |
| The laptop (Windows, Python 3.14.4), the branch at `ef41e0c` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 104 tests in 13.268s`, `OK (skipped=1)`: the skip is `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, because the laptop's account cannot create a symlink |
| The laptop, at `95ea148` with `concentrator/cli.py` as at `8c97ca9` (whose code is that of `ef41e0c`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_refusal_keeps_its_reason_for_a_long_path tests.test_concentrator.TestCli.test_html_into_a_missing_folder_is_refused_before_anything_is_written` | `AssertionError: 'is a UNC path' not found in 'HtmlPathError: --html \\\\?\\UNC\\server\\share\\deep…'` (the line is cut at 300 characters before its reason) and `FileNotFoundError: [Errno 2] No such file or directory: '<temp>\\missing\\copy.html'`, `FAILED (failures=1, errors=1)` |
| The laptop (Windows, Python 3.14.4), the branch at `95ea148` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 106 tests in 13.656s`, `OK (skipped=1)`: the skip is `test_html_through_a_symlink_loop_is_refused_before_anything_is_written` |
| The workstation, a fresh clone of `main` with the branch's commits up to `95ea148` applied (`95ea148`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1800 tests in 99.253s`, `OK (skipped=1)`: the skip is `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, which runs only on Windows |
| The laptop, at `b445b6b` with `concentrator/cli.py` as at `ab67399` (whose code is that of `95ea148`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_into_a_missing_folder_is_refused_before_anything_is_written tests.test_concentrator.TestCli.test_html_through_nt_prefix_into_an_existing_folder_is_written` | `PermissionError: [Errno 13] Permission denied` (the folder target is opened as a file) and `AssertionError: 2 != 0` (the `\??\` path into an existing folder is refused), `FAILED (failures=1, errors=1)` |
| The laptop (Windows, Python 3.14.4), the branch at `b445b6b` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 108 tests in 13.478s`, `OK (skipped=2)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written` and `test_html_through_a_symlink_into_a_missing_folder_is_refused`, because the laptop's account cannot create a symlink |
| The workstation, at `b445b6b` | `python3 -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_into_a_missing_folder_is_refused tests.test_concentrator.TestCli.test_html_into_a_missing_folder_is_refused_before_anything_is_written` | `OK` |
| The workstation, at `b445b6b` with `concentrator/cli.py` as at `ab67399` (whose code is that of `95ea148`) | the same | `FileNotFoundError: [Errno 2] No such file or directory: '/tmp/<tmp>/copy.html'` and `IsADirectoryError: [Errno 21] Is a directory: '/tmp/<tmp>/existing'`, `FAILED (errors=2)` (`<tmp>` is the test's temporary folder) |
| The workstation, a fresh clone of `main` with the branch's commits up to `b445b6b` applied (`b445b6b`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1802 tests in 102.587s`, `OK (skipped=2)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused` and `test_html_through_nt_prefix_into_an_existing_folder_is_written`, which run only on Windows |
| The laptop, at `fc7d32b` with `concentrator/cli.py` as at `af0d52b` (whose code is that of `b445b6b`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_naming_a_junction_to_a_missing_folder_is_refused` | `PermissionError: [Errno 13] Permission denied: '<temp>\junction'`, `FAILED (errors=1)`: the junction passes the check and the copy fails after the status files are written |
| The laptop (Windows, Python 3.14.4), the branch at `fc7d32b` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 109 tests in 13.566s`, `OK (skipped=2)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written` and `test_html_through_a_symlink_into_a_missing_folder_is_refused`, because the laptop's account cannot create a symlink |
| The workstation, a fresh clone of `main` with the branch's commits up to `fc7d32b` applied (`fc7d32b`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1803 tests in 100.593s`, `OK (skipped=3)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written` and `test_html_naming_a_junction_to_a_missing_folder_is_refused`, which run only on Windows |
| The workstation, at `2ced973` with `concentrator/cli.py` as at `fc7d32b` | `python3 -m unittest tests.test_concentrator.TestCli.test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` | `AssertionError: Tuples differ: (0, [...]) != (2, [])`, `FAILED (failures=1)`: the path is not refused and the page is written into the OneDrive folder |
| The laptop (Windows, Python 3.14.4), the branch at `2ced973` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 110 tests in 13.649s`, `OK (skipped=3)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written` and `test_html_through_a_symlink_into_a_missing_folder_is_refused`, because the laptop's account cannot create a symlink, and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused`, which is skipped on Windows |
| The workstation, a fresh clone of `main` with the branch's commits up to `2ced973` applied (`2ced973`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1804 tests in 100.608s`, `OK (skipped=3)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written` and `test_html_naming_a_junction_to_a_missing_folder_is_refused`, which run only on Windows; `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` ran and passed |
| The workstation, at `bf7a831` with `concentrator/cli.py` as at `a97bca6` (whose code is that of `2ced973`) | `python3 -m unittest tests.test_concentrator.TestCli.test_html_into_a_missing_folder_is_refused_before_anything_is_written` | `FileNotFoundError: [Errno 2] No such file or directory: '<temp>/missing/../copy.html'`, `FAILED (errors=1)`: the path passes the check and the write fails after the status files are written (`<temp>` is the test's temporary folder) |
| The laptop (Windows, Python 3.14.4), the branch at `bf7a831` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 110 tests in 13.590s`, `OK (skipped=3)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused` and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused`, as at `2ced973`; the new `missing/..` branch does not run on Windows |
| The workstation, a fresh clone of `main` with the branch's commits up to `bf7a831` applied (`bf7a831`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1804 tests in 102.841s`, `OK (skipped=3)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written` and `test_html_naming_a_junction_to_a_missing_folder_is_refused`, which run only on Windows |
| The laptop, at `65ecea8` with `concentrator/cli.py` as at `d4eb2a9` (whose code is that of `bf7a831`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_device_path_with_a_dot_part_is_refused_before_anything_is_written` | `FileNotFoundError: [Errno 2] No such file or directory: '\\?\<temp>\nosuch\..\a.html'`, `FAILED (errors=1)`: the path passes the check and the write fails after the status files are written |
| The laptop (Windows, Python 3.14.4), the branch at `65ecea8` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 111 tests in 13.579s`, `OK (skipped=3)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused` and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused`, as at `2ced973` |
| The workstation, a fresh clone of `main` with the branch's commits up to `65ecea8` applied (`65ecea8`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1805 tests in 102.354s`, `OK (skipped=4)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused` and `test_html_device_path_with_a_dot_part_is_refused_before_anything_is_written`, which run only on Windows |
| The laptop, at `065db2a` with `concentrator/cli.py` as at `65ecea8`, then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` | `FileNotFoundError: [Errno 2] No such file or directory: '\\?\<temp>\existing.\d.html'`, `FAILED (errors=1)`: the folder `existing.` passes the check and the write fails after the status files are written |
| The laptop (Windows, Python 3.14.4), the branch at `065db2a` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 111 tests in 13.784s`, `OK (skipped=3)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused` and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused`, as at `65ecea8` |
| The workstation, a fresh clone of `main` with the branch's commits up to `065db2a` applied (`065db2a`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1805 tests in 99.618s`, `OK (skipped=4)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused` and `test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written`, which run only on Windows |
| The laptop, at `5aa0fcb` with `concentrator/cli.py` as at `a037d3c` (whose code is that of `065db2a`), then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_that_fails_to_write_is_refused_before_the_status_files_are_written` | `PermissionError: [Errno 13] Access is denied`, `FileNotFoundError: [Errno 2] No such file or directory: '<temp>\existing \y.html'`, `FileNotFoundError: [Errno 2] No such file or directory: 'COM9'`, `FAILED (errors=3)`: each write fails after the status files are written |
| The laptop (Windows, Python 3.14.4), the branch at `5aa0fcb` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 112 tests in 13.691s`, `OK (skipped=3)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused` and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused`, as at `065db2a` |
| The workstation, a fresh clone of `main` with the branch's commits up to `5aa0fcb` applied (`5aa0fcb`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1806 tests in 102.998s`, `OK (skipped=4)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused` and `test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written`, which run only on Windows |
| The laptop, at `eafd40d` with `concentrator/cli.py` as at `5aa0fcb`, then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_that_fails_to_write_is_refused_and_keeps_the_old_page` | `PermissionError: [Errno 13] Access is denied`, `AssertionError: True is not false`, `FAILED (failures=1, errors=1)`: the read-only file's write fails, and the simulated failure leaves the old page emptied |
| The workstation, at `eafd40d` with `concentrator/cli.py` as at `5aa0fcb` | `python3 -m unittest tests.test_concentrator.TestCli.test_html_that_fails_to_write_is_refused_and_keeps_the_old_page tests.test_concentrator.TestCli.test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link` | `PermissionError: [Errno 13] Access is denied`, `FAILED (errors=1)`: the failed-write test fails; the symlink test passes there too, and guards the atomic write against replacing the link |
| The laptop (Windows, Python 3.14.4), the branch at `eafd40d` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 113 tests in 13.589s`, `OK (skipped=4)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused` and `test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link`, which need a symlink, and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` |
| The workstation, a fresh clone of `main` with the branch's commits up to `eafd40d` applied (`eafd40d`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1807 tests in 102.414s`, `OK (skipped=4)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused` and `test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written`, which run only on Windows. The commit after `eafd40d`, `55befac`, changes only the documents, but `ab3fb40` changes code, so the run at `ab3fb40` below stands for the branch's head |
| The laptop, at `ab3fb40` with `concentrator/config.py` as at `55befac`, then restored | `python -m unittest tests.test_concentrator.TestCli.test_html_staging_name_does_not_borrow_the_target_name` | `AssertionError: Tuples differ: (2, []) != (0, ['xxx…ml'])`: the long name was refused; `AssertionError: Tuples differ: (2, ['ads.html']) != (2, ['xxx…ml'])`: an empty `ads.html` was left; `FAILED (failures=2)` |
| The laptop (Windows, Python 3.14.4), the branch at `ab3fb40` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 114 tests in 13.740s`, `OK (skipped=4)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused` and `test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link`, which need a symlink, and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` |
| The workstation, a fresh clone of `main` with the branch's commits up to `ab3fb40` applied (`ab3fb40`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1808 tests in 100.249s`, `OK (skipped=5)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused`, `test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` and `test_html_staging_name_does_not_borrow_the_target_name`, which run only on Windows. The commit after `ab3fb40`, `9af809e`, changes only the documents, but `3806900` changes code, so the run at `3806900` below stands for the branch's head |
| The workstation, at `3806900` with `concentrator/cli.py` as at `9af809e` | `python3 -m unittest tests.test_concentrator.TestCli.test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked` | `AssertionError: '<!DOCTYPE html>\n<html lang="en"><head><m[2384 chars]l>\n' != 'synced page'`, `FAILED (failures=1)`: the page went into the OneDrive folder through the retargeted link |
| The laptop (Windows, Python 3.14.4), the branch at `3806900` | `python -m unittest tests.test_concentrator tests.test_concentrator_surfaces` | `Ran 115 tests in 13.686s`, `OK (skipped=5)`: the skips are `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused`, `test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link` and `test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked`, which need a symlink, and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` |
| The workstation, a fresh clone of `main` with the branch's commits up to `3806900` applied (`3806900`) | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1809 tests in 103.678s`, `OK (skipped=5)`: the skips are `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused`, `test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` and `test_html_staging_name_does_not_borrow_the_target_name`, which run only on Windows. The commit after `3806900` changes only the documents, so this run stands for the branch's head |

The inspections of this re-check are I-053 and I-056 re-run at `aa95153` on the workstation (`9b9f042`, `9d753eb`, `ef41e0c`, `95ea148`, `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `56faf8b`, `eafd40d`, `ab3fb40` and `3806900` do not change `concentrator/collectors.py`, so I-056's output stands at `3806900`), [I-053b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-053b-each-value-of-the-workstation-section-has-its-own-state) on the workstation, and [I-056b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-056b-the-sensitive-string-scan) and [I-056c](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-056c-the-html-copy-refused-on-a-real-network-drive-a-unc-path-and-onedrive) on the laptop, both re-run at `3806900`.

## SYS-REQ-004

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The repository's visibility is `public`. | `gh api repos/svelderrainruiz/ecosystem --jq .visibility` prints `public`. |

## SYS-REQ-005

Verdict: **Partial**.

| Condition | Evidence |
|-----------|----------|
| In each CI job, every interpreter that runs the ecosystem's Python code prints `Python 3.14.4`. | `.github/workflows/ci.yml` has two jobs, `test` (line 16) and `partner-files` (line 64); each runs the step "The interpreter is the pinned patch version" (lines 27–28 and 77–78) before any Python code. Both steps succeeded: run 47314029684 (`unit tests`) and run 47310725675 (`partner files`), each `Successfully set up CPython (3.14.4)`. |
| On the laptop, every interpreter that runs the ecosystem's Python code prints `Python 3.14.4`. | `.python-version` is `3.14.4`. `py -0p` lists one interpreter, `%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe`. `--version` prints `Python 3.14.4` for: that file, `%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe` and `python3.exe`, `%LOCALAPPDATA%\Python\bin\python.exe` and `python3.exe`, `py`, `python`, `python3`, and WSL Ubuntu's `/usr/bin/python3` and `/usr/bin/python3.14`. The concentrator's launcher `ecosystem-status.cmd` runs `python -m concentrator`; its Start Menu and Startup shortcuts target `pythoncore-3.14-64\python.exe` and `pythonw.exe`, and the running `python`/`pythonw` processes are those files. |
| On the workstation, every interpreter that runs the ecosystem's Python code prints `Python 3.14.4`. | `python3 --version`, `python3.14 --version`, each `/usr/bin/python3*` and `~/.local/bin/python3.14` print `Python 3.14.4`. Two other interpreters exist: `~/.local/bin/python3.8 --version` prints `Python 3.8.20` and `~/.local/bin/python3.9 --version` prints `Python 3.9.25` (managed by `uv`; `~/.local/bin` is not on the non-interactive `PATH`; no running process or virtual environment uses them). |

Not shown: that the workstation's `python3.8` (`Python 3.8.20`) and `python3.9` (`Python 3.9.25`) never run the ecosystem's Python code. Removing them, or naming what uses them and showing it is not the ecosystem's code, would show it.

## SYS-REQ-020

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| 100 % of `installer-test-*` releases have `prerelease=true`. | `gh api "repos/svelderrainruiz/ecosystem/releases?per_page=100" --jq '[.[] \| select(.tag_name\|startswith("installer-test-"))] \| "\(length) installer-test releases, prerelease=true: \([.[]\|select(.prerelease)]\|length)"'` prints `5 installer-test releases, prerelease=true: 5`. |

## SYS-REQ-021

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The repository's immutable-releases setting is enabled. | `gh api repos/svelderrainruiz/ecosystem/immutable-releases` prints `{"enabled":true,"enforced_by_owner":false}`. |
| 100 % of releases have `immutable=true`. | `gh api "repos/svelderrainruiz/ecosystem/releases?per_page=100" --jq '"\(length) releases, immutable=true: \([.[]\|select(.immutable==true)]\|length), immutable=false: \([.[]\|select(.immutable!=true)\|.tag_name]\|join(","))"'` prints `12 releases, immutable=true: 12, immutable=false: `. |

Before 2026-12-04, `installer-test-4d71a8a09e98` had `immutable=false`. At 12:37:21Z on 2026-12-04 the operator re-published it on its existing tag (still at commit `110f22de809df1828f28f96de7d029825e6dcf68`), with the same name, body and four assets with unchanged digests ([ecosystem#34](https://github.com/svelderrainruiz/ecosystem/issues/34)). `gh api repos/svelderrainruiz/ecosystem/releases/tags/installer-test-4d71a8a09e98 --jq '"\(.id) \(.immutable) \(.prerelease) \(.published_at)"'` prints `469141637 true true 2026-12-04T12:37:21Z`.

## SYS-REQ-046

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| A claim with a dead URL is rejected. | `test_quote_check.py::TestCheckQuote` `test_dead_url_http_404` (52), `_http_500` (63), `_timeout` (72), `_connection_error` (81) assert `dead_url`; `test_loop.py::TestRunVerificationLoop::test_round_1_failures_all_fixed_by_feedback_round` (60) fails a dead URL in round 1. |
| A claim with a quote not found is rejected. | `test_quote_check.py::TestCheckQuote::test_quote_not_found` (94); `test_loop.py::TestRunVerificationLoop::test_writer_is_never_called_a_third_time` (106–107: rejected, reason `quote_not_found`). |
| A claim with an empty quote is rejected. | `test_quote_check.py::TestCheckQuote::test_empty_quote_blank_string` (97), `test_empty_quote_whitespace_only` (100). In the loop, inspection [I-046](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-046-the-loop-rejects-an-empty-quote-and-insufficient-or-unparseable-replies) (`verify.loop.run_verification_loop` with the writer and the model patched; the quote check is real for the empty quote and patched to find the quote in the other two cases): `empty_quote accepted: 0 rejected: ['empty_quote']`. |
| A claim with a verifier answer of `contradicts` is rejected. | `test_loop_writer_verifier.py::TestVerifyClaim::test_contradicts_case_and_whitespace_insensitive` (77); `test_loop.py::TestRunVerificationLoop::test_some_claims_still_rejected_after_feedback_round` (88–89: rejected, reason `verifier_contradicts`). |
| A claim with a verifier answer of `insufficient` is rejected. | Inspection [I-046](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-046-the-loop-rejects-an-empty-quote-and-insufficient-or-unparseable-replies): `insufficient accepted: 0 rejected: ['verifier_insufficient']`. |
| A claim with an unparseable verifier reply is rejected. | `test_loop_writer_verifier.py::TestVerifyClaim::test_unexpected_answer_falls_back_to_insufficient` (82), `test_empty_answer_falls_back_to_insufficient` (87); inspection [I-046](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-046-the-loop-rejects-an-empty-quote-and-insufficient-or-unparseable-replies): `unparseable accepted: 0 rejected: ['verifier_insufficient']`. |

## SYS-REQ-047

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| Per run, the writer model is called at most twice. | `test_loop.py::TestRunVerificationLoop::test_writer_is_never_called_a_third_time` (105: `call_count` 2 while a claim still fails). |
| The writer model is called a second time only when a claim failed. | `test_loop.py::TestRunVerificationLoop::test_all_pass_round_1_no_feedback_round` (32: one call when every claim passes); `test_round_1_failures_all_fixed_by_feedback_round` (65: two calls after failures). |

## SYS-REQ-048

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| Each of the three modes has a software requirement. | `srs.md` lines 73–75: INST-REQ-034 (GitHub), INST-REQ-035 (local-only), INST-REQ-036 (GitLab). |
| Each of the three modes has a test case. | `test-plan.md` lines 70–72: INST-TC-029, INST-TC-030, INST-TC-031, implemented by `test_installer_runners.py` `TestForgeRegistration` (69), `TestLocalOnly` (199), `TestGitlab` (234). |
| The unit tests pass. | The workstation run and CI run 47314029684 above: `OK`. |

## SYS-REQ-051

Verdict: **Partial**.

| Condition | Evidence |
|-----------|----------|
| The generated `.wsb` has `Networking` `Default`, those five elements `Disable`, `ProtectedClient` `Enable`, 4096 MB, and a `LogonCommand` that opens Microsoft Edge at the configured workstation URL as in the configuration the commander validated on 2026-12-01. | `test_concentrator_surfaces.py::TestWsb` (328–342: equals the validated `.wsb` exactly; 347–353: no `MappedFolders`, five `Disable`, `Enable`, 4096). |
| Without the verified kit, VS Code or Node it has no `MappedFolders`. | `test_concentrator_persona.py::TestWsb` (255–267: equals the v0.1.1 `.wsb`). |
| With them it maps exactly those four folders. | `test_concentrator_persona.py::TestWsb` (214–219: the four folders and their read-only flags; 222: the `LogonCommand`). |
| The canonical folder read-only as a fifth only while `persona_canonical` is true and the folder is built. | `test_concentrator_persona.py::TestWsb` (237–242, 247–252); `TestOpenSandbox` (312–316). |
| Never a drive root, profile, `Program Files`, Windows or TEMP folder, nor a folder that holds the concentrator's data. | `test_concentrator_persona.py::TestWsb` (271–274). Inspection [I-051](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-051-folders-that-may-not-be-mapped) of `mappable` with `USERPROFILE=/x/home`, `LOCALAPPDATA=/x/home/local`, `ProgramFiles=/x/pf`, `ProgramFiles(x86)=/x/pf86`, `SystemRoot=/x/win`, `TEMP`/`TMP=/x/tmp`, data `/x/home/local/Ecosystem`: `False` for `/`, `/x/home`, `/x`, `/x/pf`, `/x/pf86`, `/x/win`, `/x/tmp`, `/x/home/local`, `/x/home/local/Ecosystem`; `True` for `/x/pf/Microsoft VS Code`, `/x/home/local/Programs/Microsoft VS Code`, `/x/nodejs`. |

Not shown: D, the Workstation entry opened on the laptop from this build. A recorded run that opens the entry and shows the session's settings would show it.

Re-checked on 2026-12-04 against [K18](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20134581) ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)); it stays **Partial**. K18 shows, on the laptop with the `concentrator-v0.3.0` build and `persona_canonical` true, that the persona entry started the sandbox of this row with the canonical folder mapped: the line "matches the manifest" comes only after `summary.txt` is checked inside the sandbox against the manifest (`test_concentrator_persona.py` 407–421), and the run reached the sandbox over SSH. It does not open the *Workstation Open WebUI (Sandbox)* entry or Microsoft Edge at the workstation URL, and it records none of the session's settings: `Networking`, the five redirections off, `ProtectedClient`, the memory, or which folders are mapped read-only. Those stay open.

## SYS-REQ-052

Verdict: **Partial**.

| Condition | Evidence |
|-----------|----------|
| After a `shortcuts` run, the entry opens the configured `thirdparty_owui_url`. | `test_concentrator_surfaces.py::TestShortcuts` (394: `Laptop Open WebUI.url` holds the configured URL). |
| After an install, the same. | `test_concentrator_surfaces.py::TestNsis` (494: the installer runs `shortcuts`). |
| When the URL is removed from the configuration, the next run removes the entry. | `test_concentrator_surfaces.py::TestShortcuts` (422–429). |

Not shown: D, an install on the laptop from this build that leaves the entry at the configured URL.

## SYS-REQ-053

Verdict: **Verified** at `aa95153` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). At `9c772d6` it failed, because `parse_remote` gave the workstation's Open WebUI unit, its PostgreSQL units and a usable root disk no state ([ecosystem#49](https://github.com/svelderrainruiz/ecosystem/issues/49)); `b12cc68` gives each its own. Line numbers are those of `aa95153`.

"Each value inside a section" is checked by one test that walks every collected document it builds. In the workstation and laptop sections, each entry other than `state`, `reason` and `took_ms` is a value, and so is each item of a list. In the member and requirement sections, each row is a value. Each is a dictionary whose `state` is `ok` or `unknown`, an `unknown` one has a one-line reason, and a field that reads `unknown` has a one-line `<field>_reason`. The billing and handoff sections hold the figures and the table of one answer each (one `gh api` call; one comment or file). They have no state of their own, so the test asserts that they are there exactly when their section is `ok` and absent when it is `unknown`: each takes its section's state.

| Condition | Evidence |
|-----------|----------|
| Each of the six sections is `ok` or `unknown`. | `test_concentrator.py::TestCollectAll::test_every_value_of_every_section_is_ok_or_unknown_with_a_one_line_reason` (595: the six collectors in order; 597 with 587: each section's state is `ok` or `unknown`); `TestCollectAll::test_a_crash_and_a_hang_become_unknown_and_never_stop_the_run` (503, 506). |
| … and each value inside a section is `ok` or `unknown`. | The same test, `walk` (605–609: each value and each list item is a dictionary with `state` `ok` or `unknown`, and no list is empty; 590–592: a field that reads `unknown`; 599–601: the billing figures and the handoff table are there exactly when their section is `ok`; 603–604: an `ok` section has values), run on four documents: every collector answering (618–620: all six sections `ok`); two degraded workstation answers with the other collectors failing (621–631: an `inactive` unit, a failed PostgreSQL unit, `curl exit 7` and no `df` line; then no unit answer, no PostgreSQL unit and a usable `df` line; 629–630: the section stays `ok` while the unit and PostgreSQL are `unknown`); and SSH failing (632–635). It fails with `collectors.py` and `render.py` as at `7413821` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). The shapes: `TestWorkstation::test_success_parses_every_read_only_fact` (305–308: the unit `{"state": "ok", "status": "active"}`, each PostgreSQL unit `ok`, the disk `ok` with its figures) and `TestWorkstation::test_an_inactive_unit_and_a_missing_postgresql_are_unknown_with_a_reason` (341–342: an `inactive` unit is `unknown`; 343–345: a failed PostgreSQL unit is `unknown`, an active one `ok`; 354: no PostgreSQL unit is `unknown`, "no postgresql unit"; 347–350, 355–357: the command line and the page show them as `unknown` with the reason; 351–352: the public view shows Open WebUI and PostgreSQL `down`). Inspection [I-053b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-053b-each-value-of-the-workstation-section-has-its-own-state): the answer quoted in ecosystem#49 now gives `{"owui_unit": {"state": "unknown", "reason": "no answer from systemctl is-active"}, "postgres": {"state": "unknown", "reason": "no postgresql unit"}, …, "disk_root": {"state": "ok", "size": "100G", …}}`. |
| … with a one-line reason. | The `walk` above (588–589 and 591–592: each reason matches `^\S[^\r\n]*$`, one line that is not empty); `TestCollectAll::test_every_unknown_carries_a_reason` (577: no bare `unknown`). Inspection [I-053](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-053-an-unknown-reason-is-one-line), re-run at `aa95153` with the same output: `collectors.unknown("line one\nline two\r\n  line three")` prints `{"state": "unknown", "reason": "line one line two line three"}`. |
| A collector that fails or exceeds its timeout makes only its own section `unknown`. | `TestCollectAll` (503–506: a crash and a hang are `unknown` with their reasons; 522–523: a late collector is `unknown`, another stays `ok`); the `walk` test (629–630: the workstation section stays `ok` while the other collectors fail). |
| Times are the laptop's local time, without `Z` or `UTC`. | `TestCollectAll::test_times_are_local_hh_mm_ss_without_z_or_utc` (640: `HH:MM:SS`; 642–643: no `UTC`, no `Z`; 644–645: local time); `TestMembers` (143–144). |

The workstation run at `aa95153` passed every one of these tests ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)).

## SYS-REQ-054

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| `/` returns the page, which reloads every 60 s. | `test_concentrator_surfaces.py::TestServer::test_page_json_and_404` (76–78). |
| `/status.json` returns the status. | Same test (80). |
| `/openapi.json` describes exactly one operation, `getEcosystemStatus`. | `TestServer::test_openapi_has_the_one_operation` (92). |
| The status is recollected at most once per 60 s; only a cold read waits; expired reads serve the last document while one refresh runs. | `TestStatusCache::test_stale_readers…` (268–281: no refresh at 159.9 s, 270–271; the stale document served during the refresh, 274–276; two collections, 281). |
| CORS headers are sent only to the origins in `owui_origins`. | `TestServer::test_cors_only_for_the_configured_origins` (97–105). |

## SYS-REQ-055

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The listening address is `127.0.0.1` in 100 % of runs, and no option chooses another address. | `test_concentrator_surfaces.py` (69–72: `HOST` is `127.0.0.1` and the server takes no host parameter). `concentrator/cli.py` lines 127–147 define no host option (`serve` has only `--port`). |
| A request whose `Host` is not `127.0.0.1` or `localhost` at the port is refused with 403. | `test_concentrator_surfaces.py` (108–110: `localhost` 200; a foreign host 403 `forbidden host`). |

## SYS-REQ-056

Verdict: **Verified** at `3806900` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). At `9c772d6` it failed, because `status --html PATH` wrote the page to any path given, a network share included ([ecosystem#50](https://github.com/svelderrainruiz/ecosystem/issues/50)). `aa95153` made the concentrator refuse a path that would take the page off the laptop, and the fit criterion names the one extra copy that `--html` writes. The independent review of `aa95153` then found that a `\??\UNC\…` or `\??\GLOBALROOT\Device\Mup\…` path still reached a share, and that a path whose resolution failed gave a traceback; `9b9f042` refuses both. The delta review of `972503f` then found that a `\\?\` or `\??\` path into a OneDrive folder was written; `9d753eb` refuses it. A Copilot review of the pull request then found that a path through a symlink loop passed the check, so the status files were written before the page's write failed; `ef41e0c` refuses it. Two more reviews found that a long path's refusal lost its reason when the line was cut, and that a path in a missing folder passed the check, so the status files were written before the copy failed; `95ea148` fixes both. Its folder check then looked at the path as given: a `\??\` path into an existing folder was refused, and a symlink into a missing folder or a target that is a folder passed, so the status files were written before the copy failed; `b445b6b` checks where the path resolves instead. A junction to a folder that no longer exists still passed, because it resolved to a missing path in an existing folder; `fc7d32b` refuses a target that exists but is not a file. A Copilot review then found that on POSIX a `..` after a symlink into a OneDrive folder was removed as text before the link was followed, so the check looked beside the link while the write went into the OneDrive folder; `2ced973` resolves the path as given. The independent review then found that on POSIX `missing/../x.html` passed, because resolving drops `missing/..` as text while the open fails, so the status files were written before the copy failed; `bf7a831` also checks the folder of the path as given. The independent review then found that on Windows a `\\?\` or `\??\` path with a `.` or `..` part passed, because the check removes the part as text while Windows opens the path as written, so the status files were written before the copy failed; `65ecea8` refuses such a path. Its review found that such a path whose folder name ends in a dot or a space passed for the same reason; `065db2a` checks the folder exactly as the write opens it, prefix included. Its review found that a folder name ending in a space and reserved names such as `COM9` still passed the checks, so the write failed after the status files were written; `5aa0fcb` writes the page before the status files and refuses a failed write in one line, so nothing is written for any failure of the write itself. Its review showed that the write emptied an existing file before failing, while the line said nothing was written; `56faf8b` stages the page beside the target and replaces the target with it, so a failed write keeps the old page, and writes to the resolved path, where the checks looked; `eafd40d` changes only the test; and `ab3fb40` names the staging file `.concentrator-*.tmp`, because a staging name borrowed from the target refused a valid long name and turned a `name:stream` target into a stream of a new, empty file. `3806900` resolves the path once, for the checks, and writes the page there, because a second resolving after collecting could follow a link retargeted into a OneDrive folder. Line numbers are those of `3806900`; `b12cc68`, `aa95153`, `9b9f042`, `9d753eb`, `ef41e0c`, `95ea148`, `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `56faf8b`, `eafd40d`, `ab3fb40` and `3806900` do not change `remote_script` or `concentrator.example.json`.

| Condition | Evidence |
|-----------|----------|
| The workstation command runs only `systemctl is-active`, `systemctl list-units`, one loopback GET and `df`, and never restarts a service or connects to PostgreSQL. | `test_concentrator.py::TestWorkstation::test_the_remote_command_only_reads` (316: no `55432`; 317–318: no `restart`, `start`, `stop`, `enable`, `disable`, `rm`, `>`, `psql`, `tee`, `kill`, `sudo` or `-X POST`; 319–321: the `is-active`, loopback `curl` and `df -h /` parts). Inspection [I-056](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-056-the-command-run-on-the-workstation), re-run at `aa95153` with the same output (`9b9f042`, `9d753eb`, `ef41e0c`, `95ea148`, `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `56faf8b`, `eafd40d`, `ab3fb40` and `3806900` change only `concentrator/cli.py`, `concentrator/config.py`, `tests/test_concentrator.py` and documents): `collectors.remote_script("open-webui.service", 11434)` prints `echo @@owui; systemctl is-active open-webui.service; echo @@pg; systemctl list-units --type=service --all --no-legend --plain 'postgresql*'; echo @@ollama; curl -s --max-time 5 http://127.0.0.1:11434/api/version \|\| echo curl exit $?; echo; echo @@df; df -h /`. |
| The status files are written beside the local configuration. | `test_concentrator.py::TestConfig::test_paths_are_absolute_and_follow_localappdata_and_the_override` (102–103: the `status` folder beside `concentrator.json`); `TestCli::test_status_json_writes_both_files` (1003–1004: `status.json` and `status.html` in that folder; 1006: nothing else in it). |
| `status --html PATH` writes one extra copy of the page, only where the operator names it. | `TestCli::test_status_json_writes_both_files` (999: `--html <folder>/copy.html`; 1005: the copy is there; 1006: the status folder holds only its two files); `TestCli::test_html_on_a_local_drive_outside_onedrive_is_written` (1248–1251: `--html <folder>/OneDrive-not/../copy.html` with `%OneDrive%` set to `<folder>/OneDrive`; 1252–1254: exit 0, the page at `<folder>/copy.html`, the two status files). `concentrator/cli.py` line 169 is the only write to the `--html` path, under `if args.html:` (167): `config.write_atomic` (`concentrator/config.py` 88–102) writes the page to a staging file of its own beside the resolved target, named `.concentrator-*.tmp` rather than after the target (92–95), and replaces the target with it (96), removing the staging file if anything fails (97–102), so a failed write keeps the old page; the path written is `destination`, which `html_destination` (101–134) resolved once for its checks and returned (134) before anything was collected (160), so the page goes exactly where the checks looked even if a link on the way is retargeted while the status is collected, and it comes before the status files are written (174). Nothing is written on a refusal for two reasons. First, the early refusals: before anything is collected, `cmd_status` (158) refuses a destination that `html_destination_problem` (137–155) finds to be a device path with a `.` or `..` part (145–147) or, given the resolved path (148), a folder (149–150), in a folder that does not exist, resolved or exactly as the write opens it, prefix included (151–152), or a target that exists but did not resolve to a file (153–154). Second, the write-first order: if the write itself raises `OSError` or `ValueError` (168–170), `cmd_status` prints one line, `HtmlPathError: --html <path> could not be written (<Type>: <strerror or "invalid path">); nothing was written`, and returns 2 (171–173) before the status files are written, and collecting only reads, so nothing is written for any failure of the write. `TestCli::test_html_that_fails_to_write_is_refused_and_keeps_the_old_page` (1109–1110: `<folder>/existing/x.html` holds an old page; 1111: `os.replace` raises a simulated `PermissionError`, on every platform; 1113–1118, on Windows only: a real read-only `locked.html` holding an old page; 1122–1127: for each, exit code 2, one line containing "could not be written (PermissionError: " and ending "; nothing was written", and no status folder; 1128: the old page is kept; 1129: no staging file is left beside it). Its evidence is both hosts: it passes in the laptop runs and the workstation's full suites at `eafd40d`, `ab3fb40` and `3806900`, and fails with `concentrator/cli.py` as at `5aa0fcb` (on the laptop `PermissionError` and `AssertionError: True is not false`, on the workstation `PermissionError`, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link` (1149–1153: `<folder>/link.html` is a symlink to `<folder>/real.html`, which holds an old page; 1157–1160: `--html <folder>/link.html` exits 0, the link stays a link, and the page is in `real.html`); it skips where a symlink cannot be created (1154–1155), as under the laptop's account, so its evidence is the workstation, where it passes in the full suite at `eafd40d`, `ab3fb40` and `3806900`. `TestCli::test_html_staging_name_does_not_borrow_the_target_name` (1134–1135: in an empty folder, a valid 244-character name and `ads.html:s`, a `name:stream` target; 1139–1142: the long name exits 0 and the folder holds only the page; 1144–1145: `ads.html:s` exits 2 with "could not be written (OSError: ", and the folder still holds only the long-named page, with no empty `ads.html` and no staging file) runs only on Windows (1131), so the workstation's suite skips it and its evidence is the laptop, where it passes at `ab3fb40` and fails with `concentrator/config.py` as at `55befac` (`AssertionError: Tuples differ: (2, []) != (0, ['xxx…ml'])` and `AssertionError: Tuples differ: (2, ['ads.html']) != (2, ['xxx…ml'])`, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_into_a_missing_folder_is_refused_before_anything_is_written` (1065: `--html <folder>/missing/copy.html` is refused through `refused` with "is in a folder that does not exist", so no status file is written and nothing is collected; 1066: the missing folder is not created; 1067–1068: `--html <folder>/existing`, a folder, is refused through `refused` with "is a folder, not a file"; 1069–1072, off Windows only: `--html <folder>/missing/../copy.html` is refused through `refused` with "is in a folder that does not exist", and `<folder>/copy.html` is not written). The `missing/..` branch's evidence is the workstation, where it passes in the full suites at `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900` and fails with `concentrator/cli.py` as at `a97bca6` (`FileNotFoundError: [Errno 2] No such file or directory: '<temp>/missing/../copy.html'`, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` (1086–1090: `\\?\<folder>\nosuch\..\a.html`, `\??\<folder>\existing\..\b.html` and `\\?\<folder>\.\c.html`, each refused through `refused` with "a device path with a . or .. part"; 1091–1093: `\\?\<folder>\existing.\d.html`, `\\?\<folder>\existing \e.html` and `\??\<folder>\existing.\f.html`, each refused with "is in a folder that does not exist"; 1094: `<folder>` holds only the test's configuration and `existing`); it runs only on Windows (1084), so the workstation suite skips it and its evidence is the laptop, where it passes at `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900`, its dot-part paths fail with `concentrator/cli.py` as at `d4eb2a9` (run at `65ecea8`, before the rename) and its dotted folders fail with `concentrator/cli.py` as at `65ecea8` (`FileNotFoundError` both times, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_through_a_symlink_into_a_missing_folder_is_refused` (1187–1189: `<folder>/copy.html` is a symlink to `<folder>/missing/copy.html`; 1192: `--html <folder>/copy.html` is refused through `refused` with "is in a folder that does not exist"); it skips where a symlink cannot be created (1190–1191), as under the laptop's account, so its evidence is the workstation, where it passes at `b445b6b` and in the full suites at `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900`, and fails with `concentrator/cli.py` as at `ab67399` (`FileNotFoundError`, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_naming_a_junction_to_a_missing_folder_is_refused` (1099–1103: `<folder>/junction` is a junction to `<folder>/gone`, which is then removed; 1104: `--html <folder>/junction` is refused through `refused` with "exists but is not a file", so no status file is written and nothing is collected); it runs only on Windows (1096), so the workstation suite skips it and its evidence is the laptop, where it passes at `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900` and fails with `concentrator/cli.py` as at `af0d52b` (`PermissionError: [Errno 13] Permission denied`, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_through_nt_prefix_into_an_existing_folder_is_written` (1077–1080: `--html \??\<folder>\out\nt.html` into an existing folder; 1081–1082: exit 0, and the page is the only file in it); it runs only on Windows (1074), so its evidence is the laptop, where it passes at `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900` and fails with `concentrator/cli.py` as at `ab67399` (`AssertionError: 2 != 0`). Inspection I-056c: through the real command, `--html \\?\C:\<temp>\y.html` exits 0 and writes the page there and the two status files. |
| … and is refused, with nothing written, on a UNC path. | `TestCli::test_html_on_a_unc_path_is_refused_and_nothing_is_written` (1021–1022: `\\server\share\status.html`, `//server/share/status.html` and `\\?\UNC\server\share\s.html`; 1023–1027: a local path that resolves to a UNC path; 1028: nothing at that path). Each goes through `refused` (1014: exit code 2 and nothing collected; 1015: no status folder; 1016–1017: one line, `HtmlPathError: --html … ; nothing was written`). `TestCli::test_html_on_a_device_path_is_refused_and_nothing_is_written` (1031–1032: `\??\UNC\server\share\s.html` and `\\.\UNC\server\share\s.html`, each through `refused`). `TestCli::test_html_refusal_keeps_its_reason_for_a_long_path` (1058–1059: a `\\?\UNC\…` path longer than 300 characters; 1060–1062: its one line through `refused` still says "is a UNC path", with the path shortened by `…`). `TestCli::test_html_that_cannot_be_resolved_is_refused_with_one_line` (1040–1047: with `os.path.realpath` raising `OSError(6)`, the path is refused through `refused` with "cannot be resolved" (1046), so a path whose target is unknown is not written either; 1047: nothing at the path). `TestCli::test_html_through_a_symlink_loop_is_refused_before_anything_is_written` (1050–1052: `<folder>/loop` is a symlink to itself; 1055: `--html <folder>/loop/copy.html` is refused through `refused` with "cannot be resolved", so no status file is written and nothing is collected). It skips where a symlink cannot be created (1053–1054), as under the laptop's account; its evidence is the workstation, where it passes at `ef41e0c` and in the full suites at `95ea148`, `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900`, and fails with `concentrator/cli.py` as at `a294878` (`OSError: [Errno 40] Too many levels of symbolic links`, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). Inspection [I-056c](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-056c-the-html-copy-refused-on-a-real-network-drive-a-unc-path-and-onedrive) on the laptop, through the real command: `--html \\127.0.0.1\<share>\status.html` and `--html \??\UNC\localhost\C$\<temp>\y.html` each exit 2 with "is a UNC path", and neither the page nor the status folder exists. |
| … on a network drive. | `TestCli::test_html_on_a_network_drive_is_refused_and_nothing_is_written`, with `drive_type` replaced so that `Z:\` is `DRIVE_REMOTE` (1196–1197): `Z:\reports\status.html` and `z:/reports/status.html` (1198–1199), and a local path that resolves to `Z:` (1200–1204), each through `refused`; 1205–1207: `C:\` is not refused, and both roots were looked up; 1208: nothing at the local path. `TestCli::test_html_on_a_device_path_is_refused_and_nothing_is_written`: `\??\GLOBALROOT\Device\Mup\server\share\s.html`, `\\?\GLOBALROOT\Device\Mup\server\share\s.html` and `//./GLOBALROOT/Device/Mup/server/share/s.html`, device paths that name no drive letter and so may reach a share (1033–1035), and, with `Z:\` `DRIVE_REMOTE`, `\??\Z:\reports\s.html` and `\\.\z:\reports\s.html` (1036–1038), each through `refused`. Inspection I-056c with Windows' own `GetDriveTypeW`, through the real command: a share of the laptop mapped as `Y:` is drive type 4 and `C:\` is 3; `--html Y:\status.html` exits 2 with "is on Y:, a network drive"; `--html \??\GLOBALROOT\Device\Mup\localhost\C$\<temp>\y.html` and `--html \\?\GLOBALROOT\Device\Mup\server\share\s.html` exit 2 with "is a device path that names no drive letter"; each time neither the page nor the status folder exists. |
| … or inside a OneDrive folder. | `TestCli::test_html_inside_a_onedrive_folder_is_refused_and_nothing_is_written` (1211–1216: for each of `%OneDrive%`, `%OneDriveCommercial%` and `%OneDriveConsumer%`, a path in its folder, and one that reaches it through `x/..` with the variable ending in a separator, each through `refused`; 1217: nothing but the test's own `Documents` folder is in it). `TestCli::test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused` (1221–1225: `<folder>/local/link` is a symlink to `<folder>/Sync link/nested`; 1228–1229: `--html <folder>/local/link/../copy.html`, which POSIX resolves into `<folder>/Sync link`, with `%OneDrive%` set to `<folder>/Sync link`, is refused through `refused` with "%OneDrive%"; 1230–1231: nothing new in either folder). It is skipped on Windows (1219), which applies `..` before following links so the write stays beside the link, and where a symlink cannot be created (1226–1227); its evidence is the workstation, where it passes in the full suites at `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900` and fails with `concentrator/cli.py` as at `fc7d32b` (`AssertionError: Tuples differ: (0, [...]) != (2, [])`, the page written, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked` (1164–1166: `<folder>/Sync retarget` holds `copy.html` with "synced page"; 1167–1171: `<folder>/link.html` is a symlink to `<folder>/local.html`, which holds an old page; 1175–1178: while the status is collected, the link is retargeted to `<folder>/Sync retarget/copy.html`; 1179–1181: `--html <folder>/link.html` with `%OneDrive%` set to `<folder>/Sync retarget`; 1182–1184: exit 0, the synced file still holds "synced page", and the page is in `local.html`, where the checks looked); it skips where a symlink cannot be created (1172–1173), as under the laptop's account, so its evidence is the workstation, where it passes in the full suite at `3806900` and fails with `concentrator/cli.py` as at `9af809e` (`AssertionError: '<!DOCTYPE html>\n<html lang="en"><head><m[2384 chars]l>\n' != 'synced page'`, the page written into the OneDrive folder, [Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). `TestCli::test_html_into_a_onedrive_folder_through_a_device_path_is_refused` (1238–1240: `\\?\<folder>\long.html`, `\??\<folder>\nt.html` and `//?/<folder>/slash.html` with `%OneDrive%` set to `<folder>`; 1241: a plain path into `<folder>` with `%OneDrive%` set to `\\?\<folder>`; each through `refused` with "inside the OneDrive folder of %OneDrive%"; 1242: `<folder>` stays empty). This test runs only on Windows (1233), where these path forms exist, so the workstation suite skips it; its evidence is the laptop runs at `9d753eb`, `ef41e0c`, `95ea148`, `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d`, `ab3fb40` and `3806900` and its failure with `concentrator/cli.py` as at `972503f` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). Inspection I-056c, through the real command: a path in the laptop's real `%OneDrive%` folder exits 2 with "is inside the OneDrive folder of %OneDrive%", and nothing is written; with `%OneDrive%` set to a fresh folder `<OneDrive-temp>`, `--html \\?\<OneDrive-temp>\long.html` and `--html \??\<OneDrive-temp>\nt.html` each exit 2 with the same reason, and the folder stays empty. |
| The committed example configuration holds no host name, address, user name or local path. | `TestConfig::test_example_config_has_every_key_and_no_real_host` (126–129: every URL host ends in `.example` or is `127.0.0.1`; 130: no IPv4 address; 131: no `@`; 132: no backslash; 133: every member under `example-owner/`). Inspection [I-056b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-056b-the-sensitive-string-scan) over the 20 lines of `concentrator.example.json` at `3806900`: no hit for any of its five checks. |

The verification method's inspection, the sensitive-string scan, is [I-056b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-056b-the-sensitive-string-scan): over the 899 lines that `7413821..3806900` adds, it finds none of the operator's host names, user names or addresses, no IPv4 address other than `127.0.0.1`, no e-mail address and no URL host outside `.example`; its thirty-two profile-or-home-path hits are all in sixteen added lines of this page that quote the check's own pattern or its earlier output, and no added line outside this page has one. `drive_type` counts every drive as local off Windows, so on the workstation the network-drive test runs with its replacement only. The workstation run at `3806900` passed every one of these tests except `test_html_into_a_onedrive_folder_through_a_device_path_is_refused`, `test_html_through_nt_prefix_into_an_existing_folder_is_written`, `test_html_naming_a_junction_to_a_missing_folder_is_refused` and `test_html_device_path_with_a_dot_part_or_a_dotted_folder_is_refused_before_anything_is_written` and `test_html_staging_name_does_not_borrow_the_target_name`, which it skipped because they run only on Windows; the laptop run at `3806900` passed every one except `test_html_through_a_symlink_loop_is_refused_before_anything_is_written`, `test_html_through_a_symlink_into_a_missing_folder_is_refused`, `test_html_through_a_symlink_to_a_file_replaces_the_file_and_keeps_the_link` and `test_html_link_retargeted_into_onedrive_during_collection_still_writes_where_it_was_checked`, which it skipped because its account cannot create a symlink, and `test_html_through_a_symlink_then_parent_into_a_onedrive_folder_is_refused`, which is skipped on Windows. Each test therefore passed on at least one of the two hosts at `3806900` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)).

## SYS-REQ-057

Verdict: **stays `specified`**. Re-checked on 2026-12-04 at `7f239d3` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)): the fit criterion no longer conflicts with SYS-REQ-058, but CI's compile check does not use the pinned NSIS 3.10, and the laptop demonstration is not recorded. [ecosystem#45](https://github.com/svelderrainruiz/ecosystem/issues/45) tracks both.

| Condition | Evidence |
|-----------|----------|
| The installer requests user level only; its full choice, the default, installs into `%LOCALAPPDATA%\Programs\EcosystemConcentrator`. | `test_concentrator_surfaces.py::TestNsis` (488–490: user level, `InstallDir`, no `HKLM`). |
| It registers its uninstaller under `HKCU`. | `concentrator/nsis/concentrator.nsi` lines 98–105 `WriteRegStr HKCU "${UNINST_KEY}"` (line 16); `TestNsis` (496: `DeleteRegKey HKCU`). No test asserts the `WriteRegStr HKCU` lines. |
| Its uninstaller stops the server the installation started. | `TestNsis` (497–501, 503–508). |
| … and leaves only the configuration file and the `secrets` folder with the persona's SSH key (SYS-REQ-058). | At `7f239d3`: `test_concentrator_surfaces.py::TestShortcuts::test_remove_keeps_the_configuration` (455: only `concentrator.json` and `secrets` remain; 456: the key file in `secrets` stays); the uninstaller runs `shortcuts --remove` and deletes neither the configuration nor `secrets` (`TestNsis` 495, 497–498). Until `7f239d3` the criterion said "leaves only the configuration file", which conflicted with SYS-REQ-058. |
| CI `makensis -WX concentrator.nsi`, with the NSIS 3.10 that the statement pins. | **Fails.** CI run 47314029684 compiled it with the `nsis` 3.09 that apt installs (`.github/workflows/ci.yml` lines 46–62), not 3.10; the workstation has `makensis` v3.10-2, but its test run is not the CI compile check. ecosystem#45, part 2. |
| A newer version installed over an older one stops the older server and replaces every file. | `TestNsis` (503–508: the server stops before files change; `RMDir` before reinstall). |
| `python -m concentrator.kit verify` passes for the released kit. | `TestKit` (571–580, 596–626). Since ecosystem#89, a release's `SHA256SUMS` may also list `ecosystem-requirements.json` (SYS-REQ-067): `verify` accepts exactly one such line after the installer's. When the kit folder holds that file, its SHA-256 must match the line; when it does not, the line is ignored. Any other extra line, a second snapshot line, the file without its line, and any other extra file are refused, and `kit build` still writes only the installer's line. Inspection [I-057](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-057-kit-verify-on-the-released-kit) on the workstation: the `concentrator-v0.3.0` assets `concentrator-installer.exe` and `SHA256SUMS` in a folder named `9c772d672bbe`: `python3 -m concentrator.kit verify ../9c772d672bbe` prints `OK`, exit 0. |

Still open, in [ecosystem#45](https://github.com/svelderrainruiz/ecosystem/issues/45): CI compiles `concentrator.nsi` with NSIS 3.09, not the 3.10 that `installer/pins.json` pins (part 2), and D, a silent install and uninstall on the laptop, is not recorded. The offline Windows Sandbox run in [#30](https://github.com/svelderrainruiz/ecosystem/issues/30) left only `concentrator.json`, but it is not the laptop. [K18](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20134581) installed 0.3.0 over 0.1.4 on the laptop, but with the installer's window, not `/S`, and it did not uninstall.

## SYS-REQ-058

Verdict: **Verified**. Re-checked on 2026-12-04 with the operator's run [K18](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20134581) ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)); it was `Partial` for want of that demonstration.

| Condition | Evidence |
|-----------|----------|
| The entry attaches to the sandbox it started (exchange heartbeat) or starts one. | `test_concentrator_persona.py::TestPersonaRun` (372–394: starts one; 502–514: reuses on heartbeat). |
| It runs the bridge self-test and the prompt "Show the benchmark series" with the configured model (default `qwen3:8b`). | `TestPersonaRun` (372–394: self-test and the model); default at 580. Prompt by inspection [I-058](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-058-the-persona-prompt): `concentrator/persona.py` line 48 is `PROMPT = "Show the benchmark series"`. |
| It compares the viewer's `seriesHash` with a direct `get_benchmark_series` call, and prints the sandbox IP, both receipts, the match line and `PASS` or `FAIL`. | `TestPersonaRun` (372–394: IP, receipts, match line, `PASS`; 396–400: `FAIL`). |
| A sandbox it did not start makes it fail within 90 s. | `TestPersonaRun` (494–500). |
| It creates the per-user SSH key only when it is missing. | `test_concentrator_persona.py` (276–284). |
| The uninstaller keeps that key. | `test_concentrator_surfaces.py` (455–456). |
| D: one end-to-end run on the laptop from the built kit. | [K18](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20134581): on the laptop, the `concentrator-v0.3.0` installer (SHA-256 `2CFFF1EB…7FED16`, commit `9c772d6`) installed, then the *Benchmark Actor Persona (Sandbox)* entry run with no persona Sandbox open, so the entry started one; the operator's tick: "the persona run ended with `RESULT: PASS`". `concentrator/` and `test_concentrator_persona.py` are the same at `9c772d6` and `30d0d00` except the `render.py` docstring. |

The tests show the conditions; K18 is the demonstration the verification method asks for. It does not uninstall, and it does not need to: the key's keeping is shown by the test above.

## SYS-REQ-059

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| Each kit file's URL is a GitHub release-asset URL. | `test_concentrator_persona.py` (121–125). |
| Transient HTTP or transport failures allow up to three timestamped attempts from the original URL with short backoff. | `test_concentrator_persona.py` (151–158: three attempts, sleep 1 then 2, the original URL; 160–170; 480–491: timestamps). |
| A size or SHA-256 mismatch is deleted without retry. | `test_concentrator_persona.py` (140–147: one call, nothing left). |
| A redirect away from `https` is refused. | `test_concentrator_persona.py` (148–149, 185–193). |
| The sandbox's logon script checks every kit file against the manifest again. | Inspection [I-059](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-059-the-logon-script-checks-the-kit-against-its-pins) with `pwsh` 7.6.1, lines 18–26 of `concentrator/sandbox/sandbox-logon.ps1` with stub `Step`/`Fail`: `all three files as pinned: exit 0: kit: every file matches its pin`; `openssh.bin changed: exit 1: ERROR: kit file openssh.bin does not match its pin`; `openssh.bin missing: exit 1: ERROR: kit file openssh.bin is missing`. The test (293) asserts only that `Get-FileHash` is present. |
| The uninstaller removes the kit cache. | `test_concentrator_surfaces.py` (455, 499–500). |

## SYS-REQ-060

Verdict: **Verified** at `321cac3` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). At `9c772d6` it failed, because its fit criterion allowed only `yes` or `none` ([ecosystem#46](https://github.com/svelderrainruiz/ecosystem/issues/46)); at `d5f48e5` a masked `unknown` release still showed its reason. Line numbers are those of `321cac3`.

| Condition | Evidence |
|-----------|----------|
| A private repository's `owner/repo` and bare name (in any case, also inside a dotted or hyphenated identifier) become its alias or `PRIVATE_n`, on the page, in `status.json`, in the status files and on the command line. | `test_concentrator.py::TestPublicAliases` (743–748; 753–768, with `Secret-Two.Data` becoming `PRIVATE_1.Data` at 762–763; 800–809; 877–893: the command line and both files); `test_concentrator_surfaces.py::TestServerViews::test_the_public_query_masks_a_private_repository` (171–183). |
| Its release shows only as `yes`, `none` or `unknown`. | `TestPublicAliases::test_a_masked_release_shows_only_as_yes_none_or_unknown` (780–781: `none` and `unknown` stay, `v1` and `v2.3.0-rc.1` become `yes`; 782: no `prerelease` and no `release_reason` is left; 783: the shown labels are exactly `none`, `unknown`, `yes`, `yes`; 784: the reason's `502` is in neither the page nor `status.json`); it fails when `render.py` line 120 turns `unknown` into `yes` or `none`, or `none` into `yes`, and when line 122 no longer drops `release_reason` (Re-check runs). `render.py` line 120 keeps `none` and `unknown` and turns any other value into `yes`, and line 122 drops the reason, as its docstring (line 112) and `masking.py` line 27 `KEEP_RELEASE = ("none", "unknown", "yes")` say. Inspection [I-060a](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-060a-the-public-view-of-a-private-release), run on the laptop at `321cac3` with a real reason on the `unknown` row: each shown row has only `release`, `repo` and `state`, and the labels are `none`, `unknown` and `yes`. |
| The handoff heading shows the alias instead of the issue number. | `TestPublicAliases::test_a_hidden_handoff_still_has_no_issue_number_in_its_heading` (793–795). |
| PR, issue and comment numbers and links are removed. | `TestPublicAliases` (753–768). |
| Public repositories stay named. | `TestPublicAliases` (800–809; 893). |
| The full view is unchanged. | `TestPublicAliases::test_the_full_view_is_unchanged` (869–875). |
| No alias or abstract is committed. | Inspection [I-060b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-060b-the-committed-aliases) (`git grep` at `9c772d6`): the only committed alias is the placeholder `example-owner/member-example` → `PROJECT_EXAMPLE` (`concentrator.example.json` lines 15–16, `concentrator/README.md` lines 272–273); the default is `{}` (`concentrator/config.py` line 27). Re-run at `d5f48e5` with `':!docs'` added, because this page quotes I-060b's output: `git grep -n '"public_aliases"' d5f48e5 -- ':!tests' ':!docs'` prints the same five lines, prefixed `d5f48e5:`; `321cac3` changes only `render.py` and the test. |

The workstation run at `e908c07`, whose code is that of `321cac3`, passed every one of these tests ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)).

## SYS-REQ-061

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The full concentrator stays the default choice, and a silent `/S` install still installs it. | `test_concentrator_partner.py` (104–111). |
| The second choice, or `/S /PARTNER`, … | `test_concentrator_partner.py` (92–102, 113–130). |
| … needs no Python and runs a Windows PowerShell 5.1 script … | `test_concentrator_partner.py` (140: `WindowsPowerShell\v1.0` only, no Python; 418–426: no syntax newer than 5.1). |
| … that downloads the pinned `vsix` asset only from its GitHub release URL … | `test_concentrator_partner.py` (320, 402–416). |
| … over TLS 1.2 … | Inspection [I-061](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-061-the-security-protocol-of-the-partner-script): `concentrator/partner/install-lba.ps1` line 14 is `[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12`. No test asserts it. |
| … with up to three attempts for transient HTTP or transport failures. | `test_concentrator_partner.py` (362–377). |
| It runs `code.cmd --install-extension <file> --force` and checks that `code.cmd --list-extensions --show-versions` lists `svelderrainruiz.labview-benchmark-actor@<pinned version>`. | `test_concentrator_partner.py` (321). |
| … and deletes the download. | `test_concentrator_partner.py` (317, 323). |
| CI `makensis -WX concentrator.nsi`. | CI run 47314029684: succeeded. |
| D: the operator's partner run on the laptop (K6). | [discussion #25, K6](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20130257) and its [result](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20130381): "K6 result … **PASS**"; the extension "now comes from the VSIX", "the pinned file". It ran `concentrator-v0.2.0`; `git diff --stat concentrator-v0.2.0 9c772d6 -- concentrator/partner concentrator/sandbox-kit.json` prints nothing, and `git diff concentrator-v0.2.0 9c772d6 -- concentrator/nsis/concentrator.nsi` leaves the partner section unchanged: it changes only `VERSION`, the `canonical.py` `File` line and two uninstall lines. |

## SYS-REQ-062

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The partner choice works only in the installer's plug-ins folder, which the installer deletes when it ends. | `test_concentrator_partner.py` (157–168: the plug-ins folder only and the allowed operations). |
| It writes nothing under the install folder and no registry value, creates no uninstall entry, `uninstall.exe`, shortcut, Startup entry, `.wsb` or concentrator configuration, and stops or starts no server. | `test_concentrator_partner.py` (157–168: no `$INSTDIR`; 172–173: the script holds no `HKCU`, `HKLM`, `Startup`, `Start-Process`, `Stop-Process`, service, `ecosystem-status`, `concentrator.json` or `.wsb`; 304–323). |
| On a PC with the full concentrator, its files, entries and running server are unchanged. | D, K6 (links under SYS-REQ-061): "The only change on this laptop is the LabVIEW Benchmark Actor record in VS Code"; the configuration, Startup shortcut, uninstall entry, the 18 installed files, the server status file and the running server are unchanged. Between `concentrator-v0.2.0` and `9c772d6`, `concentrator.nsi` changed only its version and the canonical lines. |

## SYS-REQ-063

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| Exit codes 20 to 28 each name one cause, listed in `concentrator/README.md`. | `concentrator/README.md` lines 75–83: one line per code, 20 to 28. |
| A missing `code.cmd` stops with 21 before any download. | `test_concentrator_partner.py` (333–345). |
| A redirect away from `https` is refused. | `test_concentrator_partner.py` (347–360: 22). |
| A size or SHA-256 mismatch deletes the file without passing it to VS Code. | `test_concentrator_partner.py` (379–387: 23 and 24). |
| An install or listing failure stops with 25 or 26. | `test_concentrator_partner.py` (389–400). |
| The installer's details show each step, and the installer ends with the script's exit code. | `test_concentrator_partner.py` (143, 145–155, 311–317). |

## SYS-REQ-064

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The check takes an author who is not the owner, not an administrator (a failed read counts as `none`) and not a bot as a partner, a collaborator with write access included. | `test_partner_check.py` (180–187: `write`, `read`, `none` and no answer; 441–460, 464–477: a failed read is `none`). |
| … and compares the login case-insensitively. | `test_partner_check.py` (153–155). |
| It compares each commit of `git rev-list --parents --reverse <base>..<head>` with its parent; for a partner it fails on every path outside the folder that any of these commits adds, changes, deletes or renames … | `test_partner_check.py` (189–209). |
| … also when a later commit reverts the change. | `test_partner_check.py` (211–225). |
| … and on a symlink or submodule inside the folder. | `test_partner_check.py` (227–237). |
| It fails, without scanning it, on a merge commit or a commit with no parent in the pull request of any author. | `test_partner_check.py` (257–266: a merge, partner and owner; 268–274: no parent, partner). For the owner, inspection [I-064](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-064-a-commit-with-no-parent-from-the-owner) (a throwaway repository, the owner as an administrator, a head commit with no parent that adds `partners/owner/notes.md` holding an e-mail address): exit 1, `author "svelderrainruiz": the repository owner`, `commit cf77c66: a commit with no parent, which is not checked; rebase the branch on the base branch`, `1 finding; PARTNERS.md says what a partner's pull request may hold`; the e-mail address is not reported, so the commit is not scanned. |
| It passes a pull request of the owner, an administrator or a bot whose commits, each with one parent, change other paths. | `test_partner_check.py` (168–178); CI run 47310725675: `author "ecosystem-laptop-commander[bot]": a bot`, `no finding: 2 commits, 23 changed paths, 0 of them under partners/ scanned`. |

## SYS-REQ-065

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The check scans every file that a commit of a pull request of any author adds or changes under `partners/`, and its path. | `test_partner_check.py` (311–318; 338–346: the path). For an owner's commit, inspection [I-065](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-065-a-file-the-owner-adds-under-partners): exit 1, `commit 0f04b71: "partners/owner-notes.md" line 1: an e-mail address`. |
| It reads each blob once however many commits hold it. | `test_partner_check.py` (276–293). |
| Binary files as Latin-1, and a file with a UTF-16 byte-order mark also as UTF-16. | `test_partner_check.py` (311–318: text and binary; 326–336: UTF-16). |
| It fails on a URL, a GitHub, GitLab, AWS or Slack token, a PEM private-key block, an e-mail address and an IPv4 or IPv6 address … | `test_partner_check.py` (75–85: the kinds; 311–318: each kind). |
| … except a dotted quad right after the word `version` … | `test_partner_check.py` (320–324; the sample at line 89 is `version 192.0.2.4`). |
| … also when a later commit removes the value. | `test_partner_check.py` (248–255). |
| Its log names the commit's short SHA, the file, the line and the kind of each finding, never the matched text. | `test_partner_check.py` (239–246). |
| `partners/_template/intake.md` passes. | `test_partner_check.py` (320–324). |

## SYS-REQ-066

Verdict: **fails; stays `specified`**. [ecosystem#31](https://github.com/svelderrainruiz/ecosystem/issues/31) tracks it.

| Condition | Evidence |
|-----------|----------|
| `python -m concentrator canonical` builds `%LOCALAPPDATA%\Ecosystem\canonical` from a run folder named `run-<UUID>`. | `test_concentrator_canonical.py::TestCli` (388–391); `TestRefusals` (297–300). |
| Its one DETT `.det` through the events `dett-events.mjs` read in full, each equal to the `.det`'s message at the same position, filled slots first. | `TestRefusals` (227–234, 245–253, 255–268, 313–315). |
| Its one NI I/O Trace `.xml` export, `stage6-verdict.json`, `resources.jsonl` and `gpu.jsonl`. | `TestBuild` (154–171). One `.xml`, inspection [I-066a](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-066a-two-trace-exports-stop-the-build): two `.xml` files give `CanonicalError: <run folder>/NITraces must hold exactly one *.xml file, not 2`, and no canonical folder is left. |
| The verdict is copied byte for byte once every field is a stage 6 field, none appears twice and every text is a stage 6 text. | `TestBuild` (154–171); `TestRefusals` (277–295). |
| Every other derived file keeps only the listed keys, numbers and plain tokens, each disk named by its position and a VISA resource name only when it is `COMn` or `ASRLn::INSTR`. | `TestBuild` (154–171: `COM5` kept, others null). `ASRLn::INSTR` by inspection [I-066b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-066b-the-visa-resource-names-kept): `[('COM5', True), ('ASRL3::INSTR', True), ('GPIB0::1::INSTR', False), ('TCPIP0::host::INSTR', False)]`. |
| Sources are named by fixed labels; `manifest.json` gives each file's and its source's size and SHA-256. | `TestBuild` (173–191). |
| A source in another form stops the build and leaves the previous folder. | `TestRefusals` (227–234, 270–275, 302–311). |
| One build runs at a time, holding `canonical.lock` beside the folder. | `TestPublish` (319–325, 327–342). |
| `persona_canonical` is false by default; with it true and no built folder the persona fails plainly while the Workstation entry opens the sandbox without the folder. | `test_concentrator_persona.py` (237; 244–252; 305–316). |
| A persona run that finds the open sandbox mapping other folders fails plainly and leaves the `.wsb` unchanged. | `test_concentrator_persona.py` (463–474). |
| The persona run checks `summary.txt` against the manifest's SHA-256 before it asks, and fails on a missing or changed file, a failed bridge run or an empty answer. | `test_concentrator_persona.py` (407–421, 423–435, 438–461). |
| The uninstaller removes the folder and its lock. | `test_concentrator_surfaces.py` (444–455, 499–501). |
| D: the persona run on the laptop over the operator's canonical capture. | [#29](https://github.com/svelderrainruiz/ecosystem/pull/29), "Real persona run on the laptop", with `persona_canonical` on: `seriesHash … match=True`, `canonical: summary.txt SHA-256 e601a2cc…4ca6 matches the manifest`, `canonical question exit code: 0; answered: True`, `RESULT: PASS`. |

Every condition of the fit criterion is shown, but the requirement does not hold: its statement asks for findings "each citing its source by SHA-256", and the fit criterion does not test it. [ecosystem#31](https://github.com/svelderrainruiz/ecosystem/issues/31) records that in both real persona runs on #29 the model named the files but gave no SHA-256, while the run still printed `answered: True` and `RESULT: PASS`.

## Batch 2 sources

- ecosystem-site `main` at `de1f62d411d7abba89dbbe10c5780267c2fdbbc0` (the merge of ecosystem-site#42). Its latest Pages run on `main`, [47334717086](https://github.com/svelderrainruiz/ecosystem-site/actions/runs/47334717086), ran at `de1f62d` and succeeded.
- The reference checker `projectbuddy-wiki`: VITechnologies/projectbuddy `tools/wiki` at `946469ee2d6a0d5357b4b50cbed6e3f0d3054162`, built on the workstation. Each wiki was cloned anonymously and checked against its own throwaway PostgreSQL 19 cluster (`initdb`, `migrate --create-database`, `seed --wiki`, `project --commit <head>`).
- The site commands ran in a throwaway worktree of ecosystem-site under `%TEMP%` after `npm ci --ignore-scripts`, without credentials: `GH_TOKEN` and `GITHUB_TOKEN` unset, `GIT_CONFIG_GLOBAL=NUL`, `GIT_CONFIG_NOSYSTEM=1`.
- repo-standards-review is private; it is cited by name only.

## SYS-REQ-001

Verdict: **fails; stays `specified`**. [ecosystem#43](https://github.com/svelderrainruiz/ecosystem/issues/43) tracks it.

| Condition | Evidence |
|-----------|----------|
| The member list of this SyRS differs from the constellation's source list in 0 entries. | **Fails: 1 difference.** A read-only query of the live registry on the workstation, inspection [I-001a](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-001a-the-source-list-in-the-live-registry) (PostgreSQL 19, port 55432, database `registry_local`, the session forced read-only), at 14:06 Amsterdam on 2026-12-04 (the database's `now()`) listed 8 sources, and its re-run at 14:51 the same 8: 7 members (labview-benchmark-actor, lbabus, mprr, projectbuddy, repo-standards-review, repo-standards-review-consumer-kit, vi-history-suite) and a local-only `synthetic-smoke-only`. `ecosystem` is not registered, while the SyRS Members table lists 8 members including `ecosystem`. |
| The member list of the stakeholder site differs from the constellation's source list in 0 entries. | **Fails: 1 difference.** `src/data/members.json` lists the same 8 members, including `ecosystem`. |

The SyRS Members table and `members.json` agree with each other (inspection [I-001b](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-001b-the-syrs-members-table-against-the-site-member-list)):

```
$ PYTHONPATH=. python3 -B ../inspect/i-001b.py
SyRS: 8
site: 8 -> repo-standards-review private; projectbuddy public; labview-benchmark-actor public; vi-history-suite public; mprr private; lbabus public; repo-standards-review-consumer-kit public; ecosystem public
differences: 0
```

## SYS-REQ-002

Verdict: **Verified** at ecosystem `30d0d00` and ecosystem-site `de1f62d` ([Re-check runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#re-check-runs)). At `9c772d6` it failed, because its statement listed only counts, export times and rule names ([ecosystem#47](https://github.com/svelderrainruiz/ecosystem/issues/47)). Since `30d0d00` the statement names what a private member shows, and the fit criterion names the two allowlists of `scripts/check-site.mjs`. A fresh clone of ecosystem-site's `main` is still at `de1f62d`, so batch 2's runs below are at the same commit.

| Condition | Evidence |
|-----------|----------|
| `npm run build` in ecosystem-site fails when a private member's `src/data/members.json` entry holds a key outside `id, name, role, visibility, rules, summary`. | `scripts/check-site.mjs` at `de1f62d`, line 117 `for (const m of members.filter((x) => x.visibility === 'private'))`, line 121 `const extraMember = Object.keys(m).filter((k) => !['id', 'name', 'role', 'visibility', 'rules', 'summary'].includes(k));` and line 122, which fails on any such key. Inspection [I-002](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-002-the-site-check-on-a-private-member-with-another-field): `remote` on `mprr` and `revision` on `repo-standards-review` each give `EXIT 1`. `npm run build` ends with `node scripts/check-site.mjs`, which `npm run check` runs alone (`package.json` lines 14–15). |
| … or its `src/data/status.json` entry a key outside `id, exported, scopes, edges, lastExport`. | Lines 118–120: `const extra = Object.keys(s ?? {}).filter((k) => !['id', 'exported', 'scopes', 'edges', 'lastExport'].includes(k));` fails on any such key. I-002: `ref` on `mprr` gives `EXIT 1`. |
| … and passes on the published site. | The unmutated `npm run build` at `de1f62d` exits 0, and its 15 HTML pages are byte-identical to the published pages (SYS-REQ-022). Pages run 47334717086 logs the same check line. |

The allowed keys are the statement's fields: `id` its identifier, `name` its name, `role` a one-line role, `visibility`, `rules` its rule names, `summary` the link to its public summary page, `scopes` and `edges` its counts, `exported` whether it is exported, and `lastExport` its export time. The two private members at `de1f62d` hold exactly these keys (each `members.json` entry, then its `status.json` entry, printed with Python's `json.dumps` from the fresh clone):

```
{"id": "repo-standards-review", "name": "repo-standards-review (RSR)", "role": "The standard every member is assessed against", "visibility": "private", "rules": ["rsr/ecosystem-wiki-standard@8", "rsr/registry-snapshot@1"], "summary": "/members/rsr-summary/"}
[{"id": "repo-standards-review", "exported": true, "scopes": {"software": 76, "system": 26, "test": 83}, "edges": 116, "lastExport": "2026-11-19T19:11:47Z"}]
{"id": "mprr", "name": "mprr", "role": "The manual procedure record/replay transport, aligned to LBA's shared contract", "visibility": "private", "rules": ["rsr/ecosystem-wiki-standard", "rsr/wiki-profile@2", "observation check"], "summary": "/members/mprr-summary/"}
[{"id": "mprr", "exported": true, "scopes": {"software": 184, "test": 148}, "edges": 382, "lastExport": "2026-11-19T18:34:48Z"}]
```

ecosystem-site's README line 45 and the comment at `check-site.mjs` line 116 still say "counts, export times and rule names"; #47 asks for the README to follow the statement.

At `9c772d6` the evidence was:

| Condition | Evidence |
|-----------|----------|
| `npm run build` in ecosystem-site fails when a private member's entry holds any other field. | **Fails for four fields.** "Other" means other than the statement's "counts, export times and rule names". `scripts/check-site.mjs` lines 116–123 at `de1f62d` fail a private member whose `members.json` entry holds a key outside `id, name, role, visibility, rules, summary`, or whose `status.json` entry holds a key outside `id, exported, scopes, edges, lastExport`. So `name`, `role`, `visibility` and `summary` pass in `members.json`, and the statement does not list them. For other fields the check fails, as the three runs below show (inspection [I-002](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-002-the-site-check-on-a-private-member-with-another-field): one unmutated build, then `npm run check` on that build after each change). `npm run build` is `astro build && node scripts/render-briefing-pdf.mjs && node scripts/check-site.mjs` (`package.json`). |
| … and passes on the published site. | The unmutated `npm run build` at `de1f62d` exits 0, and its 15 HTML pages are byte-identical to the published pages (SYS-REQ-022). Pages run 47334717086 logs the same check line. |

```
$ npm run build            # unmutated, de1f62d
check-site: 15 pages, links and anchors resolve, no leaks found
EXIT 0
$ npm run check            # src/data/members.json: mprr + "remote": "https://example.invalid/mprr"
check-site: 1 finding(s)
  src/data/members.json: private member mprr carries remote
EXIT 1
$ npm run check            # src/data/members.json: repo-standards-review + "revision": "0000000"
check-site: 1 finding(s)
  src/data/members.json: private member repo-standards-review carries revision
EXIT 1
$ npm run check            # src/data/status.json: mprr + "ref": "develop"
check-site: 1 finding(s)
  src/data/status.json: private member mprr carries ref
EXIT 1
```

## SYS-REQ-003

Verdict: **stays `specified`**. [ecosystem#44](https://github.com/svelderrainruiz/ecosystem/issues/44) tracks it.

The statement asks for conformance to `rsr/ecosystem-wiki-standard@8`, but the reference checker at `946469e` implements `rsr/ecosystem-wiki-standard@4`: `tools/wiki/ProjectBuddy.Wiki/Standard.cs` line 9 (`public const string Id = "rsr/ecosystem-wiki-standard@4";`), `tools/wiki/README.md` line 52 and `CHANGELOG.md` line 23. So the runs below show what `@4` accepts, not `@8`.

| Condition | Evidence |
|-----------|----------|
| For each public member's wiki head, the reference checker accepts the state in `seed`. | The six public members of the SyRS Members table each have a wiki (`gh api repos/<owner>/<repo> --jq '"\(.full_name) \(.visibility) has_wiki=\(.has_wiki)"'`). `seed` exits 0 with `ingested` for each, in the table below. |
| `project --commit` reports 0 findings with exit 0. | `project --commit` exits 0 with `problemCount`, `wikiProblemCount` and `architectureProblemCount` 0 for each, and reports `standard: {"id": "rsr/ecosystem-wiki-standard@4", …}`. |

| Member wiki | Head (commit date) | `seed` | `project --commit` exit | Problem counts |
|---|---|---|---|---|
| VITechnologies/projectbuddy | `bb6a661` (2026-11-20) | exit 0, `ingested`, 358 files | 0 | 0 / 0 / 0 |
| svelderrainruiz/labview-benchmark-actor | `dbbf043` (2026-12-04) | exit 0, `ingested`, 429 files | 0 | 0 / 0 / 0 |
| svelderrainruiz/vi-history-suite | `2b237e0` (2026-11-20) | exit 0, `ingested`, 382 files | 0 | 0 / 0 / 0 |
| svelderrainruiz/lbabus | `bc555c3` (2026-11-19) | exit 0, `ingested`, 18 files | 0 | 0 / 0 / 0 |
| svelderrainruiz/repo-standards-review-consumer-kit | `a7df0a0` (2026-11-19) | exit 0, `ingested`, 1 file | 0 | 0 / 0 / 0 |
| svelderrainruiz/ecosystem | `56b9906` (2026-11-25) | exit 0, `ingested`, 176 files | 0 | 0 / 0 / 0 |

```
===== projectbuddy
wiki: https://github.com/VITechnologies/projectbuddy.wiki.git head bb6a661db866eaded1e7de6c10462fc2b0e8020a (2026-11-20T05:02:05-07:00)
seed exit 0
{"commit":"bb6a661db866eaded1e7de6c10462fc2b0e8020a",...,"status":"ingested","files":358,...}
project --commit exit 0
standard: {"id": "rsr/ecosystem-wiki-standard@4", "rsrRelease": "v0.8.0", "rsrCommit": "d4d022b92f1c5a8bedd4995aab8ca6d65b678e93"}
problemCount: 0
wikiProblemCount: 0
architectureProblemCount: 0
exportable: true
```

The other five runs print the same lines with their own head, file count and `problemCount: 0`, `wikiProblemCount: 0`, `architectureProblemCount: 0`.

## SYS-REQ-007

Verdict: **`Verified`**, on the first push to `main` after [#41](https://github.com/svelderrainruiz/ecosystem/pull/41) merged.

| Condition | Evidence |
|-----------|----------|
| A push to `main` is processed by the RSR consumer kit's `wiki_generate.py`. | The merge of #41 pushed `main` to `c4dfe8d5a55b54391a88dce736926f9f8306a76b` at 2026-12-04T13:20:35Z. Run [47342820078](https://github.com/svelderrainruiz/ecosystem/actions/runs/47342820078) (`wiki`, event `push`, head `c4dfe8d`) succeeded: `wiki-validate` and `wiki-publish` both `success`. Its generator printed `"pages": 187` and `"problem_count": 0`, and the job printed `published wiki: 4a3a45de51b451a35e73f15154a95735e61140f5`. |
| The wiki is regenerated from that `main` commit. | The wiki's head is `4a3a45d`, committed at 2026-12-04T13:21:24Z with the message `Generate from docs/ at c4dfe8d5a55b54391a88dce736926f9f8306a76b`. Its parent is `56b9906` (25 Nov), the stale wiki of #35. |
| `wiki_generate.py --check` on a clone of the wiki reports no drift against that commit (exit 0). | On the laptop, `git -c core.autocrlf=false clone https://github.com/svelderrainruiz/ecosystem.wiki.git`, then `python .repo-standards-review/wiki_generate.py --check <clone>` in a checkout of `c4dfe8d` printed `"problem_count": 0`, `"drift": []`, `"drift_count": 0` and exited 0. The publish job runs the same check on its own fresh clone. |

A clone made with Windows' `core.autocrlf=true` reports drift on all 188 files, because the check compares bytes and that setting rewrites line endings to CRLF. The check is run on a clone with LF line endings, as the publish job's Linux runner makes.

## SYS-REQ-008

Verdict: **stays `specified`**. [ecosystem#44](https://github.com/svelderrainruiz/ecosystem/issues/44) tracks it, as for SYS-REQ-003: the checker implements `@4`, the statement names `@8`.

| Condition | Evidence |
|-----------|----------|
| For the wiki head, the reference checker accepts the state in `seed`. | Ecosystem wiki head `56b9906da641afb40c10df5705c9042ce648706e`: `seed exit 0`, `"status":"ingested","files":176`. |
| `project --commit` reports 0 findings with exit 0. | `project --commit exit 0`; `problemCount: 0`, `wikiProblemCount: 0`, `architectureProblemCount: 0`. |

The wiki head `56b9906` is from 2026-11-25 and was older than `main`; since #41 merged, the wiki is regenerated on each push (SYS-REQ-007, wiki `4a3a45d`).

## SYS-REQ-009

Verdict: **fails; stays `specified`**. The generator cannot write the `system` scope until repo-standards-review#1 ships.

| Condition | Evidence |
|-----------|----------|
| The page count in `system-requirements/` equals the `SYS-REQ` row count. | **Fails.** The ecosystem wiki at `56b9906` has 0 files under `system-requirements/`; the SyRS has 66 `SYS-REQ` rows. `.wiki-generator.json` and the wiki's `.wiki-profile.json` declare only the `software` and `test` scopes. |
| Each page has the ten sections of the standard's `system` scope in order. | No page exists to inspect. |

Inspection [I-009](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-009-the-wiki-has-no-system-requirement-page):

```
$ bash ../inspect/i-009.sh
    102 software-requirements/
     58 tests/
     16 (top level)
system-requirements entries: 0
SYS-REQ rows in syrs.md@9c772d6: 66
```

Until 2026-12-04 the fit criterion gave the row count as "(50)"; it now says "the `SYS-REQ` row count" without a number.

## SYS-REQ-022

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The sync clones anonymously with credential helpers disabled. | `scripts/sync-content.mjs` lines 43–46 at `de1f62d`: `execFileSync('git', ['-c', 'credential.helper=', 'clone', '--quiet', '--depth', '1', url, dir], { ..., env: { ...process.env, GIT_TERMINAL_PROMPT: '0', GIT_ASKPASS: '/bin/false' } })`; all six URLs are `https://github.com/<owner>/<repo>.wiki.git` (lines 13–20). `npm run sync` without credentials (also `GCM_INTERACTIVE=never`) exits 0 and copies all 8 pages. |
| A build in an environment without credentials produces the published site. | `npm ci --ignore-scripts && npm run build` at `de1f62d` without credentials (`core.autocrlf=false`, as on the Linux runner) exits 0. Each `dist/` file compared by SHA-256 with `https://svelderrainruiz.github.io/ecosystem-site/<path>`: outside `pagefind/`, 90 of 91 files are byte-identical, including all 15 HTML pages, CSS, JS, SVG and the sitemap. The 91st, `briefing/briefing.pdf`, has the same producer (`Skia/PDF m149`), 10 pages and the same 6127 characters, but another `CreationDate` and other page breaks (Windows and Ubuntu font metrics). In `pagefind/` (the search index), 19 of 28 files are identical. The published site itself comes from such a build: Pages run 47334717086 checks out with `persist-credentials: false`, and `pages.yml` passes no secret or token to `npm ci` or `npm run build`. |

Inspection [I-022](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-022-an-anonymous-sync-and-a-build-compared-with-the-published-site), re-run on the laptop; the ecosystem wiki has been regenerated since the first run (SYS-REQ-007), so its page now comes from `4a3a45d` instead of `56b9906`:

```
$ npm run sync     (no credentials)
results/north-star-business-case.md <- projectbuddy/North-Star-Business-Case.md@bb6a661
members/rsr-summary.md <- projectbuddy/RSR-Summary.md@bb6a661
members/mprr-summary.md <- projectbuddy/mprr-Summary.md@bb6a661
members/labview-benchmark-actor.md <- lba/Home.md@dbbf043
members/vi-history-suite.md <- vihs/Home.md@2b237e0
members/lbabus.md <- lbabus/Home.md@bc555c3
members/repo-standards-review-consumer-kit.md <- kit/Home.md@a7df0a0
members/ecosystem.md <- ecosystem/Home.md@4a3a45d
EXIT 0
$ npm run build    (no credentials, de1f62d)
render-briefing-pdf: wrote dist\briefing\briefing.pdf
check-site: 15 pages, links and anchors resolve, no leaks found
EXIT 0
> compare dist/ with the published site (SHA-256 per file)
files compared (excluding pagefind/): 91; identical: 90
/briefing/briefing.pdf
HTML pages: 15, of them identical: 15
pagefind files: 28 identical: 19
local: producer Skia/PDF m149, 10 pages, CreationDate D:20261204135305+00'00', 6127 characters
published: producer Skia/PDF m149, 10 pages, CreationDate D:20261204123005+00'00', 6127 characters
briefing.pdf: whole-document character multiset identical: true 6127 6127
```

## SYS-REQ-023

Verdict: **fails; stays `specified`**. [ecosystem-site#43](https://github.com/svelderrainruiz/ecosystem-site/issues/43) tracks it.

| Condition | Evidence |
|-----------|----------|
| A scheduled workflow in ecosystem-site runs once a day. | **Fails.** `.github/workflows/` at `de1f62d` holds `pages.yml` (`push` to `main`, `pull_request`, `workflow_dispatch`) and `judge-down.yml` (`schedule: "*/10 * * * *"`, a watchdog that opens no PR). No workflow runs `npm run sync` or opens a pull request. |
| On each day when the wiki or the releases changed, it opens one sync PR. | **Fails.** No PR in the repository's history (#2 to #42) was opened by a schedule. The ecosystem wiki changed on 2026-11-25, and ecosystem releases were published on 2026-11-25, 2026-12-01 and 2026-12-04; the only PR on those days that copies wiki content is #14 (2026-11-25), opened by hand. |
| … that changes only wiki-page content and release data. | **Fails.** `scripts/sync-content.mjs` copies wiki pages only; no script in `scripts/` refers to releases. |

```
$ gh api repos/svelderrainruiz/ecosystem-site/actions/workflows --jq '.workflows[] | "\(.path) \(.state)"'
.github/workflows/judge-down-test.yml active
.github/workflows/judge-down.yml active
.github/workflows/pages.yml active
dynamic/agents/copilot-pull-request-reviewer active
```

## SYS-REQ-024

Verdict: **stays `specified`**, blocked on [ecosystem-site#43](https://github.com/svelderrainruiz/ecosystem-site/issues/43): no scheduled sync PR exists to inspect.

| Condition | Evidence |
|-----------|----------|
| 100 % of sync PR bodies name `npm run status` and `status.json`. | No sync PR opened by a schedule exists (SYS-REQ-023). The only PR whose title says "sync", the manual #14 ("Re-sync the ecosystem member page"), names neither, inspection [I-024](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#i-024-the-pull-requests-that-say-sync-in-their-title): `14 sync-in-title=true npm-run-status=false status.json=false`. |

Not shown: any scheduled sync PR body. Inspecting the PRs that the workflow of ecosystem-site#43 opens would show it.

## SYS-REQ-025

Verdict: **stays `specified`**, blocked on [ecosystem-site#43](https://github.com/svelderrainruiz/ecosystem-site/issues/43): no scheduled sync PR exists to inspect.

| Condition | Evidence |
|-----------|----------|
| 0 sync PRs are merged with a failing or pending check. | No sync PR opened by a schedule exists. The manual #14 was merged on 2026-11-25 with `Build and leak check=SUCCESS` and `Deploy to GitHub Pages=SKIPPED` (the deploy skips pull requests). |

Not shown: the merged scheduled sync PRs and their check runs, once the workflow of ecosystem-site#43 exists.

## Batch 3 runs

Batch 3 is [ecosystem#37](https://github.com/svelderrainruiz/ecosystem/issues/37): SYS-REQ-006 and SYS-REQ-050, checked on 2026-12-05 against `main` at `422cfaa` (`422cfaa6ed2e568aa3a87c58f7531f7503b62233`, the merge of #53) and ecosystem-site `main` at `de1f62d`, which has not moved since batch 2. SYS-REQ-006's host check, `tools/check-host-python.py`, and its tests, `test_check_host_python.py`, are new in this batch.

| Where | Command | Result lines |
|-------|---------|--------------|
| The laptop, the branch of #37 at `5e84c66` (`5e84c662a70004990b017ef2be03296f3719de9d`) | `python -m unittest tests.test_check_host_python -v` | `Ran 10 tests in 0.002s`, `OK` |
| The laptop, the branch of #37 at `0df5f33` (`0df5f33566ef5c770e3e011254f37b441585abce`), after the review of #57, which found that an 8.3 short path under the home folder (`C:\Users\ALICE~1\...`) was printed unshortened | `python -m unittest tests.test_check_host_python -v` | `Ran 11 tests in 0.002s`, `OK`; the new test is `test_an_8_3_short_path_under_home_is_expanded_or_shortened_to_home` |
| The laptop, the same tests against three changes of `tools/check-host-python.py`, each restored afterwards | `python -m unittest tests.test_check_host_python` | the 8.3 paths not expanded to their long form: `Ran 11 tests`, `FAILED (failures=1)`; the home folder's short form not shortened to `~`: `FAILED (failures=1)`; both removed: `FAILED (failures=1)`; each time the failure is `test_an_8_3_short_path_under_home_is_expanded_or_shortened_to_home` |
| The laptop, the script of `0df5f33` | `python tools/check-host-python.py` | `RESULT: PASS`, exit 0; the output is the same, line for line, as the one under SYS-REQ-006 |
| The laptop, the tests of `5e84c66` against seven changes of its `tools/check-host-python.py`, each restored afterwards | `python -m unittest tests.test_check_host_python` | the version comparison removed: `FAILED (failures=6)`; the company check removed: `FAILED (failures=1)` (`test_a_registration_of_another_company_is_not_cpython`); the exception for `/usr/bin/python3` removed: `FAILED (failures=1)` (`test_the_os_owned_python3_and_the_python3_n_it_links_to_are_excluded`); a `/usr/bin/python3.N` excepted without checking that `/usr/bin/python3` links to it: `FAILED (failures=1)` (`test_another_python3_n_in_usr_bin_is_not_excluded`); an orphaned key made a failure: `FAILED (failures=1)` (`test_an_orphaned_key_warns_and_does_not_fail`); the home folder not shortened to `~`: `FAILED (failures=2)`; the user and host names not redacted: `FAILED (failures=1)` (`test_a_user_or_host_name_outside_home_is_redacted`) |
| History: the laptop (Windows 11, CPython 3.14.4), the script of `5e84c66` (`5e84c662a70004990b017ef2be03296f3719de9d`), unchanged at `1154497` and `8bca54e`, before the implementation check | `python tools/check-host-python.py` | `RESULT: PASS`, exit 0; the output is under SYS-REQ-006 |
| History: the workstation (Linux, CPython 3.14.4), a fresh clone of the branch of #37 at `1154497` (`1154497cbd6440a6f6577232874ad9f1955573e3`), before the implementation check | `python3 tools/check-host-python.py` | `RESULT: PASS`, exit 0; the same lines as the run at `12ec1f6` under SYS-REQ-006 |
| The laptop, the branch of #37 at `12ec1f6` (`12ec1f687d6f78362871dcc938b820a721aa7e45`), after Copilot's review of #57 (the implementation check, an empty `PATH` entry, the exit statuses of `py -0p`, `where.exe` and `which`) | `python -m unittest tests.test_check_host_python -v` | `Ran 16 tests in 0.003s`, `OK` |
| The laptop, the same tests against six changes of `tools/check-host-python.py`, each restored afterwards, run with `python -B` and no cached bytecode | `python -B -m unittest tests.test_check_host_python` | each `Ran 16 tests`; an empty `PATH` entry dropped instead of read as `.`: `FAILED (errors=1)` (`test_an_empty_path_entry_is_the_current_folder`: the `which -a` query no longer names `python3.12`); a company other than `PythonCore` failed as not CPython: `FAILED (failures=1)` (`test_another_companys_cpython_3_14_4_passes`); the implementation check removed: `FAILED (failures=1)` (`test_an_interpreter_whose_implementation_is_pypy_fails`); a nonzero `py -0p` exit judged only when nothing is listed: `FAILED (failures=1)` (`test_a_failing_py_0p_fails_even_with_entries_listed`); the `where.exe` exit status not checked: `FAILED (failures=1)` (`test_where_exe_finding_nothing_is_normal_but_an_error_fails`); the `which` exit status not checked: `FAILED (failures=1)` (`test_which_failing_other_than_by_finding_nothing_fails`) |
| The laptop, the branch of #37 at `5f843c9` (`5f843c9f52fd8c12d51f8cd0afd21621399ca8c6`), after Copilot's review of `f21b8a5` (PEP 514 keys and `PATH` folders that exist but cannot be read, an empty `PATH`) | `python -B -m unittest tests.test_check_host_python -v` | `Ran 19 tests in 0.003s`, `OK` |
| The laptop, the same tests against five changes of `tools/check-host-python.py`, each restored afterwards, run with `python -B` and no cached bytecode | `python -B -m unittest tests.test_check_host_python` | each `Ran 19 tests`; an unreadable PEP 514 root key skipped as if missing: `FAILED (failures=1)` (`test_an_unreadable_pep_514_key_fails_and_is_not_called_orphaned`); an unreadable `InstallPath` taken for an orphaned key: `FAILED (failures=1)` (the same test); an unreadable `ExecutablePath` taken as absent: `FAILED (failures=1)` (the same test); a `PATH` folder that cannot be listed skipped: `FAILED (failures=1)` (`test_a_path_folder_that_cannot_be_listed_fails_and_a_missing_one_is_skipped`); an empty `PATH` read as no folder: `FAILED (errors=1)` (`test_an_empty_path_is_the_current_folder`: the `which -a` query no longer names `python3.12`) |
| History: the laptop (Windows 11, CPython 3.14.4), the branch of #37 at `12ec1f6` (`12ec1f687d6f78362871dcc938b820a721aa7e45`), with the implementation check | `python tools/check-host-python.py` | `RESULT: PASS`, exit 0; the same lines as the run at `fc4c7b5` under SYS-REQ-006 |
| History: the workstation (Linux, CPython 3.14.4), a fresh clone of the branch of #37 at `12ec1f6` (`12ec1f687d6f78362871dcc938b820a721aa7e45`) | `python3 tools/check-host-python.py` | `RESULT: PASS`, exit 0; the same lines as the run at `fc4c7b5` under SYS-REQ-006 |
| History: the laptop (Windows 11, CPython 3.14.4), the branch of #37 at `5f843c9` (`5f843c9f52fd8c12d51f8cd0afd21621399ca8c6`) | `python tools/check-host-python.py` | `RESULT: PASS`, exit 0; the same lines as the run at `fc4c7b5` under SYS-REQ-006 |
| History: the workstation (Linux, CPython 3.14.4), a fresh clone of the branch of #37 at `5f843c9` (`5f843c9f52fd8c12d51f8cd0afd21621399ca8c6`) | `python3 tools/check-host-python.py` | `RESULT: PASS`, exit 0; the same lines as the run at `fc4c7b5` under SYS-REQ-006 |
| The laptop, the branch of #37 at `fc4c7b5` (`fc4c7b506c30e902a719dd8f93fc2458278968a1`), after Copilot's review of `55352b3` (a registered executable that cannot be inspected was taken as missing) and a sweep of the script for every other error, odd exit or empty result taken as absent | `python -B -m unittest tests.test_check_host_python -v` | `Ran 27 tests in 0.007s`, `OK` |
| The laptop, the same tests against ten changes of `tools/check-host-python.py`, each restored afterwards, run with `python -B` and no cached bytecode | `python -B -m unittest tests.test_check_host_python` | each `Ran 27 tests` and `FAILED (failures=1)`, the failure being the test named: `Probe.exists` back on `os.path.lexists` (`test_exists_is_false_only_for_a_missing_path_and_realpath_is_strict`); `Probe.realpath` not strict (the same test); a registered executable that cannot be inspected taken as missing (`test_a_registered_interpreter_that_cannot_be_inspected_fails`); a PEP 514 value that is not a string taken as absent (`test_a_pep_514_value_that_is_not_a_string_fails`); `py -0p` exiting 0 with no output accepted (`test_py_0p_or_where_exe_exiting_0_with_no_output_fails`); `where.exe` exiting 0 with no output accepted (the same test); `which` exiting 0 with no output accepted (`test_which_exiting_0_with_no_output_fails`); a `which` path that cannot be resolved judged as if unresolved (`test_a_path_that_cannot_be_resolved_fails`); a `/usr/bin/python3` that cannot be inspected taken as absent (`test_an_os_owned_python3_that_cannot_be_inspected_fails`); the 8.3 alias of a user or host name not redacted (`test_the_8_3_alias_of_a_long_user_name_is_redacted`) |
| The laptop (Windows 11, CPython 3.14.4), the branch of #37 at `fc4c7b5` (`fc4c7b506c30e902a719dd8f93fc2458278968a1`) | `python -B tools/check-host-python.py` | `RESULT: PASS`, exit 0; the output is under SYS-REQ-006 |
| The workstation (Linux, CPython 3.14.4), a fresh clone of the branch of #37 at `fc4c7b5` (`fc4c7b506c30e902a719dd8f93fc2458278968a1`) | `python3 tools/check-host-python.py` | `RESULT: PASS`, exit 0; the output is under SYS-REQ-006 |
| The workstation, the same clone at `fc4c7b5` | `PYTHONWARNINGS=error::ResourceWarning python3 -m unittest discover -s tests -t .` (CI's command) | `Ran 1836 tests in 102.970s`, `OK (skipped=5)` |
| The laptop, a checkout of `422cfaa` | `python -m unittest tests.test_installer_logs -v` | `Ran 18 tests in 0.137s`, `OK (skipped=3)`; the skips are two time-zone tests (no `tzdata` on the laptop) and `test_symlinked_folder_is_not_followed` (no symlinks under the laptop's account), none of them INST-TC-049's |
| CI run [47449824724](https://github.com/svelderrainruiz/ecosystem/actions/runs/47449824724) on `422cfaa`, job `unit tests` | the workflow's test step | `Successfully set up CPython (3.14.4)`; `Ran 1809 tests in 176.599s`, `OK (skipped=24)` |

## SYS-REQ-006

Verdict: **`Verified`**, at `fc4c7b5` (`fc4c7b506c30e902a719dd8f93fc2458278968a1`): the host check of that commit passes on the laptop (Windows) and on the workstation (Linux).

| Condition | Evidence |
|-----------|----------|
| On Windows, `py -0p` (the PEP 514 registrations) lists only CPython 3.14.4. | The laptop: `py -0p` lists one registration, `-V:3.14[-64]`, whose `python.exe` prints `Python 3.14.4`. The script also reads the PEP 514 keys under `HKCU\Software\Python`, `HKLM\Software\Python` and `HKLM\Software\WOW6432Node\Python` itself: the only key with an `InstallPath` is `PythonCore\3.14`. |
| … and every `python.exe` and `python3.exe` that `where.exe` finds on `PATH` prints `Python 3.14.4` for `--version`. | The laptop: `where.exe` finds two of each, and all four print `Python 3.14.4`. |
| On Linux, every `python`, `python3` and `python3.N` on `PATH` prints `Python 3.14.4`, except the OS-owned `/usr/bin/python3` and the `/usr/bin/python3.N` it links to. | The workstation: every interpreter on `PATH` is the OS-owned exception, so no other interpreter exists there. `which -a` finds `/usr/bin/python3` and `/usr/bin/python3.14`, which `/usr/bin/python3` links to, each twice, because `/bin` is a symlink to `usr/bin`; all four print `Python 3.14.4` and are `EXCL`. No `python` is on its `PATH`. |
| A host that shows any other interpreter fails the check. | `test_check_host_python.py`: a second registration in `py -0p` (`TestWindows::test_a_second_registration_fails`, 158–163) or under PEP 514 (`test_a_second_registration_in_the_registry_fails`, 165–171), an interpreter that prints `Python 3.14.4` but is not CPython (`test_an_interpreter_whose_implementation_is_pypy_fails`, 184–191), a wrong version on `PATH` on Windows (`test_a_wrong_version_on_path_fails`, 207–211) and on Linux (`TestLinux::test_a_wrong_version_elsewhere_on_path_fails_and_home_is_shortened`, 350–357), including one in the current folder named by an empty `PATH` entry (`test_an_empty_path_entry_is_the_current_folder`, 359–368), and a `/usr/bin/python3.N` that `/usr/bin/python3` does not link to (`test_another_python3_n_in_usr_bin_is_not_excluded`, 341–348) each give a `FAIL` line, `RESULT: FAIL` and exit 1; so does an empty `PATH`, which is the current folder (`test_an_empty_path_is_the_current_folder`, 370–376). So does a probe that fails, or a source that exists but cannot be read: `py -0p` exiting nonzero even when it lists entries (`test_a_failing_py_0p_fails_even_with_entries_listed`, 193–198), `where.exe` exiting other than 0 or 1 (`test_where_exe_finding_nothing_is_normal_but_an_error_fails`, 200–205) and `which` exiting other than 0 or 1, or killed by a signal (`test_which_failing_other_than_by_finding_nothing_fails`, 416–424), a PEP 514 key, `InstallPath` or `ExecutablePath` that cannot be read, which is not taken for an orphaned key (`test_an_unreadable_pep_514_key_fails_and_is_not_called_orphaned`, 222–246), a `PATH` folder that cannot be listed, while a missing one is skipped (`test_a_path_folder_that_cannot_be_listed_fails_and_a_missing_one_is_skipped`, 378–387), a registered executable whose metadata cannot be read (`test_a_registered_interpreter_that_cannot_be_inspected_fails`, 248–256), a PEP 514 value that is not a string (`test_a_pep_514_value_that_is_not_a_string_fails`, 258–264), `py -0p` or `where.exe` exiting 0 with no output (`test_py_0p_or_where_exe_exiting_0_with_no_output_fails`, 266–272) and `which` doing so (`test_which_exiting_0_with_no_output_fails`, 411–414), a `which` path that cannot be resolved (`test_a_path_that_cannot_be_resolved_fails`, 389–398) and a `/usr/bin/python3` that cannot be inspected (`test_an_os_owned_python3_that_cannot_be_inspected_fails`, 400–409). The real probe treats only a missing path as missing and resolves paths strictly (`TestProbe::test_exists_is_false_only_for_a_missing_path_and_realpath_is_strict`, 308–317). The OS-owned exception passes (`test_the_os_owned_python3_and_the_python3_n_it_links_to_are_excluded`, 330–339), another company's CPython 3.14.4 passes (`test_another_companys_cpython_3_14_4_passes`, 173–182), and so does an orphaned PEP 514 key, with a `WARN` line (`TestWindows::test_an_orphaned_key_warns_and_does_not_fail`, 213–220). The negative runs are under [Batch 3 runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#batch-3-runs). |

The script prints one line per interpreter it finds, `OK`, `FAIL`, `EXCL` (the exception the fit criterion makes), `WARN` or `INFO`, then `RESULT: PASS` or `RESULT: FAIL`, and exits 1 on any `FAIL`. It shortens the user's home folder to `~` and replaces the user and host names with `<redacted>`, so its output can be published. On Windows it first expands each path's 8.3 short names (`GetLongPathNameW`) and also shortens the home folder's own short form (`GetShortPathNameW`) to `~`, so a path such as `C:\Users\ALICE~1\...` that can no longer be expanded shows no part of the user name either (`test_an_8_3_short_path_under_home_is_expanded_or_shortened_to_home`, 293–304); the 8.3 alias of a user or host name, such as `ALICEW~1` for `alicewonder`, is redacted too (`test_the_8_3_alias_of_a_long_user_name_is_redacted`, 274–282). Each interpreter judged must also be CPython: after `--version` prints `Python 3.14.4`, the script runs it with `-c "import sys; print(sys.implementation.name)"`, which must print `cpython`; anything else, or a run that fails, is a `FAIL`. A PEP 514 Company names the distributor, not the implementation, so a registration of another company is judged the same way. On Linux an empty `PATH` entry is the current folder, as the shell searches it, and so is an empty `PATH`; an unset `PATH` is Python's `os.defpath` (`/bin:/usr/bin`), the search path the C library uses then. A `PATH` folder that exists but cannot be listed is a `FAIL` (`cannot list <folder> (...): PATH inventory incomplete`); a missing folder is skipped. On Windows only a PEP 514 key or value that does not exist is skipped or makes an orphaned key; one that exists but cannot be read is a `FAIL` naming the key. A nonzero exit of `py -0p`, and an exit of `where.exe` or `which` other than 0 (found) or 1 (none or some not found), is a `FAIL`. `py.exe`, the launcher, is shown as `INFO` and not judged: the fit criterion names only `python.exe` and `python3.exe`. An orphaned PEP 514 key, one without an `InstallPath`, is a `WARN`: `py -0p` ignores it, and no interpreter runs from it. The laptop keeps two, `PythonCore\3.11` and `PythonCore\3.12`, left in `HKCU` when D11 removed those interpreters.

The script fails closed: an error, an odd exit or an empty result never stands for "nothing to check". A file, folder, key or value that exists but cannot be read, listed or resolved is a `FAIL` naming it, and so is a registry value that is not a string, and `py -0p`, `where.exe` or `which` exiting 0 (found) but printing nothing. The only skips are those the fit criterion allows: a key, value, file or folder that does not exist (`FileNotFoundError`, `NotADirectoryError`); an exit of 1 from `where.exe` or `which`, meaning none found; an orphaned key (`WARN`); the `PyLauncher` company, which PEP 514 reserves for `py.exe`'s settings; a missing `ExecutablePath`, for which PEP 514 makes `InstallPath\python.exe` the default; and a file `where.exe` finds that is not `python.exe` or `python3.exe` (`INFO`). If `/usr/bin/python3` does not exist, nothing is excluded, which is stricter than the criterion.

The laptop's run on 2026-12-05 at `fc4c7b5` (`fc4c7b506c30e902a719dd8f93fc2458278968a1`), exit 0; it shows no user or host name, and nothing was redacted. The earlier runs, with the script of `5e84c66`, of `0df5f33`, of `12ec1f6` and of `5f843c9`, printed the same lines:

```
$ python -B tools/check-host-python.py
SYS-REQ-006 host check (Windows): each interpreter must print Python 3.14.4
OK    py -0p -V:3.14[-64]: ~\AppData\Local\Python\pythoncore-3.14-64\python.exe: Python 3.14.4
OK    where.exe: ~\AppData\Local\Microsoft\WindowsApps\python.exe: Python 3.14.4
OK    where.exe: ~\AppData\Local\Python\bin\python.exe: Python 3.14.4
OK    where.exe: ~\AppData\Local\Microsoft\WindowsApps\python3.exe: Python 3.14.4
OK    where.exe: ~\AppData\Local\Python\bin\python3.exe: Python 3.14.4
INFO  where.exe: ~\AppData\Local\Microsoft\WindowsApps\py.exe: the launcher, not judged by the criterion: Python 3.14.4
WARN  PEP 514 HKCU\Software\Python\PythonCore\3.11: no InstallPath: an orphaned key, which py -0p ignores; not counted
WARN  PEP 514 HKCU\Software\Python\PythonCore\3.12: no InstallPath: an orphaned key, which py -0p ignores; not counted
OK    PEP 514 HKCU\Software\Python\PythonCore\3.14: ~\AppData\Local\Python\pythoncore-3.14-64\python.exe: Python 3.14.4
RESULT: PASS
```

The workstation's run on 2026-12-05, from a fresh clone of the branch of #37 at `fc4c7b5` (`fc4c7b506c30e902a719dd8f93fc2458278968a1`; the earlier runs at `1154497`, `1154497cbd6440a6f6577232874ad9f1955573e3`, at `12ec1f6` and at `5f843c9` printed the same lines; CPython 3.14.4; `/bin` is a symlink to `usr/bin`, so `which -a` lists each `/usr/bin` entry again under `/bin`), exit 0:

```
$ python3 tools/check-host-python.py
SYS-REQ-006 host check (linux): each interpreter must print Python 3.14.4
EXCL  which -a: /usr/bin/python3: the OS-owned /usr/bin/python3, excluded by the criterion: Python 3.14.4
EXCL  which -a: /bin/python3: the OS-owned /usr/bin/python3, excluded by the criterion: Python 3.14.4
EXCL  which -a: /usr/bin/python3.14: the /usr/bin/python3.N it links to, excluded by the criterion: Python 3.14.4
EXCL  which -a: /bin/python3.14: the /usr/bin/python3.N it links to, excluded by the criterion: Python 3.14.4
RESULT: PASS
```

## SYS-REQ-050

Verdict: **fails; stays `specified`**. Three inputs of the releases and the site are not public ([#56](https://github.com/svelderrainruiz/ecosystem/issues/56), [ecosystem-site#44](https://github.com/svelderrainruiz/ecosystem-site/issues/44), [ecosystem-site#45](https://github.com/svelderrainruiz/ecosystem-site/issues/45)), the Knowledge bases have no build whose inputs could be listed, and INST-TC-049's network capture is not recorded.

| Condition | Evidence |
|-----------|----------|
| Every input of the releases is a public repository, wiki or site page. | **Fails: 1 input.** All five `installer-test-*` kits embed a stand-in runner payload, a local file ([#56](https://github.com/svelderrainruiz/ecosystem/issues/56)). Since [#56](https://github.com/svelderrainruiz/ecosystem/issues/56) the stand-in is committed (`installer/guest/stand-in-payload.txt`) and every test build made from a later commit has only public inputs; the five kits listed here were built before. The seven `concentrator-v*` releases have only public inputs. `installer-test-4d71a8a09e98` names the private `ecosystem-control` as its source, but this repository's `e16b48e` holds the same `installer/` tree. |
| Every input of the wikis is a public repository, wiki or site page. | The ecosystem wiki: shown, its inputs are this repository at the pushed commit and pinned public GitHub Actions. The six member wikis that the site copies are inputs of the site, read from their public wiki repositories; how each member builds its own wiki is not listed here. |
| Every input of the site is a public repository, wiki or site page. | **Fails: 2 inputs.** `src/data/status.json` is generated from the RSR requirement registry on the workstation ([ecosystem-site#44](https://github.com/svelderrainruiz/ecosystem-site/issues/44)), and the two Benchmark Actor screenshots of the briefing come from the operator's slide deck ([ecosystem-site#45](https://github.com/svelderrainruiz/ecosystem-site/issues/45)). |
| Every input of the Knowledge bases is a public repository, wiki or site page. | **Not shown.** No Knowledge base build exists: no `owui-doc-sync` job (SYS-REQ-042) is defined in any repository, so it has no inputs to list. [ecosystem#38](https://github.com/svelderrainruiz/ecosystem/issues/38) (batch 5) inventories the first persona. |
| The installer lets only redacted metadata leave a PC (T: INST-TC-049, `test_installer_logs.py`). | Shown by inspection of the source, not by a network capture. At `422cfaa`, `DataBoundaryTests::test_only_pinned_network_destinations_and_no_upload` (282–295) asserts that `installer/netpolicy.json` has `upload` false and exactly the three destinations `nsis-source`, `user-forge` and `vendor-registry`, that every URL in `installer/` names one of their hosts and none of the forge names of ours, and that no installer module other than `build.py` imports a network module; `test_diagnostics_module_has_no_network_code` (297–301) that `diagnostics.py` and `log.py` import none and `diagnostics.py` runs no subprocess; `test_policy_rejects_a_planted_forge_destination` (303–307) that the scan rejects `github.com`. `DiagnosticsTests::test_diagnostics_zip_contains_only_allow_listed_items` (213–230), `StepLogTests::test_redaction_probes` (60–79) and `test_secrets_never_logged` (177–184) assert that the diagnostics zip holds only allow-listed fields and that the step log keeps no secret. All six pass on the laptop and in CI run 47449824724 ([Batch 3 runs](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#batch-3-runs)). **Not shown**: INST-TC-049 in the [test plan](./test-plan.md) is a network capture over all modes ("Only the three allowed destinations contacted"), and no such capture is recorded. |

The artefacts and their inputs. Line numbers are those of `422cfaa` in this repository and of `de1f62d` in ecosystem-site:

| Artefact | Input | Source | Public |
|----------|-------|--------|--------|
| `concentrator-v0.1.0` to `concentrator-v0.3.0` (7 releases) | the source of `concentrator/` and `installer/` at the tag | this repository: each tag's commit (`8a5cb87`, `366e0ef`, `ec1cdb4`, `92a446d`, `1a05019`, `29a4651`, `9c772d6`) is an ancestor of `main`; the release body of `concentrator-v0.1.0` names `python -m concentrator.kit build --release-tag concentrator-v0.1.0` | yes |
| | the files that the installer embeds | `concentrator/nsis/concentrator.nsi` `File` lines 68–88 and 245–246, all under `concentrator/` (`PKG` is `..`, line 17) | yes |
| | NSIS 3.10 and its headers `LogicLib.nsh`, `nsDialogs.nsh`, `Sections.nsh` (lines 34–36) | `concentrator/kit.py` 49–52 calls `installer/build.py` `fetch_nsis` (157–169), which downloads the zip named by `installer/pins.json` lines 2–7, `https://downloads.sourceforge.net/project/nsis/NSIS%203/3.10/nsis-3.10.zip`, and checks its SHA-256 | yes: NSIS's public download |
| `installer-test-891e610c4e3e`, `-a8d1b710edc6`, `-056bd767d416`, `-d15f56810fb7` | the source of `installer/` | this repository at the commit named in each release body ("Built from: `svelderrainruiz/ecosystem` main …") | yes |
| | `VM-TEST.md` and `vm-state.ps1` | `installer/guest/vmkit.py` 53–59, from the checkout | yes |
| | `makensis` 3.10 | the release bodies: "makensis 3.10 (distribution package)", the Linux distribution's package archive | yes |
| | the runner payload | `installer/guest/vmkit.py` 28–32 passes `--payload` (88) to `installer.build` as `--runner-payload … --test-build`; `installer/build.py` 12–13: "The runner payload (SL-14) is a build input, never in Git (INST-REQ-005)"; the release bodies: "the runner payload is a stand-in text file" | **no** for these five kits: a local file. Since [#56](https://github.com/svelderrainruiz/ecosystem/issues/56) the stand-in is committed as `installer/guest/stand-in-payload.txt` and is the default payload of every test build, so a kit built from a later commit has only public inputs |
| `installer-test-4d71a8a09e98` | the source of `installer/` | the release body: "Built from: `svelderrainruiz/ecosystem-control` develop `4d71a8a09e983d91b8c547410be67d362a6be78c`", a private repository; its tag points to `110f22d`, a commit of this repository that only describes the kits. This repository's `e16b48e` ("Import the installer source and tests from ecosystem-control 4d71a8a", 2026-11-25) holds the same `installer/` tree: `git rev-parse e16b48e:installer` and the private commit's `installer` entry (`gh api repos/svelderrainruiz/ecosystem-control/contents/?ref=4d71a8a…`) are both `d6bf3146592b58981bd435c917b15e0c37c2b73d`, and `installer/build.py` 245 builds from `installer/` only | yes: the same tree is public in `e16b48e`, though the release body names only the private repository |
| | `VM-TEST.md`, `vm-state.ps1`, `makensis` 3.10, the runner payload | as for the other four kits | the payload: **no** for these kits, public since [#56](https://github.com/svelderrainruiz/ecosystem/issues/56) |
| The ecosystem wiki | `docs/`, `.wiki-generator.json` and `git rev-parse HEAD` at the pushed commit | `.github/workflows/wiki.yml` 38 and 90 run `python3 .repo-standards-review/wiki_generate.py`; the generator reads `.wiki-generator.json` (56) and the commit (474) | yes |
| | the generator `.repo-standards-review/wiki_generate.py` | committed in this repository, rendered from the public `repo-standards-review-consumer-kit` `v0.15.0` (`.cruft.json`: commit `028a485`) | yes |
| | `actions/checkout@3d3c42e` (v7.0.1) and `actions/setup-python@a26af69` (v5.6.0), CPython from `.python-version` | `wiki.yml` 29, 32–34, 67, 71–73 | yes |
| The site | the hand-written pages and layouts, and `src/data/members.json`, `results.json`, `direction.json` and `test-pages.json` | the ecosystem-site repository | yes |
| | the copied wiki pages and `src/data/ecosystem-allowed.md` | `scripts/sync-content.mjs` 13–20 clones the wikis of projectbuddy, labview-benchmark-actor, vi-history-suite, lbabus, repo-standards-review-consumer-kit and ecosystem anonymously; 102 copies projectbuddy's `Ecosystem.md` | yes: public wikis |
| | the npm packages, Chromium for the briefing PDF, the Actions | `pages.yml` 26, 31–34, 37 (`npm ci --ignore-scripts` from `package-lock.json`), 40 (`npx playwright install --with-deps chromium`), 43 (`npm run build`, `package.json` 14), 46 | yes: the npm registry and pinned public Actions |
| | `src/data/status.json` | written by `npm run status` (`package.json` 11): `scripts/gen-status.mjs` 1 "Generates src/data/status.json from the RSR requirement registry", 28–32 `psql` with `REGISTRY_HOST`, `REGISTRY_PORT`, `REGISTRY_USER`, `REGISTRY_DB` and a password file; read by `src/components/MemberCard.astro` 3, `PinSummary.astro` 2 and `scripts/check-site.mjs` 24 | **no**: the workstation's registry, [ecosystem-site#44](https://github.com/svelderrainruiz/ecosystem-site/issues/44) |
| | `public/briefing/lba-frame-correlator.png` and `public/briefing/lba-markers.png`, shown by `src/content/docs/briefing.mdx` 90 and 135 | added by ecosystem-site `aeca981` (#22, 2026-11-26), "from the operator's LabVIEW Benchmark Actor deck"; neither blob (`de5546f`, `99a73e9`) is in the labview-benchmark-actor repository or its wiki | **no**: the operator's slide deck, [ecosystem-site#45](https://github.com/svelderrainruiz/ecosystem-site/issues/45) |
| | `public/briefing/ecosystem-graph.svg` | drawn by `scripts/gen-wiki-graph.mjs` 3–6 from the public wikis | yes |
| The Knowledge bases | none listed | no build exists (SYS-REQ-042's `owui-doc-sync` job is not defined) | not shown |

`status.json` holds counts, revisions and export times, not customer data, and the screenshots show the Benchmark Actor's own charts; but the fit criterion counts inputs, not their content, so each is a non-public input. SYS-REQ-024 asks for sync PRs that run `npm run status`, so the site is designed to read the registry: the fix is to change one of the two rows, or to publish the registry's export, not only to change the site.

## Batch 5 runs

Batch 5 is [ecosystem#38](https://github.com/svelderrainruiz/ecosystem/issues/38): the inventory of the first persona, SYS-REQ-026 to SYS-REQ-045, taken on 2026-12-05 on both machines against `main` at `7b7a088` (`7b7a0887bd60bfb0d39cf7dd1240417f8f3cedf1`). Every inspection only reads: `systemctl`, `journalctl`, `ss`, `ollama list` and `ollama show`, `curl` GETs, file listings and hashes, and GETs of the workstation's Open WebUI API. No service, model, Knowledge base or configuration was changed on either machine. From the laptop only names, counts, versions, ports and hashes are recorded: the home folder is shortened to `~`, the user and host names are replaced with `<redacted>`, and file names that could name a customer are counted, not listed. The scripts and their complete outputs are under "Inspection scripts" (I-026a, I-027a, I-027b, I-041a and I-043a).

| Where | Command | Result lines |
|-------|---------|--------------|
| The workstation (Linux, CPython 3.14.4), 2026-12-05T01:46:00Z | `bash i-027a.sh` (I-027a) | exit 0; `open-webui.service loaded active running`, `owui-healthcheck.timer loaded active waiting`, no unit, unit file, file or crontab line named `*doc-sync*` (`0` four times, and no loaded unit), 14 models on the Ollama instance that Open WebUI uses, `nptdms importable: False` |
| The workstation, the Open WebUI API at `http://10.211.0.1:8080` (it does not listen on `127.0.0.1`), GETs only, with the token that the hourly healthcheck already reads, never printed | `python3 - < i-041a.py` (I-041a) | exit 0; `version 0.13.4`, `workspace models: 4`, `knowledge bases: 4`, each Knowledge base `updated 2026-11-30` |
| The workstation, 2026-12-05T01:57:54Z | `bash i-043a.sh` (I-043a) | exit 0; the healthcheck's sha256 `66d7fda3765303affc44216426eb5108e0794ae5ef9dd63ad3b7216fadbbb941`, `29:        "files": [{"type": "collection", "id": persona["kb"]}],` |
| The laptop (Windows 11, PowerShell 7.6.10, CPython 3.14.4), 2026-12-05T01:53:19Z | `pwsh -File i-027b.ps1` (I-027b) | `127.0.0.1:11434 ollama`, 11 models, `open-webui on PATH: False`, `open_webui importable: False`, `8151 MiB`, `EcosystemRunner uninstall key: False`, `northstar*.tdms: 32 files, largest 5833 bytes, outside a wei05-* or lba-* run folder: 0`, `billing={"state":"over"}` |
| The laptop, `gh` signed in as the owner | the nine `gh` commands of I-026a | `OPEN created 2026-12-01T12:13:55Z updated 2026-12-01T12:13:55Z comments 0` (ecosystem-control#482), ecosystem-control#341 `OPEN`, `0` versioned releases, G22 `merged 2026-12-01T12:13:11Z`, both persona records `names a capability of SYS-REQ-033 to 039: false` |
| The laptop, a checkout of `7b7a088` (`7b7a0887bd60bfb0d39cf7dd1240417f8f3cedf1`) | `git grep -c -i -e nptdms -e numpy -- installer/pins.json` | no output, exit 1: `installer/pins.json` pins neither |
| The laptop, the same checkout | `git grep -n -e messages -e files -e chat/completions -- verify/owui_client.py` | `verify/owui_client.py:64:    payload = json.dumps({"model": model, "messages": messages}).encode("utf-8")`; no `files` line |
| History: the workstation, the LBA clone `~/lba-200` at `bd919051f724be4de15459a8df29fa80d7abc630` | part of I-027a | the `wei05-golden` fixture: 8 files, 4 PNG frames, `golden.json`, a README and one split (`images-00001.tdms` and its index) |
| History: the workstation, the projectbuddy clone at `0611fc21440acf7d3242743eb0502dba6b26cf42` | part of I-027a | `tools/north-star-a4/pilot-labels.json` labels claims of `TEST-109`, `TEST-111`, `TEST-118` and `TEST-119` with the keys `claim`, `kind`, `label` and `reason`, not frames |

The batch finds no first persona on either machine, so its rows stay `specified`. The workstation's Open WebUI holds four other personas (`wei04-coder`, `wei05-coder`, `wei06-coder` and `alw-judge-helper`), each on a text model with its own documentation Knowledge base, created on 2026-11-30 and never refreshed. The laptop runs Ollama with both bake-off candidates but no Open WebUI of its own; the concentrator's laptop Open WebUI entry points to a third-party HTTPS host. Each gap is listed in the row's section with the issue to be filed for it.

## SYS-REQ-026

Verdict: **fails; stays `specified`**. No passing install of the Ecosystem Runner is recorded on either machine, and the planning record, ecosystem-control#482, was opened on 2026-12-01, before any such record could exist. Issue: [#59](https://github.com/svelderrainruiz/ecosystem/issues/59).

| Condition | Evidence |
|-----------|----------|
| A record of a passing install on the laptop. | **None.** I-027b: `EcosystemRunner uninstall key: False`. ecosystem-control#341, "Demonstrate that the Ecosystem installer delivers a working runner on Windows", is `OPEN`, last updated 2026-11-25 (I-026a). No versioned release exists to install: `gh release list` shows `0` tags matching `^v[0-9]` (I-026a); the `installer-test-*` kits are test builds with a stand-in runner payload ([#56](https://github.com/svelderrainruiz/ecosystem/issues/56)). |
| A record of a passing install on the workstation. | **None.** The workstation is Linux; the installer is for Windows. |
| The planning record is dated after the later of the two. | **Fails.** ecosystem-control#482, "First ecosystem persona", is dated `2026-12-01T12:13:55Z` and says "Blocked by: installer delivery" (I-026a); this inventory, [#38](https://github.com/svelderrainruiz/ecosystem/issues/38), is dated 2026-12-04T12:47:13Z. Both precede any passing install record. Either the planning record is re-dated by a new record opened after both installs pass, or the row is changed to allow the inventory before delivery. |

## SYS-REQ-027

Verdict: **stays `specified`**. Neither machine runs the first persona. Issue: [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| On the laptop, a question to the persona is answered by a model process on the laptop. | **Not shown.** Ollama listens on `127.0.0.1:11434` with 11 models, but no Open WebUI runs on the laptop (`open-webui on PATH: False`, `open_webui importable: False`, nothing listens on 8080 or 3000), and the concentrator's laptop Open WebUI URL is `scheme https, port 443, loopback False`, a third-party host (I-027b). No persona is defined. |
| On the workstation, a question to the persona is answered by a model process on the workstation. | **Not shown.** Open WebUI 0.13.4 runs (`open-webui.service loaded active running`) on Ollama at `127.0.0.1:11435` (I-027a), but its four workspace models are `alw-judge-helper` (`qwen3:8b`) and `wei04-coder`, `wei05-coder` and `wei06-coder` (`qwen2.5-coder:7b`), none of them the first persona (I-041a). |

## SYS-REQ-028

Verdict: **stays `specified`**. Both candidate models are local and accept images on both machines, but no persona uses either. Issue: [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| The persona's model accepts an image as input. | **Not shown**, no persona. Both candidates are installed with the same IDs on both machines, `qwen2.5vl:3b` (`fb90415cde1e`, 3.2 GB) and `gemma4:e4b` (`dc35e8d9c606`, 6.6 GB), and `ollama show` lists `vision` for both (I-027a, I-027b). None of the four workspace models has `vision` set (`vision None`, I-041a). |
| A call to the persona sends no request beyond its machine. | **Not shown**: no persona, no traffic capture. The laptop also has `deepseek-v4.1-flash:cloud`, a model that runs remotely (I-027b), which the persona must not use. |

## SYS-REQ-029

Verdict: **stays `specified`**. No bake-off record exists. Issue: [#60](https://github.com/svelderrainruiz/ecosystem/issues/60).

| Condition | Evidence |
|-----------|----------|
| The bake-off record scores both models on the same test set. | **None.** `gh search issues --owner svelderrainruiz "bake-off"` finds ecosystem-control#482, which plans the bake-off and says its results will be posted there, and has `comments 0` (I-026a); the other hits are this batch, older planning issues and labview-benchmark-actor#150, none a scored record. No file named `*bakeoff*` or `*bake-off*` is on the workstation (I-027a); the laptop's four matches of its bake-off, test-set and label search are counted, not listed, and none is a north-star test set (I-027b). |
| … and states each model's peak memory on the laptop's GPU. | **None.** The laptop's GPU is `NVIDIA RTX PRO 1000 Blackwell Generation Laptop GPU, 8151 MiB` (I-027b), the 8 GB bound. |
| The persona's model is the highest scorer whose peak is at most 8 GB. | **Not shown**, no persona. |

## SYS-REQ-030

Verdict: **stays `specified`**. No north star built from wei05's fixtures and no persona reader exist. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| For a north star built from wei05's test fixtures, the persona lists every indexed frame, split and hit with 0 differences from `index.json`, and names the metric group's channels. | **Not shown.** The workstation's LBA clone at `bd91905` has the `wei05-golden` fixture: 4 PNG frames, `golden.json` and one split, `images-00001.tdms` with its index (I-027a). It is not a north star: it has no `northstar.tdms`, no `index.json`, no `Hits` and no metric group. The laptop has 32 `northstar*.tdms` files, at most 5833 bytes, all inside wei05 or LBA test-run folders, with 6 distinct contents (I-027b); none is the north star of SYS-REQ-030 built and kept as a test input. |
| For the workstation's north star, the persona reads the metric group and reports 0 frames. | **Not shown.** No `northstar*.tdms` is on the workstation (I-027a), and no persona. |

## SYS-REQ-031

Verdict: **stays `specified`**. No persona reader, and no npTDMS pin. Issues: [#62](https://github.com/svelderrainruiz/ecosystem/issues/62), [#63](https://github.com/svelderrainruiz/ecosystem/issues/63).

| Condition | Evidence |
|-----------|----------|
| The reader's interpreter prints `Python 3.14.4`. | Both machines have CPython 3.14.4 (I-027a: `Python 3.14.4`; I-027b: `3.14.4`), but no persona reader exists to run on it. |
| … and imports `nptdms` at the version pinned for the release (SYS-REQ-015). | **Not shown.** The laptop imports `nptdms 1.14.0` with `numpy 2.5.5` (I-027b); the workstation cannot import it (`nptdms importable: False`, I-027a). `installer/pins.json` at `7b7a088` pins neither npTDMS nor NumPy (`git grep -c` finds nothing, exit 1), as Open Issue 4 says, so there is no pinned version to compare with. |

## SYS-REQ-032

Verdict: **stays `specified`**. No persona session on the laptop, and no traffic capture. Issue: [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| While the persona on the laptop reads frames, a capture of its outbound traffic holds 0 bytes of frame data, PNG, on-screen text or frame description. | **Not shown**: no persona on the laptop (SYS-REQ-027). |
| Any other outbound payload is redacted metadata. | **Not shown**, as above. |

## SYS-REQ-033

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| 100 % of the capture times in `ImageIndex` of the test north star decode to the recorded pixel SHA-256. | **Not shown**: no test north star with an `ImageIndex` (SYS-REQ-030), no reader. |

## SYS-REQ-034

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| A frame altered in one byte is refused in 100 % of cases; an unchanged frame is used. | **Not shown**: no reader. |

## SYS-REQ-035

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| Each hit of the test set gets a description; at least 90 % name the labelled application and window state. | **Not shown**: no labelled hits. The only label files found on the workstation are 15 copies of projectbuddy's `pilot-labels.json`, which label claims (`claim`, `kind`, `label`, `reason`), not frames, and 12 files of Copilot session-state folders (I-027a). |

## SYS-REQ-036

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| At least 90 % of the test frames: the labelled application and window state. | **Not shown**: no labelled frames. |

## SYS-REQ-037

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| A character error rate of at most 5 % over the labelled text. | **Not shown**: no labelled text. |

## SYS-REQ-038

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| At least 90 % of the labelled pairs: the labelled change; 100 % of identical pairs: no change. | **Not shown**: no labelled pairs. |

## SYS-REQ-039

Verdict: **stays `specified`**. No labelled test set and no persona exist, so this capability cannot be scored. Issues: [#61](https://github.com/svelderrainruiz/ecosystem/issues/61), [#62](https://github.com/svelderrainruiz/ecosystem/issues/62).

| Condition | Evidence |
|-----------|----------|
| At least 90 % of the points asked within 5 % of the axis range. | **Not shown**: no test north star with a metric group, no rendered charts. |

## SYS-REQ-040

Verdict: **fails; stays `specified`**. A persona was prioritized after grant G22 without naming a capability that it augments. Issue: [#67](https://github.com/svelderrainruiz/ecosystem/issues/67).

| Condition | Evidence |
|-----------|----------|
| Each prioritized persona's record names the capability of SYS-REQ-033 to SYS-REQ-039 that it augments. | **Fails.** G22 was merged in ecosystem-ops#49 at `2026-12-01T12:13:11Z` (`4e51a65b63218024e8c8d2f5f553644a4521905e`). Since then, ecosystem-control#498 ("Concentrator v0.1.2: install the sandbox VS Code + benchmark actor persona entry", `2026-12-01T16:10:35Z`) and [ecosystem#24](https://github.com/svelderrainruiz/ecosystem/issues/24) ("Persona: read the canonical run-a79502ec capture through a derived, read-only folder", `2026-12-04T07:02:44Z`) prioritized the Benchmark Actor persona; neither body names `frame-extract`, `hash-verify`, `hit-correlate`, `ui-state`, `ocr`, `frame-diff`, `chart-read` or "augment" (`names a capability of SYS-REQ-033 to 039: false`, I-026a). |
| 0 prioritized personas lack one. | **Fails**: at least one, the Benchmark Actor persona. Its records could name the capability it augments, or the operator could record it as an exception to G22. The workstation's four Open WebUI personas were created on 2026-11-30, before G22 (I-041a). |

## SYS-REQ-041

Verdict: **stays `specified`**. No Knowledge base is built from the ecosystem wiki or the site. Issue: [#64](https://github.com/svelderrainruiz/ecosystem/issues/64).

| Condition | Evidence |
|-----------|----------|
| The persona has the Knowledge base attached. | **Not shown**: no first persona (SYS-REQ-027). |
| Each file of the Knowledge base traces to a page of the ecosystem wiki or the published site, with 0 other files. | **Not shown.** The workstation's Open WebUI has four Knowledge bases, `alw-judge-docs` (6 files), `wei06-docs` (4), `wei05-docs` (4) and `wei04-docs` (9) (I-041a). Their files are member documents, uploaded on 2026-11-30 for the coder and judge personas, not pages of the ecosystem wiki or the site; I-041a records their counts and one hash per Knowledge base, not their names. The laptop has no Open WebUI, so no Knowledge base; its folder `~\owui-experiment` holds 31 files, counted and not listed (I-027b). |

## SYS-REQ-042

Verdict: **stays `specified`**. No `owui-doc-sync` job exists. Issue: [#64](https://github.com/svelderrainruiz/ecosystem/issues/64).

| Condition | Evidence |
|-----------|----------|
| The Knowledge base matches the wiki head and the site as they were at most 60 minutes plus one sync run earlier. | **Not shown.** The workstation has no system or user unit file, no file under `/etc/systemd`, `/opt`, `/usr/local/bin`, `~/.config/systemd` or `~/.local/bin`, and no crontab line named `doc-sync` (four counts of `0`, and no loaded unit, I-027a); `owui-doc-sync` appears in this repository only in the SyRS and this page (`git grep -l`). The only Open WebUI timer is `owui-healthcheck.timer` (`OnUnitActiveSec=1h`), which asks each persona one question and changes no Knowledge base; the four Knowledge bases were last updated on 2026-11-30 (I-041a). |

## SYS-REQ-043

Verdict: **stays `specified`**. A caller passes the field, but the two-call test was not run. Issue: [#65](https://github.com/svelderrainruiz/ecosystem/issues/65).

| Condition | Evidence |
|-----------|----------|
| A request with `files: [{"type": "collection", "id": …}]` returns sources from the Knowledge base. | **Not shown.** The hourly healthcheck (`/opt/owui-maintenance/owui-healthcheck.py`, sha256 `66d7fda3765303affc44216426eb5108e0794ae5ef9dd63ad3b7216fadbbb941`) posts to `/api/chat/completions` with the field (line 29, I-043a), and its last run passed for all four personas (`ok=True`, I-027a); but it checks the answer, not the sources returned. |
| The same request without the field returns none. | **Not shown.** The test needs two POSTs to the chat-completions API, which this read-only inventory did not send. `verify/owui_client.py` 64 sends only `model` and `messages`, so the claim-verification loop does no retrieval (Open Issue 6). |

## SYS-REQ-044

Verdict: **stays `specified`**. No challenge records exist. Issue: [#66](https://github.com/svelderrainruiz/ecosystem/issues/66).

| Condition | Evidence |
|-----------|----------|
| 100 % of closed challenges have the number of paid calls and the number of calls answered by local personas recorded. | **Not shown.** No challenge record was found on either machine or on GitHub. The workstation's weekly KPI report (`~/.local/state/ecosystem-control/kpi-report.txt`, the 7 days to 2026-11-30) counts chores and `agent_calls_avoided: 1008`, not paid and local calls per challenge (I-027a). Where the records live is Open Issue 7. |

## SYS-REQ-045

Verdict: **stays `specified`**. No statement without an overage is recorded. Issue: [#66](https://github.com/svelderrainruiz/ecosystem/issues/66), whose challenge records this row is checked against together with a billing statement.

| Condition | Evidence |
|-----------|----------|
| One billing period's statement shows no overage charge. | **Not shown.** No billing statement is recorded. The laptop concentrator's status of 2026-12-04 14:11:46 shows the current period's billing section as `{"state":"over"}` (I-027b), the level that `concentrator/render.py` `billing_level` (46–50 at `7b7a088`) gives when the net amount is above zero or the credits used exceed those included ("over: paid beyond the included credits"). Only the level is recorded here, not an amount. |

## SYS-REQ-075

Verdict: **Partial**. Every condition is shown at the tag, but DRS-REQ-005, DRS-REQ-018, DRS-REQ-023 and DRS-REQ-024 are `Partial` there. Open conditions: DRS-REQ-005 criterion 5, `run.tdms` opened in Measurement Data Viewer 0.6.0 on the laptop; DRS-REQ-018, opening a run from LBA 3.0.0 (LBA#178, DRS#55); DRS-REQ-023, E4 acceptance, E6 display timing and real laptop acceptance (DRS#35), tracked in DRS#55; DRS-REQ-024, calling the trace check from LBA (LBA-REQ-129). Issue: [#52](https://github.com/svelderrainruiz/ecosystem/issues/52).

| Condition | Evidence |
|-----------|----------|
| The conversion, the one-command review and the trace check each take the run folder as their only run input (DRS-REQ-005, DRS-REQ-018, DRS-REQ-024). | The SRS at the tag states it: DRS-REQ-018's inputs are the run folder and the station root, and DRS-REQ-024's are the run folder and, optionally, the expected UTC offset. T-005 (7 cases) and T-024 (12 cases) pass in D-1 and D-2. T-018 (5 cases, DIAdem stubbed): all 5 pass in D-1. In D-2, 4 pass, and the Windows-only case "T-018: a station copy held open by its review refuses with code 7 and stays as it was" is skipped ("only Windows refuses to replace an open file"). Within the passing case "each refusal exits with its code and one line, and leaves the run folder unchanged", the Windows-only subcase "a run compared with a junction to it" is also skipped in D-2 ("a directory junction exists only on Windows"). Both pass in D-1, on Windows, where DRS runs. |
| In the review's compare mode, `tools/open-review.ps1 -CompareRunFolder` takes a second LBA run folder as its only other run input, and refuses a run without the anchor or with two markers matching it with exit code 4 before DIAdem is contacted (DRS-REQ-018's code table, code 4; DRS-REQ-023; DRS ADR-0019 decision 7). | DRS-REQ-018's code table at the tag gives code 4 for E4's `-CompareRunFolder`, "a run without the anchor or with two markers matching it", and ADR-0019 decision 7 says Node finds both anchors before DIAdem is contacted. DRS-REQ-023's RTM note at the tag records T-023's compare runs (DRS#86): a run without the anchor refused, checked host-free, and both run folders unchanged in the native smoke on two real runs. DRS-REQ-023 is `Partial` at the tag. |
| An ambiguous or mismatched `NITraces` folder is refused (DRS-REQ-009). | T-009 (7 cases) passes in D-1 and D-2. DRS-REQ-009 is `Implemented` at the tag. |
| The trace check refuses a folder that is not a finished LBA run with exit code 4 and one line on stderr, `<cause>. <fix hint>`, and writes nothing (DRS-REQ-024, whose code table takes code 4 from DRS-REQ-018's). | DRS-REQ-024's code table at the tag gives code 4, "Not a finished LBA run". The T-024 case "each refusal of check-traces.ps1 exits with its code and one line, and writes nothing" passes in D-1. |
| Each of the three leaves every run folder given, including the compared one, unchanged (DRS-REQ-014; DRS-REQ-018, criterion 3, the tree digest in T-018; DRS-REQ-024, criterion 5, nothing written; DRS-REQ-023, both run folders of a compare run). | T-014 (16 cases) and T-024 (12 cases) pass in D-1 and D-2, including every T-024 tree-digest check. Every T-018 tree-digest check passes in D-1. In D-2 the other T-018 digest checks pass, but two are skipped as Windows-only: the code 7 case and the junction subcase named above. DRS-REQ-014 is `Implemented`. The RTM notes of DRS-REQ-018 and DRS-REQ-024 at the tag record the unchanged tree digest, with DIAdem stubbed. DRS-REQ-023's RTM note at the tag records both run folders unchanged in the compare mode's native smoke (DRS#86). |
| Every cited row that is not `Implemented` in DRS's RTM at the tag is listed as an open condition. | Shown: DRS-REQ-005, DRS-REQ-018, DRS-REQ-023 and DRS-REQ-024 are `Partial` at the tag, and the verdict lists their open conditions. DRS-REQ-009 and DRS-REQ-014 are `Implemented`. |

## SYS-REQ-076

Verdict: **Partial**. Every condition is shown at the tag, but DRS-REQ-005 is `Partial` there. Open condition: its criterion 5, `run.tdms` opened in Measurement Data Viewer 0.6.0 on the laptop. Issue: [#52](https://github.com/svelderrainruiz/ecosystem/issues/52).

| Condition | Evidence |
|-----------|----------|
| `run.tdms` holds the seven groups and the root property `drs_schema` that names `diadem-reviewer-station/run@1` (DRS-REQ-005). | T-005 "run.tdms holds the seven groups and drs_schema" and the other T-005 cases (7 in all) pass in D-1 and D-2. DRS's npTDMS cross-check, "npTDMS reads run.tdms as the test reader does", passes in D-1 and is skipped in D-2 ("no Python with nptdms" on the runner). |
| Every instant is `Time_s` on the DETT host clock (DRS-REQ-007). | T-007 (4 cases) passes in D-1 and D-2. DRS-REQ-007 is `Implemented`. |
| The markers, the uniform 0.1 s curves, the 1 ms event counts and each input's first and last instant are in the file (DRS-REQ-010 to DRS-REQ-013). | T-010 to T-013 pass in D-1 and D-2. DRS-REQ-010 to DRS-REQ-013 are `Implemented`. |
| The file is written only under `<stationRoot>\run-<uuid>\`, and a station root inside a `captures\run-*` folder is refused (DRS-REQ-014). | T-014 (16 cases), including T-014.3, passes in D-1 and D-2. DRS-REQ-014 is `Implemented`. |
| Every cited row that is not `Implemented` in DRS's RTM at the tag is listed as an open condition. | Shown: DRS-REQ-005 is `Partial` at the tag, and the verdict lists its open condition. The other cited rows are `Implemented`. |

## SYS-REQ-077

Verdict: **Partial**. Every condition is shown at the tag, but DRS-REQ-018 is `Partial` there. Open condition: opening a run from LBA 3.0.0 (LBA#178, DRS#55). DRS-REQ-019 is `Implemented`; its RTM note says a native refusal of an unlisted release cannot be exercised, because none is installed, so that case is shown with DIAdem stubbed. Issue: [#52](https://github.com/svelderrainruiz/ecosystem/issues/52).

| Condition | Evidence |
|-----------|----------|
| Each file of `diadem-reviewer-station-v0.2.0.zip` is named by DRS's packaging list, and none is NI content. | D-3: its 54 entries are exactly `FILES` at the tag, and none is an NI binary, help file, manual, installer or TDMS file. |
| `diadem-support.json` names the supported 64-bit releases by product name and version only (DRS-REQ-019). | At the tag it lists one release: `product` `DIAdem 2026 Q4`, `productVersion` `26.8.0f10135`, `bitness` 64, and no other key. T-019: all 6 cases pass in D-1. In D-2, 5 pass, and the Windows-only case "T-019: the bundled probe runs in a child of a Restricted session without requiring DIAdem" is skipped (it runs only on Windows, and no reason is printed). |
| An absent, unlisted or 32-bit DIAdem registration is refused with a fix hint before conversion or DIAdem contact, and detection reads registration metadata only (DRS-REQ-018, DRS-REQ-019). | The T-019 cases "absent, unlisted and 32-bit registrations are refused with a fix hint", "a verified 64-bit product version is admitted using registration metadata only" and "the live route refuses an unlisted DIAdem release before conversion or DIAdem contact" pass in D-1, with DIAdem stubbed. |
| Every cited row that is not `Implemented` in DRS's RTM at the tag is listed as an open condition. | Shown: DRS-REQ-018 is `Partial` at the tag, and the verdict lists its open condition. DRS-REQ-019 is `Implemented`. |

## SYS-REQ-078

Verdict: **Verified**. Every condition is shown at the tag, and DRS-REQ-014 and DRS-REQ-016 are both `Implemented` there.

| Condition | Evidence |
|-----------|----------|
| DRS's data-boundary check runs on every pull request and each push to `develop`, and passes on the tag commit (DRS-REQ-016). | `.github/workflows/data-boundary.yml` at the tag runs on `pull_request` and on `push` to `main` and `develop`. Its run on the tag commit, [`data-boundary`](https://github.com/labview-benchmark-actor-plugins/diadem-reviewer-station/actions/runs/47996630006/job/147241461440), is `success` (D-2). The Python tests of the check pass in D-1. |
| `test/fixtures/APPROVED.md` lists each waived file with a link to its approval item on ecosystem discussion #25. | At the tag it waives one file, `test/fixtures/example/resources.jsonl` ("Truncated subset, times shifted, GPU names replaced"), with the link of item D5 on ecosystem discussion #25 (`#discussioncomment-20137499`). |
| The release asset holds no file under `test/`. | D-3: no entry of `diadem-reviewer-station-v0.2.0.zip` is under `test/` or `tests/`. |
| T-014 shows the run folder unchanged after a conversion, with only `<stationRoot>\run-<uuid>\` changed (DRS-REQ-014). | The T-014.1 and T-014.2 case for a read-only run folder (it converts, only `<stationRoot>\run-<uuid>\` changes, and the run listing stays) passes in D-1 and D-2, with the other T-014 cases (16 in all). |
| Every cited row that is not `Implemented` in DRS's RTM at the tag is listed as an open condition. | Shown: none is. DRS-REQ-014 and DRS-REQ-016 are `Implemented` at the tag. |

## SYS-REQ-079

`Partial`. On the laptop, in a clone of ecosystem-ui at `2d5f874` and in ecosystem-ops `6f1fdd9` (the same package under `tools/ecosystem-ui`): `npm run types-report --silent -- labview/type-report.txt --vi labview` prints `39 types, 0 differences`; `npm test` gives 32 of 32 and 26 of 26. Open condition: four types of the 43 of the mapping table have no type VI (`Banner`, `EncodedFrame`, `Reading`, `Handoff`).

## SYS-REQ-080

`Verified`. In ecosystem-ui at `2d5f874`: `npm test` gives 32 of 32; the parser's 11 cases are among them (the two forms of absence; the unit of a measured value).

## SYS-REQ-081

`Verified`. In ecosystem-ui at `2d5f874`: `npm test` 32 of 32 and `npm run typecheck` exit 0. In ecosystem-ops at `6f1fdd9`, under `tools/ecosystem-ui`: `npm test` 26 of 26 and `npm run typecheck` exit 0.

## SYS-REQ-082

`specified`. Measured on 2026-12-17: the 38 rows of the panel run from pixel row 462 to 1313 at the reference scaling of 150 %. Open condition: the reading from three metres.

## SYS-REQ-083

`specified`. Measured on the frame of 2026-12-17: the workstation group holds twelve rows, read over one read-only SSH session. Open condition: the presence, health, free space and age of the last backup of every backup disk.

## SYS-REQ-084

`specified`. Not measured on 2026-12-17.

## DRS intake runs

- D-1, the laptop (Windows, Node 24, Python 3.14.4), on 2026-12-08: a detached worktree of DRS at `v0.2.0` (`git rev-parse HEAD` prints `d6daafdfe034ea9376426bc4a9fe0f4803c2116b739444c83a4348f0f89ab714`), then `npm ci`, `npm test` and `python -m unittest discover -s tests`. `npm test`: 551 tests, 545 pass, 0 fail, 6 skipped. The per-case results were recorded again with `node --test --test-reporter=tap "test/*.test.mjs"`, which gives the same counts. The six skips are Windows limits:
  - the T-023 E7 FIFO case (FIFOs);
  - two stages of a T-023 E7 report case (a folder holding an open file cannot be renamed);
  - the requirements snapshot-symlink case (symbolic links);
  - two T-023 P4 subcases (a file symbolic link; an owner-unwritable folder).

  None is a T-005, T-007, T-009 to T-014, T-018, T-019 or T-024 case, and each passes in D-2. The Python suite: 46 tests, OK, 2 skipped.
- D-2: DRS's CI on the tag commit: [`tests`](https://github.com/labview-benchmark-actor-plugins/diadem-reviewer-station/actions/runs/47996629964/job/147241460934), [`data-boundary`](https://github.com/labview-benchmark-actor-plugins/diadem-reviewer-station/actions/runs/47996630006/job/147241461440), `wiki-validate`, `consumer-check` and CodeQL are `success`, and the commit statuses `drs/A5` and `drs/A6` are `success`. `tests` (Linux) has 551 tests: 509 pass, 0 fail and 42 skipped. Of the skips, 40 are DIAdem/WSH-only or other Windows-only cases:
  - 33 run only on Windows, among them the DIAdem scripts that run under `cscript.exe`;
  - 3 need a directory junction;
  - 2 need Windows PowerShell;
  - 1 needs an open file that Windows refuses to replace;
  - 1 needs a local Windows path for the `-Tdms` route.

  The other 2 are the npTDMS cross-checks (no Python with npTDMS on the runner). Each of the 42 passes in D-1.
- D-3: `gh release download v0.2.0` of DRS. `diadem-reviewer-station-v0.2.0.zip` (215360 bytes) has SHA-256 `e787a34d1e5f05c86147a50f9e9749d3b4a2364332adc86bd7778cacdbcfeab3`, the line that `SHA256SUMS` gives it. It holds 54 entries, exactly the `FILES` list of `tools/package_release.py` at the tag, with the extensions `.json`, `.md`, `.mjs`, `.ps1`, `.vbs` and none (`LICENSE`). No entry is under `test/` or `tests/`, and none is a `.dll`, `.exe`, `.chm`, `.pdf`, `.msi`, `.vi`, `.lvlib`, `.tdm`, `.tdms` or `.nipkg` file.

## Inspection scripts

Each inspection below gives its row, where it ran, the exact command, the complete script and the exact output. On the workstation each ran on 2026-12-04 from the root of a fresh clone of https://github.com/svelderrainruiz/ecosystem.git at `9c772d6` (`~/work/syrs-inspect`), with the script in `../inspect/` (Python 3.14.4, PowerShell 7.6.1, git, `gh` signed in as the owner). On the laptop each ran on 2026-12-04 from the folder that holds its scripts (PowerShell 7.6.10, Python 3.14.4, Node v24.19.0, npm 11.17.0, git 2.54.0.windows.1), without credentials as described under "Batch 2 sources". Scratch files are made beside the clone or under the script's folder and removed afterwards. The registry inspection only reads; its session is forced read-only.

### I-046: the loop rejects an empty quote and insufficient or unparseable replies

Row: [SYS-REQ-046](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-046). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-046.py
```

`i-046.py`:

```python
"""SYS-REQ-046: the loop rejects an empty quote, `insufficient` and an unparseable verifier reply.

The writer (`write_claims`) gives the same claim in both rounds. The empty quote goes through the real
`check_quote`, which answers before any network access. For the other two cases `check_quote` is patched to
find the quote, and the model (`chat_completion`) gives the reply; `verify_claim` parses it unpatched.
"""
from unittest import mock

import verify.loop as loop

CLAIM = {"claim": "The sky is blue.", "url": "https://example.invalid/sky", "quote": "the sky is blue"}
real_check_quote = loop.check_quote


def found(url, quote):
    return {"result": "supported", "paragraph": "On a clear day the sky is blue."}


def run(case, claim, check_quote, model_reply):
    with mock.patch.object(loop, "write_claims", return_value=[claim]), \
         mock.patch.object(loop, "check_quote", side_effect=check_quote), \
         mock.patch.object(loop, "chat_completion", return_value=model_reply):
        result = loop.run_verification_loop("brief")
    print(f"{case} accepted: {len(result['accepted'])} rejected: {[r['reason'] for r in result['rejected']]}")


run("empty_quote", {**CLAIM, "quote": "   "}, real_check_quote, "supports")
run("insufficient", CLAIM, found, "insufficient")
run("unparseable", CLAIM, found, "I cannot tell from this paragraph.")
```

Output:

```
empty_quote accepted: 0 rejected: ['empty_quote']
insufficient accepted: 0 rejected: ['verifier_insufficient']
unparseable accepted: 0 rejected: ['verifier_insufficient']
```

### I-051: folders that may not be mapped

Row: [SYS-REQ-051](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-051). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-051.py
```

`i-051.py`:

```python
"""SYS-REQ-051: `persona.mappable` refuses a drive root, a profile-level folder and a folder that holds the data."""
from concentrator import persona

ENV = {"USERPROFILE": "/x/home", "LOCALAPPDATA": "/x/home/local", "ProgramFiles": "/x/pf", "ProgramFiles(x86)": "/x/pf86",
       "SystemRoot": "/x/win", "TEMP": "/x/tmp", "TMP": "/x/tmp"}
DATA = "/x/home/local/Ecosystem"
FOLDERS = ("/", "/x/home", "/x", "/x/pf", "/x/pf86", "/x/win", "/x/tmp", "/x/home/local", "/x/home/local/Ecosystem",
           "/x/pf/Microsoft VS Code", "/x/home/local/Programs/Microsoft VS Code", "/x/nodejs")

for folder in FOLDERS:
    print(persona.mappable(folder, DATA, ENV), folder)
```

Output:

```
False /
False /x/home
False /x
False /x/pf
False /x/pf86
False /x/win
False /x/tmp
False /x/home/local
False /x/home/local/Ecosystem
True /x/pf/Microsoft VS Code
True /x/home/local/Programs/Microsoft VS Code
True /x/nodejs
```

### I-053: an unknown reason is one line

Row: [SYS-REQ-053](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-053). Ran on the workstation at `9c772d6`, and again at `aa95153` with the same output; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-053.py
```

`i-053.py`:

```python
"""SYS-REQ-053: an `unknown` reason is one line."""
import json

from concentrator import collectors

print(json.dumps(collectors.unknown("line one\nline two\r\n  line three")))
```

Output:

```
{"state": "unknown", "reason": "line one line two line three"}
```

### I-053b: each value of the workstation section has its own state

Row: [SYS-REQ-053](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-053). Ran on the workstation at `aa95153`; exit code 0. The first answer is the one quoted in [ecosystem#49](https://github.com/svelderrainruiz/ecosystem/issues/49).

```
$ PYTHONPATH=. python3 -B ../inspect/i-053b.py
```

`i-053b.py`:

```python
"""SYS-REQ-053: each value of the workstation section has its own state, for the answer of ecosystem#49 and two others."""
import json

from concentrator import collectors

ANSWERS = {
    "issue 49": "@@owui\n@@pg\n@@ollama\n{\"version\":\"0.9\"}\n@@df\nFilesystem Size Used Avail Use% Mounted\n/dev/sda1 100G 50G 50G 50% /\n",
    "inactive": "@@owui\ninactive\n@@pg\npostgresql.service loaded failed failed PostgreSQL RDBMS\n@@ollama\ncurl exit 7\n@@df\n",
    "active": "@@owui\nactive\n@@pg\npostgresql.service loaded active exited PostgreSQL RDBMS\n@@ollama\n{\"version\":\"0.12.3\"}\n"
              "@@df\nFilesystem Size Used Avail Use% Mounted\n/dev/nvme0n1p2 1.8T 700G 1.1T 40% /\n",
}
for name, out in ANSWERS.items():
    print(name, json.dumps(collectors.parse_remote(out)))
```

Output:

```
issue 49 {"owui_unit": {"state": "unknown", "reason": "no answer from systemctl is-active"}, "postgres": {"state": "unknown", "reason": "no postgresql unit"}, "ollama": {"state": "ok", "version": "0.9"}, "disk_root": {"state": "ok", "size": "100G", "used": "50G", "avail": "50G", "use": "50%"}}
inactive {"owui_unit": {"state": "unknown", "reason": "systemctl is-active printed inactive, not active", "status": "inactive"}, "postgres": [{"state": "unknown", "reason": "postgresql.service is failed, not active", "unit": "postgresql.service", "active": "failed"}], "ollama": {"state": "unknown", "reason": "Ollama at 127.0.0.1:11434 on the workstation did not answer (curl exit 7: nothing answers on that port)"}, "disk_root": {"state": "unknown", "reason": "df -h / printed no usable line"}}
active {"owui_unit": {"state": "ok", "status": "active"}, "postgres": [{"state": "ok", "unit": "postgresql.service", "active": "active"}], "ollama": {"state": "ok", "version": "0.12.3"}, "disk_root": {"state": "ok", "size": "1.8T", "used": "700G", "avail": "1.1T", "use": "40%"}}
```

### I-056: the command run on the workstation

Row: [SYS-REQ-056](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-056). Ran on the workstation at `9c772d6`, and again at `aa95153` with the same output; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-056.py
```

`i-056.py`:

```python
"""SYS-REQ-056: the command the concentrator runs on the workstation."""
from concentrator import collectors

print(collectors.remote_script("open-webui.service", 11434))
```

Output:

```
echo @@owui; systemctl is-active open-webui.service; echo @@pg; systemctl list-units --type=service --all --no-legend --plain 'postgresql*'; echo @@ollama; curl -s --max-time 5 http://127.0.0.1:11434/api/version || echo curl exit $?; echo; echo @@df; df -h /
```

### I-056b: the sensitive-string scan

Row: [SYS-REQ-056](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-056). Ran on the laptop in the branch's checkout at `3806900`; exit code 0. `SCAN_WORDS` held nine words: the laptop's host name, a part of the workstation's host name, the operator's user names on both hosts, the workstation's four IPv4 addresses (its SSH address among them) and one organisation name.

```
> $env:SCAN_WORDS='<the nine words>'; python -B ..\inspect\i-056b.py 7413821 3806900
```

`i-056b.py`:

```python
"""SYS-REQ-056: the sensitive-string scan of the lines a change adds, and of the committed example configuration.

Usage: python3 i-056b.py BASE HEAD. SCAN_WORDS holds the operator's real host names, user names and addresses, comma-separated;
it is set only in the shell that runs the scan, so they are not published here. Each check prints its hits, then its count.
"""
import os
import re
import subprocess
import sys

base, head = sys.argv[1], sys.argv[2]
words = [w for w in os.environ.get("SCAN_WORDS", "").split(",") if w]
diff = subprocess.run(["git", "diff", "--unified=0", f"{base}..{head}"], capture_output=True, text=True, check=True).stdout
added = [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
example = subprocess.run(["git", "show", f"{head}:concentrator/concentrator.example.json"], capture_output=True, text=True,
                         check=True).stdout.splitlines()
ALLOWED_HOSTS = ("127.0.0.1", "localhost", "github.com", "api.github.com")
CHECKS = {
    "an operator word from SCAN_WORDS": lambda t: [w for w in words if w.lower() in t.lower()],
    "an IPv4 address other than 127.0.0.1": lambda t: re.findall(r"\b(?!127\.0\.0\.1\b)\d{1,3}(?:\.\d{1,3}){3}\b", t),
    "an e-mail address (systemd unit names such as postgresql@16-main.service excluded)":
        lambda t: [m for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t) if not m.endswith(".service")],
    "a profile or home path": lambda t: re.findall(r"(?i)[a-z]:[\\\\/]+users[\\\\/]|/home/|/Users/", t),
    "a URL host outside .example": lambda t: [h for h in re.findall(r"https?://([^/:\s\"'`)]+)", t)
                                             if not h.endswith(".example") and h not in ALLOWED_HOSTS],
}
print(f"{len(words)} operator words; {len(added)} added lines in {base}..{head}; {len(example)} lines in concentrator.example.json")
for what, find in CHECKS.items():
    for source, lines in (("added", added), ("example", example)):
        hits = [hit for line in lines for hit in find(line)]
        for hit in hits:
            print(f"  {source}: {what}: {hit}")
        print(f"{source}: {what}: {len(hits)}")
```

Output:

```
9 operator words; 899 added lines in 7413821..3806900; 20 lines in concentrator.example.json
added: an operator word from SCAN_WORDS: 0
example: an operator word from SCAN_WORDS: 0
added: an IPv4 address other than 127.0.0.1: 0
example: an IPv4 address other than 127.0.0.1: 0
added: an e-mail address (systemd unit names such as postgresql@16-main.service excluded): 0
example: an e-mail address (systemd unit names such as postgresql@16-main.service excluded): 0
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
  added: a profile or home path: /home/
  added: a profile or home path: /Users/
added: a profile or home path: 32
example: a profile or home path: 0
added: a URL host outside .example: 0
example: a URL host outside .example: 0
```

The thirty-two profile-or-home-path hits come from sixteen added lines, all on this page: the check's own pattern in the copy of this script, the earlier output of this scan, and the sentences that explain it. `git diff --unified=0 7413821..3806900 -- . ':!docs/installer-spec/syrs-evidence.md'` has no added line with either string. Without the exclusion, the e-mail check finds `postgresql@16-main.service` five times in the added test lines, a systemd unit name.

### I-056c: the html copy refused on a real network drive, a UNC path and OneDrive

Row: [SYS-REQ-056](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-056). Ran on the laptop (Windows, Python 3.14.4) at `3806900`, from the branch's checkout; exit code 0; its output is the same as at `9d753eb`, `ef41e0c`, `95ea148`, `b445b6b`, `fc7d32b`, `2ced973`, `bf7a831`, `65ecea8`, `065db2a`, `5aa0fcb`, `eafd40d` and `ab3fb40`. `Y:` was mapped before it and removed after it with `net use Y: /delete`. It runs `status --html` through `cli.main`, the command's own entry point, with a fresh configuration in a temporary folder on `C:`. The name of the laptop's share is replaced by `<share>` here, in the command and the output, and the script itself prints the temporary folder as `<temp>`, the OneDrive folder as `%OneDrive%` and the folder that `%OneDrive%` names for its last two paths as `<OneDrive-temp>`; nothing else was changed.

```
> net use Y: \\127.0.0.1\<share> /persistent:no
> $env:SHARE='<share>'; $env:PYTHONPATH='.'; python -B ..\inspect\i-056c.py
> net use Y: /delete
```

`i-056c.py`:

```python
r"""SYS-REQ-056: `status --html` through the real command, with Windows' real drive types and paths, on the laptop.

Before it: `net use Y: \\127.0.0.1\%SHARE% /persistent:no` maps a share of the laptop itself as the network drive Y:.
SHARE holds that share's name. The output shows it as <share>, the temporary folder (on C:) as <temp> and the OneDrive
folder as %OneDrive%. Each refused path must exit 2 with nothing written; `\\?\C:\<temp>\y.html` must be written.
Last, %OneDrive% points at a fresh folder <temp>\OneDrive-temp, shown as <OneDrive-temp>, and a `\\?\` and a `\??\` path
into it must each exit 2 with nothing written."""
import contextlib
import io
import json
import os
import pathlib
import tempfile

from concentrator import cli, config
from tests.test_concentrator import sample_doc

share = os.environ["SHARE"]
onedrive = os.environ.get("OneDrive", "")
for root in ("C:\\", "Y:\\"):
    print(f"drive_type({root!r}) = {cli.drive_type(root)}")
with tempfile.TemporaryDirectory() as made:
    tmp = os.path.realpath(made)
    assert tmp[:3].upper() == "C:\\", "the temporary folder must be on C:"
    synced = os.path.join(tmp, "OneDrive-temp")
    os.mkdir(synced)
    hidden = {synced: "<OneDrive-temp>", tmp[3:]: "<temp>", made[3:]: "<temp>", share: "<share>"}
    if onedrive:
        hidden[onedrive] = "%OneDrive%"

    def show(text):
        for real, shown in hidden.items():
            text = text.replace(real, shown)
        return text

    cfg = pathlib.Path(tmp) / "concentrator.json"
    cfg.write_text(json.dumps({"serve_port": 8799}), encoding="utf-8")
    os.environ[config.CONFIG_ENV] = str(cfg)
    status, local = pathlib.Path(tmp) / "status", pathlib.Path(tmp) / "y.html"
    refused = ["Y:\\status.html", f"\\\\127.0.0.1\\{share}\\status.html", os.path.join(onedrive, "status.html"),
               f"\\??\\UNC\\localhost\\C$\\{tmp[3:]}\\y.html", f"\\??\\GLOBALROOT\\Device\\Mup\\localhost\\C$\\{tmp[3:]}\\y.html",
               "\\\\?\\GLOBALROOT\\Device\\Mup\\server\\share\\s.html"]
    def refuse(target):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = cli.main(["status", "--html", target], out=io.StringIO(), collect_all=lambda c: 1 / 0)
        print(f"exit {rc}: {show(err.getvalue()).rstrip()}")

    for target in refused:
        refuse(target)
        print(f"  <temp>\\y.html exists: {local.exists()}; status folder exists: {status.exists()}")
    target = f"\\\\?\\{tmp}\\y.html"
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc = cli.main(["status", "--html", target], out=io.StringIO(), collect_all=lambda c: sample_doc())
    print(f"exit {rc}: --html {show(target)} {show(err.getvalue()).rstrip() or '(nothing on stderr)'}")
    print(f"  <temp>\\y.html exists: {local.exists()}; status folder holds: {sorted(p.name for p in status.iterdir())}")
    os.environ["OneDrive"] = synced
    before = sorted((p.name, p.stat().st_mtime_ns) for p in status.iterdir())
    for target in (f"\\\\?\\{synced}\\long.html", f"\\??\\{synced}\\nt.html"):
        refuse(target)
        print(f"  <OneDrive-temp> holds: {sorted(os.listdir(synced))}; status folder unchanged: "
              f"{sorted((p.name, p.stat().st_mtime_ns) for p in status.iterdir()) == before}")
```

Output:

```
drive_type('C:\\') = 3
drive_type('Y:\\') = 4
exit 2: HtmlPathError: --html Y:\status.html is on Y:, a network drive, so the page would leave the laptop; nothing was written
  <temp>\y.html exists: False; status folder exists: False
exit 2: HtmlPathError: --html \\127.0.0.1\<share>\status.html is a UNC path (\\server\share), so the page would leave the laptop; nothing was written
  <temp>\y.html exists: False; status folder exists: False
exit 2: HtmlPathError: --html %OneDrive%\status.html is inside the OneDrive folder of %OneDrive%, which syncs it off the laptop; nothing was written
  <temp>\y.html exists: False; status folder exists: False
exit 2: HtmlPathError: --html \??\UNC\localhost\C$\<temp>\y.html is a UNC path (\\server\share), so the page would leave the laptop; nothing was written
  <temp>\y.html exists: False; status folder exists: False
exit 2: HtmlPathError: --html \??\GLOBALROOT\Device\Mup\localhost\C$\<temp>\y.html is a device path that names no drive letter, so it may reach a network share; nothing was written
  <temp>\y.html exists: False; status folder exists: False
exit 2: HtmlPathError: --html \\?\GLOBALROOT\Device\Mup\server\share\s.html is a device path that names no drive letter, so it may reach a network share; nothing was written
  <temp>\y.html exists: False; status folder exists: False
exit 0: --html \\?\C:\<temp>\y.html (nothing on stderr)
  <temp>\y.html exists: True; status folder holds: ['status.html', 'status.json']
exit 2: HtmlPathError: --html \\?\<OneDrive-temp>\long.html is inside the OneDrive folder of %OneDrive%, which syncs it off the laptop; nothing was written
  <OneDrive-temp> holds: []; status folder unchanged: True
exit 2: HtmlPathError: --html \??\<OneDrive-temp>\nt.html is inside the OneDrive folder of %OneDrive%, which syncs it off the laptop; nothing was written
  <OneDrive-temp> holds: []; status folder unchanged: True
```

The two `\??\…\localhost\C$\<temp>\y.html` paths name the inspection's own temporary folder through the administrative share of `C:`, so a write through either would have created `<temp>\y.html`; it does not exist after either.

### I-057: kit verify on the released kit

Row: [SYS-REQ-057](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-057). Ran on the workstation; exit code 0.

```
$ bash ../inspect/i-057.sh
```

`i-057.sh`:

```bash
# SYS-REQ-057: `python -m concentrator.kit verify` on the released kit of concentrator-v0.3.0.
set -u
kit=../9c772d672bbe
rm -rf "$kit"
mkdir "$kit"
gh release download concentrator-v0.3.0 --repo svelderrainruiz/ecosystem \
  --pattern concentrator-installer.exe --pattern SHA256SUMS --dir "$kit"
ls "$kit"
cat "$kit/SHA256SUMS"
PYTHONPATH=. python3 -B -m concentrator.kit verify "$kit"
echo "exit $?"
rm -rf "$kit"
```

Output:

```
SHA256SUMS
concentrator-installer.exe
2cfff1ebd32b4fdc3f022e7b275f5628e87ef708c05ee4bf74697da2ba7fed16  concentrator-installer.exe
OK
exit 0
```

This ran before ecosystem#89. A later release's `SHA256SUMS` also lists `ecosystem-requirements.json` after the installer's line; the same script then downloads only the two kit files, and `verify` ignores that one line because the folder does not hold the snapshot.

### I-058: the persona prompt

Row: [SYS-REQ-058](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-058). Ran on the workstation; exit code 0.

```
$ git show 9c772d6:concentrator/persona.py | sed -n 48p
```

Output:

```
PROMPT = "Show the benchmark series"
```

### I-059: the logon script checks the kit against its pins

Row: [SYS-REQ-059](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-059). Ran on the workstation; exit code 0.

```
$ pwsh -NoProfile -File ../inspect/i-059.ps1
```

`i-059.ps1`:

```powershell
# SYS-REQ-059: the sandbox logon script checks every kit file against the manifest again.
# Runs lines 18-26 of concentrator/sandbox/sandbox-logon.ps1, read from the checkout, against a kit of three files,
# with stub Step and Fail (the real ones also write a timestamp and stop a transcript).
$ErrorActionPreference = 'Stop'
$lines = Get-Content -LiteralPath 'concentrator/sandbox/sandbox-logon.ps1'
$check = $lines[17..25] -join "`n"
Write-Output 'lines 18-26:'
Write-Output $check
$scratch = Join-Path (Resolve-Path '..') 'i-059'
if (Test-Path $scratch) { Remove-Item -Recurse -Force $scratch }
$stubs = @'
function Step($m) { Write-Output $m }
function Fail($m) { Step "ERROR: $m"; exit 1 }
'@
$names = [ordered]@{ vsix = 'ext.vsix'; openssh = 'openssh.bin'; lbabus = 'lbabus.exe' }
foreach ($case in 'all three files as pinned', 'openssh.bin changed', 'openssh.bin missing') {
    $kit = Join-Path $scratch ($case -replace ' ', '-')
    New-Item -ItemType Directory -Force $kit | Out-Null
    $pins = foreach ($role in $names.Keys) {
        $p = Join-Path $kit $names[$role]
        Set-Content -NoNewline -LiteralPath $p -Value "content of $role"
        [ordered]@{ role = $role; name = $names[$role]; sha256 = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant() }
    }
    @{ files = @($pins) } | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $kit 'sandbox-kit.json')
    if ($case -eq 'openssh.bin changed') { Add-Content -LiteralPath (Join-Path $kit 'openssh.bin') -Value 'x' }
    if ($case -eq 'openssh.bin missing') { Remove-Item -LiteralPath (Join-Path $kit 'openssh.bin') }
    $script = Join-Path $scratch "$($case -replace ' ', '-').ps1"
    Set-Content -LiteralPath $script -Value ("`$Kit = '$kit'`n" + $stubs + "`n" + $check + "`n")
    $out = & pwsh -NoProfile -File $script
    Write-Output "${case}: exit ${LASTEXITCODE}: $($out -join ' | ')"
}
Remove-Item -Recurse -Force $scratch
```

Output:

```
lines 18-26:
$Pins = (Get-Content "$Kit\sandbox-kit.json" -Raw | ConvertFrom-Json).files
$File = @{}
foreach ($f in $Pins) {
    $p = Join-Path $Kit $f.name
    if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { Fail "kit file $($f.name) is missing" }
    if ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -ne $f.sha256.ToUpperInvariant()) { Fail "kit file $($f.name) does not match its pin" }
    $File[$f.role] = $p
}
Step 'kit: every file matches its pin'
all three files as pinned: exit 0: kit: every file matches its pin
openssh.bin changed: exit 1: ERROR: kit file openssh.bin does not match its pin
openssh.bin missing: exit 1: ERROR: kit file openssh.bin is missing
```

### I-060a: the public view of a private release

Row: [SYS-REQ-060](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-060). Ran on the laptop at `321cac3`; exit code 0.

```
$ PYTHONPATH=. python -B ../inspect/i-060a.py
```

`i-060a.py`:

```python
"""SYS-REQ-060: the public view of a private repository's release `none`, `unknown` (with a reason) and `v1`.

With no visibility lookup every repository is private (masking.RepoMask fails closed)."""
from concentrator import masking, render

CFG = {"members": ["acme/secret"]}
shown = []
for release in ("none", "unknown", "v1"):
    row = {"repo": "acme/secret", "state": "ok", "release": release}
    if release == "unknown":
        row["release_reason"] = "gh api repos/acme/secret/releases/latest: HTTP 502 tag secret-v9.1"
    doc = {"sections": {"members": {"state": "ok", "rows": [row]}}}
    row = render.public(doc, masking.RepoMask(CFG))["sections"]["members"]["rows"][0]
    shown.append((row["repo"], render.release_label(row), sorted(row)))
print(shown)
```

Output:

```
[('PRIVATE_1', 'none', ['release', 'repo', 'state']), ('PRIVATE_1', 'unknown', ['release', 'repo', 'state']), ('PRIVATE_1', 'yes', ['release', 'repo', 'state'])]
```

### I-060b: the committed aliases

Row: [SYS-REQ-060](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-060). Ran on the workstation; exit code 0.

```
$ bash ../inspect/i-060b.sh
```

`i-060b.sh`:

```bash
# SYS-REQ-060: every place that sets public_aliases at 9c772d6 (tests excluded), and the two committed values.
git grep -n '"public_aliases"' 9c772d6 -- ':!tests'
git show 9c772d6:concentrator/README.md | sed -n 272,274p
git show 9c772d6:concentrator/concentrator.example.json | sed -n 15,16p
```

Output:

```
9c772d6:concentrator/README.md:272:"public_aliases": {
9c772d6:concentrator/concentrator.example.json:15:  "public_aliases": {"example-owner/member-example": {"name": "PROJECT_EXAMPLE",
9c772d6:concentrator/config.py:27:    "public_aliases": {},
9c772d6:concentrator/config.py:130:    check_aliases(cfg["public_aliases"])
9c772d6:concentrator/masking.py:69:    for repo, entry in ((cfg or {}).get("public_aliases") or {}).items():
"public_aliases": {
  "example-owner/member-example": {"name": "PROJECT_EXAMPLE", "abstract": "One line that tells an audience what the project is"}
}
  "public_aliases": {"example-owner/member-example": {"name": "PROJECT_EXAMPLE",
                                                      "abstract": "One line that tells an audience what the project is"}},
```

### I-061: the security protocol of the partner script

Row: [SYS-REQ-061](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-061). Ran on the workstation; exit code 0.

```
$ git show 9c772d6:concentrator/partner/install-lba.ps1 | sed -n 14p
```

Output:

```
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
```

### I-064: a commit with no parent from the owner

Row: [SYS-REQ-064](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-064). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-064.py
```

`i-064.py`:

```python
"""SYS-REQ-064: the owner's pull request with a commit that has no parent fails, and that commit is not scanned.

A throwaway repository beside the checkout: `main` has one commit (the base); the head is a commit with no parent that
adds partners/owner/notes.md holding an e-mail address, which a scan would report."""
import os
import subprocess
import sys
import tempfile

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_AUTHOR_NAME": "Owner", "GIT_AUTHOR_EMAIL": "owner@example.invalid", "GIT_AUTHOR_DATE": "2026-12-04T12:00:00Z",
       "GIT_COMMITTER_NAME": "Owner", "GIT_COMMITTER_EMAIL": "owner@example.invalid",
       "GIT_COMMITTER_DATE": "2026-12-04T12:00:00Z"}


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def write(repo, path, text):
    os.makedirs(os.path.dirname(os.path.join(repo, path)) or repo, exist_ok=True)
    with open(os.path.join(repo, path), "w", encoding="ascii", newline="\n") as f:
        f.write(text)


with tempfile.TemporaryDirectory(dir="..") as repo:
    git(repo, "init", "-q", "-b", "main")
    write(repo, "README.md", "base\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "--orphan", "root")
    write(repo, "partners/owner/notes.md", "contact: someone@example.com\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "a commit with no parent")
    head = git(repo, "rev-parse", "HEAD")
    print(f"base {base[:7]}, head {head[:7]}, parents of the head: {git(repo, 'rev-list', '--parents', '-n', '1', head).split()[1:]}")
    r = subprocess.run([sys.executable, "-B", "tools/partner_check.py", "--author", "svelderrainruiz", "--author-type", "User",
                        "--author-permission", "admin", "--owner", "svelderrainruiz", "--base", base, "--head", head,
                        "--repo", repo], capture_output=True, text=True)
    print(r.stdout + r.stderr, end="")
    print(f"exit {r.returncode}")
```

Output:

```
base 642443b, head cf77c66, parents of the head: []
author "svelderrainruiz": the repository owner
commit cf77c66: a commit with no parent, which is not checked; rebase the branch on the base branch
1 finding; PARTNERS.md says what a partner's pull request may hold
exit 1
```

### I-065: a file the owner adds under partners

Row: [SYS-REQ-065](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-065). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-065.py
```

`i-065.py`:

```python
"""SYS-REQ-065: the check scans a file that the owner's commit adds under partners/.

A throwaway repository beside the checkout: the base commit, then one commit (one parent) that adds
partners/owner-notes.md with an e-mail address on line 1."""
import os
import subprocess
import sys
import tempfile

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_AUTHOR_NAME": "Owner", "GIT_AUTHOR_EMAIL": "owner@example.invalid", "GIT_AUTHOR_DATE": "2026-12-04T12:00:00Z",
       "GIT_COMMITTER_NAME": "Owner", "GIT_COMMITTER_EMAIL": "owner@example.invalid",
       "GIT_COMMITTER_DATE": "2026-12-04T12:00:00Z"}


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def write(repo, path, text):
    os.makedirs(os.path.dirname(os.path.join(repo, path)) or repo, exist_ok=True)
    with open(os.path.join(repo, path), "w", encoding="ascii", newline="\n") as f:
        f.write(text)


with tempfile.TemporaryDirectory(dir="..") as repo:
    git(repo, "init", "-q", "-b", "main")
    write(repo, "README.md", "base\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    write(repo, "partners/owner-notes.md", "contact: someone@example.com\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "owner notes")
    head = git(repo, "rev-parse", "HEAD")
    print(f"base {base[:7]}, head {head[:7]}")
    r = subprocess.run([sys.executable, "-B", "tools/partner_check.py", "--author", "svelderrainruiz", "--author-type", "User",
                        "--owner", "svelderrainruiz", "--base", base, "--head", head, "--repo", repo],
                       capture_output=True, text=True)
    print(r.stdout + r.stderr, end="")
    print(f"exit {r.returncode}")
```

Output:

```
base 642443b, head 0f04b71
author "svelderrainruiz": the repository owner
commit 0f04b71: "partners/owner-notes.md" line 1: an e-mail address
1 finding; PARTNERS.md says what a partner's pull request may hold
exit 1
```

### I-066a: two trace exports stop the build

Row: [SYS-REQ-066](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-066). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-066a.py
```

`i-066a.py`:

```python
"""SYS-REQ-066: a run folder whose NITraces holds two .xml files stops the build, which leaves no folder."""
import shutil
from pathlib import Path

from concentrator import canonical

scratch = Path("../i-066a")
shutil.rmtree(scratch, ignore_errors=True)
run = scratch / "run-00000000-0000-4000-8000-000000000000"
traces = run / "NITraces"
traces.mkdir(parents=True)
(traces / "capture.det").write_bytes(b"")
for name in ("first.xml", "second.xml"):
    (traces / name).write_text("<calls/>\n", encoding="ascii")
out = scratch / "canonical"
try:
    canonical.build(run, run / "stage6-verdict.json", run / "dett-events.json", out)
    print("built")
except canonical.CanonicalError as e:
    print(f"CanonicalError: {e}")
print(f"{out} exists: {out.exists()}")
shutil.rmtree(scratch)
```

Output:

```
CanonicalError: ../i-066a/run-00000000-0000-4000-8000-000000000000/NITraces must hold exactly one *.xml file, not 2
../i-066a/canonical exists: False
```

### I-066b: the VISA resource names kept

Row: [SYS-REQ-066](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-066). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-066b.py
```

`i-066b.py`:

```python
"""SYS-REQ-066: `canonical.ni_calls` keeps a VISA resource name only when it is COMn or ASRLn::INSTR."""
import shutil
from pathlib import Path

from concentrator import canonical

RESOURCES = ("COM5", "ASRL3::INSTR", "GPIB0::1::INSTR", "TCPIP0::host::INSTR")


def call(resource):
    return ('<call type="NI-VISA" description="viOpen" process="customer.exe" thread="0x00001A2B">'
            '<status type="ViStatus" code="0x00000000" name="VI_SUCCESS"/>'
            f'<input time="12:00:00.000100"><parameter name="VISA resource name">{resource}</parameter></input>'
            '<output time="12:00:00.000200"><parameter name="return count">5</parameter></output></call>')


scratch = Path("../i-066b")
shutil.rmtree(scratch, ignore_errors=True)
scratch.mkdir()
export = scratch / "trace.xml"
export.write_text("<calls>" + "".join(call(r) for r in RESOURCES) + "</calls>\n", encoding="ascii")
calls = canonical.ni_calls(export)
print([c["resource"] for c in calls])
print([(r, c["resource"] == r) for r, c in zip(RESOURCES, calls)])
shutil.rmtree(scratch)
```

Output:

```
['COM5', 'ASRL3::INSTR', None, None]
[('COM5', True), ('ASRL3::INSTR', True), ('GPIB0::1::INSTR', False), ('TCPIP0::host::INSTR', False)]
```

### I-001a: the source list in the live registry

Row: [SYS-REQ-001](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-001). Ran on the workstation; exit code 0.

```
$ bash ../inspect/i-001a.sh
```

`i-001a.sh`:

```bash
# SYS-REQ-001: the constellation's source list, read from the live registry (PostgreSQL 19 on the workstation, port 55432)
# in a read-only session. Each source is shown by the last part of its canonical remote.
export PGPASSFILE=~/.config/rsr-registry-local/pgpass PGOPTIONS="-c default_transaction_read_only=on"
psql -X -h localhost -p 55432 -U postgres -d registry_local -At \
  -c "SHOW transaction_read_only" \
  -c "SELECT to_char(now() AT TIME ZONE 'Europe/Amsterdam', 'YYYY-MM-DD HH24:MI') || ' Amsterdam'" \
  -c "SELECT count(*) || ' sources' FROM registry_v1.sources" \
  -c "SELECT regexp_replace(canonical_remote, '^.*/|\.wiki\.git$|\.git$', '', 'g') AS source FROM registry_v1.sources ORDER BY 1"
echo "exit $?"
```

Output:

```
on
2026-12-04 14:51 Amsterdam
8 sources
labview-benchmark-actor
lbabus
mprr
projectbuddy
repo-standards-review
repo-standards-review-consumer-kit
synthetic-smoke-only
vi-history-suite
exit 0
```

### I-001b: the SyRS Members table against the site member list

Row: [SYS-REQ-001](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-001). Ran on the workstation; exit code 0.

```
$ PYTHONPATH=. python3 -B ../inspect/i-001b.py
```

`i-001b.py`:

```python
"""SYS-REQ-001: the SyRS Members table (syrs.md lines 43-50 at 9c772d6) against ecosystem-site's members.json at de1f62d."""
import json
import re
import subprocess
import urllib.request

SITE = ("https://raw.githubusercontent.com/svelderrainruiz/ecosystem-site/"
        "de1f62d411d7abba89dbbe10c5780267c2fdbbc0/src/data/members.json")

lines = subprocess.run(["git", "show", "9c772d6:docs/installer-spec/syrs.md"], capture_output=True, text=True,
                       check=True).stdout.splitlines()[42:50]
syrs = {}
for line in lines:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    syrs[re.sub(r"\s*\(.*\)$", "", cells[0])] = cells[1]
with urllib.request.urlopen(SITE) as response:
    site = {m["id"]: m["visibility"] for m in json.load(response)}
print(f"SyRS: {len(syrs)}")
print(f"site: {len(site)} -> " + "; ".join(f"{k} {v}" for k, v in site.items()))
differences = sorted(set(syrs.items()) ^ set(site.items()))
print(f"differences: {len(differences)}", *differences)
```

Output:

```
SyRS: 8
site: 8 -> repo-standards-review private; projectbuddy public; labview-benchmark-actor public; vi-history-suite public; mprr private; lbabus public; repo-standards-review-consumer-kit public; ecosystem public
differences: 0
```

### I-002: the site check on a private member with another field

Row: [SYS-REQ-002](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-002). Ran on the laptop; exit code exit 0.

```
$ pwsh -NoProfile -File .\i-002.ps1
```

`i-002.ps1`:

```powershell
# SYS-REQ-002: ecosystem-site's check on a private member's fields, at de1f62d, without credentials.
# Builds once unmutated, then adds one field at a time to a private member and runs the check on that build.
# Runs on the laptop (Windows) from the folder that holds this script.
$ErrorActionPreference = 'Stop'
$site = Join-Path $PSScriptRoot 'i-002-site'
Remove-Item Env:GH_TOKEN, Env:GITHUB_TOKEN -ErrorAction SilentlyContinue
$env:GIT_CONFIG_GLOBAL = 'NUL'; $env:GIT_CONFIG_NOSYSTEM = '1'; $env:GCM_INTERACTIVE = 'never'
if (Test-Path $site) { Remove-Item -Recurse -Force $site }
git -c core.autocrlf=false -c credential.helper= clone -q https://github.com/svelderrainruiz/ecosystem-site.git $site
Push-Location $site
try {
    git -c core.autocrlf=false checkout -q de1f62d411d7abba89dbbe10c5780267c2fdbbc0
    npm ci --ignore-scripts --no-audit --no-fund --loglevel=error | Out-Null
    Write-Output '$ npm run build            # unmutated, de1f62d'
    npm run --silent build 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match '^check-site|^  ' }
    Write-Output "EXIT $LASTEXITCODE"
    $mutations = @(
        @('src/data/members.json', 'mprr', 'remote', 'https://example.invalid/mprr'),
        @('src/data/members.json', 'repo-standards-review', 'revision', '0000000'),
        @('src/data/status.json', 'mprr', 'ref', 'develop'))
    foreach ($m in $mutations) {
        $file, $id, $key, $value = $m
        $add = 'import json,sys; f,i,k,v=sys.argv[1:]; d=json.load(open(f,encoding="utf-8")); rows=d if isinstance(d,list) else d["members"]; ' +
               '[r.__setitem__(k,v) for r in rows if r["id"]==i]; open(f,"w",encoding="utf-8",newline="\n").write(json.dumps(d,indent=2)+"\n")'
        python -B -c $add $file $id $key $value
        Write-Output "`$ npm run check            # ${file}: $id + `"$key`": `"$value`""
        npm run --silent check 2>&1 | ForEach-Object { "$_" }
        Write-Output "EXIT $LASTEXITCODE"
        git checkout -q -- $file
    }
} finally {
    Pop-Location
}
Remove-Item -Recurse -Force $site
```

Output:

```
$ npm run build            # unmutated, de1f62d
check-site: 15 pages, links and anchors resolve, no leaks found
EXIT 0
$ npm run check            # src/data/members.json: mprr + "remote": "https://example.invalid/mprr"
check-site: 1 finding(s)
  src/data/members.json: private member mprr carries remote
EXIT 1
$ npm run check            # src/data/members.json: repo-standards-review + "revision": "0000000"
check-site: 1 finding(s)
  src/data/members.json: private member repo-standards-review carries revision
EXIT 1
$ npm run check            # src/data/status.json: mprr + "ref": "develop"
check-site: 1 finding(s)
  src/data/status.json: private member mprr carries ref
EXIT 1
```

### I-009: the wiki has no system requirement page

Row: [SYS-REQ-009](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-009). Ran on the workstation; exit code 0.

```
$ bash ../inspect/i-009.sh
```

`i-009.sh`:

```bash
# SYS-REQ-009: the ecosystem wiki at 56b9906 has no system-requirements/ page; the SyRS has 66 SYS-REQ rows.
set -eu
wiki=../i-009-wiki
rm -rf "$wiki"
git -c credential.helper= clone -q https://github.com/svelderrainruiz/ecosystem.wiki.git "$wiki"
git -C "$wiki" checkout -q 56b9906da641afb40c10df5705c9042ce648706e
git -C "$wiki" ls-tree -r --name-only HEAD | awk -F/ '{print (NF > 1 ? $1 "/" : "(top level)")}' | sort | uniq -c
echo "system-requirements entries: $(git -C "$wiki" ls-tree -r --name-only HEAD -- system-requirements | wc -l)"
echo "SYS-REQ rows in syrs.md@9c772d6: $(git show 9c772d6:docs/installer-spec/syrs.md | grep -c '^| SYS-REQ-[0-9]* |')"
rm -rf "$wiki"
```

Output:

```
    102 software-requirements/
     58 tests/
     16 (top level)
system-requirements entries: 0
SYS-REQ rows in syrs.md@9c772d6: 66
```

### I-022: an anonymous sync and a build compared with the published site

Row: [SYS-REQ-022](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-022). Ran on the laptop; exit code exit 0.

```
$ pwsh -NoProfile -File .\i-022.ps1
```

`i-022.ps1`:

```powershell
# SYS-REQ-022: an anonymous sync and a build without credentials at ecosystem-site de1f62d, compared with the published site.
# Runs on the laptop (Windows) from the folder that holds i-022-compare.py and i-022-pdf.mjs.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$site = Join-Path $here 'i-022-site'
Remove-Item Env:GH_TOKEN, Env:GITHUB_TOKEN -ErrorAction SilentlyContinue
$env:GIT_CONFIG_GLOBAL = 'NUL'; $env:GIT_CONFIG_NOSYSTEM = '1'; $env:GCM_INTERACTIVE = 'never'
if (Test-Path $site) { Remove-Item -Recurse -Force $site }
git -c core.autocrlf=false -c credential.helper= clone -q https://github.com/svelderrainruiz/ecosystem-site.git $site
Push-Location $site
try {
    git -c core.autocrlf=false checkout -q de1f62d411d7abba89dbbe10c5780267c2fdbbc0
    npm ci --ignore-scripts --no-audit --no-fund --loglevel=error | Out-Null
    Write-Output '$ npm run sync     (no credentials)'
    npm run --silent sync
    Write-Output "EXIT $LASTEXITCODE"
    git checkout -q -- .
    git clean -qfd
    Write-Output '$ npm run build    (no credentials, de1f62d)'
    npm run --silent build 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match 'render-briefing-pdf|check-site' }
    Write-Output "EXIT $LASTEXITCODE"
    Write-Output '> compare dist/ with the published site (SHA-256 per file)'
    python -B (Join-Path $here 'i-022-compare.py')
    Copy-Item (Join-Path $here 'i-022-pdf.mjs') .
    node i-022-pdf.mjs
} finally {
    Pop-Location
}
Remove-Item -Recurse -Force $site
```

`i-022-compare.py`:

```python
"""SYS-REQ-022: each file of a local `dist/` against the published site, by SHA-256. Run in the ecosystem-site checkout after
`npm run build`."""
import hashlib
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://svelderrainruiz.github.io/ecosystem-site/"
dist = Path("dist")


def published(rel):
    try:
        with urllib.request.urlopen(SITE + rel) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}".encode()


files = sorted(p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_file())
outside = [f for f in files if not f.startswith("pagefind/")]
inside = [f for f in files if f.startswith("pagefind/")]
same = lambda rel: hashlib.sha256((dist / rel).read_bytes()).digest() == hashlib.sha256(published(rel)).digest()
differ = [f for f in outside if not same(f)]
print(f"files compared (excluding pagefind/): {len(outside)}; identical: {len(outside) - len(differ)}")
for f in differ:
    print(f"/{f}")
print(f"HTML pages: {sum(f.endswith('.html') for f in outside)}, of them identical: "
      f"{sum(f.endswith('.html') and f not in differ for f in outside)}")
print(f"pagefind files: {len(inside)} identical: {sum(map(same, inside))}")
Path("briefing-published.pdf").write_bytes(published("briefing/briefing.pdf"))
```

`i-022-pdf.mjs`:

```javascript
// SYS-REQ-022: the local and the published briefing.pdf, by producer, page count and whole-document character multiset.
import { readFileSync } from 'node:fs';
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs';

async function read(path) {
  const pdf = await getDocument({ data: new Uint8Array(readFileSync(path)), verbosity: 0 }).promise;
  const { info } = await pdf.getMetadata();
  let text = '';
  for (let n = 1; n <= pdf.numPages; n++) {
    const page = await pdf.getPage(n);
    text += (await page.getTextContent()).items.map((item) => item.str).join('');
  }
  const chars = [...text.replace(/\s/g, '')].sort().join('');
  return { producer: info.Producer, created: info.CreationDate, pages: pdf.numPages, chars };
}

const local = await read('dist/briefing/briefing.pdf');
const site = await read('briefing-published.pdf');
for (const [name, d] of [['local', local], ['published', site]]) {
  console.log(`${name}: producer ${d.producer}, ${d.pages} pages, CreationDate ${d.created}, ${d.chars.length} characters`);
}
console.log(`briefing.pdf: whole-document character multiset identical: ${local.chars === site.chars} ${local.chars.length} ${site.chars.length}`);
```

Output:

```
$ npm run sync     (no credentials)
results/north-star-business-case.md <- projectbuddy/North-Star-Business-Case.md@bb6a661
members/rsr-summary.md <- projectbuddy/RSR-Summary.md@bb6a661
members/mprr-summary.md <- projectbuddy/mprr-Summary.md@bb6a661
members/labview-benchmark-actor.md <- lba/Home.md@dbbf043
members/vi-history-suite.md <- vihs/Home.md@2b237e0
members/lbabus.md <- lbabus/Home.md@bc555c3
members/repo-standards-review-consumer-kit.md <- kit/Home.md@a7df0a0
members/ecosystem.md <- ecosystem/Home.md@4a3a45d
EXIT 0
$ npm run build    (no credentials, de1f62d)
render-briefing-pdf: wrote dist\briefing\briefing.pdf
check-site: 15 pages, links and anchors resolve, no leaks found
EXIT 0
> compare dist/ with the published site (SHA-256 per file)
files compared (excluding pagefind/): 91; identical: 90
/briefing/briefing.pdf
HTML pages: 15, of them identical: 15
pagefind files: 28 identical: 19
local: producer Skia/PDF m149, 10 pages, CreationDate D:20261204135305+00'00', 6127 characters
published: producer Skia/PDF m149, 10 pages, CreationDate D:20261204123005+00'00', 6127 characters
briefing.pdf: whole-document character multiset identical: true 6127 6127
```

### I-024: the pull requests that say sync in their title

Row: [SYS-REQ-024](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-024). Ran on the workstation; exit code 0.

```
$ bash ../inspect/i-024.sh
```

`i-024.sh`:

```bash
# SYS-REQ-024: which ecosystem-site pull requests say "sync" in their title, and whether their bodies name
# `npm run status` and `status.json`.
set -eu
rows=$(gh pr list -R svelderrainruiz/ecosystem-site --state all --limit 100 --json number,title,body \
  --jq '.[] | "\(.number) sync-in-title=\(.title|test("sync";"i")) npm-run-status=\(.body|contains("npm run status")) status.json=\(.body|contains("status.json"))"')
echo "$rows" | grep 'sync-in-title=true' || true
echo "pull requests: $(echo "$rows" | wc -l); sync-in-title=false: $(echo "$rows" | grep -c 'sync-in-title=false')"
```

Output:

```
14 sync-in-title=true npm-run-status=false status.json=false
pull requests: 28; sync-in-title=false: 27
```

### I-026a: the planning, install and persona records on GitHub

Rows: [SYS-REQ-026](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-026), [SYS-REQ-029](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-029), [SYS-REQ-040](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-040). Ran on the laptop on 2026-12-05, `gh` signed in as the owner; each command exited 0. The commands are listed with their output.

Output:

```
$ gh issue view 482 -R svelderrainruiz/ecosystem-control --json state,createdAt,updatedAt,comments --jq '"\(.state) created \(.createdAt) updated \(.updatedAt) comments \(.comments | length)"'
OPEN created 2026-12-01T12:13:55Z updated 2026-12-01T12:13:55Z comments 0
$ gh issue view 482 -R svelderrainruiz/ecosystem-control --json body --jq '.body | test("Blocked by:\\*\\* installer delivery")'
true
$ gh issue view 38 -R svelderrainruiz/ecosystem --json createdAt --jq .createdAt
2026-12-04T12:47:13Z
$ gh issue view 341 -R svelderrainruiz/ecosystem-control --json title,state,updatedAt --jq '"\(.title) | \(.state) | updated \(.updatedAt)"'
Demonstrate that the Ecosystem installer delivers a working runner on Windows | OPEN | updated 2026-11-25T18:36:09Z
$ gh release list -R svelderrainruiz/ecosystem --limit 50 --json tagName --jq '[.[].tagName | select(test("^v[0-9]"))] | length'
0
$ gh search issues --owner svelderrainruiz "bake-off" --json repository,number --jq '.[] | "\(.repository.nameWithOwner)#\(.number)"'
svelderrainruiz/ecosystem-control#482
svelderrainruiz/ecosystem#38
svelderrainruiz/ecosystem-control#42
svelderrainruiz/ecosystem-control#480
svelderrainruiz/ecosystem-control#22
svelderrainruiz/ecosystem-control#506
svelderrainruiz/labview-benchmark-actor#150
$ gh pr view 49 -R svelderrainruiz/ecosystem-ops --json title,mergedAt,mergeCommit --jq '"\(.title) | merged \(.mergedAt) | \(.mergeCommit.oid)"'
Record grant G22 (personas only if they augment the first one) | merged 2026-12-01T12:13:11Z | 4e51a65b63218024e8c8d2f5f553644a4521905e
$ gh issue view 498 -R svelderrainruiz/ecosystem-control --json title,createdAt,body --jq '"\(.title) | created \(.createdAt) | names a capability of SYS-REQ-033 to 039: \(.body | test("frame-extract|hash-verify|hit-correlate|ui-state|ocr|frame-diff|chart-read|augment"; "i"))"'
Concentrator v0.1.2: install the sandbox VS Code + benchmark actor persona entry | created 2026-12-01T16:10:35Z | names a capability of SYS-REQ-033 to 039: false
$ gh issue view 24 -R svelderrainruiz/ecosystem --json title,createdAt,body --jq '"\(.title) | created \(.createdAt) | names a capability of SYS-REQ-033 to 039: \(.body | test("frame-extract|hash-verify|hit-correlate|ui-state|ocr|frame-diff|chart-read|augment"; "i"))"'
Persona: read the canonical run-a79502ec capture through a derived, read-only folder | created 2026-12-04T07:02:44Z | names a capability of SYS-REQ-033 to 039: false
```

### I-027a: the workstation inventory

Rows: [SYS-REQ-027](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-027), [SYS-REQ-028](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-028), [SYS-REQ-030](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-030), [SYS-REQ-031](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-031), [SYS-REQ-035](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-035), [SYS-REQ-042](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-042), [SYS-REQ-044](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-044). Ran on the workstation on 2026-12-05, piped over SSH from the laptop and removed afterwards; exit code 0. `r` prints each command after `$ `, then its output with the home folder shortened to `~` and the user name of the data disk's mount replaced with `<redacted>`.

```
$ bash ~/.cache/i-027a.sh
```

`i-027a.sh`:

```bash
# SYS-REQ-026 to 045, batch 5: the workstation inventory. Read-only: systemctl, journalctl, ss, ollama, curl GET, find.
# The home folder is shortened to ~ and the user name of the data mount replaced with <redacted>.
r() { echo "\$ $*"; eval "$*" 2>&1 | sed -E "s#$HOME#~#g; s#/run/media/[^/]+/#/run/media/<redacted>/#g"; }
date -u +%FT%TZ
r 'systemctl list-units --all --no-pager --legend=no "open-webui*" "owui-*" "ollama*" "*doc-sync*"'
r 'systemctl list-unit-files --no-pager --legend=no "*doc-sync*" | wc -l'
r 'systemctl --user list-unit-files --no-pager --legend=no "*doc-sync*" | wc -l'
r 'find /etc/systemd /opt /usr/local/bin ~/.config/systemd ~/.local/bin -iname "*doc-sync*" 2>/dev/null | wc -l'
r 'crontab -l 2>/dev/null | grep -ci doc-sync'
r 'systemctl list-timers --all --no-pager --legend=no "owui-*"'
r 'systemctl cat owui-healthcheck.timer --no-pager | grep -E "^On|^Persistent"'
r 'systemctl cat owui-healthcheck.service --no-pager | grep -E "^ExecStart"'
r 'journalctl -u owui-healthcheck.service --no-pager -n 6 -o short-iso | grep "healthcheck:" | cut -d" " -f1,4-'
r 'systemctl show open-webui.service -p ActiveState -p SubState --no-pager'
r 'grep -oE "^OLLAMA_BASE_URL=[^ ]*" /run/media/*/Data1/open-webui-0134/open-webui.env'
r 'curl -s -m 5 http://10.211.0.1:8080/api/version; echo'
r 'curl -s -m 5 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/api/version'
r 'ss -ltnH "( sport = :11435 or sport = :11436 or sport = :11437 or sport = :11434 )" | awk "{print \$4}" | sort -u'
r 'systemctl is-active ollama.service'
r 'OLLAMA_HOST=127.0.0.1:11435 ollama list'
r 'for m in qwen2.5vl:3b gemma4:e4b; do echo "$m: $(OLLAMA_HOST=127.0.0.1:11435 ollama show $m | sed -n "/Capabilities/,/^$/p" | tail -n +2 | xargs)"; done'
r 'python3 --version; python3 -c "import importlib.util as u; print(\"nptdms importable:\", u.find_spec(\"nptdms\") is not None)"'
r 'for r in ~ /run/media/*/Data1; do find "$r" -maxdepth 7 \( -name "northstar*.tdms" -o -iname "*bake*off*" -o -iname "*bakeoff*" -o -iname "*test-set*" -o -iname "*label*.json*" \) -not -path "*/node_modules/*" 2>/dev/null; done | sed -E "s#.*/\.copilot/session-state/.*#(a file of a Copilot session-state folder)#; s#.*/##" | sort | uniq -c'
r 'cd ~/lba-200/test/fixtures/tdms/wei05-golden && git -C ~/lba-200 rev-parse HEAD && find . -type f | sort | xargs sha256sum | cut -c1-12,65-'
r 'sed -n 1,6p ~/.local/state/ecosystem-control/kpi-report.txt'
r 'cd ~/svelderrainruiz/projectbuddy && git rev-parse HEAD && python3 -c "import json; d = json.load(open(\"tools/north-star-a4/pilot-labels.json\")); print(sorted(d), sorted({k for v in d.values() for x in v for k in x}))"'
```

Output:

```
2026-12-05T01:46:00Z
$ systemctl list-units --all --no-pager --legend=no "open-webui*" "owui-*" "ollama*" "*doc-sync*"
  open-webui.service       loaded active   running Open WebUI (research transport instance, admitted-IP only)
  owui-healthcheck.service loaded inactive dead    Hourly healthcheck for the Open WebUI intelligence-platform personas
  owui-healthcheck.timer   loaded active   waiting Run the Open WebUI healthcheck hourly
$ systemctl list-unit-files --no-pager --legend=no "*doc-sync*" | wc -l
0
$ systemctl --user list-unit-files --no-pager --legend=no "*doc-sync*" | wc -l
0
$ find /etc/systemd /opt /usr/local/bin ~/.config/systemd ~/.local/bin -iname "*doc-sync*" 2>/dev/null | wc -l
0
$ crontab -l 2>/dev/null | grep -ci doc-sync
0
$ systemctl list-timers --all --no-pager --legend=no "owui-*"
Fri 2026-12-04 19:01:14 MST 15min Fri 2026-12-04 18:01:14 MST 44min ago owui-healthcheck.timer owui-healthcheck.service
$ systemctl cat owui-healthcheck.timer --no-pager | grep -E "^On|^Persistent"
OnBootSec=5min
OnUnitActiveSec=1h
Persistent=true
$ systemctl cat owui-healthcheck.service --no-pager | grep -E "^ExecStart"
ExecStart=/usr/bin/python3 /opt/owui-maintenance/owui-healthcheck.py
$ journalctl -u owui-healthcheck.service --no-pager -n 6 -o short-iso | grep "healthcheck:" | cut -d" " -f1,4-
2026-12-04T18:01:48-07:00 healthcheck: wei04-coder ok=True 5.2s
2026-12-04T18:01:48-07:00 healthcheck: wei05-coder ok=True 3.2s
2026-12-04T18:01:48-07:00 healthcheck: wei06-coder ok=True 4.0s
2026-12-04T18:01:48-07:00 healthcheck: alw-judge-helper ok=True 22.0s
$ systemctl show open-webui.service -p ActiveState -p SubState --no-pager
ActiveState=active
SubState=running
$ grep -oE "^OLLAMA_BASE_URL=[^ ]*" /run/media/*/Data1/open-webui-0134/open-webui.env
OLLAMA_BASE_URL=http://127.0.0.1:11435
$ curl -s -m 5 http://10.211.0.1:8080/api/version; echo
{"version":"0.13.4","deployment_id":""}
$ curl -s -m 5 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/api/version
000
$ ss -ltnH "( sport = :11435 or sport = :11436 or sport = :11437 or sport = :11434 )" | awk "{print \$4}" | sort -u
10.211.0.1%enp134s0:11435
127.0.0.1:11435
127.0.0.1:11436
127.0.0.1:11437
$ systemctl is-active ollama.service
inactive
$ OLLAMA_HOST=127.0.0.1:11435 ollama list
NAME                                  ID              SIZE      MODIFIED    
gemma4:e4b                            dc35e8d9c606    6.6 GB    4 days ago     
projectbuddy-cpu:qwen3-14b-t16        566ceaaf00b2    9.3 GB    2 weeks ago    
qwen3:14b                             bdbd181c33f2    9.3 GB    2 weeks ago    
projectbuddy-cpu:qwen3-30b-a3b-t16    66e19a96603f    18 GB     2 weeks ago    
bespoke-minicheck:latest              66607904c165    4.7 GB    2 weeks ago    
qwen3:30b-a3b                         ad815644918f    18 GB     2 weeks ago    
qwen3:8b                              500a1f067a9f    5.2 GB    2 weeks ago    
projectbuddy:0.1-qwen2.5-7b           c9cb1607f6eb    4.7 GB    2 weeks ago    
qwen2.5vl:3b                          fb90415cde1e    3.2 GB    3 weeks ago    
qwen3-vl:4b                           a1b29c246319    3.3 GB    3 weeks ago    
qwen3-vl:2b                           0635d9d857d4    1.9 GB    3 weeks ago    
llama3.1:8b                           46e0c10c039e    4.9 GB    3 weeks ago    
qwen2.5-coder:7b                      dae161e27b0e    4.7 GB    3 weeks ago    
qwen2.5:7b                            845dbda0ea48    4.7 GB    3 weeks ago    
$ for m in qwen2.5vl:3b gemma4:e4b; do echo "$m: $(OLLAMA_HOST=127.0.0.1:11435 ollama show $m | sed -n "/Capabilities/,/^$/p" | tail -n +2 | xargs)"; done
qwen2.5vl:3b: completion vision
gemma4:e4b: completion vision audio tools thinking
$ python3 --version; python3 -c "import importlib.util as u; print(\"nptdms importable:\", u.find_spec(\"nptdms\") is not None)"
Python 3.14.4
nptdms importable: False
$ for r in ~ /run/media/*/Data1; do find "$r" -maxdepth 7 \( -name "northstar*.tdms" -o -iname "*bake*off*" -o -iname "*bakeoff*" -o -iname "*test-set*" -o -iname "*label*.json*" \) -not -path "*/node_modules/*" 2>/dev/null; done | sed -E "s#.*/\.copilot/session-state/.*#(a file of a Copilot session-state folder)#; s#.*/##" | sort | uniq -c
     12 (a file of a Copilot session-state folder)
     15 pilot-labels.json
$ cd ~/lba-200/test/fixtures/tdms/wei05-golden && git -C ~/lba-200 rev-parse HEAD && find . -type f | sort | xargs sha256sum | cut -c1-12,65-
bd919051f724be4de15459a8df29fa80d7abc630
2fc120c2832c  ./golden.json
584f97979cf0  ./input/frame-00001.png
d70ae31eea8b  ./input/frame-00002.png
6d089174832b  ./input/frame-00003.png
ac6e783a4f74  ./input/frame-00004.png
8c60504ded33  ./README.md
eb79d94580ef  ./wei05-series/images-00001.tdms
fdee165eafbe  ./wei05-series/images-00001.tdms_index
$ sed -n 1,6p ~/.local/state/ecosystem-control/kpi-report.txt
kpi report, window 7 days ending 2026-11-30T07:01Z
chores_run: 1008
chores_by_name: burn-alarm=1007, kpi-report=1
agent_calls_avoided: 1008 (includes a lower bound)
share_of_recurring_calls: 0.0343
operator_interrupts: 17
$ cd ~/svelderrainruiz/projectbuddy && git rev-parse HEAD && python3 -c "import json; d = json.load(open(\"tools/north-star-a4/pilot-labels.json\")); print(sorted(d), sorted({k for v in d.values() for x in v for k in x}))"
0611fc21440acf7d3242743eb0502dba6b26cf42
['TEST-109', 'TEST-111', 'TEST-118', 'TEST-119'] ['claim', 'kind', 'label', 'reason']
```

### I-041a: the workstation's Open WebUI personas and Knowledge bases

Rows: [SYS-REQ-027](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-027), [SYS-REQ-028](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-028), [SYS-REQ-041](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-041), [SYS-REQ-042](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-042). Ran on the workstation on 2026-12-05, read from standard input; exit code 0. It sends only GETs, with the token that the hourly healthcheck already reads; the token is never printed. Open WebUI listens only on `10.211.0.1:8080`, not on `127.0.0.1` (I-027a). Each Knowledge base is shown with its name, file count and times and the first 12 hexadecimal digits of one SHA-256 over the sorted SHA-256 values that Open WebUI stores for its files, joined by newlines; no file name is shown, because some Knowledge bases hold documents of private repositories.

```
$ python3 - < i-041a.py
```

`i-041a.py`:

```python
# SYS-REQ-027, 028, 041, 043: the workstation's Open WebUI personas (workspace models) and Knowledge bases.
# Read-only GETs with the token the hourly healthcheck already uses; the token is never printed.
# Per Knowledge base it prints only its name, file count and times, and one SHA-256 over its files' sorted hashes;
# no file name, because some Knowledge bases hold documents of private repositories.
import datetime, hashlib, json, pathlib, urllib.request

BASE = "http://10.211.0.1:8080"
TOKEN = pathlib.Path("/etc/owui-commander.token").read_text(encoding="utf-8").strip()


def get(path):
    request = urllib.request.Request(BASE + path, headers={"Authorization": "Bearer " + TOKEN})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def utc(seconds):
    return datetime.datetime.fromtimestamp(seconds, datetime.UTC).strftime("%Y-%m-%dT%H:%MZ")


print("version", get("/api/version")["version"])
kbs = {k["id"]: k for k in get("/api/v1/knowledge/")["items"]}
models = get("/api/v1/models/list")
print(f"workspace models: {models['total']}")
for m in models["items"]:
    meta = m.get("meta") or {}
    caps = meta.get("capabilities") or {}
    names = [kbs.get(k.get("id"), {}).get("name", k.get("id")) for k in meta.get("knowledge") or []]
    print(f"  {m['id']}: created {utc(m['created_at'])}, base {m['base_model_id']}, vision {caps.get('vision')}, knowledge {names}, params {sorted((m.get('params') or {}).keys())}")
base_ids = sorted(d["id"] for d in get("/api/models")["data"] if "base_model_id" not in (d.get("info") or {}) or not d["info"].get("base_model_id"))
print(f"base models offered: {len(base_ids)}")
print(f"knowledge bases: {len(kbs)}")
for k in kbs.values():
    files = get(f"/api/v1/knowledge/{k['id']}/files")
    hashes = sorted(f.get("hash") or (f.get("meta") or {}).get("file_hash") or "" for f in files["items"])
    aggregate = hashlib.sha256("\n".join(hashes).encode("ascii")).hexdigest()[:12]
    print(f"  {k['name']}: created {utc(k['created_at'])}, updated {utc(k['updated_at'])}, file_count {k['file_count']}, listed {len(files['items'])} of {files['total']}, files without a hash {hashes.count('')}, sha256 of the sorted file hashes {aggregate}")
```

Output:

```
version 0.13.4
workspace models: 4
  alw-judge-helper: created 2026-11-30T17:37Z, base qwen3:8b, vision None, knowledge ['alw-judge-docs'], params ['system']
  wei05-coder: created 2026-11-30T16:02Z, base qwen2.5-coder:7b, vision None, knowledge ['wei05-docs'], params ['system']
  wei06-coder: created 2026-11-30T16:02Z, base qwen2.5-coder:7b, vision None, knowledge ['wei06-docs'], params ['system']
  wei04-coder: created 2026-11-30T16:02Z, base qwen2.5-coder:7b, vision None, knowledge ['wei04-docs'], params ['system']
base models offered: 14
knowledge bases: 4
  alw-judge-docs: created 2026-11-30T17:35Z, updated 2026-11-30T17:35Z, file_count 6, listed 6 of 6, files without a hash 0, sha256 of the sorted file hashes 776bfc218914
  wei06-docs: created 2026-11-30T16:00Z, updated 2026-11-30T16:00Z, file_count 4, listed 4 of 4, files without a hash 0, sha256 of the sorted file hashes 11b469d5aa07
  wei05-docs: created 2026-11-30T16:00Z, updated 2026-11-30T16:00Z, file_count 4, listed 4 of 4, files without a hash 0, sha256 of the sorted file hashes ae6f13595536
  wei04-docs: created 2026-11-30T16:00Z, updated 2026-11-30T16:00Z, file_count 9, listed 9 of 9, files without a hash 0, sha256 of the sorted file hashes 52056685ebb4
```

### I-043a: the healthcheck passes the Knowledge base field

Rows: [SYS-REQ-043](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-043). Ran on the workstation on 2026-12-05, as I-027a; exit code 0.

```
$ bash ~/.cache/i-043a.sh
```

`i-043a.sh`:

```bash
r() { echo "\$ $*"; eval "$*" 2>&1 | sed -E "s#$HOME#~#g; s#/run/media/[^/]+/#/run/media/<redacted>/#g"; }
date -u +%FT%TZ
r 'sha256sum /opt/owui-maintenance/owui-healthcheck.py'
r 'grep -n "\"files\"\|/api/chat/completions" /opt/owui-maintenance/owui-healthcheck.py'
```

Output:

```
2026-12-05T01:57:54Z
$ sha256sum /opt/owui-maintenance/owui-healthcheck.py
66d7fda3765303affc44216426eb5108e0794ae5ef9dd63ad3b7216fadbbb941  /opt/owui-maintenance/owui-healthcheck.py
$ grep -n "\"files\"\|/api/chat/completions" /opt/owui-maintenance/owui-healthcheck.py
29:        "files": [{"type": "collection", "id": persona["kb"]}],
33:        f"{BASE_URL}/api/chat/completions", data=body, method="POST",
```

### I-027b: the laptop inventory

Rows: [SYS-REQ-026](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-026), [SYS-REQ-027](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-027), [SYS-REQ-028](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-028), [SYS-REQ-029](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-029), [SYS-REQ-030](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-030), [SYS-REQ-031](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-031), [SYS-REQ-041](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-041), [SYS-REQ-045](https://github.com/svelderrainruiz/ecosystem/blob/main/docs/installer-spec/syrs-evidence.md#sys-req-045). Ran on the laptop on 2026-12-05 (PowerShell 7.6.10); exit code 0. `Probe` prints each command after `PS> `, then its output with the home folder shortened to `~` and the user and host names replaced with `<redacted>`. File names that match the bake-off, test-set and label patterns, other than `northstar*.tdms`, are counted and not listed, because the laptop holds customer documents; so are the files of `~\owui-experiment` and of the concentrator's canonical folder. The billing section is shown as its level only.

```
PS> pwsh -NoProfile -File i-027b.ps1
```

`i-027b.ps1`:

```powershell
# SYS-REQ-026 to 045, batch 5: the laptop inventory. Read-only; prints names, counts, versions, ports and hashes only.
# The home folder is shortened to ~, and the user and host names are replaced with <redacted>.
function Probe([string]$cmd) {
    "PS> $cmd"
    (Invoke-Expression $cmd 2>&1 | Out-String -Width 200).TrimEnd().Replace($env:USERPROFILE, '~').Replace($env:USERNAME, '<redacted>').Replace($env:COMPUTERNAME, '<redacted>')
}
(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
Probe 'ollama --version'
Probe 'ollama list'
Probe 'foreach ($m in "qwen2.5vl:3b", "gemma4:e4b") { $null = (ollama show $m | Out-String) -match "(?s)Capabilities\s*\r?\n(.*?)\r?\n\s*\r?\n"; "${m}: " + (($Matches[1] -split "\s+" | Where-Object { $_ }) -join " ") }'
Probe 'Get-NetTCPConnection -State Listen -LocalPort 11434, 8080, 3000 -ErrorAction SilentlyContinue | ForEach-Object { "$($_.LocalAddress):$($_.LocalPort) $((Get-Process -Id $_.OwningProcess).ProcessName)" }'
Probe '"open-webui on PATH: " + [bool](Get-Command open-webui -ErrorAction SilentlyContinue); python -B -c "import importlib.util as u; print(''open_webui importable:'', u.find_spec(''open_webui'') is not None)"'
Probe '$u = [uri](Get-Content "$env:LOCALAPPDATA\Ecosystem\concentrator.json" -Raw | ConvertFrom-Json).thirdparty_owui_url; "thirdparty_owui_url: scheme $($u.Scheme), port $($u.Port), loopback $($u.IsLoopback)"'
Probe 'nvidia-smi --query-gpu=name,memory.total --format=csv,noheader'
Probe 'python -B -c "import sys, nptdms, numpy; print(sys.version.split()[0], ''nptdms'', nptdms.__version__, ''numpy'', numpy.__version__)"'
Probe '"EcosystemRunner uninstall key: " + (Test-Path "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\EcosystemRunner")'
Probe '$f = Get-ChildItem $env:USERPROFILE, D:\ -Recurse -Depth 6 -Force -File -ErrorAction SilentlyContinue -Include "northstar*.tdms", "*bakeoff*", "*bake-off*", "*test-set*", "*testset*", "*label*.json*" | Where-Object FullName -NotMatch "\\node_modules\\|\\\.git\\|\\\.copilot\\"; $n = @($f | Where-Object Name -Like "northstar*.tdms"); "northstar*.tdms: $($n.Count) files, largest $(($n | Measure-Object Length -Maximum).Maximum) bytes, outside a wei05-* or lba-* run folder: $(@($n | Where-Object FullName -NotMatch "\\(wei05|lba)-[^\\]+\\").Count)"; $n | ForEach-Object { (Get-FileHash $_.FullName).Hash.Substring(0, 12).ToLower() } | Group-Object -NoElement | ForEach-Object { "  $($_.Count) x sha256 $($_.Name)" }; "other matches (bake-off, test-set, testset or label file names): $(@($f | Where-Object Name -NotLike "northstar*.tdms").Count), not listed"'
Probe '(Get-ChildItem $env:USERPROFILE -Directory -Recurse -Depth 3 -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "knowledge|open-?webui|owui" -and $_.FullName -notmatch "\\node_modules\\|\\\.git\\|\\site-packages\\" }).FullName'
Probe '(Get-ChildItem "$env:USERPROFILE\owui-experiment" -Recurse -File).Count'
Probe 'Get-ChildItem "$env:LOCALAPPDATA\Ecosystem\canonical" -Recurse -File | Group-Object Extension -NoElement | ForEach-Object { "$($_.Count) $($_.Name)" }'
Probe '$s = Get-Content "$env:LOCALAPPDATA\Ecosystem\status\status.json" -Raw | ConvertFrom-Json; "$($s.date) $($s.time) view=$($s.view) version=$($s.version) billing=$($s.sections.billing | ConvertTo-Json -Compress)"'
```

Output:

```
2026-12-05T01:53:19Z
PS> ollama --version
ollama version is 0.40.16
Warning: client version is 0.40.19
PS> ollama list
NAME                           ID              SIZE      MODIFIED    
deepseek-v4.1-flash:cloud      4ac3801a8d7e    -         4 days ago     
gemma4:12b                     6114515d63c1    8.0 GB    6 days ago     
gemma4:e4b                     dc35e8d9c606    6.6 GB    9 days ago     
qwen2.5vl:3b                   fb90415cde1e    3.2 GB    9 days ago     
qwen3:14b                      bdbd181c33f2    9.3 GB    2 weeks ago    
qwen3:8b                       500a1f067a9f    5.2 GB    2 weeks ago    
bespoke-minicheck:latest       66607904c165    4.7 GB    2 weeks ago    
projectbuddy:0.1-qwen2.5-7b    c8b2b3b117a6    4.7 GB    2 weeks ago    
qwen2.5-coder:7b               dae161e27b0e    4.7 GB    2 weeks ago    
qwen2.5:7b                     845dbda0ea48    4.7 GB    2 weeks ago    
llama3.1:8b                    46e0c10c039e    4.9 GB    2 weeks ago
PS> foreach ($m in "qwen2.5vl:3b", "gemma4:e4b") { $null = (ollama show $m | Out-String) -match "(?s)Capabilities\s*\r?\n(.*?)\r?\n\s*\r?\n"; "${m}: " + (($Matches[1] -split "\s+" | Where-Object { $_ }) -join " ") }
qwen2.5vl:3b: completion vision
gemma4:e4b: completion vision audio tools thinking levels false, true default true
PS> Get-NetTCPConnection -State Listen -LocalPort 11434, 8080, 3000 -ErrorAction SilentlyContinue | ForEach-Object { "$($_.LocalAddress):$($_.LocalPort) $((Get-Process -Id $_.OwningProcess).ProcessName)" }
127.0.0.1:11434 ollama
PS> "open-webui on PATH: " + [bool](Get-Command open-webui -ErrorAction SilentlyContinue); python -B -c "import importlib.util as u; print('open_webui importable:', u.find_spec('open_webui') is not None)"
open-webui on PATH: False
open_webui importable: False
PS> $u = [uri](Get-Content "$env:LOCALAPPDATA\Ecosystem\concentrator.json" -Raw | ConvertFrom-Json).thirdparty_owui_url; "thirdparty_owui_url: scheme $($u.Scheme), port $($u.Port), loopback $($u.IsLoopback)"
thirdparty_owui_url: scheme https, port 443, loopback False
PS> nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
NVIDIA RTX PRO 1000 Blackwell Generation Laptop GPU, 8151 MiB
PS> python -B -c "import sys, nptdms, numpy; print(sys.version.split()[0], 'nptdms', nptdms.__version__, 'numpy', numpy.__version__)"
3.14.4 nptdms 1.14.0 numpy 2.5.5
PS> "EcosystemRunner uninstall key: " + (Test-Path "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\EcosystemRunner")
EcosystemRunner uninstall key: False
PS> $f = Get-ChildItem $env:USERPROFILE, D:\ -Recurse -Depth 6 -Force -File -ErrorAction SilentlyContinue -Include "northstar*.tdms", "*bakeoff*", "*bake-off*", "*test-set*", "*testset*", "*label*.json*" | Where-Object FullName -NotMatch "\\node_modules\\|\\\.git\\|\\\.copilot\\"; $n = @($f | Where-Object Name -Like "northstar*.tdms"); "northstar*.tdms: $($n.Count) files, largest $(($n | Measure-Object Length -Maximum).Maximum) bytes, outside a wei05-* or lba-* run folder: $(@($n | Where-Object FullName -NotMatch "\\(wei05|lba)-[^\\]+\\").Count)"; $n | ForEach-Object { (Get-FileHash $_.FullName).Hash.Substring(0, 12).ToLower() } | Group-Object -NoElement | ForEach-Object { "  $($_.Count) x sha256 $($_.Name)" }; "other matches (bake-off, test-set, testset or label file names): $(@($f | Where-Object Name -NotLike "northstar*.tdms").Count), not listed"
northstar*.tdms: 32 files, largest 5833 bytes, outside a wei05-* or lba-* run folder: 0
  19 x sha256 223bf788e1e7
  4 x sha256 5a0d8851ea8f
  2 x sha256 6b9a1e257844
  4 x sha256 d3f7058f16b6
  1 x sha256 e44fe8ee1be9
  2 x sha256 f035bc3076a3
other matches (bake-off, test-set, testset or label file names): 4, not listed
PS> (Get-ChildItem $env:USERPROFILE -Directory -Recurse -Depth 3 -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "knowledge|open-?webui|owui" -and $_.FullName -notmatch "\\node_modules\\|\\\.git\\|\\site-packages\\" }).FullName
~\owui-experiment
PS> (Get-ChildItem "$env:USERPROFILE\owui-experiment" -Recurse -File).Count
31
PS> Get-ChildItem "$env:LOCALAPPDATA\Ecosystem\canonical" -Recurse -File | Group-Object Extension -NoElement | ForEach-Object { "$($_.Count) $($_.Name)" }
3 .json
3 .jsonl
1 .txt
PS> $s = Get-Content "$env:LOCALAPPDATA\Ecosystem\status\status.json" -Raw | ConvertFrom-Json; "$($s.date) $($s.time) view=$($s.view) version=$($s.version) billing=$($s.sections.billing | ConvertTo-Json -Compress)"
2026-12-04 14:11:46 view=public version=0.3.0 billing={"state":"over"}
```
