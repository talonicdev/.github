import copy
import itertools
import json
import subprocess
import sys
import unittest
from pathlib import Path

from discover import CAPABILITIES, PIN, TASKS, route

MANIFEST = json.loads(
    (Path(__file__).resolve().parent / 'implementation.json').read_text('utf-8'))


def name(task, *caps):
    return route(task, list(caps), MANIFEST)['route']


class DiscoverTest(unittest.TestCase):
    def test_routes(self):
        for want, task, caps in (
                ('kit_compare', 'compare', ('kit', 'python')),
                ('native_compare', 'compare', ('python',)),
                ('single_file_compare', 'compare', ('python','single_file')),
                ('package_compare', 'compare', ('node', 'package')),
                ('kit_persist', 'persist', ('kit', 'python')),
                ('workspace_read', 'search', ('connected', 'approved_read')),
                ('sample_offline', 'sample', ('node',)),
                ('sample_public', 'sample', ('connected', 'approved_read')),
                ('kit_sample', 'sample', ('kit', 'python')),
                ('kit_sample', 'sample', CAPABILITIES),
                ('kit_readers', 'readers', ('kit', 'python')),
                ('kit_readers', 'readers', CAPABILITIES),
                ('readers_simulation', 'readers', ('connected', 'approved_read'))):
            with self.subTest(want):
                self.assertEqual(name(task, *caps), want)

    def test_partial_capabilities_block(self):
        for task, caps in (
                ('compare', ('kit',)), ('compare', ('node',)),
                ('compare', ('package',)), ('persist', ('python',)),
                ('persist', ('node', 'package')), ('search', ('connected',)),
                ('search', ('approved_read',)), ('sample', ('python',)),
                ('sample', ('connected',)), ('sample', ('approved_read',)),
                ('readers', ('connected',)), ('readers', ('approved_read',)),
                ('readers', ('kit',)), ('readers', ('python',))):
            with self.subTest(task=task, caps=caps):
                self.assertEqual(name(task, *caps), 'blocked')

    def test_every_combination_is_actionable(self):
        before = copy.deepcopy(MANIFEST)
        for task in TASKS:
            for size in range(len(CAPABILITIES) + 1):
                for caps in itertools.combinations(CAPABILITIES, size):
                    out = route(task, list(caps), MANIFEST)
                    self.assertEqual(set(out), {'route', 'next', 'proof', 'limits'})
                    for value in out.values():
                        self.assertIsInstance(value, str)
                        self.assertTrue(value.strip())
                    if not {'connected', 'approved_read'} <= set(caps):
                        self.assertNotIn('https://', out['next'])
        self.assertEqual(MANIFEST, before)

    def test_kit_commands_run(self):
        for script, tasks, words in (
                ('demo.py', ('sample',),
                 ('independent_sql_rows', '6', 'restore', 'PASS')),
                ('trust.py', ('readers',), ('simulation_pass', 'release', 'blocked'))):
            for task in tasks:
                out = route(task, ['kit', 'python'], MANIFEST)
                self.assertTrue(out['next'].endswith('run: python3 -IB ' + script))
            run = subprocess.run(
                [sys.executable, '-IB', script], cwd=Path(__file__).resolve().parent,
                capture_output=True, text=True, timeout=60)
            for word in words:
                self.assertIn(word, run.stdout, script + ': ' + run.stderr)

    def test_real_compare_and_handoff(self):
        opts = ['kit','python']
        line = route('compare',opts,MANIFEST)['next'].splitlines()[1].split()
        self.assertEqual(line, 'python3 -IB compare.py ledger.csv invoice_id amount payments.csv Reference Paid'.split())
        run = subprocess.run([sys.executable,*line[1:]], cwd=Path(__file__).resolve().parent,
                             capture_output=True,text=True,timeout=10)
        self.assertEqual(run.returncode,1)
        self.assertEqual(len(json.loads(run.stdout)['findings']),2)
        step = route('persist',opts,MANIFEST)['next']
        for command in ('local.py refresh','local.py baseline','once.py'):
            self.assertIn(command,step)

    def test_install_is_only_a_request(self):
        out = route('compare', [], MANIFEST)
        self.assertIn('approval to install ' + PIN, out['next'])
        self.assertNotIn('npm install', out['next'])

    def test_bad_inputs(self):
        for task, caps in (('delete', []), (None, []), ('compare', 'kit'),
                           ('compare', ['root']), ('compare', [[]])):
            with self.subTest(task=task, caps=caps):
                with self.assertRaises(ValueError):
                    route(task, caps, MANIFEST)

    def test_changed_manifest_is_rejected(self):
        for path, value in (
                ('version', True),
                ('embed.dependency', '@talonic/mcp@latest'),
                ('inspect.dependency', '@talonic/mcp@0.1.182'),
                ('workspace.url', 'https://example.com/mcp'),
                ('embed.verify.run', ['sh', '-c', 'true']),
                ('sample.offline.files', [])):
            with self.subTest(path):
                bad = copy.deepcopy(MANIFEST)
                *parents, last = path.split('.')
                node = bad
                for part in parents:
                    node = node[part]
                node[last] = value
                with self.assertRaises(ValueError):
                    route('compare', [], bad)
        for bad in (None, [], {}):
            with self.assertRaises(ValueError):
                route('compare', [], bad)


    def test_whole_manifest_is_pinned(self):
        self.assertEqual(name('sample'), 'blocked')  # The reviewed manifest passes.

        def fake_source(m):
            m['embed']['verify']['source'] = "console.log('import_ok')"

        def no_source(m):
            del m['embed']['verify']['source']

        def script_digest(m):
            m['sample']['offline']['files'][0]['sha256'] = '0' * 64

        def changed_expect(m):
            m['sample']['offline']['expect']['property'] = 'PRP-0'

        def added_expect(m):
            m['sample']['offline']['expect']['extra'] = 1

        def unrouted_text(m):
            m['scope'] += ' '

        def not_json(m):
            m['extra'] = object()

        for change in (fake_source, no_source, script_digest, changed_expect,
                       added_expect, unrouted_text, not_json):
            with self.subTest(change.__name__):
                bad = copy.deepcopy(MANIFEST)
                change(bad)
                with self.assertRaisesRegex(ValueError, 'digest'):
                    route('compare', ['node', 'package'], bad)


if __name__ == '__main__':
    unittest.main()
