'''Private, reusable reconciliation recipe. Never stores rows or results.

CLI: python3 handoff.py RECIPE VERSION ROWS.json   (prints only a status)
Exit codes: PASS 0, INVALID 3, DIFFERENT 4, CHANGED 5.
Any other code means the check did not run (Python itself uses 1 and 2).
'''
import hashlib
import json
import os
import signal
import stat
import sys

from compare import reconcile, MAX_SAME
import delta

MAX_RECIPE = 8 * 1024 * 1024  # about 72 bytes of index per record at MAX_ROWS
MAX_INPUT = 64 * 1024 * 1024
MAX_ROWS = 100_000
MAX_SOURCES = 20
MAX_FIELDS = 200
MAX_TEXT = 10_000
TIMEOUT = 60
CODES = {'PASS': 0, 'INVALID': 3, 'DIFFERENT': 4, 'CHANGED': 5}
LEGACY_KEYS = {'question', 'config', 'version', 'fingerprints', 'seal'}
KEYS = LEGACY_KEYS | {'index'}


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
        raise ValueError(f'invalid {name}')
    return value


def _config(config):
    if not isinstance(config, dict) or set(config) - {'same', 'unit'} != {'left', 'right'}:
        raise ValueError('config needs exactly left and right')
    clean = {}
    for side in ('left', 'right'):
        spec = config[side]
        if not isinstance(spec, (list, tuple)) or len(spec) != 3:
            raise ValueError(f'invalid {side} config')
        clean[side] = [_text(part, side) for part in spec]
    if clean['left'][0] == clean['right'][0]:
        raise ValueError('left and right must be distinct sources')
    if 'unit' in config:
        clean['unit'] = _text(config['unit'], 'unit')
    if 'same' in config:
        pairs = config['same']
        if not isinstance(pairs, (tuple, list)) or not 1 <= len(pairs) <= MAX_SAME:
            raise ValueError('invalid exact fields')
        clean['same'] = []
        for pair in pairs:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError('invalid pair')
            clean['same'].append([_text(f, 'field') for f in pair])
    return clean


def _index(rows, config):
    '''Index validated rows, or None if blank or duplicate IDs prevent it.'''
    try:
        return delta.index(rows, {side: config[side] for side in ('left', 'right')})
    except ValueError:
        return None


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(data.encode('ascii')).hexdigest()


def _fingerprints(rows, config):
    '''Validate rows, then hash each source, including row order.'''
    if not isinstance(rows, dict) or not 0 < len(rows) <= MAX_SOURCES:
        raise ValueError('invalid rows')
    count = size = 0
    for source, records in rows.items():
        _text(source, 'source')
        if not isinstance(records, list):
            raise ValueError('source must be a list')
        count += len(records)
        if count > MAX_ROWS:
            raise ValueError('too many rows')
        for row in records:
            if not isinstance(row, dict) or len(row) > MAX_FIELDS:
                raise ValueError('invalid row')
            for key, value in row.items():
                _text(key, 'field')
                if value is not None and not isinstance(value, str):
                    raise ValueError('values must be str or None')
                size += len(key) + len(value or '')
                if len(value or '') > MAX_TEXT or size > MAX_INPUT:
                    raise ValueError('input too large')
    for i, side in enumerate(('left', 'right')):
        source, *fields = config[side]
        fields.extend(pair[i] for pair in config.get('same', []))
        if source not in rows:
            raise ValueError('missing source')
        if not rows[source]:
            raise ValueError('empty source')
        if any(field not in row for row in rows[source] for field in fields):
            raise ValueError('missing required field')
    return {source: _digest(records) for source, records in rows.items()}


def _evaluate(rows, config):
    '''Run reconcile; raise if it refuses the input or breaks its contract.'''
    result = reconcile(rows, config)
    ok, findings = result['ok'], result['findings']
    if type(ok) is not bool or not isinstance(findings, list):
        raise ValueError('invalid reconcile result')
    if ok != (not findings):
        raise ValueError('inconsistent reconciliation')
    return findings


def save(path, question, config, version, rows):
    '''Create a new private baseline. Raises if path exists or input is bad.'''
    config = _config(config)
    recipe = {
        'question': _text(question, 'question'),
        'config': config,
        'version': _text(version, 'version'),
        'fingerprints': _fingerprints(rows, config),
    }
    _evaluate(rows, config)  # a DIFFERENT baseline is allowed
    index = _index(rows, config)
    if index is not None:
        recipe['index'] = index
    recipe['seal'] = _digest(recipe)
    data = json.dumps(recipe, separators=(',', ':')).encode('ascii')
    if len(data) > MAX_RECIPE:
        raise ValueError('recipe too large')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'wb') as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        os.unlink(path)
        raise


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate key')
    return result


def _load(path, limit, private):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('not a regular file')
        if private and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise ValueError('recipe is not private')
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError('file too large')
    return json.loads(data, object_pairs_hook=_unique)


def explain(path, version, rows):
    """Report one stable snapshot. Changes cover the two configured sources.

    Old recipes, and blank or duplicate IDs on either side, support status and
    source-level detection only. Then changes and positions are None, which
    means unknown, never zero. No result or old row is replayed.
    """
    recipe = _load(path, MAX_RECIPE, True)
    if not isinstance(recipe, dict) or set(recipe) not in (LEGACY_KEYS, KEYS):
        raise ValueError('invalid recipe')
    if recipe.pop('seal') != _digest(recipe):
        raise ValueError('invalid seal')
    _text(recipe['question'], 'question')
    _text(recipe['version'], 'version')
    _text(version, 'version')
    config = _config(recipe['config'])
    current = _fingerprints(rows, config)
    findings = _evaluate(rows, config)
    old = recipe['fingerprints']
    changed = sorted(name for name in set(old) | set(current)
                     if old.get(name) != current.get(name))
    stale = version != recipe['version'] or bool(changed)
    diff = None
    if 'index' in recipe:
        now = _index(rows, config)
        # Validate the stored index even when the current rows have none.
        diff = delta.changes(recipe['index'], now or recipe['index'])
        if now is None:
            diff = None
        if not stale and (diff is None or diff['total']):
            raise ValueError('inconsistent index')
    return {
        'status': 'CHANGED' if stale else 'DIFFERENT' if findings else 'PASS',
        'current': 'DIFFERENT' if findings else 'MATCH',
        'changedSources': changed,
        'findings': len(findings),
        'changes': diff['total'] if diff is not None else None,
        'positions': diff['changes'] if diff is not None else None,
        'evidence': [{'kind': f['kind'], 'records': f['evidence']} for f in findings[:20]],
    }


def check(path, version, rows):
    """Only an unchanged match passes. Never write a fresh baseline here."""
    try:
        return explain(path, version, rows)['status']
    except Exception:
        return 'INVALID'


def _expired(signum, frame):
    raise TimeoutError


def main(args):
    status = 'INVALID'
    signal.signal(signal.SIGALRM, _expired)
    signal.alarm(TIMEOUT)
    try:
        path, version, source = args
        status = check(path, version, _load(source, MAX_INPUT, False))
    except Exception:
        pass
    finally:
        signal.alarm(0)
    print(status)
    return CODES[status]


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
