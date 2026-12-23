"""Read the last two sealed site checkpoints through the CLI with synthetic evidence."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.own import check_ipv6 as personal_check_ipv6
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.sites import test_ipv6_pair_previous as checkpoints


class CompareCheckpoints(unittest.TestCase):
    setUp = checkpoints.PreviousCheckpoint.setUp
    save = checkpoints.PreviousCheckpoint.save
    args = checkpoints.PreviousCheckpoint.args
    cli = checkpoints.PreviousCheckpoint.cli
    private = checkpoints.PreviousCheckpoint.private
    export = checkpoints.PreviousCheckpoint.export
    _serve = checkpoints.PreviousCheckpoint._serve
    access = checkpoints.PreviousCheckpoint.access

    def compare(self, code, *extra, previous='morning', current='second'):
        argv = self.args('--checkpoint', current)
        argv[1] = 'compare'
        argv = argv[:argv.index('--confirm-owned')] + list(extra)
        if previous is not None:
            argv += ['--previous', previous]

        def files():
            def content(path):
                try:
                    return path.read_bytes()
                except PermissionError:
                    # Windows locks the first byte against reads too. The
                    # enclosing test checks its bytes again after releasing it.
                    if os.name != 'nt' or path != self.path.with_suffix('.lock'):
                        raise
                    return None

            return {p: (p.stat().st_mtime_ns, content(p)) for p in self.home.iterdir()}

        original = files()
        self.lookup.reset_mock()
        with (patch.object(ipv6_pair, '_execute', side_effect=AssertionError('measurement')),
              patch.object(workspace_transfer, '_publish_file', side_effect=AssertionError('publication')),
              patch('socket.getaddrinfo', side_effect=AssertionError('DNS')),
              patch('socket.socket.connect', side_effect=AssertionError('connection'))):
            report = self.cli(code, argv=argv)
        self.lookup.assert_not_called()
        self.assertEqual(original, files())
        self.assertFalse(self.output.exists())
        self.assertNotRegex(json.dumps(report), r'token|[a-f0-9]{32}|https?://|my-proxies|password')
        return report

    def test_loopback_site_checkpoints_without_replaying_requests(self):
        echo = personal_check_ipv6.PEER_FAMILY
        server = self._serve([(200, echo[6]), (200, b'private-body'), (200, echo[4]), (404, b'')])
        self.access(server)
        self.cli(0, '--checkpoint', 'morning')
        self.cli(1, '--checkpoint', 'second')
        row, = self.compare(1)['rows']
        self.assertEqual(row['exit']['change'], 'lost')
        self.assertEqual(row['site']['change'], 'lost')
        self.assertEqual([path for path, _ in server.requests], ['/ip', '/health'] * 2)

    def test_independent_changes_in_input_order_and_counts(self):
        now = time.time()
        self.save('morning', now - 60, (6, 'passed'), (4, 'blocked'), (6, 'blocked'), (4, 'passed'))
        self.save('second', now - 30, (6, 'service_error'), (4, 'passed'), (4, 'blocked'), (6, 'passed'))
        report = self.compare(1)
        self.assertEqual((report['previous_started'], report['started']), (now - 60, now - 30))
        self.assertEqual(report['counts']['exit'], dict(stable_ipv6=1, stable_ipv4=1, lost=1, restored=1))
        self.assertEqual(report['counts']['site'], dict(stable_passed=1, stable_failed=1, lost=1, restored=1))
        self.assertEqual([(r['line'], r['exit']['change'], r['site']['change']) for r in report['rows']],
                         [(1, 'stable_ipv6', 'lost'), (2, 'stable_ipv4', 'restored'),
                          (3, 'lost', 'stable_failed'), (4, 'restored', 'stable_passed')])
        self.assertEqual(report['rows'][2]['exit'], dict(previous='ipv6', current='ipv4', change='lost', reasons=[]))
        self.assertEqual(report['rows'][1]['site'], dict(previous='failed', current='passed',
                                                         change='restored', reasons=[]))
        self.assertEqual(self.export(3, '--previous', 'morning', name='second')['rows'], [])

    def test_failed_echo_incomplete_and_inconclusive_results_never_supply_negative_evidence(self):
        now = time.time()
        self.save('morning', now - 60, *([(6, 'passed')] * 7), ('service_error', 'unconfirmed'))
        self.save('second', now - 30, ('service_error', 'passed'), ('passed', 'blocked'), (None, None),
                  ('interrupted', 'interrupted'), ('unconfirmed', 'unconfirmed'), ('proxy_error', 'auth_failed'),
                  ('timeout', 'timeout'), (6, 'passed'))
        report = self.compare(3)
        self.assertEqual(report['counts']['exit'], dict(unknown=8))
        self.assertEqual(report['counts']['site'], dict(stable_passed=1, lost=1, unknown=6))
        self.assertEqual([(r['exit']['current'], r['site']['current']) for r in report['rows']],
                         [('echo_failed', 'passed'), ('family_unknown', 'failed'), ('missing', 'missing'),
                          ('interrupted', 'interrupted'), ('unconfirmed', 'unconfirmed'),
                          ('proxy_failure', 'proxy_failure'), ('inconclusive', 'inconclusive'), ('ipv6', 'passed')])

    def test_time_path_and_pauses_override_apparent_changes(self):
        now = time.time()
        self.save('morning', now - 60, *((6, 'passed', key) for key in
                  ['address', 'path', 'unverified', 'late', 'reversed', 'ok']))
        self.save('second', now - 30, *([(4, 'blocked')] * 5), (4, 'blocked', 'late'), retry_at=now + 5)
        # The comparisons straddle the exact retry boundary even if the CI
        # host pauses while the synthetic checkpoints are being written.
        with patch.object(time, 'time', return_value=now):
            paused = self.compare(3)
        self.assertEqual(paused['retry_at'], now + 5)
        self.assertTrue(all('retry_after' in r['site']['reasons'] for r in paused['rows']))
        with patch.object(time, 'time', return_value=now + 5):
            report = self.compare(3)
        for key in ('exit', 'site'):
            self.assertEqual(report['counts'][key], dict(not_comparable=6))
            self.assertEqual([r[key]['reasons'] for r in report['rows']],
                             [['proxy_address_changed'], ['connection_path_changed'], ['previous_network_unverified'],
                              ['runs_overlap'], ['previous_inconsistent_times'], ['site_invalid_time']])
        self.saved['morning'].delay(now - 20)
        self.saved['morning'].retry_at = None
        self.saved['morning'].save()
        with patch.object(time, 'time', return_value=now + 12):
            report = self.compare(3)
        self.assertEqual(report['previous_retry_at'], now - 20)
        self.assertEqual(report['rows'][-1]['exit']['reasons'], ['previous_retry_after'])

    def test_one_unverified_side_and_recorded_recheck_order_do_not_weaken_export(self):
        now = time.time()
        self.save('morning', now - 60, (6, 'passed'))
        self.save('second', now - 30, (6, 'passed', 'reversed'))
        latest = self.saved['second']
        latest.rows[0]['_echo_after_site'] = True
        latest.save()
        self.assertEqual(self.compare(0)['counts'], dict(exit={'stable_ipv6': 1}, site={'stable_passed': 1}))
        latest.rows[0]['_unverified'] = ['ipv6']
        latest.save()
        row, = self.compare(3)['rows']
        self.assertEqual(row['exit']['change'], 'stable_ipv6')
        self.assertEqual(row['site']['change'], 'not_comparable')
        self.assertEqual(row['site']['reasons'], ['network_unverified'])
        preview = self.export(3, '--previous', 'morning', '--require', 'exit', name='second')
        self.assertEqual(preview['excluded'][0]['reasons'], ['network_unverified'])
        (self.home / 'denylist.txt').write_text('http://proxy.invalid:8041')
        self.assertEqual(self.compare(3)['rows'][0]['exit']['reasons'], ['local_denied'])

    def test_order_binding_age_and_read_only_arguments(self):
        self.assertEqual(self.compare(2)['error'], 'checkpoint_missing')
        now = time.time()
        self.save('morning', now - 90, (6, 'passed'))
        self.save('skipped', now - 60, (None, None, 'unverified'))
        self.save('second', now - 30, (6, 'passed'))
        self.assertEqual(self.compare(2)['error'], 'not_consecutive')
        self.assertEqual(self.compare(2, current='skipped')['error'], 'not_consecutive')
        self.assertEqual(self.compare(2, current='skipped', previous='second')['error'], 'checkpoint_order')
        self.assertEqual(self.compare(2, previous='second')['error'], 'invalid_arguments')
        self.assertEqual(self.compare(2, previous=None)['error'], 'invalid_arguments')
        for flags in (('--previous', 'skipped'), ('--checkpoint', 'skipped'), ('--output', str(self.output)),
                      ('--select', 'hidden-token'), ('--confirm-credentials',), ('--require', 'exit'), ('--resume',)):
            self.assertEqual(self.compare(2, *flags)['error'], 'invalid_arguments')
        self.assertEqual(self.compare(3, previous='skipped')['counts']['site'], dict(unknown=1))
        lock = self.path.with_suffix('.lock')
        with maintenance.exclusive_lock(lock) as stream:
            stream.seek(0)
            original_lock = stream.read()
            self.assertEqual(self.compare(2)['error'], 'checkpoint_busy')
        self.assertEqual(lock.read_bytes(), original_lock)
        with patch.object(time, 'time', return_value=now + 3541):
            self.assertEqual(self.compare(2, previous='skipped')['error'], 'checkpoint_expired')
        self.routes.return_value = ('changed',)
        self.assertEqual(self.compare(2, previous='skipped')['error'], 'checkpoint_changed')
        self.routes.return_value = ('fixture',)
        self.input.write_text(self.input.read_text().replace('password', 'other'))
        self.assertEqual(self.compare(2, previous='skipped')['error'], 'checkpoint_changed')
