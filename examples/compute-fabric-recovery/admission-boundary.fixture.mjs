import { createHash } from 'node:crypto';
import { FileFixtureOwnershipStore } from './ownership-store.fixture.mjs';

const VERSION = 'fabric-admission-envelope/1-fixture';
const SUBJECT = /^sub_[a-z0-9]{3,40}$/;
const KEY = /^idem_[a-z0-9]{8,48}$/;
const JOB = /^j_[a-z0-9]{3,32}$/;
const WORKER = /^w_[a-z0-9]{3,32}$/;
const DEVICE = /^d_[a-z0-9]{3,32}$/;
const EPOCH = /^epoch_[a-z0-9]{8,32}$/;
const HEX = /^[a-f0-9]{64}$/;
const STATES = new Set(['queued', 'reservation_held', 'cancel_requested_held', 'cancelled', 'failed']);
const TERMINAL = new Set(['cancelled', 'failed']);
const MAX_BOUND_JOBS = 64;
const MAX_EVIDENCE_AGE_MS = 30_000;
const digest = raw => createHash('sha256').update(JSON.stringify(Object.fromEntries(
  Object.keys(raw).sort().map(key => [key, raw[key]])))).digest('hex');
const utc = value => typeof value === 'string' && Number.isFinite(Date.parse(value)) &&
  new Date(Date.parse(value)).toISOString() === value;

function guard(ok, message) { if (!ok) throw new Error(message); }
function exact(value, keys) {
  return value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).sort().join('|') === keys.slice().sort().join('|');
}
function requestDigest(raw) {
  const fields = ['contractVersion', 'jobId', 'modelId', 'modelDigest', 'taskKind',
    'inputFixtureId', 'requestedCpuSlots', 'requestedGpuMemoryMiB', 'workspacePlanDigest'];
  guard(exact(raw, fields) && JOB.test(raw.jobId), 'Invalid fixture delegate request');
  guard(Object.values(raw).every(value =>
    (typeof value === 'string' && value.length <= 160) ||
    (Number.isSafeInteger(value) && value >= 0 && value <= 1048576)),
  'Invalid fixture delegate request');
  const bytes = JSON.stringify(Object.fromEntries(fields.sort().map(key => [key, raw[key]])));
  guard(typeof bytes === 'string' && Buffer.byteLength(bytes) <= 2048,
    'Fixture delegate request exceeds limit');
  return createHash('sha256').update(bytes).digest('hex');
}
function authenticated(authenticate, context) {
  let identity;
  try { identity = authenticate(context); } catch { /* deny */ }
  guard(identity && identity.verified === true &&
    typeof identity.subjectId === 'string' && SUBJECT.test(identity.subjectId), 'Unavailable');
  return identity;
}
function authorized(authorize, identity, action, details) {
  let allowed = false;
  try { allowed = authorize(identity, action, details) === true; } catch { /* deny */ }
  guard(allowed, 'Unavailable');
}
function recordValid(record) {
  if (!exact(record, ['jobId', 'subjectId', 'idempotencyKey', 'requestDigest', 'state',
      'reservationHeld', 'workerId', 'deviceId', 'fence', 'epoch', 'claimDigest',
      'observedAt', 'cancelRequestedAt', 'terminationDigest'])) return false;
  if (!JOB.test(record.jobId) || !SUBJECT.test(record.subjectId) ||
      !KEY.test(record.idempotencyKey) || !HEX.test(record.requestDigest) ||
      !STATES.has(record.state) || typeof record.reservationHeld !== 'boolean') return false;
  const assignment = [record.workerId, record.deviceId, record.fence, record.epoch,
    record.claimDigest, record.observedAt];
  const assigned = assignment.every(value => value !== null);
  if (!assigned && !assignment.every(value => value === null)) return false;
  if (assigned && (!WORKER.test(record.workerId) || !DEVICE.test(record.deviceId) ||
      !Number.isSafeInteger(record.fence) ||
      record.fence < 1 || !EPOCH.test(record.epoch) || !HEX.test(record.claimDigest) ||
      !utc(record.observedAt))) return false;
  if (record.reservationHeld && (!assigned || !['reservation_held', 'cancel_requested_held'].includes(record.state))) return false;
  if (!record.reservationHeld && ['reservation_held', 'cancel_requested_held'].includes(record.state)) return false;
  if (record.state === 'queued' && assigned) return false;
  if (record.cancelRequestedAt !== null && !utc(record.cancelRequestedAt)) return false;
  if (record.state === 'cancel_requested_held' && record.cancelRequestedAt === null) return false;
  if (record.state === 'cancelled' && record.cancelRequestedAt === null) return false;
  if (['queued', 'reservation_held', 'failed'].includes(record.state) &&
      record.cancelRequestedAt !== null) return false;
  if (record.terminationDigest !== null && !HEX.test(record.terminationDigest)) return false;
  if (record.terminationDigest !== null && (!assigned || !TERMINAL.has(record.state))) return false;
  if (assigned && TERMINAL.has(record.state) && record.terminationDigest === null) return false;
  return true;
}
function evidenceValid(raw, kind, now) {
  const fields = ['kind', 'source', 'jobId', 'workerId', 'deviceId', 'fence', 'epoch',
    'claimDigest', 'observedAt', 'exclusiveClaim'];
  if (kind === 'worker-termination/1-fixture') fields.push('workerStopped', 'modelUnloaded');
  guard(exact(raw, fields) && raw.kind === kind && raw.source === 'synthetic-fixture' &&
    JOB.test(raw.jobId) && WORKER.test(raw.workerId) && DEVICE.test(raw.deviceId) &&
    Number.isSafeInteger(raw.fence) && raw.fence >= 1 && EPOCH.test(raw.epoch) &&
    HEX.test(raw.claimDigest) && raw.exclusiveClaim === true &&
    utc(raw.observedAt) &&
    now - Date.parse(raw.observedAt) >= -1000 &&
    now - Date.parse(raw.observedAt) <= MAX_EVIDENCE_AGE_MS &&
    (kind !== 'worker-termination/1-fixture' ||
      (raw.workerStopped === true && raw.modelUnloaded === true)),
  'Stale or invalid synthetic worker evidence');
}

// Source-only admission ledger around the existing Fabric request validator.
// There is deliberately no dispatch, worker transport, model or HTTP method.
export class FixtureAdmissionBoundary {
  constructor({ store, authenticate, authorize, validateRequest, verifyWorkerEvidence,
    now = () => Date.now() }) {
    guard(store instanceof FileFixtureOwnershipStore &&
      [authenticate, authorize, validateRequest, verifyWorkerEvidence, now]
        .every(callback => typeof callback === 'function'),
    'Private store and injected trust callbacks required');
    this.store = store;
    this.authenticate = authenticate;
    this.authorize = authorize;
    this.validateRequest = validateRequest;
    this.verifyWorkerEvidence = verifyWorkerEvidence;
    this.now = now;
    this.records = new Map();
    this.keys = new Map();
    this.recovered = new Set();
    for (const record of store.load()) {
      guard(recordValid(record) && !this.records.has(record.jobId), 'Invalid recovered ownership state');
      const key = `${record.subjectId}:${record.idempotencyKey}`;
      guard(!this.keys.has(key), 'Duplicate recovered idempotency key');
      this.records.set(record.jobId, record);
      this.keys.set(key, record.jobId);
      if (!TERMINAL.has(record.state)) this.recovered.add(record.jobId);
    }
    const fences = [...this.records.values()].map(record => record.fence).filter(value => value !== null);
    guard(new Set(fences).size === fences.length &&
      [...this.records.values()].filter(record => record.reservationHeld).length <= 1,
    'Recovered fence or capacity invariant failed');
  }

  #save(record) {
    guard(recordValid(record), 'Invalid ownership transition');
    const next = new Map(this.records);
    next.set(record.jobId, record);
    this.store.save([...next.values()]);
    this.records = next;
    this.keys.set(`${record.subjectId}:${record.idempotencyKey}`, record.jobId);
    if (TERMINAL.has(record.state)) this.recovered.delete(record.jobId);
  }

  #view(record) {
    const recoveryHeld = this.recovered.has(record.jobId);
    return { contractVersion: 'fabric-job-status/1-fixture', jobId: record.jobId,
      state: recoveryHeld ? 'recovery_held' : record.state,
      lastKnownState: record.state, reservationHeld: record.reservationHeld,
      workerId: record.workerId, fence: record.fence,
      requestDigest: record.requestDigest, cancelRequestedAt: record.cancelRequestedAt,
      terminationEvidenceDigest: record.terminationDigest, recoveryHeld,
      provenance: 'synthetic-fixture' };
  }

  #owned(context, action, jobId) {
    this.store.assertHealthy();
    const identity = authenticated(this.authenticate, context);
    const record = this.records.get(jobId);
    guard(JOB.test(jobId) && record?.subjectId === identity.subjectId, 'Unavailable');
    authorized(this.authorize, identity, action, { jobId });
    return record;
  }

  submit(context, envelope) {
    this.store.assertHealthy();
    const identity = authenticated(this.authenticate, context);
    guard(exact(envelope, ['contractVersion', 'idempotencyKey', 'request']) &&
      envelope.contractVersion === VERSION && KEY.test(envelope.idempotencyKey),
    'Invalid fixture admission envelope');
    authorized(this.authorize, identity, 'submit', {
      jobId: envelope.request?.jobId, taskKind: envelope.request?.taskKind });
    const key = `${identity.subjectId}:${envelope.idempotencyKey}`;
    const priorJob = this.keys.get(key);
    // Even a duplicate is checked against its original immutable request.
    const digest = requestDigest(envelope.request);
    if (priorJob) {
      const prior = this.records.get(priorJob);
      guard(prior.jobId === envelope.request.jobId && prior.requestDigest === digest,
        'Conflicting fixture idempotency key');
      return this.#view(prior);
    }
    guard(!this.records.has(envelope.request.jobId), 'Fixture job ID already bound');
    guard(this.records.size < MAX_BOUND_JOBS, 'Fixture admission limit');
    guard(![...this.records.values()].some(record => record.reservationHeld) &&
      this.recovered.size === 0, 'Unresolved fixture recovery or capacity hold');
    const validated = this.validateRequest(envelope.request);
    guard(requestDigest(validated) === digest, 'Delegate validator changed the request');
    const record = { jobId: envelope.request.jobId, subjectId: identity.subjectId,
      idempotencyKey: envelope.idempotencyKey, requestDigest: digest,
      state: 'queued', reservationHeld: false, workerId: null, deviceId: null,
      fence: null, epoch: null, claimDigest: null, observedAt: null,
      cancelRequestedAt: null, terminationDigest: null };
    this.#save(record);
    return this.#view(record);
  }

  status(context, jobId) { return this.#view(this.#owned(context, 'read', jobId)); }

  checkpoint(context, jobId) {
    return { ...this.status(context, jobId), outputIncluded: false,
      capturedAt: new Date(this.now()).toISOString() };
  }

  cancel(context, jobId) {
    const record = this.#owned(context, 'cancel', jobId);
    if (TERMINAL.has(record.state) || record.state === 'cancel_requested_held') return this.#view(record);
    const next = { ...record, state: record.reservationHeld ? 'cancel_requested_held' : 'cancelled',
      cancelRequestedAt: new Date(this.now()).toISOString() };
    this.#save(next);
    return this.#view(next);
  }

  recordReservation(raw) {
    this.store.assertHealthy();
    evidenceValid(raw, 'reservation-observed/1-fixture', this.now());
    const record = this.records.get(raw.jobId);
    guard(record && record.state === 'queued' && !this.recovered.has(raw.jobId),
      'No fresh queued fixture job');
    guard(![...this.records.values()].some(other => other.reservationHeld) &&
      raw.fence > Math.max(0, ...[...this.records.values()].map(other => other.fence ?? 0)),
    'Capacity held or stale fixture fence');
    let verified = false;
    try { verified = this.verifyWorkerEvidence(raw, 'reserve') === true; } catch { /* deny */ }
    guard(verified,
      'Synthetic worker ownership unverified');
    this.#save({ ...record, state: 'reservation_held', reservationHeld: true,
      workerId: raw.workerId, deviceId: raw.deviceId, fence: raw.fence, epoch: raw.epoch,
      claimDigest: raw.claimDigest, observedAt: raw.observedAt });
    return this.#view(this.records.get(raw.jobId));
  }

  confirmTermination(raw) {
    this.store.assertHealthy();
    evidenceValid(raw, 'worker-termination/1-fixture', this.now());
    const record = this.records.get(raw.jobId);
    guard(record?.reservationHeld === true && record.workerId === raw.workerId &&
      record.deviceId === raw.deviceId &&
      record.fence === raw.fence && record.epoch === raw.epoch &&
      record.claimDigest === raw.claimDigest &&
      Date.parse(raw.observedAt) >= Date.parse(record.observedAt),
    'Mismatched synthetic termination evidence');
    let verified = false;
    try { verified = this.verifyWorkerEvidence(raw, 'terminate') === true; } catch { /* deny */ }
    guard(verified,
      'Synthetic termination unverified');
    this.#save({ ...record, state: record.state === 'cancel_requested_held' ? 'cancelled' : 'failed',
      reservationHeld: false, observedAt: raw.observedAt, terminationDigest: digest(raw) });
    return this.#view(this.records.get(raw.jobId));
  }
}
