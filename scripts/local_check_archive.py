"""Pack only tracked example sources, or verify exact bytes without extracting."""
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
folder = root / 'examples'
archive = folder / 'local-check.zip'
paths = subprocess.check_output(['git', 'ls-files', '-z', '--', 'local-check'], cwd=folder).decode().split('\0')[:-1]
if not paths or any(Path(p).suffix not in {'.csv','.py','.sh','.json','.md','.mjs'} for p in paths):
    sys.exit('Check the tracked local-check sources before packaging')
if sys.argv[1:] == ['--build']:
    with zipfile.ZipFile(archive, 'w') as bundle:
        for name in sorted(paths):
            path = folder / name
            if path.is_symlink():
                sys.exit('Unexpected link')
            bundle.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
elif sys.argv[1:]:
    sys.exit('Pass --build to regenerate, or no arguments to verify')
with zipfile.ZipFile(archive) as bundle:
    if bundle.namelist() != sorted(paths):
        sys.exit('Archive file list differs')
    for name in paths:
        if bundle.read(name) != (folder / name).read_bytes():
            sys.exit('Archive differs at '+name)
print(hashlib.sha256(archive.read_bytes()).hexdigest())
