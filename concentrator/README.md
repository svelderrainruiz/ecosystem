# Ecosystem concentrator

The concentrator gathers the ecosystem's status on the operator's laptop and shows it in one place (ecosystem-control#491). It is
laptop-only and metadata-only: it reads CI conclusions, release tags, counts, handoff rows, billing totals and health checks, keeps them
on the laptop, and serves them on `127.0.0.1` only. It needs CPython 3.14 on `PATH` (`python`) and the standard library; nothing else is
installed.

| Command | What it does |
|---|---|
| `ecosystem-status.cmd status [--json] [--html PATH]` | Collects the status, prints a short summary (or the JSON), writes `status.json` and `status.html`. `--html PATH` writes one more copy of the page to PATH, on a local drive only: a UNC path (`\\server\share` or `\??\UNC\…`, also when PATH resolves to one), a device path that names no drive letter (such as `\??\GLOBALROOT\…`), a `\\?\` or `\??\` path with a `.` or `..` part or with a folder name that ends in a dot or a space (Windows opens such a path as written), a network drive (Windows reports its drive type as remote), a path that cannot be resolved, a path that is itself a folder, a folder that does not exist (both judged where PATH resolves, the folder also exactly as given), a path that exists but is not a file (such as a junction to a folder that is gone) or a folder inside the OneDrive folders of `%OneDrive%`, `%OneDriveCommercial%` or `%OneDriveConsumer%` is refused with exit code 2 and one line saying why, and nothing is written. These are checked before anything is collected; the page is then written where PATH resolves, through a staging file beside it, before `status.json` and `status.html`, so a write that still fails, such as to a read-only file, is refused the same way and keeps the old page |
| `ecosystem-status.cmd serve [--port N]` | Serves `/` (the page, reloads every 60 s), `/status.json` and `/openapi.json` on `127.0.0.1`. Only the first status read waits for collection. After 60 s a read returns the last document and starts one background refresh; its replacement is available on a later read. |
| `ecosystem-status.cmd stop` | Stops the server this configuration started (recorded with a random stop token in `status\server.json`); no other process is touched |
| `ecosystem-status.cmd shortcuts [--remove]` | Writes (or removes) the Start Menu and Startup entries from the configuration |
| `ecosystem-status.cmd canonical --run DIR --verdict FILE --dett-events FILE [--utc-offset +HH:MM]` | Builds the persona's [canonical folder](#canonical-capture) from one capture |

From a checkout, `python -m concentrator <command>` does the same.

## Install, update and uninstall

The installer is per user: it never asks for administrator rights and writes only into your profile and `HKCU`.

1. Write the configuration first (next section), so the installer can create the entries from it.
2. Run `concentrator-installer.exe`. It installs into `%LOCALAPPDATA%\Programs\EcosystemConcentrator`, registers the uninstaller under
   *Installed apps*, runs `shortcuts` and starts the server. A silent install is `concentrator-installer.exe /S`; `/D=<folder>` (last
   argument, no quotes) picks another folder. The installer leaves `serve` running, so `Start-Process -Wait` on the installer waits on
   the server and never returns: start it with `/S` and no `-Wait`, then poll
   `HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\EcosystemConcentrator` until its `DisplayVersion` is the new version (the
   installer writes that entry last).
3. To update, run a newer installer over the old one: it stops the running server, replaces every file, rewrites the entries (which is
   how the laptop Open WebUI entry point follows the configuration) and starts the server again.
4. To uninstall, use *Installed apps* or `uninstall.exe /S` in the install folder. It stops the server, then removes the program, the
   entries, the generated `.wsb`, the status files, the sandbox kit cache (`%LOCALAPPDATA%\Ecosystem\sandbox-kit`), the sandbox
   exchange folder (`%LOCALAPPDATA%\Ecosystem\sandbox-exchange`) and the [canonical folder](#canonical-capture)
   (`%LOCALAPPDATA%\Ecosystem\canonical`). Your `concentrator.json` and the `secrets` folder (the sandbox key
   `%LOCALAPPDATA%\Ecosystem\secrets\sandbox_ed25519`) stay; delete `secrets` by hand if you no longer want the key.

The Start Menu folder *Ecosystem* gets:

| Entry | Opens |
|---|---|
| Ecosystem Status | `http://127.0.0.1:<serve_port>/` |
| Workstation Open WebUI (Sandbox) | Windows Sandbox with the generated `workstation-owui.wsb` (see [Sandbox](#sandbox)); Edge opens `workstation_owui_url` |
| Benchmark Actor Persona (Sandbox) | A console that runs `persona` (see [Benchmark Actor persona](#benchmark-actor-persona)) and waits for Enter |
| Laptop Open WebUI | `thirdparty_owui_url` |

The Startup folder gets *Ecosystem Concentrator*, which runs `serve` hidden (`pythonw`) at logon. There is no scheduled task. An entry
whose URL is missing from the configuration is skipped and an older copy of it is removed.

### Partner choice

A partner who needs only the LabVIEW Benchmark Actor in VS Code (labview-benchmark-actor discussion #151, K1) runs the same installer
and picks *Partner: install LabVIEW Benchmark Actor into VS Code only* on its first page; the full concentrator stays the default. A
silent partner install is `concentrator-installer.exe /S /PARTNER`; `/S` alone still installs the full concentrator. VS Code must
already be installed. The partner choice needs no Python: the installer unpacks a Windows PowerShell 5.1 script,
[`partner/install-lba.ps1`](partner/install-lba.ps1), and [`sandbox-kit.json`](sandbox-kit.json) into its own temporary folder, and
the script:

1. Finds VS Code's command line `code.cmd` in `%LOCALAPPDATA%\Programs\Microsoft VS Code\bin`, then in
   `%ProgramFiles%\Microsoft VS Code\bin`, then on `PATH`. Without it, it stops before any download.
2. Downloads the `vsix` entry of `sandbox-kit.json`, the pin the [persona](#benchmark-actor-persona) uses, from its official GitHub
   release URL only, over TLS 1.2. On a transient HTTP or transport error it makes up to three attempts; a redirect away from HTTPS
   is refused.
3. Checks the size, then the SHA-256. On a mismatch it deletes the file and stops; VS Code never sees it.
4. Runs `code.cmd --install-extension <file> --force`, then checks that `code.cmd --list-extensions --show-versions` lists
   `svelderrainruiz.labview-benchmark-actor@<pinned version>`.
5. Deletes the download. Reload VS Code to use the extension; to remove it, uninstall it in VS Code.

The partner choice writes nothing under the install folder and no registry value. It makes no uninstall entry, `uninstall.exe`,
shortcut, Startup entry, `.wsb` or `concentrator.json`, and starts or stops no server, so on a PC that has the full concentrator its
files, entries and running server stay as they are. The installer's details show each step; on a failure it ends with one of these
exit codes:

| Exit code | Meaning |
|---|---|
| 20 | The `vsix` pin in `sandbox-kit.json` is not valid |
| 21 | VS Code's `code.cmd` was not found; nothing was downloaded |
| 22 | The download failed: three transient failures, or one permanent failure such as HTTP 404 or a redirect away from HTTPS |
| 23 | The download does not have the pinned size; it was deleted |
| 24 | The download does not have the pinned SHA-256; it was deleted |
| 25 | VS Code did not install the file |
| 26 | VS Code does not list the pinned version |
| 27 | Any other error in the script |
| 28 | Windows PowerShell did not run the script to its end, for example because a policy blocks scripts |

The script's `-TestDownloadBase http://127.0.0.1:<port>` parameter is for the tests only, which serve the release from the loopback;
the installer never passes it.

## Configuration

The configuration is `%LOCALAPPDATA%\Ecosystem\concentrator.json`. It holds your private host names, so it is never committed and the
uninstaller keeps it. Start from [`concentrator.example.json`](concentrator.example.json). The environment variable
`ECOSYSTEM_CONCENTRATOR_CONFIG` points to another file; the status files and the `.wsb` are then written beside that file. For a test
install, `ECOSYSTEM_START_MENU_DIR` and `ECOSYSTEM_STARTUP_DIR` move the entries to other folders; with `ECOSYSTEM_STARTUP_DIR` set
the installer starts no server, not even from a real install's Startup entry.

| Key | Meaning |
|---|---|
| `workstation_ssh_alias` | The `ssh` host alias of the workstation (from your `~/.ssh/config`); key login only (`BatchMode=yes`) |
| `workstation_owui_url` | The workstation's Open WebUI, opened in Windows Sandbox and checked at `/api/version` |
| `workstation_owui_unit` | Optional; the Open WebUI systemd unit (default `open-webui.service`) |
| `workstation_ollama_port` | Optional; Ollama's port on the workstation's loopback (default 11434) |
| `thirdparty_owui_url` | The laptop's Open WebUI entry point |
| `owui_origins` | The Open WebUI origins (scheme, host, port) whose pages may call this server; no other origin gets CORS headers |
| `members` | `owner/repo` list: last default-branch workflow run, newest release (a pre-release is shown as `<tag> (pre-release)`), open PR and issue counts |
| `handoff` | `{repo, issue, comment_id, first_column}`: the handoff table (first column and a trimmed status) |
| `billing` | `{user, included_credits}`: this month's Copilot usage (credits, gross, net) and the credits left |
| `requirement_sources` | `[{repo, path, status_column}]`: requirement files whose rows are counted by state; `status_column` is optional (default `Status`, any case) |
| `serve_port` | The local port, 1024–65535 (default 8765) |
| `persona_ollama_url` | Optional; the Ollama the persona uses (e.g. `http://<workstation>:11435`); default `workstation_owui_url`'s host with `workstation_ollama_port` |
| `persona_model` | Optional; the persona's model (default `qwen3:8b`) |
| `persona_canonical` | Optional; `true` maps the [canonical folder](#canonical-capture) into the sandbox and asks the persona about it (default `false`) |
| `display` | `full` (default) or `public`: `public` shows the [public view](#public-view) on every surface: the page, `status.json`, the files and the command line |
| `public_aliases` | Optional; `{"owner/repo": {"name": "...", "abstract": "..."}}`: in the public view, the repository shows as `name`, with `abstract` (optional, one line) beside it; see [private repositories](#private-repositories-in-the-public-view) |

`gh` must be logged in as you (`gh auth status`); the concentrator ignores `GH_TOKEN` and `GITHUB_TOKEN`.

## Sandbox

Both sandbox entries use one `.wsb`, written beside the configuration each time an entry runs. It always has networking on, vGPU,
clipboard, printer, audio and video input off, a protected client and 4096 MB, and its logon command opens Edge at
`workstation_owui_url` exactly as before. When the sandbox kit is cached and verified and VS Code and Node are found on the laptop, it
also maps:

| Laptop folder | In the sandbox | Access |
|---|---|---|
| `%LOCALAPPDATA%\Ecosystem\sandbox-kit` | `C:\kit` | read-only |
| The VS Code program folder | `C:\Tools\VSCode` | read-only |
| The Node program folder | `C:\Tools\node` | read-only |
| `%LOCALAPPDATA%\Ecosystem\sandbox-exchange` | `C:\exchange` | read-write |
| `%LOCALAPPDATA%\Ecosystem\canonical`, only while `persona_canonical` is `true` | `C:\canonical` | read-only |

Nothing else is mapped: the laptop holds customer data. A folder that is a drive root, a whole profile, `Program Files`, Windows or
TEMP, or that contains the `Ecosystem` data folder, is never mapped. The logon script then checks every kit file against the manifest,
installs the Benchmark Actor extension (with VS Code's AI features and welcome screens off), lbabus and a key-only `sshd` reachable
only from the laptop. Without the kit, or without VS Code or Node, the entry still opens the workstation Open WebUI and skips the rest.
With `persona_canonical` true and no built canonical folder, it says so and opens the sandbox without `C:\canonical`.
The Workstation entry never downloads; the persona entry does.

## Benchmark Actor persona

*Benchmark Actor Persona (Sandbox)* (or `python -m concentrator persona`):

1. Fetches the sandbox kit if it is missing, from the official GitHub release assets pinned by size and SHA-256 in
   [`sandbox-kit.json`](sandbox-kit.json): the Benchmark Actor VSIX, Win32-OpenSSH and `lbabus` (self-contained, so no .NET runtime).
   On a transient HTTP or transport error, it makes up to three attempts from the original release URL, waiting one second before
   the second attempt and two before the third. The console timestamps each attempt. A size or hash mismatch, or a redirect away
   from HTTPS, stops the run immediately; no unverified download is used.
2. Creates the key `%LOCALAPPDATA%\Ecosystem\secrets\sandbox_ed25519` (empty passphrase) only if it is missing.
3. Attaches to the open sandbox when its exchange heartbeat is alive, or starts one. A sandbox that is not ours (no heartbeat) is
   reported plainly and fails within 90 s. The kit scripts are written only when they differ; an open sandbox holds them, so if they
   changed (for example after an upgrade) the run says "close the sandbox and run again; kit scripts changed" and fails. Likewise, if
   the folders the sandbox maps changed while it is open (for example `persona_canonical` was turned on), the run leaves the `.wsb` as
   it is, says "close the sandbox and run again; the folders it maps changed" and fails.
4. Over SSH, runs the bridge self-test and the prompt "Show the benchmark series" with `persona_model`, then compares the viewer's
   `seriesHash` with a direct `get_benchmark_series` call.
5. With `persona_canonical`, checks `C:\canonical\summary.txt` in the sandbox against the SHA-256 in the canonical folder's
   `manifest.json`, then asks the persona for up to three findings about it (see [Canonical capture](#canonical-capture)) and prints
   the answer. A missing or changed file, a failed bridge run or an empty answer fails the run.
6. Prints the sandbox IP, both receipts, the match line and `RESULT: PASS` or `RESULT: FAIL`, then waits for Enter.

## Canonical capture

The operator declared one LabVIEW Benchmark Actor capture canonical, so that the persona can find problems in its source
(ecosystem#24; approved item by item on ecosystem discussion #25: D1, D2 (a), D3b). `canonical` builds its derived files on the laptop,
in `%LOCALAPPDATA%\Ecosystem\canonical`:

```
ecosystem-status.cmd canonical --run <capture run folder> --verdict <stage6-verdict.json> --dett-events <dett-events.json>
```

`--run` is the capture's run folder, named `run-<UUID>` as the Benchmark Actor names it: `resources.jsonl`, `gpu.jsonl`, and in
`NITraces` exactly one DETT `.det` and exactly one NI I/O Trace `.xml` export (any other file there is ignored). `--dett-events` is
what the Benchmark Actor's `experiments/dett-timing/dett-events.mjs` printed for that `.det` (`node dett-events.mjs <trace.det>`); it
must have read the whole `.det`, which the build checks against the file's size, and each event must be the `.det`'s own message at
the same position (event type and subtype, thread ID, call chain ID and time stamp). DETT saves its whole message buffer, so the
`.det`'s filled message slots must come first and only empty slots may follow them. `--utc-offset` is the laptop clock's offset during
the capture (default: this PC's at the first DETT event).

| File | Holds |
|---|---|
| `dett-events.json` | Each DETT event's index, event type and subtype, thread and call chain IDs, and time (`timeStamp`, `epochUs`, `epochMs`) |
| `ni-io-trace-calls.jsonl` | Each NI I/O Trace call's type, name, thread ID, VISA resource name (`COMn` or `ASRLn::INSTR`, otherwise null), status, and start and end time |
| `stage6-verdict.json` | The capture's stage 6 verdict, unchanged |
| `resources.jsonl` | CPU and disk busy, RAM in use and each disk's read and write MB/s; each disk is named by its position (0, 1, ...) |
| `gpu.jsonl` | Each GPU's utilization, memory, power and temperature |
| `summary.txt` | The persona's question material: counts, times and percentiles computed from the files above only, including the longest time with no NI I/O Trace call running between the first and last DETT event; each line names its source by a fixed label (`NITraces/*.det`, `NITraces/*.xml`, or the file's own name) and gives the SHA-256 of that source |
| `manifest.json` | Every file's size and SHA-256, and the label, size and SHA-256 of the source it came from |

The verdict is copied byte for byte once every field in it is checked to be one a stage 6 verdict has (a field that appears twice is
refused) and every text in it to be one a stage 6 verdict can hold. From every other source only these keys are kept, and every kept
value must be a number or a plain token, so no path, file name, machine or application name, window title, process ID or serial buffer
reaches the folder. A source that is missing, has another form, or holds anything else stops the build with `CanonicalError` and leaves
the previous folder as it was. An open sandbox that maps the folder holds it, so close the sandbox before you rebuild; otherwise the
build says "could not replace …, so … is unchanged; close the Windows Sandbox or any window that has it open, then run again". One
build runs at a time: it holds `%LOCALAPPDATA%\Ecosystem\canonical.lock`, and a second build stops
with "another canonical build is running". NI I/O Trace times are times of day; a capture that runs past midnight is placed on the
DETT events' days. With `"persona_canonical": true`, the folder is mapped read-only into
the sandbox and the persona's answer goes to `persona_model` on the workstation's Ollama (D2 (a)); a finding cites the source SHA-256
from the summary.

## Open WebUI tool

Open WebUI calls a *user* tool server from your browser, so it reaches this laptop's `127.0.0.1`:

1. Make sure `serve` runs (open *Ecosystem Status*) and that the Open WebUI origin, such as `https://chat.example`, is in `owui_origins`.
2. In Open WebUI open **Settings → Tools**, add a tool server with the URL `http://127.0.0.1:<serve_port>/openapi.json` (for example
   `http://127.0.0.1:8765/openapi.json`) and no authentication, and save.
3. In a chat, enable the tool; the model can call `getEcosystemStatus`.

The workstation's Open WebUI runs inside Windows Sandbox, which cannot reach the laptop's loopback, so add the tool in the laptop Open
WebUI.

## What is collected

Each collector has a timeout. A failure shows `unknown` with a one-line reason and never stops the others. Times are the laptop's local
time.

- **members**: `gh api` with your login. The release is the newest published one, pre-releases included (GraphQL's `latestRelease`
  skips pre-releases); drafts are skipped. While every release listed so far is a draft, older pages (100 each, at most 10) are read;
  past them the release is `unknown` with that reason.
- **handoff**: the issue body or comment of `handoff`.
- **billing**: `gh api /users/<user>/settings/billing/usage?year=Y&month=M`, products matching `copilot`.
- **workstation**: one `ssh -o BatchMode=yes -o ConnectTimeout=8 <alias>` with read-only commands (`systemctl is-active` of Open WebUI,
  `systemctl list-units 'postgresql*'`, Ollama's version over the workstation's loopback, `df -h /`), and an HTTP GET of
  `<workstation_owui_url>/api/version` from the laptop. It never writes, restarts or connects to PostgreSQL. If Ollama does not answer,
  the reason names the port and curl's exit code (7: nothing answers on that port; check `workstation_ollama_port`).
- **laptop**: Windows Sandbox present, `docker desktop status` (never starts Docker Desktop), Ollama at `127.0.0.1:11434`, Python's
  version, and whether `thirdparty_owui_url` answers.
- **requirements**: each file through `gh api repos/<repo>/contents/<path>`; rows whose state starts with Verified, Partial, Planned,
  Implemented or specified. In each table the state is read from the column named `status_column` (default `Status`, matched in any
  case); a table without that column uses its first column whose filled cells mostly start with one of those states, such as a
  `Verification` column with cells like `Verified: ...` or `Planned: ...`. A file where no table has such a column is `unknown` with
  that reason, not 0 rows. The page shows which column was counted.

In the full view, every `unknown`, whether a whole section or a single value inside one, carries a one-line reason. Each workstation
and laptop value has its own `ok` or `unknown` state: the Open WebUI unit is `ok` only when `systemctl is-active` prints `active`, each
PostgreSQL unit only when it is `active`, and no PostgreSQL unit at all is `unknown` ("no postgresql unit").

## Public view

For an audience, set `"display": "public"`, or open `http://127.0.0.1:<serve_port>/?view=public` (also `/status.json?view=public`).
The query only narrows: with `display` set to `public`, `?view=full` still shows the public view. The collectors and
`/openapi.json` do not change; the view is made when the page and the JSON are written.

| Section | Public view |
|---|---|
| members, requirements | As in the full view (counts and states), but a private repository shows as its alias or `PRIVATE_n` (below), and its release only as `yes` or `none` |
| billing | Only the level, no figures: `ok`, `warn` (80% of `included_credits` used) or `over` (more than `included_credits` used, or a net amount above 0) |
| handoff | The heading "Handoff (<shown name of the handoff repository>)", without the issue number, then only the Stream and State columns, without the issue or comment it comes from; links become `[link]`, addresses `[address]` and long ids `[id]` |
| workstation | Open WebUI, PostgreSQL and Ollama as `up`, `down` or `unknown`, with the version when up, for example `Open WebUI 0.13.4: up` |
| laptop | Windows Sandbox, Docker Desktop, Ollama, Python and Laptop Open WebUI, in the same way |

No host, address, port, unit name, ssh alias, URL or reason text from the workstation or the laptop appears; a section that could not
be collected shows `unknown` with "details are hidden in the public view".

### Private repositories in the public view

Every repository the public view would print (members, requirement sources, the handoff, and any `owner/repo` of the same owners in
a text) is shown as follows:

- listed in `public_aliases`: its `name`, with its `abstract` as small text and a tooltip beside it;
- not listed, and `gh api repos/<owner/repo> --jq .visibility` answers `public`: its own name, as in the full view;
- not listed, and the answer is `private` or `internal`, or there is no answer (any error or timeout): `PRIVATE_1`, `PRIVATE_2`, ...
  in configuration order, with no abstract.

A masked repository's `owner/repo` and its bare name, in any case and also inside a dotted or hyphenated identifier (`Name.Data`,
`name-v1`), become its shown name in every text, with any `#number` after them. Since a text cannot say which repository a number
belongs to, PR, issue and comment numbers become `[number]`, long ids `[id]` and links `[link]`; open PR and issue counts stay.
A repository of any other owner written as `owner/repo#number`, or as `owner/repo` in the handoff, is masked the same way
unless GitHub says it is public. The view never links to a repository. The visibility answers are cached
for an hour (a failed lookup is asked again after five minutes). The full view is unchanged. For example:

```json
"public_aliases": {
  "example-owner/member-example": {"name": "PROJECT_EXAMPLE", "abstract": "One line that tells an audience what the project is"}
}
```

Keep the aliases and abstracts in your local `concentrator.json` only.

## Build the installer kit

From a clean checkout of the commit to release (the folder name is the first 12 hex digits of that commit):

```
python -m concentrator.kit build --out kit-concentrator\<12-hex commit> --release-tag concentrator-v0.3.0
python -m concentrator.kit verify kit-concentrator\<12-hex commit>
```

It downloads the NSIS 3.13 zip pinned in `installer/pins.json`, checks its sha256, compiles `nsis/concentrator.nsi` with the pinned
defines, script commands and flags, and writes `concentrator-installer.exe` and `SHA256SUMS`. It installs nothing. The build runs only
from the checkout that holds the code being run, which must be clean; there is no `--repo` option to build another checkout, so the
script, the pins, the version and the build code all come from the commit that names the kit folder. `makensis` runs with `-NOCONFIG`,
so no `nsisconf.nsh` outside the checkout is read. A release attaches both files to the tag `concentrator-vX.Y.Z`.

## Release

Releases of this repository are immutable once published, so every asset goes on the draft first. Each versioned release
(`vX.Y.Z` or `concentrator-vX.Y.Z`, with an optional `-suffix`) also carries `ecosystem-requirements.json`, the public requirements snapshot, with its line in `SHA256SUMS` (SYS-REQ-067, ecosystem#89). Release
the head of `main`: the snapshot reads this repository at the head of its default branch.

1. Create the draft at that commit with the kit's two files; `SHA256SUMS` must be one of them, because `attach` refuses a draft
   without it and never creates one:
   `gh release create concentrator-vX.Y.Z --draft --target <40-hex commit> --title concentrator-vX.Y.Z kit-concentrator\<12-hex commit>\concentrator-installer.exe kit-concentrator\<12-hex commit>\SHA256SUMS`.
   `--target` must be the full commit, not a branch name. The tag must not exist yet, or must already point at that commit:
   publication uses an existing tag's commit, not `--target`.
2. Dispatch the snapshot workflow on the same commit: `gh workflow run requirements-snapshot.yml --ref main -f release_tag=concentrator-vX.Y.Z`.
   Its `attach` job, the only one that can write, refuses unless the tag is a versioned release tag (checked before any API call),
   exactly one release has that tag, it is a draft that carries `SHA256SUMS`, the tag (if it exists) points at the run's commit or
   else the draft's target is exactly that commit, and no member of the snapshot is `unknown`. It prints the draft's `SHA256SUMS`,
   appends the snapshot's line (the installer's line keeps its bytes), uploads `SHA256SUMS` first and then
   `ecosystem-requirements.json`, in two calls, each only if its bytes differ from the draft's.
3. Check the draft: `gh release view concentrator-vX.Y.Z --json assets --jq '.assets[].name'` lists the three files. Download them into
   a folder named by the 12-hex commit and run `sha256sum -c SHA256SUMS` and `python -m concentrator.kit verify <folder>`; `kit verify`
   accepts the snapshot's one line.
4. Publish: `gh release edit concentrator-vX.Y.Z --draft=false`. The workflow's `verify` job, which runs for tags that start
   with `v` or `concentrator-v` and fails any that does not match the full pattern, then downloads the two files with a
   read-only token and checks the snapshot's line, its schema and public scope, that its members are exactly the public members of
   `requirements/sources.json`, each once with a full commit (40 or 64 hex digits) and none `unknown`, and that this repository built
   it from the commit the tag resolves to. It fails loudly and writes nothing.

A dispatch, or a rerun of the whole workflow, builds the snapshot again with a new `builtAt`, so `attach` refuses it as a conflict when
the draft already carries a snapshot. Delete that asset (`gh release delete-asset concentrator-vX.Y.Z ecosystem-requirements.json`) and
dispatch again; the new line then replaces the stale one in `SHA256SUMS`. Rerunning only the failed jobs reuses the built snapshot and
uploads nothing that the draft already has: if the snapshot's upload failed, its line is already in `SHA256SUMS`, so the rerun uploads
only the snapshot. `gh release upload --clobber` deletes an asset before it uploads the new one; if an upload of `SHA256SUMS` failed
after that delete, `attach` refuses the draft as having no `SHA256SUMS`. Restore the file from the bytes that the failed attempt printed
in its log (`gh release upload concentrator-vX.Y.Z SHA256SUMS`) and rerun the failed jobs.
