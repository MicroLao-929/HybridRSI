"""Local single supervisor. Device allocation always belongs to the resource provider."""
import collections
import os
import subprocess
import sys
import time
import uuid

from ..store import exclusive
from .lifecycle import PENDING, TERMINAL
from .runtime import Runtime, seconds


def busy(path):
    try:
        with exclusive(path):
            return False
    except (PermissionError, BlockingIOError):
        return True


def supervise(life,command,cfg):
    """Return on manual pause/stop, non-retryable failures and terminal decisions."""
    path=life.home/"watchdog.lock"
    try:
        with exclusive(path):
            return _guard(life,command,cfg)
    except (PermissionError,BlockingIOError):
        if busy(path):
            return 0
        raise


def _guard(life,command,cfg):
    db=Runtime(life.home)
    failures=collections.deque()
    delay=seconds(cfg,"restart_backoff",2)
    heartbeat=seconds(cfg,"heartbeat_interval",10)
    window=seconds(cfg,"restart_window",600)
    limit=int(cfg.get("restart_limit",3))
    if not 1<=limit<=20:
        raise ValueError("invalid supervisor retry limit")
    writer=life.home/"control.lock"
    ident=uuid.uuid4().hex
    def report(status,**fields):
        data=dict(status=status,updated=time.time(),pid=os.getpid(),restarts=len(failures),**fields)
        db.commit(watchdog=data)
        life.journal.append("controller_watchdog",data,campaign=life.campaign,
                            identity=f"watch:{ident}:{time.time_ns()}")
    while True:
        stage=life.status()["stage"]
        if stage in TERMINAL or stage=="paused" or (life.home/"stop").exists():
            report("inactive",stage=stage)
            return 0
        if stage not in {"running","resuming"}|PENDING:
            report("blocked",stage=stage)
            return 1
        if busy(writer):
            # Attach to an existing controller without spawning a second writer.
            time.sleep(min(heartbeat,2))
            continue
        now=time.monotonic()
        while failures and now-failures[0]>window:
            failures.popleft()
        if len(failures)>limit:
            with exclusive(writer):
                if life.status()["stage"] in ("running","resuming"):
                    life.fail("restart limit reached; reconcile controller evidence")
                    report("blocked",reason="restart limit")
                    return 1
            continue
        started=time.time()
        child=subprocess.Popen(command,cwd=life.home,stdin=subprocess.DEVNULL,
             close_fds=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        report("watching",worker=child.pid,stage=stage)
        stale=False
        while True:
            try:
                rc=child.wait(timeout=heartbeat)
                break
            except subprocess.TimeoutExpired:
                beat=db.load("heartbeat",{})
                last=beat.get("updated",0) if beat.get("pid")==child.pid else started
                overdue=time.time()-last>max(4*heartbeat,30)
                if overdue!=stale:
                    report("heartbeat_late" if overdue else "watching",worker=child.pid)
                    stale=overdue
                # Never replace a live writer merely because a heartbeat is late.
        stage=life.status()["stage"]
        report("exited",worker=child.pid,exit_code=rc,stage=stage)
        if stage in TERMINAL or stage=="paused":
            return 0
        if stage=="blocked":
            return 1
        if stage in PENDING and rc==0:
            continue
        failures.append(time.monotonic())
        if len(failures)<=limit:
            report("retrying",exit_code=rc)
            time.sleep(min(delay*2**(len(failures)-1),30))
