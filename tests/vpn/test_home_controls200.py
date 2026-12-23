"""Owner actions for a reviewed LAN service. No commands run on the host."""
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.linux import controls
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.vpn import test_linux_controls193 as linux
from tests.proxies.checks import test_personal_browser as browser


CORE, GUARD, HOME = controls.status._CORE, controls.status._GUARD, controls.status._HOME


class Decisions(linux.Setup, unittest.TestCase):
    def setUp(self):
        self.mock_services()
        self.host = SimpleNamespace(_quitting=False)
        self.preview = SimpleNamespace(closed=False, delivery=DeliveryGuard())
        self.state.update(ready=True, core='running', guard_unit='active', interface='present', ipv4='tun', ipv6='tun')
        self.stamps.return_value = (dict(files=['same'], home='stopped'), False)
        self.reader = self.enterContext(patch.object(controls.status, '_read', return_value=SimpleNamespace(returncode=0)))

    def send(self, **payload):
        return self.panel.execute(self.host, self.preview, payload)

    def plan(self, action):
        state = self.send(action='status')
        self.assertIn(action, state['actions'])
        return dict(action=action, confirm=True, token=state['token'])

    def test_scoped_one_shot_decision_bound_to_files_network_and_routes(self):
        for changed in (dict(files=['other'], home='stopped'), dict(files=['same'], home='failed')):
            initial = self.stamps.return_value
            request = self.plan('homeStart')
            self.stamps.return_value = (changed, False)
            with self.assertRaisesRegex(VpnError, 'preview_expired'):
                self.send(**request)
            self.stamps.return_value = initial
        request = self.plan('homeStart')
        self.state.update(ipv4='other', ready=False)
        with self.assertRaisesRegex(VpnError, 'preview_expired'):
            self.send(**request)
        self.assertEqual(self.send(action='status')['actions'], ['stop'])
        self.state.update(ipv4='tun', ready=True)
        request = self.plan('homeStart')
        self.preview.delivery.set_network_state(network_state='captive_portal')
        with self.assertRaisesRegex(VpnError, 'preview_expired'):
            self.send(**request)
        self.assertEqual(self.send(action='status')['actions'], ['stop'])
        self.reader.assert_not_called()
        self.stamps.return_value = (dict(files=['same'], home='active'), False)
        request = self.plan('homeStop')
        self.assertEqual(self.send(**request), dict(queued='homeStop'))
        with self.assertRaisesRegex(VpnError, 'preview_expired'):
            self.send(**request)
        self.reader.assert_called_once_with('systemctl', '--system', '--no-ask-password', '--no-block', 'stop', HOME)

    def test_authorization_and_installation_changes(self):
        request = self.plan('homeStart')
        with self.assertRaisesRegex(VpnError, 'invalid_request'):
            self.send(**request, unit='not-allowed.service')
        self.reader.assert_not_called()
        self.reader.return_value = SimpleNamespace(returncode=1)
        with self.assertRaisesRegex(VpnError, 'unavailable'):
            self.send(**self.plan('homeStart'))
        self.assertEqual(self.reader.call_args.args[-2:], ('start', HOME))
        self.state.update(ready=False, core='stopped', interface='missing')
        self.stamps.return_value = (dict(files=['same'], home='unknown'), False)
        view = self.send(action='status')
        self.assertEqual(view['actions'], [])
        self.assertTrue(view['release_managed'])
        self.assertNotIn('homewan', str(view))


@unittest.skipUnless(os.name == 'posix', 'POSIX unit layout')
class Installed(unittest.TestCase):
    def test_require_the_installed_pair_and_home_ownership(self):
        metadata = {k:dict(FragmentPath='/etc/systemd/system/' + k, DropInPaths='', NeedDaemonReload='no',
                           MainPID='0', InvocationID='', Wants='', RequiredBy='', BoundBy='', PartOf='',
                           BindsTo='', ConsistsOf='', UnitFileState='static') for k in (CORE, GUARD, HOME)}
        metadata[CORE]['Wants'] = HOME
        metadata[GUARD]['BoundBy'] = HOME
        metadata[HOME].update(BindsTo=CORE + ' ' + GUARD, PartOf=CORE)
        invalid_path = None

        def lstat(path):
            if '.' in path.name or path.name == 'mihomo':
                mode = stat.S_IFREG | 0o600
            else:
                mode = stat.S_IFDIR | 0o755
            return SimpleNamespace(st_mode=mode, st_uid=int(path.name == invalid_path), st_dev=1, st_ino=2,
                                   st_ctime_ns=3, st_size=4)

        def read(*command):
            data = metadata[command[-1]]
            raw = ''.join(f'{key}={value}\n' for key, value in data.items())
            return SimpleNamespace(stdout=raw.encode(), returncode=0)

        with (patch.object(Path, 'lstat', lstat), patch.object(controls.status, '_read', side_effect=read),
              patch.object(controls.status, '_unit', return_value=('active', None))):
            found, release = controls._units()
            self.assertFalse(release)
            self.assertEqual(found['home'], 'active')
            for name in ('home-ready.py', 'home.sha256', HOME):
                invalid_path = name
                with self.assertRaises(VpnError):
                    controls._units()
            invalid_path = None
            for name, key, bad in ((HOME, 'PartOf', ''), (HOME, 'BindsTo', CORE), (GUARD, 'BoundBy', ''),
                                   (HOME, 'DropInPaths', '/tmp/unknown'), (CORE, 'Wants', ''),
                                   (HOME, 'ConsistsOf', 'other.service'), (HOME, 'RequiredBy', CORE)):
                with patch.dict(metadata[name], {key:bad}), self.assertRaises(VpnError):
                    controls._units()
            metadata[CORE]['Wants'] = metadata[GUARD]['BoundBy'] = ''
            plain, release = controls._units()
            self.assertTrue(release)
            self.assertNotIn('home', plain)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class Desktop(linux.Setup, unittest.TestCase):
    def test_share_independently_of_the_host_tunnel(self):
        from playwright.sync_api import expect
        from proxy_workbench.web import app as gui
        browser.PersonalBrowser.setUp(self)
        self.mock_services()
        app = self.server.app
        app._desktop_host = SimpleNamespace(_quitting=False, app=app, server=self.server.server)
        app._linux_tun_panel = self.panel
        self.enterContext(patch.object(gui.Handler, '_linux_tun_enabled', return_value=True))
        units = dict(home='stopped', files=['initial'])
        self.stamps.return_value = (units.copy(), False)
        calls = []

        def command(*args):
            cmd = args[-2:]
            calls.append(cmd)
            if cmd == ('start', CORE):
                self.state.update(ready=True, core='running', interface='present', guard_unit='active')
                units.update(home='active')
            elif cmd == ('stop', CORE):
                self.state.update(ready=False, core='stopped', interface='missing')
                units.update(home='stopped')
            elif cmd in (('start', HOME), ('stop', HOME)):
                units.update(home='active' if cmd[0] == 'start' else 'stopped')
            else:
                raise AssertionError('unexpected service action')
            self.stamps.return_value = (units.copy(), False)
            return SimpleNamespace(returncode=0)

        self.enterContext(patch.object(controls.status, '_read', side_effect=command))
        self.page.reload()
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        area = panel.locator('#vpn-linux-tun')
        area.locator('summary').click()
        prompts = []
        self.page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        button(area, 'Start installed tunnel').click()
        self.assertFalse(calls)
        self.assertIn('approved devices', prompts[0])
        self.page.on('dialog', lambda d: d.accept())
        button(area, 'Start installed tunnel').click()
        expect(area).to_contain_text('The home gateway service is active')
        button(area, 'Stop sharing and keep the tunnel').click()
        expect(area).to_contain_text('The home gateway service is stopped')
        expect(area).to_contain_text('Tunnel routes are active')
        button(area, 'Start sharing over the tunnel').click()
        expect(area).to_contain_text('The home gateway service is active')
        button(area, 'Stop tunnel and keep protection').click()
        expect(area).to_contain_text('Desktop cannot remove this traffic block')
        expect(button(area, 'Remove traffic block')).to_have_count(0)
        self.assertEqual(calls, [('start',CORE), ('stop',HOME), ('start',HOME), ('stop',CORE)])
