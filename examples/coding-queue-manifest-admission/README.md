# Coding Queue Manifest Admission replay

Verify the approved manifest bytes and each pinned input before reserving a
fictional queue. From the Blueprint root, run with Python 3 and its
standard-library SQLite module:

~~~sh
python3 -I -B examples/coding-queue-manifest-admission/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Exact match | The approval matches the manifest SHA-256, and the source and lesson pack match their pins. SQLite records one admission with its tasks unstarted. |
| Manifest changed after approval | A request limit changes. The replay returns `MANIFEST_APPROVAL_MISMATCH` and writes zero admission and task rows. |
| Pinned input changed | The manifest still matches its approval, but the lesson pack gains a trailing newline. The replay returns `LESSON_PACK_DIGEST_MISMATCH` and writes zero admission and task rows. |

The [seed](seed.json) freezes the fictional manifest text, approval, and
source text. The manifest uses sorted compact JSON with no trailing newline
so the stored manifest digest can match the approved bytes exactly. The
replay assembles the public fictional pack and verifies both input hashes
before it calls the existing SQLite reservation code.
[Reviewed Lesson Pack Assembly](../reviewed-lesson-pack-assembly/README.md) ·
[Coding Queue Recovery](../coding-queue-recovery/README.md)

The replay treats approval as trusted fixture input. It verifies the stored
rows after reopening each temporary database, then removes the databases.
It launches no worker and needs no credentials or network access.
