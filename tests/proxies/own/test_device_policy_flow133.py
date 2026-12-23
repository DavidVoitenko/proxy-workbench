"""Per-grant destinations on a metered local listener. The upstream never forwards."""
import json
import os
import select
import socket
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import blocklist as personal_blocklist
from proxy_workbench.vpn.sharing import server as vpn_subscription
from tests.proxies.own import test_listener_revocation as revocation
from tests.proxies.own import test_media_budget as media
from tests.project import test_paid_devices132 as paid
from tests.proxies.own import test_personal_blocklist as blocklist
from tests.vpn import test_subscription_meter_flow as meter


FIRST, SECOND = 'service.invalid', 'second.invalid'
MEDIA = 'media.invalid'


def rules(allowed, blocked):
    return dict(schema=1, rules=[
        dict(match=allowed, action='allow'),
        dict(match=blocked, action='block'),
        dict(match=MEDIA, action='allow'),
        dict(match=blocklist.EXACT_BLOCKED, action='allow'),
    ])


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class DevicePolicyFlow(unittest.TestCase):
    # The fixture installs offline_network(), a synthetic checked account and
    # a non-forwarding TCP peer on 127.0.0.1. Only the issue step differs.
    setUp = meter.SubscriptionMeterFlow.setUp
    check = paid.PaidSubscriptions.check
    cli = paid.PaidSubscriptions.cli
    connect = paid.PaidSubscriptions.connect
    denied = paid.PaidSubscriptions.denied
    request = paid.PaidSubscriptions.request
    send = media.MediaBudgetTests.send
    refused = media.MediaBudgetTests.refused
    forwarded = media.MediaBudgetTests.forwarded
    wait = media.MediaBudgetTests.wait
    open_streaming_http = revocation.ListenerRevocationTests.open_streaming_http
    wait_until = revocation.ListenerRevocationTests.wait_until
    assert_listener_rejects_new_clients = revocation.ListenerRevocationTests.assert_listener_rejects_new_clients

    def issue(self, ids):
        self.subs = vpn_subscription.Subscriptions(self.desk)
        self.addCleanup(self.subs.close)
        self.selection = dict(id=ids[0], revision=1, storage='session')
        self.answer = self.subs.issue([self.selection], kind='clash', ttl=600, confirm=True,
                                      destination_policy=rules(FIRST, SECOND))
        return self.answer['grant']['id']

    def assert_unmetered_refusals(self, requests):
        before = self.listener.info()
        used = self.listener.total_bytes()
        for request in requests:
            with self.subTest(request=request):
                self.refused(request)
                self.assertFalse(select.select([self.upstream], [], [], 0)[0])
                self.assertEqual(self.listener.total_bytes(), used)
        after = self.listener.info()
        for key in ('budget', 'device_budget'):
            self.assertEqual(after[key], before[key])

    def tunnel(self, host, *, socks):
        request = media.socks(host) if socks else media.tunnel(host)
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as client:
            client.sendall(request)
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(3)
                head = revocation._recv_until(upstream, b'\r\n\r\n')
                self.assertEqual(head.split(b'\r\n', 1)[0], f'CONNECT {host}:443 HTTP/1.1'.encode())
                upstream.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                if socks:
                    with client.makefile('rb') as reply:
                        self.assertEqual(reply.read(12), b'\x05\x00\x05\x00\x00\x01' + bytes(6))
                else:
                    self.assertIn(b' 200 ', revocation._recv_until(client, b'\r\n\r\n'))
                client.sendall(b'ping')
                self.assertEqual(revocation._recv_until(upstream, b'ping'), b'ping')
                upstream.sendall(b'pong')
                self.assertEqual(revocation._recv_until(client, b'pong'), b'pong')
        self.wait(active=0)

    def test_same_access_two_grants_keep_separate_destinations_and_charges(self):
        second = self.subs.issue([self.selection], kind='sing-box', ttl=600, confirm=True,
                                 destination_policy=rules(SECOND, FIRST))
        self.assertNotEqual(second['grant']['id'], self.device)
        charges = {}
        for answer, allowed, blocked in ((self.answer, FIRST, SECOND), (second, SECOND, FIRST)):
            self.device = answer['grant']['id']
            if answer is second:
                self.cli('set-limit', '--period', 'total', '--limit-bytes', '4096', '--confirm')
            self.assertEqual(self.request(answer['url'])[0], 200)
            self.connect()
            self.listener = self.desk.listener
            self.assertEqual(self.listener.info()['device_budget']['remaining_bytes'], 4096)
            denied = []
            for host in (blocked, 'unlisted.invalid', 'child.' + allowed):
                denied.extend((media.get('/index', host), media.tunnel(host), media.socks(host)))
            denied.extend((media.get('/index', allowed).replace(b'Host: ' + allowed.encode(), b'Host: other.invalid'),
                           media.tunnel(allowed).replace(b'Host: ' + allowed.encode(), b'Host: other.invalid')))
            self.assert_unmetered_refusals(denied)
            self.forwarded(media.get('/index', allowed))
            self.tunnel(allowed, socks=False)
            self.tunnel(allowed, socks=True)
            self.assert_unmetered_refusals([media.get('/again', blocked)])
            charges[self.device] = self.listener.total_bytes()
            self.assertGreater(charges[self.device], 0)
            self.desk.handle('disconnect', {})
            for identifier, charged in charges.items():
                row, = self.store.sessions(device_id=identifier)
                self.assertEqual((row['state'], row['total_bytes']), ('settled', charged))
                self.assertEqual(self.store.check_access(identifier)['accounted_bytes'], charged)
        access = next(row for row in self.desk.handle('list', {})['items'] if row['id'] == self.ids[0])
        self.assertEqual(access['traffic_bytes'], sum(charges.values()))

    def test_grant_allow_does_not_override_media_or_local_blocklist(self):
        path = self.home / 'blocklist.json'
        path.write_text(json.dumps(blocklist.DOCUMENT), encoding='utf-8')
        with patch.dict(os.environ, {personal_blocklist.ENV_NAME: str(path)}):
            digest = self.desk.handle('blocklist-review', {})['digest']
            self.connect(save_traffic=True, media_domains=[MEDIA], blocklist_digest=digest)
        self.listener = self.desk.listener
        denied = [media.get('/movie.mp4', FIRST)]
        for host in (MEDIA, blocklist.EXACT_BLOCKED):
            denied.extend((media.get('/index', host), media.tunnel(host), media.socks(host)))
        self.assert_unmetered_refusals(denied)
        self.assertEqual(self.listener.total_bytes(), 0)
        self.forwarded(media.get('/text', FIRST))
        self.desk.handle('disconnect', {})

    def test_revocation_interrupts_an_allowed_transfer_and_prevents_reopening(self):
        self.connect()
        listener = self.desk.listener
        client, upstream = self.open_streaming_http(listener.port)
        self.subs.revoke(self.device)
        self.wait_until(lambda: listener.revoked and not listener.server.is_serving())
        self.assertEqual(revocation._read_all_closed(client), b'')
        self.assertEqual(revocation._read_all_closed(upstream), b'')
        self.assert_listener_rejects_new_clients(listener.port)
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.desk.handle('disconnect', {})
        self.denied('device_denied')
        self.assertEqual(self.request(self.answer['url'])[0], 404)
        row, = self.store.sessions(device_id=self.device)
        self.assertGreater(row['total_bytes'], 0)
        self.assertEqual(row['total_bytes'], listener.total_bytes())
