"""Single-writer trial loop. Projects supply source, build and execution adapters."""
from pathlib import Path
from contextlib import ExitStack
import os
import time
from ..workspace.changes import identity
from .epoch import Epoch
from .runtime import Pulse, Runtime
from .lifecycle import Lifecycle, Hold, PENDING, TERMINAL
from ..store import atomic, get, event, exclusive, Blocked, Exhausted, contention
from ..scheduler.dispatch import in_flight
from ..history.measurement import reference_metrics, round_measurement
from ..evaluation.paired import digest, decide, noise_bound

class InvalidProposal(ValueError):
    pass

class CampaignLoop:
    def guard(self):
        if getattr(self,"lifecycle",None):
            self.lifecycle.guard()

    def execute(self, action):
        with exclusive(self.home/"control.lock"), ExitStack() as stack:
            if not hasattr(self,"runtime"):
                self.runtime=Runtime(self.home)
            self.state=self.runtime.load("state",self.state)
            initial="paused" if (self.home/"pause").exists() or self.state["stage"]=="paused" else "running"
            control=Lifecycle(self.home,self.config["campaign"],initial=initial)
            self.lifecycle=self.pool.lifecycle=control
            if (self.home/"migration-fence.json").exists():
                raise Blocked("old activity fenced by verified migration")
            if self.state["stage"] in TERMINAL or (self.home/"stop").exists():
                raise Blocked("terminal campaign")
            try:
                current=control.status()
                self.pool.pulse=stack.enter_context(Pulse(self.runtime,control,self.config))
                if action=="recover":
                    if current["stage"]!="running":
                        raise Hold("controller recovery superseded")
                    self.resume_checks(recover=True)
                    self.guard()
                    self.emit("controller_recovered",dict(current=self.state.get("current"),verified=True))
                if action=="resume":
                    if current["stage"]!="resuming":
                        raise Blocked("no accepted resume intent")
                    self.resume_checks()
                    self.pool.allow_replacement=True
                    control.acknowledge(resume_checked=True,expected=current["revision"])
                    self.guard()
                    (self.home/"pause").unlink(missing_ok=True)
                self.guard()
                self.prepare_run(action)
                self.run()
                if self.state["stage"] in TERMINAL:
                    control.finish(self.state["stage"])
            except Hold:
                while control.status()["stage"] in PENDING:
                    self.pool.reconcile()
                    if control.status()["stage"] in PENDING:
                        time.sleep(2)
                self.save(control.status()["stage"],current=None)
            except Exhausted as exc:
                self.save("budget_stop",reason=str(exc))
                control.finish("budget_stop")
            except Exception as exc:
                if control.status()["stage"] in PENDING:
                    raise
                # A new worker can reconcile after a transient OS failure. Semantic
                # mismatches, rejected contracts and ambiguous receipts stay blocked.
                if (getattr(self,"supervised",False) and
                        contention(exc)):
                    raise
                control.fail()
                self.save("blocked",reason=str(exc)[:800])
                raise

    def resume_checks(self,*,recover=False):
        state=self.pool.snapshot()
        if recover or hasattr(self.pool,"verify_recovery"):
            self.pool.verify_recovery(state)
        if (not recover and in_flight(state)) or state["remaining"]<=0:
            raise Blocked("active lease or no budget")
        n=self.state["round"]+1
        d=self.home/"rounds"/f"{n:05d}"
        candidate=get(d/"candidate.json")
        if candidate:
            patch=candidate["patch"]
            parent=self.state["best"]["pins"]["."]
            if patch["parent"]!=parent or identity(patch)!=candidate["identity"]:
                raise Blocked("stale resume")
        self.validate_runtime()

    def save(self,stage,**values):
        if stage!="blocked":self.state.pop("reason",None)
        self.state.update(stage=stage,updated=time.time(),pid=os.getpid(),**values)
        if not hasattr(self,"runtime"):
            self.runtime=Runtime(self.home)
        self.summary()
        if getattr(getattr(self,"pool",None),"pulse",None):
            self.pool.pulse.update(stage=stage,current=self.state.get("current"),round=self.state["round"])
        event(self.log,op=stage,round=self.state['round'],pid=os.getpid())
        if getattr(self,"lifecycle",None):
            b=self.runtime.load("budget",{})
            self.emit("run_state",dict(stage=stage,n_decided=self.state["round"],
                reference=reference_metrics(self.state.get("reference")),
                best_version=self.state.get("best",{}).get("pins",{}).get("."),
                current=self.state.get("current"),progress_unavailable=getattr(self,"progress_unavailable",False),
                budget=dict(limit_seconds=b.get("budget"),remaining_seconds=b.get("remaining"),
                            all_device_seconds=b.get("used_seconds"))))
    def emit(self,kind,data,number=None):
        if getattr(self,"lifecycle",None):
            return self.lifecycle.journal.append(kind,data,number=number,campaign=self.config["campaign"],
                                  identity=kind+":"+digest([number,data,self.state["updated"]]))

    def summary(self):
        b=self.runtime.load("budget",{})
        doc=dict(stage=self.state["stage"],round=self.state["round"],best=self.state.get("best"),
                 remaining=b.get("remaining"),last=self.state.get("last"),checkpoint=self.state.get("c0"),
                 strategy=self.state.get("strategy"),current=self.state.get("current"))
        self.runtime.commit(state=self.state,status=doc)

    def step(self):
        n=self.state['round']+1
        d=self.home/"rounds"/f"{n:05d}"
        d.mkdir(exist_ok=True,parents=True)
        state=self.state
        base=state["best"]
        parent=base["pins"]["."]
        self.guard()
        self.save("coding",current=None)
        self.emit("round_started",dict(round=n,active=True),f"{n:05d}")
        saved=get(d/"candidate.json")
        try:
            candidate=saved or self.create_proposal(n,d)
        except ValueError as exc:
            atomic(d/"rejected.json",dict(phase="static",reason=str(exc)[:300]))
            raise InvalidProposal(str(exc)) from exc
        # Ensure a resumed proposal cannot reset or overwrite an accepted decision.
        p=candidate["patch"]
        self.emit("proposal",candidate["outer"],f"{n:05d}")
        self.emit("implementation",dict(file=p["file"],files=[e["file"] for e in p.get("edits",[])],
                                          explanation=p.get("explanation")),f"{n:05d}")
        if p["parent"]!=parent or identity(p)!=candidate["identity"]:
            raise Blocked("proposal based on another head or changed after review")
        incarnation=len(list(d.glob("board-*")))+1
        board=Epoch(d,incarnation,project=self.config["project"])
        try:
            board.dispatch(parent,candidate["patch"],state["profile"])
            self.guard()
            staged=self.materialize(n,candidate,d)
            # ensure() retrieves each existing reservation by key. Recalculate the
            # result from the immutable raw arms even after controller interruption.
            self.guard()
            verdict=self.compare(n,staged,d)
            self.guard()
            if verdict.get("parent",parent)!=parent or verdict.get("proposal",candidate["identity"])!=candidate["identity"] or verdict.get("tested",staged["pins"]["."])!=staged["pins"]["."]:
                raise Blocked("stored decision refers to different candidate")
            verdict.update(parent=parent,proposal=candidate["identity"],tested=staged["pins"]["."])
            old=get(d/"decision.json")
            if old is not None and old!=verdict:
                raise Blocked("recomputed decision differs")
            pending={}
            if verdict["promote"]:
                profile=self.bridge.workspace(action="summary",group=verdict["group"],
                                               version=staged["pins"]["."],arms=3)
                pending=dict(best=staged,anchor=verdict["anchor"],base_tpot=verdict["candidate_ms"],
                             profile=profile,predicted_goal=verdict["candidate_ms"]<=.50*verdict["anchor"]["tpot_ms"])
            atomic(d/"decision.json",verdict)
            board.finish(pending.get("best",base)["pins"]["."],verdict)
            self.record(n,candidate,verdict,static_errors=0,**pending)
        finally:
            board.board.closed.set()

    def record(self,n,candidate,verdict,**pending):
        state=self.state
        phase="confirm" if "gain" in verdict else "screen"
        sample=get(self.home/"samples"/f"{phase}-e{n:05d}.json")
        measurement=round_measurement(verdict,sample)
        recent=state.get("recent",[])+[dict(reason=verdict.get("reason",""),gain=verdict.get("gain",verdict.get("screen_gain")),
                                    file=candidate.get("patch",{}).get("file"),why=candidate.get("outer",{}).get("why"))]
        seen=state["seen"]+[candidate["identity"]] if candidate.get("identity") else state["seen"]
        if getattr(self,"lifecycle",None):
            self.guard()
        self.save("ready",round=n,**pending,recent=recent[-7:],seen=seen,current=None,last=verdict,
                  rejections=0 if verdict.get("promote") else state["rejections"]+1)

        patch=candidate.get("patch",{})
        changed=[x["file"] for x in patch.get("edits",[])]
        jobs=self.runtime.load("budget",{})
        used=[a for a in jobs.get("attempts",[]) if a["task_key"].startswith(self.pool.prefix)
              and f"-e{n:05d}" in a["task_key"]] if hasattr(self,"pool") else []
        self.emit("experiment_summary",dict(**measurement,files=changed,attempt_count=len(used),
            lease_seconds=sum(a.get("runtime_s") or 0 for a in used),
            status="promoted" if verdict.get("promote") else "rejected",
            hypothesis=candidate.get("outer",{}).get("why"),file=candidate.get("patch",{}).get("file"),
            actual_change=candidate.get("patch",{}).get("explanation"),commit=verdict.get("tested"),
            promoted=bool(verdict.get("promote")),decision_reason=verdict.get("reason")),f"{n:05d}")
        self.emit("round_boundary",dict(round=n,active=False),f"{n:05d}")

    def run(self):
        while True:
            self.guard()

            remaining=self.pool.snapshot()["remaining"]
            n=self.state["round"]+1
            # Always recover the outstanding round before considering a new final lease.
            started=hasattr(self,"home") and any((self.home/"intents").glob(f"*-e{n:05d}*.json"))
            if not started and (self.state.get("predicted_goal") or remaining<=self.reserve+60*self.config.get("screen_minutes",55)):
                if self.state.get("final_head")!=self.state["best"]["pins"]["."] and self.final():return
                if self.pool.snapshot()["remaining"]<=self.reserve+60*self.config.get("screen_minutes",55):
                    self.save("budget_stop");return
            n=self.state["round"]+1
            try:
                self.step()
            except Exhausted as exc:
                # A large confirmation set may no longer fit even when a screen did.
                # Preserve that screening evidence and independently test the incumbent.
                remaining=self.pool.snapshot()["remaining"]
                minimum=self.config.get("cleanup_seconds",180)+60*self.config.get("final_minutes",145)
                if (remaining>=minimum and self.state.get("best") and
                        self.state.get("final_head")!=self.state["best"]["pins"]["."]):
                    self.guard()
                    self.emit("search_capacity_reached",dict(reason=str(exc),remaining_seconds=remaining))
                    if self.final():
                        return
                self.save("budget_stop",reason=str(exc),current=None)
                return
            except InvalidProposal as exc:
                d=self.home/"rounds"/f"{n:05d}"
                self.record(n,get(d/"candidate.json",{}),dict(promote=False,reason=str(exc)[:300]),static_errors=self.state.get("static_errors",0)+1)
                if self.state["static_errors"]>=5:
                    raise Blocked("five rejected proposals: inspect evidence before more calls") from exc
