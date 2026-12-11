# Storage headroom replay

Decide whether the filesystem a job will write to has enough measured space.
The replay uses fictional before-and-after samples and a fictional minimum of
20 GiB. It reads the bundled fixture and prints its decisions as JSON.

From the Blueprint root, run with Python 3.10 or later.

```sh
python3 -I -B examples/storage-headroom/replay.py
```

The command runs offline and exits nonzero if any result differs from the
[seeded expectations](seed.json).

| Seeded case | Expected outcome |
| --- | --- |
| Measured recovery | The target rises from 8 GiB to 24 GiB. Report `READY` and a 16 GiB measured gain. |
| Estimate only | The target stays at 8 GiB, with a separate estimate of 60 GiB reclaimable. Report `HOLD` and a measured change of zero. |
| Wrong filesystem | A different volume reports 24 GiB. Report `HOLD` with the current target measurement and measured change unverified. |

## How it works

The filesystem identity must match the job's target in both samples. The
replay calculates available bytes as `f_bavail * f_frsize` and checks the
result against the minimum using integer bytes. The fixture uses the
unprivileged available block count. It includes a larger free block count in
the estimate-only case to exercise that distinction. The reclaimable estimate
is reported on its own and stays out of the decision.

A measured change is the difference between the two samples. This example
evaluates a capacity threshold. See the
[host-health module](../../modules/observability/host-health/README.md) for a
local observation method and the [Linux statvfs reference](https://man7.org/linux/man-pages/man3/statvfs.3.html)
for the underlying fields.
