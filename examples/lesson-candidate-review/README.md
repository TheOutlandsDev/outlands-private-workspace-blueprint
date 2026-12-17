# Lesson Candidate Review replay

Decide whether a fictional coding lesson is ready for human review and bind
each review decision to the SHA-256 of the exact lesson bytes.

From the Blueprint root, run:

~~~sh
python3 -I -B examples/lesson-candidate-review/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Ready for review | Passing evidence matches the lesson digest and rubric. The candidate enters `pending_review` with its digest recorded. |
| Regression | A mandatory check fails. The candidate stays `held`, with the failed check and reason recorded. |
| Stale approval | An approval names the previous lesson digest. The replay returns `STALE_REVIEW_DIGEST` and the current revision stays `pending_review`. |

The [seed](seed.json) contains fictional lesson text, evidence, and review
decisions. The replay hashes the UTF-8 lesson bytes and uses the rubric and
evaluator from [Held-Out Evaluation Acceptance](../held-out-evaluation-acceptance/README.md).
It checks the evidence digest and rubric before evaluating the results. A
review applies only to a pending revision with the same digest.

Candidate and review state live in memory. The supplied evidence and reviewer
decision are fixture inputs. Issuer authentication and persistent review
storage are outside the example. The replay uses the Python 3 standard library
and needs no model, credentials, or network access.
