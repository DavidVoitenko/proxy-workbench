"""GitHub rejects an issue form when two fields share an ``id``.

That would only surface when somebody tries to report a bug, so check the
forms here instead. The same ID in two different forms is fine.
"""

import re
import unittest
from collections import Counter
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE"
FORMS = ("bug_report.yml", "question.yml", "feature_request.yml")
ID_LINE = re.compile(r"^\s+id:\s*(\S+)\s*$", re.MULTILINE)


class IssueFormIdsTest(unittest.TestCase):
    def test_no_duplicate_field_ids_within_a_form(self):
        for name in FORMS:
            text = (TEMPLATE_DIR / name).read_text(encoding="utf-8")
            ids = ID_LINE.findall(text)
            self.assertTrue(ids, f"{name}: no field ids found")
            repeated = sorted(field for field, count in Counter(ids).items() if count > 1)
            self.assertEqual(
                repeated,
                [],
                f"{name}: duplicate field id(s): {', '.join(repeated)}",
            )


if __name__ == "__main__":
    unittest.main()
