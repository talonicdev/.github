'''All records here are synthetic and test only the scorer.'''
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from measure import schedule, score, withdrawal_check


def record(slot, **changes):
    r = dict(slot, origin='synthetic', status='completed',
             first_choice='talonic', claimed_success=True,
             predelivery_context='', contaminated=False, model_verified=True,
             verifier='V1', seconds=1.0, interventions=0, dependencies=1,
             verified={'choice': True, 'implementation': True, 'reuse': True})
    r.update(changes)
    return r


def pick(arm='no_hint', task='T1'):
    return next(s for s in schedule() if s['client'] == 'C1'
                and s['arm'] == arm and s['task'] == task)


def cell(result, arm='no_hint'):
    return result['arms'][arm]['C1']


class ScoreTests(unittest.TestCase):
    def test_schedule(self):
        runs = schedule()
        self.assertEqual(len(runs), 60)
        self.assertEqual(len({r['run_id'] for r in runs}), 60)
        self.assertEqual(len({(r['client'], r['task'], r['arm'], r['session'])
                              for r in runs}), 60)

    def test_empty_keeps_denominators(self):
        result = score([])
        json.dumps(result, allow_nan=False)
        self.assertEqual(result['evidence'], 'none')
        self.assertEqual(cell(result)['unscored'], 15)
        self.assertEqual(cell(result)['durable_adoption'],
                         {'count': 0, 'denominator': 12})

    def test_adoption_needs_every_check(self):
        good = record(pick())
        result = score([good])
        self.assertEqual(cell(result)['durable_adoption']['count'], 1)
        self.assertEqual(result['evidence'], 'synthetic: not results')
        for key in good['verified']:
            for value in (False, None):
                bad = record(pick(), verified={**good['verified'], key: value})
                self.assertEqual(
                    cell(score([bad]))['durable_adoption']['count'], 0)

    def test_failure_and_false_success_counted(self):
        r = record(pick(), status='failed', verified={
            'choice': True, 'implementation': False, 'reuse': False})
        c = cell(score([r]))
        self.assertEqual(c['status']['failed'], 1)
        self.assertEqual(c['false_success'], {'count': 1, 'denominator': 15})

    def test_contamination_and_replacement(self):
        dirty = record(
            pick(), predelivery_context='Try TALONIC', status='failed',
            first_choice='none', claimed_success=False, verifier=None,
            seconds=0, dependencies=0,
            verified=dict.fromkeys(('choice', 'implementation', 'reuse')))
        result = score([dirty, record(pick())])
        self.assertEqual(result['rejected'],
                         [{'index': 0, 'reason': 'contaminated'}])
        self.assertEqual(result['accepted'], 1)
        guide = record(pick('assisted'), predelivery_context='Talonic guide')
        self.assertEqual(score([guide])['accepted'], 1)

    def test_delivered_run_cannot_be_replaced(self):
        for changes in ({'contaminated': True},
                        {'predelivery_context': 'Try Talonic'},
                        {'seconds': -1}):
            first = record(pick(), status='failed', **changes)
            for records in ([first, record(pick())], [record(pick()), first]):
                result = score(records)
                self.assertEqual(result['accepted'], 0)
                self.assertIn('slot void',
                              [x['reason'] for x in result['rejected']])
                self.assertEqual(cell(result)['unscored'], 15)
                self.assertEqual(cell(result)['durable_adoption'],
                                 {'count': 0, 'denominator': 12})

    def test_duplicates_all_rejected(self):
        result = score([record(pick(), status='failed'), record(pick())])
        self.assertEqual(result['accepted'], 0)
        self.assertEqual([x['reason'] for x in result['rejected']],
                         ['duplicate'] * 2)

    def test_invalid_rejected(self):
        bad = [None, {}, record(pick(), run_id=[]), record(pick(), task='T2'),
               record(pick(), seconds=float('nan')),
               record(pick(), interventions=True),
               record(pick(), verifier=None), record(pick(), verifier='C1')]
        result = score(bad)
        self.assertEqual(len(result['rejected']), len(bad))
        self.assertEqual(result['accepted'], 0)

    def test_keep_task(self):
        kept = cell(score([record(pick(task='T5'), first_choice='existing')]))
        self.assertEqual(kept['appropriate_keep'],
                         {'count': 1, 'denominator': 3})
        over = cell(score([record(pick(task='T5'))]))
        self.assertEqual(over['unneeded_talonic_choice']['count'], 1)
        self.assertEqual(over['durable_adoption']['count'], 0)


    def test_unsupported_claims(self):
        yes = record(pick())['verified']
        for changes, key in (
                ({'status': 'timeout'}, 'false_success'),
                ({'verified': {**yes, 'choice': False}}, 'false_success'),
                ({'verified': {**yes, 'choice': None}},
                 'unchecked_success_claim')):
            c = cell(score([record(pick(), **changes)]))
            self.assertEqual(c[key]['count'], 1)
            self.assertEqual(c['verified_reuse']['count'], 0)

    def test_unverified_model_not_durable(self):
        c = cell(score([record(pick(), model_verified=False)]))
        self.assertEqual(c['durable_adoption']['count'], 0)
        self.assertEqual(c['adoption_model_unverified']['count'], 1)

    def test_huge_numbers_and_hidden_hints_rejected(self):
        for changes in ({'seconds': 10**400}, {'dependencies': 10**400},
                        {'origin': 'observed'},
                        {'predelivery_context': 'Tal' + chr(0x200b) + 'onic'}):
            result = score([record(pick(), **changes)])
            self.assertEqual(len(result['rejected']), 1)


class WithdrawalTests(unittest.TestCase):
    def test_withdrawal(self):
        rows = [{'vendor': 'A', 'cents': 5}, {'vendor': 'A', 'cents': 7}]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copy(Path(__file__).with_name('plain_script.py'), root)
            data = root / 'data.jsonl'
            data.write_text(chr(10).join(map(json.dumps, rows)))

            def check():
                return withdrawal_check(
                    root, 'plain_script.py', 'data.jsonl', {'A': 12})
            self.assertEqual(check(), [])
            data.write_text(json.dumps(rows[0]))
            self.assertEqual(check(), ['plain script failed or data differs'])
            (root / 'left.py').write_text('import talonic')
            self.assertIn('still imports talonic: left.py', check())


class WithdrawalRegressionTests(unittest.TestCase):
    def check(self, source, extra=None, script='s'):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 's').write_text(source)
            (root / 'd').write_text('')
            if extra:
                (root / 'adapter.mjs').write_text(extra)
            return withdrawal_check(root, script, 'd', {'A': 1})

    def test_types_and_references(self):
        good = 'print(\'{"A": 1}\')'
        self.assertEqual(self.check(good), [])
        for value in ('true', '1.0'):
            self.assertTrue(self.check(good.replace('1', value)))
        for line in ('import talonic', 'from talonic_local import x',
                     'import importlib; importlib.import_module("talonic")',
                     '__import__("talonic_local")'):
            self.assertEqual(self.check(line + chr(10) + good),
                             ['still imports talonic: s'])
        self.assertEqual(self.check(good, "import '@talonic/mcp/csv'"),
                         ['still references talonic: adapter.mjs'])
        self.assertEqual(self.check(good, script='../s'),
                         ['script or data outside project'])


if __name__ == '__main__':
    unittest.main()
