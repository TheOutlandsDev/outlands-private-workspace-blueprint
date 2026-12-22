'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { chromium } = require('playwright-core');

const cases = [
  ['Complete capture', 'Ready', 'All required services are confirmed running.', 'Running'],
  ['Dependency down', 'Blocked', 'Confirmed not running: catalog-store.', 'Not running'],
  ['Partial capture', 'Unknown', 'No in-project evidence: catalog-store.', 'Unknown'],
];

async function run() {
  const { port, auth } = JSON.parse(readFileSync(0, 'utf8'));
  const origin = 'http://127.0.0.1:' + port;
  const [user, password] = Buffer.from(auth, 'base64').toString('utf8').split(':');
  const browser = await chromium.launch({
    executablePath: process.env.HOSTED_SYSTEMS_CHROMIUM,
    args: ['--disable-background-networking', '--no-proxy-server'],
  });
  let externalRequests = 0;
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block' });
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      externalRequests += 1;
      return route.abort();
    });
    const login = await page.request.post(origin + '/login', { data: { user, password } });
    assert.equal(login.status(), 200);
    const response = await page.goto(origin + '/d/hosted-systems-replay/hosted-systems', { timeout: 15000 });
    assert.equal(response.status(), 200);
    assert.equal(new URL(page.url()).pathname, '/d/hosted-systems-replay/hosted-systems');
    const observed = [];
    for (const [title, state, reason, evidence] of cases) {
      const header = page.getByText(title, { exact: true });
      await header.waitFor({ timeout: 10000 });
      const panel = header.locator('xpath=ancestor::section[1]');
      await panel.getByRole('heading', { name: state, exact: true }).waitFor({ timeout: 10000 });
      await panel.getByText(reason, { exact: true }).waitFor({ timeout: 10000 });
      assert.ok(await panel.getByText('Target: print-queue', { exact: true }).isVisible());
      const rows = panel.getByRole('table').getByRole('row');
      assert.equal(await rows.count(), 4);
      for (const [index, values] of [
        ['catalog-store', evidence], ['indexer', 'Running'], ['print-queue', 'Running'],
      ].entries()) {
        const cells = rows.nth(index + 1).getByRole('cell');
        assert.deepEqual(await cells.allTextContents(), values);
      }
      observed.push({ state, catalog_store: evidence });
    }
    assert.equal(externalRequests, 0);
    console.log(JSON.stringify({
      result: 'PASS', chromium: browser.version(), cases: observed, external_requests: externalRequests,
    }));
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
