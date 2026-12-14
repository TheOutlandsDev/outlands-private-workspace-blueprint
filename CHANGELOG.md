# Changelog

## Unreleased

- **Restic off-host copy verification.** Added a synthetic replay that accepts a complete copy and rejects both missing files and same-size corruption. [PR #70](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/pull/70) · [Commit `9dc8931`](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/commit/9dc8931a941b74637b669166d966d343c00ba321)
- **Loki restart readiness.** Added a replay that waits for readiness before sending logs, skips the write on timeout, and verifies that logs remain queryable after restart. [PR #71](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/pull/71) · [Commit `855dfde`](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/commit/855dfde028cc950ec3c5ee39e73caed66ac46466)
- **Prometheus bind-mounted reload.** Added a replay that detects when an atomic config replacement leaves a stale file mounted and verifies that rebinding activates the updated scrape jobs. [PR #72](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/pull/72) · [Commit `6934f8d`](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/commit/6934f8da2382719d63d3c6b0be35a518ff89281e)
- **Grafana provisioning rollback.** Added a replay that rejects a dashboard with an incorrect panel value, restores the exact prior file, and verifies the restored value through Grafana. [PR #73](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/pull/73) · [Commit `c93110a`](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/commit/c93110a48b933ead9f52455e83a15fb5203f3346)
- **Prometheus to Alertmanager alert lifecycle.** Added an offline replay that verifies no notification while healthy, one firing notification, and one resolved notification with the same alert fingerprint. [PR #74](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/pull/74) · [Commit `2dd2337`](https://github.com/TheOutlandsDev/outlands-private-workspace-blueprint/commit/2dd2337713bfe3d5c4875b17a8c555696ca39a9c)

GitHub credits `TheOutlandsDev` with submitting and merging all five PRs.

## Synthetic native authentication — 2026-11-17

- Added a fixture-only OIDC Authorization Code/PKCE adapter using maintained OAuth/JWT libraries, exact invented issuer/subject role mapping, ephemeral secure sessions and no demo-password fallback.
- Added an invented one-use-code issuer, invalid-token and endpoint tests, and a finite verified loopback HTTPS rehearsal with temporary client-local trust and private durable synthetic state.
- Added an isolated hash-pinned setup guide, dependency notices and required CI checks, including pull requests targeting feature branches. No real provider, TLS trust, identity, route or staging configuration is changed.

## Durable synthetic state and recovery — 2026-11-17

- Added explicit private generation-based persistence for the fictional corpus, active deletions and source scenario, with ephemeral sessions, exclusive process locking and checksum validation.
- Added no-overwrite snapshot/restore, explicit schema upgrade/rollback and confirmed reset with preserved history, plus a disposable recovery rehearsal.
- Added restart/abrupt-exit and failure-injection acceptance tests. Default runs remain memory-only; no real state, account, provider or backup destination is imported.

## Integrated synthetic workspace — 2026-11-16

- Connected the four systems through one loopback portal with responsive owner/reader views, permission-filtered search, inventory summaries and owner-only advisory details.
- Added reversible owner-only source-state and in-memory deletion controls with endpoint-level authorization, session CSRF and Origin checks. Added direct endpoint acceptance tests and a setup/rollback walkthrough.
- Corrected browser form sign-in by using a same-origin referrer policy while retaining rejection of missing, null and foreign mutation origins.
- Extended the bounded source file cap from 215 to exactly 219 for four reviewed additions; existing byte and privacy checks remain active.

## Working synthetic reference systems — 2026-11-16

- Implemented the four previously design-only roles: a loopback identity gate with retrieval integration, bounded source inventory, admitted lexical retrieval, and offline advisory range review.
- Added setup/rollback guides, invented accounts/documents/source files/products, and tests including real loopback HTTP access denial and logout. No real provider, corpus, inventory or route was imported.
- Added SYNTHETIC_RUNTIME planner coverage while preserving every reader acceptance gate at NOT_RUN. The source screen file cap now matches the reviewed 215-file tree; its byte bounds and refusal checks remain active.

## Systems, setup and engineering methods — 2026-11-16

- Added a system map, ordered setup guide, maintenance and rollback method, and explicit design-only contracts for optional systems.
- Added an offline dependency planner with strict fictional input, three profiles, refusal tests, and acceptance gates fixed at NOT_RUN.
- Linked existing runtime modules and engineering tools without importing operational data or deploying services.

## Local pre-upload review aid

- Added a reusable offline exact-file text screen, private terms input, and owner-only no-overwrite review receipt for a staged public export.
- Added an invented two-file walkthrough and refusal tests; CI runs the fictional example. A passing screen does not approve publication or replace manual privacy, rights, diff, and destination review.

## server-01 bounded private host trends

- Added an opt-in foreground collector for bounded CPU, available-memory, and root-filesystem samples, with no network endpoint, Docker socket, schedule, or automatic cleanup.
- Added an invented time series and reproducible static dashboard. Real percentages and timestamps are written only to new owner-private files outside the repository; failures preserve partial evidence and cannot render as complete.
- Added mocked source, privacy-boundary, and no-overwrite tests. No owner host or CI runner was sampled for this increment.

## server-01 opt-in host-health snapshot

- Added a one-shot local Linux resource check for aggregate CPU, available memory, and root-filesystem space. It prints fixed labels only and stores or sends no readings.
- Added invented fixture data and mocked offline tests. The reader chooses any live run; no owner host or CI runner was sampled for this module.
- Linked the optional module from the host guide and quick-start without changing the existing fictional Prometheus/Grafana project.

## Disposable server-01 CPU inference fixture

- Added a separate, bounded model pull and fictional inference check after the existing disposable AI recovery rehearsal.
- Selected a small Apache-2.0 instruction model from upstream sources and required its published identifier, one-model inventory, size bound, and no Docker GPU request before generation.
- Kept pull progress and generated text out of CI logs; a completed hosted run is required before claiming native inference. Reader installations and model choices retain their own `NOT RUN` gates.

## server-01 reader quick-start

- Added a read-only local Docker-context preflight and an additive helper that copies reviewed runtime fixtures into a new private directory with blank configuration files and an unrun acceptance worksheet.
- Added ordered AI, fictional metrics, and catalog setup steps with explicit local login, denial, and evidence gates. Remote entry, model choice, and backup destinations remain private reader decisions.
- Added offline refusal tests and a complete-checkout copy test in source CI. No owner host, Docker daemon, model, or private route was used to prepare this change.

## Disposable server-01 AI recovery rehearsal

- Added a runner-local archive and fresh-project restore of both synthetic AI volumes after the existing native and browser checks.
- Verified fictional owner login after restart and restore, original session continuity, signup and signed-out denial, model-volume marker, loopback bindings, and internal Ollama connection.
- Added offline archive boundary tests. No model, real backup material, provider, destination, or host recovery is included.

## server-01 Ollama local operations

- Set Ollama's documented cloud-disable switch in the CPU-default Compose example.
- Added a private resource-planning checklist and an opt-in, interactive fictional inference smoke script that requires an already installed model.
- Added offline tests for the cloud switch, missing model, private environment file, empty response, and optional GPU overlay. No model was downloaded or inferred against for this change.

## Disposable server-01 synthetic staging

- Added a same-repository, read-only-permission GitHub Actions job for fresh AI, fictional metrics, and catalog projects on a disposable runner.
- Added bounded native HTTP, API denial, Prometheus mode, provisioning, and Chromium DOM checks using only fictional accounts and links.
- Model inference, GPU use, private routes, long-term recovery, and any real host remain outside the hosted run.

## server-01 Homepage catalog module

- Added a separate local Homepage project with fictional WebUI and optional Grafana cards, blank private image and operator inputs, and loopback-only binding.
- Added offline checks for placeholder links, no Docker socket or API widgets, and no claimed shared login or deployed app.
- Linked the module into the host assembly path; no real route, app, account, destination, or host state was exported or changed.

## server-01 Ollama hosting expansion

- Added a provider-neutral model selection and resource-planning path, a fictional inference worksheet, and native WebUI connection checks.
- Added an opt-in one-GPU NVIDIA Compose override for an isolated test host; CPU remains the default, and no device inventory or real model reference is published.
- Expanded offline boundaries and negative tests; no image, model, driver, container, account, or host setting was changed.

## server-01 assembly guide

- Connected the published foundation, AI, synthetic metrics, and optional private entry modules in a staged reader path.
- Added a fictional `NOT_RUN` worksheet and offline checks for module independence, no real target, no backup destination, and no unearned access or deployment claim.
- No host service, route, account, recovery location, or operator state was exported or changed.

## server-01 synthetic observability module

- Added a local-only Prometheus/Grafana example that scrapes a fictional metrics source with fresh, stale, and unavailable modes.
- Added an original three-panel dashboard, offline boundary tests, and a private-file guard; no live host telemetry or backup location was exported.
- Raised the bounded public source screen from 128 to 192 files with an updated fail-closed boundary test.

## server-01 private entry reference

- Added an optional synthetic Serve staging guide and a fictional access review covering both network and app denial.
- Added an offline fixture checker and negative tests; no tailnet policy, real route, identity, or live access state was exported or changed.

## server-01 Docker host foundation example

- Added a synthetic Linux/Docker host preparation guide and a separate no-network, no-port smoke Compose fixture.
- Added offline isolation checks and negative tests; no host installation, container run, or private operator data was included.

## server-01 modular host and AI hosting example

- Added a synthetic `server-01` host role, a module contract, and a CPU-oriented Ollama/Open WebUI Compose example.
- Added blank private inputs, loopback WebUI binding, internal-only Ollama networking, offline boundary checks, and installation, bootstrap, backup, upgrade, and rollback guidance.
- No live host configuration, model inventory, account, volume data, remote route, or deployment result was exported.

## Fictional release walkthrough

- Added a worked create-verify-refuse example and a separate publication decision table.
- Linked the example from the project map and release tools guide.

## Explicit-allowlist release manifest creator

- Added an offline manifest creator with no-overwrite output and fictional fixtures.
- Added creator contract tests and a create-then-verify CI example; privacy and rights review remain separate.

## Public source screen capacity

- Raised the bounded source file ceiling to 128, retaining byte and content checks.
- Added offline tests for the 128/129 file boundary and private-path detection.

## Fictional release manifest verifier

- Added an offline exact-file verifier, a fictional export and seven contract tests.
- Added PR CI steps for the verifier; privacy and rights clearance remain separate reviews.

## Engineering method and fictional evidence ledger

- Added an evidence-driven build method, a public-export review, and a map of the project's inspectable practices.
- Added a bounded offline ledger example with fictional `NOT_RUN` checks and four contract tests.
- Kept source validation, native access, physical-device use, and recovery as separate evidence claims.

## 0.2.0 · Dockhand theme walkthrough

- Beginner steps for a local, fictional container-workspace preview.
- Original CSS adapter, red-wall SVG and guarded Nginx design fragments.
- Clearly labeled desktop/portrait mockup screenshots.
- Responsive demo checks, explicit native-validation limits and staged rollback guidance.


## 0.1.0 · Initial public blueprint

- Architecture and phased build guide for a private branded app workspace.
- Local-only Homepage Compose example with explicit image selection.
- Original black/red SVG artwork and scoped CSS.
- Owner-access, restricted Browser QA, fleet freshness and operations guidance.
- Source privacy/link checker and explicit validation boundaries.

No live deployment records, native app forks, private adapters, runtime
collectors, credentials or universal shared-sign-in installer are included.

## 2026-10-23 · App walkthrough library

- Added thirteen beginner guides and a linked catalog index.
- Added thirteen original fictional HTML demos with shared local artwork/CSS and an exact-route loopback server.
- Grouped Grafana dashboard roles; retained native login and kept Pelican out of scope.
- Custom apps use original teaching contracts; no private app implementation or runtime configuration is published.
