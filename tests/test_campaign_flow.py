"""A synthetic non-GLM engine exercises the same board, roles and state commit."""
from pathlib import Path
import tempfile
import unittest

from hybridrsi.agents.roles import propose_pair
from hybridrsi.controller.campaign import CampaignLoop
from hybridrsi.controller.lifecycle import Lifecycle
from hybridrsi.history.replay import replay
from hybridrsi.store import atomic, get, Blocked


class ToyEngine(CampaignLoop):
    def __init__(self,home):
        self.home=home
        self.stage_file=home/"state.json"
        self.log=home/"history.jsonl"
        self.state=get(self.stage_file,dict(round=0,profile={},seen=[],rejections=0,
            best=dict(pins={".":"base"}),stage="ready"))
        self.config=dict(project="toy",campaign="tiny")
        self.lifecycle=Lifecycle(home,"tiny",initial="running")

    def create_proposal(self,n,d):
        def role(home,folder,kind,payload):
            common=dict(file="loop",parent=payload["parent"])
            if kind=="outer":
                return dict(common,why="fewer iterations")
            return dict(common,old="old",new="new",explanation="replace algorithm")
        observation=dict(parent="base")
        outer,inner,key=propose_pair(role,self.home,d,observation,{"loop":{"content":"old","sha":"locked"}},
                                    lambda txt,p:None,self.guard)
        obj=dict(outer=outer,patch=inner,identity=key)
        atomic(d/"candidate.json",obj)
        return obj

    def materialize(self,n,proposal,d):
        return dict(pins={".":"better"})

    def compare(self,n,staged,d):
        return dict(promote=True,gain=.12,group="toy",anchor={"tpot_ms":10},candidate_ms=9)

    @property
    def bridge(self):
        return self

    def workspace(self,**query):
        return dict(profile="toy")


class TestRound(unittest.TestCase):
    def test_commit_and_recover(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=ToyEngine(Path(tmp))
            c.step()
            restored=ToyEngine(Path(tmp))
            self.assertEqual(restored.state["round"],1)
            self.assertEqual(restored.state["best"]["pins"]["."],"better")
            self.assertTrue(replay(c.lifecycle.journal)["rounds"]["00001"]["promoted"])

    def test_wrong_parent_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=ToyEngine(Path(tmp))
            folder=c.home/"rounds"/"00001"
            folder.mkdir(parents=True)
            p=c.create_proposal(1,folder)
            p["patch"]["old"]="wrong"
            atomic(folder/"candidate.json",p)
            with self.assertRaises(Blocked):
                c.step()
            self.assertEqual(c.state["round"],0)
