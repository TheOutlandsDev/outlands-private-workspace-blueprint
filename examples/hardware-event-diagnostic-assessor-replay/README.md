# Hardware Event Diagnostic Assessor replay

Replay fictional hardware snapshots through the public Sentinel diagnostic
engine. Each case starts a fresh engine at `2042-06-08T12:00:00Z`. Snapshots
arrive one second apart, and recovery requires two consecutive clean samples.

| Seeded case | Expected assessment |
| --- | --- |
| Rising PCIe counter | The initial `7` is historical evidence. A rise to `8` produces an active, high-confidence critical finding with the exact `7 -> 8` evidence. |
| Event recovery | A fictional WHEA PCIe event at session start is critical. The first clean sample reports `1/2` and moves to monitoring. The second resolves the finding and retains its event evidence in the assessment. |
| Interrupted recovery | The counter rises from `0` to `1`. After one clean sample, a `null` reading reports an unavailable source. The next available sample reports `1/2` again, and only the following clean sample resolves the source warning. |

The replay calls the assessor with supplied snapshots. The unavailable-source
assessment can describe an automatic retry. The replay starts no collectors,
performs no retry, and applies no system changes.

## Prepare the public assessor

Use Linux with Python 3.12, `curl`, and `unshare`. The four files below are the
MIT license and runtime source at the commit tagged in the [v0.1.0 release][release].
The replay verifies their lengths and SHA-256 hashes before importing the assessor.

```sh
assessor_dir="$(mktemp -d)"
mkdir "$assessor_dir/sentinel_monitor"
assessor_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/3eda353cf01c8b3467f64b599079b977755714cd/tools/hardware-event-diagnostic-assessor'
for file in LICENSE sentinel_monitor/__init__.py sentinel_monitor/models.py \
  sentinel_monitor/diagnostic_engine.py; do
  curl -q --fail --silent --show-error --location \
    --output "$assessor_dir/$file" "$assessor_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/hardware-event-diagnostic-assessor-replay/replay.py \
  --assessor-dir "$assessor_dir"
```

Expect `"result": "PASS"`. The replay checks the assessment at every sample,
checks unchanged fixture and staged file hashes, and removes its scratch
directory. The prepared assessor stays in `assessor_dir`.

Use only fictional inputs when sharing results. Assessment evidence can quote
supplied event messages and device readings.

[release]: https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/hardware-event-diagnostic-assessor-v0.1.0
