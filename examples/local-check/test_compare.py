import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from compare import main, reconcile

HERE = Path(__file__).resolve().parent
CONFIG = {'left': ['a', 'id', 'amt'], 'right': ['b', 'ref', 'total']}


def run(left, right):
    return reconcile({
        'a': [{'id': i, 'amt': m} for i, m in left],
        'b': [{'ref': i, 'total': m} for i, m in right]}, CONFIG)


def brief(result):
    return [(f['kind'], f['id'],
             [(e['source'], e['record']) for e in f['evidence']])
            for f in result['findings']]


class ReconcileTest(unittest.TestCase):
    def test_equal_values_in_any_order(self):
        result = run([('x', '1.0'), ('y', '-2')], [('y', '-2.00'), ('x', '1')])
        self.assertEqual(result, {'ok': True, 'findings': []})

    def test_offsetting_errors_cite_both_sides(self):
        result = run([('x', '10'), ('y', '20')], [('y', '19'), ('x', '11')])
        self.assertFalse(result['ok'])
        self.assertEqual(brief(result), [
            ('changed', 'x', [('a', 1), ('b', 2)]),
            ('changed', 'y', [('a', 2), ('b', 1)])])

    def test_large_amounts_stay_exact(self):
        big = '9' * 40
        self.assertFalse(run([('x', big + '.01')], [('x', big + '.02')])['ok'])

    def test_missing_on_either_side(self):
        self.assertEqual(brief(run([('x', '1')], [('y', '1')])), [
            ('missing', 'x', [('a', 1)]), ('missing', 'y', [('b', 1)])])

    def test_identical_duplicates_fail(self):
        result = run([('x', '1'), ('x', '1')], [('x', '1')])
        self.assertEqual(brief(result), [
            ('duplicate', 'x', [('a', 1), ('a', 2), ('b', 1)])])

    def test_invalid_amounts_fail_even_when_equal(self):
        for bad in (None, '', ' 1', '1 ', '1,000', '1.001', '1e2', 'NaN',
                    '.5', '1.', '\u0661', 1.0):
            with self.subTest(bad=bad):
                self.assertEqual(brief(run([('x', bad)], [('x', bad)])), [
                    ('invalid', 'x', [('a', 1), ('b', 1)])])

    def test_invalid_ids_are_reported(self):
        for bad in (None, '', ' x'):
            with self.subTest(bad=bad):
                result = run([('x', '1'), (bad, '1')], [('x', '1')])
                self.assertEqual(brief(result), [
                    ('invalid', bad or '', [('a', 2)])])

    def test_unusable_input_is_rejected(self):
        good = {'a': [{'id': 'x', 'amt': '1'}],
                'b': [{'ref': 'x', 'total': '1'}]}
        cases = [
            ({}, CONFIG), (good, {}), (good, None),
            ({**good, 'b': []}, CONFIG),
            (good, {**CONFIG, 'right': ['b', 'ref']}),
            (good, {**CONFIG, 'right': ['b', 'typo', 'total']}),
            (good, {**CONFIG, 'right': CONFIG['left']}),
            (good, {**CONFIG, 'extra': []})]
        for rows, config in cases:
            with self.subTest(rows=rows, config=config):
                with self.assertRaises(ValueError):
                    reconcile(rows, config)


class CommandTest(unittest.TestCase):
    def call(self, right, columns=('Reference', 'Paid')):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(HERE / 'ledger.csv'), 'invoice_id', 'amount',
                         str(HERE / right), *columns])
        return code, out.getvalue()

    def test_failure_then_correction(self):
        code, out = self.call('payments.csv')
        self.assertEqual(code, 1)
        self.assertEqual([(f['kind'], f['id'])
                          for f in json.loads(out)['findings']],
                         [('changed', 'INV-1'), ('changed', 'INV-2')])
        code, out = self.call('payments_corrected.csv')
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)['ok'])

    def test_unreadable_file_is_an_error(self):
        self.assertEqual(self.call('absent.csv'), (2, ''))

    def test_same_file_under_other_names_is_rejected(self):
        columns = ('invoice_id', 'amount')
        with tempfile.TemporaryDirectory() as d:
            link = Path(d) / 'link.csv'
            link.symlink_to(HERE / 'ledger.csv')
            for alias in (Path('..') / HERE.name / 'ledger.csv', link):
                with self.subTest(alias=alias):
                    self.assertEqual(self.call(alias, columns), (2, ''))

    def test_malformed_csv_is_rejected(self):
        header = 'Reference,Paid'
        cases = {'short': [header, 'INV-1'], 'long': [header, 'INV-1,1,2'],
                 'quote': [header, 'INV-1,"1'],
                 'header': ['Reference,Paid,Paid', 'INV-1,1,1'],
                 'empty': []}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'bad.csv'
            for name, lines in cases.items():
                with self.subTest(name=name):
                    path.write_text(chr(10).join(lines))
                    self.assertEqual(self.call(path), (2, ''))

    def test_only_bounded_regular_files(self):
        with tempfile.TemporaryDirectory() as d:
            fifo = Path(d) / 'pipe'
            os.mkfifo(fifo)
            for path in (Path(d), fifo):
                with self.subTest(path=path):
                    self.assertEqual(self.call(path), (2, ''))
        with mock.patch('compare.MAX_BYTES', 8):
            self.assertEqual(self.call('payments_corrected.csv'), (2, ''))


if __name__ == '__main__':
    unittest.main()
