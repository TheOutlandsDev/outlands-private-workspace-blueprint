import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

import { FixtureAdmissionBoundary } from './admission-boundary.fixture.mjs';
import { FileFixtureOwnershipStore } from './ownership-store.fixture.mjs';
import { normalizeCatalog, validateDelegateRequest } from './contracts/contract.mjs';

function envelope(job, model) {
  return {
    contractVersion: 'fabric-admission-envelope/1-fixture',
    idempotencyKey: job.idempotencyKey,
    request: {
      contractVersion: 'fabric-delegate-job/1-fixture',
      jobId: job.jobId,
      modelId: model.id,
      modelDigest: model.digest,
      taskKind: 'development_review',
      inputFixtureId: 'fixture:dev-review-v1',
      requestedCpuSlots: 1,
      requestedGpuMemoryMiB: 2048,
      workspacePlanDigest: 'c'.repeat(64),
    },
  };
}

function observation({ state, reservationHeld }) {
  return { state, reservationHeld };
}

export function runReplay() {
  const fixture = JSON.parse(readFileSync(new URL('./fixtures/scenario.json', import.meta.url), 'utf8'));
  const now = Date.parse(fixture.observedAt);
  const catalog = normalizeCatalog(fixture.catalog, now);
  const [model] = catalog.models;
  const [first, second] = fixture.jobs;
  const firstRequest = envelope(first, model);
  const secondRequest = envelope(second, model);
  const reservation = fixture.reservation;
  const termination = {
    ...reservation,
    kind: 'worker-termination/1-fixture',
    workerStopped: true,
    modelUnloaded: true,
  };
  const callbacks = {
    now: () => now,
    authenticate: context => context === fixture.owner
      ? { verified: true, subjectId: fixture.owner }
      : undefined,
    authorize: (identity, action) => identity.subjectId === fixture.owner
      && ['submit', 'read', 'cancel'].includes(action),
    validateRequest: request => validateDelegateRequest(request, catalog),
    verifyWorkerEvidence: (record, action) => ['reserve', 'terminate'].includes(action)
      && record.workerId === reservation.workerId
      && record.deviceId === reservation.deviceId
      && record.claimDigest === reservation.claimDigest,
  };

  const root = mkdtempSync(join(realpathSync(tmpdir()), 'fabric-recovery-replay-'));
  let store;
  try {
    store = new FileFixtureOwnershipStore(root);
    let admission = new FixtureAdmissionBoundary({ store, ...callbacks });
    const firstSubmission = observation(admission.submit(fixture.owner, firstRequest));
    const reserved = observation(admission.recordReservation(reservation));
    const cancellation = observation(admission.cancel(fixture.owner, first.jobId));

    const heldGeneration = store.generation;
    assert.throws(() => admission.submit(fixture.owner, secondRequest), /recovery or capacity hold/);
    assert.throws(() => admission.confirmTermination({
      ...termination,
      epoch: fixture.mismatchedEpoch,
    }), /Mismatched synthetic termination evidence/);
    assert.equal(store.generation, heldGeneration);
    const afterMismatch = observation(admission.status(fixture.owner, first.jobId));

    store.close();
    store = new FileFixtureOwnershipStore(root);
    admission = new FixtureAdmissionBoundary({ store, ...callbacks });
    const { state, lastKnownState, reservationHeld } = admission.status(fixture.owner, first.jobId);
    const reopened = { state, lastKnownState, reservationHeld };
    assert.equal(store.generation, heldGeneration);
    assert.throws(() => admission.submit(fixture.owner, secondRequest), /recovery or capacity hold/);
    assert.equal(store.generation, heldGeneration);

    const firstJobAfterEvidence = observation(admission.confirmTermination(termination));
    const secondJobAfterRelease = observation(admission.submit(fixture.owner, secondRequest));
    assert.equal(store.generation, heldGeneration + 2);
    return {
      firstSubmission,
      reservation: reserved,
      cancellation,
      secondJobBeforeReopen: 'blocked',
      mismatchedTermination: 'rejected',
      afterMismatch,
      reopened,
      secondJobDuringRecovery: 'blocked',
      firstJobAfterMatchingEvidence: firstJobAfterEvidence,
      secondJobAfterRelease,
    };
  } finally {
    try {
      store?.close();
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  console.log(JSON.stringify(runReplay(), null, 2));
}
