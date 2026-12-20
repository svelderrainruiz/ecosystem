# ecosystem

The Ecosystem Runner installer (its source, its tests and the published test kits), the claim-verification loop in
`verify/`, and the system requirements of the ecosystem as a whole.

The installer source and tests now live here. They were imported as one snapshot from
`svelderrainruiz/ecosystem-control` (private) at commit `4d71a8a09e983d91b8c547410be67d362a6be78c` (develop), without
that repository's history. The paths are the same as there: `installer/`, `tests/`, `tools/build-windows.ps1` and
`.vscode/tasks.json`. The installer specification is in `docs/installer-spec/`.

## System requirements

[`docs/installer-spec/syrs.md`](docs/installer-spec/syrs.md) is the system requirements specification (SyRS) of the
ecosystem as a whole: its members, the one CPython version (3.14.4) of its hosts and CI, this repository's releases, the
stakeholder site, the local AI personas, the zero-overage goal and the adoption of DIAdem
([`diadem-adoption.md`](docs/installer-spec/diadem-adoption.md)). It is a draft: 25 of its 85 rows are verified and 7
partly verified, with the evidence in [`syrs-evidence.md`](docs/installer-spec/syrs-evidence.md) (ecosystem#33, ecosystem-ops#106).
`python tools/check-host-python.py` checks a host against SYS-REQ-006: it lists every Python interpreter it finds on
Windows or Linux, and exits 1 if any of them is not CPython 3.14.4.

The SyRS specifies versioned releases of the Windows toolchain: immutable releases tagged `vX.Y.Z` from `v0.1.0`, each
carrying the installer kit, the `verify/` package, the pinned NSIS 3.13 ZIP, `tools/build-windows.ps1`, the pinned
CPython 3.14.4 Windows embeddable ZIP, and npTDMS with its runtime dependencies pinned for an offline install, with one
`SHA256SUMS` over all of them. The first one is v0.1.0, published on 2026-12-17. Each versioned
release of this repository (`vX.Y.Z` or `concentrator-vX.Y.Z`) also carries `ecosystem-requirements.json`, the public requirements
snapshot, attached to the draft before it is published; the `installer-test-*` kits are not versioned and do not carry it.
[`concentrator/README.md`](concentrator/README.md#release) has the procedure.

## Claim-verification loop

`verify/` runs a three-step loop against an Open WebUI server (`OWUI_BASE_URL`, `OWUI_API_KEY`): a writer model
proposes claims, each with a URL and a verbatim quote; `verify/quote_check.py` checks, without a model, that the quote
is on the page; a separate verifier model judges the claim against that paragraph. A claim is accepted only when both
checks pass. Failed claims get exactly one feedback round, and the run reports its precision.

## Knowledge base sync (`owui-doc-sync`)

`tools/owui_doc_sync.py` (ecosystem#64, standard library only) keeps the first persona's Open WebUI Knowledge base,
`ecosystem-public`, equal to its two public sources: the ecosystem GitHub wiki and the published pages of
ecosystem-site (SYS-REQ-041, SYS-REQ-050).

- `build --out DIR` clones the wiki head (`git clone --depth 1`) and reads the site's pages from its sitemap (or, if it
  has none, by following its same-origin links), and writes one Markdown file per wiki page or site page and a
  `manifest.json` that traces each file to its page: the page URL with the wiki commit or the site fetch time, and the
  file's sha256. The wiki's `_Sidebar`, `_Footer` and `_Header` and its non-Markdown files are left out; a site page
  keeps the text of its `<main>`, without navigation, scripts and styles. Blank-line runs collapse and trailing
  whitespace is dropped only outside code blocks; code (the wiki's fences, a site page's `<pre>`) is kept byte for byte
  apart from line endings. Sitemap entries, links and every redirect hop must be https pages under the site, with no
  query or fragment and no `.` or `..` segment, backslash, encoded `/` or `\`, or NUL at any level of percent-decoding;
  anything else is refused. A file changes only when its page does. `DIR` must be a new or empty folder, or exactly a
  bundle this tool wrote (its manifest and the files it lists); it is refused, before anything is fetched or deleted,
  if it is the current folder or an ancestor of it, a filesystem root, a symlink, a git work tree or the folder that
  holds the tool. The new bundle is staged in a sibling folder, and the old one is removed file by file.
- `sync --bundle DIR` checks that the folder holds exactly the files of its manifest (and at least one), then makes the
  Knowledge base hold exactly those files: it creates the Knowledge base if none has that name, matches files by
  content rather than by name (the sha256 of the bundle file, stored in the upload metadata, else Open WebUI's
  `file_hash`), removes what no page needs before it adds new content, indexes again a kept file whose text a removed
  file shared (Open WebUI drops the vectors of every file with that text), and links again its own fully processed
  uploads that a failed run left unlinked. The job never renames a file: a name only matters for display, so a file
  whose content is present under another name (renamed in the UI, say) keeps that name and is listed in the
  summary's `name_differs`; a new upload gets its page's name.
  An edit made in the UI is overwritten only when the source page changes. A file is the job's own only if the
  token's user uploaded it and its metadata names the job and this Knowledge base; metadata alone can be spoofed by
  any uploader, and if the token's user id cannot be read, nothing is relinked. It writes no other
  Knowledge base. `--dry-run` prints the plan and writes nothing.
- `run` does both, with the bundle in a temporary folder.

The job never deletes a file object: removing a file from the Knowledge base only unlinks it. The job's own uploads
that end up unlinked (a removed page, a failed link, an upload whose processing did not complete) are listed by name
and id in the summary's `unlinked_left`; an admin can delete them by hand in Open WebUI after checking that no other
Knowledge base uses them.

The Open WebUI address comes from `--base-url` or `OWUI_BASE_URL`, and the API token from `--token-file` (default
`/etc/owui-commander.token`); the token is never printed, is sent only to the Open WebUI origin (a redirect to
another scheme, host or port, https to http included, is refused and not followed), and never to the site. The
last output line is a JSON summary (`added`, `updated`, `removed`, `unchanged`, `relinked`, `reindexed`,
`own_user_known`, `unlinked_left`, `name_differs`, `external_ignored` and the source heads); any failure exits 1
with a summary whose `ok` is false and whose `error` says why. That includes a manifest or an Open WebUI answer of
the wrong shape (not a JSON object, invalid UTF-8, a missing field or one of the wrong type, a paged list that does
not deliver exactly its `total`), which is checked where it is read. Stores of external knowledge connections,
which Open WebUI lists as Knowledge bases owned by no one on the first page only, are never the target and never a
name clash; they are only listed in `external_ignored`.
It needs `git` on `PATH`. The endpoints are those of Open WebUI 0.13.4: `GET /api/v1/knowledge/`,
`POST /api/v1/knowledge/create`, `GET /api/v1/knowledge/{id}/files`, `POST /api/v1/knowledge/{id}/file/add`,
`.../file/update` and `.../file/remove?delete_file=false`, `GET` and `POST /api/v1/files/`,
`GET /api/v1/files/{id}/process/status`, and, to read the token's user id,
`GET /api/v1/auths/` (session token) or `GET /api/v1/users/user/status` (API key; it needs `ENABLE_USER_STATUS`, on by
default).
`tests/test_owui_doc_sync.py` runs it against a local wiki repository, a local site and a fake Open WebUI.

On the workstation, install the script as `/opt/owui-maintenance/owui-doc-sync.py` and the units of
`tools/systemd/` (`owui-doc-sync.service`, a oneshot run as `sergio` after `open-webui.service`, and
`owui-doc-sync.timer`, five minutes after boot and then hourly, `Persistent=true`), then enable the timer:

```
sudo install -m 0755 tools/owui_doc_sync.py /opt/owui-maintenance/owui-doc-sync.py
sudo install -m 0644 tools/systemd/owui-doc-sync.service tools/systemd/owui-doc-sync.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now owui-doc-sync.timer
```

The hourly timer keeps the Knowledge base no more than 60 minutes plus one run behind the wiki head and the site
(SYS-REQ-042). Under decision D11 each machine builds its own copy from the public sources: the laptop runs the same
script against its own local Open WebUI, so it only downloads the wiki and the site, and the laptop persona's
retrieval stays on the laptop:

```
python tools/owui_doc_sync.py run --base-url http://127.0.0.1:<port> --token-file <file holding the local API token>
```

Run it with `--dry-run` first to see the plan. The laptop's hourly run is set up under ecosystem#62.

## Ecosystem concentrator

`concentrator/` gathers the ecosystem's status on the operator's laptop: member CI and releases, the handoff table,
Copilot billing, workstation and laptop health, and requirement counts. It serves them on `127.0.0.1` as a page and as
an Open WebUI user tool server, and writes the Start Menu entries, including a Windows Sandbox session to the
workstation's Open WebUI. Its per-user installer, `concentrator-installer.exe`, is released under the tag series
`concentrator-vX.Y.Z` (SyRS section 10). The installer's partner choice (`/S /PARTNER` when silent) installs only the
pinned LabVIEW Benchmark Actor into VS Code. [`concentrator/README.md`](concentrator/README.md) has the details.

## Partners

[`PARTNERS.md`](PARTNERS.md) says how a partner joins: a kickoff issue, here or on the repository where the partner
works, the concentrator installer's partner choice, and one pull request that adds only `partners/<login>/`, filled in
from [`partners/_template/`](partners/_template/intake.md) (SyRS section 11): the partner's own from a fork, or one
that the commander carries from the partner's comment on the kickoff issue. [`.github/CODEOWNERS`](.github/CODEOWNERS)
makes the operator the code owner of every file.

## Get the installer

Each test kit is a GitHub release named `installer-test-<12 hex digits>`, where the digits are the
ecosystem-control commit it was built from. A kit holds four files:

| File | What it is |
|---|---|
| `installer.exe` | The interactive installer (NSIS 3.13 when built on Windows). **Test build**: its runner payload is a stand-in text file, not a pinned release payload. |
| `VM-TEST.md` | The step-by-step check (T1 to T24) for a throwaway Windows VM. |
| `vm-state.ps1` | Read-only state report the check runs after install, repair and uninstall. |
| `SHA256SUMS` | The sha256 of the three files above. |

Check the files before you run anything (PowerShell, in the kit folder):

```powershell
Get-Content .\SHA256SUMS | ForEach-Object { $h, $n = $_ -split '\s+\*?', 2; '{0} {1}' -f $n, ((Get-FileHash -LiteralPath $n).Hash -eq $h) }
```

Every line must end in `True`.

## Where to run it

This is an experimental installer. Run it only where you can undo the changes: a throwaway VM with a checkpoint is
the safest place. The kit's check (`VM-TEST.md`) is written for a Windows 11 Pro or Enterprise x64 VM. In "Local only
(no forge)" mode it starts no service and uses no network; it writes `C:\ProgramData\EcosystemRunner`, the uninstall
entry and `%LOCALAPPDATA%\EcosystemInstaller\signer.sha256`. To undo it, run
`C:\ProgramData\EcosystemRunner\uninstall.exe` from an administrator PowerShell, then delete
`%LOCALAPPDATA%\EcosystemInstaller` (the uninstaller keeps the signer file on purpose):

```powershell
& 'C:\ProgramData\EcosystemRunner\uninstall.exe'
Test-Path -LiteralPath 'C:\ProgramData\EcosystemRunner'
Remove-Item -LiteralPath "$env:LOCALAPPDATA\EcosystemInstaller" -Recurse
```

The uninstaller returns after about a second, before its work is done: run the `Test-Path` line again until it prints
`False`. At the end it shows the box "Still to do at the forge: delete this runner by hand at the place listed in the
uninstall report." even in "Local only (no forge)" mode; select OK (`VM-TEST.md` T18 and T19).

It needs no internet. Start it as `VM-TEST.md` step T4 says: with `/SIGNER=` and 64 hex digits; without it the
installer stops at once (exit 3) and starts nothing.

## Windows images

Two payload-free Windows container images, `ghcr.io/svelderrainruiz/ecosystem/windows-host` (the build line of the laptop
host, of the Server 2025 runner and of the installer's container) and `ghcr.io/svelderrainruiz/ecosystem/windows-guest`
(the build line of the guest proofs, of the LabVIEW runtime image and of the Server 2022 runner), are published by the
dispatch of `.github/workflows/windows-image-publish.yml` and verified on Actions by
`.github/workflows/windows-image-verify.yml` or on a laptop by hand with `python tools/windows_image.py check-verify`.
The material is under `docker/windows`; the runbook is [`docs/windows-images.md`](docs/windows-images.md).

## Run the tests

The tests use the Python standard library only, on the CPython version in `.python-version` (3.14.4). From the top of
a checkout:

```
python3 -m unittest discover -s tests -t . -v
```

The tests under `tests/test_installer_guest_*.py` and `tests/test_build_windows_task.py`, and the script tests of
`tests/test_concentrator_partner.py`, run PowerShell scripts and are skipped when `pwsh` is not on `PATH`
(`TestPartnerScriptSyntax` among them runs on Windows too). The classes `BuildScriptTests` in
`tests/test_build_windows_task.py`, `TestPartnerScript` in `tests/test_concentrator_partner.py` and `PartCTests` in
`tests/test_installer_vmtest.py` also start `/bin/sh` stand-ins, so they run only on a POSIX host: on Windows, `pwsh`
would hand an extensionless stand-in to the "Pick an app" dialog, and `cmd.exe` cannot run one named `.cmd`.
`tests/test_stub_guard.py` checks that every test that starts `pwsh` with such a stand-in has that guard:
`@unittest.skipUnless(os.name == "posix", ...)`, alone or as an `and` part of its condition, on the test or its class.
The check names the three classes in `StubGuardTests`; a class that starts `pwsh` with such a stand-in is added there,
or the check fails. The 19 tests that run `makensis` are skipped when it is not on `PATH`.

CI (`.github/workflows/ci.yml`, check `unit tests`) runs the same command on a runner without `makensis`, so those 19
are skipped there. It then runs `python3 -m installer.footprint check`, `python3 -m installer.schema check` and
`python3 -m installer.build check`. Its check `makensis (pinned NSIS)` runs on Windows: `python -m installer.build fetch`
downloads the NSIS 3.13 ZIP pinned in `installer/pins.json`, uses it only when its sha256 equals the pin, and must report
the ZIP's own `makensis.exe` as the makensis that compiles (ecosystem#162). That `makensis.exe` compiles
`installer/nsis/main.nsi` with warnings as errors, once as is and once with the test-only
engine override, and then `concentrator/nsis/concentrator.nsi` and `filing/nsis/filing.nsi` with warnings as errors
(ecosystem#117; before, CI compiled with Ubuntu's package `nsis`, NSIS 3.09).

On a pull request, CI's `partner files` check runs `tools/partner_check.py` on each of the pull request's commits: no
commit of a partner's pull request may change a path outside `partners/<login>/`, no file that a commit adds or
changes under `partners/` may hold a URL, an access token, a private key, an e-mail address or an IP address, and a
pull request holds no merge commit ([`PARTNERS.md`](PARTNERS.md)).

The repository carries the repo-standards-review (RSR) consumer kit `v0.15.0`, baked with cruft (`.cruft.json`,
`.repo-standards-review/`, the kit's block of `.gitattributes`). Its workflow
(`.github/workflows/repo-standards-review.yml`, check `consumer-check`) runs `.repo-standards-review/check_consumer.py`
on every pull request and push to `main`: the pin in `.repo-standards-review.json` must match the published release,
and every executable script must check out with LF.
The wiki workflow (`.github/workflows/wiki.yml`) runs `wiki_generate.py` on every pull request and push to `main`
(check `wiki-validate`) and fails on any problem. After each push to `main` its `wiki-publish` job writes the generated
pages into the wiki, pushes them, and then runs `wiki_generate.py --check` on a fresh clone of the wiki, which fails on
any drift (SYS-REQ-007).

## How a kit is built

On Linux, from a clean checkout of this repository, with Git, a container engine (`docker` or `podman`), `makensis`
3.12 or later and internet access (the build downloads the pinned NSIS 3.13 ZIP and uses it only when its sha256 equals
`installer/pins.json`):

```
export PYTHONDONTWRITEBYTECODE=1
python3 -m installer.build check
c=$(git rev-parse HEAD | cut -c1-12)
python3 -m installer.guest.vmkit build --out ~/vm-kit/$c
python3 -m installer.guest.vmkit verify ~/vm-kit/$c
```

The payload is the stand-in committed as `installer/guest/stand-in-payload.txt` (ecosystem#56); the build refuses a dirty checkout and a kit folder whose name
is not the first 12 hex digits of `HEAD`. `PYTHONDONTWRITEBYTECODE=1` keeps Python cache files out of `installer/`, whose
file list is a build input. `installer/README.md` has the details.

A kit built on Linux compiles with the distribution's makensis (Ubuntu 24.04's is 3.09), because the pinned ZIP's
`makensis.exe` runs only on Windows; one built on Windows uses the pinned NSIS 3.13 ZIP. So the same commit gives
different hashes on the two systems; each release states where it was built. NSIS before 3.11 has CVE-2025-43715
(an installer running as SYSTEM can load a file planted in a pre-created `$PLUGINSDIR`), and NSIS before 3.12 has
CVE-2026-42171 (one running as SYSTEM may use the Low IL temp folder). So for `installer.exe` and the filing kit,
which run elevated, the build reads the host's `makensis -VERSION` and refuses a version older than 3.12, or one it
cannot read, with `OutdatedTool` naming what it found (ecosystem#152). Ubuntu 24.04's 3.09 is refused: install NSIS
3.12 or later, or build those two on Windows. No Ubuntu LTS ships 3.12 or later yet (26.04 has 3.10), nor does Debian
13 (3.11); Debian testing and unstable, Ubuntu 27.04, Fedora rawhide (`mingw32-nsis`) and Homebrew have 3.13. The
concentrator's installer runs per user without elevation, outside the SYSTEM context of both CVEs, so its kit still
builds with an older host makensis (D-B1).
The Windows build (`installer/BUILD-WINDOWS.md`, `tools/build-windows.ps1`) builds from this repository's own tree: it
clones this public repository without credentials and builds the branch, tag or commit given by `-Ref` (ecosystem#36).

## The package index

From v1.0.0 on (SYS-REQ-085) the ecosystem publishes the VI Packages it builds as a package source for
[lvpm](https://github.com/labview-package-manager/lvpm): one entry file per package under `packages/`, in the format of
[labview-package-manager/package-index](https://github.com/labview-package-manager/package-index) (`name`, `github`,
`[[version]]` with `version`, `url`, `sha256`, and the optional `labview` and `requires`). A project reads the index as
`github:svelderrainruiz/ecosystem` under `[sources]` of its `lvpm.toml`. Two commands of the repository hold it:

- `python -m tools.package_index check` checks every file of `packages/` against that grammar and exits 1 on a wrong key,
  name, owner, version, url or digest; the entry is read, the release itself is not. `--assets <folder>` also compares
  each digest with the release's downloaded file of the same name. CI runs it on the repository's `packages/` at each
  pull request (through the test module below), and the release-verify workflow runs it on the `packages/` of the
  released commit at each publication.
- `python -m tools.package_index add --name <name> --version <version> --file <built package> --tag <tag>` lists one built
  package: the digest is computed from the file, and the file is not moved. `--assets <folder>` compares the digest with
  the release's downloaded file of the same name, `--labview <gate>` and `--requires <rule ...>` add the optional keys,
  and `--dry-run` prints the entry as it would be written and writes nothing.

The source is [`tools/package_index.py`](tools/package_index.py); its cases are in [`tests/test_package_index.py`](tests/test_package_index.py), which CI runs with the whole suite at each pull request, one case running the checker on this repository's own `packages/`.

## How a versioned release is made

A versioned release (`vX.Y.Z`, SYS-REQ-018) carries the release set of its commit and `SHA256SUMS` over it. The set is
assembled by `tools/assemble_release.py` from the kit of that commit (the section above; on Windows
`tools/build-windows.ps1 -Ref <commit> -Work <folder>` builds the kit into `<folder>\kit\<first 12 hex digits of the commit>`):

```
python -m tools.assemble_release --ref <commit> --kit <kit folder> --out <empty folder> [--checkout <checkout>] [--pinned <folder of pinned files>]
```

The script reads the released tree from Git at the commit (`git cat-file`), never from the working tree, copies the
kit's three files, fetches each pinned file of `installer/pins.json` and keeps it only when its hash equals the pin,
writes `verify.zip` and `build-windows.ps1` from their blobs and writes `SHA256SUMS` (nine lines, the form of
`sha256sum`). Exit 0 is a complete set, 1 a refusal that names its cause, 2 a usage error. `--pinned` reads the pinned
files from a folder instead of the network.

The workflows under `.github/workflows/` make the same set on GitHub; the owner of the repository dispatches each.
`release` (the workflow `release`) with the action `candidate` builds the kit and the set of a commit on a Windows
runner and checks `SHA256SUMS` against the files; `draft` creates the draft release of a tag at the commit with the
set and the notes file read at that commit; `publish` checks that the tag is an annotated tag whose SSH signature is
good for a key of the repository variable `RELEASE_SIGNERS`, that it names the draft's commit and that the draft's
assets match its `SHA256SUMS`, then publishes the draft. No workflow creates, signs or pushes a tag: the operator signs
it (D-R6-1). `requirements-snapshot` (a dispatch with `release_tag`) attaches `ecosystem-requirements.json` to the
draft and merges its line into `SHA256SUMS` (SYS-REQ-067). `release verify` (the workflow `release verify`) runs on
the publication and by dispatch with a tag and checks the published release, reading only: the repository's
`tools.release_sums` for the form of the tag's name, Git for the tag object and its commit, `gh` for the release
record and the download of the assets, `sha256sum` for the set against `SHA256SUMS`.

The order of a release: the candidate and its notes are reviewed; `draft`; `requirements-snapshot`; the signed tag is
pushed; `publish`. The first versioned release, v0.1.0 (commit bb848d4, published on 2026-12-17, immutable), was
assembled by hand in this order before the script and the workflows existed; its eleven assets are the nine files,
`ecosystem-requirements.json` and `SHA256SUMS`.

## Licence

BSD Zero Clause License (0BSD), the same as ecosystem-control: see [LICENSE](LICENSE).
