import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from automation.v10.forward_validation import ForwardMarketData, ForwardStore, run_forward_day
from automation.v11.integrity import archive_delta, reconcile
from tests.v10.test_v10_phase3 import fixture_days


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)/"store"
        data=ForwardMarketData(fixture_days())
        self.sessions=[date(2026,3,2),date(2026,3,3)]
        for d in self.sessions:
            run_forward_day(data,d,ForwardStore(self.root))
        self.index={str(d):str(data.days[d]["benchmark"]) for d in self.sessions}

    def tearDown(self):
        self.temp.cleanup()

    def test_reconcile_and_index(self):
        before={p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result=reconcile(self.root,self.index)
        self.assertEqual(36,result["account_day_checks"])
        self.assertTrue(result["independent_index_full_match"])
        self.assertGreater(result["verified_sealed_fills"],0)
        self.assertFalse(result["stock_prices_independently_certified"])
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_index_mismatch_is_not_certified(self):
        self.index[str(self.sessions[1])]="1"
        result=reconcile(self.root,self.index)
        self.assertFalse(result["independent_index_full_match"])
        self.assertEqual([str(self.sessions[1])],result["index_mismatches"])

    def test_manifest_arithmetic_fabrication_detected_by_ledger_replay(self):
        name=str(self.sessions[-1])+".json"
        p=self.root/"runs"/name
        m=json.loads(p.read_text()); row=m["strategies"][0]
        row["positions"]=[]
        p.write_text(json.dumps(m))
        (self.root/"reports"/name).write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,"position mismatch"):
            reconcile(self.root)

    def test_ledger_hash_tamper(self):
        p=next((self.root/"accounts").glob("*.jsonl"))
        original=p.read_text();p.write_text(original.replace('"previous_hash":"GENESIS"','"previous_hash":"BROKEN"',1))
        with self.assertRaisesRegex(RuntimeError,"ledger integrity"):
            reconcile(self.root)

    def test_archive_delta(self):
        a,b=[Path(self.temp.name)/n for n in ("a.zip","b.zip")]
        with ZipFile(a,"w") as z: z.writestr("ledger","old")
        with ZipFile(b,"w") as z:
            z.writestr("ledger","old")
            z.writestr("evidence","new")
        self.assertEqual({"original_files":1,"candidate_files":2,"added":["evidence"],"removed":[],"changed":[]},archive_delta(a,b))
        with ZipFile(b,"w") as z: z.writestr("ledger","changed")
        self.assertEqual(["ledger"],archive_delta(a,b)["changed"])
