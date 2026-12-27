import { reconcile } from './reconcile.mjs'

const result = reconcile(process.cwd(), process.argv.length === 3 ? process.argv[2] : undefined)
console.log(JSON.stringify(result))
process.exitCode = result.verdict === 'checks_passed' ? 0 : result.verdict === 'no_result' ? 1 : 2
