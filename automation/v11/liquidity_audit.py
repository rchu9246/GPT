"""Read-only liquidity rank diagnostics for V11.2.2; no inferred data is traded.

Archived direct ranks and conditional score-derived ranks are distinct.
A rank witness shows mathematical compatibility, not market-data provenance.
"""
from __future__ import annotations
import argparse
import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median
from automation.v10.forward_validation import FACTOR_NAMES, SHADOW_STRATEGY_REGISTRY, account_id
from automation.v10.ledger import AppendOnlyLedger
from automation.v11.final_history import load_supplement
from automation.v11.integrity import require, read_json
from automation.v11.recovery_replay import snapshot
from automation.v11.sealed_replay import point_in_time

D=Decimal
LIQUIDITY="liquidity"

def score(factors,weights):
    return sum((factors[f]*D(weights[f]) for f in FACTOR_NAMES),D(0))/sum(D(v) for v in weights.values())

def recorded_rank(value,n):
    """Decode exact Decimal rank; no rounding acceptance of arbitrary ratios."""
    den=D(max(1,n-1));v=D(value)
    r=int((v*den).to_integral_value())
    require(0<=r<n and D(r)/den==v,"not an exact historical rank")
    return r

def conditional_rank(old,factors,weights,n):
    """Unique grid point exactly reproducing score if ONLY liquidity differs."""
    w=D(weights[LIQUIDITY]);den=D(max(1,n-1))
    if not w:return None
    current=score(factors,weights)
    guess=int(((factors[LIQUIDITY]+(D(old)-current)*sum(D(v) for v in weights.values())/w)*den).to_integral_value())
    matches=[]
    for r in range(max(0,guess-1),min(n,guess+2)):
        f=dict(factors);f[LIQUIDITY]=D(r)/den
        if score(f,weights)==D(old):matches.append(r)
    return matches[0] if len(matches)==1 else None

def turnover_rows(data,symbol,session):
    obs=[b for b in data.history[symbol] if b.session_date<=session][-20:]
    require(len(obs)==20,"incomplete factor window")
    rows=[{"date":b.session_date.isoformat(),"close":str(b.close),"volume":b.volume,
           "proxy_turnover":str(b.close*b.volume),"observation_id":b.provider_observation_id} for b in obs]
    vals=sorted(rows,key=lambda r:(D(r["proxy_turnover"]),r["date"]))
    return rows,vals[9:11],median([D(r["proxy_turnover"]) for r in rows])

def relocation_candidates(order,constraints):
    """Single-symbol relocation hypotheses, assuming unchanged universe; not a repair."""
    pos={s:i for i,s in enumerate(order)}
    require(set(constraints)<=set(pos),"unknown rank constraint symbol")
    n=len(order)
    wrong=[(pos[s],v) for s,v in constraints.items() if pos[s]!=v]
    if not wrong:return []
    observed=[(pos[s],v) for s,v in constraints.items()]
    result=[]
    for i in range(n):
        # Move i to j; all others in interval shift exactly one position.
        # Any other discrepancy >1 rules this moved symbol out.
        if any(abs(p-r)>1 for p,r in wrong if p!=i):continue
        for j in range(n):
            if i==j:continue
            if all((j if p==i else p-1 if i<p<=j else p+1 if j<=p<i else p)==r for p,r in observed):
                result.append({"symbol":order[i],"candidate_rank":i,"hypothetical_original_rank":j})
    return result

def audit(root,days,sealed,baseline):
    before=snapshot(root)
    relevant={d["date"] for d in baseline["daily"] if d["factor_differences"]}
    require(len(relevant)==18,"unexpected baseline date count")
    require(set(relevant)<=set(sealed),"baseline outside seal")
    targets=defaultdict(list)
    for spec in SHADOW_STRATEGY_REGISTRY:
        ledger=AppendOnlyLedger.load(root/"accounts"/(account_id(spec)+".jsonl"))
        for e in ledger.events:
            p=dict(e.payload)
            if e.event_type=="TARGETS" and str(e.event_date) in relevant and "signal_scores" in p:
                targets[str(e.event_date)].append((spec,json.loads(p["signal_scores"])))
    report=[];counts=Counter(); all_windows=set(); all_affected=set(); all_movers=Counter()
    for sd in sorted(relevant):
        session=date.fromisoformat(sd);data,_=point_in_time(days,session)
        manifest=read_json(root/"runs"/(sd+".json"))
        eligible,_=data.eligibility(session);n=len(eligible)
        require(n==manifest["eligible_symbols"],"universe count difference")
        fac=data.normalized_factors(session,eligible)
        raws={s:turnover_rows(data,s,session)[2] for s in eligible}
        order=sorted(raws,key=lambda s:(raws[s],s));pos={s:i for i,s in enumerate(order)}
        require(all(D(pos[s])/D(n-1)==fac[s][LIQUIDITY] for s in eligible),"independent turnover rank discrepancy")
        direct={}; derived={}; conflicts=[]; direct_diffs=[]; event_diffs=[]; affected=set()
        for row in manifest["top_candidates"]:
            s=row["symbol"];prev=row["factor_scores"]; now=fac[s]
            require(all(D(prev[k])==now[k] for k in FACTOR_NAMES if k!=LIQUIDITY),"non-liquidity direct rank mismatch")
            r=recorded_rank(prev[LIQUIDITY],n);direct[s]=r
            if r!=pos[s]:
                direct_diffs.append({"symbol":s,"original_rank":r,"candidate_rank":pos[s],"delta":pos[s]-r})
                counts["direct_rank_differences"]+=1;affected.add(s)
        for spec,old in targets[sd]:
            weights=dict(spec.weights); diffs=[]
            for s,v in old.items():
                current=score(fac[s],weights); r=conditional_rank(v,fac[s],weights,n)
                if r is not None:
                    if s in direct and direct[s]!=r:conflicts.append({"symbol":s,"source":"direct_vs_conditional"})
                    if s in derived and derived[s]!=r:conflicts.append({"symbol":s,"source":"conditional_vs_conditional"})
                    derived[s]=r
                if current!=D(v):
                    counts["target_symbol_score_differences"]+=1;affected.add(s)
                    if r is not None:counts["target_symbol_scores_exact_liquidity_witness"]+=1
                    diffs.append({"symbol":s,"original_score":v,"candidate_score":str(current),
                                  "conditional_original_liquidity_rank":r,"candidate_liquidity_rank":pos[s],
                                  "rank_delta":None if r is None else pos[s]-r})
            if diffs:
                counts["target_event_differences"]+=1
                if all(x["conditional_original_liquidity_rank"] is not None for x in diffs):
                    counts["target_events_exact_liquidity_witness"]+=1
                event_diffs.append({"strategy":spec.strategy_id,"differences":diffs})
        constraints={**derived,**direct};require(not conflicts,"inconsistent rank evidence")
        require(len(set(constraints.values()))==len(constraints),"rank witness collision")
        movers=relocation_candidates(order,constraints)
        all_movers.update(set(m["symbol"] for m in movers))
        tie_symbols=[]; witnesses=[]
        for s in sorted(affected):
            rows,middle,value=turnover_rows(data,s,session)
            all_windows.update(r["date"] for r in rows);all_affected.add(s)
            # Compare exact median equality against every candidate in the universe.
            ties=[x for x in eligible if x!=s and raws[x]==value]
            if ties:tie_symbols.append(s)
            i=pos[s];neighbors=[{"symbol":order[j],"rank":j,"median_proxy_turnover":str(raws[order[j]])}
                                 for j in range(max(0,i-2),min(n,i+3))]
            witnesses.append({"symbol":s,"candidate_median_proxy_turnover":str(value),"window":rows,
                              "median_middle_observations":middle,"equal_median_symbols":ties,"candidate_neighbors":neighbors})
        counts["affected_symbol_dates"]+=len(affected);counts["affected_symbol_dates_with_exact_median_tie"]+=len(tie_symbols)
        counts["dates_single_relocation_compatible"]+=bool(movers)
        report.append({"date":sd,"eligible_count":n,"direct_rank_differences":direct_diffs,
                       "target_differences":event_diffs,"direct_constraints":len(direct),
                       "conditional_constraints":len(derived),"constraint_conflicts":conflicts,
                       "single_symbol_relocation_hypotheses":movers,"affected_windows":witnesses})
    require(counts["direct_rank_differences"]==41 and counts["target_event_differences"]==29,"baseline discrepancy count changed")
    require(snapshot(root)==before,"original archive changed")
    return {"status":"LIQUIDITY_RANK_DIAGNOSTICS_ONLY","counts":dict(counts),"dates":report,
            "affected_unique_symbols":sorted(all_affected),"affected_window_dates":sorted(all_windows),
            "single_relocation_hypothesis_symbol_date_counts":dict(all_movers.most_common()),
            "original_files_unchanged":len(before),"historical_raw_volume_provenance_certified":False,
            "production_recovery_authorized":False,"qualification_days_added":0,"new_official_fills":0}

def compare_official_spots(audit_result, reviewed_rows):
    """Compare reviewed dated TWSE rows to median-driving observations only.

    Spot-check does not certify the rest of the market or the historical
    as-used snapshot. Actual turnover is deliberately not substituted.
    """
    median_rows={}
    for day in audit_result["dates"]:
        for witness in day["affected_windows"]:
            for row in witness["median_middle_observations"]:
                key=(row["date"],witness["symbol"])
                if key in median_rows:require(median_rows[key]==row,"conflicting candidate observation")
                median_rows[key]=row
    result=[];seen=set()
    for source in reviewed_rows:
        key=(source["date"],source["symbol"])
        require(key in median_rows and key not in seen,"duplicate or out-of-scope spot")
        require(source["source_url"].startswith("https://www.twse.com.tw/") and "date="+key[0].replace("-","") in source["source_url"],"wrong source date")
        seen.add(key);row=median_rows[key]
        require(D(source["actual_turnover"])>0,"invalid official turnover")
        result.append({**source,"candidate_volume":row["volume"],"candidate_close":row["close"],
                       "candidate_proxy_turnover":row["proxy_turnover"],
                       "quote_match":row["volume"]==source["volume"] and D(row["close"])==D(source["close"]),
                       "proxy_minus_actual":str(D(row["proxy_turnover"])-D(source["actual_turnover"]))})
    return {"median_driving_unique_observations":len(median_rows),"spot_checked":len(result),
            "quote_matches":sum(r["quote_match"] for r in result),
            "proxy_differs_from_actual":sum(D(r["proxy_minus_actual"])!=0 for r in result),"rows":result,
            "full_market_certified":False}


def run(root,html,prior,new,receipt,reference,baseline):
    days,sealed,_=load_supplement(root,html,prior,new,receipt,reference)
    return audit(root,days,sealed,baseline)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","html","prior","new","receipt","reference","baseline"):p.add_argument(n,type=Path)
    p.add_argument("--official-spots",type=Path)
    a=p.parse_args()
    result=run(a.root,a.html,a.prior,a.new,read_json(a.receipt),read_json(a.reference),read_json(a.baseline)["signals"])
    if a.official_spots:result["official_spots"]=compare_official_spots(result,read_json(a.official_spots))
    print(json.dumps(result,indent=2,sort_keys=True))
