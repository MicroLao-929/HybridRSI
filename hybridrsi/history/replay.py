"""Verify evidence without access to a model, device provider or Agent CLI."""
from statistics import mean
from ..evaluation.paired import PairedDecision
from .events import Journal


def replay(journal,verify=True):
    current={}
    rounds={}
    policies={}
    totals={}
    with journal.connect() as db:
        count=0
        for e in Journal.records(db):
            count+=1
            k,d=e["type"],e["data"]
            totals[k]=totals.get(k,0)+1
            if k in ("snapshot","run_state","lifecycle"):
                for key in ("stage","current","n_decided","best_version","budget","as_of"):
                    if key in d:
                        current[key]=d[key]
            if k=="experiment_summary":
                if verify and (d.get("comparison") or {}).get("phase")=="screen":
                    a,b=(d["comparison"][role]["tpot_ms"] for role in ("a","b"))
                    if min(a,b)<=0 or abs(1-b/a-d["gain"])>1e-10 or d["promoted"]:
                        raise ValueError("invalid screen result")
                rounds[e["round_id"]]={key:d.get(key) for key in ("status","gain","promoted","performance_verified")}
            if k.startswith("evolution_"):
                policy=policies.setdefault(d["evolution_id"],{})
                if k=="evolution_evaluated":
                    a,b=d["baseline"],d["trial"]
                    if len(a)!=len(b) or not a or min(a+b)<=0:
                        raise ValueError("invalid evolution samples")
                    policy.update(gain=1-mean(b)/mean(a),scope=d["timing_scope"])
                if k=="evolution_decided":
                    policy.update(promote=d["verdict"]["promote"],engine_changed=d["engine_changed"])
                if k in {"evolution_activated","evolution_rolled_back"}:
                    if verify and not policy.get("promote"):
                        raise ValueError("active version lacks accepted trial")
                    policy["active"]=d["active_version"]
        if not count:
            raise ValueError("no evidence to replay")
    return dict(events=count,types=len(totals),stage=current.get("stage"),decided=current.get("n_decided"),
                best_version=current.get("best_version"),rounds=rounds,evolution=policies,
                remaining=current.get("budget",{}).get("remaining_seconds"),dispatches=0)
