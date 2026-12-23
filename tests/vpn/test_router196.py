"""OpenClash refresh through the public CLI and a synthetic local personal index."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network import router_profile_refresh
from proxy_workbench.vpn import country_routes as vpn_country_routes
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn.devices import test_router_personal192 as personal
from tests.vpn import test_vpn_personal as fixture
from tests.network.test_router_profile137 import RULES


class OpenClashPersonal(unittest.TestCase):
    write = personal.PersonalRefresh.write
    observe = personal.PersonalRefresh.observe
    cli = personal.PersonalRefresh.cli

    def setUp(self):
        personal.PersonalRefresh.setUp(self)
        self.pool = [parse_exit(link, source=Source.OWNER_APPROVED) for link in self.links]
        ordered = sorted(self.pool, key=lambda item: item.id)
        self.positions = [ordered.index(item) for item in self.pool]
        self.full = self.render(*self.pool)
        self.source.write_bytes(self.full)
        self.args = ['router-profile', '--target', 'openclash', '--input', str(self.source),
                     '--output', str(self.out), '--confirm-owner', '--max-exits', '1']

    def render(self, *pool):
        return vpn_devices.render_clash(pool, destination_policy=RULES).to_bytes()

    def enable(self, *args):
        review = self.cli('--preview-refresh', *self.live, *args)
        self.assertEqual(review['target'], 'openclash')
        self.assertTrue(review['rules_exported'])
        self.assertFalse(review['nodes_only'])
        self.assertEqual(review['policy_omissions'], [])
        self.assertEqual(review['check_source'], 'personal')
        self.assertFalse(self.out.exists())
        self.assertNotIn(review['preview_token'], self.state.read_text())
        result = self.cli('--enable-refresh', '--confirm-preview', review['preview_token'], *self.live, *args)
        self.assertEqual(result['code'], 'refresh_enabled')
        self.assertEqual(result['included_positions'], review['included_positions'])
        self.assertEqual(result['bytes'], self.out.stat().st_size)
        return result

    def test_watch_changes_winner_keeps_rules_and_obeys_revoke(self):
        old = self.now - 3600
        os.utime(self.source, (old, old))
        database = self.desk.path.read_bytes()
        result = self.enable()
        self.assertEqual(result['included_positions'], self.positions[:1])
        self.assertEqual(result['omitted_positions'], sorted(self.positions[1:]))
        self.assertEqual(self.desk.path.read_bytes(), database)
        self.assertEqual(self.out.read_bytes(), self.render(self.pool[0]))
        first = self.out.stat()
        calls = []

        def poll(seconds):
            calls.append(seconds)
            if len(calls) == 1:
                self.assertTrue(os.path.samestat(first, self.out.stat()))
                self.observe(0, 400, age=2)
            else:
                self.assertEqual(len(calls), 2)
                self.assertEqual(self.out.read_bytes(), self.render(self.pool[1]))
                self.assertEqual(self.cli('--revoke-refresh')['code'], 'refresh_revoked')

        out, err = io.StringIO(), io.StringIO()
        with patch('proxy_workbench.network.router_profile.time.sleep', side_effect=poll), redirect_stdout(out), redirect_stderr(err):
            code = __main__.main([*self.args, *self.live, '--refresh', '--watch', '5'])
        self.assertEqual(calls, [5, 5])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='refresh_revoked'))
        reports = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([(r['code'], r['included_positions']) for r in reports],
                         [('unchanged', self.positions[:1]), ('updated', self.positions[1:2])])
        for marker in ('acc_', 'private-', '://', '.invalid', '2001:db8', 'exit-'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue() + self.state.read_text())
        self.assertEqual(self.source.read_bytes(), self.full)
        self.assertFalse(self.checks.exists())
        self.assertEqual(self.out.read_bytes(), self.render(self.pool[1]))

    def test_byte_cap_uses_ranking_and_preserves_canonical_order(self):
        options = ['--max-exits', '3', '--max-bytes', str(len(self.full) - 1)]
        review = self.enable(*options)
        self.assertEqual(review['limit_reason'], 'bytes')
        self.assertEqual(review['included_positions'], sorted(self.positions[:2]))
        self.assertEqual(self.out.read_bytes(), self.render(*self.pool[:2]))
        self.observe(0, 400, age=2)
        self.assertEqual(self.cli('--refresh', *self.live, *options)['code'], 'updated')
        self.assertEqual(self.out.read_bytes(), self.render(*self.pool[1:]))

    def test_pinned_routes_must_fit_and_never_switch(self):
        routes = [(f'host{i}.invalid', member.id) for i, member in enumerate(self.pool)]
        data = vpn_country_routes.render('clash', self.pool, routes).to_bytes()
        self.source.write_bytes(data)
        self.cli('--preview-refresh', *self.live, error='pinned_routes_exceed_limit')
        options = ['--max-exits', '3']
        self.enable(*options)
        self.observe(0, 400, age=2)
        self.assertEqual(self.cli('--refresh', *self.live, *options)['code'], 'unchanged')
        changed = [(name, routes[i-1][1]) for i, (name, _) in enumerate(routes)]
        self.source.write_bytes(vpn_country_routes.render('clash', self.pool, changed).to_bytes())
        self.cli('--refresh', *self.live, *options, error='policy_changed')
        self.assertEqual(self.out.read_bytes(), data)

    def test_no_downgrading_auth_or_socks_dns_even_for_omitted_rows(self):
        for link in ('http://LOGIN:PASS@third.invalid:80', 'https://LOGIN:PASS@first.invalid:9443',
                     'socks5h://[2001:db8::1]:1080'):
            extra = parse_exit(link, source=Source.OWNER_APPROVED)
            for auth in (False, True):
                self.source.write_bytes(vpn_devices.render_clash(
                    [*self.pool, extra], include_credentials=auth, confirm=auth).to_bytes())
                with patch('proxy_workbench.network.router_profile_personal.snapshot', side_effect=AssertionError):
                    self.cli('--preview-refresh', *self.live, error='personal_selection_unavailable')
        self.source.write_bytes(self.full)
        fixture.PoolTests.add(self, 'http://LOGIN:PASS@third.invalid:80', 'system')
        self.cli('--preview-refresh', *self.live, error='personal_selection_unavailable')
        self.assertFalse(self.out.exists())
        self.assertFalse(self.state.exists())

    def test_consent_expiry_options_and_inputs(self):
        for args in ([], ['--enable-refresh'], ['--preview-refresh', '--confirm-nodes-only'],
                     ['--preview-refresh', '--input-format', 'links'],
                     ['--preview-refresh', '--include-credentials', '--confirm-credentials']):
            self.cli(*self.live, *args, error='invalid_arguments')
        preview = self.cli('--preview-refresh', *self.live)
        confirm = ['--enable-refresh', '--confirm-preview', preview['preview_token'], *self.live]
        with patch.object(time, 'time', return_value=preview['preview_expires_at']):
            self.cli(*confirm, error='preview_expired')
        self.observe(2, 70, age=2)
        self.cli(*confirm, error='preview_expired')
        result = self.enable()
        previous = self.out.read_bytes()
        self.cli('--refresh', error='approval_mismatch')
        self.cli('--refresh', *self.live, '--max-exits', '2', error='approval_mismatch')
        with patch.object(time, 'time', return_value=result['expires_at']):
            self.cli('--refresh', *self.live, error='approval_expired')
        with patch.object(time, 'time', return_value=self.now + 900):
            self.cli('--refresh', *self.live, error='checks_expired')
        self.source.write_bytes(self.render(self.pool[0]))
        with patch('proxy_workbench.network.router_profile_personal.snapshot', side_effect=AssertionError):
            self.cli('--refresh', *self.live, error='selection_changed')
        self.source.write_bytes(vpn_devices.render_clash(self.pool).to_bytes())
        self.cli('--refresh', *self.live, error='policy_changed')
        self.source.write_bytes(self.full + b' ')
        self.cli('--refresh', *self.live, error='policy_changed')
        self.source.write_bytes(self.full)
        row = self.rows[self.links[2]]
        row['revision'] += 1
        self.db.execute('UPDATE personal SET revision=?,checked_at=NULL WHERE id=?', (row['revision'], row['id']))
        self.db.execute('UPDATE accesses SET access_revision=? WHERE id=?', (row['revision'], row['id']))
        self.observe(2, 1, age=1)
        self.cli('--refresh', *self.live, error='policy_changed')
        self.assertEqual(self.out.read_bytes(), previous)

    def test_replaced_database_cannot_supply_checks_and_revocation_works_without_it(self):
        self.enable()
        previous = self.out.read_bytes()
        self.db.close()
        self.desk._db.clear()
        source = self.desk.path
        copy = self.root / 'copy.sqlite3'
        copy.write_bytes(source.read_bytes())
        copy.chmod(0o600)
        copy.replace(source)
        self.cli('--refresh', *self.live, error='policy_changed')
        source.rename(copy)
        self.cli('--refresh', *self.live, error='personal_checks_unavailable')
        self.assertEqual(self.cli('--revoke-refresh')['code'], 'refresh_revoked')
        self.cli('--refresh', *self.live, error='refresh_revoked')
        self.assertEqual(self.out.read_bytes(), previous)

    def test_final_recheck_catches_change_during_write(self):
        self.enable()
        previous = self.out.read_bytes()
        self.observe(0, 400, age=2)
        save = router_profile_refresh._save

        def race(*args):
            result = save(*args)
            self.observe(2, 1, age=1)
            return result

        with patch.object(router_profile_refresh, '_save', side_effect=race):
            self.cli('--refresh', *self.live, error='selection_changed')
        self.assertEqual(self.out.read_bytes(), previous)
        self.assertEqual(self.cli('--refresh', *self.live)['code'], 'updated')
        self.assertEqual(self.out.read_bytes(), self.render(self.pool[2]))
