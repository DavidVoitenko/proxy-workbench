"""Programs without the VPN and the list of ads: what is saved, when it counts and how it reaches a connection."""
import os
from pathlib import Path
import socket
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.service import rules as service_rules
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.service.test_unblock_service import Case, Session, link, until


LIST = b"""! Title: a list
||ads.example^
||tracker.example^
||chatgpt.com^
||news.example^
0.0.0.0 one.example
"""


class ProgramTests(Case):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(service_rules, 'told_apart', lambda: True))
        self.program = self.data.resolve() / 'bank'
        self.program.write_bytes(b'\x7fELF' + bytes(12))
        self.path = str(self.program)

    def given(self):
        return self.sessions[-1].options.direct_apps

    def rules(self):
        return self.ok('state')['saved']['rules']

    def test_a_program_is_saved_and_reaches_a_running_connection_without_a_new_search(self):
        self.connect('One', 'Two')
        self.assertEqual(self.given(), ())
        self.ok('save_options', direct_apps=[self.path, ' ' + self.path])
        until(lambda: self.given() == (self.path,))
        self.assertEqual((len(self.sessions), self.view()['phase']), (1, 'connected'))
        self.assertEqual(self.rules()['programs'], [dict(path=self.path, name='bank', found=True)])
        self.program.unlink()
        self.assertFalse(self.rules()['programs'][0]['found'])
        self.ok('save_options', direct_apps=[])
        until(lambda: self.given() == ())

    def test_hiding_the_address_and_two_servers_come_first(self):
        self.ok('add', text='\n'.join([link('One'), link('Two', 444)]))
        self.ok('save_options', direct_apps=[self.path], system_proxy=False, hide_address=True)
        self.assertEqual((service_rules.given(self.service), self.rules()['waits']), ({}, 'hide'))
        self.ok('start')
        self.phase('connected')
        self.assertEqual(self.given(), ())
        self.ok('save_options', hide_address=False)
        until(lambda: self.given() == (self.path,))
        self.assertIsNone(self.rules()['waits'])
        self.ok('save_options', chain=[self.ident('One'), self.ident('Two')])
        self.assertEqual((service_rules.given(self.service), self.rules()['waits']), ({}, 'chain'))
        until(lambda: self.given() == ())

    def test_a_wish_for_one_connection_comes_first_too(self):
        self.ok('add', text='\n'.join([link('One'), link('Two', 444)]))
        self.ok('save_options', direct_apps=[self.path])
        pair = [self.ident('One'), self.ident('Two')]
        for wish, why in ((dict(hide_address=True), 'hide'), (dict(chain=pair), 'chain')):
            self.ok('start', remember=False, system_proxy=False, **wish)
            self.phase('connected')
            time.sleep(.1)
            self.assertEqual((self.given(), self.rules()['waits']), ((), why))
            self.ok('stop')
            self.phase('stopped')
            self.assertIsNone(self.rules()['waits'])

    def test_no_program_goes_past_the_connection_because_a_site_or_a_server_fails(self):
        self.connect('One')
        self.ok('save_options', direct_apps=[self.path])
        until(lambda: self.given() == (self.path,))
        Session.alive = set()
        self.sessions[-1].settle()                          # The last server is silent, and the core still runs.
        with patch.object(self.service.sites, 'choose', side_effect=UnblockError('sites_not_open')):
            self.ok('save_options', hide_address=True)
            until(lambda: self.given() == ())
        self.assertEqual((len(self.sessions), self.sessions[-1].log.count('reload')), (1, 0))

    def reloaded(self):
        """The options of every reload from now on, not what a later correction makes of them."""
        seen, reload = [], Session.reload

        def spy(session, nodes, options, finish=False):
            seen.append(options)
            return reload(session, nodes, options, finish)
        self.enterContext(patch.object(Session, 'reload', spy))
        return seen

    def test_a_reload_takes_the_programs_of_now_and_not_those_of_the_start(self):
        self.ok('add', text=link('One'))
        self.ok('save_options', direct_apps=[self.path], device=True, kill_switch=True)
        self.ok('start')
        self.phase('connected')
        seen = self.reloaded()
        self.ok('save_options', apps_mode='only')
        until(lambda: self.sessions[-1].options.apps == (self.path,))
        self.ok('add', text=link('Two', 444))
        until(lambda: seen)
        self.assertEqual({(item.mode, item.apps, item.direct_apps) for item in seen}, {('blocked', (self.path,), ())})
        self.ok('save_options', apps_mode='direct', direct_apps=[])
        until(lambda: self.sessions[-1].options.mode == 'all')
        seen.clear()
        self.ok('add', text=link('Three', 445))
        until(lambda: seen)
        self.assertEqual({(item.mode, item.apps, item.direct_apps) for item in seen}, {('all', (), ())})

    def test_two_servers_that_are_closed_let_no_program_past(self):
        for mode in ('direct', 'only'):
            self.ok('add', text='\n'.join([link('One'), link('Two', 444)]))
            self.ok('save_options', direct_apps=[self.path], apps_mode=mode, device=True, kill_switch=True,
                    chain=[self.ident('One'), self.ident('Two')])
            self.ok('start')
            self.phase('connected')
            seen, connection = self.reloaded(), self.service.connection
            self.service.loop.run(connection.without(self.ident('Two')))
            self.assertEqual([(item.mode, item.apps, item.direct_apps) for item in seen], [('all', (), ())], mode)
            self.ok('stop')
            self.phase('stopped')

    def test_the_page_says_what_runs_now_about_the_address(self):
        self.ok('add', text=link('One'))
        self.ok('save_options', direct_apps=[self.path], device=True, kill_switch=True)
        self.ok('start')
        self.phase('connected')
        with patch.object(self.service.auto, 'hidden', lambda ident: True):
            self.assertIs(self.view()['address_hidden'], True)
            self.ok('save_options', apps_mode='only')
            until(lambda: self.view()['address_hidden'] is False)
            self.ok('save_options', chain=[self.ident('One')] * 2)       # The list waits, so everything goes through again.
            until(lambda: self.view()['address_hidden'] is True)

    def test_programs_for_one_connection_do_not_hold_back_a_later_choice(self):
        self.ok('add', text=link('One'))
        self.ok('save_options', direct_apps=[self.path], device=True)
        self.ok('start', remember=False, system_proxy=False)
        self.phase('connected')
        self.assertEqual(self.given(), (self.path,))
        self.ok('save_options', direct_apps=[])                         # It must not go past any longer, also here.
        until(lambda: self.given() == ())
        self.ok('start', remember=False, system_proxy=False, apps_mode='only', direct_apps=[self.path])
        until(lambda: self.sessions[-1].options.apps == (self.path,) and self.view()['phase'] == 'connected')
        time.sleep(.1)
        self.assertEqual((self.sessions[-1].options.apps, self.service.options()['apps_mode']), ((self.path,), 'direct'))

    def test_a_choice_that_the_core_refuses_is_offered_again_later(self):
        self.connect('One')
        with patch.object(Session, 'change', side_effect=UnblockError('invalid_core_config')) as change:
            self.ok('save_options', direct_apps=[self.path])
            until(lambda: change.called)
            time.sleep(.2)
            self.assertEqual((change.call_count, self.given(), self.view()['phase']), (1, (), 'connected'))
        self.service.connection._ask_again = 0.0
        until(lambda: self.given() == (self.path,))

    def test_a_system_that_hides_the_programs_is_not_promised_anything(self):
        self.ok('save_options', direct_apps=[self.path])
        with patch.object(service_rules, 'told_apart', lambda: False):
            self.assertEqual((service_rules.given(self.service), self.rules()['waits']), ({}, 'system'))

    def test_a_stronger_protection_comes_first(self):
        options = dict(self.service.options(), direct_apps=[self.path])
        self.assertEqual([service_rules.waits({**options, 'shield': level}) for level in ('one', 'two', 'tor')], [None, 'shield', 'shield'])

    @unittest.skipIf(os.name == 'nt', 'links and files of Linux')
    def test_linux_takes_the_file_behind_every_link(self):
        home = Path(self.path).parent
        (home / 'usr').mkdir()
        (home / 'usr' / 'fox').write_bytes(b'\x7fELF' + bytes(12))
        (home / 'bin').symlink_to(home / 'usr', target_is_directory=True)          # As /bin on most systems.
        with patch.object(sys, 'platform', 'linux'):
            self.assertEqual(service_rules.clean_programs([str(home / 'bin' / 'fox')]), [str(home / 'usr' / 'fox')])

    @unittest.skipIf(os.name == 'nt', 'links and files of Linux')
    def test_linux_refuses_a_file_that_only_starts_another_one(self):
        home = Path(self.path).parent
        (home / 'fox').write_text('#!/bin/sh\nexec /usr/lib/fox/fox "$@"\n')
        (home / 'fox.desktop').write_text('[Desktop Entry]\nExec=fox\n')
        (home / 'tool.py').write_text('print(1)\n')
        (home / 'snapd').write_bytes(b'\x7fELF' + bytes(12))                        # A real program, and behind every /snap/bin/<name>.
        (home / 'editor').symlink_to(home / 'snapd')
        (home / 'snap').mkdir()
        (home / 'snap' / 'curl').write_bytes(b'\x7fELF' + bytes(12))               # Its path changes with each update.
        (home / 'app.AppImage').write_bytes(b'\x7fELF\x02\x01\x01\x00AI\x02' + bytes(12))
        with patch.object(sys, 'platform', 'linux'):
            for name in ('fox', 'fox.desktop', 'tool.py', 'editor', 'snap/curl', 'app.AppImage', '.'):
                self.assertEqual(self.act('save_options', direct_apps=[str(home / name)])['code'], 'app_only_starts', name)
            self.assertEqual(self.ok('state')['options']['direct_apps'], [])
            # An update turned a saved one into a script: any other choice still goes through, and so does its removal.
            self.ok('save_options', direct_apps=[self.path])
            self.program.write_text('#!/bin/sh\n')
            self.ok('save_options', direct_apps=[self.path], country='NL')
            self.program.unlink()
            self.ok('save_options', direct_apps=[self.path])
            self.assertFalse(self.rules()['programs'][0]['found'])
            self.ok('save_options', direct_apps=[])

    def test_only_whole_paths_are_taken(self):
        for wrong in ('bank.exe', '', self.path + ',DIRECT', self.path + '\n'  + 'x', '../bank'):
            self.assertEqual(self.act('save_options', direct_apps=[wrong])['code'], 'invalid_app', wrong)
        self.assertEqual(self.act('save_options', direct_apps=[f'{self.path}{n}' for n in range(51)])['code'], 'too_many_entries')
        self.assertEqual(self.ok('state')['options']['direct_apps'], [])
        if os.name != 'nt':
            (self.data / 'link').symlink_to(self.program)
            self.ok('save_options', direct_apps=[str(self.data / 'link'), str(self.data / 'My.app') + '/'])
            self.assertEqual(self.ok('state')['options']['direct_apps'], [self.path, str(self.data / 'My.app')])

    def test_only_apps_mode_saves_persists_and_exports(self):
        from proxy_workbench.unblock.service import moving as service_moving
        from proxy_workbench.unblock.service.service import Service
        self.assertEqual(self.rules()['apps_mode'], 'direct')
        self.assertEqual(self.act('save_options', apps_mode='wrong')['code'], 'invalid_option')
        self.ok('save_options', apps_mode='only', direct_apps=[self.path], device=True)
        self.assertEqual((self.ok('state')['options']['apps_mode'], self.rules()['apps_mode'], self.rules()['waits']),
                         ('only', 'only', None))
        # Survives a restart of the service on the same folder.
        self.service.close()
        restarted = Service(self.data)
        self.addCleanup(restarted.close)
        self.assertEqual(restarted.options()['apps_mode'], 'only')
        self.assertEqual(restarted.options()['direct_apps'], [self.path])
        # Survives export/import through moving.py.
        part = service_moving._part(restarted, [])
        self.assertEqual(part['private']['options']['apps_mode'], 'only')
        self.assertEqual(part['private']['options']['direct_apps'], [self.path])
        other_dir = self.data / 'imported'
        other = Service(other_dir)
        self.addCleanup(other.close)
        service_moving._take_private(other, part['private'])
        self.assertEqual(other.options()['apps_mode'], 'only')
        self.assertEqual(other.options()['direct_apps'], [self.path])

    def test_only_apps_mode_refuses_empty_list_or_missing_device(self):
        self.ok('add', text=link('One'))
        self.ok('save_options', apps_mode='only', direct_apps=[], device=True)
        self.assertEqual(self.rules()['waits'], 'empty')
        self.assertEqual(self.act('start')['code'], 'apps_required')
        self.assertEqual(self.job('auto.start', allow_public=False)['code'], 'apps_required')
        self.ok('save_options', direct_apps=[self.path], device=False)
        self.assertEqual(self.rules()['waits'], 'device')
        self.assertEqual(self.act('start')['code'], 'apps_need_device')
        self.assertEqual(self.job('auto.start', allow_public=False)['code'], 'apps_need_device')
        # On macOS (told_apart False) a one-shot start refuses with apps_unsupported.
        with patch.object(service_rules, 'told_apart', lambda: False):
            self.assertEqual(self.rules()['waits'], 'system')
            self.assertEqual(self.act('start', remember=False, apps_mode='only', direct_apps=[self.path], device=True)['code'],
                             'apps_unsupported')

    def test_only_apps_mode_reaches_profile_and_kill_switch_without_hiding_address(self):
        self.ok('add', text=link('One'))
        self.ok('save_options', apps_mode='only', direct_apps=[self.path], device=True, kill_switch=True)
        self.ok('start')
        self.phase('connected')
        opts = self.sessions[-1].options
        self.assertEqual((opts.mode, opts.apps, opts.direct_apps, opts.domains), ('blocked', (self.path,), (), ()))
        self.assertIs(self.view()['address_hidden'], False)
        # Switching back to direct applies live without a restart.
        self.ok('save_options', apps_mode='direct')
        until(lambda: self.sessions[-1].options.mode == 'all' and self.sessions[-1].options.direct_apps == (self.path,))
        self.assertEqual(len(self.sessions), 1)
        # Switching to only applies live too.
        self.ok('save_options', apps_mode='only')
        until(lambda: self.sessions[-1].options.mode == 'blocked' and self.sessions[-1].options.apps == (self.path,))
        self.assertEqual(len(self.sessions), 1)
        # Waits when hide_address, chain, or shield is enabled.
        self.ok('save_options', hide_address=True)
        self.assertEqual(self.rules()['waits'], 'hide')
        until(lambda: self.sessions[-1].options.mode == 'all' and self.sessions[-1].options.apps == ())
        self.ok('save_options', hide_address=False)
        until(lambda: self.sessions[-1].options.mode == 'blocked' and self.sessions[-1].options.apps == (self.path,))
        # Choosing a country in auto._tuned (country_only=True) must not disable apps-only mode.
        from proxy_workbench.unblock.service import auto as service_auto
        tuned = service_auto._tuned({**self.service.options(), 'country': 'DE'})
        self.assertTrue(tuned['country_only'])
        self.assertEqual(service_rules.given(self.service, tuned)['apps'], (self.path,))
        # In a closed session with a card, apps-only options keep mode='blocked' and apps.
        self.assertEqual(self.service.connection.options({**self.service.options(), 'device': True}).apps, (self.path,))


class AdTests(Case):
    def setUp(self):
        super().setUp()
        self.reply, self.asked = LIST, []
        self.service.fetch = lambda strict: self.fetch if strict else self.fail('past the connection')

    async def fetch(self, url):
        self.asked.append(url)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def given(self):
        options = self.sessions[-1].options
        return set(options.refused_domains), set(options.needed_domains)

    def on(self):
        return self.ok('state')['options']['block_ads']

    def test_the_switch_loads_the_list_and_a_running_connection_gets_it(self):
        self.connect(domains=['b.example'], direct_domains=['d.example'])
        self.assertEqual((self.on(), self.given()), (False, (set(), set())))
        self.assertEqual(self.job('ads.block', enabled=True)['result'], dict(names=5))
        self.assertTrue(self.on())
        self.ok('save_options', must_open=['news.example'])
        until(lambda: 'news.example' in self.given()[1])
        refused, needed = self.given()
        self.assertEqual(refused, {'+.ads.example', '+.tracker.example', '+.chatgpt.com', '+.news.example', 'one.example'})
        self.assertLessEqual({'news.example', 'b.example', 'd.example', 'chatgpt.com', 'claude.ai', 'github.com', 'www.gstatic.com',
                              'adguardteam.github.io'}, needed)
        self.assertEqual((len(self.sessions), self.ok('state')['saved']['rules']['names']), (1, 5))
        self.job('ads.block', enabled=False)
        until(lambda: not self.given()[0])
        self.job('ads.block', enabled=True)             # The list is still fresh.
        self.assertEqual((len(self.asked), self.on()), (1, True))
        self.assertTrue(self.asked[0].startswith('https://adguardteam.github.io/'))

    def test_the_sites_of_one_connection_stay_open_too(self):
        self.job('ads.block', enabled=True)
        self.connect(remember=False, mode='blocked', domains=['ads.example'], direct_domains=['tracker.example'])
        self.assertLessEqual({'ads.example', 'tracker.example'}, self.given()[1])

    def test_without_a_list_the_switch_stays_off(self):
        for reply in (UnblockError('source_timeout'), b'', b'<html>Sign in</html>', b'\xff\xfe\0', b'! nothing\n'):
            self.reply = reply
            self.assertEqual(self.job('ads.block', enabled=True)['state'], 'failed', reply)
            self.assertFalse(self.on())
            self.assertFalse(self.service.names.path.exists())

    def test_a_damaged_list_blocks_nothing_and_a_huge_one_is_refused(self):
        self.job('ads.block', enabled=True)
        for text in ('ads.example, DIRECT\n', '', 'ä.example\n', 'x' * 1000):
            self.service.names.path.write_text(text, 'utf-8')
            self.assertEqual((self.service.names.rows(), service_rules.given(self.service)), ((), {}), text[:20])
        self.assertEqual(self.job('ads.block', enabled=True)['result'], dict(names=5))      # It is loaded again.
        kept, path = self.service.names.rows(), self.service.names.path
        path.write_text(path.read_text() + 'late.example\n')
        with patch.object(type(path), 'read_bytes', side_effect=PermissionError):           # Windows, while it is replaced.
            self.assertEqual(self.service.names.rows(), kept)
        self.assertEqual(len(self.service.names.rows()), len(kept) + 1)
        with patch.object(service_rules, '_LARGEST', 10):
            self.service.names.path.write_text('ads.example\nb.example\n')
            self.assertEqual(self.service.names.rows(), ())
        self.service.names.path.unlink()
        self.reply = LIST + b'||more.example^\n'
        with patch.object(profile, 'MAX_TARGETS', 5):
            self.assertEqual(self.job('ads.block', enabled=True)['state'], 'failed')

    def test_an_old_list_is_renewed_in_silence_and_kept_when_that_fails(self):
        self.job('ads.block', enabled=True)
        old = time.time() - service_rules.FRESH - 5
        os.utime(self.service.names.path, (old, old))
        self.reply = UnblockError('source_timeout')
        self.connect()
        until(lambda: len(self.asked) == 2)
        until(lambda: len(self.given()[0]) == 5)
        time.sleep(.2)
        self.assertEqual((len(self.asked), self.codes().count('ads')), (2, 0))      # Not again at once.
        self.reply, self.service.names.retry = b'||new.example^\n', 0.0
        until(lambda: self.given()[0] == {'+.new.example'})
        self.assertEqual((len(self.sessions), self.view()['phase']), (1, 'connected'))
        self.job('ads.block', enabled=False)

    def test_an_old_list_is_better_than_none_when_the_switch_is_pressed(self):
        self.job('ads.block', enabled=True)
        os.utime(self.service.names.path, (0, 0))
        self.reply = UnblockError('source_timeout')
        self.assertEqual(self.job('ads.block', enabled=True)['state'], 'done')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA'), 'no core is installed for the live test')
class LiveTest(unittest.TestCase):
    def test_a_program_that_loses_its_exception_does_not_go_on_past_the_connection(self):
        from proxy_workbench.unblock.connection import runtime
        from tests.unblock.nodes.test_unblock_profile import Names, Server, Socks
        tunnel, origin, names = Socks('tunnel'), Server('origin'), Names()
        for item in (tunnel, origin, names):
            self.addCleanup(item.close)
        session = runtime.Session(os.environ['PROXY_WORKBENCH_TEST_CORE_DATA'])
        self.addCleanup(session.stop)
        # Not every system lets the core see a program, so a port stands for one here.
        with patch.object(profile, '_program', lambda item: 'DST-PORT,' + item):
            session.start([tunnel.node()], profile.Options(
                test_url='http://check.example/generate_204', direct_dns=(names.url,), direct_apps=(str(origin.port),)))
            door = socket.create_connection(('127.0.0.1', session.port), 5)
            self.addCleanup(door.close)
            door.sendall(f'CONNECT bank.example:{origin.port} HTTP/1.1\r\nHost: bank.example\r\n\r\n'.encode())
            self.assertIn(b'200', door.recv(4096))
            until(lambda: [row.rule for row in session._core.controller.connections() if 'DIRECT' in row.chain] == ['direct-apps'])
            session.change(refused_domains=('ads.example',))
            door.settimeout(.3)
            self.assertRaises(TimeoutError, door.recv, 1)
            session.change(direct_apps=())
        door.settimeout(5)
        self.assertEqual(door.recv(1), b'')


class CompileTests(Case):
    def test_patterns_of_the_core(self):
        self.assertEqual(service_rules.compiled(b'||a.example^\n0.0.0.0 b.example\n'), ('+.a.example', 'b.example'))
        self.assertEqual(service_rules.compiled(b'*.c.example\n'), ('.c.example',))
