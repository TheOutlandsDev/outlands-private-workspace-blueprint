# Held-Out Evaluation Acceptance replay

Apply a frozen rubric to fictional held-out results. The rubric expects five
checks and requires four passes, including passes on both mandatory checks.

From the Blueprint root, run:

~~~sh
python3 -I -B examples/held-out-evaluation-acceptance/replay.py
~~~

| Seeded case | Expected decision |
| --- | --- |
| Four passes including all mandatory checks | Accept with four of five checks passed. |
| Four passes with a mandatory failure | Reject with `MANDATORY_CHECK_FAILED`. |
| Four passes with one result missing | Report `MISSING_CHECK_RESULT` and withhold acceptance. The result still reports five expected checks. |

The [seed](seed.json) keeps the rubric separate from the result sets. The
replay checks completeness first and includes both missing and failed
mandatory checks in its output. It then checks mandatory failures and the
pass threshold. Duplicate keys, unexpected check IDs, and invalid outcomes
are rejected as input errors.

The replay takes the fictional outcomes as inputs. It uses the Python 3
standard library, keeps decisions in memory, and runs without a model,
credentials, or network access.
