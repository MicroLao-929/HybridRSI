"""Independent statistical tests. Inputs must be bound to audited evidence first."""
import math
import hashlib
import json
from statistics import mean
from ..experiment import _interval

def require(ok, error):
    if not ok:
        raise ValueError(error)


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def verify_pairs(rows, parts):
    """Segmented comparisons still require one uninterrupted lease per pair."""
    require(len(rows) == 2 * len(parts) and parts, "wrong comparison count")
    require(len({(r["host"], r["dataset"]) for r in rows}) == 1 and
            len({p["environment"] for p in parts}) == 1 and parts[0]["environment"],
            "inconsistent segmented environment")
    require(len({p["reservation"] for p in parts}) == len(parts) and
            len({p["request"]["contract"] for p in parts}) == 1,
            "reused segment or different contracts")
    for i, part in enumerate(parts):
        pair = rows[2*i:2*i+2]
        require(all(r["lease"] == part["lease"] and r["host"] == part["host"]
                    and r["verified"] is True for r in pair)
                and part["lease"].split(":")[0] == part["reservation"]
                and digest(pair) == part["samples"], "unsealed comparison pair")


def pairs_ok(pairs,roles,*,parts=None):
    require(len(pairs)>=3,"need three independent pairs")
    rows=[a for pair in pairs for a in pair]
    if parts is None:
        require(len({(x['host'],x['lease'],x['dataset']) for x in rows})==1,
                "cannot pool fragments from different hosts, leases or datasets")
    else:
        ordered = [sorted(pair,key=lambda row:row["sequence"]) for pair in pairs]
        require(all([r["sequence"] for r in pair] == [1,2] for pair in ordered),"invalid arm order")
        verify_pairs([r for pair in ordered for r in pair], parts)
    require(len({r["arm"] for r in rows})==2*len(pairs),"reused arm")
    for i,role in enumerate(roles):
        require(len({x[i]["fingerprint"] for x in pairs})==1 and
                all(x[i]["role"]==role for x in pairs),"wrong code or role")
    for r in rows:
        require(r["verified"] is True and all(0<r[k]<math.inf for k in ("tpot_ms","ttft_ms")),
                "unverified measurement")


def noise_bound(pairs):
    pairs_ok(pairs,["incumbent","incumbent"])
    require(all(a["fingerprint"]==b["fingerprint"] for a,b in pairs),"different A/A versions")
    return max(abs(1-b["tpot_ms"]/a["tpot_ms"]) for a,b in pairs)


def decide(pairs,native,noise,final=False,*,ttft_limit=1.10,goal_ratio=.5,parts=None):
    """No one pair, partial replay or optimization policy can claim the target."""
    roles=["native" if final else "incumbent","candidate"]
    pairs_ok(pairs,roles,parts=parts)
    require(native["role"]=="native" and native["verified"] is True and
            native["dataset"]==pairs[0][0]["dataset"] and native["host"]==pairs[0][0]["host"],
            "missing same-host TTFT anchor")
    require(0<=noise<1,"bad noise bound")
    a,b=([p[i]["tpot_ms"] for p in pairs] for i in (0,1))
    ratio=mean(b)/mean(a)
    first=mean(y["ttft_ms"] for _,y in pairs)
    control=mean(x["ttft_ms"] for x,_ in pairs) if final else native["ttft_ms"]
    require(0<control<math.inf,"invalid TTFT anchor")
    interval=_interval(a,b)
    ttft_ok=first<=ttft_limit*control
    return dict(phase="goal" if final else "promotion",gain=1-ratio,
                ratio=ratio,interval=interval,noise=noise,ttft_ratio=first/control,
                promote=bool(not final and interval[0]>noise and ttft_ok),
                reached=bool(final and ratio<=goal_ratio and ttft_ok),
                candidate=pairs[0][1]["fingerprint"],n=len(pairs))


def strategy_trial(base,trial,metric):
    """Measure the optimization process separately from model latency."""
    require(metric in ("screen_seconds","switch_seconds","time_to_gain","best_tpot"),"unregistered measure")
    require(base["version"]!=trial["version"] and base["origin"]==trial["origin"] and
            base["budget"]==trial["budget"] and base["holdout"]==trial["holdout"],"bad policy control")
    for arm in (base,trial):
        require(arm["quality_failures"]==0 and arm["missing"]==0 and arm["unauthorized"]==0,
                "invalid side effects or quality")
        require(0<=arm["spent"]<=arm["budget"] and arm["shadow_jobs"]==0,"policy budget")
    a,b=base[metric],trial[metric]
    require(len(a)==len(b) and len(a)>=3 and all(0<v<math.inf for v in a+b),"too few samples")
    lo,hi=_interval(a,b)
    return dict(promote=lo>0 and trial["missed"]<=base["missed"],interval=[lo,hi],
                metric=metric,engine_changed=False)



class PairedDecision:
    def __init__(self, ttft_limit=1.10, goal_ratio=.5):
        if not 0 < ttft_limit < math.inf or not 0 < goal_ratio <= 1:
            raise ValueError("invalid acceptance bounds")
        self.ttft_limit = ttft_limit
        self.goal_ratio = goal_ratio

    def screen(self, control, candidate):
        require(control["verified"] and candidate["verified"], "unverified screen")
        require(all(control[k] == candidate[k] and control[k] for k in ("host","lease","dataset")), "mixed screen")
        require(control["role"] == "incumbent" and candidate["role"] == "candidate", "wrong roles")
        require(control["arm"] != candidate["arm"], "reused measurement")
        require(all(0 < r["tpot_ms"] < math.inf for r in (control,candidate)), "invalid sample")
        gain = 1 - candidate["tpot_ms"] / control["tpot_ms"]
        return dict(promote=False, screen_gain=gain, qualify=gain>0)

    def promote(self, pairs, anchor, noise):
        return decide(pairs, anchor, noise, ttft_limit=self.ttft_limit)

    def finalize(self, pairs, anchor):
        return decide(pairs, anchor, 0, final=True, ttft_limit=self.ttft_limit, goal_ratio=self.goal_ratio)

    compare_strategy = staticmethod(strategy_trial)
