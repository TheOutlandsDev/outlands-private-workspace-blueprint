# Windows Hardware Event Payload Parser replay

Run the public parser CLI against fictional saved event payloads. Its normalized
records match the data model used by the
[Hardware Event Diagnostic Assessor replay](../hardware-event-diagnostic-assessor-replay/README.md).
The parser runs on Linux with saved JSON and requires no Windows event log access.

| Seeded case | Expected result |
| --- | --- |
| Mixed event batch | Exit `0`. Record `72` remains first as a `WHEA PCIe` warning, followed by record `11` as a critical `NVIDIA driver` event. Three unusable rows are skipped. |
| Single-event cleanup | Exit `0`. The replay prefixes a UTF-8 BOM to the staged input. The parser defaults the channel to `System`, normalizes severity to `warning`, and emits `Fictional display reset.` after removing formatting controls and collapsing whitespace. |
| Malformed JSON | Exit `2`. Standard error reports invalid or overly nested JSON, and standard output is empty. |

## Prepare the public parser CLI

Use Linux with Python 3.12, `curl`, and `unshare`. The MIT license and four
runtime files below come from the commit tagged in the [v0.1.0 release][release].
The replay verifies their lengths and SHA-256 hashes before starting the CLI.

```sh
parser_dir="$(mktemp -d)"
mkdir "$parser_dir/sentinel_monitor"
parser_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/88282aebf965881b8637486624a38d5aaeea3883/tools/windows-hardware-event-payload-parser'
for file in LICENSE sentinel_monitor/__init__.py sentinel_monitor/__main__.py \
  sentinel_monitor/event_payload.py sentinel_monitor/models.py; do
  curl -q --fail --silent --show-error --location \
    --output "$parser_dir/$file" "$parser_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The fresh Linux network
namespace has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/windows-hardware-event-payload-parser-replay/replay.py \
  --parser-dir "$parser_dir"
```

Expect `"result": "PASS"` with checks for exact reports, errors, and exit codes.
The replay checks fixture and staged file hashes and removes its scratch
directory. The prepared parser stays in `parser_dir`.

Normalized records retain event metadata and message content. Use only fictional
events when sharing inputs or output.

[release]: https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/windows-hardware-event-payload-parser-v0.1.0
