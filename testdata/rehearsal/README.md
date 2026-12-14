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
