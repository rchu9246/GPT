"""Candidate-only append-once input and liquidity snapshots; no trade or network.

This format records normalized inputs, not the unavailable historical raw
response. A retrospective snapshot cannot attest pre-signal capture.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from copy import copy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median

from automation.v10.forward_validation import ForwardMarketData, FACTOR_NAMES, UNIVERSE_VERSION
from automation.v10.phase2_research import MINIMUM_HISTORY, MINIMUM_PRICE, MINIMUM_MEDIAN_TURNOVER, LIQUIDITY_LOOKBACK
from automation.v11.cache_audit import normalize_day, load_calendar
from automation.v11.final_history import load_supplement, expected_early
from automation.v11.integrity import read_json, require
from automation.v11.recovery_replay import snapshot
from automation.v11.sealed_replay import ORIGINAL_LOOKBACK_DAYS

METRIC = "MEDIAN_CLOSE_TIMES_VOLUME_20_V1"
D = Decimal

def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()

def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()

def put_once(path, payload):
    """Atomic no-replace publish; identical bytes are idempotent, conflict fails."""
    path.parent.mkdir(parents=True,exist_ok=True)
    require(not path.is_symlink(),"snapshot symlink rejected")
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        try:
            f.write(payload); f.flush(); os.fsync(f.fileno())
            try:
                os.link(temp,path)
            except FileExistsError:
                require(not path.is_symlink() and path.is_file() and path.read_bytes()==payload,
                        "immutable snapshot conflict: "+path.name)
        finally:
            temp.unlink(missing_ok=True)

class PreparedInputs:
    """Validate normalized content once, then expose bounded read-only windows."""
    def __init__(self, days, provenance):
        self.days=days
        self.receipts={}
        for s,d in sorted(days.items()):
            require(d["date"]==s and D(d["benchmark"]).is_finite() and D(d["benchmark"])>0,"invalid input day")
            normalized=normalize_day(d,s,D(d["benchmark"]))
            require(s in provenance,"missing provenance receipt")
            self.receipts[s]={"date":s,"normalized_sha256":digest(d),"claimed_provider_sha256":d["source_sha256"],
                             "quote_count":len(normalized["bars"]),"origin":provenance[s]}
        self.market=ForwardMarketData(list(days.values()))

    def window(self, dates):
        wanted={date.fromisoformat(s) for s in dates}
        view=copy(self.market)
        view.days={d:self.market.days[d] for d in wanted}
        view.bars_by_date={d:self.market.bars_by_date[d] for d in wanted}
        view.history={s:[b for b in rows if b.session_date in wanted] for s,rows in self.market.history.items()}
        return view

def build(days, session, calendar, provenance):
    # Single-session API never even parses future inputs.
    lower=(date.fromisoformat(session)-timedelta(days=ORIGINAL_LOOKBACK_DAYS)).isoformat()
    return build_prepared(PreparedInputs({s:d for s,d in days.items() if lower<=s<=session},provenance),session,calendar)

def build_prepared(prepared, session, calendar):
    dt=date.fromisoformat(session); lower=(dt-timedelta(days=ORIGINAL_LOOKBACK_DAYS)).isoformat()
    dates=sorted(s for s in prepared.days if lower<=s<=session)
    expected=sorted(s for s in calendar if lower<=s<=session)
    require(session in dates and set(dates)<=set(expected),"unexpected session coverage")
    inputs=[prepared.receipts[s] for s in dates]
    data=prepared.window(dates); eligible,excluded=data.eligibility(dt)
    require(bool(eligible),"empty eligible universe")
    factors=data.normalized_factors(dt,eligible)
    windows={}; medians={}
    for symbol in eligible:
        rows=[b for b in data.history[symbol] if b.session_date<=dt][-LIQUIDITY_LOOKBACK:]
        require(len(rows)==LIQUIDITY_LOOKBACK,"incomplete liquidity window")
        medians[symbol]=median([b.close*b.volume for b in rows])
        windows[symbol]=[str(b.session_date) for b in rows]
    order=sorted(eligible,key=lambda s:(medians[s],s)); denom=D(max(1,len(order)-1))
    ranks=[]
    for i,s in enumerate(order):
        require(D(i)/denom==factors[s]["liquidity"],"independent rank mismatch")
        ranks.append({"symbol":s,"rank_zero_based":i,"median_proxy_turnover":str(medians[s]),
                      "window_dates":windows[s],"factors":{k:str(factors[s][k]) for k in FACTOR_NAMES}})
    return {"schema":1,"session":session,"capture_class":"RETROSPECTIVE_CANDIDATE_NOT_AS_USED",
            "pre_signal_capture_certified":False,"provider_raw_certified":False,
            "actual_turnover_available":False,"metric":METRIC,"tie_break":"ascending median, symbol",
            "universe_version":UNIVERSE_VERSION,"minimum_history":MINIMUM_HISTORY,
            "minimum_price":str(MINIMUM_PRICE),"minimum_median_turnover":str(MINIMUM_MEDIAN_TURNOVER),
            "lookback_calendar_days":ORIGINAL_LOOKBACK_DAYS,"window_start":lower,
            "missing_expected_sessions":sorted(set(expected)-set(dates)),
            "inputs":inputs,"excluded":{s:list(v) for s,v in excluded.items()},"eligible_ranked":ranks,
            "production_recovery_authorized":False}

def persist(root, result, days):
    for row in result["inputs"]:
        day=days[row["date"]]; h=row["normalized_sha256"]
        require(digest(day)==h,"normalized data changed")
        put_once(root/"inputs"/(h+".json"),encode(day))
    path=root/"sessions"/(result["session"]+".json")
    put_once(path,encode(result))
    return digest(result)

def verify(root, session, expected_digest, calendar, provenance):
    require(date.fromisoformat(session).isoformat()==session,"invalid session")
    path=root/"sessions"/(session+".json")
    require(not path.is_symlink(),"snapshot symlink rejected")
    saved=read_json(path)
    require(digest(saved)==expected_digest,"snapshot digest mismatch")
    days={}
    for row in saved["inputs"]:
        h=row["normalized_sha256"]
        require(len(h)==64 and all(c in "0123456789abcdef" for c in h),"invalid digest")
        p=root/"inputs"/(h+".json")
        require(not p.is_symlink(),"input symlink rejected")
        day=read_json(p)
        require(digest(day)==h and day["date"]==row["date"],"snapshot input tamper")
        require(row["date"] not in days,"duplicate reference")
        days[row["date"]]=day
    rebuilt=build(days,session,calendar,provenance)
    require(saved==rebuilt,"snapshot semantic mismatch")
    return rebuilt

def capture_before_candidate_signal(root, days, session, calendar, provenance):
    """Isolated future-candidate gate: seal input/rank evidence before exposing it.

    Calling this function does not prove a trusted capture timestamp or
    authorize production. The caller must independently anchor the returned
    digest before a later signal can claim point-in-time provenance.
    """
    result=build(days,session,calendar,provenance)
    h=persist(root,result,days)
    checked=verify(root,session,h,calendar,provenance)
    return {"snapshot_sha256":h,"session":session,"verified_rank_inputs":checked["eligible_ranked"],
            "historical_as_used_certified":False,"production_recovery_authorized":False}

def audit(root, html, prior, new, receipt, reference, out, previous):
    original=snapshot(root); require(not out.exists(),"new isolated snapshot directory required")
    days,sealed,_=load_supplement(root,html,prior,new,receipt,reference)
    calendar=set(load_calendar())|expected_early()
    provenance={s:("ARCHIVED_NORMALIZED_SESSION" if (root/"market_evidence"/(s+".json")).is_file()
                    else "RECEIPT_VERIFIED_NORMALIZED_CACHE" if (prior/(s.replace("-","")+".json.gz")).is_file() or
                    (new/(s.replace("-","")+".json.gz")).is_file() else "REVIEWED_HTML_NORMALIZATION")
                for s in days}
    relevant={r["date"]:r for r in previous["dates"]}
    records=[]; affected=Counter(); sources=Counter(provenance[s] for s in previous["affected_window_dates"])
    first=(date.fromisoformat(sealed[0])-timedelta(days=ORIGINAL_LOOKBACK_DAYS)).isoformat()
    prepared=PreparedInputs({s:d for s,d in days.items() if first<=s<=sealed[-1]},provenance)
    # Write each unique normalized input once and independently reload it by digest.
    restored={}
    for s,row in prepared.receipts.items():
        h=row["normalized_sha256"]; p=out/"inputs"/(h+".json")
        put_once(p,encode(prepared.days[s]))
        require(not p.is_symlink(),"snapshot input symlink")
        d=read_json(p)
        require(digest(d)==h and d["date"]==s,"snapshot input tamper")
        restored[s]=d
    independently_loaded=PreparedInputs(restored,provenance)
    for session in sealed:
        result=build_prepared(prepared,session,calendar)
        p=out/"sessions"/(session+".json"); put_once(p,encode(result))
        sha=digest(result)
        checked=read_json(p)
        require(digest(checked)==sha and checked==build_prepared(independently_loaded,session,calendar),
                "snapshot digest or semantic mismatch")
        manifest=read_json(root/"runs"/(session+".json"))
        ranks={r["symbol"]:r for r in checked["eligible_ranked"]}
        require(len(ranks)==manifest["eligible_symbols"],"eligible count differs from archived run")
        direct=sum(D(v)!=D(ranks[r["symbol"]]["factors"][k]) for r in manifest["top_candidates"]
                   for k,v in r["factor_scores"].items())
        if session in relevant:
            require(direct==len(relevant[session]["direct_rank_differences"]),"changed direct audit result")
            affected["direct_factor_differences"]+=direct
            for event in relevant[session]["target_differences"]:
                for row in event["differences"]:
                    require(ranks[row["symbol"]]["rank_zero_based"]==row["candidate_liquidity_rank"],
                            "changed candidate rank")
                affected["unresolved_target_events"]+=1
        else:
            require(direct==0,"new archived factor differences")
        records.append({"date":session,"sha256":sha,"eligible":len(ranks),"excluded":len(checked["excluded"]),
                        "source_sessions":len(checked["inputs"]),"missing_expected_sessions":checked["missing_expected_sessions"],
                        "direct_factor_differences":direct,"verified":True})
    for row in prepared.receipts.values():
        h=row["normalized_sha256"]; require(digest(read_json(out/"inputs"/(h+".json")))==h,"post-audit input tamper")
    require(snapshot(root)==original,"original archive changed")
    return {"status":"CANDIDATE_SNAPSHOTS_VERIFIED_HISTORICAL_REPAIR_BLOCKED",
            "metric":METRIC,"snapshots_verified":len(records),"unique_normalized_inputs":len(list((out/"inputs").glob("*.json"))),
            "window_source_counts":dict(sources),"historical_as_used_snapshots_recovered":0,
            "scope_dates":previous["affected_window_dates"],"counts":dict(affected),"sessions":records,
            "original_files_unchanged":len(original),"new_official_fills":0,"qualification_days_added":0,
            "production_recovery_authorized":False,"pre_signal_capture_certified":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","html","prior","new","receipt","reference","out","previous"):p.add_argument(n,type=Path)
    a=p.parse_args()
    print(json.dumps(audit(a.root,a.html,a.prior,a.new,read_json(a.receipt),read_json(a.reference),a.out,read_json(a.previous)),indent=2,sort_keys=True))
