import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, account_id
from automation.v10.ledger import AppendOnlyLedger
from automation.v11.sealed_replay import compare_prefix

class SealedReplayComparisonTests(unittest.TestCase):
    def populate(self, root, weight="0.09", eligible=100, cash="100"):
        (root/"runs").mkdir()
        rows=[]
        for spec in SHADOW_STRATEGY_REGISTRY:
            rows.append(dict(strategy_id=spec.strategy_id,equity=cash,cash=cash,positions=[],transaction_cost_cumulative="0",fills=[]))
            ledger=AppendOnlyLedger()
            ledger.append("target","TARGETS",date(2026,10,5),{"targets":json.dumps({"2330":weight})})
            ledger.append("fill","PAPER_FILL",date(2026,10,5),{"symbol":"2330"})
            ledger.save(root/"accounts"/(account_id(spec)+".jsonl"))
        (root/"runs"/"2026-10-05.json").write_text(json.dumps({"eligible_symbols":eligible,"strategies":rows}))

    def test_numeric_equivalence_is_not_chain_equivalence(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            a.mkdir();b.mkdir()
            self.populate(a);self.populate(b,"0.090",99,"100.0")
            result=compare_prefix(a,b);c=result["counts"]
            self.assertEqual(c["exact_equity"],18)
            self.assertEqual(c["exact_numeric_target_weights"],18)
            self.assertEqual(c["exact_target_events"],0)
            self.assertEqual(c["exact_non_target_events"],18)
            self.assertEqual(c["exact_ledger_chains"],0)
            self.assertEqual(result["mismatches"],[])
            self.assertEqual(len(result["eligible_mismatches"]),1)
    def test_weight_and_account_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            a.mkdir();b.mkdir()
            self.populate(a);self.populate(b,"0.08",100,"99")
            result=compare_prefix(a,b)
            self.assertEqual(result["counts"]["exact_numeric_target_weights"],0)
            self.assertEqual(len(result["mismatches"]),18)
    def test_missing_session_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b"
            a.mkdir();b.mkdir()
            self.populate(a);self.populate(b)
            (b/"runs"/"2026-10-05.json").unlink()
            with self.assertRaises(Exception):
                compare_prefix(a,b)
