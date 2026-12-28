'''Fictional three-way match: one invoice, purchase order and receipt.'''
import re

QUESTION = 'Does this invoice exceed or misprice what was ordered and received?'
RULE = (
    'Exactly one row per source, one SKU, one currency, no tax or freight. '
    'REVIEW if billed qty exceeds ordered or received qty, unit price differs '
    'from the order, or total is not qty times unit price; zero tolerance. '
    'Under-billing and over-receipt alone are not flagged. WITHHOLD if '
    'po_id, sku or currency disagree, for credits, multiple rows, or any '
    'missing, extra or malformed field. Money is integer cents. '
    'CLEAR covers these controls only; it does not approve payment.')
KEYS = {'invoices': 'invoice_id', 'purchase_orders': 'po_id',
        'receipts': 'receipt_id'}
FIELDS = {
    'invoices': {'invoice_id', 'po_id', 'sku', 'currency', 'qty',
                 'unit_cents', 'total_cents'},
    'purchase_orders': {'po_id', 'sku', 'currency', 'qty', 'unit_cents'},
    'receipts': {'receipt_id', 'po_id', 'sku', 'qty'}}
BEFORE = {
    'invoices': [{'invoice_id': 'INV-1', 'po_id': 'PO-1', 'sku': 'BOLT',
                  'currency': 'EUR', 'qty': '10', 'unit_cents': '1250',
                  'total_cents': '12500'}],
    'purchase_orders': [{'po_id': 'PO-1', 'sku': 'BOLT', 'currency': 'EUR',
                         'qty': '10', 'unit_cents': '1250'}],
    'receipts': [{'receipt_id': 'REC-1', 'po_id': 'PO-1', 'sku': 'BOLT',
                  'qty': '8'}]}
# Corrected invoice bills only the 8 received units.
AFTER = {**BEFORE, 'invoices': [
    {**BEFORE['invoices'][0], 'qty': '8', 'total_cents': '10000'}]}
# Two partial receipts: summing them is unsupported.
AMBIGUOUS = {**BEFORE, 'receipts': BEFORE['receipts'] + [
    {**BEFORE['receipts'][0], 'receipt_id': 'REC-2', 'qty': '2'}]}


def evaluate(rows):
    if not isinstance(rows, dict) or set(rows) != set(FIELDS):
        return 'WITHHOLD'
    for source, fields in FIELDS.items():
        table = rows[source]
        if (not isinstance(table, list) or len(table) != 1
                or not isinstance(table[0], dict) or set(table[0]) != fields):
            return 'WITHHOLD'
        for name, value in table[0].items():
            if (not isinstance(value, str) or not value
                    or value != value.strip()):
                return 'WITHHOLD'
            if name == 'qty' or name.endswith('_cents'):
                if not re.fullmatch('0|[1-9][0-9]{0,11}', value):
                    return 'WITHHOLD'
    inv, po, rec = (rows[source][0] for source in FIELDS)
    if (not inv['po_id'] == po['po_id'] == rec['po_id']
            or not inv['sku'] == po['sku'] == rec['sku']
            or inv['currency'] != po['currency']
            or not re.fullmatch('[A-Z]{3}', inv['currency'])):
        return 'WITHHOLD'
    qty, unit = int(inv['qty']), int(inv['unit_cents'])
    if qty == 0 or int(po['qty']) == 0:
        return 'WITHHOLD'
    flagged = (qty > int(po['qty']) or qty > int(rec['qty'])
               or unit != int(po['unit_cents'])
               or int(inv['total_cents']) != qty * unit)
    return 'REVIEW' if flagged else 'CLEAR'
