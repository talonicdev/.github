import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import project as p


class ProjectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.root = self.dir / 'root'
        self.put('a', 'id,name', '007,Ann', '7,Bob')
        self.put('b', 'code,qty', 'x,1')
        self.spec = {s: (self.dir / f'{s}.csv', k)
                     for s, k in (('a', 'id'), ('b', 'code'))}

    def put(self, source, *lines):
        text = chr(10).join(lines) + chr(10)
        (self.dir / f'{source}.csv').write_text(text, encoding='utf-8')

    def test_import_replay_correction_second_process(self):
        self.assertIsNone(p.version(self.root))
        v1 = p.refresh(self.root, self.spec)
        self.assertEqual(['007', '7'],
                         [r['id'] for r in p.snapshot(self.root)[1]['a']])
        self.assertEqual(v1, p.refresh(self.root, self.spec, v1))
        self.put('a', 'id,name', '007,Anne', '7,Bob')
        v2 = p.refresh(self.root, self.spec, v1)
        self.assertNotEqual(v1, v2)
        code = ('import json, sys, project; '
                'print(json.dumps(project.snapshot(sys.argv[1])))')
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(
            [str(Path(p.__file__).resolve().parent)] + [x for x in sys.path if x]))
        out = subprocess.run([sys.executable, '-c', code, str(self.root)],
                             env=env, check=True, capture_output=True, text=True)
        seen, rows = json.loads(out.stdout)
        self.assertEqual(v2, seen)
        self.assertEqual('Anne', rows['a'][0]['name'])

    def test_partial_failure_blocks_until_full_retry(self):
        v1 = p.refresh(self.root, self.spec)
        self.put('a', 'id,name', '007,Changed')
        self.put('b', 'code,qty', 'x,1,extra')
        with self.assertRaises(ValueError):
            p.refresh(self.root, self.spec, v1)
        with self.assertRaises(p.Blocked):
            p.snapshot(self.root)
        self.assertEqual(v1, p.version(self.root))
        self.put('b', 'code,qty', 'x,2')
        v2 = p.refresh(self.root, self.spec, v1)
        self.assertEqual(v2, p.snapshot(self.root)[0])

    def test_failed_first_import_recovers(self):
        self.put('b', 'code,qty', 'x,1', 'x,2')
        with self.assertRaises(ValueError):
            p.refresh(self.root, self.spec)
        self.assertIsNone(p.version(self.root))
        with self.assertRaises(p.Blocked):
            p.snapshot(self.root)
        self.put('b', 'code,qty', 'x,1')
        p.refresh(self.root, self.spec)
        p.snapshot(self.root)

    def test_stale_writer_changes_nothing_even_after_revert(self):
        one, two = {'s': [{'id': '1'}]}, {'s': [{'id': '2'}]}
        keys = {'s': 'id'}
        v1 = p.replace(self.root, one, keys)
        v2 = p.replace(self.root, two, keys, v1)
        v3 = p.replace(self.root, one, keys, v2)
        for old in (None, v1, v2):
            with self.assertRaises(p.Stale):
                p.replace(self.root, two, keys, old)
        self.assertEqual((v3, one), p.snapshot(self.root))

    def test_roundtrip_with_none(self):
        rows = {'s': [{'id': '01', 'note': None}, {'id': '1', 'note': ''}]}
        v1 = p.replace(self.root, rows, {'s': 'id'})
        got = p.snapshot(self.root)[1]
        self.assertEqual(rows, got)
        self.assertEqual(v1, p.replace(self.root, got, {'s': 'id'}, v1))

    def test_dropped_source_or_changed_key_refused(self):
        v1 = p.refresh(self.root, self.spec)
        for bad in ({'a': self.spec['a']},
                    dict(self.spec, a=(self.spec['a'][0], 'name'))):
            with self.assertRaises(ValueError):
                p.refresh(self.root, bad, v1)
            with self.assertRaises(p.Blocked):
                p.snapshot(self.root)
        self.assertEqual(v1, p.refresh(self.root, self.spec, v1))
        p.snapshot(self.root)


    def test_bad_csv_batches_block_then_recover(self):
        v1 = p.refresh(self.root, self.spec)

        def refused(spec, reason):
            with self.assertRaisesRegex(ValueError, reason):
                p.refresh(self.root, spec, v1)
            with self.assertRaises(p.Blocked):
                p.snapshot(self.root)
            self.assertEqual(v1, p.version(self.root))

        wide = ','.join(['id'] + [f'f{i}' for i in range(256)])
        for reason, *lines in (('missing key', 'wrong'),
                               ('no data rows', 'id,name'),
                               ('nonblank', 'id, ', '1,x'),
                               ('too many fields', wide)):
            with self.subTest(reason):
                self.put('a', *lines)
                refused(self.spec, reason)
        self.put('a', 'id,name', '007,Ann', '7,Bob')
        refused({}, 'spec')
        refused(dict(self.spec, c=self.spec['a']), 'twice')
        self.assertEqual(v1, p.refresh(self.root, self.spec, v1))
        self.assertEqual(2, len(p.snapshot(self.root)[1]['a']))

    def test_symlinked_control_files_refused(self):
        for name in (p.STATE, p.MARKER, p.LOCK, p.STATE + '.tmp'):
            with self.subTest(name):
                root = self.dir / ('r-' + name)
                v1 = p.replace(root, {'s': [{'id': '1'}]}, {'s': 'id'})
                victim, path = self.dir / ('v-' + name), root / name
                if path.exists():
                    path.rename(victim)
                else:
                    victim.write_text('keep')
                before = victim.read_bytes()
                path.symlink_to(victim)
                with self.assertRaises(OSError):
                    p.replace(root, {'s': [{'id': '2'}]}, {'s': 'id'}, v1)
                self.assertEqual(before, victim.read_bytes())

    def test_reading_holds_lock_and_never_creates_it(self):
        v1 = p.refresh(self.root, self.spec)
        lock = self.root / p.LOCK
        flags = p.fcntl.LOCK_EX | p.fcntl.LOCK_NB
        with open(lock, 'rb') as f:
            with p.reading(self.root) as (seen, _):
                self.assertEqual(v1, seen)
                with self.assertRaises(BlockingIOError):
                    p.fcntl.flock(f, flags)
            p.fcntl.flock(f, flags)
        lock.unlink()
        for read in (p.snapshot, p.version):
            with self.assertRaises(p.Blocked):
                read(self.root)
        self.assertFalse(lock.exists())


if __name__ == '__main__':
    unittest.main()
