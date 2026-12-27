import { appendFileSync } from 'node:fs'
import { reconcile } from './scripts/reconcile.mjs'

// The runner supplies INPUT_FOLDER directly. Never interpolate input into a shell.
const result = reconcile(process.env.GITHUB_WORKSPACE, process.env.INPUT_FOLDER)
try {
  appendFileSync(process.env.GITHUB_OUTPUT, 'verdict=' + result.verdict + '\nreasons=' + result.reasons.join(',') + '\n')
  console.log(JSON.stringify(result))
  if (result.verdict !== 'checks_passed') process.exitCode = 1
} catch {
  console.error('Could not write the step outputs.')
  process.exitCode = 1
}
