"""Host-side tests for exact scalar undo. IRIS end-to-end tests cover native SQL."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from basketguard_journal import Journal, sql_api


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("ATTACH DATABASE ':memory:' AS SC_Data")
        self.db.execute("ATTACH DATABASE ':memory:' AS BasketGuard_Data")
        self.db.execute("CREATE TABLE SC_Data.ProductInventory(ID INTEGER PRIMARY KEY,uid TEXT UNIQUE,status TEXT)")
        self.db.execute("CREATE TABLE BasketGuard_Data.ZoneSlot(ID INTEGER PRIMARY KEY,productId TEXT,zoneId TEXT,shareOfStock REAL)")
        self.db.execute("INSERT INTO SC_Data.ProductInventory (uid,status) VALUES ('lot-1',NULL),('lot-2','Inspection')")
        self.j = Journal(self.q, self.db.execute, sql_api(self.q, self.db.execute))

    def q(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def journal(self):
        run = lambda sql, *args: self.db.execute(sql, args)
        return Journal(self.q, run, sql_api(self.q, run))

    def test_restores_null_and_nonempty_status(self):
        j = self.journal()
        table = "SC_Data.ProductInventory"
        for id in ("1", "2"):
            j.update(table, id, {"status": "BG-Pulled"})
        self.assertEqual([(r[0]) for r in self.q("SELECT status FROM SC_Data.ProductInventory ORDER BY ID")],
                         ["BG-Pulled", "BG-Pulled"])
        j.undo(j.entries)
        self.assertEqual(self.q("SELECT status FROM SC_Data.ProductInventory ORDER BY ID"), [(None,), ("Inspection",)])

    def test_reverse_multiple_changes_to_new_slot(self):
        j = self.journal()
        table = "BasketGuard_Data.ZoneSlot"
        id = j.insert(table, {"productId": "p", "zoneId": "dry", "shareOfStock": .125})
        j.update(table, id, {"shareOfStock": .375})
        j.undo(j.entries)
        self.assertIsNone(j.id_for(table, "p", "dry"))

    def test_refuses_to_overwrite_a_later_edit(self):
        j = self.journal()
        j.update("SC_Data.ProductInventory", "1", {"status": "BG-Pulled"})
        self.db.execute("UPDATE SC_Data.ProductInventory SET status='Dispatched' WHERE ID=1")
        with self.assertRaisesRegex(ValueError, "Another change"):
            j.undo(j.entries)
        self.assertEqual(self.q("SELECT status FROM SC_Data.ProductInventory WHERE ID=1"), [("Dispatched",)])


if __name__ == "__main__":
    unittest.main()
