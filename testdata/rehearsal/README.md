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
```

The fixture names the revision of `filing/VM-TEST.md` it was written for (`procedureSha256`). When the test file changes,
`tests/test_partner_rehearsal.py` fails until the fixture is read against the new steps and its `procedureSha256` is the
new hash. The rehearsal never submits or ticks an issue: it has no network and writes only the report it is asked for.
