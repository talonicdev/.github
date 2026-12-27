import { reconcile } from './reconcile.mjs'

const args = process.argv.slice(2)
const option = args.length === 2 && ['--locate', '--next'].includes(args[0]) ? args.shift() : undefined
const folder = args.length === 1 && !args[0].startsWith('-') ? args[0] : undefined
const result = reconcile(process.cwd(), folder, option)
console.log(JSON.stringify(result))
process.exitCode = result.verdict === 'checks_passed' ? 0 : result.verdict === 'no_result' ? 1 : 2
