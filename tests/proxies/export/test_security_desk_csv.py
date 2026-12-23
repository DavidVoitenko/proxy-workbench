"""Security regression tests for CSV formula injection protection in exports."""
from __future__ import annotations

import csv
import io
import unittest

from proxy_workbench.proxies.export import service as export_service


class SecurityDeskCsvTests(unittest.TestCase):
    def test_render_csv_neutralizes_formula_triggers_and_keeps_numbers(self):
        rows = [{
            'proxy': 'http://198.51.100.1:8080',
            'country': 'DE',
            'exit_timezone': '=cmd|\' /C calc\'!A0',
            'provider': '+2+3',
            'tags': ['-2+3', 'safe'],
            'source_keys': ['@SUM(1+1)'],
            'reputation_sources': '\t=1+1',
            'listed_in': '  =HYPERLINK("http://evil")',
            'latency_ms': 42,
            'score': 91.5,
        }]
        fields = [
            'proxy', 'country', 'exit_timezone', 'provider', 'tags',
            'source_keys', 'reputation_sources', 'listed_in', 'latency_ms', 'score',
        ]
        rendered = export_service.render_csv(rows, fields)
        parsed = list(csv.DictReader(io.StringIO(rendered)))
        self.assertEqual(len(parsed), 1)
        row = parsed[0]
        self.assertEqual(row['proxy'], 'http://198.51.100.1:8080')
        self.assertEqual(row['country'], 'DE')
        self.assertEqual(row['latency_ms'], '42')
        self.assertEqual(row['score'], '91.5')
        for field in ('exit_timezone', 'provider', 'tags', 'source_keys', 'reputation_sources', 'listed_in'):
            with self.subTest(field=field):
                self.assertTrue(row[field].startswith("'"), row[field])


if __name__ == '__main__':
    unittest.main()
