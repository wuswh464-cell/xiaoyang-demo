"""多标准首批检测的可重复合成测试。"""
import io
import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.shared import Mm

from custom_audit import audit
from standards import inspect


class CustomStandardTests(unittest.TestCase):
    def test_all_sections_and_source_binding(self):
        standard = Document()
        standard.add_paragraph("论文上边距为 30 毫米。")
        data = io.BytesIO()
        standard.save(data)
        record = inspect("测试标准.docx", data.getvalue())
        self.assertEqual(record["confirmedRules"], 0)
        clause = record["candidateClauses"][0]
        source = {"sha256": record["sha256"], "line": clause["line"], "text": clause["text"]}

        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent) as folder:
            paper = Path(folder) / "paper.docx"
            doc = Document()
            doc.sections[0].top_margin = Mm(30)
            doc.add_paragraph("测试正文")
            second = doc.add_section()
            second.top_margin = Mm(35)
            doc.save(paper)
            rule = {"id": "PAGE-TOP", "target": "BODY", "property": "page.marginTopMm",
                    "operator": "equals", "expected": 30, "status": "confirmed", "source": source}
            package = {"schema": "xiaoyang-rules-1", "identity": {"school": "合成学校"}, "rules": [rule]}
            self.assertEqual([x["status"] for x in audit(paper, package)["findings"]], ["PASS", "FAIL"])
            rule["expected"] = 35
            self.assertEqual([x["status"] for x in audit(paper, package)["findings"]], ["FAIL", "PASS"])
            rule["source"] = {**source, "sha256": "0" * 64}
            with self.assertRaises(ValueError):
                audit(paper, package)


if __name__ == "__main__":
    unittest.main()
