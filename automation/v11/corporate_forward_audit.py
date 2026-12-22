"""V11.2.2 bounded evidence audit. No trading, adjustments, or production writes.

A source report establishes an event, not the portfolio's entitlement or the
historical as-used input. Incomplete action coverage blocks shadow execution.
"""
from __future__ import annotations
import hashlib
import html
import json
import re
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from automation.v11.input_snapshot import build, digest, encode, persist, put_once, verify
from automation.v11.integrity import require
from automation.v11.recovery_replay import parse_report
from automation.v10.forward_validation import REGISTRY_FINGERPRINT

SESSION = "2026-12-22"
MARKET_URL = "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261222&type=ALLBUT0999&response=html"
EXRIGHT_URL = "https://www.twse.com.tw/zh/announcement/ex-right/twt49u.html"
MARKET_SHA = "25754ffa02232d5d1dc7f54102b2931e67f13887fc778d4b46e3460c2e5e4795"
EXRIGHT_SHA = "8c8ddac76f25fcc1ff8af0917eec88b0fe7d288aa17cd68dbd38a14d19d8ac90"
PRIOR_SHA = "3a22875ee864b545424a85115ed542f315faff095ec4be10e7b2acb5236525dd"
OLD_SHA = "ba27eadec78aa29ae13580fbcc11062724d1379846ad8e20384ccb38b7453feb"
START, END = "2026-09-08", "2026-11-04"
D = Decimal

def checked_json(path, expected_sha):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected_sha, "unreviewed capture")
    return json.loads(raw)

def market_capture(path):
    x = checked_json(path, MARKET_SHA)
    require(x["url"] == MARKET_URL and [len(t) for t in x["tables"]] == [58,1408], "market scope mismatch")
    body = "".join("<table>"+"".join("<tr>"+"".join("<td>"+html.escape(c)+"</td>" for c in row)+"</tr>" for row in t)+"</table>" for t in x["tables"])
    r = parse_report(body.encode(), SESSION, "38667.49")
    require(r["full_table_rows"] == 1406 and len(r["bars"]) == 1088, "market coverage changed")
    return r

def exrights_capture(path):
    x = checked_json(path, EXRIGHT_SHA)
    require(x["url"] == EXRIGHT_URL and x["title"] == "115年09月08日 至 115年11月04日 除權除息計算結果表", "action scope mismatch")
    rows = x["rows"]
    require(len(rows) == 151 and rows[0][:7] == ["資料日期","股票代號","股票名稱","除權息前收盤價","除權息參考價","權值+息值","權/息"], "incomplete action report")
    out = {}
    for r in rows[1:]:
        require(len(r) == 11, "broken action row")
        m = re.fullmatch(r"(\d+)年(\d{2})月(\d{2})日",r[0])
        require(m is not None,"bad action date")
        day = date(int(m[1])+1911,int(m[2]),int(m[3])).isoformat()
        key = (day,r[1])
        require(START <= day <= END and key not in out,"out-of-range or duplicate action")
        before, ref = (D(x.replace(",","")) for x in r[3:5])
        require(before.is_finite() and ref.is_finite() and before>0 and ref>0 and r[6] in ("權","息","權息"),"bad action values")
        out[key]={"date":day,"symbol":r[1],"kind":r[6],"previous_close":str(before),"reference":str(ref)}
    return out

def read_verified_zip(path, sha):
    require(hashlib.sha256(path.read_bytes()).hexdigest()==sha,"prior archive digest mismatch")
    z=zipfile.ZipFile(path)
    require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),"prior archive corrupt")
    return z

def restore_prior(old_path, new_path, previous_receipt):
    # Do not extract arbitrary archive paths. Validate the old archive manifests
    # and the newer exact anchored lookback; each normalized day is hash bound.
    days={}; origins={}
    with read_verified_zip(old_path, OLD_SHA) as z:
        require(len(z.namelist())==220,"old archive scope mismatch")
        for m in previous_receipt["sessions"]:
            name="sessions/"+m["date"]+".json"
            # Older archive may wrap the snapshot store in one directory.
            paths=[n for n in z.namelist() if n.endswith("/"+name) or n==name]
            require(len(paths)==1,"missing old session")
            manifest=json.loads(z.read(paths[0]))
            require(digest(manifest)==m["sha256"],"old manifest digest mismatch")
            for row in manifest["inputs"]:
                h=row["normalized_sha256"]; suffix="inputs/"+h+".json"
                paths=[n for n in z.namelist() if n.endswith("/"+suffix) or n==suffix]
                require(len(paths)==1,"missing old input")
                if row["date"] not in days:
                    v=json.loads(z.read(paths[0]))
                    require(digest(v)==h and v["date"]==row["date"],"old input digest mismatch")
                    days[row["date"]]=v;origins[row["date"]]=row["origin"]
                else:
                    require(digest(days[row["date"]])==h and origins[row["date"]]==row["origin"],"old input conflict")
    require(len(days)==170,"old input count changed")
    with read_verified_zip(new_path, PRIOR_SHA) as z:
        ctx=json.loads(z.read("forward/context.json"))
        anchor=json.loads(z.read("forward/anchor_request.json"))
        for s in ("2026-12-16","2026-12-17","2026-12-18","2026-12-21"):
            m=json.loads(z.read("forward/sessions/"+s+".json"))
            if s=="2026-12-21":
                require(digest(m)==anchor["snapshot_sha256"],"prior anchor mismatch")
            for row in m["inputs"]:
                h=row["normalized_sha256"]; v=json.loads(z.read("forward/inputs/"+h+".json"))
                require(v["date"]==row["date"] and digest(v)==h,"forward input digest mismatch")
                if row["date"] in days:
                    require(digest(days[row["date"]])==h and origins[row["date"]]==row["origin"],"overlapping input conflict")
                else:
                    days[row["date"]]=v;origins[row["date"]]=row["origin"]
        require(origins==ctx["origins"] and len(days)==174,"prior provenance mismatch")
        rebuilt=build(days,"2026-12-21",ctx["calendar"],origins)
        require(digest(rebuilt)==anchor["snapshot_sha256"],"prior snapshot semantic mismatch")
    return days,origins,set(ctx["calendar"])

def diagnose(events, audit, days):
    affected=set(audit["affected_unique_symbols"])
    found=[v for (_,s),v in sorted(events.items()) if s in affected]
    outputs=[]
    for item in found:
        s=item["symbol"]; day=item["date"]
        earlier=[d for d in days if d<day]
        previous=max(earlier) if earlier else None
        prior=next((b for b in days[previous]["bars"] if b["symbol"]==s),None) if previous else None
        matches=[]
        for row in audit["dates"]:
            for e in row["target_differences"]:
                if row["date"]>=day and any(x["symbol"]==s for x in e["differences"]):
                    matches.append({"date":row["date"],"strategy":e["strategy"]})
        outputs.append({**item,"prior_date":previous,"prior_close_normalized":prior["close"] if prior else None,
                        "prior_close_matches":bool(prior and D(prior["close"])==D(item["previous_close"])),
                        "overlapping_target_events":matches,"causality_proven":False})
    require(sum(len(r["target_differences"]) for r in audit["dates"])==29,"historical target scope changed")
    return {"events_checked":len(events),"affected_symbols":len(affected),"matches":outputs,
            "historical_target_differences_remaining":29,"historical_action_coverage_complete":False}

def assess_shadow(report, snapshot, current_exrights, known_reduction):
    # Evidence is intentionally incomplete: a daily X flag alone cannot prove
    # event type, tradability, share ratio, cash entitlement or payment date.
    flags=set(report["special_flags"])
    current=set(current_exrights)
    require(current<=flags,"action report contradicts market flags")
    require(snapshot["session"]==report["date"],"snapshot date mismatch")
    blocked=sorted((flags-current)|set(report["omitted"]))
    return {"status":"BLOCKED_EVIDENCE_INCOMPLETE","session":report["date"],
            "official_exrights_cross_matched":sorted(current),"unresolved_flag_symbols":sorted(flags-current),
            "no_ohlc_symbols":sorted(report["omitted"]),"known_prior_reduction":known_reduction,
            "quarantine_symbols":sorted(set(blocked)|current|{known_reduction["symbol"]}),
            "blockers":["CORPORATE_ACTION_HISTORY_INCOMPLETE","SPLIT_REDUCTION_HALT_COVERAGE_INCOMPLETE",
                        "AS_USED_HISTORICAL_INPUTS_UNPROVEN","INDEPENDENT_PRE_SIGNAL_TIME_NOT_CERTIFIED"]
                        +(["MISSING_MARKET_SESSIONS"] if snapshot["missing_expected_sessions"] else []),
            "shadow_forecasts_created":0,"shadow_fills_created":0,"qualification_days_added":0,
            "production_recovery_authorized":False,"corporate_actions_certified":False}

def prepare(old_zip,new_zip,old_receipt,liquidity,market_file,action_file,out):
    require(not out.exists(),"new isolated output required")
    days,origins,calendar=restore_prior(old_zip,new_zip,old_receipt)
    report=market_capture(market_file)
    hist=diagnose(exrights_capture(action_file),liquidity,days)
    require(SESSION not in days,"cannot replace prior day")
    days[SESSION]={"date":SESSION,"benchmark":report["benchmark"],"source_sha256":report["source_sha256"],"bars":list(report["bars"].values())}
    origins[SESSION]="CURRENT_SESSION_OFFICIAL_DOM_CELLS_DERIVED";calendar.add(SESSION)
    result=build(days,SESSION,calendar,origins); sha=persist(out,result,days)
    checked=verify(out,SESSION,sha,calendar,origins)
    # Cross-checked against TWSE TWT49U 2026-12-22 and TWTAUU 2026-12-21
    # public reports. They do not establish all action classes or entitlements.
    gate=assess_shadow(report,checked,{"1727","4562","6924"},
                       {"symbol":"6141","date":"2026-12-21","kind":"CAPITAL_REDUCTION",
                        "previous_close":"26.75","reference":"33.69"})
    receipt={"historical":hist,"gate":gate,"market":{"capture_sha256":MARKET_SHA,
             "source_url":MARKET_URL,"derived_sha256":report["source_sha256"],"raw_http_bytes_certified":False,
             "benchmark":report["benchmark"],"rows":report["full_table_rows"],"valid_quotes":len(report["bars"]),
             "special_flags":report["special_flags"],"omitted":report["omitted"]},
             "snapshot":{"sha256":sha,"session":SESSION,"eligible":len(checked["eligible_ranked"]),
             "source_sessions":len(checked["inputs"]),"missing_expected_sessions":checked["missing_expected_sessions"]},
             "prior_candidates":53,"new_candidates":54,"sealed_days":49}
    put_once(out/"context.json",encode({"calendar":sorted(calendar),"origins":origins}))
    put_once(out/"audit.json",encode(receipt))
    anchor={"purpose":"CURRENT_SESSION_INPUT_CAPTURE_ONLY_NOT_SIGNAL","session":SESSION,
            "snapshot_sha256":sha,"audit_sha256":digest(receipt),"market_capture_sha256":MARKET_SHA,
            "action_capture_sha256":EXRIGHT_SHA,"registry_fingerprint":REGISTRY_FINGERPRINT,
            "shadow_execution_authorized":False,"trusted_timestamp_certified":False}
    put_once(out/"anchor_request.json",encode(anchor))
    return receipt,anchor
