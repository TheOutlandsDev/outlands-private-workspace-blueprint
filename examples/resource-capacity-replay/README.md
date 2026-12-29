# Resource Capacity replay

Use a fictional dashboard to see whether a worker can accept a new job and
read the reason for each decision. The example evaluates a fixed snapshot and
uses no host inventory or live scheduler.

[![Branded Resource Capacity dashboard showing Clover eligible, Mallow held while draining, and Sorrel held with unverified target space](../../assets/resource-capacity-branded.jpg)](../../assets/resource-capacity-branded.jpg)

*Three fictional worker decisions captured together in Chromium.*

## Run offline

From the Blueprint root, use Python 3.10 or later.

```sh
python3 -I -B examples/resource-capacity-replay/replay.py
```

The script checks the [fixture](seed.json) and prints JSON. The fictional job
requires 20 GiB of free space on the worker's target volume.

| Case | Expected result |
| --- | --- |
| Ready and measured | Clover Press is eligible. Its target volume has 24 GiB free. |
| Draining | Mallow Press has 24 GiB free but holds new work. Its existing lease remains visible. |
| Target unverified | Sorrel Press holds new work. Only a different volume has a reading, so free space on the target is unverified. |

## Open the dashboard

On Linux, run this from the Blueprint root, then open the printed HTML file in
a browser. The page is self-contained and works offline.

```sh
dashboard_path="$(mktemp --suffix=.html)"
python3 -I -B examples/resource-capacity-replay/replay.py --dashboard > "$dashboard_path"
printf '%s\n' "$dashboard_path"
```

## How it works

The replay reuses the
[storage headroom measurement](../storage-headroom/README.md) to match the
reading to the target volume and calculate its available bytes. It compares
the measured bytes with the job requirement. Draining holds new work even
when the threshold is met, following the
[Resource Pool lease-and-drain example](https://github.com/TheOutlandsDev/resource-pool-control-plane#replay-the-seeded-lease).
The dashboard reports the existing fictional lease alongside the decision.
The replay only reads its bundled fixtures and renders HTML or JSON.
