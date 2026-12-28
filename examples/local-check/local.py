"""One-shot, offline operations on customer CSVs in a trusted POSIX directory."""
import argparse
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import client
import handoff
import migration
import portable
import project


def _document(spec_file):
    with spec_file.open('rb') as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError('oversized spec')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=client._unique)


def _sources(spec_file):
    spec = {}
    for table, entry in _document(spec_file).items():
        if set(entry) != {'csv','key'}:
            raise ValueError('expected file and key')
        spec[table] = (spec_file.parent / entry['csv'],entry['key'])
    return spec


def run(op, root, spec_file, path=None):
    if op == 'refresh' and path is None:
        project.refresh_from(root, lambda: _sources(spec_file), expected=project.version(root))
        return 'IMPORTED'
    doc = _document(spec_file)
    if op in ('export','verify','restore'):
        required = {'columns','counts'} | ({'keys'} if op == 'restore' else set())
        if set(doc) != required or path is None:
            raise ValueError('expected export contract and database path')
        if op == 'restore':
            migration.restore(path,root,**doc)
            return 'RESTORED'
        if op == 'export':
            migration.leave(root,path,expected=project.version(root),**doc)
            return 'EXPORTED'
        with project.reading(root) as (_, rows):
            actual = portable.read_sql(path,**doc)
            for t, cols in doc['columns'].items():
                if actual[t] != [{k:r[k] for k in cols} for r in rows[t]]:
                    raise ValueError('export differs from source')
        return 'VERIFIED'
    if path is not None:
        raise ValueError('unexpected path')
    if op == 'baseline':
        if set(doc) != {'question','config'}:
            raise ValueError('invalid recipe')
        with project.reading(root) as (version, rows):
            handoff.save(root/'recipe.json',doc['question'],doc['config'],version,rows)
        return 'SAVED'
    raise ValueError('invalid operation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('op',choices=('refresh','baseline','export','verify','restore'))
    parser.add_argument('root',type=Path)
    parser.add_argument('spec',type=Path)
    parser.add_argument('database',type=Path,nargs='?')
    args = parser.parse_args()
    try:
        print(run(args.op,args.root.absolute(),args.spec,args.database))
    except FileExistsError:
        sys.exit('EXISTS. Use a fresh path. Nothing will be replaced.')
    except project.Stale:
        sys.exit('STALE. Review the current batch before retrying.')
    except project.Blocked:
        sys.exit('BLOCKED. Retry the complete refresh before reading.')
    except Exception:
        sys.exit('INVALID. Check paths, permissions, selected fields, counts and inputs. Retry the complete operation.')
