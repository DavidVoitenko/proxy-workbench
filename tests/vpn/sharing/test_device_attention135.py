"""Private, read-only download ages from the synthetic grant journal."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.sharing import device_attention, grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.sharing import test_device_activity as fixture


class DeviceAttention(unittest.TestCase):
    setUp = fixture.DeviceActivityTests.setUp  # Includes offline_network and a controlled clock.
    issue = fixture.DeviceActivityTests.issue

    def delivery(self, grant, token):
        self.store.authorize(token, available=fixture.LIVE)
        self.store.record_delivery(grant)

    def report(self, days=3):
        data = device_attention.report(self.data, days=days, now=self.clock())
        self.assert_private(json.dumps(data))
        self.assertEqual(data['active'], sum(data['counts'].values()))
        self.assertEqual(data['attention'], sum(row['needs_attention'] for row in data['devices']))
        return data, {row['grant_id']: row for row in data['devices']}

    def assert_private(self, text):
        for marker in (*fixture.PRIVATE, *self.tokens, str(self.data), 'Private Tablet', 'pwg_'):
            self.assertNotIn(marker, text)

    def cli(self, *args, data=None):
        output = io.StringIO()
        with patch.object(device_attention.time, 'time', self.clock), redirect_stdout(output), redirect_stderr(output):
            try:
                status = __main__.main(['vpn-grants', '--data', str(data or self.data), 'attention', *args])
            except SystemExit as exc:
                status = exc.code
        self.assert_private(output.getvalue())
        return status, json.loads(output.getvalue())

    def test_age_uses_full_writes_and_inclusive_day_threshold(self):
        old, token = self.issue()
        never, incomplete = self.issue()
        self.delivery(old, token)
        self.clock.advance(3 * vpn_grants.DAY - 1)
        self.store.authorize(incomplete, available=fixture.LIVE)
        self.store.authorize(token, available=fixture.LIVE)
        first, rows = self.report()
        self.assertEqual((rows[old]['category'], rows[old]['days_without_download']), ('ok', 2))
        self.assertEqual((rows[never]['category'], rows[never]['days_without_download']), ('never', 2))
        self.assertEqual(first['attention'], 0)
        self.clock.advance(1)
        data, rows = self.report()
        self.assertEqual(data['counts'], dict(inactive=1, never=1, ok=0, unknown=0))
        self.assertEqual(data['attention'], 2)
        self.assertEqual(rows[old]['days_without_download'], 3)
        self.store.record_delivery(old)
        self.assertEqual(self.report()[1][old]['days_without_download'], 0)

    def test_truncation_with_and_without_a_surviving_delivery(self):
        with patch.object(vpn_grants, 'JOURNAL_MAX', 3):
            missing, first = self.issue()
            self.delivery(missing, first)
            recent, second = self.issue()
            self.delivery(recent, second)
            self.clock.advance(4 * vpn_grants.DAY)
            fresh, _ = self.issue()
            data, rows = self.report()
        self.assertEqual((rows[missing]['category'], rows[missing]['days_without_download']), ('unknown', None))
        self.assertFalse(rows[missing]['needs_attention'])
        self.assertFalse(rows[recent]['history_complete'])
        self.assertEqual((rows[recent]['category'], rows[recent]['days_without_download']), ('inactive', 4))
        self.assertTrue(rows[fresh]['history_complete'])
        self.assertEqual((rows[fresh]['category'], data['attention']), ('never', 1))

    def test_reissue_never_inherits_a_delivery_and_inactive_grants_are_omitted(self):
        old, token = self.issue()
        self.delivery(old, token)
        self.store.set_label(old, 'Private Tablet', confirm=True)
        self.store.revoke(old)
        self.issue(ttl=60)
        _, stale = self.issue()
        fixture.denied(self, self.store, stale, available=[dict(fixture.A, revision=2)])
        self.clock.advance(60)
        fresh, _ = self.issue()
        self.store.set_label(fresh, 'Private Tablet', confirm=True)
        self.clock.advance(vpn_grants.DAY)
        self.store.renew(fresh, available=fixture.LIVE, ttl=4 * vpn_grants.DAY)
        data, rows = self.report(days=1)
        self.assertEqual(set(rows), {fresh})
        self.assertEqual((data['attention'], rows[fresh]['category'], rows[fresh]['days_without_download']),
                         (1, 'never', 1))

    def test_cli_is_read_only_even_when_the_store_does_not_exist(self):
        missing = self.data / 'missing'
        self.assertEqual(self.cli(data=missing), (1, {'ok': False, 'code': 'not_created'}))
        self.assertFalse(missing.exists())
        key, _ = self.issue()
        self.store.set_label(key, 'Private Tablet', confirm=True)
        self.clock.advance(vpn_grants.DAY)
        before = {p: p.read_bytes() for p in self.data.rglob('*') if p.is_file()}
        self.assertEqual(self.cli('--days', '1'), (0, self.report(days=1)[0]))
        self.assertEqual(self.cli(), (0, self.report()[0]))
        self.assertEqual(before, {p: p.read_bytes() for p in self.data.rglob('*') if p.is_file()})

    def test_clock_and_threshold_refusals_do_not_leak_arguments(self):
        _, token = self.issue()
        for value in (True, 0, 91, '3', 2.5):
            with self.assertRaisesRegex(VpnError, '^invalid_threshold$'):
                device_attention.report(self.data, days=value, now=self.clock())
        with patch.object(device_attention.time, 'time', side_effect=OSError('private clock error')):
            with self.assertRaisesRegex(VpnError, '^clock_unavailable$'):
                device_attention.report(self.data)
        for value in (True, 0, -1, float('inf'), float('nan')):
            with self.assertRaisesRegex(VpnError, '^clock_unavailable$'):
                device_attention.report(self.data, now=value)
        self.assertEqual(self.cli('--days', token), (2, {'ok': False, 'code': 'invalid_arguments'}))
        self.assertEqual(self.cli('--days', '0'), (1, {'ok': False, 'code': 'invalid_threshold'}))
        self.clock.advance(-60)
        self.assertEqual(self.cli(), (1, {'ok': False, 'code': 'clock_rollback'}))
