'''Fictional practice rule: shipped units vs a final receipt with recorded damage.'''
import re

QUESTION = 'Is every shipment fully accounted for by a final receipt, counting recorded damage?'
RULE = (
    'Exactly two sources, shipments and receipts, 1 to 1000 rows each. '
    'Exactly one receipt per shipment, joined on shipment_id as exact text. '
    'units_good excludes damaged units, and all counts use the same unit. '
    'CLEAR when every receipt is final and units_good + units_damaged = units_shipped. '
    'REVIEW when any receipt is open or any total is short or over. '
    'WITHHOLD, ahead of REVIEW, for missing fields, malformed values, duplicate IDs, '
    'split receipts, or a shipment or receipt without its counterpart. '
    'Counts are whole numbers from 0 to 999999999, shipped at least 1. '
    'Extra columns are ignored. No money is involved.'
)
KEYS = {'shipments': 'shipment_id', 'receipts': 'receipt_id'}
FIELDS = {
    'shipments': ('shipment_id', 'units_shipped'),
    'receipts': ('receipt_id', 'shipment_id', 'units_good', 'units_damaged',
                 'receipt_status'),
}


def _receipt(receipt_id, good, status):
    return {'receipt_id': receipt_id, 'shipment_id': 'SHP-001', 'units_good': good,
            'units_damaged': '4', 'receipt_status': status}


_SHIPMENTS = [{'shipment_id': 'SHP-001', 'units_shipped': '100'}]
BEFORE = {'shipments': _SHIPMENTS, 'receipts': [_receipt('RCV-001', '90', 'open')]}
AFTER = {'shipments': _SHIPMENTS, 'receipts': [_receipt('RCV-001', '96', 'final')]}
# Two final receipts for one shipment: replacement or split delivery is unknown.
AMBIGUOUS = {'shipments': _SHIPMENTS, 'receipts': [
    _receipt('RCV-001', '96', 'final'), _receipt('RCV-002', '96', 'final')]}


def _count(text):
    return int(text) if re.fullmatch('0|[1-9][0-9]{0,8}', text) else None


def evaluate(rows):
    '''Return REVIEW, CLEAR or WITHHOLD under RULE.'''
    if not isinstance(rows, dict) or set(rows) != set(FIELDS):
        return 'WITHHOLD'
    for source, fields in FIELDS.items():
        items = rows[source]
        if not isinstance(items, list) or not 1 <= len(items) <= 1000:
            return 'WITHHOLD'
        for row in items:
            if not isinstance(row, dict):
                return 'WITHHOLD'
            for field in fields:
                value = row.get(field)
                if not isinstance(value, str) or not value or value != value.strip():
                    return 'WITHHOLD'
        if len({row[KEYS[source]] for row in items}) != len(items):
            return 'WITHHOLD'

    receipts = {row['shipment_id']: row for row in rows['receipts']}
    shipments = {row['shipment_id'] for row in rows['shipments']}
    if len(receipts) != len(rows['receipts']) or set(receipts) != shipments:
        return 'WITHHOLD'

    review = False
    for row in rows['shipments']:
        receipt = receipts[row['shipment_id']]
        shipped = _count(row['units_shipped'])
        good = _count(receipt['units_good'])
        damaged = _count(receipt['units_damaged'])
        status = receipt['receipt_status']
        if (not shipped or good is None or damaged is None
                or status not in ('open', 'final')):
            return 'WITHHOLD'
        if status == 'open' or good + damaged != shipped:
            review = True
    return 'REVIEW' if review else 'CLEAR'
