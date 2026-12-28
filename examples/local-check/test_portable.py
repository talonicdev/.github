import os
import sqlite3
import stat
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

import portable
from portable import export_sql, read_sql

COLS = {"customers": ["id", "name", "balance"], "empty": ["id"]}
COUNTS = {"customers": 2, "empty": 0}
ROWS = {
    "customers": [
        {"id": "007", "name": "Zo\u00eb \u6771\u4eac \U0001f600", "balance": "10.00"},
        {"id": "7", "name": None, "balance": ""},
    ],
    "empty": [],
}


class PortableTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "out ?#.db"

    def export(self):
        export_sql(self.path, ROWS, COLS, COUNTS)

    def test_round_trip_private(self):
        self.export()
        self.assertEqual(read_sql(self.path, COLS, COUNTS), ROWS)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(list(self.dir.iterdir()), [self.path])
        with closing(sqlite3.connect(self.path)) as db:
            got = db.execute("SELECT id, typeof(id), typeof(name), balance FROM customers").fetchall()
        self.assertEqual(got, [("007", "text", "text", "10.00"), ("7", "text", "null", "")])

    def test_no_overwrite(self):
        self.path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(self.path.read_bytes(), b"keep")
        self.path.unlink()
        self.path.symlink_to(self.dir / "missing")
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertTrue(self.path.is_symlink())

    def test_no_overwrite_in_race(self):
        real = os.link

        def race(src, dst):
            Path(dst).write_bytes(b"winner")
            real(src, dst)

        with mock.patch("portable.os.link", race), self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(self.path.read_bytes(), b"winner")
        self.assertEqual(list(self.dir.iterdir()), [self.path])

    def test_bad_names(self):
        for cols in (["a", "A"], ["rowid"], ["sqlite_x"], ['a"b'], ["\u00e9"], ["a\n"], []):
            with self.subTest(cols=cols), self.assertRaises(ValueError):
                export_sql(self.path, {"t": []}, {"t": cols}, {"t": 0})
        with self.assertRaises(ValueError):
            export_sql(self.path, {"t": [], "T": []}, {"t": ["a"], "T": ["a"]}, {"t": 0, "T": 0})
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_bad_rows(self):
        for row in ({}, {"a": "x", "b": "y"}, {"a": 7}, {"a": b"x"}, {"a": "\ud800"}, {"a": "x\0"}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                export_sql(self.path, {"t": [row]}, {"t": ["a"]}, {"t": 1})
        for count in (0, 2, True, -1):
            with self.subTest(count=count), self.assertRaises(ValueError):
                export_sql(self.path, {"t": [{"a": "x"}]}, {"t": ["a"]}, {"t": count})
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_reader_rejects_changes(self):
        for sql in (
            "CREATE INDEX i ON customers(id)",
            "CREATE VIEW v AS SELECT 1",
            "CREATE TABLE extra(a TEXT)",
            "ALTER TABLE customers ADD COLUMN x TEXT",
            "PRAGMA user_version=1",
            "UPDATE customers SET id=x'00'",
            "DELETE FROM customers WHERE id='7'",
        ):
            with self.subTest(sql=sql):
                self.path.unlink(missing_ok=True)
                self.export()
                with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
                    db.execute(sql)
                with self.assertRaises(ValueError):
                    read_sql(self.path, COLS, COUNTS)

    def test_page_overhead_fits_file_limit(self):
        # Limits scaled by 256; about one 2040-byte row fits per 4 KiB page.
        rows = {"t": [{"a": "x" * 2040} for _ in range(514)]}
        cols, counts = {"t": ["a"]}, {"t": 514}
        with mock.patch.multiple(
            portable,
            MAX_BYTES=portable.MAX_BYTES >> 8,
            MAX_FILE=portable.MAX_FILE >> 8,
        ):
            export_sql(self.path, rows, cols, counts)
            self.assertEqual(read_sql(self.path, cols, counts), rows)

    def test_durable_remove_after_publication_error(self):
        with mock.patch('os.fsync', side_effect=[OSError(), None]) as sync:
            with self.assertRaises(OSError):
                self.export()
        self.assertEqual(sync.call_count, 2)
        self.assertFalse(self.path.exists())

    def test_reports_failed_rollback_sync(self):
        with mock.patch('os.fsync', side_effect=OSError()):
            with self.assertRaises(portable.PublicationUncertain):
                self.export()
        self.assertFalse(self.path.exists())

    def test_sidecar_rejected(self):
        Path(str(self.path) + "-wal").write_bytes(b"x")
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
