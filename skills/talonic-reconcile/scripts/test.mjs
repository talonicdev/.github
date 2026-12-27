import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdtempSync, writeFileSync, readFileSync, cpSync, rmSync, symlinkSync, mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = mkdtempSync(join(tmpdir(), 'talonic-test-'))
const here = fileURLToPath(new URL('.', import.meta.url))
const output = join(root, 'outputs')
const demo = join(here, 'demo')
let count = 0

function run(folder, verdict, reasons, mode = 'cli', records, previous) {
  writeFileSync(output, '')
  const action = mode === 'action'
  const args = action ? [] : mode === 'next' ? ['--next', folder] : records ? ['--locate', folder] : [folder]
  const result = spawnSync(process.execPath, [join(here, action ? '..' : '.', action ? 'action.mjs' : 'cli.mjs'), ...args], {
    cwd: root, encoding: 'utf8', timeout: 10000,
    env: { GITHUB_WORKSPACE: root, INPUT_FOLDER: folder, GITHUB_OUTPUT: output }
  })
  const code = verdict === 'checks_passed' ? 0 : action || verdict === 'no_result' ? 1 : 2
  // Compare exact output, including logs, to prevent accidental exposure of cells or paths.
  assert.equal(result.status, code, folder + ': expected ' + verdict)
  assert.equal(result.stderr, '')
  assert.equal(result.stdout, JSON.stringify({ verdict, reasons: reasons.split(','), records, previous }) + '\n')
  assert.equal(readFileSync(output, 'utf8'), action ? 'verdict=' + verdict + '\nreasons=' + reasons + '\n' : '')
  count++
}

function variant(folder, files) {
  cpSync(demo, join(root, folder), { recursive: true })
  for (const [file, edit] of Object.entries(files)) {
    const path = join(root, folder, file)
    writeFileSync(path, edit(readFileSync(path, 'utf8')))
  }
}

try {
  variant('ok', {})
  run('ok', 'checks_passed', 'none')
  run('ok', 'checks_passed', 'none', 'action')
  const replace = s => s.replace('J-20', 'SENSITIVE-99')
  variant('substitution', { 'left.csv': replace, 'right.csv': replace })
  run('substitution', 'review', 'roster')
  run('substitution', 'review', 'roster', 'action')
  const missing = s => s.replace(/^J-20,.*\n/m, '')
  variant('short', { 'left.csv': missing, 'right.csv': missing })
  run('short', 'review', 'count,roster')
  variant('duplicate', { 'right.csv': s => s.replace('J-20', 'J-19') })
  run('duplicate', 'review', 'roster,rows')
  variant('one cent', { 'right.csv': s => s.replace('14.00', '14.01') })
  run('one cent', 'review', 'rows')
  variant('missing amount', { 'left.csv': s => s.replace('14.00', '') })
  run('missing amount', 'review', 'rows')
  variant('currency', { 'right.csv': s => s.replace('EUR', 'USD') })
  run('currency', 'review', 'currency')
  variant('period', { 'roster.csv': s => s.replace('2026-03', '2025-03') })
  run('period', 'review', 'roster')
  variant('no source', { 'controls.json': s => s.replace('"March dispatch register"', 'null') })
  run('no source', 'incomplete', 'count')
  variant('same file', { 'left.csv': () => readFileSync(join(demo, 'right.csv')) })
  run('same file', 'review', 'independence')
  // Next week's run: the files of the last passed batch must not pass again.
  const hash = file => createHash('sha256').update(readFileSync(join(demo, file))).digest('hex')
  const last = { left: hash('left.csv'), right: hash('right.csv'), roster: hash('roster.csv') }
  run('ok', 'checks_passed', 'none', 'next', undefined, last)
  run('substitution', 'review', 'roster', 'next')
  run('no source', 'incomplete', 'count', 'next')
  run('not here', 'no_result', 'inputs', 'next')
  const after = previous => ({ 'controls.json': s => JSON.stringify({ ...JSON.parse(s), previous }) })
  variant('reused', after(last))
  run('reused', 'review', 'previous,roster')
  run('reused', 'review', 'previous,roster', 'action')
  run('reused', 'review', 'previous,roster', 'next')
  variant('same roster', after({ left: last.left, right: last.right }))
  run('same roster', 'review', 'previous')
  variant('fresh', after({ left: '0'.repeat(64), right: '1'.repeat(64), roster: '2'.repeat(64) }))
  run('fresh', 'checks_passed', 'none')
  variant('invalid', { 'controls.json': () => 'secret-input' })
  run('invalid', 'no_result', 'check', 'action')
  mkdirSync(join(root, 'empty'))
  run('empty', 'no_result', 'inputs')
  run('../private', 'no_result', 'inputs', 'action')
  run('', 'no_result', 'inputs', 'action')
  run(demo, 'no_result', 'inputs')
  symlinkSync(demo, join(root, 'link'), 'dir')
  run('link', 'no_result', 'inputs')
  run('substitution', 'review', 'roster', 'cli', { left: [4], right: [1], roster: [4] })
  run('one cent', 'review', 'rows', 'cli', { left: [4], right: [1], roster: [] })
  variant('job 18', { 'right.csv': s => s.replace('12.25', '12.26') })
  run('job 18', 'review', 'rows', 'cli', { left: [2], right: [3], roster: [] })
  run('short', 'review', 'count,roster', 'cli', { left: [], right: [], roster: [4] })
  run('currency', 'review', 'currency', 'cli', { left: [], right: [1], roster: [] })
  run('period', 'review', 'roster', 'cli', { left: [], right: [], roster: [1] })
  variant('blank id', { 'left.csv': s => s.replace('J-19', '') })
  run('blank id', 'review', 'roster,rows', 'cli', { left: [3], right: [2], roster: [3] })
  console.log(count + ' checks passed')
} finally {
  rmSync(root, { recursive: true, force: true })
}
