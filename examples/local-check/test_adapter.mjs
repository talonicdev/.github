import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import cp from 'node:child_process';
import { EventEmitter } from 'node:events';
import { syncBuiltinESMExports } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { call } from './adapter.mjs';

// Fake interpreters test the adapter alone; the real client.py is covered centrally.
const root = mkdtempSync(join(tmpdir(), 'adapter-'));
const project = join(root, 'project with space');
mkdirSync(project);
after(() => rmSync(root, { recursive: true, force: true }));

let count = 0;
const fake = body => {
  const path = join(root, `fake${count++}`);
  writeFileSync(path, `#!/bin/sh\n${body}\n`, { mode: 0o755 });
  return path;
};
const print = value => `printf '%s' '${JSON.stringify(value)}'`;
const status = { action: 'status' };
const good = { ok: true, result: { status: 'READY' } };
const bad = { ok: false, error: { code: 'not_initialized', recovery: 'failed at /private/secret' } };
const codeOf = async promise => {
  const value = await promise;
  assert.equal(value.ok, false);
  assert.ok(value.error.recovery);
  return value.error.code;
};

test('passes exact arguments and stdin with a scrubbed environment', async () => {
  const python = fake([
    'input=$(cat)',
    '[ $# -eq 3 ] && [ "$1" = "-IB" ] || exit 9',
    'case "$2" in /*/client.py) ;; *) exit 9 ;; esac',
    `[ "$3" = '${project}' ] || exit 9`,
    `[ "$input" = '${JSON.stringify(status)}' ] || exit 9`,
    '[ -z "$TALONIC_API_KEY" ] && [ -z "$HOME" ] || exit 9',
    print(good)
  ].join('\n'));
  const old = process.env.TALONIC_API_KEY;
  process.env.TALONIC_API_KEY = 'decoy';
  try {
    assert.deepEqual(await call(project, status, python), good);
  } finally {
    if (old === undefined) delete process.env.TALONIC_API_KEY;
    else process.env.TALONIC_API_KEY = old;
  }
  assert.deepEqual(readdirSync(project), []);
});

test('accepts each documented check result', async () => {
  for (const value of ['PASS', 'DIFFERENT', 'CHANGED']) {
    const expected = { ok: true, result: { status: value } };
    assert.deepEqual(await call(project, { action: 'check' }, fake(print(expected))), expected);
  }
  for (const result of [null, { status: 'READY' }]) {
    const python = fake(print({ ok: true, result }));
    assert.equal(await codeOf(call(project, { action: 'check' }, python)), 'invalid_response');
  }
});

test('rejects accessors and null options without throwing', async () => {
  const python = fake(print(good));
  let reads = 0;
  const request = { get action() { reads++; return 'status'; } };
  assert.equal(await codeOf(call(project, request, python)), 'invalid_request');
  assert.equal(reads, 0);
  assert.equal(await codeOf(call(project, status, python, null)), 'invalid_options');
});

test('resolves when spawn returns no pipes', async () => {
  const original = cp.spawn;
  cp.spawn = () => {
    const child = new EventEmitter();
    process.nextTick(() => child.emit('error', new Error('EMFILE')));
    return child;
  };
  syncBuiltinESMExports();
  try {
    assert.equal(await codeOf(call(project, status, '/fake/python')), 'spawn_failed');
  } finally {
    cp.spawn = original;
    syncBuiltinESMExports();
  }
});

test('keeps the client error code but not its recovery text', async () => {
  const python = fake(`${print(bad)}\nexit 1`);
  const value = await call(project, { action: 'check' }, python);
  assert.equal(value.ok, false);
  assert.equal(value.error.code, 'not_initialized');
  assert.ok(value.error.recovery);
  assert.ok(!JSON.stringify(value).includes('secret'));
});

test('rejects bad input before spawning or writing', async () => {
  const marker = join(root, 'spawned');
  const python = fake(`: > '${marker}'`);
  for (const request of [null, [], {}, { action: 'delete' }, { action: 'status', extra: 1 }]) {
    assert.equal(await codeOf(call(project, request, python)), 'invalid_request');
  }
  const missing = join(root, 'missing');
  assert.equal(await codeOf(call(missing, status, python)), 'project_not_found');
  assert.equal(await codeOf(call('relative', status, python)), 'invalid_project');
  assert.equal(await codeOf(call(project, status, 'python3')), 'invalid_python');
  assert.equal(await codeOf(call(project, status, python, { timeoutMs: 0 })), 'invalid_timeout');
  assert.equal(existsSync(missing), false);
  assert.equal(existsSync(marker), false);
});

test('rejects malformed envelopes and exit code mismatches', async () => {
  const bodies = [
    'printf nope',
    'exit 2',
    `${print(good)}\nexit 1`,
    print(bad),
    print({ ok: true }),
    ...[null, '', [], {}, { status: 'PASS' }, { status: 'READY', extra: 1 }]
      .map(result => print({ ok: true, result })),
    `${print({ ok: false, error: { code: '/private/x', recovery: 'r' } })}\nexit 1`,
    print({ ...good, extra: 1 }),
    `${print({ ok: false, error: { code: 'x' } })}\nexit 1`
  ];
  for (const body of bodies) {
    assert.equal(await codeOf(call(project, status, fake(body))), 'invalid_response', body);
  }
});

test('bounds output and time, and reports a missing executable', async () => {
  assert.equal(await codeOf(call(project, status, fake('head -c 70000 /dev/zero'))), 'output_too_large');
  const start = Date.now();
  assert.equal(await codeOf(call(project, status, fake('sleep 30 & wait'), { timeoutMs: 200 })), 'timeout');
  assert.ok(Date.now() - start < 5000);
  assert.equal(await codeOf(call(project, status, join(root, 'no-python'))), 'spawn_failed');
});
