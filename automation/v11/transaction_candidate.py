"""Isolated deterministic paper execution candidate, not wired into the V10 runtime.

Inputs are pre-validated observations and pre-open order quantities/caps, not signals
or market-data authority. No broker, production ledger, or network capability.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_DOWN
import hashlib
import json
import os
from pathlib import Path
import tempfile

from automation.v10.phase2_research import BASELINE_COST
from automation.v11.integrity import require


@dataclass(frozen=True)
class Account:
    cash: Decimal
    holdings: tuple[tuple[str,int], ...] = ()


@dataclass(frozen=True)
class Pending:
    order_id: str
    account: str
    symbol: str
    signal_date: str
    remaining: int  # signed quantity; fixed before execution, not a re-size from future data


@dataclass(frozen=True)
class OpenObservation:
    session: str
    price: Decimal
    lineage: str


def plan_day(accounts, pending, calendar, previous, session, quotes, confirmed_halts, preopen_caps):
    """Stage every account and order or raise without changing caller state.

    confirmed_halts/caps are test/scenario inputs, NOT independent authority.
    Each cap is pre-open maximum shares per independent shadow account/order.
    """
    require(list(calendar)==sorted(set(calendar)) and previous in calendar, "invalid calendar")
    i=calendar.index(previous)
    require(i+1<len(calendar) and calendar[i+1]==session, "intermediate session missing")
    date.fromisoformat(session)
    require(not(set(quotes)&set(confirmed_halts)), "conflicting halt and quote")
    ids=set()
    for order in pending:
        require(order.order_id not in ids and order.account in accounts, "duplicate/unknown order")
        ids.add(order.order_id)
        require(type(order.remaining) is int and order.remaining != 0 and order.signal_date in calendar
                and order.signal_date < session, "invalid pending order or lookahead")
        require(order.symbol in quotes or order.symbol in confirmed_halts, "missing ordinary open")
        if order.symbol in quotes:
            q=quotes[order.symbol]
            require(q.session==session and q.price.is_finite() and q.price>0 and bool(q.lineage), "invalid open evidence")
            require(type(preopen_caps.get(order.order_id)) is int and preopen_caps[order.order_id]>=0, "missing preopen cap")
    staged={}
    for aid,a in accounts.items():
        p=dict(a.holdings)
        require(a.cash.is_finite() and a.cash>=0 and len(p)==len(a.holdings)
                and all(type(v) is int and v>0 for v in p.values()), "invalid starting account")
        staged[aid]=[a.cash,p]
    fills,remaining=[],[]
    for o in sorted(pending,key=lambda o:(o.account,o.remaining>0,o.order_id)):
        if o.symbol in confirmed_halts:
            remaining.append(o)
            continue
        cash,p=staged[o.account]
        price=quotes[o.symbol].price
        amount=min(abs(o.remaining),preopen_caps[o.order_id])
        rate=BASELINE_COST.buy_commission if o.remaining>0 else BASELINE_COST.sell_commission+BASELINE_COST.sell_tax
        if o.remaining<0:
            require(abs(o.remaining)<=p.get(o.symbol,0), "oversell forbidden")
            qty=-amount
        else:
            affordable=int((cash/(price*(1+rate))).to_integral_value(rounding=ROUND_DOWN))
            qty=min(amount,affordable)
        if qty:
            fee=abs(qty)*price*rate
            next_cash=cash-qty*price-fee
            require(next_cash>=0,"negative cash")
            p[o.symbol]=p.get(o.symbol,0)+qty
            if p[o.symbol]==0: del p[o.symbol]
            staged[o.account][0]=next_cash
            fill_id=hashlib.sha256(json.dumps([o.account,o.order_id,session,qty,str(price),quotes[o.symbol].lineage],separators=(",",":")).encode()).hexdigest()
            fills.append({"fill_id":fill_id,"order_id":o.order_id,"account":o.account,"symbol":o.symbol,
                          "quantity":qty,"price":str(price),"fee":str(fee),"lineage":quotes[o.symbol].lineage})
        residual=o.remaining-qty
        if residual:
            remaining.append(Pending(o.order_id,o.account,o.symbol,o.signal_date,residual))
    return {"schema_version":1,"mode":"ISOLATED_PAPER_CANDIDATE","session":session,"previous":previous,
            "accounts":{k:{"cash":str(v[0]),"holdings":dict(sorted(v[1].items()))} for k,v in sorted(staged.items())},
            "fills":fills,"remaining":[o.__dict__ for o in sorted(remaining,key=lambda p:p.order_id)],
            "production_recovery_authorized":False,"qualification_days_added":0}


def commit_candidate(directory: Path, result: dict):
    """Atomically publish a single candidate bundle; retry identical bytes only.

    Use a dedicated empty candidate directory; never point this at a live store.
    """
    require(result.get("mode")=="ISOLATED_PAPER_CANDIDATE" and result.get("production_recovery_authorized") is False,
            "invalid candidate mode")
    session=date.fromisoformat(result["session"]).isoformat()
    directory=Path(directory)
    require(directory.name=="v11_candidate_transactions" and directory.is_dir(), "dedicated candidate directory required")
    target=directory/(session+".json")
    raw=(json.dumps(result,sort_keys=True,separators=(",",":"))+"\n").encode()
    fd,name=tempfile.mkstemp(prefix=".stage-",dir=directory)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        try:
            os.link(name,target)  # atomic create-if-absent, no overwrite
        except FileExistsError:
            require(target.read_bytes()==raw,"conflicting retry")
        if os.name=="posix":
            dfd=os.open(directory,os.O_RDONLY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
    finally:
        os.unlink(name)
    return hashlib.sha256(raw).hexdigest()
