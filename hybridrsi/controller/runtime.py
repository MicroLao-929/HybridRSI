"""Local controller checkpoints, separate from the provider's read-only ledger."""
import contextlib
import hashlib
import json
import math
import os
import socket
import threading
import time

from ..history.events import Journal
from ..store import Blocked, atomic, get


def seconds(cfg, name, default):
    value=float(cfg.get(name, default))
    if not math.isfinite(value) or value <= 0:
        raise ValueError("invalid interval: "+name)
    return value


def budget_due(previous, current, period):
    if not previous:
        return True
    # Accruing seconds are derived from the live lease. Do not write on every tick.
    for key in ("budget", "finished_seconds", "jobs", "attempts"):
        if previous.get(key)!=current.get(key):
            return True
    elapsed=current["updated_at"]-previous.get("updated_at",0)
    return (elapsed<0 or elapsed>=period) and current["used_seconds"]!=previous["used_seconds"]


class Runtime:
    def __init__(self,home):
        self.journal=Journal(home)
        self.home=self.journal.home
        self.unexported=set()
        with self.journal.connect(write=True) as db:
            db.execute("""create table if not exists runtime_snapshots (
                name text primary key, version integer not null, saved real not null,
                body text not null, checksum text not null)""")

    def load(self,name,default=None):
        with self.journal.connect() as db:
            row=db.execute("select body,checksum from runtime_snapshots where name=?", (name,)).fetchone()
        if row is None:
            return get(self.home/(name+".json"),default)
        if hashlib.sha256(row["body"].encode()).hexdigest()!=row["checksum"]:
            raise Blocked("damaged controller checkpoint: "+name)
        return json.loads(row["body"])

    def commit(self, **items):
        changes=[]
        with self.journal.connect(write=True) as db:
            for name, value in items.items():
                if name not in {"state","status","budget","heartbeat","watchdog"}:
                    raise ValueError("invalid snapshot name")
                body=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"))
                checksum=hashlib.sha256(body.encode()).hexdigest()
                db.execute("""insert into runtime_snapshots values(?,1,?,?,?)
                    on conflict(name) do update set version=version+1,saved=excluded.saved,
                    body=excluded.body, checksum=excluded.checksum
                    where checksum<>excluded.checksum""",(name,time.time(),body,checksum))
                if db.execute("select changes()").fetchone()[0] or name in self.unexported:
                    changes.append(name)
        # Commit first. A blocked viewer file can delay export but never lose state.
        for name in changes:
            try:
                atomic(self.home/(name+".json"),items[name])
                self.unexported.discard(name)
            except OSError:
                if name not in self.unexported:
                    self.unexported.add(name)
                    with contextlib.suppress(OSError):
                        import warnings
                        warnings.warn("SQLite checkpoint saved; JSON export pending: "+name,RuntimeWarning)

    def flush(self, name):
        if name in self.unexported:
            self.commit(**{name:self.load(name)})


def notify(life):
    """Send a local wakeup only after command commit. SQLite owns authorization."""
    try:
        with life.journal.connect() as db:
            row=db.execute("select port from controller_wakeup where id=1").fetchone()
        if row and row[0]:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                s.sendto(b"wake",("127.0.0.1",int(row[0])))
    except (OSError,ValueError,OverflowError):
        pass


class Pulse:
    def __init__(self, runtime, life, cfg):
        self.runtime=runtime
        self.life=life
        self.period=seconds(cfg,"heartbeat_interval",10)
        self.ending=threading.Event()
        self.details={}
        self.generation=life.status()["generation"]
        self.thread=threading.Thread(target=self._beat,name="campaign-heartbeat",daemon=True)
        self.sock=None

    def update(self,**data):
        self.details=dict(data)

    def __enter__(self):
        try:
            self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            self.sock.bind(("127.0.0.1",0))
        except OSError:
            if self.sock:self.sock.close()
            self.sock=None
        with self.life.journal.connect(write=True) as db:
            db.execute("insert or replace into controller_wakeup values(1,?)",
                       (self.sock.getsockname()[1] if self.sock else None,))
        self.thread.start()
        return self

    def _beat(self):
        import sqlite3
        import sys
        while not self.ending.is_set():
            started=time.monotonic()
            try:
                row=dict(self.details,updated=time.time(),pid=os.getpid(),generation=self.generation)
                self.runtime.commit(heartbeat=row)
            except (OSError,sqlite3.Error) as exc:
                print("heartbeat unavailable:",type(exc).__name__,file=sys.stderr,flush=True)
            self.ending.wait(max(.1,self.period-(time.monotonic()-started)))

    def wait(self,delay):
        deadline=time.monotonic()+delay
        while True:
            if self.life.status()["stage"]!="running" or (self.life.home/"stop").exists():
                return
            remaining=deadline-time.monotonic()
            if remaining<=0:return
            # A lost datagram costs at most two seconds. The fallback is a local
            # control read only, never a resource-provider query.
            timeout=min(remaining,2)
            if self.sock:
                self.sock.settimeout(timeout)
                try:self.sock.recvfrom(64)
                except socket.timeout:pass
                except OSError:self.ending.wait(timeout)
            else:
                self.ending.wait(timeout)

    def __exit__(self,*args):
        self.ending.set()
        self.thread.join()
        if self.sock:self.sock.close()
        with self.life.journal.connect(write=True) as db:
            db.execute("delete from controller_wakeup where id=1")
