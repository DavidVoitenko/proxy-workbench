"""Private delivery lookup and one availability report through loopback Desktop and TLS."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch, owner_fetch_har, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_har178 as presets
from tests.sites import test_owner_fetch_integrated as live
from tests.project import test_owner_fetch_ip149 as ip
from tests.sites import test_owner_fetch_pause131 as pause, test_web_bot_https as wire
from tests.sites.test_owner_fetch_gui import ROUTE


class _Origin(ip._Origin):
    def send_header(self, keyword, value):
        if keyword == 'Content-Length' and self.server.truncated:
            value = '3'
        super().send_header(keyword, value)

    def end_headers(self):
        if self.server.delay:
            self.send_header('Retry-After', self.server.delay)
        super().end_headers()


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class PrivateDelivery(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1',
                                     PROXY_WORKBENCH_FETCH_HAR='1', PROXY_WORKBENCH_FETCH_EXIT_TAG='1',
                                     PROXY_WORKBENCH_FETCH_PRESETS=json.dumps(presets.PRESETS)))
        self.enterContext(patch.object(tls, '_EchoHandler', _Origin))
        live.LiveGroupFetch.setUp(self)
        self.clock = self.enterContext(patch.object(owner_fetch, 'time', pause._Clock()))
        self.server.status, self.server.addresses = 200, ['2001:DB8::2']
        self.server.delay, self.server.truncated = None, False
        header = self.home / 'fetch.header'
        header.write_text('X-Workbench-Fetch-Token: ' + self.capability + '\n')
        header.chmod(0o600)
        self.base = ['owner-har', '--port', str(self.desktop.server.server_port), '--header-file', str(header)]
        self.get = ['--preset', 'health', '--country', 'DE', '--confirm-get']
        self.record = dict(self.body, preset='health', record_har=True, save_session=True)
        self.a, self.b = self.home / 'a.session', self.home / 'b.session'

    def cli(self, expected, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(self.base + list(map(str, args)))
        self.assertEqual(code, expected, err.getvalue())
        for marker in (self.capability, self.target, self.body['group'], str(self.home), '2001:DB8::2',
                       '192.0.2.9', 'delivery_id', 'client_session', 'probe-a'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertFalse(out.getvalue())
            return err.getvalue()
        return json.loads(out.getvalue())

    def request(self, status, **body):
        response = self.desktop.client.post(ROUTE, json=body)
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        return response.json()

    def test_latest_delivery_compare_and_report_once_without_another_get(self):
        first = self.cli(0, *self.get, '--output', self.home / 'a.har', '--save-session', self.a)
        self.assertTrue(first['session_saved'])
        self.assertEqual(self.a.stat().st_mode & 0o777, 0o600)
        old = json.loads(self.a.read_text())
        self.assertEqual(self.cli(0, '--session-file', self.a), dict(first['delivery'], current=True))
        self.server.addresses = ['192.0.2.9']
        second = self.cli(0, *self.get, '--output', self.home / 'b.har', '--session-file', self.a,
                          '--save-session', self.b)
        new = json.loads(self.b.read_text())
        self.assertEqual(old['client_session'], new['client_session'])
        self.assertNotEqual(old['delivery_id'], new['delivery_id'])
        self.assertEqual(first['delivery']['listener_tag'], second['delivery']['listener_tag'])
        self.assertNotEqual(first['delivery']['exit_tag'], second['delivery']['exit_tag'])
        self.assertEqual(self.cli(1, '--session-file', self.a), dict(second['delivery'], current=False))
        self.cli(2, '--session-file', self.a, '--report-unavailable')
        self.request(403, **self.record, **old)
        self.request(403, receipt=new['client_session'], feedback='unavailable')
        self.assertEqual(self.cli(0, '--session-file', self.b, '--report-unavailable'),
                         dict(paused=True, retry_after=300))
        self.cli(2, '--session-file', self.b, '--report-unavailable')
        self.cli(2, '--session-file', self.b)
        self.request(429, **self.body)
        self.assertEqual(len(self.server.tunnels), 2)
        self.assertEqual(len(self.server.requests), 2)
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for path, fields in self.server.requests:
            self.assertEqual(path, '/ready')
            self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
        for har in self.home.glob('*.har'):
            owner_fetch_har.check_layout(json.loads(har.read_text()))
            for secret in (*old.values(), *new.values(), self.capability, first['delivery']['listener_tag'],
                           first['delivery']['exit_tag'], second['delivery']['exit_tag'], '192.0.2.9'):
                self.assertNotIn(secret, har.read_text() + repr((self.server.tunnels, self.server.requests)))

    def test_expiry_ambiguity_foreign_delivery_and_listener_restart(self):
        self.server.addresses *= 2
        one = self.request(200, **self.record)
        self.assertNotIn('exit_tag', one['delivery'])
        token = one['client_session']
        lookup = dict(client_session=token)
        pair = dict(lookup, delivery_id=one['delivery']['delivery_id'])
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as guest:
            self.assertEqual(guest.post(ROUTE, json=lookup).status_code, 403)
        self.assertNotIn(token, repr(self.desktop.app.owner_fetch._receipts))
        other = self.request(200, **self.record)
        self.request(403, **lookup, delivery_id=other['delivery']['delivery_id'], feedback='unavailable')
        self.request(400, **lookup, feedback='unavailable')
        self.request(400, **pair, feedback='refused')
        self.request(400, **pair, feedback='unavailable', exit_tag='0' * 32)
        self.request(403, **dict(self.record, preset='page'), **pair)
        for action in ('stop', 'start'):
            self.desktop.app.groups().action(dict(action=action, id=self.body['group']))
        self.request(403, **self.record, **pair)
        self.clock.now += 119
        self.assertEqual(self.request(200, **lookup), dict(one['delivery'], expires_in=1))
        self.clock.now += 1
        self.request(403, **lookup)
        self.request(403, **pair, feedback='unavailable')
        self.request(403, **self.record, **pair)
        self.assertEqual(len(self.server.tunnels), 2)

    def test_truncated_continuation_drops_previous_and_service_pause_wins(self):
        self.cli(0, *self.get, '--output', self.home / 'a.har', '--save-session', self.a)
        self.server.truncated = True
        report = self.cli(1, *self.get, '--output', self.home / 'b.har', '--session-file', self.a,
                          '--save-session', self.b)
        self.assertFalse(report['session_saved'])
        self.assertFalse(self.b.exists())
        self.cli(2, '--session-file', self.a)
        self.server.truncated = False
        self.server.status = 403
        self.assertEqual(set(self.request(200, **self.record)), {'log'})
        self.server.status = 200
        ok = self.request(200, **self.record)
        self.server.delay = '1350'
        self.assertEqual(set(self.request(200, **self.record)), {'log'})
        result = self.request(200, client_session=ok['client_session'], delivery_id=ok['delivery']['delivery_id'],
                              feedback='unavailable')
        self.assertEqual(result, dict(paused=True, retry_after=1350))
        self.assertEqual(len(self.server.tunnels), 5)

    def test_refuse_unsafe_modes_and_missing_permissions_before_contact(self):
        self.cli(2, *self.get, '--output', self.a, '--save-session', self.a)
        self.cli(2, *self.get, '--output', self.a, '--save-session', self.b, '--timeline')
        self.cli(2, *self.get, '--output', self.a, '--save-session', self.b, '--report-unavailable')
        self.a.write_text('{"client_session":"bad","delivery_id":"bad"}')
        self.a.chmod(0o600)
        self.cli(2, '--session-file', self.a)
        self.cli(2, *self.get, '--output', self.b, '--save-session', self.a)
        self.request(400, **self.record, request_receipt=True)
        self.request(400, **self.record, client_session='a' * 64)
        self.request(400, **self.record, delivery_id='a' * 32)
        self.request(400, **self.record, include_exit_ip=True)
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='0'):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
        self.request(403, **self.record)
        self.assertFalse(self.server.tunnels)
