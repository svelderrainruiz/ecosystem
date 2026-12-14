# Partners

A partner runs the LabVIEW Benchmark Actor on their own PC and reports the result to this repository, in one folder,
`partners/<login>/`, where `<login>` is the partner's GitHub login. The SyRS rows are SYS-REQ-061 to SYS-REQ-065
([`docs/installer-spec/syrs.md`](docs/installer-spec/syrs.md)); the decisions are recorded on
labview-benchmark-actor discussion #151 and on
[discussion #25](https://github.com/svelderrainruiz/ecosystem/discussions/25).

## How a partner joins

1. A kickoff issue starts the work. It is on this repository, or on the repository where the partner works:
   suresh06-lv's is [VITechnologies/projectbuddy#428](https://github.com/VITechnologies/projectbuddy/issues/428). Its
   first comment reports the partner's LabVIEW version and bitness, DETT version, Windows build and GPU.
2. The partner installs the LabVIEW Benchmark Actor into VS Code with the concentrator installer's partner choice
   ([`concentrator/README.md`](concentrator/README.md)).
3. One pull request that adds only `partners/<login>/` brings the partner's files:
   - `intake.md`, copied from [`partners/_template/intake.md`](partners/_template/intake.md) and filled in: the Copilot
     agent and model used, each step's estimated and actual time, and the hardware summary (CPU, GPU and driver, RAM,
     Windows build, monitors with resolution and refresh rate, and the LabVIEW and DETT versions);
   - `stage6-verdict.json`, the verdict that `experiments/dett-timing/crosscheck.mjs` of the LabVIEW Benchmark Actor
     prints; it holds aggregates only;
   - the DETT trace `.det` from the capture run folder, only if the partner agrees. It holds the full path of every VI
     that DETT traced and names the traced machine, which is `localhost` when DETT traces LabVIEW on the same PC. The
     partner first checks in DETT that no traced path shows a user name; a `.det` that names any other machine is left
     out.

   Apart from the VI paths in the `.det`, the pull request never carries frames, `capture.json`, `resources.jsonl`,
   paths, host names or user names.
4. The pull request comes one of two ways:
   - **The partner's own.** The partner opens it from a fork of this repository.
   - **Carried by the commander.** The partner attaches the files to one comment on the kickoff issue, the `.det`
     zipped because GitHub does not take a `.det` as an attachment. The commander downloads them, checks them without
     editing them, and commits them unchanged under `partners/<login>/`: the `.det` as it comes out of the zip, so
     that the check below reads it. The commit names the partner as co-author. The pull request's description lists
     each file's size and SHA-256, the zip's as well, and the link to the comment it came from. If a file fails a
     check, the commander asks for a corrected file on the kickoff issue; a `.det` that fails the scan or names a
     machine other than `localhost` is left out.
     The commander posts the pull request's link on the kickoff issue. Attachments are public as soon as they are
     posted, so the limits above apply to them too. The operator chose this way on 2026-12-04 for suresh06-lv, who
     works on projectbuddy.

## The `partner files` check

CI's `partner files` check (`tools/partner_check.py`) runs on every pull request. It checks each commit of the pull
request against its parent, not only the pull request's total change, because a merge keeps every commit in the
history of `main`:

- A partner is a pull request author who is not the repository owner, not an administrator of the repository and not
  a bot; a collaborator with write access is a partner. The check reads the author's permission on the repository
  (`admin`, `write`, `read` or `none`) from GitHub, not from the pull request event, whose author association hides a
  private membership of an organization that owns a fork of this repository; a failed read counts as `none`. Each
  commit of a partner's pull request may only add, change or delete regular files under `partners/<login>/`, the login
  compared case-insensitively: it touches no other path, renames nothing into or out of the folder, and adds no
  symlink.
- No file that a commit of a pull request adds or changes under `partners/`, and no such file's path, may hold a URL,
  an access token, a private key, an e-mail address or an IPv4 or IPv6 address. Binary files such as a `.det` are
  read as Latin-1.
- A pull request, whoever its author, holds no merge commit and no commit without a parent. A partner brings the
  branch up to date by rebasing it on `main`, never by merging `main` into it.
- A finding starts with the commit's short SHA and names the file, the line and the kind, never the matched text, and
  fails the check.

A later commit that removes a finding does not clear it, because the value stays in the earlier commit. The partner
rewrites the branch without it, for example with `git rebase -i`, and force-pushes the clean history. A token, key or
password that reached any pushed commit counts as public even after the force-push, so its owner also revokes it and
replaces it.

[`.github/CODEOWNERS`](.github/CODEOWNERS) makes the operator the code owner of every file. The check runs the pull
request's own workflow and script, so the operator's code-owner review is what stops a pull request that changes
them. A carried pull request's author is the commander's GitHub App, a bot, so the check scans the files it adds or
changes under `partners/` but holds it neither to the folder nor to regular files; the code-owner review confirms that
each of its commits adds only regular files under `partners/<login>/`.

## Before the first partner (INST-REQ-059)

INST-REQ-059 of the [SRS](docs/installer-spec/srs.md) needs three prerequisites in place before the first partner. This
list is the inspection record of its test case, INST-TC-048 ([test plan](docs/installer-spec/test-plan.md)).

| Prerequisite | Owner | Status |
|---|---|---|
| Two matching builds: `concentrator-v0.2.0`, built twice on two different machines, gives the same SHA-256. | the commander | done on 2026-12-04: its merge commit `29a4651` was built on the workstation (Ubuntu 26.04.1) and on the laptop's WSL (Ubuntu 26.04), both with makensis 3.10-2 (package nsis 3.10-2ubuntu2) and Python 3.14.4. Both gave `concentrator-installer.exe` of 181724 bytes with SHA-256 `6ff13f29369f1d63e4ef351ac8faf8c8f95aaeceb1a0e4983186154f0272aab8`, the value in the release's [`SHA256SUMS`](https://github.com/svelderrainruiz/ecosystem/releases/tag/concentrator-v0.2.0) (labview-benchmark-actor discussion #151, item K12) |
| Marketplace account security: the account that owns publisher `svelderrainruiz` signs in with two-factor authentication, and no personal access token able to publish to it is active, so publishing goes only through Trusted Publishing. | the operator | confirmed by the operator on 2026-12-03 (labview-benchmark-actor discussion #151, item K5) |
| Key replacement. The SRS defines it only for the Runner installer, whose reference model `installer/trust.py` accepts a new key only when the old key signed it. The partner choice uses no signing key: the installer is checked against `SHA256SUMS`, and the VSIX against its pinned size and SHA-256. | none | not applicable to this kickoff; it stays open for the Runner installer |

## The operator's own run (INST-REQ-097)

The operator is partner 0. After the LabVIEW Benchmark Actor 2.0.1 was published, the operator ran the partner choice
on the laptop, as item K6 asked (approved on labview-benchmark-actor discussion #151, run on
[discussion #25](https://github.com/svelderrainruiz/ecosystem/discussions/25)). The check: VS Code shows LabVIEW
Benchmark Actor 2.0.1, and the concentrator's configuration, server and Startup entry are unchanged. For the partner
choice, this check replaces the footprint check of INST-TC-051, which was written for the Runner installer: one
folder, one service, one uninstall entry.

Status: passed on 2026-12-04. The operator ticked K6 done at 08:20 (Amsterdam time), and
[the result](https://github.com/svelderrainruiz/ecosystem/discussions/25#discussioncomment-20130381) was posted at
08:22. The only change on the laptop is VS Code's record of LabVIEW Benchmark Actor 2.0.1, now installed from the
pinned VSIX (303839 bytes, SHA-256 `dcfdadf80e6824ac6b478955c84539931948d2cfda249d135f898cd1e32a2189`, the `ext-v2.0.1`
release asset): 69 of its 70 files are byte-identical to the installed ones, and `package.json` differs only by the
`__metadata` block that VS Code adds. The concentrator 0.1.4 configuration, Startup entry, uninstall entry, installed
files, server status file and running server are unchanged.

## Partners

| Login | Kickoff issue | Folder | Status |
|---|---|---|---|
| `suresh06-lv` | [VITechnologies/projectbuddy#428](https://github.com/VITechnologies/projectbuddy/issues/428) | `partners/suresh06-lv/` | kickoff assigned on 2026-12-04; his results are carried from #428 ([#27](https://github.com/svelderrainruiz/ecosystem/issues/27)) |
| `anacazu` | [#218](https://github.com/svelderrainruiz/ecosystem/issues/218) | `partners/anacazu/` | kickoff assigned on 2026-12-14; the filing kit's procedure form (ecosystem#216) is ready and was announced to her on the kickoff issue on 2026-12-14, as was the Runner installer run form later the same day; the operator runs the same forms in parallel |
