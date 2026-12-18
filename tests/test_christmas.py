import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from basketguard_logic import transit_days


class TransitDaysTest(unittest.TestCase):
    def test_four_of_five_past_deliveries(self):
        rows = [("S1", "2026-12-01 00:00:00", f"2026-12-0{1 + d} 00:00:00") for d in (1, 2, 2, 3, 4)]
        rows += [("S2", "2026-12-01 00:00:00", "2026-12-02 10:00:00"), ("S2", "2026-12-03 00:00:00", None),
                 ("S3", "2026-12-05 00:00:00", "2026-12-04 00:00:00")]
        q = lambda sql, *args: [r for r in rows if r[2]]
        self.assertEqual(transit_days(q), {"S1": 3, "S2": 1})


if __name__ == "__main__":
    unittest.main()
