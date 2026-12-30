import unittest
from hybridrsi.evaluation.adaptive import *


def row(index, value=20, **kwargs):
    role="candidate" if index%4 in (1,2) else "incumbent"
    return dict(dict(arm_id=str(index),measurement_id=f"receipt-{index}",role=role,
                     host="demo",lease="job:1",dataset="1k",mode="resident",contract_id="v1",
                     plan="base",build=dict(manifest="mock"),verified=True,
                     tpot_ms=value,ttft_ms=200,fingerprint=role),**kwargs)


def pairs(*values):
    rows=[]
    for j,value in enumerate(values):
        a,b=(20,value) if j%2==0 else (value,20)
        rows.extend([row(j*2,a),row(j*2+1,b)])
    return rows


class Adaptive(unittest.TestCase):
    def test_threshold(self):
        for values,normal,bottleneck in [
            ([19.902],"deferred","deferred"),([19.9],"deferred","repeat"),
            ([19.8],"repeat","repeat"),([20],"rejected","rejected"),
            ([19.76,19.82],"pass","pass"),([19,19.8],"pass","pass"),
            ([19.4,20.1],"third","third"),([19.4,20.1,19.84],"pass","pass"),
            ([19.4,20.1,19.94],"deferred","pass"),
            ([19.4,20.1,20],"deferred","deferred"),
            ([19.78,19.98],"deferred","pass")]:
            for misses,expected in [(0,normal),(5,bottleneck)]:
                self.assertEqual(judge(pairs(*values),policy(misses))["action"],expected)
        self.assertEqual([workload(n) for n in (1,2,3)],[50,84,118])
        self.assertEqual([workload(n,False) for n in (1,2,3)],[66,132,198])

    def test_weighted_and_sealed(self):
        data=pairs(19,29.9)
        data[3]["tpot_ms"]=30
        self.assertAlmostEqual(judge(data,policy(0))["gain"],1-48.9/50)
        for key,val in [("lease","other"),("host","other"),("mode","cold"),
                        ("arm_id","0"),("measurement_id","receipt-0"),("verified",False),
                        ("role","incumbent"),("fingerprint","changed"),("plan","changed")]:
            with self.assertRaises(ValueError):
                judge([*data[:2],dict(data[2],**{key:val}),data[3]],policy(0))
        with self.assertRaises(ValueError):judge(pairs(19.98,18),policy(0))
        with self.assertRaises(ValueError):judge(pairs(19,19,19),policy(0))

    def test_phase_and_restart(self):
        self.assertEqual([policy(i)["max_candidates"] for i in range(6)],[3,3,3,2,1,3])
        rows=[dict(parent="p",decision_id=str(i),eligible=True,threshold_bp=100) for i in range(5)]
        prev=progression({},rows[:4])
        self.assertEqual(progression(prev,[dict(rows[4],eligible=False)]),prev)
        next_=progression(prev,rows)
        self.assertEqual(next_["misses"],5)
        self.assertEqual(progression(next_,rows),next_)
        self.assertIsNotNone(next_["revisit"])
        won=progression(next_,[dict(rows[0],decision_id="new",promote=True,threshold_bp=50)])
        self.assertEqual(won["misses"],0)
        self.assertIsNone(won["revisit"])
        with self.assertRaises(ValueError):progression(next_,[dict(rows[0],decision_id="bad")])

    def test_freeze_and_revisit(self):
        data=freeze(dict(policy=policy(0),misses=0,candidates=[dict(source="s")]))
        verify(data)
        with self.assertRaises(ValueError):verify(dict(data,misses=1))
        def item(k,name):return dict(id=k,gain=.005,patch=dict(edits=[dict(file=name)]))
        a,b=item("A","f"),item("B","g")
        key=next(deferred_groups([a,b],[],"p"))[0]
        self.assertEqual(key,next(deferred_groups([b,a],[],"p"))[0])
        self.assertNotIn(key,[x for x,_ in deferred_groups([a,b],[key],"p")])
        self.assertTrue(all(len(group)==1 for _,group in deferred_groups([a,item("B","f")],[],"p")))
