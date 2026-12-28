import copy
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import handoff

CONFIG = {'left': ['bank', 'id', 'amount'], 'right': ['ledger', 'ref', 'total']}
ROWS = {
    'bank': [{'id': 'a', 'amount': '40.00'}, {'id': 'b', 'amount': '60.00'}],
    'ledger': [{'ref': 'a', 'total': '40.00'}, {'ref': 'b', 'total': '60.00'}],
}


class HandoffTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.path = os.path.join(temp.name, 'recipe.json')
        self.rows = copy.deepcopy(ROWS)

    def save(self, path=None):
        handoff.save(path or self.path, 'Do they agree?', CONFIG, 'v1', self.rows)

    def check(self, version='v1'):
        return handoff.check(self.path, version, self.rows)

    def test_pass_and_recompute_every_run(self):
        self.save()
        self.assertEqual(self.check(), 'PASS')
        with mock.patch('handoff.reconcile', wraps=handoff.reconcile) as spy:
            self.check()
            self.check()
        self.assertEqual(spy.call_count, 2)

    def test_unchanged_difference(self):
        self.rows['ledger'][0]['total'] = '41.00'
        self.save()
        self.assertEqual(self.check(), 'DIFFERENT')

    def test_compensating_change_needs_new_baseline(self):
        self.save()
        with open(self.path, 'rb') as handle:
            before = handle.read()
        for source, field in (('bank', 'amount'), ('ledger', 'total')):
            self.rows[source][0][field] = '50.00'
            self.rows[source][1][field] = '50.00'
        self.assertEqual(self.check(), 'CHANGED')
        self.assertEqual(self.check(), 'CHANGED')
        with open(self.path, 'rb') as handle:
            self.assertEqual(handle.read(), before)
        with self.assertRaises(FileExistsError):
            self.save()
        fresh = os.path.join(self.dir, 'new.json')
        self.save(fresh)
        self.assertEqual(handoff.check(fresh, 'v1', self.rows), 'PASS')

    def test_version(self):
        self.save()
        self.assertEqual(self.check('v2'), 'CHANGED')
        self.assertEqual(self.check(' '), 'INVALID')

    def test_missing_evidence(self):
        self.assertEqual(self.check(), 'INVALID')
        self.save()
        del self.rows['bank'][0]['amount']
        self.assertEqual(self.check(), 'INVALID')
        del self.rows['bank']
        self.assertEqual(self.check(), 'INVALID')

    def test_private_minimal_recipe(self):
        self.save()
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        with open(self.path) as handle:
            text = handle.read()
        self.assertEqual(set(json.loads(text)), handoff.KEYS)
        self.assertEqual(len(json.loads(text)['index']['bank']), 2)
        self.assertNotIn('40.00', text)
        os.chmod(self.path, 0o644)
        self.assertEqual(self.check(), 'INVALID')

    def test_edited_recipe(self):
        self.save()
        with open(self.path) as handle:
            recipe = json.load(handle)
        recipe['question'] = 'Something else?'
        with open(self.path, 'w') as handle:
            json.dump(recipe, handle)
        self.assertEqual(self.check(), 'INVALID')

    def test_own_guards_without_compare(self):
        left = CONFIG['left']
        cases = (
            ({'bank': [], 'ledger': []}, CONFIG),
            ({**self.rows, 'ledger': []}, CONFIG),
            (self.rows, {'left': left, 'right': left}),
            (self.rows, {'left': left, 'right': ['bank', 'id', 'other']}),
        )
        good = {'ok': True, 'findings': []}
        with mock.patch('handoff.reconcile', return_value=good):
            for rows, config in cases:
                with self.subTest(config=config), self.assertRaises(ValueError):
                    handoff.save(self.path, 'Agree?', config, 'v1', rows)
                self.assertFalse(os.path.exists(self.path))
            self.save()
            self.rows['ledger'] = []
            self.assertEqual(self.check(), 'INVALID')

    def test_save_refuses_what_reconcile_refuses(self):
        with mock.patch('handoff.reconcile', side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.save()
        self.assertFalse(os.path.exists(self.path))

    def test_exit_codes_distinct_from_crash(self):
        self.rows['ledger'][0]['total'] = '41.00'
        self.save()
        source = os.path.join(self.dir, 'rows.json')
        with open(source, 'w') as handle:
            json.dump(self.rows, handle)
        alone = os.path.join(self.dir, 'handoff.py')
        shutil.copy(handoff.__file__, alone)  # no compare.py beside it
        for script, version, code, output in (
            (handoff.__file__, 'v1', 4, 'DIFFERENT'),
            (handoff.__file__, 'v2', 5, 'CHANGED'),
            (alone, 'v1', 1, ''),
        ):
            with self.subTest(code=code):
                done = subprocess.run(
                    [sys.executable, '-E', script, self.path, version, source],
                    capture_output=True, text=True, timeout=30)
                self.assertEqual((done.returncode, done.stdout.strip()), (code, output))

    def test_bounds(self):
        self.save()
        with mock.patch('handoff.MAX_ROWS', 3):
            self.assertEqual(self.check(), 'INVALID')

    def test_fresh_process_prints_only_status(self):
        self.save()
        source = os.path.join(self.dir, 'rows.json')
        with open(source, 'w') as handle:
            json.dump(self.rows, handle)

        def run():
            done = subprocess.run(
                [sys.executable, handoff.__file__, self.path, 'v1', source],
                capture_output=True, text=True, timeout=30)
            return done.returncode, done.stdout.strip(), done.stderr

        self.assertEqual(run(), (0, 'PASS', ''))
        os.unlink(source)
        self.assertEqual(run(), (3, 'INVALID', ''))


if __name__ == '__main__':
    unittest.main()
