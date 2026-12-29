"""Evidence-matched predictions and an optional, reversible preference order."""
from __future__ import annotations
import math
import random
from statistics import mean

from ..evaluation.paired import digest
from ..store import atomic, exclusive, get


def seal(path,scope,proposal,advice,hotspot_order):
    body=dict(schema_version=1,scope=scope,proposal=proposal,advice=advice,
              reference_order=hotspot_order,unit="us",endpoint="physical_schedule_us")
    body["ticket"]=digest(body)
    path.parent.mkdir(parents=True,exist_ok=True)
    with exclusive(path.parent/"advice.lock"):
        if path.exists() and get(path)!=body:
            raise ValueError("frozen advice changed")
        if not path.exists():
            atomic(path,body)
    return body


def settle(ticket,observed):
    ref=dict(ticket)
    if ref.pop("ticket")!=digest(ref):
        raise ValueError("ticket changed")
    if not all(ref[k]==observed.get(k) for k in ("scope","proposal","unit","endpoint")):
        return dict(status="incomparable")
    pred=ref["advice"].get("predicted_delta_us")
    actual=observed.get("delta_us")
    if (not observed.get("verified") or observed.get("fallback") or observed.get("changes")!=1
            or not all(type(x) in (float,int) and math.isfinite(x) for x in (pred,actual))):
        return dict(status="unverified")
    return dict(status="observed",error_us=actual-pred,sign_match=(actual*pred>0))


def gate(rows,scope,*,minimum=6):
    # Each held-out group represents an independent prediction, not a repeated pair.
    eligible={}
    for row in rows:
        if (row["scope"]!=scope or not row.get("held_out") or not row.get("frozen_before_run")
                or not row.get("verified") or row.get("candidate_count",0)<2):
            continue
        if row.get("quality_failure") or row.get("miss_increase") or not row.get("exploration"):
            return dict(mode="advisory",reason="unacceptable regression")
        key=row["group"]
        if key in eligible:
            raise ValueError("duplicated holdout group")
        diff=row["sim_gain"]-row["base_gain"]
        if math.isfinite(diff) and abs(diff)>row["noise"]:
            eligible[key]=diff
    values=list(eligible.values())
    if len(values)<max(3,minimum):
        return dict(mode="shadow",samples=len(values))
    rng=random.Random(41)
    lower=sorted(mean(rng.choices(values,k=len(values))) for _ in range(2000))[50]
    return dict(mode="limited" if lower>0 else "advisory",lower=lower,samples=len(values))


def rank(candidates,order,permission,iteration):
    # Every fourth pick keeps the independent discovery order. Never eliminate a candidate.
    if permission.get("mode")!="limited" or iteration%4==0:
        return list(candidates)
    positions={v:i for i,v in enumerate(order)}
    return sorted(candidates,key=lambda c:positions.get(c,len(positions)))
