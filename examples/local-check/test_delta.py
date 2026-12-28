import json
import unittest

from delta import changes, index

CONFIG = {'left': ['ledger', 'id', 'amount'], 'right': ['payments', 'ref', 'paid']}


def make(ledger, payments='A40 B60 C5'):
    def rows(text, key, amount):
        return [{key: item[0], amount: item[1:]} for item in text.split()]
    return {'ledger': rows(ledger, 'id', 'amount'),
            'payments': rows(payments, 'ref', 'paid')}


def diff(ledger, payments='A40 B60 C5', **options):
    before = index(make('A40 B60 C5'), CONFIG)
    return changes(before, index(make(ledger, payments), CONFIG), **options)


def brief(result):
    return [(c['source'], c['kind'], c['before'], c['after'])
            for c in result['changes']]


class DeltaTest(unittest.TestCase):
    def test_unchanged(self):
        self.assertEqual(diff('A40 B60 C5'), {'total': 0, 'changes': []})

    def test_equal_total_correction(self):
        result = diff('A50 B50 C5', 'A50 B50 C5')
        self.assertEqual(result['total'], 4)
        self.assertEqual(brief(result), [
            ('ledger', 'modified', 1, 1), ('ledger', 'modified', 2, 2),
            ('payments', 'modified', 1, 1), ('payments', 'modified', 2, 2)])

    def test_insert_and_remove_do_not_move_others(self):
        self.assertEqual(brief(diff('D1 A40 B60 C5')), [('ledger', 'added', None, 1)])
        self.assertEqual(brief(diff('B60 C5')), [('ledger', 'removed', 1, None)])

    def test_moved(self):
        self.assertEqual(brief(diff('C5 A40 B60')), [('ledger', 'moved', 3, 1)])
        self.assertEqual(brief(diff('B60 A41 C5')), [('ledger', 'modified', 1, 2)])

    def test_priority_and_limit(self):
        result = diff('D1 C6 A40', 'B60 A40 C5')
        self.assertEqual([c['kind'] for c in result['changes']],
                         ['modified', 'removed', 'added', 'moved'])
        short = diff('D1 C6 A40', 'B60 A40 C5', limit=1)
        self.assertEqual((short['total'], len(short['changes'])), (4, 1))
        for limit in (0, -1, True, None, 1001):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                diff('A40', limit=limit)

    def test_bad_ids_and_rows(self):
        for row in ({'id': 'A', 'amount': '1'}, {'id': ' '}, {'id': None}, {},
                    {'id': 7}, {'id': 'Z', 'amount': 1}, 'x'):
            rows = make('A40')
            rows['ledger'].append(row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                index(rows, CONFIG)
        for rows in ({}, None, make('')):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                index(rows, CONFIG)

    def test_stored_structure(self):
        good = index(make('A40 B60'), CONFIG)
        self.assertEqual(changes(json.loads(json.dumps(good)), good)['total'], 0)
        pair = good['ledger'][0]
        for bad in (None, {}, {'ledger': [pair]}, {**good, 'ledger': []},
                    {**good, 'ledger': [pair, pair]}, {**good, 'ledger': [['A', 'B']]},
                    {**good, 'ledger': [pair[:1]]}, {**good, 'ledger': [[1, 2]]},
                    {'other': [pair], 'payments': good['payments']}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                changes(bad, good)

    def test_no_raw_ids(self):
        rows = make('A40')
        rows['ledger'][0]['id'] = 'SECRET-ID'
        self.assertNotIn('SECRET', json.dumps(index(rows, CONFIG)))
        rows['ledger'] *= 2
        with self.assertRaises(ValueError) as caught:
            index(rows, CONFIG)
        self.assertNotIn('SECRET', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
