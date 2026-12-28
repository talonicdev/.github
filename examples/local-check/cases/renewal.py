'''Synthetic practice rule: contract renewal notice deadlines. See RULE.'''
from datetime import date

QUESTION = 'Has any listed contract reached its renewal notice deadline?'
RULE = '''REVIEW if any contract has as_of_date >= notice_date, else CLEAR.
The deadline is inclusive: the notice date itself is flagged; the day before
is clear. Dates are plain calendar days, strictly YYYY-MM-DD: no business days,
holidays, times or time zones. Assumes notice_date is the last day to give
notice and that no listed contract has had notice given yet.
Cardinality: 1 to 100 contracts, each with exactly one snapshot, matched only by
identical contract_id. as_of_date is supplied, never read from a clock.
WITHHOLD, ahead of any flag, on missing, extra, blank, padded, duplicate,
unmatched or malformed input. No money fields are used.'''
KEYS = {'contracts': 'contract_id', 'snapshots': 'contract_id'}
_DATES = {'contracts': 'notice_date', 'snapshots': 'as_of_date'}
MAX_ROWS = 100

BEFORE = {
    'contracts': [
        {'contract_id': 'C-101', 'notice_date': '2027-03-31'},
        {'contract_id': 'C-102', 'notice_date': '2027-06-30'},
    ],
    'snapshots': [
        {'contract_id': 'C-101', 'as_of_date': '2027-03-31'},
        {'contract_id': 'C-102', 'as_of_date': '2027-03-31'},
    ],
}
# Correction: the C-101 notice date was recorded one day early.
AFTER = {
    'contracts': [
        {'contract_id': 'C-101', 'notice_date': '2027-04-01'},
        {'contract_id': 'C-102', 'notice_date': '2027-06-30'},
    ],
    'snapshots': [
        {'contract_id': 'C-101', 'as_of_date': '2027-03-31'},
        {'contract_id': 'C-102', 'as_of_date': '2027-03-31'},
    ],
}
# Two as-of dates for one contract: neither is chosen.
AMBIGUOUS = {
    'contracts': [{'contract_id': 'C-101', 'notice_date': '2027-03-31'}],
    'snapshots': [
        {'contract_id': 'C-101', 'as_of_date': '2027-03-30'},
        {'contract_id': 'C-101', 'as_of_date': '2027-03-31'},
    ],
}


def _dates(records, field):
    if not isinstance(records, list) or not 0 < len(records) <= MAX_ROWS:
        raise ValueError
    found = {}
    for row in records:
        if not isinstance(row, dict) or set(row) != {'contract_id', field}:
            raise ValueError
        key, text = row['contract_id'], row[field]
        if not isinstance(key, str) or not isinstance(text, str):
            raise ValueError
        if not key or key != key.strip() or key in found:
            raise ValueError
        day = date.fromisoformat(text)
        if day.isoformat() != text:
            raise ValueError
        found[key] = day
    return found


def evaluate(rows):
    if not isinstance(rows, dict) or set(rows) != set(_DATES):
        return 'WITHHOLD'
    try:
        notice, as_of = (_dates(rows[s], f) for s, f in _DATES.items())
    except ValueError:
        return 'WITHHOLD'
    if set(notice) != set(as_of):
        return 'WITHHOLD'
    due = any(as_of[key] >= notice[key] for key in notice)
    return 'REVIEW' if due else 'CLEAR'
