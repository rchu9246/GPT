import unittest
from automation.v11.final_history import expected_early,quote_diff,verify_export_scope,HOLIDAYS,SPECIAL

def bar(s,volume=100,close="10"):
    return {"symbol":s,"open":"10","high":"11","low":"9","close":close,"volume":volume}

class FinalHistoryTests(unittest.TestCase):
    def test_calendar_scope_and_holidays(self):
        days=expected_early()
        self.assertEqual(len(days),58)
        self.assertIn("2026-04-08",days)
        self.assertIn("2026-06-30",days)
        for absent in ("2026-04-07","2026-04-11","2026-05-01","2026-06-19","2026-07-01"):
            self.assertNotIn(absent,days)
    def test_numeric_equivalence(self):
        a={"bars":[bar("2330",close="10.0")]};b={"bars":[bar("2330",close="10.00")]}
        self.assertEqual(quote_diff(a,b),{"html_only":[],"cache_only":[],"changed":[]})
    def test_conflict_explicit(self):
        a={"bars":[bar("2330"),bar("2317")]};b={"bars":[bar("2330",101),bar("2454")]}
        r=quote_diff(a,b)
        self.assertEqual(r["html_only"],["2317"])
        self.assertEqual(r["cache_only"],["2454"])
        self.assertEqual(r["changed"][0]["fields"],["volume"])
        self.assertEqual(r["changed"][0]["html"]["volume"],100)
        self.assertEqual(r["changed"][0]["cache"]["volume"],101)

    def test_every_requested_date_accounted(self):
        r={"records":{d:{} for d in expected_early()},"missing":sorted(SPECIAL),"empty":sorted(HOLIDAYS)}
        self.assertEqual(verify_export_scope(r),expected_early())
        r["missing"].pop()
        with self.assertRaises(ValueError):verify_export_scope(r)
