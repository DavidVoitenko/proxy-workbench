"""Authenticated local fetch through a live group and synthetic TLS refusals."""

import base64
from email.utils import formatdate
import os
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch
from tests.proxies.providers import test_exit_sample_tls as tls_fixture
from tests.sites import test_owner_fetch_integrated as integrated


class _Origin(tls_fixture._QuietHandler):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append(self.path)
            status = self.server.status
        self.send_response(status)
        for value in self.server.delays:
            self.send_header('Retry-After', value)
        body = b'private-fragment' if self.server.truncated or status != 200 else b'complete'
        self.send_header('Content-Length', str(len(body) + int(self.server.truncated)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)


class _Clock:
    # Scoped to the owner cooldown. TLS, the signature and the live gateway
    # retain real clocks, so no sleeps or changes to the machine are needed.
    now = 1_800_000_000

    def time(self):
        return self.now

    def monotonic(self):
        return self.now


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerFetchPause(unittest.TestCase):
    post = integrated.LiveGroupFetch.post

    def setUp(self):
        self.enterContext(patch.object(tls_fixture, '_EchoHandler', _Origin))
        integrated.LiveGroupFetch.setUp(self)
        self.server.status = 200
        self.server.delays = ()
        self.server.truncated = False
        self.clock = self.enterContext(patch.object(owner_fetch, 'time', _Clock()))

    def assert_visits(self, count):
        self.assertEqual(self.server.requests, ['/ready'] * count)
        self.assertEqual(len(self.server.tunnels), count)

    def check_pause(self, status, delays, seconds):
        self.server.status, self.server.delays = status, delays
        # The refusal headers are complete but the connection closes early.
        self.server.truncated = True
        first = self.post()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), dict(status=status, headers={}, body_base64='', bytes=0))
        self.assert_visits(1)

        self.server.status, self.server.delays = 200, ()
        self.server.truncated = False
        for elapsed in (0, seconds - 1):
            self.clock.now = _Clock.now + elapsed
            paused = self.post()
            self.assertEqual(paused.status_code, 429, paused.text)
            self.assertEqual(paused.json(), {'code': 'service_pause'})
            self.assert_visits(1)

        self.clock.now += 1
        recovered = self.post()
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(base64.b64decode(recovered.json()['body_base64']), b'complete')
        self.assert_visits(2)

    def test_numeric_retry_after_survives_truncated_429(self):
        self.check_pause(429, ['120'], 120)

    def test_date_retry_after_survives_truncated_503(self):
        self.check_pause(503, [formatdate(self.clock.now + 180, usegmt=True)], 180)

    def test_invalid_retry_after_keeps_minimum_pause(self):
        self.check_pause(503, ['private-invalid'], 60)

    def test_repeated_retry_after_observes_longest_delay(self):
        self.check_pause(429, ['120', '300', '90'], 300)

    def test_malformed_retry_after_does_not_hide_valid_date(self):
        self.check_pause(503, ['private-invalid', formatdate(self.clock.now + 240, usegmt=True)], 240)

    def test_truncated_success_never_returns_partial_data_or_retries(self):
        self.server.truncated = True
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertIn(response.json(), [{'code': 'fetch_failed'}, {'code': 'incomplete_body'}])
        self.assert_visits(1)
        self.server.truncated = False
        recovered = self.post()
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(base64.b64decode(recovered.json()['body_base64']), b'complete')
        self.assert_visits(2)
