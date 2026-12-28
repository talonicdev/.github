// Usage: PYTHON=/abs/python3 node --test test_recheck.mjs
//    or: node test_recheck.mjs /abs/python3
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createCheckAction } from './action.mjs';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { isAbsolute, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { createExplainAction } from './explain-action.mjs';
import { call } from './adapter.mjs';

const LOCAL = fileURLToPath(new URL('./local.py', import.meta.url));
const python = process.env.PYTHON || process.argv[2];

const SOURCES = {
  ledger: { csv: 'ledger.csv', key: 'invoice_id' },
  payments: { csv: 'payments.csv', key: 'Reference' }
};
const BASELINE = {
  question: 'Does each amount agree?',
  config: {
    left: ['ledger', 'invoice_id', 'amount'],
    right: ['payments', 'Reference', 'Paid']
  }
};
const LEDGER = 'invoice_id,amount\nINV-1,100.00\nINV-2,250.50\nINV-3,-20.00\n';
const WRONG = 'Reference,Paid\nINV-2,240.50\nINV-1,110.00\nINV-3,-20\n';
const CORRECTED = 'Reference,Paid\nINV-2,250.50\nINV-1,100.00\nINV-3,-20\n';

// Compare without a diff, so a failure cannot print returned values.
const same = (actual, expected, label) =>
  assert.ok(isDeepStrictEqual(actual, expected), `${label}: unexpected response`);

test('explain follows a difference, a correction and a failed refresh', async t => {
  assert.ok(python && isAbsolute(python), 'supply an absolute Python path');
  const dir = realpathSync(mkdtempSync(join(tmpdir(), 'recheck-')));
  t.after(() => rmSync(dir, { recursive: true, force: true }));

  const project = join(dir, 'project');
  const file = name => join(dir, name);
  const put = (name, text) => writeFileSync(file(name), text, { mode: 0o600 });
  const local = (command, config) => {
    const run = spawnSync(python, ['-IB', LOCAL, command, project, file(config)], {
      cwd: '/',
      env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8' },
      stdio: 'ignore',
      timeout: 30_000
    });
    assert.ok(!run.error && run.signal === null, `${command} did not finish`);
    return run.status;
  };
  const explain = () => call(project, { action: 'explain' }, python);

  put('sources.json', JSON.stringify(SOURCES));
  put('baseline.json', JSON.stringify(BASELINE));
  put('ledger.csv', LEDGER);
  put('payments.csv', WRONG);

  assert.equal(local('refresh', 'sources.json'), 0, 'first refresh failed');
  // The exit status may report the difference, so require the saved recipe instead.
  local('baseline', 'baseline.json');
  assert.ok(existsSync(join(project, 'recipe.json')), 'baseline was not saved');
  same(await explain(), { ok: true, result: {
    status: 'DIFFERENT', current: 'DIFFERENT', changedSources: [], findings: 2, changes: 0
  } }, 'original batch');

  const tool = createExplainAction(project, python);
  same(await tool.handler({}), { proceed: false, status: 'DIFFERENT', current: 'DIFFERENT',
    changedSourceCount: 0, findings: 2, changes: 0 }, 'initial action');
  same(await tool.handler({ project: '/' }), { proceed: false, status: 'invalid_arguments' }, 'refuse input');
  put('payments.csv', CORRECTED);
  assert.equal(local('refresh', 'sources.json'), 0, 'corrected refresh failed');
  same(await explain(), { ok: true, result: {
    status: 'CHANGED', current: 'MATCH', changedSources: ['payments'], findings: 0, changes: 2
  } }, 'corrected batch');

  same(await tool.handler({}), { proceed: false, status: 'CHANGED', current: 'MATCH',
    changedSourceCount: 1, findings: 0, changes: 2 }, 'counts after correction');
  rmSync(file('payments.csv'));
  assert.notEqual(local('refresh', 'sources.json'), 0, 'refresh accepted a missing file');
  same(await tool.handler({}), { proceed: false, status: 'BLOCKED' }, 'blocked action');
  same(await explain(), { ok: false, error: {
    code: 'BLOCKED',
    recovery: 'Run client.py directly in a trusted terminal for recovery details.'
  } }, 'failed batch');
});

test('verified imports need a revision from the producer, never from tool arguments', async t => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), 'verified-')));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const project = join(dir, 'project');
  const sources = {};
  for (const [name, text] of [['ledger', LEDGER], ['payments', CORRECTED]]) {
    writeFileSync(join(dir, SOURCES[name].csv), text);
    sources[name] = { ...SOURCES[name], sha256: createHash('sha256').update(text).digest('hex') };
  }
  writeFileSync(join(dir, 'manifest.json'), JSON.stringify({ revision: 23, sources }));
  writeFileSync(join(dir, 'baseline.json'), JSON.stringify(BASELINE));
  const local = (command, config, ...args) =>
    spawnSync(python, ['-IB', LOCAL, command, project, join(dir, config), ...args],
              { stdio: 'ignore', timeout: 30_000 }).status;
  assert.equal(local('refresh-batch', 'manifest.json'), 0);
  assert.notEqual(local('baseline', 'baseline.json'), 0);
  assert.equal(local('baseline', 'baseline.json', '--revision', '23'), 0);
  for (const create of [createCheckAction, createExplainAction]) {
    const good = create(project, python, 23);
    assert.ok((await good.handler({})).proceed);
    assert.equal((await good.handler({ revision: 23 })).status, 'invalid_arguments');
    for (const revision of [undefined, 22, 24]) {
      const bad = await create(project, python, revision).handler({});
      assert.ok(!bad.proceed && bad.status === 'BLOCKED');
    }
    for (const revision of [0, -1, 23.1, '23', true, null, 2 ** 53]) {
      assert.equal((await create(project, python, revision).handler({})).status, 'invalid_revision');
    }
  }
});
