'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { chromium } = require('playwright-core');

let step = 'start disposable Chromium';

async function run() {
  const { origin, issuer, fixture_spki: fixtureKey, case: replayCase } = JSON.parse(readFileSync(0, 'utf8'));
  const account = origin + '/account';
  const browser = await chromium.launch({
    executablePath: process.env.ACCOUNT_PORTAL_CHROMIUM,
    args: [
      '--disable-background-networking',
      '--no-proxy-server',
      '--ignore-certificate-errors-spki-list=' + fixtureKey,
    ],
  });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    let externalRequests = 0;
    await context.route('**/*', route => {
      const target = new URL(route.request().url()).origin;
      if (target === origin || target === issuer) return route.continue();
      externalRequests += 1;
      return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.setDefaultNavigationTimeout(15000);
    const signIn = page.getByRole('link', { name: 'Sign in with the fixture issuer' });
    const ownerContent = page.getByText('Paper Finch owner account', { exact: true });

    step = 'open the signed-out account page';
    assert.equal((await page.goto(account)).status(), 200);
    await signIn.waitFor();
    assert.equal(await ownerContent.count(), 0);

    step = 'complete the browser sign-in';
    const [authorization, callback] = await Promise.all([
      page.waitForResponse(response => response.url().startsWith(issuer + '/authorize?')),
      page.waitForResponse(response => response.url().startsWith(origin + '/auth/callback?')),
      page.waitForURL(origin + '/'),
      signIn.click(),
    ]);
    assert.equal(authorization.status(), 303);
    assert.equal(callback.status(), 303);

    step = 'check the account response and role';
    const accountResponse = await page.goto(account);
    const beforeLogout = accountResponse.status();
    assert.equal(accountResponse.headers()['cache-control'], 'no-store');
    const observed = { account_status: beforeLogout };
    if (replayCase === 'reader_denied') {
      assert.equal(beforeLogout, 403);
      await page.getByText('reader session', { exact: true }).waitFor();
      await page.getByRole('heading', { name: 'Access is restricted.' }).waitFor();
      assert.equal(await ownerContent.count(), 0);
      observed.role = 'reader';
    } else {
      assert.equal(beforeLogout, 200);
      await page.getByRole('heading', { name: 'Account Portal', exact: true }).waitFor();
      await page.getByText('owner session', { exact: true }).waitFor();
      await ownerContent.waitFor();
      observed.role = 'owner';
    }

    if (replayCase === 'owner_sign_out') {
      step = 'submit the sign-out form and reopen the account';
      const [logout] = await Promise.all([
        page.waitForResponse(response => response.url() === origin + '/logout' && response.request().method() === 'POST'),
        page.waitForURL(origin + '/'),
        page.getByRole('button', { name: 'Sign out' }).click(),
      ]);
      assert.equal(logout.status(), 303);
      await page.goto(account);
      assert.equal((await page.reload()).status(), 200);
      await signIn.waitFor();
      assert.equal(await ownerContent.count(), 0);
      const session = await page.goto(origin + '/session');
      assert.equal(session.status(), 401);
      Object.assign(observed, { logout_status: 303, signed_out_page: true, session_status: 401 });
    }
    step = 'verify that every browser request stayed on the fixture';
    assert.equal(externalRequests, 0);
    return Object.assign(observed, { case: replayCase, chromium: browser.version(), external_requests: externalRequests });
  } finally {
    await browser.close();
  }
}

run().then(result => console.log(JSON.stringify(result))).catch(() => {
  console.error('Chromium check failed at: ' + step);
  process.exitCode = 1;
});
