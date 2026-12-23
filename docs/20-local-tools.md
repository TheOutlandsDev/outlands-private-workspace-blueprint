# Local API tools: document without granting execution

[All app walkthroughs](07-app-walkthroughs.md) · [Architecture](01-architecture.md) · [Access and QA](03-access-and-qa.md)

API documentation helps developers understand a service. An interactive console can also mutate it.

![Original fictional Local developer tools mockup](../assets/local-tools-demo.jpg)

This is a screenshot of an original HTML teaching fixture, not a screenshot of the native app or a live deployment. It contains only invented data. Native appearance and supported customization vary by release.

## 1. Try the local example first

You need Python 3.9+ and a browser for this static demo. From the repository root:

```sh
python3 -I -B examples/app-tour/serve_demo.py --port 8766
```

Open `http://127.0.0.1:8766/local-tools.html`. Stop the server with Ctrl+C when finished. It serves only the fixed demo files on loopback. It has no app APIs, identity sessions, collector, automatic refresh or Docker connection. See the [demo README](../examples/app-tour/README.md).

## 2. Set up a separate staging copy

For an offline data-processing example, run the
[XML Recipe Inspector replay](../examples/xml-recipe-replay/README.md)
against three authored fictional recipes.
The [Document Intake Checker replay](../examples/document-intake-replay/README.md)
uses generated DOCX tables to show how duplicates, conflicts, and invalid values
affect a batch's readiness for review.
The [Document Chunk Planner replay](../examples/document-chunk-replay/README.md)
uses invented text to verify overlapping retrieval windows and their source pins.
The [Answer Evidence Checker replay](../examples/answer-evidence-replay/README.md)
checks whether fictional citations quote the expected span from the selected revision.
The [Context Manifest Checker replay](../examples/context-manifest-replay/README.md)
checks fictional document revisions and the order of their prerequisites.
The [Retrieval Evaluation Calculator replay](../examples/retrieval-evaluation-replay/README.md)
scores fictional rankings against explicit relevance judgments.
The [Score & Abstention Policy Checker replay](../examples/score-abstention-replay/README.md)
checks fictional recorded decisions against exact score, margin, and tie rules.
The [Label Mapping Contract Checker replay](../examples/label-mapping-replay/README.md)
checks fictional taxonomy changes and reports when a split needs a record-level rule.
The [Prompt Contract Diff replay](../examples/prompt-contract-replay/README.md)
checks fictional revisions and reports when a changed output field needs review.
The [Candidate Evaluation Gate Planner replay](../examples/candidate-evaluation-gate-replay/README.md)
checks fictional baseline and candidate predictions against explicit review criteria.
The [Offline Evaluation Metrics Calculator replay](../examples/offline-evaluation-metrics-replay/README.md)
verifies exact classification metrics, undefined precision, and empty-input rejection with fictional counts.
The [Evaluation Slice Coverage Checker replay](../examples/evaluation-slice-coverage-replay/README.md)
checks whether fictional evaluation groups meet their declared minimums and count overlapping cases correctly.
The [Annotation Agreement Reporter replay](../examples/annotation-agreement-replay/README.md)
checks label agreement, missing reviews, and stale item references with fictional annotations.
The [Dataset Partition Integrity Checker replay](../examples/dataset-partition-integrity-replay/README.md)
checks fictional equipment groups across splits and reports repeated declared hashes with conflicting labels.
The [Training Selection Contract Checker replay](../examples/training-selection-replay/README.md)
checks a fictional training selection against a current approval, an explicit exclusion, and a stale approval.
The [Annotation Export Handoff Checker replay](../examples/annotation-export-handoff-replay/README.md)
checks fictional annotation approvals, expected label counts, and category mappings before manual export review.
The [Binary Probability Error Calculator replay](../examples/binary-probability-error-replay/README.md)
checks exact squared-probability error, incomplete outcomes, and a stale prediction using fictional HVAC cases.
The [Fixed-Bin Reliability Reporter replay](../examples/fixed-bin-reliability-replay/README.md)
checks exact per-bin gaps, a gap between bins, and an incomplete outcome record using the same fictional cohort.
The [Calibration Map Contract Checker replay](../examples/calibration-map-contract-replay/README.md)
checks whether fictional map declarations are equivalent, changed, or invalid before any application.
The [Probability Vector Contract Checker replay](../examples/probability-vector-contract-replay/README.md)
checks exact sums and class coverage for fictional HVAC probability vectors.

The [Model Interface Revision Checker replay](../examples/model-interface-revision-replay/README.md)
compares fictional model declarations for an optional input and an output shape change,
and checks that a stale revision pin is rejected before comparison.

The [Inference Receipt Reconciler replay](../examples/inference-receipt-replay/README.md)
checks a fictional fallback success, a missing fallback receipt, and a final output hash mismatch.

The [Feature Window Lineage Checker replay](../examples/feature-window-lineage-replay/README.md)
checks an on-time fictional observation window and withholds lineage for a late reading or a stale revision.

The [Rolling-Origin Backtest Planner replay](../examples/rolling-origin-backtest-replay/README.md)
compares expanding and capped training windows and checks that a short grid produces no partial fold.

The [Offline Forecast Baseline Evaluator replay](../examples/forecast-baseline-replay/README.md)
compares three one-step baselines on invented readings and withholds scores for a gap or conflict.

The [Forecast Error Analyzer replay](../examples/forecast-error-replay/README.md)
matches fictional forecasts to observations, checks overall and per-horizon scores,
and withholds both when an observation is pending or conflicts.

The [Prediction Interval Coverage Checker replay](../examples/prediction-interval-replay/README.md)
checks inclusive interval endpoints, distances for misses on both sides, and score withholding for a pending observation.

The [Distribution Comparison Reporter replay](../examples/distribution-comparison-replay/README.md)
checks fixed-bin counts, exact share differences, and withholding when a reading ID conflicts.

The [Regression Comparison Reporter replay](../examples/regression-comparison-replay/README.md)
compares fictional test results with the same case contract and flags output regressions or contract changes.

The [Evidence Completeness Checker replay](../examples/evidence-completeness-replay/README.md)
checks required evidence roles and result bindings for a fictional test whose output mismatched its expectation.

The [Test Run Coverage Checker replay](../examples/test-run-coverage-replay/README.md)
checks planned, completed, and matched counts for a fictional run with missing or incomplete results.

The [Run Provenance Checker replay](../examples/run-provenance-replay/README.md)
checks fictional run artifact hashes and producer order with a changed result and a forward reference.

The [Approval Scope Checker replay](../examples/approval-scope-replay/README.md)
checks fictional review coverage at an exact revocation point and rejects a grant for a prior artifact revision.

The [Run Artifact Manifest Builder replay](../examples/run-artifact-manifest-replay/README.md)
builds and checks a fictional run manifest, verifies stable ordering, and refuses a missing artifact binding.

The [Review Queue Contract Checker replay](../examples/review-queue-contract-replay/README.md)
checks whether a fictional release is ready for manual review, and verifies blocker and competing-entry reports.

The [Release Preflight replay](../examples/release-preflight-replay/README.md)
plans a fictional update and checks launcher metadata, a changed candidate, and an unlisted launcher target.

The [Verified Transfers backup and restore replay](../examples/verified-transfers-replay/README.md)
restores fictional release files from a pinned backup and checks corrupted bundles and occupied destinations.

Start with the service's public schema and a static documentation page. A resource-pool API and a Python-service template can share a consistent navigation style without sharing credentials or execution privileges. Keep local-only tools labeled as local; a loopback URL on a phone targets the phone.

This minimal OpenAPI example documents a read-only health response. It is an example contract, not a running server:

```yaml
openapi: 3.0.3
info:
  title: Example Service
  version: 0.1.0
paths:
  /health:
    get:
      responses:
        '200':
          description: Service answered; dependencies checked separately
```

Use a selected OpenAPI renderer in an isolated development environment. Review or disable its interactive request feature for an observer route. GET-only documentation does not prove that all underlying APIs are read-only. Do not expose a development debugger or local shell as a convenience endpoint.

## 3. Match the OUTLANDS design

Use a shared header, syntax colors with adequate contrast and a clear environment label. Keep request examples fictional. For a branded local service baseline, separate static documentation from the application and its credentials. The fixture has no Try it out control, fetch logic or backend connection.

The [shared demo CSS](../examples/app-tour/tour.css) styles our own fixtures only. It is not a universal injection stylesheet. Keep dark surfaces, a red wall, visible focus, clear labels and distinct status meanings. Prefer supported native customization; hold an adapter when the installed version has not been reviewed.

## 4. Add a safe Homepage link

In your private Homepage `services.yaml`, add the staging destination only after checking its access boundary. A fictional native Homepage entry looks like this:

```yaml
- Examples:
    - Local developer tools:
        href: https://local-tools.example.invalid/
        description: Private staging · verify access separately
```

Replace the address locally. A link does not implement owner-only access. Use a private route, an explicit owner gate where needed, and the app's native login. Keep Grafana on its own password and defer shared app sign-in. No identity or networking state is created by this example.

## 5. Verify before promoting

| Check | Reader's real staging result |
| --- | --- |
| Homepage link opens the intended app and path | NOT RUN |
| Native app version and data location recorded privately | NOT RUN |
| Owner allowed; signed-out and non-owner users denied | NOT RUN |
| Portrait, landscape, keyboard focus and reload usable | NOT RUN |
| No secrets/private data in screenshots or browser errors | NOT RUN |
| Observer route cannot perform app mutations | NOT RUN |
| Prior working release can be restored | NOT RUN |

Check both phone and PC. A browser viewport simulation is useful but does not replace a physical-device check. Do not equate an HTML response, fixture screenshot or source validation with end-to-end app acceptance.

## 6. Troubleshoot and roll back

If documentation loads but an API fails, distinguish static delivery from runtime health and authorization. Keep raw stack traces and environment values private. Roll back the documentation bundle separately; an API version or database migration needs its own compatibility and recovery plan.

Keep a timestamped private backup before any approved native theme edit. Change one app at a time. Stop on unexpected behavior instead of repeatedly recreating containers. Use the [operations checklist](05-operations.md) to distinguish a visual rollback from restoring application data.

## Official reference

Use the [official Local developer tools reference](https://spec.openapis.org/oas/v3.0.3.html) for the exact version you deploy. Checked 2026-10-23. Original fixture/source checks and Browser verification are recorded separately in [VALIDATION.md](../VALIDATION.md). Upstream terms remain separate from this repository's MIT license; see [third-party boundaries](third-party.md).
