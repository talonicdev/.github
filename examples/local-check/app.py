'''Embedded usage example with fictional rows in one temporary project.

Keep app.py beside project.py and handoff.py, then run python3 app.py.
It runs once.py in a second process.
PASS is printed only after every check succeeds. Any failure exits nonzero.
'''
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import handoff
import project

HERE = Path(__file__).resolve().parent
QUESTION = 'Do bank and ledger amounts agree for every payment?'
CONFIG = {
    'left': ['bank', 'payment_id', 'amount'],
    'right': ['ledger', 'reference', 'total'],
}
def need(ok, message):
    if not ok:
        raise SystemExit('FAILED ' + message)


def main():
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        root = base / 'private'
        bank, ledger = base / 'bank.csv', base / 'ledger.csv'
        spec = {'bank': (bank, 'payment_id'), 'ledger': (ledger, 'reference')}

        bank.write_text('payment_id,amount\n007,40.00\n7,60.00\n')
        ledger.write_text('reference,total\n007,41.00\n7,60.00\n')
        first = project.refresh(root, spec)
        need(project.refresh(root, spec, first) == first, 'replay')

        ledger.write_text('reference,total\n007,40.00\n7,60.00\n')
        second = project.refresh(root, spec, first)
        need(second != first, 'correction')

        try:
            project.refresh(root, spec, first)
        except project.Stale:
            pass
        else:
            need(False, 'stale writer was accepted')

        version, rows = project.snapshot(root)
        need(version == second, 'version after stale writer')
        ids = [row['payment_id'] for row in rows['bank']]
        need(ids == ['007', '7'], 'exact IDs')
        need(rows['ledger'][0]['total'] == '40.00', 'corrected row')

        recipe = root / 'recipe.json'
        handoff.save(recipe, QUESTION, CONFIG, version, rows)
        done = subprocess.run(
            [sys.executable, '-IB', HERE / 'once.py', root],
            capture_output=True, text=True, timeout=60)
        need(done.returncode == 0, 'fresh process')
        need(done.stdout.strip() == 'PASS', 'fresh result')
    print('PASS')


if __name__ == '__main__':
    main()
