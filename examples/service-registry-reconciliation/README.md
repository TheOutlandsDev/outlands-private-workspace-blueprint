# Service registry reconciliation replay

Compare the fictional Paper Finch project's registry with a point-in-time
capture of running services. Match observations by project and stable service
ID so a neighboring project cannot satisfy a registration.

## Run the seeded cases

From the Blueprint root, use Python 3.10 or later.

```sh
python3 -I -B examples/service-registry-reconciliation/replay.py
```

The replay reads only the [fictional seed](seed.json). It needs no network,
service credentials, or access to a container runtime.

| Case | Expected report |
| --- | --- |
| Match | `indexer` and `print-queue` are observed running in Paper Finch. |
| Drift | In a complete capture, `indexer` is missing and `event-spool` is running without a registration. The preview project's running `indexer` and `sample-worker` are outside scope. |
| Partial | `print-queue` is still confirmed running. The unseen `indexer` is `UNKNOWN`. |

## How it works

The registry declares the selected project and the expected service IDs.
The runtime capture declares the project covered by its `complete` flag and
supplies observed running services. Scope and service IDs are matched exactly.
The replay rejects a capture for the wrong project and duplicate service IDs
within the selected project. An observation records one service ID, so a
collector with per-container rows should summarize replicas before comparison.

Report a missing service only if the collector established that the capture
covered all running services in the selected project. When a capture is
partial, keep positive observations and report unseen registrations as
`UNKNOWN`. A `RUNNING` result reflects the runtime observation and carries
no application health claim. Keep real registries and runtime captures
private when preparing fixtures.

For backup evidence, see the
[Service Backup Coverage Replay](https://github.com/TheOutlandsDev/service-backup-coverage-replay).
