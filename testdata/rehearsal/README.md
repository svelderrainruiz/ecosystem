# The synthetic fixture of the partner rehearsal

The fixture of the bounded rehearsal mode of the existing free-model agent for the filing kit's partner form
(ecosystem#224): `synthetic.json`. It is public and holds no customer data, no user name and no local path.

`tools/partner_rehearsal.py` walks the generated form `.github/ISSUE_TEMPLATE/partner-filing.yml` step by step on this
fixture and writes a report that holds step IDs, statuses, whether a person was needed, elapsed times, the revision hashes
and model-cost metadata, nothing else. Every result is labelled `SIMULATED`: a synthetic pass is not installer acceptance
and not a partner's completed run.

```
python tools/partner_rehearsal.py                                  # the report on standard output
python tools/partner_rehearsal.py --out testdata\rehearsal\report.json
python tools/partner_rehearsal.py --observed <record.json> --out <report.json>
```

The fixture names the revision of `filing/VM-TEST.md` it was written for (`procedureSha256`). When the test file changes,
`tests/test_partner_rehearsal.py` fails until the fixture is read against the new steps and its `procedureSha256` is the
new hash. The rehearsal never submits or ticks an issue: it has no network and writes only the report it is asked for.

The observed mode labels the record a job collected on a real machine. The record is a JSON object with the schema
`ecosystem/partner-observed-record@1` and these keys: `schema`, `notice`, `procedureSha256` (the hash of
`filing/VM-TEST.md` at the revision the form names), `sourceCommit`, `kitSha256` (the kit's SHA-256, or null),
`environment` (the capabilities the job verified on the machine, each true or false, from the fixture's list) and `steps`,
one entry per step ID of the form: either `executed` true with `seen`, the list of what the job checked (`check`,
`expected`, `actual`, `matches`), and optionally `elapsedMs`, `intervention` and `blocked`; or `executed` false with
`reason`. The record may hold no local path, no user name and no review text: each text is one line of at most 240
characters, with no `C:\Users\<name>` other than `Public` and no network share. A step is `OBSERVED` only when the job
executed it, every check it saw matched and no one intervened; otherwise it is `DEVIATES` (a check differed or someone
intervened), `BLOCKED` (the job stopped at it) or `NOT RUN` (not executed; its reason is kept). The report copies no
text that was seen, only counts. Nothing is ever marked passed: the run is labelled `OBSERVED` only when every step of
the form is `OBSERVED` at the form's revision, and even then it is not installer acceptance and not a partner's
completed run; otherwise it is `INCOMPLETE`, with exit status 1.

The host job writes the first part of that record: `python tools/partner_observed_job.py host --commit <40 hex digits> --work <new folder>` clones the repository at the pinned commit into the work folder, builds the kit there as step FK-0.1 says, verifies it as FK-0.2 says, and writes `record.json` with every step of the form: the two it executed, with the checks it saw (the clone's commit, its clean status, the procedure revision the form names, the build's and the verify's exit codes, the kit's files and its SHA-256), and each other step with the reason the job cannot run it (a Windows Sandbox it has no host for, a dialog, a capture, a restart or a publication that needs a person, or a step of the job the clean-room runner starts in the clone). The record holds no command output and no path; the clone, the kit and the record stay in the work folder, and nothing is installed. The reasons are keyed by step ID: when the form gains a step, the job writes no record until it has a reason for it.

The guest job adds the steps the clean-room runner (ecosystem-ops#177) can run in the clone, and nowhere else: `python tools/partner_guest_job.py build --host <record.json> --kit <kit folder> --out <new folder>` copies the kit the host job verified (its installer and its `SHA256SUMS`, whose SHA-256 must be the one the host record names), the job's `job.cmd`, `guest.ps1` and `cli-ini.ps1`, and `expected.json` (the commit, the procedure revision, the kit's SHA-256 and the name of the job) flat into one new folder, which the runner copies into the guest and starts elevated. `job.cmd` starts `guest.ps1` with `-File` under the guest's own execution policy: the job changes and bypasses no policy, so under a blocking policy the script does not run. The script runs the kit's cold run (FK-2.2, with the kit's silent switch `/S`), checks what the form asks after it against the kit's receipt and inventory (FK-2.3) and that a second run leaves the kit's three files as they were (FK-2.4); it starts no program but the kit, ends no process, and writes `guest-record.json` with exit codes, counts, states and hashes only. The record is written in every case, also when the job ends early: a kit that does not start is a failed check, and each step the job did not record before it ended is marked not observed. Step FK-2.8 (the forced slow start) is not in this job: it is the second job, built with `--job slow-start` from the same host record and kit (its starter `slow-start.cmd` is copied as `job.cmd`, and `guest.ps1` runs with `-Job slow-start`). That job finds the LabVIEW CLI the kit uses, sets `AfterLaunchOpenAppReferenceTimeoutInSecond` to `2` in every `[LabVIEWCLI]` section of the `LabVIEWCLI.ini` beside `LabVIEWCLI.exe`, keeps the file's bytes, runs the kit once (the probe must retry, pass and close the LabVIEW it started; the CLI's own logs of the run must show `-350000` exactly once), writes the kept bytes back and checks that the file is as it was, then runs the kit once more, which must need no retry. Nothing of the file is copied into the record: hashes and states only. `python tools/partner_guest_job.py merge --host <record.json> --guest <returned folder> --out <record.json>` checks the guest record against the host record (the same commit, procedure and kit; exactly the steps of one of the two jobs; no personal path) and writes one record of every step of the form, which `--observed` labels. When no guest record came back, the steps of the guest stay not executed with a reason that copies no text from the returned folder. The script has not run in a guest yet: the runner it follows is not merged.
