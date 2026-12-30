import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from hybridrsi.evaluation.paired import digest, verify_pairs, decide
from hybridrsi.scheduler.segments import Series, choose_group, group_or_parts, observe
from hybridrsi.store import atomic, get


class Provider:
    cfg={}
    prefix="test-"
    lifecycle=None
    ready=True
    cas=True
    rev=2

    def __init__(self,home):
        self.home=home
        self.submitted=[]
        self.receipts={}
        self.withdrawals=[]

    def admissible(self,label,minutes,only):
        return self.ready

    def ensure(self,label,minutes,argv,keep=0,only=None):
        key=self.prefix+label
        rid="job-"+label
        if rid not in self.receipts:
            self.submitted.append((label,minutes,only))
            self.receipts[rid]=dict(id=rid,status="done",last_exit_code=0,attempts=1,
                                    assigned_host="worker",task_key=key)
            atomic(self.home/"intents"/(label+".json"),dict(submission=key,reservation=rid))
        return rid

    def follow(self,rid,*,on_wait=None):
        self.ready=False
        if on_wait and on_wait(self.status(rid)):return None
        return self.status(rid)

    def status(self,rid):
        return self.receipts[rid]

    def attempts(self,rid):
        return [dict(host="worker",attempt=1,exit_code=0,ended_at=4)]

    def waiting_revision(self,rid,key):
        return self.rev

    def withdraw_waiting(self,rid,key,attempt,revision,request):
        self.withdrawals.append((rid,key,attempt,revision,request))
        if self.cas:self.receipts[rid].update(status="cancelled",attempts=0)
        return dict(changed=self.cas,**self.receipts[rid])


class Scheduling(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.p=Provider(self.home)

    def group(self):
        return group_or_parts(self.p,"batch",100,["entry"],segment_minutes=35,
                              keep=5,started=lambda rid:None)

    def test_idle_keeps_process(self):
        self.assertEqual(self.group()["status"],"done")
        self.assertEqual(self.p.submitted,[("batch",100,None)])
        self.assertFalse(self.p.withdrawals)

    def test_busy_queues_real_part_and_persists(self):
        self.p.ready=False
        self.assertIsNone(self.group())
        self.p.ready=True
        self.assertIsNone(self.group())
        self.assertEqual(self.p.submitted,[])
        self.assertEqual(choose_group(self.p,"short",20,segment_minutes=20),"whole")
        self.assertNotEqual(choose_group(self.p,"oversize",285,segment_minutes=35),"whole")
        self.p.ready=None
        self.assertEqual(choose_group(self.p,"stale",100,segment_minutes=35),"unknown")

    def test_cas_aborts_only_the_untouched_reservation(self):
        with patch("hybridrsi.scheduler.segments.time.monotonic",side_effect=[0,301,302]):
            self.assertIsNone(self.group())
        self.assertEqual(self.p.withdrawals[0][:4],("job-batch","test-batch",0,2))
        self.assertIsNone(self.group())
        self.assertEqual(len(self.p.withdrawals),1)

    def test_cas_race_or_already_running_keeps_original(self):
        self.p.cas=False
        with patch("hybridrsi.scheduler.segments.time.monotonic",side_effect=[0,301,302]):
            self.assertEqual(self.group()["status"],"done")
        self.p.rev=None
        with patch("hybridrsi.scheduler.segments.time.monotonic",side_effect=[0,301,302]):
            self.assertEqual(self.group()["status"],"done")
        self.assertEqual(len(self.p.withdrawals),1)

    def test_recover_after_cas_before_save(self):
        with patch("hybridrsi.scheduler.segments.time.monotonic",side_effect=[0,301,302]):
            self.group()
        path=self.home/"intents"/"batch.segments.json"
        saved=get(path)
        atomic(path,dict(saved,mode="withdrawing"))
        self.assertIsNone(self.group())
        self.assertEqual(self.p.withdrawals[0],self.p.withdrawals[1])
        self.assertEqual(len(self.p.submitted),1)

    def series(self):
        return Series(self.p,"review",self.home/"series","run-1")

    def run_part(self,s,name,env=1,host="worker"):
        def replay(j):
            return dict(environment=dict(host=host,complete=True,image=env),group=name,verified=True,
                        rows=[dict(lease=j["id"]+":1",host=host,verified=True,dataset="data",role=role,
                                   sequence=1 if role=="native" else 2,arm=name+role,fingerprint=role,ttft_ms=10,tpot_ms=ms)
                              for role,ms in [("native",20),("candidate",9)]])
        return s.run(name,35,[name],keep=5,started=lambda _:None,replay=replay)["rows"]

    def test_host_affinity_environment_and_recovery(self):
        s=self.series()
        self.run_part(s,"a")
        s=self.series()
        self.run_part(s,"a")
        self.run_part(s,"b")
        self.assertEqual([x[2] for x in self.p.submitted],[None,"worker"])
        with self.assertRaises(ValueError):self.run_part(s,"c",env=2)
        with self.assertRaises(ValueError):self.run_part(s,"d",host="other")
        with self.assertRaises(ValueError):self.run_part(self.series(),"a",env=3)

    def test_final_still_needs_three_independent_pairs(self):
        s=self.series()
        pairs=[self.run_part(s,str(i)) for i in range(3)]
        with self.assertRaises(ValueError):decide(pairs,pairs[0][0],0,final=True)
        self.assertTrue(decide(pairs,pairs[0][0],0,final=True,parts=s.groups)["reached"])
        with self.assertRaises(ValueError):decide(pairs[:2],pairs[0][0],0,final=True,parts=s.groups[:2])
        pairs[2][1]["tpot_ms"]=2
        with self.assertRaises(ValueError):verify_pairs(sum(pairs,[]),s.groups)


    def test_runtime_evidence_is_distinct_from_a_policy_verdict(self):
        from types import SimpleNamespace
        from hybridrsi.history.events import Journal
        from hybridrsi.history.replay import replay
        journal=Journal(self.home)
        self.p.lifecycle=SimpleNamespace(journal=journal,campaign="fixture")
        self.p.reservation_timing=lambda rid:dict(queue_seconds=17,wall_seconds=40,charged_seconds=22)
        job=dict(id="fixture",status="done",attempts=1)
        for _ in range(2):
            observe(self.p,job,"batch","whole",45)
        report=replay(journal)
        self.assertEqual(report["events"],1)
        self.assertNotIn("promote",report["evolution"]["adaptive-same-host-validation-v1"])
