"""Read-only aggregate audit of a sealed V10 manifest; no performance certification."""
from decimal import Decimal
import argparse
import json
from pathlib import Path

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, REGISTRY_FINGERPRINT, account_id
from automation.v10.phase2_research import INITIAL_CASH

def D(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("non-finite financial value")
    return result

def audit(manifest):
    if manifest.get("paper_only") is not True or manifest.get("broker_orders_created") != 0:
        raise ValueError("paper-only manifest required")
    if manifest.get("strategy_registry_fingerprint") != REGISTRY_FINGERPRINT:
        raise ValueError("registry mismatch")
    expected = {s.strategy_id:s for s in SHADOW_STRATEGY_REGISTRY}
    rows = manifest["strategies"]
    if len(rows) != len(expected) or {r["strategy_id"] for r in rows} != set(expected):
        raise ValueError("incomplete or duplicate strategy set")
    groups = {}
    for r in rows:
        spec = expected[r["strategy_id"]]
        if r["account_id"] != account_id(spec) or r["spec_fingerprint"] != spec.spec_fingerprint:
            raise ValueError("account or strategy identity mismatch")
        equity, cash, market, pnl, costs = map(D, (r["equity"], r["cash"], r["market_value"], r["cumulative_pnl"], r["transaction_cost_cumulative"]))
        if cash+market != equity or equity-INITIAL_CASH != pnl or costs < 0:
            raise ValueError("accounting mismatch: "+spec.strategy_id)
        groups.setdefault(spec.hypothesis, []).append((pnl,costs))
    total = sum((D(r["cumulative_pnl"]) for r in rows),Decimal(0))
    capital = INITIAL_CASH*len(rows)
    benchmark = D(manifest["benchmark"]["twse_return"])
    return {"status":"REPORTED_MANIFEST_ARITHMETIC_ONLY","data_date":manifest["business_date"],
            "trading_days":manifest["forward_trading_days"],"paper_only":True,
            "strategy_count":len(rows),"profitable_strategies":sum(D(r["cumulative_pnl"])>0 for r in rows),
            "initial_capital":str(capital),"equity":str(capital+total),"net_pnl":str(total),
            "net_return":str(total/capital),"costs":str(sum((D(r["transaction_cost_cumulative"]) for r in rows),Decimal(0))),
            "reported_benchmark_return":str(benchmark),"benchmark_independently_verified":False,
            "group_returns":{k:str(sum((p for p,c in v),Decimal(0))/(INITIAL_CASH*len(v))) for k,v in groups.items()},
            "promotion_authorized":False,"real_money_trading":False}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("manifest",type=Path)
    args=parser.parse_args()
    print(json.dumps(audit(json.loads(args.manifest.read_text(encoding="utf-8"))),indent=2,sort_keys=True))

if __name__=="__main__":
    main()
