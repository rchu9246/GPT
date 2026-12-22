import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from automation.v11 import forward_snapshot_audit as a, input_snapshot as s
from test_v10_v11_input_snapshot import fixture

class ForwardSnapshotAuditTests(unittest.TestCase):
    def setUp(self):
        self.days=fixture();self.session=max(self.days);self.calendar=sorted(self.days)
        self.origins={d:"TEST_ONLY" for d in self.days}
        for p in (patch.object(s,"normalize_day",side_effect=lambda d,*args:{"bars":d["bars"]}),
                  patch.object(a,"SESSION",self.session)):
            p.start();self.addCleanup(p.stop)
    def prepared(self,root):
        result=s.build(self.days,self.session,self.calendar,self.origins)
        s.persist(root,result,self.days)
        req=a.anchor_request(result,self.calendar,self.origins)
        s.put_once(root/"anchor_request.json",s.encode(req))
        s.put_once(root/"context.json",s.encode({"calendar":self.calendar,"origins":self.origins}))
        return req
    def test_gate_anchor_before_score_checksum(self):
        with TemporaryDirectory() as d:
            root=Path(d);req=self.prepared(root)
            self.assertFalse((root/"score_rehearsal.json").exists())
            r=a.audit_scores(root,req,"a"*40)
            self.assertEqual(r["strategies_checked"],18)
            self.assertEqual(r["historical_forecasts_created"],0)
            self.assertFalse(r["trusted_timestamp_certified"])
            self.assertTrue(all("rank_checksum" in x and "symbols" not in x for x in r["checks"]))
    def test_missing_expected_calendar_blocks_anchor(self):
        result=s.build(self.days,self.session,self.calendar+["2025-12-31"],self.origins)
        with self.assertRaisesRegex(ValueError,"missing expected session"):
            a.anchor_request(result,self.calendar+["2025-12-31"],self.origins)
    def test_remote_anchor_mismatch_blocks_scoring(self):
        with TemporaryDirectory() as d:
            root=Path(d);req=self.prepared(root);req["snapshot_sha256"]="b"*64
            with self.assertRaisesRegex(ValueError,"remote anchor content mismatch"):
                a.audit_scores(root,req,"a"*40)
            self.assertFalse((root/"score_rehearsal.json").exists())
    def test_invalid_commit_blocks(self):
        with TemporaryDirectory() as d:
            root=Path(d);req=self.prepared(root)
            with self.assertRaisesRegex(ValueError,"invalid anchor commit"):a.audit_scores(root,req,"main")
    def test_saved_input_tamper_blocks(self):
        with TemporaryDirectory() as d:
            root=Path(d);req=self.prepared(root);p=next((root/"inputs").glob("*.json"))
            v=json.loads(p.read_text());v["bars"][0]["volume"]+=1;p.write_text(json.dumps(v))
            with self.assertRaisesRegex(ValueError,"snapshot input tamper"):a.audit_scores(root,req,"a"*40)
    def test_unreviewed_cells_rejected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"cells.json";p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"unreviewed cell capture"):a.read_cells(p)
