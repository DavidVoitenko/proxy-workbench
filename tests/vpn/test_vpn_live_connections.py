"""One private snapshot and one close against a synthetic loopback HTTP server."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import gc
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from weakref import ref

from proxy_workbench.vpn import controller as ctl
from proxy_workbench.vpn.core import Bindings
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_controller import Core, FakeCore


FIRST = '12345678-1234-4a56-8bcd-0123456789ab'
SECOND = 'af234567-1234-4a56-bbcd-0123456789ab'


def flow(uid, network):
    return dict(id=uid, start='2026-01-03T11:31:25.123456789Z', upload=23, download=42,
                metadata=dict(network=network, process='Local App', processPath='/PRIVATE/config',
                              host='Service.invalid', inboundUser='PRIVATE-user', uid=12345678,
                              destinationIP='192.0.2.3', sourceIP='192.0.2.4', destinationPort='443'),
                rule='DomainSuffix', rulePayload='PRIVATE-rule', chains=['exit-' + 'e' * 64, 'PRIVATE-group'])


class LiveCore(FakeCore):
    def handle_one(self, method):
        if self.path == '/version':
            return super().handle_one(method)
        core = self.server.core
        auth = self.headers.get('Authorization')
        core.requests.append((method, self.path, auth is not None, self.headers.get('Content-Length'), b''))
        if auth != 'Bearer ' + core.secret:
            return self.reply(401, {'message': 'PRIVATE-auth'})
        if method == 'GET' and self.path == '/connections':
            return self.reply(200, core.snapshot)
        if method == 'DELETE' and self.path.startswith('/connections/'):
            if core.delete_status != 204:
                return self.reply(core.delete_status, {'message': 'PRIVATE-denied'},
                                  [('Location', '/connections')])
            rows = core.snapshot['connections']
            if core.behavior == 'remove':
                rows[:] = [row for row in rows if self.path != '/connections/' + row['id']]
            elif core.behavior == 'extra':
                rows.clear()
            return self.reply(204)
        return self.reply(404, {'message': 'PRIVATE-error'})

    def do_DELETE(self):
        self.handle_one('DELETE')


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires POSIX private modes')
class LiveConnectionTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.dict(os.environ, HTTP_PROXY='http://127.0.0.1:9', NO_PROXY=''))
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory.chmod(0o700)
        server = ThreadingHTTPServer(('127.0.0.1', 0), LiveCore)
        port = server.server_port
        self.bindings = Bindings(12345 if port != 12345 else 12346, port)
        self.core = server.core = Core(self.directory, self.bindings.secret)
        self.core.snapshot = dict(uploadTotal=100, downloadTotal=200,
                                  connections=[flow(FIRST, 'tcp'), flow(SECOND, 'udp')])
        self.core.delete_status = 204
        self.core.behavior = 'remove'
        thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.peers = []
        self.client = ctl.Controller(self.bindings, self.directory, self.owner)

    def owner(self, peer):
        self.peers.append(peer)
        return peer.remote_port == self.bindings.control_port

    def deletes(self):
        return [r[1] for r in self.core.requests if r[0] == 'DELETE']

    def private(self, text):
        for marker in ('PRIVATE', FIRST, SECOND, 'Service.invalid', 'service.invalid', 'Local App',
                       '192.0.2.', 'e' * 64, self.bindings.secret, str(self.directory)):
            self.assertNotIn(marker, text)

    def refused(self, code, call, *args, **kwargs):
        with self.assertRaises(ctl.ControllerError) as caught:
            call(*args, **kwargs)
        error = caught.exception
        self.assertEqual(error.code, code)
        self.private(str(error) + repr(error) + json.dumps(error.public()))

    def test_select_one_after_reorder_and_traffic_growth(self):
        first, second = self.client.connections()
        self.assertEqual((first.application, first.domain, first.rule, first.exit_id),
                         ('Local App', 'service.invalid', 'DomainSuffix', 'e' * 64))
        self.assertEqual(second.public(), dict(operation='live_connection', ok=True,
                                                network='udp', upload=23, download=42))
        counters = self.client.counters()
        self.assertEqual(counters, ctl.Counters(100, 200, 2))
        self.assertEqual(set(counters.public()), {'operation', 'ok', 'upload_total', 'download_total', 'connections'})
        self.private(repr((self.client, first, second, counters)) + json.dumps([first.public(), counters.public()]))
        rows = self.core.snapshot['connections']
        rows.reverse()
        rows[0]['upload'] += 100
        self.assertIsNone(self.client.close_connection(second, confirm=True))
        self.assertEqual(self.deletes(), ['/connections/' + SECOND])
        self.assertEqual([item['id'] for item in rows], [FIRST])
        self.assertEqual(len(self.peers), len(self.core.requests))
        self.assertEqual(self.core.requests[-1][:3], ('GET', '/connections', True))
        self.assertEqual(list(self.directory.iterdir()), [])
        for row in (first, second):
            self.refused('stale_connection', self.client.close_connection, row, confirm=True)
        self.assertEqual(len(self.deletes()), 1)

    def test_no_paths_credentials_or_unrecognized_names_in_display_fields(self):
        row = self.core.snapshot['connections'][0]
        row.update(rule='PRIVATE-rule', chains=['https://PRIVATE@bad.invalid'])
        row['metadata'].update(process='/PRIVATE/bin', host='https://PRIVATE@bad.invalid/path')
        first, _ = self.client.connections()
        self.assertEqual((first.application, first.domain, first.rule, first.exit_id), (None,) * 4)

    def test_controller_releases_private_rows_when_caller_discards_snapshot(self):
        rows = self.client.connections()
        previously_shown = ref(rows[0])
        del rows
        gc.collect()
        self.assertIsNone(previously_shown())
        self.assertEqual(self.deletes(), [])

    def test_requires_exact_current_object_and_explicit_confirmation(self):
        first, second = self.client.connections()
        other = ctl.Controller(self.bindings, self.directory, self.owner)
        foreign = other.connections()[0]
        before = len(self.core.requests)
        for choice in (foreign, replace(first), None, '', FIRST, '/connections', 0, [first, second], '*'):
            self.refused('stale_connection', self.client.close_connection, choice, confirm=True)
        for confirm in (False, None, 'yes', 1):
            self.refused('confirmation_required', self.client.close_connection, first, confirm=confirm)
        self.assertEqual(len(self.core.requests), before)
        self.client.connections()
        self.refused('stale_connection', self.client.close_connection, first, confirm=True)
        self.assertEqual(self.deletes(), [])

    def test_selection_expires_even_while_checking_delete_socket(self):
        with patch.object(ctl, 'time') as clock:
            clock.monotonic.return_value = 10
            first = self.client.connections()[0]
            clock.monotonic.return_value = 40
            self.refused('stale_connection', self.client.close_connection, first, confirm=True)

            def owner(peer):
                if len(self.core.requests) == 9:
                    clock.monotonic.return_value = 71
                return self.owner(peer)

            client = ctl.Controller(self.bindings, self.directory, owner)
            first = client.connections()[0]
            self.refused('stale_connection', client.close_connection, first, confirm=True)
        self.assertEqual(self.deletes(), [])

    def test_changed_disappeared_or_reused_identity_prevents_delete(self):
        for change in ({'start': '2026-01-03T11:31:25.123456790Z'}, {'rule': 'Match'},
                       {'metadata': dict(network='tcp', host='other.invalid')}, None):
            rows = self.core.snapshot['connections']
            rows[:] = [flow(FIRST, 'tcp'), flow(SECOND, 'udp')]
            first = self.client.connections()[0]
            if change is None:
                rows.pop(0)
            else:
                rows[0].update(change)
            self.refused('stale_connection', self.client.close_connection, first, confirm=True)
        self.assertEqual(self.deletes(), [])

    def test_invalid_or_duplicate_identity_never_becomes_a_path(self):
        previous = self.client.connections()[0]
        original = deepcopy(self.core.snapshot)
        for uid in ('', '.', '..', '/', 'PRIVATE?x', '%2f', FIRST.upper(), FIRST + '/..', FIRST + '\n',
                    FIRST.replace('-4a56', '-1a56'), SECOND, None, True, 2):
            self.core.snapshot['connections'][0]['id'] = uid
            self.refused('unexpected_response', self.client.connections)
        self.refused('stale_connection', self.client.close_connection, previous, confirm=True)
        for change in ({'upload': True}, {'download': -1}, {'metadata': None}, {'metadata': {'network': 'PRIVATE'}},
                       {'start': '2026-02-31T12:23:00Z'}, {'start': '2026-01-03T11:31:25+01:83'}, {'start': None}):
            self.core.snapshot = deepcopy(original)
            self.core.snapshot['connections'][0].update(change)
            self.refused('unexpected_response', self.client.connections)
        self.core.snapshot = b'{"connections":[],"connections":[],"uploadTotal":2,"downloadTotal":1}'
        self.refused('unexpected_response', self.client.connections)
        self.core.snapshot = dict(uploadTotal=1, downloadTotal=2)
        self.refused('unexpected_response', self.client.connections)
        self.core.snapshot['connections'] = None
        self.assertEqual(self.client.connections(), ())
        self.assertEqual(self.deletes(), [])

    def test_snapshot_limits_and_bulk_paths_are_rejected(self):
        with patch.object(ctl, '_MAX_ROWS', 1):
            self.refused('unexpected_response', self.client.connections)
        with patch.object(ctl, '_MAX_CONNECTIONS', 80):
            self.refused('response_too_large', self.client.connections)
        before = len(self.core.requests)
        for path in ('/connections', '/connections/', '/connections/..', '/connections/' + FIRST + '?all=1'):
            self.refused('stale_connection', self.client._request, 'DELETE', path, expires=float('inf'))
        self.assertEqual(len(self.core.requests), before)
        self.assertEqual(self.deletes(), [])

    def test_recheck_version_auth_and_socket_owner_before_delete(self):
        for name, value, code in [('version', 'PRIVATE', 'wrong_version'), ('anonymous', True, 'auth_not_enforced'),
                                  ('secret', 'PRIVATE', 'auth_rejected')]:
            first = self.client.connections()[0]
            with patch.object(self.core, name, value):
                self.refused(code, self.client.close_connection, first, confirm=True)
        self.core.requests.clear()
        client = ctl.Controller(self.bindings, self.directory, lambda peer: len(self.core.requests) < 6)
        first = client.connections()[0]
        self.refused('not_owned', client.close_connection, first, confirm=True)
        self.assertEqual(self.deletes(), [])

    def test_204_is_insufficient_and_redirects_never_reach_bulk_delete(self):
        for behavior, status, code in [('ignore', 204, 'close_unconfirmed'), ('extra', 204, 'close_unconfirmed'),
                                       ('ignore', 307, 'redirect_refused'), ('ignore', 403, 'auth_rejected')]:
            self.core.snapshot['connections'] = [flow(FIRST, 'tcp'), flow(SECOND, 'udp')]
            self.core.delete_status = status
            self.core.behavior = behavior
            first = self.client.connections()[0]
            self.refused(code, self.client.close_connection, first, confirm=True)
            self.refused('stale_connection', self.client.close_connection, first, confirm=True)
        self.assertEqual(self.deletes(), ['/connections/' + FIRST] * 4)

    def test_concurrent_clicks_can_consume_only_one_snapshot(self):
        choices = self.client.connections()

        def attempt(row):
            try:
                self.client.close_connection(row, confirm=True)
            except ctl.ControllerError as exc:
                return exc.code
            return 'closed'

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertCountEqual(executor.map(attempt, choices), ['closed', 'stale_connection'])
        self.assertEqual(len(self.deletes()), 1)
        self.assertEqual(len(self.core.snapshot['connections']), 1)
