"""Local-only dashboard. Commands require a separately configured trusted launcher."""
from __future__ import annotations

import contextlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import parse_qs, urlsplit

from ..history.events import Journal
from ..controller.lifecycle import Lifecycle
from ..store import Blocked, get
from .report import html, report, view


class LocalDashboard(ThreadingHTTPServer):
    daemon_threads=True

    def __init__(self,home,*,port=0,controller=None,history=None,notify=None):
        if port==18868:
            raise ValueError("resource service port is reserved")
        self.journal=Journal(home)
        self.home=self.journal.home
        self.token=secrets.token_hex(32)
        self.forwarded=set()
        self.forward_lock=threading.Lock()
        self.exports={}
        self.listener=notify
        self.controller=None
        self.history=Path(history).resolve(strict=True) if history else None
        self.issue=None
        self.closed=threading.Event()
        self.life=None
        if controller or notify:
            cfg=get(self.home/"configuration.json")
            state=get(self.home/"state.json")
            if not cfg or not state:
                raise ValueError("controls require an initialized local controller")
            if controller:
                self.controller=Path(controller).resolve(strict=True)
                if self.controller.suffix!=".py" or not self.controller.is_file():
                    raise ValueError("expected trusted controller entrypoint")
            initial=state["stage"] if state["stage"] in ("paused","stopped","budget_stop","reached") else "running"
            self.life=Lifecycle(self.home,cfg["campaign"],initial=initial)
            status=self.life.status()
            if status["revision"]==0:
                self.journal.append("lifecycle",status,identity="control-"+status["generation"]+"-0",
                    campaign=cfg["campaign"],at=status["updated"])
        if self.history:
            self.journal.follow(self.history)
        super().__init__(("127.0.0.1",port),Handler)
        if self.history:
            threading.Thread(target=self.sync,daemon=True).start()

    def server_close(self):
        self.closed.set()
        super().server_close()

    def sync(self):
        while not self.closed.wait(2):
            try:
                self.journal.follow(self.history)
                self.issue=None
            except Exception:
                self.issue="历史源暂不可用或记录冲突，保留上次同步的数据。"

    def forward(self,command):
        with self.forward_lock:
            if command["id"] in self.forwarded:
                return
            self.forwarded.add(command["id"])
        try:
            if self.listener:
                self.listener(command)
            elif self.controller:
                with (self.home/"control-service.log").open("ab") as out:
                    subprocess.Popen([sys.executable,"-B",str(self.controller),str(self.home),"consume"],
                        cwd=self.home,stdin=subprocess.DEVNULL,stdout=out,stderr=out,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),close_fds=True)
        except OSError:
            self.issue="控制器无法唤醒，命令未确认。请检查本机日志。"

    def snapshot(self,after=0,limit=-1):
        with self.journal.connect() as db:
            payload=view(db,after=after,limit=limit)
            if self.life:
                payload["control"]=self.life.status(db)
            payload["issue"]=self.issue
            return payload


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,status,payload,ctype="application/json"):
        if not isinstance(payload,bytes):
            payload=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",ctype+"; charset=utf-8")
        self.send_header("Content-Length",str(len(payload)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        with contextlib.suppress(ConnectionError):
            self.wfile.write(payload)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def dispatch(self,post):
        host=self.headers.get("Host")
        api=self.server
        if host not in (f"127.0.0.1:{api.server_port}", f"localhost:{api.server_port}"):
            return self.send(403,{})
        origin=self.headers.get("Origin")
        if origin is not None and origin!="http://"+host:
            return self.send(403,{})
        req=urlsplit(self.path)
        if not post and req.path=="/":
            return self.send(200,html(api.snapshot(),live=True,token=api.token).encode(),"text/html")
        if req.path=="/favicon.ico":
            return self.send(204,b"")
        if not hmac.compare_digest(self.headers.get("X-RSI-Token",""),api.token):
            return self.send(403,{})
        path=req.path.split("/")[1:]
        if path[:2]!=["api","runs"] or len(path)>4:
            return self.send(404,{})
        campaign=self.campaign()
        if len(path)==2 and not post:
            return self.send(200,dict(runs=[campaign]))
        if len(path)<3 or path[2] not in ("current",campaign):
            return self.send(404,{})
        key=path[3] if len(path)>3 else ""
        query=parse_qs(req.query)
        try:
            if not post:
                if key=="snapshot":
                    return self.send(200,api.snapshot())
                if key=="events":
                    return self.send(200,api.snapshot(int(query.get("after",[0])[0]),512))
                if key=="commands" and api.life:
                    rc=api.life.receipt(query["id"][0])
                    return self.send(200 if rc else 404,rc or {})
                if key=="exports":
                    path=api.exports.get(query["id"][0])
                    if not path:
                        return self.send(404,{})
                    return self.send(200,path.read_bytes(),"text/html")
                if key in ("rounds","evolution"):
                    records=api.snapshot()["rows"]
                    if key=="rounds":
                        records=[x for x in records if str(x.get("round_id"))==query["id"][0]]
                    else:
                        records=[x for x in records if x["type"].startswith(("evolution_","policy_","strategy_"))]
                    return self.send(200,records)
            else:
                if self.headers.get_content_type()!="application/json":
                    return self.send(415,{})
                n=int(self.headers.get("Content-Length",0))
                if not 0<n<=4096:
                    return self.send(413,{})
                body=json.loads(self.rfile.read(n))
                if not isinstance(body,dict):
                    raise ValueError("expected object")
                if key=="commands" and api.life:
                    if set(body)!={"command_id","action","revision","generation"}:
                        raise ValueError("unexpected command keys")
                    rc=api.life.request(**body)
                    if rc["status"]=="pending" or rc["action"]=="stop":
                        api.forward(rc)
                    return self.send(202,rc)
                if key=="exports":
                    export_id=uuid.uuid4().hex
                    path=api.home/"exports"/(export_id+".html")
                    doc=report(api.journal,path)
                    api.exports[export_id]=path
                    return self.send(201,dict(id=export_id,through=doc["through"],sha256=doc["sha256"]))
            self.send(404,{})
        except Blocked:
            self.send(409,{"error":"命令状态冲突，请刷新并核对上次回执。"})
        except (TypeError,ValueError,KeyError):
            self.send(400,{"error":"请求无效或游标已过期。"})
        except OSError:
            self.send(503,{"error":"本机存储暂不可用。"})

    def campaign(self):
        with self.server.journal.connect() as db:
            row=db.execute("select campaign from events limit 1").fetchone()
        key=row[0] if row else self.server.life.campaign if self.server.life else "current"
        return key if re.fullmatch("[a-zA-Z0-9_.-]+",key) else "current"
