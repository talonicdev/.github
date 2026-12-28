// Run one fictional recipe with the local CLI only. Never fetch a missing package.
import { spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { isDeepStrictEqual } from 'node:util'

const root = new URL('./', import.meta.url)
const read = path => JSON.parse(readFileSync(new URL(path, root), 'utf8'))
const pkg = './node_modules/@talonic/mcp/'
const task = process.argv[2]

function run() {
  if (process.argv.length !== 3 || !['jobs', 'approvals'].includes(task)) {
    throw Error('Choose jobs or approvals')
  }
  const installed = read(pkg + 'package.json')
  if (installed.name !== '@talonic/mcp' || installed.version !== '0.1.181') {
    throw Error('Expected the pinned local CLI')
  }
  const path = 'checks/' + task + '/recipe.json'
  const recipe = read(path)
  // Checking IDs alone would miss differences in the two amount columns.
  const expected = {
    version: 1, mode: 'sample',
    left: { table_id: 'Maintenance/jobs', key: 'IssueId' },
    right: { table_id: 'Maintenance/issues', key: 'IssueId' },
  }
  if (task === 'approvals') {
    expected.scenario = 'approvals'
    expected.left.amount = 'InvoiceAmountNet'
    expected.right.key = 'MaintenanceRef'
    expected.right.amount = 'ApprovedNet'
  }
  if (!isDeepStrictEqual(recipe, expected)) throw Error('Restore the original recipe')
  const started = Date.now()
  const result = spawnSync(process.execPath, [pkg + 'dist/server.js', '--check', path], {
    cwd: root,
    encoding: 'utf8',
    env: process.platform === 'win32' ? { SystemRoot: process.env.SystemRoot } : {},
    stdio: ['ignore', 'pipe', 'ignore'],
    timeout: 30000,
  })
  if (result.error || ![0, 2].includes(result.status)) throw Error('Failed check')
  const report = JSON.parse(result.stdout)
  const expectedExit = { matched: 0, review: 2, empty: 2 }[report.status]
  const checked = Date.parse(report.checked_at)
  if (report.synthetic !== true || expectedExit !== result.status ||
      !isDeepStrictEqual(report.recipe, expected) || !Array.isArray(report.evidence) ||
      !Number.isFinite(checked) || checked < started || checked > Date.now()) {
    throw Error('Unexpected report')
  }
  // These two fixed samples each have 32 one-to-one pairs.
  if (report.status !== 'empty' && (
    report.evidence.length !== 32 ||
    report.comparison?.complete_one_to_one !== true ||
    report.comparison.basis !== (task === 'jobs' ? 'key_only' : 'key_and_amount') ||
    report.evidence.some(row => task === 'approvals' && (
      !Array.isArray(row.amounts) || row.amounts.length !== 2 ||
      row.amounts.some(value => typeof value !== 'string' || !value.trim())
    )) ||
    (report.status === 'matched' && report.evidence.some(row => row.state !== 'matched'))
  )) throw Error('Incomplete sample comparison')
  console.log(JSON.stringify(report))
  return result.status
}

try {
  process.exitCode = run()
} catch {
  console.error('Check unavailable. Check the task, local @talonic/mcp@0.1.181 installation and sample recipe. Discard earlier results.')
  process.exitCode = 1
}
