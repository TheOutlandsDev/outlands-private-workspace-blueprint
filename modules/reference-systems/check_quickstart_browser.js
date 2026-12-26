const assert = require('node:assert/strict');
const { execFile, spawn } = require('node:child_process');
const { once } = require('node:events');
const { mkdtemp, rm } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const { test } = require('node:test');
const { promisify } = require('node:util');
const { chromium } = require('playwright');

const launcher = join(__dirname, 'run.py');
const runCommand = promisify(execFile);

async function visit(page, origin, path, status) {
  const url = origin + path;
  const response = await page.goto(url);
  assert.ok(response, `GET ${path} returned no response`);
  assert.equal(response.url(), url, `GET ${path} changed the requested URL`);
  assert.equal(response.request().redirectedFrom(), null, `GET ${path} redirected`);
  assert.equal(response.status(), status, `GET ${path} returned the wrong HTTP status`);
  return response;
}

async function signIn(page, role) {
  await page.getByLabel('Demo account').selectOption('fictional-' + role);
  await page.getByLabel('Demo password').fill('synthetic-only');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.getByRole('heading', { name: 'Workspace overview', exact: true }).waitFor();
  await page.getByText(role + ' session', { exact: true }).waitFor();
}

async function signOut(page) {
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await page.getByRole('button', { name: 'Sign in', exact: true }).waitFor();
}

async function searchLamp(page) {
  await page.getByRole('textbox', { name: 'Search permitted fictional documents' }).fill('lamp');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await page.waitForURL(url => url.pathname === '/workspace/search' && url.searchParams.get('q') === 'lamp');
}

async function startWorkspace(stateDirectory) {
  const args = ['-I', '-B', launcher, 'workspace', '--serve'];
  if (stateDirectory) args.push('--state-dir', stateDirectory);
  const server = spawn('python3', args, {
    stdio: ['ignore', 'pipe', 'inherit'],
  });
  const closed = new Promise(resolve => server.once('close', (code, signal) => resolve([code, signal])));
  const lines = createInterface({ input: server.stdout });
  async function dispose() {
    lines.close();
    if (server.exitCode === null && server.signalCode === null) server.kill('SIGKILL');
    await closed;
  }
  try {
    const [[line]] = await Promise.all([
      Promise.race([
        once(lines, 'line', { signal: AbortSignal.timeout(10_000) }),
        closed.then(() => { throw new Error('Workspace exited before announcing its loopback URL'); }),
      ]),
      once(server, 'spawn'),
    ]);
    const startup = /^Synthetic workspace: (http:\/\/127\.0\.0\.1:[0-9]+)\/$/.exec(line);
    assert.ok(startup, 'Workspace did not announce a loopback URL');
    return {
      origin: startup[1],
      dispose,
      async stop() {
        assert.ok(server.kill('SIGINT'), 'Workspace exited before the shutdown check');
        const stopped = await once(server, 'close', { signal: AbortSignal.timeout(10_000) });
        assert.deepEqual(stopped, [0, null], 'Workspace did not exit cleanly after SIGINT');
      },
    };
  } catch (error) {
    await dispose();
    throw error;
  }
}

async function openWorkspacePage(t, origins) {
  const browser = await chromium.launch({ headless: true });
  t.after(() => browser.close());
  const context = await browser.newContext({ serviceWorkers: 'block' });
  await context.route('**/*', route => {
    return origins.has(new URL(route.request().url()).origin) ? route.continue() : route.abort();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(8_000);
  page.setDefaultNavigationTimeout(8_000);
  return page;
}

async function stateCommand(operation, ...args) {
  const { stdout } = await runCommand('python3', ['-I', '-B', launcher, 'state', operation, ...args], {
    timeout: 10_000,
  }).catch(() => { throw new Error(`Fictional state ${operation} failed`); });
  assert.equal(JSON.parse(stdout).result, 'PASS', `Fictional state ${operation} did not pass`);
}

test('workspace quickstart through sign-in, search, advisory access and shutdown', { timeout: 60_000 }, async (t) => {
  const workspace = await startWorkspace();
  t.after(() => workspace.dispose());
  const { origin } = workspace;
  const page = await openWorkspacePage(t, new Set([origin]));

  await visit(page, origin, '/', 200);
  await page.getByRole('button', { name: 'Sign in', exact: true }).waitFor();
  const signedOutBefore = await visit(page, origin, '/api/summary', 401);
  assert.equal((await signedOutBefore.json()).result, 'DENIED');

  await visit(page, origin, '/', 200);
  await signIn(page, 'owner');
  await page.getByText('SYNTHETIC', { exact: true }).waitFor();
  await searchLamp(page);
  await page.getByRole('heading', { name: 'fictional-owner-note', exact: true }).waitFor();
  await visit(page, origin, '/workspace/advisories', 200);
  await page.getByRole('heading', { name: 'Fictional advisory review', exact: true }).waitFor();
  await signOut(page);

  await signIn(page, 'reader');
  await searchLamp(page);
  await page.getByRole('heading', { name: 'fictional-handbook', exact: true }).waitFor();
  assert.doesNotMatch(await page.locator('main').innerText(), /fictional-owner-note/);
  await visit(page, origin, '/workspace/advisories', 403);
  await page.getByRole('heading', { name: 'Access is restricted.', exact: true }).waitFor();
  await signOut(page);
  const signedOutAfter = await visit(page, origin, '/api/summary', 401);
  assert.equal((await signedOutAfter.json()).result, 'DENIED');

  await workspace.stop();
  await assert.rejects(page.reload(), /net::ERR_CONNECTION_REFUSED/);
});

test('workspace restore preserves the scenario and rejects the prior session', { timeout: 90_000 }, async (t) => {
  const scratch = await mkdtemp(join(tmpdir(), 'outlands-browser-recovery-'));
  const source = join(scratch, 'source');
  const snapshot = join(scratch, 'snapshot.json');
  const restored = join(scratch, 'restored');
  let workspace;
  t.after(async () => {
    try {
      await workspace?.dispose();
    } finally {
      await rm(scratch, { recursive: true, force: true });
    }
  });

  await stateCommand('init', '--directory', source);
  workspace = await startWorkspace(source);
  const origins = new Set([workspace.origin]);
  const page = await openWorkspacePage(t, origins);
  await visit(page, workspace.origin, '/', 200);
  await signIn(page, 'owner');
  const setting = page.getByLabel('Synthetic source state');
  assert.equal(await setting.inputValue(), 'fresh');
  await setting.selectOption('stale');
  await page.getByRole('button', { name: 'Apply fixture state', exact: true }).click();
  await page.getByText('Synthetic source state changed.', { exact: true }).waitFor();
  const before = await visit(page, workspace.origin, '/api/summary', 200);
  assert.equal((await before.json()).inventory.state, 'STALE');
  const oldCookie = await before.request().headerValue('cookie');
  assert.ok(oldCookie, 'Owner request did not carry a session cookie');

  await workspace.stop();
  await stateCommand('backup', '--directory', source, '--output', snapshot);
  await stateCommand('restore', '--input', snapshot, '--directory', restored);
  workspace = await startWorkspace(restored);
  origins.clear();
  origins.add(workspace.origin);

  const denied = await visit(page, workspace.origin, '/api/summary', 401);
  assert.ok((await denied.request().headerValue('cookie')) === oldCookie,
    'The restored workspace did not receive the old session cookie');
  assert.equal((await denied.json()).result, 'DENIED');

  await visit(page, workspace.origin, '/', 200);
  await signIn(page, 'owner');
  const summary = await visit(page, workspace.origin, '/api/summary', 200);
  assert.equal((await summary.json()).inventory.state, 'STALE');
  await visit(page, workspace.origin, '/', 200);
  assert.equal(await setting.inputValue(), 'stale');
  await signOut(page);

  await signIn(page, 'reader');
  await visit(page, workspace.origin, '/workspace/advisories', 403);
  await page.getByRole('heading', { name: 'Access is restricted.', exact: true }).waitFor();
  await workspace.stop();
});
