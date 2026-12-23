"""Reproduce the v3 public examples through Desktop and verified loopback HTTPS."""
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import exit_screen, server as gateway
from proxy_workbench.desktop.updates import version_notice
from tests.vpn import test_dualstack152
from tests.gateway import test_exitscreen208
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


# Relevant fields from https://proxycheck.io/api/#test_console_v3, 24-June-2026,
# read 2026-12-18. These are dummy examples, never current claims about addresses.
# Test Addresses IDs 3..11 in order, Status Code 1. No flag toggles.
# (address, proxy, compromised, anonymous, vpn, hosting, risk, confidence, override)
CASES = (
    ('98.75.2.4', False, False, False, False, True, 33, 100, None),
    ('8.8.8.8', False, False, False, False, False, 0, 100, None),
    ('37.60.48.2', False, False, True, True, True, 50, 98, None),
    ('185.59.221.75', False, True, True, True, True, 100, 95, None),
    ('1.10.176.179', True, False, True, False, False, 100, 100, None),
    ('5.6.27.1', False, False, False, False, False, 0, 100, {'whitelist': [{'address': '5.6.27.1'}]}),
    ('5.6.27.2', False, False, False, False, False, 0, 100, {'whitelist': [{'range': '5.6.27.0/24'}]}),
    ('5.6.27.3', False, False, False, False, False, 0, 100, {'whitelist': [{'asn': 'AS6805'}]}),
    ('5.6.27.4', False, False, True, False, False, 100, 100, {'blacklist': [{'address': '5.6.27.4'}]}),
)
PROXY = CASES[4][0]


def console(number):
    ip, proxy, compromised, anonymous, vpn, hosting, risk, confidence, override = CASES[number - 3]
    marks = dict(proxy=proxy, compromised=compromised, anonymous=anonymous, vpn=vpn, hosting=hosting,
                 risk=risk, confidence=confidence, scraper=False, tor=False)
    if override:
        marks['detections_modified_by'] = override
    history = None
    if number in (5, 6, 7):
        history = dict(delisted=False, delist_datetime='2025-11-22T23:07:46Z')
        marks['last_seen'] = '2025-11-20T23:07:46Z'
    return {'status': 'ok', ip: dict(detections=marks, detection_history=history)}


class Replay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.lab.requests.append((self.path, None))
        self.reply({'ip': PROXY})

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        self.server.lab.requests.append((self.path, body))
        self.reply(self.server.lab.report)

    def reply(self, report):
        body = json.dumps(report).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class PublicExamples(unittest.TestCase):
    publish = test_exitscreen208.ScreenTests.publish
    token = test_exitscreen208.ScreenTests.token
    post = test_exitscreen208.ScreenTests.post
    upstream = test_exitscreen208.ScreenTests.upstream
    request = test_exitscreen208.ScreenTests.request

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.requests = []
        self.sequence = 0

        root = issue('Temporary replay CA')
        leaf = issue('Loopback', root, is_ca=False)
        ca, chain = self.home / 'ca.pem', self.home / 'leaf.pem'
        ca.write_bytes(pem(root))
        chain.write_bytes(pem(leaf) + private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain)
        replay = test_dualstack152.DualStack.listen(self, Replay, tls=context)
        base = f'https://127.0.0.1:{replay.server_port}'
        self.enterContext(patch.dict(os.environ, SSL_CERT_FILE=str(ca)))
        self.enterContext(patch.multiple(exit_screen, _LOOKUP=base + '/v3/?tag=0', _ECHO=base + '/echo'))

    def check_exit(self):
        return self.post('risk-exit', token=self.token(), consent=True)

    def test_console_vectors_against_fresh_publications(self):
        # Replay within the historical active interval, then at the expiry boundary.
        expected = ('clear', 'clear', 'clear', 'compromised', 'proxy', 'unknown', 'unknown', 'unknown', 'unknown')
        with patch.object(exit_screen, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat('2025-11-21T00:00:00Z')
            for number, finding in enumerate(expected, 3):
                with self.subTest(number=number):
                    ip = CASES[number - 3][0]
                    self.publish([('http://127.0.0.1:8080', ip)])
                    self.report = console(number)
                    self.assertEqual(self.check_exit(), dict(ok=True, finding=finding, family=4, paused=False))
                    self.assertEqual(self.requests.pop(), ('/v3/?tag=0', b'ips=' + ip.encode()))
            # Console ID 7, Status Code 3, still a successful single-address response.
            self.report = console(7)
            self.report.update(status='warning', message='You are within 10% of your query limit for the day.')
            self.assertEqual(self.post('risk-self', consent=True)['finding'], 'proxy')
            self.assertEqual(self.requests, [('/echo', None), ('/v3/?tag=0', b'ips=' + PROXY.encode())])
            clock.now.return_value = datetime.fromisoformat('2025-11-22T23:07:46Z')
            self.report[PROXY]['last_updated'] = '2026-12-17T23:29:50Z'
            self.assertEqual(self.post('risk-self', consent=True)['finding'], 'unknown')
            self.report.pop('message')
            self.assertFalse(self.post('risk-self', consent=True)['ok'])

    def test_only_active_dual_signal_pauses_the_right_exit(self):
        # The provider's v3 launch post describes this dashboard combination.
        # The envelope, dates and contradictory cases below are synthetic.
        upstream = self.upstream(b'test')
        self.publish([(upstream, PROXY)])
        listener = self.enterContext(closing(gateway.Background(self.home, port=0)))
        self.report = {'status': 'ok', PROXY: {'detections': dict(
            proxy=True, compromised=True, anonymous=True, vpn=True, hosting=True)}}
        for history in (dict(delisted=True), dict(delisted=False, delist_datetime='bad'),
                        dict(anonymous=dict(delisted=False, date='2001-01-01T00:00:00Z')),
                        dict(anonymous=dict(delisted=True, date=None))):
            self.report[PROXY]['detection_history'] = history
            self.assertEqual(self.check_exit(), dict(ok=True, finding='unknown', family=4, paused=False))
        self.report[PROXY]['detection_history'] = dict(anonymous=dict(delisted=False, date='2099-01-01T00:00:00Z'))
        self.assertEqual(self.post('risk-self', consent=True), dict(ok=True, finding='flagged', family=4, paused=False))
        self.assertIn(b' 200 ', self.request(listener.port))
        self.assertEqual(self.check_exit(), dict(ok=True, finding='flagged', family=4, paused=True))
        self.assertIn(b' 502 ', self.request(listener.port))
        self.report = console(7)
        self.assertTrue(self.check_exit()['paused'])
        self.publish([(upstream, CASES[0][0])])
        self.assertIn(b' 200 ', self.request(listener.port, '/status'))  # refresh the gateway snapshot
        self.assertIn(b' 200 ', self.request(listener.port))
