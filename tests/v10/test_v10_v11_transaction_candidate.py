import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from unittest.mock import patch

from automation.v11.transaction_candidate import Account, Pending, OpenObservation, plan_day, commit_candidate
from automation.v11.held_replay import read_held_receipt, HELD_RECEIPT_HASH
from automation.v11.halt_recovery import REPO
import json

class CandidateTest(unittest.TestCase):
    def setUp(self):
        self.calendar=["2026-12-15","2026-12-16","2026-12-17"]
        self.accounts={"a":Account(D("1000"),(("A",10),)),"b":Account(D("1000"))}
        self.orders=[Pending("sell","a","A",self.calendar[0],-5),Pending("buy","b","B",self.calendar[0],20)]
        self.quotes={"A":OpenObservation(self.calendar[1],D("10"),"fixture:A"),"B":OpenObservation(self.calendar[1],D("20"),"fixture:B")}
        self.caps={"sell":5,"buy":7}
    def plan(self, **kw):
        p=dict(accounts=self.accounts,pending=self.orders,calendar=self.calendar,previous=self.calendar[0],session=self.calendar[1],
               quotes=self.quotes,confirmed_halts=set(),preopen_caps=self.caps)
        p.update(kw)
        return plan_day(**p)
    def test_partial_and_fees(self):
        r=self.plan()
        self.assertEqual(r["accounts"]["a"]["holdings"],{"A":5})
        self.assertEqual(D(r["accounts"]["a"]["cash"]),D("1049.77875"))
        self.assertEqual(r["accounts"]["b"]["holdings"],{"B":7})
        self.assertEqual(D(r["accounts"]["b"]["cash"]),D("859.8005"))
        self.assertEqual(r["remaining"][0]["remaining"],13)
        self.assertEqual(self.accounts["b"].cash,D("1000"))
    def test_halt_defers_and_resume(self):
        r=self.plan(quotes={"B":self.quotes["B"]},confirmed_halts={"A"})
        self.assertEqual(r["accounts"]["a"]["holdings"],{"A":10})
        o=next(x for x in r["remaining"] if x["order_id"]=="sell")
        res=self.plan(pending=[Pending(**o)],previous=self.calendar[1],session=self.calendar[2],
                      quotes={"A":OpenObservation(self.calendar[2],D("12"),"fixture:resume")},preopen_caps={"sell":5})
        self.assertEqual(res["fills"][0]["price"],"12")
    def test_ordinary_missing_blocks(self):
        with self.assertRaisesRegex(ValueError,"missing ordinary"): self.plan(quotes={"A":self.quotes["A"]})
    def test_gap_blocks(self):
        with self.assertRaisesRegex(ValueError,"intermediate"): self.plan(session=self.calendar[2])
    def test_lookahead_blocks(self):
        with self.assertRaisesRegex(ValueError,"lookahead"): self.plan(pending=[Pending("bad","a","A",self.calendar[1],1)])
    def test_conflicting_halt_blocks(self):
        with self.assertRaisesRegex(ValueError,"conflicting halt"): self.plan(confirmed_halts={"A"})
    def test_wrong_date_blocks(self):
        with self.assertRaisesRegex(ValueError,"open evidence"): self.plan(quotes={**self.quotes,"A":OpenObservation(self.calendar[2],D("10"),"fixture")})
    def test_oversell_blocks_all(self):
        with self.assertRaisesRegex(ValueError,"oversell"): self.plan(pending=[Pending("sell","a","A",self.calendar[0],-11),self.orders[1]])
        self.assertEqual(self.accounts["b"].cash,D("1000"))
    def test_cash_cap(self):
        r=self.plan(accounts={"a":self.accounts["a"],"b":Account(D("21"))})
        self.assertEqual(r["accounts"]["b"]["holdings"],{"B":1})
        self.assertGreaterEqual(D(r["accounts"]["b"]["cash"]),0)
    def test_atomic_and_identical_retry(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"v11_candidate_transactions";root.mkdir()
            r=self.plan()
            h=commit_candidate(root,r)
            self.assertEqual(h,commit_candidate(root,r))
            with self.assertRaisesRegex(ValueError,"conflicting retry"):
                commit_candidate(root,self.plan(preopen_caps={"sell":4,"buy":7}))
            self.assertEqual(len(list(root.iterdir())),1)
    def test_atomic_failure_no_partial_file(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"v11_candidate_transactions";root.mkdir()
            with patch("automation.v11.transaction_candidate.os.link",side_effect=OSError("fixture failure")):
                with self.assertRaises(OSError):commit_candidate(root,self.plan())
            self.assertEqual(list(root.iterdir()),[])
    def test_wrong_directory(self):
        with TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"dedicated"):commit_candidate(Path(d),self.plan())
    def test_receipt_matches_held_set_only(self):
        path=REPO/"config/v11/held_quotes_20261218.json"
        expected={x["symbol"] for x in json.loads(path.read_bytes())["quotes"]}
        self.assertEqual(len(read_held_receipt(path,expected)),45)
        with self.assertRaisesRegex(ValueError,"universe mismatch"):read_held_receipt(path,expected-{"6957"})
    def test_receipt_tamper(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"tamper.json";p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"unreviewed"):read_held_receipt(p,set())
