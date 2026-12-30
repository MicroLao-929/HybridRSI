"""Persist intent before calling a provider. Never guess the fate of an old submission."""
from pathlib import Path
import datetime
import json
import math
import re
import time

from ..store import Blocked, Exhausted, atomic, event, exclusive, get
from ..controller.lifecycle import Hold, PENDING
from ..controller.runtime import seconds

ACTIVE={"queued","admitted","running","cancelling","cancel_requested"}


def in_flight(snapshot):
    return (any(j["status"] in ACTIVE for j in snapshot["jobs"]) or
            any(a["ended_at"] is None for a in snapshot["attempts"]))


class Dispatch:
    lifecycle=None
    allow_replacement=False

    def ensure(self,label,minutes,argv,keep=0,*,only=None,lane=None):
        if self.lifecycle:
            self.lifecycle.guard()
        if not re.fullmatch("[a-z0-9-]{1,72}",label) or not 0<minutes<=1440:
            raise ValueError("invalid reservation")
        self.validate_command(argv)
        with exclusive(self.home/"submission.lock"):
            return self._reserve(label,minutes,argv,keep,only,lane)

    def _reserve(self,label,minutes,argv,keep,only=None,lane=None):
        if (self.home/"migration-fence.json").exists():
            raise Blocked("activity retired during policy migration")
        state=self.snapshot()
        key=self.prefix+label
        path=self.home/"intents"/(label+".json")
        prior=get(path)
        request=dict(key=key,minutes=minutes,argv=argv)
        if only is not None:
            if not isinstance(only,str) or not only.strip():
                raise Blocked("missing host binding")
            request["only"]=only
        if lane:
            if (not self.cfg.get("elastic_screens") or only or
                    not re.fullmatch(r"batch-e[0-9]+-c[12]-screen",label)
                    or lane["side"] not in (1,2) or not label.endswith(f"-c{lane['side']}-screen")
                    or not re.fullmatch(r"[0-9a-f]{64}",lane["group"])):
                raise Blocked("invalid independent screen")
            request["lane"]=lane
            if lane["side"]==2:request["exclude"]=lane["host"]
        if prior and prior["request"]!=request:
            raise Blocked("immutable task key reused")
        generation=prior.get("generation",1) if prior else 1
        sub=prior.get("submission",key) if prior else key
        jobs=[r for r in state["jobs"] if r["task_key"]==sub]
        if len(jobs)>1:
            raise Blocked("multiple matching receipts")
        if jobs:
            job=jobs[0]
            if not prior or prior.get("reservation",job["id"])!=job["id"]:
                raise Blocked("unreconciled job")
            if job["status"]!="cancelled":
                return job["id"]
            if not self.allow_replacement:
                raise Blocked("explicit resume required")
            generation+=1
            sub=f"{key}-g{generation:02d}"
            if any(j["task_key"]==sub for j in state["jobs"]):
                raise Blocked("unreconciled submission generation")
            atomic(path.with_suffix(f".g{generation-1:02d}.json"),prior)
        elif prior:
            raise Blocked("unconfirmed submission, reconcile before retry")
        cleanup=self.cfg.get("cleanup_seconds",180)
        available=state["remaining"]-cleanup-keep
        if in_flight(state):
            if not lane or lane["side"]!=2:
                raise Blocked("previous group is still active")
            active=[j for j in state["jobs"] if j["status"] in ACTIVE]
            if len(active)!=1:
                raise Blocked("independent lane has no unique primary")
            main=active[0]
            receipt=get(self.home/"intents"/(label.replace("-c2-screen","-c1-screen")+".json"))
            if (not receipt or main["id"]!=receipt.get("reservation") or main["id"]!=lane["primary"]
                    or main["status"]!="running" or main.get("assigned_host")!=lane["host"]
                    or receipt["request"].get("lane")!={"side":1,"group":lane["group"]}):
                raise Blocked("wrong primary lane for independent test")
            if any(x["ended_at"] is None and x["reservation_id"]!=main["id"] for x in state["attempts"]):
                raise Blocked("unsettled foreign lease")
            primary_stop=datetime.datetime.fromisoformat(receipt["stop"]).timestamp()
            available-=max(0,primary_stop-time.time())+cleanup
        elif lane and lane["side"]==2:
            raise Blocked("primary completed before expansion")
        elif lane:
            available=(available-cleanup)/2
        if not math.isfinite(available) or minutes*60>available:
            raise Exhausted("insufficient reserved capacity")
        stop=datetime.datetime.fromtimestamp(time.time()+available,datetime.timezone.utc).isoformat()
        if self.lifecycle:
            self.lifecycle.guard()
        intent=dict(request=request,submission=sub,generation=generation,stop=stop)
        atomic(path,intent)
        rid=self.submit(dict(request,stop=stop),sub)
        atomic(path,dict(intent,reservation=rid))
        event(self.home/"history.jsonl",op="reserved",key=key,submission=sub,reservation=rid,minutes=minutes)
        return rid

    def reconcile(self):
        """Drain current group or request cancellation. Never acknowledge an active lease."""
        if not self.lifecycle:
            return
        row=self.lifecycle.status()
        if row["stage"] not in PENDING:
            return
        snap=self.snapshot()
        for job in snap["jobs"]:
            if job["status"] not in ACTIVE:
                continue
            if row["stage"]=="pausing" and job["status"]=="running":
                continue
            self.cancel(job["id"])
        snap=self.snapshot()
        if not in_flight(snap):
            self.lifecycle.acknowledge(expected=row["revision"])

    def verify_recovery(self,state):
        """Bind the one possible in-flight job to this exact immutable submission."""
        active=[j for j in state["jobs"] if j["status"] in ACTIVE]
        unfinished={a["reservation_id"] for a in state["attempts"] if a["ended_at"] is None}
        if len(active)>(2 if getattr(self,"cfg",{}).get("elastic_screens") else 1) or not unfinished.issubset({j["id"] for j in active}):
            raise Blocked("ambiguous active lease")
        jobs={job["task_key"]:job for job in state["jobs"]}
        if len(jobs)!=len(state["jobs"]):
            raise Blocked("ambiguous provider receipts")
        matched=set()
        pending={}
        for path in (self.home/"intents").glob("*.json"):
            label=path.stem
            if not re.fullmatch("[a-z0-9-]{1,72}",label):
                continue  # provider request files and archived generations
            prior=get(path)
            key=self.prefix+label
            generation=prior.get("generation",1)
            sub=key if generation==1 else f"{key}-g{generation:02d}"
            if prior.get("submission",key)!=sub or prior["request"]["key"]!=key:
                raise Blocked("changed submission identity")
            job=jobs.get(sub)
            if job is None or prior.get("reservation",job["id"])!=job["id"]:
                raise Blocked("unconfirmed submission; no automatic replacement")
            if not prior.get("reservation"):
                atomic(path,dict(prior,reservation=job["id"]))
            matched.add(job["id"])
            if job in active:pending[job["id"]]=prior
        if any(x["id"] not in matched for x in active):
            raise Blocked("foreign active reservation")
        if len(active)==1 and pending[active[0]["id"]]["request"].get("lane"):
            lane=pending[active[0]["id"]]["request"]["lane"]
            if not self.cfg.get("elastic_screens") or lane.get("side") not in (1,2):
                raise Blocked("invalid single-lane recovery")
            if lane["side"]==2:
                key=pending[active[0]["id"]]["request"]["key"].replace("-c2-screen","-c1-screen")
                parent=get(self.home/"intents"/(key[len(self.prefix):]+".json"))
                if (not parent or parent.get("reservation")!=lane.get("primary") or
                        parent["request"].get("lane")!={"side":1,"group":lane["group"]}):
                    raise Blocked("secondary lost parent receipt")
        if len(active)==2:
            first,second=sorted(active,key=lambda x:x["task_key"])
            one=pending[first["id"]]["request"]
            two=pending[second["id"]]["request"]
            a,b=one.get("lane",{}),two.get("lane",{})
            if (not a.get("group") or a.get("group")!=b.get("group") or a.get("side")!=1 or
                    b.get("side")!=2 or b.get("primary")!=first["id"] or
                    two.get("exclude")!=b.get("host") or not b.get("host") or
                    not one["key"].endswith("-c1-screen") or
                    one["key"].replace("-c1-screen","-c2-screen")!=two["key"]):
                raise Blocked("unmatched paired recovery")
        return active[0]["id"] if active else None

    def interval(self,job):
        if job["status"]=="queued":
            stage,default="queue",60
        elif job["status"]!="running":
            stage,default="transition",2
        elif getattr(getattr(self,"progress",None),"active",lambda j:False)(job):
            stage,default="measure",5
        else:
            stage,default="prepare",15
        return stage,seconds(self.cfg,stage+"_interval",self.cfg.get("receipt_interval",default))

    def follow(self,rid,*,on_wait=None,on_running=None):
        while True:
            b=self.snapshot()
            job=next((j for j in b["jobs"] if j["id"]==rid),None)
            if not job:
                raise Blocked("receipt missing")
            if self.lifecycle:
                if {"budget","remaining","used_seconds"}<=b.keys():
                    key=(rid,job["status"],int(b["used_seconds"]//60))
                    if getattr(self,"_published_charge",None)!=key:
                        reading=dict(limit_seconds=b["budget"],remaining_seconds=b["remaining"],
                            all_device_seconds=b["used_seconds"],active_reservations=sum(j["status"] in ACTIVE for j in b["jobs"]))
                        self.lifecycle.journal.append("budget_reading",reading,
                            identity="budget:"+str(key)+":"+str(b["used_seconds"]),campaign=self.lifecycle.campaign,source="resource-provider")
                        self._published_charge=key
                event_id="lease:"+str(rid)+":"+str(job.get("attempts"))+":"+job["status"]
                self.lifecycle.journal.append("resource_state",dict(status=job["status"],
                    attempt=job.get("attempts"),reservation_id=rid),identity=event_id,
                    campaign=self.lifecycle.campaign,source="resource-provider")
            if (on_running and job["status"]=="running" and b["remaining"]>90
                    and (not self.lifecycle or self.lifecycle.status()["stage"]=="running")):
                on_running(job,b)
            if getattr(self,"progress",None) and job["status"] in ("running","done"):
                self.progress.poll(job,b)
            if self.lifecycle and self.lifecycle.status()["stage"] in PENDING:
                self.reconcile()
                if self.lifecycle.status()["stage"] in {"paused","stopped"}:
                    raise Hold("receipt reconciled")
            if job["status"] not in ACTIVE:
                if job["status"]!="done" or job["last_exit_code"]!=0:
                    raise Blocked(f"pool attempt ended: {job}")
                return job
            if b["remaining"]<=90 or (self.home/"stop").exists():
                self.cancel(rid)
            if (on_wait and job["status"]=="queued" and job.get("attempts")==0
                    and b["remaining"]>90 and not (self.home/"stop").exists()
                    and on_wait(job)):
                return None  # confirmed atomic withdrawal before first admission
            phase,delay=self.interval(job)
            if b["remaining"]<=90 or (self.home/"stop").exists():
                time.sleep(1)
                continue
            delay=min(delay,max(.1,b["remaining"]-90))
            pulse=getattr(self,"pulse",None)
            if pulse:
                pulse.update(job=job,remaining=b["remaining"],phase=phase,interval=delay,
                             observed=b.get("updated_at",time.time()))
                if self.lifecycle.status()["stage"] in PENDING:
                    time.sleep(min(delay,2))
                else:
                    pulse.wait(delay)
            else:
                time.sleep(delay)
