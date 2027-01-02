"""Moving to another computer and leaving this one: `moving`, `service_moving`, `service_undo` and `removal`.

Everything happens in temporary folders with an imitated password store, DNS switch, login item and system proxy.
HOME is a temporary folder too, so no test can reach a setting or a file of this computer.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
from urllib.error import HTTPError
from urllib.request import urlopen

from proxy_workbench.desktop import commands as desktop_commands, link_handler, profile as desktop_profile, removal
from proxy_workbench.unblock.sharing import handoff, moving
from proxy_workbench.unblock.terminal import leave as service_leave
from proxy_workbench.unblock.service import moving as service_moving, undo as service_undo
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.service import test_unblock_service as base


class Case(base.Case):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name).resolve()
        patch = mock.patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                                LOCALAPPDATA=str(self.home / 'Local'), APPDATA=str(self.home / 'Roaming'))
        patch.start()
        self.addCleanup(patch.stop)
        super().setUp()
        self.assertEqual(Path.home().resolve(), self.home)


# One file for another computer ------------------------------------------------

class MovingTests(Case):
    def other(self):
        """A second computer with an empty data folder."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        first, self.data = self.data, Path(folder.name).resolve()
        second = self.make()
        self.addCleanup(second.close)
        self.data = first
        return second

    def made(self):
        """The file as the browser saves it."""
        reply = self.ok('moving.create')
        path = self.home / f'{len(list(self.home.iterdir()))}.pwopen'
        path.write_bytes(base.base64.b64decode(reply['file']['content']))
        return dict(reply, path=str(path))

    def fill(self):
        self.ok('add', text='\n'.join((base.link('One'), base.link('Two', 444), base.link('Three', 445))))
        self.ok('rename', id=self.ident('One'), name='Home server')
        self.ok('enable', ids=[self.ident('Two')], enabled=False)
        ids = [self.ident('Two'), self.ident('Three')]
        store = self.service.store
        subscription = store.add_subscription('https://seller.example/private-token', name='Seller', interval=7200)
        with store._edit() as state:
            state.nodes[next(key for key in state.nodes if key.startswith(ids[1]))].owners[:] = [subscription]
        self.ok('save_options', must_open=['example.org'], direct_domains=['bank.example'], mode='blocked',
                domains=['example.org'], chain=ids)
        return ids

    def test_everything_of_one_person_arrives(self):
        ids = self.fill()
        made = self.made()
        self.assertEqual((made['servers'], made['subscriptions'], made['left']), (3, 1, ['results']))
        raw = Path(made['path']).read_bytes()
        for secret in (base.PASSWORD, 'private-token', 'Home server', 'bank.example'):
            self.assertNotIn(secret.encode(), raw)
        second = self.other()
        shown = second.act(dict(action='handoff.open', path=made['path'], password=made['password']))
        self.assertEqual(shown['moving'], dict(servers=3, subscriptions=1, proxies=0, rented=False))
        self.assertEqual((shown['files'], len(shown['nodes'])), ([], 3))
        self.assertEqual(second.store.nodes(enabled=None), ())
        taken = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True))
        self.assertEqual((taken['ok'], taken['moved']['subscriptions'], taken['moved']['proxies']), (True, 1, 0))
        first, state = self.ok('state'), second.act(dict(action='state'))
        rows = lambda view: sorted((row['id'], row['name'], row['enabled']) for row in view['nodes'])
        self.assertEqual(rows(state), rows(first))
        self.assertEqual({name: state['options'][name] for name in ('must_open', 'direct_domains', 'mode', 'chain')},
                         {name: first['options'][name] for name in ('must_open', 'direct_domains', 'mode', 'chain')})
        self.assertEqual(state['options']['chain'], ids)
        self.assertEqual(second.private.get('names'), self.service.private.get('names'))
        item, = second.store.subscriptions()
        self.assertEqual((item['name'], item['interval'], second.store.secret_url(item['id'])),
                         ('Seller', 7200, 'https://seller.example/private-token'))
        # The same file twice brings nothing new and breaks nothing.
        again = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True))
        self.assertEqual((again['moved']['servers'], again['moved']['subscriptions']), (0, 0))

    def test_somebody_elses_computer_gets_only_servers(self):
        self.fill()
        made, second = self.made(), self.other()
        reply = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True))
        self.assertEqual((reply['added'], 'moved' in reply, reply['saved']), (3, False, []))
        self.assertEqual((second.store.subscriptions(), second.private.get('options', {})), ((), {}))

    def test_an_empty_application_still_moves_its_choices(self):
        self.ok('save_options', must_open=['example.org'])
        made, second = self.made(), self.other()
        reply = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True))
        self.assertTrue(reply['ok'], reply)
        self.assertEqual(second.options()['must_open'], ['example.org'])

    def test_an_older_version_and_the_phone_read_the_servers(self):
        self.fill()
        made = self.made()
        with mock.patch.object(handoff, 'SETTINGS', 'unknown'):
            found = handoff.open_bundle(made['path'], made['password'])
        self.assertEqual((len(found.nodes), found.moving), (3, None))
        self.assertEqual([(item.name, item.verdict.code) for item in found.files], [('workbench-settings.pwb', 'unverified')])
        with self.assertRaisesRegex(UnblockError, 'wrong_password'):
            handoff.open_bundle(made['path'], handoff.new_password())

    def test_a_newer_part_stays_an_unknown_file_and_a_damaged_one_is_refused(self):
        password = handoff.new_password()
        good = dict(store=dict(nodes=[], subscriptions=[]), private={}, files={}, accounts=[])
        self.assertEqual(moving.unpack(moving.pack(good, password), password)['private'], {})
        with mock.patch.object(moving, 'VERSION', 2):
            newer = moving.pack(good, password)
        self.assertIsNone(moving.unpack(newer, password))
        for part in (dict(good, accounts=[1]), dict(good, accounts=[dict(lines=[1])]), dict(good, private=[]), dict(good, store=[])):
            with self.assertRaisesRegex(UnblockError, 'keys_damaged'):
                moving.unpack(moving.pack(part, password), password)

    def test_values_of_the_file_are_checked_like_typed_ones(self):
        part = dict(store=dict(subscriptions=[dict(url='http://plain.example/x', name='', interval=None), dict(url=5), 'x'],
                               nodes=[dict(name='ok', options=dict(type='socks5', server='192.0.2.7', port=1080),
                                           enabled=True, groups=['public', 'own'], subscriptions=[0, 9, 'x']),
                                      dict(name='bad', options=dict(type='nonsense')), 7]),
                    private=dict(options=dict(mode='nonsense', must_open='x', kill_switch=True, unknown=1),
                                 names={'../x': 'a', '0' * 16: 'Good', '1' * 16: 'a\nb'}, promised={'0' * 16: 'DE', '1' * 16: 7},
                                 desync=dict(evil=1), mobile=dict(url='file:///etc/passwd'), bridges=[1],
                                 selected='nobody', server=dict(host='x')),
                    files={'server.json': '{}', '../evil': '{}', 'entry.json': '[]'}, accounts=[], side={'../evil': 'x'})
        done = service_moving.take(self.service, part)
        self.assertEqual((done['servers'], done['subscriptions'], done['kept']), (1, 0, []))
        private = self.service.private
        self.assertEqual((private.get('names'), private.get('promised')), ({'0' * 16: 'Good'}, {'0' * 16: 'DE'}))
        self.assertEqual([private.get(name) for name in ('desync', 'mobile', 'bridges', 'server', 'selected')], [None] * 5)
        self.assertEqual((self.service.options()['mode'], self.service.options()['kill_switch']), ('all', True))
        self.assertEqual([name for name in ('server.json', 'entry.json') if (self.service.folder / name).exists()], [])
        self.assertFalse((self.data / 'evil').exists() or (self.data.parent / 'evil').exists())

    def test_a_rented_server_can_be_managed_from_the_new_computer(self):
        from proxy_workbench.unblock.servers import server, install as server_install
        key = base.base64.b64encode(server_install.ssh_port._PREFIX + bytes(32)).decode()
        plan = server.create_plan('192.0.2.9', cover='www.example.org', hysteria=True)
        saved = dict(host='192.0.2.9', user='root', port=22, identity=str(self.data / 'key'),
                     host_key='ssh-ed25519 ' + key, domain=None)
        server.save_plan(self.service.folder / 'server.json', plan)
        self.service.private.set(server=saved)
        made, second = self.made(), self.other()
        self.assertIn('ssh_key', made['left'])
        reply = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True))
        self.assertEqual((reply['moving']['rented'], reply['moved']['kept']), (True, []))
        self.assertEqual(server.load_plan(second.folder / 'server.json').to_dict(), plan.to_dict())
        self.assertEqual(second.private.get('server')['host'], '192.0.2.9')
        again = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True))
        self.assertEqual(again['moved']['kept'], ['server.json'])

    def test_the_real_my_proxies_arrive_there_with_everything(self):
        """Both desks are the real ones. Only the password store of the system is imitated, in memory."""
        from proxy_workbench.proxies.own import desk as personal
        from proxy_workbench.unblock.service.proxies import _desk
        self.assertLessEqual(service_moving._AT_ONCE, personal.MAX_ROWS)
        store = Passwords()
        with mock.patch.object(service_moving, '_AT_ONCE', 2), mock.patch('proxy_workbench.base.secrets._import_keyring', lambda: SimpleNamespace(get_keyring=lambda: store)):
            for text, about in (('http://user:pass%40word@192.0.2.5:8080\nsocks5://имя:пароль@192.0.2.6:1080',
                                 dict(provider='Seller', note='for work', expires='2099-01-31', limit_mb=500)),
                                ('\n'.join(f'http://u:p@198.51.100.7:{8000 + i}' for i in range(5)), {})):
                with _desk(self.service) as desk:
                    desk.handle('import', dict(about, storage='system', ticket=desk.handle('preview', dict(text=text))['ticket']))
            made, second = self.made(), self.other()
            self.assertEqual((made['proxies'], made['proxies_locked']), (7, False))
            opening = dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True)
            moved = second.act(opening)['moved']
            self.assertEqual((moved['proxies'], moved['proxies_in_list'], moved['servers']), (7, 0, 0))
            with _desk(second) as desk:
                row = {item['proxy']: item for item in desk.listing()['items']}['http://192.0.2.5:8080']
                self.assertEqual({name: row[name] for name in moving.ABOUT},
                                 dict(provider='Seller', note='for work', expires='2099-01-31', limit_mb=500))
                text = desk.handle('export', dict(ids=[row['id']], format='txt', include_credentials=True, confirm=True))
                self.assertEqual(text['content'].strip(), 'http://user:pass%40word@192.0.2.5:8080')
            self.assertEqual(second.act(opening)['moved']['proxies'], 0)
            self.assertEqual(second.store.nodes(enabled=None), ())
            # Leaving finds each of these passwords by its name and looks again.
            self.assertEqual(len(store.entries), 14)
            with mock.patch.object(service_undo, '_keychain', lambda: store):
                self.assertEqual(service_undo.forget_passwords(self.service), (7, 0))
            self.assertEqual(len(store.entries), 7)

    def test_a_store_that_fails_loses_no_proxy(self):
        class Desk:
            def listing(self):
                return dict(items=[], system_available=True)

            def handle(self, action, body):
                raise OSError
        self.service.application = SimpleNamespace(personal=Desk())
        with self.assertLogs('proxy_workbench.unblock', 'WARNING'):
            done = service_moving._take_accounts(self.service, [dict(lines=['http://user:word@192.0.2.5:8080'], about='x')])
        self.assertEqual(done, dict(proxies=0, proxies_in_list=1))

    def test_my_proxies_go_along_with_their_logins(self):
        lines, desks = ['http://user:pass%40word@192.0.2.5:8080', 'socks5://192.0.2.6:1080'], {}

        class Desk:
            def __init__(self, items, system=True):
                self.items, self.system, self.text = items, system, None

            def listing(self):
                return dict(items=self.items, system_available=self.system)

            def handle(self, action, body):
                if action == 'export':
                    return dict(content='\n'.join(lines) + '\n')
                if action == 'preview':
                    self.text = body['text']
                    return dict(ticket='t')
                assert action == 'import'
                return dict(added=len(self.text.splitlines()), storage=body['storage'])
        old = Desk([dict(id='a', status='passed'), dict(id='b', status='unchecked'), dict(id='c', status='expired')])
        self.service.application = SimpleNamespace(personal=old)
        (self.data / 'personal.sqlite3').write_bytes(b'')
        self.assertEqual(self.ok('moving.look')['proxies'], 2)
        made = self.made()
        self.assertEqual((made['proxies'], made['proxies_locked']), (2, False))
        for system, wanted in ((True, (2, 0)), (False, (0, 2))):
            second = self.other()
            desks[system] = Desk([], system)
            second.application = SimpleNamespace(personal=desks[system])
            reply = second.act(dict(action='handoff.open', path=made['path'], password=made['password'], keep=True, mine=True))
            self.assertEqual((reply['moved']['proxies'], reply['moved']['proxies_in_list']), wanted)
        self.assertEqual(desks[True].text, '\n'.join(lines))
        nodes = {node.server: node.options.get('password') for node in second.store.nodes(enabled=None)}
        self.assertEqual(nodes, {'192.0.2.5': 'pass@word', '192.0.2.6': None})

    def test_a_locked_list_is_named_and_does_not_stop_the_rest(self):
        self.fill()
        (self.data / 'personal.sqlite3').write_bytes(b'')
        with mock.patch.object(service_moving, '_accounts', side_effect=UnblockError('vault_locked')):
            self.assertTrue(self.ok('moving.look')['proxies_locked'])
            made = self.made()
        self.assertEqual((made['proxies_locked'], made['servers']), (True, 3))

    def test_settings_of_the_proxy_part_only_fill_an_empty_place(self):
        (self.data / 'denylist.txt').write_text('192.0.2.1\n')
        made, second, third = self.made(), self.other(), self.other()
        third.data.joinpath('denylist.txt').write_text('mine\n')
        for found in (second, third):
            self.assertTrue(found.act(dict(action='handoff.open', path=made['path'], password=made['password'],
                                           keep=True, mine=True))['ok'])
        self.assertEqual((second.data / 'denylist.txt').read_text(), '192.0.2.1\n')
        self.assertEqual((third.data / 'denylist.txt').read_text(), 'mine\n')

    def test_protections_keep_whole_computer_enabled_when_moving_from_browser_only(self):
        self.ok('save_options', device=False)
        made = self.made()
        for setup in (dict(device=True, hide_address=True), dict(device=True)):
            with self.subTest(setup=setup):
                second = self.other()
                second.save_options(setup)
                reply = second.act(dict(action='handoff.open', path=made['path'], password=made['password'],
                                              keep=True, mine=True))
                self.assertTrue(reply['ok'], reply)
                self.assertTrue(second.options()['device'])



# Four steps back --------------------------------------------------------------

class Dns:
    """The switch of the DNS settings: `profile` waits for the person as macOS does."""

    def __init__(self, state='on', profile=False):
        self.found, self.profile, self.log = state, profile, []

    def status(self):
        return dict(state=self.found, removing=self.found == 'waiting_for_user')

    def restore(self, *, confirmed=False):
        self.log.append(confirmed)
        self.found = 'waiting_for_user' if self.profile else 'off'
        return dict(state=self.found, kept=[])


class Passwords(dict):
    """The password store of a system, as the application asks it."""
    __module__, priority = 'keyring.backends.macOS', 1
    entries = property(lambda self: self)

    def get_password(self, service, account):
        return self.get((service, account))

    def set_password(self, service, account, secret):
        self[service, account] = secret

    def delete_password(self, service, account):
        del self[service, account]


class Keychain:
    def __init__(self, entries, stubborn=()):
        self.entries, self.stubborn = dict(entries), stubborn

    def get_password(self, service, account):
        return self.entries.get((service, account))

    def delete_password(self, service, account):
        if (service, account) in self.stubborn:
            raise OSError
        del self.entries[service, account]


class UndoCase(Case):
    def setUp(self):
        super().setUp()
        self.dns = Dns('off')
        self.service.dns_switch = lambda: self.dns
        self.login = SimpleNamespace(enabled=False, refused=False, supported=True, path=None)

        def off(layout):
            self.login.enabled = False
        for name, value in (('_login', lambda layout: self.login), ('_login_off', off), ('_keychain', lambda: None),
                            ('_dns_of_administrator', lambda: False)):
            patch = mock.patch.object(service_undo, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def steps(self):
        return {step: (row['state'], row['code']) for step in service_undo.STEPS for row in [self.ok('undo.step', step=step)]}


class StepTests(UndoCase):
    def test_all_steps_are_confirmed_after_a_real_connection(self):
        self.connect(system_proxy=True, allow_public=True)
        base.until(lambda: self.adapter.fields)
        self.dns.found, self.login.enabled = 'on', True
        look = {row['step']: row['state'] for row in self.ok('undo.look')['steps']}
        self.assertEqual(look, dict(connection='on', sharing='off', dns='on', login='on'))
        self.assertEqual(self.steps(), dict.fromkeys(service_undo.STEPS, ('done', None)))
        self.assertFalse(self.adapter.fields.get('enabled'))
        self.assertEqual((self.view()['phase'], self.service.private.get('resume')), ('stopped', None))
        self.assertEqual({row['state'] for row in self.ok('undo.look')['steps']}, {'off'})

    def test_no_tick_without_a_second_look(self):
        self.login.enabled = True
        with mock.patch.object(service_undo, '_login_off', lambda layout: None):       # It says yes and does nothing.
            self.assertEqual(self.steps()['login'], ('failed', 'restore_failed'))
        with mock.patch.object(service_undo, '_login_off', side_effect=PermissionError), \
                self.assertLogs('proxy_workbench.unblock', 'WARNING'):
            self.assertEqual(self.steps()['login'], ('failed', 'unavailable'))
        self.assertEqual(self.steps()['login'], ('done', None))

    def test_a_dns_profile_waits_for_the_person(self):
        self.dns = Dns('on', profile=True)
        self.assertEqual(self.steps()['dns'], ('waiting', 'profile'))
        self.dns.found = 'off'                  # Removed in the settings of the system.
        self.assertEqual(self.steps()['dns'], ('done', None))
        self.dns = SimpleNamespace(status=lambda: dict(state='on'), restore=mock.Mock(side_effect=UnblockError('denied')))
        self.assertEqual(self.steps()['dns'], ('failed', 'denied'))

    def test_a_change_with_sudo_is_not_a_tick(self):
        with mock.patch.object(service_undo, '_dns_of_administrator', lambda: True):
            self.assertEqual(self.steps()['dns'], ('failed', 'administrator_required'))

    def test_a_port_that_the_router_keeps_is_not_a_tick(self):
        self.service.marks.set(sharing=True)
        friend = SimpleNamespace(ports=SimpleNamespace(recover=mock.Mock(side_effect=UnblockError('no_router'))))
        self.service._friend = friend
        self.assertEqual(self.steps()['sharing'], ('failed', 'port_map_failed'))
        friend.ports.recover = lambda: 1
        self.assertEqual(self.steps()['sharing'], ('done', None))

    def test_a_gateway_open_to_the_network_is_access_too(self):
        gateway, asked = SimpleNamespace(lan=True), []

        def toggle(body):
            asked.append(body)
            gateway.lan = body['enabled']
        self.service.application = SimpleNamespace(gateway=gateway, toggle_gateway_lan=toggle)
        self.assertEqual({row['step']: row['state'] for row in self.ok('undo.look')['steps']}['sharing'], 'on')
        self.assertEqual((self.steps()['sharing'], asked), (('done', None), [dict(enabled=False)]))

    @unittest.skipUnless(os.name == 'posix', 'the settings of developer tools are written on Mac and Linux only')
    def test_the_settings_of_git_and_npm_go_back(self):
        from proxy_workbench.integrations.dev import user_profile as dev_user_profile
        self.assertEqual([row['step'] for row in self.ok('undo.look')['steps']], list(service_undo.STEPS))
        config = self.home / '.gitconfig'
        for changed in (False, True):
            config.write_text('[user]\n\tname = Me\n')
            plan = dev_user_profile.manage('plan', tools=['git', 'npm'], port=8899)
            dev_user_profile.manage('apply', tools=['git', 'npm'], port=8899, confirm=True, revision=plan['revision'])
            self.assertIn('8899', config.read_text())
            self.assertEqual(self.ok('undo.look')['steps'][-1], dict(step='developer', state='on', code='developer'))
            if changed:
                config.write_text(config.read_text() + '[core]\n\teditor = vi\n')
                with self.assertLogs('proxy_workbench.unblock', 'WARNING'):
                    row = self.ok('undo.step', step='developer')
                self.assertEqual((row['state'], row['code']), ('failed', 'developer'))
                self.assertIn('editor = vi', config.read_text())
            else:
                self.assertEqual(self.ok('undo.step', step='developer')['state'], 'done')
                self.assertEqual(config.read_text(), '[user]\n\tname = Me\n')
                self.assertEqual(sorted(path.name for path in self.home.iterdir() if path.is_file()), ['.gitconfig'])

    def test_a_volunteer_bridge_does_not_come_back(self):
        saved = dict(enabled=True)
        bridge = SimpleNamespace(state=lambda: dict(saved), disable=lambda: saved.update(enabled=False))
        self.service.folder.mkdir(exist_ok=True)
        (self.service.folder / 'volunteer.json').write_text('{}')
        with mock.patch.object(type(self.service), 'volunteer', lambda found: bridge):
            self.assertEqual(self.steps()['sharing'], ('done', None))
        self.assertFalse(saved['enabled'])

    @unittest.skipIf(os.name == 'nt', 'a login item of Linux with its paths')
    def test_the_login_item_of_another_copy_is_named(self):
        path = self.home / 'proxy-workbench.desktop'
        path.write_text('x')
        self.login = SimpleNamespace(enabled=False, refused=False, supported=False, path=path)
        self.assertEqual(self.steps()['login'], ('failed', 'login_other'))
        there = self.home / 'Workbench 2%.AppImage'
        there.write_text('x')
        path.write_text(f'[Desktop Entry]\nExec="{str(there).replace("%", "%%")}" "--background"\n')
        self.assertEqual(self.steps()['login'], ('failed', 'login_other'))
        there.unlink()                          # Nobody else can take it out any more.
        self.assertEqual((self.steps()['login'], path.exists()), (('done', None), False))
        path.write_text('[Desktop Entry]\nExec="/gone/\\\\$x" "--background"\n')
        self.assertFalse(service_undo._orphan(path))        # A path that could be read wrongly is not judged.

    def test_a_login_item_that_starts_nothing_is_taken_out_too(self):
        """macOS blocked it, or its copy of the application is gone. Without a second look at the file it would stay."""
        path = self.home / 'com.proxy-workbench.desktop.plist'
        path.write_text('x')
        self.login = SimpleNamespace(enabled=False, refused=False, supported=True, path=path)
        self.assertEqual({row['step']: row['state'] for row in self.ok('undo.look')['steps']}['login'], 'on')
        self.assertTrue(path.exists())
        with mock.patch.object(service_undo, '_login_off', lambda layout: path.unlink()):
            self.assertEqual(self.steps()['login'], ('done', None))
        self.assertFalse(path.exists())

    def test_links_of_servers_do_not_lead_to_a_program_that_goes(self):
        layout = service_undo._layout(self.service)
        for name, value in (('_platform', lambda: 'linux'), ('_linux_told', lambda folder: None)):
            self.enterContext(mock.patch.object(link_handler, name, value))
        self.enterContext(mock.patch.dict(os.environ, XDG_DATA_HOME=str(self.home / 'share'), XDG_CONFIG_HOME=str(self.home / 'config')))
        link_handler.turn(layout, True)
        self.assertEqual(len(link_handler.written(layout)), 2)
        self.assertEqual({row['step']: row['state'] for row in self.ok('undo.look')['steps']}['login'], 'on')
        self.assertEqual(self.steps()['login'], ('done', None))
        self.assertEqual(link_handler.written(layout), [])
        # What an installed copy has written is not the business of a portable one.
        link_handler.turn(layout, True)
        with mock.patch.object(service_undo, '_layout', lambda service: replace(layout, mode='portable')):
            self.assertEqual(self.steps()['login'], ('done', None))
        self.assertEqual(len(link_handler.written(layout)), 2)

    def test_a_dangling_login_symlink_is_not_treated_as_ours(self):
        path = self.home / 'proxy-workbench.desktop'
        path.symlink_to(self.home / 'missing')
        self.login = SimpleNamespace(enabled=False, refused=False, supported=True, path=path)
        self.assertEqual({row['step']: row['state'] for row in self.ok('undo.look')['steps']}['login'], 'off')
        with mock.patch.object(service_undo, '_login_off') as off:
            self.assertEqual(self.steps()['login'], ('done', None))
        off.assert_not_called()
        self.assertTrue(path.is_symlink())

    @unittest.skipIf(os.name == 'nt', 'paths of Linux')
    def test_an_appimage_starts_by_its_own_file(self):
        """Its program lies in a folder that is another one after every start."""
        from proxy_workbench.desktop import host as desktop, autostart as desktop_autostart
        with mock.patch.object(desktop, 'frozen', lambda: True), mock.patch.dict(os.environ, APPIMAGE='/home/me/Workbench.AppImage'):
            command = desktop_autostart.autostart_command(platform='linux', layout=removal.layout_of(self.data))
            self.assertEqual(command[0], '/home/me/Workbench.AppImage')
            self.assertNotEqual(desktop_autostart.autostart_command(platform='darwin')[0], '/home/me/Workbench.AppImage')

    def test_the_real_login_item_of_a_mac_goes(self):
        """The real functions on a file in the temporary home folder."""
        from proxy_workbench.desktop import autostart as desktop_autostart
        layout = removal.layout_of(self.data)
        layout.logs.mkdir(parents=True, exist_ok=True)
        with mock.patch('proxy_workbench.desktop.host.sys', SimpleNamespace(**{**vars(base.sys), 'platform': 'darwin'})):
            found = desktop_autostart.enable_autostart(layout)
            self.assertTrue(found.enabled and self.home in found.path.parents)
            desktop_autostart.disable_autostart(layout)
            self.assertFalse(desktop_autostart.autostart_status(layout).enabled)
        self.assertFalse(found.path.exists())

    def test_unknown_steps_are_refused(self):
        self.assertEqual(self.act('undo.step', step='format')['code'], 'invalid_request')


# The data ---------------------------------------------------------------------

def layout(root, mode='per-user', name='proxy-workbench'):
    data = root / name
    return desktop_profile.Layout(data, data / 'cache', data / 'logs', mode, data, '')


class PlaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()

    def fill(self, folder, *names):
        for name in names:
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('x')

    def test_folders_of_every_system_go_and_nothing_else(self):
        for platform, environ in (('darwin', {}), ('linux', {}),
                                  ('win32', dict(LOCALAPPDATA=str(self.home / 'Local'), APPDATA=str(self.home / 'Roaming')))):
            data, cache, logs = desktop_profile._per_user_bases(environ, self.home, platform)
            found = desktop_profile.Layout(data, cache, logs, 'per-user', data, '')
            self.fill(data, 'unblock/nodes.json', 'anything of ours.txt')
            self.fill(cache, 'x')
            self.fill(logs, 'app.log')
            self.fill(self.home, '.proxy-workbench/system-dns/a', '.proxy-workbench/system-proxy/b', 'Documents/letter.txt')
            self.fill(data.parent, 'other-program/file')
            places = removal.places(found, home=self.home, environ=environ, platform=platform)
            self.assertEqual(removal.wipe(places), [])
            for path in (data, cache, logs, self.home / '.proxy-workbench'):
                self.assertFalse(path.exists(), path)
            self.assertTrue((self.home / 'Documents/letter.txt').exists() and (data.parent / 'other-program/file').exists())

    def test_what_macos_keeps_about_the_window_and_the_icon_goes_too(self):
        library = self.home / 'Library'
        ours = ('Preferences/org.proxyworkbench.app.plist', 'Preferences/proxy-workbench-tray.plist',
                'Saved Application State/org.proxyworkbench.app.savedState/data')
        self.fill(library, *ours, 'Preferences/org.example.other.plist')
        self.assertEqual(removal.wipe(removal.places(layout(self.home), home=self.home, environ={}, platform='darwin')), [])
        self.assertEqual([path.name for path in library.rglob('*') if path.is_file()], ['org.example.other.plist'])

    def test_a_folder_of_the_persons_choice_keeps_his_files(self):
        found = layout(self.home, 'environment', 'Documents')
        ours = ('unblock/nodes.json', 'proxies.sqlite3-wal', 'gui-settings.json', 'desktop-preferences.json', 'personal.pwv',
                'vpn-core/mihomo', 'vpn-peers/peers.json', 'logs/x', 'cache/y')
        self.fill(found.data, *ours, 'thesis.docx', 'photos/1.jpg', 'personality.txt', 'guide.pdf')
        places = removal.places(found, home=self.home, environ={}, platform='linux')
        shown = removal.plan(places)
        self.assertEqual(sorted(Path(path).name for path in shown['strange']), ['guide.pdf', 'personality.txt', 'photos', 'thesis.docx'])
        self.assertEqual(removal.wipe(places), [])
        self.assertEqual(sorted(path.name for path in found.data.iterdir()), ['guide.pdf', 'personality.txt', 'photos', 'thesis.docx'])

    def test_what_checks_and_updates_leave_in_the_data_folder_goes_too(self):
        from proxy_workbench.delivery import handover, rollout
        found = layout(self.home, 'environment', 'Documents')
        ours = ('run-inputs/7.txt', 'offline-pack/history.json', 'page-check.lock', rollout.LOCAL, rollout._RESTRICTED,
                handover.TICKET_NAME)
        self.fill(found.data, *ours, 'letter.txt')
        places = removal.places(found, home=self.home, environ={}, platform='linux')
        self.assertEqual([Path(path).name for path in removal.plan(places)['strange']], ['letter.txt'])
        self.assertEqual(removal.wipe(places), [])
        self.assertEqual([path.name for path in found.data.iterdir()], ['letter.txt'])

    def test_a_folder_named_backups_keeps_what_is_not_ours(self):
        found = layout(self.home, 'environment', 'Documents')
        self.fill(found.data, 'backups/proxies.sqlite3.v18.x.bak', 'backups/family.zip', 'vpn-grants/x', 'self-update.json')
        places = removal.places(found, home=self.home, environ={}, platform='linux')
        self.assertEqual([Path(path).name for path in removal.plan(places)['strange']], ['backups'])
        self.assertEqual(removal.wipe(places), [])
        self.assertEqual([path.relative_to(found.data).as_posix() for path in sorted(found.data.rglob('*'))], ['backups', 'backups/family.zip'])

    def test_a_disk_a_home_folder_and_a_link_are_never_deleted(self):
        for path in (Path('/'), self.home, self.home.parent):
            whole = desktop_profile.Layout(path, path, path, 'portable', path, '')
            places = removal.places(whole, home=self.home, environ={}, platform='linux')
            self.assertFalse({place.path for place in places} & {path}, path)
        if os.name == 'posix':
            self.fill(self.home / 'real', 'keep')
            (self.home / 'link').symlink_to(self.home / 'real')
            self.assertEqual(removal.Place(self.home / 'link', True).items(), [])
            self.fill(self.home / 'own', 'x')
            (self.home / 'own' / 'inside').symlink_to(self.home / 'real')
            self.assertEqual(removal.wipe([removal.Place(self.home / 'own', True)]), [])
            self.assertTrue((self.home / 'real/keep').exists())

    def test_a_record_that_is_still_needed_stays(self):
        self.fill(self.home, '.proxy-workbench/system-dns/a', '.proxy-workbench/system-proxy/b')
        removal.wipe(removal.places(layout(self.home), home=self.home, environ={}, platform='linux', waiting=('dns',)))
        self.assertTrue((self.home / '.proxy-workbench/system-dns/a').exists())
        self.assertFalse((self.home / '.proxy-workbench/system-proxy').exists())

    @unittest.skipIf(os.name == 'nt', 'Windows has no such file there')
    def test_the_socket_that_a_crash_has_left_goes_too(self):
        """On a real Ubuntu it stayed after a power cut: it is neither a file nor a folder."""
        import socket
        import tempfile
        with tempfile.TemporaryDirectory(dir='/tmp') as short:          # Its address may have about a hundred characters.
            folder = Path(short) / 'proxy-workbench'
            folder.mkdir()
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as link:
                link.bind(str(folder / 'desktop-control.sock'))
            self.assertEqual(removal.wipe([removal.Place(folder, False)]), [])
            self.assertFalse(folder.exists())

    def test_what_cannot_be_deleted_is_told(self):
        self.fill(self.home / 'proxy-workbench', 'a')
        with mock.patch.object(removal, 'remove_tree'), mock.patch.object(removal.time, 'sleep'):
            left = removal.wipe([removal.Place(self.home / 'proxy-workbench', True)])
        self.assertEqual(left, [str(self.home / 'proxy-workbench')])

    def test_a_folder_in_use_stays_whole(self):
        found = layout(self.home)
        self.fill(found.data, 'unblock/service.lock', 'unblock/nodes.json')
        from proxy_workbench.base.maintenance import exclusive_lock
        with exclusive_lock(found.data / 'unblock/service.lock'), mock.patch.object(
                removal.time, 'monotonic', side_effect=iter(range(0, 1000, 15))), mock.patch.object(removal.time, 'sleep'):
            done = removal.Farewell(found).erase(home=self.home)
        self.assertEqual((done['done'], done['code']), (False, 'session_busy'))
        self.assertTrue((found.data / 'unblock/nodes.json').exists())

    def test_data_stays_while_the_helper_of_this_account_is_still_there(self):
        from proxy_workbench.unblock.connection import elevated_helper
        found = layout(self.home)
        self.fill(found.data, 'unblock/nodes.json')
        for state in ('ready', 'broken'):
            with mock.patch.object(elevated_helper, 'state', lambda s=state: dict(state=s, works=s == 'ready')):
                done = removal.Farewell(found).erase(home=self.home)
            self.assertEqual((done['done'], done['code']), (False, 'helper_left'), state)
            self.assertTrue((found.data / 'unblock/nodes.json').exists())

    def test_the_page_gets_one_answer_after_the_end(self):
        found = layout(self.home)
        self.fill(found.data, 'unblock/nodes.json')
        with closing(base.socket.socket()) as probe:
            probe.bind(('127.0.0.1', 0))
            address = probe.getsockname()
        farewell = removal.Farewell(found, address=address)
        environ = mock.patch.dict(os.environ, HOME=str(self.home))
        environ.start()
        self.addCleanup(environ.stop)
        work = threading.Thread(target=farewell.finish, kwargs=dict(home=self.home, wait=20))
        work.start()
        url = f'http://127.0.0.1:{address[1]}/removed/'

        def ask(nonce):
            try:
                with urlopen(url + nonce, timeout=5) as reply:
                    return json.loads(reply.read())
            except HTTPError as exc:
                exc.close()
                return exc.code
            except OSError:
                return None
        self.assertEqual(base.until(lambda: ask('wrong')), 404)
        done = ask(farewell.nonce)
        self.assertEqual((done['done'], done['left']), (True, []))
        work.join(10)
        self.assertFalse(work.is_alive() or found.data.exists())
        self.assertIsNone(ask(farewell.nonce))


class EraseTests(UndoCase):
    def host(self):
        quits = []
        found = SimpleNamespace(layout=desktop_profile.Layout(self.data, self.data / 'cache', self.data / 'logs', 'environment', self.data, ''),
                                server=SimpleNamespace(server_address=('127.0.0.1', 5)), farewell=None,
                                quit=lambda reason: quits.append(reason))
        self.service.application = SimpleNamespace(_unblock=SimpleNamespace(host=found))
        return found, quits

    def test_passwords_go_first_and_the_folders_after_the_end(self):
        with closing(sqlite3.connect(self.data / 'personal.sqlite3')) as conn, conn:
            conn.execute('CREATE TABLE accesses(secret_ref TEXT)')
            conn.executemany('INSERT INTO accesses VALUES(?)', [('sec_a',), ('sec_b',), (None,)])
        self.ok('state')
        self.service.private.set(cloud_keys={'vultr': True})
        mine = {('proxy-workbench.personal', 'access:sec_a'): 'x', ('proxy-workbench.personal', 'access:sec_b'): 'x',
                ('proxy-workbench.cloud', 'vultr'): 'x'}
        keychain = Keychain({**mine, ('other program', 'me'): 'x'}, stubborn=[('proxy-workbench.personal', 'access:sec_b')])
        host, quits = self.host()
        self.assertEqual(self.act('undo.erase')['code'], 'confirm_required')
        self.assertEqual(self.ok('undo.look')['passwords'], 3)
        with mock.patch.object(service_undo, '_keychain', lambda: keychain), mock.patch.object(service_undo, '_QUIT_AFTER', 0):
            reply = self.ok('undo.erase', agree=True)
            base.until(lambda: quits)
        self.assertEqual((reply['passwords'], reply['passwords_left'], reply['undone'], quits), (2, 1, [], ['erase']))
        self.assertEqual(set(keychain.entries), {('proxy-workbench.personal', 'access:sec_b'), ('other program', 'me')})
        self.assertEqual(reply['receipt'], f'/removed/{host.farewell.nonce}')
        self.assertTrue((self.data / 'unblock').exists())
        self.service.close()
        (self.data / 'mine.txt').write_text('x')
        host.farewell.address = None
        done = host.farewell.finish(home=self.home)
        self.assertEqual((done['done'], [Path(path).name for path in done['strange']]), (True, ['mine.txt']))
        self.assertEqual([path.name for path in self.data.iterdir()], ['mine.txt'])

    def test_nothing_is_deleted_while_the_system_still_points_at_us(self):
        host, quits = self.host()
        self.ok('add', text=base.link('One'))
        self.service.marks.set(system_proxy=41234)
        with mock.patch.object(self.service, 'give_back', mock.AsyncMock(side_effect=UnblockError('system_proxy_failed'))):
            self.assertEqual(self.act('undo.erase', agree=True)['code'], 'recovery_pending')
        self.assertEqual((host.farewell, quits), (None, []))

    def test_a_terminal_is_not_the_desktop(self):
        self.assertEqual(self.act('undo.erase', agree=True)['code'], 'not_allowed')

    def test_the_desktop_deletes_only_after_a_normal_end(self):
        """`main` asks the host for the wish after it has let go of everything."""
        source = Path(desktop_commands.__file__).read_text('utf-8')
        # The last release stands in `finally`, so nothing on the way to the deletion can pass it by.
        self.assertLess(source.rindex('    finally:\n        host.release()'), source.index('host.farewell.finish()'))
        self.assertEqual(source.count('farewell.finish()'), 1)


@unittest.skipUnless(os.name == 'posix', 'a home folder of its own')
class WholeTests(unittest.TestCase):
    """The real application with an empty home folder: it deletes its data after its end and proves it to the page."""

    def test_from_the_first_step_to_the_last_answer(self):
        import http.client
        import subprocess
        import sys
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = home / 'chosen'
        data.mkdir()
        (data / 'letter.txt').write_text('mine')
        environ = {name: value for name, value in os.environ.items() if not name.startswith(('PROXY_WORKBENCH', 'XDG_'))}
        environ.update(HOME=str(home), PYTHONDONTWRITEBYTECODE='1', PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
        app = subprocess.Popen([sys.executable, '-m', 'proxy_workbench.desktop', '--no-tray', '--no-browser', '--no-api', '--no-gateway',
                                '--data', str(data)], env=environ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               cwd=Path(__file__).parents[2])
        self.addCleanup(app.wait, 30)
        self.addCleanup(app.terminate)
        address = data / 'gui-address.json'
        base.until(lambda: address.exists() or app.poll() is not None, 90)
        port = json.loads(address.read_text())['port']
        origin = f'http://127.0.0.1:{port}'
        headers = {'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty',
                   'X-Workbench-Request': 'gui', 'Origin': origin, 'Content-Type': 'application/json'}

        def call(method, path, body=None):
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=30)) as line:
                line.request(method, path, None if body is None else json.dumps(body).encode(), headers)
                reply = line.getresponse()
                return reply.status, json.loads(reply.read() or b'{}')
        headers['X-Workbench-Session'] = call('POST', '/api/session', {})[1]['session']

        def act(action, **fields):
            status, reply = call('POST', '/api/unblock', dict(action=action, **fields))
            self.assertTrue(reply['ok'], reply)
            return reply
        act('add', text=base.link('One'))
        self.assertEqual(act('moving.create')['servers'], 1)
        for step in service_undo.STEPS:
            self.assertEqual(act('undo.step', step=step)['state'], 'done')
        self.assertTrue((data / 'unblock' / 'nodes.json').exists())
        receipt = act('undo.erase', agree=True)['receipt']

        def answer():
            try:
                status, reply = call('GET', receipt)
                return reply if status == 200 else None
            except (OSError, http.client.HTTPException, ValueError):
                return None
        done = base.until(answer, 90)
        self.assertEqual((done['done'], done['left'], [Path(path).name for path in done['strange']]), (True, [], ['letter.txt']))
        self.assertEqual(app.wait(30), 0)
        self.assertEqual([path.name for path in data.iterdir()], ['letter.txt'])
        self.assertFalse((home / '.proxy-workbench').exists())


class CommandTests(UndoCase):
    def run_undo(self, *argv, command='undo'):
        import io
        from contextlib import redirect_stdout
        from proxy_workbench.unblock.terminal import cli
        out, make = io.StringIO(), self.make
        self.service.close()

        def client(data, control=False):
            found = make()
            found.dns_switch = lambda: self.dns
            self.addCleanup(found.close)
            return found
        with mock.patch('proxy_workbench.unblock.terminal.shared.Service', client), redirect_stdout(out), \
                mock.patch.object(service_leave, '_quit') as quit_app:
            code = cli.main([command, '--data', str(self.data), '--json', *argv])
        return code, json.loads(out.getvalue()), quit_app

    def test_the_file_for_another_computer_from_a_terminal(self):
        self.ok('add', text=base.link('One'))
        target = self.home / 'mine.pwopen'
        code, reply, _ = self.run_undo(f'--output={target}', command='move')
        self.assertEqual((code, reply['path'], reply['servers'], 'file' in reply), (0, str(target), 1, False))
        self.assertEqual(handoff.open_bundle(target, reply['password']).moving['store']['nodes'][0]['name'], 'One')

    def test_the_uninstaller_leaves_the_data_without_a_wish(self):
        self.ok('add', text=base.link('One'))
        self.login.enabled = True
        code, reply, quit_app = self.run_undo('--yes')
        self.assertEqual((code, [row['state'] for row in reply['steps']], reply['data']), (0, ['done'] * 4, None))
        self.assertTrue((self.data / 'unblock' / 'nodes.json').exists())
        self.assertFalse(self.login.enabled or quit_app.called)

    def test_everything_goes_with_the_wish(self):
        self.ok('add', text=base.link('One'))
        (self.data / 'mine.txt').write_text('x')
        code, reply, quit_app = self.run_undo('--everything', '--yes')
        self.assertEqual((code, reply['data']['done'], quit_app.called), (0, True, True))
        self.assertEqual([path.name for path in self.data.iterdir() if path.name != 'system-proxy'], ['mine.txt'])

    def test_without_a_data_folder_none_appears(self):
        self.service.close()
        empty = self.data / 'none'
        self.data = empty
        code, reply, _ = self.run_undo('--everything', '--yes')
        self.assertEqual((code, [row['step'] for row in reply['steps']], empty.exists()), (0, ['dns', 'login'], False))


if __name__ == '__main__':
    unittest.main()
