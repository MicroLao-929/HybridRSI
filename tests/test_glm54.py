import json
from pathlib import Path
import tempfile
import unittest

from hybridrsi.glm54 import Epoch, decide, noise_bound, strategy_trial, native_identity
from hybridrsi.glm54_policy_host import shadow
from hybridrsi import glm54_policy


def row(i,role,tpot,first=100):
    return dict(fingerprint=role,role=role,arm=str(i),lease="l",host="host",dataset="fixed",
                tpot_ms=tpot,ttft_ms=first,verified=True)


def pairs(left="incumbent",right="candidate",y=9,first=100):
    return [(row(i*2,left,20),row(i*2+1,right,y,first)) for i in range(3)]


class TestGLM54(unittest.TestCase):
    def test_goal_is_not_promotion(self):
        n=row(7,"native",20)
        self.assertTrue(decide(pairs(y=16),n,.01)["promote"])
        self.assertFalse(decide(pairs(y=16),n,.01)["reached"])
        self.assertTrue(decide(pairs("native",y=10,first=110),n,0,True)["reached"])
        self.assertFalse(decide(pairs("native",y=10.001),n,0,True)["reached"])
        self.assertFalse(decide(pairs("native",first=111),n,0,True)["reached"])
        self.assertFalse(decide(pairs(y=19.9),n,.01)["promote"])
        self.assertEqual(noise_bound(pairs(right="incumbent",y=20)),0)

    def test_reject_partial_or_wrong_identity(self):
        anchor=row(7,"native",20)
        for field,value in (("host","other"),("lease","t"),("arm","0"),("verified",False),
                            ("dataset","other"),("fingerprint","other"),("tpot_ms",float("nan"))):
            group=pairs()
            group[-1][1][field]=value
            with self.assertRaises(ValueError): decide(group,anchor,0)
        with self.assertRaises(ValueError):decide(pairs()[:2],anchor,0)

    def test_policy_upgrade_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            s0=Path(glm54_policy.__file__)
            s1=Path(tmp)/"new.py"
            seq=[dict(compatible=True,same_graph=True),dict(compatible=True,same_graph=False),
                 dict(compatible=False,same_graph=True)]
            s1.write_text('def propose(o):\n    return ("keep" if o["same_graph"] else "rebuild") if o["compatible"] else "cold"')
            previous=shadow(s0,seq)
            next_=shadow(s1,seq)
            self.assertEqual(next_["actions"],["keep","rebuild","cold"])
            self.assertNotEqual(next_["sha"],previous["sha"])
            self.assertEqual(shadow(s0,seq),previous)
            for text in ('import os', 'def propose(o): return "keep"', 'def propose(o): return o.__class__'):
                s1.write_text(text)
                with self.assertRaises(Exception):shadow(s1,seq)

    def test_board_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            e=Epoch(tmp,1)
            proposal=dict(parent="a",why="test")
            try:
                with self.assertRaises(ValueError): e.dispatch("b",proposal,{})
                self.assertEqual(e.dispatch("a",proposal,{})["op"],"try")
                e.finish("a",dict(promote=False))
                self.assertEqual(e.board.state["rejected"],1)
            finally:e.board.closed.set()

    def test_no_side_effects_in_shadow(self):
        baseline=dict(version="x",budget=60,origin=1,holdout=2,quality_failures=0,
                      missing=0,missed=0,unauthorized=0,spent=40,shadow_jobs=0,switch_seconds=[9]*3)
        trial=dict(baseline,version="y",switch_seconds=[3]*3)
        self.assertTrue(strategy_trial(baseline,trial,"switch_seconds")["promote"])
        for k in ["budget","quality_failures","shadow_jobs","spent","holdout","unauthorized"]:
            with self.assertRaises(ValueError):strategy_trial(baseline,dict(trial,**{k:61}),"switch_seconds")
