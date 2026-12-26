"""Use the Windows adapter with registry and WinINet both in memory."""
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_windows as win
from tests.network.test_system_proxy_windows136 import GATEWAY, PORT, TARGET, encode
from tests.network.test_system_proxy_windows_detect import WinINet


class WindowsIPv6(unittest.TestCase):
    def setUp(self):
        self.api = WinINet()
        self.enterContext(patch.object(win, '_Native', return_value=self.api))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.switch = sp.Switch(self.folder, sp.Windows, win.Operations())

    def test_disconnect_keeps_the_exact_saved_address_and_detection(self):
        for enabled, address in ((0, '[2001:0DB8:0::5]:3128'),
                                 (1, 'http=[::1]:8080;https=office.invalid:443')):
            with self.subTest(address=address):
                self.api.values.update(ProxyEnable=encode(enabled), ProxyServer=encode(address))
                before = self.api.seen()
                stop = threading.Event()
                self.switch.run(PORT, confirmed=True, stop=stop, probe=lambda _: GATEWAY, on_active=stop.set)
                self.assertTrue(stop.is_set())
                self.assertEqual(self.api.seen(), before)
                self.assertFalse(self.switch.journal.exists())

    def test_after_restart_only_the_original_windows_account_can_restore(self):
        self.api.values.update(ProxyEnable=encode(1), ProxyServer=encode('[2001:db8::1]:3128'))
        before = self.api.seen()
        with self.switch._guard():
            saved = self.switch.operations.read()
            self.switch._save(self.switch._record(saved, PORT))
            self.assertTrue(self.switch.operations.compare_exchange(saved, TARGET))
        live = self.api.seen()
        restarted = sp.Switch(self.folder, sp.Windows, win.Operations())
        with patch.object(self.api, 'scope', 'S-1-5-21-555'):
            with self.assertRaisesRegex(sp.ProxyError, 'scope_changed'):
                restarted.recover(confirmed=True)
            self.assertEqual(self.api.seen(), live)
            self.assertTrue(restarted.journal.exists())
        restarted.recover(confirmed=True)
        self.assertEqual(self.api.seen(), before)
        self.assertFalse(restarted.journal.exists())

    def test_only_plain_bracketed_literals_are_reversible(self):
        for invalid in ('::1:80', '[127.0.0.1]:80', '[::1%net]:80', '[abc::gg]:80', '[::1]x:80',
                        'user@[::1]:80', '[::1]:65536', '[::1]:0', 'http=[::1]:80;http=x:88'):
            with self.subTest(invalid=invalid), self.assertRaises(sp.ProxyError):
                sp.Windows.validate(dict(ProxyEnable=1, ProxyServer=invalid))

    def test_pac_and_policy_still_win(self):
        self.api.values.update(ProxyEnable=encode(1), ProxyServer=encode('[2001:db8::1]:3128'))
        for policy, flags, code in ((True, 8, 'unsupported_settings'), (False, 4, 'pac_in_use')):
            self.api.policy, self.api.auto = policy, flags
            before = self.api.seen()
            with self.subTest(code=code), self.assertRaisesRegex(sp.ProxyError, code):
                self.switch.run(PORT, confirmed=True, stop=threading.Event(), probe=lambda _: GATEWAY)
            self.assertEqual(self.api.seen(), before)
            self.assertFalse(self.api.events or self.switch.journal.exists())
