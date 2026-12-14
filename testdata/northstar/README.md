# The north-star test set

The public, labelled test set for the north-star reader of the first persona (ecosystem#61). It
follows the layout of the wei05 north star (`docs/formats/tdms-layout.md` in the private
`wei05` repository, cited by name), at the scale of a test: 3.5 seconds of metrics, three
frames, one split and two hits.

| File | Content |
| --- | --- |
| `northstar.tdms` | The north star: the groups `Laptop` (metric channels), `ImageIndex`, `Splits` and `Hits`, written by `tools/northstar_test_set.py` with the standard library only. |
| `index.json` | The `ImageIndex`, `Splits` and `Hits` groups as JSON, as wei05 writes it beside the north star. |
| `labels.json` | The labels the scoring procedure of the SyRS reads: the frames, two frame pairs, chart points with their values, and the first time each channel crosses its threshold. |
| `input/frame-0000N.png` | The four synthetic frames of the `wei05-golden` fixture of `labview-benchmark-actor`: 5 x 3 pixels made by a formula (`goldenRgba(N)`). |
| `wei05-series/images-00001.tdms` and `.tdms_index` | What the wei05 `build` run wrote for three of the four frames, one per wall-clock second. Kept unchanged; the tests hold its SHA-256. |

## Declared meaning, not sight

The frames are 15 pixels. Nothing in them can be read by a person or a model, and the set does
not pretend otherwise: the labels state what the metric channels say at the indexed times, and
the frame pairs what changed in the machine between two frames. A reader scores on this set by
opening the files, resampling the metric channels onto the grid, finding each frame by its
recorded offset and checking its two hashes, and naming the hits. That exercises SYS-REQ-030,
SYS-REQ-033, SYS-REQ-034 and SYS-REQ-039 and the scoring procedure's plumbing. The labelled
frames that SYS-REQ-035 to SYS-REQ-038 score by sight (application and window states, text,
frame pairs) are rendered frames the operator provides (decision D10); this set does not
replace them.

## The synthetic metrics

Fifteen raw samples every 250 ms from 1700000000000 (2023-11-14 22:13:20 UTC), resampled onto
the one grid of the group (100 ms, 36 points) as wei05 does it: linear between bracketing raw
samples, the first or last raw value held outside their range. The CPU load rises from 12 % to
99 % and falls back to 22 %, crossing 90 % (a hit); the memory rises from 4100 MB to 8600 MB,
crossing 8192 MB (a hit); the disk percentage stays under 80 % (no hit). Both disk rate channels
carry the disk's name as the property `disk_name_raw` (`0 C:`), as wei05 records it.

## Rebuild and check

```
python tools/northstar_test_set.py           # write northstar.tdms and index.json
python tools/northstar_test_set.py --check   # the committed files and labels agree with a fresh build
```

The check rebuilds both files in memory and compares them byte for byte, and verifies every
label against the built set. Change the samples, the layout or the vendored files and the
check fails until the files are regenerated.
