"""Cross-module tests. All writes are confined to disposable private directories."""
import json
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import client, handoff, migration, project, workflows
from demo import CONFIG, KEYS

HERE=Path(__file__).resolve().parent


class Integration(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d=Path(d.name).resolve()
        self.p=self.d/'live'
        self.db=self.d/'exit.sqlite'

    def command(self,*args,ok=True):
        proc=subprocess.run([sys.executable,'-IB',HERE/'local.py',*args],cwd=self.d,
                            capture_output=True,text=True,timeout=15)
        self.assertEqual(proc.returncode==0,ok,proc.stderr)
        return proc.stdout.strip()

    def test_bad_spec_blocks_saved_result(self):
        self.command('refresh',self.p,HERE/'sources.json')
        self.command('baseline',self.p,HERE/'baseline.json')
        for bad in (None, '{', '{"ledger":{},"ledger":{}}'):
            spec = self.d/'broken.json'
            if bad is not None:
                spec.write_text(bad)
            self.command('refresh',self.p,spec,ok=False)
            self.assertEqual(client.call(self.p,{'action':'check'})['error']['code'],'BLOCKED')
            self.command('refresh',self.p,HERE/'sources.json')
            self.assertEqual(client.call(self.p,{'action':'check'})['result']['status'],'PASS')

    def test_selective_portability(self):
        rows={'people':[{'id':'007','name':'Jüri','price':'1.00','note':None,
                         'private':'UNSELECTED-CANARY'}],
              'notes':[{'id':'hide','body':'PRIVATE-ROW-CANARY'}]}
        v=project.replace(self.p,rows,{'people':'id','notes':'id'})
        cols={'people':['id','name','price','note']}
        cfg=dict(columns=cols,counts={'people':1})
        migration.leave(self.p,self.db,expected=v,**cfg)
        raw=self.db.read_bytes()
        for word in (b'CANARY',b'private',b'notes',b'tl_rows',b'revision',v.encode()):
            self.assertNotIn(word,raw)
        self.assertEqual(self.db.stat().st_mode & 0o077,0)
        db=sqlite3.connect(self.db)
        self.addCleanup(db.close)
        self.assertEqual(db.execute('SELECT type,name FROM sqlite_master').fetchall(),[('table','people')])
        self.assertEqual(db.execute('PRAGMA foreign_key_list(people)').fetchall(),[])
        self.assertEqual(db.execute('SELECT * FROM people').fetchall(),[('007','Jüri','1.00',None)])
        fresh=self.d/'restored'
        with self.assertRaises((ValueError,KeyError)):
            migration.restore(self.db,fresh,keys={'people':'missing'},**cfg)
        self.assertFalse(fresh.exists())
        migration.restore(self.db,fresh,keys={'people':'id'},**cfg)
        self.assertEqual(project.snapshot(fresh)[1]['people'][0]['note'],None)
        with self.assertRaises(FileExistsError):
            migration.restore(self.db,fresh,keys={'people':'id'},**cfg)
        self.assertEqual(project.snapshot(fresh)[1]['people'][0]['id'],'007')
        with self.assertRaises(project.Stale):
            migration.leave(self.p,self.d/'bad',expected='stale',**cfg)
        self.assertFalse((self.d/'bad').exists())

    def test_cli_roundtrip_and_tamper(self):
        self.assertEqual(self.command('refresh',self.p,HERE/'sources.json'),'IMPORTED')
        self.assertEqual(self.command('baseline',self.p,HERE/'baseline.json'),'SAVED')
        self.assertEqual(self.command('export',self.p,HERE/'export.json',self.db),'EXPORTED')
        self.assertEqual(self.command('verify',self.p,HERE/'export.json',self.db),'VERIFIED')
        other=self.d/'other'
        self.assertEqual(self.command('restore',other,HERE/'restore.json',self.db),'RESTORED')
        self.assertEqual(project.snapshot(self.p)[1],project.snapshot(other)[1])
        self.assertFalse((other/'recipe.json').exists())
        db=sqlite3.connect(self.db)
        with db:
            db.execute("UPDATE ledger SET amount='0.00'")
        db.close()
        self.command('verify',self.p,HERE/'export.json',self.db,ok=False)
        self.command('export',self.p,HERE/'export.json',self.db,ok=False)

    def test_hardlink_cannot_truncate(self):
        self.p.mkdir(mode=0o700)
        victim=self.d/'existing'
        victim.write_bytes(b'preserve')
        os.link(victim,self.p/'invalid')
        with self.assertRaises(PermissionError):
            project.replace(self.p,{'x':[{'id':'x'}]},{'x':'id'})
        self.assertEqual(victim.read_bytes(),b'preserve')

    def test_ten_examples(self):
        self.assertEqual(len(workflows.run()['cases']),10)

    def test_real_node(self):
        def node(expected):
            subprocess.run(['node',HERE/'test_real.mjs',self.p,sys.executable,expected],
                           cwd=self.d,timeout=25,check=True)
        for expected,name in [('PASS','payments_corrected.csv'),('DIFFERENT','payments.csv')]:
            self.p=self.d/expected
            spec={'ledger':(HERE/'ledger.csv','invoice_id'),'payments':(HERE/name,'Reference')}
            v=project.refresh(self.p,spec)
            handoff.save(self.p/'recipe.json','Match?',CONFIG,*project.snapshot(self.p))
            node(expected)
        v=project.refresh(self.p,{'ledger':spec['ledger'],'payments':(HERE/'payments_corrected.csv','Reference')},v)
        node('CHANGED')
        with self.assertRaises(ValueError):
            project.refresh(self.p,{},v)
        node('BLOCKED')
