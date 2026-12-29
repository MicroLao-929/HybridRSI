import unittest

from hybridrsi.history.measurement import reference_metrics, round_measurement


class RoundMeasurementTest(unittest.TestCase):
    def setUp(self):
        self.a=dict(role="incumbent",verified=True,host="node",lease="attempt",
                    dataset="test",fingerprint="A",arm="a",tpot_ms=20,ttft_ms=300)
        self.b=dict(self.a,role="candidate",fingerprint="B",arm="b",tpot_ms=21)

    def test_frozen_reference_roles(self):
        native=dict(self.a,role="native",tpot_ms=15)
        refs=reference_metrics([self.b,native,self.a])
        self.assertEqual(refs["initial"]["tpot_ms"],21)
        self.assertEqual(refs["native"]["tpot_ms"],15)
        self.assertEqual(reference_metrics([dict(self.b,verified=False)]),{})
        self.assertEqual(reference_metrics([self.a]),{})
        self.assertEqual(reference_metrics([self.b,self.b]),{})

    def test_screen_uses_b_only(self):
        result=round_measurement(dict(promote=False,screen_gain=-.05),dict(rows=[self.a,self.b]))
        self.assertEqual(result["comparison"]["b"]["tpot_ms"],21)
        self.assertEqual(result["comparison"]["phase"],"screen")
        self.assertEqual(result["gain"],-.05)

    def test_confirmation_ignores_anchor_calibration_and_earlier_screen(self):
        rows=[dict(self.a,role="native",tpot_ms=2)]+[dict(self.a,tpot_ms=1)]*6
        for i,v in enumerate([15,16,17]):
            pair=[dict(self.a,arm=f"a{i}"),dict(self.b,arm=f"b{i}",tpot_ms=v)]
            rows.extend(pair[::-1] if i==1 else pair)
        for promote in (True,False):
            verdict=dict(gain=.2,screen_gain=.3,promote=promote,candidate_ms=16,candidate="B",n=3)
            r=round_measurement(verdict,dict(rows=rows))
            self.assertEqual(r["candidate_ms"],16)
            self.assertEqual(r["gain"],.2)
            self.assertEqual(r["comparison"]["phase"],"confirm")
            self.assertEqual(r["comparison"]["pairs"],3)
            with self.assertRaises(ValueError):
                round_measurement(dict(verdict,candidate_ms=17),dict(rows=rows))
            with self.assertRaises(ValueError):
                round_measurement(verdict,dict(rows=rows[:-1]))

    def test_invalid_rounds_do_not_add_zero_points(self):
        self.assertEqual(round_measurement(dict(promote=False)),{})
        self.assertEqual(round_measurement(dict(screen_gain=.2)),{})
        self.assertEqual(round_measurement(dict(gain=0,candidate_ms=0)),{})
        with self.assertRaises(ValueError):
            round_measurement(dict(screen_gain=-.05),dict(rows=[self.a,dict(self.b,verified=False)]))
