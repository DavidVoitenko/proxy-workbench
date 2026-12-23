"""One grant, one private listener, a synthetic upstream that never forwards."""
import json
import os
import select
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, blocklist as personal_blocklist, check as personal_check
from proxy_workbench.base import route_policy
from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.proxies.own import test_listener_revocation as base, test_personal_blocklist as wire


def allowed(*names):
    return route_policy.Policy(dict(schema=1, rules=[dict(match=name, action='allow') for name in names]))


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class ListenerDestinationPolicy(unittest.TestCase):
    issue_grant = base.ListenerRevocationTests.issue_grant
    connect_listener = base.ListenerRevocationTests.connect_listener
    wait_until = base.ListenerRevocationTests.wait_until
    open_streaming_http = base.ListenerRevocationTests.open_streaming_http
    assert_listener_rejects_new_clients = base.ListenerRevocationTests.assert_listener_rejects_new_clients
    _send_cache_request = base.ListenerRevocationTests._send_cache_request
    _warm_cache_hit = base.ListenerRevocationTests._warm_cache_hit
    send = wire.PersonalBlocklistTests.send
    refused = wire.PersonalBlocklistTests.refused
    forwarded = wire.PersonalBlocklistTests.forwarded
    wait = wire.PersonalBlocklistTests.wait

    def setUp(self):
        snapshot = vpn_grants.GrantStore.listener_snapshot

        def read(store, grant_id, key, *, include_hours):
            self.assertTrue(include_hours)
            expires_at, _, hours = snapshot(store, grant_id, key, include_hours=include_hours)
            self.assertTrue(store._read_only)
            self.assertEqual(grant_id, self.device)
            if isinstance(self.policy, Exception):
                raise self.policy
            return expires_at, self.policy, hours

        self.enterContext(patch.object(vpn_grants.GrantStore, 'listener_snapshot', read))
        base.ListenerRevocationTests.setUp(self)
        self.blocklist_path = self.home / 'private-rules.json'
        self.policy = allowed(wire.ALLOWED_HOST)

    def start(self, **options):
        info = self.connect_listener(**options)
        self.listener = self.desk.listener
        return info

    def test_denials_precede_upstream_and_approved_destinations_still_work(self):
        self.policy = allowed(wire.ALLOWED_HOST, '*.allowed.invalid', '93.184.216.0/24')
        info = self.start()
        self.assertNotIn('allowed.invalid', json.dumps(info))
        self.assertIsNot(self.listener.gateway.pool.route_policy, self.policy)
        with patch.object(personal_check, 'resolve_address') as resolve, \
                patch.object(self.listener.gateway.pool, 'reserve') as reserve:
            for request in (wire.get('/test', 'other.invalid'), wire.tunnel('other.invalid'),
                            wire.socks_domain('other.invalid'), wire.socks_ip(wire.IPV6_LITERAL),
                            wire.get('/test').replace(b'Host: service.invalid', b'Host: other.invalid')):
                self.refused(request)
            reserve.assert_not_called()
            resolve.assert_not_awaited()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.assertEqual(self.listener.total_bytes(), 0)
        self.forwarded(wire.get('/ok'))
        self.forwarded(wire.tunnel('sub.allowed.invalid'))
        self.forwarded(wire.socks_domain(wire.ALLOWED_HOST))
        self.forwarded(wire.socks_ip(wire.IPV4_LITERAL))

    def test_policy_does_not_override_media_filter_or_domain_blocklist(self):
        self.policy = allowed(wire.ALLOWED_HOST, wire.EXACT_BLOCKED)
        self.blocklist_path.write_text(json.dumps(wire.DOCUMENT))
        with patch.dict(os.environ, {personal_blocklist.ENV_NAME: str(self.blocklist_path)}):
            digest = self.desk.handle('blocklist-review', {})['digest']
            self.start(blocklist_digest=digest, save_traffic=True)
        self.refused(wire.get('/image.png'))
        self.refused(wire.tunnel(wire.EXACT_BLOCKED))
        self.refused(wire.socks_domain(wire.EXACT_BLOCKED))
        self.refused(wire.get('/denied', 'else.invalid'))
        self.assertEqual(self.listener.total_bytes(), 0)
        self.forwarded(wire.get('/allowed'))

    def test_empty_denies_all_unrestricted_still_works_and_later_edit_closes_port(self):
        self.policy = allowed()
        self.start()
        self.refused(wire.get('/empty'))
        self.desk.handle('disconnect', {})
        self.policy = None
        self.start()
        self.forwarded(wire.get('/normal'))
        self.policy = allowed(wire.ALLOWED_HOST)
        self.wait_until(lambda: self.listener.revoked)
        self.assert_listener_rejects_new_clients(self.listener.port)

    def test_policy_changed_while_reading_vault_cannot_open_an_upstream(self):
        self.start()
        read = self.listener.gateway._read_access

        def change():
            auth = read()
            self.policy = None
            return auth

        with patch.object(self.listener.gateway, '_read_access', change):
            client = self.send(wire.get('/wait'))
            self.assertNotIn(b' 200 ', base._read_all_closed(client))
        self.assertTrue(self.listener.revoked)
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_removal_interrupts_active_relay_and_cannot_reopen_after_restoring(self):
        self.start()
        client, upstream = self.open_streaming_http(self.listener.port)
        self.policy = None
        self.assertEqual(base._read_all_closed(client), b'')
        self.assertEqual(base._read_all_closed(upstream), b'')
        self.policy = allowed(wire.ALLOWED_HOST)
        self.assertTrue(self.listener.revoked)
        self.assert_listener_rejects_new_clients(self.listener.port)
        self.desk.handle('disconnect', {})
        row, = self.usage.sessions(device_id=self.device)
        self.assertEqual(row['state'], 'settled')

    def test_failed_policy_lookup_at_admission_and_after_cache_warmup(self):
        for invalid in (VpnError('denied'), {'schema': 1, 'rules': []}):
            self.policy = invalid
            with self.assertRaisesRegex(personal.PersonalError, '^device_denied$'):
                self.start()
            self.assertIsNone(self.desk.listener)
        self.assertEqual(self.usage.sessions(device_id=self.device), [])
        self.policy = allowed('static.invalid')
        self.start(asset_cache_origins=['http://static.invalid'])
        self._warm_cache_hit(self.listener.port)
        self.assertTrue(self.listener.enter_replay())
        self.policy = VpnError('denied')
        try:
            self.assertNotIn(b'public-asset', base._read_all_closed(self._send_cache_request(self.listener.port)))
        except OSError:
            pass
        self.wait_until(lambda: self.listener.revoked)
        self.assertFalse(self.listener.enter_replay())
        self.assertEqual(self.listener.info()['asset_cache']['entries'], 0)

    def test_change_during_meter_admission_fails_before_port_is_opened(self):
        read = vpn_grants.GrantStore.listener_snapshot
        policies = iter((self.policy, allowed()))

        def changed(store, grant_id, key, *, include_hours):
            expires_at, _, hours = read(store, grant_id, key, include_hours=include_hours)
            return expires_at, next(policies), hours

        with patch.object(vpn_grants.GrantStore, 'listener_snapshot', changed):
            with self.assertRaisesRegex(personal.PersonalError, '^device_denied$'):
                self.start()
        self.assertEqual(list(policies), [])
        self.assertIsNone(self.desk.listener)
        self.assertEqual(self.usage.sessions(device_id=self.device, state='open'), [])
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
