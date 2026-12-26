# What this workspace demonstrates

The blueprint teaches how to build and explain a private application workspace. Its public examples are original and fictional; they do not disclose a real deployment or claim that every upstream application supports the same theme or access method.

| Practice | Inspectable example | Test or decision boundary |
| --- | --- | --- |
| Systems and setup | [System map](25-systems-blueprint.md), [staged setup](26-workspace-setup.md), [planner code](../tools/workspace-plan/README.md), and [engineering methods](27-engineering-methods.md) | [Integrated portal](../modules/reference-systems/WORKSPACE.md) connects sessions, bounded inventory, permitted retrieval and advisory review; direct endpoint tests enforce reader restrictions, while real deployment acceptance stays separate. |
| Host assembly | [server-01 staged guide and fictional worksheet](../hosts/server-01/ASSEMBLY.md) | Source checks cannot establish cross-module wiring, app authorization, or recovery on a reader's host. |
| Disposable staging | [Hosted synthetic run method](../staging/server-01/README.md) | Hosted results apply to the checked image digests and ephemeral runner only; reader models, GPU and real routes require separate acceptance. |
| Catalog navigation | [server-01 Homepage module](../modules/catalog/homepage/README.md) | Fictional links do not deploy apps, grant access, or prove native UI rendering. |
| Observability | [Synthetic Prometheus/Grafana module](../modules/observability/synthetic-metrics/README.md) | Fictional state generator and source checks do not prove native dashboard or live ingestion. |
| Private entry | [Staged route guide and fictional access review](../modules/access/private-entry/README.md) | Offline fixture checks do not prove network or app authorization. |
| Host foundation | [Linux/Docker guide and isolated smoke fixture](../modules/foundation/docker-host/README.md) | Source and Compose resolution are separate from an installed daemon or a successful container run. |
| Modular host | [server-01 role](../hosts/server-01/README.md), [module contract](../modules/README.md), and [Ollama + Open WebUI example](../modules/ai/ollama-open-webui/README.md) | CPU defaults, an optional NVIDIA override, and a fictional inference worksheet do not prove a booted host, model inference, GPU use, or an access policy. |
| System design | [Architecture](01-architecture.md), [build path](02-build-path.md), and [Homepage example](../examples/homepage/README.md) | Compose resolution is separate from a running service. |
| Access design | [Owner access matrix](03-access-and-qa.md) | Allowed access and denial need separate observations. |
| Interface work | [App walkthroughs](07-app-walkthroughs.md) and original fictional demos | A static mockup is separate from a native application or physical phone. |
| Operations | [Backup and recovery method](05-operations.md) | A created snapshot is separate from a tested restore. |
| Evidence | [Delivery method](21-evidence-driven-delivery.md) and [offline ledger example](../examples/evidence-ledger/README.md) | A structurally valid record does not prove its observation. |
| Public release | [Publication review](22-publication-review.md), [fictional worked example](24-fictional-release-walkthrough.md), and [source checker](../scripts/check_public_source.py) | No scan or hash match guarantees privacy or rights clearance. |

Standalone public utilities live in [OUTLANDS Public Tools](https://github.com/TheOutlandsDev/outlands-public-tools). Relevant examples include the [Public Release Audit](https://github.com/TheOutlandsDev/outlands-public-tools/tree/main/tools/public-release-audit), [Hash Journal](https://github.com/TheOutlandsDev/outlands-public-tools/tree/main/tools/hash-journal), and [Server Maintenance Planner](https://github.com/TheOutlandsDev/outlands-public-tools/tree/main/tools/server-maintenance). Each has its own README and limits. Linking to a tool does not run it against a server or qualify it for a new environment.

The [Server Maintenance Planner replay](../examples/server-maintenance-replay/README.md) checks a fictional restart plan at the observation age limit, one second beyond it, and with an unverified backup.

The [Recovery Readiness Planner replay](../examples/recovery-readiness-replay/README.md) checks whether a fictional incident has fresh evidence for manual recovery review. It shows separate outcomes for stale health evidence and missing restore evidence.

The [Incident Timeline Checker replay](../examples/incident-timeline-replay/README.md) follows a fictional incident through resolution, a reopen at the cutoff, and an invalid transition.

The [Alert Correlation Planner replay](../examples/alert-correlation-replay/README.md) checks fixed-window grouping, component and key isolation, and stale component bindings with fictional alerts.

The [Component Health Snapshot Checker replay](../examples/component-health-snapshot-replay/README.md) checks a fictional health observation at the freshness limit, after the cutoff, and in maintenance.

The [Service Availability Incident Tracker replay](../examples/service-availability-incident-replay/README.md) resumes a fictional incident from saved state, measures its duration, and rejects a repeated observation.

The [Server Runtime Incident Classifier replay](../examples/server-runtime-incident-replay/README.md) checks a fictional outage, a scheduled maintenance warning, and a mismatch in the expected runtime state.

The [Maintenance Due Planner replay](../examples/maintenance-due-replay/README.md) checks fictional service intervals at the usage and time thresholds and shows how stale meter evidence affects the result.

The [Scheduled Task Preview replay](../examples/scheduled-task-preview-replay/README.md) renders a fictional restart across midnight, displays a saved running task, and rejects a timestamp without a UTC offset.

The [Telemetry Alert Evaluator replay](../examples/telemetry-alert-evaluator-replay/README.md) checks fictional CPU readings at the sustain threshold, the repeat boundary, and recovery.

The [SQLite Telemetry Store replay](../examples/sqlite-telemetry-store-replay/README.md) checks fictional snapshot persistence, unclean-session detection, and the exact retention cutoff in disposable databases.

The [Telemetry Chart Statistics replay](../examples/telemetry-chart-statistics-replay/README.md) checks a fictional telemetry summary, an unavailable series, and chart axis headroom.

The [Hardware Sensor Snapshot Validator replay](../examples/hardware-sensor-snapshot-replay/README.md) checks the freshness limit and minimum CPU readings in fictional temperature snapshots.

The [Sentinel thermal monitoring drill](../examples/sentinel-thermal-monitoring-drill/README.md) connects fictional sensor validation, sustained thermal alerts, and durable history in disposable SQLite.

The [NVIDIA Telemetry Output Parser replay](../examples/nvidia-telemetry-output-parser-replay/README.md) checks PCIe counter matching, missing measurements, and invalid encoding in fictional saved GPU output.

The [Hardware Event Diagnostic Assessor replay](../examples/hardware-event-diagnostic-assessor-replay/README.md) checks how fictional counter increases, hardware events, and unavailable readings change a recovery assessment.

The [Crash Telemetry Report replay](../examples/crash-telemetry-report-replay/README.md) checks the latest row by ID, the sample freshness cutoff, and refusal of a fictional SQLite export with a WAL sidecar.

The [Windows Hardware Event Payload Parser replay](../examples/windows-hardware-event-payload-parser-replay/README.md) checks event classification, input order, message cleanup, and malformed JSON handling on fictional saved records.

The [Windows Event Timeline Inspector replay](../examples/windows-event-timeline-inspector-replay/README.md) checks chronological ordering at the exact gap threshold, same-export record identity findings, and privacy in verified JSON and HTML reports.

The [Service Reliability & Incident Workbench replay](../examples/service-reliability-incident-workbench-replay/README.md) checks availability accounting, recovery based on distinct observations, and revision-bound evidence export using fictional inputs and disposable SQLite.
The [Offline Backup & Recovery Workbench replay](../examples/backup-recovery-workbench-replay/README.md) verifies snapshot hashes, restores a copy without the original index, and refuses an incorrect manifest hash using disposable SQLite.
The [Offline Data Import & Migration Workbench replay](../examples/import-migration-workbench-replay/README.md) verifies normalized SQLite rows and source provenance, rejects exact repeats, and blocks imports with conflicting keys.
The [Offline Release & Update Workbench replay](../examples/release-update-workbench-replay/README.md) checks blocked plans, revision-bound approvals, private handoff manifests, and export refusal after revocation.
The [Offline Test & Evidence Workbench replay](../examples/test-evidence-workbench-replay/README.md) verifies matching and mismatched checks, exact output evidence in SQLite, and refusal of a stale run plan before execution.
The [Offline SQL & Report Workbench replay](../examples/sql-report-workbench-replay/README.md) verifies bound query results, report field validation, and an unchanged fictional SQLite snapshot.
The [Offline Document & Template Workbench replay](../examples/document-template-workbench-replay/README.md) verifies a selected-section preview, the generated DOCX package and contents, and refusal of an incorrect preview hash.
The [Program Data Hub replay](../examples/program-data-hub-replay/README.md) verifies FTS5 search and idempotent ingestion, SQL export provenance, and rollback of an invalid dataset import.
The [Operations Analytics & Scenario Workbench replay](../examples/operations-analytics-workbench-replay/README.md) verifies seeded capacity and dispatch decisions, completion totals, and an idempotent event-batch retry.

The most useful contribution to this project is a small, reproducible improvement: a fictional fixture, a clearly bounded check, a readable result, and an explanation of what remains untested. See [Contributing](../CONTRIBUTING.md).
