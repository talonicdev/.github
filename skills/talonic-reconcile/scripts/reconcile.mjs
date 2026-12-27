// The separately licensed checker emits evidence. Keep that evidence inside this process tree.
import { createHash } from 'node:crypto'
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { isAbsolute, join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { spawnSync } from 'node:child_process'

const engine = fileURLToPath(new URL('./vendor/check.mjs', import.meta.url))
const digest = 'fd50fdaf060673eb521f46e3331ec5fd21bf5ec34c96088fde41d8e01ab0f665'
const none = reason => ({ verdict: 'no_result', reasons: [reason] })

function inputs(workspace, folder) {
  if (!workspace || !isAbsolute(workspace) || !folder || typeof folder !== 'string') throw Error()
  const root = realpathSync(workspace)
  let dir = root
  if (folder !== '.') {
    for (const part of folder.split('/')) {
      if (!/^[A-Za-z0-9._ -]+$/.test(part) || !part.trim() || part.endsWith('.') || part.endsWith(' ')) throw Error()
      dir = join(dir, part)
      if (!lstatSync(dir).isDirectory()) throw Error()
    }
  }
  return ['left.csv', 'right.csv', 'controls.json', 'roster.csv'].map(name => {
    const path = join(dir, name)
    const stat = lstatSync(path)
    const rel = relative(root, realpathSync(path))
    if (isAbsolute(rel) || rel.split(sep).includes('..') || !stat.isFile() || stat.nlink !== 1) throw Error()
    return path
  })
}

function category(code) {
  if (code === 'identical_files') return 'independence'
  if (code === 'row_exceptions') return 'rows'
  if (code === 'countSource') return 'count'
  if (code.startsWith('roster.')) return 'roster'
  if (/^(left|right)\.(count|currency|period)$/.test(code)) return code.split('.')[1]
  if (/^(left|right)\.(unchanged|previous_other_side)$/.test(code)) return 'previous'
  return 'other'
}

// Only the explicit local CLI option may disclose record positions. Never return cell values.
function positions(result) {
  const index = { left: new Set(), right: new Set(), roster: new Set() }
  function mark(side, value) {
    const n = Number(value)
    if (!Object.hasOwn(index, side) || !Number.isSafeInteger(n) || n < 1 || n > 2000) throw Error()
    index[side].add(n)
  }
  for (const row of result.comparison.evidence) {
    if (row.state === 'matched') continue
    if (row.state === 'missing_key') mark(row.side, row.row_id)
    else for (const side of ['left', 'right']) for (const id of row[side]) mark(side, id)
  }
  for (const side of ['left', 'right']) {
    for (const row of result.roster[side].exceptions) {
      if (row.state === 'missing_key') mark(row.file, row.record)
      else {
        for (const id of row.roster_records) mark('roster', id)
        for (const id of row.export_records) mark(side, id)
      }
    }
    for (const field of ['period', 'currency']) {
      for (const row of result.files[side][field].exceptions ?? []) mark(side, row.record)
    }
  }
  for (const row of result.roster.source.period.exceptions ?? []) mark('roster', row.record)
  return Object.fromEntries(Object.entries(index).map(([name, ids]) => [name, [...ids].sort((a, b) => a - b)]))
}

export function reconcile(workspace, folder, option) {
  let files
  try { files = inputs(workspace, folder) } catch { return none('inputs') }
  try {
    if (createHash('sha256').update(readFileSync(engine)).digest('hex') !== digest) return none('engine')
    const child = spawnSync(process.execPath, [engine, ...files], {
      env: {}, encoding: 'utf8', maxBuffer: 16 * 1024 * 1024, timeout: 30000, windowsHide: true
    })
    if (child.error || child.signal || ![0, 2].includes(child.status)) return none('check')
    const result = JSON.parse(child.stdout)
    const issues = [...result.review, ...result.unchecked]
    if (child.status === 0 && result.status === 'checks_passed' && issues.length === 0 &&
        result.roster.status === 'compared' && result.comparison.ids_and_amounts === 'matched' &&
        result.sameBytes === false && result.controls.count > 0) {
      const response = { verdict: 'checks_passed', reasons: ['none'] }
      if (option === '--next') {
        // Use the bytes checked by the engine. A second read could capture a later export.
        const previous = {
          left: result.files.left.sha256,
          right: result.files.right.sha256,
          roster: result.roster.source.sha256
        }
        if (!Object.values(previous).every(x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x))) return none('contract')
        response.previous = previous
      }
      return response
    }
    if (child.status === 2 && issues.length && ['review', 'incomplete'].includes(result.status)) {
      const response = { verdict: result.status, reasons: [...new Set(issues.map(category))].sort() }
      if (option === '--locate') response.records = positions(result)
      return response
    }
    return none('contract')
  } catch {
    return none('check')
  }
}
