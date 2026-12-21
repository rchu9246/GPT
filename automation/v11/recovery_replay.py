"""V11.2.2: validate official HTML reports and replay only a verified, no-order prefix.

This is a read-only candidate and never seals days or changes positions/cash.
A pending order or rebalance requires a separate transaction engine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from automation.v10.forward_validation import SHADOW_STRATEGY_REGISTRY, account_id, _rebalance
from automation.v10.ledger import AppendOnlyLedger, replay_account, mark_to_market
from automation.v10.phase2_research import INITIAL_CASH, MINIMUM_HISTORY
from automation.v11.integrity import require, read_json, reconcile
from automation.v11.halt_recovery import REPO, FIELDS, receipt, real_bar, mark, pending_open

REVIEWED_DIGEST = "57738436fb6343f02b120b3147407b8ad2670bb288b5f6d30f185bd243e4d014"

HEADERS = ("證券代號", "證券名稱", "成交股數", "成交筆數", "成交金額", "開盤價", "最高價", "最低價", "收盤價", "漲跌(+/-)", "漲跌價差", "最後揭示買價", "最後揭示買量", "最後揭示賣價", "最後揭示賣量", "本益比")


class ReportParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.table = self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            require(self.table is None, "nested table")
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def parse_report(raw: bytes, session: str, expected_index=None):
    d = date.fromisoformat(session)
    label = f"{d.year-1911}年{d.month:02d}月{d.day:02d}日"
    parser = ReportParser()
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    require(parser.table is None and parser.row is None, "incomplete HTML")
    markets = [t for t in parser.tables if len(t) >= 2 and tuple(t[1]) == HEADERS]
    require(len(markets) == 1, "market table missing or ambiguous")
    table = markets[0]
    require(len(table[0]) == 1 and table[0][0].startswith(label+" 每日收盤行情(全部(不含權證"), "wrong report date/type")
    indices = [t for t in parser.tables if t and t[0] == [label+" 價格指數(臺灣證券交易所)"]]
    require(len(indices) == 1, "index table missing")
    idx = [r for r in indices[0] if len(r) == 6 and r[0] == "發行量加權股價指數"]
    require(len(idx) == 1, "benchmark missing")
    benchmark = Decimal(idx[0][1].replace(",", ""))
    require(benchmark.is_finite() and benchmark > 0, "invalid benchmark")
    if expected_index is not None:
        require(benchmark == Decimal(expected_index), "benchmark reference mismatch")
    digest = hashlib.sha256(raw).hexdigest()
    bars, omitted, seen, special = {}, {}, set(), {}
    for row in table[2:]:
        require(len(row) == 16, "broken security table row")
        s = row[0]
        require(s not in seen, "duplicate security")
        seen.add(s)
        if not (len(s) == 4 and s.isascii() and s.isdigit() and int(s) >= 1000):
            continue
        vol = int(row[2].replace(",", ""))
        require(vol >= 0, "negative volume")
        vals = row[5:9]
        if row[9] not in ("+", "-", ""):
            special[s] = row[9]
        if all(v == "--" for v in vals):
            omitted[s] = {"volume": vol, "reason": "NO_OHLC_NOT_TRADABLE"}
            continue
        require(all(v not in ("--", "") for v in vals), "partial OHLC")
        r = dict(zip(FIELDS, (str(Decimal(v.replace(",", ""))) for v in vals)),
                 symbol=s, volume=vol, observation_id=f"{digest}:{s}")
        real_bar(s, session, r)
        bars[s] = r
    require(len(bars) >= 500, "incomplete market coverage")
    if session == receipt()["halt_session"]:
        require(receipt()["symbol"] not in bars and omitted.get(receipt()["symbol"], {}).get("volume") == 0,
                "halt row missing or contradictory")
    return {"date": session, "benchmark": str(benchmark), "source_sha256": digest,
            "bars": bars, "omitted": omitted, "special_flags": special,
            "full_table_rows": len(table)-2}


def reviewed_reports():
    data = read_json(REPO/"config/v11/recovery_report_receipts.json")
    canonical = json.dumps(data,sort_keys=True,separators=(",",":")).encode()
    require(hashlib.sha256(canonical).hexdigest() == REVIEWED_DIGEST, "untrusted report receipts")
    return data["reports"]


def require_reviewed(report, reviewed):
    require(reviewed is not None, "report not independently reviewed")
    require(report["source_sha256"] == reviewed["sha256"], "report digest mismatch")
    require(Decimal(report["benchmark"]) == Decimal(reviewed["benchmark"])
            and len(report["bars"]) == reviewed["tradable_quotes"]
            and report["full_table_rows"] == reviewed["rows"], "reviewed coverage mismatch")


def compare_archive(report, archived):
    require(Decimal(report["benchmark"]) == Decimal(archived["benchmark"]), "archive benchmark mismatch")
    old = {r["symbol"]: r for r in archived["bars"]}
    new = report["bars"]
    require(len(old) == len(archived["bars"]) and set(old) == set(new), "archive symbol set mismatch")
    for s in old:
        require(all(Decimal(old[s][k]) == Decimal(new[s][k]) for k in FIELDS) and old[s]["volume"] == new[s]["volume"],
                "archive quote mismatch: "+s)
    return len(old)


def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def replay(root: Path, html_dir: Path):
    before = snapshot(root)
    index = read_json(REPO/"docs/v11/twse_index_reference_20261221.json")
    audit = reconcile(root, index)
    require(audit["independent_index_full_match"], "sealed reconciliation failed")
    r = receipt()
    prior = r["prior_session"]
    require(max(p.stem for p in (root/"runs").glob("*.json")) == prior, "unexpected incident boundary")
    reports, failures = {}, {}
    pinned = reviewed_reports()
    for p in sorted(html_dir.glob("????-??-??.html")):
        try:
            report = parse_report(p.read_bytes(), p.stem, index.get(p.stem))
            require_reviewed(report, pinned.get(p.stem))
            reports[p.stem] = report
        except (ValueError, ArithmeticError, UnicodeError) as exc:
            failures[p.stem] = str(exc)
    matches = {}
    for s in (prior, r["halt_session"]):
        require(s in reports, "independent incident report missing")
        matches[s] = compare_archive(reports[s], read_json(root/"market_evidence"/(s+".json")))
    states, previous = {}, {}
    previous_manifest = read_json(root/"runs"/(prior+".json"))
    for spec in SHADOW_STRATEGY_REGISTRY:
        events = AppendOnlyLedger.load(root/"accounts"/(account_id(spec)+".jsonl")).events
        consumed = {dict(e.payload)["target_event_id"] for e in events if e.event_type=="TARGET_EXECUTED"}
        require(all(e.event_id in consumed for e in events if e.event_type=="TARGETS"), "pending orders require transaction engine")
        states[spec.strategy_id] = replay_account(events, INITIAL_CASH)
    previous = {a["strategy_id"]:Decimal(a["equity"]) for a in previous_manifest["strategies"]}
    expected = sorted(s for s in index if s > prior)
    day_results, blockers = [], []
    history_dates = {p.stem for p in (root/"market_evidence").glob("*.json")} | set(reports)
    for session in expected:
        if session not in reports:
            blockers.append({"date":session,"reason":"MISSING_COMPLETE_OFFICIAL_REPORT"})
            break
        if any(_rebalance(spec, date.fromisoformat(session), date.fromisoformat(prior)) for spec in SHADOW_STRATEGY_REGISTRY):
            blockers.append({"date":session,"reason":"REBALANCE_REQUIRES_TRANSACTION_ENGINE_AND_POINT_IN_TIME_HISTORY"})
            break
        day = reports[session]
        staged = []
        try:
            for sid, state in states.items():
                prices = {}
                marks = []
                for s,q in state.positions:
                    price,kind = mark(s,session,day["bars"].get(s),reports[r["prior_session"]]["bars"].get(s))
                    prices[s] = price
                    if kind != "TRADABLE_OBSERVATION":
                        marks.append({"symbol":s,"shares":q,"valuation_status":kind,"price":str(price)})
                market,equity = mark_to_market(state,prices)
                require(equity == state.cash + market, "accounting identity")
                staged.append({"strategy_id":sid,"cash":str(state.cash),"market_value":str(market),
                               "indicative_equity":str(equity),"daily_pnl":str(equity-previous[sid]),
                               "halt_marks":marks})
        except (ValueError, ArithmeticError) as exc:
            blockers.append({"date":session,"reason":str(exc)})
            break
        total = sum(Decimal(a["indicative_equity"]) for a in staged)
        day_results.append({"date":session,"accounts":staged,"indicative_equity":str(total),
                            "indicative_net_pnl":str(total-INITIAL_CASH*len(staged)),
                            "held_special_flags":sorted(set(day["special_flags"]) & {s for state in states.values() for s,q in state.positions}),
                            "fills":0,"sealed":False,
                            "available_history_dates_as_of_session":sum(s<=session for s in history_dates)})
        previous = {a["strategy_id"]:Decimal(a["indicative_equity"]) for a in staged}
        prior = session
    resumed = reports.get(r["resume_session"])
    route = None
    if resumed:
        route = pending_open(r["symbol"],r["prior_session"],{r["halt_session"]:None,
                             r["resume_session"]:resumed["bars"].get(r["symbol"])})
    require(before == snapshot(root), "original evidence changed")
    return {"status":"PARTIAL_SAFE_REPLAY_UNSEALED","confirmed_sealed_days":audit["sealed_days"],
            "original_files_unchanged":len(before),"archive_quote_matches":matches,
            "reports":{s:{"rows":d["full_table_rows"],"tradable_quotes":len(d["bars"]),
                           "nontradable_rows":len(d["omitted"]),"benchmark":d["benchmark"],
                           "sha256":d["source_sha256"]} for s,d in reports.items()},
            "rejected_reports":failures,"expected_recovery_sessions":expected,"preview_sessions":day_results,
            "blocked":blockers,"resume_order_preview":route,"unique_available_history_dates":len(history_dates),
            "minimum_history":MINIMUM_HISTORY,"pre_start_warmup_dates":sum(s < min(index) for s in history_dates),
            "not_replayed_sessions":[s for s in expected if s not in {d["date"] for d in day_results}],"full_point_in_time_history_verified":False,
            "corporate_actions_certified":False,"actual_execution_verified":False,
            "qualification_days_added":0,"fills_created":0,"production_recovery_authorized":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("html_dir",type=Path)
    args=p.parse_args()
    print(json.dumps(replay(args.root,args.html_dir),indent=2,sort_keys=True,ensure_ascii=False))


if __name__=="__main__":
    main()
