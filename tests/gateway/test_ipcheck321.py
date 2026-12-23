"""Use the Desktop handler, real published rows and a provider with no sockets."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api
from proxy_workbench.sites import connection_review
from proxy_workbench.gateway import exit_pauses, exit_screen, server as gateway
from tests.support import web_support
from tests.support.offline_guard import offline_network


EXIT = '45.67.89.101'
OTHER = '2600:abcd::150'
PROXIES = tuple(f'http://192.0.2.1:808{i}' for i in range(4))


class Recheck(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = SimpleNamespace(data=self.home, export_reader=api.Exports(self.home / 'exports'))
        self.pool = gateway.Pool(self.home)
        self.generation = 0
        self.tick = 12300
        self.now = 1800000000
        self.enterContext(patch.object(api, 'time', SimpleNamespace(time=lambda: self.now)))
        self.enterContext(patch.object(exit_pauses, 'time', SimpleNamespace(time=lambda: self.now)))
        self.enterContext(patch.object(exit_screen, 'time', SimpleNamespace(monotonic=lambda: self.tick)))
        clock = self.enterContext(patch.object(exit_screen, 'datetime', wraps=datetime))
        clock.now.side_effect = lambda zone: datetime.fromtimestamp(self.now, zone)
        self.calls = []
        self.during = None
        self.report = dict(detections=dict(proxy=True, compromised=True))
        client = httpx.AsyncClient
        self.enterContext(patch.object(exit_screen.httpx, 'AsyncClient', side_effect=lambda **kw:
                                      client(transport=httpx.MockTransport(self.response), **kw)))

    def publish(self, *addresses):
        self.generation += 1
        rows = [dict(web_support.measurement(proxy, now=self.now, age=age, country='DE'), exit_ip=ip)
                for proxy, (ip, age) in zip(PROXIES, addresses)]
        web_support.publish_generation(self.home, rows, web_support.profile_id(), now=self.now,
                                       name=f'.generation-{self.generation:08x}', extra=dict(scope_digest='a' * 64))

    def advance(self, seconds):
        self.tick += seconds
        self.now += seconds

    def response(self, request):
        self.calls.append((request.method, str(request.url), request.content))
        if request.method == 'GET':
            return httpx.Response(200, json=dict(ip=EXIT))
        if self.during:
            self.during()
        return httpx.Response(200, json={'status': 'ok', EXIT: self.report})

    def page(self):
        result = connection_review.handler(self.app, dict(action='risk-page', page=0))
        self.assertNotIn(EXIT, str(result))
        return result['items']

    def check(self, row):
        result = connection_review.handler(self.app, dict(action='risk-exit', consent=True, token=row['token']))
        self.assertNotIn(EXIT, str(result))
        return result

    def test_expiry_of_other_rows_before_and_during_lookup_keeps_the_same_measurement(self):
        self.publish((OTHER, 899), (OTHER, 897), (EXIT, 60), ('::ffff:' + EXIT, 60))
        self.assertCountEqual(self.pool.refresh(), PROXIES)
        row = self.page()[2]
        self.advance(2)
        self.during = lambda: self.advance(2)
        self.assertEqual(self.check(row), dict(ok=True, finding='flagged', family=4, paused=True))
        self.assertFalse(self.check(row)['ok'])
        self.assertEqual(self.calls, [('POST', exit_screen._LOOKUP, b'ips=' + EXIT.encode())])
        self.assertFalse(self.pool.allowed(PROXIES[2]))
        self.assertFalse(self.pool.allowed(PROXIES[3]))
        self.assertEqual(self.pool.refresh(), [])
        self.assertTrue(all(item['paused'] for item in self.page()))
        self.assertIn(EXIT, exit_screen.Screen(self.home).snapshot())

    def test_token_expires_while_loading_the_publication(self):
        self.publish((EXIT, 60))
        row = self.page()[0]
        read = self.app.export_reader._view

        def delayed():
            self.advance(60)
            return read()

        with patch.object(self.app.export_reader, '_view', side_effect=delayed):
            self.assertFalse(self.check(row)['ok'])
        self.assertFalse(self.calls)

    def test_expiry_of_selected_row_or_republication_still_requires_a_new_selection(self):
        self.publish((EXIT, 899), (EXIT, 60))
        row = self.page()[0]
        self.advance(2)
        self.assertFalse(self.check(row)['ok'])
        self.assertFalse(self.calls)
        self.publish((EXIT, 899), (EXIT, 60))
        self.during = lambda: self.advance(2)
        self.assertFalse(self.check(self.page()[0])['ok'])
        self.during = lambda: self.publish((EXIT, 60))
        self.assertFalse(self.check(self.page()[0])['ok'])
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(exit_screen.for_folder(self.home).snapshot())
        self.assertFalse((self.home / '.exit-pauses').exists())

    def test_explicit_stale_or_inconsistent_evidence_is_unknown_for_either_verdict(self):
        self.publish((EXIT, 60))
        now = datetime.fromtimestamp(self.now, timezone.utc).isoformat()
        future = datetime.fromtimestamp(self.now + 300, timezone.utc).isoformat()
        for flag in (False, True):
            marks = dict(proxy=flag, compromised=flag)
            for report in (
                dict(detections=dict(marks, last_seen=future)),
                dict(detections=dict(marks, last_seen='bad')),
                dict(detections=dict(marks, last_seen='2026-01-01T00:00:00')),
                dict(detections=dict(marks, detections_modified_by=False)),
                dict(detections=marks, detection_history=dict(delisted=True, delist_datetime=future)),
                dict(detections=marks, detection_history=dict(anonymous=dict(date='invalid'))),
                dict(detections=marks, detection_history=dict(delisted=False, anonymous=dict(delisted=True))),
            ):
                with self.subTest(report=report):
                    self.report = report
                    result = self.check(self.page()[0])
                    self.assertEqual(result, dict(ok=True, finding='unknown', family=4, paused=False))
        # A listing that is over cannot renew two positive flags. It leaves two
        # negative ones intact and only adds the remark about the past.
        for flag, expected in ((True, dict(finding='unknown')), (False, dict(finding='clear', seen_before=True))):
            self.report = dict(detections=dict(proxy=flag, compromised=flag),
                               detection_history=dict(delist_datetime=now), last_updated=now)
            self.assertEqual(self.check(self.page()[0]), dict(ok=True, family=4, paused=False, **expected))
        self.assertFalse((self.home / '.exit-pauses').exists())

    def test_self_check_keeps_its_own_finding_and_does_not_change_exit_pause(self):
        self.publish((EXIT, 60))
        now = datetime.fromtimestamp(self.now, timezone.utc).isoformat()
        self.report['detections']['last_seen'] = now
        self.assertTrue(self.check(self.page()[0])['paused'])
        self.report = dict(detections=dict(proxy=False, compromised=False))
        result = connection_review.handler(self.app, dict(action='risk-self', consent=True))
        self.assertEqual(result, dict(ok=True, finding='clear', family=4, paused=False))
        self.assertTrue(self.page()[0]['paused'])
        self.assertEqual([call[0] for call in self.calls], ['POST', 'GET', 'POST'])

    def test_recheck_keeps_original_deadline_unless_both_signals_are_current(self):
        self.publish((EXIT, 60))
        self.assertTrue(self.check(self.page()[0])['paused'])
        path = self.home / '.exit-pauses' / 'active'
        original = path.read_bytes()
        self.advance(3599)
        self.publish((EXIT, 60))
        self.report = dict(detections=dict(proxy=False, compromised=False))
        self.assertEqual(self.check(self.page()[0]), dict(ok=True, finding='unknown', family=4, paused=True))
        self.report = dict(detections=dict(proxy=True, compromised=True, last_seen='2099-01-01T00:00:00Z'))
        self.assertEqual(self.check(self.page()[0]), dict(ok=True, finding='unknown', family=4, paused=True))
        self.report = dict(detections=dict(proxy=False, compromised=True))
        self.assertEqual(self.check(self.page()[0]), dict(ok=True, finding='compromised', family=4, paused=True))
        self.report = dict(detections=None)
        self.assertEqual(self.check(self.page()[0]), dict(ok=False, code='unavailable'))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.pool.refresh(), [])
        self.advance(1)
        self.assertEqual(self.pool.refresh(), [PROXIES[0]])
        self.report = dict(detections=dict(proxy=False, compromised=False))
        self.assertEqual(self.check(self.page()[0]), dict(ok=True, finding='clear', family=4, paused=False))
        self.report = dict(detections=dict(proxy=True, compromised=True))
        self.assertTrue(self.check(self.page()[0])['paused'])
        self.advance(20)
        self.assertTrue(self.check(self.page()[0])['paused'])
        self.advance(3580)
        self.assertIn(EXIT, exit_screen.Screen(self.home).snapshot())
        self.advance(20)
        self.assertNotIn(EXIT, exit_screen.Screen(self.home).snapshot())
