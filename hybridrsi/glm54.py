"""GLM54 C1: independent promotion gates, with an ordinary HybridRSI Mode A board."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from statistics import mean
import subprocess
import time

from .control import Board, submit
from .experiment import _interval, _write


def require(ok, error):
    if not ok:
        raise ValueError(error)


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


PROTOCOL = dict(model="glm54", dtype="w4a4", topology="tp8-dp1-ep8", mtp=7,
                concurrency=1, lengths=[512]*8+[2048]*8, tokens=1024, prefix_cache=False,
                scope="vllm-bench-serve-sse", session="target-106-static", budget_seconds=172800)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def native_identity(folder):
    """Require an independent native reference. Never import the proposed engine here."""
    folder=Path(folder)
    require((folder/"complete").is_file(), "incomplete native job")
    prompts=read(folder/"inputs.json")
    reference=read(folder/"c1.json")
    require(list(map(len,prompts))==PROTOCOL["lengths"] and len(reference)==16, "input cases")
    require(len({digest(x) for x in prompts})==16,"duplicate case")
    for p,v in zip(prompts,reference,strict=True):
        tokens=v["ids"]
        require(hashlib.sha256(json.dumps(p).encode()).hexdigest()==v["input_digest"],"prompt drift")
        require(len(tokens)==1024 and all(type(t) is int and t>=0 for t in tokens),"invalid output token")
        require(sum(v["chunks"])==1024 and v["chunks"][0]==1,"invalid transport")
    return digest([PROTOCOL,prompts,[x["ids"] for x in reference]])


def evidence(folder, reference, role, fingerprint, host, lease):
    """Bind per-request accuracy and raw client measurements to a specific cold arm."""
    folder=Path(folder)
    require(role in {"native","incumbent","candidate"} and bool(host and lease and fingerprint),"missing tag")
    require(native_identity(folder)==native_identity(reference),"tokens differ from 1K reference")
    raw=read(folder/"official.json")
    require(raw["completed"]==16 and raw["failed"]==0 and raw["output_lens"]==[1024]*16
            and raw["input_lens"]==PROTOCOL["lengths"] and raw["max_concurrency"]==1,"benchmark shape")
    ttft=[f*1000 for f in raw["ttfts"]]
    latency=raw.get("latencies") or [f+sum(g) for f,g in zip(raw["ttfts"],raw["itls"],strict=True)]
    tpot=[(v*1000-f)/1023 for v,f in zip(latency,ttft,strict=True)]
    require(len(tpot)==16 and all(math.isfinite(v) and v>0 for v in ttft+tpot),"invalid observations")
    for key,series in [("ttft",ttft),("tpot",tpot)]:
        require(abs(mean(series)-raw["mean_"+key+"_ms"])<.01,"clock or denominator changed")
    if role!="native":
        audit=read(folder/"stream-audit.json")
        require((folder/"audited").is_file() and audit["acceptance"] is True and
                audit["exact_tokens"]==16384 and [x["rank"] for x in audit["ranks"]]==list(range(8)),
                "no full service proof")
        require(len({x["replays"] for x in audit["ranks"]})==1 and
                all(x["weight_views"]>0 and x["replays"]>0 for x in audit["ranks"]),"rank coverage")
    return dict(fingerprint=fingerprint,arm=str(folder.resolve()),role=role,host=host,lease=lease,
                dataset=native_identity(reference),tpot_ms=mean(tpot),ttft_ms=mean(ttft),
                p95_ms=max(tpot),short_ms=mean(tpot[:8]),long_ms=mean(tpot[8:]),verified=True)


def pairs_ok(pairs,roles):
    require(len(pairs)>=3,"need three independent pairs")
    rows=[a for pair in pairs for a in pair]
    require(len({(x['host'],x['lease'],x['dataset']) for x in rows})==1,
            "cannot pool fragments from different hosts, leases or datasets")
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


def decide(pairs,native,noise,final=False):
    """No one pair, partial replay or optimization policy can claim the target."""
    roles=["native" if final else "incumbent","candidate"]
    pairs_ok(pairs,roles)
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
    ttft_ok=first<=1.10*control
    return dict(phase="goal" if final else "promotion",gain=1-ratio,
                ratio=ratio,interval=interval,noise=noise,ttft_ratio=first/control,
                promote=bool(not final and interval[0]>noise and ttft_ok),
                reached=bool(final and ratio<=.5 and ttft_ok),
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


class Epoch:
    """A fresh inbox for each attempt. Durable history lives outside the worker."""
    def __init__(self, root, seq):
        self.path=Path(root)/f"board-{seq:06d}"
        self.board=Board(self.path,time.time()+48*3600,"glm54")

    def dispatch(self,head,proposal,receipt):
        fingerprint=digest(proposal)
        require(proposal["parent"]==head and len(proposal["why"].strip())>0,"stale proposal")
        # Requests go through the same revision-aware inbox as agent try.
        # Submit after the board publishes the waiting revision.
        import threading
        error=[]
        def request():
            try:
                if not ready.wait(15):
                    raise TimeoutError("board not ready")
                submit(self.path,"try",fingerprint,proposal["why"],self.board.state["revision"])
            except Exception as exc:
                error.append(exc)
                submit(self.path,"stop")
        ready=threading.Event()
        update=self.board.update
        def notify(stage,**changes):
            update(stage,**changes)
            if stage=="waiting":ready.set()
        self.board.update=notify
        t=threading.Thread(target=request,daemon=True)
        t.start()
        try:
            decision=self.board.wait(head,[fingerprint],observation=receipt)
        finally:
            t.join(20)
            self.board.update=update
        if error:raise error[0]
        require(decision.get("candidate")==fingerprint,"mismatched request")
        _write(self.path/"proposal.json",proposal)
        return decision

    def finish(self,head,result):
        won=result.get("promote",False)
        self.board.decision(won,head,result)
        self.board.finish("finished")
