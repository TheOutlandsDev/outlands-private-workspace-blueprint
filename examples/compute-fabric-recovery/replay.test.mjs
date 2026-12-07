import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { runReplay } from './replay.mjs';

test('the seeded reservation and normal-reopen sequence matches the frozen report', () => {
  const expected = JSON.parse(readFileSync(new URL('./fixtures/expected-report.json', import.meta.url), 'utf8'));
  assert.deepEqual(runReplay(), expected);
});
