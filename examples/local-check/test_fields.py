import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from compare import main, reconcile

CONFIG = {'left': ['a', 'id', 'amt'], 'right': ['b', 'ref', 'total']}
SAME = [['cur', 'ccy']]


def run(left, right, same=SAME):
    config = CONFIG if same is None else {**CONFIG, 'same': same}
    return reconcile({
        'a': [dict(zip(('id', 'amt', 'cur'), r)) for r in left],
        'b': [dict(zip(('ref', 'total', 'ccy'), r)) for r in right]}, config)


def brief(result):
    return [(f['kind'], f['id'],
             [(e['source'], e['record']) for e in f['evidence']])
            for f in result['findings']]


class FieldTest(unittest.TestCase):
    def test_currency_checked_only_when_asked(self):
        left, right = [('x', '1', 'EUR')], [('x', '1.00', 'USD')]
        self.assertEqual(run(left, right, None), {'ok': True, 'findings': []})
        result = run(left, right)
        self.assertEqual(brief(result), [('changed', 'x', [('a', 1), ('b', 1)])])
        self.assertEqual(set(result['findings'][0]), {'kind', 'id', 'evidence'})
        self.assertNotIn('USD', json.dumps(result))

    def test_reordered_rows(self):
        left = [('x', '1', 'EUR'), ('y', '2', 'USD')]
        self.assertTrue(run(left, left[::-1])['ok'])
        right = [('y', '2', 'usd'), ('x', '1', 'EUR')]
        self.assertEqual(brief(run(left, right)),
                         [('changed', 'y', [('a', 2), ('b', 1)])])

    def test_blank_or_absent_value_is_invalid(self):
        good = ('y', '1', 'EUR')
        for bad in (('x', '1', ''), ('x', '1', ' '), ('x', '1', None),
                    ('x', '1')):
            with self.subTest(bad=bad):
                self.assertEqual(brief(run([bad, good], [bad, good])),
                                 [('invalid', 'x', [('a', 1), ('b', 1)])])

    def test_exact_ids_and_missing_rows(self):
        result = run([('001', '1', 'EUR')], [('1', '1', 'EUR')])
        self.assertEqual(brief(result), [
            ('missing', '001', [('a', 1)]), ('missing', '1', [('b', 1)])])

    def test_integer_cents_never_round(self):
        for value in ('0.00','1.2','17.000','1e3','1 ', '+', '١'):
            rows = {'a':[{'id':'007', 'amt':value}], 'b':[{'ref':'007','total':value}]}
            self.assertEqual(reconcile(rows, dict(CONFIG,unit='cents'))['findings'][0]['kind'], 'invalid')
        rows = {'a':[{'id':'007','amt':'+00080'}], 'b':[{'ref':'007','total':'80'}]}
        self.assertTrue(reconcile(rows, dict(CONFIG,unit='cents'))['ok'])
        with self.assertRaises(ValueError):
            reconcile(rows, dict(CONFIG,unit='cents-typo'))

    def test_bad_same_is_rejected(self):
        names = [f'f{i}' for i in range(9)]
        rows = {'a': [dict.fromkeys(['id', 'amt', *names], '1')],
                'b': [dict.fromkeys(['ref', 'total', *names], '1')]}
        pairs = [[n, n] for n in names]
        self.assertTrue(reconcile(rows, {**CONFIG, 'same': pairs[:8]})['ok'])
        for same in (None, [], 'ab', ['ab'], [['f0']], [['f0', '']],
                     [['f0', 1]], pairs, [['id', 'f0']], [['f0', 'total']],
                     [['f0', 'f0'], ['f0', 'f1']],
                     [['f0', 'f0'], ['f1', 'f0']], [['f0', 'typo']]):
            with self.subTest(same=same), self.assertRaises(ValueError):
                reconcile(rows, {**CONFIG, 'same': same})

    def test_command(self):
        with tempfile.TemporaryDirectory() as d:
            left, right = Path(d) / 'l.csv', Path(d) / 'r.csv'
            left.write_text(chr(10).join(['id,amt,cur', 'x,1,EUR']))
            right.write_text(chr(10).join(['ref,total,ccy', 'x,1,USD']))
            for extra, code in (([], 0), (['--same', 'cur', 'ccy'], 1),
                                (['--same', 'cur', 'typo'], 2)):
                out = io.StringIO()
                with self.subTest(extra=extra), \
                        contextlib.redirect_stdout(out), \
                        contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main([
                        str(left), 'id', 'amt', str(right), 'ref', 'total',
                        *extra]), code)
                self.assertNotIn('USD', out.getvalue())


if __name__ == '__main__':
    unittest.main()
