"""Parallel preparation with temporary publishers, real cache locks and fake HTTPS."""
import os
import sys
from threading import Barrier, Event, current_thread
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import prepare
from tests.delivery import test_prepare236 as fixtures


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class ParallelPreparation(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.Preparation()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.fx.flags.append('--parallel')

    def test_overlapping_requests_share_one_release_then_verify_offline(self):
        fx = self.fx
        both = Barrier(2, timeout=5)
        threads = {}

        def reply(host, path, deadline, **options):
            name = path.rsplit('/', 1)[1]
            threads[name] = current_thread()
            if name in ('catalog.json', 'updates.json'):
                both.wait()
            if '/mihomo/' in path:
                self.assertTrue((fx.app.cache / 'v7').is_dir())
            return fx.reply(host, path, deadline, **options)

        fx.app.http.side_effect = reply
        ready = fx.cli(*fx.approve())
        self.assertEqual(set(ready['verified']), {'data_set', 'core', 'desktop'})
        self.assertEqual(fx.app.http.call_count, 10)
        self.assertEqual(len(threads), 10)
        self.assertIs(threads['catalog.json'], current_thread())
        self.assertIs(threads[ready['verified']['core']['archive']], current_thread())
        self.assertFalse(threads['updates.json'].is_alive())
        fx.app.http.reset_mock()
        with patch.object(prepare, 'ThreadPoolExecutor', side_effect=AssertionError):
            self.assertEqual(fx.cli('--verify-cache'), ready)
        fx.app.http.assert_not_called()
        self.assertFalse(fx.fx.live.exists())
        self.assertFalse(fx.app.selection.exists())

    def test_parallel_requires_both_branches_and_its_own_approval(self):
        fx = self.fx
        parallel = fx.cli()
        self.assertTrue(parallel['plan']['parallel'])
        fx.flags.remove('--parallel')
        serial = fx.cli()
        self.assertNotIn('parallel', serial['plan'])
        self.assertEqual(fx.cli('--download', parallel['download_sha256'], error=True)['code'],
                         'download_plan_mismatch')
        self.assertEqual(fx.cli('--parallel', '--download', serial['download_sha256'], error=True)['code'],
                         'download_plan_mismatch')
        for flags in (['--desktop'], ['--core', '--data-set']):
            fx.flags = flags
            self.assertEqual(fx.cli('--parallel', error=True)['code'], 'parallel_components_required')
        fx.app.http.assert_not_called()

    def test_bad_desktop_pin_withholds_data_approval(self):
        fx = self.fx
        fx.flags.remove('--core')
        approval = fx.approve()
        fx.desktop.catalog += b' '
        failed = fx.cli(*approval, error=True)
        self.assertEqual((failed['phase'], failed['component'], failed['code']),
                         ('download', 'desktop', 'catalog_mismatch'))
        self.assertFalse(fx.desktop.target.exists())
        self.assertFalse(fx.app.selection.exists())

    def _interrupt_core(self, interrupt):
        fx = self.fx
        fx.flags = ['--parallel', '--desktop', '--core']
        started, stopped = Event(), Event()
        workers, cancelled = [], []

        def waiting(data, approved, active):
            workers.append(current_thread())
            started.set()
            if stopped.wait(5):
                try:
                    active()
                except prepare.VpnError as exc:
                    cancelled.append(exc.code)
                    raise

        def stop(args, *, check):
            self.assertTrue(started.wait(5))
            if interrupt:
                raise KeyboardInterrupt
            return {'core': {}}

        with patch.object(prepare, 'Event', return_value=stopped), \
                patch.object(prepare.installers, 'desktop_download', waiting), \
                patch.object(prepare.core, 'update', stop):
            if interrupt:
                with self.assertRaises(KeyboardInterrupt):
                    fx.cli(*fx.approve())
            else:
                failed = fx.cli(*fx.approve(), error=True)
                self.assertEqual((failed['phase'], failed['component'], failed['code']),
                                 ('download', 'core', 'core_pin_mismatch'))
        self.assertEqual(cancelled, ['download_cancelled'])
        self.assertFalse(workers[0].is_alive())
        self.assertFalse(fx.fx.live.exists())
        fx.app.http.assert_not_called()

    def test_core_failure_stops_and_joins_desktop_before_reporting(self):
        self._interrupt_core(False)

    def test_main_interrupt_stops_and_joins_desktop(self):
        self._interrupt_core(True)

    def test_worker_interrupt_propagates(self):
        fx = self.fx
        with patch.object(prepare.installers, 'desktop_download', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                fx.cli(*fx.approve())
