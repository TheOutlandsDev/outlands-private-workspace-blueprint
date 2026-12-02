# Python Container Baseline

Use this fictional service as a first health check for a Python container setup. The service returns a fixed identity, `cedar-python-demo`. Its JSON contains only the service name and status.

## Run the seeded replay

Use Python 3.12 from this directory.

```sh
python3 -B replay.py
```

The replay starts the service on an OS-assigned loopback port, makes two HTTP requests, compares their status and exact JSON bytes with [the fixture](fixtures/expected.json), and shuts the listener down. It requires no Python dependencies, Docker, VM, or external network access.

| Request | HTTP status | Expected JSON |
| --- | --- | --- |
| `GET /healthz` | 200 | `{"service": "cedar-python-demo", "status": "ok"}` |
| `GET /fictional-missing-route` | 404 | `{"service": "cedar-python-demo", "status": "not_found"}` |

The replay exits zero and prints both results when they match. It exits nonzero on a mismatch.

## Inspect or try the container recipe

The [Dockerfile](Dockerfile) pins the upstream Python base by digest, copies only the app, runs as UID and GID `10001`, and directs the container health probe to `/healthz`.

To test the image on a Docker installation you control, build the image and start a disposable container. The host port is published on loopback.

```sh
docker build -t python-container-baseline-demo .
docker run --rm --name cedar-python-demo -p 127.0.0.1:18080:8080 python-container-baseline-demo
```

From a second terminal, check the health result and process identity.

```sh
curl -fsS http://127.0.0.1:18080/healthz
docker inspect --format '{{.State.Health.Status}}' cedar-python-demo
docker exec cedar-python-demo python -c 'import os; print(os.getuid(), os.getgid())'
```

Expect the same health JSON, `healthy` after the probe has run, and `10001 10001` for the runtime identity. Stop the foreground container with Ctrl+C. An image build and runtime check are pending for this candidate. The host replay checks the HTTP contract and the recipe review checks the declared container settings.
