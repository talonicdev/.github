'''Fictional statement match: one posted transfer and one ledger entry.'''
import re

QUESTION = 'Does the ledger entry agree with the posted bank transfer?'
RULE = (
    'Exactly one row per source; the caller supplies the pair and no match '
    'is searched for. Both amounts are signed integer cents from the account '
    'holder view, negative for money out. REVIEW if amount, currency or '
    'payment_ref differs, compared exactly with no tolerance, conversion or '
    'case folding. WITHHOLD if account_id differs, either status is not '
    'posted, an amount is zero, there are multiple rows, or any field is '
    'missing, extra or malformed. Fees, splits and dates are not checked.')
KEYS = {'bank_transfers': 'transfer_id', 'ledger_entries': 'entry_id'}
SHARED = {'account_id', 'amount_cents', 'currency', 'payment_ref', 'status'}
BEFORE = {
    'bank_transfers': [{
        'transfer_id': 'TR-1', 'account_id': 'ACC-1',
        'amount_cents': '-12500', 'currency': 'EUR',
        'payment_ref': 'INV-1', 'status': 'posted'}],
    'ledger_entries': [{
        'entry_id': 'LE-1', 'account_id': 'ACC-1',
        'amount_cents': '-15200', 'currency': 'EUR',
        'payment_ref': 'INV-1', 'status': 'posted'}]}
# Corrected ledger entry fixes the transposed amount.
AFTER = {**BEFORE, 'ledger_entries': [
    {**BEFORE['ledger_entries'][0], 'amount_cents': '-12500'}]}
# Two candidate entries: choosing one is unsupported.
AMBIGUOUS = {**AFTER, 'ledger_entries': AFTER['ledger_entries'] + [
    {**AFTER['ledger_entries'][0], 'entry_id': 'LE-2'}]}


def evaluate(rows):
    if not isinstance(rows, dict) or set(rows) != set(KEYS):
        return 'WITHHOLD'
    for source, key in KEYS.items():
        table = rows[source]
        if (not isinstance(table, list) or len(table) != 1
                or not isinstance(table[0], dict)
                or set(table[0]) != SHARED | {key}):
            return 'WITHHOLD'
        row = table[0]
        if any(not isinstance(v, str) or not v or v != v.strip()
               for v in row.values()):
            return 'WITHHOLD'
        if (not re.fullmatch('-?[1-9][0-9]{0,11}', row['amount_cents'])
                or not re.fullmatch('[A-Z]{3}', row['currency'])
                or row['status'] != 'posted'):
            return 'WITHHOLD'
    bank, book = (rows[source][0] for source in KEYS)
    if bank['account_id'] != book['account_id']:
        return 'WITHHOLD'
    flagged = (int(bank['amount_cents']) != int(book['amount_cents'])
               or bank['currency'] != book['currency']
               or bank['payment_ref'] != book['payment_ref'])
    return 'REVIEW' if flagged else 'CLEAR'
