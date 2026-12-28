"""Verify the reviewed single-file walkthrough in a fresh directory."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

examples = Path(__file__).resolve().parents[1] / 'examples'
source = (examples / 'local-check/compare.py').read_bytes()
guide = (examples / 'compare-python.md').read_text(encoding='utf-8')
if hashlib.sha256(source).hexdigest() not in guide:
    sys.exit('Check the single-file source revision and digest')
demo, cents, usage = [part.split('```')[0] for part in guide.split('```python\n')[1:]]
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root / 'talonic_compare.py').write_bytes(source)
    (root / 'example.py').write_text(demo + cents + usage + """
if not check('invoices.csv', 'bank.csv')['ok']:
    raise SystemExit('Expected matching files')
""")
    (root / 'invoices.csv').write_text('id,total\n007,10.00\n')
    (root / 'bank.csv').write_text('ref,paid\n007,10\n')
    result = subprocess.run([sys.executable, '-B', 'example.py'], cwd=root,
                            check=True, capture_output=True, text=True, timeout=10)
    if result.stdout.splitlines() != [
            "[{'source': 'invoices', 'record': 1}, {'source': 'bank', 'record': 2}]", 'MATCH']:
        sys.exit('Unexpected citations or correction result')
    print('Single-file comparison verified')
