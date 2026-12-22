# Engineering methods for a private workspace

Build small increments that another reader can inspect and reproduce. The unit
of work is a concrete behavior, a bounded implementation, a fictional fixture,
and an honest statement of acceptance. Keep original operational material in its
private location; create public examples from invented inputs.

## Design and implement

1. State the trigger, intended result and boundary. For example: an invented
   source becomes stale, so the fictional dashboard must show stale rather than
   healthy. Define what the change cannot establish.
2. Identify interfaces and authority. A catalog link grants no app access; a
   collector reads only an approved scope; a document supplies data, never tool
   instructions. Give each module its own inputs, state and recovery path.
3. Implement the smallest useful behavior. Prefer explicit inputs, fixed output
   fields, bounded reads, no-overwrite private outputs and refusal on ambiguity.
   Optional network or host access must have a separate, explicit entry point.
4. Test a useful success case and meaningful failure cases: missing input,
   malformed state, partial coverage, unavailable service, denied access and
   failed recovery where applicable. Do not substitute mocked calls for native
   acceptance evidence.
5. Review the exact diff and notices. Keep copied or adapted components traceable
   to their primary source and license. A clean scan does not establish rights.

The [workspace planner](../tools/workspace-plan/README.md) demonstrates this method
without touching a host: strict fixture shape, dependency ordering, cycle refusal,
fixed errors and acceptance fields that cannot become successful through planning.
The [four working synthetic systems](../modules/reference-systems/README.md)
extend this approach to actual session-to-retrieval access checks, bounded source
counting, document deletion and advisory matching.
The [evidence ledger](../examples/evidence-ledger/README.md) and
[release tools](../examples/release-manifest/README.md) supply other small examples.

## Separate evidence from inference

| Observation | What it establishes | What still needs checking |
| --- | --- | --- |
| Source tests pass | Checked code behaved as the fixtures require | Native app compatibility, live settings and complete deployment. |
| Compose resolves | Selected configuration is structurally resolvable | Running services, effective binding, owner login and access denial. |
| Fresh synthetic metric | Fictional freshness behavior works | Live collector coverage, alert delivery and retention. |
| One saved file restores | That file was recovered in that exercise | Application consistency, account continuity and full recovery. |
| Offline source count | Included saved files were counted by stated rules | Authorship, excluded work, unsaved changes and full discovery. |
| Public advisory matches a version | Review may be needed | Installed configuration, reachability, exploitability and remediation. |

For each acceptance gate, privately record UTC observation time, exact software
or source revision, expected result, actual result, evidence reference and limits.
Use `NOT_RUN`, failed, partial and unverified honestly. Keep earlier failed runs
when a fix passes. The [delivery method](21-evidence-driven-delivery.md) explains
how evidence progresses from a source check to observed behavior.

## Turn private work into a public example

Write an invented fixture from the general interface and method. Avoid exporting
real configuration and trying to remove every sensitive field afterward. Exclude
real host and account identities, network topology, model inventories, data,
security findings, backup providers and destinations, and operational timestamps
that identify private activity. Check filenames, links, screenshots, metadata,
history, commit messages and PR text as well as code.

Before the first public branch upload, freeze an exact file selection and hashes,
run the [pre-upload review aid](../tools/preupload-check/README.md), run relevant
source tests, and complete manual privacy, synthetic-data, provenance, rights,
diff and destination review. Public branches expose their contents before CI.
Use only safe filenames and generic naming combinations for bounded provenance
searches. No indexed match is limited search evidence, not ownership clearance.
Keep manifests, private terms, completed worksheets and receipts outside Git.

After uploading the reviewed bytes, inspect the remote file list and compare
content hashes, wait for required checks, and merge through the protected PR
path. Verify the resulting default branch and distinguish hosted results from
reader-host acceptance. Preserve the existing visibility and license. Follow
the [publication review](22-publication-review.md) for the complete boundary.

## Project RAG walkthrough

Use these two offline examples to inspect document admission, access-filtered
retrieval, and evidence scoring. Start with a checkout of this Blueprint, Git
and Python 3.10 or later on Linux.

### Admit fictional documents

Open the [fictional corpus](../modules/reference-systems/fixtures/corpus.example.json).
Each document has an ID, an admission flag, a rights declaration and an audience.
For example, the handbook is available to owner and reader, and the owner note
is available only to owner. The [retrieval guide](../modules/reference-systems/RETRIEVAL.md)
explains how the engine validates the fixture and filters chunks before ranking.

### Search as owner and reader

From the Blueprint root, run the same query for both roles.

```sh
python3 -I -B modules/reference-systems/run.py retrieval --demo owner recovery
python3 -I -B modules/reference-systems/run.py retrieval --demo reader recovery
```

| Demo role | Expected results for `recovery` |
| --- | --- |
| Owner | One result with `source_id` equal to `fictional-owner-note` |
| Reader | An empty `results` array |

Both outputs set `synthetic_fixture` to true and `answer_generated` to false.
The demo role stands in for trusted caller context. Use the
[integrated workspace](../modules/reference-systems/WORKSPACE.md) to see
how its session supplies a role.

### Replay evidence scoring

In a separate directory, clone the public Retrieval Quality Evaluator.
It scores its own lexical and extractive baseline against 26 authored
fictional documents, using separate frozen tasks and expected answers.

```sh
git clone https://github.com/TheOutlandsDev/retrieval-quality-evaluator.git
cd retrieval-quality-evaluator
python3 -B -m unittest discover -s tests -v
python3 -B -m rag_quality.cli --split development
python3 -B -m rag_quality.cli --split heldout
```

| Split | Correct cases | Required abstentions satisfied |
| --- | --- | --- |
| Development | 8/8 | 4/4 |
| Held-out fixtures | 8/8 | 4/4 |

In each summary, look for `caseCorrectnessPasses` and
`answerabilityPolicy.requiredAbstentionsSatisfied`. The evaluator measures
ranking, source selection, claims, citations and abstention separately.
An irrelevant citation can fail even when a relevant document was retrieved.
The expected answers in both fixture splits are visible to readers.
[Evaluator methods](https://github.com/TheOutlandsDev/retrieval-quality-evaluator/blob/main/METHODS.md)

To score Blueprint search and compare it with the evaluator’s baseline on both fictional splits, follow the [Blueprint retrieval replay](https://github.com/TheOutlandsDev/retrieval-quality-evaluator/blob/main/examples/blueprint-replay/README.md).

The Blueprint retrieval demo and the evaluator are independently runnable.
This walkthrough uses their fixed fictional inputs and exercises local
retrieval and scoring. Live ingestion, deployed access controls and model
quality remain separate checks.

Before evaluation, use the [Evaluation Fixture Split Validation replay](../examples/evaluation-fixture-split-validation/README.md)
to verify frozen fictional fixtures and catch exact duplicates across the
development and held-out splits, including copies saved under a new name.

Use the [Model Evaluation Receipt Binding replay](../examples/model-evaluation-receipt-binding/README.md)
to verify that a fictional passing result belongs to the expected job, attempt,
candidate, and evaluation version before recording acceptance.

Use the [Held-Out Evaluation Acceptance replay](../examples/held-out-evaluation-acceptance/README.md)
to apply a frozen rubric to fictional results, verify mandatory checks, and
withhold acceptance when any expected result is missing.

Use the [Lesson Candidate Review replay](../examples/lesson-candidate-review/README.md)
to stage a passing fictional lesson for review, hold a regression, and reject an
approval tied to an earlier lesson digest.

Use the [Reviewed Lesson Pack Assembly replay](../examples/reviewed-lesson-pack-assembly/README.md)
to assemble a deterministic pack from approved fictional lessons and reject
pending or changed revisions before creating an output file.

Use the [Lesson Evaluation Handoff replay](../examples/lesson-evaluation-handoff/README.md)
to run the fictional workflow from fixture validation through pack assembly
and check where a wrong-attempt receipt or a stale approval stops the handoff.

Use the [Coding Queue Manifest Admission replay](../examples/coding-queue-manifest-admission/README.md)
to verify approval of the exact fictional manifest and check the source and
lesson pack hashes before reserving a queue.

Use the [Coding Queue Recovery replay](../examples/coding-queue-recovery/README.md)
to preserve fictional queue outcomes after an interruption and reserve only
the original unstarted tasks under a newly reviewed manifest.

Use the [Coding Queue Budget Enforcement replay](../examples/coding-queue-budget-enforcement/README.md)
to verify a fictional request reservation against the queue cap, task cap,
and deadline using disposable SQLite and a seeded clock.

Use the [Coding Queue Cancellation replay](../examples/coding-queue-cancellation/README.md)
to stop fictional task reservations and require matching settlement evidence
before a reviewed follow-on can carry the unstarted task.

Run the [Coding Queue Lifecycle replay](../examples/coding-queue-lifecycle/README.md)
to verify the whole fictional sequence in one disposable ledger. It checks
input pins before admission and carries the original request cap and deadline
across cancellation, settlement, and reviewed recovery.

Use the [Coding Jobs multi-file install and rollback replay](../examples/coding-jobs-multifile-rollback/README.md)
to switch two fictional file changes into service together. The replay checks
that interrupted staging preserves the baseline and that rollback refuses to
overwrite an edit made after activation.

Use the [Coding Jobs Activation Recovery replay](../examples/coding-jobs-activation-recovery/README.md)
to reconcile a pending install after the installer exits. A fresh process
checks the active release and records an interruption, a single completion
receipt, or a hold.

Use the [Compute Fabric Dispatch Handoff replay](../examples/compute-fabric-dispatch-handoff/README.md)
to recheck a fictional worker at handoff time. The replay records one
reservation and simulated dispatch for an eligible job. It keeps the job
queued if the worker starts draining or its target volume lacks a reading.

Use the [Compute Fabric Worker Acknowledgment replay](../examples/compute-fabric-worker-acknowledgment/README.md)
to match a fictional worker response to the dispatched job and its lease.
The replay records acceptance once, holds the reservation on timeout, and
rejects a response that points to a different job, worker, or lease.

Use the [Compute Fabric Completion and Lease Release replay](../examples/compute-fabric-completion-release/README.md)
to verify a fictional result before releasing the worker's lease. The replay
checks that the worker can take the next job and that an old completion
receipt leaves the new lease intact.

Use the [Compute Pool dashboard replay](../examples/compute-pool-dashboard-replay/README.md)
to inspect fictional active leases, queued jobs, and completion history in a
browser. The snapshots show a pending acknowledgment, a timeout that preserves
the lease, and a verified completion followed by reassignment.

Use the [Program Tracker board handoff replay](../examples/program-tracker-board-handoff/README.md)
to import fictional program work into a board. It verifies stable card IDs
on a repeat import and preserves newer board state when an outdated revision
arrives.

Use the [Workload Engineering intake replay](../examples/workload-engineering-intake/README.md)
to turn an approved fictional board card into a queued job. It reuses the
original job on repeat submission and records a refusal when approval refers
to an outdated board revision.

Use the [Workload Engineering lifecycle drill](../examples/workload-engineering-lifecycle/README.md)
to follow the same fictional work item from board approval through dispatch,
worker acknowledgment, and result verification. The drill also checks that
an unacknowledged dispatch or a conflicting result keeps the lease held.

Use the [Hosted Systems dashboard replay](../examples/hosted-systems-dashboard-replay/README.md)
to check how a scoped runtime capture affects a fictional service and its
dependencies. Disposable Grafana and Chromium show Ready, Blocked, and
Unknown, including the dependency behind each hold.

### Replay counts-only retrieval telemetry

Follow the [fictional retrieval and telemetry replay](../examples/retrieval-telemetry/README.md)
to see a local retrieval service feed one count per outcome into ClickHouse
and Grafana. The Compose rehearsal checks a match, a no-match response,
and a source integrity failure.

## From request telemetry to backup and restore

Use these three replays to follow the evidence from a request through backup
coverage and recovery. Each replay has its own fictional fixtures.

Use Python 3.12 and run this command from the root of each replay checkout.

```sh
python3.12 -I -B replay.py
```

1. **Check request telemetry.** Two successful requests share a route
   template, and two unknown paths share one label. A failing request returns
   500. Its application logs and metrics omit the planted values.
   [Run Service Telemetry Privacy Replay](https://github.com/TheOutlandsDev/service-telemetry-privacy-replay/blob/25e58aa0fb6f0336592d714bb7df0851e6790af3/README.md#run-the-seeded-replay) ·
   [Expected output](https://github.com/TheOutlandsDev/service-telemetry-privacy-replay/blob/25e58aa0fb6f0336592d714bb7df0851e6790af3/fixtures/replay.expected.json)
2. **Check backup coverage.** The matching 4,096-byte receipt is recorded.
   The missing receipt stays unverified, and the wrong-target and zero-byte
   receipts are flagged.
   [Run Service Backup Coverage Replay](https://github.com/TheOutlandsDev/service-backup-coverage-replay/blob/dd248d259e7ca083c4cf506c1af0bd6b874fdb52/README.md#run-the-seeded-replay) ·
   [Expected output](https://github.com/TheOutlandsDev/service-backup-coverage-replay/blob/dd248d259e7ca083c4cf506c1af0bd6b874fdb52/fixtures/replay.expected.json)
3. **Check the restored records.** The complete SQLite backup restores three
   records totaling 42. Damage fails the checksum check, and the readable
   backup missing a record fails the expected-state check.
   [Run SQLite Backup and Restore Replay](https://github.com/TheOutlandsDev/sqlite-backup-restore-replay/blob/0185e2354765f3c383977e5d634bf2bc0187831f/README.md#seeded-sqlite-backup-and-restore-replay) ·
   [Expected output](https://github.com/TheOutlandsDev/sqlite-backup-restore-replay/blob/0185e2354765f3c383977e5d634bf2bc0187831f/fixtures/replay.expected.json)

A receipt records a backup result. The restore check confirms the recovered
rows match the expected state.
