# K3s NetworkPolicy Connection Evidence Preview

Review the policy evidence for one fictional TCP connection between Pods on
two workers. This advisory check follows the
[Service Named Target Port Evidence Preview](../k3s-service-named-target-port-evidence-preview/README.md).

The [fixture](seed.json) describes a fictional control-plane observer, two Pods
in the same namespace, and a fixed clock. It models an environment that
enforces Kubernetes NetworkPolicy. Each capture contains policies for one
direction, reduced to Pod label equality selectors and numeric TCP allow rules.
An empty selector matches all Pods in the namespace. An empty rule list
isolates the selected Pods for that direction without adding an allow.
Matching allows from applicable policies are additive. When a complete
capture has no policy selecting a Pod for the direction, the Pod is
non-isolated for that direction.
[Kubernetes Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/#the-two-sorts-of-pod-isolation)

The replay requires a fresh, complete capture for each direction before
evaluating its rules. Each capture must be from the expected observer and
namespace, at or after the review window begins, and at most 60 seconds old.
The connection passes when both source egress and destination ingress allow it.
A verified denial blocks it. Unresolved evidence holds the decision.

| Seeded case | Expected decision |
| --- | --- |
| Both directions allow TCP 8081 | `pass`. The source egress and destination ingress each have a matching allow at the inclusive 60-second boundary. |
| Only source egress allows TCP 8081 | `blocked`. The destination is isolated and its ingress rules have no matching allow for the source. |
| Destination policy capture is incomplete | `hold`. Source egress is verified and ingress remains unresolved. |

## Run offline

Use Linux with Python 3.10+ and `unshare` user and network namespace support.
Run from the Blueprint root.

```sh
unshare --user --map-root-user --net \
  python3 -I -B examples/k3s-networkpolicy-connection-evidence-preview/replay.py
```

Expect `"result": "PASS"`, `"fixture_hash_unchanged": true`,
`"traffic_probes_performed": 0`, and `"cluster_writes": 0`. This fixture-only
report models policy evidence for TCP 8081. Keep real policies, labels, and
workload identities private.
