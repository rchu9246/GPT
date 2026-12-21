"""Isolated, read-only incident recovery preview; never emits tradable synthetic bars."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, account_id, _rebalance
from automation.v10.ledger import AppendOnlyLedger, replay_account, mark_to_market
from automation.v10.models import MarketBar
from automation.v10.phase2_research import INITIAL_CASH, MINIMUM_HISTORY
from automation.v11.integrity import reconcile, require, read_json

REPO = Path(__file__).resolve().parents[2]
RECEIPT_DIGEST = "f167b48d030b05e6bbe794fdd380d8bee38d30f1a258b4505a1aa4b957347173"
FIELDS = ("open", "high", "low", "close")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt():
    result = read_json(REPO / "config/v11/halt_recovery_receipt.json")
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    require(hashlib.sha256(canonical).hexdigest() == RECEIPT_DIGEST, "untrusted halt receipt")
    return result


def real_bar(symbol, session, row):
    require(row is not None and row["symbol"] == symbol, "missing or wrong-symbol ordinary quote")
    prices = [Decimal(str(row[k])) for k in FIELDS]
    require(all(p.is_finite() for p in prices), "invalid quote")
    require(type(row["volume"]) is int, "invalid volume")
    require(isinstance(row["observation_id"], str) and bool(row["observation_id"]), "missing observation lineage")
    bar = MarketBar(symbol, date.fromisoformat(session), *prices, row["volume"],
                    provider="TWSE_ARCHIVED", provider_observation_id=row["observation_id"])
    bar.validate()
    return bar


def compare_quote(bar, official):
    require(all(getattr(bar, key) == Decimal(official[key]) for key in FIELDS)
            and bar.volume == official["volume"], "official quote mismatch")


def mark(symbol, session, row, prior_row=None):
    """Return valuation only. A halted instrument never becomes a MarketBar."""
    r = receipt()
    if symbol == r["symbol"] and session == r["halt_session"]:
        require(row is None, "contradictory tradable quote during official halt")
        prior = real_bar(symbol, r["prior_session"], prior_row)
        compare_quote(prior, r["prior_quote"])
        return prior.close, "HALTED_INDICATIVE_PRIOR_CLOSE"
    bar = real_bar(symbol, session, row)
    if symbol == r["symbol"] and session == r["resume_session"]:
        compare_quote(bar, r["resume_quote"])
    return bar.close, "TRADABLE_OBSERVATION"


def pending_open(symbol, signal_session, observed_sessions):
    """Incident-specific hypothetical routing; never executes or consumes an order.

    Requires the observed full path from eligible signal through known exchange
    sessions. Caller must not pass future observations for a live decision.
    """
    r = receipt()
    require(symbol == r["symbol"] and signal_session in (r["prior_session"], r["halt_session"]),
            "outside reviewed incident")
    expected = ([r["halt_session"]] if signal_session == r["prior_session"] else []) + [r["resume_session"]]
    keys = sorted(observed_sessions)
    require(bool(keys) and keys == expected[:len(keys)], "incomplete or unexpected session path")
    if r["halt_session"] in observed_sessions:
        require(observed_sessions[r["halt_session"]] is None, "contradictory tradable quote during official halt")
    if r["resume_session"] not in observed_sessions:
        return {"status": "DEFERRED_CONFIRMED_HALT", "fill_created": False, "target_consumed": False}
    bar = real_bar(symbol, r["resume_session"], observed_sessions[r["resume_session"]])
    compare_quote(bar, r["resume_quote"])
    return {"status": "FIRST_TRADABLE_OPEN_OBSERVED_NO_FILL", "open": str(bar.open),
            "session": r["resume_session"], "fill_created": False, "target_consumed": False}


def evidence(root, session, expected_digest):
    p = root / "market_evidence" / (session + ".json")
    require(digest(p) == expected_digest, "untrusted incident market evidence")
    data = read_json(p)
    require(data["date"] == session, "evidence date mismatch")
    rows = {row["symbol"]: row for row in data["bars"]}
    require(len(rows) == len(data["bars"]), "duplicate quote")
    require(all(row["observation_id"] == data["source_sha256"] + ":" + s for s, row in rows.items()),
            "observation lineage mismatch")
    return rows


def preview(root):
    root = Path(root)
    r = receipt()
    prior, session = r["prior_session"], r["halt_session"]
    prior_rows = evidence(root, prior, r["prior_evidence_sha256"])
    rows = evidence(root, session, r["halt_evidence_sha256"])
    verified = reconcile(root, read_json(REPO / "docs/v11/twse_index_reference_20261221.json"))
    require(verified["independent_index_full_match"], "sealed benchmark mismatch")
    require(verified["unsealed_market_evidence"] == [session], "unexpected unsealed evidence")
    require(max(p.stem for p in (root / "runs").glob("*.json")) == prior, "unexpected sealed boundary")
    previous = {v["strategy_id"]: v for v in read_json(root / "runs" / (prior + ".json"))["strategies"]}
    affected, accounts = [], []
    for spec in SHADOW_STRATEGY_REGISTRY:
        sid = spec.strategy_id
        events = AppendOnlyLedger.load(root / "accounts" / (account_id(spec) + ".jsonl")).events
        consumed = {dict(e.payload)["target_event_id"] for e in events if e.event_type == "TARGET_EXECUTED"}
        require(all(e.event_id in consumed for e in events if e.event_type == "TARGETS"), "pending targets: preview cannot value a trading session")
        require(not _rebalance(spec, date.fromisoformat(session), date.fromisoformat(prior)), "rebalance session: preview is insufficient")
        state = replay_account(events, INITIAL_CASH)
        prices = {}
        for symbol, quantity in state.positions:
            price, kind = mark(symbol, session, rows.get(symbol), prior_rows.get(symbol))
            prices[symbol] = price
            if kind == "HALTED_INDICATIVE_PRIOR_CLOSE":
                affected.append({"strategy_id": sid, "symbol": symbol, "shares": quantity,
                                 "indicative_price": str(price), "indicative_value": str(price * quantity),
                                 "valuation_status": kind})
        market, equity = mark_to_market(state, prices)
        accounts.append({"strategy_id": sid, "cash": str(state.cash), "market_value": str(market),
                         "indicative_equity": str(equity), "indicative_daily_pnl": str(equity - Decimal(previous[sid]["equity"]))})
    total = sum(Decimal(a["indicative_equity"]) for a in accounts)
    pnl = total - INITIAL_CASH * len(accounts)
    return {"status": "HALT_RECOVERY_PREVIEW_PASS_NOT_SEALED", "session": session, "paper_only": True,
            "confirmed_sealed_days": verified["sealed_days"], "qualification_days_added": 0, "fills_created": 0,
            "accounts": accounts, "affected_positions": affected, "aggregate_indicative_equity": str(total),
            "aggregate_indicative_pnl": str(pnl), "aggregate_indicative_return": str(pnl / (INITIAL_CASH * len(accounts))),
            "market_evidence_days": len(list((root / "market_evidence").glob("*.json"))),
            "minimum_factor_history": MINIMUM_HISTORY, "pending_targets": 0,
            "corporate_actions_certified": False, "full_signal_replay_verified": False,
            "production_recovery_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(preview(args.root), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
