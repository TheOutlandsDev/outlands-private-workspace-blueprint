'use strict';

const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_CORE);
const front = new URL(process.env.BLUEPRINT_WEBUI_ORIGIN);
const question = 'Who owns the fictional Quillbarrow Relay?';
assert(front.protocol === 'http:' && front.hostname === '127.0.0.1' && front.port);

async function run() {
    const browser = await chromium.launch({
        args: ['--no-proxy-server', '--disable-background-networking', '--disable-component-update']
    });
    try {
        const context = await browser.newContext();
        await context.route('**/*', async route => {
            if (new URL(route.request().url()).origin === front.origin) {
                await route.continue();
            } else {
                await route.abort();
            }
        });
        await context.routeWebSocket('**/*', socket => {
            const target = new URL(socket.url());
            if (target.protocol === 'ws:' && target.host === front.host) socket.connectToServer();
            else socket.close();
        });
        const page = await context.newPage();
        const signedOut = await page.request.get(new URL('/api/models', front).href, { maxRedirects: 0 });
        assert([401, 403].includes(signedOut.status()));
        await page.goto(new URL('/auth', front).href);
        await page.locator('input[type=email]').fill('reviewer@example.invalid');
        await page.locator('input[type=password]').fill(process.env.BLUEPRINT_WEBUI_PASSWORD);
        await page.locator('button[type=submit]').click();
        await page.locator('#chat-input').waitFor({ timeout: 45000 });

        const token = await page.evaluate(() => localStorage.token);
        const preferences = await page.request.post(new URL('/api/v1/users/user/settings/update', front).href, {
            headers: { Authorization: 'Bearer ' + token },
            data: { ui: { showChangelog: false } }
        });
        assert(token && preferences.ok());

        const chats = new Set();
        for (const [model, expected] of [
            ['blueprint-control', 'NOT_FOUND'],
            ['blueprint-current', 'Neri'],
            ['blueprint-integrity', 'RETRIEVAL_ERROR']
        ]) {
            await page.goto(new URL('/?models=' + model, front).href);
            await page.getByText(model, { exact: true }).first().waitFor();
            await page.locator('#chat-input').click();
            await page.keyboard.insertText(question);
            await page.locator('#send-message-button').click();
            await page.getByText(expected, { exact: true }).first().waitFor({ timeout: 145000 });
            await page.waitForURL(/\/c\/[^/]+/);
            chats.add(new URL(page.url()).pathname);

            const toggle = page.getByRole('button', { name: /^Toggle \d+ sources?$/ });
            if (model === 'blueprint-current') {
                await page.getByRole('button', { name: 'Toggle 1 source', exact: true }).click();
                await page.getByRole('button', { name: 'View source: quillbarrow-current · line 3', exact: true }).click();
                await page.getByText('Quillbarrow Relay | owner | Neri', { exact: true }).first().waitFor();
            } else {
                assert.equal(await toggle.count(), 0);
            }
        }
        assert.equal(chats.size, 3);
        const accent = await page.evaluate(() =>
            getComputedStyle(document.documentElement).getPropertyValue('--blueprint-workbench-accent').trim());
        assert.equal(accent, '#0f766e');
        console.log(JSON.stringify({
            distinct_chats: chats.size, theme_loaded: true, signed_out_denied: true,
            control: 'NOT_FOUND', answer: 'Neri', integrity: 'RETRIEVAL_ERROR',
            citation: { source: 'quillbarrow-current', line: 3 }
        }));
    } finally {
        await browser.close();
    }
}

run().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
