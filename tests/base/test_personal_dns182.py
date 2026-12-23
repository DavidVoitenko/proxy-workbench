"""Desktop owner route and a real private gateway. Synthetic loopback DoH and DoT only."""
import asyncio
import json
import shutil
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from tests.network.dns import test_gateway_dns169 as fixture
from tests.support import web_support


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DesktopDNS(unittest.TestCase):
    free_port = staticmethod(fixture.GatewayDNS.free_port)
    serve = fixture.GatewayDNS.serve
    answers = staticmethod(fixture.GatewayDNS.answers)
    select_dns = fixture.GatewayDNS.select_dns

    def setUp(self):
        fixture.GatewayDNS.setUp(self)  # includes the offline guard and blocks system DNS
        self.web = web_support.ServerFixture(self.data)
        self.addCleanup(self.web.close)
        self.web.app.personal._factory = lambda: None
        self.post(dict(password=fixture.broker.PASSWORD), route='vault-unlock')
        self.folder = self.data / 'dns-lab'
        self.folder.mkdir(mode=0o700)

    def post(self, payload, status=200, route='dns-gateway'):
        response = self.web.client.post('/api/personal/' + route, json=payload)
        self.assertEqual(response.status_code, status, response.text)
        for marker in ('local-test-secret', fixture.broker.PASSWORD, str(self.data), 'BEGIN CERTIFICATE'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def install(self, transport):
        self.select_dns(transport)
        for path, target in ((self.source, 'device.yaml'), (self.saved, 'gateway.json'), (self.ca_file, 'lab-ca.pem')):
            shutil.copy(path, self.folder / target)
        account, = self.post(dict(action='status'))['accounts']
        self.assertEqual(account['id'], self.select[1])
        self.request = dict(action='preview', ids=[account['id']], expected_accesses=[['file', account['revision']]],
                            binding_sha256=json.loads(self.saved.read_bytes())['binding_sha256'])

    def approve(self):
        reply = self.post(self.request)
        self.assertEqual(reply['candidate']['server'], self.server.address)
        return dict(self.request, action='start', review=reply['review'], confirm=True, confirm_dns=True)

    def test_exact_consent_and_current_inputs(self):
        self.install('dot')
        for change in (dict(path='/denied'), dict(ca_file='lab-ca.pem'), dict(expected_accesses=[['file', True]]),
                       dict(binding_sha256='0'*64), dict(ids=[]), dict(ids=self.request['ids'] * 2)):
            self.post(dict(self.request, **change), 400)
        for change in (dict(confirm_dns=1), dict(confirm=False), dict(review='wrong'),
                       dict(expected_accesses=[['file', 999]]), dict(binding_sha256='0'*64)):
            self.post(dict(self.approve(), **change), 400)
        self.post(self.approve(), 400, route='connect')
        request = self.approve()
        self.post({}, route='vault-lock')
        self.post(dict(password=fixture.broker.PASSWORD), route='vault-unlock')
        self.post(request, 400)
        for name in ('device.yaml', 'gateway.json', 'lab-ca.pem'):
            request = self.approve()
            path = self.folder / name
            original = path.read_bytes()
            path.write_bytes(original + b'!')
            self.post(request, 400)
            path.write_bytes(original)
            self.post(request, 400)
        self.assertIsNone(self.post({}, route='listener-status')['listener'])
        self.assertEqual(self.server.received, [])

    def test_https_dns_upstream_and_no_fallback_after_change(self):
        self.assertIn('/dns-gateway.js', self.web.client.get('/').text)
        self.assertIn('/api/personal/dns-gateway', self.web.client.get('/dns-gateway.js').text)
        self.install('doh')
        request = self.approve()
        active = self.post(request)['active']
        self.assertEqual(self.post(dict(action='status'))['active'], active)
        self.assertEqual(self.server.received, [])
        self.assertTrue(active['current'])
        port = int(active['url'].rsplit(':', 1)[1])
        original = asyncio.open_connection
        calls = []

        async def redirect(host, upstream_port, **kwargs):
            calls.append((host, upstream_port))
            return await original('127.0.0.1', self.upstream.getsockname()[1], **kwargs)

        with patch.object(asyncio, 'open_connection', redirect):
            for expected in (200, 502):
                if expected == 502:
                    (self.folder / 'gateway.json').write_bytes(b'{}')
                    self.assertFalse(self.post(dict(action='status'))['active']['current'])
                with socket.create_connection(('127.0.0.1', port), timeout=5) as client:
                    client.sendall(b'GET http://service.invalid/ HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
                    if expected == 200:
                        with self.upstream.accept()[0] as peer:
                            peer.settimeout(3)
                            with peer.makefile('rb') as lines:
                                while (line := lines.readline()) and line != b'\r\n':
                                    pass
                            peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK')
                    with client.makefile('rb') as lines:
                        self.assertTrue(lines.read().startswith(f'HTTP/1.1 {expected}'.encode()))
        self.assertEqual(calls, [(fixture.PUBLIC, self.upstream.getsockname()[1])])
        self.assertEqual([msg.question for msg in self.server.received],
                         [(fixture.NAME, 1, 1), (fixture.NAME, 28, 1)])
        self.post(dict(action='stop', listener='wrong', confirm=True), 400)
        self.assertTrue(self.post(dict(action='stop', listener=active['listener'], confirm=True))['stopped'])
        self.post(request, 400)
        self.assertIsNone(self.post({}, route='listener-status')['listener'])
