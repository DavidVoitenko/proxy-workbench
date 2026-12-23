"""Offline router-profile CLI, including interrupted and competing local updates."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network import router_profile_refresh as refresh
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import country_routes as vpn_country_routes
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.network.test_router_profile137 import RULES
from tests.vpn.clients.test_vpn_devices import CONSENT, PRIVATE, URIS


class RouterRefresh(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'secret-input.yaml'
        self.out = self.home / 'secret-output.yaml'
        self.state = self.home / '.secret-output.yaml.refresh.json'
        self.pool = sorted((parse_exit(u, source=Source.OWNER_APPROVED) for u in URIS), key=lambda x: x.id)
        self.source.write_bytes(self.render(self.pool))
        self.source.chmod(0o600)
        self.args = ['router-profile', '--input', str(self.source), '--output', str(self.out),
                     '--max-exits', '2', '--confirm-owner']

    def render(self, pool):
        return vpn_devices.render_clash(pool, destination_policy=RULES, **CONSENT).to_bytes()

    def private(self, text):
        # Hexadecimal digests are random here. Any port number can occur inside
        # one by chance, so remove whole digests and search everything else.
        text = re.sub(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])', '<digest>', text)
        for value in (*PRIVATE, 'exit-', 'secret-', 'private-site.invalid', str(self.home)):
            self.assertNotIn(value, text)

    def cli(self, *args, error=None, previous=()):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = __main__.main([*self.args, *args])
        self.private(stdout.getvalue() + stderr.getvalue())
        self.assertEqual(code, 2 if error else 0, stderr.getvalue())
        if error:
            self.assertEqual(json.loads(stderr.getvalue()), dict(ok=False, code=error))
            self.assertEqual([json.loads(s)['code'] for s in stdout.getvalue().splitlines()], list(previous))
            return
        self.assertFalse(stderr.getvalue())
        result = json.loads(stdout.getvalue())
        self.assertTrue(result['ok'])
        return result

    def test_explicit_enrollment_only_and_no_homeproxy_or_urls(self):
        self.args.pop()
        self.cli('--enable-refresh', error='confirmation_required')
        self.args.append('--confirm-owner')
        self.cli('--refresh', error='approval_unavailable')
        self.cli('--enable-refresh', '--include-credentials', error='confirmation_required')
        self.cli('--watch', '1', error='invalid_arguments')
        self.cli('--watch', '0', '--refresh', error='invalid_arguments')
        self.cli('--enable-refresh', '--target', 'homeproxy', '--confirm-nodes-only', error='invalid_arguments')
        self.cli('--enable-refresh', '--input', 'https://secret-input.invalid', error='input_unavailable')
        self.assertFalse(self.out.exists())
        self.cli()
        saved = self.out.read_bytes()
        self.cli('--enable-refresh', error='output_exists')
        self.cli('--refresh', error='approval_unavailable')
        self.assertEqual(self.out.read_bytes(), saved)
        self.assertFalse(self.state.exists())

    def test_switch_exact_subset_then_return_to_original_selection(self):
        full = self.source.read_bytes()
        self.assertEqual(self.cli('--enable-refresh')['code'], 'refresh_enabled')
        original = self.out.read_bytes()
        self.assertEqual(original, vpn_devices.render_clash(self.pool[:2], destination_policy=RULES).to_bytes())
        stamp = self.out.stat()
        self.assertEqual(self.cli('--refresh')['code'], 'unchanged')
        self.assertTrue(os.path.samestat(stamp, self.out.stat()))
        update = self.render(self.pool[2:])
        self.source.write_bytes(update)
        self.assertEqual(self.cli('--refresh')['code'], 'updated')
        self.assertFalse(os.path.samestat(stamp, self.out.stat()))
        expected = vpn_devices.render_clash(self.pool[2:], destination_policy=RULES).to_bytes()
        self.assertEqual(self.out.read_bytes(), expected)
        self.assertEqual(self.source.read_bytes(), update)
        state = self.state.read_text()
        self.private(state)
        with self.assertRaises(AssertionError):
            self.private(state.replace('"count":2', '"count":2,"port":8443'))
        if os.name == 'posix':
            for path in (self.out, self.state):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.source.write_bytes(full)
        self.assertEqual(self.cli('--refresh')['code'], 'updated')
        self.assertEqual(self.out.read_bytes(), original)
        self.cli(error='output_exists')

    def test_refresh_compares_change_times_between_handles(self):
        # Windows can report creation time for a path and change time for a handle.
        original = os.fstat
        offset = 1000

        def handle(fd):
            fields, named = original(fd).__reduce__()[1]
            named['st_ctime_ns'] += offset
            return os.stat_result(fields, named)

        with patch.object(os, 'fstat', side_effect=handle):
            self.assertEqual(self.cli('--enable-refresh')['code'], 'refresh_enabled')
            self.assertEqual(self.cli('--refresh')['code'], 'unchanged')
            _, info = refresh._read(self.source, self.source.stat().st_size, 'input_unavailable')
            offset += 1
            with self.assertRaisesRegex(refresh.VpnError, 'refresh_conflict'):
                refresh._check(self.source, refresh._revision(info))

    def test_reject_incomplete_policy_and_member_changes_even_when_omitted(self):
        self.cli('--enable-refresh')
        saved = self.out.read_bytes()
        for data, code in (
                (b'{"mode":', 'invalid_profile'),
                (self.render(self.pool[:1]), 'incomplete_selection'),
                (self.render(self.pool[:3]), 'incomplete_selection'),
                (vpn_devices.render_clash(self.pool, **CONSENT).to_bytes(), 'policy_changed'),
                (self.render(self.pool).replace(b'PRIVATE-password', b'PRIVATE-other'), 'unapproved_exit'),
                (self.render(self.pool).replace(b'private-host.invalid', b'other-host.invalid'), 'unapproved_exit'),
                (self.render(self.pool).replace(b'"tls":false', b'"tls":true'), 'invalid_profile'),
                (self.render(self.pool).replace(b'"Personal"', b'"secret-selector"'), 'invalid_profile'),
                (self.render(self.pool).replace(b'"udp":false', b'"udp":true'), 'invalid_profile')):
            self.source.write_bytes(data)
            self.cli('--refresh', error=code)
            self.assertEqual(self.out.read_bytes(), saved)
        self.source.write_bytes(self.render(self.pool[2:]))
        self.cli('--refresh', '--max-exits', '3', error='approval_mismatch')
        self.cli('--refresh', '--max-bytes', '5000', error='approval_mismatch')
        self.cli('--refresh', '--include-credentials', '--confirm-credentials', error='approval_mismatch')
        self.assertEqual(self.out.read_bytes(), saved)

    def test_no_trimming_new_selection_to_fit_byte_limit(self):
        small = self.render(self.pool[:2])
        large = self.render(self.pool[2:])
        # Pick an exact pair whose encoded byte size exceeds the original.
        if len(large) <= len(small):
            large = self.render(sorted(self.pool, key=lambda x: len(self.render([x])))[-2:])
        self.assertGreater(len(large), len(small))
        self.args.extend(['--include-credentials', '--confirm-credentials', '--max-bytes', str(len(small))])
        self.cli('--enable-refresh')
        self.assertEqual(self.out.read_bytes(), small)
        self.source.write_bytes(large)
        self.cli('--refresh', error='profile_too_large')
        self.assertEqual(self.out.read_bytes(), small)

    def test_deny_country_reassignment_and_rule_reordering(self):
        routes = [(f'host{i}.invalid', member.id) for i, member in enumerate(self.pool[:2])]
        first = vpn_country_routes.render('clash', self.pool[:2], routes).to_bytes()
        self.source.write_bytes(first)
        self.cli('--enable-refresh')
        saved = self.out.read_bytes()
        for new_routes in ([(name, routes[1-i][1]) for i, (name, _) in enumerate(routes)], routes[::-1]):
            changed = vpn_country_routes.render('clash', self.pool[:2], new_routes).to_bytes()
            if changed == first:
                doc = json.loads(first)
                doc['rules'][1:3] = reversed(doc['rules'][1:3])
                changed = json.dumps(doc).encode()
            self.source.write_bytes(changed)
            self.cli('--refresh', error='policy_changed')
            self.assertEqual(self.out.read_bytes(), saved)

    def test_watch_rechecks_every_poll_and_stops_on_local_revocation(self):
        self.cli('--enable-refresh')

        def poll(seconds):
            self.assertEqual(seconds, 5)
            if self.source.read_bytes() == self.render(self.pool):
                self.source.write_bytes(self.render(self.pool[2:]))
            else:
                self.assertEqual(self.cli('--revoke-refresh')['code'], 'refresh_revoked')

        with patch('proxy_workbench.network.router_profile.time.sleep', side_effect=poll) as sleep:
            self.cli('--refresh', '--watch', '5', error='refresh_revoked', previous=('unchanged', 'updated'))
        self.assertEqual(sleep.call_count, 2)
        self.source.write_bytes(self.render(self.pool))
        self.cli('--refresh', error='refresh_revoked')
        expected = vpn_devices.render_clash(self.pool[2:], destination_policy=RULES).to_bytes()
        self.assertEqual(self.out.read_bytes(), expected)

    def test_target_copy_edit_and_damaged_approval(self):
        self.cli('--enable-refresh')
        self.source.write_bytes(self.render(self.pool[2:]))
        replacement = self.home / 'new'
        replacement.write_bytes(self.out.read_bytes())
        replacement.chmod(0o600)
        replacement.replace(self.out)
        self.cli('--refresh', error='refresh_conflict')
        self.out.write_bytes(b'owner edit')
        self.cli('--refresh', error='refresh_conflict')
        self.state.write_bytes(b'{}')
        self.cli('--refresh', error='invalid_approval')
        self.assertEqual(self.out.read_bytes(), b'owner edit')

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions and advisory lock')
    def test_private_paths_no_links_or_concurrent_writer(self):
        self.cli('--enable-refresh')
        self.source.write_bytes(self.render(self.pool[2:]))
        original = self.out.read_bytes()
        with refresh._locked(self.home):
            self.cli('--refresh', error='refresh_busy')
        for path in (self.source, self.out, self.state):
            path.chmod(0o644)
            self.cli('--refresh', error='unsafe_permissions')
            path.chmod(0o600)
            link = self.home / 'link'
            os.link(path, link)
            self.cli('--refresh', error='unsafe_path')
            link.unlink()
            path.rename(link)
            path.symlink_to(link)
            self.cli('--refresh', error='unsafe_path')
            path.unlink()
            link.rename(path)
        self.assertEqual(self.out.read_bytes(), original)

    def test_racer_wins_new_destination_and_cannot_be_enrolled(self):
        save = refresh._save

        def race(*args):
            result = save(*args)
            self.out.write_bytes(b'owner file')
            self.out.chmod(0o600)
            return result

        with patch.object(refresh, '_save', side_effect=race):
            self.cli('--enable-refresh', error='refresh_conflict')
        self.assertFalse(self.state.exists())
        self.cli('--refresh', error='approval_unavailable')
        self.assertEqual(self.out.read_bytes(), b'owner file')

    def test_recheck_approval_after_preparing_new_file(self):
        self.cli('--enable-refresh')
        original = self.out.read_bytes()
        self.source.write_bytes(self.render(self.pool[2:]))
        save = refresh._save

        def race(*args):
            result = save(*args)
            self.state.write_bytes(b'{}')
            return result

        with patch.object(refresh, '_save', side_effect=race):
            self.cli('--refresh', error='invalid_approval')
        self.assertEqual(self.out.read_bytes(), original)
        self.assertEqual(self.state.read_bytes(), b'{}')

    def test_interrupted_atomic_replace_then_retry(self):
        self.cli('--enable-refresh')
        original = self.out.read_bytes()
        self.source.write_bytes(self.render(self.pool[2:]))
        replace = os.replace

        def fail_target(src, dst, **kwargs):
            if Path(dst).name == self.out.name:
                raise OSError('secret-failure')
            return replace(src, dst, **kwargs)
        with patch.object(os, 'replace', side_effect=fail_target):
            self.cli('--refresh', error='output_unavailable')
        self.assertEqual(self.out.read_bytes(), original)
        self.assertEqual(self.cli('--refresh')['code'], 'updated')
        self.assertFalse(list(self.home.glob('.pwb-router-*')))

    def test_source_or_output_changed_during_preparation(self):
        self.cli('--enable-refresh')
        original = self.out.read_bytes()
        save = refresh._save
        for path in (self.source, self.out):
            self.source.write_bytes(self.render(self.pool[2:]))

            def race(*args):
                result = save(*args)
                path.write_bytes(b'owner edit')
                return result
            with patch.object(refresh, '_save', side_effect=race):
                self.cli('--refresh', error='refresh_conflict')
            self.assertEqual(self.out.read_bytes(), original if path == self.source else b'owner edit')
