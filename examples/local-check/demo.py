"""One fictional project, two processes, full refresh and a portable SQL exit."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare
import handoff
import migration
import project

CONFIG = {'left':['ledger','invoice_id','amount'], 'right':['payments','Reference','Paid']}
COLUMNS = {t:[k,v] for t,k,v in CONFIG.values()}
COUNTS = {t:3 for t in COLUMNS}
KEYS = {t:k for t,k,v in CONFIG.values()}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def verify(root, status, code):
    child = subprocess.run([sys.executable,'-IB',HERE/'once.py',root],
                           cwd=root.parent, text=True, capture_output=True, timeout=15)
    require((child.returncode, child.stdout.strip()) == (code,status), 'Unexpected check result')


def run(folder):
    root, table, exit_db = folder/'project', folder/'input.csv', folder/'customer.sqlite'
    shutil.copyfile(HERE/'payments_corrected.csv', table)
    spec = {'ledger':(HERE/'ledger.csv','invoice_id'), 'payments':(table,'Reference')}
    first = project.refresh(root,spec)
    with project.reading(root) as (version, rows):
        handoff.save(root/'recipe.json', 'Does each amount agree?', CONFIG, version, rows)
    require(project.refresh(root,spec,first)==first, 'Unexpected version change')
    verify(root,'PASS',0)
    shutil.copyfile(HERE/'payments.csv', table)
    second = project.refresh(root,spec,first)
    verify(root,'CHANGED',5)
    result = compare.reconcile(project.snapshot(root)[1],CONFIG)
    require([r['kind'] for r in result['findings']]==['changed','changed'], 'Offsetting errors missed')
    rows = project.snapshot(root)[1]
    totals = [sum(Decimal(r[v]) for r in rows[t]) for t,k,v in CONFIG.values()]
    require(totals[0]==totals[1], 'Totals differ')
    table.write_text('Reference,Paid\nINV-1,2\nINV-1,3\n', encoding='utf8')
    try:
        project.refresh(root,spec,second)
    except ValueError:
        pass
    else:
        raise RuntimeError('Duplicate IDs accepted')
    verify(root,'BLOCKED',1)
    shutil.copyfile(HERE/'payments_corrected.csv',table)
    final = project.refresh(root,spec,second)
    verify(root,'CHANGED',5)
    current = project.snapshot(root)[1]
    require(compare.reconcile(current,CONFIG)['ok'], 'Correction not applied')
    migration.leave(root, exit_db, expected=final, columns=COLUMNS, counts=COUNTS)
    # No project on the import path and no external site packages.
    sql = """import sqlite3,sys,json
db = sqlite3.connect(sys.argv[1])
print(json.dumps({table: [list(row) for row in db.execute('SELECT * FROM '+table+' ORDER BY rowid')]
                  for table in ('ledger','payments')}))"""
    out = subprocess.run([sys.executable,'-ISB','-c',sql,exit_db],check=True,
                         cwd=folder,capture_output=True,timeout=10)
    expected = {t:[[row[k] for k in cols] for row in current[t]] for t,cols in COLUMNS.items()}
    require(json.loads(out.stdout)==expected, 'Independent read failed')
    restored = folder/'restored'
    migration.restore(exit_db,restored,columns=COLUMNS,counts=COUNTS,keys=KEYS)
    require(project.snapshot(restored)[1]==current, 'Restore mismatch')
    return {'fictional':True,'replay':'PASS','errors_with_equal_totals':len(result['findings']),
            'failed_import':'BLOCKED','corrected':'MATCH','old_baseline':'CHANGED',
            'independent_sql_rows':sum(COUNTS.values()), 'restore':'PASS'}


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(run(Path(folder))))
