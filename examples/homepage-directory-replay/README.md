# Homepage service directory replay

Verify a fictional Paper Finch catalog in native Homepage and Chromium. The
generator reconciles the fictional registry with its scoped capture and uses a
seeded clock to decide whether health evidence is current. Link availability
comes from the separate fixture route list.

[![Branded Homepage directory showing health and link availability for Press Console, Label Station, and Proof Desk](../../assets/homepage-directory-branded.jpg)](../../assets/homepage-directory-branded.jpg)

*All three fictional Paper Finch cards captured together in Chromium.*

| Card | Expected result |
| --- | --- |
| Press Console | **Healthy**. Opens the fictional Press Console loopback page. |
| Label Station | **Health unknown**. Its health reading expired. The verified link still opens the fictional Label Station page. |
| Proof Desk | **Healthy · Link unavailable**. The card has no link and opens no destination. |

## Prepare the runtime

Use Linux on x86-64, Docker with access to the local daemon, Python 3.10 or
newer, Node.js 22 or newer, installed Chromium, and permission to create a
local user and network namespace. The replay ran with Homepage v2.1.2 at the
upstream digest pinned in `replay.py`. Fetch the exact image and test
dependency before going offline:

```sh
docker pull ghcr.io/gethomepage/homepage@sha256:da9dca9ec258c628146bed1445da0853f2b88f0b10bafd97c091de807c363d60
homepage_deps="$(mktemp -d)"
npm install --prefix "$homepage_deps" --no-save --ignore-scripts playwright-core@1.63.0
export NODE_PATH="$homepage_deps/node_modules"
export HOMEPAGE_REPLAY_CHROMIUM="$(command -v chromium || command -v google-chrome)"
```

## Run from the Blueprint root

```sh
python3 -I -B examples/homepage-directory-replay/replay.py --catalog-only
python3 -I -B examples/homepage-directory-replay/replay.py
```

The offline run uses the cached image with `--pull=never` and a
`--network=none` Homepage container. Chromium and both destinations are in a
fresh network namespace with loopback only. A temporary Unix socket connects
the browser-side loopback listener to the container's Homepage listener.
The container has no published ports or Docker socket mount. Its config, the
socket, and Chromium's profile are disposable.

Expect `result: PASS`, all three cases, zero external browser requests,
closed listeners, and removal of the test container and scratch directories.
This replay uses only fictional routes and seeded health evidence. It
does not query real services. The separately prepared dependencies remain
available for a later run.

[Homepage v2.1.2](https://github.com/gethomepage/homepage/releases/tag/v2.1.2) ·
[Service card configuration](https://gethomepage.dev/configs/services/) ·
[Blueprint registry reconciliation](../service-registry-reconciliation/README.md)
