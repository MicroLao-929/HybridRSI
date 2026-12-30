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

    def ensure(self,label,minutes,argv,keep=0,*,only=None):
        if self.lifecycle:
            self.lifecycle.guard()
        if not re.fullmatch("[a-z0-9-]{1,72}",label) or not 0<minutes<=1440:
            raise ValueError("invalid reservation")
        self.validate_command(argv)
        with exclusive(self.home/"submission.lock"):
            return self._reserve(label,minutes,argv,keep,only)

    def _reserve(self,label,minutes,argv,keep,only=None):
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
        if in_flight(state):
            raise Blocked("previous group is still active")
        available=state["remaining"]-self.cfg.get("cleanup_seconds",180)-keep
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
        if len(active)>1 or not unfinished.issubset({j["id"] for j in active}):
            raise Blocked("ambiguous active lease")
        jobs={job["task_key"]:job for job in state["jobs"]}
        if len(jobs)!=len(state["jobs"]):
            raise Blocked("ambiguous provider receipts")
        matched=set()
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
        if active and active[0]["id"] not in matched:
            raise Blocked("foreign active reservation")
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

    def follow(self,rid,*,on_wait=None):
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
                            all_device_seconds=b["used_seconds"],active_reservations=int(in_flight(b)))
                        self.lifecycle.journal.append("budget_reading",reading,
                            identity="budget:"+str(key)+":"+str(b["used_seconds"]),campaign=self.lifecycle.campaign,source="resource-provider")
                        self._published_charge=key
                event_id="lease:"+str(rid)+":"+str(job.get("attempts"))+":"+job["status"]
                self.lifecycle.journal.append("resource_state",dict(status=job["status"],
                    attempt=job.get("attempts"),reservation_id=rid),identity=event_id,
                    campaign=self.lifecycle.campaign,source="resource-provider")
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
