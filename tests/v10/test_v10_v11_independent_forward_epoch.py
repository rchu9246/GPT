import json
import shutil
import tempfile
import unittest
from pathlib import Path

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, account_id
from automation.v11.independent_forward_epoch import (
    RELATIVE_ROOT, RECEIPTS, admission_status, build_genesis, initialize, verify_genesis,
)


class IndependentEpochTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs/v11").mkdir(parents=True)
        source = Path(__file__).resolve().parents[2] / "docs/v11"
        for name in RECEIPTS:
            shutil.copyfile(source / name, self.root / "docs/v11" / name)
        self.path = self.root / RELATIVE_ROOT / "genesis.json"

    def test_initializes_18_unique_accounts(self):
        sha = initialize(self.root)
        g = json.loads(self.path.read_text())
        self.assertEqual(sha, verify_genesis(self.root))
        self.assertEqual(len(set(a["account_id"] for a in g["accounts"])), 18)
        self.assertEqual({a["strategy_id"] for a in g["accounts"]},
                         {s.strategy_id for s in SHADOW_STRATEGY_REGISTRY})
        self.assertFalse({a["account_id"] for a in g["accounts"]} &
                         {account_id(s) for s in SHADOW_STRATEGY_REGISTRY})

    def test_accounting_genesis_no_invented_returns(self):
        g = build_genesis(self.root)
        self.assertEqual(g["total_virtual_initial_cash_twd"], "18000000")
        self.assertEqual(g["qualified_days"], 0)
        self.assertEqual(g["observed_days"], 0)
        self.assertIsNone(g["benchmark_start"])
        for a in g["accounts"]:
            self.assertEqual(a["cash_twd"], "1000000")
            self.assertEqual(a["positions"], {})
            self.assertEqual(a["pending_orders"], [])
            self.assertEqual(a["ledger_events"], [])
            self.assertIsNone(a["performance_pnl_twd"])
            self.assertIsNone(a["performance_return"])

    def test_old_history_not_counted(self):
        g = build_genesis(self.root)
        self.assertEqual(g["historical"]["sealed_days"], 49)
        self.assertEqual(g["historical"]["unresolved_signal_score_differences"], 29)
        self.assertFalse(g["historical"]["repair_certified"])
        self.assertFalse(g["historical"]["carry_forward_qualification_days"])
        self.assertFalse(g["historical"]["carry_forward_positions"])
        self.assertFalse(g["historical"]["carry_forward_performance"])

    def test_idempotent_and_immutable(self):
        sha = initialize(self.root)
        data = self.path.read_bytes()
        self.assertEqual(initialize(self.root), sha)
        self.assertEqual(self.path.read_bytes(), data)
        self.path.write_bytes(data + b" ")
        with self.assertRaises(ValueError):
            initialize(self.root)
        with self.assertRaises(ValueError):
            verify_genesis(self.root)
        self.assertEqual(self.path.read_bytes(), data + b" ")

    def test_receipt_tamper_fails_before_write(self):
        p = self.root / "docs/v11" / next(iter(RECEIPTS))
        p.write_bytes(p.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            initialize(self.root)
        self.assertFalse(self.path.exists())

    def test_symlink_parent_fails(self):
        target = self.root / "elsewhere"
        target.mkdir()
        (self.root / "artifacts").symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            initialize(self.root)
        self.assertEqual(list(target.iterdir()), [])

    def test_historical_and_boundary_rejected(self):
        initialize(self.root)
        for session in ("2026-10-06", "2026-12-22"):
            r = admission_status(self.root, session)
            self.assertIn("HISTORICAL_OR_BOUNDARY_DATE_EXCLUDED", r["blockers"])
            self.assertFalse(r["signal_authorized"])
            self.assertFalse(r["fill_authorized"])

    def test_future_date_not_trading_authority(self):
        initialize(self.root)
        r = admission_status(self.root, "2026-12-23")
        self.assertIn("EXCHANGE_SESSION_NOT_INDEPENDENTLY_VERIFIED", r["blockers"])
        self.assertEqual(r["status"], "BLOCKED")
        self.assertFalse(r["signal_authorized"])
        self.assertFalse(r["fill_authorized"])
        self.assertEqual(r["qualified_days"], 0)

    def test_noncanonical_date_rejected(self):
        initialize(self.root)
        with self.assertRaises(ValueError):
            admission_status(self.root, "20261223")

    def test_safety_and_thresholds(self):
        g = build_genesis(self.root)
        for flag in ("shadow_execution_authorized", "production_recovery_authorized",
                     "real_money_authorized", "runtime_activated"):
            self.assertIs(g[flag], False)
        self.assertEqual((g["preliminary_review_days"], g["full_qualification_minimum_days"]), (20, 60))
        self.assertFalse(g["policy"]["automatic_promotion"])
        self.assertFalse(g["policy"]["historical_backfill_allowed"])
        self.assertFalse(g["policy"]["same_day_fill_allowed"])

    def test_legacy_dir_untouched(self):
        legacy = self.root / "artifacts/v10_forward_store"
        legacy.mkdir(parents=True)
        p = legacy / "sentinel"
        p.write_bytes(b"legacy read only")
        initialize(self.root)
        self.assertEqual(list(legacy.iterdir()), [p])
        self.assertEqual(p.read_bytes(), b"legacy read only")


if __name__ == "__main__":
    unittest.main()
