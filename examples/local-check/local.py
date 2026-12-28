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


def _sources(parent, entries, *, batch=False):
    spec = {}
    fields = {'csv', 'key', 'sha256'} if batch else {'csv', 'key'}
    for table, entry in entries.items():
        if not isinstance(entry, dict) or set(entry) != fields:
            raise ValueError('unexpected source fields')
        item = parent / entry['csv'], entry['key']
        spec[table] = (*item, entry['sha256']) if batch else item
    return spec


def _batch(path):
    doc = _document(path)
    if set(doc) != {'revision', 'sources'}:
        raise ValueError('missing revision or sources')
    return doc['revision'], _sources(path.parent, doc['sources'], batch=True)


def run(op, root, spec_file, path=None, revision=None):
    if revision is not None and op not in ('export','verify','baseline'):
        raise ValueError('revision applies only to export, verify and baseline')
    if op in ('refresh', 'refresh-batch') and path is None:
        previous = project.version(root)
        if op == 'refresh-batch':
            project.refresh_batch(root, lambda: _batch(spec_file), expected=previous)
        else:
            project.refresh_from(root, lambda: _sources(spec_file.parent, _document(spec_file)), expected=previous)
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
            migration.leave(root,path,expected=project.version(root),revision=revision,**doc)
            return 'EXPORTED'
        with project.reading(root, revision=revision) as (_, rows):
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
        with project.reading(root, revision=revision) as (version, rows):
            handoff.save(root/'recipe.json',doc['question'],doc['config'],version,rows)
        return 'SAVED'
    raise ValueError('invalid operation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('op',choices=('refresh','refresh-batch','baseline','export','verify','restore'))
    parser.add_argument('root',type=Path)
    parser.add_argument('spec',type=Path)
    parser.add_argument('database',type=Path,nargs='?')
    parser.add_argument('--revision',type=int,help='Require this exact producer revision')
    args = parser.parse_args()
    try:
        print(run(args.op,args.root.absolute(),args.spec,args.database,args.revision))
    except portable.PublicationUncertain:
        sys.exit('UNCERTAIN. Inspect the destination and private staging folder before any retry.')
    except FileExistsError:
        sys.exit('EXISTS. Use a fresh path. Nothing will be replaced.')
    except project.Stale:
        sys.exit('STALE. Review the current batch before retrying.')
    except project.Blocked:
        sys.exit('BLOCKED. Retry the complete refresh before reading.')
    except Exception:
        sys.exit('INVALID. Check paths, permissions, selected fields, counts and inputs. Retry the complete operation.')
