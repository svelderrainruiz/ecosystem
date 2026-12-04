# Ecosystem: system requirements verification evidence

This page records the evidence for batch 1 of [ecosystem#33](https://github.com/svelderrainruiz/ecosystem/issues/33): 23 rows of the [SyRS](./syrs.md) (SYS-REQ-004, 005, 020, 021, 046, 047, 048 and 051 to 066), checked against commit `9c772d6` (`9c772d672bbe5eb9a68ffc726dbbc6eb78130ab6`) on 2026-12-04. Each row's fit criterion is split into its conditions, in the criterion's own words. A condition counts as shown only by a test that asserts it (file, class, method and the asserting line at `9c772d6`), by a one-command inspection with its exact output, or by the CI run on `9c772d6`. As #33 requires, a row becomes `Verified` only when every condition has evidence, `Partial` when some do (the missing conditions are listed under "Not shown"), and a row whose check fails stays `specified`. A demonstration (D) counts only when it is recorded on GitHub; it is linked where it is used. Test paths are relative to `tests/`.

## Runs

All runs use CPython 3.14.4.

| Where | Command | Result lines |
|-------|---------|--------------|
| The workstation, a clone at `9c772d6` | `python3 -m unittest discover -s tests -t . -v` | `Ran 1785 tests in 102.619s`, `OK` (no skip: `makensis` v3.10-2 and `pwsh` 7.6.1 are present) |
| The workstation, same clone | `python3 -m unittest tests.test_loop tests.test_loop_writer_verifier tests.test_quote_check -v` | `Ran 25 tests in 0.006s`, `OK` |
| CI run [47314029684](https://github.com/svelderrainruiz/ecosystem/actions/runs/47314029684) on `9c772d6`, job `unit tests` | the workflow's test step | `Successfully set up CPython (3.14.4)`; `Ran 1785 tests in 185.858s`, `OK (skipped=19)`; the 19 skips are installer `makensis` tests; `makensis -WX concentrator.nsi` succeeded (CI installs `nsis` 3.09 from apt) |
| CI run [47310725675](https://github.com/svelderrainruiz/ecosystem/actions/runs/47310725675), job `partner files`, on the head of [#29](https://github.com/svelderrainruiz/ecosystem/pull/29) (`b928f2b2`, the tree of `9c772d6`) | the workflow's partner check | `Successfully set up CPython (3.14.4)`; the step "The interpreter is the pinned patch version" succeeded |

The inspections marked "the workstation" ran in the clone at `9c772d6` as `PYTHONPATH=. python3 -B <script>`; each one calls the named function with the inputs shown and prints the result.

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
| A claim with an empty quote is rejected. | `test_quote_check.py::TestCheckQuote::test_empty_quote_blank_string` (97), `test_empty_quote_whitespace_only` (100). In the loop, by inspection on the workstation (`verify.loop.run_verification_loop` with the writer, quote check and model patched): `empty_quote accepted: 0 rejected: ['empty_quote']`. |
| A claim with a verifier answer of `contradicts` is rejected. | `test_loop_writer_verifier.py::TestVerifyClaim::test_contradicts_case_and_whitespace_insensitive` (77); `test_loop.py::TestRunVerificationLoop::test_some_claims_still_rejected_after_feedback_round` (88–89: rejected, reason `verifier_contradicts`). |
| A claim with a verifier answer of `insufficient` is rejected. | Same inspection: `insufficient accepted: 0 rejected: ['verifier_insufficient']`. |
| A claim with an unparseable verifier reply is rejected. | `test_loop_writer_verifier.py::TestVerifyClaim::test_unexpected_answer_falls_back_to_insufficient` (82), `test_empty_answer_falls_back_to_insufficient` (87); same inspection: `unparseable accepted: 0 rejected: ['verifier_insufficient']`. |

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
| Never a drive root, profile, `Program Files`, Windows or TEMP folder, nor a folder that holds the concentrator's data. | `test_concentrator_persona.py::TestWsb` (271–274). Inspection on the workstation of `mappable` with `USERPROFILE=/x/home`, `LOCALAPPDATA=/x/home/local`, `ProgramFiles=/x/pf`, `ProgramFiles(x86)=/x/pf86`, `SystemRoot=/x/win`, `TEMP`/`TMP=/x/tmp`, data `/x/home/local/Ecosystem`: `False` for `/`, `/x/home`, `/x`, `/x/pf`, `/x/pf86`, `/x/win`, `/x/tmp`, `/x/home/local`, `/x/home/local/Ecosystem`; `True` for `/x/pf/Microsoft VS Code`, `/x/home/local/Programs/Microsoft VS Code`, `/x/nodejs`. |

Not shown: D, the Workstation entry opened on the laptop from this build. A recorded run that opens the entry and shows the session's settings would show it.

## SYS-REQ-052

Verdict: **Partial**.

| Condition | Evidence |
|-----------|----------|
| After a `shortcuts` run, the entry opens the configured `thirdparty_owui_url`. | `test_concentrator_surfaces.py::TestShortcuts` (394: `Laptop Open WebUI.url` holds the configured URL). |
| After an install, the same. | `test_concentrator_surfaces.py::TestNsis` (494: the installer runs `shortcuts`). |
| When the URL is removed from the configuration, the next run removes the entry. | `test_concentrator_surfaces.py::TestShortcuts` (422–429). |

Not shown: D, an install on the laptop from this build that leaves the entry at the configured URL.

## SYS-REQ-053

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| Each of the six sections, and each value inside a section, is `ok` or `unknown`. | `test_concentrator.py::TestCollectAll::test_a_crash_and_a_hang_become_unknown_and_never_stop_the_run` (479: the six collectors; 482: each state `ok` or `unknown`). |
| … with a one-line reason. | `test_concentrator.py::TestCollectAll::test_every_unknown_carries_a_reason` (553: no bare `unknown`). One line, by inspection on the workstation: `collectors.unknown("line one\nline two\r\n  line three")` prints `{"state": "unknown", "reason": "line one line two line three"}`. |
| A collector that fails or exceeds its timeout makes only its own section `unknown`. | `test_concentrator.py::TestCollectAll` (480–482: a crash and a hang; 499–500: a late collector is `unknown`, another stays `ok`). |
| Times are the laptop's local time, without `Z` or `UTC`. | `test_concentrator.py::TestCollectAll::test_times_are_local_hh_mm_ss_without_z_or_utc` (560–565); `TestMembers` (143–144). |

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

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The workstation command runs only `systemctl is-active`, `systemctl list-units`, one loopback GET and `df`, and never restarts a service or connects to PostgreSQL. | `test_concentrator.py::TestWorkstation::test_the_remote_command_only_reads` (314–319). Inspection on the workstation: `collectors.remote_script("open-webui.service", 11434)` prints `echo @@owui; systemctl is-active open-webui.service; echo @@pg; systemctl list-units --type=service --all --no-legend --plain 'postgresql*'; echo @@ollama; curl -s --max-time 5 http://127.0.0.1:11434/api/version \|\| echo curl exit $?; echo; echo @@df; df -h /`. |
| The status files are written only beside the local configuration. | `test_concentrator.py::TestConfig::test_paths_are_absolute_and_follow_localappdata_and_the_override` (101–102); `TestCli::test_status_json_writes_both_files` (904–907). |
| The committed example configuration holds no host name, address, user name or local path. | `test_concentrator.py::TestConfig::test_example_config_has_every_key_and_no_real_host` (125–132); `concentrator.example.json` holds only placeholders (`workstation`, `*.example`, `example-owner`, `example-user`). |

## SYS-REQ-057

Verdict: **fails; stays `specified`**.

| Condition | Evidence |
|-----------|----------|
| The installer requests user level only; its full choice, the default, installs into `%LOCALAPPDATA%\Programs\EcosystemConcentrator`. | `test_concentrator_surfaces.py::TestNsis` (488–490: user level, `InstallDir`, no `HKLM`). |
| It registers its uninstaller under `HKCU`. | `concentrator/concentrator.nsi` lines 98–105 `WriteRegStr HKCU "${UNINST_KEY}"` (line 16); `TestNsis` (496: `DeleteRegKey HKCU`). No test asserts the `WriteRegStr HKCU` lines. |
| Its uninstaller stops the server the installation started. | `TestNsis` (497–501, 503–508). |
| … and leaves only the configuration file. | **Fails.** `test_concentrator_surfaces.py` line 455 asserts that `["concentrator.json", "secrets"]` remain and line 456 that the persona's SSH key stays, as SYS-REQ-058 requires. The two rows conflict. |
| A newer version installed over an older one stops the older server and replaces every file. | `TestNsis` (503–508: the server stops before files change; `RMDir` before reinstall). |
| `python -m concentrator.kit verify` passes for the released kit. | `TestKit` (559–565). On the workstation, the `concentrator-v0.3.0` assets `concentrator-installer.exe` and `SHA256SUMS` in a folder named `9c772d672bbe`: `python3 -m concentrator.kit verify ../9c772d672bbe` prints `OK`, exit 0. |

Not shown either: D, a silent install and uninstall on the laptop. The offline Windows Sandbox run in [#30](https://github.com/svelderrainruiz/ecosystem/issues/30) left only `concentrator.json`, but it is not the laptop. CI builds with `nsis` 3.09 from apt, not the 3.10 that `installer/pins.json` pins.

## SYS-REQ-058

Verdict: **Partial**.

| Condition | Evidence |
|-----------|----------|
| The entry attaches to the sandbox it started (exchange heartbeat) or starts one. | `test_concentrator_persona.py::TestPersonaRun` (372–394: starts one; 502–514: reuses on heartbeat). |
| It runs the bridge self-test and the prompt "Show the benchmark series" with the configured model (default `qwen3:8b`). | `TestPersonaRun` (372–394: self-test and the model); default at 580. Prompt by inspection: `concentrator/persona.py` line 48 `PROMPT = 'Show the benchmark series'`. |
| It compares the viewer's `seriesHash` with a direct `get_benchmark_series` call, and prints the sandbox IP, both receipts, the match line and `PASS` or `FAIL`. | `TestPersonaRun` (372–394: IP, receipts, match line, `PASS`; 396–400: `FAIL`). |
| A sandbox it did not start makes it fail within 90 s. | `TestPersonaRun` (494–500). |
| It creates the per-user SSH key only when it is missing. | `test_concentrator_persona.py` (276–284). |
| The uninstaller keeps that key. | `test_concentrator_surfaces.py` (455–456). |

Not shown: D, one end-to-end run on the laptop from the built kit (the `concentrator-v0.3.0` installer).

## SYS-REQ-059

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| Each kit file's URL is a GitHub release-asset URL. | `test_concentrator_persona.py` (121–125). |
| Transient HTTP or transport failures allow up to three timestamped attempts from the original URL with short backoff. | `test_concentrator_persona.py` (151–158: three attempts, sleep 1 then 2, the original URL; 160–170; 480–491: timestamps). |
| A size or SHA-256 mismatch is deleted without retry. | `test_concentrator_persona.py` (140–147: one call, nothing left). |
| A redirect away from `https` is refused. | `test_concentrator_persona.py` (148–149, 185–193). |
| The sandbox's logon script checks every kit file against the manifest again. | Inspection on the workstation with `pwsh` 7.6.1, lines 18–26 of `concentrator/sandbox-logon.ps1` with stub `Step`/`Fail`: `all three files as pinned: exit 0: kit: every file matches its pin`; `openssh.bin changed: exit 1: ERROR: kit file openssh.bin does not match its pin`; `openssh.bin missing: exit 1: ERROR: kit file openssh.bin is missing`. The test (293) asserts only that `Get-FileHash` is present. |
| The uninstaller removes the kit cache. | `test_concentrator_surfaces.py` (455, 499–500). |

## SYS-REQ-060

Verdict: **fails; stays `specified`**.

| Condition | Evidence |
|-----------|----------|
| A private repository's `owner/repo` and bare name (in any case, also inside a dotted or hyphenated identifier) become its alias or `PRIVATE_n`, on the page, in `status.json`, in the status files and on the command line. | `test_concentrator.py::TestPublicAliases` (743–748; 753–768, with a dotted identifier at 762–763; 782–791; 859–875: the command line and both files); `test_concentrator_surfaces.py` (171–183). |
| Its release shows only as `yes` or `none`. | **Fails.** `concentrator/masking.py` line 27 `KEEP_RELEASE = ("none", "unknown", "yes")` and `render.py` line 120 keep `unknown`. Inspection on the workstation, masking a private row with release `none`, `unknown` and `v1`: `[('PRIVATE_1', 'none'), ('PRIVATE_1', 'unknown'), ('PRIVATE_1', 'yes')]`. No test asserts `none` (line 756 shows `v1` becoming `yes`). |
| The handoff heading shows the alias instead of the issue number. | `TestPublicAliases::test_a_hidden_handoff_still_has_no_issue_number_in_its_heading` (775–777). |
| PR, issue and comment numbers and links are removed. | `TestPublicAliases` (753–768). |
| Public repositories stay named. | `TestPublicAliases` (782–791; 875). |
| The full view is unchanged. | `TestPublicAliases::test_the_full_view_is_unchanged` (851–857). |
| No alias or abstract is committed. | `git grep` at `9c772d6`: the only committed alias is the placeholder `example-owner/member-example` → `PROJECT_EXAMPLE` (`concentrator.example.json` line 15, `concentrator/README.md` line 272); the default is `{}` (`concentrator/config.py` line 27). |

## SYS-REQ-061

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The full concentrator stays the default choice, and a silent `/S` install still installs it. | `test_concentrator_partner.py` (104–111). |
| The second choice, or `/S /PARTNER`, … | `test_concentrator_partner.py` (92–102, 113–130). |
| … needs no Python and runs a Windows PowerShell 5.1 script … | `test_concentrator_partner.py` (140: `WindowsPowerShell\v1.0` only, no Python; 418–426: no syntax newer than 5.1). |
| … that downloads the pinned `vsix` asset only from its GitHub release URL … | `test_concentrator_partner.py` (320, 402–416). |
| … over TLS 1.2 … | Inspection: `concentrator/partner/install-lba.ps1` line 14 is `[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12`. No test asserts it. |
| … with up to three attempts for transient HTTP or transport failures. | `test_concentrator_partner.py` (362–377). |
| It runs `code.cmd --install-extension <file> --force` and checks that `code.cmd --list-extensions --show-versions` lists `svelderrainruiz.labview-benchmark-actor@<pinned version>`. | `test_concentrator_partner.py` (321). |
| … and deletes the download. | `test_concentrator_partner.py` (317, 323). |
| CI `makensis -WX concentrator.nsi`. | CI run 47314029684: succeeded. |
| D: the operator's partner run on the laptop (K6). | [discussion #25, K6](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20130257) and its [result](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20130381): "K6 result … **PASS**"; the extension "now comes from the VSIX", "the pinned file". It ran `concentrator-v0.2.0`; `git diff --stat concentrator-v0.2.0 9c772d6 -- concentrator/partner concentrator/sandbox-kit.json` prints nothing. |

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
| It fails, without scanning it, on a merge commit or a commit with no parent in the pull request of any author. | `test_partner_check.py` (257–266: a merge, partner and owner; 268–274: no parent, partner). For the owner, by inspection on the workstation (a temporary repository, the owner as an administrator, a commit with no parent): exit 1, `author "svelderrainruiz": the repository owner`, `commit <root>: a commit with no parent, which is not checked; rebase the branch on the base branch`, `1 finding; PARTNERS.md says what a partner's pull request may hold`. |
| It passes a pull request of the owner, an administrator or a bot whose commits, each with one parent, change other paths. | `test_partner_check.py` (168–178); CI run 47310725675: `author "ecosystem-laptop-commander[bot]": a bot`, `no finding: 2 commits, 23 changed paths, 0 of them under partners/ scanned`. |

## SYS-REQ-065

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| The check scans every file that a commit of a pull request of any author adds or changes under `partners/`, and its path. | `test_partner_check.py` (311–318; 338–346: the path). For an owner's commit, by inspection on the workstation: exit 1, `commit <head>: "partners/owner-notes.md" line 1: an e-mail address`. |
| It reads each blob once however many commits hold it. | `test_partner_check.py` (276–293). |
| Binary files as Latin-1, and a file with a UTF-16 byte-order mark also as UTF-16. | `test_partner_check.py` (311–318: text and binary; 326–336: UTF-16). |
| It fails on a URL, a GitHub, GitLab, AWS or Slack token, a PEM private-key block, an e-mail address and an IPv4 or IPv6 address … | `test_partner_check.py` (75–85: the kinds; 311–318: each kind). |
| … except a dotted quad right after the word `version` … | `test_partner_check.py` (320–324; the sample at line 89 is `version 192.0.2.4`). |
| … also when a later commit removes the value. | `test_partner_check.py` (248–255). |
| Its log names the commit's short SHA, the file, the line and the kind of each finding, never the matched text. | `test_partner_check.py` (239–246). |
| `partners/_template/intake.md` passes. | `test_partner_check.py` (320–324). |

## SYS-REQ-066

Verdict: **Verified**.

| Condition | Evidence |
|-----------|----------|
| `python -m concentrator canonical` builds `%LOCALAPPDATA%\Ecosystem\canonical` from a run folder named `run-<UUID>`. | `test_concentrator_canonical.py::TestCli` (388–391); `TestRefusals` (297–300). |
| Its one DETT `.det` through the events `dett-events.mjs` read in full, each equal to the `.det`'s message at the same position, filled slots first. | `TestRefusals` (227–234, 245–253, 255–268, 313–315). |
| Its one NI I/O Trace `.xml` export, `stage6-verdict.json`, `resources.jsonl` and `gpu.jsonl`. | `TestBuild` (154–171). One `.xml`, by inspection on the workstation: two `.xml` files give `CanonicalError: <folder> must hold exactly one *.xml file, not 2`. |
| The verdict is copied byte for byte once every field is a stage 6 field, none appears twice and every text is a stage 6 text. | `TestBuild` (154–171); `TestRefusals` (277–295). |
| Every other derived file keeps only the listed keys, numbers and plain tokens, each disk named by its position and a VISA resource name only when it is `COMn` or `ASRLn::INSTR`. | `TestBuild` (154–171: `COM5` kept, others null). `ASRLn::INSTR` by inspection on the workstation: `[('COM5', True), ('ASRL3::INSTR', True), ('GPIB0::1::INSTR', False), ('TCPIP0::host::INSTR', False)]`. |
| Sources are named by fixed labels; `manifest.json` gives each file's and its source's size and SHA-256. | `TestBuild` (173–191). |
| A source in another form stops the build and leaves the previous folder. | `TestRefusals` (227–234, 270–275, 302–311). |
| One build runs at a time, holding `canonical.lock` beside the folder. | `TestPublish` (319–325, 327–342). |
| `persona_canonical` is false by default; with it true and no built folder the persona fails plainly while the Workstation entry opens the sandbox without the folder. | `test_concentrator_persona.py` (237; 244–252; 305–316). |
| A persona run that finds the open sandbox mapping other folders fails plainly and leaves the `.wsb` unchanged. | `test_concentrator_persona.py` (463–474). |
| The persona run checks `summary.txt` against the manifest's SHA-256 before it asks, and fails on a missing or changed file, a failed bridge run or an empty answer. | `test_concentrator_persona.py` (407–421, 423–435, 438–461). |
| The uninstaller removes the folder and its lock. | `test_concentrator_surfaces.py` (444–455, 499–501). |
| D: the persona run on the laptop over the operator's canonical capture. | [#29](https://github.com/svelderrainruiz/ecosystem/pull/29), "Real persona run on the laptop", with `persona_canonical` on: `seriesHash … match=True`, `canonical: summary.txt SHA-256 e601a2cc…4ca6 matches the manifest`, `canonical question exit code: 0; answered: True`, `RESULT: PASS`. |

The requirement's text (not its fit criterion) asks that findings cite SHA-256; [ecosystem#31](https://github.com/svelderrainruiz/ecosystem/issues/31) is open for that.
