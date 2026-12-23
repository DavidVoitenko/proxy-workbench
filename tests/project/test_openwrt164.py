"""Upgrade guards with a fake procd and no package manager or live services."""
from contextlib import redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


OPENWRT = Path(__file__).resolve().parents[2] / 'packaging/openwrt'
spec = importlib.util.spec_from_file_location('stop_for_upgrade', OPENWRT / 'stop_for_upgrade.py')
upgrade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)


class OpenWrtUpgrade(unittest.TestCase):
    def setUp(self):
        self.listing = self.enterContext(patch.object(upgrade.subprocess, 'check_output'))
        self.stop = self.enterContext(patch.object(upgrade.subprocess, 'run'))
        self.exists = self.enterContext(patch.object(upgrade.Path, 'exists', autospec=True))
        self.sleep = self.enterContext(patch.object(upgrade.time, 'sleep'))
        self.active = b'{"proxy-workbench":{"instances":{"instance1":{"pid":123,"running":true}}}}'

    def test_waits_for_exit_and_checks_procd_again(self):
        self.listing.side_effect = [self.active, b'{}']
        self.exists.side_effect = [True, False]
        with redirect_stdout(io.StringIO()):
            upgrade.main()
        self.stop.assert_called_once_with(['/etc/init.d/proxy-workbench', 'stop'], check=True, timeout=5)
        self.exists.assert_called_with(Path('/proc/123'))
        self.sleep.assert_called_once()
        self.assertEqual(self.listing.call_count, 2)

    def test_stopped_or_disabled_is_a_noop(self):
        for result in (b'{}', b'{"proxy-workbench":{"triggers":[]}}'):
            self.listing.return_value = result
            upgrade.main()
        self.stop.assert_not_called()

    def test_ambiguous_pid_or_unavailable_procd_fails(self):
        self.listing.return_value = b'{"proxy-workbench":{"instances":{"instance1":{"pid":1}}}}'
        with self.assertRaisesRegex(SystemExit, 'PID'):
            upgrade.main()
        self.listing.side_effect = subprocess.TimeoutExpired('ubus', 5)
        with self.assertRaises(subprocess.TimeoutExpired):
            upgrade.main()
        self.stop.assert_not_called()

    def test_timeout_and_concurrent_restart_are_errors(self):
        self.listing.return_value = self.active
        self.exists.return_value = True
        with patch.object(upgrade.time, 'monotonic', side_effect=[0, 30]):
            with self.assertRaisesRegex(SystemExit, 'Timed out'):
                upgrade.main()
        self.exists.return_value = False
        with self.assertRaisesRegex(SystemExit, 'restarted'):
            upgrade.main()


@unittest.skipUnless(os.name == 'posix', 'needs a POSIX shell')
class OpenWrtInit(unittest.TestCase):
    def test_upgrade_skips_start_even_when_uci_enabled(self):
        script = r"""
. "$1"
config_load() { return 0; }
config_get_bool() { enabled=1; }
config_get() { echo "read port"; exit 0; }
PKG_UPGRADE=1 start_service || exit 1
echo "manual start"
PKG_UPGRADE= start_service
"""
        output = subprocess.check_output(
            ['sh', '-ec', script, 'test', OPENWRT / 'proxy-workbench.init'], text=True)
        self.assertEqual(output.splitlines(), ['manual start', 'read port'])
