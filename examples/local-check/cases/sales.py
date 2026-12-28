'''Sales operations: compare signed contract terms with CRM opportunities.'''
import re

QUESTION = 'Do CRM currency, term and amount match every signed contract?'
RULE = '''REVIEW if currency, term_months or amount_cents differs for any contract.
CLEAR if all three match for every contract. WITHHOLD otherwise.
Cardinality: 1 to 1000 contracts, each with exactly one CRM opportunity linked
by an explicit equal contract_id, and no unlinked opportunity.
Assumptions: the supplied rows are complete and in scope. amount_cents is the
total contract value in hundredths of the stated currency, as canonical signed
integer text. term_months is 1 to 999. Currency is three uppercase letters;
membership in ISO 4217 is not checked and no conversion is made. Extra or
missing sources and columns are malformed. The rule does not say which side is
correct.'''
KEYS = {'contracts': 'contract_id', 'crm': 'opportunity_id'}

_TERMS = ('currency', 'term_months', 'amount_cents')
_FIELDS = {
    'contracts': {'contract_id', *_TERMS},
    'crm': {'opportunity_id', 'contract_id', *_TERMS},
}
_FORMATS = {
    'currency': re.compile('[A-Z]{3}'),
    'term_months': re.compile('[1-9][0-9]{0,2}'),
    'amount_cents': re.compile('0|-?[1-9][0-9]{0,17}'),
}


def _contract(contract_id, currency, term, cents):
    return {'contract_id': contract_id, 'currency': currency,
            'term_months': term, 'amount_cents': cents}


def _crm(opportunity_id, *terms):
    return {'opportunity_id': opportunity_id, **_contract(*terms)}


_CONTRACTS = [_contract('C-101', 'EUR', '24', '4800000'),
              _contract('C-102', 'USD', '12', '1250050')]
_MATCH = _crm('O-901', 'C-101', 'EUR', '24', '4800000')
_FIXED = _crm('O-902', 'C-102', 'USD', '12', '1250050')

BEFORE = {'contracts': _CONTRACTS,
          'crm': [_MATCH, _crm('O-902', 'C-102', 'USD', '12', '1520050')]}
AFTER = {'contracts': _CONTRACTS, 'crm': [_MATCH, _FIXED]}
# Two opportunities claim C-102; the rule will not choose between them.
AMBIGUOUS = {'contracts': _CONTRACTS,
             'crm': [_MATCH, _FIXED,
                     _crm('O-903', 'C-102', 'USD', '24', '2500100')]}


def _index(table, source):
    '''Return {contract_id: terms}, or None if the table is unsupported.'''
    if not isinstance(table, list) or not 1 <= len(table) <= 1000:
        return None
    linked, keys = {}, set()
    for row in table:
        if not isinstance(row, dict) or set(row) != _FIELDS[source]:
            return None
        if not all(isinstance(v, str) and v and v == v.strip()
                   for v in row.values()):
            return None
        if not all(p.fullmatch(row[f]) for f, p in _FORMATS.items()):
            return None
        key, contract_id = row[KEYS[source]], row['contract_id']
        if key in keys or contract_id in linked:
            return None
        keys.add(key)
        linked[contract_id] = (row['currency'], int(row['term_months']),
                               int(row['amount_cents']))
    return linked


def evaluate(rows):
    '''Return REVIEW, CLEAR or WITHHOLD as documented in RULE.'''
    if not isinstance(rows, dict) or set(rows) != set(_FIELDS):
        return 'WITHHOLD'
    contracts = _index(rows['contracts'], 'contracts')
    crm = _index(rows['crm'], 'crm')
    if contracts is None or crm is None or set(contracts) != set(crm):
        return 'WITHHOLD'
    return 'CLEAR' if contracts == crm else 'REVIEW'
