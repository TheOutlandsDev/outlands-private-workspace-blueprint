const CATALOG = 'fabric-model-catalog/1-fixture';
const CAPACITY = 'fabric-worker-capacity/1-fixture';
const DEVICE_CLAIMS = 'fabric-device-claims/1-fixture';
export const REQUEST = 'fabric-delegate-job/1-fixture';
export const RESULT = 'fabric-delegate-result/1-fixture';
const HEX = /^[a-f0-9]{64}$/;
const IDS = { model: /^mdl_[a-z0-9]{3,32}$/, worker: /^w_[a-z0-9]{3,32}$/,
  device: /^d_[a-z0-9]{3,32}$/, job: /^j_[a-z0-9]{3,32}$/ };
const CONSUMER = /^(?:w|svc)_[a-z0-9]{3,32}$/;
const TASKS = new Set(['development_review', 'devops_plan', 'embedding']);
const FIXTURES = { development_review: 'fixture:dev-review-v1', devops_plan: 'fixture:devops-plan-v1' };
const own = (value, keys) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).sort().join('|') === keys.slice().sort().join('|');
const int = (value, low, high) => Number.isInteger(value) && value >= low && value <= high;
const safeText = (value, maximum) => typeof value === 'string' && value.length > 0 && value.length <= maximum &&
  !/[\x00-\x1f\x7f]/.test(value);
function guard(condition, message) { if (!condition) throw new Error(message); }

function normalizeSource(raw, nowMs) {
  guard(own(raw, ['provenance', 'observedAt', 'maxAgeSeconds', 'freshness']) &&
    raw.provenance === 'synthetic-fixture' && Number.isFinite(Date.parse(raw.observedAt)) &&
    Date.parse(raw.observedAt) - nowMs <= 5000 && int(raw.maxAgeSeconds, 1, 3600) &&
    ['current', 'stale'].includes(raw.freshness), 'Invalid fixture source');
  return { provenance: raw.provenance, observedAt: raw.observedAt,
    maxAgeSeconds: raw.maxAgeSeconds,
    freshness: raw.freshness === 'stale' || nowMs - Date.parse(raw.observedAt) > raw.maxAgeSeconds * 1000 ? 'stale' : 'current' };
}

export function normalizeCatalog(raw, nowMs = Date.now()) {
  guard(own(raw, ['contractVersion', 'source', 'models']) && raw.contractVersion === CATALOG &&
    Array.isArray(raw.models) && raw.models.length <= 16, 'Unsupported model catalog');
  const source = normalizeSource(raw.source, nowMs), seen = new Set();
  const models = raw.models.map(item => {
    guard(own(item, ['id', 'displayName', 'backend', 'digest', 'installed', 'compatibility', 'taskKinds', 'minGpuMemoryMiB']) &&
      IDS.model.test(item.id) && !seen.has(item.id) && safeText(item.displayName, 48) &&
      item.backend === 'ollama' && HEX.test(item.digest) &&
      typeof item.installed === 'boolean' && ['fixture-verified', 'unknown'].includes(item.compatibility) &&
      Array.isArray(item.taskKinds) && item.taskKinds.length > 0 && item.taskKinds.length <= 3 &&
      item.taskKinds.every(kind => TASKS.has(kind)) && new Set(item.taskKinds).size === item.taskKinds.length &&
      int(item.minGpuMemoryMiB, 1, 1048576), 'Invalid model metadata');
    seen.add(item.id);
    return { id: item.id, displayName: item.displayName, backend: item.backend,
      digest: item.digest, installed: item.installed, compatibility: item.compatibility,
      taskKinds: item.taskKinds.slice(), minGpuMemoryMiB: item.minGpuMemoryMiB };
  });
  guard(new Set(models.map(item => item.digest)).size === models.length, 'Duplicate model digest');
  return { contractVersion: CATALOG, source, models };
}

export function normalizeCapacity(raw, nowMs = Date.now()) {
  guard(own(raw, ['contractVersion', 'source', 'workerId', 'deviceId', 'exclusiveLease', 'gpuMemoryMiB',
    'reservedGpuMemoryMiB', 'safetyMarginMiB', 'availableCpuSlots', 'loadedModelDigest']) &&
    raw.contractVersion === CAPACITY && IDS.worker.test(raw.workerId) && IDS.device.test(raw.deviceId) &&
    typeof raw.exclusiveLease === 'boolean' && int(raw.gpuMemoryMiB, 1, 1048576) &&
    int(raw.reservedGpuMemoryMiB, 0, raw.gpuMemoryMiB) &&
    int(raw.safetyMarginMiB, 0, raw.gpuMemoryMiB) &&
    raw.reservedGpuMemoryMiB + raw.safetyMarginMiB <= raw.gpuMemoryMiB &&
    int(raw.availableCpuSlots, 0, 256) &&
    (raw.loadedModelDigest === null || HEX.test(raw.loadedModelDigest)), 'Invalid worker capacity');
  return { contractVersion: CAPACITY, source: normalizeSource(raw.source, nowMs),
    workerId: raw.workerId, deviceId: raw.deviceId, exclusiveLease: raw.exclusiveLease,
    gpuMemoryMiB: raw.gpuMemoryMiB, reservedGpuMemoryMiB: raw.reservedGpuMemoryMiB,
    safetyMarginMiB: raw.safetyMarginMiB, availableCpuSlots: raw.availableCpuSlots,
    loadedModelDigest: raw.loadedModelDigest };
}

// Internal fixture projection of active claims from one complete, trusted
// device inventory. A caller-supplied boolean is never enough to prove that
// another service has relinquished the same physical device.
export function normalizeDeviceClaims(raw, nowMs = Date.now()) {
  guard(own(raw, ['contractVersion', 'source', 'coverage', 'devices']) &&
    raw.contractVersion === DEVICE_CLAIMS && raw.coverage === 'complete-synthetic-fixture' &&
    Array.isArray(raw.devices) && raw.devices.length > 0 && raw.devices.length <= 8,
  'Invalid device claims');
  const source = normalizeSource(raw.source, nowMs), seen = new Set();
  const devices = raw.devices.map(device => {
    guard(own(device, ['deviceId', 'claims']) && IDS.device.test(device.deviceId) &&
      !seen.has(device.deviceId) && Array.isArray(device.claims) && device.claims.length <= 8,
    'Invalid device claims');
    seen.add(device.deviceId);
    const owners = new Set();
    const claims = device.claims.map(claim => {
      guard(own(claim, ['consumerId', 'state']) && CONSUMER.test(claim.consumerId) &&
        !owners.has(claim.consumerId) && ['requested', 'allocated'].includes(claim.state),
      'Invalid device claims');
      owners.add(claim.consumerId);
      return { consumerId: claim.consumerId, state: claim.state };
    });
    return { deviceId: device.deviceId, claims };
  });
  return { contractVersion: DEVICE_CLAIMS, source, coverage: raw.coverage, devices };
}

export function requireExclusiveDeviceClaim(raw, worker, nowMs = Date.now()) {
  const inventory = normalizeDeviceClaims(raw, nowMs);
  const selected = inventory.devices.find(device => device.deviceId === worker.deviceId);
  guard(inventory.source.freshness === 'current' && worker.exclusiveLease === true &&
    selected && selected.claims.length === 1 &&
    selected.claims[0].consumerId === worker.workerId &&
    selected.claims[0].state === 'allocated',
  'Current exclusive device claim required; conflict or unknown ownership');
  return { deviceId: worker.deviceId, workerId: worker.workerId,
    observedAt: inventory.source.observedAt, provenance: 'synthetic-fixture' };
}

export function validateDelegateRequest(raw, catalog) {
  guard(own(raw, ['contractVersion', 'jobId', 'modelId', 'modelDigest', 'taskKind', 'inputFixtureId',
    'requestedCpuSlots', 'requestedGpuMemoryMiB', 'workspacePlanDigest']) && raw.contractVersion === REQUEST &&
    IDS.job.test(raw.jobId) && IDS.model.test(raw.modelId) && HEX.test(raw.modelDigest) &&
    HEX.test(raw.workspacePlanDigest) &&
    Object.hasOwn(FIXTURES, raw.taskKind) && raw.inputFixtureId === FIXTURES[raw.taskKind] &&
    int(raw.requestedCpuSlots, 1, 8) && int(raw.requestedGpuMemoryMiB, 1, 1048576), 'Invalid delegate request');
  const model = catalog.models.find(item => item.id === raw.modelId);
  guard(catalog.source.freshness === 'current' && model && model.digest === raw.modelDigest &&
    model.installed && model.compatibility === 'fixture-verified' &&
    model.taskKinds.includes(raw.taskKind) && raw.requestedGpuMemoryMiB >= model.minGpuMemoryMiB,
  'Selected model is unavailable or incompatible');
  return { ...raw };
}

export function validateDelegateResult(raw, job) {
  guard(own(raw, ['contractVersion', 'jobId', 'modelDigest', 'fence', 'output']) &&
    raw.contractVersion === RESULT && raw.jobId === job.jobId && raw.modelDigest === job.modelDigest &&
    int(raw.fence, 1, 1000000000) && raw.fence === job.fence &&
    own(raw.output, ['summary', 'proposedActions']) && safeText(raw.output.summary, 1024) &&
    Array.isArray(raw.output.proposedActions) && raw.output.proposedActions.length <= 4 &&
    raw.output.proposedActions.every(action => safeText(action, 200)), 'Untrusted delegate result rejected');
  return { contractVersion: RESULT, jobId: raw.jobId, modelDigest: raw.modelDigest,
    fence: raw.fence, output: { summary: raw.output.summary,
      proposedActions: raw.output.proposedActions.slice() } };
}
