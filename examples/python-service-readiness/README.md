# Python Service Template readiness replay

Liveness answers whether a service can respond. Readiness answers whether the
service can accept work. This fictional service checks a local marker file as
its simulated dependency. The replay uses Python 3's standard library and
starts child processes on operating-system-assigned loopback ports.

From the Blueprint root:

~~~sh
python3 -I -B examples/python-service-readiness/replay.py
~~~

| Seeded case | Expected result |
| --- | --- |
| Ready | With valid fictional configuration and the marker present, both `/healthz` and `/readyz` return HTTP 200. |
| Dependency outage and recovery | Removing the marker keeps `/healthz` at HTTP 200 while `/readyz` returns HTTP 503. Restoring the marker returns readiness to HTTP 200 on the same service process. |
| Invalid configuration | An empty service name exits with code 2 and `INVALID_CONFIGURATION` before creating the HTTP listener. |

The runner compares HTTP status, content type, and exact JSON bytes with the
[seed](seed.json). It checks that each started listener refuses connections
after the child process stops and removes the temporary configuration and
marker. The status responses contain only the fictional service name and a
fixed status. The example adapts the loopback replay pattern from the
[Python Container Baseline](../python-container-baseline/README.md).
