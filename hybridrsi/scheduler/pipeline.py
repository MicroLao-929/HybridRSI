"""Bounded read-only lookahead and optional independent screen lanes."""
import copy
import math
from pathlib import Path
import threading
import time

from ..evaluation.paired import digest
from ..store import atomic, exclusive, get
from ..workspace.changes import identity


def available(c):
    parent=c.state["best"]["pins"]["."]
    occupied=set(c.state.get("seen",[]))
    result=[]
    # Only consider candidates published atomically after successful validation.
    for path in sorted((c.home/"ready"/parent).glob("*/approved.json")):
        proposal=get(path)
        if not proposal:continue
        patch=proposal["patch"]
        key=identity(patch)
        if patch.get("parent")!=parent or proposal.get("identity")!=key or key in occupied:continue
        occupied.add(key)
        result.append(proposal)
    return result


def prefetch(c, number, active, validate):
    """One producer, no pool operations, no shared state mutation by the Agent."""
    if not c.config.get("lookahead") or not getattr(c,"lifecycle",None):return
    if getattr(c,"_producer",None) and c._producer.is_alive():return
    worker=copy.copy(c)
    worker.state=copy.deepcopy(c.state)
    worker.prepared=[p["patch"]["why"][:280] for p in active]
    worker.state.setdefault("seen",[]).extend(p["identity"] for p in active)
    parent=worker.state["best"]["pins"]["."]
    folder=c.home/"ready"/parent
    folder.mkdir(parents=True,exist_ok=True)
    limit=min(3,max(1,int(c.config.get("lookahead_size",3))))
    def publish():
        try:
            with exclusive(c.home/"lookahead.lock"):
                ready=available(worker)
                worker.prepared.extend(x["patch"]["why"][:280] for x in ready)
                worker.state["seen"].extend(x["identity"] for x in ready)
                for i in range(max(0,limit-len(ready))):
                    worker.guard()
                    if c.state["best"]["pins"]["."]!=parent:break
                    dest=folder/f"{number:05d}-{i}"
                    dest.mkdir(exist_ok=True)
                    if (dest/"approved.json").exists() or (dest/"rejected.json").exists():continue
                    try:
                        row=get(dest/"candidate.json") or worker.create_proposal(number+i,dest)
                        validate(worker,row)
                        if row["identity"] in worker.state["seen"]:raise ValueError("duplicate")
                    except (ValueError,SyntaxError) as ex:
                        atomic(dest/"rejected.json",dict(reason=str(ex)[:180]))
                        continue
                    worker.guard()
                    if c.state["best"]["pins"]["."]!=parent:break
                    worker.state["seen"].append(row["identity"])
                    worker.prepared.append(row["patch"]["why"][:280])
                    atomic(dest/"approved.json",row)
                    worker.emit("candidate_ready",dict(parent=parent,proposal_id=row["identity"],
                                                      status="prepared"),f"{number+i:05d}")
        except Exception as ex:
            # Readiness is advisory; failure cannot invalidate the in-flight measurement.
            atomic(folder/"producer-status.json",dict(time=time.time(),error=type(ex).__name__))
    c._producer=threading.Thread(name="candidate-preparation",target=publish,daemon=True)
    c._producer.start()


def should_expand(primary, secondary, queue_wait, extra_setup, remaining, keep):
    """All inputs are seconds. Parallelize only when the second lane saves wall time."""
    costs=(primary,secondary,queue_wait,extra_setup,remaining,keep)
    if not all(math.isfinite(v) and v>=0 for v in costs):return False
    serial=primary+secondary
    parallel=max(primary,queue_wait+extra_setup+secondary)
    return min(primary,secondary)>0 and remaining>=serial+extra_setup+keep and parallel<serial
