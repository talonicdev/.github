'''Recurring exception review: fictional practice workflow, synthetic rows only.'''
import re

QUESTION = 'Does any recorded problem remain open or cite an outdated policy version?'
RULE = '''REVIEW if any problem is open or its cited_version is below the policy's
current_version. CLEAR only if every problem is resolved and cites the current version.
WITHHOLD takes precedence over both for missing, malformed or ambiguous input.
Cardinality: 1 to 1000 rows per source; one row per policy_id and per problem_id.
Many problems may cite one policy; each problem cites exactly one listed policy.
Policies without problems are allowed. Columns must match FIELDS exactly.
Assumptions: versions are integers 1 to 999999999 without leading zeros, and higher is
newer. A cited version above current is ambiguous. status is exactly open or resolved.
open requires resolution none; resolved requires another explicit resolution text.
The text is not judged. Links use exact IDs only; nothing is inferred. No money fields.'''

KEYS = {'policies': 'policy_id', 'problems': 'problem_id'}
FIELDS = {
    'policies': {'policy_id', 'current_version'},
    'problems': {'problem_id', 'policy_id', 'cited_version', 'status', 'resolution'},
}
MAX_ROWS = 1000


def _case(cited, status, resolution):
    return {
        'policies': [
            {'policy_id': 'POL1', 'current_version': '3'},
            {'policy_id': 'POL2', 'current_version': '1'}],
        'problems': [
            {'problem_id': 'PRB1', 'policy_id': 'POL1', 'cited_version': cited,
             'status': status, 'resolution': resolution},
            {'problem_id': 'PRB2', 'policy_id': 'POL2', 'cited_version': '1',
             'status': 'resolved', 'resolution': 'Fictional form corrected'}]}


BEFORE = _case('2', 'open', 'none')
AFTER = _case('3', 'resolved', 'Fictional limit rechecked')
# Contradiction: still open, yet a resolution is recorded.
AMBIGUOUS = _case('3', 'open', 'Fictional limit rechecked')


def _valid(rows):
    if not isinstance(rows, dict) or set(rows) != set(FIELDS):
        return False
    for source, fields in FIELDS.items():
        items = rows[source]
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_ROWS:
            return False
        seen = set()
        for row in items:
            if not isinstance(row, dict) or set(row) != fields:
                return False
            if any(not isinstance(v, str) or not v or v != v.strip()
                   for v in row.values()):
                return False
            key = row[KEYS[source]]
            if key in seen:
                return False
            seen.add(key)
    return True


def _version(text):
    return int(text) if re.fullmatch('[1-9][0-9]{0,8}', text) else None


def evaluate(rows):
    '''Return REVIEW, CLEAR or WITHHOLD according to RULE.'''
    if not _valid(rows):
        return 'WITHHOLD'
    current = {r['policy_id']: _version(r['current_version'])
               for r in rows['policies']}
    if None in current.values():
        return 'WITHHOLD'
    flagged = False
    for row in rows['problems']:
        cited, latest = _version(row['cited_version']), current.get(row['policy_id'])
        if cited is None or latest is None or cited > latest:
            return 'WITHHOLD'
        is_open = row['status'] == 'open'
        if not is_open and row['status'] != 'resolved':
            return 'WITHHOLD'
        if is_open != (row['resolution'].lower() == 'none'):
            return 'WITHHOLD'
        flagged = flagged or is_open or cited < latest
    return 'REVIEW' if flagged else 'CLEAR'
