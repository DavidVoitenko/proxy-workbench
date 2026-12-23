"""Review boot ordering and the two independent consent steps without starting services."""
import hashlib
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.linux import guard as vpn_linux_guard
from proxy_workbench.vpn.exits import VpnError
from tests.vpn import test_linux_guard193 as manual


_SYSTEMD = ('--systemd', 'arm64')
_ALWAYS = (*_SYSTEMD, '--always-on', '--confirm-network-loss')
_GUARD = 'proxy-workbench-guard.service'
_TUN = 'proxy-workbench-tun.service'


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class GuardBoot(unittest.TestCase):
    setUp = manual.Guard.setUp
    cli = manual.Guard.cli

    def test_explicit_consent_only_for_boot_capable_units(self):
        for args in [('--always-on', '--confirm-network-loss'), (*_SYSTEMD, '--confirm-network-loss')]:
            self.assertEqual(self.cli(*args, success=False)['error'], 'invalid_arguments')
        for confirm in [(), ('--confirm', self.cli(*_ALWAYS)['confirmation'])]:
            result = self.cli(*_SYSTEMD, '--always-on', *confirm, success=False)
            self.assertEqual(result['error'], 'network_loss_confirmation_required')
        with self.assertRaisesRegex(VpnError, 'network_loss_confirmation_required'):
            vpn_linux_guard.plan(self.input, self.target, 1234, systemd='arm64', confirm_owner=True,
                                 always_on=True, confirm_network_loss=1)
        self.assertFalse(self.target.exists())

    def test_boot_review_cannot_authorize_manual_or_reverse(self):
        ordinary = self.cli(*_SYSTEMD)
        boot = self.cli(*_ALWAYS)
        self.assertFalse(ordinary.get('always_on', False))
        self.assertTrue(boot['always_on'] and boot['requires_local_console'])
        self.assertFalse(boot['core_autostart'] or boot['written'] or boot['applied'])
        self.assertIn('block network access', boot['warning'])
        self.assertEqual(set(boot['sha256']), set(ordinary['sha256']))
        self.assertEqual([k for k, v in boot['sha256'].items() if v != ordinary['sha256'][k]], [_GUARD])
        for options, review in [(_ALWAYS, ordinary), (_SYSTEMD, boot)]:
            result = self.cli(*options, '--confirm', review['confirmation'], success=False)
            self.assertEqual(result['error'], 'plan_changed')
        self.assertFalse(self.target.exists())
        self.cli(*_SYSTEMD, '--confirm', ordinary['confirmation'])
        text = (self.target / _GUARD).read_text()
        for setting in ('[Install]', 'network-pre.target', 'DefaultDependencies=no'):
            self.assertNotIn(setting, text)

    @patch('subprocess.Popen', side_effect=AssertionError('unexpected command'))
    def test_guard_precedes_and_gates_network_without_starting_core(self, popen):
        preview = self.cli(*_ALWAYS)
        saved = self.cli(*_ALWAYS, '--confirm', preview['confirmation'])
        self.assertTrue(saved['written'])
        self.assertFalse(saved['applied'])
        popen.assert_not_called()
        for name, digest in preview['sha256'].items():
            data = (self.target / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            self.assertNotIn(b'private-marker', data)
        guard = (self.target / _GUARD).read_text()
        core = (self.target / _TUN).read_text()
        for directive in ('DefaultDependencies=no', 'Wants=network-pre.target',
                          'Before=network-pre.target', 'Before=' + _TUN, 'RemainAfterExit=yes',
                          '[Install]', 'WantedBy=multi-user.target'):
            self.assertIn(directive, guard.splitlines())
        managers = 'systemd-networkd.service NetworkManager.service networking.service'
        self.assertEqual(saved['network_managers'], managers.split())
        self.assertIn('Before=' + managers, guard.splitlines())
        self.assertIn('RequiredBy=' + managers, guard.splitlines())
        self.assertLess(guard.index('/guard.sha256'), guard.index('/enable.nft'))
        self.assertIn('ExecStop=/usr/sbin/nft -n -f /etc/proxy-workbench/remove.nft', guard)
        self.assertEqual(guard.count(_TUN), 1)
        for option in ('PartOf=', 'BindsTo=', 'StopWhenUnneeded=', 'ExecStopPost='):
            self.assertNotIn(option, guard)
        self.assertIn('Requires=' + _GUARD, core.splitlines())
        self.assertIn('After=' + _GUARD, core)
        self.assertNotIn('[Install]', core)
        self.assertNotIn('remove.nft', core)
