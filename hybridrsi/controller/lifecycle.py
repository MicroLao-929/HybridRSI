"""Durable command inbox shared by CLI, viewer and a single trusted worker."""
from __future__ import annotations

import json
from pathlib import Path
import re
import uuid

from ..history.events import Journal, now
from ..store import Blocked


class Hold(RuntimeError):
    pass


PENDING={"pausing","interrupting","stopping"}
TERMINAL={"stopped","reached","budget_stop"}
ACTIONS={"pause","interrupt","stop","resume"}


class Lifecycle:
    def __init__(self, home, campaign, *, initial="paused", generation=None):
        self.home=Path(home)
        self.journal=Journal(home)
        self.campaign=campaign
        with self.journal.connect(write=True) as db:
            if not db.execute("select 1 from control").fetchone():
                doc=dict(campaign=campaign,generation=generation or uuid.uuid4().hex,
                         stage=initial, command=None, updated=now())
                db.execute("insert into control values(1,0,?)",(json.dumps(doc),))
            if self.status(db)["campaign"]!=campaign:
                raise ValueError("wrong campaign")

    def status(self,db=None):
        if db is None:
            with self.journal.connect() as reader:
                return self.status(reader)
        rev,raw=db.execute("select revision,state from control").fetchone()
        return dict(json.loads(raw),revision=rev)

    def _save(self,db,row,stage,command,reason=""):
        rev=row.pop("revision")+1
        row.update(stage=stage,updated=now(),command=command,reason=reason)
        db.execute("update control set revision=?,state=?",(rev,json.dumps(row)))
        self.journal.append("lifecycle",dict(row,revision=rev),
                identity=f"control-{row['generation']}-{rev}",campaign=self.campaign,db=db)
        return dict(row,revision=rev)

    def receipt(self,cid,db=None):
        if db is None:
            with self.journal.connect() as reader:
                return self.receipt(cid,reader)
        r=db.execute("select * from commands where id=?",(cid,)).fetchone()
        if r is None:
            return None
        return dict(id=cid,action=r["action"],status=r["status"],result=json.loads(r["result"]))

    def request(self,action,*,command_id,revision,generation):
        from .runtime import notify
        receipt=self._request(action,command_id=command_id,revision=revision,generation=generation)
        notify(self)
        return receipt

    def _request(self,action,*,command_id,revision,generation):
        if action not in ACTIONS or not re.fullmatch("[a-zA-Z0-9_-]{1,80}",command_id):
            raise ValueError("invalid control request")
        with self.journal.connect(write=True) as db:
            state=self.status(db)
            if generation!=state["generation"]:
                raise Blocked("wrong controller generation")
            old=self.receipt(command_id,db)
            if old:
                if old["action"]!=action:
                    raise Blocked("command id reused")
                return old
            if type(revision)!=int or revision!=state["revision"]:
                raise Blocked("stale revision: refresh")
            prev=state["stage"]
            if prev in TERMINAL:
                raise Blocked("terminal run")
            if action=="resume" and prev!="paused":
                raise Blocked("only a confirmed pause can resume")
            target=dict(pause="pausing",interrupt="interrupting",stop="stopping",resume="resuming")[action]
            if prev=="stopping" or (prev=="interrupting" and target=="pausing"):
                raise Blocked("stronger action in progress")
            done=prev=="paused" and action in ("pause","interrupt","stop")
            if prev==target:
                return self.receipt(state["command"],db)
            if state["command"]:
                db.execute("update commands set status='superseded' where id=? and status='pending'",
                           (state["command"],))
            if done:
                target="stopped" if action=="stop" else "paused"
            updated=self._save(db,state,target,command_id)
            db.execute("insert into commands values(?,?,?,?,?)",
                       (command_id,action,revision,"done" if done else "pending",json.dumps(updated)))
            return self.receipt(command_id,db)

    def acknowledge(self, *, active=False, unfinished=False, resume_checked=False, expected=None):
        with self.journal.connect(write=True) as db:
            row=self.status(db)
            if expected is not None and row["revision"]!=expected:
                return row
            stage=row["stage"]
            if stage not in PENDING | {"resuming"} or active or unfinished:
                return row
            if stage=="resuming" and not resume_checked:
                return row
            end={"stopping":"stopped","resuming":"running"}.get(stage,"paused")
            result=self._save(db,row,end,row["command"])
            db.execute("update commands set status='done', result=? where id=?",
                       (json.dumps(result),row["command"]))
            return result

    def fail(self,reason="reconciliation required"):
        with self.journal.connect(write=True) as db:
            row=self.status(db)
            # An unconfirmed resume cannot release the dispatch guard.
            stage="paused" if row["stage"]=="resuming" else "blocked"
            result=self._save(db,row,stage,row["command"],reason)
            db.execute("update commands set status='failed', result=? where id=? and status='pending'",
                       (json.dumps(result),row["command"]))
            return result

    def finish(self,stage):
        if stage not in TERMINAL:
            raise ValueError("invalid final state")
        with self.journal.connect(write=True) as db:
            row=self.status(db)
            if row["stage"] in PENDING:
                raise Hold("pending control")
            return self._save(db,row,stage,None)

    def guard(self):
        if self.status()["stage"]!="running":
            raise Hold("dispatch suspended")
