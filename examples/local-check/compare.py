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


def _amount(value):
    if isinstance(value, str) and AMOUNT.fullmatch(value):
        return Decimal(value)
    return None


def reconcile(rows, config):
    '''Return findings; raise ValueError for unusable config or tables.'''
    if not isinstance(rows, dict) or not isinstance(config, dict):
        raise ValueError('rows and config must be dicts')
    if set(config) != {'left', 'right'}:
        raise ValueError('config needs exactly left and right')
    sides = [_side(rows, config, name) for name in ('left', 'right')]
    if sides[0][0] == sides[1][0]:
        raise ValueError('left and right must be different sources')

    findings = []
    groups = {}  # id -> ([(record, amount)], [(record, amount)])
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
            pair[index].append((record, _amount(row.get(amount_field))))

    for key, pair in groups.items():
        left, right = pair
        kinds = []
        if len(left) > 1 or len(right) > 1:
            kinds.append('duplicate')
        if not left or not right:
            kinds.append('missing')
        if any(amount is None for _, amount in left + right):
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
    a = parser.parse_args(argv)
    try:
        if os.path.samefile(a.left, a.right):
            raise ValueError('left and right must be different files')
        result = reconcile(
            {path: read_csv(path) for path in (a.left, a.right)},
            {'left': [a.left, a.left_id, a.left_amount],
             'right': [a.right, a.right_id, a.right_amount]})
    except (OSError, ValueError, csv.Error) as error:
        print(f'error: {error}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
