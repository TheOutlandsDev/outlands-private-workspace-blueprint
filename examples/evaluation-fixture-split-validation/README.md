# Evaluation Fixture Split Validation replay

Check two fictional evaluation splits against a frozen byte manifest before
scoring begins. From the Blueprint root, run:

~~~sh
python3 -I -B examples/evaluation-fixture-split-validation/replay.py
~~~

The replay uses Python 3 and the Blueprint's
[exact-file verifier](../release-manifest/README.md). It creates a temporary
fixture tree for each case, checks the recorded size and SHA-256 of each
file, then checks whether any verified digest appears in both splits.

| Seeded case | Expected result |
| --- | --- |
| Clean split | Both files match the manifest and the development and held-out splits have distinct digests. Validation passes. |
| Renamed duplicate | Both paths pass manifest verification, but the held-out file has the same bytes as the development file under a different name. Validation rejects with `CROSS_SPLIT_DUPLICATE`. |
| Changed held-out fixture | The held-out file keeps its original size but its bytes change after the manifest is frozen. Validation rejects with `HASH_MISMATCH`. |

The [seed](seed.json) holds the invented UTF-8 input bytes, frozen manifests,
and expected decisions. The replay removes its temporary fixture trees when
it exits. The overlap check covers exact byte duplicates. Run this before an
evaluation when the manifest and split membership are supplied by a trusted
source. The replay needs no model, credentials, or network access.
