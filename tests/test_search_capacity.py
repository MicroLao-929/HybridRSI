"""A failed admission for a long confirmation must leave the reserve for final tests."""
from types import SimpleNamespace
from unittest import TestCase
from hybridrsi.controller.campaign import CampaignLoop
from hybridrsi.store import Exhausted


class Capacity(TestCase):
    def test_late_confirmation(self):
        for left,want in ((36000,True),(9000,False)):
            c=CampaignLoop()
            c.state=dict(round=4,best={"pins":{".":"parent"}})
            c.reserve=100
            c.config=dict(screen_minutes=1,final_minutes=180,cleanup_seconds=180)
            c.pool=SimpleNamespace(snapshot=lambda:{"remaining":left})
            def attempt():
                raise Exhausted("confirmation cannot fit")
            seen=[]
            c.step=attempt
            c.final=lambda:seen.append("final") or False
            c.save=lambda stage,**kw:seen.append(stage)
            c.emit=lambda *args:None
            c.run()
            self.assertEqual(seen,(["final"] if want else [])+["budget_stop"])
