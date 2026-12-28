"""Checks that an exported file stands alone as ordinary SQLite."""
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import local
import portable
import project

COLUMNS = {"ledger": ["invoice_id", "amount", "reference"]}
COUNTS = {"ledger": 4}
SELECTED = [
    ["007", "99.00", " A-1 "],
    ["7", "100.00", None],
    ["0010", "250.50", "a-1"],
    ["10", "-20.00", ""],
]
SOURCE = {
    "ledger": [
        dict(zip(COLUMNS["ledger"], row),
             private_note=f"PRIVATE-7f3a-{n}", parent_ref=f"RELATION-91c2-{n}")
        for n, row in enumerate(SELECTED)
    ],
    "account_links": [{"link_id": "LINK-55d0", "target_ref": "TARGET-66e1"}],
}
KEYS = {"ledger": "invoice_id", "account_links": "link_id"}

# Runs in a separate isolated interpreter with no project modules available.
READER = """
import json, sqlite3, sys
from pathlib import Path
db = sqlite3.connect(Path(sys.argv[1]).as_uri() + '?mode=ro', uri=True)
print(json.dumps({
    'objects': db.execute('SELECT type, name FROM sqlite_master').fetchall(),
    'fields': [r[1] for r in db.execute('PRAGMA table_info(ledger)')],
    'links': db.execute('PRAGMA foreign_key_list(ledger)').fetchall(),
    'rows': db.execute('SELECT * FROM ledger ORDER BY rowid').fetchall(),
}))
db.close()
"""


class IndependentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.root = self.dir / "project"
        self.version = project.replace(self.root, SOURCE, KEYS)
        self.spec = self.contract("export.json", COUNTS)
        self.path = self.dir / "customer.sqlite"
        self.assertEqual(
            "EXPORTED", local.run("export", self.root, self.spec, self.path))

    def contract(self, name, counts):
        spec = self.dir / name
        spec.write_text(json.dumps({"columns": COLUMNS, "counts": counts}),
                        encoding="utf-8")
        return spec

    def verify(self, path, spec=None):
        return local.run("verify", self.root, spec or self.spec, path)

    def query(self, sql):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(sql).fetchall()

    def altered(self, sql):
        copy = self.dir / "copy.sqlite"
        shutil.copyfile(self.path, copy)
        with closing(sqlite3.connect(copy)) as db:
            self.assertEqual(1, db.execute(sql).rowcount)
            db.commit()
        return copy

    def test_plain_sqlite_reads_exact_rows(self):
        away = self.dir / "away"
        away.mkdir()
        copy = away / "only.sqlite"
        shutil.copyfile(self.path, copy)
        out = subprocess.run(
            [sys.executable, "-I", "-S", "-c", READER, str(copy)],
            cwd=away, check=True, capture_output=True, text=True, timeout=30)
        self.assertEqual({
            "objects": [["table", "ledger"]],
            "fields": COLUMNS["ledger"],
            "links": [],
            "rows": SELECTED,
        }, json.loads(out.stdout))
        self.assertEqual(self.path.read_bytes(), copy.read_bytes())

    def test_text_amounts_need_decimal(self):
        # Documents the pitfall. These SQL answers are numerically wrong.
        wrong = self.query(
            "SELECT invoice_id FROM ledger WHERE amount > 100 ORDER BY rowid")
        self.assertEqual([("007",), ("7",), ("0010",)], wrong)
        self.assertEqual([("99.00",)], self.query("SELECT max(amount) FROM ledger"))
        self.assertEqual(
            [("real",)], self.query("SELECT typeof(sum(amount)) FROM ledger"))
        rows = [(k, Decimal(v)) for k, v in
                self.query("SELECT invoice_id, amount FROM ledger")]
        self.assertEqual(["0010"], [k for k, v in rows if v > 100])
        self.assertEqual(Decimal("250.50"), max(v for _, v in rows))
        self.assertEqual(Decimal("429.50"), sum(v for _, v in rows))

    def test_unselected_content_absent_from_bytes(self):
        data = self.path.read_bytes()
        self.assertIn(b"250.50", data)  # control, values are searchable
        private = {"private_note", "parent_ref", "account_links",
                   str(self.root), self.version}
        private.update(SOURCE["account_links"][0])
        private.update(SOURCE["account_links"][0].values())
        for row in SOURCE["ledger"]:
            private.update((row["private_note"], row["parent_ref"]))
        for text in private:
            with self.subTest(text=text):
                self.assertNotIn(text.encode("utf-8"), data)

    def test_null_and_padding_stay_distinct(self):
        def ids(where):
            return self.query(f"SELECT invoice_id FROM ledger WHERE {where}")
        self.assertEqual([("7",)], ids("reference IS NULL"))
        self.assertEqual([("10",)], ids("reference = ''"))
        self.assertEqual([("007",)], ids("reference = ' A-1 '"))
        self.assertEqual([], ids("reference = 'A-1'"))
        self.assertEqual([("007",)], ids("invoice_id = '007'"))
        self.assertEqual([("7",)], ids("invoice_id = '7'"))

    def test_altered_copy_rejected(self):
        self.assertEqual("VERIFIED", self.verify(self.path))
        for sql in (
            "UPDATE ledger SET amount='250.51' WHERE invoice_id='0010'",
            "UPDATE ledger SET invoice_id='07' WHERE invoice_id='007'",
            "UPDATE ledger SET reference='' WHERE reference IS NULL",
            "UPDATE ledger SET reference='A-1' WHERE invoice_id='007'",
        ):
            with self.subTest(sql=sql):
                copy = self.altered(sql)
                portable.read_sql(copy, COLUMNS, COUNTS)  # structure still valid
                with self.assertRaisesRegex(ValueError, "differs from source"):
                    self.verify(copy)
        self.assertEqual("VERIFIED", self.verify(self.path))

    def test_incomplete_copy_rejected(self):
        copy = self.altered("DELETE FROM ledger WHERE invoice_id='10'")
        with self.assertRaisesRegex(ValueError, "row count mismatch"):
            self.verify(copy)
        # Lowering the declared count must not hide the lost row.
        lowered = self.contract("lowered.json", {"ledger": 3})
        with self.assertRaisesRegex(ValueError, "differs from source"):
            self.verify(copy, lowered)
        data = self.path.read_bytes()
        copy.write_bytes(data[:len(data) // 2])
        with self.assertRaises(ValueError):
            self.verify(copy)


if __name__ == "__main__":
    unittest.main()
