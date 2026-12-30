"""Use the provider's real admission decision. One durable reservation at a time."""
from __future__ import annotations

import time
from ..store import Blocked, atomic, get
from ..evaluation.paired import digest, require


def choose_group(pool, label, minutes, *, segment_minutes, only=None):
    """Forecast is advisory. Only the provider can grant a device lease."""
    if not 0 < segment_minutes < minutes:
        return "whole"
    if minutes > pool.cfg.get("max_group_minutes", 120):
        return "split"
    admitted = pool.admissible(label, minutes, only)
    if admitted is True:
        return "whole"
    # There may be zero idle devices. Queue useful work, never poll for a slot.
    return "busy" if admitted is False else "unknown"


def observe(pool, job, name, allocation, minutes):
    """Operational evidence only. It never promotes a policy or an engine."""
    life = getattr(pool, "lifecycle", None)
    if not life or not hasattr(pool, "reservation_timing"):
        return
    timing = pool.reservation_timing(job["id"])
    life.journal.append("evolution_observed", dict(
        evolution_id="adaptive-same-host-validation-v1", component="validation_scheduler",
        allocation=allocation, phase=name, status=job["status"], attempts=job["attempts"],
        requested_minutes=minutes, reservation_id=job["id"], engine_changed=False, **timing),
        identity="scheduling:"+job["id"], campaign=life.campaign, source="resource-provider")


def group_or_parts(pool, label, minutes, argv, *, segment_minutes, keep, started):
    """Return the completed original job, or None to start independent parts.

    Persist the mode switch before submitting any part. A restart between CAS
    and recording its response must reconcile the exact original intent first.
    """
    path = pool.home / "intents" / (label + ".segments.json")
    intent = pool.home / "intents" / (label + ".json")
    signature = digest([pool.prefix, label, minutes, segment_minutes, argv])
    saved = get(path)
    if saved:
        require(saved["signature"] == signature, "changed segmented plan")
        if saved["mode"] == "split":
            if saved.get("reservation"):
                old = pool.status(saved["reservation"])
                require(old["status"] == "cancelled" and old["attempts"] == 0,
                        "unsettled original group")
            return None
    if not saved and not intent.exists():
        decision = choose_group(pool, label, minutes, segment_minutes=segment_minutes)
        if decision != "whole":
            atomic(path, dict(signature=signature, mode="split", reason=decision))
            return None

    def finish_withdrawal(record):
        reply = pool.withdraw_waiting(record["reservation"], record["task_key"], 0,
                                      record["revision"], record["request_id"])
        if (reply.get("changed") and reply.get("status") == "cancelled"
                and reply.get("attempts") == 0):
            atomic(path, dict(record, mode="split", reason="wait", response=reply))
            return True
        atomic(path, dict(signature=signature, mode="retained"))
        return False

    if saved and saved["mode"] == "withdrawing":
        original = get(intent)
        require(original and original["reservation"] == saved["reservation"] and
                original["submission"] == saved["task_key"], "unbound withdrawal")
        if finish_withdrawal(saved):
            return None
    rid = pool.ensure(label, minutes, argv, keep=keep)
    started(rid)
    original = get(intent)
    interval = max(60, int(pool.cfg.get("replan_after_seconds", 300)))
    # Once the provider actually starts, the original contract is immutable.
    next_check = time.monotonic() + interval

    def reconsider(job):
        nonlocal next_check
        if time.monotonic() < next_check or segment_minutes >= minutes:
            return False
        next_check = time.monotonic() + interval
        if pool.admissible(label, minutes, None) is not False:
            return False
        row = pool.waiting_revision(rid, original["submission"])
        if row is None:
            return False
        if pool.lifecycle:
            pool.lifecycle.guard()
        record = dict(signature=signature, mode="withdrawing", reservation=rid,
                      task_key=original["submission"], revision=row,
                      request_id="split-" + digest([signature, rid, row])[:32])
        atomic(path, record)
        return finish_withdrawal(record)

    job = pool.follow(rid, on_wait=reconsider)
    if job:
        observe(pool, job, label, "whole", minutes)
    return job


class Series:
    """Bind complete, independently replayed parts to one hardware environment."""
    def __init__(self, pool, label, folder, contract):
        self.pool, self.label, self.folder = pool, label, folder
        self.contract = contract
        self.host = self.environment = None
        self.jobs = []
        self.groups = []
        self.folder.mkdir(parents=True, exist_ok=True)

    def run(self, name, minutes, argv, *, keep, started, replay, lane=None, on_running=None):
        label = self.label + "-" + name
        path = self.folder / (name + ".json")
        request = dict(contract=self.contract, label=label, minutes=minutes,
                       only=self.host, command=digest(argv), after=list(self.jobs))
        if lane:request["lane"]=lane
        saved = get(path)
        if saved:
            require(saved["request"] == request, "changed segment")
        rid = self.pool.ensure(label, minutes, argv, keep=keep, only=self.host, **({"lane":lane} if lane else {}))
        require(rid not in self.jobs, "duplicate segment")
        if saved:
            require(saved["reservation"] == rid, "segment receipt changed")
            job = self.pool.status(rid)
        else:
            started(rid)
            job = self.pool.follow(rid, **({"on_running":on_running} if on_running else {}))
        host = job["assigned_host"]
        if lane and lane["side"]==2:require(host!=lane["host"],"lane isolation lost")
        require(host and (not self.host or host == self.host), "segment moved to another host")
        require(job["id"] == rid and job["status"] == "done" and job["last_exit_code"] == 0
                and job["task_key"] == get(self.pool.home / "intents" / (label+".json"))["submission"],
                "unconfirmed segment")
        attempts = [x for x in self.pool.attempts(rid) if x["attempt"] == job["attempts"]]
        require(len(attempts) == 1 and attempts[0]["host"] == host and
                attempts[0]["ended_at"] is not None and attempts[0]["exit_code"] == 0,
                "incomplete segment lease")
        result = replay(job)
        scope = result["environment"]
        require(result.get("verified") and scope["host"] == host and scope.get("complete")
                and (self.environment is None or scope == self.environment), "environment drift")
        lease = rid + ":" + str(job["attempts"])
        require(result["rows"] and all(x["lease"] == lease and x["host"] == host and x["verified"]
                for x in result["rows"]), "foreign segment data")
        proof = dict(request=request, reservation=rid, lease=lease, host=host,
                     group=result["group"], environment=digest(scope), evidence=digest(result),
                     samples=digest(result["rows"]))
        if saved:
            require(proof == saved, "changed segment evidence")
        else:
            atomic(path, proof)
        observe(self.pool, job, label, "same_host_segments", minutes)
        self.host, self.environment = host, scope
        self.jobs.append(rid)
        self.groups.append(proof)
        return result
