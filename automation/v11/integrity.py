"""Read-only evidence reconciliation. Never creates orders, marks or manifests."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from decimal import Decimal
from zipfile import ZipFile

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, REGISTRY_FINGERPRINT, account_id
from automation.v10.ledger import AppendOnlyLedger, replay_account, mark_to_market
from automation.v10.phase2_research import INITIAL_CASH, BASELINE_COST
from automation.v11.audit import audit, D


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def archive_delta(original, candidate):
    """Compare uncompressed member bytes, rejecting duplicates and unsafe paths."""
    def digest(path):
        with ZipFile(path) as archive:
            names=archive.namelist()
            require(len(names)==len(set(names)), "duplicate archive member")
            require(all(not Path(n).is_absolute() and ".." not in Path(n).parts and "\\" not in n for n in names), "unsafe archive path")
            return {n:hashlib.sha256(archive.read(n)).hexdigest() for n in names if not n.endswith("/")}
    a,b=digest(original),digest(candidate)
    return {"original_files":len(a),"candidate_files":len(b),
            "added":sorted(b.keys()-a.keys()),"removed":sorted(a.keys()-b.keys()),
            "changed":sorted(k for k in a.keys()&b.keys() if a[k]!=b[k])}


def reconcile(root: Path, independent_index: dict[str,str]|None=None):
    """Verify ledger chains, sealed dates, cash/positions, fills, marks, and benchmark.

    Independent index values are an explicit caller-supplied reference, not a
    certificate of stock prices, data publication time or corporate actions.
    """
    root=Path(root)
    runs=sorted((root/"runs").glob("*.json"))
    require(bool(runs),"no sealed manifests")
    dates=[date.fromisoformat(p.stem) for p in runs]
    sealed=set(dates)
    registry=read_json(root/"strategy_registry.json")
    require(registry["registry_fingerprint"]==REGISTRY_FINGERPRINT,"registry fingerprint")
    require(read_json(root/"forward_boundary.json")["forward_validation_start_date"]==str(dates[0]),"boundary mismatch")
    specs={s.strategy_id:s for s in SHADOW_STRATEGY_REGISTRY}
    expected_ids={account_id(s) for s in specs.values()}
    require({p.stem for p in (root/"accounts").glob("*.jsonl")}==expected_ids,"account file set mismatch")
    ledgers={sid:AppendOnlyLedger.load(root/"accounts"/f"{account_id(spec)}.jsonl").events for sid,spec in specs.items()}
    unsealed={sid:sorted({str(e.event_date) for e in events if e.event_date not in sealed})
              for sid,events in ledgers.items() if any(e.event_date not in sealed for e in events)}
    require(not unsealed,"unsealed account events: "+json.dumps(unsealed))
    benchmark=AppendOnlyLedger.load(root/"benchmark.jsonl").events
    require([e.event_date for e in benchmark]==dates and all(e.event_type=="BENCHMARK_MARK" for e in benchmark),"benchmark ledger dates/type mismatch")
    evidence={}
    for session in dates:
        d=read_json(root/"market_evidence"/f"{session}.json")
        require(d["date"]==str(session),"market evidence date mismatch")
        rows={r["symbol"]:r for r in d["bars"]}
        require(len(rows)==len(d["bars"]),"duplicate symbol in market evidence")
        require(all(D(r["open"])>0 and D(r["close"])>0 for r in rows.values()),"nonpositive market marks")
        evidence[session]=(d,rows)
    previous={sid:INITIAL_CASH for sid in specs}
    previous_fees={sid:Decimal(0) for sid in specs}
    first=D(evidence[dates[0]][0]["benchmark"])
    require(first>0,"invalid benchmark base")
    fills=0
    for i,(session,path,b_event) in enumerate(zip(dates,runs,benchmark),1):
        m=read_json(path)
        audit(m)
        require(m["business_date"]==m["data_date"]==str(session) and m["forward_trading_days"]==i,"manifest date/count mismatch")
        require(m["account_ids"]==[r["account_id"] for r in m["strategies"]],"manifest account list mismatch")
        require(read_json(root/"reports"/path.name)==m,"report manifest mismatch")
        day,rows=evidence[session]
        level=D(day["benchmark"])
        require(level>0 and D(dict(b_event.payload)["twse_index"])==D(m["benchmark"]["twse_index"])==level,"benchmark level mismatch")
        ret=level/first-1
        require(D(m["benchmark"]["twse_return"])==ret,"benchmark return mismatch")
        day_fills=0
        for r in m["strategies"]:
            sid=r["strategy_id"]; spec=specs[sid]
            events=tuple(e for e in ledgers[sid] if e.event_date<=session)
            state=replay_account(events,INITIAL_CASH)
            closes={s:D(rows[s]["close"]) for s,q in state.positions if s in rows}
            require(len(closes)==len(state.positions),f"missing sealed mark {session} {sid}")
            market,equity=mark_to_market(state,closes)
            require(state.cash>=0,f"negative cash {session} {sid}")
            for field,value in {"cash":state.cash,"market_value":market,"equity":equity,
                    "cumulative_pnl":equity-INITIAL_CASH,"daily_pnl":equity-previous[sid],
                    "transaction_cost_cumulative":state.fees,"transaction_cost":state.fees-previous_fees[sid],
                    "return":equity/INITIAL_CASH-1,"benchmark_return":ret,"excess_return":equity/INITIAL_CASH-1-ret}.items():
                require(D(r[field])==value,f"{field} mismatch {session} {sid}")
            require(tuple((s,int(q)) for s,q in r["positions"])==state.positions,f"position mismatch {session} {sid}")
            require(D(r["realized_pnl"])==state.realized_pnl,f"realized PnL mismatch {session} {sid}")
            unrealized=sum(((closes[s]-dict(state.average_costs)[s])*q for s,q in state.positions),Decimal(0))
            require(D(r["unrealized_pnl"])==unrealized,f"unrealized PnL mismatch {session} {sid}")
            current=[e for e in events if e.event_date==session and e.event_type=="PAPER_FILL"]
            require(r["fills"]==[dict(e.payload)["fill_id"] for e in current],f"fill list mismatch {session} {sid}")
            for e in current:
                p=dict(e.payload); symbol=p["symbol"]; qty=int(p["quantity"]); price=D(p["price"])
                signal=date.fromisoformat(p["signal_date"]); target=next((t for t in events if t.event_id==p["target_event_id"]),None)
                require(target is not None and target.event_type=="TARGETS" and target.event_date==signal<session,"invalid target lineage")
                require(p["lineage"]==spec.spec_fingerprint and p["reference"]=="TWSE_ACTUAL_NEXT_TRADABLE_OPEN","invalid fill lineage")
                require(symbol in rows and price==D(rows[symbol]["open"]) and p["observation_id"]==rows[symbol]["observation_id"],"fill vs sealed open mismatch")
                require(not any(signal<d<session and symbol in evidence[d][1] for d in dates),"fill not first sealed tradable open")
                rate=BASELINE_COST.buy_commission if qty>0 else BASELINE_COST.sell_commission+BASELINE_COST.sell_tax
                require(qty!=0 and D(p["fee"])==price*abs(qty)*rate,"fee mismatch")
            day_fills+=len(current)
            previous[sid]=equity; previous_fees[sid]=state.fees
        require(m["fill_count"]==day_fills,"manifest fill count mismatch")
        fills+=day_fills
    official=independent_index or {}
    compared=[d for d in dates if str(d) in official]
    mismatches=[str(d) for d in compared if D(official[str(d)])!=D(evidence[d][0]["benchmark"])]
    supplied_in_window={date.fromisoformat(d) for d in official if str(dates[0])<=d<=str(dates[-1])}
    missing_sessions=sorted(str(d) for d in supplied_in_window-sealed)
    full=bool(official) and len(compared)==len(dates) and not mismatches and not missing_sessions
    extra=sorted(p.stem for p in (root/"market_evidence").glob("*.json") if date.fromisoformat(p.stem) not in sealed)
    missing_by_date={}
    for day in extra:
        evidence_day=read_json(root/"market_evidence"/f"{day}.json")
        available={r["symbol"] for r in evidence_day["bars"]}
        missing_by_date[day]={sid:[s for s,q in replay_account(events,INITIAL_CASH).positions if s not in available]
                             for sid,events in ledgers.items() if any(s not in available for s,q in replay_account(events,INITIAL_CASH).positions)}
    aggregate=audit(read_json(runs[-1]))
    return {"status":"SEALED_ACCOUNT_RECONCILIATION_PASS","sealed_days":len(dates),
            "account_day_checks":len(dates)*len(specs),"account_chains":len(specs),"benchmark_chain":True,
            "verified_sealed_fills":fills,"ledger_events":sum(len(e) for e in ledgers.values()),
            "independent_index_matches":len(compared)-len(mismatches),"index_mismatches":mismatches,
            "index_reference_missing_sessions":missing_sessions,"independent_index_full_match":full,
            "unsealed_market_evidence":extra,"missing_held_quotes_on_unsealed_market_evidence":missing_by_date,
            "aggregate":aggregate,"stock_prices_independently_certified":False,
            "corporate_actions_certified":False,"promotion_authorized":False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("--index",type=Path,help="date-to-close reference JSON")
    args=parser.parse_args()
    print(json.dumps(reconcile(args.root, read_json(args.index) if args.index else None),indent=2,sort_keys=True))

if __name__=="__main__":
    main()
