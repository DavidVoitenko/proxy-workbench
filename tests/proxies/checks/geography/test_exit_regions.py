"""Reporting hints come only from the known exit country and packaged public data."""
from contextlib import closing
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from proxy_workbench.proxies.checks.geography import exit_regions
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.proxies.export import test_exportsvc_publish as publish
from tests.support.offline_guard import offline_network


class ExitRegions(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_dictionary_is_complete_and_local_with_known_locations(self):
        directory = exit_regions._load()
        self.assertEqual(len(directory), 244)
        for country, values in directory.items():
            self.assertTrue(values[0].endswith('-' + country))
            for zone in values[1:]:
                self.assertEqual(ZoneInfo(zone).key, zone)
        self.assertEqual(exit_regions.describe('de'), dict(
            exit_timezone='Europe/Berlin', exit_language='de-DE', exit_timezone_basis='country'))
        city = exit_regions.describe('US', 'Los Angeles')
        self.assertEqual((city['exit_timezone'], city['exit_timezone_basis']), ('America/Los_Angeles', 'city'))
        self.assertEqual(exit_regions.describe('DE', 'Los Angeles'), exit_regions.describe('DE'))
        for code in ('', None, 'ZZ', '??', [], 'ß', 'de-DE', 'unknown', 42):
            self.assertEqual(exit_regions.describe(code, 'Berlin'), dict.fromkeys(exit_regions.FIELDS))

    def test_damaged_packaged_data_never_echoes_a_path_or_invalid_column(self):
        for body in ('{', '[]', '{"regions":{"DE":["=formula","Wrong/path"]}}'):
            with patch.object(Path, 'read_text', return_value=body):
                exit_regions._load.cache_clear()
                self.addCleanup(exit_regions._load.cache_clear)
                self.assertEqual(exit_regions.describe('DE'), dict.fromkeys(exit_regions.FIELDS))

    def test_snapshot_json_and_csv_keep_country_and_exit_distinct(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rows = publish.rows(2)
        rows[0].update(country='NL', exit_country='DE', exit_language='=private', exit_timezone='hidden')
        rows[1].update(country='DE', exit_country=None, exit_timezone='Europe/Berlin')
        artifact = exportsvc.write_snapshot(home, rows, scope=publish.scope(), now=publish.NOW,
                                            options=exportsvc.ExportOptions(published_at=publish.NOW))
        ranked = json.loads((artifact.directory / 'ranked.json').read_text())
        table = list(csv.DictReader(io.StringIO((artifact.directory / 'ranked.csv').read_text())))
        for records in (ranked, table):
            self.assertEqual((records[0]['country'], records[0]['exit_country']), ('NL', 'DE'))
            self.assertEqual((records[0]['exit_timezone'], records[0]['exit_language']),
                             ('Europe/Berlin', 'de-DE'))
            self.assertFalse(any(records[1].get(key) for key in exit_regions.FIELDS))

    def test_verified_detail_and_download_agree_and_legacy_download_is_unchanged(self):
        proxy = 'http://192.0.2.45:8080'
        row = dict(ws.measurement(proxy, country='NL'), exit_country='DE', exit_timezone='wrong',
                   exit_language='wrong', exit_city='arbitrary-private-text')
        home = ws.build_data([row], case=self)
        server = self.enterContext(closing(ws.ServerFixture(home)))
        for sort in ('recommended', 'quality'):
            query = dict(view='fresh', sort=sort)
            page = server.client.get('/api/results', params=dict(query, detail_tokens=1)).json()
            body = dict(proxy=proxy, detail_token=page['rows'][0]['detail_token'], query=query)
            detail = server.client.post('/api/result-detail', json=body)
            self.assertEqual(detail.status_code, 200)
            result = detail.json()
            self.assertEqual((result['exit_country'],result['exit_timezone'],result['exit_language']),
                             ('DE', 'Europe/Berlin', 'de-DE'))
            opts = dict(query=query, scope_digest=page['scope_digest'])
            route = '/api/results/fresh-download'
            legacy = server.client.post(route, json=dict(opts, format='json')).json()
            self.assertNotIn('exit_timezone', legacy[0])
            invalid = server.client.post(route, json=dict(opts, format='csv', exit_region='false'))
            self.assertEqual(invalid.status_code, 400)
            for fmt in ('json', 'csv'):
                response = server.client.post(route, json=dict(opts, format=fmt, exit_region=True))
                self.assertEqual(response.status_code, 200)
                self.assertNotIn('arbitrary-private-text', response.text)
                data = response.json()[0] if fmt == 'json' else next(csv.DictReader(io.StringIO(response.text)))
                self.assertEqual(data['country'], 'NL')
                for name in ('exit_country', *exit_regions.FIELDS):
                    self.assertEqual(data[name], result[name])
