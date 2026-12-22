import json
import unittest
from datetime import date,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from automation.v11 import input_snapshot as s

def fixture():
    days={}
    for i in range(60):
        dt=str(date(2026,1,1)+timedelta(days=i))
        h="a"*64
        days[dt]={"date":dt,"benchmark":"100","source_sha256":h,"bars":[
            {"symbol":symbol,"open":"100","high":"100","low":"100","close":"100",
             "volume":1000000,"observation_id":h+":"+symbol} for symbol in ("1101","1102")]}
    return days

class InputSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.days=fixture(); self.session=max(self.days); self.calendar=set(self.days)
        self.origins={d:"SYNTHETIC_TEST_ONLY" for d in self.days}
        # Production normalization requires a complete real-market day. Exercise the
        # rank/immutability mechanism on a deliberately small synthetic fixture.
        self.p=patch.object(s,"normalize_day",side_effect=lambda d,*args: {"bars":d["bars"]})
        self.p.start(); self.addCleanup(self.p.stop)
    def build(self):
        return s.build(self.days,self.session,self.calendar,self.origins)
    def test_snapshot_roundtrip_and_exact_tie(self):
        result=self.build()
        self.assertEqual([x["symbol"] for x in result["eligible_ranked"]],["1101","1102"])
        self.assertEqual([x["rank_zero_based"] for x in result["eligible_ranked"]],[0,1])
        self.assertEqual(len(result["eligible_ranked"][0]["window_dates"]),20)
        self.assertFalse(result["pre_signal_capture_certified"])
        with TemporaryDirectory() as d:
            root=Path(d); h=s.persist(root,result,self.days)
            self.assertEqual(s.persist(root,result,self.days),h)
            self.assertEqual(s.verify(root,self.session,h,self.calendar,self.origins),result)
    def test_future_input_not_consumed(self):
        prior=self.build()
        future="2026-05-01";self.days[future]={"invalid":True};self.calendar.add(future)
        self.assertEqual(prior,self.build())
    def test_missing_expected_session_is_explicit(self):
        self.calendar.add("2025-12-31")
        self.assertEqual(self.build()["missing_expected_sessions"],["2025-12-31"])
    def test_rank_not_overwritten(self):
        result=self.build()
        with TemporaryDirectory() as d:
            root=Path(d); s.persist(root,result,self.days)
            result["metric"]="incorrect"
            with self.assertRaisesRegex(ValueError,"immutable snapshot conflict"):s.persist(root,result,self.days)
    def test_detect_input_tamper(self):
        result=self.build()
        with TemporaryDirectory() as d:
            root=Path(d);h=s.persist(root,result,self.days)
            p=next((root/"inputs").glob("*.json"));v=json.loads(p.read_text());v["bars"][0]["volume"]+=1;p.write_text(json.dumps(v))
            with self.assertRaisesRegex(ValueError,"snapshot input tamper"):s.verify(root,self.session,h,self.calendar,self.origins)
    def test_detect_manifest_tamper(self):
        result=self.build()
        with TemporaryDirectory() as d:
            root=Path(d);h=s.persist(root,result,self.days)
            p=root/"sessions"/(self.session+".json");v=json.loads(p.read_text());v["eligible_ranked"][0]["rank_zero_based"]=1;p.write_text(json.dumps(v))
            with self.assertRaisesRegex(ValueError,"snapshot digest mismatch"):s.verify(root,self.session,h,self.calendar,self.origins)
    def test_provenance_mandatory(self):
        self.origins.pop(self.session)
        with self.assertRaisesRegex(ValueError,"missing provenance"):self.build()
    def test_duplicate_real_row_rejected(self):
        from automation.v11.cache_audit import normalize_day
        day=self.days[self.session];day["bars"].append(day["bars"][0])
        with self.assertRaisesRegex(ValueError,"duplicate symbol"):normalize_day(day,self.session,s.D("100"))
    def test_candidate_gate_refuses_revised_input(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            a=s.capture_before_candidate_signal(root,self.days,self.session,self.calendar,self.origins)
            self.assertFalse(a["production_recovery_authorized"])
            self.assertEqual(len(a["verified_rank_inputs"]),2)
            self.days[self.session]["bars"][0]["volume"]+=1
            with self.assertRaisesRegex(ValueError,"immutable snapshot conflict"):
                s.capture_before_candidate_signal(root,self.days,self.session,self.calendar,self.origins)
