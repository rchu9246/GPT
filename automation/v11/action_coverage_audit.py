"""Bounded official corporate-action evidence audit; fail closed, no trading.

Reference prices, halt dates and report coverage do not certify entitlements,
historical as-used inputs or a trustworthy pre-signal timestamp.
"""
from collections import Counter
from datetime import date
from decimal import Decimal
import json
import re

from automation.v11.corporate_forward_audit import checked_json, read_verified_zip, OLD_SHA
from automation.v11.input_snapshot import digest
from automation.v11.integrity import require

START, END = "2026-04-08", "2026-12-22"
SPECS = {
    "exrights": ("TWSE-exrights-20260408-20261222.json","9b322c452de36c197a8a4d16b26ef55a139711ad916c4742146a2994f310f052","https://www.twse.com.tw/zh/announcement/ex-right/twt49u.html",1313,11),
    "reductions": ("TWSE-reductions-20260408-20261222.json","c07a1c56c820de5425e0f315094a88668f65b0b31070eda6d377bc15b2c1fa35","https://www.twse.com.tw/zh/announcement/reduction/twtauu.html",19,10),
    "face_value": ("TWSE-face-value-20260408-20261222.json","9a9ed63ff1c439fefe372ee48eec1fc1b726b7a69b7ceac725b4390e726b24ac","https://www.twse.com.tw/zh/announcement/change/twtb8u.html",1,8),
    "halts": ("TWSE-halts-20260408-20261222.json","b3ab887528a71fba7211d6036e73d9c1604667647e5e43f521fd35c3fb4278b8","https://www.twse.com.tw/zh/trading/historical/twtawu.html",411,7),
    "current_stop": ("TWSE-stop-status-20261222.json","3b0c0a494d51fe26d9d639e7789b0ba5279f44f5b3c4ee1599f48fc3caa767d3","https://www.twse.com.tw/zh/listed/violations/stop.html",0,5),
}

def roc_date(raw):
    m = re.fullmatch(r"(\d{2,3})(?:年|/)(\d{2})(?:月|/)(\d{2})日?", raw)
    require(m is not None,"bad ROC date")
    return date(int(m[1])+1911,int(m[2]),int(m[3])).isoformat()

def price(value):
    res=Decimal(value.replace(",",""))
    require(res.is_finite() and res>0,"invalid reference price")
    return str(res)

def stock(symbol):
    return bool(re.fullmatch(r"[1-9][0-9]{3}",symbol))

def parse_report(category, obj, count, width, url):
    require(obj["url"]==url,"source URL mismatch")
    rows=obj["rows"]
    if category=="current_stop":
        require("115年12月22日 停止買賣" in obj["text"] and "僅揭示因財務業務發生異常" in obj["text"] and rows[1:]==[["(查無資料)"]],"unverified empty stop list")
        return []
    require(len(rows)==count+1 and all(len(r)==width for r in rows),"incomplete report")
    if category=="exrights":
        require(obj["title"]=="115年04月08日 至 115年12月22日 除權除息計算結果表" and rows[0][:2]==["資料日期","股票代號"],"wrong exrights scope")
    elif category=="reductions":
        require(obj["title"]=="115年04月08日 至 115年12月22日 股票減資恢復買賣參考價格" and rows[0][:2]==["恢復買賣日期","股票代號"],"wrong reduction scope")
    elif category=="face_value":
        require(obj["title"]=="變更股票面額恢復買賣參考價格" and obj["selected"]==["民國 115 年","04月","08日 (三)","民國 115 年","12月","22日 (二)"] and rows[0][:2]==["恢復買賣日期","股票代號"],"wrong face value scope")
    elif category=="halts":
        require(obj["scope"]=="查詢範圍：全部上市證券 期間：115/04/08 到 115/12/22" and rows[0][:2]==["編號","證券代號"],"wrong halt scope")
        require([r[0] for r in rows[1:]]==[str(i) for i in range(1,count+1)],"missing halt sequence")
    else: raise ValueError("unknown report")
    seen=set(); events=[]
    for r in rows[1:]:
        s=r[1]; d=roc_date(r[3] if category=="halts" else r[0])
        require(START<=d<=END and s and (s,d) not in seen,"duplicate/out-of-range event")
        seen.add((s,d))
        event={"type":category,"date":d,"symbol":s}
        if category=="halts":
            resume=roc_date(r[5]) if r[5] else None
            require(resume is None or resume>=d,"resume before halt")
            require(bool(r[5])==bool(r[6]),"incomplete resume record")
            # Never consume a future date as a completed resumption.
            event.update(halt_time=r[4],resume_date=resume if resume and resume<=END else None,
                         resume_time=r[6] if resume and resume<=END else None)
        else:
            event.update(previous_close=price(r[3]),reference=price(r[4]))
            if category=="exrights":
                require(r[6] in ("權","息","權息"),"unknown exrights type")
                event["subtype"]=r[6]
            elif category=="reductions": event["subtype"]=r[9]
        events.append(event)
    return events

def load_reports(root):
    all_events=[]; receipts={}
    for k,(name,sha,url,count,width) in SPECS.items():
        events=parse_report(k,checked_json(root/name,sha),count,width,url)
        ordinary=[e for e in events if stock(e["symbol"])]
        receipts[k]={"url":url,"cells_sha256":sha,"rows":len(events),"four_digit_rows":len(ordinary),
                     "scope":"CURRENT_FINANCIAL_ABNORMALITY_ONLY" if k=="current_stop" else [START,END]}
        all_events.extend(ordinary)
    return all_events,receipts

def check_history(events, audit, manifests):
    affected=set(audit["affected_unique_symbols"])
    relevant=[e for e in events if e["symbol"] in affected]
    overlaps=[]
    count=0
    for day in audit["dates"]:
        eligible={r["symbol"]:set(r["window_dates"]) for r in manifests[day["date"]]["eligible_ranked"]}
        for target in day["target_differences"]:
            count+=1
            for diff in target["differences"]:
                s=diff["symbol"]
                for e in relevant:
                    # A halt start/resumption can be an absent observation;
                    # compare their interval against the median calendar span.
                    w=eligible[s]; start,end=min(w),max(w)
                    overlap=e["date"] in w if e["type"]!="halts" else e["date"]<=end and (e["resume_date"] is None or e["resume_date"]>=start)
                    if e["symbol"]==s and e["date"]<=day["date"] and overlap:
                        overlaps.append({"signal_date":day["date"],"strategy":target["strategy"],"symbol":s,"event_date":e["date"],"type":e["type"]})
    require(count==29,"historical discrepancy scope changed")
    return {"affected_symbols":len(affected),"events_for_affected_symbols":len(relevant),
            "exact_window_overlaps":overlaps,
            "events_with_overlap":len({(o["signal_date"],o["strategy"]) for o in overlaps}),
            "remaining_score_differences":count,"causality_certified":False}

def assess(events, receipts, snapshot, held, historical, base):
    require(snapshot["session"]==END and digest(snapshot)==base["snapshot"]["sha256"],"unanchored candidate snapshot")
    eligible={r["symbol"] for r in snapshot["eligible_ranked"]}
    require(len(eligible)==len(snapshot["eligible_ranked"]),"duplicate eligible symbol")
    window=[e for e in events if e["date"]>=snapshot["window_start"]]
    candidates=sorted({e["symbol"] for e in window}&eligible)
    held_overlap=sorted({e["symbol"] for e in window}&set(held))
    today={e["symbol"] for e in events if e["date"]==END and e["type"]=="exrights"}
    flags=set(base["market"]["special_flags"])
    require(today<=flags and today==set(base["gate"]["official_exrights_cross_matched"]),"today exrights mismatch")
    # Ex-right/reduction/face-value reference price is not a fill or
    # entitlement; the daily X flag does not identify the event class.
    return {"status":"BLOCKED_PENDING_ENTITLEMENT_AND_TIME_PROOF","receipts":receipts,
            "eligible_symbols":len(eligible),"lookback_symbols_with_reported_events":len(candidates),
            "lookback_affected_symbols":candidates,"held_1218_reference_symbols":len(held),
            "held_1218_symbols_with_lookback_events":held_overlap,
            "today_exright_flags_verified":sorted(today),"unresolved_current_flags":sorted(flags-today),
            "historical":historical,"coverage_scope":"REPORT_RETURNED_ROWS_NOT_ALL_CORPORATE_ACTION_ENTITLEMENTS",
            "blockers":["ISSUER_ENTITLEMENT_EFFECTIVE_DATES_AND_RATIOS_UNVERIFIED",
                        "ORGANIZATIONAL_STOPS_AND_COMBINED_ACTIONS_NOT_EXHAUSTIVELY_VERIFIED",
                        "CURRENT_X_FLAGS_UNCLASSIFIED","HISTORICAL_AS_USED_INPUTS_UNPROVEN",
                        "INDEPENDENT_PRE_SIGNAL_TIMESTAMP_UNAVAILABLE"],
            "new_shadow_signals":0,"new_paper_fills":0,"qualification_days_added":0,
            "shadow_execution_authorized":False,"production_recovery_authorized":False}

def run(root, old_zip, old_receipt, liquidity, snapshot, held, base):
    events,receipts=load_reports(root)
    manifests={}
    with read_verified_zip(old_zip, OLD_SHA) as z:
        for row in old_receipt["sessions"]:
            day=row["date"]; raw=json.loads(z.read("sessions/"+day+".json"))
            require(digest(raw)==row["sha256"],"historical manifest tamper")
            manifests[day]=raw
    historical=check_history(events, liquidity, manifests)
    result=assess(events,receipts,snapshot,held,historical,base)
    result["details"]=review_details(root)
    return result

def review_details(root):
    specs={
      "6834":("57190c3d4b0ff9ae51417fb45ce4d6da414bfd6a1e82d9e65562c12236364457","https://www.twse.com.tw/zh/announcement/ex-right/twt49u-detail.html?6834,20261002"),
      "6141":("705e29a4e86c7a1bbfb05c62733bebfc1ff25976afeec645a692583618eaca0e","https://www.twse.com.tw/zh/announcement/reduction/twtavu-detail.html?6141,20261209")
    }
    values={}
    for symbol,(sha,url) in specs.items():
        obj=checked_json(root/("TWSE-detail-"+symbol+"-20261222.json"),sha)
        require(obj["url"]==url and len(obj["rows"])==2 and len(obj["rows"][0])==len(obj["rows"][1])==12 and obj["rows"][1][0]==symbol,"detail identity/shape mismatch")
        v=obj["rows"][1]; h=obj["rows"][0]
        def qty(i,token):
            require(token in h[i],"detail header mismatch")
            n=Decimal(v[i].split()[0].replace(",",""))
            require(n.is_finite() and n>=0,"invalid detail value")
            return n
        if symbol=="6834":
            free=qty(4,"無償配股"); cash=qty(2,"現金股利"); shares=qty(6,"現金增資"); subscription=qty(7,"認購金額")
            old_sub=qty(10,"原股東認購"); per1000=qty(11,"每千股認購")
            require(shares>0 and old_sub>0 and per1000>0 and subscription>0 and free==cash==0,"unexpected rights detail")
            all_ratio=per1000/1000*shares/old_sub
            estimate=(Decimal("119.50")+subscription*all_ratio)/(1+all_ratio)
            require(abs(estimate-Decimal("115.48"))<Decimal("0.01"),"reference discrepancy >= cent")
            values[symbol]={"subtype":"PAID_RIGHTS_SUBSCRIPTION_NOT_FREE_SHARES","subscription_price":str(subscription),"shareholder_subscription_per_1000":str(per1000),"cash_dividend":str(cash),"free_shares_per_1000":str(free),"diagnostic_reference":str(estimate),"official_reference":"115.48"}
        else:
            ratio=qty(3,"換發新股票"); refund=qty(4,"退還股款"); dividend=qty(5,"現金股利")
            require(ratio>0 and refund==dividend==0,"unexpected reduction detail")
            estimate=Decimal("26.75")/(ratio/1000)
            require(abs(estimate-Decimal("33.69"))<Decimal("0.01"),"reference discrepancy >= cent")
            values[symbol]={"subtype":"LOSS_REDUCTION","new_shares_per_1000":str(ratio),"cash_refund_per_share":str(refund),"stop_date":roc_date(v[2]),"diagnostic_reference":str(estimate),"official_reference":"33.69"}
        values[symbol].update(source_url=url,cells_sha256=sha,portfolio_entitlement_reconciled=False)
    return values
