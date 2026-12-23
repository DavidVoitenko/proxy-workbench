"""Private configuration boundaries. All endpoints, ownership and keys are synthetic."""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.wireguard import port, port_runtime as runtime
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.wireguard.test_wireguard_profile import Case, FULL, PRIVATE, PEER_PUBLIC, PSK, conf, keypair


PASSWORD = 'temporary-fixture-password-123'


@unittest.skipUnless(os.name == 'posix', 'private POSIX storage required')
class Port(Case):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home/'client.conf'
        self.write(self.source, FULL)
        self.enterContext(patch.object(port, 'sys', SimpleNamespace(platform='linux', frozen=False)))
        # Leave the real file ownership test intact even when CI runs as root.
        self.enterContext(patch.object(port, 'os', SimpleNamespace(getuid=lambda:1000, geteuid=lambda:1000,
                                                                   getgid=lambda:1000, getegid=lambda:1000)))
        self.enterContext(patch.object(port.vpn_distribution, 'resolve_pinned',
                                       return_value=(self.home/'core', '1'*64, 'v1.19.35')))
        self.args = ['wireguard-port','--data',str(self.home),'--conf',str(self.source),'--seconds','30',
                     '--allow','service.example.test=192.0.2.3:443','--allow','192.0.2.4:8080']

    @staticmethod
    def write(path, text):
        path.write_text(text)
        path.chmod(0o600)

    def cli(self, *options, args=None, code=0):
        with redirect_stdout(StringIO()) as output:
            result = __main__.main([*(self.args if args is None else args), *options])
        self.assertEqual(result,code,output.getvalue())
        for literal in (PRIVATE,PEER_PUBLIC,PSK,PASSWORD,str(self.source),'service.example.test','192.0.2.3'):
            self.assertNotIn(literal,output.getvalue())
        return [json.loads(row) for row in output.getvalue().splitlines()]

    def test_preview_offline_and_change_detection(self):
        with patch.object(port.socket, 'socket', side_effect=AssertionError), patch.object(port, '_password', side_effect=AssertionError):
            preview, = self.cli()
            self.assertEqual((preview['state'],preview['ports'],preview['allowed_destinations']),('preview',[0],2))
            self.assertFalse(preview['system_routes'])
            token = preview['confirm']
            for extra in (['--port','8123'],['--allow','192.0.2.3:80']):
                self.assertEqual(self.cli('--confirm',token,*extra,code=2)[0]['code'],'review_changed')
            self.write(self.source,FULL+'# replacement\n')
            self.assertEqual(self.cli('--confirm',token,code=2)[0]['code'],'review_changed')
            with patch.object(port.time,'time',return_value=int(token.split('.')[1])+300):
                self.assertEqual(self.cli('--confirm',token,code=2)[0]['code'],'review_expired')

    def test_narrow_scope_and_no_host_settings_or_fallback(self):
        records, targets, *_ = port._review(port._parser().parse_args(self.args[1:]))
        config = port._config(records[0],targets,8123,PASSWORD)
        self.assertNotIn(PASSWORD,repr(config))
        obj = json.loads(config.to_bytes())
        self.assertEqual(obj['authentication'],['workbench:'+PASSWORD])
        self.assertFalse(obj['allow-lan'] or obj['dns']['enable'] or obj['tun']['enable'])
        self.assertEqual(obj['bind-address'],'127.0.0.1')
        self.assertEqual(obj['hosts'],{'service.example.test':'192.0.2.3'})
        self.assertNotIn('external-controller',obj)
        self.assertEqual(obj['rules'][-1],'MATCH,REJECT')
        self.assertNotIn('DIRECT',str(obj))
        self.assertEqual(obj['proxies'][0]['peers'][0]['allowed-ips'],['192.0.2.3/32','192.0.2.4/32'])
        self.assertEqual(obj['rules'][0],'NETWORK,UDP,REJECT')

    def test_refuses_unapproved_or_ambiguous_destinations(self):
        for target in ('0.0.0.0:80','127.0.0.1:8080','169.254.169.254:80',
                       'unbound.example:443','*.test=10.10.1.1:443','10.66.0.2:81',
                       'service.example.test=192.0.2.9:8080','192.0.2.0/24:123','192.0.2.2:65536'):
            with self.subTest(target=target):
                self.assertFalse(self.cli('--allow',target,code=2)[0]['ok'])
        self.assertEqual(self.cli('--conf',str(self.source),code=2)[0]['code'],'duplicate_profile')
        self.source.chmod(0o644)
        self.assertEqual(self.cli(code=2)[0]['code'],'private_conf_required')
        self.write(self.source,conf())
        self.assertEqual(self.cli(code=2)[0]['code'],'numeric_peer_required')
        self.write(self.source,conf().replace('vpn-node.example','192.0.2.8'))
        self.assertEqual(self.cli(code=2)[0]['code'],'destination_outside_profile')

    def test_failed_second_start_stops_first_without_announcement(self):
        second=self.home/'other.conf'
        self.write(second,FULL.replace(PRIVATE,keypair()[0]))
        args=self.args+['--conf',str(second)]
        preview, = self.cli(args=args)
        events=[]

        @contextmanager
        def verified(*_):
            yield self.home/'staged'

        @contextmanager
        def fake(core, number, config):
            if events:
                raise VpnError('core_start_failed')
            events.append('opened')
            try:
                yield SimpleNamespace(poll=lambda:None)
            finally:
                events.append('closed')

        with patch.object(runtime,'verified_core',verified), patch.object(runtime,'start',fake), \
                patch.object(port,'_password',return_value=PASSWORD):
            self.assertEqual(self.cli('--confirm',preview['confirm'],args=args,code=2),
                             [dict(ok=False,code='core_start_failed')])
        self.assertEqual(events,['opened','closed'])

    def test_private_pipe_refuses_short_multiple_or_plaintext_lines(self):
        for raw in ('','short','x'*129,'x'*30+'\nsecond','a:b'*12):
            with patch.object(port.sys,'stdin',StringIO(raw),create=True), self.assertRaises(VpnError):
                port._password(True)

    def test_group_port_is_approved_with_current_rules_and_no_implicit_filters(self):
        from proxy_workbench.gateway import group_ports
        from tests.gateway.test_group_metrics import group, config
        path = self.home/group_ports.CONFIG
        selection = group('settled', 8171, protocol='all', country='', tag='', pool_id='', selection=None,
                          route_policy={'schema':1,'rules':[
                              {'match':'192.0.2.0/24','action':'allow'},
                              {'match':'service.example.test','action':'allow'}]})
        args = [*self.args[1:],'--group',selection['id']]
        def preview(*extra, **changes):
            path.write_text(json.dumps(config(dict(selection,**changes))))
            command = port._parser().parse_args([*args,*extra])
            with port._groups(command) as groups:
                return port._review(command,groups)
        with patch.object(port,'os',os):
            records, *_, review = preview()
            self.assertEqual(records[0].port,8171)
            for change in (dict(limit_bytes=5000),dict(tag='private'),dict(country='NL')):
                with self.assertRaisesRegex(VpnError,'dedicated_group_required'):
                    preview(**change)
            with self.assertRaisesRegex(VpnError,'group_destination_refused'):
                preview(route_policy={'schema':1,'rules':[{'match':'192.0.2.0/24','action':'allow'}]})
            with self.assertRaisesRegex(VpnError,'review_changed'):
                preview('--confirm',review,port=8172)
            with self.assertRaisesRegex(VpnError,'invalid_group'):
                preview('--port','8171')

    def test_darwin_listener_proof_allows_one_implicit_descriptor(self):
        with patch.object(runtime, 'sys', SimpleNamespace(platform='darwin')), \
                patch.object(runtime.subprocess, 'run') as command:
            command.return_value.returncode = 0
            for record in (b'p123\nf3\nn127.0.0.1:8171\n', b'p123\nn127.0.0.1:8171\n'):
                command.return_value.stdout = record
                self.assertTrue(runtime._owns(123, 8171))
                self.assertFalse(runtime._owns(124, 8171))
                self.assertFalse(runtime._owns(123, 8130))
            for record in (b'p123\nf3\nn*:8171\n', b'p123\nf3\nn127.0.0.1:8171\nf4\nn*:8172\n',
                           b'p123\nf?\nn127.0.0.1:8171\n'):
                command.return_value.stdout = record
                self.assertFalse(runtime._owns(123, 8171))
