import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
from unittest.mock import patch

from automation.v11.halt_recovery import mark, pending_open, preview, receipt


class HaltRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.r = receipt()
        self.symbol = self.r["symbol"]
        self.halt = self.r["halt_session"]
        self.prior = self.r["prior_session"]
        self.resume = self.r["resume_session"]
        self.prior_row = dict(self.r["prior_quote"], symbol=self.symbol, observation_id="prior")
        self.resume_row = dict(self.r["resume_quote"], symbol=self.symbol, observation_id="resume")

    def test_halt_indicative_only(self):
        self.assertEqual(mark(self.symbol, self.halt, None, self.prior_row),
                         (Decimal("496"), "HALTED_INDICATIVE_PRIOR_CLOSE"))

    def test_halt_conflicting_quote_rejected(self):
        with self.assertRaisesRegex(ValueError, "contradictory"):
            mark(self.symbol, self.halt, self.resume_row, self.prior_row)

    def test_ordinary_missing_rejected(self):
        with self.assertRaisesRegex(ValueError, "ordinary quote"):
            mark("2330", self.halt, None, self.prior_row)

    def test_missing_prior_rejected(self):
        with self.assertRaisesRegex(ValueError, "ordinary quote"):
            mark(self.symbol, self.halt, None)

    def test_bad_prior_rejected(self):
        self.prior_row["close"] = "495"
        with self.assertRaisesRegex(ValueError, "official quote mismatch"):
            mark(self.symbol, self.halt, None, self.prior_row)

    def test_resumption_mark_is_actual(self):
        self.assertEqual(mark(self.symbol, self.resume, self.resume_row),
                         (Decimal("446.5"), "TRADABLE_OBSERVATION"))

    def test_resumption_missing_rejected(self):
        with self.assertRaisesRegex(ValueError, "ordinary quote"):
            mark(self.symbol, self.resume, None, self.prior_row)

    def test_deferred_target_is_not_consumed(self):
        result = pending_open(self.symbol, self.prior, {self.halt: None})
        self.assertEqual(result["status"], "DEFERRED_CONFIRMED_HALT")
        self.assertFalse(result["fill_created"])
        self.assertFalse(result["target_consumed"])

    def test_first_tradable_open_no_fill(self):
        result = pending_open(self.symbol, self.prior, {self.halt: None, self.resume: self.resume_row})
        self.assertEqual(result["open"], "525.00")
        self.assertFalse(result["fill_created"])
        self.assertFalse(result["target_consumed"])

    def test_missing_intervening_day_rejected(self):
        with self.assertRaisesRegex(ValueError, "session path"):
            pending_open(self.symbol, self.prior, {self.resume: self.resume_row})

    def test_missing_resume_quote_rejected(self):
        with self.assertRaisesRegex(ValueError, "ordinary quote"):
            pending_open(self.symbol, self.prior, {self.halt: None, self.resume: None})

    def test_wrong_resume_quote_rejected(self):
        self.resume_row["open"] = "524"
        with self.assertRaisesRegex(ValueError, "official quote mismatch"):
            pending_open(self.symbol, self.prior, {self.halt: None, self.resume: self.resume_row})

    def test_conflicting_halt_quote_rejected_for_order(self):
        with self.assertRaisesRegex(ValueError, "contradictory"):
            pending_open(self.symbol, self.prior, {self.halt: self.prior_row})

    def test_authority_not_extensible_to_other_symbols(self):
        with self.assertRaisesRegex(ValueError, "outside reviewed"):
            pending_open("2330", self.prior, {self.halt: None})

    def test_receipt_tampering_rejected(self):
        with patch("automation.v11.halt_recovery.read_json", return_value=dict(self.r, symbol="2330")):
            with self.assertRaisesRegex(ValueError, "untrusted halt receipt"):
                receipt()

    def test_untrusted_evidence_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "market_evidence").mkdir()
            p = root / "market_evidence" / (self.prior + ".json")
            p.write_text("{}")
            with self.assertRaisesRegex(ValueError, "untrusted incident"):
                preview(root)
            self.assertEqual(p.read_text(), "{}")
            self.assertEqual(list(root.rglob("*.json")), [p])
