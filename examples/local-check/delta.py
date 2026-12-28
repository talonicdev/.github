'''Locate changed records between two private digest indexes.

Pure functions: no IO, and no raw IDs or values in output or errors. Digests of
predictable rows can be guessed, so store an index only in a private file.
'''
import hashlib
import json
import re
from bisect import bisect_left

MAX_ROWS = 100_000
MAX_LIMIT = 1000
KINDS = ('modified', 'removed', 'added', 'moved')
_DIGEST = re.compile('[0-9a-f]{32}')


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(data.encode('ascii')).hexdigest()[:32]


def _pair(row, field):
    if not isinstance(row, dict) or not all(isinstance(k, str) for k in row):
        raise ValueError('invalid row')
    if not all(v is None or isinstance(v, str) for v in row.values()):
        raise ValueError('values must be str or None')
    key = row.get(field)
    if key is None or not key.strip():
        raise ValueError('missing or blank ID')
    return [_digest(key), _digest(row)]


def _stored(value):
    '''Validate an index, including one loaded back from JSON.'''
    if not isinstance(value, dict) or len(value) != 2:
        raise ValueError('index needs exactly two sources')
    for source, pairs in value.items():
        if not isinstance(source, str) or not source.strip():
            raise ValueError('invalid source')
        if not isinstance(pairs, list) or not 0 < len(pairs) <= MAX_ROWS:
            raise ValueError('invalid record count')
        for pair in pairs:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError('invalid pair')
            if not all(isinstance(d, str) and _DIGEST.fullmatch(d) for d in pair):
                raise ValueError('invalid digest')
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError('duplicate ID')
    return value


def index(rows, config):
    '''Return {source: [[id_digest, row_digest], ...]} in record order.'''
    if not isinstance(rows, dict) or not isinstance(config, dict):
        raise ValueError('rows and config must be dicts')
    if set(config) != {'left', 'right'}:
        raise ValueError('config needs exactly left and right')
    result = {}
    for spec in config.values():
        if not isinstance(spec, (list, tuple)) or len(spec) != 3:
            raise ValueError('invalid config')
        if not all(isinstance(part, str) for part in spec):
            raise ValueError('invalid config')
        source, field, _ = spec
        if not isinstance(rows.get(source), list):
            raise ValueError('missing source')
        if len(rows[source]) > MAX_ROWS:
            raise ValueError('too many rows')
        result[source] = [_pair(row, field) for row in rows[source]]
    return _stored(result)


def _stationary(values):
    '''Indexes of one longest increasing run, so few records count as moved.'''
    tails, ends, previous = [], [], []
    for i, value in enumerate(values):
        k = bisect_left(tails, value)
        previous.append(ends[k - 1] if k else None)
        tails[k:k + 1] = [value]
        ends[k:k + 1] = [i]
    keep, i = set(), ends[-1] if ends else None
    while i is not None:
        keep.add(i)
        i = previous[i]
    return keep


def changes(before, after, limit=20):
    '''Match by ID. Positions are 1-based; total counts beyond the limit.

    A record both edited and reordered is reported once, as modified. Shifts
    caused only by added or removed records are not reported as moved.
    '''
    if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
        raise ValueError('invalid limit')
    if set(_stored(before)) != set(_stored(after)):
        raise ValueError('sources differ')
    groups = {kind: [] for kind in KINDS}

    def add(source, kind, old, new):
        groups[kind].append(
            {'source': source, 'kind': kind, 'before': old, 'after': new})

    for source in sorted(before):
        old = {key: (n, row) for n, (key, row) in enumerate(before[source], 1)}
        new = {key: (n, row) for n, (key, row) in enumerate(after[source], 1)}
        same = []
        for key, (position, row) in old.items():
            if key not in new:
                add(source, 'removed', position, None)
            elif new[key][1] != row:
                add(source, 'modified', position, new[key][0])
            else:
                same.append((position, new[key][0]))
        for key, (position, _) in new.items():
            if key not in old:
                add(source, 'added', None, position)
        keep = _stationary([position for _, position in same])
        for i, (was, now) in enumerate(same):
            if i not in keep:
                add(source, 'moved', was, now)
    found = [change for kind in KINDS for change in groups[kind]]
    return {'total': len(found), 'changes': found[:limit]}
