# Windows Event Timeline Inspector replay

Run the public inspector on fictional, normalized event metadata. The inspector
uses declared timestamps and record identity within a selected file. The replay
runs on Linux without access to Windows event logs.

| Seeded case | Expected result |
| --- | --- |
| Gap boundary | Exit `0`. Two out-of-order events sort chronologically, preserving their exact UTC timestamps. An interval of exactly 300 seconds produces no gap finding. |
| Record identity | Exit `1`. Three accepted events retain their positions. The exact repeat produces `DUPLICATE_EXPORTED_RECORD` and the reused record ID with different metadata produces `CONFLICTING_EXPORTED_RECORD_ID`. |
| Report privacy | Exits `1` in both default and detailed modes because the payload fields are uninspected. Both JSON and HTML omit the fictional computer, message, payload, and security values. The detailed reports include the expected provider, channel, UTC timestamp, and record ID. |

The replay checks the input hash recorded by the inspector and independently
verifies both report hashes and byte lengths against each `MANIFEST.json`.
It checks all four report manifests across the three cases and removes the
scratch directory afterward.

## Prepare the public inspector CLI

Use Linux with Python 3.12, `curl`, and `unshare`. The source, license, and notices
below come from the commit tagged in the [v0.1.0 release][release]. The replay
verifies their lengths and SHA-256 hashes before executing the inspector.

```sh
inspector_dir="$(mktemp -d)"
inspector_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/31028642d5fa961bdcf40d77119cdbf3782ea884/tools/windows-event-timeline'
for file in LICENSE THIRD-PARTY-NOTICES.txt event_timeline.py inspection_support.py restricted_xml.py; do
  curl -q --fail --silent --show-error --location \
    --output "$inspector_dir/$file" "$inspector_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/windows-event-timeline-inspector-replay/replay.py \
  --inspector-dir "$inspector_dir"
```

Expect `"result": "PASS"`, four verified manifests, unchanged fixture hashes,
and scratch cleanup. The prepared inspector stays in `inspector_dir`.
Use only fictional inputs for shared reports. Even the default report
retains input fingerprints and event metadata.

[release]: https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/windows-event-timeline-v0.1.0
