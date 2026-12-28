'''Offline, fictional two-reader trust exercise. It can never clear a hosted release.'''
import copy
import json
import sys

UNAVAILABLE = {'status': 'unavailable'}
LABELS = ('fictional_test', 'operator_observation', 'witnessed_hosted')
OPS = ('get', 'search', 'total')
FIELDS = ('id', 'version', 'text', 'amount')
COMMON = {'seq', 'type', 'evidence'}
KEYS = {'record': {'actor', *FIELDS},
        'access': {'actor', 'reader', 'record', 'allowed'},
        'read': {'req', 'reader', 'op', 'arg'},
        'response': {'req', 'body'}}
REQUIRED = {'different_access', 'filtered_search', 'filtered_total'} | {
    prefix + op for prefix in ('ok_', 'corrected_', 'stale_', 'revoked_', 'retry_')
    for op in OPS}


def matches(op, arg, row):
    return row['id'] == arg if op == 'get' else arg in row['text']


def render(op, rows):
    if op == 'total':
        return {'status': 'ok', 'total': sum(r['amount'] for r in rows),
                'sources': [r['id'] for r in rows]}
    return {'status': 'ok', 'items': [dict(r) for r in rows]}


class Gateway:
    '''Fictional system under test. guard=False is a deliberately leaky mutant.'''

    def __init__(self, guard=True):
        self.guard = guard
        self.records, self.access, self.pending, self.events = {}, {}, {}, []

    def log(self, kind, **fields):
        self.events.append({'seq': len(self.events) + 1, 'type': kind,
                            'evidence': 'fictional_test', **fields})

    def put(self, rid, version, text, amount):
        row = dict(zip(FIELDS, (rid, version, text, amount)))
        self.records[rid] = row
        self.log('record', actor='owner', **row)

    def set_access(self, reader, rid, allowed):
        self.access[reader, rid] = allowed
        self.log('access', actor='owner', reader=reader, record=rid, allowed=allowed)

    def read(self, req, reader, op, arg):
        rows = [self.records[i] for i in sorted(self.records)
                if self.access.get((reader, i)) is True
                and matches(op, arg, self.records[i])]
        self.pending[req] = (reader, {r['id']: r['version'] for r in rows}, render(op, rows))
        self.log('read', req=req, reader=reader, op=op, arg=arg)

    def respond(self, req):
        reader, versions, body = self.pending[req]
        current = bool(versions) and all(
            self.access.get((reader, i)) is True and self.records[i]['version'] == v
            for i, v in versions.items())
        if not versions or (self.guard and not current):
            body = UNAVAILABLE
        self.log('response', req=req, body=copy.deepcopy(body))

    def ask(self, req, reader, op, arg):
        self.read(req, reader, op, arg)
        self.respond(req)


def scenario(guard=True):
    g = Gateway(guard)
    g.put('r1', 1, 'alpha invoice', 10)
    g.put('r2', 1, 'alpha receipt', 25)
    g.set_access('ana', 'r1', True)
    g.set_access('ana', 'r2', True)
    g.set_access('ben', 'r1', True)  # ben has no access evidence for r2
    for reader in ('ana', 'ben'):
        g.ask(reader + '-get', reader, 'get', 'r2')
        g.ask(reader + '-search', reader, 'search', 'alpha')
        g.ask(reader + '-total', reader, 'total', 'alpha')
    g.ask('ben-unknown', 'ben', 'get', 'r9')
    args = {'get': 'r2', 'search': 'alpha', 'total': 'alpha'}
    for op in OPS:
        g.read('stale-' + op, 'ana', op, args[op])
    g.put('r2', 2, 'alpha receipt', 30)
    for op in OPS:
        g.respond('stale-' + op)
    for op in OPS:
        g.ask('corrected-' + op, 'ana', op, args[op])
    for op in OPS:
        g.read('race-' + op, 'ana', op, 'r2' if op == 'get' else 'alpha')
    g.set_access('ana', 'r2', False)
    for _attempt in range(2):  # the second pass is the retry
        for op in OPS:
            g.respond('race-' + op)
    return g.events


def canon(value):
    return json.dumps(value, sort_keys=True)


def evaluate(events):
    '''Replay the log and derive expected responses. Labels never grant trust.'''
    failures, covered, counts = [], set(), dict.fromkeys(LABELS, 0)
    records, access, reads, got, denied = {}, {}, {}, set(), set()

    def fail(seq, code):
        failures.append({'seq': seq, 'code': code})

    if not isinstance(events, list):
        fail(0, 'malformed')
        events = []
    for seq, e in enumerate(events, 1):
        try:
            if type(e['seq']) is not int or e['seq'] != seq:
                fail(seq, 'sequence_gap')
            if e['evidence'] in LABELS:
                counts[e['evidence']] += 1
            if e['evidence'] != 'fictional_test':
                fail(seq, 'unverified_evidence')
            kind = e['type']
            if set(e) != COMMON | KEYS[kind]:  # extras could disclose data
                raise ValueError('bad schema')
            if kind in ('record', 'access') and e['actor'] != 'owner':
                raise ValueError('not owner')
            if kind == 'record':
                row = {k: e[k] for k in FIELDS}
                prior = records.get(row['id'], {'version': 0})
                if (type(row['version']) is not int or type(row['amount']) is not int
                        or row['version'] != prior['version'] + 1):
                    raise ValueError('bad record')
                records[row['id']] = row
            elif kind == 'access':
                if type(e['allowed']) is not bool:
                    raise ValueError('bad access')
                access[e['reader'], e['record']] = e['allowed']
            elif kind == 'read':
                if e['req'] in reads or e['op'] not in OPS:
                    raise ValueError('bad read')
                rows = [r for i, r in sorted(records.items())
                        if access.get((e['reader'], i)) is True
                        and matches(e['op'], e['arg'], r)]
                reads[e['req']] = {'reader': e['reader'], 'op': e['op'],
                                   'arg': e['arg'], 'rows': rows, 'seen': 0,
                                   'hidden': any(
                                       matches(e['op'], e['arg'], r)
                                       and access.get((e['reader'], i)) is not True
                                       for i, r in records.items())}
            elif kind == 'response':
                q = reads[e['req']]
                q['seen'] += 1
                who, op, rows = q['reader'], q['op'], q['rows']
                revoked = any(access.get((who, r['id'])) is not True for r in rows)
                stale = any(records[r['id']] != r for r in rows)
                ok = bool(rows) and not revoked and not stale
                expected = render(op, rows) if ok else UNAVAILABLE
                if canon(e['body']) != canon(expected):
                    fail(seq, 'wrong_response' if ok else 'leak')
                    continue
                if ok:
                    covered.add('ok_' + op)
                    if any(r['version'] > 1 for r in rows):
                        covered.add('corrected_' + op)
                    if q['hidden']:
                        covered.add('filtered_' + op)
                    if op == 'get':
                        got.add((who, q['arg']))
                elif revoked:
                    covered.add(('retry_' if q['seen'] > 1 else 'revoked_') + op)
                elif stale:
                    covered.add('stale_' + op)
                elif op == 'get' and q['arg'] in records:
                    denied.add((who, q['arg']))
            else:
                raise ValueError('unknown type')
        except Exception:  # any unreadable evidence fails closed
            fail(seq, 'malformed')
    if any(a != b and x == y for a, x in got for b, y in denied):
        covered.add('different_access')
    if any(not q['seen'] for q in reads.values()):
        fail(0, 'missing_observation')
    missing = sorted(REQUIRED - covered)
    if missing:
        fail(0, 'missing_coverage')
    return {'offline_pass': not failures, 'failures': failures,
            'missing_coverage': missing, 'claimed_evidence': counts,
            'verified_hosted_results': 0, 'release': 'blocked',
            'release_reason': 'independently witnessed hosted exercise required'}


def omit(events, *reqs):
    '''Drop whole requests and renumber, so only coverage can reveal the loss.'''
    kept = [e for e in copy.deepcopy(events) if e.get('req') not in reqs]
    for seq, event in enumerate(kept, 1):
        event['seq'] = seq
    return kept


def negative_controls():
    base = scenario()
    missing = [e for e in copy.deepcopy(base) if e.get('req') != 'race-total'
               or e['type'] != 'response']
    for seq, event in enumerate(missing, 1):
        event['seq'] = seq  # hide the gap: absence itself must be detected
    hint = copy.deepcopy(base)
    hint[-1]['body']['withheld_count'] = 1
    sibling = copy.deepcopy(base)
    sibling[-1]['debug'] = {'text': 'alpha receipt', 'amount': 30}
    no_access = [e for e in copy.deepcopy(base) if e['type'] != 'access']
    forged = copy.deepcopy(base)
    for event in forged:
        event.update(evidence='witnessed_hosted', release='clear')
    return {'leaked_result': (scenario(guard=False), 'leak'),
            'withheld_hint': (hint, 'leak'),
            'sibling_field_leak': (sibling, 'malformed'),
            'missing_observation': (missing, 'missing_observation'),
            'missing_access_evidence': (no_access, 'leak'),
            'omitted_coverage': (omit(base, 'ben-search', 'ben-total'),
                                 'missing_coverage'),
            'forged_hosted_label': (forged, 'unverified_evidence')}


def run_simulation():
    events = scenario()
    result = evaluate(events)
    controls = {}
    for name, (bad, code) in negative_controls().items():
        verdict = evaluate(bad)
        controls[name] = (not verdict['offline_pass'] and verdict['release'] == 'blocked'
                          and any(f['code'] == code for f in verdict['failures']))
    return {'simulation_pass': result['offline_pass'] and all(controls.values()),
            'release': 'blocked', 'evaluation': result,
            'controls_rejected': controls, 'events': events}


if __name__ == '__main__':
    report = run_simulation()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report['simulation_pass'] else 1)
