"""Offline, read-only V10 normalized-cache intake audit. Never authorizes trading."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from collections import Counter

from automation.v11.halt_recovery import REPO, FIELDS, real_bar
from automation.v11.integrity import require, read_json, reconcile
from automation.v11.recovery_replay import parse_report, require_reviewed, reviewed_reports, compare_archive, snapshot
from automation.v11.held_replay import read_held_receipt

CALENDAR_HASH = "0f61b84e2510d4ada689d79437960493cf0e12a68c5580302fe744b2c9422a4b"
MAX_BYTES = 8 * 1024 * 1024


def load_calendar():
    raw=(REPO/"config/v11/warmup_calendar_20261222.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest()==CALENDAR_HASH,"calendar receipt digest mismatch")
    prior=json.loads(raw)["closes"]
    forward=read_json(REPO/"docs/v11/twse_index_reference_20261221.json")
    require(not set(prior)&set(forward),"calendar overlap")
    return dict(sorted({**prior,**forward}.items()))


def normalize_day(obj, session, expected_index):
    require(obj["date"]==session,"wrong market date")
    require(Decimal(obj["benchmark"])==Decimal(expected_index),"index mismatch")
    sha=obj["source_sha256"]
    require(isinstance(sha,str) and re.fullmatch("[0-9a-f]{64}",sha) is not None,"invalid claimed source digest")
    rows={}
    for r in obj["bars"]:
        s=r["symbol"]
        require(isinstance(s,str) and re.fullmatch("[1-9][0-9]{3}",s) is not None,"invalid stock symbol")
        require(s not in rows,"duplicate symbol")
        require(r["observation_id"]==f"{sha}:{s}","observation lineage mismatch")
        real_bar(s,session,r)
        rows[s]=r
    require(len(rows)>=500,"incomplete market coverage")
    return {"date":session,"benchmark":str(obj["benchmark"]),"source_sha256":sha,"bars":rows}


def read_cache(path, calendar):
    p=Path(path)
    require(not p.is_symlink() and p.is_file(),"not a regular cache file")
    require(re.fullmatch(r"[0-9]{8}\.json\.gz",p.name) is not None,"unexpected filename")
    session=date(int(p.name[:4]),int(p.name[4:6]),int(p.name[6:8])).isoformat()
    require(session in calendar,"date outside reviewed calendar")
    require(p.stat().st_size<=MAX_BYTES,"compressed cache exceeds limit")
    with gzip.open(p,"rb") as f:
        raw=f.read(MAX_BYTES+1)
    require(len(raw)<=MAX_BYTES,"decompressed cache exceeds limit")
    obj=json.loads(raw)
    row=normalize_day(obj,session,calendar[session])
    row["cache_sha256"]=hashlib.sha256(p.read_bytes()).hexdigest()
    return row


def same_quotes(a,b):
    require(set(a["bars"])==set(b["bars"]),"overlap symbol set mismatch")
    for s,r in a["bars"].items():
        other=b["bars"][s]
        require(all(Decimal(r[k])==Decimal(other[k]) for k in FIELDS) and r["volume"]==other["volume"],
                "overlap quote mismatch: "+s)
    return len(a["bars"])


def compare_held(day, held):
    for s,r in held.items():
        require(s in day["bars"],"held symbol missing: "+s)
        q=day["bars"][s]
        require(all(Decimal(r[k])==Decimal(q[k]) for k in FIELDS) and r["volume"]==q["volume"],
                "held quote mismatch: "+s)


def coverage(days, calendar, as_of):
    window=[s for s in calendar if s<=as_of][-60:]
    require(len(window)==60,"insufficient reviewed calendar")
    available=[d for d in window if d in days]
    count=Counter(s for d in available for s in days[d]["bars"])
    return {"as_of":as_of,"window_first":window[0],"window_last":window[-1],
            "expected_sessions":60,"available_market_days":len(available),
            "missing_sessions":[d for d in window if d not in days],
            "symbols_with_60_observations_within_window":sum(v==60 for v in count.values()),
            "note":"calendar-window count only; not final eligibility or corporate-action approval"}


def audit(root, html_dir, cache_dir=None):
    before=snapshot(root)
    reviewed=load_calendar()
    forward=read_json(REPO/"docs/v11/twse_index_reference_20261221.json")
    original=reconcile(root,forward)
    require(original["independent_index_full_match"],"archive reconciliation failed")
    days={}
    for p in sorted((root/"market_evidence").glob("*.json")):
        days[p.stem]=normalize_day(read_json(p),p.stem,reviewed[p.stem])
    html_checks={}
    for s,ref in reviewed_reports().items():
        p=html_dir/(s+".html")
        day=parse_report(p.read_bytes(),s,reviewed[s])
        require_reviewed(day,ref)
        if s in days:
            html_checks[s]=same_quotes(day,days[s])
        else:
            days[s]=day
    known=set(days)
    receipt=REPO/"config/v11/held_quotes_20261218.json"
    manifest=read_json(root/"runs"/"2026-12-15.json")
    held=read_held_receipt(receipt,{s for a in manifest["strategies"] for s,q in a["positions"]})
    checked, rejected, extra={}, {}, []
    if cache_dir is not None:
        require(cache_dir.is_dir(),"cache directory not found")
        for p in sorted(cache_dir.glob("*.json.gz")):
            try:
                if re.fullmatch(r"[0-9]{8}\.json\.gz",p.name) and f"{p.name[:4]}-{p.name[4:6]}-{p.name[6:8]}" not in reviewed:
                    extra.append(p.name)
                    continue
                candidate=read_cache(p,reviewed)
                s=candidate["date"]
                if s in days:
                    same_quotes(candidate,days[s])
                    status="OVERLAP_MATCH"
                else:
                    if s=="2026-12-18":
                        compare_held(candidate,held)
                    days[s]=candidate
                    status="CACHE_ONLY_UNCERTIFIED"
                checked[s]={"status":status,"quotes":len(candidate["bars"]),"cache_sha256":candidate["cache_sha256"]}
            except (ValueError, TypeError, KeyError, ArithmeticError, OSError, EOFError) as e:
                rejected[p.name]=str(e)
    require(before==snapshot(root),"original store mutated")
    all_missing=sorted(set(reviewed)-set(days))
    return {"status":"CACHE_AUDIT_ONLY_NOT_CERTIFIED","archive_files_unchanged":len(before),
            "confirmed_sealed_days":original["sealed_days"],"reviewed_calendar_sessions":len(reviewed),
            "reviewed_prestart_calendar_sessions":sum(d<"2026-10-05" for d in reviewed),
            "prior_full_market_evidence_days":len(known),"available_structural_market_days":len(days),
            "required_missing_sessions":all_missing,
            "coverage":[coverage(days,reviewed,s) for s in ("2026-10-05","2026-12-21")],
            "html_overlap_quote_checks":html_checks,"cache_directory_supplied":cache_dir is not None,
            "cache_files_checked":checked,"cache_files_rejected":rejected,"out_of_window_cache_files":extra,
            "full_market_1218_present": "2026-12-18" in days,
            "cache_source_raw_bytes_verified":False,"corporate_actions_certified":False,
            "production_recovery_authorized":False,"qualification_days_added":0}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("html_dir",type=Path)
    p.add_argument("--cache-dir",type=Path)
    args=p.parse_args()
    print(json.dumps(audit(args.root,args.html_dir,args.cache_dir),indent=2,sort_keys=True))
