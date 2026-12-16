'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { chromium } = require('playwright-core');

const cases = {
  fresh_verified_restore: ['8 h', 'Fresh', 'Verified', 'None'],
  blocked_newer_backup: ['25 h', 'Stale', 'Verified', 'CopperOrchardBackupStale'],
  restore_receipt_for_wrong_artifact: ['4 h', 'Fresh', 'Unverified', 'CopperOrchardRestoreUnverified'],
};
const titles = ['Latest usable backup age', 'Backup freshness', 'Restore receipt', 'Firing alerts'];

async function run() {
  const { port, auth } = JSON.parse(readFileSync(0, 'utf8'));
  const [user, password] = Buffer.from(auth, 'base64').toString('utf8').split(':');
  const origin = 'http://127.0.0.1:' + port;
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--no-proxy-server'] });
  let externalRequests = 0;
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      externalRequests += 1;
      return route.abort();
    });
    const login = await page.request.post(origin + '/login', { data: { user, password } });
    assert.equal(login.status(), 200);
    for (const [scenario, expected] of Object.entries(cases)) {
      const path = '/d/storage-recovery-fixture/storage-recovery?var-scenario=' + scenario;
      await page.goto(origin + path, { timeout: 15000 });
      for (const [index, title] of titles.entries()) {
        const header = page.getByText(title, { exact: true });
        await header.waitFor({ timeout: 10000 });
        const panel = header.locator('xpath=ancestor::section[1]');
        await panel.getByText(expected[index], { exact: true }).waitFor({ timeout: 10000 });
        if (index === 3) {
          for (const alternative of new Set(Object.values(cases).map(values => values[3]))) {
            if (alternative !== expected[index]) {
              assert.equal(await panel.getByText(alternative, { exact: true }).count(), 0);
            }
          }
        }
      }
    }
    assert.equal(externalRequests, 0);
    console.log(JSON.stringify({ result: 'PASS', chromium: browser.version(),
      panels: titles, cases, external_requests: externalRequests }));
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
