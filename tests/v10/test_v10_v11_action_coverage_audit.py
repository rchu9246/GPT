import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from automation.v11 import action_coverage_audit as a
from automation.v11.input_snapshot import digest

class ActionCoverageTests(unittest.TestCase):
    def setUp(self):
        self.url=a.SPECS["halts"][2]
        self.halt={"url":self.url,"scope":"查詢範圍：全部上市證券 期間：115/04/08 到 115/12/22",
                   "rows":[["編號","證券代號","證券名稱","暫停交易日期","暫停交易時間","恢復交易日期","恢復交易時間"],
                           ["1","1234","TEST ONLY","115/04/08","8:00","115/04/09","8:00"]]}
    def parse(self):
        return a.parse_report("halts",self.halt,1,7,self.url)
    def test_valid_halt_interval(self):
        self.assertEqual(self.parse()[0]["resume_date"],"2026-04-09")
    def test_future_resume_not_used(self):
        self.halt["rows"][1][5]="115/12/23"
        self.assertIsNone(self.parse()[0]["resume_date"])
    def test_wrong_range_rejected(self):
        self.halt["scope"]="查詢範圍：全部上市證券 期間：115/04/08 到 115/12/21"
        with self.assertRaisesRegex(ValueError,"wrong halt scope"):self.parse()
    def test_partial_report_rejected(self):
        self.halt["rows"].pop()
        with self.assertRaisesRegex(ValueError,"incomplete"):self.parse()
    def test_missing_sequence_rejected(self):
        self.halt["rows"][1][0]="2"
        with self.assertRaisesRegex(ValueError,"sequence"):self.parse()
    def test_resume_before_halt_rejected(self):
        self.halt["rows"][1][5]="115/04/07"
        with self.assertRaisesRegex(ValueError,"resume before"):self.parse()
    def test_stop_notice_not_general_coverage(self):
        with self.assertRaisesRegex(ValueError,"unverified empty"):
            a.parse_report("current_stop",{"url":"x","text":"查無資料","rows":[["header"],["(查無資料)"]]},0,5,"x")
    def test_corrupt_capture_rejected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/a.SPECS["exrights"][0];p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"unreviewed"):a.load_reports(Path(d))
    def test_no_unlock_on_reference_prices(self):
        snapshot={"session":a.END,"window_start":"2026-06-25","eligible_ranked":[{"symbol":"1234"}]}
        base={"snapshot":{"sha256":digest(snapshot)},"market":{"special_flags":{"1234":"X"}},"gate":{"official_exrights_cross_matched":["1234"]}}
        events=[{"symbol":"1234","date":a.END,"type":"exrights"}]
        r=a.assess(events,{},snapshot,["1234"],{},base)
        self.assertEqual(r["lookback_symbols_with_reported_events"],1)
        self.assertFalse(r["shadow_execution_authorized"])
        self.assertEqual(r["new_paper_fills"],0)
        self.assertEqual(r["qualification_days_added"],0)
    def test_unanchored_snapshot_rejected(self):
        with self.assertRaisesRegex(ValueError,"unanchored"):
            a.assess([],{},{"session":a.END},[],{},{"snapshot":{"sha256":"a"*64}})
    def test_non_stock_symbols_excluded(self):
        self.assertTrue(a.stock("1234"))
        for symbol in ("0050","00631L","1234A","001234","１２３４"):
            self.assertFalse(a.stock(symbol))
    def test_invalid_reference_price_rejected(self):
        for price in ("0","NaN","Infinity","-1"):
            with self.assertRaises(ValueError):a.price(price)
    def test_rights_details_cannot_be_untrusted(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"TWSE-detail-6834-20261222.json";p.write_text("{}")
            with self.assertRaisesRegex(ValueError,"unreviewed"):a.review_details(Path(d))
