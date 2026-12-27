import { reconcile } from './reconcile.mjs'

const locate = process.argv.length === 4 && process.argv[2] === '--locate'
const folder = locate ? process.argv[3] : process.argv.length === 3 ? process.argv[2] : undefined
const result = reconcile(process.cwd(), folder, locate)
console.log(JSON.stringify(result))
process.exitCode = result.verdict === 'checks_passed' ? 0 : result.verdict === 'no_result' ? 1 : 2
