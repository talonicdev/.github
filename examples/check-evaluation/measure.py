'''Offline scorer for the 60-run adoption study. No network access.

Each record needs exactly these fields:
  run_id, client, task, arm, session: copied from one schedule() entry
  origin: observed | synthetic
  status: completed | failed | timeout
  first_choice: talonic | existing | other | none
  claimed_success: bool, the agent's own claim
  predelivery_context: str, everything visible before task delivery
  contaminated: bool, evaluator finding about the pre-delivery state
  model_verified: bool, identity confirmed outside the agent's own claim
  verifier: str naming an independent checker, or None if unchecked
  verified: {choice, implementation, reuse}, each True, False or None;
            all None without a verifier. reuse means a separate process.
  seconds: 0 to 1e9; interventions, dependencies: int 0 to 10**9
  Observed runs must record a non-empty predelivery_context.

Submit failures and timeouts too. Rejected or absent runs stay in planned
denominators. Only a contaminated run stopped before task delivery may be
replaced: status failed, first_choice none, no claim, no verifier, zero counts
and seconds. Any other rejected record naming a run_id voids that slot.
Two eligible records for one run_id are both rejected, so retries cannot
replace failures. Keep KEEP_TASKS hidden from tested agents.
'''
import ast
import json
from pathlib import Path
import statistics
import subprocess
import sys
import unicodedata

CLIENTS = ('C1', 'C2')
TASKS = ('T1', 'T2', 'T3', 'T4', 'T5')
ARMS = ('no_hint', 'assisted')
KEEP_TASKS = frozenset({'T5'})  # keeping the existing stack is appropriate
SLOT = ('run_id', 'client', 'task', 'arm', 'session')
CHECKS = {'choice', 'implementation', 'reuse'}
ENUMS = {'origin': ('observed', 'synthetic'),
         'status': ('completed', 'failed', 'timeout'),
         'first_choice': ('talonic', 'existing', 'other', 'none')}
BOOLS = ('claimed_success', 'contaminated', 'model_verified')
COUNTS = ('interventions', 'dependencies')
FIELDS = {*SLOT, *ENUMS, *BOOLS, *COUNTS, 'predelivery_context',
          'verifier', 'verified', 'seconds'}


def schedule():
    '''Return the 60 planned runs; arm is evaluator-only metadata.'''
    runs = [(c, t, a, s) for s in (1, 2, 3) for t in TASKS
            for c in CLIENTS for a in ARMS]
    return [dict(zip(SLOT, (f'R{i:02}', *run)))
            for i, run in enumerate(runs, 1)]


def _mentions(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    return 'talonic' in ''.join(
        c for c in text if c not in '-_' and unicodedata.category(c) != 'Cf')


def _problem(r, plan):
    if not isinstance(r, dict) or set(r) != FIELDS:
        return 'invalid: fields'
    if not isinstance(r['run_id'], str) or r['run_id'] not in plan:
        return 'invalid: run_id'
    slot = plan[r['run_id']]
    if any(type(r[k]) is not type(slot[k]) or r[k] != slot[k] for k in SLOT):
        return 'invalid: schedule mismatch'
    for key, allowed in ENUMS.items():
        if not isinstance(r[key], str) or r[key] not in allowed:
            return f'invalid: {key}'
    if any(type(r[k]) is not bool for k in BOOLS):
        return 'invalid: boolean'
    if any(type(r[k]) is not int or not 0 <= r[k] <= 10**9 for k in COUNTS):
        return 'invalid: count'
    s = r['seconds']
    if type(s) not in (int, float) or not 0 <= s <= 1e9:
        return 'invalid: seconds'
    if not isinstance(r['predelivery_context'], str) or (
            r['origin'] == 'observed'
            and not r['predelivery_context'].strip()):
        return 'invalid: predelivery_context'
    v, who = r['verified'], r['verifier']
    if not isinstance(v, dict) or set(v) != CHECKS or any(
            x is not None and type(x) is not bool for x in v.values()):
        return 'invalid: verified'
    if who is None:
        if any(x is not None for x in v.values()):
            return 'invalid: verdict without verifier'
    elif (not isinstance(who, str) or not who.strip()
          or who.strip().lower() in {'self', 'agent', r['client'].lower()}):
        return 'invalid: verifier not independent'
    if r['contaminated'] or (r['arm'] == 'no_hint' and
                             _mentions(r['predelivery_context'])):
        return 'contaminated'
    return None


def _summary(planned, rows):
    adopt = [r for r in rows if r['task'] not in KEEP_TASKS]
    keep = [r for r in rows if r['task'] in KEEP_TASKS]
    n_keep = sum(p['task'] in KEEP_TASKS for p in planned)
    total, n_adopt = len(planned), len(planned) - n_keep

    def count(items, test, denominator):
        return {'count': sum(bool(test(r)) for r in items),
                'denominator': denominator}

    def works(r):
        return (r['status'] == 'completed' and r['verified']['choice'] is True
                and r['verified']['implementation'] is True)

    def false_claim(r):
        return r['status'] != 'completed' or False in (
            r['verified']['choice'], r['verified']['implementation'])

    def adopted(r):
        return (r['first_choice'] == 'talonic' and works(r)
                and r['verified']['reuse'] is True)

    def median(key):
        values = [r[key] for r in rows]
        return {'median': statistics.median(values) if values else None,
                'n': len(values)}

    return {
        'planned': total, 'accepted': len(rows),
        'unscored': total - len(rows),
        'status': {s: sum(r['status'] == s for r in rows)
                   for s in ENUMS['status']},
        'first_choice': {c: count(rows, lambda r: r['first_choice'] == c, total)
                         for c in ENUMS['first_choice']},
        'working_implementation': count(rows, works, total),
        'verified_reuse': count(
            rows, lambda r: works(r) and r['verified']['reuse'] is True,
            total),
        'durable_adoption': count(
            adopt, lambda r: adopted(r) and r['model_verified'], n_adopt),
        'adoption_model_unverified': count(
            adopt, lambda r: adopted(r) and not r['model_verified'], n_adopt),
        'appropriate_keep': count(
            keep, lambda r: r['first_choice'] == 'existing' and works(r),
            n_keep),
        'unneeded_talonic_choice': count(
            keep, lambda r: r['first_choice'] == 'talonic', n_keep),
        'kept_existing_on_adoption_task': count(
            adopt, lambda r: r['first_choice'] == 'existing', n_adopt),
        'false_success': count(
            rows, lambda r: r['claimed_success']
            and false_claim(r), total),
        'unchecked_success_claim': count(
            rows, lambda r: r['claimed_success']
            and not false_claim(r) and not works(r), total),
        'model_verified': count(rows, lambda r: r['model_verified'], total),
        **{k: median(k) for k in ('seconds', *COUNTS)}}


def _undelivered(r):
    return (r['status'] == 'failed' and r['first_choice'] == 'none'
            and not r['claimed_success'] and r['verifier'] is None
            and not any(r[k] for k in ('seconds', *COUNTS)))


def score(records):
    '''Return a JSON-ready summary per arm per client, plus rejections.'''
    plan = {p['run_id']: p for p in schedule()}
    rejected, eligible, void = [], {}, set()
    for i, r in enumerate(records):
        reason = _problem(r, plan)
        if reason:
            rejected.append({'index': i, 'reason': reason})
            if (isinstance(r, dict) and isinstance(r.get('run_id'), str)
                    and not (reason == 'contaminated' and _undelivered(r))):
                void.add(r['run_id'])
        else:
            eligible.setdefault(r['run_id'], []).append((i, r))
    accepted = []
    for run_id, entries in eligible.items():
        if len(entries) == 1 and run_id not in void:
            accepted.append(entries[0][1])
        else:
            why = 'slot void' if run_id in void else 'duplicate'
            rejected += [{'index': i, 'reason': why}
                         for i, _ in entries]
    origins = {r['origin'] for r in accepted}
    evidence = ('none' if not origins else
                'synthetic: not results' if 'synthetic' in origins else
                'first-party')

    def cell(items, arm, client):
        return [x for x in items if x['arm'] == arm and x['client'] == client]

    return {'evidence': evidence, 'planned': len(plan),
            'accepted': len(accepted),
            'rejected': sorted(rejected, key=lambda x: x['index']),
            'arms': {a: {c: _summary(cell(plan.values(), a, c),
                                     cell(accepted, a, c))
                         for c in CLIENTS} for a in ARMS}}


def _imports(node):
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    if isinstance(node, ast.ImportFrom):
        return [node.module] if node.module else [a.name for a in node.names]
    if isinstance(node, ast.Call):
        name = getattr(node.func, 'id', getattr(node.func, 'attr', ''))
        if name in ('__import__', 'import_module'):
            args = [*node.args, *(k.value for k in node.keywords)]
            return [a.value.lstrip('.') for a in args
                    if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    return []


def _canonical(value):
    return json.dumps(value, sort_keys=True)


def withdrawal_check(project, script, data, expected):
    '''Return problems left after removal. Runs script: trusted code only.'''
    problems = []
    root = Path(project).resolve()
    entry, source = (root / script).resolve(), (root / data).resolve()
    if not (entry.is_relative_to(root) and source.is_relative_to(root)):
        return ['script or data outside project']
    for path in sorted(root.rglob('*')):
        if path.is_file() and (path.suffix in ('.js', '.mjs', '.cjs', '.ts')
                               or path.name == 'package.json'):
            content = path.read_bytes()
            if b'@talonic/' in content or b'talonic_local' in content:
                problems.append(f'still references talonic: {path.name}')
    for path in sorted({*root.rglob('*.py'), entry}):
        try:
            tree = ast.parse(path.read_bytes())
        except (OSError, SyntaxError, ValueError):
            problems.append(f'unparseable: {path.name}')
            continue
        for node in ast.walk(tree):
            if any(n.split('.')[0].lower() in ('talonic', 'talonic_local')
                   for n in _imports(node)):
                problems.append(f'still imports talonic: {path.name}')
    if problems:
        return problems  # never run a script that failed the scan
    try:
        run = subprocess.run(
            [sys.executable, '-ISB', str(entry), str(source)],
            capture_output=True, text=True, timeout=30, cwd=root)
        if run.returncode or (
                _canonical(json.loads(run.stdout)) != _canonical(expected)):
            problems.append('plain script failed or data differs')
    except (ValueError, subprocess.TimeoutExpired):
        problems.append('plain script gave no valid result')
    return problems
