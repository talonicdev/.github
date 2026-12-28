"""Cross-process behavior of the second reader. No network or accounts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import client
import handoff
import local
import portable
import project

HERE = Path(__file__).resolve().parent
CONFIG = {'left':['ledger','id','amount'], 'right':['payments','id','amount'],
          'same':[['currency','unit']]}
CHECK = {'action':'check'}


class SecondReader(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / 'project'
        self.path = self.root / 'recipe.json'
        self.manifest = self.base / 'manifest.json'
        self.sources = {}
        for name, currency in [('ledger','currency'),('payments','unit')]:
            data = f'id,amount,{currency}\nCONFIDENTIAL,40,EUR\n007,60,EUR\n'
            (self.base / name).write_text(data)
            self.sources[name] = {'csv':name, 'key':'id', 'sha256':hashlib.sha256(data.encode()).hexdigest()}
        self.publish(1)
        self.import_batch()
        self.original = project.version(self.root)
        handoff.save(self.path, 'Same?', CONFIG, *project.snapshot(self.root, revision=1))

    def publish(self, revision):
        self.manifest.write_text(json.dumps({'revision':revision, 'sources':self.sources}))

    def import_batch(self):
        return local.run('refresh-batch', self.root, self.manifest)

    def verify(self, revision):
        done = subprocess.run([sys.executable,'-IB',HERE/'once.py',self.root,
                               '--revision',str(revision)], capture_output=True,
                              text=True, timeout=15)
        return done.returncode, done.stdout.strip()

    def test_receipt_and_positions_have_no_ids(self):
        self.assertEqual(self.verify(1), (0,'PASS'))
        before = self.path.read_bytes()
        self.assertNotIn(b'CONFIDENTIAL', before)
        new = b'id,amount,unit\nCONFIDENTIAL,40,USD\n007,60,EUR\n'
        self.sources['payments']['sha256'] = hashlib.sha256(new).hexdigest()
        self.publish(2)
        with self.assertRaises(ValueError):
            self.import_batch()
        self.assertEqual(self.verify(1), (1,'BLOCKED'))
        self.publish(1)
        with self.assertRaises(ValueError):
            self.import_batch()
        (self.base/'payments').write_bytes(new)
        self.publish(2)
        self.import_batch()
        report = handoff.explain(self.path, *project.snapshot(self.root, revision=2))
        self.assertEqual(report['current'], 'DIFFERENT')
        self.assertEqual(report['status'], 'CHANGED')
        self.assertEqual(report['findings'], 1)
        self.assertEqual(report['positions'], [
            {'source':'payments','kind':'modified','before':1,'after':1}])
        self.assertNotIn('CONFIDENTIAL', json.dumps(report))
        self.assertNotIn('USD', json.dumps(report))
        self.assertEqual(self.verify(2), (5,'CHANGED'))
        self.assertEqual(self.verify(1), (1,'BLOCKED'))
        self.assertEqual(self.path.read_bytes(), before)

    def test_unavailable_manifest_does_not_authorize_an_old_revision(self):
        self.manifest.unlink()
        with self.assertRaises(FileNotFoundError):
            self.import_batch()
        self.publish(1)
        self.import_batch()  # a complete older retry says nothing about revision 2
        for action in ('status', 'check', 'explain'):
            for revision in (None, 2):
                reply = client.call(self.root, {'action': action}, revision=revision)
                self.assertEqual(reply['error']['code'], 'BLOCKED')
        with self.assertRaises(project.Blocked):
            project.snapshot(self.root)
        done = subprocess.run([sys.executable,'-IB',HERE/'once.py',self.root],
                              capture_output=True, text=True, timeout=15)
        self.assertEqual((done.returncode, done.stdout.strip()), (1,'BLOCKED'))
        self.assertEqual(self.verify(2), (1,'BLOCKED'))
        self.assertEqual(self.verify(1), (0,'PASS'))

    def test_failed_newer_revision_cannot_replay_older_manifest(self):
        earlier = self.manifest.read_bytes()
        self.sources['payments']['sha256'] = '0'*64
        self.publish(2)
        with self.assertRaises(ValueError):
            self.import_batch()
        self.manifest.write_bytes(earlier)
        with self.assertRaises(ValueError):
            self.import_batch()
        self.assertEqual(self.verify(1), (1,'BLOCKED'))

    def test_stale_writer_does_not_satisfy_expected_revision(self):
        with self.assertRaises(project.Stale):
            project.refresh_batch(self.root, lambda: (2,{}))
        self.assertEqual(self.verify(2), (1,'BLOCKED'))
        self.assertEqual(self.verify(1), (0,'PASS'))

    def test_local_reads_refuse_an_unmet_revision(self):
        self.publish(2)
        with patch.object(project, 'LOCK_TIMEOUT', 0), project.reading(self.root, revision=1):
            with self.assertRaises(project.Busy):
                self.import_batch()
        contract, question = self.base/'contract.json', self.base/'question.json'
        contract.write_text(json.dumps(
            {'columns':{'ledger':['id','amount']}, 'counts':{'ledger':2}}))
        question.write_text(json.dumps({'question':'Same?', 'config':CONFIG}))
        target = self.base/'out.sqlite'
        for op, doc, path in (('export',contract,target),
                              ('verify',contract,target),
                              ('baseline',question,None)):
            with self.subTest(op), self.assertRaises(project.Blocked):
                local.run(op, self.root, doc, path, revision=2)
        self.assertFalse(target.exists())
        self.assertEqual(
            local.run('export', self.root, contract, target, revision=1), 'EXPORTED')
        self.assertEqual(
            local.run('verify', self.root, contract, target, revision=1), 'VERIFIED')

    def test_missing_manifest_blocks_all_readers(self):
        self.manifest.unlink()
        with self.assertRaises(FileNotFoundError):
            self.import_batch()
        for action in ('status','check','explain'):
            self.assertEqual(client.call(self.root,{'action':action},revision=1)['error']['code'], 'BLOCKED')

    def test_legacy_recipe_keeps_status_but_has_no_positions(self):
        recipe = json.loads(self.path.read_text())
        del recipe['index'], recipe['seal']
        recipe['seal'] = handoff._digest(recipe)
        self.path.write_text(json.dumps(recipe))
        self.assertEqual(self.verify(1), (0,'PASS'))
        self.assertIsNone(client.call(self.root,{'action':'explain'},revision=1)['result']['changes'])

    def test_independent_database_not_left_on_sync_failure(self):
        target = self.base/'db'
        with patch.object(portable.os, 'fsync', side_effect=OSError):
            with self.assertRaises(OSError):
                portable.export_sql(target, {'t':[{'k':'x'}]}, {'t':['k']}, {'t':1})
        self.assertFalse(target.exists())

    def test_index_for_two_complete_sources(self):
        rows = {name:[{'id':str(i),'amount':'0'} for i in range(10000)]
                for name in ('a','b')}
        config = {'left':['a','id','amount'], 'right':['b','id','amount']}
        fresh = self.base/'full'
        handoff.save(fresh,'Agree?',config,'v1',rows)
        self.assertEqual(handoff.check(fresh,'v1',rows),'PASS')
        rows['b'][-1]['amount']='1'
        self.assertEqual(handoff.explain(fresh,'v2',rows)['positions'][0]['after'],10000)
