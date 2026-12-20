# Compute Fabric Dispatch Handoff replay

Follow a fictional job from preliminary worker selection to a simulated
dispatch. Run from the Blueprint root with Python 3.10+ and its SQLite module.

```sh
python3 -I -B examples/compute-fabric-dispatch-handoff/replay.py
```

| Seeded case | Expected result |
| --- | --- |
| Ready worker | Verified target capacity allows one reservation and one dispatch record. Retrying the same job after reopening SQLite leaves both counts at one. |
| Worker starts draining | The worker was eligible at selection. The dispatch-time check sees the drain, preserves the existing lease, and keeps the new job queued. |
| Target evidence disappears | The ready worker now has a reading only for a neighboring volume. The job stays queued with `target_headroom_unverified` and no new reservation or dispatch. |

The [seed](seed.json) fixes the selection, handoff, and retry ticks.
The replay reuses the [Resource Capacity check](../resource-capacity-replay/README.md)
and its fictional capacity readings. It checks the selected worker and
volume against a new observation before reserving. The reservation and
simulated dispatch record commit in one SQLite transaction. The ledger
keys each record to the job so retries can reuse the original result.

The worker handoff is a row in the disposable ledger. The replay uses no
worker transport, live scheduler, credentials, or network access. For
reservation holds after cancellation, see the
[Compute Fabric reservation recovery replay](../compute-fabric-recovery/README.md).
