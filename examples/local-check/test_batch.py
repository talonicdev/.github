'''Contract tests for project.refresh_batch, using fictional rows.'''
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import project

KEYS = {'ledger': 'invoice_id', 'payments': 'reference'}
DATA = {
    1: {'ledger': b'invoice_id,amount,note\n007,40.00,a\n7,60.00,b\n',
        'payments': b'reference,paid\n007,40.00\n7,60.00\n'},
    2: {'ledger': b'invoice_id,amount,note\n007,40.00,c\n7,60.00,d\n',
        'payments': b'reference,paid\n007,45.00\n7,60.00\n'},
}
ERRORS = (ValueError, TypeError, RuntimeError, OSError)
CHILD = '''import sys
import project
try:
    project.snapshot(sys.argv[1], revision=1)
except project.Blocked:
    sys.exit(9)
'''


class BatchTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'root'
        self.put(1)

    def path(self, source):
        return self.base / f'{source}.csv'

    def put(self, data, *sources):
        for source in sources or KEYS:
            self.path(source).write_bytes(DATA[data][source])

    def spec(self, data):
        return {s: (self.path(s), key, hashlib.sha256(DATA[data][s]).hexdigest())
                for s, key in KEYS.items()}

    def batch(self, revision, spec):
        return project.refresh_batch(self.root, lambda: (revision, spec),
                                     expected=project.version(self.root))

    def refused(self, call):
        before = project.version(self.root)
        with self.assertRaises(ERRORS) as caught:
            call()
        self.assertNotIsInstance(caught.exception, (project.Stale, project.Busy))
        self.assertEqual(before, project.version(self.root))

    def blocked(self, call):
        self.refused(call)
        with self.assertRaises(project.Blocked):
            project.snapshot(self.root, revision=getattr(self, "approved", 1))

    def accepted(self, revision, data):
        version = self.batch(revision, self.spec(data))
        self.approved = revision
        self.assertEqual(version, project.snapshot(self.root, revision=revision)[0])
        return version

    def test_mixed_revision_blocks_fresh_reader_until_retry(self):
        v1 = self.accepted(1, 1)
        self.put(2, 'ledger')
        self.blocked(lambda: self.batch(2, self.spec(2)))
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(
            [str(Path(project.__file__).resolve().parent)]
            + [p for p in sys.path if p]))
        done = subprocess.run([sys.executable, '-c', CHILD, str(self.root)],
                              env=env, capture_output=True, timeout=60)
        self.assertEqual(9, done.returncode, done.stderr)
        self.put(2)
        self.assertNotEqual(v1, self.accepted(2, 2))
        rows = project.snapshot(self.root, revision=2)[1]
        self.assertEqual(['007', '7'], [r['reference'] for r in rows['payments']])
        self.assertEqual('45.00', rows['payments'][0]['paid'])

    def test_uncertain_publication_leaves_readers_blocked(self):
        from unittest.mock import patch
        self.accepted(1, 1)
        # Re-importing identical bytes only syncs the marker and its removal.
        with patch.object(project, '_sync_dir', side_effect=[None, OSError(), None]):
            with self.assertRaises(OSError):
                self.batch(1, self.spec(1))
        with self.assertRaises(project.Blocked):
            project.snapshot(self.root, revision=1)
        self.accepted(1, 1)

    def test_identical_retry_keeps_version(self):
        v1 = self.accepted(1, 1)
        self.assertEqual(v1, self.accepted(1, 1))

    def test_missing_file_or_manifest(self):
        def no_manifest():
            raise FileNotFoundError('manifest')
        self.accepted(1, 1)
        self.blocked(lambda: project.refresh_batch(
            self.root, no_manifest, expected=project.version(self.root)))
        self.accepted(1, 1)
        self.path('payments').unlink()
        self.blocked(lambda: self.batch(1, self.spec(1)))
        self.put(1)
        self.accepted(1, 1)

    def test_hash_covers_raw_bytes(self):
        self.accepted(1, 1)
        raw = DATA[1]['payments'].replace(b'\n', b'\r\n')
        self.path('payments').write_bytes(raw)
        self.blocked(lambda: self.batch(1, self.spec(1)))
        self.put(1)
        self.accepted(1, 1)

    def test_lower_or_reused_revision(self):
        self.put(2)
        v2 = self.accepted(2, 2)
        self.put(1)
        for revision in (1, 2):
            with self.subTest(revision):
                self.blocked(lambda: self.batch(revision, self.spec(1)))
        self.put(2)
        self.assertEqual(v2, self.accepted(2, 2))

    def test_revision_advances_when_rows_do_not(self):
        self.accepted(1, 1)
        self.accepted(2, 1)
        self.blocked(lambda: self.batch(1, self.spec(1)))
        self.accepted(2, 1)

    def test_changed_key_or_dropped_source(self):
        self.accepted(1, 1)
        changed, dropped = self.spec(1), self.spec(1)
        path, _, digest = changed['ledger']
        changed['ledger'] = (path, 'note', digest)
        del dropped['payments']
        for revision, bad in ((2, changed), (4, dropped)):
            with self.subTest(revision):
                self.blocked(lambda: self.batch(revision, bad))
                self.accepted(revision + 1, 1)

    def test_malformed_revision_or_hash(self):
        self.accepted(1, 1)
        for revision in (0, -1, True, 2.0, '2', None):
            with self.subTest(revision=revision):
                self.blocked(lambda: self.batch(revision, self.spec(1)))
        for tail in (('',), (None,), ()):
            with self.subTest(tail=tail):
                bad = self.spec(1)
                bad['ledger'] = bad['ledger'][:2] + tail
                self.blocked(lambda: self.batch(1, bad))
        self.accepted(1, 1)

    def plain_writes(self):
        plain = {s: (self.path(s), key) for s, key in KEYS.items()}
        rows = {'ledger': [{'invoice_id': '1'}], 'payments': [{'reference': '1'}]}
        now = project.version(self.root)
        return (lambda: project.refresh(self.root, plain, now),
                lambda: project.refresh_from(self.root, lambda: plain, now),
                lambda: project.replace(self.root, rows, KEYS, now))

    def test_plain_writes_forbidden_after_success_and_failure(self):
        self.accepted(1, 1)
        for write in self.plain_writes():
            self.refused(write)
        self.accepted(1, 1)
        self.put(2, 'ledger')
        self.blocked(lambda: self.batch(2, self.spec(2)))
        for write in self.plain_writes():
            self.blocked(write)
        self.put(2)
        self.accepted(2, 2)

    def test_failed_first_batch_still_forbids_plain_writes(self):
        self.put(2, 'ledger')
        self.blocked(lambda: self.batch(1, self.spec(1)))
        self.assertIsNone(project.version(self.root))
        for write in self.plain_writes():
            self.blocked(write)
        self.put(1)
        self.accepted(1, 1)

    def test_plain_root_cannot_become_batch(self):
        self.plain_writes()[0]()
        self.refused(lambda: self.batch(1, self.spec(1)))

    def test_stale_writer_changes_nothing(self):
        v1 = self.accepted(1, 1)
        self.put(2)
        with self.assertRaises(project.Stale):
            project.refresh_batch(self.root, lambda: (2, self.spec(2)))
        self.assertEqual(v1, project.snapshot(self.root, revision=1)[0])


if __name__ == '__main__':
    unittest.main()
