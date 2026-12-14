# The filing kit

The filing kit (ecosystem#106) is a per-machine installer that sets up a Windows PC to file LabVIEW benchmark captures with the
LabVIEW Benchmark Actor (LBA). The LBA side, which reads `filing.json` and the inventory (labview-benchmark-actor#247), is not part
of this kit. LBA after 3.1.0 also reads this kit's receipt whenever it uses the kit's files, and refuses filing unless the receipt
records every prerequisite as met (labview-benchmark-actor#259). LBA 3.1.0 and earlier do not read the receipt, and neither does a
later LBA whose `machineSbomCopies` setting lists the copies while no inventory exists; there, check the receipt before every
filing (see "The refusal path").
Requirements: INST-REQ-109 to INST-REQ-118 in
[docs/installer-spec/srs.md](../docs/installer-spec/srs.md).

## What it does

The kit runs elevated (HKLM, all users) and does these steps in order:

1. **Detect.** Every external program has a time limit, gets no console input and runs with `VIPM_NONINTERACTIVE=1`, because VIPM can
   hang after GUI use. The helper runs elevated, so VIPM, Git and Node are started only from Program Files or a folder an HKLM key
   names, never found through PATH. Program Files, the System folder (PowerShell, msiexec, taskkill) and ProgramData are the folders
   Windows reports (known folders), never `ProgramW6432`, `ProgramFiles`, `SystemRoot` or `ProgramData` from the environment, which
   the user who starts the kit can set. For the same reason no child, taskkill included, gets a variable that makes it load or run
   code the user chose: .NET profilers, runtime settings and startup hooks (`COR_*`, `CORECLR_*`, `COMPLUS_*`, `DOTNET_*`),
   `PYTHON*`, `NODE_OPTIONS`, OpenSSL's (`OPENSSL_*`: the file `OPENSSL_CONF` names can load any DLL, at `import hashlib` even under
   `python -E`) and Git's (`GIT_*`, `GCM_*`, `SSH_ASKPASS`, `SSLKEYLOGFILE`). A Windows PowerShell child gets `PSModulePath` set to
   its own module folder under the System folder, because without it, or with the machine's default, Windows PowerShell searches the
   user's Documents module folder first. The installer removes the same variables, and sets the same `PSModulePath`, before it starts
   the bootstrap ([nsis/environment.nsh](nsis/environment.nsh); INST-REQ-124), whatever the length of a name or a value. The
   installer is 32-bit, and the 32-bit Windows PowerShell searches the Documents folder first even with that value, so the installer
   starts the bootstrap in the 64-bit one. The installer gives its two launches, of the bootstrap and of the helper, no limit of its
   own: each of them limits every program it starts and every download (the bootstrap's taskkill included), and nsExec's `/TIMEOUT`
   would limit only a silence and end only the child it started. The account-name lookup (below) runs inside the helper, not as a
   program, and can wait for Windows' own network time-out.
   - **VIPM.** The kit reads the edition and activation with `vipm --json about`. Community Edition, or no VIPM, is "not Pro".
     Community answers with exit code 6, because `--json` needs Pro. Setting `VIPM_COMMUNITY_EDITION=1` forces Community, which
     is how to test this path.
   - **LabVIEW 2026 Q3 64-bit.** The kit reads `HKLM\SOFTWARE\National Instruments\LabVIEW\26.0` in the 64-bit view. LabVIEW
     counts as present only when `Version` starts with `26.3.` and `LabVIEW.exe` exists. The kit never reads `SerialNo`,
     `RegisteredOwner` and `RegisteredOrganization` into a result. It keeps `Type` (Pro or Eval) as advisory only.
   - **LabVIEW activation.** Activation is proven only by a known-answer probe: `LabVIEWCLI -OperationName RunVI` on the kit's
     own `probe\activation-probe.vi` with 20 and 22 must exit 0 and print 42 as a complete number on a line of its own: -42, 42e3, or a 42 inside other text, do not count. No LabVIEW or LabVIEW CLI on Windows ships
     such a VI, so the installer puts it in `filing\probe` under the install folder, and `pins.json` pins its size and sha256: the
     kit runs it only while it still matches them (ecosystem#181). The VI follows the LabVIEW CLI's RunVI connector pane (the
     default 4×2×2×4 pattern, with a `1D array of String` input top left and the `I32` return code and `String` output first and
     second in the right column, all three Recommended: a Required terminal makes RunVI fail with LabVIEW error 1031), adds the
     last two arguments and returns their sum as its output. It is saved by LabVIEW 2026 Q3 with its compiled code in the file.
     The kit calls `LabVIEWCLI -OperationName RunVI -VIPath <VI> -LabVIEWPath <LabVIEW.exe> -PortNumber 3363 20 22`, with
     `-OperationName` first as in the CLI's usage line. The probe's state is `passed`,
     `failed` (timeout, exit-code or wrong-answer) or `not-run`. It is `not-run` when LabVIEW is absent, when LabVIEWCLI is
     missing, or when the VI is missing or changed (`probe-vi-missing`, `probe-vi-size-mismatch`, `probe-vi-sha256-mismatch`).
     After those checks and before the call, the kit reads `LabVIEW.ini` beside the target's `LabVIEW.exe`: the CLI reaches
     LabVIEW only through VI Server TCP/IP, and without it every call fails with error -350000, which looks like a slow start
     (ecosystem#183) but is a setting (ecosystem#187). The INI's `[LabVIEW]` section must set `server.tcp.enabled` to `True` (in any
     case, spaces around it ignored), and `server.tcp.port`, 3363 when absent, must equal `labview.probe.portNumber`. Otherwise
     the kit does not call the CLI, and the probe is `not-run` with `vi-server-tcp-off`, `vi-server-port-mismatch`, or
     `labview-ini-unreadable` (missing, unreadable, larger than 1 MiB or not an INI). The kit never edits `LabVIEW.ini`, which
     is LabVIEW's own configuration, so this is a prerequisite: in LabVIEW, enable TCP/IP in Tools » Options » VI Server with
     port 3363, click OK and quit LabVIEW, then run the kit.
     The CLI starts LabVIEW when it is not running and leaves it running, also after a probe that passed (ecosystem#183). So just
     before the call the kit reads Windows' process list and records in `labviewWasRunning` whether the target's `LabVIEW.exe`,
     matched by its full path in any case, is running: `true`, `false`, or `null` when Windows did not list the processes.
     Another LabVIEW version never counts. After the call, whatever its outcome, the kit closes only a target LabVIEW that was
     not running before and is running now: `LabVIEWCLI -OperationName CloseLabVIEW -LabVIEWPath <LabVIEW.exe> -PortNumber 3363`,
     bounded by `labview.probe.closeTimeoutSeconds` (60), after which it looks once a second, for at most as long again, whether
     the process has gone. It never ends a process itself. `labviewClose` records the outcome: `closed`; `close-failed` (the
     close did not exit 0) or `still-running` (it did), both of which leave LabVIEW running; `not-started-by-probe` (it was
     running before the call, so it is the user's and stays open); `not-running` (nothing to close); `process-list-failed`
     (without the list before or after the call, the kit cannot tell the user's LabVIEW from the probe's, so it closes nothing);
     or `not-run` (the CLI was not called). The close changes neither the probe's state nor `prerequisitesMet`.
     On a cold start the CLI waits for LabVIEW for `AfterLaunchOpenAppReferenceTimeoutInSecond` seconds (NI's default is 60) and
     then fails with error -350000, while LabVIEW keeps starting (ecosystem#183). So when the call fails with -350000 in its
     output, the kit makes the same call exactly once more, with what is left of `labview.probe.timeoutSeconds` (300), which
     bounds both calls together; the second call's outcome is the probe's. `retry` records `retried`, `no-time-left` (nothing
     was left), `not-needed` (the first call did not fail that way) or `not-run` (the CLI was not called). On a PC whose LabVIEW
     needs longer to start, the operator raises `AfterLaunchOpenAppReferenceTimeoutInSecond` in `LabVIEWCLI.ini`, beside
     `LabVIEWCLI.exe`. The installed file may have more than one `[LabVIEWCLI]` section, so set it in each. The kit never edits
     `LabVIEWCLI.ini`, which is NI's configuration.
   - **Runtimes and tools.** The kit also detects Node (24 or later), Python (PEP 514 registry), Git and the system-wide VS Code.
2. **Install what is missing.** NI products are never installed: they are only detected.
   - **VS Code.** The kit installs VS Code with its system installer, run silently.
   - **Node.** The kit installs Node 24 from its MSI, for all users.
   - **Git.** When no Git is found in Program Files, the kit installs Git for Windows from its pin, for all users.
   - **LBA.** The kit does not install or check the LBA extension. VS Code extensions are per user, and the kit runs elevated, so an
     install would land in the administrator's profile. The receipt records `extension` as `skipped`. Each user installs LBA from
     their own VS Code session: `code --install-extension svelderrainruiz.labview-benchmark-actor`, or the Extensions view.
   - **Downloads.** Every download is pinned in [pins.json](pins.json) by https URL, size and sha256. The kit deletes a download
     that does not match its pin and does not run it. Each download, all its attempts together, gets at most 30 minutes, however
     slowly the data arrives (a 2-minute limit per read alone would let a server that sends a byte now and then hold the kit). Past
     that the step fails with `download-timeout`, also when the time runs out inside the last attempt. Connecting, a proxy's reply to CONNECT, the TLS handshake and every read of the status line, the headers and
     the body wait at most for the time left; only resolving the server's name is outside the 30 minutes, and Windows bounds that
     itself. The helper downloads each installer into a new folder with a random name in `%ProgramData%\VITechnologies\ecosystem\downloads`,
     which only administrators can change. Like the root, `downloads` and each download's folder get the kit's allowlist (owner
     Administrators, inheritance off) in the call that creates them, so neither takes the creator's default owner and permissions
     when the root's entries do not inherit. An existing `downloads` folder that is not admin-only with inheritance off, or a file or
     link in its place, stops the run before anything is downloaded; only that admin-only check looks at `downloads`, and it refuses a
     link before reading anything through it, so a link to a share is never followed. A download's folder that cannot be made so
     fails the step with `download-folder-failed` before anything is downloaded. Installers are not downloaded into the user's
     temporary folder, where a process the user runs without elevation could swap the file between its check and its run. Just
     before an installer runs, the
     helper checks its size and sha256 again (the step fails with `changed-before-run` if they differ), and it deletes the installer
     and its folder afterwards, whether it ran or not. With a folder of its own, two setup runs at once never remove or replace each
     other's installer; a folder left by a run that was stopped stays until it is removed by hand. Each download is written to a new file: whatever is at its path is removed first, so a hard link or a
     file left there with its own permissions is never written through, and the step fails with `destination-not-removable` if it
     cannot be removed.
   - **Python.** Before the helper runs, the NSIS kit installs the pinned Python 3.14 for all users when the machine has none. The
     script is [nsis/bootstrap-python.ps1](nsis/bootstrap-python.ps1). It does not add Python to PATH. It downloads into a new folder with a random name in Windows' own `Temp` folder, created with Administrators as owner and Administrators and SYSTEM as its only entries, after checking that no other account can replace what `Temp` holds; it exits 45 if it cannot make that folder, which is what happens when it runs without elevation. It hashes the installer just before running it and deletes the folder at every exit; an error that stops it after the folder is made (the hash, or a start that application control refuses) ends with exit 43. The download gets at most 30 minutes in all (exit 41 past that), headers and every read included. The Python installer runs inside a Windows Job object and gets at most 30 minutes; after that the script ends the job, which ends the installer and every process it started, and waits up to 30 seconds until the installer has exited and the job is empty, then exits 44 (ecosystem#159). When Windows gives the script no Job object, the script ends the installer's process tree with taskkill, which gets 30 seconds, and then the installer itself, which gets 30 seconds more to exit, and exits 44 only when taskkill succeeded and the installer has exited. When a process of the job, or the installer, is still there after the limit, or taskkill did not succeed, the script exits 46 instead (the installer, or a process it started, may still be running). Either way the kit stops.
3. **Clone the plugins copies.** The kit clones the labview-icon-editor (IE) and actor-framework (AF) copies to
   `%ProgramData%\VITechnologies\ecosystem\plugins\<name>`. Each copy is checked out detached at its pinned commit.
   - The helper runs elevated, so it first walks the folder chain from `%ProgramData%` (checked before anything is created below it: no reparse point, owned by Administrators, SYSTEM or TrustedInstaller, and no other account may replace a folder below it; a refusal names the reason, such as `base-owner`) down to `VITechnologies\ecosystem`. It creates each missing folder with a protected allowlist in the same call (owner Administrators; Administrators and SYSTEM full control, Users read and execute, inherited by everything below), so no other account can write to it, or turn it into a mount point while it is empty, between its creation and its check. It refuses to run if a folder below `%ProgramData%` is a reparse point, is not owned by Administrators, SYSTEM or TrustedInstaller, or lets another account write to it, or if the root's allowlist is not protected; an existing folder is refused, never re-permissioned. It runs Git on an existing copy only when its metadata is its own `.git` folder (a `.git` file or a `.git\commondir` pointing elsewhere is refused as `untrusted-indirect-git`) and the whole copy, every worktree file and `.git` included, is owned by Administrators, SYSTEM or TrustedInstaller, grants no other account write access and holds no reparse point; otherwise the copy is left alone and not listed (`untrusted-owner`, `untrusted-writable` and so on). What is at a copy's path is read without following links: a link or junction there is refused as `untrusted-reparse-point` without anything behind it being looked at, and nothing below a copy (its `.git`, `commondir` or `index`) is looked at before the whole copy passes that check. Every Git call runs without inherited `GIT_*`, `GCM_*`, `SSH_ASKPASS` or `SSLKEYLOGFILE` variables and with an empty `GIT_ASKPASS` (so no askpass program runs as administrator), without user (global) configuration, with no hooks or fsmonitor and, for the clone, no template. A copy with no index (a clone whose first checkout failed, timed out or was killed, possibly leaving `.git\index.lock` and part of the files) is deleted and cloned again only after its origin matches the pinned repository and it passes the same admin-only check; deletion never follows any link (a reparse point anywhere stops it). An index-less copy with another or no origin is left untouched. If deletion fails, the copy is `repair-failed` and is not listed. If the `receipts`, `sbom`, `plugins` or `downloads` folder is not admin-only, or a file or a link (even a dangling one) is in its place, the run stops with exit 3 before writing anything, and the log names the reason (`owner`, `writable`, `not-a-folder`, `reparse-point` and so on; a file or a file symbolic link in place of `downloads` is logged as `error`, because only the admin-only check looks at it).
    Every folder the kit makes below the root (`receipts`, `sbom`, `plugins` and `downloads`) gets that allowlist in the call that creates it, so none takes the creator's default owner and permissions (ecosystem#120). The allowlist also carries an `OWNER RIGHTS` entry (read and execute) that everything below inherits: it replaces the implicit rights of whoever owns a folder or file below the root, so the owner of the installer file, of a receipt or of anything Git writes cannot re-permission it. A `receipts`, `sbom` or `plugins` folder that exists with inherited entries, as one made by an earlier version of the kit, is refused with `could not be made admin-only (inherited)`, never re-permissioned.
   - If a copy already has local changes (untracked files included) or another origin, the kit leaves it untouched and does not list it.
   - Git is looked for in Program Files only, never on PATH. When no Git is found there, the kit installs the pinned Git for Windows
     for all users, checked against its pin before it runs like the VS Code and Node installers. When that install fails or Git is
     still not found afterwards, no copy is made and the kit ends with exit code 3 (`git-missing`).
4. **Write three files** under `%ProgramData%\VITechnologies\ecosystem`. The kit writes a file only when its content changed, so a
   rerun on the same machine is byte-identical and touches nothing.

| File | Content |
|------|---------|
| `receipts\detection.json` | Schema `ecosystem-filing-detection@1`. Holds the VIPM edition and activation, the LabVIEW installs, the probe (with `labviewWasRunning`, `labviewClose` and `retry`, see above), the Node, Python, Git and VS Code versions, the extension (always `skipped`, see above), `filingJson` (`current`, or `not-written` with reason `no-plugins-copy-ready`), each step's final state (`vscode`, `node`, `git`, `extension` and `pluginsCopies`: `ready`, `failed` or `skipped`, never whether this run installed it, so the rerun is identical), and `capabilities`, with `prerequisitesMet` and `refusalReasons` (`vipm-absent`, `vipm-not-pro`, `labview-absent`, `labview-activation-not-proven`). It holds no serial, installation id, user name, path or time stamp. |
| `filing.json` | `{ "schema": "ecosystem-filing@1", "pluginsCopies": ["<abs path>", ...], "labview": "2026 Q3 64-bit" }`. It lists only the copies that are ready at their pinned commit, and never an empty list (LBA rejects one): when no copy is ready, the kit neither writes nor replaces `filing.json`, leaves an existing one as it is, records why in the receipt and exits 3. |
| `sbom\inventory.cdx.json` | CycloneDX 1.5. Subject 2: the plugins copies at their commits (purl and VCS reference). Subject 3: the installed programs of the machine's uninstall registry (name, version and publisher only). Subject 4: this kit (name, version and the sha256 of the exe that ran: the helper reads the file at the kit's path while the kit runs, and the kit, like every NSIS installer, holds that file open from before its first instruction until it exits without letting it be deleted, so no other process can rename, replace or delete it in between). It has no time stamp and a serial number derived from its content. |

### Redaction

Before anything is written, the kit removes these values from the inventory and the receipt:

- user-profile paths: `C:\Users\...`, `%USERPROFILE%`-style variables, and the full folder of every profile in the profile list, relocated ones such as `D:\Profiles\<name>` included;
- licence-key and serial-number shapes in any case (a lower- or mixed-case one needs a digit and a letter beyond `f`, so the kit's own lower-case commits, sha256 digests and uuids stay; a licence-key shape that holds an upper-case key, such as `abcg1-ABCD-EFGH-1234`, is redacted whole), NI's serial shape (as in `M12X34567`, in any case), and every serial or licence value that the NI registry tree or the uninstall entries record. Recorded values and licence-key shapes are found in the same text and taken off together, so where they overlap neither is left: a recorded value that is one group of a key (`EFGH` in `ABCD-EFGH-IJKL-MNOP`) takes the whole key, a key inside a longer recorded value takes the rest of the value, and a recorded value joined to a key's first or last group (`XSECRET` in `XSECRETABCD-EFGH-IJKL-MNOP` or `ABCD-EFGH-IJKL-MNOPXSECRET`) does not hide that group, because a recorded value's end may also start a key and its start may end one, while another recorded value inside the same key (`EFGH` in `XSECRETABCD-EFGH-IJKL`) leaves the key whole, and so do values whose edges split one of a key's groups between two runs of the key's shape (`E-FGHI-JK` and `OP-QR` in `ABCDE-FGHI-JKLMNOP-QRST-UVWX`). Every occurrence of a recorded value is found, overlapping ones included, so values that overlap leave nothing of either (`AAAA` in `AAAAAA`, or `ABCD-EF` and `EF-GHIJ` in `ABCD-EF-GHIJ`), and a recorded value that begins a longer one still ends a key or serial where it ends, as it does when it is recorded alone (with `XSECRET` and `XSECRETAB` recorded, `XSECRETABCD-EFGH-IJKL` is redacted whole). A recorded value's start may also end a serial shape and its end start one, so a value inside a serial takes the whole serial (`1234` in `QRSTUV1234`, `4567` in `M12X34567`). Next to a recorded value this errs on the safe side: a run in a key's shape counts whole, so lower-case or hex groups joined to an upper-case key across a value's hyphen go with the key (with `b-ee` recorded, `ARUP-GGVG-YHWJb-eeef-bdfe` is redacted whole), and letters and digits that make a serial or key only up to a value's edge go too (with `60A543` and `06f0-d` recorded, `A60A5432706f0-d9b64e5b` gives `[redacted][redacted]9b64e5b`). A shape ends where no letter or digit follows, and `_` counts as a separator, so a key in `LICENSE_KEY_ABCD1-EFGH2-IJKL3` or `ABCD1-EFGH2-IJKL3_activation.lic` is redacted and the `_` and the text beyond it stay. A part of a name joined by `_` is therefore judged on its own: `MB_DEFBUTTON2` becomes `MB_[redacted]`, as `DEFBUTTON2` alone would;
- the PC's account names of any length, read from the profile list and the current user. A profile is a person's unless its SID is a system or service one (LocalSystem, LocalService, NetworkService, service, IIS app pool, virtual machine, window manager and font driver accounts), so a person whose profile folder is called `Public` or `Default` has that name and folder redacted too. For each person, the kit takes the folder name; the name without a suffix Windows added because the folder existed already (`kwong.CONTOSO`, `kwong.CONTOSO.000` and `kwong.000` also give `kwong`; only `.000`-style counters and the `USERDOMAIN` or `COMPUTERNAME` the kit runs under are taken off, so `j.doe` is never cut to `j`; the kit runs elevated, so `USERDOMAIN` is the elevating account's domain, which is the computer name when a local administrator elevates the kit on a domain-joined PC); and the account name Windows records for the profile's SID (`LookupAccountSidW`), which also covers an account renamed after its folder was made and a folder behind another domain's suffix (`ann.FABRIKAM` gives `ann`). For a domain account, that lookup may ask the domain controller, and Windows documents that a network time-out can end in a SID it cannot map, so on a PC away from its domain each domain profile with no cached name may add such a wait (not measured yet). A SID Windows cannot map (a deleted account, or a domain account with no cached name and no reachable controller) adds no name, so a bare name is then not found behind another domain's suffix, nor behind the PC's own domain when a local administrator elevated the kit. Short bare names err on the safe side: profiles such as `git.000` or `labview.000` make `git` and `labview` account names, so the inventory shows `Git` as `[redacted]` and `NI LabVIEW 2025 Q3 (64-bit)` as `NI [redacted] 2025 Q3 (64-bit)`, as a profile folder named `git` always did; the kit's own values are unchanged. A sign-in name that is not the account name, such as an Entra ID user principal name (`alyson@contoso.com`, whose account and folder are both `AlysonCunningham`), is not looked for. An account name ends where no letter or digit follows, as a shape does, so `_` separates it too: `jdoe_admin` becomes `[redacted]_admin` and `x_jdoe_y` becomes `x_[redacted]_y`, while `jdoe2` and `xjdoe` stay. A `[redacted]` marker ends a name too, so names are taken off until nothing changes: with the accounts `jdoe_` and `admin`, `jdoe_jdoe_admin` becomes `[redacted][redacted][redacted]`. A value that would still change after 16 such passes, which only a chain built for it does, is replaced whole by `[redacted]`, so the work stays linear in the value's length. Account names are looked for in the values read from the machine, not in the kit's own values (reason codes, schema names and pinned ids), and never inside a `[redacted]` marker, so an account named `redacted` does not change text already redacted.

If the inventory still fails its CycloneDX structural check, or would still carry such a value, the kit writes nothing.

### What the kit never writes

The kit never writes LBA's `%LOCALAPPDATA%\...\machine.cdx.json`: LBA rebuilds that file at every capture Start and merges the
inventory into it. The kit never writes VS Code user settings either, nor LabVIEW's `LabVIEW.ini`, which the probe only reads.

### The refusal path

Without VIPM Pro, without LabVIEW 2026 Q3 64-bit, or when its activation probe did not pass:

- the receipt says so in `capabilities.refusalReasons`, and `capabilities.prerequisitesMet` is false;
- the kit still completes, writes `filing.json` and the inventory, and exits 0;
- LBA after 3.1.0 reads the receipt whenever it uses this kit's files (the copies come from `filing.json`, or the inventory is
  merged): it records the SBOM as absent and refuses filing unless the receipt records every prerequisite as met, and the reason
  names what the kit found, for example `the filing kit found: labview-absent` (labview-benchmark-actor#259). It also keeps its own
  check of the VIPM edition;
- LBA 3.1.0 and earlier, and a later LBA whose `machineSbomCopies` setting lists the copies while no inventory exists, do not read
  the receipt. They check only the VIPM edition they read themselves, so they do **not** refuse on `labview-absent`,
  `labview-activation-not-proven`, or `vipm-not-pro` for a Pro edition that is not activated. With those, check that
  `capabilities.prerequisitesMet` in the receipt is true before every filing, whatever LBA shows;
- the receipt is the kit's view as of its last run: after LabVIEW or VIPM is installed, removed, activated or deactivated, run
  the kit again. When the kit could not write `filing.json` or the receipt (exit code 3), the previous receipt stays beside the
  newer inventory (and `filing.json`); see exit code 3 below.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Every step is ready. This includes the refusal path. |
| 3 | A step failed: a download, an install or a copy. The receipt and inventory are still written, and `filing.json` too unless no copy is ready. Also 3 when the helper refused to write (a folder that is not admin-only, an inventory that fails its check) or a file could not be written: the log names each file written. The kit writes the inventory, then `filing.json`, then the receipt, and stops at the first file it cannot write, so a new receipt is never written before the files it describes; but when the receipt or `filing.json` cannot be written, the previous run's receipt stays beside newer files and can be stale. Run the kit again to repair. Before filing, check both of these: that the log ends its writes with `wrote: receipts\detection.json` or `unchanged: receipts\detection.json`, since otherwise the receipt is the previous run's and even a `filingJson.state` of `current` in it can be stale; and that the log has no `not written (no plugins copy ready; an existing file is left as it is): filing.json` line, or the receipt's `filingJson.state` is `current`, since when no copy is ready the receipt is new but `filing.json` is the previous run's (labview-benchmark-actor#263 makes LBA refuse its copies then). |
| 4 | The NSIS kit could not install Python 3.14. No receipt, `filing.json` or inventory was written, but the kit's files and its uninstall entry are already in place: run the kit again, or remove it with its uninstaller. |
| 5 | The NSIS kit could not clean the environment its children inherit (INST-REQ-124): Windows refused it the environment, the memory for a copy of a denied name, the removal of a denied name or the `PSModulePath` value. No child was started and no receipt, `filing.json` or inventory was written; as after exit 4, the kit's files and its uninstall entry are already in place. |
| 2 | Bad input: the pins or the arguments. Every pins value a command reads is checked against one declared schema (`PINS_SCHEMA` in `provision.py`) before anything runs: a missing key, a value of the wrong type or shape (a commit hash of 40 lower-case hexadecimal digits, an `https://` URL, a plain folder name, a version prefix of digits and dots, a non-empty list, or a string that holds no U+0000), a time limit that is not a positive number of seconds up to 86400, one day (`null`, 0, `NaN`, `Infinity`, `1e308` and an integer too large for a float included; on Windows a larger limit would wrap or mean no limit at all) or a file nested too deeply to read ends with one line that names the key or the file, for example `labview.probe.timeoutSeconds is not a positive number of seconds up to 86400`. Also 2, with a message, when `python -m filing detect` or `setup` runs in a 32-bit Python: the helper needs the 64-bit registry view and the 64-bit Program Files, which Windows reports only to a 64-bit process. |

## Build, check and run by hand

```
python -m filing.kit build --out kit-filing\<12-hex commit>
python -m filing.kit verify kit-filing\<12-hex commit>
python -m filing detect
python -m filing validate %ProgramData%\VITechnologies\ecosystem\sbom\inventory.cdx.json
```

- `python -m filing.kit build` compiles [nsis/filing.nsi](nsis/filing.nsi) with the pinned NSIS 3.13 of `installer/pins.json`. It
  builds only the checkout that holds the code you run, which must be clean, refuses when its build modules are imported from another
  folder, passes `-NOCONFIG` so that no `nsisconf.nsh` outside the checkout is read, and names the kit folder after the commit. The
  clean check runs without fsmonitor, and the build refuses a tracked file that git status does not compare (skip-worktree or
  assume-unchanged). These checks catch your own edits, not anyone else who can write to the checkout. git status trusts each file's
  cached stat data (size, times, and the inode and owner where the system reports them) and reads its content, through any clean
  filter, only when those changed or when the entry is racily clean (its cached modification time is not older than the index file,
  in whole seconds unless git was built with `USE_NSEC`, which git's own build files at 2.53 do not set, Git for Windows' included).
  So a clean filter set in `.git\config` or `.git\info\attributes` can hide an edit that keeps the size, or any edit to a file
  whose cached size is 0, such as one committed empty (git reads such a file through the filter even when its size changed),
  and so can an edit that keeps the size and restores the modification time (to the second: without `USE_NSEC` the stat
  comparison itself is in whole seconds). On Windows, git's change time is the file's creation time, which an edit in
  place leaves as it is, so Git for Windows hides such an edit with its default settings; where any write sets the change time, it
  takes `core.trustctime=false` or `core.checkStat=minimal`. In git 2.53's code (`statinfo.c`), `minimal` stops comparing the change
  time even when `core.trustctime` is true, although git's config documentation says it keeps the whole seconds, and it stops
  comparing the inode, so it also hides a file replaced by a rename. Files git ignores are
  not checked: bytecode caches in `__pycache__`, or a file that shadows a module and is hidden by `.git\info\exclude` or by an
  untracked `.gitignore` that also ignores itself (for example `installer\build\.gitignore` holding `*`). And the code imported from
  the checkout runs before any check. Build only from a fresh clone that no one else can write to. The other build inputs are the
  host's Python and git, and the pinned NSIS toolchain on Windows; on any other host, the pinned zip is checked but the host's
  `makensis` compiles, so that `makensis` is an input too. The filing kit and the concentrator kit (since ecosystem#122) have no
  `--repo` option.
- `python -m filing detect` prints the VIPM and LabVIEW detection. It installs and writes nothing.
- `python -m filing validate` checks a `filing.json` or an inventory: exit 0 when it is valid, 1 with each fault, and 2 when the file
  cannot be read or parsed (one nested too deeply included).
- Running the kit again is the repair: it checks every step and rewrites the files from the machine as it is now.
- Uninstalling removes the kit's program folder and its entry. The ProgramData files and the plugins copies stay.

How to test the kit in Windows Sandbox and on a real laptop: [VM-TEST.md](VM-TEST.md).
