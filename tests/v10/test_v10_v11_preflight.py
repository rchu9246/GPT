import copy
import tempfile
import unittest
from pathlib import Path
from datetime import date
from automation.v10.forward_validation import ForwardMarketData, ForwardStore, SHADOW_STRATEGY_REGISTRY, run_forward_day
from automation.v10.ledger import replay_account
from automation.v10.phase2_research import INITIAL_CASH
from automation.v11.audit import audit
from tests.v10.test_v10_phase3 import fixture_days

def snapshot(root):
    return {str(p.relative_to(root)):p.read_bytes() for p in root.rglob("*") if p.is_file()}

class V11PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.store=ForwardStore(self.root)
        self.days=fixture_days(63)
        self.first=date(2026,3,2)
        self.second=date(2026,3,3)
        self.third=date(2026,3,4)
        data=ForwardMarketData(self.days)
        run_forward_day(data,self.first,self.store)
        self.manifest=run_forward_day(data,self.second,self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_held_quote_does_not_write(self):
        ledger,_=self.store.ledger(SHADOW_STRATEGY_REGISTRY[-1])
        held=replay_account(ledger.events,INITIAL_CASH).positions[0][0]
        days=copy.deepcopy(self.days)
        for day in days:
            if day["date"]==str(self.third):
                day["bars"]=[r for r in day["bars"] if r["symbol"]!=held]
        before=snapshot(self.root)
        with self.assertRaisesRegex(RuntimeError,"missing_held_quotes"):
            run_forward_day(ForwardMarketData(days),self.third,self.store)
        self.assertEqual(before,snapshot(self.root))

    def test_unsealed_ledger_blocks_resume(self):
        ledger,path=self.store.ledger(SHADOW_STRATEGY_REGISTRY[-1])
        ledger.append("partial-event","TEST_PARTIAL",self.third,{})
        ledger.persist(path)
        before=snapshot(self.root)
        with self.assertRaisesRegex(RuntimeError,"unsealed_ledger_dates"):
            run_forward_day(ForwardMarketData(self.days),self.third,self.store)
        self.assertEqual(before,snapshot(self.root))

    def test_audit_aggregate_and_mismatch(self):
        result=audit(self.manifest)
        self.assertEqual(result["strategy_count"],18)
        self.assertFalse(result["benchmark_independently_verified"])
        self.assertFalse(result["promotion_authorized"])
        altered=copy.deepcopy(self.manifest)
        altered["strategies"][0]["equity"]="0"
        with self.assertRaisesRegex(ValueError,"accounting mismatch"):
            audit(altered)
        altered=copy.deepcopy(self.manifest)
        altered["strategies"][0]=altered["strategies"][1]
        with self.assertRaisesRegex(ValueError,"duplicate"):
            audit(altered)
