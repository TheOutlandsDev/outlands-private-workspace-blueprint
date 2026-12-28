# Storage Migration Preflight replay

Review a fictional archive handoff before retiring a source. The replay checks
the destination volume at copy and review time, the approved file manifest,
and declared service and retention references. Every result leaves retirement
authorization false.

## Run offline

From the Blueprint root, use Linux and Python 3.10 or later.

```sh
python3 -I -B examples/storage-migration-preflight/replay.py
python3 -I -B -m unittest discover -s examples/storage-migration-preflight -p 'test_*.py'
```

The replay compares each decision with the [fictional seed](seed.json) before
printing `"result": "PASS"`.

| Case | Expected outcome |
| --- | --- |
| Verified handoff | `READY_FOR_REVIEW`. The expected volume, exact file manifests, and dependency review agree. |
| Destination falls back to root | `HOLD`. The destination directory exists and its files match, but it resolves to the fictional root volume at review time. |
| Mount evidence missing | `HOLD`. Only the copy-time volume observation is present. |
| Same-size copy changed | `HOLD`. One destination file has the expected size and a different SHA-256. |
| Source changed after copying | `HOLD`. The destination matches the approval, but the current source no longer does. |
| Copy file missing | `HOLD`. The destination omits an approved file. |
| Active reference | `HOLD`. A service still references a parent directory of an approved source file. |
| Protected reference | `HOLD`. A retention requirement still covers an approved source file. |
| Incomplete dependency review | `HOLD`. The fixture declares the evidence incomplete. |

The replay uses the [exact-file manifest scanner](../release-manifest/README.md)
to compare relative paths, file sizes, and SHA-256 on real fictional bytes in
scratch. Volume observations and references are declared fixtures. Reference
matching uses path components so similarly named directories remain distinct.

The test trees stay unchanged during review and are removed when the replay
exits. The example uses invented volume labels and file contents. The runner
reads the bundled fixture, writes only disposable fixtures, and issues a
decision report for a human operator.
