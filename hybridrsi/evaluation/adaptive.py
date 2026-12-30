"""Search-only decisions. Cold certification continues to use paired.decide."""
from fractions import Fraction
from itertools import combinations
from statistics import mean
from .paired import digest, require

VERSION = "adaptive-v1"
ACTIVE = ("repeat", "third")


def policy(misses):
    require(type(misses) is int and misses >= 0, "invalid streak")
    return dict(version=VERSION, threshold_bp=50 if misses >= 5 else 100,
                max_candidates=3 if misses >= 5 else min(3, 5-misses),
                orders=["AB","BA","AB"], comparator="1-sumB/sumA")


def freeze(doc):
    return dict(doc, contract_id=digest(doc))


def verify(doc):
    raw=dict(doc)
    require(raw.pop("contract_id")==digest(raw), "changed contract")
    require(raw["policy"]==policy(raw["misses"]), "wrong policy or phase")
    require(1<=len(raw["candidates"])<=raw["policy"]["max_candidates"], "bad batch size")
    keys=[x["source"] for x in raw["candidates"]]
    require(len(set(keys))==len(keys),"duplicate candidate")
    return raw


def _ratio(arms):
    a,b=([Fraction(str(x["tpot_ms"])) for x in arms if x["role"]==role]
         for role in ("incumbent","candidate"))
    require(len(a)==len(b)>0 and min(a+b)>0,"nonpositive timing")
    return 1-sum(b)/sum(a)


def judge(rows, contract, *, diagnostic=False, parts=None):
    """Each pair is immutable. No rounding, holdout reuse or favorable subsampling."""
    require(contract["version"]==VERSION and contract["threshold_bp"] in (50,100),"bad policy")
    if any(x.get("cases") for x in rows):
        require(diagnostic and len(rows)==2 and rows[0].get("cases")==rows[1].get("cases")
                and len(set(rows[0]["cases"]))==4,"subset cannot enter formal comparison")
    line=Fraction(contract["threshold_bp"],10000)
    gains=[]
    seen=set()
    subjects={}
    common=None
    action="repeat"
    require(len(rows) in (2,4,6),"incomplete pair")
    if parts is not None:
        from .paired import verify_pairs
        verify_pairs(rows, parts)
        require(all(p["request"]["contract"] == rows[0]["contract_id"] for p in parts),
                "unexpected comparison contract")
    for index in range(len(rows)//2):
        require(action in ACTIVE or (diagnostic and len(rows)<=4),"unexpected extra pair")
        pair=rows[2*index:2*index+2]
        for row,who in zip(pair,contract["orders"][index],strict=True):
            role="incumbent" if who=="A" else "candidate"
            require(row["role"]==role and row["verified"] is True,"unverified or wrong order")
            require(row["arm_id"] and row["arm_id"] not in seen and
                    row["measurement_id"] and row["measurement_id"] not in seen,"duplicate measurement")
            seen.update((row["arm_id"],row["measurement_id"]))
            require(0<row["ttft_ms"]<float("inf") and 0<row["tpot_ms"]<float("inf"),"invalid latency")
            key=(row["host"], row["lease"] if parts is None else parts[0]["environment"],
                 row["dataset"],row["mode"],row["contract_id"])
            common=common or key
            require(all(key) and key==common,"incomparable observations")
            signature=(row["fingerprint"],row["plan"],row["build"]["manifest"])
            require(subjects.setdefault(role,signature)==signature,"candidate drift")
        gains.append(_ratio(pair))
        overall=_ratio(rows[:2*index+2])
        if not index:
            action="repeat" if overall>=line else "deferred" if overall>0 else "rejected"
        elif index==1:
            action=("pass" if gains[-1]>0 else "third") if overall>=line else (
                "deferred" if overall>0 else "rejected")
        else:
            action="pass" if overall>=line and sum(x>0 for x in gains)>=2 else "deferred"
    require(subjects['candidate']!=subjects['incumbent'],"no version change")
    stats={k:{m:mean(x[m] for x in rows if x["role"]==k)
              for m in ("ttft_ms","tpot_ms")} for k in subjects}
    return dict(action=action,pairs=len(gains),gain=float(overall),
                gains=list(map(float,gains)),threshold_bp=contract["threshold_bp"],
                a=stats["incumbent"],b=stats["candidate"],
                order=contract["orders"][:len(gains)],mode=rows[0]["mode"],
                direction_warning=any(x<=0 for x in gains),arm_ids=[r["arm_id"] for r in rows])


def progression(prev, verdicts):
    """Pure projection. Save it together with the round in the controller transaction."""
    result=dict(prev)
    seen=set(result.get("counted",[]))
    streak=result.get("misses",0)
    for item in verdicts:
        key=item["decision_id"]
        if key in seen:continue
        if not item.get("eligible"):continue
        require(item['threshold_bp']==policy(streak)['threshold_bp'],"changed threshold")
        seen.add(key)
        if item.get("promote"):
            streak=0
            result.update(revisit=None,stable_parent=item["parent"])
        else:
            streak+=1
            if streak==5:
                result["revisit"]=digest([item["parent"],key])
    result.update(misses=streak,counted=sorted(seen))
    return result


def deferred_groups(items, used, parent):
    """Small combinations first. Rebase and audit each chosen edit independently."""
    pool=sorted(items,key=lambda x:(-x["gain"],x["id"]))
    for size in (2,3,1):
        for group in combinations(pool[:12],size):
            names=[e["file"] for x in group for e in x["patch"]["edits"]]
            if len(names)!=len(set(names)):continue
            lineage=sorted(x["id"] for x in group)
            key=digest([parent,lineage,VERSION])
            if key not in used:
                yield key,group


def workload(pairs, resident=True):
    require(pairs in (1,2,3),"pair count")
    return 34*pairs + (16 if resident else 32*pairs)


def screen(rows, contract, rejection_bp):
    """A calibrated small sample can only reject. Never make a positive verdict here."""
    require(len(rows)==2 and all(x.get("cases") for x in rows),"missing screen identity")
    require(type(rejection_bp) is int and rejection_bp>=0,"invalid screen guard")
    result=judge(rows,contract,diagnostic=True)
    a,b=rows
    require(all(0<x[k]<float("inf") for x in rows for k in ("short_ms","long_ms")),"invalid strata")
    gains=[1-b[k]/a[k] for k in ("short_ms","long_ms")]
    reject=rejection_bp>0 and max(gains+[result["gain"]]) < -rejection_bp/10000
    return dict(result,action="rejected" if reject else "full",strata=gains,
                scope="screen",rejection_bp=rejection_bp)
