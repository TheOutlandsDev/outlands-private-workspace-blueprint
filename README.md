<p align="center"><img src="assets/outlands-beyond-the-wall-banner.jpg" alt="OUTLANDS Private Workspace Blueprint. A netrunner stands at the foot of a red digital wall." width="100%"></p>

# OUTLANDS · Private Workspace Blueprint

Build a private, branded home for your self-hosted applications with Homepage,
Docker, Tailscale and a deliberate owner-access boundary.

This is a public learning guide with original example configuration and artwork.
Start with a local Homepage, add one private route, verify who can open it, then
bring apps and monitoring into the catalog one at a time. It is an early
reference blueprint, not a complete production installer or a claim that every
application can share the same theme, credentials or read-only API.

Original materials are [MIT licensed](LICENSE). Applications and their brands
keep their [upstream licenses](docs/third-party.md).

[Start here](docs/START-HERE.md) to run a seeded example, find a downloadable
tool, or explore a K3s workload guide.

## Systems, setup, code and methods

The [systems blueprint](docs/25-systems-blueprint.md) maps the host, AI, access,
observability, catalog and recovery roles, plus [working synthetic systems](modules/reference-systems/README.md)
for identity sessions, source inventory, retrieval and advisory review. Follow
the [staged setup](docs/26-workspace-setup.md) and inspect an ordered plan with
the [offline workspace planner](tools/workspace-plan/README.md). The
[engineering methods](docs/27-engineering-methods.md) connect implementation,
failure tests, evidence, maintenance, rollback and public export review.
All examples remain synthetic; no real deployment inventory is included.

Try the [integrated synthetic workspace](modules/reference-systems/WORKSPACE.md):
one loopback portal for role-based inventory, permitted search, advisory review,
and reversible owner-only fixture controls. It uses invented data throughout.

The [durable synthetic state guide](modules/reference-systems/STATE.md) adds
explicit private persistence, restart acceptance and a disposable recovery
rehearsal. Actual state and snapshots stay outside Git; no live backup or private
configuration is included.

## server-01: a modular OUTLANDS host

The [server-01 host reference](hosts/server-01/README.md) is a synthetic
Linux host role, not an export of a live server. Follow its [assembly guide](hosts/server-01/ASSEMBLY.md)
for the staged build and fictional acceptance worksheet. The [module contract](modules/README.md)
lets readers add one service at a time. Begin with the synthetic
[Docker host foundation](modules/foundation/docker-host/README.md), then try the
configurable [Ollama + Open WebUI module](modules/ai/ollama-open-webui/README.md):
blank private inputs, reviewed image digests, persistent volumes, an internal
Ollama API, and a loopback-only WebUI. Installation, first-owner setup,
validation, backup, upgrade, and rollback are documented separately.
No remote route or model is enabled by the example. The AI guide also covers
private model selection, a fictional inference check, and an opt-in NVIDIA
one-GPU profile; CPU remains the default. Ollama cloud features are disabled
in the example, and an interactive smoke script checks a reader-installed
model using only a fixed fictional prompt. The optional
[private entry module](modules/access/private-entry/README.md) shows how to
stage a fictional route and verify both network and app denial. The
[synthetic observability module](modules/observability/synthetic-metrics/README.md)
adds local-only Prometheus/Grafana and invented fresh, stale, and unavailable data.
The optional [Homepage catalog module](modules/catalog/homepage/README.md)
provides two fictional app links; each destination keeps its own access check.
The [disposable staging method](staging/server-01/README.md) exercises fresh
synthetic projects on a hosted runner and records its own acceptance limits.

## Try the design first

| Path | Requirements and first step |
| --- | --- |
| Local visual demo | A downloaded checkout and Python 3.9+. Follow the [static theme demo](docs/06-dockhand-cyberpunk.md#1-open-a-local-demo-first); no Docker, account or tailnet is needed for this path. |
| Local Homepage example | Docker Engine with Compose, an ordinary local user and your reviewed Homepage image reference. [Prepare the example](examples/homepage/README.md). |
| Private app access | Your own Tailscale policy and destination-app authorization, configured separately. Read the [build path](docs/02-build-path.md) and [access QA](docs/03-access-and-qa.md). |
| Current status | Early reference blueprint; static-demo checks are separate from native app compatibility, owner-login tests and a complete-stack deployment. [Validation scope](VALIDATION.md). |

**Illustrative static mockup with fictional data.** This screenshot shows the repository's original theme fixture, not a native Dockhand deployment or live infrastructure.

![Illustrative static OUTLANDS theme mockup with fictional containers](assets/dockhand-demo-desktop.jpg)

## What you can build

| Layer | Purpose | Boundary |
|---|---|---|
| Homepage | One branded app catalog | Links do not grant access to an app. |
| Tailscale Serve | Private HTTPS entry points | Tailnet access still needs explicit policy and app authorization. |
| Authentik | Optional owner-only Browser QA gate | A QA gate does not automatically unify native app accounts. |
| Grafana and Prometheus | Dashboards and node health | Keep native Grafana login until a separately tested identity migration. |
| Fleet overview | Inventory, freshness and health | Project only needed fields; distinguish offline, unavailable and not connected. |
| Native apps | AI, learning, containers and other tools | Theme and API support differ by product and version. |

```mermaid
flowchart LR
  D[Owner phone or PC] --> T[Private Tailscale route]
  T --> H[Homepage catalog]
  H --> A[Native apps and native login]
  H --> Q[Optional owner QA gate]
  Q --> R[Restricted read-only view]
  M[Inventory and metrics collectors] --> F[Fleet health view]
  H --> F
```

## Start here

1. Read the [architecture](docs/01-architecture.md) and [build path](docs/02-build-path.md).
2. Review the [local Homepage example](examples/homepage/README.md). It binds only
   to `127.0.0.1:3000`, mounts no Docker socket and requires you to select an image.
3. Add private access using the upstream Tailscale Serve guide, then verify the
   [access and QA matrix](docs/03-access-and-qa.md) before adding privileged tools.
4. Apply the [black/red branding](docs/04-branding.md), then document
   [operations, backup and rollback](docs/05-operations.md).
5. Try the [Dockhand cyberpunk theme walkthrough](docs/06-dockhand-cyberpunk.md):
   a local fictional demo, clean screenshots and a staged native-adapter path.

```sh
# Read-only checks on this source checkout; no container or network activity.
python3 -I -B scripts/check_public_source.py
```

The example's `compose.yaml`, `.env.example`, `config/` and `assets/` live under
`examples/homepage/`. Work there when following the example commands. Nothing
in this repository automatically starts an app, joins a tailnet, creates an
identity provider, imports secrets or changes an existing server.

The optional [synthetic native authentication adapter](modules/native-auth/README.md)
adds code/PKCE login, a fake OIDC issuer and a finite verified loopback HTTPS
rehearsal. Its setup uses an isolated hash-pinned environment. Real identity
providers and target staging remain unqualified.

## More beginner walkthroughs

Open the [app walkthrough library](docs/07-app-walkthroughs.md) for thirteen more guides: Homepage, AI Workbench, Grafana, identity, portals, fleet, metrics, alerts, container resources, Git, learning, game connection guides and local API tools. Each includes a fictional local demo, a clean screenshot, a setup path and rollback checks.

## Engineering methods

The [evidence-driven build method](docs/21-evidence-driven-delivery.md) shows how
to separate source checks, interface observations, access denial and recovery.
The [publication review](docs/22-publication-review.md) describes how to select
an exact public export without carrying private operator records into Git.
Use the [fictional evidence ledger](examples/evidence-ledger/README.md) to try a
bounded offline record-shape check. The [fictional release tools](examples/release-manifest/README.md)
create and verify an exact export manifest. The [worked example](docs/24-fictional-release-walkthrough.md)
shows the review gates. The [pre-upload review aid](tools/preupload-check/README.md)
screens a frozen text export before its first public push; it cannot authorize
publication. The [project map](docs/23-what-this-project-demonstrates.md)
links the inspectable examples.

The [Transfer Manifest Planner replay](examples/transfer-manifest-planner/README.md)
compares fictional source and destination manifests and verifies copy,
skip, and conflict decisions without applying the plan.

The [Dependency Lock Tools replay](examples/dependency-lock-replay/README.md)
turns a fictional pip report into exact hash-pinned requirements and checks
that missing hashes or conflicting versions leave no lockfile.

The [Python Service Template readiness replay](examples/python-service-readiness/README.md)
checks that liveness survives a fictional dependency outage, readiness
recovers when the dependency returns, and invalid configuration blocks startup.

The [Python Service Template metrics replay](examples/python-service-metrics/README.md)
verifies exact fictional request counts, keeps raw request identifiers
out of labels, and observes a failed Prometheus scrape after service stop.

[Workflow Lab](https://github.com/TheOutlandsDev/workflow-lab) follows a fictional
job from a draft estimate through a saved database revision. Its
[methods and seeded replay](https://github.com/TheOutlandsDev/workflow-lab/blob/main/METHODS.md)
show how to reproduce the 146.67 estimate and verify that a stale edit leaves
the saved revision unchanged.

[Workflow Dashboard](https://github.com/TheOutlandsDev/workflow-dashboard) shows how
to plan fictional tasks, save a browser view, and archive and restore a task.
Its [six-task browser replay](https://github.com/TheOutlandsDev/workflow-dashboard#run-the-six-task-replay)
checks UTC due-date filters, reopens the saved view without changing SQLite,
and verifies that archive and restore move the upcoming count from two to one
and back to two.

The [Daily Cockpit replay](examples/daily-cockpit-replay/README.md) shows
fictional task, incident, and worker counts through two refreshes. It
keeps a last verified zero visible when its feed becomes stale.

[Learning System Explorer](https://github.com/TheOutlandsDev/learning-system-explorer)
provides a runnable 2D/3D viewer with fictional graphs. Its
[methods and offline replay](https://github.com/TheOutlandsDev/learning-system-explorer/blob/main/METHODS.md)
cover graph counts, searching, filtering, and status classification.

The [Project RAG walkthrough](docs/27-engineering-methods.md#project-rag-walkthrough)
covers fictional document admission, owner and reader retrieval, and evidence
scoring with the frozen Retrieval Quality Evaluator fixtures.

[Resource Pool Control Plane](https://github.com/TheOutlandsDev/resource-pool-control-plane)
shows how a fictional node keeps an existing lease during maintenance. Its
[seeded lease-and-drain replay](https://github.com/TheOutlandsDev/resource-pool-control-plane#replay-the-seeded-lease)
verifies that liveness stays at HTTP 200 while readiness goes from 200 to 503
and back to 200.

The [Resource Capacity replay](examples/resource-capacity-replay/README.md)
shows when a fictional worker is eligible for new work and why draining or
unverified target headroom holds the job.

The [Compute Fabric reservation recovery replay](examples/compute-fabric-recovery/README.md)
shows how a fictional reservation stays held through cancellation and a normal
reopen. The [methods](examples/compute-fabric-recovery/METHODS.md) explain why
the replay rejects a mismatched epoch and how matching termination evidence
lets the next job queue.

[Steven Incident Ledger](https://github.com/TheOutlandsDev/steven-incident-ledger)
follows one fictional case from evidence capture through resolution. Its
[seeded replay](https://github.com/TheOutlandsDev/steven-incident-ledger#run-the-seeded-replay)
reopens the case, rejects a stale edit, requires a written resolution, and
verifies that a planted fake secret stays out of saved evidence.

The [Incident Triage replay](examples/incident-triage-replay/README.md) turns
a fictional queued alert into one case, returns the same case on retry, and
keeps an alert pending when its service is unknown.

[Pi Archive Receipt](https://github.com/TheOutlandsDev/pi-archive-receipt)
shows how an archive collector stores a fictional telemetry batch and checks its receipt.
The [seeded replay](https://github.com/TheOutlandsDev/pi-archive-receipt#pi-archive-receipt-replay)
records a matching receipt, preserves the original timestamp on a duplicate,
and leaves a batch pending when the reply carries the wrong checksum.

[SQLite Backup and Restore Replay](https://github.com/TheOutlandsDev/sqlite-backup-restore-replay)
restores a fictional ledger and checks its contents.
The [seeded replay](https://github.com/TheOutlandsDev/sqlite-backup-restore-replay#seeded-sqlite-backup-and-restore-replay)
recovers three records totaling 42, rejects a damaged archive at the checksum
step, and catches a readable backup that is missing a record.

The [SQLite WAL backup consistency replay](examples/sqlite-wal-backup-consistency/README.md)
checks a stale main-file copy and a consistent online backup while the
fictional source has uncheckpointed commits.

[Coding Jobs Receipt Replay](https://github.com/TheOutlandsDev/coding-jobs-receipt-replay)
checks approval receipts for two fictional coding jobs.
The [seeded replay](https://github.com/TheOutlandsDev/coding-jobs-receipt-replay#run-the-replay)
accepts matching approvals, rejects a changed patch, and rejects an approval
copied from another job even when the patch and final source match.
The [approval, install, and rollback example](examples/coding-jobs-rollback/README.md)
applies a fictional approved patch in a disposable checkout, rejects changed
inputs, and checks that rollback restores the original file hashes.

The [Coding Jobs FTS5 search access replay](examples/coding-jobs-search-access/README.md)
checks fictional search results and verifies that denied requests execute no
SQLite statements.

[GGUF Metadata Replay](https://github.com/TheOutlandsDev/gguf-metadata-replay)
inspects fictional GGUF metadata and stops before tensor data.
The [seeded replay](https://github.com/TheOutlandsDev/gguf-metadata-replay#run-the-seeded-replay)
reports three metadata entries and zero declared tensors, rejects truncated
input, and omits paths and raw tokenizer strings from the default output.

[Service Telemetry Privacy Replay](https://github.com/TheOutlandsDev/service-telemetry-privacy-replay)
runs five fictional requests through a small WSGI application.
The [seeded replay](https://github.com/TheOutlandsDev/service-telemetry-privacy-replay#run-the-seeded-replay)
groups successful requests by route template and unknown paths under one label.
A failing request returns 500 with planted values absent from logs and metrics.

The [cAdvisor scrape privacy replay](examples/cadvisor-scrape-privacy/README.md)
uses a fictional exporter and disposable Prometheus to verify which workload
metrics and labels are stored after relabeling.

The [Alloy and Loki log privacy replay](examples/alloy-loki-log-privacy/README.md)
checks which fictional log lines and stream labels Loki stores after
projection and malformed-input filtering.

The [Loki restart readiness and log continuity replay](examples/loki-restart-readiness/README.md)
checks bounded warm-up and verifies that a fictional log remains queryable
after restarting a disposable Loki.

The [Code Atlas scoped scan and refresh replay](examples/code-atlas-scan-refresh/README.md)
checks a fictional project catalog after editing and deleting source files,
and verifies that a symlink outside the selected root stays excluded.

The [private entry recovery replay](examples/private-entry-recovery/README.md)
checks backend identity, starts a fictional route once, and holds an uncertain
prior attempt for review.

The [Prometheus alert rule replay](examples/prometheus-rule-replay/README.md)
checks when fresh, stale, and missing fictional metrics produce alerts.

The [Prometheus bind-mounted config reload replay](examples/prometheus-bind-mounted-reload/README.md)
checks which scratch config is mounted and which fictional targets are
healthy after a reload.

The [Alertmanager routing replay](examples/alertmanager-routing/README.md)
checks firing and resolved messages, discards an unmatched alert, and verifies
that a planted annotation stays out of messages delivered to a test inbox.

The [Prometheus to Alertmanager alert lifecycle replay](examples/prometheus-alertmanager-alert-lifecycle/README.md)
drives a fictional gauge through a real rule and verifies matching firing
and resolved notifications at a loopback webhook.

The [textfile metrics publishing replay](examples/textfile-metrics-publish/README.md)
uses a local Node Exporter scrape to verify a published zero and preserve the
last complete reading after a failed update.

The [systemd scheduled job failure handling replay](examples/systemd-scheduled-job-failure/README.md)
checks fictional job exits and requires a completion receipt for the same run.

The [Service Dependency Planner replay](examples/service-dependency-planner/README.md)
orders fictional services and reports the prerequisite or cycle that blocks
an invalid startup plan.

The [systemd mount-dependent startup replay](examples/systemd-mount-dependent-startup/README.md)
verifies a fictional unit's mount dependency and checks that startup writes
stay on the scratch mount.

The [storage headroom replay](examples/storage-headroom/README.md)
checks measured capacity on the intended filesystem and reports reclaimable
estimates separately.

The [Docker Compose configuration replay](examples/compose-config-replay/README.md)
checks how override order changes a fictional service and its hash, and
verifies that Compose refuses a missing input.

The [OCI image archive verification replay](examples/oci-image-archive-verification/README.md)
checks the selected platform and the manifest, config, and layer digests
in a fictional archive before any import.

The [Docker volume reference replay](examples/docker-volume-inventory/README.md)
checks running and stopped container references and reports unknown when
a listed inspection is missing.

The [backup source preflight replay](examples/backup-source-preflight/README.md)
checks the mount, readiness marker, and payload before a backup starts.

The [backup freshness and restore evidence replay](examples/backup-freshness-restore-evidence/README.md)
checks whether fictional backup receipts are recent and whether a passing
restore receipt belongs to the same artifact.

The [backup readiness alerting replay](examples/backup-readiness-alerting/README.md)
turns fictional backup evidence into status metrics and checks which Prometheus alerts fire.

The [local Workbench stack](examples/workbench-local-stack/README.md)
runs three fictional browser chats with Open WebUI, local Ollama, retrieval, ClickHouse and Grafana.

The [seeded backup recovery drill](examples/seeded-backup-recovery-drill/README.md)
joins source preflight, a disposable SQLite restore, receipt verification, and Prometheus alerts.

The [Storage & Recovery dashboard](examples/storage-recovery-dashboard/README.md)
shows fictional backup age, restore verification, and the exact firing
alerts from the recovery drill in Grafana.

The [Restic snapshot recovery replay](examples/restic-snapshot-recovery/README.md)
verifies two versions of a fictional project and checks that a wrong password
leaves the restore target empty.

The [Restic snapshot retention preview](examples/restic-retention-preview/README.md)
checks a fictional keep and remove plan without changing the snapshot inventory.

The [off-host Restic repository copy verification replay](examples/restic-offhost-copy-verification/README.md)
checks a fictional repository copy for missing files and same-size corruption
against a frozen source manifest.

The [Redis append-only file recovery replay](examples/redis-aof-recovery/README.md)
checks which fictional keys survive restarts and verifies strict startup
refuses a truncated append-only log copy.

The [GnuPG encrypted backup recovery replay](examples/gpg-backup-recovery/README.md)
verifies a fictional archive after decryption and keeps failed attempts from
releasing a final plaintext file.

The [WebDAV verified transfer replay](examples/webdav-transfer-replay/README.md)
checks the SHA-256 of a staged fictional file before moving it and verifies
that an occupied destination stays intact.

The [Mobile Command replay](examples/mobile-command-replay/README.md)
checks phone-width worker navigation and signed-out access in a fictional
Grafana dashboard.

The [Node Command replay](examples/node-command-replay/README.md) verifies
fictional CPU, memory, and filesystem panels in disposable Grafana and
Prometheus. It distinguishes a measured zero from missing data.

The [Fleet Inventory replay](examples/fleet-inventory-replay/README.md)
shows registry presence, health freshness, and fictional Git coverage in a read-only view.

The [service registry reconciliation replay](examples/service-registry-reconciliation/README.md)
compares fictional registrations with running services in the same project
and reports unknown when a partial capture cannot establish absence.

[Service Backup Coverage Replay](https://github.com/TheOutlandsDev/service-backup-coverage-replay)
matches fictional service registrations to backup receipts.
The [seeded replay](https://github.com/TheOutlandsDev/service-backup-coverage-replay#run-the-seeded-replay)
records a matching nonempty receipt, marks a missing receipt unverified,
and rejects receipts for the wrong target or with zero bytes.

The [Grafana dashboard backup and restore replay](examples/grafana-dashboard-restore/README.md)
checks that a restored dashboard can query its datasource and detects a stale
snapshot or a missing datasource even when Grafana is healthy.

The [Grafana dashboard provisioning and rollback replay](examples/grafana-dashboard-provisioning-rollback/README.md)
queries each fictional revision and restores the last verified dashboard
file after a wrong panel value.

The [ClickHouse backup and restore replay](examples/clickhouse-backup-restore/README.md)
checks restored telemetry partitions and verifies that a populated target is
preserved when ClickHouse rejects the restore.

## Design direction

Charcoal surfaces, a red digital-wall motif, clear service labels and restrained
status colors create a consistent OUTLANDS workspace. Original SVG assets are
included. They contain no game artwork, game logos, external fonts or live
infrastructure screenshots. Use app-native theme settings where possible;
version-specific CSS should remain separate, reversible and tested on mobile.

## Validation status

Source checks and local Compose resolution are separate from an application
boot, owner-login test, recovery exercise or physical-device check. Read
[VALIDATION.md](VALIDATION.md) for exactly what was checked. This public example
has not been deployed as a complete stack. The QA table begins with **NOT RUN**
so you can record evidence for your own installation.

## Contribute

Questions, setup notes, accessibility improvements and reproducible bug reports
are welcome. Describe what you tried and the result you expected. You do not
need to contribute code to improve this guide. Read [CONTRIBUTING.md](CONTRIBUTING.md)
and omit credentials, private hostnames, device identities and live logs.

See [CHANGELOG.md](CHANGELOG.md) for the initial scope and
[SECURITY.md](SECURITY.md) for reporting sensitive findings.
