import unittest
from hybridrsi.evaluation.adaptive import policy,screen,judge
from hybridrsi.history.measurement import round_measurement

class Gate(unittest.TestCase):
    def rows(self,b=25):
        return [dict(arm_id="arm"+str(i),measurement_id="m"+str(i),fingerprint=str(i),
           plan="base",build={"manifest":"same"},mode="resident",contract_id="job",verified=True,
           host="h",lease="l",dataset="sample",role=role,short_ms=t,long_ms=t,
           tpot_ms=t,ttft_ms=300,cases=[2,7,9,14]) for i,(role,t) in
           enumerate([("incumbent",20),("candidate",b)])]

    def test_only_unambiguous_slowdown_is_final(self):
        rows=self.rows()
        self.assertEqual(screen(rows,policy(0),300)["action"],"rejected")
        self.assertEqual(screen(rows,policy(0),0)["action"],"full")
        rows[1]["long_ms"]=19
        self.assertEqual(screen(rows,policy(0),300)["action"],"full")
        self.assertEqual(screen(self.rows(19),policy(0),300)["action"],"full")
        self.assertEqual(screen(self.rows(20.1),policy(0),300)["action"],"full")

    def test_no_screen_can_be_certified(self):
        rows=self.rows()
        with self.assertRaises(ValueError):judge(rows,policy(0))
        result=dict(screen(rows,policy(0),300),contract="adaptive-v1",promote=False)
        sample=dict(rows=rows,policy=policy(0))
        self.assertFalse(round_measurement(result,sample)["performance_verified"])
        with self.assertRaises(ValueError):round_measurement(dict(result,promote=True),sample)
        rows[1]["cases"]=[0,1,8,9]
        with self.assertRaises(ValueError):screen(rows,policy(0),300)
