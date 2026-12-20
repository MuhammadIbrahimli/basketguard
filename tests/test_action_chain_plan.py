import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from basketguard_action_chain_plan import advances
from basketguard_logic import _ledger, ship_dates


class ActionChainPlanTest(unittest.TestCase):
    def test_expediting_does_not_duplicate_receipt_or_ignore_other_parts(self):
        now = datetime(2026, 12, 14)
        later = now + timedelta(days=2)
        orders = {
            "A": {"order": "A", "shipBy": now, "lines": [("basket", 1)]},
            "B": {"order": "B", "shipBy": now, "lines": [("basket", 1)]},
            "C": {"order": "C", "shipBy": now, "lines": [("blocked", 1)]},
            "D": {"order": "D", "shipBy": now, "lines": [("stocked", 1)]},
        }
        def make(receipt):
            ledger = {"stock": {"only": 1}, "orders": orders,
                      "bom": {"basket": [("candy", 1)], "blocked": [("candy", 1), ("other", 1)], "stocked": [("only", 1)]},
                      "inbound": {"candy": [(receipt, 1, {})]}}
            return ledger, ship_dates(ledger, now)
        before, after = make(later), make(now)
        self.assertEqual(list(advances(before, after, "candy", now)), [("A", now.date(), True)])
        self.assertIsNone(after[1]["B"][0])
        self.assertIsNone(after[1]["C"][0])
        self.assertEqual(after[1]["D"][0], now)

    def test_sco_dispositions_survive_a_rewind_without_changing_other_statuses(self):
        now = datetime(2026, 11, 1)
        asof = now.isoformat()
        rows = [
            ("1", "pulled", "part", 11, "2026-12-14", "BG-Pulled"),
            ("2", "outlet", "part", 13, "2026-12-14", "BG-LocalSale"),
            ("3", "clear", "part", 3, "2026-12-14", None),
            ("4", "other-native-state", "part", 5, "2026-12-14", "Inspection"),
            ("5", "too-soon", "part", 7, "2026-11-21", None),
            ("6", "boundary", "part", 1, "2026-11-22", None),
        ]
        q = lambda sql, *args: rows if "FROM SC_Data.ProductInventory" in sql else []
        live = _ledger(q, now, now + timedelta(days=14), 21, asof)
        self.assertEqual(live["stock"]["part"], 9)  # clear + unchanged native state + exact 21-day boundary
        self.assertEqual([r["lot"] for r in live["expiring"]], ["too-soon"])
        rows[0] = (*rows[0][:-1], None)  # Undo restores the original state, not the quantity.
        rows[1] = (*rows[1][:-1], None)
        restored = _ledger(q, now, now + timedelta(days=14), 21, asof)
        self.assertEqual(restored["stock"]["part"], 33)

    def test_future_purchase_advances_date_without_making_it_ready_today(self):
        now = datetime(2026, 12, 14)
        first = now + timedelta(days=1)
        ledger = {"stock": {}, "orders": {"A": {"order": "A", "shipBy": now, "lines": [("basket", 1)]}},
                  "bom": {"basket": [("candy", 1)]}, "inbound": {}}
        after = dict(ledger, inbound={"candy": [(first, 1, {})]})
        self.assertEqual(list(advances((ledger, ship_dates(ledger, now)), (after, ship_dates(after, now)), "candy", now)),
                         [("A", first.date(), False)])


if __name__ == "__main__":
    unittest.main()
