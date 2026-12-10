# Fictional retrieval and telemetry replay

This example sends three fictional retrieval requests to a local Python HTTP
service and passes each outcome count to ClickHouse. Grafana queries the counts
with a read-only database account. The Compose stack uses an internal network
and publishes zero host ports.

## Run the replay

Use a Linux x86-64 host with Python 3.10 or newer, Docker Engine, Docker Compose,
and access to the local Docker socket. Run from the Blueprint root.

```sh
python3 -I -B examples/retrieval-telemetry/rehearse.py
```

Setup fetches missing digest-pinned images and an exact Grafana ClickHouse
plugin archive. It uses `curl` for the plugin download and verifies the
archive's SHA-256 before extraction. Once the images and exact archive are
cached, run without dependency downloads:

```sh
python3 -I -B examples/retrieval-telemetry/rehearse.py \
  --offline --plugin-archive "$PLUGIN_ARCHIVE"
```

Set `PLUGIN_ARCHIVE` to the local copy of the reviewed Linux AMD64 ClickHouse
plugin v4.24.0 archive. If Docker's default address pools are exhausted, pass
`--subnet "$REPLAY_SUBNET"` with an available private IPv4 subnet. Your local
subnet stays in a temporary Compose override.

## What the checks prove

Each case asks who owns the fictional Quillbarrow Relay.

| Case | Retrieval | Expected evidence |
| --- | --- | --- |
| Draft only | HTTP 200, `no_match` | Empty evidence list |
| Current source | HTTP 200, `matched` | `Neri`, with a line-3 citation to `quillbarrow-current` |
| Altered source with its original digest | HTTP 503, `error` | Integrity failure |

The retrieval process verifies the SHA-256 of the fictional source before it
selects the current record. The launcher sends only the outcome enum and run
count to ClickHouse. It checks the table's two columns and row values, rejects
a raw prompt in the outcome field, and verifies the Grafana reader cannot
insert. It queries the provisioned dashboard through Grafana's API and
checks that the three one-count rows contain zero fictional source markers.

A passing run prints the HTTP status and outcome for each case, the ClickHouse
and Grafana counts, and confirmation that the project's containers, internal
network, and volumes were removed. The launcher creates temporary credentials
for the rehearsal. If it fails, it prints the local, owner-private diagnostics
directory.

## Source and dependencies

The retrieval code, corpus, and provisioning files were authored for this
example under the [Blueprint's MIT license](../../LICENSE). The image builds
and signed plugin are fetched from their public providers and retain their
upstream terms. [Grafana ClickHouse plugin](https://grafana.com/grafana/plugins/grafana-clickhouse-datasource/) ·
[ClickHouse container documentation](https://clickhouse.com/docs/get-started/setup/self-managed/docker)
