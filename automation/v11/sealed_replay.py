"""Reconstruct the existing sealed V10 prefix in a temporary store only."""
from __future__ import annotations
import argparse
import gzip
import json
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from automation.v10.forward_validation import ForwardMarketData, ForwardStore, run_forward_day, SHADOW_STRATEGY_REGISTRY, account_id
from automation.v10.ledger import AppendOnlyLedger
from automation.v11.cache_audit import audit, load_calendar, normalize_day, read_cache
from automation.v11.integrity import require, read_json, reconcile
from automation.v11.recovery_replay import snapshot, parse_report, require_reviewed, reviewed_reports


def _events(root,spec):
    return AppendOnlyLedger.load(root/"accounts"/(account_id(spec)+".jsonl")).events


# Independently checked GitHub source revisions:
# 35f35bdf5c15cae662d307cf21ffd64578164757 (2026-10-05) omitted signal_scores.
# c469a9db35de0476552a49bd85b83ebf7f1fd1c6 (2026-10-06) added signal_scores.
# Compatibility projection is limited to a transient candidate ledger, never historical writes.
LEGACY_TARGET_DATE = date(2026, 10, 5)


def project_legacy_schema(events):
    ledger=AppendOnlyLedger()
    for e in events:
        payload=dict(e.payload)
        if e.event_type=="TARGETS" and e.event_date==LEGACY_TARGET_DATE:
            require(set(payload)=={"signal_date","targets","signal_scores","spec_fingerprint"},
                    "unexpected candidate legacy projection payload")
            payload.pop("signal_scores")
        ledger.append(e.event_id,e.event_type,e.event_date,payload)
    return ledger.events


def compare_prefix(original, candidate):
    dates=sorted(p.stem for p in (original/"runs").glob("*.json"))
    require(dates==sorted(p.stem for p in (candidate/"runs").glob("*.json")),"prefix dates mismatch")
    counts={"account_days":0,"exact_equity":0,"exact_cash":0,"exact_positions":0,"exact_fees":0,"exact_fill_lists":0,
            "exact_eligible_counts":0,"exact_target_events":0,"target_events_compared":0,"exact_ledger_chains":0,
            "exact_target_weights":0,"exact_numeric_target_weights":0,"exact_non_target_events":0,"non_target_events_compared":0,
            "legacy_schema_only_target_events":0,"exact_ledger_chains_after_legacy_projection":0}
    mismatches=[]
    eligible_mismatches=[]
    target_payload_mismatches=[]
    for session in dates:
        a=read_json(original/"runs"/(session+".json")); b=read_json(candidate/"runs"/(session+".json"))
        if a["eligible_symbols"]==b["eligible_symbols"]:counts["exact_eligible_counts"]+=1
        else:eligible_mismatches.append({"date":session,"original":a["eligible_symbols"],"candidate":b["eligible_symbols"]})
        rows={v["strategy_id"]:v for v in b["strategies"]}
        for x in a["strategies"]:
            y=rows[x["strategy_id"]];counts["account_days"]+=1
            checks={"exact_equity":Decimal(x["equity"])==Decimal(y["equity"]),
                    "exact_cash":Decimal(x["cash"])==Decimal(y["cash"]),
                    "exact_positions":x["positions"]==y["positions"],
                    "exact_fees":Decimal(x["transaction_cost_cumulative"])==Decimal(y["transaction_cost_cumulative"]),
                    "exact_fill_lists":x["fills"]==y["fills"]}
            for k,v in checks.items():counts[k]+=int(v)
            if not all(checks.values()):
                mismatches.append({"date":session,"strategy_id":x["strategy_id"],"mismatch":[k for k,v in checks.items() if not v]})
    for spec in SHADOW_STRATEGY_REGISTRY:
        a,b=_events(original,spec),_events(candidate,spec)
        if a==b:counts["exact_ledger_chains"]+=1
        legacy=[e for e in a if e.event_type=="TARGETS" and e.event_date==LEGACY_TARGET_DATE and set(dict(e.payload))=={"signal_date","targets","spec_fingerprint"}]
        if legacy:
            projected=project_legacy_schema(b)
            if a==projected:counts["exact_ledger_chains_after_legacy_projection"]+=1
        old_non={e.event_id:e for e in a if e.event_type!="TARGETS"}
        new_non={e.event_id:e for e in b if e.event_type!="TARGETS"}
        for key in old_non.keys()|new_non.keys():
            counts["non_target_events_compared"]+=1
            x,y=old_non.get(key),new_non.get(key)
            if x is not None and y is not None and (x.event_date,x.event_type,x.payload)==(y.event_date,y.event_type,y.payload):
                counts["exact_non_target_events"]+=1
        targets={x.event_id:x for x in a if x.event_type=="TARGETS"}
        other={x.event_id:x for x in b if x.event_type=="TARGETS"}
        for key in targets.keys()|other.keys():
            counts["target_events_compared"]+=1
            x,y=targets.get(key),other.get(key)
            # Compare target event semantics, independently of earlier chain differences.
            if x is not None and y is not None and x.event_date==y.event_date and x.payload==y.payload:
                counts["exact_target_events"]+=1
            if x is not None and y is not None:
                px,py=dict(x.payload),dict(y.payload)
                if json.loads(px["targets"])==json.loads(py["targets"]): counts["exact_target_weights"]+=1
                if {k:Decimal(v) for k,v in json.loads(px["targets"]).items()}=={k:Decimal(v) for k,v in json.loads(py["targets"]).items()}: counts["exact_numeric_target_weights"]+=1
                if x.event_date==LEGACY_TARGET_DATE and x in legacy and set(py)-set(px)=={"signal_scores"} and all(py[k]==v for k,v in px.items()):
                    counts["legacy_schema_only_target_events"]+=1
                if px!=py: target_payload_mismatches.append({"date":str(x.event_date),"strategy_id":spec.strategy_id,"fields":sorted(k for k in px.keys()|py.keys() if px.get(k)!=py.get(k))})
    return {"counts":counts,"mismatches":mismatches,"eligible_mismatches":eligible_mismatches,
            "target_payload_mismatches":sorted(target_payload_mismatches,key=lambda o:(o["date"],o["strategy_id"])),"dates":len(dates)}


def load_prefix_days(root,html,cache):
    """Load checked source data for the existing sealed prefix; never mutate it."""
    result=audit(root,html,cache)
    require(not result["cache_files_rejected"],"rejected cache data")
    require(result["coverage"][0]["available_market_days"]==60,"initial warmup incomplete")
    reference=load_calendar()
    start=read_json(root/"forward_boundary.json")["forward_validation_start_date"]
    stop=max(p.stem for p in (root/"runs").glob("*.json"))
    days={}
    for p in cache.glob("*.json.gz"):
        s=f"{p.name[:4]}-{p.name[4:6]}-{p.name[6:8]}"
        if s not in reference or s>stop:continue
        checked=read_cache(p,reference)
        days[s]={"date":s,"benchmark":checked["benchmark"],"source_sha256":checked["source_sha256"],
                 "bars":list(checked["bars"].values())}
    for s,ref in reviewed_reports().items():
        if s>stop or s>=start:continue
        report=parse_report((html/(s+".html")).read_bytes(),s,reference[s])
        require_reviewed(report,ref)
        days[s]={"date":s,"benchmark":report["benchmark"],"source_sha256":report["source_sha256"],"bars":list(report["bars"].values())}
    for p in (root/"market_evidence").glob("*.json"):
        if p.stem<=stop:
            days[p.stem]=read_json(p)
    required=[s for s in reference if min(days)<=s<=stop]
    require(set(required)==set(days),"missing original-prefix calendar")
    sealed=[s for s in required if s>=start]
    require(sealed==sorted(p.stem for p in (root/"runs").glob("*.json")),"sealed calendar mismatch")
    return days,sealed


ORIGINAL_LOOKBACK_DAYS = 180


def point_in_time(days, session):
    """Reproduce the original inclusive date window; never expose future rows."""
    start=session-timedelta(days=ORIGINAL_LOOKBACK_DAYS)
    subset=[d for s,d in sorted(days.items()) if start<=date.fromisoformat(s)<=session]
    require(bool(subset),"no point-in-time inputs")
    return ForwardMarketData(subset),start


def replay(root,html,cache):
    return replay_loaded(root,*load_prefix_days(root,html,cache))


def replay_loaded(root,days,sealed):
    """Replay only the sealed dates using separately validated candidate inputs."""
    original=snapshot(root)
    start,stop=sealed[0],sealed[-1]
    reference=load_calendar()
    with tempfile.TemporaryDirectory(prefix="v11-sealed-replay-") as d:
        candidate=Path(d)
        store=ForwardStore(candidate)
        for session in sealed:
            as_of=date.fromisoformat(session)
            data,_=point_in_time(days,as_of)
            run_forward_day(data,as_of,store)
        comparison=compare_prefix(root,candidate)
        recon=reconcile(candidate,{s:reference[s] for s in sealed})
        require(recon["independent_index_full_match"],"candidate accounting reconciliation failed")
        last=read_json(candidate/"runs"/(stop+".json"))
        comparison["candidate_equity"]=str(sum(Decimal(a["equity"]) for a in last["strategies"]))
        comparison["candidate_reconciled_fills"]=recon["verified_sealed_fills"]
    require(original==snapshot(root),"original mutated")
    return {"status":"SEALED_PREFIX_REPLAY_CANDIDATE_ONLY","original_files_unchanged":len(original),
            "source_market_days_through_last_seal":len(days),"source_warmup_days":sum(s<start for s in days),
            "original_sealed_days":len(sealed),"comparison":comparison,
            "corporate_actions_certified":False,"cache_raw_source_verified":False,
            "production_recovery_authorized":False,"qualification_days_added":0,"new_official_fills":0}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("root","html","cache"):p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(replay(a.root,a.html,a.cache),indent=2,sort_keys=True))
