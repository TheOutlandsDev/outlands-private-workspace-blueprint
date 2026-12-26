# K3s Single-Writer Handoff and Rollback replay

Review a fictional move of `records-data` from `service-worker` to `job-worker`.
The preflight takes declarations of writer state, confirmed write isolation,
and restore receipts. The receipt must match the handoff, volume, incoming
worker, checkpoint ID, and SHA-256 of the seeded checkpoint bytes.

| Seeded case | Expected result |
| --- | --- |
| Ready for cutover | The source is stopped and fenced, placement is eligible, and the destination receipt matches checkpoint 42. The result is `ready_for_review`. |
| Source still writing | The destination receipt matches, but the source can still write. The result is `blocked`. |
| Destination fails after cutover | An active destination holds rollback. A fenced destination with a receipt for the older source checkpoint also holds rollback. Only destination fencing with a matching source receipt returns `ready_for_review`. |

The replay treats fencing as declared evidence that the outgoing worker cannot
write. It verifies the fixture and reports conditions for operator review. A
live cutover or rollback requires separate validation of the actual writers,
storage, and restored data.

## Run offline

Use Linux, Python 3.10+, and `unshare` with user and network namespace support.
From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-single-writer-handoff-rollback/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`, and
`"cluster_writes": 0`. The replay reads the [seed](seed.json), prints advisory
JSON, and leaves both `cutover_performed` and `rollback_performed` false. It
creates no services or scratch files. Keep actual writer, storage, and backup
records private.

See [K3s Stateful Workload Preflight](../k3s-stateful-workload-preflight/README.md)
for the earlier placement check.
