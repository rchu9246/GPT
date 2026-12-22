"""Isolated forward-snapshot rehearsal. No ledgers, orders, or backdated signals."""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, REGISTRY_FINGERPRINT, FACTOR_NAMES
from automation.v11.cache_audit import compare_held, load_calendar
from automation.v11.final_history import expected_early
from automation.v11.held_replay import read_held_receipt
from automation.v11.halt_recovery import REPO
from automation.v11.input_snapshot import build, digest, persist, verify, encode, put_once
from automation.v11.integrity import read_json, require
from automation.v11.recovery_replay import parse_report, reviewed_reports, require_reviewed, snapshot

SESSION="2026-12-21"
EXTENSION=("2026-12-16","2026-12-17","2026-12-18",SESSION)
CELLS_SHA="aa533d952e09af20133c01d937f92ce989e8824ed4b3e7f6b390982bb43684f4"
CELLS_URL="https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261218&type=ALLBUT0999&response=html"
PURPOSE="CURRENT_RUN_ORDERING_REHEARSAL_NOT_HISTORICAL_FORECAST"

def read_cells(path):
    raw=path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==CELLS_SHA,"unreviewed cell capture")
    data=json.loads(raw)
    require(data["url"]==CELLS_URL and [len(t) for t in data["tables"]]==[58,1407],"wrong table capture")
    # Convert only captured rendered cells to parser input. Not the provider's raw HTTP bytes.
    body="".join("<table>"+"".join("<tr>"+"".join("<td>"+html.escape(c)+"</td>" for c in row)+"</tr>" for row in t)+"</table>" for t in data["tables"])
    report=parse_report(("<html><body>"+body+"</body></html>").encode(),"2026-12-18","38437.38")
    require(report["full_table_rows"]==1405 and len(report["bars"])==1093,"reviewed coverage mismatch")
    held_path=REPO/"config/v11/held_quotes_20261218.json"
    held=read_held_receipt(held_path,{r["symbol"] for r in read_json(held_path)["quotes"]})
    require(len(held)==45,"unexpected held count")
    compare_held(report,held)
    return report,{"session":"2026-12-18","source_url":CELLS_URL,"capture_kind":"RENDERED_DOM_TABLE_CELLS",
                   "cells_sha256":CELLS_SHA,"derived_parser_input_sha256":report["source_sha256"],
                   "table_rows":report["full_table_rows"],"valid_four_digit_quotes":len(report["bars"]),
                   "held_quotes_exact":len(held),"nontradable_without_ohlc":report["omitted"],
                   "special_flags":report["special_flags"],"benchmark":report["benchmark"],
                   "raw_http_bytes_certified":False,"historical_as_used_certified":False}

def restore(root):
    expected=read_json(REPO/"docs/v11/input_snapshot_audit_20261222.json")
    require(len(expected["sessions"])==49,"unexpected receipt scope")
    dates={}; origins={}; hashes=set()
    for row in expected["sessions"]:
        saved=read_json(root/"sessions"/(row["date"]+".json"))
        require(digest(saved)==row["sha256"] and saved["session"]==row["date"],"prior manifest tamper")
        for r in saved["inputs"]:
            h=r["normalized_sha256"]
            require(re.fullmatch("[0-9a-f]{64}",h) is not None,"bad input id")
            if h not in hashes:
                d=read_json(root/"inputs"/(h+".json"))
                require(digest(d)==h and d["date"]==r["date"],"prior normalized input tamper")
                require(d["date"] not in dates,"conflicting input date")
                dates[d["date"]]=d; origins[d["date"]]=r["origin"];hashes.add(h)
            else:
                require(r["date"] in dates and digest(dates[r["date"]])==h and origins[r["date"]]==r["origin"],"inconsistent prior receipt")
    require(len(hashes)==170 and {p.stem for p in (root/"inputs").glob("*.json")}==hashes,"prior input scope mismatch")
    return dates,origins

def anchor_request(result,calendar,origins):
    require(not result["missing_expected_sessions"],"missing expected session: blocked")
    require(result["session"]==SESSION,"wrong rehearsal session")
    return {"purpose":PURPOSE,"session":SESSION,"snapshot_sha256":digest(result),
            "calendar_sha256":digest(sorted(calendar)),"provenance_sha256":digest(origins),
            "registry_fingerprint":REGISTRY_FINGERPRINT,"production_recovery_authorized":False,
            "historical_as_used_certified":False,"trusted_timestamp_certified":False}

def prepare(previous, official_dir, cells, out):
    prior=snapshot(previous); require(not out.exists(),"new isolated directory required")
    days,origins=restore(previous)
    calendar=set(load_calendar())|expected_early()
    report18,evidence=read_cells(cells)
    report_receipts=[]
    for s in EXTENSION:
        require(s not in days,"extension overlaps sealed history")
        if s=="2026-12-18":
            report=report18; origin="REVIEWED_OFFICIAL_DOM_CELLS_DERIVED"
        else:
            report=parse_report((official_dir/(s+".html")).read_bytes(),s,load_calendar()[s])
            require_reviewed(report,reviewed_reports()[s]);origin="REVIEWED_OFFICIAL_HTML"
        days[s]={k:report[k] for k in ("date","benchmark","source_sha256")}
        days[s]["bars"]=list(report["bars"].values());origins[s]=origin
        report_receipts.append({"date":s,"quotes":len(report["bars"]),"rows":report["full_table_rows"],
                                "benchmark":report["benchmark"],"origin":origin})
    records=[]
    for s in EXTENSION:
        result=build(days,s,calendar,origins)
        require(not result["missing_expected_sessions"],"extension gap")
        h=persist(out,result,days); checked=verify(out,s,h,calendar,origins)
        records.append({"date":s,"sha256":h,"eligible":len(checked["eligible_ranked"]),
                        "source_sessions":len(checked["inputs"]),"missing_expected_sessions":[]})
    req=anchor_request(checked,calendar,origins)
    put_once(out/"anchor_request.json",encode(req))
    put_once(out/"context.json",encode({"calendar":sorted(calendar),"origins":origins}))
    summary={"new_official_report":evidence,"extension_receipts":report_receipts,"candidate_snapshots":records,
             "previous_snapshot_files_unchanged":len(prior),"historical_signal_differences_remaining":29,
             "new_official_fills":0,"qualification_days_added":0,"production_recovery_authorized":False}
    require(snapshot(previous)==prior,"prior evidence changed")
    put_once(out/"preparation.json",encode(summary))
    return req,summary

def verify_anchor(root, remote_request, anchor_commit):
    require(re.fullmatch("[0-9a-f]{40}",anchor_commit) is not None,"invalid anchor commit")
    local=read_json(root/"anchor_request.json")
    require(remote_request==local,"remote anchor content mismatch")
    ctx=read_json(root/"context.json")
    result=verify(root,SESSION,local["snapshot_sha256"],ctx["calendar"],ctx["origins"])
    require(local==anchor_request(result,ctx["calendar"],ctx["origins"]),"anchor context mismatch")
    return result

def audit_scores(root, remote_request, anchor_commit):
    result=verify_anchor(root,remote_request,anchor_commit)
    # Score only after verifying independently retrieved anchor. No selected
    # symbols, orders, position weights, or historical forecast outputs.
    f={r["symbol"]:{k:Decimal(v) for k,v in r["factors"].items()} for r in result["eligible_ranked"]}
    checks=[]
    for spec in SHADOW_STRATEGY_REGISTRY:
        w={k:Decimal(v) for k,v in spec.weights}; denom=sum(w.values())
        scores={s:sum((v[k]*w[k] for k in FACTOR_NAMES),Decimal(0))/denom for s,v in f.items()}
        order=sorted(scores,key=lambda s:(-scores[s],s))
        checks.append({"strategy_id":spec.strategy_id,"symbols_scored":len(order),
                       "rank_checksum":digest([[s,str(scores[s])] for s in order])})
    report={"purpose":PURPOSE,"anchor_commit":anchor_commit,"anchor_request_sha256":digest(remote_request),
            "snapshot_sha256":digest(result),"strategies_checked":len(checks),"checks":checks,
            "historical_forecasts_created":0,"paper_fills_created":0,"qualification_days_added":0,
            "trusted_timestamp_certified":False,"production_recovery_authorized":False}
    put_once(root/"score_rehearsal.json",encode(report))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("prepare")
    for k in ("previous","official_dir","cells","out"):a.add_argument(k,type=Path)
    a=sub.add_parser("verify")
    a.add_argument("out",type=Path);a.add_argument("remote_request",type=Path);a.add_argument("anchor_commit")
    args=p.parse_args()
    if args.mode=="prepare":print(json.dumps(prepare(args.previous,args.official_dir,args.cells,args.out),indent=2))
    else:print(json.dumps(audit_scores(args.out,read_json(args.remote_request),args.anchor_commit),indent=2))
