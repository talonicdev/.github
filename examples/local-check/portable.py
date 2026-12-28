"""Export caller-approved text rows to a fresh, private SQLite file.

Rows come only from the caller. No source database is ever opened.
"""
import os
import re
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

MAX_TABLES = 100
MAX_COLUMNS = 200
MAX_ROWS = 1_000_000
MAX_CELL = 1 << 20
MAX_BYTES = 256 << 20
MAX_FILE = 1 << 30  # allows for page overhead above MAX_BYTES
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
_ROWID = {"rowid", "oid", "_rowid_"}
_SIDECARS = ("-journal", "-wal", "-shm")


def _names(names, limit, what):
    if not 0 < len(names) <= limit:
        raise ValueError(f"{what}: need 1 to {limit} names")
    seen = set()
    for name in names:
        if type(name) is not str or not _IDENT.fullmatch(name):
            raise ValueError(f"{what}: unsafe identifier {name!r}")
        low = name.lower()
        if low.startswith("sqlite_") or low in _ROWID:
            raise ValueError(f"{what}: reserved identifier {name!r}")
        if low in seen:
            raise ValueError(f"{what}: ambiguous identifier {name!r}")
        seen.add(low)


def _contract(columns, counts):
    if type(columns) is not dict or type(counts) is not dict:
        raise ValueError("columns and counts must be dicts")
    _names(list(columns), MAX_TABLES, "tables")
    if set(columns) != set(counts):
        raise ValueError("columns and counts must name the same tables")
    for table, cols in columns.items():
        if type(cols) is not list:
            raise ValueError(f"{table}: columns must be a list")
        _names(cols, MAX_COLUMNS, table)
        if type(counts[table]) is not int or counts[table] < 0:
            raise ValueError(f"{table}: count must be a non-negative int")
    if sum(counts.values()) > MAX_ROWS:
        raise ValueError("too many rows")


def _check_rows(rows, columns, counts):
    if type(rows) is not dict or set(rows) != set(columns):
        raise ValueError("rows must match the contracted tables")
    total = 0
    for table, items in rows.items():
        if type(items) is not list or len(items) != counts[table]:
            raise ValueError(f"{table}: row count mismatch")
        want = set(columns[table])
        for row in items:
            if type(row) is not dict or set(row) != want:
                raise ValueError(f"{table}: row fields do not match contract")
            for value in row.values():
                if value is None:
                    continue
                if type(value) is not str or "\0" in value:
                    raise ValueError(f"{table}: values must be NUL-free str or None")
                try:
                    size = len(value.encode("utf-8"))
                except UnicodeEncodeError:
                    size = None
                if size is None:  # raised here so no exception carries the cell
                    raise ValueError(f"{table}: invalid Unicode")
                total += size
                if size > MAX_CELL or total > MAX_BYTES:
                    raise ValueError(f"{table}: data too large")


def _ddl(table, cols):
    return f'CREATE TABLE "{table}" (' + ", ".join(f'"{c}" TEXT' for c in cols) + ")"


def _no_sidecars(path):
    if any(os.path.lexists(path + suffix) for suffix in _SIDECARS):
        raise ValueError("SQLite sidecar file exists beside path")


def export_sql(path, rows, columns, counts):
    """Create path atomically with mode 0600. Never replaces anything."""
    _contract(columns, counts)
    _check_rows(rows, columns, counts)
    path = os.path.abspath(os.fsdecode(path))
    if os.path.lexists(path):
        raise FileExistsError(path)
    _no_sidecars(path)
    parent = os.path.dirname(path)
    with _staging(parent, ".portable-") as work:
        tmp = os.path.join(work, "export.db")
        os.close(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(tmp, isolation_level=None)) as db:
            db.execute("BEGIN")
            for table, cols in columns.items():
                db.execute(_ddl(table, cols))
                marks = ",".join("?" * len(cols))
                db.executemany(
                    f'INSERT INTO "{table}" VALUES ({marks})',
                    (tuple(row[c] for c in cols) for row in rows[table]),
                )
            db.execute("COMMIT")
        if read_sql(tmp, columns, counts) != rows:
            raise ValueError("readback mismatch")
        _publish(tmp, path, parent)


class PublicationUncertain(OSError):
    """Inspect the destination and staging folder before any retry."""

    def __init__(self):
        super().__init__("Final state unknown. Check the destination and private staging folder.")


@contextmanager
def _staging(parent, prefix):
    stage = tempfile.TemporaryDirectory(prefix=prefix, dir=parent)
    try:
        yield stage.name
    finally:
        try:
            stage.cleanup()
        except OSError:
            raise PublicationUncertain() from None


def _publish(tmp, path, parent):
    """Link one verified file in a private, cooperative directory."""
    fd = os.open(parent, os.O_RDONLY)
    try:
        os.link(tmp, path)  # refuses to overwrite an existing destination
        try:
            os.fsync(fd)
        except BaseException:
            try:
                if not os.path.samestat(os.lstat(tmp), os.lstat(path)):
                    raise PublicationUncertain()
                os.unlink(path)
                os.fsync(fd)
            except OSError:
                raise PublicationUncertain() from None
            raise
    finally:
        # The read-only directory descriptor carries no pending writes.
        try:
            os.close(fd)
        except OSError:
            pass


def read_sql(path, columns, counts):
    """Read a trusted export, rejecting anything outside the contract.

    Checks schema, counts and types, not authenticity: a later valid text
    edit is accepted.
    """
    _contract(columns, counts)
    path = os.path.abspath(os.fsdecode(path))
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("not a regular file")
    if not 0 < info.st_size <= MAX_FILE:
        raise ValueError(f"file size must be 1 to {MAX_FILE} bytes")
    _no_sidecars(path)
    uri = Path(path).as_uri() + "?mode=ro&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            return _read(db, columns, counts)
    except sqlite3.Error as exc:
        raise ValueError(f"invalid export: {exc}") from exc


def _read(db, columns, counts):
    db.execute("PRAGMA trusted_schema=OFF")
    found = db.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master LIMIT ?",
        (MAX_TABLES + 1,),
    ).fetchall()
    want = {("table", t, t, _ddl(t, c)) for t, c in columns.items()}
    if len(found) != len(want) or set(found) != want:
        raise ValueError("unexpected schema")
    for pragma in ("user_version", "application_id", "freelist_count"):
        if db.execute(f"PRAGMA {pragma}").fetchone()[0] != 0:
            raise ValueError(f"unexpected {pragma}")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("integrity check failed")
    result = {}
    for table, cols in columns.items():
        if db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0] != counts[table]:
            raise ValueError(f"{table}: row count mismatch")
        fields = ", ".join(f'"{c}"' for c in cols)
        query = f'SELECT {fields} FROM "{table}" ORDER BY rowid'
        result[table] = [dict(zip(cols, row)) for row in db.execute(query)]
    _check_rows(result, columns, counts)
    return result
