"""Simulated tray and app. No native helper, OS proxy, vault or login-item operations."""
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, platform_tray
from proxy_workbench.base import i18n
from tests.support.offline_guard import offline_network
from tests.desktop.test_platform_tray import FakeBackend


STOP = 'system-proxy-stop'


class SystemProxyTray(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop, 'autostart_status')).return_value.as_dict.return_value = {}
        self.enterContext(patch.object(desktop.DesktopHost, 'describe_vault', return_value={}))
        self.enterContext(patch.object(desktop, 'journal'))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.layout = desktop.Layout(root, root, root, 'checkout', root, 'fixture')
        self.icon = root / 'fixture.png'
        self.icon.write_bytes(b'fake backend')
        self.state = dict(gateway=dict(lan=True), export=dict(available=7), running=True)
        self.action = Mock()
        self.app = SimpleNamespace(state=lambda: self.state, system_proxy_action=self.action,
                                   stop=Mock(), start=Mock())

    def host(self, platform='darwin'):
        host = desktop.DesktopHost(self.layout, platform=platform, tray=False)
        host.app = self.app
        return host

    def reported(self, phase, **fields):
        self.state['system_proxy'] = dict(dict(state=phase, port=8899, personal=True,
                                               code='private-marker'), **fields)

    def test_feature_absent_or_idle_preserves_the_existing_menu_and_never_activates(self):
        host = self.host()
        initial = host.status()
        self.assertNotIn('system_proxy', initial)
        self.assertEqual(initial['badge'], 'LAN · 7')
        self.assertEqual(host.handle(dict(action=STOP))['menu'], initial['menu'])
        self.reported('off')
        self.assertEqual(host.status()['menu'], initial['menu'])
        for phase in ('starting', 'stopping', 'recovery', 'error'):
            self.reported(phase, port=None)
            result = host.handle(dict(action=STOP))
            self.assertFalse(any(item.get('action') == STOP for item in result['menu']))
            self.assertNotIn('private-marker', json.dumps(result))
            self.assertTrue(any('system proxy' in item.get('label', '').lower()
                                and not item['enabled'] for item in result['menu']))
        self.assertFalse(host.handle(dict(action='system-proxy-start'))['ok'])
        self.action.assert_not_called()

    def test_windows_and_linux_click_stop_via_the_authenticated_control_protocol(self):
        for platform in ('linux', 'win32'):
            with self.subTest(platform=platform):
                self.action.reset_mock()
                self.reported('active')
                host = self.host(platform)
                control = desktop.ControlServer(self.layout, host.handle, platform=platform)
                backend = FakeBackend()

                def request(address, token, body):
                    return control.answer(json.dumps(dict(body, token=token)).encode())

                tray = platform_tray.PlatformTray(self.layout, 'fixture', control.token, platform=platform,
                    backend=backend, options=platform_tray.TrayOptions(requested=True, icon=self.icon),
                    request=request, poll_s=60)
                self.addCleanup(tray.stop)
                self.assertTrue(tray.start(wait_s=5)['running'])
                self.assertIn('Proxy · LAN · 7', backend.title)
                self.assertTrue(any('personal gateway · port 8899' in item['label'] for item in backend.items))
                self.assertFalse(request(None, 'wrong', dict(action=STOP))['ok'])
                self.action.assert_not_called()
                self.action.side_effect = lambda body: self.reported('stopping')
                backend.click('Turn off system proxy').join(5)
                self.action.assert_called_once_with({'action': 'stop'})
                self.assertFalse(any(item['action'] == STOP for item in backend.items))
                self.assertTrue(any('Turning off' in item['label'] for item in backend.items))
                self.app.stop.assert_not_called()
                self.app.start.assert_not_called()
                self.reported('recovery')
                self.assertTrue(tray.refresh())
                self.assertIn('Proxy!', backend.title)
                self.assertTrue(any('Restore system proxy settings' in item['label'] for item in backend.items))
                self.reported('off')
                self.assertTrue(tray.refresh())
                self.assertNotIn('Proxy!', backend.title)
                self.assertFalse(any('system proxy' in item['label'] for item in backend.items))
                tray.stop()

    def test_gateway_restart_rechecks_proxy_status_when_a_menu_click_arrives(self):
        self.app.mutex = threading.RLock()
        self.app.gateway_bind = {'host': '127.0.0.1'}
        self.app.gateway = self.state['gateway'] = None
        self.app.system_proxy = SimpleNamespace(status=lambda: self.state['system_proxy'])
        self.app.start_gateway = Mock()
        host = self.host('win32')
        self.reported('error', code='gateway_changed')
        status = host.status()
        self.assertIn('Proxy!', status['badge'])
        self.assertNotIn('gateway_changed', json.dumps(status))
        click, = (item for item in status['menu'] if item.get('action') == 'gateway-resume')
        for phase, code in [('recovery', 'gateway_changed'), ('starting', ''), ('active', ''), ('stopping', ''),
                            ('error', 'restore_unverified'), ('error', 'settings_changed'), ('error', '')]:
            with self.subTest(phase=phase, code=code):
                self.reported(phase, code=code)
                self.assertFalse(host.status()['gateway']['controllable'])
                self.assertFalse(host.handle(click)['ok'])
                self.app.start_gateway.assert_not_called()
        self.reported('error', code='gateway_changed')
        self.assertTrue(host.handle(click)['ok'])
        self.app.start_gateway.assert_called_once_with()
        self.action.assert_not_called()

    def test_mac_helper_action_does_not_forward_options_or_raw_errors(self):
        self.assertIn('case "system-proxy-stop": return #selector(stopSystemProxy)', desktop.TRAY_HELPER_SOURCE)
        self.assertIn('func stopSystemProxy() { send("system-proxy-stop") }', desktop.TRAY_HELPER_SOURCE)
        host = self.host()
        self.reported('active', port='private-marker', personal=False, details='private-marker')
        self.action.side_effect = RuntimeError('private-marker')
        with patch.object(i18n, 'LANG', 'ru'):
            reply = host.handle(dict(action=STOP, enabled=True, port=1234))
        self.action.assert_called_once_with({'action': 'stop'})
        self.assertTrue(reply['ok'])
        self.assertNotIn('private-marker', json.dumps(reply))
        self.assertEqual(reply['system_proxy'], dict(state='active', port=None, personal=False))
        self.assertTrue(any('общий шлюз' in item.get('label', '') for item in reply['menu']))
        self.assertTrue(any('Не удалось отключить' in item.get('label', '') for item in reply['menu']))
        self.assertTrue(any(item.get('action') == STOP and item['enabled'] for item in reply['menu']))
