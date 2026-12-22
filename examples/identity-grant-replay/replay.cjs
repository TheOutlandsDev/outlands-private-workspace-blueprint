'use strict';

const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { existsSync, mkdtempSync, readFileSync, rmSync } = require('node:fs');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const { chromium } = require('playwright-core');

const seed = JSON.parse(readFileSync(join(__dirname, 'seed.json'), 'utf8'));
const cases = [
  { name: 'grant', before: seed.issued_tick, after: seed.issued_tick, status: 200 },
  { name: 'expiry', before: seed.expires_tick - 1, after: seed.expires_tick, status: 403 },
  { name: 'revocation', before: seed.issued_tick, after: seed.revoke_tick, status: 403 },
];
let step = 'start disposable Chromium';

async function check(page, url, status, body) {
  const response = await page.goto(url);
  assert.equal(response.status(), status);
  assert.equal(response.headers()['cache-control'], 'no-store');
  assert.deepEqual(await response.json(), body);
}

function event(action, tick) {
  return { action, grant_id: seed.grant_id, actor: seed.actor, tick };
}

async function runCase(browser, scenario) {
  step = scenario.name + ': start loopback fixture';
  const fixture = spawn('python3', ['-I', '-B', join(__dirname, 'fixture.py'), scenario.name], {
    stdio: ['pipe', 'pipe', 'ignore'],
    timeout: 45000,
  });
  const done = new Promise(resolve => {
    fixture.once('error', () => resolve(1));
    fixture.once('close', resolve);
  });
  fixture.stdin.on('error', () => {});
  const lines = createInterface({ input: fixture.stdout });
  const messages = lines[Symbol.asyncIterator]();
  async function read() {
    const message = await messages.next();
    assert.equal(message.done, false);
    return JSON.parse(message.value);
  }
  let context;
  try {
    const { port, session } = await read();
    assert.ok(Number.isInteger(port) && port > 0 && port < 65536);
    const origin = 'http://127.0.0.1:' + port;
    const application = origin + '/apps/' + seed.application;
    context = await browser.newContext({ serviceWorkers: 'block' });
    let externalRequests = 0;
    await context.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      externalRequests += 1;
      return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultNavigationTimeout(7000);

    step = scenario.name + ': establish the seeded session';
    await check(page, application, 401, { result: 'sign_in_required' });
    await context.addCookies([{ name: 'fixture_session', value: session, url: origin, httpOnly: true, sameSite: 'Strict' }]);
    await check(page, origin + '/session', 200, { signed_in: true });
    await check(page, application, 403, { result: 'denied' });

    step = scenario.name + ': verify the app-scoped grant';
    fixture.stdin.write('grant\n');
    assert.equal((await read()).tick, scenario.before);
    const allow = { result: 'allowed', application: seed.application };
    await check(page, application, 200, allow);
    await check(page, origin + '/apps/' + seed.other_application, 403, { result: 'denied' });

    step = scenario.name + ': verify the same session after the policy change';
    fixture.stdin.write('transition\n');
    assert.equal((await read()).tick, scenario.after);
    await check(page, application, scenario.status, scenario.status === 200 ? allow : { result: 'denied' });
    await check(page, origin + '/session', 200, { signed_in: true });
    const cookies = await context.cookies(origin);
    assert.ok(cookies.some(cookie => cookie.name === 'fixture_session' && cookie.value === session));
    assert.equal(externalRequests, 0);

    step = scenario.name + ': verify audit and fixture teardown';
    fixture.stdin.end('close\n');
    const evidence = await read();
    const expectedAudit = [event('granted', seed.issued_tick)];
    if (scenario.name === 'revocation') expectedAudit.push(event('revoked', seed.revoke_tick));
    assert.deepEqual(evidence.audit, expectedAudit);
    assert.equal(await done, 0);
    assert.ok(evidence.listener_closed && evidence.ledger_removed);
    return { case: scenario.name, scope_status: 403, before_status: 200, after_status: scenario.status,
      before_tick: scenario.before, after_tick: scenario.after, same_signed_in_session: true,
      external_requests: externalRequests, ...evidence };
  } finally {
    fixture.stdin.end();
    try {
      if (context) await context.close();
    } finally {
      await done;
      lines.close();
    }
  }
}

async function main() {
  const scratch = mkdtempSync('/tmp/identity-grant-');
  process.env.TMPDIR = scratch;
  let browser;
  let report;
  try {
    browser = await chromium.launch({
      executablePath: process.env.IDENTITY_GRANT_CHROMIUM,
      env: { ...process.env, XDG_DATA_HOME: scratch, XDG_CONFIG_HOME: scratch, XDG_CACHE_HOME: scratch },
      args: ['--disable-background-networking', '--no-proxy-server'],
      timeout: 15000,
    });
    const observations = [];
    for (const scenario of cases) observations.push(await runCase(browser, scenario));
    report = { result: 'PASS', chromium: browser.version(), cases: observations };
  } finally {
    try {
      if (browser) await browser.close();
    } finally {
      rmSync(scratch, { recursive: true });
    }
  }
  assert.equal(existsSync(scratch), false);
  console.log(JSON.stringify({ ...report, scratch_removed: true }, null, 2));
}

main().catch(() => {
  console.error('Identity grant replay failed while checking ' + step);
  process.exitCode = 1;
});
