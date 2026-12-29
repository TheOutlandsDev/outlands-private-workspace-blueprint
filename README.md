# OUTLANDS · Private Workspace Blueprint

Build a private, self-hosted workspace with local AI, observability, and
rehearsed recovery. Start with one runnable example and add the components you
need. The public configurations and fixtures use fictional data.

[Start here](docs/START-HERE.md) · [Architecture](docs/ARCHITECTURE-AT-A-GLANCE.md) · [All examples](docs/EXAMPLE-INDEX.md)

## See it running

[![The branded OUTLANDS Open WebUI chat showing Neri and the line 3 citation](assets/open-webui-seeded-workbench.jpg)](assets/open-webui-seeded-workbench.jpg)

*The OUTLANDS Open WebUI frontend running in an isolated Workbench. The fictional
Quillbarrow Relay question returns Neri, with a citation to line 3.*

[Run the seeded Workbench](examples/workbench-local-stack/README.md) to reproduce
the answer, the no-match and integrity-error cases, and the Grafana count checks.

[Replay the Copper Finch Coding Jobs patch](examples/coding-jobs-rollback/README.md)
to see the branded Coding Jobs tab and verify approval, install, and rollback.

[Run the Copper Orchard Storage & Recovery replay](examples/storage-recovery-dashboard/README.md)
to verify backup freshness, restore evidence, and the exact Prometheus alerts.

[Run the Offline Backup & Recovery Workbench replay](examples/backup-recovery-workbench-replay/README.md)
to verify a restore from a copied snapshot with an empty index and see how a wrong manifest hash is refused.

[Run the Verified Transfers replay](examples/verified-transfers-replay/README.md)
to verify a three-file restore and see why corrupt bundles and occupied destinations are refused.

[Run the Daily Cockpit refresh replay](examples/daily-cockpit-replay/README.md)
to see a current zero and a stale zero side by side after a partial refresh.

[Run the Fleet Inventory replay](examples/fleet-inventory-replay/README.md)
to see healthy, stale, and unavailable services alongside Git project coverage.

[Run the System Atlas snapshot refresh replay](examples/system-atlas-refresh/README.md)
to see how a verified inventory snapshot stays available through partial and late captures.

[Run the Incident Triage replay](examples/incident-triage-replay/README.md)
to see Case #1 open, a retry reuse it, and an unknown service stay queued.

[Run the Service Reliability & Incident Workbench replay](examples/service-reliability-incident-workbench-replay/README.md)
to see how distinct healthy readings resolve an incident and how the current review verifies eight export files.

[Run the Compute Pool dashboard replay](examples/compute-pool-dashboard-replay/README.md)
to see a lease stay held after a timeout and the next job take the slot after completion.

[Run the Workload Engineering Lifecycle replay](examples/workload-engineering-lifecycle/README.md)
to follow two fictional jobs from approved board cards to worker leases and verified completion.

[Run the Resource Capacity replay](examples/resource-capacity-replay/README.md)
to see why one worker can take a job while two others hold new work.

[Run the Hosted Systems dashboard replay](examples/hosted-systems-dashboard-replay/README.md)
to see why a running print queue can still be blocked by a required dependency.

[Run the Game Server Operations recovery replay](examples/game-server-recovery/README.md)
to see readiness return after restoring the fictional save from checkpoint 37 to 42.

[Run the Mobile Command replay](examples/mobile-command-replay/README.md)
to open worker telemetry at phone width and return with the same worker selected.

[Run the Node Command replay](examples/node-command-replay/README.md)
to see the filesystem panel flag low space while CPU and memory stay green.

[Run the Telemetry Chart Statistics replay](examples/telemetry-chart-statistics-replay/README.md)
to see zero plotted as a valid reading and four unusable samples excluded.

[Run the Forecast Baseline Evaluator replay](examples/forecast-baseline-replay/README.md)
to compare three one-step baselines across four fictional holdout readings.

[Run the OUT Engineering release-readiness replay](examples/out-engineering-readiness/README.md)
to see why a browser check from an earlier revision holds a release for review.

[Run the Release & Update Workbench replay](examples/release-update-workbench-replay/README.md)
to verify a fictional release handoff and see how revoking approval stops a second export.

[Run the Test & Evidence Workbench replay](examples/test-evidence-workbench-replay/README.md)
to see a matching result, a saved mismatch, and a stale plan refused before execution.

[Run the Production Planning Order Revision replay](examples/production-planning-order-revision-replay/README.md)
to see a fictional order rise from 50 to 60 units while rejected edits preserve the saved plan.

[Run the Production Planning Report Handoff replay](examples/production-planning-report-handoff-replay/README.md)
to attach a verified fictional planning report and see how the receiving CLI handles changed files and inconsistent totals.

[Run the Inventory Reorder Planning replay](examples/inventory-reorder-planning-replay/README.md)
to see how crossing the reorder point changes the suggested quantity and how an invalid count is refused.

[Run the Process Performance and Cycle Time replay](examples/process-performance-cycle-time-replay/README.md)
to compare cycle statistics with and without samples and see why an inconsistent run is refused.

[Run the Program Data Hub replay](examples/program-data-hub-replay/README.md)
to see one highlighted calibration result after two imports of a fictional observatory note.

[Run the Data Import & Migration Workbench replay](examples/import-migration-workbench-replay/README.md)
to trace imported rows to their source and verify that duplicate imports and conflicting keys preserve the saved ledger.

[Run the SQL & Report Workbench replay](examples/sql-report-workbench-replay/README.md)
to compare two query results from one SQLite snapshot and verify report field mappings.

[Run the Document & Template Workbench replay](examples/document-template-workbench-replay/README.md)
to verify a fictional DOCX against its reviewed preview and see how the wrong preview hash is refused.

[Run the Operations Analytics replay](examples/operations-analytics-workbench-replay/README.md)
to see how two fictional work items rank and why the others are blocked or held.

[Run the Homepage service directory replay](examples/homepage-directory-replay/README.md)
to see how three service cards report health and link availability separately.

[Run the Account Portal replay](examples/account-portal-replay/README.md)
to verify owner sign-in, restricted reader access, and session cleanup after sign-out.

[Run the Identity Administration replay](examples/identity-grant-replay/README.md)
to see how grant expiry and revocation change access while the observer stays signed in.

## Pick a project

| What you want to do | Where to start |
| --- | --- |
| **Run local AI and check citations** | [Open WebUI + Ollama Workbench](examples/workbench-local-stack/README.md) · [Retrieval Quality Evaluator](https://github.com/TheOutlandsDev/retrieval-quality-evaluator) |
| **Build a private workspace** | [Staged setup](docs/26-workspace-setup.md) · [Resource Pool Control Plane](https://github.com/TheOutlandsDev/resource-pool-control-plane) |
| **Host workloads and rehearse recovery** | [K3s recovery path](docs/START-HERE.md#rehearse-k3s-stateful-recovery) · [SPT/Fika guide](https://github.com/TheOutlandsDev/outlands-spt-k3s) · [DayZ guide](https://github.com/TheOutlandsDev/outlands-dayz-k3s) |
| **Try applications and developer tools** | [Public Tools](https://theoutlandsdev.github.io/outlands-public-tools/) · [Workflow Lab](https://github.com/TheOutlandsDev/workflow-lab) · [Workflow Dashboard](https://github.com/TheOutlandsDev/workflow-dashboard) |

## How the workspace fits together

~~~mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#09090B","primaryColor":"#141418","primaryTextColor":"#F4F4F5","primaryBorderColor":"#F43F5E","lineColor":"#F43F5E","edgeLabelBackground":"#1E1E24","clusterBkg":"#09090B","clusterBorder":"#B6B6C2","fontFamily":"system-ui, sans-serif"}}}%%
flowchart LR
    accTitle: OUTLANDS workspace overview
    accDescr: An owner reaches the catalog through private entry. Apps have their own access checks and connect to AI, telemetry or recovery guides.
    Owner["Owner browser"] --> Entry["Private entry"]
    Entry --> Catalog["Homepage catalog"]
    Catalog --> Apps["Apps with their own access checks"]
    Apps --> AI["Local AI and retrieval"]
    Apps --> Observe["Health and telemetry"]
    Apps --> Recover["Backup and recovery runbooks"]
~~~

Homepage gives the owner one place to find apps. Apps enforce their own access
checks. Local inference, service visibility, and recovery each have a separate
setup and verification path. See the [request flow and recovery diagrams](docs/ARCHITECTURE-AT-A-GLANCE.md)
for the individual components and boundaries.

## Engineering methods

- [Blueprint reference](docs/BLUEPRINT-REFERENCE.md) covers the host modules, original design, and companion projects.
- [Engineering methods guide](docs/27-engineering-methods.md) covers implementation, evidence, rollback, and release review.
- [Validation](VALIDATION.md) records the scope of the published checks. Use the examples to rehearse each path before applying it to your own system.

Original Blueprint material is [MIT licensed](LICENSE). Dependencies and brands
keep their [upstream terms](docs/third-party.md). See [Contributing](CONTRIBUTING.md)
and [Security](SECURITY.md).
