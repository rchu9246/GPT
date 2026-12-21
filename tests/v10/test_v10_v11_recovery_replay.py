import unittest
from unittest.mock import patch
from automation.v11.recovery_replay import parse_report, compare_archive, require_reviewed, reviewed_reports, HEADERS


def report(session="115年12月17日",count=500,extra="", mutate=None):
    rows = [[str(1000+i),"股票","1000","10","10000","10","11","9","10","+","0","10","1","10","1","0"] for i in range(count)]
    if mutate:
        mutate(rows)
    def tr(vals,tag="td"):
        return "<tr>"+"".join(f"<{tag}>{x}</{tag}>" for x in vals)+"</tr>"
    raw = "<table>"+tr([session+" 價格指數(臺灣證券交易所)"],"th")+tr(["發行量加權股價指數","38,267.23","+","1","1",""])+"</table>"
    raw += "<table>"+tr([session+" 每日收盤行情(全部(不含權證、牛熊證、可展延牛熊證))"],"th")+tr(HEADERS,"th")+"".join(tr(r) for r in rows)+extra+"</table>"
    return raw.encode()


class RecoveryReportTests(unittest.TestCase):
    def parse(self,raw=None):
        return parse_report(raw if raw is not None else report(),"2026-12-17","38267.23")

    def test_valid_report(self):
        a=self.parse()
        self.assertEqual(len(a["bars"]),500)
        self.assertEqual(a["benchmark"],"38267.23")
        self.assertEqual(a["bars"]["1000"]["volume"],1000)

    def test_wrong_date(self):
        with self.assertRaisesRegex(ValueError,"date/type"):
            self.parse(report("115年12月18日"))

    def test_wrong_benchmark(self):
        with self.assertRaisesRegex(ValueError,"benchmark reference"):
            parse_report(report(),"2026-12-17","1")

    def test_denial_html(self):
        with self.assertRaisesRegex(ValueError,"market table"):
            self.parse(b"<html>FOR SECURITY REASONS</html>")

    def test_truncated_table(self):
        with self.assertRaisesRegex(ValueError,"incomplete HTML"):
            self.parse(report()[:-8])

    def test_duplicate_symbol(self):
        with self.assertRaisesRegex(ValueError,"duplicate security"):
            self.parse(report(mutate=lambda rows:rows.append(rows[0])))

    def test_insufficient_coverage(self):
        with self.assertRaisesRegex(ValueError,"coverage"):
            self.parse(report(count=499))

    def test_missing_ohlc_retained_as_nontradable(self):
        a=self.parse(report(count=501,mutate=lambda rows:rows[0].__setitem__(slice(5,9),["--"]*4)))
        self.assertEqual(a["omitted"]["1000"]["volume"],1000)
        self.assertNotIn("1000",a["bars"])

    def test_partial_ohlc_rejected(self):
        with self.assertRaisesRegex(ValueError,"partial OHLC"):
            self.parse(report(mutate=lambda rows:rows[0].__setitem__(5,"--")))

    def test_archive_comparison(self):
        a=self.parse()
        old={"benchmark":a["benchmark"],"bars":list(a["bars"].values())}
        self.assertEqual(compare_archive(a,old),500)
        old["bars"]=[dict(x) for x in old["bars"]]
        old["bars"][0]["close"]="11"
        with self.assertRaisesRegex(ValueError,"quote mismatch"):
            compare_archive(a,old)

    def test_missing_review(self):
        with self.assertRaisesRegex(ValueError,"not independently reviewed"):
            require_reviewed(self.parse(),None)

    def test_digest_mismatch(self):
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            require_reviewed(self.parse(),reviewed_reports()["2026-12-17"])

    def test_tampered_receipt(self):
        with patch("automation.v11.recovery_replay.read_json",return_value={}):
            with self.assertRaisesRegex(ValueError,"untrusted report receipts"):
                reviewed_reports()

    def test_reviewed_coverage(self):
        a=self.parse()
        ref={"sha256":a["source_sha256"],"benchmark":a["benchmark"],"tradable_quotes":499,"rows":500}
        with self.assertRaisesRegex(ValueError,"coverage mismatch"):
            require_reviewed(a,ref)
