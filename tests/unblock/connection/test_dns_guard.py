"""Desktop DNS isolation, with loopback peers only."""
from dataclasses import replace
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import controller, elevated_host, elevated_linux, elevated_windows, pins, runtime
from proxy_workbench.unblock.nodes import profile, profile_singbox
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.ways import desync
from tests.unblock.nodes import test_unblock_profile as profiles
from tests.unblock.connection.test_unblock_wake import make_node, make_session


class GuardTests(unittest.TestCase):
    def test_both_modes_refuse_plain_and_local_fallback_and_guard_guest_wireguard(self):
        relay = profiles.node('wireguard', dns=['192.168.1.1'], remote_dns_resolve=True)
        for tun in (False, True):
            before = profile.Options(tun=tun, direct_dns=('system',), near_dns=('192.168.1.1',),
                                     dns_upstream_via_proxy=False, ipv6=True, platform='windows')
            guarded = replace(before, dns_guard=True)
            doc = profiles.make([relay], guarded)
            dns = doc['dns']
            self.assertNotIn('system', str(dns['nameserver-policy']))
            self.assertNotIn('192.168.1.1', str(doc))
            self.assertEqual(dns['nameserver'], dns['direct-nameserver'])
            self.assertTrue(all(url.endswith('#Open') for url in dns['nameserver']))
            self.assertEqual(dns['proxy-server-nameserver'], dns['default-nameserver'])
            self.assertEqual(doc['proxies'][0]['dns'], dns['default-nameserver'])
            self.assertIn('fake-ip-range6', dns)
            self.assertEqual(doc['rules'][:5], [f'DST-PORT,{port},REJECT' for port in (53, 853, 5353, 5355, 137)])
            self.assertIn('DOMAIN-SUFFIX,dns.google,REJECT', doc['rules'])
            self.assertEqual(profiles.make([relay], replace(guarded, dns_guard=False)), profiles.make([relay], before))

    def test_transport_grammar_and_h3_fragment_cannot_change_exit(self):
        options = profile.Options(dns_guard=True, dns=('h3://1.1.1.1', 'quic://[2620:fe::fe]'))
        doc = profiles.make([profiles.reality()], options)
        self.assertEqual(doc['dns']['nameserver'], ['https://1.1.1.1:443/dns-query#Open&h3=true',
                                                    'quic://[2620:fe::fe]:853#Open'])
        self.assertEqual(runtime.Session._resolver(doc)['nameserver'], doc['dns']['default-nameserver'])
        for bad in ('h3://1.1.1.1#DIRECT', 'h3://1.1.1.1#skip-cert-verify=true', 'quic://1.1.1.1:0',
                    'quic://1.1.1.1/x', 'h3://dns.example', 'https://dns.example', 'tcp://1.1.1.1'):
            with self.subTest(bad=bad), self.assertRaises(UnblockError):
                replace(options, dns=(bad,))
        for changes in (dict(dns_guard='no'), dict(tun=True, gateway=True)):
            with self.assertRaises(UnblockError):
                replace(options, **changes)

    def test_sing_box_no_local_escape_even_for_ech_and_direct_sites(self):
        node = profiles.node('vless', tls=True, servername='hello.example', ech_opts={'enable': True})
        for url, kind in (('quic://9.9.9.9', 'quic'), ('h3://1.1.1.1', 'h3')):
            options = profile.Options(dns=(url,), direct_dns=('system',), dns_guard=True, dns_upstream_via_proxy=False)
            doc = profile_singbox.build([node], options).config
            servers = {row['tag']: row for row in doc['dns']['servers']}
            self.assertNotIn('local', [row['type'] for row in servers.values()])
            self.assertEqual(servers['dns-open']['type'], kind)
            self.assertEqual(servers['dns-open']['detour'], 'Open')
            self.assertEqual(servers['dns-direct']['detour'], 'Open')
            self.assertEqual(doc['dns']['rules'][0]['server'], 'dns-nodes')
            self.assertNotIn('route_exclude_address', doc['inbounds'][0])
            self.assertEqual(doc['route']['rules'][0]['action'], 'hijack-dns')
            self.assertIn(5355, doc['route']['rules'][1]['port'])
            if profiles.SING_BOX:
                result = subprocess.run([profiles.SING_BOX, 'check', '-c', 'stdin'], input=profile.encode(doc),
                                        timeout=10, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_before_launch_no_provider_or_system_fallback(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(runtime, '_near_dns') as near:
            session = runtime.Session(folder, device=lambda: None)
            node = profiles.node('http', 'public', 'broken.example', source='public')
            options = session._accept(profile.Options(tun=True, allow_public=True, dns_guard=True))
            near.assert_not_called()
            with (mock.patch.dict(pins._known, clear=True),
                  mock.patch.object(desync.Resolver, '_ask_all', side_effect=OSError),
                  mock.patch.object(desync.Resolver, '_ask_system', return_value=()) as system):
                with self.assertRaises(UnblockError):
                    session._checked([node], options)
                system.assert_not_called()

    def test_switch_and_loss_end_old_connections_and_flush_dns(self):
        with tempfile.TemporaryDirectory() as folder:
            nodes = [make_node('node-a'), make_node('node-b', server='203.0.113.11')]
            session, core, ctrl = make_session(folder, nodes, {}, options=profile.Options(dns_guard=True))
            with (mock.patch.object(ctrl, 'flush_dns') as flush,
                  mock.patch.object(ctrl, 'close_connections') as close):
                session._route_to('node-b')
                close.assert_called_with('Open', keep='node-b')
                flush.assert_called_once()
                session._lost()
                self.assertEqual(ctrl.current('Open'), 'REJECT')
                self.assertEqual(flush.call_count, 2)

    def test_wall_stops_name_discovery_before_lan_exceptions(self):
        win = elevated_windows.Wall('test')
        win.dns_guard = True
        with (mock.patch.object(win, '_call'), mock.patch.object(win, '_add') as add):
            win.build((), True, None)
        mac = elevated_host.MacWall()
        mac.dns_guard = True
        rules = mac.rules(('10.10.10.10/32',), True, 'utun7')
        linux = elevated_linux.filters((), True, dns_guard=True)
        for family in (4, 6):
            blocked = {call.args[-1].value.value for call in add.call_args_list
                       if call.args[:3] == (elevated_windows._BLOCK, 9, family)}
            self.assertTrue({53, 853, 5353, 5355, 137} <= blocked)
        for port in (53, 853, 5353, 5355, 137):
            self.assertLess(rules.index(f'port {port}\n'), rules.index('10.10.10.10/32'))
            self.assertLess(linux.index(([('protocol', 17), ('port', port)], elevated_linux.DROP)),
                            linux.index(([('to', '10.0.0.0/8')], elevated_linux.ACCEPT)))


@unittest.skipUnless(profiles.DATA, 'needs the pinned core')
class LoopbackTests(profiles.Live):
    def test_real_core_blocks_local_and_https_hints_and_only_contacts_encrypted_upstreams(self):
        for tun in (False, True):
            with self.subTest(tun=tun):
                relay, plain = self.add(profiles.Socks('relay')), self.add(profiles.Names())
                options = profile.Options(strategy='manual', dns_guard=True, tun=tun, ipv6=True,
                                          bypass_addresses=('127.0.0.1',) if tun else (),
                                          direct_dns=(plain.url,), dns=('https://127.0.0.1:24443', 'tls://127.0.0.1:20853'))
                self.port, dns_port = self.free_port(), self.free_port()
                doc = profile.build([relay.node()], options, mixed_port=self.port)
                doc['tun'] = {'enable': False}
                doc['dns']['listen'] = f'127.0.0.1:{dns_port}'
                self.launch(str(profiles.resolve_pinned(Path(profiles.DATA))[0]), '-d', self.folder,
                            '-f', '-', content=profile.encode(doc))
                self.ready()
                self.until(lambda: profiles.ask(dns_port, 'site.example', 1).startswith('198.18.'))
                self.assertEqual(profiles.ask(dns_port, 'site.example', 28), 1)
                for name, kind in (('site.example', 64), ('site.example', 65), ('printer.local', 1), ('printer', 1)):
                    self.assertEqual(profiles.ask(dns_port, name, kind), 0)
                self.assertFalse(relay.seen)
                with profiles.suppress(socket.timeout):
                    profiles.ask(dns_port, 'site.example', 16)
                self.until(lambda: {('127.0.0.1', 24443), ('127.0.0.1', 20853)} <= set(relay.seen))
                self.assertEqual(plain.asked, set())
