"""Desktop DNS isolation, with loopback peers only."""
from contextlib import redirect_stdout, suppress
from dataclasses import replace
import asyncio
import io
import json
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.network import line_check
from proxy_workbench.network.dns import guard, guard_check, system
from proxy_workbench.unblock.connection import controller, elevated_host, elevated_linux, elevated_windows, pins, runtime
from proxy_workbench.unblock.nodes import profile, profile_singbox
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.ways import desync
from tests.unblock.nodes import test_unblock_profile as profiles
from tests.unblock.connection.test_unblock_wake import make_node, make_session
from tests.network.test_line_check import EXIT, OTHER, World


class GuardTests(unittest.TestCase):
    def test_only_bounded_diagnostic_dns_questions_reach_the_elevated_core(self):
        prefix = '/dns/query?name='
        valid = prefix + '1.01234567.bash.ws&type=A'
        self.assertIsNone(elevated_host._allowed('GET', valid, None, 1234))
        for path in (prefix + 'x&type=ANY', valid + '&other=1', prefix + '../test&type=A',
                     prefix + 'a' * 254 + '&type=TXT', prefix + 'a%26x&type=A'):
            with self.assertRaises(UnblockError):
                elevated_host._allowed('GET', path, None, 1234)

    def test_browser_canary_and_absolute_names_cannot_escape_by_proxy(self):
        options = profile.Options(dns_guard=True, dns_search=('isp.test',))
        doc = profiles.make([profiles.reality()], options)
        self.assertIn('DOMAIN,use-application-dns.net,REJECT', doc['rules'])
        other = profile_singbox.build([profiles.reality()], options).config
        rejected = [item for item in other['route']['rules'] if item.get('action') == 'reject']
        self.assertTrue(any('isp.test' in item.get('domain_suffix', []) for item in rejected))
        self.assertTrue(any('use-application-dns.net' in item.get('domain', []) for item in rejected))

    def test_choice_reaches_session_and_scan_and_off_restores_every_option(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as output:
            args = ['--data', folder, '--ru']
            session = runtime.Session(folder, device=lambda: None)
            before = profile.Options(direct_dns=('system',), ipv6=True, allow_public=True)
            self.assertEqual(session._accept(before), before)
            self.assertEqual(guard.main([*args, 'list']), 0)
            self.assertIn('без фильтра', output.getvalue())
            self.assertIn('блокирует опасные сайты', output.getvalue())
            self.assertEqual(guard.main([*args, 'on', 'cloudflare', '--protocol', 'doq']), 1)
            self.assertIsNone(guard.read(folder))
            self.assertEqual(guard.main([*args, 'on', 'quad9', '--protocol', 'doq']), 0)
            self.assertEqual(guard.main([*args, 'status']), 0)
            self.assertEqual(guard.read(folder), ('quad9', 'doq'))
            with mock.patch.object(guard, 'search_domains', return_value=('isp.test',)):
                for tun in (True, False):
                    options = session._accept(replace(before, tun=tun))
                    self.assertTrue(options.dns_guard)
                    self.assertEqual(options.dns, guard.addresses('quad9', 'doq', ipv6=True))
                    self.assertIn('quic://[2620:fe::fe]', options.dns)
                    self.assertIn('DOMAIN-SUFFIX,isp.test,REJECT', profiles.make([profiles.reality()], options)['rules'])
            scan = controller._Scan(SimpleNamespace(data=folder), url='', timeout=1, want=1, parallel=1,
                                    dns={'enable': False}, cancelled=None, on_result=None)
            relay = profiles.node('wireguard', dns=['192.168.1.1'], remote_dns_resolve=True)
            payload = json.loads(scan._config([relay], 'test')[1])
            self.assertNotIn('192.168.1.1', str(payload))
            self.assertFalse(payload['dns']['use-system-hosts'])
            self.assertEqual(payload['proxies'][0]['dns'], ['quic://9.9.9.9:853', 'quic://149.112.112.112:853'])
            self.assertEqual(guard.main([*args, 'off']), 0)
            self.assertEqual(session._accept(before), before)
            self.assertIsNone(guard.read(folder))

    def test_damaged_setting_never_uses_defaults_or_follows_links(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, guard.FILE)
            for content in (b'', b'off\nmore', b'quad9 doh#DIRECT', b'unknown dot', b'x' * 65, b'\xff'):
                path.write_bytes(content)
                with self.assertRaises(UnblockError):
                    runtime.Session(folder)._accept(profile.Options())
            other = path.rename(path.with_suffix('.other'))
            other.write_bytes(b'off\n')
            try:
                path.symlink_to(other)
            except OSError:
                return  # Some Windows accounts cannot create links.
            with self.assertRaises(UnblockError):
                guard.read(folder)

    def test_search_suffixes_are_bounded_and_cannot_add_rules(self):
        names = ('offiCe.example.', 'office.example', 'foo,OPEN', 'a#b', '*.example', '[::1]', '172.16.0.1', '.')
        self.assertEqual(guard.suffixes(names), ('office.example',))
        self.assertEqual(len(guard.suffixes(f'a{i}.test' for i in range(100))), 32)
        with self.assertRaises(UnblockError):
            profile.Options(dns_guard=True, dns_search=('x,REJECT',))
        with mock.patch.object(guard.sys, 'platform', 'darwin'), mock.patch.object(
                system, 'run', return_value=system.Done(0, '  search domain[0] : test.isp\n  nameserver[0] : x', '')):
            self.assertEqual(guard.search_domains(), ('test.isp',))
        with mock.patch.object(guard.sys, 'platform', 'win32'), mock.patch.object(
                system, 'powershell', return_value=system.Done(0, 'home.test\r\n*.bad\r\n', '')):
            self.assertEqual(guard.search_domains(), ('home.test',))

    def test_change_of_network_refreshes_search_suffixes_without_provider_dns(self):
        with tempfile.TemporaryDirectory() as folder:
            for tun in (True, False):
                options = profile.Options(tun=tun, dns_guard=True, dns_search=('old.example',), platform='windows')
                session, core, _ = make_session(folder, [make_node('node-a')], {}, options=options)
                session._make_device = mock.Mock()
                with (mock.patch.object(guard, 'search_domains', return_value=('new.example',)),
                      mock.patch.object(runtime, '_near_dns') as near, mock.patch.object(session, '_apply') as reload):
                    session._renew_dns(core)
                reload.assert_called_once_with(session._pool, session._live, replace(options, dns_search=('new.example',)))
                near.assert_not_called()

    def test_handover_keeps_the_chosen_resolver_and_wake_invalidates_pending_queries(self):
        node = make_node('node-a')
        options = profile.Options(dns_guard=True, dns=guard.addresses('google', 'doh'))
        with tempfile.TemporaryDirectory() as folder:
            _, core, ctrl = make_session(folder, [node], {'node-a': 12})
            adopted = SimpleNamespace(core=core, port=ctrl.port, password=None, kill_switch=True,
                                      pool=(node,), live=(node,), options=options, groups=ctrl.group_map,
                                      current=node.name, chosen=None, target=node.name, state='on',
                                      started_at=1, instance='fixture', closes=True)
            session = runtime.Session(folder, cores=lambda: None, device=False)
            url = f'http://127.0.0.1:{ctrl.port}'
            with (mock.patch.object(session, '_watch'), mock.patch.object(session, '_meter'),
                  mock.patch.object(session, '_overhear'), mock.patch.object(guard, 'search_domains', return_value=())):
                try:
                    session.adopt(adopted)
                    before = guard_check.for_proxy(url)
                    self.assertIsNotNone(before)
                    self.assertIs(before.current(), ctrl)
                    session._on_signal(core, 'wake')
                    with self.assertRaises(OSError):
                        before.current()
                    self.assertIs(guard_check.for_proxy(url).current(), ctrl)
                finally:
                    session.stop()
                self.assertIsNone(guard_check.for_proxy(url))

    def test_guard_check_cannot_report_success_during_adapter_change(self):
        with tempfile.TemporaryDirectory() as folder:
            session, _, _ = make_session(folder, [make_node('node-a')], {'node-a': 12},
                                         options=profile.Options(tun=True, dns_guard=True))
            session._device = SimpleNamespace(lost=False)
            check = guard_check._Check(session)
            self.assertTrue(check.captured())
            session.notify('network')
            with self.assertRaises(OSError):
                check.captured()
            session._signal, session._dns_pending = None, True
            with self.assertRaises(OSError):
                check.current()

    def test_guarded_game_wake_flushes_dns_and_rechecks_the_current_path(self):
        with tempfile.TemporaryDirectory() as folder:
            options = profile.Options(dns_guard=True, game_mode=True, dns_search=('old.test',))
            session, core, control = make_session(folder, [make_node('node-a')], {'node-a': 12}, options=options)
            with (mock.patch.object(guard, 'search_domains', return_value=('new.test',)),
                  mock.patch.object(runtime, '_near_dns') as near, mock.patch.object(session, '_apply') as reload,
                  mock.patch.object(control, 'flush_dns', wraps=control.flush_dns) as flush):
                session._on_signal(core, 'wake')
            reload.assert_called_once_with(session._pool, session._live, replace(options, dns_search=('new.test',)))
            flush.assert_called_once()
            near.assert_not_called()
            self.assertEqual(control.delay_calls, ['node-a'])
            self.assertEqual(control.current('Open'), 'node-a')

    def test_node_preflight_does_not_reuse_system_answers_or_other_services(self):
        node = profiles.node('http', 'public', 'broken.example', source='public')
        with (mock.patch.dict(pins._known, {'broken.example': (float('inf'), ('8.8.8.8',))}, clear=True),
              mock.patch.object(desync.Resolver, '_ask_all', side_effect=OSError),
              mock.patch.object(desync.Resolver, '_ask_system', return_value=()) as system_lookup):
            self.assertEqual(pins.look([node]), [node])
            self.assertEqual(pins.look([node], **pins.scope(profile.Options(
                dns_guard=True, dns=guard.addresses('google', 'doh')))), [])
            other = tuple(map(profile.resolver, guard.addresses('cloudflare', 'doh3')))
            self.assertTrue(pins.unasked(node, encrypted=other))
            self.assertEqual({server.address for server in pins._resolver(other)._servers}, {'1.1.1.1', '1.0.0.1'})
            system_lookup.assert_not_called()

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
                    'quic://1.1.1.1/x', 'h3://dns.example', 'https://dns.example', 'tcp://1.1.1.1',
                    'udp://1.1.1.1:53', 'tcp://1.1.1.1:53', 'http://1.1.1.1:443', 'tls://[fe80::1%25en0]'):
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

        def fake_call(name, *args):
            if name == 'FwpmGetAppIdFromFileName0':
                args[-1]._obj.value = 1

        with (mock.patch.object(win, '_call', fake_call), mock.patch.object(win, '_add') as add,
              mock.patch.object(elevated_windows, '_dll')):
            win.build((), True, None)
        mac = elevated_host.MacWall()
        mac.dns_guard = True
        rules = mac.rules(('10.10.10.10/32',), True, 'utun7')
        linux = elevated_linux.filters((), True, dns_guard=True)
        for family in (4, 6):
            for protocol in (6, 17):
                blocked = {call.args[-1].value.word for call in add.call_args_list
                           if call.args[:3] == (elevated_windows._BLOCK, 9, family)
                           and len(call.args) == 5 and call.args[3].value.word == protocol}
                self.assertTrue({53, 853, 5353, 5355, 137} <= blocked)
                self.assertEqual(sum(call.args[:3] == (elevated_windows._BLOCK, 9, family)
                                     and len(call.args) == 6 and call.args[3].value.word == protocol
                                     and call.args[4].value.word == 443 for call in add.call_args_list), 6)
        for port in (53, 853, 5353, 5355, 137):
            self.assertLess(rules.index(f'port {port}\n'), rules.index('10.10.10.10/32'))
            self.assertLess(linux.index(([('protocol', 17), ('port', port)], elevated_linux.DROP)),
                            linux.index(([('to', '10.0.0.0/8')], elevated_linux.ACCEPT)))

    def test_windows_replaces_filters_before_releasing_the_previous_session(self):
        win = elevated_windows.Wall('fixture')
        win.dns_guard = True
        layers, events = [], []

        def fake_call(name, *args):
            if name == 'FwpmGetAppIdFromFileName0':
                args[-1]._obj.value = 1
            if name == 'FwpmSubLayerAdd0':
                layers.append(bytes(args[1]._obj.key.raw))
            if name == 'FwpmTransactionCommit0':
                events.append('commit')

        with (mock.patch.object(win, '_call', fake_call), mock.patch.object(elevated_windows, '_dll') as dll):
            dll.return_value.FwpmEngineClose0.side_effect = lambda handle: events.append('close')
            win.build((), False, None)
            win.build((), True, None)
            self.assertEqual(events, ['commit', 'commit', 'close'])
            self.assertNotEqual(*layers)
            old = win._engine
            with mock.patch.object(win, '_add', side_effect=UnblockError('kill_switch_unavailable')):
                with self.assertRaises(UnblockError):
                    win.open(())
            self.assertIs(win._engine, old)
            win.clear()

    def test_failed_mac_or_linux_refresh_keeps_the_dns_filter(self):
        mac = elevated_host.MacWall()
        mac.dns_guard = True
        with (mock.patch.object(elevated_host, '_run', return_value=(0, 'anchor "com.apple/*" all\nToken : 42')),
              mock.patch.object(mac, '_load', side_effect=(True, False)), mock.patch.object(mac, 'clear') as clear):
            mac.build((), False, None)
            with self.assertRaises(UnblockError):
                mac.build((), True, None)
            clear.assert_not_called()
            self.assertEqual(mac._now, ((), False, True, True))
        with (mock.patch.object(elevated_linux.Wall, '_list', return_value=[]),
              mock.patch.object(elevated_linux.Wall, '_ip', return_value=(0, '')),
              mock.patch.object(elevated_linux.Filter, '_open') as opened,
              mock.patch.object(elevated_linux.Filter, '_send', side_effect=(None, OSError(1, 'refused')))):
            opened.return_value.recv.side_effect = BlockingIOError
            linux = elevated_linux.Wall()
            linux.dns_guard = True
            linux.build((), False, None)
            with self.assertRaises(UnblockError):
                linux.build((), True, None)
            opened.return_value.close.assert_not_called()
            self.assertIs(linux._filter._socket, opened.return_value)

    def test_guard_does_not_require_or_enable_whole_traffic_kill_switch(self):
        mac = elevated_host.MacWall()
        mac.dns_guard = True
        rules = mac.rules((), True, 'utun7', everything=False)
        self.assertNotIn('block return out quick on ! lo0 all', rules)
        rows = elevated_linux.filters((), True, everything=False, dns_guard=True)
        self.assertNotIn(([], elevated_linux.DROP), rows)
        for port in guard.PORTS:
            self.assertIn(f'port {port}\n', rules)
            for kind in (6, 17):
                self.assertIn(([('protocol', kind), ('port', port)], elevated_linux.DROP), rows)
        for addr in ('1.1.1.1', '2001:4860:4860::8888'):
            self.assertIn(f'to {addr} port 443\n', rules)
            for kind in (6, 17):
                self.assertIn(([('protocol', kind), ('port', 443), ('to', addr)], elevated_linux.DROP), rows)
        self.assertNotIn('to 1.1.1.1 port 443', elevated_host.MacWall().rules((), False))
        self.assertFalse(any(('port', 443) in row for row, _ in elevated_linux.filters((), True)))
        if sys.platform == 'darwin':
            for text in (rules, mac.rules((), True, 'utun7')):
                parsed = subprocess.run(['/sbin/pfctl', '-n', '-R', '-o', 'none', '-f', '-'],
                                        input=text.encode(), capture_output=True, timeout=10)
                self.assertEqual(parsed.returncode, 0, parsed.stderr)
        with tempfile.TemporaryDirectory() as folder:
            session, _, ctrl = make_session(folder, [make_node('node-a')], {}, options=profile.Options(dns_guard=True))
            session.kill_switch = False
            session._lost()
            self.assertTrue(session.serving())
            self.assertEqual(ctrl.current('Open'), 'REJECT')
            session._options = profile.Options()
            self.assertFalse(session.serving())


class ButtonTests(unittest.IsolatedAsyncioTestCase):
    async def test_check_uses_guarded_session_even_in_sites_mode_and_never_tries_another_service(self):
        with tempfile.TemporaryDirectory() as folder:
            session, core, ctrl = make_session(folder, [make_node('node-a')], {}, options=profile.Options(dns_guard=True))
            session.port = 12345
            proxy = 'http://127.0.0.1:12345'
            world = World()
            ctrl._object = mock.Mock(side_effect=lambda path: world.dns(*path.split('name=')[1].split('&type=')))
            guard_check.track(session)
            self.addCleanup(guard_check.forget, session)
            self.assertIsNone(guard_check.for_proxy(proxy + '6'))
            async with line_check.client(proxy) as client:
                with (mock.patch.object(asyncio.get_running_loop(), 'getaddrinfo', mock.AsyncMock()) as local,
                      mock.patch.object(client, 'get', mock.AsyncMock()) as web,
                      mock.patch.object(line_check, '_lookup_reply', new_callable=mock.AsyncMock) as reply,
                      mock.patch.object(client, 'stream', side_effect=OSError)):
                    self.assertEqual((await line_check.owner(client, EXIT))[0], 64501)
                    reply.side_effect = ['abcdef12', json.dumps([dict(type='dns', ip=OTHER, asn='AS64502 Names')])]
                    self.assertEqual((await line_check.lookups(client, True))[0]['address'], OTHER)
                    self.assertTrue(any('abcdef12.bash.ws' in item.args[0] for item in ctrl._object.call_args_list))
                    ctrl._object.side_effect = UnblockError('controller_failed')
                    self.assertEqual(await line_check.owner(client, EXIT), (None, None))
                    reply.side_effect = ['abcdef13', json.dumps([dict(type='dns', ip=OTHER, asn='AS64502 Names')])]
                    self.assertIsNone(await line_check.lookups(client, False))
                    web.assert_not_awaited()
                    local.assert_not_awaited()
                    ctrl._object.side_effect = None
                    ctrl._object.return_value = {'Status': 0}
                    session._options = replace(session._options, tun=True)
                    session._device = SimpleNamespace(lost=False, close=lambda: None)
                    reply.side_effect = ['abcdef14', json.dumps([dict(type='dns', ip=OTHER, asn='AS64502 Names')])]
                    self.assertEqual((await line_check.lookups(client, True))[0]['address'], OTHER)
                    self.assertEqual([row.args[0] for row in local.await_args_list],
                                     [f'{n}.abcdef14.bash.ws.' for n in range(4, 7)])
                    session._epoch += 1
                    with self.assertRaises(OSError):
                        await client.vpn_dns('check.example', 'A')
            session._shutdown()
            self.assertIsNone(guard_check.for_proxy(proxy))


@unittest.skipUnless(profiles.DATA, 'needs the pinned core')
class LoopbackTests(profiles.Live):
    def test_saved_choice_reaches_real_local_session_and_off_restores_the_original_proxy(self):
        relay = self.add(profiles.Socks('relay'))
        options = profile.Options(strategy='manual', test_url='http://ready.example/generate_204')
        session = runtime.Session(self.folder, cores=lambda: controller.Cores(profiles.DATA),
                                  route=lambda: ('127.0.0.1',), kill_switch=False)
        self.addCleanup(session.stop)
        with (redirect_stdout(io.StringIO()), mock.patch.object(guard, 'search_domains', return_value=('isp.test',)),
              mock.patch.object(guard, 'addresses', return_value=('tls://127.0.0.1:20853',))):
            for command in (('on', 'cloudflare', '--protocol', 'dot'), ('off',)):
                self.assertEqual(guard.main(['--data', self.folder, *command]), 0)
                state = session.start([relay.node()], options)
                self.assertEqual(state['state'], 'on')
                self.port = state['port']
                url = f'http://127.0.0.1:{self.port}'
                self.assertEqual(bool(guard_check.for_proxy(url)), command[0] == 'on')
                if command[0] == 'on':
                    self.assertIsNone(self.get('printer.isp.test'))
                else:
                    self.assertEqual(session._options, options)
                    self.assertEqual(self.get('printer.isp.test'), 'relay printer.isp.test')
                session.stop()
                self.assertIsNone(guard_check.for_proxy(url))

    def _encrypted(self):
        from tests.network.corporate.test_corporate_ca import issue, pem, private_key

        root = issue('Temporary DNS CA')
        leaf = issue('Loopback', root, is_ca=False)
        path = Path(self.folder) / 'fixture.pem'
        path.write_bytes(pem(leaf) + private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)

        class Encrypted(profiles.Server):
            def handle(self, peer, stream):
                with context.wrap_socket(peer, server_side=True) as secure, secure.makefile('rb') as wire:
                    while len(header := wire.read(2)) == 2:
                        if header in (b'GE', b'PO'):
                            return  # The HTTPS service is unavailable. Only DoT works.
                        question = wire.read(int.from_bytes(header, 'big'))
                        end = question.index(b'\0', 12) + 5
                        self.seen.append(question[12:end])
                        answer = b'\xc0\x0c\0\1\0\1\0\0\0\x1e\0\4\xc0\0\x02\x01' if question[end - 4:end - 2] == b'\0\1' else b''
                        response = question[:2] + struct.pack('!5H', 0x8180, 1, bool(answer), 0, 0) + question[12:end] + answer
                        secure.sendall(struct.pack('!H', len(response)) + response)

        # This spelling is the actual YAML field in Mihomo 1.19.
        return Encrypted, {'custom-certifactes': [pem(root).decode()]}

    def test_real_ech_of_a_node_uses_encrypted_bootstrap_only(self):
        encrypted, trust = self._encrypted()
        endpoint, plain = self.add(encrypted('bootstrap')), self.add(profiles.Names())
        peer = self.add(profiles.Server('node'))
        node = profiles.node('vless', 'server', '127.0.0.1', peer.port, tls=True, servername='ech.example',
                             ech_opts={'enable': True})
        options = profile.Options(strategy='manual', dns_guard=True, direct_dns=(plain.url,),
                                  dns=(f'tls://127.0.0.1:{endpoint.port}',))
        cores = self.enterContext(controller.Cores(profiles.DATA))
        core = self.add(controller.Core(cores))
        doc = profile.build([node], options, mixed_port=self.free_port())
        doc['tls'] = trust
        core.controller.load(profile.encode(doc))
        with suppress(UnblockError):
            core.controller.delay('server', 'https://site.example/', 2)
        self.assertIn(b'\x03ech\x07example\0\0A\0\1', endpoint.seen)
        self.assertEqual(plain.asked, set())

    def test_real_tls_backup_answers_button_and_switch_ends_the_old_tls_stream(self):
        Encrypted, trust = self._encrypted()
        endpoints = [self.add(Encrypted(label)) for label in ('first', 'second')]
        proxies = [self.add(profiles.Socks(item.label, {'127.0.0.1': item.port})) for item in endpoints]
        nodes = [item.node() for item in proxies]
        plain = self.add(profiles.Names())
        options = profile.Options(strategy='manual', dns_guard=True, direct_dns=(plain.url,),
                                  dns=('https://127.0.0.1:24443', 'tls://127.0.0.1:20853'))
        cores = self.enterContext(controller.Cores(profiles.DATA))
        core = self.add(controller.Core(cores))
        session, _, _ = make_session(self.folder, nodes, {}, options=options)
        session._core, session.port = core, self.free_port()
        doc = session._config(core, nodes, options)
        doc['tls'] = trust
        core.controller.load(profile.encode(doc))
        guard_check.track(session)
        self.addCleanup(guard_check.forget, session)

        async def lookup(name):
            async with line_check.client(f'http://127.0.0.1:{session.port}') as way:
                return await line_check.ask(way, name)

        for endpoint in endpoints:
            session._route_to(endpoint.label)
            self.assertEqual(asyncio.run(lookup(endpoint.label + '.example')), ('NOERROR', ['192.0.2.1']))
            self.assertEqual(len(endpoint.seen), 1)
        self.assertEqual(len(endpoints[0].seen), 1)
        self.assertEqual(plain.asked, set())
        for relay in proxies:
            self.assertIn(('127.0.0.1', 20853), relay.seen)
            self.until(lambda: ('127.0.0.1', 24443) in relay.seen)

    def test_real_transport_and_no_retry_to_the_plain_resolver(self):
        class Capture(profiles.Server):
            def handle(self, peer, stream):
                self.seen.append(stream.read(5))

        for scheme in ('https', 'tls', 'quic', 'h3'):
            with self.subTest(scheme=scheme):
                capture = self.add(Capture('upstream'))
                plain = self.add(profiles.Names())
                relay = self.add(profiles.Socks('relay', {'127.0.0.1': capture.port}))
                target = ('127.0.0.1', capture.port)
                options = profile.Options(strategy='manual', dns_guard=True, direct_dns=(plain.url,),
                                          dns=(f'{scheme}://127.0.0.1:{capture.port}',))
                self.port, dns_port = self.free_port(), self.free_port()
                doc = profile.build([relay.node(udp=True)], options, mixed_port=self.port)
                doc['dns']['listen'] = f'127.0.0.1:{dns_port}'
                self.launch(str(profiles.resolve_pinned(Path(profiles.DATA))[0]), '-d', self.folder,
                            '-f', '-', content=profile.encode(doc))
                self.ready()
                with suppress(socket.timeout):
                    profiles.ask(dns_port, 'transport.example', 16)
                if scheme in ('quic', 'h3'):
                    self.until(lambda: relay.packets)
                    packet = io.BytesIO(relay.packets[0][3:])
                    self.assertEqual(profiles.read_address(packet), target)
                    payload = packet.read()
                    self.assertGreaterEqual(len(payload), 1200)
                    self.assertEqual(payload[0] & 0xc0, 0xc0)
                    self.assertNotIn(b'transport', payload)
                else:
                    self.until(lambda: capture.seen)
                    self.assertIn(target, relay.seen)
                    self.assertTrue(all(header.startswith(b'\x16\x03') for header in capture.seen))
                self.assertEqual(plain.asked, set())

    def test_real_selector_at_start_change_and_loss(self):
        first, second = self.add(profiles.Socks('first')), self.add(profiles.Socks('second'))
        nodes = [first.node(), second.node()]
        plain, port = self.add(profiles.Names()), self.free_port()
        options = profile.Options(strategy='manual', dns_guard=True, direct_dns=(plain.url,),
                                  dns=('https://127.0.0.1:24443',))
        cores = self.enterContext(controller.Cores(profiles.DATA))
        core = self.add(controller.Core(cores))
        session, _, _ = make_session(self.folder, nodes, {}, options=options, state='no_node')
        session._core, session.port = core, self.free_port()
        doc = session._config(core, nodes, options)
        doc['dns']['listen'] = f'127.0.0.1:{port}'
        core.controller.load(profile.encode(doc))
        self.until(lambda: profiles.ask(port, 'check.example', 1).startswith('198.18.'))
        self.assertEqual(core.controller.current('Open'), 'REJECT')

        def lookup(name, kind=16):
            with suppress(socket.timeout):
                profiles.ask(port, name, kind)

        lookup('starting.example')
        self.assertFalse(first.seen or second.seen)
        session._route_to('first')
        lookup('1.abc12345.bash.ws', 1)
        self.until(lambda: first.seen)
        session._route_to('second')
        lookup('second.example')
        self.until(lambda: second.seen)
        session._lost()
        self.assertEqual(core.controller.current('Open'), 'REJECT')
        before = (len(first.seen), len(second.seen))
        lookup('lost.example')
        self.assertEqual((len(first.seen), len(second.seen)), before)
        self.assertEqual(set(first.seen + second.seen), {('127.0.0.1', 24443)})
        self.assertEqual(plain.asked, set())

    def test_real_core_blocks_local_and_https_hints_and_only_contacts_encrypted_upstreams(self):
        for tun in (False, True):
            with self.subTest(tun=tun):
                relay, plain = self.add(profiles.Socks('relay')), self.add(profiles.Names())
                options = profile.Options(strategy='manual', dns_guard=True, tun=tun, ipv6=True, dns_search=('isp.test',),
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
                for name, kind in (('site.example', 64), ('site.example', 65), ('printer.local', 1), ('printer', 1),
                                   ('printer.isp.test', 28), ('use-application-dns.net', 1)):
                    self.assertEqual(profiles.ask(dns_port, name, kind), 0)
                for host, port in (('dns.google', 443), ('dns.google.', 443), ('use-application-dns.net', 80),
                                   ('1.1.1.1', 443), ('2001:4860:4860::8888', 443),
                                   ('printer.isp.test', 80), ('printer.isp.test.', 80), ('printer', 80), ('printer.', 80),
                                   ('site.example', 53), ('site.example', 853), ('site.example', 5355),
                                   ('site.example', 5353), ('site.example', 137)):
                    self.assertIsNone(self.get(host, port))
                self.assertFalse(relay.seen)
                with profiles.suppress(socket.timeout):
                    profiles.ask(dns_port, 'site.example', 16)
                self.until(lambda: {('127.0.0.1', 24443), ('127.0.0.1', 20853)} <= set(relay.seen))
                self.assertEqual(plain.asked, set())
