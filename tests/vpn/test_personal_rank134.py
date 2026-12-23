"""Ranking narrows a choice, but neither establishes approval nor reads credentials."""
import json
from unittest import TestCase
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import VpnError
from tests.vpn import test_vpn_personal as fixture


class RankedChoice(TestCase):
    setUp = fixture.PoolTests.setUp
    add = fixture.PoolTests.add
    record = fixture.PoolTests.record

    def test_limit_ties_and_private_provider(self):
        items = self.add(fixture.TEXT + '\nhttp://b.invalid:9090\nhttp://c.invalid:8080')
        for item in items:
            self.record(item)
        selection = fixture.selection(items[::-1])
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('unexpected secret access')):
            chosen = self.pool.rank(selection, limit=2)
            self.assertEqual(chosen, selection[:2])
            self.assertEqual(self.pool.rank(selection, limit=10), selection)
            with self.assertRaisesRegex(VpnError, 'approval_required'):
                self.pool.resolve()
        self.pool.approve(selection, confirm=True)
        with vpn_core.reserve_ports() as bindings:
            exits = self.pool.resolve()
            config, provider = vpn_core.render_supervised(exits, bindings)
        manifest = json.loads(config.to_bytes())
        self.assertNotIn('proxies', manifest)
        self.assertNotIn('private-password', str(manifest))
        self.assertFalse(manifest['allow-lan'] or manifest['dns']['enable'] or manifest['tun']['enable'])
        self.assertEqual(manifest['proxy-providers']['Approved']['path'], './approved.json')
        self.assertEqual(manifest['proxy-groups'][0]['use'], ['Approved'])
        self.assertEqual(provider.to_bytes(), vpn_core.render_provider(exits).to_bytes())

    def test_do_not_silently_change_the_profile_or_lose_an_entry(self):
        a,b = self.add(fixture.TEXT + '\nhttp://another.invalid:9876')
        self.record(a)
        self.record(b)
        selected = fixture.selection([a,b])
        self.pool.approve(selected, confirm=True)
        for limit in (1.25, 0, True, 31):
            with self.assertRaisesRegex(VpnError, 'invalid_selection'):
                self.pool.rank(selected, limit=limit)
        conn = self.desk._db['session']
        self.assertTrue(personal_history.record(conn, b['id'], 1, 'https://other.invalid/', 'passed', 1, self.now))
        conn.execute('UPDATE personal SET checked_at=? WHERE id=?', (self.now, b['id']))
        with self.assertRaisesRegex(VpnError, 'incomparable_checks'):
            self.pool.rank(selected, limit=1)
        self.assertEqual(len(self.pool.resolve()), 2)
        self.now += 1000
        with self.assertRaisesRegex(VpnError, 'selection_changed'):
            self.pool.rank(selected, limit=1)
