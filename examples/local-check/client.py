"""A read-only local adapter. A successful call can still report a difference."""
import json
from pathlib import Path
import sys
if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import handoff
import project


def _error(code, recovery):
    return {'ok': False, 'error': {'code': code, 'recovery': recovery}}


def call(root, request, *, revision=None):
    if (type(request) is not dict or set(request) != {'action'}
            or request['action'] not in ('status', 'check', 'explain')):
        return _error('REQUEST', 'Send exactly one action, status, check or explain.')
    try:
        root = Path(root)
        if not root.is_absolute() or not root.is_dir():
            return _error('MISSING', 'Choose an absolute path to a completed local import.')
        with project.reading(root, revision=revision) as (version, rows):
            if request['action'] == 'explain':
                report = handoff.explain(root / 'recipe.json', version, rows)
                return {'ok': True, 'result': {k: report[k] for k in (
                    'status', 'current', 'changedSources', 'findings', 'changes')}}
            status = 'READY'
            if request['action'] == 'check':
                status = handoff.check(root / 'recipe.json', version, rows)
                if status not in ('PASS', 'DIFFERENT', 'CHANGED'):
                    return _error('INVALID', 'Verify the recipe, required columns and source files.')
            return {'ok': True, 'result': {'status': status}}
    except project.Blocked:
        return _error('BLOCKED', 'Refresh all inputs together. For verified batches supply the exact producer revision.')
    except Exception:
        return _error('INVALID', 'Check the private project, permissions and recipe.')


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError('duplicate keys')
    return result


if __name__ == '__main__':
    try:
        raw = sys.stdin.buffer.read(1025)
        revision = None
        if len(sys.argv) == 4 and sys.argv[2] == '--revision' and sys.argv[3].isascii() and sys.argv[3].isdecimal():
            revision = int(sys.argv[3])
        elif len(sys.argv) != 2:
            raise ValueError('invalid request')
        if len(raw) > 1024:
            raise ValueError('invalid request')
        reply = call(sys.argv[1], json.loads(raw.decode('utf8'), object_pairs_hook=_unique), revision=revision)
    except Exception:
        reply = _error('REQUEST', 'Send a single small JSON request on stdin.')
    print(json.dumps(reply))
    sys.exit(0 if reply['ok'] else 1)
