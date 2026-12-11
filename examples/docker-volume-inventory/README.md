# Docker volume reference replay

Match fictional Lantern Workshop volumes to running and stopped containers.
Keep a missing inspection visible so an incomplete inventory cannot imply
that a volume has no references.

## Run the seeded cases

From the Blueprint root, use Python 3.10 or later.

```sh
python3 -I -B examples/docker-volume-inventory/replay.py
```

The replay reads only the [fictional seed](seed.json) and needs no Docker
daemon, Docker socket, or network access.

| Case | Expected result |
| --- | --- |
| Running reference | `lantern-live` is `ACTIVE` even though a stopped container also mounts it. |
| Stopped-only reference | `lantern-archive` is `STOPPED_ONLY` when the full inspection set shows only a stopped container mounting it. |
| Complete versus incomplete inventory | `lantern-spare` is `UNREFERENCED` with all inspections present. After one listed inspection is omitted, it and `lantern-archive` become `UNKNOWN`. The observed running reference remains `ACTIVE`. |

## How it works

The input represents the volume names visible to one Docker daemon, the full
container ID list, and an inspection for each available container. A real
inventory should keep its raw output private. These are the Docker read
interfaces that the fictional input models:

- [Volume listing](https://docs.docker.com/reference/cli/docker/volume/ls/) supplies the volume names.
- [Container listing](https://docs.docker.com/reference/cli/docker/container/ls/#show-both-running-and-stopped-containers--a---all) with `--all --quiet --no-trunc` supplies full IDs for both running and stopped containers.
- [Container inspection](https://docs.docker.com/reference/cli/docker/container/inspect/) supplies `Id`, `State.Running`, and `Mounts`. The replay only matches `Mounts[].Name` when the mount type is `volume`. Bind and tmpfs entries do not count as volume references.

The classifier rejects duplicate inspections, inspections outside the listed
set, and volume references missing from the volume list. The fixture includes
a bind mount with a destination that resembles the name of a spare volume.
The match uses the volume name from the mount record, including names Docker
generates for anonymous volumes.

Completeness means every listed container was inspected within the supplied
capture. When an inspection is missing, a stopped reference cannot prove
that the volume has no running references. Treat `UNREFERENCED` as a
point-in-time observation and review ownership and recovery evidence before
considering any storage change. The replay only reports classifications.
