const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const { test } = require('node:test');
const { chromium } = require('playwright');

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

test('workspace quickstart through sign-in, search, advisory access and shutdown', { timeout: 60_000 }, async (t) => {
  const server = spawn('python3', ['-I', '-B', join(__dirname, 'run.py'), 'workspace', '--serve'], {
    stdio: ['ignore', 'pipe', 'inherit'],
  });
  const closed = new Promise(resolve => server.once('close', (code, signal) => resolve([code, signal])));
  const lines = createInterface({ input: server.stdout });
  t.after(async () => {
    lines.close();
    if (server.exitCode === null && server.signalCode === null) server.kill('SIGKILL');
    await closed;
  });
  const [[line]] = await Promise.all([
    Promise.race([
      once(lines, 'line', { signal: AbortSignal.timeout(10_000) }),
      closed.then(() => { throw new Error('Workspace exited before announcing its loopback URL'); }),
    ]),
    once(server, 'spawn'),
  ]);
  const startup = /^Synthetic workspace: (http:\/\/127\.0\.0\.1:[0-9]+)\/$/.exec(line);
  assert.ok(startup, 'Workspace did not announce a loopback URL');
  const origin = startup[1];

  const browser = await chromium.launch({ headless: true });
  t.after(() => browser.close());
  const context = await browser.newContext({ serviceWorkers: 'block' });
  await context.route('**/*', route => {
    return new URL(route.request().url()).origin === origin ? route.continue() : route.abort();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(8_000);
  page.setDefaultNavigationTimeout(8_000);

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

  const stopped = once(server, 'close', { signal: AbortSignal.timeout(10_000) });
  assert.ok(server.kill('SIGINT'), 'Workspace exited before the shutdown check');
  assert.deepEqual(await stopped, [0, null], 'Workspace did not exit cleanly after SIGINT');
  await assert.rejects(page.reload(), /net::ERR_CONNECTION_REFUSED/);
});
