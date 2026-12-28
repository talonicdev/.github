'''Preview check for one proposed stock adjustment. Changes nothing.'''
import re

QUESTION = 'Does this stock adjustment need review before anyone applies it?'
RULE = '''Input: exactly one adjustments row and 1 to 100 stock rows.
The adjustment is matched to stock only by exact, case-sensitive sku.
REVIEW: expected_version differs from the stock version, or
available + delta is below zero. CLEAR: neither applies.
WITHHOLD: missing, extra or malformed sources or fields, duplicate sku,
no matching sku, zero delta, or more than one adjustment, because the
order of application is unknown.
Assumptions: available is a whole-unit count already net of reservations;
delta is signed whole units; versions are whole numbers from 1. Numbers
have at most 9 digits, no plus sign or leading zeros. No money is used.
CLEAR covers only the supplied rows, not later stock changes.'''
KEYS = {'adjustments': 'adjustment_id', 'stock': 'sku'}
FIELDS = {
    'adjustments': {'adjustment_id', 'sku', 'expected_version', 'delta'},
    'stock': {'sku', 'version', 'available'},
}
MAX_STOCK = 100


def _case(expected, delta):
    return {
        'adjustments': [{'adjustment_id': 'ADJ-001', 'sku': 'SKU-007',
                         'expected_version': expected, 'delta': delta}],
        'stock': [{'sku': 'SKU-007', 'version': '5', 'available': '6'},
                  {'sku': 'SKU-7', 'version': '4', 'available': '90'}],
    }


BEFORE = _case('4', '-8')
AFTER = _case('5', '-3')
AMBIGUOUS = _case('5', '-3')
AMBIGUOUS['adjustments'].append(
    {'adjustment_id': 'ADJ-002', 'sku': 'SKU-007',
     'expected_version': '5', 'delta': '-4'})


def _int(text, low):
    if not re.fullmatch('0|-?[1-9][0-9]{0,8}', text):
        raise ValueError('malformed integer')
    value = int(text)
    if value < low:
        raise ValueError('integer out of range')
    return value


def _evaluate(rows):
    if not isinstance(rows, dict) or set(rows) != set(FIELDS):
        raise ValueError('wrong sources')
    for source, fields in FIELDS.items():
        limit = 1 if source == 'adjustments' else MAX_STOCK
        records = rows[source]
        if not isinstance(records, list) or not 0 < len(records) <= limit:
            raise ValueError('unsupported row count')
        for row in records:
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError('wrong fields')
            for value in row.values():
                if not isinstance(value, str) or not value.strip():
                    raise ValueError('values must be nonblank strings')
    stock = {}
    for row in rows['stock']:
        if row['sku'] in stock:
            raise ValueError('duplicate sku')
        stock[row['sku']] = _int(row['version'], 1), _int(row['available'], 0)
    adjustment = rows['adjustments'][0]
    expected = _int(adjustment['expected_version'], 1)
    delta = _int(adjustment['delta'], -999999999)
    if delta == 0 or adjustment['sku'] not in stock:
        raise ValueError('zero delta or unknown sku')
    version, available = stock[adjustment['sku']]
    flagged = expected != version or available + delta < 0
    return 'REVIEW' if flagged else 'CLEAR'


def evaluate(rows):
    '''Return REVIEW, CLEAR or WITHHOLD as defined in RULE.'''
    try:
        return _evaluate(rows)
    except Exception:
        return 'WITHHOLD'
