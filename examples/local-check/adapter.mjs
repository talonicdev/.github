import { spawn } from 'node:child_process';
import { stat } from 'node:fs/promises';
import { isAbsolute } from 'node:path';
import { fileURLToPath } from 'node:url';

const CLIENT = fileURLToPath(new URL('./client.py', import.meta.url));
const ACTIONS = new Map([
  ['status', ['READY']],
  ['check', ['PASS', 'DIFFERENT', 'CHANGED']],
  ['explain', ['PASS', 'DIFFERENT', 'CHANGED']]
]);
const CODE = /^[A-Za-z][A-Za-z_]{0,39}$/;
const MAX_OUT = 64 * 1024;
const MAX_TIMEOUT = 300_000;

const fail = (code, recovery) => ({ ok: false, error: { code, recovery } });
const isObj = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const hasKeys = (v, ...keys) => isObj(v) &&
  Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v, k));

function validResult(value, action) {
  if (action !== 'explain') {
    return hasKeys(value, 'status') && ACTIONS.get(action).includes(value.status);
  }
  if (!hasKeys(value, 'status', 'current', 'changedSources', 'findings', 'changes')) return false;
  const { status, current, changedSources, findings, changes } = value;
  const count = v => Number.isSafeInteger(v) && v >= 0;
  if (!ACTIONS.get(action).includes(status) || !count(findings) ||
      !(changes === null || count(changes)) ||
      current !== (findings === 0 ? 'MATCH' : 'DIFFERENT') ||
      !Array.isArray(changedSources) || changedSources.length > 40 ||
      new Set(changedSources).size !== changedSources.length ||
      !changedSources.every(name => typeof name === 'string' && name.trim())) return false;
  return status === 'CHANGED' ||
    (!changedSources.length && !changes && status === (findings ? 'DIFFERENT' : 'PASS'));
}

function parseEnvelope(buffer, exitCode, action) {
  let v;
  try {
    v = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(buffer));
  } catch {
    v = null;
  }
  if (exitCode === 0 && hasKeys(v, 'ok', 'result') && v.ok === true &&
      validResult(v.result, action)) return v;
  if (Number.isInteger(exitCode) && exitCode !== 0 &&
      hasKeys(v, 'ok', 'error') && v.ok === false &&
      hasKeys(v.error, 'code', 'recovery') &&
      typeof v.error.code === 'string' && CODE.test(v.error.code) &&
      typeof v.error.recovery === 'string' && v.error.recovery) {
    // Client recovery text may contain private data, so it is never forwarded.
    return fail(v.error.code, 'Run client.py directly in a trusted terminal for recovery details.');
  }
  return fail('invalid_response',
    'Check that client.py is present beside adapter.mjs and runs with the supplied Python 3.10+.');
}

/** Resolves to {ok:true,result} or {ok:false,error:{code,recovery}}. */
export async function call(project, request, python, options = {}) {
  let action;
  try {
    // Read a data property once; accessors have no descriptor value.
    if (hasKeys(request, 'action')) {
      action = Object.getOwnPropertyDescriptor(request, 'action').value;
    }
  } catch { /* hostile object: rejected below */ }
  if (!ACTIONS.has(action)) {
    return fail('invalid_request', 'Send one action, status, check or explain.');
  }
  const input = JSON.stringify({ action });
  let timeoutMs, revision;
  try {
    if (!isObj(options)) throw new TypeError();
    ({ timeoutMs = 10_000, revision } = options);
  } catch {
    return fail('invalid_options', 'Omit options or supply an object such as {timeoutMs: 10000}.');
  }
  if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > MAX_TIMEOUT) {
    return fail('invalid_timeout', `Use an integer timeoutMs from 1 to ${MAX_TIMEOUT}.`);
  }
  if (revision !== undefined && (!Number.isSafeInteger(revision) || revision < 1)) {
    return fail('invalid_revision', 'Supply a positive safe integer revision from the producer.');
  }
  if (typeof python !== 'string' || !isAbsolute(python)) {
    return fail('invalid_python', 'Supply the absolute path of a trusted Python 3.10+ executable.');
  }
  if (typeof project !== 'string' || !isAbsolute(project)) {
    return fail('invalid_project', 'Supply an absolute project path.');
  }
  try {
    if (!(await stat(project)).isDirectory()) {
      return fail('invalid_project', 'Supply a project path that is a directory.');
    }
  } catch {
    return fail('project_not_found', 'Check that the project directory exists and is accessible.');
  }

  return new Promise(resolve => {
    const spawnError = () => fail('spawn_failed', 'Check that the Python path exists and is executable.');
    let child;
    try {
      const argv = ['-IB', CLIENT, project];
      if (revision !== undefined) argv.push('--revision', String(revision));
      child = spawn(python, argv, {
        cwd: '/',
        env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8' },
        stdio: ['pipe', 'pipe', 'ignore'],
        shell: false,
        detached: true // own process group, so a timeout also stops descendants
      });
    } catch {
      resolve(spawnError());
      return;
    }

    const chunks = [];
    let size = 0;
    let done = false;
    const finish = value => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      resolve(value);
    };
    const abort = value => {
      if (done) return;
      if (child.pid) {
        try { process.kill(-child.pid, 'SIGKILL'); } catch { /* already gone */ }
      }
      child.stdin.destroy();
      child.stdout.destroy();
      finish(value);
    };
    const timer = setTimeout(() => abort(fail('timeout',
      'Retry with a larger timeoutMs; if it persists, run client.py directly to diagnose.')), timeoutMs);

    child.on('error', () => finish(spawnError()));
    if (!child.stdin || !child.stdout) { // e.g. EMFILE
      finish(spawnError());
      return;
    }
    child.stdin.on('error', () => {}); // child may exit before reading stdin
    child.stdout.on('error', () => abort(fail('io_error', 'Retry the request.')));
    child.stdout.on('data', chunk => {
      size += chunk.length;
      if (size > MAX_OUT) {
        abort(fail('output_too_large', `Reduce client.py output to at most ${MAX_OUT} bytes.`));
      } else {
        chunks.push(chunk);
      }
    });
    child.on('close', code => finish(parseEnvelope(Buffer.concat(chunks), code, action)));
    child.stdin.end(input);
  });
}
