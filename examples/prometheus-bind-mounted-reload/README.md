# Prometheus bind-mounted config reload replay

Follow a disposable Prometheus config through a single-file bind mount,
an atomic source replacement, and an explicit rebind. Verify the mounted
bytes, the active targets, and the gauges Prometheus actually scraped.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, `mount`, `umount`, and `ip`.
User, mount, and network namespaces must be available. The replay was
verified with [Prometheus and promtool 3.17.0](https://github.com/prometheus/prometheus/releases/tag/v3.17.0).
Verify release checksums before extracting downloaded binaries.

From the Blueprint root:

```sh
sh examples/prometheus-bind-mounted-reload/run.sh /path/to/prometheus /path/to/promtool
```

| Case | Expected result |
| --- | --- |
| Baseline | The source and mounted file share an inode and SHA-256. One fictional target is healthy and returns its seeded gauge. |
| Stale file bind | The source path points to the replacement, while the mount still has the original inode and SHA-256. A successful reload still shows one healthy target. |
| Rebound update | Rebinding the scratch path makes the same process load the replacement on reload. Both fictional targets are healthy and return their seeded gauges. |

## How it works

The [seed](seed.json) fixes the two jobs, gauges, and expected outcomes.
`promtool` validates both generated configurations before the replay starts
Prometheus. The replay compares file identities and SHA-256 before and
after replacement, then reads active targets and gauge values from the
[Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/).

The [reload endpoint](https://prometheus.io/docs/prometheus/latest/management_api/#reload)
is enabled only on the disposable loopback listener. The same process serves
all three cases. The runner creates new user, mount, and network namespaces,
makes the mounts private, and uses temporary storage for the configuration,
exporters, and time series. It stops the disposable process, unmounts the
scratch file, and removes the temporary directory at exit.
