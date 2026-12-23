"""Synthetic Windows API buffers only. No platform access, browser identifiers or probes."""
import ctypes as ct
import io
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.network import trust_panel as panel
from proxy_workbench.network.trusted import networks as tn
from proxy_workbench.network.trusted import networks_windows as win
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.support.offline_guard import offline_network


NAME, MAC = 'Private-Wifi', '02:00:5e:10:00:01'


def route(family=2):
    item = win._Route(luid=(71 << 48) + 13, index=7, valid=60)
    item.prefix[0] = item.gateway[0] = family
    if family == 2:
        item.gateway[4:8] = (192, 0, 2, 1)
    else:
        item.gateway[8:10] = (254, 128)
        item.gateway[23] = 1
    return item


class WindowsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.policy = self.data / 'trusted-networks.json'
        self.enterContext(patch.object(win, 'sys', SimpleNamespace(platform='win32')))
        self.enterContext(patch.object(panel, 'sys', SimpleNamespace(platform='win32')))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_NETWORK_WATCH=''))
        self.table = win._Table(count=1)
        self.table.rows[0] = route()
        self.connection = win._Connection(state=1, bss_type=1, length=len(NAME))
        self.connection.ssid[:len(NAME)] = NAME.encode()
        self.connection.bssid[:] = bytes.fromhex(MAC.replace(':', ''))
        self.helper = Mock(spec=['GetIpForwardTable2', 'FreeMibTable', 'ConvertInterfaceLuidToGuid'])
        self.wlan = Mock(spec=['WlanOpenHandle', 'WlanQueryInterface', 'WlanFreeMemory', 'WlanCloseHandle'])
        dlls = {'iphlpapi.dll': self.helper, 'wlanapi.dll': self.wlan}
        self.loader = self.enterContext(patch.object(ct, 'WinDLL', create=True,
                                                     side_effect=lambda name, *, winmode: dlls[name]))
        self.helper.GetIpForwardTable2.side_effect = self.get_table
        self.helper.ConvertInterfaceLuidToGuid.side_effect = self.get_guid
        self.wlan.WlanOpenHandle.side_effect = self.open_handle
        self.wlan.WlanQueryInterface.side_effect = self.query
        guard = DeliveryGuard()
        close = Mock()
        preview = SimpleNamespace(closed=False, delivery=guard, close=close, attach_network_tracker=guard.attach_tracker,
                                  observe_network=lambda raw: guard.observe_network(raw, close=close))
        self.app = SimpleNamespace(vpn_preview=preview, data=self.data)
        self.addCleanup(panel.close, self.app)
        panel.attach(self.app)

    def get_table(self, family, out):
        self.assertEqual(family, 0)
        ct.cast(out, ct.POINTER(ct.POINTER(win._Table)))[0] = ct.pointer(self.table)
        return 0

    @staticmethod
    def get_guid(luid, guid):
        guid._obj[0] = 123
        return 0

    @staticmethod
    def open_handle(requested, reserved, version, handle):
        version._obj.value = requested
        handle._obj.value = 42
        return 0

    def query(self, handle, guid, opcode, reserved, size, data, kind):
        self.assertEqual((handle.value, guid._obj[0], opcode), (42, 123, 7))
        size._obj.value, data._obj.value = 604, ct.addressof(self.connection)
        return 0

    def redacted(self, text):
        for secret in (NAME, MAC, '192.0.2.1', MAC.replace(':', '')):
            self.assertNotIn(secret.lower(), text.lower())

    def action(self, action, **kwargs):
        result = panel.action(self.app, dict(action=action, **kwargs))
        self.redacted(json.dumps(result))
        return result

    def read(self):
        return self.action('observe-live', confirm=True)

    def confirm(self, state, value='online'):
        return self.action('windows-connectivity', confirm=True, revision=state['revision'], state=value)

    def trust(self, state):
        return self.action('trust', confirm=True, revision=state['revision'], vpn='optional')

    def test_native_layout_and_lifetime(self):
        self.assertEqual((ct.sizeof(win._Route), win._Table.rows.offset, win._Route.gateway.offset), (104, 8, 44))
        self.assertEqual((ct.sizeof(win._Connection), win._Connection.length.offset,
                          win._Connection.bssid.offset), (604, 520, 560))
        event, path = win.snapshot(19)
        self.assertEqual((event['seq'], event['name'], event['anchors']), (19, NAME, [MAC]))
        self.assertEqual(len(path), 32)
        self.assertEqual(self.wlan.WlanQueryInterface.call_count, 2)
        self.assertEqual(self.helper.FreeMibTable.call_count, 2)
        self.assertEqual(self.wlan.WlanFreeMemory.call_count, 2)
        self.wlan.WlanCloseHandle.assert_called_once()
        self.assertFalse(list(self.data.iterdir()))

    def test_conflicting_or_missing_default(self):
        v4, v6 = route(), route(23)
        self.assertEqual(len(win._primary([v4, v6])), 2)
        v6.index += 1
        for rows in ([], [v4, v4], [v4, v6]):
            with self.assertRaises(VpnError):
                win._primary(rows)
        for field in ('valid', 'luid', 'index'):
            row = route()
            setattr(row, field, 0)
            with self.assertRaises(VpnError):
                win._primary([row])
        self.table.rows[0].gateway[4:8] = bytes(4)
        self.assertEqual(self.read()['live_problem'], 'ambiguous')
        self.wlan.WlanQueryInterface.assert_not_called()

    def test_missing_masked_or_invalid_association(self):
        for name in (b'', b' ', b'<redacted>', b'\x00', b'\xff', b'x' * 33):
            self.connection.length = len(name)
            self.connection.ssid[:min(len(name), 32)] = name[:32]
            with self.assertRaises(VpnError):
                win.snapshot(1)
        self.connection.length = 5
        for mac in (bytes(6), bytes.fromhex('020000000000'), bytes.fromhex('010203040506')):
            self.connection.bssid[:] = mac
            with self.assertRaises(VpnError):
                win.snapshot(1)
        self.assertEqual(self.wlan.WlanCloseHandle.call_count, 9)
        self.assertEqual(self.wlan.WlanFreeMemory.call_count, 9)

    def test_timeout_and_busy_reader(self):
        started, release, expired = threading.Event(), threading.Event(), threading.Event()

        def stalled(*args):
            started.set()
            try:
                release.wait(5)
                return self.query(*args)
            finally:
                expired.set()

        def monotonic():
            return 100.2 if expired.is_set() else 100.0

        self.wlan.WlanQueryInterface.side_effect = stalled
        fake_time = SimpleNamespace(time=win.time.time, monotonic=monotonic)
        with patch.object(win, '_TIMEOUT', 0.1), patch.object(win, 'time', fake_time):
            try:
                self.assertEqual(self.read()['live_problem'], 'unavailable')
                self.assertTrue(started.is_set())
                self.assertEqual(self.read()['live_problem'], 'unavailable')
            finally:
                expired.set()
                release.set()
                self.assertTrue(win._READ.acquire(timeout=2))
                win._READ.release()
        self.wlan.WlanQueryInterface.assert_called_once()
        self.wlan.WlanCloseHandle.assert_called_once()
        self.assertFalse(self.policy.exists())

    def test_interruption_during_matching_native_reads_discards_both(self):
        def query(*args):
            win.invalidate_reading()
            return self.query(*args)

        self.wlan.WlanQueryInterface.side_effect = query
        self.assertEqual(self.read()['live_problem'], 'ambiguous')
        self.assertEqual(self.wlan.WlanQueryInterface.call_count, 2)
        self.wlan.WlanCloseHandle.assert_called_once()
        self.assertFalse(self.policy.exists())

    def test_native_change_between_reads(self):
        def query(*args):
            self.connection.bssid[5] += 1
            return self.query(*args)
        self.wlan.WlanQueryInterface.side_effect = query
        self.assertEqual(self.read()['live_problem'], 'ambiguous')
        self.wlan.WlanCloseHandle.assert_called_once()
        self.assertFalse(self.policy.exists())

    def test_explicit_desktop_review_and_loss(self):
        self.assertEqual(self.action('status')['live_platform'], 'windows')
        with self.assertRaises(VpnError):
            self.action('observe-live', confirm=False)
        self.loader.assert_not_called()
        view = self.read()
        self.assertEqual(view['reason'], 'captive_unknown')
        self.assertFalse(view['can_trust'])
        self.assertTrue(view['can_confirm_network'])
        with self.assertRaises(VpnError):
            self.action('mac-connectivity', confirm=True, revision=view['revision'], state='online')
        paused = self.confirm(view, 'portal')
        self.assertEqual(paused['state'], 'paused')
        candidate = self.confirm(paused)
        self.assertTrue(candidate['can_trust'])
        self.assertEqual(self.trust(candidate)['state'], 'trusted')
        self.assertEqual(self.read()['state'], 'trusted')
        self.redacted(self.policy.read_text())
        self.redacted(json.dumps(self.app.vpn_preview.delivery._tracker.journal()))
        self.assertEqual(list(self.data.iterdir()), [self.policy])
        self.wlan.WlanQueryInterface.side_effect = None
        self.wlan.WlanQueryInterface.return_value = 5
        lost = self.read()
        self.assertEqual((lost['state'], lost['live_problem'], lost['failed']), ('hold', 'hidden', True))
        self.assertFalse(self.app.vpn_preview.delivery._tracker.may_disable())
        self.wlan.WlanQueryInterface.side_effect = self.query
        self.assertEqual(self.read()['state'], 'hold')

    def test_changed_route_or_ap_revokes_review(self):
        view = self.read()
        self.table.rows[0].gateway[7] = 2
        with self.assertRaisesRegex(VpnError, 'stale_review'):
            self.confirm(view)
        candidate = self.confirm(self.read())
        self.connection.bssid[5] += 1
        with self.assertRaisesRegex(VpnError, 'stale_review'):
            self.trust(candidate)
        self.assertFalse(self.policy.exists())
        self.assertEqual(self.action('status')['state'], 'hold')

    def test_offline_during_live_review(self):
        candidate = self.confirm(self.read())
        guard = self.app.vpn_preview.delivery

        def offline(*args):
            guard.set_network_state(online=False)
            return self.query(*args)

        self.wlan.WlanQueryInterface.side_effect = offline
        with self.assertRaisesRegex(VpnError, 'stale_review'):
            self.trust(candidate)
        self.assertFalse(self.policy.exists())
        self.assertEqual(self.action('status')['state'], 'hold')

    def test_opt_in_watch_sleep_and_offline(self):
        view = self.action('watch-live', confirm=True)
        self.assertTrue(view['watching'])
        self.assertTrue(self.confirm(view)['can_trust'])
        guard = self.app.vpn_preview.delivery
        guard.interrupt('sleep', self.app.vpn_preview.close)
        count = self.loader.call_count
        self.assertEqual(self.read()['live_problem'], 'asleep')
        self.assertEqual(self.loader.call_count, count)
        guard.interrupt('wake', self.app.vpn_preview.close)
        self.assertEqual(self.read()['reason'], 'captive_unknown')
        guard.set_network_state(online=False)
        offline = self.read()
        self.assertFalse(offline['can_confirm_network'])
        self.assertEqual(offline['reason'], 'offline')
        self.assertFalse(self.action('stop-live', confirm=True)['watching'])

    def cli(self, command, *args, code=0):
        out = io.StringIO()
        result = tn.main([command, '--policy', str(self.policy), *args], stdout=out)
        self.assertEqual(result, code, out.getvalue())
        self.redacted(out.getvalue() + self.policy.read_text())
        return json.loads(out.getvalue())

    def test_cli_classification_and_name_only(self):
        self.cli('init')
        self.loader.assert_not_called()
        source = ['--windows-wifi']
        online = [*source, '--connectivity', 'online']
        trust = ['--label', 'first', '--confirm-change']
        self.assertEqual(self.cli('check', *source)['observe']['state'], 'hold')
        self.assertEqual(self.cli('check', *source, '--connectivity', 'portal')['observe']['state'], 'paused')
        self.assertEqual(self.cli('trust', *source, *trust, code=3)['reason'], 'network_not_settled')
        for field in (NAME, MAC.replace(':', '')):
            self.assertEqual(self.cli('trust', *online, '--label', field, '--confirm-change', code=3)['reason'],
                             'label_reveals_network')
        self.cli('trust', *online, *trust)
        self.assertEqual(self.cli('check', *online)['disable']['outcome'], 'allowed')
        self.connection.bssid[5] += 1
        self.assertEqual(self.cli('check', *online)['observe']['reason'], 'name_only_match')
        self.assertEqual(self.confirm(self.read())['reason'], 'name_only_match')

    def test_no_fallback_or_error_disclosure(self):
        self.cli('init')
        self.assertEqual(self.cli('check', '--snapshot', 'unused', '--connectivity', 'online',
                                  code=3)['reason'], 'invalid_arguments')
        with patch.object(win.sys, 'platform', 'linux'):
            self.assertEqual(self.cli('check', '--windows-wifi', code=3)['reason'], 'unsupported_platform')
        self.loader.assert_not_called()
        self.loader.side_effect = OSError(NAME)
        self.assertEqual(self.cli('check', '--windows-wifi', code=3)['reason'], 'unavailable')
        self.assertEqual(self.read()['live_problem'], 'unavailable')
