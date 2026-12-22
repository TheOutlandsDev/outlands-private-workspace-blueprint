'use strict';

const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { existsSync, mkdtempSync, rmSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');

const candidate = 'b13a642b13a642b13a642b13a642b13a642b13a6';
const previous = 'a827d39a827d39a827d39a827d39a827d39a827d';
const source = ['Source check', 'PASS', 'PASS', candidate];
const browser = ['Browser check', 'PASS', 'PASS', candidate];
const restore = ['Restore check', 'PASS', 'PASS', candidate];
const cases = [
  ['ready', 'Current evidence', 'Ready for review', [], [source, browser, restore]],
  ['stale', 'Stale evidence', 'Hold for review', ['Rerun browser check for the candidate revision.'],
    [source, ['Browser check', 'PASS', 'STALE', previous], restore]],
  ['incomplete', 'Incomplete evidence', 'Hold for review', ['Restore check is NOT_RUN.'],
    [source, browser, ['Restore check', 'NOT_RUN', 'NOT_RUN', 'No observation']]],
];

async function checkViewport(browserProcess, url, width) {
  const context = await browserProcess.newContext({ viewport: { width, height: 850 }, serviceWorkers: 'block' });
  const page = await context.newPage();
  let unexpectedRequests = 0;
  try {
    await context.route(/^https?:/, route => route.abort());
    page.on('request', request => {
      if (request.url() !== url) unexpectedRequests += 1;
    });
    await page.goto(url);
    assert.equal(await page.locator('#candidate-revision').textContent(), candidate);
    assert.equal(await page.locator('#manifest-result').textContent(), 'Verified · 1 file checked');
    assert.equal(await page.getByRole('button', { pressed: true }).textContent(), 'Current evidence');

    const observed = [];
    for (const [id, label, decision, holds, rows] of cases) {
      const button = page.getByRole('button', { name: label, exact: true });
      await button.press('Enter');
      assert.equal(await button.getAttribute('aria-pressed'), 'true');
      assert.equal(await page.locator('.snapshot:visible').count(), 1);
      const panel = page.locator('#' + id);
      await panel.getByRole('heading', { name: decision, exact: true }).waitFor();
      assert.deepEqual(await panel.locator('.holds li').allTextContents(), holds);
      const tableRows = panel.locator('tbody tr');
      assert.equal(await tableRows.count(), rows.length);
      for (const [index, row] of rows.entries()) {
        assert.deepEqual(await tableRows.nth(index).locator('th,td').allTextContents(), row);
      }
      const fits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
      assert.ok(fits, 'Dashboard overflows horizontally');
      observed.push({ case: id, decision, holds });
    }
    assert.equal(unexpectedRequests, 0);
    assert.equal(await page.evaluate(() => performance.getEntriesByType('resource').length), 0);
    return { width, cases: observed, external_requests: unexpectedRequests };
  } finally {
    await context.close();
  }
}

async function main() {
  const scratch = mkdtempSync('/tmp/eng-view-');
  process.env.TMPDIR = scratch;
  let browserProcess;
  let result;
  try {
    const path = join(scratch, 'dashboard.html');
    const html = execFileSync('python3', ['-I', '-B', join(__dirname, 'replay.py'), '--dashboard'],
      { encoding: 'utf8', timeout: 10000 });
    writeFileSync(path, html, { flag: 'wx', mode: 0o600 });
    browserProcess = await chromium.launch({
      executablePath: process.env.OUT_ENGINEERING_CHROMIUM,
      args: ['--disable-background-networking', '--no-proxy-server'],
      env: { ...process.env, TMPDIR: scratch, XDG_DATA_HOME: scratch, XDG_CONFIG_HOME: scratch, XDG_CACHE_HOME: scratch },
      timeout: 15000,
    });
    const url = pathToFileURL(path).href;
    const views = [];
    for (const width of [1280, 375]) views.push(await checkViewport(browserProcess, url, width));
    result = { result: 'PASS', chromium: browserProcess.version(), views };
  } finally {
    try {
      if (browserProcess) await browserProcess.close();
    } finally {
      rmSync(scratch, { recursive: true });
    }
  }
  assert.equal(existsSync(scratch), false);
  console.log(JSON.stringify({ ...result, scratch_removed: true }));
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
