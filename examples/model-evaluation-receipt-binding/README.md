# Model Evaluation Receipt Binding replay

Check that a fictional passing receipt belongs to the intended evaluation run
before writing an acceptance record. From the Blueprint root, run:

~~~sh
python3 -I -B examples/model-evaluation-receipt-binding/replay.py
~~~

The replay uses Python 3 with its standard-library SQLite module. Each case
opens a new in-memory database and verifies the exact decision and contents of
the acceptance table before closing it.

| Seeded case | Expected result |
| --- | --- |
| Matching receipt | The job, attempt, candidate SHA-256, and evaluation version match. The passing result writes one acceptance record with those exact fields. |
| Receipt from another attempt | A passing receipt claims a different attempt ID. It returns `ATTEMPT_ID_MISMATCH` and writes no acceptance record. |
| Stale evaluation version | A passing receipt matches the job, attempt, and candidate SHA-256, but claims an older version. It returns `EVALUATION_VERSION_MISMATCH` and writes no acceptance record. A fresh evaluation under the expected version would be needed. |

The [seed](seed.json) supplies the expected run context separately from the
three incoming receipts. The replay validates both shapes, compares all four
fields, and writes from the matched context only after the checks pass.

The replay treats the expected context as trusted fixture input. Issuer
authentication and durable replay protection are outside this example. All
identifiers and digests are fictional. The replay starts no model and needs
no prompts, datasets, credentials, or network access.
