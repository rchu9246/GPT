import unittest
from decimal import Decimal as D
from automation.v10.forward_validation import FACTOR_NAMES
from automation.v11.liquidity_audit import recorded_rank,conditional_rank,score,relocation_candidates,compare_official_spots

class LiquidityAuditTests(unittest.TestCase):
    def test_rank_exact_grid(self):
        self.assertEqual(recorded_rank(D(17)/D(391),392),17)
        with self.assertRaises(ValueError):recorded_rank("0.123",392)
    def test_conditional_score_witness(self):
        n=392; factors={k:D(17)/D(n-1) for k in FACTOR_NAMES}
        w={k:"1" for k in FACTOR_NAMES}
        archived={**factors,"liquidity":D(16)/D(n-1)}
        self.assertEqual(conditional_rank(score(archived,w),factors,w,n),16)
        self.assertIsNone(conditional_rank(score(archived,w)+D("0.00001"),factors,w,n))
    def test_zero_liquidity_weight(self):
        w={k:"1" if k!="liquidity" else "0" for k in FACTOR_NAMES}
        self.assertIsNone(conditional_rank(D("0.1"),{k:D("0.2") for k in FACTOR_NAMES},w,100))
    def test_relocation_is_conditional(self):
        order=list("abcde"); constraints={"a":1,"b":2,"c":0,"d":3,"e":4}
        self.assertEqual(relocation_candidates(order,constraints),[{"symbol":"c","candidate_rank":2,"hypothetical_original_rank":0}])
    def test_no_single_relocation(self):
        self.assertEqual(relocation_candidates(list("abcdef"),{"a":2,"b":3,"c":0,"d":1}),[])

    def test_official_spots_are_not_turnover_substitution(self):
        row={"date":"2026-10-01","close":"10","volume":100,"proxy_turnover":"1000"}
        result={"dates":[{"affected_windows":[{"symbol":"2330","median_middle_observations":[row]}]}]}
        spot={"date":"2026-10-01","symbol":"2330","close":"10.00","volume":100,"actual_turnover":"995","source_url":"https://www.twse.com.tw/exchangeReport/MI_INDEX?date=20261001"}
        checked=compare_official_spots(result,[spot])
        self.assertEqual(checked["quote_matches"],1)
        self.assertEqual(checked["proxy_differs_from_actual"],1)
        self.assertFalse(checked["full_market_certified"])
        with self.assertRaises(ValueError):compare_official_spots(result,[spot,spot])
