import hashlib
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path
from automation.v11.signal_integrity import verify_cache_receipt
from automation.v11.sealed_replay import point_in_time, project_legacy_schema
from automation.v10.ledger import AppendOnlyLedger

def day(s):
    return {"date":s.isoformat(),"benchmark":"100","bars":[{"symbol":"2330","open":"100","high":"100","low":"100","close":"100","volume":1,"observation_id":"x"}]}

class SignalIntegrityTests(unittest.TestCase):
    def test_exact_original_window_no_future(self):
        session=date(2026,10,5)
        dates=[session+timedelta(days=i) for i in [-181,-180,-1,0,1]]
        data,start=point_in_time({d.isoformat():day(d) for d in dates},session)
        self.assertEqual(start,dates[1])
        self.assertEqual(set(data.days),set(dates[1:4]))
        self.assertEqual(len(data.history["2330"]),3)
    def test_missing_window_rejected(self):
        s=date(2026,10,5)
        with self.assertRaises(ValueError): point_in_time({(s+timedelta(days=1)).isoformat():day(s+timedelta(days=1))},s)
    def test_receipt_detects_tamper_and_extra(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"20261005.json.gz";p.write_bytes(b"original")
            receipt={"records":{"2026-10-05":{"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}}}
            verify_cache_receipt(p.parent,receipt)
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError): verify_cache_receipt(p.parent,receipt)
            p.write_bytes(b"original")
            (p.parent/"20261006.json.gz").write_bytes(b"extra")
            with self.assertRaises(ValueError): verify_cache_receipt(p.parent,receipt)
    def test_receipt_rejects_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                verify_cache_receipt(Path(tmp),{"records":{"2026-10-05":{"sha256":"x"}}})

    def test_legacy_projection_only_changes_first_target(self):
        d=date(2026,10,5); ledger=AppendOnlyLedger()
        p={"signal_date":str(d),"targets":"{}","signal_scores":"{}","spec_fingerprint":"x"}
        ledger.append("t1","TARGETS",d,p)
        ledger.append("t2","TARGETS",d+timedelta(days=7),p)
        before=ledger.events
        projected=project_legacy_schema(before)
        self.assertNotIn("signal_scores",dict(projected[0].payload))
        self.assertIn("signal_scores",dict(projected[1].payload))
        self.assertEqual(ledger.events,before)
        self.assertNotEqual(projected[1].event_hash,before[1].event_hash)
        AppendOnlyLedger(projected)
