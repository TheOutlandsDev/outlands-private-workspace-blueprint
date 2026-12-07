import { createHash, randomUUID } from 'node:crypto';
import { constants, closeSync, fstatSync, fsyncSync, lstatSync, openSync,
  readSync, readdirSync, realpathSync, renameSync, unlinkSync, writeSync } from 'node:fs';
import { join, resolve } from 'node:path';

const VERSION = 'fabric-admission-ownership/2-fixture';
const MARKER = Buffer.from('fabric-admission-ownership/2-fixture\n');
const MAX_BYTES = 64 * 1024;
const own = (value, keys) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).sort().join('|') === keys.slice().sort().join('|');
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const guard = (ok, message) => { if (!ok) throw new Error(message); };
const identity = info => `${info.dev}:${info.ino}`;

function exists(path) {
  try { lstatSync(path); return true; }
  catch (error) { if (error.code === 'ENOENT') return false; throw error; }
}

function writeAll(fd, bytes) {
  let offset = 0;
  while (offset < bytes.length) {
    const count = writeSync(fd, bytes, offset, bytes.length - offset);
    guard(count > 0, 'Ownership write made no progress');
    offset += count;
  }
}

function readPrivate(path, maximum) {
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const info = fstatSync(fd);
    guard(info.isFile() && info.uid === process.getuid() && info.nlink === 1 &&
      (info.mode & 0o077) === 0 && info.size <= maximum, 'Ownership state file is unsafe');
    const bytes = Buffer.alloc(info.size + 1);
    let count = 0;
    while (count < bytes.length) {
      const n = readSync(fd, bytes, count, bytes.length - count, count);
      if (n === 0) break;
      count += n;
    }
    const after = fstatSync(fd);
    guard(count === info.size && after.size === info.size && after.mtimeMs === info.mtimeMs,
      'Ownership state changed during read');
    return bytes.subarray(0, count);
  } finally { closeSync(fd); }
}

function readState(path) {
  const bytes = readPrivate(path, MAX_BYTES);
  const raw = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  const body = { version: raw.version, generation: raw.generation, records: raw.records };
  guard(own(raw, ['version', 'generation', 'records', 'digest']) &&
    raw.version === VERSION && Number.isSafeInteger(raw.generation) && raw.generation >= 0 &&
    Array.isArray(raw.records) && raw.records.length <= 64 &&
    (raw.generation !== 0 || raw.records.length === 0) &&
    typeof raw.digest === 'string' && /^[a-f0-9]{64}$/.test(raw.digest) &&
    raw.digest === hash(JSON.stringify(body)), 'Ownership state is invalid');
  return { generation: raw.generation, records: raw.records, fingerprint: hash(bytes) };
}

function encode(generation, records) {
  const body = { version: VERSION, generation, records: structuredClone(records) };
  const bytes = Buffer.from(JSON.stringify({ ...body, digest: hash(JSON.stringify(body)) }));
  guard(bytes.length <= MAX_BYTES, 'Ownership state exceeds byte limit');
  return bytes;
}

// Local POSIX fixture snapshot protocol. Interrupted writers retain their lock;
// no process or lock is automatically reclaimed. Hooks exist only for tests.
export class FileFixtureOwnershipStore {
  #lockFd;
  #dirFd;
  #lockIdentity;
  #rootIdentity;
  #failed = false;
  #closed = false;
  #generation = 0;
  #records = [];
  #fingerprint;
  #fault;

  constructor(root, { fault = () => {} } = {}) {
    guard(typeof fault === 'function' && typeof root === 'string' && root.startsWith('/') &&
      realpathSync(root) === resolve(root), 'Canonical private fixture directory required');
    const info = lstatSync(root);
    guard(info.isDirectory() && info.uid === process.getuid() && (info.mode & 0o077) === 0,
      'Private fixture directory required');
    this.root = root;
    this.path = join(root, 'ownership.json');
    this.lockPath = join(root, '.ownership.lock');
    this.markerPath = join(root, '.ownership.initialized');
    this.#fault = fault;
    this.#dirFd = openSync(root, constants.O_RDONLY | constants.O_DIRECTORY | constants.O_NOFOLLOW);
    this.#rootIdentity = identity(fstatSync(this.#dirFd));
    try {
      this.#lockFd = openSync(this.lockPath,
        constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY | constants.O_NOFOLLOW, 0o600);
    } catch (error) { closeSync(this.#dirFd); throw error; }
    this.#lockIdentity = identity(fstatSync(this.#lockFd));
    try {
      writeAll(this.#lockFd, Buffer.from(`${process.pid}:${randomUUID()}\n`));
      fsyncSync(this.#lockFd);
      fsyncSync(this.#dirFd);
      const hasState = exists(this.path), hasMarker = exists(this.markerPath);
      guard(hasState === hasMarker, 'Incomplete ownership store initialization');
      if (!hasState) {
        guard(!readdirSync(root).some(name => /^\.ownership-.*\.tmp$/.test(name)),
          'Interrupted ownership store initialization');
        this.#replace(encode(0, []), false);
        const marker = openSync(this.markerPath,
          constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY | constants.O_NOFOLLOW, 0o600);
        try { writeAll(marker, MARKER); fsyncSync(marker); } finally { closeSync(marker); }
        fsyncSync(this.#dirFd);
      }
      guard(readPrivate(this.markerPath, MARKER.length).equals(MARKER),
        'Ownership initialization marker is invalid');
      const state = readState(this.path);
      this.#generation = state.generation;
      this.#records = structuredClone(state.records);
      this.#fingerprint = state.fingerprint;
    } catch (error) {
      this.#failed = true;
      this.close(); // Close descriptors, retain evidence and lock.
      throw error;
    }
  }

  get generation() { return this.#generation; }

  assertHealthy() {
    guard(!this.#failed && !this.#closed, 'Ownership store requires reconciliation');
    const root = lstatSync(this.root), lock = lstatSync(this.lockPath);
    guard(root.isDirectory() && identity(root) === this.#rootIdentity &&
      identity(fstatSync(this.#dirFd)) === this.#rootIdentity &&
      lock.isFile() && lock.nlink === 1 && lock.uid === process.getuid() &&
      identity(lock) === this.#lockIdentity &&
      identity(fstatSync(this.#lockFd)) === this.#lockIdentity, 'Ownership lock changed');
  }

  #replace(bytes, inject) {
    const temporary = join(this.root, `.ownership-${randomUUID()}.tmp`);
    let fd, renamed = false;
    const point = phase => { if (inject) this.#fault(phase); };
    try {
      fd = openSync(temporary,
        constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY | constants.O_NOFOLLOW, 0o600);
      const half = Math.max(1, Math.floor(bytes.length / 2));
      writeAll(fd, bytes.subarray(0, half));
      point('after_partial_write');
      writeAll(fd, bytes.subarray(half));
      point('after_temp_write');
      fsyncSync(fd);
      point('after_temp_fsync');
      closeSync(fd); fd = undefined;
      this.assertHealthy();
      renameSync(temporary, this.path); renamed = true;
      point('after_rename');
      fsyncSync(this.#dirFd);
      point('after_directory_fsync');
    } catch (error) {
      if (fd !== undefined) closeSync(fd);
      if (!renamed) { try { unlinkSync(temporary); } catch { /* preserve failure */ } }
      throw error;
    }
  }

  load() { this.assertHealthy(); return structuredClone(this.#records); }

  save(records) {
    this.assertHealthy();
    guard(Array.isArray(records) && records.length <= 64 &&
      Number.isSafeInteger(this.#generation + 1), 'Ownership state exceeded limit');
    const bytes = encode(this.#generation + 1, records);
    try {
      guard(readState(this.path).fingerprint === this.#fingerprint,
        'Ownership snapshot changed');
      this.#replace(bytes, true);
      this.#generation += 1;
      this.#records = structuredClone(records);
      this.#fingerprint = hash(bytes);
    } catch (error) {
      this.#failed = true;
      throw error;
    }
  }

  close() {
    if (this.#closed) return;
    let failure;
    if (!this.#failed) {
      try { this.assertHealthy(); unlinkSync(this.lockPath); fsyncSync(this.#dirFd); }
      catch (error) { this.#failed = true; failure = error; }
    }
    closeSync(this.#lockFd);
    closeSync(this.#dirFd);
    this.#closed = true;
    if (failure) throw failure;
  }
}
