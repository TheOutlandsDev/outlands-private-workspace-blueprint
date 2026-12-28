const assert = require('node:assert/strict');
const { execFileSync, spawn, spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const { lstat, mkdtemp, readFile, readdir, rm, stat, writeFile } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { dirname, join } = require('node:path');
const { test } = require('node:test');
const { setTimeout: delay } = require('node:timers/promises');
const { chromium } = require('playwright');

async function waitFor(check, timeout, message) {
  const deadline = Date.now() + timeout;
  do {
    const value = await check();
    if (value) return value;
    await delay(50);
  } while (Date.now() < deadline);
  assert.fail(message());
}

async function verifyStopped(origin) {
  await waitFor(async () => {
    try {
      await fetch(origin, { signal: AbortSignal.timeout(500) });
      return false;
    } catch (error) {
      return error.cause?.code === 'ECONNREFUSED';
    }
  }, 5000, () => 'The loopback listener remained reachable after Ctrl+C.');
}

async function visit(page, origin, path, expectedStatus) {
  const url = origin + path;
  const response = await page.goto(url);
  assert.ok(response, `No response for ${path}`);
  assert.equal(response.url(), url);
  assert.equal(response.request().redirectedFrom(), null);
  assert.equal(response.status(), expectedStatus, `GET ${path}`);
  return response;
}

async function signIn(page, role) {
  await page.getByLabel('Demo account').selectOption('fictional-' + role);
  await page.getByLabel('Demo password').fill('synthetic-only');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.getByRole('heading', { name: 'Workspace overview', exact: true }).waitFor();
}

function runState(launcher, ...args) {
  const result = spawnSync('python3', ['-I', '-B', launcher, 'state', ...args], {
    encoding: 'utf8', timeout: 10_000,
  });
  assert.ifError(result.error);
  return { exitCode: result.status, result: JSON.parse(result.stdout).result };
}

function releasedRestoreError(launcher, snapshot, destination) {
  // The CLI reports REVIEW for all state errors. Confirm the reason in the released implementation.
  return execFileSync('python3', ['-I', '-B', '-c', `
import sys
sys.path.insert(0, sys.argv[1])
from state_store import restore
try:
    with restore(sys.argv[2], sys.argv[3]):
        raise AssertionError('Restore unexpectedly succeeded')
except FileExistsError as error:
    if error.filename != sys.argv[3]:
        raise
    print('destination exists')
except ValueError as error:
    if str(error) != 'backup checksum':
        raise
    print(str(error))
`, dirname(launcher), snapshot, destination], { encoding: 'utf8', timeout: 10_000 }).trim();
}

async function stateFingerprint(directory) {
  const entries = ['.', ...(await readdir(directory, { recursive: true })).sort()];
  return Promise.all(entries.map(async name => {
    const path = join(directory, name);
    const info = await lstat(path);
    assert.ok(info.isDirectory() || info.isFile(), 'Unexpected entry in the state directory.');
    const digest = info.isFile() ? createHash('sha256').update(await readFile(path)).digest('hex') : null;
    return { name, mode: info.mode, digest };
  }));
}

async function verifyRestoreOverwrite(t, launcher, checkDir, existing) {
  const incomingSource = join(checkDir, 'incoming-source');
  const incomingPath = join(checkDir, 'incoming.json');
  assert.deepEqual(runState(launcher, 'init', '--directory', incomingSource),
    { exitCode: 0, result: 'PASS' });
  assert.deepEqual(runState(launcher, 'backup', '--directory', incomingSource, '--output', incomingPath),
    { exitCode: 0, result: 'PASS' });
  const incoming = await readFile(incomingPath);
  assert.equal(JSON.parse(incoming.toString('utf8')).payload.scenario, 'fresh');
  const originalSnapshot = await readFile(existing.snapshot);
  const originalDestination = await stateFingerprint(existing.directory);

  assert.deepEqual(runState(launcher, 'restore', '--input', incomingPath, '--directory', existing.directory),
    { exitCode: 1, result: 'REVIEW' });
  assert.equal(releasedRestoreError(launcher, incomingPath, existing.directory), 'destination exists');
  assert.deepEqual(await stateFingerprint(existing.directory), originalDestination,
    'The existing stale destination changed after refusal.');
  assert.ok((await readFile(existing.snapshot)).equals(originalSnapshot), 'The original snapshot changed.');
  assert.ok((await readFile(incomingPath)).equals(incoming), 'The incoming snapshot changed.');
  t.diagnostic('The released restore refused the existing stale destination and preserved its files and both snapshots.');

  const freshDestination = join(checkDir, 'incoming-restored');
  const roundTrip = join(checkDir, 'incoming-restored.json');
  assert.deepEqual(runState(launcher, 'restore', '--input', incomingPath, '--directory', freshDestination),
    { exitCode: 0, result: 'PASS' });
  assert.deepEqual(runState(launcher, 'backup', '--directory', freshDestination, '--output', roundTrip),
    { exitCode: 0, result: 'PASS' });
  assert.ok((await readFile(roundTrip)).equals(incoming), 'The fresh destination did not reproduce the incoming snapshot.');
  t.diagnostic('The same incoming snapshot restored to a fresh directory and reproduced its saved fresh state.');
}

async function verifyRestoreSafeguards(t, stateRoot, archive) {
  const launcher = join(stateRoot, archive.replace(/\.tar\.gz$/, ''), 'modules/reference-systems/run.py');
  const source = join(stateRoot, 'source');
  const checkDir = await mkdtemp(join(stateRoot, 'snapshot-check-'));
  const validPath = join(checkDir, 'valid.json');
  const damagedPath = join(checkDir, 'damaged.json');
  const rejectedPath = join(checkDir, 'rejected');

  assert.deepEqual(runState(launcher, 'backup', '--directory', source, '--output', validPath),
    { exitCode: 0, result: 'PASS' });
  const valid = await readFile(validPath);
  const damaged = JSON.parse(valid.toString('utf8'));
  assert.equal(damaged.payload.scenario, 'stale');
  // Another allowed fixture value exercises the checksum check with the original digest.
  damaged.payload.scenario = 'fresh';
  await writeFile(damagedPath, JSON.stringify(damaged), { mode: 0o600, flag: 'wx' });
  const originalState = await stateFingerprint(source);

  assert.deepEqual(runState(launcher, 'restore', '--input', damagedPath, '--directory', rejectedPath),
    { exitCode: 1, result: 'REVIEW' });
  await assert.rejects(lstat(rejectedPath), { code: 'ENOENT' });

  assert.equal(releasedRestoreError(launcher, damagedPath, rejectedPath), 'backup checksum');
  await assert.rejects(lstat(rejectedPath), { code: 'ENOENT' });
  assert.deepEqual(await stateFingerprint(source), originalState, 'The original state changed after refusal.');
  assert.ok((await readFile(validPath)).equals(valid), 'The valid snapshot changed after refusal.');
  t.diagnostic('The released restore rejected the bad checksum, left no destination, and preserved the original state and valid snapshot.');

  const restoredPath = join(checkDir, 'restored');
  const roundTrip = join(checkDir, 'restored.json');
  assert.deepEqual(runState(launcher, 'restore', '--input', validPath, '--directory', restoredPath),
    { exitCode: 0, result: 'PASS' });
  assert.deepEqual(runState(launcher, 'backup', '--directory', restoredPath, '--output', roundTrip),
    { exitCode: 0, result: 'PASS' });
  assert.ok((await readFile(roundTrip)).equals(valid), 'The valid snapshot did not restore the original stale state.');
  t.diagnostic('The same valid snapshot restored after refusal and reproduced the saved stale state.');

  await verifyRestoreOverwrite(t, launcher, checkDir, { directory: restoredPath, snapshot: validPath });
}

test('recover a fresh public Workspace release using the quickstart blocks', { timeout: 320_000 }, async (t) => {
  const checker = join(__dirname, 'check_workspace_quickstart.py');
  const config = JSON.parse(execFileSync('python3', ['-I', '-B', checker, 'recovery-config'], {
    encoding: 'utf8',
  }));
  const { version, archive, sha256, blocks } = config;
  t.diagnostic(`Startup and recovery both reference ${version}.`);

  const scratch = await mkdtemp(join(tmpdir(), 'outlands-public-recovery-'));
  // A terminal keeps both blocks in one Bash process and sends Ctrl+C to its foreground job.
  const shell = spawn('script', ['-q', '-e', '-f', '-c', '/bin/bash --noprofile --norc -i', '/dev/null'], {
    cwd: scratch,
    env: { ...process.env, TMPDIR: scratch, LC_ALL: 'C', PS1: '', PS2: '', TERM: 'dumb', HISTFILE: '/dev/null' },
    stdio: ['pipe', 'pipe', 'pipe'],
  });
  let terminal = '';
  shell.stdout.setEncoding('utf8').on('data', data => { terminal += data; });
  shell.stderr.setEncoding('utf8').on('data', data => { terminal += data; });
  shell.on('error', error => { terminal += error.message; });
  shell.stdin.on('error', () => {});
  const closed = new Promise(resolve => shell.once('close', (code, signal) => resolve({ code, signal })));
  t.after(async () => {
    try {
      if (shell.exitCode === null && shell.signalCode === null) {
        shell.stdin.write('\x03');
        shell.stdin.end('exit\n');
        await Promise.race([closed, delay(3000, undefined, { ref: false })]);
        if (shell.exitCode === null && shell.signalCode === null) shell.kill();
      }
      await closed;
    } finally {
      await rm(scratch, { recursive: true, force: true });
    }
  });
  assert.ok(shell.pid, 'Could not start the Bash terminal.');

  const originAfter = offset => waitFor(
    () => {
      const output = terminal.slice(offset);
      const startup = output.match(/^Synthetic workspace: (http:\/\/127\.0\.0\.1:\d+)\/$/m);
      if (startup) return startup[1];
      assert.equal(shell.exitCode, null, `The shell exited before starting the workspace.\n${output}`);
      return false;
    },
    140_000, () => `The documented block did not print a loopback URL.\n${terminal.slice(offset, offset + 3500)}`,
  );
  const browser = await chromium.launch({ headless: true });
  t.after(() => browser.close());
  const allowed = new Set();
  const context = await browser.newContext({ serviceWorkers: 'block' });
  await context.route('**/*', route => allowed.has(new URL(route.request().url()).origin)
    ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  page.setDefaultNavigationTimeout(8000);

  shell.stdin.write(blocks[0]);
  const first = await originAfter(0);
  allowed.add(first);
  assert.ok(terminal.includes(`${archive}: OK`), 'The recovery block did not report checksum OK.');
  const directories = await readdir(scratch);
  assert.equal(directories.length, 1, 'Expected one fresh recovery directory.');
  const stateRoot = join(scratch, directories[0]);
  const downloaded = await readFile(join(stateRoot, archive));
  assert.equal(createHash('sha256').update(downloaded).digest('hex'), sha256);
  assert.equal(await readFile(join(stateRoot, 'SHA256SUMS'), 'utf8'), `${sha256}  ${archive}\n`);
  t.diagnostic('The fresh public archive and SHA256SUMS match the startup pin.');

  await visit(page, first, '/', 200);
  await signIn(page, 'owner');
  const setting = page.getByLabel('Synthetic source state');
  assert.equal(await setting.inputValue(), 'fresh');
  await setting.selectOption('stale');
  await page.getByRole('button', { name: 'Apply fixture state', exact: true }).click();
  await page.getByText('Synthetic source state changed.', { exact: true }).waitFor();
  const before = await visit(page, first, '/api/summary', 200);
  assert.equal((await before.json()).inventory.state, 'STALE');
  const oldCookie = await before.request().headerValue('cookie');
  assert.ok(oldCookie, 'The original request did not carry an owner session.');

  const stopOffset = terminal.length;
  shell.stdin.write('\x03');
  shell.stdin.write("printf '\\n%s\\n' RECOVERY_SOURCE_STOPPED\n");
  await waitFor(() => /^RECOVERY_SOURCE_STOPPED\r?$/m.test(terminal.slice(stopOffset)), 5000,
    () => 'The temporary shell did not regain control after stopping the original workspace.');
  await verifyStopped(first);
  await verifyRestoreSafeguards(t, stateRoot, archive);
  const offset = terminal.length;
  shell.stdin.write(blocks[1]);
  const restored = await originAfter(offset);
  allowed.add(restored);
  assert.ok((await stat(join(stateRoot, 'snapshot.json'))).isFile());
  assert.ok((await stat(join(stateRoot, 'restored'))).isDirectory());

  const denied = await visit(page, restored, '/api/summary', 401);
  assert.ok((await denied.request().headerValue('cookie')) === oldCookie,
    'The restored request did not carry the original owner session.');
  assert.equal((await denied.json()).result, 'DENIED');
  t.diagnostic('The restored API rejected the original owner session with HTTP 401.');

  await visit(page, restored, '/', 200);
  await signIn(page, 'owner');
  assert.equal(await setting.inputValue(), 'stale');
  const after = await visit(page, restored, '/api/summary', 200);
  assert.equal((await after.json()).inventory.state, 'STALE');
  t.diagnostic('The restored stale setting matched in the browser and API.');

  await visit(page, restored, '/', 200);
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await page.getByRole('button', { name: 'Sign in', exact: true }).waitFor();
  await signIn(page, 'reader');
  await visit(page, restored, '/workspace/advisories', 403);
  await page.getByRole('heading', { name: 'Access is restricted.', exact: true }).waitFor();
  t.diagnostic('The fictional reader received HTTP 403 on the advisory page.');

  shell.stdin.write('\x03');
  await verifyStopped(restored);
  shell.stdin.write('exit\n');
  assert.deepEqual(await closed, { code: 0, signal: null }, 'The temporary shell did not exit cleanly.');
  assert.deepEqual(await readdir(scratch), [], 'The walkthrough left recovery files behind.');
  t.diagnostic('Both listeners closed and shell exit removed the download, state directories, and snapshot.');
});
