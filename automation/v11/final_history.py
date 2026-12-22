"""Final V11.2.2 cache evidence intake and isolated replay; never authorizes production."""
from __future__ import annotations
import argparse
import gzip
import json
from datetime import date,timedelta
from decimal import Decimal
from pathlib import Path
from automation.v11.cache_audit import load_calendar,read_cache,normalize_day,compare_held,MAX_BYTES
from automation.v11.integrity import require,read_json
from automation.v11.recovery_replay import snapshot
from automation.v11.sealed_replay import load_prefix_days,replay_loaded
from automation.v11.signal_integrity import RECEIPT,verify_cache_receipt,audit_loaded
from automation.v11.held_replay import read_held_receipt
from automation.v11.halt_recovery import REPO,FIELDS

HOLIDAYS={"2026-05-01","2026-06-19"}
EARLY_FIRST=date(2026,4,8)
EARLY_LAST=date(2026,6,30)
SPECIAL={"2026-09-30","2026-12-18"}

def expected_early():
    return {(EARLY_FIRST+timedelta(days=i)).isoformat() for i in range((EARLY_LAST-EARLY_FIRST).days+1)
            if (EARLY_FIRST+timedelta(days=i)).weekday()<5}-HOLIDAYS

def verify_export_scope(receipt):
    recovered=set(receipt["records"])
    missing=set(receipt.get("missing",[]))
    empty=set(receipt.get("empty",[]))
    require(not receipt.get("issues") and not receipt.get("rejected"),"unresolved export integrity failure")
    require(len(missing)==len(receipt.get("missing",[])) and len(empty)==len(receipt.get("empty",[])),
            "duplicate export status")
    require(not (recovered&missing or recovered&empty or missing&empty),"conflicting export status")
    require(recovered|missing|empty==expected_early()|HOLIDAYS|SPECIAL,"incomplete export date accounting")
    require(recovered<=expected_early()|SPECIAL,"unexpected non-trading cache data")
    require(empty<=HOLIDAYS,"empty cache on expected session")
    return recovered


def quote_diff(a,b):
    aa={r["symbol"]:r for r in a["bars"]};bb={r["symbol"]:r for r in b["bars"]}
    missing=sorted(set(aa)-set(bb));extra=sorted(set(bb)-set(aa))
    changed=[]
    for s in sorted(aa.keys()&bb.keys()):
        fields=[k for k in FIELDS if Decimal(aa[s][k])!=Decimal(bb[s][k])]
        if aa[s]["volume"]!=bb[s]["volume"]:fields.append("volume")
        if fields:changed.append({"symbol":s,"fields":fields,
                                 "html":{k:aa[s][k] for k in fields},"cache":{k:bb[s][k] for k in fields}})
    return {"html_only":missing,"cache_only":extra,"changed":changed}

def load_supplement(root,html,prior,new,receipt,reference):
    before=snapshot(root)
    prior_receipt=read_json(RECEIPT)
    verify_cache_receipt(prior,prior_receipt)
    verify_cache_receipt(new,receipt)
    days,sealed=load_prefix_days(root,html,prior)
    opens=expected_early()
    records=receipt["records"]
    verify_export_scope(receipt)
    require(set(reference)<=opens,"unexpected independently referenced dates")
    calendar={**load_calendar(),**reference}
    checked={}; diff=None; held_match=False
    for session,rec in sorted(records.items()):
        p=new/(session.replace("-","")+".json.gz")
        # For early dates lacking an independent index receipt, validate schema and digest
        # using the source cache's own index. Never count these as independently certified.
        if session not in calendar:
            with gzip.open(p,"rb") as f: raw=f.read(MAX_BYTES+1)
            require(len(raw)<=MAX_BYTES,"decompressed cache exceeds limit")
            obj=json.loads(raw); v=Decimal(obj["benchmark"])
            require(v.is_finite() and v>0,"invalid cache-only index")
            row=normalize_day(obj,session,v)
        else:
            row=read_cache(p,calendar)
        require(len(row["bars"])==rec["quotes"],"receipt quote count mismatch")
        day={**row,"bars":list(row["bars"].values())}
        checked[session]={"quotes":len(day["bars"]),"independent_index_match":session in calendar,
                          "raw_official_source_verified":False}
        if session=="2026-09-30":
            diff=quote_diff(days[session],day)
            # Candidate reconstruction intentionally tests historical cache inputs;
            # retain any independent HTML conflicts separately, not as resolved evidence.
            days[session]=day
        elif session=="2026-12-18":
            manifest=read_json(root/"runs"/"2026-12-15.json")
            held=read_held_receipt(REPO/"config/v11/held_quotes_20261218.json",{s for a in manifest["strategies"] for s,q in a["positions"]})
            compare_held(row,held);held_match=True
        else:
            require(session not in days,"unexpected historical overlap")
            days[session]=day
    require(snapshot(root)==before,"original archive modified")
    return days,sealed,{"verified_supplement_files":len(checked),"checked":checked,
        "expected_early_sessions":len(opens),"recovered_early_sessions":len(opens&set(records)),
        "missing_early_sessions":sorted(opens-set(records)),"september_30_cache_found":"2026-09-30" in records,
        "september_30_html_comparison":diff,"december_18_cache_found":"2026-12-18" in records,
        "december_18_held_quotes_match":held_match,"raw_source_certified":False,"corporate_actions_certified":False,
        "production_recovery_authorized":False,"qualification_days_added":0}

def run(root,html,prior,new,receipt,reference):
    before=snapshot(root)
    days,sealed,intake=load_supplement(root,html,prior,new,receipt,reference)
    signals=audit_loaded(root,days,sealed,len(read_json(RECEIPT)["records"])+len(receipt["records"]))
    replay=replay_loaded(root,days,sealed)
    require(before==snapshot(root),"original changed")
    return {"status":"CANDIDATE_HISTORY_REPLAY_ONLY","intake":intake,"signals":signals,"replay":replay,
            "production_recovery_authorized":False,"qualification_days_added":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","html","prior","new","receipt","reference"):p.add_argument(n,type=Path)
    a=p.parse_args()
    print(json.dumps(run(a.root,a.html,a.prior,a.new,read_json(a.receipt),read_json(a.reference)),indent=2,sort_keys=True))
