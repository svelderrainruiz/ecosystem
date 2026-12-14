# Testing the filing kit on Windows

These runs are operator work (ecosystem#106). They are **not done yet**: the unit tests in `tests/test_filing.py` run with no
Windows host, against a fake registry and fake programs. Record each run's result in ecosystem#106 together with the kit's
SHA256SUMS line. Do not attach the receipt from a real laptop to a public issue: send only the fields asked for below.

## Before you start

1. **FK-0.1** Build the kit from a fresh clone that no one else can write to:

   ```
   python -m filing.kit build --out kit-filing\<12-hex commit>
   ```

2. **FK-0.2** Verify the kit. The build catches your own edits to tracked files, not changes by anyone else who can write to the
   clone, its `.git` folder or the files git ignores:

   ```
   python -m filing.kit verify kit-filing\<12-hex commit>
   ```

## 1. Windows Sandbox: the refusal path

Windows Sandbox has no NI software and no VIPM, so it exercises the refusal path. It also exercises the Python bootstrap, the VS Code
and Node installs and the clones.

1. **FK-1.1** Start Windows Sandbox with networking on. Map the kit folder read-only.
2. **FK-1.2** A fresh Sandbox has no Git, so this run exercises the Git install: do not install Git by hand first. The log must say
   `git: installed`, `C:\Program Files\Git\cmd\git.exe` must exist afterwards and the run must reach the copies.
3. **FK-1.3** In an elevated PowerShell, run `$p = Start-Process <kit>\ecosystem-filing-setup.exe -ArgumentList '/S' -Wait -PassThru`. The
   exit code is `$p.ExitCode`. To test the Community branch as well, install VIPM Community first and set
   `$env:VIPM_COMMUNITY_EDITION = '1'` in that PowerShell before you start the kit.
4. **FK-1.4** Check:
   - the exit code is 0;
   - the log says `git: installed` and the receipt's `steps.git` is `{"state": "ready"}`;
   - `C:\ProgramData\VITechnologies\ecosystem\receipts\detection.json` has `capabilities.prerequisitesMet` false and
     `refusalReasons` `["vipm-absent", "labview-absent"]`, or `vipm-not-pro` with VIPM Community;
   - `py -3.14 -m filing validate C:\ProgramData\VITechnologies\ecosystem\filing.json` and the same for
     `sbom\inventory.cdx.json` print nothing and exit 0. Run them from `C:\Program Files\VITechnologies\ecosystem-filing`;
   - `filing.json` lists both copies, and `git -C <copy> rev-parse HEAD` equals the commit in `filing\pins.json`;
   - the receipt and inventory hold no `WDAGUtilityAccount`, no `C:\Users\` and no serial;
   - no file named `machine.cdx.json` exists anywhere under `C:\Users`, and VS Code's user `settings.json` is unchanged or absent;
   - `icacls C:\ProgramData\VITechnologies\ecosystem` shows only Administrators and SYSTEM with full control and Users with read
     and execute, and the folder's owner (`(Get-Item C:\ProgramData\VITechnologies\ecosystem).GetAccessControl().Owner`) is
     Administrators, and `(Get-Item C:\ProgramData\VITechnologies\ecosystem).GetAccessControl().AreAccessRulesProtected` is `True`;
     `C:\ProgramData\VITechnologies` shows the same, because the kit gives each folder it creates the allowlist as it creates it;
   - when `C:\ProgramData\VITechnologies` was first created by a standard user (or is a junction), the run refuses with `could not be made admin-only (owner)` (or `reparse-point`) and writes nothing;
   - when `C:\ProgramData\VITechnologies\ecosystem` was first created in an elevated PowerShell with `New-Item -ItemType Directory`
     (so it inherits the permissions that let Users write), the run refuses with `could not be made admin-only (writable)`, writes
     nothing, and `icacls` shows that folder's permissions unchanged;
   - as a standard user, creating a file in `C:\ProgramData\VITechnologies\ecosystem\plugins` fails with access denied;
   - `C:\ProgramData\VITechnologies\ecosystem\downloads` exists and is empty (the VS Code and Node installers were deleted after
     they ran), `icacls` shows it with the same entries as `ecosystem`, and as a standard user creating a file in it fails with
     access denied; `Get-ChildItem C:\Windows\Temp -Filter 'ecosystem-filing-*'` in the elevated PowerShell lists nothing (the
     Python bootstrap deleted its download folder) (ecosystem#112);
   - `receipts`, `sbom` and `plugins` exist and `icacls` shows each with the same entries as `ecosystem`, `OWNER RIGHTS:(OI)(CI)(RX)` included, and each one's owner (`(Get-Item <folder>).GetAccessControl().Owner`) is Administrators and its `AreAccessRulesProtected` is `True` (ecosystem#120). A kit built before ecosystem#120 made these three without the allowlist (entries inherited): on a machine where such a kit ran, remove the three folders first, or expect the refusal `could not be made admin-only (inherited)`.
   - running `bootstrap-python.ps1` from `C:\Program Files\VITechnologies\ecosystem-filing` in a non-elevated PowerShell with
     `-Pins` set to `filing\pins.json` ends with exit code 45 and downloads nothing.
5. **FK-1.5** As the Sandbox user, in a non-elevated VS Code, install LBA: `code --install-extension svelderrainruiz.labview-benchmark-actor`,
   then check `code --list-extensions` lists it. The kit does not do this step: extensions are per user (`extension.state` is
   `skipped` in the receipt).
6. **FK-1.6** Run the kit a second time. Check that the exit code is the same, that the log now says `git: present` and that the three
   files have the same bytes and the same modification times: the rerun is idempotent.
7. **FK-1.7** With Git, simulate a killed checkout. In an elevated PowerShell, delete
   `C:\ProgramData\VITechnologies\ecosystem\plugins\<copy>\.git\index` and create an empty `.git\index.lock` next to it, then run
   the kit again. Check that the exit code is 0, that `index.lock` is gone, that the copy's `HEAD` equals its pin and that
   `filing.json` still lists it: the copy was deleted and cloned again.

## 2. A machine with VIPM Pro and LabVIEW 2026 Q3 64-bit

**Before you start in this section.** Each of the three is a missing prerequisite, never a LabVIEW activation failure:

- **VI Server TCP/IP** is on, as in step 1. Without it every LabVIEW CLI call fails with error -350000.
- **Git for Windows.** The kit installs the pinned Git for Windows for all users when it finds no Git in Program Files
  (ecosystem#108). A kit built before that change does not install Git: on a fresh VM without Git, such a kit ends with exit
  code 3 and `pluginsCopies` failed with `git-missing`. Install the Git for Windows 64-bit setup by hand, or build the kit from
  a commit that has ecosystem#108, then run the kit again.
- **One LabVIEW 2026 Q3 64-bit answers on port 3363, the one `LabVIEW.exe` that the call names with `-LabVIEWPath`.** The
  CLI's error `-350003` is not `-350000`: it means the instance answering on port 3363 is not the instance the call asked
  for, because another LabVIEW version or a second copy started by hand owns the port. That is a target mismatch, which a
  longer connection timeout or another retry cannot correct. Check which `LabVIEW.exe` owns the port (Task Manager's Details
  tab), quit it, then run the kit again.

1. **FK-2.1** In LabVIEW 2026 Q3, enable TCP/IP in Tools » Options » VI Server with port 3363, click OK and quit LabVIEW. The probe needs
   VI Server TCP/IP on that port, and the kit only reads `LabVIEW.ini`: it never turns the setting on itself (ecosystem#187;
   without it every LabVIEW CLI call fails with error -350000, which is not the slow start of ecosystem#183). Close VIPM too,
   then run the kit elevated.
2. **FK-2.2** Run the kit cold first: no LabVIEW is running, so `labview.probe.labviewWasRunning` is false. On a cold start the
   LabVIEW CLI waits for LabVIEW for 60 seconds (`AfterLaunchOpenAppReferenceTimeoutInSecond`, the default in
   `LabVIEWCLI.ini`) and can then fail with -350000 while LabVIEW is still starting. The kit makes the same call once more
   within the probe's timeout (ecosystem#183, closed by #191) and records it in `labview.probe.retry`: `retried`,
   `no-time-left`, `not-needed` or `not-run`. If the probe is `failed` after that retry and the CLI's own log still shows
   -350000, LabVIEW needed still longer: start LabVIEW 2026 Q3 64-bit by hand, wait for its start window, run the kit again
   (warm; `labviewWasRunning` is then true and `labviewClose` is `not-started-by-probe`) and record both runs where the
   run is reported: in the issue of this repository's form for a partner, in the coordination issue for the maintainer.
3. **FK-2.3** Check:
   - `vipm.state` is `pro`;
   - `labview.present` is true with `version` 26.3.x;
   - `labview.probe.state` is `passed` and `prerequisitesMet` is true. `not-run` with `vi-server-tcp-off`,
     `vi-server-port-mismatch` or `labview-ini-unreadable` means step 1 is not in effect in the `LabVIEW.ini` beside
     `LabVIEW.exe`, and the kit did not call the LabVIEW CLI. `not-run` with `probe-vi-size-mismatch` or
     `probe-vi-sha256-mismatch` means the installed `filing\probe\activation-probe.vi` is not the one the kit was built with;
     `failed` with `exit-code` or `timeout` means the LabVIEW CLI could not run it, and the CLI's own log names why (LabVIEW
     error 1031 means the VI's connector pane is not the one RunVI opens it with; -350000 there is the slow start of step 2;
     -350003 is the target mismatch named under Before you start);
   - `labview.probe.labviewWasRunning` is false and `labview.probe.labviewClose` is `closed`, and after setup no LabVIEW
     process remains that was not running before (Task Manager's Details tab lists no `LabVIEW.exe`): the probe closes the
     LabVIEW its call started (ecosystem#183). `close-failed` or `still-running` means the LabVIEW CLI could not close it; the
     kit never ends a process itself, so quit that LabVIEW by hand;
   - the inventory lists the two copies (subject 2), the machine's programs (subject 3) and the kit (subject 4). Its kit hash equals
     the kit's SHA256SUMS line.
4. **FK-2.4** Run the kit again: the three files are unchanged.
5. **FK-2.5** As the machine's user (not elevated), install LBA in VS Code if it is not there yet: `code --install-extension
   svelderrainruiz.labview-benchmark-actor`. The kit never installs it.
6. **FK-2.6** Start a capture in LBA and check that LBA merges the inventory into its own `machine.cdx.json` (labview-benchmark-actor#247).
   That check belongs to LBA: the kit does not write that file.
7. **FK-2.7** Report in ecosystem#106: the kit's SHA256SUMS line, the exit codes of both runs, `capabilities`, the probe's state, reason,
   `labviewWasRunning`, `labviewClose` and `retry`, and the number of components per subject. Do not report the paths, the user name or
   the program list.
8. **FK-2.8** Force the slow start on purpose, to see the retry of step 2 on this machine (ecosystem#208; the VMware VM only,
   never the laptop). With no LabVIEW and no VIPM running, copy `LabVIEWCLI.ini`, the file beside the `LabVIEWCLI.exe` that the
   kit uses (`find_labview_cli` in `filing/detect.py`: Program Files (x86) first), and keep its SHA-256 (`Get-FileHash`). In every
   `[LabVIEWCLI]` section of that file, set `AfterLaunchOpenAppReferenceTimeoutInSecond` to `2`; the default is 60. Run the kit
   elevated and check: the exit code is 0; the LabVIEW CLI's own log shows `-350000` once, for its first call; `labview.probe.retry`
   is `retried` and `labview.probe.state` is `passed`; `labview.probe.labviewClose` is `closed` and `labview.probe.labviewWasRunning`
   is false; no LabVIEW process remains afterwards. On 14 December 2026 this run took 30.3 seconds against 25.9 seconds for a run
   with the default wait. Then put the ini back from your copy, byte for byte, check that its SHA-256 is the one you kept, and run
   the kit once more: `labview.probe.retry` is `not-needed` and `labview.probe.state` is `passed`. Leave the ini as it was.

## 3. The "Object creator" owner policy (the VMware VM only, never the laptop)

This policy makes an administrator's own account the default owner of what the administrator creates (ecosystem#120). The kit answers it by giving every folder it creates an explicit owner and the `OWNER RIGHTS` entry. Check it on the VM only: it sets a machine-wide setting.

1. **FK-3.1** Take a snapshot of the VM. In an elevated PowerShell, `New-Item -ItemType Directory "$env:ProgramData\owner-probe-0" | Out-Null; (Get-Item "$env:ProgramData\owner-probe-0").GetAccessControl().Owner` prints `BUILTIN\Administrators` on the default policy.
2. **FK-3.2** `Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Control\Lsa nodefaultadminowner 1 -Type DWord`, then restart the VM.
3. **FK-3.3** Repeat step 1 with `owner-probe-1`. When it prints the administrator's own account, the policy is in effect; when it still prints `BUILTIN\Administrators`, Windows ignores it there: record which, then go on either way.
4. **FK-3.4** Remove the two probe folders and run the kit built from a commit that has ecosystem#120, twice. Record: the exit code of each run and, when a run stops, its log line; the owner and `icacls` entries of `ecosystem`, `receipts`, `sbom`, `plugins` and `downloads` (the owner must be Administrators, the entries must include `OWNER RIGHTS:(OI)(CI)(RX)`, and `AreAccessRulesProtected` must be `True`); and whether the second run wrote the three files again (`Get-ChildItem` shows their last write times).
5. **FK-3.5** `Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Control\Lsa nodefaultadminowner 0 -Type DWord` (or remove the value when it was absent before step 2), restart the VM and remove the probe folders.
