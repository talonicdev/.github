"""A customer selects original columns from their own local import.

No engine connection, automatic selection, link graph or SQL provided by callers.
"""
import os
import shutil
from pathlib import Path
import portable
import project


def leave(root, path, *, expected, columns, counts, revision=None):
    """Select named fields from the indicated snapshot into a new SQLite file."""
    root = Path(root).resolve()
    target = Path(path)
    if root in target.resolve().parents:
        raise ValueError('Choose a separate destination outside the project')
    with project.reading(root, revision=revision) as (version, rows):
        if version != expected:
            raise project.Stale('Recheck the source revision before export')
        selected = {t: [{k: row[k] for k in cols} for row in rows[t]]
                    for t, cols in columns.items()}
        portable.export_sql(target, selected, columns, counts)


def restore(path, new_root, *, columns, counts, keys):
    """Start an independent project. Explicit source ID columns are required."""
    rows = portable.read_sql(path, columns, counts)
    os.mkdir(new_root, mode=0o700)  # outside try: never remove an existing path
    try:
        return project.replace(new_root, rows, keys)
    except BaseException:
        shutil.rmtree(new_root)  # only the directory created above
        raise
