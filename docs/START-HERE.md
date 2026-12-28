# Start here

Choose a path based on what you want to do. The examples use fictional inputs.
Follow the linked README for the setup, verification, and any cleanup steps.

- [Recreate the Outlands Workspace](recreate-the-outlands-workspace.md)
- [Run a seeded example](#run-a-seeded-example)
- [Download a tool](#download-a-tool)
- [Learn the K3s setup](#learn-the-k3s-setup)
- [Rehearse K3s stateful recovery](#rehearse-k3s-stateful-recovery)

## Run a seeded example

For a quick check from the Blueprint root, use Linux, Python 3.10+, `ip`, and
`unshare` with user and network namespace support:

```sh
unshare --user --map-root-user --net sh -eu -c '
  ip link set dev lo up
  exec python3 -I -B examples/fleet-inventory-replay/replay.py
'
```

The fleet replay checks healthy, stale, and unavailable observations and closes
its loopback listener. For workspace setup and owner-access basics, follow the
[workspace setup guide](26-workspace-setup.md).

| Goal | Example | What you can verify |
| --- | --- | --- |
| Read fleet status | [Fleet Inventory](../examples/fleet-inventory-replay/README.md) | Healthy, stale, and unavailable evidence in a fictional fleet. |
| Try local AI and retrieval | [Local Workbench stack](../examples/workbench-local-stack/README.md) | Seeded browser answers, citations, and telemetry with local dependencies. |
| Rehearse a recovery | [Seeded backup recovery drill](../examples/seeded-backup-recovery-drill/README.md) | Restored SQLite rows, matching receipts, and exact Prometheus alert sets. |
| Try a reviewed code change | [Coding Jobs multi-file rollback](../examples/coding-jobs-multifile-rollback/README.md) | Disposable install and rollback against fictional files. |
| Follow an operations incident | [Service Reliability & Incident Workbench](../examples/service-reliability-incident-workbench-replay/README.md) | A fictional incident workflow and export manifest. |
| Revise a production order | [Order Revision](../examples/production-planning-order-revision-replay/README.md) | A valid revision raises demand from 160 to 170. Two rejected updates preserve SQLite. |
| Hand off a planning report | [Production Planning Report Handoff](../examples/production-planning-report-handoff-replay/README.md) | A valid attachment and separate checks for changed bytes and unbalanced quantities. |
| Check process or inventory figures | [Process Performance and Cycle Time](../examples/process-performance-cycle-time-replay/README.md) and [Inventory Reorder Planning](../examples/inventory-reorder-planning-replay/README.md) | Cycle statistics, reorder thresholds, and invalid-input handling. |

Browse the [complete example index](EXAMPLE-INDEX.md) by task.

## Download a tool

Open the [Public Tools catalog](https://theoutlandsdev.github.io/outlands-public-tools/)
and filter by task or download format. Use the linked project README for setup
and verification. The catalog labels available downloads and entries awaiting
packaging. For a runnable walkthrough that starts from source, use the [Public
Tools start guide](https://github.com/TheOutlandsDev/outlands-public-tools/blob/main/docs/START-HERE.md).

## Learn the K3s setup

This fictional fleet illustrates how to assign roles before picking a workload
guide. A storage-dependent workload needs a placement decision and a recovery
plan for its persistent data.

| Fictional host | Example role |
| --- | --- |
| `control` | K3s control plane and scheduling decisions. |
| `service-worker` | Stateful workload with explicitly placed local storage. |
| `job-worker` | Separate worker for a headless process or a stateless workload. |

| Guide | Where to begin |
| --- | --- |
| [SPT and Fika on K3s](https://github.com/TheOutlandsDev/outlands-spt-k3s/blob/main/README.md) | Read the architecture and prerequisites, then run the sample checker for the zero-replica manifests. |
| [DayZ on K3s](https://github.com/TheOutlandsDev/outlands-dayz-k3s/blob/main/README.md) | Review the single-writer setup and rollback playbook, then run the static example checker. |
| [K3s Stateful Workload Preflight](../examples/k3s-stateful-workload-preflight/README.md) | Check whether the intended worker has fresh Ready evidence and a matching fictional local volume. |
| [K3s Single-Writer Handoff and Rollback](../examples/k3s-single-writer-handoff-rollback/README.md) | Review fictional writer isolation and checkpoint evidence before cutover or rollback. |
| [K3s Stateful Failover Data Continuity Drill](../examples/k3s-stateful-failover-data-continuity-drill/README.md) | Check whether a fictional replacement writer retained its acknowledged update after restart. |
| [K3s Stateful Recovery Point Selection Preview](../examples/k3s-stateful-recovery-point-selection-preview/README.md) | Check fictional checkpoint and restore evidence against a recovery-point objective. |
| [K3s Stateful Recovery Time Acceptance Drill](../examples/k3s-stateful-recovery-time-acceptance-drill/README.md) | Measure fictional recovery time through the first verified client readback. |
| [K3s Stateful Failback Data Reconciliation Preview](../examples/k3s-stateful-failback-data-reconciliation-preview/README.md) | Compare fictional writer journals before failback. |
| [K3s Stateful Failback Resync Verification Drill](../examples/k3s-stateful-failback-resync-verification-drill/README.md) | Apply a fictional journal tail in disposable SQLite and verify retry and rollback. |
| [K3s Worker Maintenance Drain Preview](../examples/k3s-worker-maintenance-drain-preview/README.md) | Preview whether a workload can move before maintenance, with availability and local storage checks. |
| [K3s Worker Return-to-Service Preview](../examples/k3s-worker-return-to-service-preview/README.md) | Review fresh Ready evidence and a passing post-maintenance probe for the returning worker. |
| [K3s Control Plane Outage and Recovery Preview](../examples/k3s-control-plane-outage-recovery-preview/README.md) | Review fresh evidence from both workers after the fictional API recovers. |
| [K3s Control Plane Restore Readiness Preview](../examples/k3s-control-plane-restore-readiness-preview/README.md) | Verify a fictional inventory backup, disposable restore, and fresh worker evidence. |
| [K3s Worker Loss and Failover Preview](../examples/k3s-worker-loss-failover-preview/README.md) | Review fictional replacement evidence after an unplanned worker outage. |
| [K3s Service Endpoint Failover Verification](../examples/k3s-service-endpoint-failover-verification/README.md) | Verify fresh endpoint evidence and workload identity after a fictional failover. |
| [K3s Rolling Upgrade Readiness Preview](../examples/k3s-rolling-upgrade-readiness-preview/README.md) | Check target version and fresh readiness evidence before reviewing the next fictional worker upgrade. |
| [K3s Upgrade Failure Recovery Preview](../examples/k3s-upgrade-failure-recovery-preview/README.md) | Hold a fictional rollout after a failed workload probe and check the recovery receipt. |
| [K3s Post-Upgrade Fleet Acceptance Preview](../examples/k3s-post-upgrade-fleet-acceptance-preview/README.md) | Check fictional node readiness, worker scheduling, and the full Ready backend set after an upgrade. |
| [K3s Worker Replacement Identity Preview](../examples/k3s-worker-replacement-identity-preview/README.md) | Compare the observed worker UID with the approved replacement at a fixed clock. |
| [K3s Replacement Worker Scheduling Policy Preview](../examples/k3s-replacement-worker-scheduling-policy-preview/README.md) | Check a fictional workload's required labels and taint tolerations on its replacement worker. |
| [K3s Replacement Worker Resource Fit Preview](../examples/k3s-replacement-worker-resource-fit-preview/README.md) | Check whether a fictional workload's CPU and memory requests fit on its replacement worker. |
| [K3s Replacement Worker Offline Image Readiness Preview](../examples/k3s-replacement-worker-offline-image-readiness-preview/README.md) | Check whether a fictional replacement worker already has a workload's pinned image and platform. |
| [K3s Replacement Workload Configuration Readiness Preview](../examples/k3s-replacement-workload-configuration-readiness-preview/README.md) | Check required configuration keys in a fictional replacement workload's namespace. |
| [K3s Replacement Pod Startup and Readiness Preview](../examples/k3s-replacement-pod-startup-and-readiness-preview/README.md) | Review startup and Ready evidence for a fictional replacement Pod. |
| [K3s Replacement Pod EndpointSlice Cutover Preview](../examples/k3s-replacement-pod-endpointslice-cutover-preview/README.md) | Verify Ready backend identity for a fictional Service after Pod replacement. |
| [K3s Internal Service Traffic Policy Preview](../examples/k3s-internal-service-traffic-policy-preview/README.md) | Check Ready backend eligibility from two fictional client workers under Cluster and Local policy. |
| [K3s Service DNS Resolution Evidence Preview](../examples/k3s-service-dns-resolution-evidence-preview/README.md) | Compare captured A answers from two fictional workers with the current Service ClusterIP. |
| [K3s Service Named Target Port Evidence Preview](../examples/k3s-service-named-target-port-evidence-preview/README.md) | Compare a fictional Service's named target port with each Ready backend's published port. |
| [K3s NetworkPolicy Connection Evidence Preview](../examples/k3s-networkpolicy-connection-evidence-preview/README.md) | Check fictional source egress and destination ingress evidence for one TCP connection. |
| [K3s Cross-Node Service Reachability Evidence Preview](../examples/k3s-cross-node-service-reachability-evidence-preview/README.md) | Compare fictional Service and direct backend observations after a cutover. |
| [K3s Cross-Node Service Reachability Preview (73401ad baseline)](../examples/k3s-cross-node-service-reachability-evidence-preview-73401ad/README.md) | Replay the originally pinned fictional comparison alongside the current preview. |
| [K3s Ingress Route Evidence Preview](../examples/k3s-ingress-route-evidence-preview/README.md) | Check fictional host and path routing after a cutover. |
| [K3s Ingress TLS Certificate Rotation Evidence Preview](../examples/k3s-ingress-tls-certificate-rotation-evidence-preview/README.md) | Check fictional certificate revision evidence across ingress instances. |
| [K3s Ingress Client Acceptance Drill](../examples/k3s-ingress-client-acceptance-drill/README.md) | Join fictional DNS, TLS, and HTTP evidence from the same client attempt. |
| [Fleet Inventory](../examples/fleet-inventory-replay/README.md) | Rehearse how to display running, stale, and missing evidence using a disposable local view. |

The K3s guides cover workload placement and recovery for their own examples.
Their validation sections describe the checks performed and the acceptance
checks to repeat in your environment. Keep your inventory, addresses,
credentials, and state in your own deployment records.

## Rehearse K3s stateful recovery

Follow the steps in order to trace a fictional outage from backup selection
through failback and backup verification. Each linked replay runs independently
with its own seeded inputs. Use its README for the command and expected result.

| Step | Replays | What to verify |
| --- | --- | --- |
| Choose a recovery point and measure recovery time | [Recovery Point Selection](../examples/k3s-stateful-recovery-point-selection-preview/README.md) · [Recovery Time Acceptance](../examples/k3s-stateful-recovery-time-acceptance-drill/README.md) | The checkpoint meets the recovery-point objective and the first verified client read meets the recovery-time objective. |
| Restore when the control plane is unavailable | [Control-Plane-Independent Backup Restore](../examples/k3s-control-plane-independent-backup-restore-drill/README.md) | A surviving copy and an independently held manifest support a disposable SQLite restore of four rows through checkpoint 45. |
| Reconcile data before switching writers | [Data Reconciliation](../examples/k3s-stateful-failback-data-reconciliation-preview/README.md) · [Resync Verification](../examples/k3s-stateful-failback-resync-verification-drill/README.md) · [Cutover Acceptance](../examples/k3s-stateful-failback-cutover-acceptance-drill/README.md) | Journal evidence agrees, the resync passes in disposable SQLite, and the cutover evidence shows a single writer. |
| Hand off recovery and observe stability | [Post-Failback Backup Verification](../examples/k3s-stateful-post-failback-backup-verification-drill/README.md) · [Recovery Handoff](../examples/k3s-stateful-recovery-handoff-drill/README.md) · [Stability Window](../examples/k3s-post-recovery-stability-window-preview/README.md) | The backup restores the accepted data, the handoff receipts cover the same recovery, and fresh observations cover the stability window. |
| Decide whether to close or reopen the incident | [Incident Closure](../examples/k3s-post-recovery-incident-closure-preview/README.md) · [Incident Reopen](../examples/k3s-post-closure-incident-reopen-preview/README.md) | Closure has fresh evidence and any recurrence is checked against the closed incident. |
| Resume the backup schedule and protect recovery points | [Backup Ownership Handoff](../examples/k3s-scheduled-backup-ownership-handoff-preview/README.md) · [First Scheduled Backup Run](../examples/k3s-first-scheduled-backup-run-verification-preview/README.md) · [Recovery Point Promotion](../examples/k3s-scheduled-backup-recovery-point-promotion-preview/README.md) · [Retention Guard](../examples/k3s-recovery-point-retention-guard-preview/README.md) · [Key Retirement Readiness](../examples/k3s-backup-key-retirement-readiness-preview/README.md) | The intended owner produced a verified first backup. Promotion, retention, and key retirement preserve the required recoverable points. |
