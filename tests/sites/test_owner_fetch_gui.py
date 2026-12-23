"""The desktop owner fetch route uses only a pre-authorized, live group binding."""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.gateway import group_ports
from proxy_workbench.sites import owner_fetch, web_bot_auth, web_bot_keys
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


ROUTE = '/api/fetch'
ORIGIN = 'https://owner.example.test'
URL = ORIGIN + '/status'
AGENT = 'https://agent.example.test/.well-known/http-message-signatures-directory'
GROUP = '0123456789abcdef'
REQUEST = dict(url=URL, group=GROUP)
REPLY = dict(status=200, headers={'content-type': 'text/plain'}, body_base64='T0s=', bytes=2)


class OwnerFetchGUI(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.dict(os.environ))
        for name in tuple(os.environ):
            if name.startswith('PROXY_WORKBENCH_FETCH_'):
                del os.environ[name]
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.key_path = self.home / 'private-marker.pem'
        self.fetch = self.enterContext(patch.object(owner_fetch, 'fetch', autospec=True, return_value=REPLY))

    def start(self, *, enabled=True):
        if enabled:
            if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
                self.skipTest('private key storage requires POSIX file permissions')
            private = web_bot_keys.generate(self.key_path)
            self.directory = web_bot_keys.directory(private)
            os.environ.update(PROXY_WORKBENCH_FETCH_URL=URL, PROXY_WORKBENCH_FETCH_AGENT=AGENT,
                              PROXY_WORKBENCH_FETCH_KEY=str(self.key_path), PROXY_WORKBENCH_FETCH_GROUP=GROUP)
        server = self.enterContext(closing(ServerFixture(self.home)))
        self.client = server.client
        self.binding = group_ports.ListenerBinding(group_id=GROUP, group_name='Private group',
                                                   host='127.0.0.1', port=18346, route_binding='b' * 32,
                                                   listener=object(), config_stamp=object())
        self.groups = Mock(spec=['fetch_binding', 'verify_listener_binding'])
        self.groups.fetch_binding.return_value = self.binding
        self.groups.verify_listener_binding.side_effect = lambda expected: expected == self.binding
        self.enterContext(patch.object(server.app, 'groups', return_value=self.groups))

    def post(self, **kwargs):
        response = self.client.post(ROUTE, **kwargs)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        if response.status_code >= 400:
            for marker in ('example.test', 'private-marker', str(self.home), 'PRIVATE KEY', 'Private group',
                           'Signature-Input', 'Traceback', 'T0s='):
                self.assertNotIn(marker, response.text)
            if self.key_path.exists():
                self.assertFalse(self.key_path.read_text().splitlines()[1] in response.text)
        return response

    def test_disabled_without_operator_configuration(self):
        self.start(enabled=False)
        self.assertEqual(self.post(json=REQUEST).status_code, 404)
        self.fetch.assert_not_called()

    def test_approved_request_uses_group_port_and_owner_signer_once(self):
        self.start()
        for options in ({}, dict(country='DE', retries=0)):
            with self.subTest(options=options):
                self.fetch.reset_mock()
                self.groups.reset_mock()
                response = self.post(json=dict(REQUEST, **options))
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual({key: result[key] for key in REPLY}, REPLY)
                self.fetch.assert_called_once()
                arguments = self.fetch.call_args.kwargs
                self.assertEqual(arguments['port'], self.binding.port)
                signer = arguments['signer']
                verifier = web_bot_auth.Verifier(self.directory, agent=AGENT, origin=ORIGIN)
                self.assertTrue(verifier.verify('GET', URL, signer.headers('GET', URL)))
                self.groups.verify_listener_binding.assert_called_with(self.binding)
                if options:
                    self.groups.fetch_binding.assert_called_with(GROUP, country='DE')

    def test_token_and_request_scope_are_checked_before_fetch(self):
        self.start()
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.example.test'}):
            self.assertEqual(self.post(json=REQUEST, headers=headers).status_code, 403)
        for payload in (dict(url=URL), dict(group=GROUP), dict(REQUEST, group='a' * 16),
                        dict(REQUEST, url=URL + '?extra=private-marker'),
                        dict(REQUEST, url=ORIGIN + '/elsewhere'), dict(REQUEST, url='https://other.example.test/status'),
                        dict(REQUEST, retries=1), dict(REQUEST, retries=False), dict(REQUEST, port=18346),
                        dict(REQUEST, headers={'X-Test': 'private-marker'})):
            with self.subTest(payload=payload):
                self.assertIn(self.post(json=payload).status_code, range(400, 500))
        self.fetch.assert_not_called()

    def test_duplicate_fields_cannot_override_the_request(self):
        self.start()
        for key, value in (('url', 'https://other.example.test/status'), ('group', 'f' * 16), ('retries', 1)):
            body = json.dumps({key: value})[:-1] + ',' + json.dumps(dict(REQUEST, retries=0))[1:]
            reply = self.post(content=body.encode(), headers={'Content-Type': 'application/json'})
            self.assertIn(reply.status_code, range(400, 500))
        self.fetch.assert_not_called()

    def test_timeout_does_not_retry(self):
        self.start()
        self.fetch.side_effect = owner_fetch.OwnerFetchError('timeout')
        self.assertIn(self.post(json=REQUEST).status_code, range(400, 600))
        self.fetch.assert_called_once()

    def test_replaced_binding_discards_the_received_body(self):
        self.start()

        def replace_listener(*args, **kwargs):
            self.groups.verify_listener_binding.side_effect = None
            self.groups.verify_listener_binding.return_value = False
            return REPLY

        self.fetch.side_effect = replace_listener
        self.assertIn(self.post(json=REQUEST).status_code, range(400, 600))
        self.fetch.assert_called_once()
        self.groups.verify_listener_binding.assert_called_with(self.binding)
