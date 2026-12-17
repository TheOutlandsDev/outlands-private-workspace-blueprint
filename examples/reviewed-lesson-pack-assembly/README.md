# Reviewed Lesson Pack Assembly replay

Assemble a deterministic JSON pack from fictional lessons and their review
records. Each review supplies the lesson ID, its approval state, and the
SHA-256 of the approved UTF-8 lesson bytes.

From the Blueprint root, run on Linux with Python 3:

~~~sh
python3 -I -B examples/reviewed-lesson-pack-assembly/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Approved pack | Two approved lessons produce the frozen manifest and pack SHA-256. Reversing the input order produces byte-identical output. |
| Pending review | One lesson is still pending. Assembly returns `LESSON_NOT_APPROVED` and leaves the output directory empty. |
| Changed after approval | A lesson changes after its digest was approved. Assembly returns `LESSON_DIGEST_MISMATCH` and leaves the output directory empty. |

The [seed](seed.json) stores the fictional lesson bytes, review records, and
expected output. Assembly validates all lessons before writing, sorts by
lesson ID, and records each byte length and digest in the manifest. It stages
the complete file beside its output and uses a hard link to publish it
without overwriting an existing path. The replay removes its scratch files
after checking the results.

The approval state and digest follow the workflow in
[Lesson Candidate Review](../lesson-candidate-review/README.md). The pack
replay supplies fictional lesson IDs and treats the review records as trusted fixtures. The replay runs
locally without a model, credentials, or network access.
