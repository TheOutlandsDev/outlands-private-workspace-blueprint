# Redis append-only file recovery replay

Restart a disposable Redis instance over a fresh append-only file (AOF)
directory and check which fictional keys survive. Then truncate an AOF
copy and verify strict startup behavior.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, and trusted matching
`redis-server` and `redis-cli` executables. The replay was verified with
[Redis 7.2.17](https://github.com/redis/redis/releases/tag/7.2.17).
Verify downloads using the [published Redis source hashes](https://github.com/redis/redis-hashes).

From the Blueprint root, pass the paths to both executables.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/redis-aof-recovery/replay.py \
  --redis-server /path/to/redis-server --redis-cli /path/to/redis-cli
```

| Case | Expected result |
| --- | --- |
| Restart | The two keys return values `12` and `draft` after a clean stop and restart. |
| Update and delete | After another restart, the counter returns `19`, the marker is absent, and one key remains. |
| Damaged log | Redis refuses startup after the last byte of the copied incremental AOF is removed. The damaged copy and intact AOF retain their pre-attempt hashes. |

## How it works

The [seed](seed.json) defines the two fictional keys and their mutations.
The replay disables TCP, uses a private Unix socket and temporary storage,
and sets `appendfsync always` for this small fixture. Periodic snapshots
and automatic AOF rewrites are disabled so the checks focus on append-only
recovery across clean restarts.

For the damaged case, the replay uses the manifest to find the incremental
AOF in a scratch copy. It sets `aof-load-truncated no`, checks for a
truncated-file error before readiness, and compares all AOF hashes after
the failed start. Temporary storage and the processes are cleaned up on exit.

See [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
for AOF layout, synchronization options, and restart behavior.
