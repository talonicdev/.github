import tempfile
import unittest
from pathlib import Path

import handoff

CONFIG = {'left': ['ledger', 'id', 'amount'], 'right': ['payments', 'id', 'amount']}


def table(*ids):
    return [{'id': i, 'amount': '40'} for i in ids]


class UnindexableTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'recipe.json'
        self.clean = {'ledger': table('A', 'B'), 'payments': table('A', 'B')}

    def save(self, rows):
        handoff.save(self.path, 'Same?', CONFIG, 'v1', rows)

    def test_new_duplicate_is_changed_with_evidence(self):
        self.save(self.clean)
        rows = {**self.clean, 'payments': table('A', 'B', 'A')}
        report = handoff.explain(self.path, 'v2', rows)
        self.assertEqual((report['status'], report['current']), ('CHANGED', 'DIFFERENT'))
        self.assertEqual(report['changedSources'], ['payments'])
        self.assertIsNone(report['changes'])
        self.assertIsNone(report['positions'])
        self.assertEqual(report['evidence'], [{'kind': 'duplicate', 'records': [
            {'source': 'ledger', 'record': 1},
            {'source': 'payments', 'record': 1},
            {'source': 'payments', 'record': 3}]}])

    def test_baseline_with_unusable_ids(self):
        for extra in ('A', ''):
            with self.subTest(extra=extra):
                self.path.unlink(missing_ok=True)
                rows = {**self.clean, 'payments': table('A', 'B', extra)}
                self.save(rows)
                self.assertEqual(handoff.check(self.path, 'v1', rows), 'DIFFERENT')
                report = handoff.explain(self.path, 'v2', self.clean)
                self.assertEqual((report['status'], report['current']),
                                 ('CHANGED', 'MATCH'))
                self.assertIsNone(report['changes'])

    def test_index_fits_at_row_limit(self):
        ids = [str(i) for i in range(handoff.MAX_ROWS // 2)]
        rows = {'ledger': table(*ids), 'payments': table(*ids)}
        self.save(rows)
        self.assertEqual(handoff.check(self.path, 'v1', rows), 'PASS')


if __name__ == '__main__':
    unittest.main()
