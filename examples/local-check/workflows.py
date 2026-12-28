"""Small fictional exercises. Verify all examples without contacting a service."""
import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import migration
import project

NAMES = ('payables','statement','purchasing','shipment','sales','renewal',
         'migration_check','stock','report','exceptions')


def evaluate(case, rows):
    """Cite the rows in this small example, never include a withheld record."""
    decision = case.evaluate(rows)
    evidence = [] if decision == 'WITHHOLD' else [
        {'source': t, 'record': pos, 'id': row[case.KEYS[t]]}
        for t in sorted(rows) for pos,row in enumerate(rows[t],1)]
    return dict(decision=decision, evidence=evidence)


def exercise(name, folder):
    if name not in NAMES:
        raise ValueError('unknown example')
    case = importlib.import_module('cases.' + name)
    root = folder / 'records'
    missing = 0

    def expect(rows, expected):
        verdict = evaluate(case, rows)
        if verdict['decision'] != expected or bool(verdict['evidence']) != (expected != 'WITHHOLD'):
            raise RuntimeError(f'{name} expected {expected}, got {verdict["decision"]}')
        return verdict

    initial = project.replace(root,case.BEFORE,case.KEYS)
    before = expect(project.snapshot(root)[1],'REVIEW')
    corrected = project.replace(root,case.AFTER,case.KEYS,initial)
    if initial == corrected:
        raise RuntimeError('same revision')
    after = expect(project.snapshot(root)[1],'CLEAR')
    for t, values in case.AFTER.items():
        absent = dict(case.AFTER)
        del absent[t]
        expect(absent,'WITHHOLD')
        missing += 1
        for field in values[0]:
            partial = copy.deepcopy(case.AFTER)
            del partial[t][0][field]
            expect(partial, 'WITHHOLD')
            missing += 1
    expect(case.AMBIGUOUS,'WITHHOLD')
    for bad in [None,True,0,'',[],{},[None]]:
        expect(bad,'WITHHOLD')
    # Only the fictional source fields declared by this fixture.
    columns = {t:list(v[0]) for t,v in case.AFTER.items()}
    counts = {t:len(v) for t,v in case.AFTER.items()}
    db = folder/'exit.sqlite'
    target = folder/'fresh'
    migration.leave(root,db,expected=corrected,columns=columns,counts=counts)
    migration.restore(db,target,columns=columns,counts=counts,keys=case.KEYS)
    restored = project.snapshot(target)[1]
    if restored != case.AFTER or expect(restored,'CLEAR') != after:
        raise RuntimeError('independent import changed rows or outcome')
    return dict(workflow=name,question=case.QUESTION,before=before,after=after,
                missing_checks=missing,ambiguity='WITHHOLD',restored_rows=sum(counts.values()))


def run():
    reports = []
    for name in NAMES:
        with tempfile.TemporaryDirectory() as d:
            reports.append(exercise(name, Path(d)))
    return {'fictional': True, 'cases': reports}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
