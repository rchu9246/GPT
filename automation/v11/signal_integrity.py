"""Read-only point-in-time V10 signal audit. Missing evidence fails closed.

No inferred historical scores, eligibility overrides, or production writes.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from automation.v10.forward_validation import (
    SHADOW_STRATEGY_REGISTRY, FACTOR_NAMES, account_id,
)
from automation.v10.ledger import AppendOnlyLedger
from automation.v11.integrity import require, read_json
from automation.v11.recovery_replay import snapshot
from automation.v11.sealed_replay import load_prefix_days, point_in_time

RECEIPT = Path(__file__).resolve().parents[2]/"docs/v11/cache_export_receipt_20261222.json"


def verify_cache_receipt(cache, receipt):
    """Verify exact known export files; reject silently changed or extra files."""
    records=receipt["records"]
    expected={s.replace("-","")+".json.gz" for s in records}
    actual={p.name for p in cache.glob("*.json.gz")}
    require(expected==actual,"cache receipt file set mismatch")
    for session,row in records.items():
        p=cache/(session.replace("-","")+".json.gz")
        require(p.is_file() and not p.is_symlink(),"nonregular receipt file")
        require(hashlib.sha256(p.read_bytes()).hexdigest()==row["sha256"],"cache receipt hash mismatch: "+session)


def audit_signals(root,html,cache):
    receipt=read_json(RECEIPT)
    verify_cache_receipt(cache,receipt)
    return audit_loaded(root,*load_prefix_days(root,html,cache),len(receipt["records"]))


def audit_loaded(root,days,sealed,verified_cache_files):
    """Audit separately validated in-memory candidate input, not production."""
    before=snapshot(root)
    events={}; legacy_missing=[]
    for spec in SHADOW_STRATEGY_REGISTRY:
        ledger=AppendOnlyLedger.load(root/"accounts"/(account_id(spec)+".jsonl"))
        for e in ledger.events:
            if e.event_type=="TARGETS":
                key=(e.event_date.isoformat(),spec.strategy_id)
                require(key not in events,"duplicate strategy target date")
                payload=dict(e.payload)
                if "signal_scores" not in payload:
                    require(key[0]=="2026-10-05","unexpected missing signal_scores after schema upgrade")
                    require(set(payload)=={"signal_date","targets","spec_fingerprint"},"unexpected legacy target schema")
                    legacy_missing.append(key)
                    events[key]=None
                else:
                    events[key]=json.loads(payload["signal_scores"])
    require(len(legacy_missing)==len(SHADOW_STRATEGY_REGISTRY),"incomplete legacy schema evidence")
    require(bool(events),"no sealed target scores")
    daily=[]; target_diff=[]; matched=0; checked=0; rank_differences=Counter()
    for s in sealed:
        session=date.fromisoformat(s)
        data,start=point_in_time(days,session)
        manifest=read_json(root/"runs"/(s+".json"))
        eligible,excluded=data.eligibility(session)
        factors=data.normalized_factors(session,eligible)
        reasons=Counter(r for rs in excluded.values() for r in rs)
        reason_delta={k:reasons[k]-manifest["exclusion_reasons"].get(k,0)
                      for k in sorted(set(reasons)|set(manifest["exclusion_reasons"]))}
        factor_dif=Counter(); missing=[]; rank_examples=[]
        for row in manifest["top_candidates"]:
            sym=row["symbol"]
            if sym not in factors:
                missing.append(sym);continue
            for factor in FACTOR_NAMES:
                checked+=1
                a,b=Decimal(row["factor_scores"][factor]),factors[sym][factor]
                if a==b:matched+=1
                else:
                    factor_dif[factor]+=1
                    rank_examples.append({"symbol":sym,"factor":factor,"original":str(a),"candidate":str(b)})
        rank_differences.update(factor_dif)
        for spec in SHADOW_STRATEGY_REGISTRY:
            old=events.get((s,spec.strategy_id))
            if old is None:continue
            weights=dict(spec.weights)
            denominator=sum(Decimal(v) for v in weights.values())
            new={sym: str(sum((factors[sym][k]*Decimal(weights[k]) for k in FACTOR_NAMES),Decimal(0))/denominator)
                 for sym in old if sym in factors}
            dif=[sym for sym in old if sym not in new or Decimal(old[sym])!=Decimal(new[sym])]
            if dif:target_diff.append({"date":s,"strategy":spec.strategy_id,"differing_symbols":dif})
        history_only={sym:len(data.history[sym]) for sym,rs in excluded.items() if rs==("INSUFFICIENT_HISTORY",)}
        available_start=min(data.days)
        daily.append({"date":s,"original_query_start":start.isoformat(),"available_first_session":available_start.isoformat(),
                      "pre_reviewed_calendar_gap":start<date.fromisoformat(min(days)),
                      "original_eligible":manifest["eligible_symbols"],"candidate_eligible":len(eligible),
                      "exclusion_reason_delta":reason_delta,"history_only_exclusions":history_only,
                      "missing_original_top_symbols":missing,"factor_differences":dict(factor_dif),
                      "factor_difference_details":rank_examples})
    require(before==snapshot(root),"original archive changed")
    return {"status":"SIGNAL_PROVENANCE_BLOCKED","sealed_days":len(sealed),
            "original_files_unchanged":len(before),"verified_cache_files":verified_cache_files,
            "target_events":len(events),"legacy_scores_not_recorded":len(legacy_missing),"target_score_events_different":len(target_diff),
            "target_score_events_exact":len(events)-len(legacy_missing)-len(target_diff),"target_differences":target_diff,
            "original_top_factor_values_compared":checked,"original_top_factor_values_exact":matched,
            "top_factor_mismatch_counts":dict(rank_differences),
            "dates_with_top_factor_mismatches":sum(bool(d["factor_differences"] or d["missing_original_top_symbols"]) for d in daily),
            "daily":daily,"full_1218_market_certified":False,"historical_input_provenance_certified":False,
            "corporate_actions_certified":False,"production_recovery_authorized":False,
            "qualification_days_added":0,"new_official_fills":0}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","html","cache"):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    print(json.dumps(audit_signals(args.root,args.html,args.cache),indent=2,sort_keys=True))
