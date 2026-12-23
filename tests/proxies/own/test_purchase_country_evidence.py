"""Private desk to purchase report, synthetic echo and local files only."""
import gzip
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import (
    exit_country, desk as personal, check as personal_check, history as personal_history,
)
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.providers import purchase_acceptance

TARGET = 'https://echo.invalid/check'
EXIT = '11.22.33.44'
ENTRY = '12.34.56.78'
PRIMARY = f'{ENTRY},{ENTRY},CA\n{EXIT},{EXIT},DE\n'
SECOND = '11.22.33.0,11.22.33.255,DE\n'


class CountryEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.extra = self.home / 'private-test-input.csv'
        self.enterContext(patch.dict(os.environ, {exit_country.ENV_NAME: str(self.extra)}))
        self.primary = geoip.default_path(self.home)
        self.primary.parent.mkdir()
        self.primary.write_bytes(gzip.compress(PRIMARY.encode()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        plan = self.desk.handle('preview', dict(text=f'http://{ENTRY}:8101'))
        self.key = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session',
                                                    provider='Local'))['items'][0]['id']
        self.conn = self.desk._db['session']

    def check(self, body=EXIT, *, enabled=True, status=200):
        calls = []

        def echo(request):
            calls.append(str(request.url))
            return httpx.Response(status, content=body.encode())

        client = httpx.AsyncClient(transport=httpx.MockTransport(echo))
        with patch.object(personal_check, 'resolve_address', return_value=ENTRY), \
                patch.object(personal_check, 'private_client', return_value=client):
            self.desk.handle('check', dict(ids=[self.key], target=TARGET, exit_lookup=enabled))
            self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        self.assertEqual(calls, [TARGET])
        result = self.desk.handle('list', {})
        self.private(result)
        return result['items'][0]

    def private(self, data):
        raw = json.dumps(data) + '\n'.join(self.conn.iterdump())
        for marker in (EXIT, self.extra.name, self.primary.name, 'synthetic-private-value'):
            self.assertNotIn(marker, raw)

    def report(self, **overrides):
        now = time.time()
        req = dict(provider='Local', purchased_from=now-120, purchased_until=now,
                   checks_from=now-120, checks_until=now, refund_until=now+120, country='DE',
                   acceptance_summary=True)
        req.update(overrides)
        with patch.object(exit_country, '_load', side_effect=AssertionError('unexpected reload')):
            report = self.desk.handle('purchase-history', req)
        self.private(report)
        self.assertNotIn(ENTRY, json.dumps(report))
        return report

    def test_real_echo_agreement_then_conflict_blocks_previous_match(self):
        self.extra.write_text(SECOND)
        item = self.check(json.dumps(dict(ip=EXIT, ignored='synthetic-private-value')))
        self.assertEqual(item['country'], 'DE')
        self.assertEqual(item['history']['country_evidence'],
                         dict(status='confirmed', primary='DE', secondary='DE'))
        first = self.report()
        self.assertEqual(first['items'][0]['country']['matched'], 1)
        self.assertEqual(first['acceptance_summary']['items'][0]['checks']['country']['status'], 'sufficient')
        self.extra.write_text(SECOND.replace('DE', 'NL'))
        item = self.check()
        self.assertIsNone(item['country'])
        self.assertEqual(item['history']['country_evidence'],
                         dict(status='conflict', primary='DE', secondary='NL'))
        self.extra.write_text(SECOND)
        report = self.report()
        row = report['items'][0]
        self.assertEqual(row['country'], dict(matched=1, mismatched=0, unrecorded=1))
        self.assertEqual(row['country_evidence']['counts'],
                         dict(confirmed=1, conflict=1, single=0, missing=0, error=0))
        for summary in (report['acceptance_summary'], purchase_acceptance.evaluate(report)):
            check = summary['items'][0]['checks']['country']
            self.assertEqual(check['status'], 'disputed')
            self.assertEqual(check['reasons'], ['exit_country_conflict'])
            self.assertFalse(check['proves_exit'])
        self.assertEqual(self.report(checks_until=first['conditions']['checks_until'])['items'][0]
                         ['country_evidence']['counts']['conflict'], 0)

    def test_missing_corrupt_duplicate_or_incomplete_cannot_confirm(self):
        for text, expected in ((None, 'missing'), ('not a database', 'error'),
                               ('\n'.join(reversed(PRIMARY.splitlines())), 'error'),
                               (f'{ENTRY},{ENTRY},DE\n', 'missing'),
                               (PRIMARY + SECOND, 'error')):
            with self.subTest(expected=expected, text=text):
                if text is not None:
                    self.extra.write_text(text)
                item = self.check()
                self.assertIsNone(item['country'])
                self.assertEqual(item['history']['country_evidence']['status'], expected)
                report = self.report()
                self.assertEqual(report['items'][0]['country']['matched'], 0)
                self.assertEqual(report['acceptance_summary']['items'][0]['checks']['country']['status'],
                                 'missing')

    def test_gzip_ipv6_and_failed_or_disabled_echo(self):
        address = '2606:4700:4700::1111'
        self.primary.write_bytes(gzip.compress((PRIMARY + f'{address},{address},US\n').encode()))
        self.extra = self.extra.with_suffix('.csv.gz')
        self.extra.write_bytes(gzip.compress(f'{address},{address},US\n'.encode()))
        os.environ[exit_country.ENV_NAME] = str(self.extra)
        item = self.check(address)
        self.assertEqual(item['history']['country_evidence']['status'], 'confirmed')
        self.assertEqual(item['history']['exit_family'], 6)
        self.assertNotIn(address, '\n'.join(self.conn.iterdump()))
        self.assertEqual(self.report()['items'][0]['country']['mismatched'], 1)
        for item in (self.check('{"ip":"11.22.33.44","origin":"11.22.33.44"}'), self.check(status=403),
                     self.check(enabled=False)):
            self.assertIsNone(item['history']['country_evidence'])
            self.assertIsNone(item['country'])

    def test_legacy_and_single_source_are_not_upgraded(self):
        os.environ.pop(exit_country.ENV_NAME)
        self.assertTrue(personal_history.record(self.conn, self.key, 1, TARGET, 'passed', 10,
                                                time.time(), country='DE', family=4, https_connect=True))
        self.assertIsNone(self.report()['items'][0]['country_evidence'])
        item = self.check()
        self.assertEqual(item['country'], 'DE')
        self.assertEqual(item['history']['country_evidence']['status'], 'single')
        report = self.report()
        self.assertEqual(report['items'][0]['country']['matched'], 2)
        self.assertEqual(report['items'][0]['country_evidence']['counts']['single'], 1)
        self.assertEqual(report['items'][0]['country_evidence']['counts']['confirmed'], 0)
        self.assertEqual([len(x) for x in json.loads(self.conn.execute(
            'SELECT events FROM personal_history').fetchone()[0])], [8, 8])

    def test_missing_primary_cannot_promote_secondary(self):
        self.primary.rename(self.home / 'unused.csv.gz')
        self.extra.write_text(SECOND)
        item = self.check()
        self.assertIsNone(item['country'])
        self.assertEqual(item['history']['country_evidence'],
                         dict(status='missing', primary=None, secondary='DE'))
        check = self.report()['acceptance_summary']['items'][0]['checks']['country']
        self.assertEqual(check['status'], 'missing')
        self.assertFalse(check['proves_exit'])

    def test_reject_inconsistent_country_facts_in_standalone_report(self):
        self.extra.write_text(SECOND.replace('DE', 'NL'))
        self.check()
        report = self.report()
        evidence = report['items'][0]['country_evidence']
        for field, value in (('status', 'confirmed'), ('last_conflict_at', None),
                             ('primary', 'invalid'), ('counts', {})):
            with self.subTest(field=field), patch.dict(evidence, {field: value}):
                with self.assertRaisesRegex(purchase_acceptance.AcceptanceError, 'invalid_report'):
                    purchase_acceptance.evaluate(report)

    def test_primary_replaced_during_secondary_load_cannot_confirm(self):
        from proxy_workbench.sites.regions import run as region_run
        self.extra.write_text(SECOND)
        load = region_run.load_country_db

        def replaced(path):
            if path == self.extra:
                self.primary.write_bytes(gzip.compress(PRIMARY.replace('DE', 'US').encode()) + b'\x00')
            return load(path)

        with patch.object(region_run, 'load_country_db', side_effect=replaced):
            item = self.check()
        self.assertIsNone(item['country'])
        self.assertEqual(item['history']['country_evidence']['status'], 'error')
