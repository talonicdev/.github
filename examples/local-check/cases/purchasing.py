'''Fictional procurement check: one quoted price against one dated agreed cap.'''
import re
from datetime import date

QUESTION = 'Is the quoted unit price above the agreed cap in force on the quote date?'
RULE = '''REVIEW if price_cents > cap_cents; CLEAR if price_cents <= cap_cents.
Cardinality: exactly one quotes row and one agreements row; more or fewer WITHHOLD.
The quote must name the agreement_id; supplier, item and currency must match exactly.
Both amounts are per the same unit. No currency conversion, tax or tolerance.
quote_date must fall within valid_from..valid_to, both inclusive (YYYY-MM-DD).
Money is a signed integer string of cents, at most 15 digits; negatives WITHHOLD.
Missing, extra, blank, padded or malformed fields or sources WITHHOLD.'''
KEYS = {'agreements': 'agreement_id', 'quotes': 'quote_id'}
SHARED = ('agreement_id', 'supplier_id', 'item_code', 'currency')
FIELDS = {'agreements': {*SHARED, 'cap_cents', 'valid_from', 'valid_to'},
          'quotes': {*SHARED, 'quote_id', 'price_cents', 'quote_date'}}

_AGREEMENT = {'agreement_id': 'AG-1', 'supplier_id': 'SUP-1', 'item_code': 'ITEM-1',
              'currency': 'EUR', 'cap_cents': '10000',
              'valid_from': '2026-01-01', 'valid_to': '2026-12-31'}
_QUOTE = {'quote_id': 'QU-1', 'agreement_id': 'AG-1', 'supplier_id': 'SUP-1',
          'item_code': 'ITEM-1', 'currency': 'EUR', 'price_cents': '10500',
          'quote_date': '2026-06-15'}
BEFORE = {'agreements': [dict(_AGREEMENT)], 'quotes': [dict(_QUOTE)]}
AFTER = {'agreements': [dict(_AGREEMENT)],
         'quotes': [{**_QUOTE, 'price_cents': '9900'}]}
AMBIGUOUS = {'agreements': [dict(_AGREEMENT),
                            {**_AGREEMENT, 'agreement_id': 'AG-2', 'cap_cents': '11000'}],
             'quotes': [dict(_QUOTE)]}


def _cents(text):
    if not re.fullmatch('0|-?[1-9][0-9]{0,14}', text) or int(text) < 0:
        raise ValueError('unsupported amount')
    return int(text)


def _day(text):
    if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        raise ValueError('bad date')
    return date.fromisoformat(text)


def evaluate(rows):
    try:
        if set(rows) != set(FIELDS):
            return 'WITHHOLD'
        for name, fields in FIELDS.items():
            table = rows[name]
            if not isinstance(table, list) or len(table) != 1 or set(table[0]) != fields:
                return 'WITHHOLD'
            if any(not isinstance(v, str) or not v or v != v.strip()
                   for v in table[0].values()):
                return 'WITHHOLD'
        cap, quote = rows['agreements'][0], rows['quotes'][0]
        if (any(cap[f] != quote[f] for f in SHARED)
                or not re.fullmatch('[A-Z]{3}', cap['currency'])):
            return 'WITHHOLD'
        if not _day(cap['valid_from']) <= _day(quote['quote_date']) <= _day(cap['valid_to']):
            return 'WITHHOLD'
        over = _cents(quote['price_cents']) > _cents(cap['cap_cents'])
        return 'REVIEW' if over else 'CLEAR'
    except (TypeError, ValueError, KeyError, AttributeError):
        return 'WITHHOLD'
