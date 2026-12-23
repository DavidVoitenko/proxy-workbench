"""Real grant documents and a single warmed cache shared across two loopback listeners."""
import os
import select
import socket
import sys
import unittest

from proxy_workbench.gateway import listener_usage
from proxy_workbench.proxies.own import desk as personal, gateway as personal_gateway
from proxy_workbench.vpn import personal as vpn_personal
from tests.proxies.own import test_listener_revocation as base


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class DevicePolicyCache(unittest.TestCase):
    setUp = base.ListenerRevocationTests.setUp
    connect_listener = base.ListenerRevocationTests.connect_listener
    wait_until = base.ListenerRevocationTests.wait_until
    _send_cache_request = base.ListenerRevocationTests._send_cache_request
    _warm_cache_hit = base.ListenerRevocationTests._warm_cache_hit

    def issue_grant(self, ids, hosts=('static.invalid', 'service.invalid')):
        candidates = vpn_personal.PersonalPool(self.desk).candidates()
        selection = [{k: row[k] for k in ('id', 'revision', 'storage')} for row in candidates if row['id'] in ids]
        policy = dict(schema=1, rules=[dict(match=host, action='allow') for host in hosts])
        issued = self.grants.issue(selection, available=candidates, confirm=True, destination_policy=policy)
        grant_id = issued.grant['id']
        self.usage.set_policy(grant_id, limit_bytes=4096, confirm=True)
        return grant_id

    def other_listener(self, device, shared):
        # The desk normally creates a fresh cache per port. Exercise the
        # stricter case by giving both listeners the very same warm object.
        with self.desk.lock:
            item, = self.desk._selected({'ids': self.ids[:1]})
            store = self.desk._store(item['storage'])
            access = self.desk._access(store, item)
            pinned = listener_usage.binding(self.desk, dict(device_id=device), item, store, access)
            usage = listener_usage.start(self.home, pinned)
            second = personal_gateway.PersonalListener(
                self.home, personal.parse_entry(item['proxy']).endpoint, access, store.vault, item['expires'],
                asset_cache=shared, device_limit=usage.limit, grant_guard=usage.guard)

        def finish():
            second.close()
            usage.capture(second.final_usage(), second.total_bytes())
            usage.finish()

        self.addCleanup(finish)
        return second

    def get(self, port, target, host):
        with socket.create_connection(('127.0.0.1', port), timeout=3) as client:
            client.sendall(f'GET {target} HTTP/1.1\r\nHost: {host}\r\n\r\n'.encode())
            return base._read_all_closed(client)

    def test_denied_device_cannot_read_other_grants_warm_entry_even_in_replay(self):
        other = self.issue_grant(self.ids[:1], ('service.invalid',))
        self.connect_listener(asset_cache_origins=['http://static.invalid'])
        first = self.desk.listener
        self._warm_cache_hit(first.port)
        cache = first.gateway.asset_cache
        second = self.other_listener(other, cache)
        self.assertIs(cache, second.gateway.asset_cache)
        self.assertTrue(first.gateway.pool.route_policy.allows('static.invalid', 80))
        self.assertFalse(second.gateway.pool.route_policy.allows('static.invalid', 80))
        for replay in (False, True):
            if replay:
                self.wait_until(lambda: not second.gateway.tasks)
                self.assertTrue(second.enter_replay())
            hits = cache.snapshot()['hits']
            response = self.get(second.port, 'http://static.invalid/logo.png', 'static.invalid')
            self.assertTrue(response.startswith(b'HTTP/1.1 403 '))
            self.assertNotIn(b'public-asset', response)
            self.assertEqual(second.total_bytes(), 0)
            self.assertEqual(cache.snapshot()['hits'], hits)
            self.assertEqual(cache.snapshot()['entries'], 1)
            self.assertTrue(self.get(first.port, 'http://static.invalid/logo.png',
                                     'static.invalid').endswith(b'public-asset'))
            self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.assertEqual(self.grants.status()['active'], 2)

    def test_query_without_slash_preserves_target_and_requires_matching_host(self):
        self.connect_listener(asset_cache_origins=['http://service.invalid'])
        listener = self.desk.listener
        url = 'http://service.invalid?demo=a/b'
        # Both names are independently allowed. They still must agree.
        denied = self.get(listener.port, url, 'static.invalid')
        self.assertTrue(denied.startswith(b'HTTP/1.1 403 '))
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.assertEqual(listener.total_bytes(), 0)
        with socket.create_connection(('127.0.0.1', listener.port), timeout=3) as client:
            client.sendall(f'GET {url} HTTP/1.1\r\nHost: service.invalid\r\n\r\n'.encode())
            with self.upstream.accept()[0] as upstream:
                upstream.settimeout(3)
                request = base._recv_until(upstream, b'\r\n\r\n')
                self.assertEqual(request.split(b'\r\n', 1)[0], f'GET {url} HTTP/1.1'.encode())
                upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
            self.assertTrue(base._read_all_closed(client).endswith(b'\r\n\r\nok'))
        self.assertEqual(listener.info()['asset_cache']['entries'], 0)
