"""Tests for the one-button self-check (service/health.py)."""
from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.service import health
from proxy_workbench.unblock.service.service import Service


NOW = 1798588800.0  # 2026-12-30 UTC


def _healthy(**overrides):
    base = dict(
        now_s=NOW,
        app_version='4.8.0',
        os_name='linux',
        has_network=True,
        portal=False,
        direct_probed=True,
        direct_has_answer=True,
        direct_skipped_for_privacy=False,
        whitelist_active=False,
        recovery_pending=False,
        dns_recovery_pending=False,
        clock_wrong=False,
        clock_verified=True,
        other_vpn=False,
        foreign_proxy=False,
        conflicts_unknown=False,
        store_readable=True,
        allow_public=True,
        own_servers=0,
        lists_count=25,
        lists_updated_s=NOW - 3600,
        lists_source='github',
        core_installed=True,
        core_error='',
        session_phase='connected',
        session_code='',
        last_failed=False,
        guard_forged_seen=False,
        guard_plain_failed=False,
        free_bytes=512 << 20,
        data_writable=True,
        update_ready='',
        update_known='',
        auto_update_on=True,
        update_source='github',
    )
    base.update(overrides)
    return health.HealthInput(**base)


class EvaluateTests(unittest.TestCase):
    def test_all_ok(self):
        report = health.evaluate(_healthy())
        self.assertEqual([row.item for row in report.rows], list(health.ITEMS))
        self.assertEqual(report.overall, 'ok')
        self.assertIsNone(report.first_issue)
        self.assertIsNone(report.first_action)
        self.assertTrue(all(row.level == 'ok' for row in report.rows))
        self.assertIn('summary = ok', report.plain_text)

    def test_no_network_is_first_problem(self):
        report = health.evaluate(_healthy(has_network=False))
        self.assertEqual(report.overall, 'problem')
        self.assertEqual(report.first_issue.item, 'internet')
        self.assertEqual(report.first_issue.code, 'no_network')
        self.assertEqual(report.first_action, {'action': 'open_networks', 'item': 'internet', 'code': 'no_network'})

    def test_captive_portal_offers_sign_in_button(self):
        report = health.evaluate(_healthy(portal=True))
        self.assertEqual(report.overall, 'problem')
        self.assertEqual(report.first_issue.item, 'internet')
        self.assertEqual(report.first_issue.code, 'sign_in')
        self.assertEqual(report.first_action['action'], 'open_sign_in')

    def test_wrong_clock_by_timestamp_and_remote(self):
        r1 = health.evaluate(_healthy(now_s=1000.0))
        self.assertEqual(r1.first_issue.item, 'clock')
        self.assertEqual(r1.first_action['action'], 'open_clock')

        r2 = health.evaluate(_healthy(clock_wrong=True, clock_verified=False))
        self.assertEqual(r2.first_issue.item, 'clock')
        self.assertEqual(r2.first_issue.code, 'wrong')
        self.assertEqual(r2.first_action['action'], 'open_clock')

    def test_other_vpn_and_foreign_proxy(self):
        r_vpn = health.evaluate(_healthy(other_vpn=True))
        self.assertEqual(r_vpn.overall, 'problem')
        self.assertEqual(r_vpn.first_issue.item, 'other_vpn')
        self.assertEqual(r_vpn.first_action['action'], 'open_vpn_settings')

        r_proxy = health.evaluate(_healthy(foreign_proxy=True))
        self.assertEqual(r_proxy.overall, 'attention')
        self.assertEqual(r_proxy.first_issue.item, 'other_vpn')
        self.assertEqual(r_proxy.first_issue.code, 'other_proxy')
        self.assertEqual(r_proxy.first_action['action'], 'open_repair')

    def test_stale_and_missing_lists(self):
        r_stale = health.evaluate(_healthy(lists_updated_s=NOW - 5 * 86400))
        self.assertEqual(r_stale.overall, 'attention')
        self.assertEqual(r_stale.first_issue.item, 'lists')
        self.assertEqual(r_stale.first_issue.code, 'stale')
        self.assertEqual(r_stale.first_action['action'], 'refresh_lists')

        r_empty = health.evaluate(_healthy(lists_count=0))
        self.assertEqual(r_empty.first_issue.item, 'lists')
        self.assertEqual(r_empty.first_issue.code, 'not_loaded')

        r_own = health.evaluate(_healthy(allow_public=False, own_servers=2, lists_count=0))
        lists_row = next(row for row in r_own.rows if row.item == 'lists')
        self.assertEqual(lists_row.level, 'ok')
        self.assertEqual(lists_row.code, 'own_only')

    def test_core_missing_and_stopped(self):
        r_miss = health.evaluate(_healthy(core_installed=False))
        self.assertEqual(r_miss.overall, 'problem')
        self.assertEqual(r_miss.first_issue.item, 'core')
        self.assertEqual(r_miss.first_action['action'], 'install_core')

        r_stop = health.evaluate(_healthy(session_phase='stopped', last_failed=True))
        self.assertEqual(r_stop.overall, 'problem')
        self.assertEqual(r_stop.first_issue.item, 'core')
        self.assertEqual(r_stop.first_issue.code, 'stopped')
        self.assertEqual(r_stop.first_action['action'], 'start_connection')

    def test_disk_space_critical_low_and_unwritable(self):
        r_crit = health.evaluate(_healthy(free_bytes=5 << 20))
        self.assertEqual(r_crit.overall, 'problem')
        self.assertEqual(r_crit.first_issue.item, 'disk_space')
        self.assertEqual(r_crit.first_action['action'], 'open_storage')

        r_low = health.evaluate(_healthy(free_bytes=50 << 20))
        self.assertEqual(r_low.overall, 'attention')
        self.assertEqual(r_low.first_issue.item, 'disk_space')
        self.assertEqual(r_low.first_issue.code, 'low')

        r_ro = health.evaluate(_healthy(data_writable=False))
        self.assertEqual(r_ro.overall, 'problem')
        self.assertEqual(r_ro.first_issue.code, 'unwritable')

    def test_version_update_available(self):
        report = health.evaluate(_healthy(update_known='4.9.0'))
        self.assertEqual(report.overall, 'attention')
        self.assertEqual(report.first_issue.item, 'version')
        self.assertEqual(report.first_action['action'], 'open_updates')

    def test_plain_text_strips_private_values(self):
        bad = _healthy(
            app_version='192.168.1.1-home-wifi',
            os_name='MacBook-Pro-SSID',
            lists_source='https://secret.example.org/list.txt',
            update_source='/Users/alice/private',
            update_known='http://10.0.0.2/evil',
        )
        report = health.evaluate(bad)
        for forbidden in ('192.168.1.1', 'home-wifi', 'SSID', 'secret.example.org', 'alice', '10.0.0.2', 'evil'):
            self.assertNotIn(forbidden, report.plain_text)
        self.assertTrue(report.plain_text.startswith(health.REPORT_HEADER))

    def test_problem_wins_over_earlier_attention(self):
        report = health.evaluate(_healthy(foreign_proxy=True, core_installed=False))
        self.assertEqual(report.overall, 'problem')
        self.assertEqual(report.first_issue.item, 'core')
        self.assertEqual(report.first_action['action'], 'install_core')

    def test_connected_with_hide_address_marks_network_ok(self):
        report = health.evaluate(_healthy(
            session_phase='connected',
            direct_probed=False,
            direct_has_answer=False,
            direct_skipped_for_privacy=False,
        ))
        net_row = next(row for row in report.rows if row.item == 'network')
        self.assertEqual(net_row.level, 'ok')
        self.assertEqual(net_row.code, 'ordinary')


class CollectAndActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.tmp.name))
        self.service.open()

    def tearDown(self):
        self.service.close()
        self.tmp.cleanup()

    def test_hidden_address_skips_direct_probe_without_consent(self):
        self.service.save_options({'hide_address': True})
        called = []

        async def fake_probe():
            called.append(True)
            return dict(portal=False, answered=True, clock_wrong=False, clock_verified=True)

        with patch.object(self.service, 'network', return_value='net-1'), \
             patch('proxy_workbench.unblock.service.health._local_conflicts', return_value=(False, False, False)):
            r_no = asyncio.run(health.collect(self.service, agree=False, direct_probe=fake_probe, now_s=NOW))
            self.assertTrue(r_no.direct_skipped)
            self.assertEqual(called, [])
            internet_row = next(row for row in r_no.rows if row.item == 'internet')
            self.assertEqual(internet_row.code, 'skipped_hidden')

            r_yes = asyncio.run(health.collect(self.service, agree=True, direct_probe=fake_probe, now_s=NOW))
            self.assertFalse(r_yes.direct_skipped)
            self.assertEqual(called, [True])

    def test_action_is_registered_and_runs(self):
        async def fake_probe(_service):
            return dict(portal=False, answered=True, clock_wrong=False, clock_verified=True)

        with patch.object(self.service, 'network', return_value='net-1'), \
             patch('proxy_workbench.unblock.service.health._local_conflicts', return_value=(False, False, False)), \
             patch('proxy_workbench.unblock.service.health._default_direct_probe', side_effect=fake_probe):
            reply = self.service.act({'action': 'health.check', 'agree': False})
        self.assertTrue(reply['ok'], reply)
        self.assertIn(reply['overall'], health.LEVELS)
        self.assertEqual(len(reply['rows']), 8)
        self.assertIn(health.REPORT_HEADER, reply['plain_text'])

    def test_fallback_sources_diagnostic_snapshot_is_read(self):
        fake_snap = {
            'enabled': True,
            'custom_mirror_set': False,
            'lists': {'source': 'jsdelivr', 'at': int(NOW) - 600},
            'updates': {'source': 'github', 'version': '9.9.0'},
        }
        with patch('proxy_workbench.delivery.fallback_sources.diagnostic_snapshot', return_value=fake_snap):
            _, _, _, updated_s, lists_source = health._lists_state(self.service)
            _, update_known, _, update_source = health._version_state(self.service)
        self.assertEqual(lists_source, 'jsdelivr')
        self.assertEqual(updated_s, float(int(NOW) - 600))
        self.assertEqual(update_known, '9.9.0')
        self.assertEqual(update_source, 'github')

    def test_older_cached_version_does_not_alert(self):
        fake_snap = {
            'enabled': True,
            'custom_mirror_set': False,
            'lists': None,
            'updates': {'source': 'github', 'version': '1.0.0'},
        }
        fake_notice = dict(schema=1, enabled=True, checked_at=int(NOW), version='1.0.0', notes='', skipped_version='')
        with patch('proxy_workbench.desktop.updates.version_notice._load', return_value=fake_notice), \
             patch('proxy_workbench.delivery.fallback_sources.diagnostic_snapshot', return_value=fake_snap):
            _, update_known, _, _ = health._version_state(self.service)
        self.assertEqual(update_known, '')

    def test_own_whole_computer_vpn_not_flagged_as_other_vpn(self):
        with patch.object(self.service.connection, 'captured', return_value=True), \
             patch('proxy_workbench.unblock.connection.elevated.tunnel_name', return_value='VPN'), \
             patch('proxy_workbench.unblock.service.truth._foreign_proxy', return_value=False):
            self.service.truth.other_vpn = False
            other_vpn, foreign_proxy, unknown = health._local_conflicts(self.service)
        self.assertFalse(other_vpn)
        self.assertFalse(foreign_proxy)
        self.assertFalse(unknown)

    def test_default_direct_probe_does_not_verify_unreachable_clock(self):
        async def none_time(_host, _timeout):
            return None

        with patch('proxy_workbench.unblock.diagnosis.diagnose.portal', return_value=False), \
             patch('proxy_workbench.unblock.diagnosis.diagnose.names_answer', return_value=True), \
             patch('proxy_workbench.unblock.service.truth._time', side_effect=none_time):
            result = asyncio.run(health._default_direct_probe(self.service))
        self.assertFalse(result['clock_wrong'])
        self.assertFalse(result['clock_verified'])

    def test_break_marker_and_corrupted_core_surface_in_collect(self):
        from proxy_workbench.unblock.service import check as service_check

        async def fake_probe():
            return dict(portal=False, answered=True, clock_wrong=False, clock_verified=True)

        service_check._write_break_marker(self.service, dict(at=1, was_connected=True, selected=None))
        with patch.object(self.service, 'network', return_value='net-1'), \
             patch.object(self.service, 'core', return_value=dict(installed=False)), \
             patch('proxy_workbench.vpn.distribution.status', return_value=dict(ok=False, code='changed_file')), \
             patch('proxy_workbench.unblock.service.health._local_conflicts', return_value=(False, False, False)):
            report = asyncio.run(health.collect(self.service, agree=False, direct_probe=fake_probe, now_s=NOW))
        net_row = next(row for row in report.rows if row.item == 'network')
        core_row = next(row for row in report.rows if row.item == 'core')
        self.assertEqual(net_row.code, 'recovery_pending')
        self.assertEqual(core_row.code, 'invalid')


if __name__ == '__main__':
    unittest.main()
