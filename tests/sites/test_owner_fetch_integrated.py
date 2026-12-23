"""Authenticated desktop POST through a live group, CONNECT and a synthetic TLS origin."""
from contextlib import closing
import base64
import hashlib
import httpx
import os
import socket
import ssl
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_ports
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.sites import web_bot_auth, web_bot_keys
from tests.sites import test_web_bot_https as wire
from tests.support.gateway_support import write_export
from tests.support.web_support import ServerFixture


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class LiveGroupFetch(unittest.TestCase):
    def setUp(self):
        wire.WebBotHTTPS.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        data = self.home / 'desktop'
        write_export(data, ['http://127.0.0.1:%s' % self.server.server_port], country='DE')
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
            with closing(group_ports.GroupPorts(data)) as manager:
                group, = manager.action(dict(action='save', name='Fetch', country='DE', port=port))['groups']
            key = self.home.resolve() / 'owner.pem'
            self.directory = web_bot_keys.directory(web_bot_keys.generate(key))
            self.target = wire.ORIGIN + '/ready'
            self.body = dict(group=group['id'], url=self.target, country='DE', retries=0)
            self.capability = 'pwb_fetch_' + '1a' * 32
            digest = hashlib.sha256(self.capability.encode()).hexdigest()
            self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=self.target,
                                        PROXY_WORKBENCH_FETCH_TOKEN_SHA256=digest,
                                        PROXY_WORKBENCH_FETCH_KEY=str(key), PROXY_WORKBENCH_FETCH_AGENT=wire.AGENT,
                                        PROXY_WORKBENCH_FETCH_GROUP=group['id']))
            self.desktop = self.enterContext(closing(ServerFixture(data)))
            groups = self.desktop.app.groups()
        groups.action(dict(action='start', id=group['id']))
        self.enterContext(patch.object(ssl, 'create_default_context', return_value=ssl.create_default_context(cafile=self.ca)))

    def post(self, **changes):
        return self.desktop.client.post('/api/fetch', json={**self.body, **changes})

    def test_signed_get_and_service_pause(self):
        self.server.answers = [(200, b'{"ok":true}'), (429, b'private')]
        self.assertEqual(self.post(country='US').json()['code'], 'group_unavailable')
        self.assertFalse(self.server.tunnels)
        reply = self.post()
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(base64.b64decode(reply.json()['body_base64']), b'{"ok":true}')
        self.assertEqual(self.post().json(), dict(status=429, headers={}, body_base64='', bytes=0))
        paused = self.post()
        self.assertEqual(paused.status_code, 429)
        self.assertEqual(paused.json()['code'], 'service_pause')
        self.assertFalse(self.server.status_requests)
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (2, 2))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for path, fields in self.server.tunnels:
            self.assertEqual(path, 'echo.example.test:443')
            self.assertTrue(wire.SIGNATURE_HEADERS.isdisjoint(k.lower() for k in fields))
            self.assertNotIn('proxy-authorization', {k.lower() for k in fields})
        for path, fields in self.server.requests:
            self.assertEqual(path, '/ready')
            self.assertNotIn(wire.PROXY_AUTH, repr(fields))
            self.assertEqual(verifier.verify('GET', self.target, list(fields.items())), self.directory['keys'][0]['kid'])

    def test_stopped_group_does_not_fall_back(self):
        self.desktop.app.groups().action(dict(action='stop', id=self.body['group']))
        self.assertEqual(self.post().json()['code'], 'group_unavailable')
        self.assertFalse(self.server.tunnels)

    def test_scoped_client_cannot_access_other_routes_or_forward_its_credential(self):
        client = self.enterContext(httpx.Client(base_url=self.desktop.client.base_url, trust_env=False))
        header = 'X-Workbench-Fetch-Token'
        auth = {header: self.capability}
        for path, headers in (('/api/fetch', {}), ('/api/fetch', {header: self.capability[:-1] + 'f'}),
                              ('/api/fetch', list(auth.items()) * 2),
                              ('/api/fetch', {**auth, 'Origin': str(client.base_url).rstrip('/')}),
                              ('/api/fetch', {**auth, 'X-Workbench-Token': self.desktop.app.token}),
                              ('/api/fetch?url=x', auth), ('/api/group-ports', auth), ('/api/personal/list', auth)):
            response = client.post(path, headers=headers, json=self.body)
            self.assertEqual(response.status_code, 403, path)
            self.assertNotIn(self.capability, response.text)
        self.assertEqual(client.get('/api/state', headers=auth).status_code, 403)
        self.assertFalse(self.server.tunnels)
        response = client.post('/api/fetch', headers=auth, json=self.body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['status'], 200)
        for record in (self.server.tunnels, self.server.requests):
            self.assertEqual(len(record), 1)
            self.assertNotIn(self.capability, repr(record))
            self.assertNotIn(header.lower(), repr(record).lower())

    def test_curl_header_file_with_ready_group(self):
        import json
        import shutil
        import subprocess
        curl = shutil.which('curl')
        if not curl:
            self.skipTest('curl unavailable')
        header = self.home / 'fetch.header'
        with header.open('x', encoding='ascii') as stream:
            header.chmod(0o600)
            stream.write('X-Workbench-Fetch-Token: ' + self.capability + '\n')
        target = str(self.desktop.client.base_url.join('/api/fetch'))
        self.assertTrue(target.startswith('http://127.0.0.1:'))
        reply = subprocess.run([curl, '-q', '--noproxy', '*', '--silent', '--fail', '--max-time', '10',
                                '--header', '@' + str(header), '--header', 'Content-Type: application/json',
                                '--data', json.dumps(self.body), target], timeout=15, capture_output=True)
        self.assertEqual(reply.returncode, 0)
        self.assertEqual(base64.b64decode(json.loads(reply.stdout)['body_base64']), b'{"ok":true}')
        self.assertNotIn(self.capability, repr(self.server.requests))
