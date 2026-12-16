'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { chromium } = require('playwright-core');

const cases = {
  within_bounds: ['35%', '42%', '24%'],
  low_disk: ['35%', '42%', '8%'],
  missing_memory: ['0%', 'No data', '24%'],
};
const titles = ['CPU busy', 'Available memory', 'Filesystem free space'];

async function run() {
  const { port, auth } = JSON.parse(readFileSync(0, 'utf8'));
  const [user, password] = Buffer.from(auth, 'base64').toString('utf8').split(':');
  const origin = 'http://127.0.0.1:' + port;
  const browser = await chromium.launch({ args: ['--disable-background-networking', '--no-proxy-server'] });
  const external = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      external.push(new URL(route.request().url()).protocol);
      return route.abort();
    });
    const login = await page.request.post(origin + '/login', { data: { user, password } });
    assert.equal(login.status(), 200);

    const colors = {};
    for (const [scenario, values] of Object.entries(cases)) {
      const path = '/d/node-command-fixture/node-command?var-scenario=' + scenario;
      await page.goto(origin + path, { timeout: 10000 });
      colors[scenario] = [];
      for (const [index, title] of titles.entries()) {
        const header = page.getByText(title, { exact: true });
        await header.waitFor({ timeout: 10000 });
        const panel = header.locator('xpath=ancestor::section[1]');
        const value = panel.getByText(values[index], { exact: true });
        await value.waitFor({ timeout: 10000 });
        if (values[index] !== 'No data') {
          colors[scenario].push(await value.evaluate(node => getComputedStyle(node).color));
        }
      }
    }
    assert.deepEqual(colors.within_bounds.slice(0, 2), colors.low_disk.slice(0, 2));
    assert.notEqual(colors.within_bounds[2], colors.low_disk[2], 'Only the filesystem threshold should change color.');
    assert.deepEqual(external, []);
    console.log(JSON.stringify({ result: 'PASS', chromium: browser.version(), cases: Object.keys(cases),
      low_disk_only_changes_filesystem_color: true, missing_memory_keeps_cpu_zero: true, external_requests: 0 }));
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
