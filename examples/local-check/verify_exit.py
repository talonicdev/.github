"""Check the exported fixture file using only the Python standard library.

Usage is python3 -I verify_exit.py EXPORT_PATH
Prints VERIFIED and exits zero only when schema, values and row order match.
"""
import os
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path

COLUMNS = {
    "ledger": ["invoice_id", "amount"],
    "payments": ["Reference", "Paid"],
}
ROWS = {
    "ledger": [("INV-1", "100.00"), ("INV-2", "250.50"), ("INV-3", "-20.00")],
    "payments": [("INV-2", "250.50"), ("INV-1", "100.00"), ("INV-3", "-20")],
}


def ddl(table):
    fields = ", ".join(f'"{c}" TEXT' for c in COLUMNS[table])
    return f'CREATE TABLE "{table}" ({fields})'


def problem(path):
    """Return a reason for failure, or None when everything matches."""
    if not stat.S_ISREG(os.lstat(path).st_mode):
        return "path is not a regular file"
    if any(os.path.lexists(path + s) for s in ("-journal", "-wal", "-shm")):
        return "a SQLite sidecar file is present"
    uri = Path(path).as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        found = db.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY name LIMIT 3"
        ).fetchall()
        # Exact definitions leave no room for indexes, foreign keys or extras.
        if found != [("table", t, t, ddl(t)) for t in sorted(COLUMNS)]:
            return "schema differs from the two expected tables"
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            return "integrity check failed"
        for table, cols in COLUMNS.items():
            fields = ", ".join(f'"{c}"' for c in cols)
            query = f'SELECT {fields} FROM "{table}" ORDER BY rowid LIMIT 4'
            if db.execute(query).fetchall() != ROWS[table]:
                return f"rows differ in {table}"
    return None


def main():
    if len(sys.argv) != 2:
        print("FAILED expected one export path", file=sys.stderr)
        return 2
    try:
        reason = problem(os.path.abspath(sys.argv[1]))
    except (OSError, ValueError, sqlite3.Error) as exc:
        reason = f"file could not be read ({type(exc).__name__})"
    if reason is not None:
        print(f"FAILED {reason}", file=sys.stderr)
        return 1
    print("VERIFIED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
