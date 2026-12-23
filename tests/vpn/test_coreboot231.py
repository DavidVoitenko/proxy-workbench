"""The macOS core lab must not send credentials to a port before checking its owner."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import VpnError

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
    import vpn_core_lab as lab


class Startup(unittest.TestCase):
    def test_controller_started_before_mixed_listener(self):
        child = Mock(pid=149)
        child.poll.return_value = None
        with (patch.object(mac, '_owns', side_effect=[False, False, True]) as owner,
              patch.object(lab.time, 'sleep') as sleep):
            lab._wait_mixed(child, 43210, lab.time.monotonic() + 1)
        self.assertEqual(owner.call_args_list, [call(149, 43210)] * 3)
        self.assertEqual(sleep.call_count, 2)

    def test_missing_listener_or_exited_core_cannot_pass(self):
        child = Mock(pid=149)
        child.poll.return_value = None
        with (patch.object(mac, '_owns', return_value=False) as owner,
              patch.object(lab.time, 'sleep'), patch.object(lab.time, 'monotonic', side_effect=[0, 1])):
            with self.assertRaisesRegex(VpnError, 'listener_unverified'):
                lab._wait_mixed(child, 43210, 1)
            owner.assert_called_once_with(149, 43210)
        child.poll.return_value = 1
        with patch.object(mac, '_owns', side_effect=AssertionError):
            with self.assertRaisesRegex(VpnError, 'core_exited'):
                lab._wait_mixed(child, 43210, 1)
