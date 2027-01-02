"""The local audit must reject unverified code and enforce its severity threshold."""
from contextlib import redirect_stderr
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / 'packaging' / 'verify_accessibility.py'
spec = importlib.util.spec_from_file_location('verify_accessibility', SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_counts_affected_elements_and_keeps_manual_review_separate(self):
        view = dict(violations=[dict(nodes=[dict(impact='minor'), dict(impact='moderate')])],
                    incomplete=[dict(nodes=[dict(impact='critical')])])
        totals = audit.count_violations(view)
        self.assertEqual(totals, {'minor': 1, 'moderate': 1})
        self.assertFalse(audit.failed(dict(keyboard=True, totals=totals)))
        self.assertTrue(audit.failed(dict(keyboard=False, totals=totals)))
        for level in ('critical', 'serious'):
            view['violations'][0]['nodes'] = [dict(impact=level)] * 2
            totals = audit.count_violations(view)
            self.assertEqual(totals[level], 2)
            self.assertTrue(audit.failed(dict(keyboard=True, totals=totals)))

    def test_unverified_axe_script_never_reaches_a_browser(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'axe.min.js'
            source.write_bytes(b'wrong version')
            report = Path(folder) / 'audit.json'
            argv = [str(SCRIPT), '--axe', str(source), '--output', str(report)]
            with patch.object(sys, 'argv', argv), patch.object(audit, 'audit') as run, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    audit.main()
            self.assertEqual(caught.exception.code, 2)
            run.assert_not_called()
            self.assertFalse(report.exists())

    def test_russian_roadmap_links_accessibility_to_russian_guide(self):
        import json
        root = Path(__file__).resolve().parents[2]
        roadmap = json.loads((root / 'docs/development/roadmap-data.js').read_text('utf-8').removeprefix('const roadmapItems = ').removesuffix(';\n'))
        item = next(row for row in roadmap if row['id'] == 'core-2-7')
        self.assertEqual(item['guide'], 'accessibility.ru.md')
        functions = (root / 'docs/development/functions-data.js').read_text('utf-8')
        self.assertIn('"accessibility.ru.md": "!program/accessibility.ru.md"', functions)
