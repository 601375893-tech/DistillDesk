import unittest
from pathlib import Path

from distill.capabilities import catalog, packet_instructions


SOURCE = Path(__file__).resolve().parents[1] / "docs" / "capabilities.md"


class CapabilityMatrixTests(unittest.TestCase):
    def test_published_cards_match_every_field_of_reviewed_matrix(self):
        reviewed = {}
        for section in SOURCE.read_text(encoding="utf-8").split("\n## ")[1:]:
            heading, *body = section.splitlines()
            code, title = heading.split(" · ")
            table = [row for row in body if row.startswith("| ")][2:]
            fields = dict(tuple(cell.strip() for cell in row.strip("|").split("|")) for row in table)
            self.assertEqual(len(fields), 22)
            self.assertEqual(fields["资产类别"], title)
            reviewed[code] = fields
        published = {c["id"]: c["matrix"] for c in catalog()["categories"]}
        self.assertEqual(len(published), 13)
        self.assertEqual(published, reviewed)

    def test_each_packet_contains_its_own_prompts_review_and_validation(self):
        cards = catalog()["categories"]
        for card in cards:
            with self.subTest(code=card["id"]):
                packet = packet_instructions(card["id"])
                for field in ("标准蒸馏 Prompt", "隐性经验提取方法", "质量评价标准", "人工审核节点",
                              "真实场景验证方法", "数据回流方式", "持续更新机制"):
                    self.assertIn(card["matrix"][field], packet)
                for other in cards:
                    if other["id"] != card["id"]:
                        self.assertNotIn(other["matrix"]["标准蒸馏 Prompt"], packet)

    def test_catalog_response_does_not_mutate_shared_cards(self):
        first = catalog()["categories"][0]["matrix"]
        first["质量评价标准"] = "mutation"
        self.assertNotEqual(catalog()["categories"][0]["matrix"]["质量评价标准"], "mutation")


if __name__ == "__main__":
    unittest.main()
