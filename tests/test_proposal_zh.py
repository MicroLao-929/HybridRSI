import unittest
from hybridrsi.dashboard.report import project,html

class ChineseProposals(unittest.TestCase):
    def test_translation_cannot_replace_verdict(self):
        source=dict(status="rejected",gain=-.029,actual_change="Measure changes",file="mk/model.py")
        row=project(dict(type="experiment_summary",round_id="00005",data=source))
        zh=project(dict(type="proposal_zh",round_id="00005",data=dict(
            source_digest=row["digest"],explanation="共享专家计算",actual_change="调整分发顺序",
            decision_reason="同机计时未达到目标。")))
        self.assertEqual(zh["data"]["source_digest"],row["digest"])
        self.assertEqual(zh["data"]["explanation"],"共享专家计算")
        self.assertEqual(source["gain"],-.029)
        for live in (True,False):
            page=html(dict(rows=[row,zh]),live=live)
            self.assertIn("benefitCopy",page)
            self.assertIn("调整分发顺序",page)
            self.assertIn("Measure changes",page)
            self.assertIn("#benefits",page)

    def test_text_remains_sanitized(self):
        row=project(dict(type="proposal_zh",data=dict(actual_change="隐去 /tmp/private/file")))
        self.assertTrue(row["data"]["actual_change"].startswith("ref-"))
