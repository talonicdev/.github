'''Reconcile two tables by ID with exact money and row citations.'''
import argparse
import csv
import io
import json
import os
import re
import stat
import sys
from decimal import Decimal

MAX_BYTES = 50_000_000  # per CSV file
MAX_SAME = 8  # extra text field pairs
CENTS = re.compile('[+-]?[0-9]+')
AMOUNT = re.compile('[+-]?[0-9]+([.][0-9]{1,2})?')


def _side(rows, config, name):
    spec = config[name]
    if (not isinstance(spec, (list, tuple)) or len(spec) != 3
            or not all(isinstance(s, str) and s for s in spec)):
        raise ValueError(f'{name}: need [source, id_field, amount_field]')
    source, id_field, amount_field = spec
    if id_field == amount_field:
        raise ValueError(f'{name}: id and amount fields must differ')
    table = rows.get(source)
    if not isinstance(table, list) or not table:
        raise ValueError(f'{name}: source {source!r} is absent or empty')
    if not all(isinstance(row, dict) for row in table):
        raise ValueError(f'{name}: every record must be a dict')
    for field in (id_field, amount_field):
        if not any(field in row for row in table):
            raise ValueError(f'{name}: no record has field {field!r}')
    return source, id_field, amount_field, table


def _amount(value, pattern):
    if isinstance(value, str) and pattern.fullmatch(value):
        return Decimal(value)
    return None


def _same(pairs, sides):
    '''Return validated extra text fields as (left names, right names).'''
    if not isinstance(pairs, (list, tuple)) or not 1 <= len(pairs) <= MAX_SAME:
        raise ValueError(f'same: need 1 to {MAX_SAME} field pairs')
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not all(isinstance(s, str) and s for s in pair)):
            raise ValueError('same: each pair needs [left_field, right_field]')
    fields = tuple(zip(*pairs))
    for (_, id_field, amount_field, table), names in zip(sides, fields):
        if len({id_field, amount_field, *names}) != len(names) + 2:
            raise ValueError('same: field repeated or already id or amount')
        for field in names:
            if not any(field in row for row in table):
                raise ValueError(f'same: no record has field {field!r}')
    return fields


def reconcile(rows, config):
    '''Return findings; raise ValueError for unusable config or tables.

    Optional config['unit']='cents' requires signed integer strings on both sides.
    Optional config['same'] lists [left_field, right_field] pairs compared as
    exact text. A difference is 'changed'; a blank or absent value is 'invalid'.
    '''
    if not isinstance(rows, dict) or not isinstance(config, dict):
        raise ValueError('rows and config must be dicts')
    if set(config) - {'same', 'unit'} != {'left', 'right'}:
        raise ValueError('config needs left and right, optionally same and unit')
    unit = config.get('unit', 'decimal')
    if unit not in ('decimal', 'cents'):
        raise ValueError('unit must be decimal or cents')
    pattern = CENTS if unit == 'cents' else AMOUNT
    sides = [_side(rows, config, name) for name in ('left', 'right')]
    if sides[0][0] == sides[1][0]:
        raise ValueError('left and right must be different sources')
    fields = _same(config['same'], sides) if 'same' in config else ((), ())

    findings = []
    groups = {}  # id -> two lists of (record, (amount, *texts) or None)
    for index, (source, id_field, amount_field, table) in enumerate(sides):
        for record, row in enumerate(table, 1):
            key = row.get(id_field)
            if not isinstance(key, str) or not key or key != key.strip():
                findings.append({
                    'kind': 'invalid',
                    'id': key if isinstance(key, str) else '',
                    'evidence': [{'source': source, 'record': record}]})
                continue
            pair = groups.setdefault(key, ([], []))
            amount = _amount(row.get(amount_field), pattern)
            texts = [row.get(field) for field in fields[index]]
            valid = amount is not None and all(
                isinstance(text, str) and text.strip() for text in texts)
            pair[index].append((record, (amount, *texts) if valid else None))

    for key, pair in groups.items():
        left, right = pair
        kinds = []
        if len(left) > 1 or len(right) > 1:
            kinds.append('duplicate')
        if not left or not right:
            kinds.append('missing')
        if any(value is None for _, value in left + right):
            kinds.append('invalid')
        if not kinds and left[0][1] != right[0][1]:
            kinds.append('changed')
        for kind in kinds:
            findings.append({'kind': kind, 'id': key, 'evidence': [
                {'source': side[0], 'record': record}
                for side, found in zip(sides, pair) for record, _ in found]})
    return {'ok': not findings, 'findings': findings}


def read_csv(path):
    '''Read a bounded regular file; record numbers exclude the header.'''
    def opener(name, flags):  # do not block on a FIFO
        return os.open(name, flags | os.O_NONBLOCK)

    with open(path, 'rb', opener=opener) as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError(f'{path}: not a regular file')
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f'{path}: larger than {MAX_BYTES} bytes')
    if b'\0' in data:
        raise ValueError(f'{path}: contains NUL')
    try:
        decoded = data.decode('utf-8-sig')
    except UnicodeDecodeError:  # its message quotes file bytes
        raise ValueError(f'{path}: not valid UTF-8') from None
    text = io.StringIO(decoded, newline='')
    if any(not row for row in csv.reader(text, strict=True)):
        raise ValueError(f'{path}: blank line')
    text.seek(0)
    reader = csv.DictReader(text, strict=True)
    names = reader.fieldnames or []
    if len(set(names)) != len(names):
        raise ValueError(f'{path}: duplicate header')
    table = list(reader)
    for record, row in enumerate(table, 1):
        if None in row or None in row.values():
            raise ValueError(f'{path}: record {record} has wrong cell count')
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('left', 'left_id', 'left_amount',
                 'right', 'right_id', 'right_amount'):
        parser.add_argument(name)
    parser.add_argument('--same', nargs=2, action='append',
                        metavar=('LEFT', 'RIGHT'),
                        help=f'also compare as exact text, up to {MAX_SAME}')
    parser.add_argument('--unit', choices=['decimal', 'cents'], default='decimal',
                        help='Use cents for signed integers only. No scaling or conversion.')
    a = parser.parse_args(argv)
    try:
        if os.path.samefile(a.left, a.right):
            raise ValueError('left and right must be different files')
        result = reconcile(
            {path: read_csv(path) for path in (a.left, a.right)},
            {'left': [a.left, a.left_id, a.left_amount],
             'right': [a.right, a.right_id, a.right_amount],
             'unit': a.unit, **({'same': a.same} if a.same else {})})
    except (OSError, ValueError, csv.Error) as error:
        print(f'error: {error}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
