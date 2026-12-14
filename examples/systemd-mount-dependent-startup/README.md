# systemd mount-dependent startup replay

Verify the mount dependency of a fictional Fern Depot service and replay
ready, delayed, and failed mount events against scratch storage.

## Run offline

Use Linux, Python 3.10 or later, `systemd-analyze`, `unshare`, `mount`,
and `umount`. Unprivileged user, mount, and network namespaces must be
available. The replay was verified with systemd 249. From the Blueprint root:

```sh
sh examples/systemd-mount-dependent-startup/run.sh
```

| Case | Expected result |
| --- | --- |
| Mount ready | The mount is ready first. The start request produces one receipt on the mounted backing directory. |
| Mount delayed | The start request waits. The ready event produces one receipt, and a duplicate ready event produces no additional start. |
| Mount failed | The fallback directory exists. A failed mount blocks startup, leaves the fallback contents intact, and produces no receipt. |

## How it works

The [sample service](units/ferndepot.service) uses
[`RequiresMountsFor=`](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html#RequiresMountsFor=).
The runner invokes [`systemd-analyze verify`](https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html)
with only the fixture unit directory in its lookup path. It checks the
resulting dependency listing for both `Requires=` and `After=` on the
[fixture mount](units/var-lib-ferndepot.mount).

The [seed](seed.json) supplies the startup events and expected results.
A ready event creates a real bind mount inside a private mount namespace.
The event replay writes one fictional startup receipt to the mounted
directory. It then unmounts and verifies the backing and fallback directories
separately. The unit files are used for static verification, and the seeded
events exercise the scratch storage behavior. The replay installs no units,
runs no systemd jobs, and performs no reboot.
