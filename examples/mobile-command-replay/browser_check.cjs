'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { chromium } = require('playwright-core');

const overview = '/d/mobile-command-overview/mobile-command';
const detail = '/d/mobile-command-node/node-detail';
const detailQuery = '?var-scenario=missing_memory&kiosk';
const viewport = { width: 375, height: 780 };

async function panelValue(page, title, expected) {
  const header = page.getByText(title, { exact: true });
  await header.waitFor({ timeout: 10000 });
  await header.locator('xpath=ancestor::section[1]').getByText(expected, { exact: true })
    .waitFor({ timeout: 10000 });
}

async function run() {
  const { port, user, password } = JSON.parse(readFileSync(0, 'utf8'));
  const origin = 'http://127.0.0.1:' + port;
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--no-proxy-server'] });
  let externalRequests = 0;
  const context = async () => {
    const instance = await browser.newContext({ viewport, isMobile: true, hasTouch: true, deviceScaleFactor: 1 });
    await instance.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      externalRequests += 1;
      return route.abort();
    });
    return instance;
  };

  try {
    const signedIn = await context();
    const page = await signedIn.newPage();
    const login = await page.request.post(origin + '/login', { data: { user, password } });
    assert.equal(login.status(), 200);
    const orgs = await page.request.get(origin + '/api/user/orgs');
    assert.equal(orgs.status(), 200);
    const memberships = await orgs.json();
    assert.equal(memberships.find(org => org.orgId === 1)?.role, 'Viewer');

    await page.goto(origin + overview + '?kiosk', { timeout: 15000 });
    await page.getByText('Worker summary', { exact: true }).waitFor({ timeout: 10000 });
    await page.getByText('All three readings available', { exact: false }).waitFor({ timeout: 10000 });
    await page.getByText('Memory reading unavailable', { exact: false }).waitFor({ timeout: 10000 });
    for (const name of ['Clover Relay', 'Sorrel Index']) {
      const link = page.getByRole('link', { name, exact: true });
      assert.ok(await link.isVisible());
      const bounds = await link.boundingBox();
      assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= viewport.width);
    }
    assert.ok(await page.evaluate(() =>
      window.innerWidth === 375 && document.documentElement.scrollWidth <= window.innerWidth));

    await page.getByRole('link', { name: 'Sorrel Index', exact: true }).tap({ timeout: 10000 });
    await page.waitForURL(url => url.pathname.startsWith('/d/mobile-command-node/'), { timeout: 10000 });
    await panelValue(page, 'CPU busy', '0%');
    await panelValue(page, 'Available memory', 'No data');
    await page.getByRole('link', { name: 'Back to Mobile Command', exact: true }).tap({ timeout: 10000 });
    await page.waitForURL(url => url.pathname.startsWith('/d/mobile-command-overview/'), { timeout: 10000 });
    assert.equal(new URL(page.url()).searchParams.get('var-worker'), 'missing_memory');
    await page.getByText('Selected worker: Sorrel Index', { exact: true }).waitFor({ timeout: 10000 });
    await signedIn.close();

    const signedOut = await context();
    const guest = await signedOut.newPage();
    await guest.goto(origin + detail + detailQuery, { timeout: 15000 });
    await guest.waitForURL(url => url.pathname === '/login', { timeout: 10000 });
    await guest.locator('input[type="password"]').waitFor({ timeout: 10000 });
    assert.equal(await guest.getByText('CPU busy', { exact: true }).count(), 0);
    assert.equal(await guest.getByText('Available memory', { exact: true }).count(), 0);
    const response = await guest.request.get(origin + '/api/dashboards/uid/mobile-command-node');
    const dashboardStatus = response.status();
    assert.ok([401, 403].includes(dashboardStatus));
    assert.equal(Object.hasOwn(await response.json(), 'dashboard'), false);
    const query = await guest.request.post(origin + '/api/ds/query', { data: {
      from: 'now-5m', to: 'now',
      queries: [{
        refId: 'A', datasource: { type: 'prometheus', uid: 'node-command-prom' },
        expr: 'outlands_node_cpu_busy_percent{job="node-command-fixture",scenario="missing_memory"}',
        instant: true, range: false,
      }],
    } });
    const dataStatus = query.status();
    assert.ok([401, 403].includes(dataStatus));
    assert.equal(Object.hasOwn(await query.json(), 'results'), false);
    await signedOut.close();

    assert.equal(externalRequests, 0);
    console.log(JSON.stringify({
      result: 'PASS', chromium: browser.version(), viewport_width: viewport.width, role: 'Viewer',
      cases: ['overview', 'node_detail_and_return', 'signed_out_deep_link'],
      cpu_percent: 0, memory_panel: 'No data', selection_preserved: true,
      signed_out_dashboard_api_status: dashboardStatus, signed_out_datasource_api_status: dataStatus,
      external_requests: externalRequests,
    }));
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
