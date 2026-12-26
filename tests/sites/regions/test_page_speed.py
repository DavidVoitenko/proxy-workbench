"""Offline tests for page_speed (idea-238: median response time adjusted for proxy lag)."""
import asyncio
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as program
from proxy_workbench.sites.regions import page_countries as pages, page_speed
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = 'http://shop.example/'
PIN = '8.8.8.8'


class PageSpeedTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_median_and_adjust_helpers(self):
        self.assertIsNone(page_speed.median_ms([]))
        self.assertEqual(page_speed.median_ms([500, 100, 200]), 200)
        self.assertEqual(page_speed.median_ms([100, 200, 300, 900]), 250)
        self.assertEqual(page_speed.adjust_ms(420, 120), (300, 'ok'))
        self.assertEqual(page_speed.adjust_ms(100, 180), (0, 'proxy_dominated'))
        self.assertEqual(page_speed.adjust_ms(300, None), (300, 'no_control'))
        self.assertEqual(page_speed.adjust_ms(None, 100), (None, 'no_answer'))

    def test_measure_country_speed_subtracts_proxy_control_median(self):
        site_seq = iter([(350.0, 200, 'open'), (900.0, 200, 'open'), (370.0, 200, 'open')])
        ctrl_seq = iter([(120.0, 200, 'open'), (110.0, 200, 'open'), (200.0, 200, 'open')])

        async def fake_ttfb(proxy, url, pin, *, timeout=6, is_control=False, robots_gate=None):
            return next(ctrl_seq if is_control else site_seq)

        with (patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'),
              patch.object(page_speed, '_ttfb_once', side_effect=fake_ttfb)):
            row = asyncio.run(page_speed.measure_country_speed(
                'DE', ['http://8.8.8.8:8080'], URL, PIN, samples=3, robots_gate=None,
            ))
        self.assertTrue(row['opened'])
        self.assertEqual(row['total_ms'], 370)
        self.assertEqual(row['proxy_ms'], 120)
        self.assertEqual(row['site_ms'], 250)
        self.assertEqual(row['note'], 'ok')
        self.assertEqual((row['samples'], row['control_samples']), (3, 3))

    def test_stops_immediately_on_429_and_rejects_bad_samples(self):
        calls = []

        async def fake_ttfb(proxy, url, pin, *, timeout=6, is_control=False, robots_gate=None):
            calls.append(is_control)
            return 250.0, 429, 'rate_limited'

        with (patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'),
              patch.object(page_speed, '_ttfb_once', side_effect=fake_ttfb)):
            row = asyncio.run(page_speed.measure_country_speed(
                'FR', ['http://8.8.8.8:8080'], URL, PIN, samples=5, robots_gate=None,
            ))
        self.assertFalse(row['opened'])
        self.assertEqual(row['reason'], 'rate_limited')
        self.assertIsNone(row['site_ms'])
        self.assertEqual(calls, [False])

        with self.assertRaises(ValueError):
            page_speed._validate_samples(0)
        with self.assertRaises(ValueError):
            page_speed._validate_samples(6)

    def test_proxy_dominated_and_csv_safety(self):
        async def fake_ttfb(proxy, url, pin, *, timeout=6, is_control=False, robots_gate=None):
            return (220.0 if is_control else 180.0), 200, 'open'

        with (patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'),
              patch.object(page_speed, '_ttfb_once', side_effect=fake_ttfb)):
            row = asyncio.run(page_speed.measure_country_speed(
                'JP', ['http://8.8.8.8:8080'], URL, PIN, samples=1, robots_gate=None,
            ))
        self.assertEqual(row['site_ms'], 0)
        self.assertEqual(row['note'], 'proxy_dominated')
        self.assertIn("'=cmd", page_speed.speed_csv([dict(country='=cmd')]))

    def test_api_and_cli_speed(self):
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)

        async def fake_ttfb(proxy, url, pin, *, timeout=6, is_control=False, robots_gate=None):
            return (100.0 if is_control else 260.0), 200, 'open'

        with (patch.object(pages, 'collection', return_value={'DE': ['http://8.8.8.8:8080']}),
              patch.object(pages.sources, '_source_addresses', return_value=(None, None, 80, [PIN])),
              patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'),
              patch.object(page_speed.page_views.RobotsGate, 'check', return_value=(True, 'ok')),
              patch.object(page_speed, '_ttfb_once', side_effect=fake_ttfb)):
            reply = fixture.client.post('/api/page-from-countries', json=dict(action='speed', url=URL, samples=3))
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['rows'][0]['site_ms'], 160)
            with redirect_stdout(io.StringIO()) as out:
                code = program.main(['page-from-countries', '--url', URL, '--data', str(self.home), '--speed'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())['rows'][0]['site_ms'], 160)


if __name__ == '__main__':
    unittest.main()
