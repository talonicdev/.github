// Usage: node test_real.mjs PROJECT PYTHON PASS|DIFFERENT|CHANGED|BLOCKED
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync, readdirSync, readlinkSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createCheckAction } from './action.mjs';
import { call } from './adapter.mjs';

const [project, python, expected] = process.argv.slice(2);
assert.equal(process.argv.length, 5, 'need PROJECT PYTHON EXPECTED');
assert.ok(isAbsolute(project) && isAbsolute(python), 'paths must be absolute');
assert.ok(['PASS', 'DIFFERENT', 'CHANGED', 'BLOCKED'].includes(expected), 'unknown expected status');

const snapshot = root => readdirSync(root, { recursive: true }).sort().map(name => {
  const path = join(root, name);
  const info = lstatSync(path);
  const entry = [name, info.mode];
  if (info.isSymbolicLink()) entry.push(readlinkSync(path));
  if (info.isFile()) {
    entry.push(info.mtimeMs, createHash('sha256').update(readFileSync(path)).digest('hex'));
  }
  return entry;
});

const modules = fileURLToPath(new URL('.', import.meta.url));
const before = [snapshot(project), snapshot(modules)];
const decoy = 'decoy-key-must-not-appear';
process.env.TALONIC_API_KEY = decoy;
process.chdir('/');

const check = await call(project, { action: 'check' }, python);
const status = await call(project, { action: 'status' }, python);

// Exact envelopes leave no room for extra or leaked fields.
if (expected === 'BLOCKED') {
  assert.deepEqual(check, { ok: false, error: {
    code: 'BLOCKED',
    recovery: 'Run client.py directly in a trusted terminal for recovery details.'
  } });
} else {
  assert.deepEqual(check, { ok: true, result: { status: expected } });
  assert.deepEqual(status, { ok: true, result: { status: 'READY' } });
}
const action = createCheckAction(project, python)
assert.deepEqual(await action.handler({}), {proceed: expected === 'PASS', status: expected})
assert.deepEqual(await action.handler({root: '/'}), {proceed:false, status: 'invalid_arguments'})
const output = JSON.stringify([check, status]);
for (const secret of [project, python, decoy]) {
  assert.ok(!output.includes(secret), 'response disclosed a private value');
}
assert.deepEqual([snapshot(project), snapshot(modules)], before, 'files changed');
console.log(`ok: check ${expected}`);
