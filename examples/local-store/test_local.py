"""Run offline with Python 3.10+ and SQLite."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from talonic_local import Store, Conflict


class TestStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = Store(self.root / "store")
        self.addCleanup(self.data.close)
        self.rev = self.data.replace("a", [{"id": "1", "ref": "001", "n": 1}], key="id")

    def test_trace_and_invalidation(self):
        self.data.replace("b", [{"id": "001", "to": "A"}], key="id")
        self.data.replace("c", [{"id": "other"}, {"id": "A"}], key="id")
        chain = self.data.trace("a", "1", ("ref", "b"), ("to", "c"))
        self.assertEqual([(r["source"], r["record"]) for r in chain], [("a", 1), ("b", 1), ("c", 2)])
        with Store(self.root / "store") as other:
            self.assertTrue(other.current(json.loads(json.dumps(chain))))
            other.replace("c", [{"id": "other"}], key="id", expected=other.sources()["c"])
        self.assertFalse(self.data.current(chain))
        self.assertTrue(self.data.current(chain[:2]))
        with self.assertRaises(LookupError):
            self.data.trace("a", "1", ("ref", "b"), ("to", "c"))

    def test_race(self):
        with Store(self.root / "store") as other:
            old = other.sources()["a"]
            self.data.replace("a", [{"id": "2"}], key="id", expected=self.rev)
            with self.assertRaises(Conflict):
                other.replace("a", [{"id": "3"}], key="id", expected=old)
            self.assertEqual(other.trace("a", "2")[0]["id"], "2")

    def test_bad_rows_do_not_replace(self):
        for rows in [[], [{"id": ""}], [{"id": 0}], [{"id": "1"}]*2, [{"id": "a", "v": float("inf")}]]:
            with self.assertRaises(ValueError):
                self.data.replace("a", rows, key="id", expected=self.rev)
        self.assertEqual(self.data.sources()["a"], self.rev)
        self.data.replace("a", [], key="id", expected=self.rev, allow_empty=True)
        self.assertIn("a", self.data.sources())
        with self.assertRaises(LookupError):
            self.data.trace("a", "1")

    def test_unrelated_database(self):
        other = self.root / "other"
        other.mkdir(mode=0o700)
        db = sqlite3.connect(other / "records.sqlite3")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE unrelated(example)")
        with self.assertRaises(ValueError):
            Store(other)
        self.assertEqual(list(db.execute("SELECT name FROM sqlite_master")), [("unrelated",)])

    def test_exact_csv(self):
        f = self.root / "sample.csv"
        f.write_text('code,label\n001,"a\nb"\n1,other\n', encoding="utf-8")
        rev = self.data.load_csv("b", f, key="code")
        self.assertEqual(self.data.trace("a","1",("ref","b"))[-1]["fields"]["label"], "a\nb")
        self.assertEqual(self.data.trace("b","1")[0]["record"], 2)
        for text in ["code,code\n1,1", "code,label\n1", "id\n1"]:
            f.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                self.data.load_csv("b", f, key="code", expected=rev)
        self.assertEqual(self.data.sources()["b"], rev)

    def test_missing_and_modified(self):
        with self.assertRaises(LookupError):
            self.data.trace("missing", "1")
        with self.assertRaises(ValueError):
            self.data.trace("a", "1", ("missing", "b"))
        with self.assertRaises(ValueError):
            self.data.trace("a", "1", None)
        proof = self.data.trace("a","1")
        proof[0]["fields"]["n"] = True
        self.assertFalse(self.data.current(proof))
        self.assertFalse(self.data.current([]))
        self.assertFalse(self.data.current([{}]))


if __name__ == "__main__":
    unittest.main()
