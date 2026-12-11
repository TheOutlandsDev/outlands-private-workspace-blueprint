# Docker Compose configuration replay

Render the fictional Harbor Press project with two Compose overrides and
verify which setting wins. Compare both the rendered service and the hash
reported by Compose before starting any containers.

## Run offline

Use Linux, Python 3.10 or later, `unshare`, the Docker CLI, and a system-wide
[Docker Compose v5.5.0 plugin](https://github.com/docker/compose/releases/tag/v5.5.0).
The replay pins this version because the expected hashes are specific to
the tested Compose implementation.

From the Blueprint root:

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/compose-config-replay/replay.py --docker "$(command -v docker)"
```

| Case | Expected result |
| --- | --- |
| Approved order | Base, layout, then release yields `PRESS_MODE=release-preview` and the approved service hash. |
| Reversed overrides | Base, release, then layout yields `PRESS_MODE=layout-proof` and a different expected hash. |
| Missing override | Compose fails, identifies the missing override and emits no rendered model. |

## How it works

The [base file](compose.yaml) supplies the fictional service. The
[layout](compose.layout.yaml) and [release](compose.release.yaml) overrides
each set `PRESS_MODE`, so the last override wins for that key. Other
environment keys remain in the resolved service. The [seed](seed.json) fixes
the expected image, command, environment and service hashes.

The replay copies only those three Compose files into a temporary project.
It passes an explicit empty environment file, a fresh Docker CLI config
directory and a socket path that does not exist. It runs Compose version
and config commands only. No images are pulled and no containers are started.

See [Compose file merge rules](https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/)
and the [Compose config reference](https://docs.docker.com/reference/cli/docker/compose/config/)
for the rendering and hashing commands.
