"""What people met in the assembled application: a mode for one time, one owner of the proxy, and a truthful state."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import i18n
from proxy_workbench.network import system_proxy, system_proxy_runtime
from proxy_workbench.unblock.servers import cloud_ip, cloud_providers
from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.service import service, programs as service_programs
from proxy_workbench.unblock.diagnosis.diagnose_net import DNS
from proxy_workbench.unblock.sharing.friend import Limits
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.service.tools import Tool
from tests.unblock.servers import test_unblock_cloud_ip as clouds
from tests.unblock.diagnosis import test_unblock_diagnose as networks
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import link, until


#: What the page sends for "open this site without a server, for the whole computer".
PAGE = dict(mode='blocked', use_desync=True, domains=['blocked.test'])


class Case(base.Case):
    def see(self, *names):
        view = self.view()
        return tuple(view[name] for name in names)


class WithoutServerTests(Case):
    def bypass(self, **fields):
        self.ok('start', **{'system_proxy': False, **fields})
        return self.phase('connected')

    def test_it_is_a_choice_for_one_time(self):
        defaults = self.ok('state')['options']
        for fields in (dict(without_server=True, domains=['blocked.test']), PAGE):
            with self.subTest(fields=fields):
                view = self.bypass(**fields)
                self.assertEqual((view['way'], view['mode'], view['domains']), ('without_server', 'blocked', ['blocked.test']))
                self.assertIsNotNone(self.sessions[-1].options.desync_port)
                self.assertEqual(self.ok('state')['options'], defaults)
                self.assertFalse(self.service.private.get('options'))
                self.ok('stop')
                self.phase('stopped')
        self.assertEqual(self.ok('state')['without_server'], dict(domains=['blocked.test']))
        self.assertEqual(self.bypass(without_server=True)['domains'], ['blocked.test'])     # Again, without a search.

    def test_it_needs_a_site(self):
        self.assertEqual(self.act('start', without_server=True)['code'], 'invalid_domain')
        self.assertEqual(self.act('start', without_server=True, domains=['not a site'])['ok'], False)
        self.assertIsNone(self.ok('state')['without_server'])

    def test_a_key_added_later_carries_everything(self):
        self.bypass(**PAGE)
        self.ok('add', text=link('One'))
        until(lambda: self.see('way') == ('key',))
        self.assertEqual(self.see('mode', 'domains', 'phase'), ('all', [], 'connected'))
        options = self.sessions[0].options
        self.assertEqual((options.mode, options.desync_port, [node.name for node in self.sessions[0].nodes]),
                         ('all', None, ['One']))
        self.assertIs(self.view()['system_proxy'], False)       # A key alone does not change the computer.
        self.ok('stop')
        self.phase('stopped')
        self.ok('start', system_proxy=False)                    # The order of the acceptance: disconnect, connect.
        self.assertEqual((self.phase('connected')['mode'], self.view()['way']), ('all', 'key'))

    def test_a_dead_key_does_not_close_the_site_again(self):
        base.Session.alive = set()
        self.bypass(**PAGE)
        self.ok('add', text=link('One'))
        until(lambda: 'auth' in self.codes())
        until(lambda: not self.service.connection._turn.locked())
        self.assertEqual(self.see('phase', 'way', 'code', 'mode'), ('connected', 'without_server', 'auth', 'blocked'))
        self.assertEqual(self.sessions[0].nodes, ())
        reloads = self.sessions[0].log.count('reload')
        self.ok('rename', id=self.ident('One'), name='The same key')
        base.time.sleep(.2)
        self.assertEqual(self.sessions[0].log.count('reload'), reloads, 'the same dead key was tried again')
        base.Session.alive = {'Two'}
        self.ok('add', text=link('Two', 444))
        until(lambda: self.see('way') == ('key',))

    def test_with_keys_it_is_only_an_explicit_wish(self):
        self.ok('add', text=link('One'))
        self.assertEqual(self.bypass(without_server=True, domains=['blocked.test'])['way'], 'without_server')
        self.ok('start', **PAGE, system_proxy=False)            # With a key this is an ordinary saved mode.
        until(lambda: self.see('way') == ('key',))
        self.assertEqual(self.ok('state')['options']['mode'], 'blocked')

    def test_a_terminal_does_not_change_the_computer_by_itself(self):
        self.ok('start', **PAGE, remember=False)
        self.phase('connected')
        self.assertEqual(self.see('system_proxy', 'system_proxy_wanted'), (False, False))


class OwnerOfTheProxyTests(Case):
    def gateway(self):
        found = system_proxy_runtime.Manager(None, self.data / 'system-proxy', system_proxy.MacOS, self.adapter)
        self.addCleanup(found.close)
        return found

    def test_the_gateway_page_learns_who_has_it(self):
        manager = self.gateway()
        self.assertNotIn('holder', manager.status())
        self.connect('One', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        status = manager.status()
        self.assertEqual({key: status[key] for key in ('state', 'code', 'holder', 'available')},
                         dict(state='off', code='session_busy', holder='open_internet', available=False))
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual((manager.status()['code'], manager.status()['available']), ('', True))

    def test_the_open_internet_page_learns_it_too(self):
        manager = self.gateway()
        manager._launch(SimpleNamespace(port=5555, personal=True, probe=lambda port: system_proxy.Gateway(
            'one', '127.0.0.1', port, 1, True, False)))
        until(lambda: manager.status()['state'] == 'active')
        self.connect('One', system_proxy=True)
        until(lambda: 'system_proxy_failed' in self.codes())
        self.assertEqual(self.ok('state')['events'][-1]['reason'], 'session_busy')
        self.assertEqual(self.see('phase', 'system_proxy', 'system_proxy_holder', 'sites'),
                         ('connected', False, 'gateway', 'direct'))
        self.assertEqual(self.adapter.fields, system_proxy.MacOS.target(5555))

    def test_another_process_is_not_a_crash(self):
        manager = self.gateway()
        manager.switch.journal.parent.mkdir(parents=True, exist_ok=True)
        manager.switch.journal.write_text('{}')
        self.assertEqual(manager.status()['state'], 'recovery')
        with manager.switch._guard():
            self.assertEqual((manager.status()['code'], manager.status()['holder']), ('session_busy', 'other'))
        self.assertEqual(manager.status()['state'], 'recovery')


class TruthTests(Case):
    def test_what_happens_to_sites(self):
        self.assertEqual(self.see('sites', 'way'), ('direct', None))
        self.connect('One', system_proxy=True)
        until(lambda: self.view()['system_proxy'])
        self.assertEqual(self.see('sites', 'way', 'system_proxy_wanted'), ('connection', 'key', True))
        # Keep the fake server down even if a pending configuration refresh calls settle() again.
        self.sessions[0].alive = set()
        self.sessions[0].look()
        until(lambda: self.see('system_proxy') == (False,))     # The settings went back: sites open past us.
        self.assertEqual(self.see('phase', 'sites', 'way', 'system_proxy_wanted'), ('reconnecting', 'direct', None, True))

    def test_the_kill_switch_closes_them(self):
        self.connect('One', system_proxy=True, kill_switch=True)
        until(lambda: self.view()['system_proxy'])
        self.sessions[0].phase = 'no_node'
        until(lambda: self.see('phase', 'sites', 'system_proxy') == ('blocked', 'closed', True))

    def test_the_whole_computer_while_the_core_starts_again(self):
        for options, sites in ((dict(), 'closed'), (dict(kill_switch=False), 'direct'), (dict(kill_switch=True), 'closed'),
                               (dict(kill_switch=True, mode='blocked', use_desync=True, domains=['blocked.test']), 'direct')):
            with self.subTest(options=options):
                self.connect('One', device=True, **options)
                self.assertEqual(self.see('sites', 'device'), ('connection', True))
                self.sessions[-1].phase = 'restarting'
                until(lambda: self.see('phase', 'sites') == ('reconnecting', sites))    # The settings may still go back.
                self.sessions[-1].phase = 'no_node'     # The core is there again and refuses everything.
                self.assertEqual(self.see('sites'), ('closed',))
                self.ok('stop')
                self.phase('stopped')
        self.ok('start', device=True, kill_switch=True, mode='blocked', use_desync=True, domains=['blocked.test'])
        self.phase('connected')
        self.ok('start', use_desync=False)              # The helper lives on, but nothing goes through it any more.
        until(lambda: self.sessions[-1].options.desync_port is None)
        self.sessions[-1].phase = 'restarting'
        self.assertEqual(self.see('phase', 'sites'), ('reconnecting', 'closed'))

    def test_a_key_revoked_during_a_connection(self):
        self.connect('One')
        until(self.service.connection.steady)
        self.assertIsNone(self.view()['code'])

        def available(alive):
            # Another tick may settle the fake session again from the set of live nodes.
            base.Session.alive = {'One'} if alive else set()
            self.sessions[0].look()

        available(False)
        until(lambda: self.see('phase', 'code') == ('reconnecting', 'auth'))
        available(True)
        until(lambda: self.see('phase', 'code') == ('connected', None))
        base.Session.answer = 'timeout'
        until(lambda: self.service.connection._why is None)
        available(False)
        until(lambda: self.service.connection._why is not None)
        self.assertEqual(self.see('phase', 'code'), ('reconnecting', None))

    def test_whose_server_it_is(self):
        self.ok('add', text=link('One'))
        self.service.store.save_public([Node('Two', parse_link(link('Two', 445)).options, 'public')])
        base.Session.alive = {'Two'}
        self.ok('start', allow_public=True, system_proxy=False)
        self.phase('connected')
        self.assertEqual((self.view()['way'], self.view()['current']['source']), ('public', 'public'))

    def test_a_tunnel_names_its_key(self):
        node = Node.build(dict(type='socks5', server='127.0.0.1', port=9), 'One')

        async def close():
            pass
        self.service.loop.run(self.service.hold('psiphon', Tool(lambda: dict(port=9), close, node=node)))
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertEqual(self.ok('state')['tools']['psiphon']['id'], node.key[:16])
        self.assertEqual(self.view()['current']['tool'], 'psiphon')


    def test_a_server_that_died_loses_its_green_mark(self):
        # The automatic group moved by itself between two requests.
        dead, fresh = object(), object()
        session, core = mock.Mock(_lock=threading.RLock(), _current='dead', timing=SimpleNamespace(probe=1)), mock.Mock()
        session._node = dict(dead=dead, fresh=fresh).get
        core.controller.current.return_value = 'fresh'
        core.controller.proxy.return_value = dict(alive=False)
        runtime.Session._passed(session, core, 20)
        kept = [row for call in session._remember.call_args_list for row in call.args[0]]
        self.assertEqual([(row.node, row.code) for row in kept], [(fresh, None), (dead, 'timeout')])


class SharingTests(Case):
    def setUp(self):
        super().setUp()
        friend = self.friend = mock.Mock(settings=None, guests={})
        friend.preview.return_value = dict(confirm='inner', warnings=[], sees=[], blocked=[], ports=[
            dict(where=where, protocol=protocol, port=port) for where, port in (('router', 443), ('this_computer', 8443))
            for protocol in ('tcp', 'udp')])

        def add(name, limits=None):
            ident = f'g{len(friend.add_guest.mock_calls)}'
            friend.guests[ident] = dict(name=name, limits=limits or Limits(mb_per_day=5000, days=30))
            return ident
        friend.add_guest.side_effect = add
        friend.revoke.side_effect = friend.guests.pop
        friend.invite.side_effect = lambda ident: dict(
            guest=ident, name=friend.guests[ident]['name'], links=[f'vless://{ident}'], expires=5)
        friend.state.side_effect = lambda: dict(online=0, used=0, phase='running', notes=[], events=[], guests=[
            dict(id=ident, name=row['name'], used_total=0, expires=5, status='active', invite_outdated=False)
            for ident, row in friend.guests.items()])
        self.service._friend = friend

    def test_ports_are_named_by_their_place(self):
        shown = self.ok('sharing.preview', guests=2, title='Друг', names=['Мама'])
        self.assertEqual((shown['router'], shown['computer']), (['443/tcp', '443/udp'], ['8443/tcp', '8443/udp']))
        settings = self.friend.preview.call_args.args[0]
        self.assertEqual((settings.title, settings.guests), ('Друг', ('Мама', 'Guest 2')))
        reply = self.ok('sharing.start', confirm=shown['confirm'])
        self.assertEqual([row['name'] for row in reply['invites']], ['Мама', 'Guest 2'])

    def test_a_revoked_invitation_is_known_and_can_be_replaced(self):
        first = self.ok('sharing.start', confirm=self.ok('sharing.preview')['confirm'])['invites'][0]
        self.assertEqual(self.act('sharing.add_guest')['code'], 'confirm_required')     # One person was agreed.
        self.ok('sharing.revoke', guest=first['id'])
        shown = self.ok('state')['tools']['sharing']
        self.assertEqual((shown['guests'], shown['revoked']), (0, [dict(id=first['id'], name='Guest 1')]))
        fresh = self.ok('sharing.add_guest')
        self.assertNotEqual((fresh['guest'], fresh['name']), (first['id'], 'Guest 1'))
        self.assertTrue(fresh['invite'].startswith('vless://'))
        self.assertNotIn('vless://', json.dumps(self.ok('state')))
        self.ok('sharing.stop')
        self.assertEqual(self.act('sharing.add_guest')['code'], 'not_running')


class SavedTests(Case):
    def test_the_change_link(self):
        self.assertFalse(self.ok('state')['saved']['address_link'])
        self.ok('address.save_link', url='https://192.0.2.1/change?key=secret')
        self.assertTrue(self.ok('state')['saved']['address_link'])
        self.assertNotIn('key=secret', json.dumps(self.ok('state')))
        self.ok('address.forget_link')
        self.assertFalse(self.ok('state')['saved']['address_link'])
        self.assertEqual(self.job('address.change')['code'], 'rotation_link')

    def test_cloud_keys_are_known_without_the_keychain(self):
        kept = {}
        keychain = SimpleNamespace(set_password=lambda name, user, value: kept.update({user: value}),
                                   get_password=lambda name, user: kept.get(user),
                                   delete_password=lambda name, user: kept.pop(user))
        clean = {name: value for name, value in os.environ.items()
                 if name not in {item for names in cloud_ip.ENVIRONMENT.values() for row in names for item in row}}
        with mock.patch.dict(os.environ, clean, clear=True), \
                mock.patch.object(cloud_ip, '_keychain', return_value=keychain) as asked:
            self.assertEqual(self.ok('state')['saved']['cloud'], [])
            self.ok('cloud.save_token', provider='vultr', token='SECRET-0123456789')
            asked.reset_mock()
            state = self.ok('state')
            asked.assert_not_called()
            self.assertEqual(state['saved']['cloud'], ['vultr'])
            self.assertNotIn('SECRET', json.dumps(state))
            kept.clear()                        # Removed in the keychain itself.
            self.assertEqual(self.job('cloud.servers', provider='vultr')['code'], 'token_missing')
            self.assertEqual(self.ok('state')['saved']['cloud'], [])
            self.ok('cloud.save_token', provider='vultr', token='SECRET-0123456789')
            self.ok('cloud.forget_token', provider='vultr')
            self.assertEqual(self.ok('state')['saved']['cloud'], [])

    def test_the_list_of_servers(self):
        fake = clouds.FakeVultr()
        self.service.loop.run(fake.start())

        def connect(provider):
            return cloud_providers.Vultr(clouds.TOKEN, base=fake.base, timeout=5, poll=.002, patience=1.0)
        try:
            with mock.patch.object(cloud_ip, 'connect', connect):
                row, = self.job('cloud.servers', provider='vultr')['result']['servers']
        finally:
            self.service.loop.run(fake.close())
        self.assertEqual((row['id'], row['running'], clouds.OLD in row['addresses']), ('srv', True, True))

    def test_a_program_is_approved_once(self):
        from proxy_workbench.unblock.ways import psiphon
        program, config = self.data / 'psiphon-tunnel-core', self.data / 'config.json'
        program.write_bytes(b'one')
        config.write_text('{}')
        digest = hashlib.sha256(b'one').hexdigest()
        client = mock.Mock(start=mock.AsyncMock(), stop=mock.AsyncMock())
        client.status.return_value = dict(port=9)
        client.to_node.return_value = Node.build(dict(type='socks5', server='127.0.0.1', port=9), 'Psiphon')
        with mock.patch.object(psiphon, 'Client', return_value=client) as made:
            fields = dict(program=f'"{program}"', config=str(config))
            self.assertEqual(self.job('psiphon.start')['code'], 'binary_missing')
            self.assertEqual(self.job('psiphon.start', **fields)['result'], dict(started=False, sha256=digest))
            self.assertTrue(self.job('psiphon.start', **fields, sha256=digest)['result']['started'])
            self.assertEqual(self.ok('state')['saved']['programs']['psiphon'], dict(path=str(program)))
            self.assertTrue(self.job('psiphon.start')['result']['started'])     # Nothing is asked again.
            self.assertEqual(made.call_args.args[:3], (program, digest, config))
            program.write_bytes(b'two')
            self.assertFalse(self.job('psiphon.start')['result']['started'])
        self.ok('programs.forget', program='psiphon')
        self.assertIsNone(self.ok('state')['saved']['programs']['psiphon'])

    def test_a_tunnel_keeps_its_settings_private(self):
        from proxy_workbench.unblock.ways import dns_tunnel
        program = self.data / ('dnstt-client.exe' if os.name == 'nt' else 'dnstt-client')
        program.write_bytes(b'one')
        program.chmod(0o700)
        digest, key = hashlib.sha256(b'one').hexdigest(), 'ab' * 32
        tunnel = mock.Mock(start=mock.AsyncMock(return_value=9), close=mock.AsyncMock())
        tunnel.state.return_value = dict(port=9)
        fields = dict(domain='t.example.org', public_key=key, resolver='https://dns.example.org:8443/private/path',
                      transport='doh')
        with mock.patch.object(dns_tunnel, 'Tunnel', return_value=tunnel) as made:
            self.assertEqual(self.job('tunnel.start', program=str(program))['code'], 'invalid_request')
            self.assertTrue(self.job('tunnel.start', program=str(program), sha256=digest, **fields)['result']['started'])
            row = self.job('tunnel.start')
            self.assertEqual(row['state'], 'done', row)
            self.assertEqual(made.call_args.args[0].public_key, key)
            self.assertNotIn(key, json.dumps(self.ok('state')))
            # The server behind it changes, and back to an ordinary SOCKS server. The page then sends no number.
            self.ok('add', text=link('One'))
            one, = (item['id'] for item in self.ok('state')['nodes'] if item['name'] == 'One')
            self.assertEqual(self.job('tunnel.start', domain='t.example.org', kind='node', id=one)['state'], 'done')
            row = self.job('tunnel.start', domain='t.example.org', kind='socks')
            self.assertEqual(row['state'], 'done', row)
            self.assertIsNone(made.call_args.args[0].upstream)
            # The key belongs to its domain and is not tried on another one.
            self.assertEqual(self.job('tunnel.start', domain='other.example.org')['code'], 'invalid_request')

    def test_resolvers_keep_the_port_and_the_path(self):
        from proxy_workbench.unblock.ways import dns_tunnel
        address = 'https://dns.example.org:8443/family/dns-query'
        rows = [dns_tunnel.Probe(dns_tunnel.Resolver('doh', address), 'timeout')]
        with mock.patch.object(dns_tunnel, 'probe_resolvers', mock.AsyncMock(return_value=rows)):
            row, = self.job('tunnel.resolvers', domain='t.example.org')['result']['resolvers']
        self.assertEqual((row['address'], row['resolver']), (address, 'dns.example.org'))


class ProgramTests(Case):
    def test_installed_programs(self):
        folder, suffix = self.data / 'bin', '.exe' if os.name == 'nt' else ''
        folder.mkdir()
        for name in ('dnstt-client', 'dnstt-server', 'dnstt-client.txt'):
            path = folder / (name + (suffix if not name.endswith('.txt') else ''))
            path.write_bytes(b'x')
            path.chmod(0o600 if name.endswith('.txt') else 0o700)
        with mock.patch.object(service_programs.os, 'get_exec_path', return_value=[str(folder), 'relative', str(folder)]), \
                mock.patch.object(service_programs.Path, 'home', return_value=self.data):
            found = self.job('programs.find', program='tunnel')['result']['found']
        self.assertEqual([path for path in found if path.startswith(str(folder))], [str(folder / f'dnstt-client{suffix}')])
        self.assertEqual(self.job('programs.find', program='sh')['code'], 'invalid_request')

    def dialog(self, code):
        return mock.patch.object(service_programs, '_dialog', return_value=([sys.executable, '-c', code], None))

    def test_the_answer_of_the_dialog(self):
        with self.dialog("import sys; sys.stdout.buffer.write('/tmp/мой файл\\n'.encode())"):
            self.assertEqual(self.job('programs.choose', program='volunteer')['result'], dict(path='/tmp/мой файл'))
        with self.dialog('raise SystemExit(1)'):
            self.assertEqual(self.job('programs.choose', program='volunteer')['code'], 'cancelled')
        with mock.patch.object(service_programs, '_dialog', return_value=(None, None)):
            self.assertEqual(self.job('programs.choose', program='volunteer')['code'], 'file_dialog_unavailable')

    def test_a_cancelled_dialog_is_closed(self):
        with self.dialog('import time; time.sleep(60)'), \
                mock.patch.object(service_programs.subprocess, 'Popen', wraps=service_programs.subprocess.Popen) as made:
            processes, start = [], made.side_effect

            def popen(*args, **options):
                processes.append(real(*args, **options))
                return processes[-1]
            real, made.side_effect = made._mock_wraps, start or popen
            ident = self.ok('programs.choose', program='volunteer')['job']
            until(lambda: processes)
            self.ok('cancel', job=ident)
            until(lambda: processes[0].poll() is not None)

    def test_the_title_is_never_a_part_of_a_script(self):
        title = '"; $(touch /tmp/x) \' `x`'
        with mock.patch.object(service_programs.sys, 'platform', 'darwin'):
            command, _ = service_programs._dialog(title)
            self.assertEqual(command[-1], title)
            self.assertFalse(any(title in part for part in command[:-1]))
        with mock.patch.object(service_programs.sys, 'platform', 'win32'):
            command, environment = service_programs._dialog(title)
            self.assertFalse(any(title in part for part in command))
            self.assertEqual(environment['WORKBENCH_TITLE'], title)


class DiagnosisTests(Case):
    def look(self, system, doh):
        report = networks.Fake(system=DNS(system), doh=DNS(doh)).diagnose()
        with mock.patch.object(diagnose, 'diagnose', mock.AsyncMock(return_value=report)):
            return self.job('diagnose', host=networks.HOST)['result']

    def test_a_name_that_does_not_exist(self):
        found = self.look('not_found', 'nxdomain')
        self.assertEqual((found['code'], found['confidence'], found['advice']), ('dns_not_found', 'high', []))

    def test_one_resolver_alone_proves_nothing(self):
        self.assertNotEqual(self.look('not_found', 'timeout')['code'], 'dns_not_found')
        with mock.patch.object(i18n, 'LANG', 'en'):
            self.assertNotEqual(self.look('timeout', 'nxdomain')['code'], 'dns_not_found')


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveTests(base.LiveTests):
    """The order of the acceptance with the real core: a site without a server, then a key."""
    test_from_a_pasted_key_to_the_second_node = test_no_core_survives_a_killed_owner = None

    def test_a_key_after_the_way_without_a_server(self):
        key, adapter = self.mihomo('Friend')[1], base.Adapter()
        found = service.Service(self.data, extra=self.extra, timing=runtime.Timing(probe=.5, retry=.1, timeout=2),
                                manager=runtime._Manager(None, self.data / 'system-proxy', system_proxy.MacOS, adapter))
        self.addCleanup(found.close)

        def act(action, **fields):
            reply = found.act({'action': action, **fields})
            self.assertTrue(reply['ok'], reply)
            return reply

        def see(*names):
            view = act('state')['session']
            return tuple(view[name] for name in names)
        act('start', **PAGE, system_proxy=True)
        until(lambda: see('phase', 'way', 'sites') == ('connected', 'without_server', 'connection'), 30)
        act('stop')
        until(lambda: see('phase') == ('stopped',), 30)
        self.assertEqual(adapter.fields, {})
        act('add', text=key)
        act('start')
        until(lambda: see('phase', 'way', 'mode', 'sites') == ('connected', 'key', 'all', 'connection'), 30)
        self.assertEqual(self.request(*see('port')), b'the target')     # Only the server knows this name.
        act('stop')
        until(lambda: see('phase') == ('stopped',), 30)
        act('remove', ids=[row['id'] for row in act('state')['nodes']])
        act('start', without_server=True)                               # And back, while the key comes later.
        until(lambda: see('phase', 'way') == ('connected', 'without_server'), 30)
        act('add', text=key)
        until(lambda: see('phase', 'way') == ('connected', 'key'), 30)
        self.assertEqual(self.request(*see('port')), b'the target')


if __name__ == '__main__':
    unittest.main()
