"""Experimental single-user evidence store. Python 3.10+, standard library only."""
import csv
import json
import os
from pathlib import Path
import sqlite3
import uuid


def _text(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("Expected a nonblank text ID or field name")
    return value


def _json(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)


class Conflict(Exception):
    """The snapshot changed. Read again before replacing it."""


class Store:
    """One trusted project per directory. Each write replaces a complete source."""

    def __init__(self, directory):
        root = Path(directory)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = root / "records.sqlite3"
        if root.is_symlink() or path.is_symlink():
            raise ValueError("Choose a private local directory without links")
        if os.name == "posix" and (root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid()):
            raise PermissionError("Use a new private subdirectory for this store")
        if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
            raise ValueError("Expected an ordinary private SQLite file")
        self._db = sqlite3.connect(path, timeout=5)
        try:
            self._db.execute("PRAGMA foreign_keys=ON")
            # Refuse unrelated SQLite files, even if a table happens to have our name.
            app = self._db.execute("PRAGMA application_id").fetchone()[0]
            if app != 0x544C3031:
                if app or self._db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise ValueError("Use a new private store directory")
                self._db.execute("PRAGMA application_id=0x544C3031")
            self._db.executescript("""
              CREATE TABLE IF NOT EXISTS tl_sources(
                name TEXT PRIMARY KEY, key_field TEXT NOT NULL, revision TEXT NOT NULL UNIQUE);
              CREATE TABLE IF NOT EXISTS tl_rows(
                source TEXT REFERENCES tl_sources(name), id TEXT NOT NULL,
                position INTEGER NOT NULL, body TEXT NOT NULL,
                PRIMARY KEY(source,id));
            """)
        except Exception:
            self.close()
            raise

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def sources(self):
        """Return {source: current_revision}. An empty source is still listed."""
        return dict(self._db.execute("SELECT name,revision FROM tl_sources ORDER BY name"))

    def replace(self, source, rows, *, key, expected=None, allow_empty=False):
        """Use expected=None only on first import. Preserve exact string IDs."""
        _text(source)
        _text(key)
        packed = {}
        size = 0
        for row in rows:
            if len(packed) >= 10000:
                raise ValueError("Maximum 10000 rows per source")
            if type(row) is not dict or not all(_text(k) for k in row):
                raise ValueError("Expected a record with text fields")
            ident = _text(row.get(key))
            if ident in packed:
                raise ValueError("Duplicate key in source")
            value = _json(row)
            size += len(value.encode("utf-8"))
            if size > 16 * 1024 * 1024:
                raise ValueError("Maximum 16 MiB of JSON per import")
            packed[ident] = value
        if not packed and not allow_empty:
            raise ValueError("Empty import requires allow_empty=True")
        with self._db as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT revision,key_field FROM tl_sources WHERE name=?", (source,)).fetchone()
            if expected != (prior[0] if prior else None):
                raise Conflict("Source revision changed or missing")
            if prior and prior[1] != key:
                raise Conflict("The identity field changed")
            version = uuid.uuid4().hex
            db.execute("""INSERT INTO tl_sources VALUES(?,?,?)
                ON CONFLICT(name) DO UPDATE SET revision=excluded.revision""", (source, key, version))
            db.execute("DELETE FROM tl_rows WHERE source=?", (source,))
            db.executemany("INSERT INTO tl_rows VALUES(?,?,?,?)",
                           ((source, k, i, v) for i, (k, v) in enumerate(packed.items(), 1)))
        return version

    def load_csv(self, source, path, *, key, expected=None, allow_empty=False):
        """A UTF-8 header followed by records. Keep all cell values as strings."""
        with open(path, encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader, [])
            if key not in header or len(set(header)) != len(header) or not all(_text(k) for k in header):
                raise ValueError("Missing or repeated header")
            rows = (dict(zip(header, values, strict=True)) for values in reader)
            return self.replace(source, rows, key=key, expected=expected, allow_empty=allow_empty)

    def trace(self, source, ident, *links):
        """Follow (local_field, target_source) through exact keys in one SQLite snapshot."""
        if any(not isinstance(link, tuple) or len(link) != 2 for link in links):
            raise ValueError("Each link needs a field and target source")
        if len(links) > 16:
            raise ValueError("At most 16 links")
        records = []
        with self._db as db:
            db.execute("BEGIN")
            for link in (*links, None):
                _text(source)
                _text(ident)
                row = db.execute("""SELECT s.revision,r.position,r.body FROM tl_sources s
                    LEFT JOIN tl_rows r ON r.source=s.name AND r.id=? WHERE s.name=?""",
                    (ident, source)).fetchone()
                if not row:
                    raise LookupError("Unknown source")
                if row[1] is None:
                    raise LookupError("Missing record")
                fields = json.loads(row[2])
                records.append({"source": source, "id": ident, "revision": row[0],
                                "record": row[1], "fields": fields})
                if link is not None:
                    field, source = link
                    ident = _text(fields.get(_text(field)))
        return records

    def current(self, records):
        """Recheck a trace against local inputs. This cannot confirm upstream freshness."""
        if not isinstance(records, list) or not records or len(records) > 17:
            return False
        with self._db as db:
            db.execute("BEGIN")
            for item in records:
                if not isinstance(item, dict):
                    return False
                if any(type(item.get(k)) is not str for k in ("source", "id", "revision")):
                    return False
                row = db.execute("""SELECT r.position,r.body FROM tl_sources s JOIN tl_rows r
                    ON r.source=s.name WHERE s.name=? AND r.id=? AND s.revision=?""",
                    (item["source"], item["id"], item["revision"])).fetchone()
                if not row or type(item.get("record")) is not int or row[0] != item["record"]:
                    return False
                try:
                    if row[1] != _json(item.get("fields")):
                        return False
                except (TypeError, ValueError):
                    return False
        return True
