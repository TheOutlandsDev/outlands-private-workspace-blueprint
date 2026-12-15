'use strict';

const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');

const CASES = [
  { name: 'initial', at: '08:00', metrics: [[2, 'Current', '08:00'], [1, 'Current', '08:00'], [1, 'Current', '08:00']] },
  { name: 'complete_refresh', at: '08:05', metrics: [[1, 'Current', '08:05'], [0, 'Current', '08:05'], [2, 'Current', '08:05']] },
  { name: 'partial_refresh', at: '08:10', metrics: [[0, 'Current', '08:10'], [0, 'Stale', '08:05'], [1, 'Current', '08:10']] },
];
const METRICS = ['Due tasks', 'Open incidents', 'Held workers'];
const WIDTHS = [1280, 375];
const DAY = '2030-05-15';

async function check(page, expected) {
  assert.equal(await page.locator('#snapshot-time').textContent(), DAY + ' ' + expected.at + ' UTC');
  for (const [index, metric] of METRICS.entries()) {
    const [count, freshness, observedAt] = expected.metrics[index];
    const card = page.getByRole('article', { name: metric, exact: true });
    assert.ok(await card.isVisible());
    assert.ok(await card.locator('.count').isVisible());
    assert.equal(await card.locator('.count').textContent(), String(count));
    assert.ok(await card.locator('.freshness').isVisible());
    assert.equal(await card.locator('.freshness').textContent(), freshness);
    assert.equal(await card.locator('time').getAttribute('datetime'), DAY + 'T' + observedAt + ':00Z');
    assert.equal(await card.locator('time').textContent(), observedAt + ' UTC');
  }
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
}

async function run(html, preview) {
  const url = pathToFileURL(html).href;
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--no-proxy-server'] });
  const requests = [];
  const errors = [];
  const verified = [];
  try {
    for (const width of WIDTHS) {
      const page = await browser.newPage({ viewport: { width, height: 780 } });
      try {
        page.on('request', request => requests.push(request.url()));
        page.on('pageerror', error => errors.push(error.message));
        await page.goto(url, { timeout: 8000 });
        const refresh = page.getByRole('button', { name: 'Refresh snapshot' });
        for (const [index, expected] of CASES.entries()) {
          if (index > 0) await refresh.click({ timeout: 5000 });
          await check(page, expected);
          assert.equal(await refresh.isDisabled(), index === CASES.length - 1);
        }
        if (preview && width === WIDTHS[0]) await page.screenshot({ path: preview });
        verified.push(width);
      } finally {
        await page.close();
      }
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(requests.filter(request => request !== url), []);
    console.log(JSON.stringify({
      result: 'PASS', chromium: browser.version(), viewport_widths: verified,
      cases: CASES.map(test => test.name), external_requests: 0,
    }, null, 2));
  } finally {
    await browser.close();
  }
}

const [html, preview] = process.argv.slice(2);
if (!html || process.argv.length > 4) {
  console.error('Usage: node browser_check.cjs /path/to/cockpit.html [preview.png]');
  process.exitCode = 1;
} else {
  run(html, preview).catch(error => {
    console.error(error);
    process.exitCode = 1;
  });
}
