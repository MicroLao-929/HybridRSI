"""No pool service or device is used. Only the disposable test worker exits."""
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from hybridrsi.controller.lifecycle import Lifecycle
from hybridrsi.controller.runtime import Runtime, Pulse, budget_due
from hybridrsi.controller.watchdog import supervise
from hybridrsi.scheduler.dispatch import Dispatch
from hybridrsi.store import Blocked, atomic, get


class Demo(Dispatch):
    def __init__(self,home):
        self.home=Path(home)
        self.cfg={}
        self.prefix="demo-"
        self.jobs=[dict(id="known",task_key="demo-check",status="running",attempts=1)]
    def validate_command(self,cmd):
        assert cmd==["run"]
    def submit(self,*args):
        raise AssertionError("would dispatch twice")
    def snapshot(self):
        return dict(remaining=5000,jobs=self.jobs,attempts=[])


class Recovery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.runtime=Runtime(self.home)
        self.life=Lifecycle(self.home,"demo",initial="running")
        self.pool=Demo(self.home)

    def request(self,name):
        old=self.life.status()
        return self.life.request(name,command_id="cmd"+name,revision=old["revision"],generation=old["generation"])

    def test_intervals(self):
        job=self.pool.jobs[0]
        self.assertEqual(self.pool.interval(dict(job,status="queued")),("queue",60))
        self.assertEqual(self.pool.interval(job),("prepare",15))
        self.pool.progress=type("Meter",(),{"active":lambda _,j:True})()
        self.assertEqual(self.pool.interval(job),("measure",5))
        self.pool.cfg["measure_interval"]=0
        with self.assertRaises(ValueError):self.pool.interval(job)

    def test_unchanged_budget_and_periodic_live_export(self):
        a=dict(budget=1000,finished_seconds=8,used_seconds=8,updated_at=0,jobs=[],attempts=[])
        self.assertFalse(budget_due(a,dict(a,updated_at=600),60))
        self.assertFalse(budget_due(a,dict(a,updated_at=30,used_seconds=38),60))
        self.assertTrue(budget_due(a,dict(a,updated_at=60,used_seconds=68),60))
        self.assertTrue(budget_due(a,dict(a,updated_at=1,jobs=[{"status":"done"}]),60))

    def test_checkpoint_beats_locked_json(self):
        atomic(self.home/"state.json",{"round":1})
        self.assertEqual(self.runtime.load("state")["round"],1)
        with patch("hybridrsi.controller.runtime.atomic",side_effect=PermissionError("busy")),self.assertWarns(RuntimeWarning):
            self.runtime.commit(state={"round":2},status={"round":2})
        self.assertEqual(get(self.home/"state.json")["round"],1)
        self.assertEqual(Runtime(self.home).load("state")["round"],2)
        self.runtime.flush("state")
        self.assertEqual(get(self.home/"state.json")["round"],2)
        with self.runtime.journal.connect(write=True) as db:
            db.execute("update runtime_snapshots set body='{}' where name='state'")
        with self.assertRaises(Blocked):self.runtime.load("state")

    def test_notify_does_not_wait_for_queue_timer(self):
        with Pulse(self.runtime,self.life,{"heartbeat_interval":.05}) as pulse:
            result=threading.Event()
            def waiting():
                pulse.wait(60)
                result.set()
            waiter=threading.Thread(target=waiting,daemon=True)
            waiter.start()
            end=time.monotonic()+3
            while time.monotonic()<end:
                with self.life.journal.connect() as db:
                    row=db.execute("select version from runtime_snapshots where name='heartbeat'").fetchone()
                if row and row[0]>=2:break
                time.sleep(.02)
            self.assertGreaterEqual(row[0],2)
            self.assertIsNone(self.runtime.load("budget"))
            self.request("pause")
            self.assertTrue(result.wait(1.5))
            waiter.join()

    def test_receipts_recover_before_and_after_completion(self):
        p=self.home/"intents/check.json"
        atomic(p,dict(request=dict(key="demo-check",argv=["run"],minutes=10),submission="demo-check"))
        self.assertEqual(self.pool.verify_recovery(self.pool.snapshot()),"known")
        self.assertEqual(get(p)["reservation"],"known")
        self.assertEqual(self.pool.ensure("check",10,["run"]),"known")
        self.pool.jobs[0].update(status="done",last_exit_code=0)
        self.assertIsNone(self.pool.verify_recovery(self.pool.snapshot()))
        self.assertEqual(self.pool.follow(self.pool.ensure("check",10,["run"]))["status"],"done")
        self.pool.jobs.clear()
        with self.assertRaises(Blocked):self.pool.verify_recovery(self.pool.snapshot())

    def test_ambiguous_and_foreign_receipts_fail_closed(self):
        with self.assertRaises(Blocked):self.pool.verify_recovery(self.pool.snapshot())
        self.pool.jobs.append(dict(self.pool.jobs[0],id="second"))
        with self.assertRaises(Blocked):self.pool.verify_recovery(self.pool.snapshot())

    def test_subprocess_exit_and_reattach(self):
        script=Path(__file__).resolve()
        rc=supervise(self.life,[sys.executable,"-B","-c",f"""
import sys,os
sys.path.insert(0,{str(script.parents[1])!r})
from pathlib import Path
from hybridrsi.controller.lifecycle import Lifecycle
from hybridrsi.controller.runtime import Runtime
from hybridrsi.store import exclusive,atomic
from hybridrsi.scheduler.dispatch import Dispatch
p=Path.cwd()
with exclusive(p/"control.lock"):
    if not (p/"launched").exists():
        atomic(p/"intents/check.json",dict(request=dict(key="demo-check",argv=["run"],minutes=10),submission="demo-check"))
        (p/"launched").write_text("once")
        os._exit(19)
    d=Dispatch()
    d.home=p
    d.prefix="demo-"
    assert d.verify_recovery(dict(jobs=[dict(id="saved",task_key="demo-check",status="queued")],attempts=[]))=="saved"
    Runtime(p).commit(state=dict(reattached=True))
    Lifecycle(p,"demo").finish("reached")
"""],dict(restart_backoff=.01))
        self.assertEqual(rc,0)
        self.assertTrue(self.runtime.load("state")["reattached"])
        self.assertEqual(get(self.home/"intents/check.json")["reservation"],"saved")
        self.assertEqual(self.runtime.load("watchdog")["restarts"],1)

    def test_pause_and_stop_dont_restart(self):
        for name in ["pause","stop"]:
            self.request(name)
            self.life.acknowledge()
            self.assertEqual(supervise(self.life,["no-such-controller"],{}),0)

    def test_persistent_fault_has_a_limit(self):
        rc=supervise(self.life,[sys.executable,"-B","-c","import os; os._exit(11)"],
                     dict(restart_backoff=.01,restart_limit=1))
        self.assertEqual(rc,1)
        self.assertEqual(self.life.status()["stage"],"blocked")
