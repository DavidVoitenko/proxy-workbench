"""Desktop, CLI and SCM contract, with no system service or elevation on the test host."""
from __future__ import annotations

from contextlib import contextmanager, redirect_stdout, redirect_stderr
import ctypes as c
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.windows import service
from proxy_workbench.vpn.exits import parse_exit, Source, VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.proxies.checks import test_personal_browser as browser

_PATH = r'"C:\Program Files\ProxyWorkbenchTunnel\service.exe"'


class Handoff(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.input = self.home/'windows-personal-default-tun.yaml'
        self.output = self.home/'handoff'
        self.cli_args = ['vpn-policy','windows-service','--profile',str(self.input),'--output',str(self.output),
                         '--arch','arm64','--confirm-owner']

    def render(self,auth='user:fixture@',platform='windows', *, ipv6=False):
        endpoint = parse_exit('https://' + auth + '93.184.216.34:8443',source=Source.OWNER_APPROVED)
        if ipv6:
            endpoint = endpoint.confirmed(ipv6=True)
        raw = vpn_core.default_route_document([endpoint], '93.184.216.35', target=platform, ipv6_tcp=ipv6).to_bytes()
        self.input.write_bytes(raw)
        self.input.chmod(0o600)
        return raw

    def cli(self, *args, expected=0):
        out,err = io.StringIO(),io.StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            code = __main__.main(self.cli_args + list(args))
        self.assertEqual(code,expected,err.getvalue())
        for marker in ('fixture','93.184.',str(self.home),'пароль'):
            self.assertNotIn(marker,out.getvalue()+err.getvalue())
        return json.loads(err.getvalue() if code else out.getvalue())

    def test_native_fixtures_match_exact_python_renderer(self):
        folder = Path(__file__).resolve().parents[2]/'native'/'windows-tun'/'testdata'
        for name,auth in [('login','user:fixture@'),('public',''),('unicode','test-user:пароль%26%3C%3E@')]:
            self.assertEqual((folder/(name+'.json')).read_bytes(),self.render(auth))
        self.assertEqual((folder/'ipv6.json').read_bytes(), self.render(ipv6=True))

    @unittest.skipUnless(os.name=='posix','offline POSIX handoff')
    def test_ipv6_requires_matching_owner_choice_and_fresh_digest(self):
        for arch in ('amd64', 'arm64'):
            with self.subTest(arch=arch):
                self.cli_args[-2] = arch
                self.output = self.home/arch
                self.cli_args[self.cli_args.index('--output')+1] = str(self.output)
                self.render()
                old = self.cli()
                self.assertEqual(self.cli('--confirm-ipv6', expected=2)['error'], 'invalid_default_tun')
                raw = self.render(ipv6=True)
                self.assertEqual(self.cli(expected=2)['error'], 'invalid_default_tun')
                plan = self.cli('--confirm-ipv6')
                self.assertEqual(plan['ipv6_tcp'], 'via_approved_https')
                self.assertFalse(plan['direct_ipv6'] or plan['protection_verified'])
                self.assertTrue(plan['persistent_guard_required'] and plan['network_loss_possible'])
                self.assertEqual(self.cli('--confirm-ipv6', '--confirm', old['confirmation'], expected=2)['error'],
                                 'plan_changed')
                options = ('--confirm', plan['confirmation'])
                self.assertEqual(self.cli(*options, expected=2)['error'], 'invalid_default_tun')
                self.input.write_bytes(raw.replace(b'2000::/3', b'::/0'))
                self.assertEqual(self.cli('--confirm-ipv6', *options, expected=2)['error'], 'invalid_default_tun')
                self.assertFalse(self.output.exists())
                self.render(ipv6=True)
                self.assertTrue(self.cli('--confirm-ipv6', *options)['written'])
                self.assertEqual((self.output/'profile.sha256').read_bytes(),
                                 hashlib.sha256(raw).hexdigest().encode()+b'\n')

    @unittest.skipUnless(os.name=='posix','offline POSIX handoff')
    def test_only_the_personal_profile_digest_is_written(self):
        raw = self.render()
        plan = self.cli()
        self.assertTrue(plan['contains_credentials'])
        self.assertTrue(plan['persistent_guard_required'] and plan['network_loss_possible'])
        self.assertFalse(plan['protection_verified'])
        self.assertFalse(plan['installed'] or plan['applied'] or self.output.exists())
        self.assertEqual(plan['core_bytes'],55825920)
        options = ('--confirm',plan['confirmation'])
        self.render('user:another@')
        self.assertEqual(self.cli(*options,expected=2)['error'],'plan_changed')
        self.render()
        self.cli_args[-2]='amd64'
        self.assertEqual(self.cli(*options,expected=2)['error'],'plan_changed')
        self.assertFalse(self.output.exists())
        self.cli_args[-2]='arm64'
        self.assertTrue(self.cli(*options)['written'])
        self.assertEqual([p.name for p in self.output.iterdir()],['profile.sha256'])
        file = self.output/'profile.sha256'
        self.assertEqual(file.read_bytes(),hashlib.sha256(raw).hexdigest().encode()+b'\n')
        self.assertEqual(file.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.cli(*options,expected=2)['error'],'output_exists')

    @unittest.skipUnless(os.name=='posix','offline POSIX handoff')
    def test_baseline_requires_explicit_review_of_the_exact_x64_core(self):
        raw = self.render()
        self.cli_args[-2] = 'arm64-compatible'
        self.assertEqual(self.cli(expected=2)['error'], 'invalid_arguments')
        self.cli_args[-2] = 'amd64'
        standard = self.cli()
        self.cli_args[-2] = 'amd64-compatible'
        self.assertEqual(self.cli('--confirm', standard['confirmation'], expected=2)['error'], 'plan_changed')
        plan = self.cli()
        self.assertEqual(plan['arch'], 'amd64-compatible')
        self.assertNotEqual(plan['core_sha256'], standard['core_sha256'])
        self.assertEqual(plan['core_bytes'], 61241856)
        self.assertTrue(self.cli('--confirm', plan['confirmation'])['written'])
        self.assertEqual((self.output/'profile.sha256').read_bytes(),
                         (hashlib.sha256(raw).hexdigest() + '\npwb-core-v1 windows-amd64-compatible '
                          '61241856 ' + plan['core_sha256'] + '\n').encode())

    @unittest.skipUnless(os.name=='posix','offline POSIX handoff')
    def test_refuse_another_os_extra_settings_or_an_unprotected_file(self):
        self.render(platform='linux')
        self.assertEqual(self.cli(expected=2)['error'],'invalid_default_tun')
        raw = self.render()
        self.input.write_bytes(raw.replace(b'MATCH,REJECT',b'MATCH,DIRECT'))
        self.assertEqual(self.cli(expected=2)['error'],'invalid_default_tun')
        self.render()
        self.input.chmod(0o644)
        self.cli(expected=2)
        self.assertFalse(self.output.exists())


class SCM:
    def __init__(self):
        self.kind, self.start, self.account, self.path=16,3,'LocalSystem',_PATH
        self.state, self.pid, self.accepts=1,0,0
        self.commands=[]

    def QueryServiceConfigW(self, handle, buf, size, needed):
        self.cfg = service._Config(kind=self.kind, start=self.start, path=self.path, account=self.account)
        c.memmove(buf,c.byref(self.cfg),c.sizeof(self.cfg))
        return 1

    def QueryServiceStatusEx(self, handle, kind, output, size, needed):
        data = service._Status(kind=self.kind,state=self.state,pid=self.pid,accepted=self.accepts)
        c.memmove(output,c.byref(data),c.sizeof(data))
        return 1

    def StartServiceW(self, handle, argc, args):
        self.commands.append(('start',handle,argc,args))
        self.state,self.pid,self.accepts=4,119,1
        return 1

    def ControlService(self, handle, code, output):
        self.commands.append(('stop',handle,code))
        self.state,self.pid,self.accepts=1,0,0
        return 1


class Decisions(unittest.TestCase):
    def setUp(self):
        self.control = service.Panel()
        self.api = SCM()
        self.host = SimpleNamespace(_quitting=False)
        self.preview = SimpleNamespace(closed=False,delivery=DeliveryGuard())
        self.enterContext(patch.object(service,'_service',self.scm))
        self.enterContext(patch.object(service,'_service_path',return_value=_PATH))

    @contextmanager
    def scm(self, action):
        yield self.api,10

    def call(self,action,**kw):
        return self.control.execute(self.host,self.preview,dict(action=action,**kw))

    def test_demand_only_and_fixed_service(self):
        for key,value in [('path',_PATH+' --user-profile'),('kind',32),('account','Other'),('start',2)]:
            with patch.object(self.api,key,value), self.assertRaises(VpnError):
                self.call('status')
        for action in ('install','release','restart','start'):
            with self.assertRaises(VpnError):
                self.call(action,confirm=True,token='a'*64,unit='other')
        self.assertEqual(self.api.commands,[])

    def test_one_use_and_process_change(self):
        token = self.call('status')['token']
        self.assertEqual(self.call('start',token=token,confirm=True),dict(queued='start'))
        with self.assertRaises(VpnError):
            self.call('start',token=token,confirm=True)
        status = self.call('status')
        self.assertEqual(status['actions'],['stop'])
        self.assertNotIn('119',str({k:v for k,v in status.items() if k!='token'}))
        self.api.pid=120
        with self.assertRaises(VpnError):
            self.call('stop',token=status['token'],confirm=True)
        self.call('stop',token=self.call('status')['token'],confirm=True)
        self.assertEqual(self.api.commands,[('start',10,0,None),('stop',10,1)])

    def test_only_known_stopped_service_errors_reach_desktop(self):
        for state, error, specific, expected in (
                ('stopped', 1066, 6, 6), ('stopped', 1066, 8, 8), ('stopped', 1066, 10, 10),
                ('stopped', 1066, 11, None),
                ('stopped', 5, 6, None), ('active', 1066, 6, None)):
            observation = (state, 0 if state == 'stopped' else 119, 1, error, specific, _PATH)
            with patch.object(service, '_observe', return_value=observation):
                result = self.call('status')
            self.assertEqual(result['service_code'], expected)
            self.assertFalse(result['protection_verified'])
            self.assertNotIn('release', result['actions'])

    def test_expiry_and_network_hold(self):
        token = self.call('status')['token']
        with patch.object(service.time,'monotonic',return_value=1e12),self.assertRaises(VpnError):
            self.call('start',confirm=True,token=token)
        token=self.call('status')['token']
        self.preview.delivery.set_network_state(network_state='captive_portal')
        with self.assertRaises(VpnError):
            self.call('start',confirm=True,token=token)
        self.assertEqual(self.call('status')['actions'],[])
        self.assertEqual(self.api.commands,[])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME')=='1','opt-in Chrome')
    def test_real_browser_decision_and_status(self):
        from playwright.sync_api import expect
        from tests.vpn.test_windows_panel195 import simulate_windows
        browser.PersonalBrowser.setUp(self)
        helper = simulate_windows(self).return_value
        app=self.server.app
        app._desktop_host=SimpleNamespace(_quitting=False,app=app,server=self.server.server)
        app._windows_tun_panel=self.control
        self.enterContext(patch.object(gui.Handler,'_windows_tun_enabled',return_value=True))
        self.assertEqual(self.server.client.post('/api/windows-tun',json=dict(action='status')).status_code,403)
        self.page.reload()
        button=browser.PersonalBrowser.button
        panel=self.page.locator('#vpn-preview')
        button(panel,'VPN setup').click()
        area=panel.locator('#vpn-windows-tun')
        area.locator('summary').click()
        start=button(area,'Start installed Windows tunnel')
        self.page.once('dialog',lambda dialog:dialog.dismiss())
        start.click()
        self.assertFalse(self.api.commands)
        self.page.on('dialog',lambda dialog:dialog.accept())
        start.click()
        expect(area).to_contain_text('The service is running')
        expect(area).to_contain_text('Windows selected pwbtun0 for all tested routes')
        # A stopped SCM entry does not imply the old adapter is gone.
        button(area,'Stop installed Windows tunnel').click()
        expect(area).to_contain_text('Waiting for two matching checks')
        expect(start).not_to_be_visible()
        helper.GetAdaptersAddresses.side_effect = lambda *_: 232
        expect(area).to_contain_text('pwbtun0 · missing')
        expect(start).to_be_visible()
        expect(area).to_contain_text('The service is stopped')
        self.assertEqual(self.api.commands,[('start',10,0,None),('stop',10,1)])
