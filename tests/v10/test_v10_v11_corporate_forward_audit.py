import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from automation.v11 import corporate_forward_audit as a

class CorporateForwardAuditTests(unittest.TestCase):
    def setUp(self):
        self.market={"date":a.SESSION,"special_flags":{"1727":"X","1418":"X"},"omitted":{"1538":{}}}
        self.snapshot={"session":a.SESSION,"missing_expected_sessions":[]}
        self.reduction={"date":"2026-12-21","symbol":"6141"}
    def gate(self):
        return a.assess_shadow(self.market,self.snapshot,{"1727"},self.reduction)
    def test_partial_sources_fail_closed(self):
        g=self.gate()
        self.assertEqual(g["status"],"BLOCKED_EVIDENCE_INCOMPLETE")
        self.assertEqual(g["quarantine_symbols"],["1418","1538","1727","6141"])
        self.assertEqual(g["shadow_forecasts_created"],0)
        self.assertEqual(g["shadow_fills_created"],0)
        self.assertEqual(g["qualification_days_added"],0)
        self.assertFalse(g["production_recovery_authorized"])
    def test_unmatched_exright_rejected(self):
        with self.assertRaisesRegex(ValueError,"contradicts"):
            a.assess_shadow(self.market,self.snapshot,{"1234"},self.reduction)
    def test_mismatched_snapshot_rejected(self):
        self.snapshot["session"]="2026-12-21"
        with self.assertRaisesRegex(ValueError,"date mismatch"):self.gate()
    def test_calendar_gap_blocks(self):
        self.snapshot["missing_expected_sessions"]=["2026-12-21"]
        self.assertIn("MISSING_MARKET_SESSIONS",self.gate()["blockers"])
    def test_even_all_flags_explained_is_not_coverage(self):
        g=a.assess_shadow(self.market,self.snapshot,{"1727","1418"},self.reduction)
        self.assertEqual(g["unresolved_flag_symbols"],[])
        self.assertFalse(g["corporate_actions_certified"])
    def test_capture_hash_required(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"capture.json";p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"unreviewed capture"):a.market_capture(p)
            with self.assertRaisesRegex(ValueError,"unreviewed capture"):a.exrights_capture(p)
    def test_past_action_does_not_repair_score(self):
        events={("2026-10-02","6834"):{"date":"2026-10-02","symbol":"6834","kind":"權","previous_close":"119.50","reference":"115.48"}}
        differences=[{"strategy":str(i),"differences":[{"symbol":"6834"}]} for i in range(29)]
        audit={"affected_unique_symbols":["6834"],"dates":[{"date":"2026-10-12","target_differences":differences}]}
        days={"2026-10-01":{"bars":[{"symbol":"6834","close":"119.50"}]}}
        result=a.diagnose(events,audit,days)
        self.assertTrue(result["matches"][0]["prior_close_matches"])
        self.assertFalse(result["matches"][0]["causality_proven"])
        self.assertEqual(result["historical_target_differences_remaining"],29)
    def test_future_action_excluded_from_historical_overlap(self):
        item={"date":"2026-10-02","symbol":"6834","kind":"權","previous_close":"119.50","reference":"115.48"}
        differences=[{"strategy":str(i),"differences":[{"symbol":"6834"}]} for i in range(29)]
        result=a.diagnose({("2026-10-02","6834"):item},{"affected_unique_symbols":["6834"],"dates":[{"date":"2026-10-01","target_differences":differences}]},{})
        self.assertEqual(result["matches"][0]["overlapping_target_events"],[])
    def test_historical_count_cannot_disappear(self):
        with self.assertRaisesRegex(ValueError,"scope changed"):a.diagnose({},{"affected_unique_symbols":[],"dates":[]},{})
    def test_corrupt_prior_archive_rejected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"x.zip";p.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError,"digest mismatch"):a.read_verified_zip(p,a.PRIOR_SHA)
