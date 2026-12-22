'use strict';

const assert = require('node:assert/strict');
const { mkdtempSync, rmSync, existsSync } = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const { setTimeout: delay } = require('node:timers/promises');
const { chromium } = require('playwright-core');

const [bridgePath, homepagePort, targetPort] = process.argv.slice(2);
const homepageOrigin = 'http://127.0.0.1:' + homepagePort;
const targetOrigin = 'http://127.0.0.1:' + targetPort;
const targets = new Map([
  ['/press-console', 'Paper Finch Press Console'],
  ['/label-station', 'Paper Finch Label Station'],
]);
let step = 'start fixture';

function listen(server, port) {
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(Number(port), '127.0.0.1', resolve);
  });
}

async function stop(server) {
  if (server.listening) await new Promise((resolve, reject) => {
    server.close(error => error ? reject(error) : resolve());
    server.closeAllConnections?.();
  });
}

function expectClosed(port) {
  return new Promise((resolve, reject) => {
    const socket = net.connect({ host: '127.0.0.1', port: Number(port) });
    socket.once('connect', () => {
      socket.destroy();
      reject(new Error('A fixture port is still listening'));
    });
    socket.once('error', error => {
      if (error.code === 'ECONNREFUSED') resolve();
      else reject(error);
    });
    socket.setTimeout(1000, () => {
      socket.destroy();
      reject(new Error('Could not verify fixture port closure'));
    });
  });
}

async function waitForHomepage() {
  for (let attempt = 0; attempt < 60; attempt += 1) {
    try {
      const response = await fetch(homepageOrigin, { signal: AbortSignal.timeout(700) });
      const status = response.status;
      await response.body?.cancel();
      if (status === 200) return;
    } catch {
      // The socket relay can be ready before Homepage starts listening.
    }
    await delay(200);
  }
  throw new Error('Native Homepage did not become ready');
}

async function navigate(page, title, description, target) {
  step = 'open ' + title;
  const link = page.getByRole('link', { name: new RegExp(title) });
  await link.waitFor();
  await link.getByText(description, { exact: true }).waitFor();
  assert.equal(await link.getAttribute('href'), targetOrigin + target);
  await Promise.all([
    page.waitForURL(targetOrigin + target),
    link.click(),
  ]);
  await page.getByRole('heading', { name: targets.get(target), exact: true }).waitFor();
  await page.goto(homepageOrigin + '/');
}

async function verifyBrowser(browser) {
  const page = await browser.newPage({ serviceWorkers: 'block', viewport: { width: 1100, height: 800 } });
  page.setDefaultTimeout(8000);
  let externalRequests = 0;
  await page.route('**/*', route => {
    const origin = new URL(route.request().url()).origin;
    if ([homepageOrigin, targetOrigin].includes(origin)) return route.continue();
    externalRequests += 1;
    return route.abort();
  });
  const response = await page.goto(homepageOrigin + '/');
  assert.equal(response.status(), 200);
  await navigate(page, 'Press Console', 'Healthy', '/press-console');
  await navigate(page, 'Label Station', 'Health unknown', '/label-station');

  step = 'inspect Proof Desk';
  const card = page.locator('li.service[data-name="Proof Desk"]');
  await card.waitFor();
  await card.getByText('Healthy · Link unavailable', { exact: true }).waitFor();
  assert.equal(await card.locator('a[href]').count(), 0);
  await card.locator('.service-name').click();
  assert.equal(page.url(), homepageOrigin + '/');
  assert.equal(externalRequests, 0);
  return { external_requests: externalRequests, cases: [
    { case: 'ready', health: 'Healthy', destination_opened: true },
    { case: 'stale', health: 'Health unknown', destination_opened: true },
    { case: 'missing_route', health: 'Healthy', link_available: false },
  ] };
}

async function main() {
  const sockets = new Set();
  const visits = [];
  const relay = net.createServer(client => {
    const upstream = net.connect(bridgePath);
    sockets.add(client);
    client.on('error', () => upstream.destroy());
    upstream.on('error', () => client.destroy());
    client.on('close', () => {
      upstream.destroy();
      sockets.delete(client);
    });
    client.pipe(upstream).pipe(client);
  });
  const destinations = http.createServer((request, response) => {
    const title = targets.get(request.url);
    if (request.method !== 'GET' || !title) {
      response.writeHead(404).end();
      return;
    }
    visits.push(request.url);
    response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    response.end('<!doctype html><html lang="en"><meta charset="utf-8"><title>' + title + '</title><h1>' + title + '</h1>');
  });
  const scratch = mkdtempSync('/tmp/homepage-browser-');
  process.env.TMPDIR = scratch;
  let browser;
  let result;
  try {
    await listen(relay, homepagePort);
    await listen(destinations, targetPort);
    await waitForHomepage();
    browser = await chromium.launch({
      executablePath: process.env.HOMEPAGE_REPLAY_CHROMIUM,
      args: ['--disable-background-networking', '--no-proxy-server'],
      env: { ...process.env, XDG_DATA_HOME: scratch, XDG_CONFIG_HOME: scratch, XDG_CACHE_HOME: scratch },
      timeout: 12000,
    });
    result = { chromium: browser.version(), ...(await verifyBrowser(browser)) };
    assert.deepEqual(visits, ['/press-console', '/label-station']);
  } finally {
    try {
      if (browser) await browser.close();
    } finally {
      for (const socket of sockets) socket.destroy();
      await Promise.all([stop(relay), stop(destinations)]);
      rmSync(scratch, { recursive: true });
    }
  }
  await Promise.all([expectClosed(homepagePort), expectClosed(targetPort)]);
  assert.equal(existsSync(scratch), false);
  console.log(JSON.stringify({ result: 'PASS', ...result, listeners_closed: true, browser_scratch_removed: true }));
}

main().catch(error => {
  console.error(step + ': ' + error.message.split('\n')[0]);
  process.exitCode = 1;
});
