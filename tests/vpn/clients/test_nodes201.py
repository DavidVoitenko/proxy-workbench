"""Private TLS links through the normal owner CLI and Desktop, without external traffic."""
from __future__ import annotations

import base64
import hashlib
from contextlib import nullcontext, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.clients import node_port, node_port_panel, nodes as vpn_nodes
from proxy_workbench.vpn.wireguard import port_runtime as wireguard_port_runtime
from proxy_workbench.vpn.exits import VpnError


_KEY = '891e1c74-a2d9-4ad0-b0b7-dc37bb5cbf41'
_SERVER = '93.184.216.34'
_USER = 'private-password-201'
_VLESS = f'vless://{_KEY}@{_SERVER}:443?type=tcp&security=tls&encryption=none&sni=exit.invalid#office'
_TROJAN = f'trojan://{_USER}@{_SERVER}:443?sni=exit.invalid'
_FIELDS = dict(v='2', add=_SERVER, port='18443', sni='exit.invalid', tls='tls', net='tcp', id=_KEY, aid='0')
_VMESS = 'vmess://' + base64.b64encode(json.dumps(_FIELDS).encode()).decode()
_LIST = '\n'.join((_VLESS, _VMESS, _TROJAN)).encode()


class Parse(unittest.TestCase):
    def test_strict_tls_and_one_destination(self):
        for raw in (_LIST, base64.b64encode(_LIST), base64.urlsafe_b64encode(_LIST).rstrip(b'=')):
            nodes = vpn_nodes.parse(raw)
            self.assertEqual([x.kind for x in nodes], ['vless', 'vmess', 'trojan'])
            for item in nodes:
                data = vpn_nodes.render(item, 'owner.invalid', 43329, 'temp')
                for secret in (_KEY, _USER, _SERVER):
                    self.assertNotIn(secret, repr(item) + repr(data))
                doc = json.loads(data.to_bytes())
                outbound, = doc['proxies']
                self.assertIs(outbound['skip-cert-verify'], False)
                self.assertIs(outbound['udp'], False)
                self.assertEqual(outbound['server'], _SERVER)
                self.assertFalse(doc['allow-lan'] or doc['tun']['enable'] or doc['dns']['enable'])
                self.assertEqual(doc['authentication'], ['workbench:temp'])
                self.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT',
                    'AND,((DOMAIN,owner.invalid),(DST-PORT,443)),Personal', 'MATCH,REJECT'])
                self.assertNotIn('DIRECT', str(doc))

    def test_no_unknown_downgrade_duplicate_or_partial_file(self):
        invalid = [_VLESS.replace('security=tls','security=none'), _VLESS.replace('type=tcp','type=ws'),
                   _TROJAN + '&sni=other.invalid', _TROJAN + '&allowInsecure=true', _TROJAN.replace(_SERVER,'127.0.0.1'),
                   _TROJAN.replace(_USER,'bad%0dheader-value'), _VLESS.replace(_KEY,'invalid'),
                   _VLESS.replace(_SERVER,'169.254.169.254'), _VLESS.replace('exit.invalid','wrong,REJECT'),
                   _TROJAN + '\n' + _TROJAN, _VLESS + '\nhttp://127.0.0.1:99', 'vmess://xxx', 'file:///secret']
        for field in [dict(tls=''), dict(aid=1), dict(fp='browser'), dict(net='grpc'), dict(sni=None),
                      dict(skip_cert_verify=True), dict(allowInsecure=True), dict(port=True)]:
            invalid.append('vmess://' + base64.b64encode(json.dumps(_FIELDS | field).encode()).decode())
        for value in invalid:
            with self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(value.encode())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Commands(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.conf = self.home/'nodes.conf'
        self.conf.write_bytes(_LIST)
        self.conf.chmod(0o600)
        self.enterContext(patch.object(node_port.vpn_distribution, 'resolve_pinned',
                        return_value=(self.home/'core','1'*64,'v1.19.35')))
        self.verified = self.enterContext(patch.object(wireguard_port_runtime, 'verified_core',
                          side_effect=lambda *a: nullcontext('core')))
        self.start = self.enterContext(patch.object(wireguard_port_runtime, 'start',
                    side_effect=lambda *a: nullcontext(SimpleNamespace(poll=lambda:None))))
        self.probe = self.enterContext(patch.object(node_port, '_probe', return_value=dict(
                        result='passed', http_status=204, elapsed_ms=8)))
        self.args = ['node-port','--data',str(self.home),'--conf',str(self.conf),'--target','owner.invalid']

    def cli(self, *args, expected=0):
        with redirect_stdout(io.StringIO()) as stream:
            code = __main__.main(self.args + list(args))
        self.assertEqual(code, expected, stream.getvalue())
        for secret in (_KEY, _USER, _SERVER, str(self.conf)):
            self.assertNotIn(secret, stream.getvalue())
        return json.loads(stream.getvalue())

    def test_preview_required_and_refusal_stops_batch(self):
        plan = self.cli()
        self.assertEqual(plan['requests'], 3)
        self.assertEqual(self.cli('--confirm',plan['confirm'],expected=2)['code'], 'confirmation_required')
        self.verified.assert_not_called()
        self.probe.side_effect = [dict(result='passed', http_status=204), dict(result='target_refused',http_status=429)]
        report = self.cli('--confirm',plan['confirm'],'--confirm-owner',expected=1)
        self.assertEqual((len(report['rows']),report['skipped'],report['rows'][1]['http_status']), (2,1,429))
        self.assertEqual(self.start.call_count, 2)

    def test_selection_file_and_lifetime_are_bound(self):
        flags = ['--serve','2','--seconds','30']
        token = self.cli(*flags)['confirm']
        for opts in ([], ['--serve','1','--seconds','30'], flags + ['--port','33889']):
            self.assertEqual(self.cli(*opts, '--confirm',token,'--confirm-owner',expected=2)['code'], 'review_changed')
        self.conf.write_text(_TROJAN+'\n'+_VLESS)
        self.assertEqual(self.cli(*flags,'--confirm',token,'--confirm-owner',expected=2)['code'], 'review_changed')
        self.conf.chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'private_conf_required')
        self.verified.assert_not_called()

    def test_tun_requires_a_separate_private_export_for_the_exact_route(self):
        for platform in ('linux','macos','windows'):
            out = self.home/platform
            flags = ['--tun','2','--route-ip','93.184.216.36','--platform',platform,'--output',str(out)]
            plan = self.cli(*flags)
            self.assertTrue(plan['contains_credentials'])
            self.assertFalse(out.exists() or plan['system_routes_changed'])
            apply = ['--confirm',plan['confirm'],'--confirm-owner','--confirm-route']
            self.assertEqual(self.cli(*flags,*apply,expected=2)['code'], 'confirmation_required')
            apply.append('--confirm-credentials')
            self.assertEqual(self.cli(*flags[:-1],str(self.home/'other'),*apply,expected=2)['code'],'review_changed')
            result = self.cli(*flags,*apply)
            self.assertEqual(result['state'],'exported')
            self.assertEqual(self.probe.call_args.args[-1],'93.184.216.36')
            config = json.loads((out/'personal-node.yaml').read_bytes())
            self.assertEqual(config['tun']['route-address'],['93.184.216.36/32'])
            self.assertFalse({'mixed-port','authentication','external-controller'} & config.keys())
            self.assertEqual(config['proxies'][0]['uuid'],_KEY)
            self.assertEqual('device' in config['tun'],platform!='macos')
            self.assertNotIn('DIRECT',str(config))
            self.assertEqual(self.cli(*flags,expected=2)['code'],'output_exists')
        self.assertEqual(self.probe.call_count,3)

    def test_import_only_pinned_source_without_connecting_to_nodes(self):
        from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
        self.conf.write_text('https://owner.invalid/personal/hidden-label\n')
        out = self.home/'feed'
        bundle = base64.b64encode(_LIST)
        opts = ['--fetch-sha256',hashlib.sha256(bundle).hexdigest(),'--output',str(out)]
        with patch.object(corporate_pac_fetch,'download',return_value=bundle) as fetch:
            plan = self.cli(*opts)
            self.assertTrue(plan['direct'])
            self.assertNotIn('hidden-label', str(plan))
            apply = [*opts,'--confirm',plan['confirm'],'--confirm-owner']
            self.assertEqual(self.cli(*apply,expected=2)['code'],'confirmation_required')
            fetch.assert_not_called()
            apply.append('--confirm-credentials')
            fetch.return_value = bundle + b'\n'
            self.assertEqual(self.cli(*apply,expected=2)['code'],'subscription_changed')
            self.assertFalse(out.exists())
            fetch.return_value = bundle
            self.assertEqual(self.cli(*apply)['count'],3)
            self.assertEqual(fetch.call_args.args[:2],('owner.invalid','/personal/hidden-label'))
            self.assertEqual((out/'nodes.conf').read_bytes(),bundle)
            self.assertEqual((out/'nodes.conf').stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.cli(*apply,expected=2)['code'],'output_exists')
            self.start.assert_not_called()
        for source in ('https://owner.invalid.evil.test/secret','https://user@owner.invalid/x',
                       'http://owner.invalid/x','https://owner.invalid/../x','https://owner.invalid/q?key=abc'):
            self.conf.write_text(source)
            self.assertEqual(self.cli(*opts,expected=2)['code'],'invalid_subscription')

    def test_no_network_after_expiry_or_stale_review(self):
        with patch.object(time, 'time', return_value=1800000000):
            preview = self.cli()
        with patch.object(time, 'time', return_value=1800000300):
            result = self.cli('--confirm-owner', '--confirm', preview['confirm'], expected=2)
            self.assertEqual(result['code'], 'review_expired')
        self.verified.assert_not_called()
        self.probe.assert_not_called()

    def test_denial_changes_and_failed_target_leave_no_export(self):
        out = self.home/'out'
        flags = ['--tun','1','--route-ip','93.184.216.36','--platform','linux','--output',str(out)]
        extra = ['--confirm',self.cli(*flags)['confirm'],'--confirm-owner','--confirm-route','--confirm-credentials']
        deny = self.home/'denylist.txt'
        deny.write_text(_SERVER + '\n')
        self.assertEqual(self.cli(*flags,*extra,expected=2)['code'],'local_policy')
        self.probe.assert_not_called()
        deny.write_text('')
        self.probe.return_value = dict(result='target_refused',http_status=403)
        self.assertEqual(self.cli(*flags,*extra,expected=1)['state'], 'checked')
        self.assertFalse(out.exists())
        for address in ('127.0.0.1','169.254.169.254',_SERVER):
            self.cli(*flags[:3],address,*flags[4:],expected=2)

    def attach(self, app, server):
        host = SimpleNamespace(app=app, server=server, _quitting=False)
        app._node_port = node_port_panel.Panel(host)
        self.addCleanup(app._node_port.close)
        return app._node_port

    def test_session_bound_to_owner_and_network(self):
        app = SimpleNamespace(data=self.home)
        panel = self.attach(app, None)
        def handle(**body):
            return node_port_panel.handler(app, body)
        def plan():
            return handle(action='preview',path=str(self.conf),target='owner.invalid',serve=2,seconds=60)
        def apply(review):
            return handle(action='apply',confirmation=review['confirmation'],confirm=True)
        request = plan()
        app._host_vpn_generation = 1
        self.assertEqual(apply(request)['code'], 'stale_review')
        self.assertEqual(apply(request)['code'], 'stale_review')
        response = apply(plan())
        self.assertEqual(response['state'], 'checking')
        for _ in range(100):
            view = handle(action='status')
            if view.get('state') != 'checking':
                break
            time.sleep(.02)
        self.assertEqual(view['state'], 'listening')
        self.assertNotIn('password',view)
        self.assertNotIn('password',handle(action='status',claim='wrong'))
        self.assertEqual(handle(action='status',claim=response['claim'])['password'],self.probe.call_args.args[2])
        self.assertNotIn('password',handle(action='status',claim=response['claim']))
        self.assertFalse(handle(action='stop',session='wrong')['ok'])
        worker = panel.job
        app._host_vpn_generation = 2
        worker.join(3)
        self.assertEqual(handle(action='status')['state'], 'closed')
        self.assertFalse(worker.is_alive())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_review_check_open_and_stop(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        self.assertEqual(self.server.client.post('/api/node-port',json={'action':'status'}).status_code,403)
        self.page.goto(self.page.url.split('#')[0]+'#gateway')
        self.page.reload()
        section = self.page.locator('#node-port')
        def button(name):
            return section.get_by_role('button',name=name,exact=True)
        section.get_by_label('Full path to your private').fill(str(self.conf))
        section.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        button('Review nodes').click()
        run = button('Check all nodes')
        expect(run).to_be_disabled()
        self.start.assert_not_called()
        section.get_by_label('I manage these').check()
        run.click()
        expect(section.locator('tbody')).to_contain_text('HTTP 204')
        expect(section.locator('tbody tr')).to_have_count(3)
        section.locator('select').select_option('1')
        button('Review nodes').click()
        section.get_by_label('I manage these').check()
        button('Check and open a port for row 1').click()
        expect(section).to_contain_text('127.0.0.1:')
        button('Show temporary password').click()
        secret = self.probe.call_args.args[2]
        expect(section).to_contain_text(secret)
        for marker in (_KEY, _SERVER, _USER):
            self.assertNotIn(marker, section.inner_text())
        button('Close port').click()
        expect(section).to_contain_text('The port is closed.')
        self.assertNotIn(secret, section.inner_text())
