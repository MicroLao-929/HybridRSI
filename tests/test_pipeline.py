import tempfile
import unittest
import time
from pathlib import Path
from types import SimpleNamespace
from hybridrsi.store import atomic, get, Blocked
from hybridrsi.scheduler.dispatch import Dispatch
from hybridrsi.scheduler.pipeline import available, should_expand, prefetch
from hybridrsi.workspace.changes import identity


class Pool(Dispatch):
    def __init__(self,folder):
        self.home=folder
        self.prefix="case-"
        self.cfg={"elastic_screens":True}
        self.jobs=[]
    def validate_command(self,argv):pass
    def snapshot(self):return dict(remaining=12000,jobs=self.jobs,attempts=[])
    def submit(self,request,key):
        rid="r"+str(len(self.jobs))
        self.jobs.append(dict(id=rid,task_key=key,assigned_host=rid,status="running"))
        return rid


class Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.pool=Pool(self.home)
        self.one=dict(group="b"*64,side=1)
        self.two=dict(group="b"*64,side=2,primary="r0",host="r0")

    def ensure(self,side,request):
        return self.pool.ensure(f"batch-e00006-c{side}-screen",21,["bash","check"],keep=900,lane=request)

    def test_secondary_needs_running_primary_and_exclusion(self):
        self.ensure(1,self.one)
        self.pool.jobs[0]["status"]="queued"
        with self.assertRaises(Blocked):self.ensure(2,self.two)
        self.pool.jobs[0]["status"]="running"
        with self.assertRaises(Blocked):self.ensure(2,dict(self.two,host="elsewhere"))
        with self.assertRaises(Blocked):self.ensure(2,dict(self.two,group="c"*64))
        self.assertEqual(self.ensure(2,self.two),"r1")
        self.assertEqual(self.ensure(2,self.two),"r1")
        meta=get(self.home/"intents/batch-e00006-c2-screen.json")
        self.assertEqual(meta["request"]["exclude"],"r0")
        self.assertEqual(self.pool.verify_recovery(self.pool.snapshot()),"r0")
        self.pool.jobs[0]["status"]="done"
        self.assertEqual(self.pool.verify_recovery(self.pool.snapshot()),"r1")
        self.pool.jobs[0]["status"]="running"
        with self.assertRaises(Blocked):self.pool.ensure("ordinary",1,["bash","test"])
        meta["request"]["lane"]["group"]="z"*64
        atomic(self.home/"intents/batch-e00006-c2-screen.json",meta)
        with self.assertRaises(Blocked):self.pool.verify_recovery(self.pool.snapshot())

    def test_dynamic_completion_forecast(self):
        self.assertTrue(should_expand(1300,1200,60,300,7000,900))
        self.assertFalse(should_expand(280,1200,60,300,7000,900))
        self.assertFalse(should_expand(1300,1200,60,300,2500,900))
        self.assertFalse(should_expand(1300,1200,float("nan"),300,7000,900))

    def test_background_proposals_are_bound_to_parent(self):
        c=SimpleNamespace(home=self.home,state=dict(best=dict(pins={".":"a"}),seen=[]),
                          lifecycle=object(),config=dict(lookahead=True),guard=lambda:None,
                          emit=lambda *args:None)
        def create(n,d):
            patch=dict(parent="a",schema_version=2,edits=[dict(file="source",action="edit",
                       before_sha="old",new=str(n),old="x")],why="plan")
            return dict(patch=patch,identity=identity(patch))
        c.create_proposal=create
        prefetch(c,6,[],lambda c,p:None)
        c._producer.join(10)
        self.assertEqual(len(available(c)),3)
        self.assertEqual(c.state["seen"],[])
        c.state["best"]["pins"]["."]="b"
        self.assertEqual(available(c),[])
