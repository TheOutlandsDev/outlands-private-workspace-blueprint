# Alertmanager routing replay

Send fictional alerts to a disposable Alertmanager and inspect the messages
accepted by a loopback SMTP inbox. The replay creates a fresh configuration,
data directory, and inbox for each case, then stops Alertmanager and the inbox
and removes the temporary files.

## Run the seeded cases

Use Python 3.10 or later and a trusted native Alertmanager executable. The
replay was tested with [Alertmanager 0.33.1](https://github.com/prometheus/alertmanager/releases/tag/v0.33.1).
Obtain the executable separately and verify its release checksum before running
the replay. From the Blueprint root, run the following command.

```sh
python3 -I -B examples/alertmanager-routing/replay.py --alertmanager /path/to/alertmanager
```

Both listeners bind to `127.0.0.1` on ephemeral ports. On Linux, run in a new
network namespace to verify the replay with only loopback available. This
command needs `unshare`, `ip`, and permission to create user and network
namespaces.

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/alertmanager-routing/replay.py --alertmanager "$1"
' sh /path/to/alertmanager
```

| Case | Expected inbox result |
| --- | --- |
| Firing and resolved | One firing message and one resolved message for the same alert. |
| Unmatched alert | Alertmanager accepts the alert and the inbox receives zero messages during the 1.2-second observation window. |
| Privacy filter | One message includes the fictional service, severity, and state. The marker is visible in the source annotation and absent from the decoded message headers and text bodies. |

## How it works

The [seed](seed.json) defines the labels, planted marker, and expected results.
The [configuration](alertmanager.example.json) sends the selected alert name
to the fictional inbox and uses an empty receiver for all other alerts. The
replay substitutes the inbox's ephemeral loopback port. Short lab dispatch
timers make the 1.2-second observation window longer than the routing wait and
group interval.

The email templates explicitly select service, severity, and state for the
subject and both body formats. Use fictional values in those labels. The
in-memory test inbox accepts only the fixture sender and recipient. The result
measures SMTP acceptance at that inbox and prints counts and checks in JSON.
Use the [Alertmanager configuration reference](https://prometheus.io/docs/alerting/latest/configuration/#email_config-1)
for the upstream email receiver fields.
