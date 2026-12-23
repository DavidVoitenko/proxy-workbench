"""Private one-GET HAR via the desktop, a running group and a loopback-only TLS origin."""
import base64
import os
import ssl
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites.regions import har_report_compare
from proxy_workbench.sites import owner_fetch, owner_fetch_har, web_bot_auth
from proxy_workbench.sites.regions.redirect_compare import write_new_file
from tests.proxies.providers import test_exit_sample_tls as tls_fixture
from tests.sites import test_owner_fetch_integrated as integrated
from tests.sites import test_web_bot_https as wire


SETTING = 'PROXY_WORKBENCH_FETCH_HAR'
BODY = b'private-body-171'


class _Origin(tls_fixture._QuietHandler):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append((self.path, dict(self.headers)))
            policy = self.headers.policy.clone(linesep='\r\n', max_line_length=None)
            self.server.sent_size = len(self.raw_requestline) + len(self.headers.as_bytes(policy=policy))
            status, body = self.server.answers.pop(0)
        if not status:
            self.close_connection = True
            return
        time.sleep(.015)
        self.send_response(status, 'private-reason')
        self.send_header('Location', 'https://private.example.test/other?secret')
        self.send_header('Set-Cookie', 'secret-cookie=private')
        self.send_header('X-Workbench-Client-IP', '192.0.2.77')
        self.send_header('Content-Type', 'text/private')
        self.send_header('Content-Length', str(len(body) + (1 if body == b'truncated' else 0)))
        self.send_header('Connection', 'close')
        self.end_headers()
        time.sleep(.015)
        self.wfile.write(body)


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerHAR(unittest.TestCase):
    post = integrated.LiveGroupFetch.post

    def start(self, setting='1'):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_MAX_RETRIES='2',
                                    PROXY_WORKBENCH_FETCH_EXIT_IP='1'))
        if setting is None:
            os.environ.pop(SETTING, None)
        else:
            os.environ[SETTING] = setting
        self.enterContext(patch.object(tls_fixture, '_EchoHandler', _Origin))
        integrated.LiveGroupFetch.setUp(self)
        self.server.answers = [(200, BODY)]

    def entry(self, reply):
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        self.assertLessEqual(len(reply.content), owner_fetch_har.MAX_HAR_BYTES)
        self.assertEqual(set(reply.json()), {'log'})
        log = reply.json()['log']
        self.assertEqual(log['version'], '1.2')
        entry, = log['entries']
        self.assertEqual(entry['request']['url'], 'https://owner.invalid/')
        self.assertEqual(entry['request']['method'], 'GET')
        self.assertEqual(entry['request']['bodySize'], 0)
        self.assertEqual(entry['request']['queryString'], [])
        self.assertEqual(entry['response']['redirectURL'], '')
        self.assertEqual(entry['response']['statusText'], '')
        self.assertNotIn('text', entry['response']['content'])
        for side in ('request', 'response'):
            self.assertEqual(entry[side]['headers'], [])
            self.assertEqual(entry[side]['cookies'], [])
        _, sent = self.server.requests[-1]
        headers = {k.lower(): v for k, v in sent.items()}
        for secret in ('private', 'secret', 'example.test', '/ready', self.capability, self.body['group'],
                       '127.0.0.1', '192.0.2.77', str(self.home), base64.b64encode(BODY).decode(),
                       self.directory['keys'][0]['kid'], *(headers[k] for k in wire.SIGNATURE_HEADERS)):
            self.assertNotIn(secret, reply.text)
        return entry

    def test_double_opt_in_and_normal_response(self):
        self.start(None)
        os.environ[SETTING] = '1'
        self.assertEqual(self.post(record_har=True).status_code, 403)
        self.assertFalse(self.server.tunnels)
        self.assertEqual(self.post(record_har=False).json()['body_base64'], base64.b64encode(BODY).decode())

    def test_scope_and_recording_options_checked_before_contact(self):
        self.start()
        self.assertEqual(self.desktop.client.post('/api/fetch', headers={'X-Workbench-Token': ''},
                                                  json=dict(self.body, record_har=True)).status_code, 403)
        for value in (0, 1, None, 'true', [], {}):
            self.assertEqual(self.post(record_har=value).status_code, 400)
        for options in (dict(retries=1), dict(include_exit_ip=True), dict(output='private')):
            self.assertEqual(self.post(record_har=True, **options).status_code, 400)
        for options in (dict(group='f' * 16), dict(url=self.target + '/secret'), dict(url=self.target + '?token')):
            self.assertEqual(self.post(record_har=True, **options).status_code, 403)
        self.assertEqual(self.post(record_har=True, country='US').status_code, 409)
        self.assertFalse(self.server.tunnels)
        self.assertEqual(self.post().json()['body_base64'], base64.b64encode(BODY).decode())

    def test_one_signed_get_and_offline_comparison(self):
        self.start()
        self.server.answers.append((302, BODY))
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as client:
            reply = client.post('/api/fetch', headers={'X-Workbench-Fetch-Token': self.capability},
                                json=dict(self.body, record_har=True))
        entry = self.entry(reply)
        self.assertEqual(entry['_result'], 'success')
        self.assertEqual(entry['response']['status'], 200)
        self.assertEqual(entry['response']['content']['size'], len(BODY))
        self.assertEqual(entry['response']['bodySize'], len(BODY))
        self.assertEqual(entry['request']['headersSize'], self.server.sent_size)
        self.assertEqual(len(self.server.tunnels), 1)
        (path, fields), = self.server.requests
        self.assertEqual(path, '/ready')
        self.assertNotIn(self.capability, repr(fields))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
        timings = entry['timings']
        self.assertEqual(timings['dns'], -1)
        self.assertGreater(timings['ssl'], 0)
        self.assertGreater(timings['connect'], timings['ssl'])
        self.assertGreater(timings['send'], 0)
        self.assertGreater(timings['wait'], 10)
        # A buffered read can deliver headers and payload together.
        self.assertGreater(timings['receive'], 0)
        self.assertGreater(timings['wait'] + timings['receive'], 20)
        self.assertAlmostEqual(entry['time'], sum(timings[k] for k in ('connect', 'send', 'wait', 'receive')),
                               delta=.003)
        before, after = self.home / 'before.har', self.home / 'after.har'
        write_new_file(before, reply.text)
        redirect = self.post(record_har=True)
        self.assertEqual(self.entry(redirect)['_result'], 'redirect')
        write_new_file(after, redirect.text)
        report = har_report_compare.compare(before, after, ['owner.invalid'])
        self.assertEqual(report['totals']['status_changes'], 1)
        self.assertEqual(report['totals']['missing_time_pairs'], 0)
        self.assertEqual(report['after']['broken_chains'], 1)
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(len(self.server.tunnels), 2)
        self.assertFalse(list((self.home / 'desktop').rglob('*.har')))

    def test_lost_group_discards_even_a_failure_recording(self):
        self.start()
        self.server.answers = [(200, BODY), (0, BODY)]
        manager = self.desktop.app.groups()
        verify = manager.verify_listener_binding
        for expected in (1, 2):
            def still_current(bound):
                return len(self.server.requests) < expected and verify(bound)

            with patch.object(manager, 'verify_listener_binding', side_effect=still_current):
                reply = self.post(record_har=True)
                self.assertEqual(reply.status_code, 409)
                self.assertEqual(reply.json(), {'code': 'group_changed'})
                self.assertEqual(len(self.server.requests), expected)

    def test_no_invented_entry_on_tls_failure(self):
        self.start()
        with patch.object(ssl, 'create_default_context', return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.assertEqual(self.post(record_har=True).json(), {'code': 'fetch_failed'})
        self.assertEqual(len(self.server.tunnels), 1)
        self.assertFalse(self.server.requests)

    def test_incomplete_and_failed_samples_and_pause(self):
        self.start()
        cases = [(0, BODY, 'fetch_failed', 0), (200, b'truncated', 'fetch_failed', 9),
                 (200, b'x' * (owner_fetch.MAX_BODY + 1), 'too_large', 0), (429, BODY, 'http_error', 0)]
        self.server.answers = [(status, body) for status, body, _, _ in cases]
        for status, body, outcome, received in cases:
            with self.subTest(status=status, outcome=outcome):
                entry = self.entry(self.post(record_har=True))
                self.assertEqual(entry['_result'], outcome)
                self.assertEqual(entry['response']['status'], status)
                self.assertEqual(entry['response']['bodySize'], -1)
                self.assertEqual(entry['response']['_receivedBytes'], received)
        self.assertEqual(self.post(record_har=True).json(), {'code': 'service_pause'})
        self.assertEqual(len(self.server.requests), len(cases))
        self.assertEqual(len(self.server.tunnels), len(cases))
