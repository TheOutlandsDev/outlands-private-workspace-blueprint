# Reboot Evidence replay

An offline replay that compares two fictional host observations and a collector declaration. It distinguishes evidence of a reboot from a reported collection gap. It requires Python 3.10 or newer and reads only the bundled synthetic fixture.

From the Blueprint root, run both commands.

```bash
python3 -I -B examples/reboot-evidence-replay/replay.py
python3 -I -B -m unittest discover -s examples/reboot-evidence-replay -p 'test_*.py'
```

| Evidence | Decision |
| --- | --- |
| The boot ID changes and the later uptime places the new boot strictly between the readings or at the later reading | `REBOOT_CONFIRMED` |
| The collector reports missing samples, while the same boot ID and advancing uptime span the two readings | `COLLECTION_GAP` |
| The collector declares complete coverage of the interval, and both readings show consistent uptime on the same boot | `SAME_BOOT` |
| A reading is missing, stale, future-dated, out of order, or belongs to a different host | `UNKNOWN` |
| Boot and uptime evidence disagree, or there is no collector declaration for an otherwise consistent same-boot pair | `UNKNOWN` |

Both readings must name the expected fictional host, be strictly time-ordered, and be at most 60 fixture ticks old at evaluation. The fixture uses a shared integer clock and assumes exact uptime progression within a boot. A boot ID change is assessed even if the collector declaration is absent. The collector's declaration applies to the interval between the readings.

The report always marks reboot cause and service availability as `not_assessed`. The replay interprets already supplied declarations and performs no live checks. A top-level `PASS` means every case matched its expected decision and reason.
