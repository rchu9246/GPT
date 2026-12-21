"""Read-only held-position marks; never treat a web-text subset as market coverage."""
from __future__ import annotations

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from datetime import date

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, account_id, _rebalance
from automation.v10.ledger import AppendOnlyLedger, replay_account, mark_to_market
from automation.v10.phase2_research import INITIAL_CASH
from automation.v11.halt_recovery import REPO, FIELDS, real_bar
from automation.v11.integrity import require, read_json
from automation.v11.recovery_replay import replay, snapshot, parse_report, require_reviewed, reviewed_reports

HELD_RECEIPT_HASH = "e8df29d75f969a1d28d2156a712cf17d5c994f93334e826b6a6acb1703c23e79"


def read_held_receipt(path, expected_symbols):
    raw = Path(path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == HELD_RECEIPT_HASH, "unreviewed held quote receipt")
    data = json.loads(raw)
    require(data["date"] == "2026-12-18" and data["benchmark"] == "38437.38", "wrong session/index")
    require(data["scope"] == "held_symbols_only_web_text_not_raw_report", "wrong scope")
    require(not data["conflicts"] and not data["missing"], "incomplete or conflicting held evidence")
    rows = {}
    lines = set()
    for item in data["quotes"]:
        s = item["symbol"]
        require(s not in rows and item["line"] not in lines, "duplicate held row")
        lines.add(item["line"])
        row = {k:str(Decimal(item[k].replace(",", ""))) for k in FIELDS}
        row.update(symbol=s, volume=int(item["volume"].replace(",", "")),
                   observation_id=f"TWSE_WEB_TEXT:{HELD_RECEIPT_HASH}:{item['line']}")
        real_bar(s, data["date"], row)
        rows[s] = row
    require(set(rows) == set(expected_symbols), "held universe mismatch")
    return rows


def indicative_day(states, rows, session, last_equity):
    # No state mutation, no imputed ordinary missing price.
    results = []
    for sid, state in sorted(states.items()):
        prices = {s:real_bar(s,session,rows.get(s)).close for s,q in state.positions}
        market, equity = mark_to_market(state, prices)
        require(equity == state.cash + market, "account identity")
        results.append({"strategy_id":sid,"cash":str(state.cash),"market_value":str(market),
                        "indicative_equity":str(equity),"daily_pnl":str(equity-last_equity[sid]),
                        "fees_unchanged":str(state.fees)})
    total = sum(Decimal(a["indicative_equity"]) for a in results)
    return {"date":session,"accounts":results,"indicative_equity":str(total),
            "indicative_net_pnl":str(total-INITIAL_CASH*len(results)), "fills":0,
            "sealed":False,"qualification_days_added":0}


def extend_preview(root, html_dir):
    before = snapshot(root)
    prefix = replay(root, html_dir)
    require([s["date"] for s in prefix["preview_sessions"]] == ["2026-12-16","2026-12-17"], "unexpected full report prefix")
    states = {}
    for spec in SHADOW_STRATEGY_REGISTRY:
        events = AppendOnlyLedger.load(root/"accounts"/(account_id(spec)+".jsonl")).events
        states[spec.strategy_id] = replay_account(events, INITIAL_CASH)
    held = {s for state in states.values() for s,q in state.positions}
    rows = read_held_receipt(REPO/"config/v11/held_quotes_20261218.json",held)
    prior = {a["strategy_id"]:Decimal(a["indicative_equity"]) for a in prefix["preview_sessions"][-1]["accounts"]}
    require(not any(_rebalance(s,date(2026,12,18),date(2026,12,17)) for s in SHADOW_STRATEGY_REGISTRY),"unexpected rebalance")
    day18 = indicative_day(states,rows,"2026-12-18",prior)
    day18["scope"] = "HELD_QUOTES_ONLY_NOT_FULL_MARKET"
    prior = {a["strategy_id"]:Decimal(a["indicative_equity"]) for a in day18["accounts"]}
    full21 = parse_report((html_dir/"2026-12-21.html").read_bytes(),"2026-12-21","39520.69")
    require_reviewed(full21,reviewed_reports()["2026-12-21"])
    day21 = indicative_day(states,full21["bars"],"2026-12-21",prior)
    day21["scope"] = "FROZEN_POSITIONS_ONLY_REBALANCE_NOT_RUN"
    day21["rebalance_strategies_blocked"] = sum(_rebalance(s,date(2026,12,21),date(2026,12,18)) for s in SHADOW_STRATEGY_REGISTRY)
    require(before == snapshot(root),"source mutation")
    return {"status":"HELD_POSITION_PREVIEW_ONLY","full_market_recovery":False,
            "held_symbols":len(held),"held_quotes_verified":len(rows),"source_files_unchanged":len(before),
            "confirmed_sealed_days":prefix["confirmed_sealed_days"],"full_report_history_dates":prefix["unique_available_history_dates"],
            "held_receipt_sha256":HELD_RECEIPT_HASH,"indicative_sessions":[day18,day21],
            "corporate_actions_certified":False,"full_point_in_time_history_verified":False,
            "qualification_days_added":0,"fills_created":0,"production_recovery_authorized":False,
            "full_market_1218_missing":True}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("html_dir",type=Path)
    args=p.parse_args()
    print(json.dumps(extend_preview(args.root,args.html_dir),indent=2,sort_keys=True))
