"""Explicit terminal disclosure of one signed delivery, with loopback only."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.sites import owner_fetch_cli
from tests.sites import test_retention203 as sessions


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class DeliveryCLI(unittest.TestCase):
    cli = sessions.PrivateDelivery.cli

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_UPSTREAM='1'))
        sessions.PrivateDelivery.setUp(self)
        self.file = self.home / 'first.har'
        self.first = self.cli(0, *self.get, '--output', self.file, '--save-session', self.a)
        self.lookup = ['--session-file', self.a, '--include-upstream']

    def test_session_lookup_reuses_real_tunnel_and_never_repeats_the_page(self):
        port = self.server.server_port
        expected = dict(endpoint_id=db.endpoint_id(f'http://127.0.0.1:{port}'),
                        host='127.0.0.1', protocol='http', port=port)
        self.assertEqual(self.cli(0, *self.lookup), dict(self.first['delivery'], current=True, upstream=expected))
        self.assertNotIn('upstream', self.cli(0, '--session-file', self.a))
        self.assertNotIn(expected['endpoint_id'], self.file.read_text() + self.a.read_text())
        self.assertEqual(len(self.server.requests), 1)
        self.cli(0, *self.get, '--session-file', self.a, '--output', self.home / 'b.har', '--save-session', self.b)
        self.assertIn('403', self.cli(2, *self.lookup))
        self.assertEqual(self.cli(0, '--session-file', self.b, '--include-upstream')['upstream'], expected)
        self.clock.now += 120
        self.assertIn('403', self.cli(2, '--session-file', self.b, '--include-upstream'))
        self.assertEqual(len(self.server.requests), 2)

    def test_rejects_mixed_operations_and_untrusted_responses(self):
        with patch.object(owner_fetch_cli, '_post', side_effect=AssertionError('unexpected request')):
            for extra in (['--report-unavailable'], ['--confirm-get'], ['--save-session', self.b],
                          ['--save-receipt', self.b], ['--output', self.b]):
                self.cli(2, *self.lookup, *extra)
        pair = json.loads(self.a.read_text())
        row = dict(host='::1', port=443, protocol='https', endpoint_id=db.endpoint_id('https://[::1]:443'))
        response = dict(self.first['delivery'], delivery_id=pair['delivery_id'], upstream=row)
        for upstream in (dict(row, password='PRIVATE'), dict(row, port=True), dict(row, protocol='file'),
                         dict(row, host='user:PRIVATE@localhost'), dict(row, endpoint_id='fake'), None):
            data = json.dumps(dict(response, upstream=upstream)).encode()
            with patch.object(owner_fetch_cli, '_post', return_value=(data, 0)):
                self.assertNotIn('PRIVATE', self.cli(2, *self.lookup))
        self.assertEqual(owner_fetch_cli._checked_endpoint(row), row)
        self.assertEqual(len(self.server.requests), 1)
