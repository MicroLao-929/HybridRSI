"""Host-only tests. No model, GitHub, SSH, NPU provider or agent login required."""
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from hybridrsi.checkpoint.manifest import inspect_manifest,seal
from hybridrsi.controller.lifecycle import Lifecycle,Hold
from hybridrsi.evaluation.paired import digest,PairedDecision
from hybridrsi.evolution.registry import Evolution
from hybridrsi.history.events import Journal
from hybridrsi.history.progress import report as complete, summarize
from hybridrsi.dashboard.report import report
from hybridrsi.dashboard.server import LocalDashboard
from hybridrsi.onboarding.selection import plan,execute
from hybridrsi.scheduler.dispatch import Dispatch
from hybridrsi.store import Blocked,atomic


class Sim(Dispatch):
    def __init__(self,path):
        self.home=path
        self.cfg={}
        self.prefix="test-"
        self.jobs=[]
        self.charges=[]
        self.cancelled=[]

    def validate_command(self,args):
        if not args:
            raise ValueError()

    def snapshot(self):
        return dict(jobs=self.jobs,attempts=self.charges,remaining=99999)

    def submit(self,req,key):
        job=dict(id="job"+str(len(self.jobs)),task_key=key,status="queued")
        self.jobs.append(job)
        return job["id"]

    def cancel(self,rid):
        self.cancelled.append(rid)


class Portable(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.j=Journal(self.home)

    def event(self,k,data,key):
        return self.j.append(k,data,campaign="tiny",identity=key)

    def rows(self):
        with self.j.connect() as db:
            return list(Journal.records(db))

    def test_import_repeated_and_tail_recovery(self):
        self.event("snapshot",dict(stage="paused"),"s")
        self.assertEqual(self.event("snapshot",dict(stage="paused"),"s"),0)
        with self.assertRaises(ValueError):
            self.event("snapshot",dict(stage="running"),"s")
        path=self.home/"in.jsonl"
        self.j.dump(path)
        j2=Journal(self.home/"other")
        chunk=path.read_bytes()
        path.write_bytes(chunk[:-4])
        self.assertEqual(j2.follow(path),0)
        path.write_bytes(chunk)
        self.assertEqual(j2.follow(path),1)
        self.assertEqual(j2.follow(path),0)
        self.assertEqual(j2.ingest(self.rows()),0)
        path.write_bytes(chunk+b"x\n")
        with self.assertRaises(ValueError):
            j2.follow(path)

    def test_roll_back_import_on_conflict(self):
        self.event("snapshot",dict(stage="paused"),"first")
        x=self.rows()[0]
        with self.assertRaises(ValueError):
            self.j.ingest([dict(x,event_id="second"),dict(x,data={})])
        self.assertEqual(len(self.rows()),1)

    def test_paired_reject_mixed_and_calibration(self):
        anchor=dict(role="native",verified=True,host="one",dataset="tiny",ttft_ms=1.0)
        a=dict(anchor,role="incumbent",arm="A",lease="lease",fingerprint="a",tpot_ms=20)
        b=dict(a,role="candidate",arm="B",fingerprint="b",tpot_ms=18)
        dec=PairedDecision()
        self.assertFalse(dec.screen(a,b)["promote"])
        with self.assertRaises(ValueError):
            dec.screen(a,dict(b,lease="other"))
        pairs=[(dict(a,arm="a"+str(i)),dict(b,arm="b"+str(i))) for i in range(3)]
        self.assertTrue(dec.promote(pairs,anchor,.02)["promote"])
        self.assertFalse(dec.promote(pairs,anchor,.12)["promote"])
        with self.assertRaises(ValueError):
            dec.promote(pairs[:2],anchor,0)

    def command(self,c,action,cmd):
        r=c.status()
        return c.request(action,command_id=cmd,revision=r["revision"],generation=r["generation"])

    def test_pause_and_immediate(self):
        pool=Sim(self.home)
        c=pool.lifecycle=Lifecycle(self.home,"tiny",initial="running")
        rid=pool.ensure("one",1,["test"])
        pool.jobs[0]["status"]="running"
        self.command(c,"pause","p")
        pool.reconcile()
        self.assertEqual(pool.cancelled,[])
        self.assertEqual(c.status()["stage"],"pausing")
        self.command(c,"interrupt","fast")
        pool.reconcile()
        self.assertEqual(pool.cancelled,[rid])
        pool.jobs[0]["status"]="cancelled"
        pool.charges.append(dict(ended_at=None))
        pool.reconcile()
        self.assertEqual(c.status()["stage"],"interrupting")
        pool.charges[0]["ended_at"]=1
        pool.reconcile()
        self.assertEqual(c.status()["stage"],"paused")
        self.assertEqual(c.receipt("p")["status"],"superseded")
        self.command(c,"stop","terminal")
        with self.assertRaises(Blocked):
            self.command(c,"resume","no")

    def test_graceful_drain(self):
        pool=Sim(self.home)
        c=pool.lifecycle=Lifecycle(self.home,"tiny",initial="running")
        pool.ensure("one",1,["test"])
        pool.jobs[0]["status"]="running"
        self.command(c,"pause","p")
        pool.reconcile()
        pool.jobs[0]["status"]="done"
        pool.reconcile()
        self.assertEqual(c.status()["stage"],"paused")
        with self.assertRaises(Hold):
            pool.ensure("second",1,["test"])
        self.assertEqual(len(pool.jobs),1)

    def test_cancelled_new_generation_after_explicit_resume(self):
        pool=Sim(self.home)
        c=pool.lifecycle=Lifecycle(self.home,"tiny",initial="running")
        a=pool.ensure("one",1,["test"])
        self.command(c,"pause","p")
        pool.reconcile()
        self.assertEqual(pool.cancelled,[a])
        pool.jobs[0]["status"]="cancelled"
        pool.reconcile()
        with self.assertRaises(Hold):
            pool.ensure("one",1,["test"])
        self.assertEqual(len(pool.jobs),1)
        r=c.status()
        first=self.command(c,"resume","R")
        self.assertEqual(c.request("resume",command_id="R",revision=r["revision"],generation=r["generation"]),first)
        with self.assertRaises(Blocked):
            self.command(c,"resume","s")
        c.acknowledge(resume_checked=True)
        pool.allow_replacement=True
        b=pool.ensure("one",1,["test"])
        self.assertNotEqual(a,b)
        self.assertEqual(b,pool.ensure("one",1,["test"]))
        self.assertEqual([j["task_key"] for j in pool.jobs],["test-one","test-one-g02"])
        pool.jobs.pop()
        with self.assertRaises(Blocked):
            pool.ensure("one",1,["test"])

    def test_progress_dedup_and_retry(self):
        scope=dict(generation="g",experiment_id="A",submission_id="j",stage="test",round=1,lease="L",attempt=1)
        row=dict(phase="measure",arm=2,slot=1,total=7,success=True)
        self.assertEqual(complete(self.j,"tiny",scope,row),1)
        self.assertEqual(complete(self.j,"tiny",scope,row),0)
        complete(self.j,"tiny",scope,dict(row,phase="warmup"))
        complete(self.j,"tiny",scope,dict(row,slot=2,success=False))
        complete(self.j,"tiny",dict(scope,attempt=2),row)
        groups=summarize(self.rows())
        self.assertEqual([(g["completed"],g["failed"]) for g in groups],[(1,1),(1,0)])

    def test_evolution_shadow_activation_rollback(self):
        base=dict(version="before",origin="parent",budget=42,holdout="tests",missed=0,missing=0,
                  unauthorized=0,quality_failures=0,spent=12,shadow_jobs=0,switch_seconds=[3,4,3])
        new=dict(base,version="after",switch_seconds=[1,2,1])
        e=Evolution(self.j,"tiny")
        k,d=e.evaluate("policy",base,new,"switch_seconds",hypothesis="reuse",scope="switch_trial")
        self.assertTrue(d["promote"])
        with self.assertRaises(Blocked):
            e.activate(k,active="before",expected_round=3)
        self.event("round_boundary",dict(round=3,active=False),"3-end")
        self.assertEqual(e.activate(k,active="before",expected_round=3),"after")
        self.assertEqual(e.activate(k,active="after",expected_round=3,rollback=True),"before")
        self.event("round_started",dict(round=4,active=True),"4-start")
        with self.assertRaises(Blocked):
            e.activate(k,active="before",expected_round=3)

    def test_checkpoint_and_unknown_model(self):
        v1=dict(pins={".":"a"*40},assets={})
        self.assertEqual(inspect_manifest(dict(v1,checksum=digest(v1)))["schema_version"],1)
        doc=dict(v1,pins={".":"a"*40,"tools/resource":"b"*40},tool_repos=["tools/resource"])
        v2=seal(self.home/"new",doc)
        self.assertEqual(inspect_manifest(v2)["schema_version"],2)
        with self.assertRaises(ValueError):
            seal(self.home/"new",dict(doc,origin="other"))
        with self.assertRaises(ValueError):
            inspect_manifest(dict(v2,tool_repos=[]))
        spec=dict(schema_version=1,model="unseen",backend="cpu")
        catalog=[dict(id="x",features=dict(model="other",backend="other"),pins=v1["pins"])]
        self.assertFalse(plan(spec,catalog)["selected"]["binary_reuse"])
        class Fake:
            def perform(self,phase,spec,flow,previous,k,index):
                return dict(ok=True,identity=k,target=spec["backend"],phase=phase)
            def verify(self,phase,result,previous):
                return phase==result["phase"]
        self.assertIn("handoff",execute(self.home,spec,catalog,Fake()))

    def test_complete_export(self):
        self.event("custom",dict(secret="never_disclose",host="192.0.2.22",source_code="hide_me",
                   explanation="</script><script>bad()</script>",file="/tmp/private.txt"),"a")
        self.event("another",dict(actual_change="api_key=not-shared"),"b")
        path=self.home/"report.html"
        doc=report(self.j,path)
        self.assertEqual(doc["events"],2)
        html=path.read_text(encoding="utf8")
        for term in ["never_disclose","192.0.2.22","not-shared","hide_me","/tmp/private","X-RSI-Token","fetch(","<script>bad("]:
            self.assertNotIn(term,html)
        self.assertIn("RSI 自身演进",html)
        self.assertIn("connect-src 'none'",html)

    def test_http_controller(self):
        atomic(self.home/"configuration.json",dict(campaign="tiny"))
        atomic(self.home/"state.json",dict(stage="running"))
        notices=[]
        with LocalDashboard(self.home,notify=notices.append) as api:
            loop=threading.Thread(target=api.serve_forever,daemon=True)
            loop.start()
            try:
                base=f"http://127.0.0.1:{api.server_port}/api/runs/tiny/"
                def call(url,body=None,**headers):
                    data=json.dumps(body).encode() if body is not None else None
                    h={"Content-Type":"application/json","X-RSI-Token":api.token,**headers}
                    req=urllib.request.Request(base+url,data=data,headers=h)
                    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with opener.open(req,timeout=3) as r:
                        return json.load(r)
                c=call("snapshot")["control"]
                cmd=dict(action="pause",command_id="once",revision=c["revision"],generation=c["generation"])
                for headers in [{"Host":"wrong.invalid"},{"X-RSI-Token":"bad"},{"Origin":"http://wrong.invalid"}]:
                    with self.assertRaises(urllib.error.HTTPError) as e:
                        call("commands",cmd,**headers)
                    self.assertEqual(e.exception.code,403)
                self.assertEqual(call("commands",cmd),call("commands",cmd))
                self.assertEqual(len(notices),1)
                with self.assertRaises(urllib.error.HTTPError):
                    call("commands",dict(cmd,command_id="again"))
                api.life.acknowledge()
                self.assertEqual(call("commands?id=once")["status"],"done")
                self.assertEqual(call("events?after=1")["cursor"],3)
                self.assertEqual(call("exports",{})["through"],3)
            finally:
                api.shutdown()
