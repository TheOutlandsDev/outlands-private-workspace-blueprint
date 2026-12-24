# NVIDIA Telemetry Output Parser replay

Run the public NVIDIA parser against fictional saved GPU output. This replay
requires only Python and runs on Linux without a GPU or `nvidia-smi`.

| Seeded case | Expected result |
| --- | --- |
| Two GPUs | PCIe replay counters match by bus ID regardless of case or row order. GPU 0 reports `7` and GPU 1 reports `0`. |
| Partial telemetry | The malformed row is skipped. The valid GPU retains numeric zero for total memory and uses `null` for unavailable measurements and its absent PCIe counter. |
| Invalid encoding | The staged input decoded from the hex fixture contains invalid UTF-8. The parser exits `2`, writes the UTF-8 error to standard error, and produces no JSON. |

## Prepare the public parser

Use Linux with Python 3.12, `curl`, and `unshare`. The six files below are the
MIT license and CLI source at the commit tagged in the [v0.1.0 release][release].
The replay verifies each file's length and SHA-256 before executing the CLI.

```sh
parser_dir="$(mktemp -d)"
mkdir -p "$parser_dir/sentinel_monitor/collectors"
parser_source='https://raw.githubusercontent.com/TheOutlandsDev/outlands-public-tools/e06235a286353187fe87cd8c3f9885a1bffe4418/tools/nvidia-telemetry-output-parser'
for file in LICENSE sentinel_monitor/__init__.py sentinel_monitor/__main__.py \
  sentinel_monitor/models.py sentinel_monitor/collectors/__init__.py \
  sentinel_monitor/collectors/nvidia.py; do
  curl -q --fail --silent --show-error --location \
    --output "$parser_dir/$file" "$parser_source/$file" || exit 1
done
```

## Run offline from the Blueprint root

Use the same shell for preparation and replay. The new Linux network namespace
has only a loopback interface.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/nvidia-telemetry-output-parser-replay/replay.py \
  --parser-dir "$parser_dir"
```

Expect `"result": "PASS"`. The replay checks complete parser reports, exit
codes, unchanged fixtures and staged files, and scratch cleanup. The prepared
parser stays in `parser_dir`.

The parser reports UUIDs, serials, and PCI bus IDs from its input. Share only
fictional inputs and output when demonstrating the method.

[release]: https://github.com/TheOutlandsDev/outlands-public-tools/releases/tag/nvidia-telemetry-output-parser-v0.1.0
