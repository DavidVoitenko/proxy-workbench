"""Two consecutive private CLI checkpoints, using mock routes and loopback TLS only."""
from copy import copy, deepcopy
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair_checkpoint as progress
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.own import history_family as family
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.proxies.own import test_family226 as saved, test_ipv6218 as site


class PreviousCheckpoint(unittest.TestCase):
    def setUp(self):
        saved.SiteExport.setUp(self)
        self.saved = {}

    args = saved.SiteExport.args
    cli = saved.SiteExport.cli
    private = saved.SiteExport.private
    export = saved.SiteExport.export
    access = saved.SiteExport.access
    _serve = saved.SiteExport._serve

    def pair(self, code, *flags, previous='morning', current='second'):
        return self.export(code, '--previous', previous, *flags, name=current)

    def write(self, code, *tokens, confirm=True, require='both'):
        return self.pair(code, '--require', require, '--select', *tokens, '--output', str(self.output),
                         *(['--confirm-credentials'] if confirm else []))

    def test_real_cli_pair_tokens_confirmation_and_order(self):
        server = self._serve(saved.PASS * 6)
        self.access(server, rows=3)
        lines = self.input.read_text().splitlines()
        for name in ('morning', 'second'):
            self.cli(0, '--checkpoint', name)
        files = {path: path.read_bytes() for path in self.home.glob('*.json')}
        report = self.pair(0)
        self.assertLess(report['previous_started'], report['started'])
        first, _, third = report['rows']
        self.assertEqual((third['line'], third['previous_exit_family'], third['target_family']), (3, 6, 6))
        self.assertLess(third['previous_checked_at'], report['started'])
        self.assertLessEqual(report['started'], third['echo_at'])
        token = first['token']
        self.assertEqual(self.write(2, token, confirm=False)['error'], 'confirmation_required')
        self.assertEqual(self.write(2, token, require='site')['error'], 'selection_changed')
        self.assertEqual(self.write(2, self.export(0, name='second')['rows'][0]['token'])['error'],
                         'selection_changed')
        self.assertEqual(self.write(0, third['token'], token)['exported'], 2)
        self.assertEqual(self.output.read_text().splitlines(), lines[::-2])
        if os.name == 'posix':
            self.assertFalse(self.output.stat().st_mode & 0o077)
        self.assertEqual(files, {path: path.read_bytes() for path in self.home.glob('*.json')})
        self.assertEqual(len(server.requests), 12)

    def save(self, name, started, *cases, retry_at=None):
        self.input.write_text(''.join(f'http://hidden-{i}:hidden-password@proxy.invalid:8041\n'
                                      for i in range(len(cases))))

        async def measure(checkpoint, rows, *_):
            checkpoint.started = started
            checkpoint.retry_at = retry_at
            for row, (peer, target, *flags) in zip(rows, cases, strict=True):
                if 'unverified' not in flags:
                    row['_address'] = progress._digest('address2' if 'address' in flags else 'address1')
                    row['_path'] = progress._digest('path2' if 'path' in flags else 'path1')
                if peer is not None:
                    row['echo'] = family.outcome('passed', started + 1, peer) if type(peer) is int else (
                        family.outcome(peer, started + 1))
                if target is not None:
                    at = started if 'reversed' in flags else started + (40 if 'late' in flags else 2)
                    row['ipv6'] = family.outcome(target, at)
            checkpoint.save()
            # finish() removes the private network fields from the CLI response.
            self.saved[name] = copy(checkpoint)
            self.saved[name].rows = deepcopy(rows)
            return 'deadline'

        with patch.object(progress._Checkpoint, 'measure', measure):
            self.cli(3, '--checkpoint', name)
        self.lookup.assert_not_called()

    def test_required_side_must_pass_on_same_line_twice(self):
        now = time.time()
        self.save('morning', now - 60, (4, 'passed'), (6, 'unconfirmed'), (None, 'passed'),
                  (6, 'blocked'), ('unconfirmed', 'passed'), (6, 'passed'))
        self.save('second', now - 30, (6, 'passed'), (6, 'passed'), (6, None),
                  (6, 'interrupted'), (6, 'passed'), ('passed', 'blocked'))
        both = self.pair(3)
        self.assertEqual([row['reasons'] for row in both['excluded']], [
            ['previous_exit_ipv4'], ['previous_site_unconfirmed'],
            ['site_incomplete', 'previous_echo_incomplete'], ['site_incomplete', 'previous_site_failed'],
            ['previous_echo_unconfirmed'], ['exit_unknown', 'site_failed']])
        sites = self.pair(0, '--require', 'site')['rows']
        self.assertEqual([row['line'] for row in sites], [1, 5])
        self.assertEqual(sites[0]['warnings'], ['previous_exit_ipv4'])
        self.assertIsNone(sites[1]['previous_echo_at'])
        exits = self.pair(0, '--require', 'exit')['rows']
        self.assertEqual([row['line'] for row in exits], [2, 4])
        self.assertEqual(exits[1]['warnings'], ['site_incomplete', 'previous_site_failed'])
        self.assertIsNone(exits[0]['previous_target_family'])
        self.assertEqual(self.write(0, exits[0]['token'], require='exit')['exported'], 1)
        self.assertEqual(self.output.read_text().strip(), self.input.read_text().splitlines()[1])

    def test_path_resolution_time_and_pause_reasons(self):
        now = time.time()
        self.save('morning', now - 60, *((6, 'passed', key) for key in
                  ['address', 'path', 'unverified', 'late', 'reversed', 'ok']))
        self.save('second', now - 30, *([(6, 'passed')] * 5), (None, None, 'unverified'), retry_at=now + 300)
        paused = self.pair(3)
        self.assertEqual(paused['retry_at'], now + 300)
        self.assertTrue(all('retry_after' in item['reasons'] for item in paused['excluded']))
        with patch.object(time, 'time', return_value=now + 301):
            report = self.pair(3, '--require', 'exit')
        self.assertEqual([item['reasons'] for item in report['excluded']], [
            ['proxy_address_changed'], ['connection_path_changed'], ['previous_network_unverified'],
            ['runs_overlap'], ['previous_inconsistent_times'], ['echo_incomplete']])
        self.saved['morning'].delay(now - 20)
        # Resuming after the deadline must not erase the earlier conflict.
        self.saved['morning'].retry_at = None
        self.saved['morning'].save()
        self.assertIn('previous_retry_after', self.pair(3)['excluded'][0]['reasons'])

    def test_never_skip_an_unsent_run_or_advance_on_resume(self):
        now = time.time()
        self.save('morning', now - 90, (6, 'passed'))
        self.save('skipped', now - 60, (None, None, 'unverified'))
        self.assertEqual(self.pair(3, current='skipped')['rows'], [])
        self.save('second', now - 30, (6, 'passed'))
        self.assertEqual(self.pair(2)['error'], 'not_consecutive')
        self.assertEqual(self.pair(2, current='skipped')['error'], 'not_consecutive')
        self.assertEqual(self.pair(2, previous='second', current='morning')['error'], 'checkpoint_order')
        self.assertEqual(self.pair(2, previous='second')['error'], 'invalid_arguments')
        self.assertEqual(self.pair(2, '--previous', 'skipped')['error'], 'invalid_arguments')
        self.assertEqual(self.pair(2, '--checkpoint', 'skipped')['error'], 'invalid_arguments')
        self.assertEqual(self.pair(3, previous='skipped')['excluded'][0]['reasons'],
                         ['previous_echo_incomplete', 'previous_site_incomplete'])
        self.cli(0, '--resume', 'morning')
        self.assertEqual(self.pair(2)['error'], 'not_consecutive')

    def test_missing_link_or_marker_never_affects_single_export(self):
        now = time.time()
        self.save('morning', now - 60, (6, 'passed'))
        self.save('second', now - 30, (6, 'passed'))
        marker = self.home / progress._HEAD
        with maintenance.exclusive_lock(marker.with_suffix('.lock')):
            self.assertEqual(self.pair(2)['error'], 'checkpoint_busy')
            self.assertEqual(self.export(0)['rows'][0]['line'], 1)
        backup = marker.rename(self.home / 'backup.json')
        self.assertEqual(self.pair(2)['error'], 'not_consecutive')
        self.assertFalse(marker.exists())
        backup.rename(marker)
        self.saved['morning'].run = None
        self.saved['morning'].save()
        self.assertEqual(self.pair(2)['error'], 'not_consecutive')
        self.assertEqual(self.export(0)['rows'][0]['line'], 1)
        vault = ['ipv6-pair', 'export', '--data', str(self.home), '--target', site.SITE, '--ipv6', site.IP]
        self.assertEqual(self.cli(2, argv=vault + ['--previous', 'morning'])['error'], 'invalid_arguments')

    def test_each_start_and_measurement_must_still_be_current(self):
        now = time.time()
        self.save('morning', now - 60, (6, 'passed'))
        self.save('second', now - 30, (6, 'passed'))
        with patch.object(time, 'time', return_value=now + 3540):
            token = self.pair(0)['rows'][0]['token']
        with patch.object(time, 'time', return_value=now + 3540.1):
            self.assertEqual(self.write(2, token)['error'], 'checkpoint_expired')
        with patch.object(time, 'time', return_value=now - 29):
            self.assertEqual(self.pair(3)['excluded'][0]['reasons'], ['site_invalid_time'])
            self.assertEqual(self.write(2, token)['error'], 'selection_changed')
        self.saved['morning'].started = now - 30
        self.saved['morning'].rows[0] = self.saved['second'].rows[0]
        self.saved['morning'].save()
        self.assertEqual(self.pair(2)['error'], 'checkpoint_order')
        self.assertFalse(self.output.exists())

    def test_recheck_both_snapshots_policy_inputs_and_network_before_publish(self):
        now = time.time()
        self.save('morning', now - 60, (6, 'passed'))
        self.save('second', now - 30, (6, 'passed'))
        token = self.pair(0)['rows'][0]['token']
        with maintenance.exclusive_lock(self.path.with_suffix('.lock')):
            self.assertEqual(self.pair(2)['error'], 'checkpoint_busy')
        self.assertEqual(self.pair(2, '--target', site.SITE + '2')['error'], 'checkpoint_changed')
        self.routes.return_value = ('changed',)
        self.assertEqual(self.pair(2)['error'], 'checkpoint_changed')
        self.routes.return_value = ('fixture',)
        raw = self.input.read_text()
        self.input.write_text(raw.replace('hidden-password', 'hidden-new'))
        self.assertEqual(self.pair(2)['error'], 'checkpoint_changed')
        self.input.write_text(raw)
        deny = self.home / 'denylist.txt'
        deny.write_text('http://proxy.invalid:8041')
        self.assertEqual(self.pair(3)['excluded'][0]['reasons'], ['local_denied'])
        deny.write_text('192.0.2.1')
        self.assertEqual(self.write(2, token)['error'], 'selection_changed')
        before = set(self.output.parent.iterdir())
        original = workspace_transfer._write_exclusive
        for name in ('morning', 'second'):
            def change(*args):
                original(*args)
                self.saved[name].save()

            token = self.pair(0)['rows'][0]['token']
            with patch.object(workspace_transfer, '_write_exclusive', change):
                self.assertEqual(self.write(2, token)['error'], 'selection_changed')
            self.assertEqual(set(self.output.parent.iterdir()), before)
