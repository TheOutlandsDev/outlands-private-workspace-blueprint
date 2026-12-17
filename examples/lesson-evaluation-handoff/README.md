# Lesson Evaluation Handoff replay

Follow one fictional lesson revision from a frozen fixture split through
receipt binding, held-out evaluation, human review, and pack assembly.

From the Blueprint root, run on Linux with Python 3 and its standard-library
SQLite module:

~~~sh
python3 -I -B examples/lesson-evaluation-handoff/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Complete handoff | The split verifies, the receipt matches, the rubric passes, and the approval matches the lesson SHA-256. Assembly writes the expected pack. |
| Wrong-attempt receipt | Receipt binding returns `ATTEMPT_ID_MISMATCH` with zero acceptance records. The replay creates neither a review item nor a pack. |
| Stale approval | The evaluation passes and the lesson stays pending after `STALE_REVIEW_DIGEST`. The replay writes no pack. |

The [seed](seed.json) supplies fictional receipts, precomputed outcomes,
review decisions, and expected traces. The replay reuses these Blueprint
examples:

1. [Evaluation Fixture Split Validation](../evaluation-fixture-split-validation/README.md)
   checks the sample development and held-out bytes. The handoff compares
   the verified manifest digest with the evidence record.
2. [Model Evaluation Receipt Binding](../model-evaluation-receipt-binding/README.md)
   checks the expected attempt, lesson digest, and evaluation version.
3. [Held-Out Evaluation Acceptance](../held-out-evaluation-acceptance/README.md)
   and [Lesson Candidate Review](../lesson-candidate-review/README.md)
   verify the results and bind the review decision to the lesson bytes.
4. [Reviewed Lesson Pack Assembly](../reviewed-lesson-pack-assembly/README.md)
   stages the approved lesson and produces the pack SHA-256.

The replay checks the trace for each case and removes its temporary files.
It uses synthetic evidence and review decisions and requires no model or
network access.
