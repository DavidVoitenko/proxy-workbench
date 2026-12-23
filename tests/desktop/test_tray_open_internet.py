"""The connection of the page "Internet" in the menu of the computer. Simulated application, nothing is connected."""
import json
from pathlib import Path
from runpy import run_path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, platform_tray, tray_texts
from proxy_workbench.base import i18n
from proxy_workbench.unblock.service import service, actions as service_actions  # noqa: F401  (it registers the actions)
from tests.support.offline_guard import offline_network
from tests.unblock.service.test_unblock_service import Case, link, until


START, STOP, OTHER = 'open-internet-start', 'open-internet-stop', 'open-internet-other'


class MenuTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop, 'autostart_status')).return_value.as_dict.return_value = {}
        self.enterContext(patch.object(desktop.DesktopHost, 'describe_vault', return_value={}))
        self.enterContext(patch.object(desktop, 'journal'))
        self.browser = self.enterContext(patch('webbrowser.open'))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.panel = SimpleNamespace(brief=lambda: self.state, switch=Mock(return_value=dict(ok=True)),
                                     other=Mock(return_value=dict(ok=True)))
        self.host = desktop.DesktopHost(desktop.Layout(root, root, root, 'checkout', root, 'fixture'), tray=False)
        self.host.app = SimpleNamespace(state=lambda: {}, _unblock=self.panel)
        self.host.url = 'http://127.0.0.1:1/'
        self.tell('stopped')

    def tell(self, phase, **fields):
        self.state = dict(dict(phase=phase, stopping=False, failed=False, ready=True), **fields)

    def shown(self):
        """The menu as the tray of Windows and Linux draws it, without the lines about something else."""
        return [(row['label'], row['action'] if row['enabled'] else '')
                for row in platform_tray.normalize_menu(self.host.status()['menu'])
                if any(word in row['label'].lower() for word in ('internet', 'connect', 'server'))]

    def test_the_menu_follows_the_connection(self):
        self.assertEqual(self.shown(), [('Internet: connect', START)])
        self.tell('stopped', failed=True)
        self.assertEqual(self.shown()[0], ('Could not connect. The app tells why.', ''))
        for phase, text in (('checking', 'looking for a server…'), ('connected', 'connected'),
                            ('reconnecting', 'connection lost, restoring…'), ('blocked', 'connection lost, restoring…')):
            self.tell(phase)
            self.assertEqual(self.shown(), [('Internet: ' + text, ''), ('Internet: disconnect', STOP)])
        self.tell('connected', stopping=True)
        self.assertEqual(self.shown(), [('Internet: disconnecting…', '')])
        self.tell('stopped', ready=False)               # Nobody has asked for it yet.
        self.assertEqual(self.shown(), [])

    def test_the_country_is_named_only_when_a_check_has_seen_it(self):
        self.tell('connected', server=True, country='NL', other=True)
        self.assertEqual(self.shown(), [('Connected: Netherlands', ''), ('Another server', OTHER), ('Internet: disconnect', STOP)])
        self.tell('connected', server=True, country=None, other=False)
        self.assertEqual(self.shown(), [('Connected, country not checked yet', ''), ('Internet: disconnect', STOP)])
        self.tell('connected', server=True, country='ZZ', other=False)
        self.assertEqual(self.shown()[0], ('Connected: ZZ', ''))
        self.tell('connected', server=True, country='NL', other=True, moving=True)
        self.assertEqual(self.shown(), [('Finding another server…', ''), ('Internet: disconnect', STOP)])
        self.host.speak('tab', 'ru')
        self.tell('connected', server=True, country='NL', other=True)
        self.assertEqual([row['label'] for row in self.host.status()['menu'] if row.get('label')][1:4],
                         ['Подключено: Нидерланды', 'Другой сервер', 'Интернет: отключить'])

    def test_another_server_is_one_click_and_a_refusal_opens_the_page(self):
        self.tell('connected', server=True, country='NL', other=True)
        self.host.handle(dict(action=OTHER))
        self.panel.other.assert_called_once_with()
        self.browser.assert_not_called()
        self.panel.other.return_value = dict(ok=False, code='no_other_server')
        self.host.handle(dict(action=OTHER))
        self.browser.assert_called_once_with('http://127.0.0.1:1/#unblock')
        for changes in (dict(other=False), dict(other=True, moving=True)):      # An old menu.
            self.tell('connected', server=True, **changes)
            self.host.handle(dict(action=OTHER))
        self.tell('stopped')
        self.host.handle(dict(action=OTHER))
        self.assertEqual((self.panel.other.call_count, self.panel.switch.call_count), (2, 0))

    def test_the_icon_and_its_title_follow_the_connection(self):
        for phase, more, state, tip in (
                ('stopped', {}, 'off', 'Off'), ('checking', {}, 'off', 'Off'), ('connected', dict(server=True), 'on', 'Connected'),
                ('reconnecting', {}, 'lost', 'Connection lost'), ('blocked', {}, 'lost', 'Connection lost'),
                ('stopped', dict(ready=False), None, None)):
            self.tell(phase, **more)
            status = self.host.status()
            self.assertEqual((status['connection'], status.get('tip')), (state, tip), phase)
            title = platform_tray.tray_title(status)
            self.assertTrue(title.startswith(f'Proxy Workbench: {tip} — ' if tip else 'Proxy Workbench — '), title)

    def test_the_helper_of_the_mac_can_press_every_entry(self):
        source = desktop.TRAY_HELPER_SOURCE
        self.assertIn('entry.representedObject = action', source)
        self.assertIn('default: return #selector(press(_:))', source)
        self.assertIn('if state != drawn {', source)

    def test_the_menu_speaks_the_language_of_the_page(self):
        self.tell('connected')
        self.host.speak('tab', 'ru')
        self.assertIn('Интернет: подключено', [row.get('label') for row in self.host.status()['menu']])
        pack = {key: f'<{key}>' for key in tray_texts.TEXTS} | dict(pool='{count} im Pool', port='{unknown}')
        with patch.object(tray_texts, '_pack', lambda language: pack if language == 'de' else {}):
            self.host.speak('tab', 'de')
            labels = [row['label'] for row in self.host.status()['menu'] if row.get('label')]
            self.assertEqual([label for label in labels if not label.startswith('<')], ['0 im Pool'])
            self.assertEqual(tray_texts.words('de')('port', port=1), 'port 1')          # A placeholder nobody knows.
            # It stays after a restart, and a language without words is said in English.
            again = desktop.DesktopHost(self.host.layout, tray=False)
            self.assertEqual(again.language, 'de')
            self.assertEqual(tray_texts.words('fr')('quit'), 'Quit')

    def test_the_page_reaches_the_menu_on_every_system(self):
        for platform in ('darwin', 'linux', 'win32'):
            server = SimpleNamespace(app=SimpleNamespace(), server_port=1)
            with patch.object(self.host, 'platform', platform), patch.object(desktop.sys, 'platform', 'none'), \
                    patch('proxy_workbench.web.app.make_server', return_value=server) as original, self.host.gui_handle():
                from proxy_workbench.web import app as gui
                self.assertIs(gui.make_server(self.host.layout.data), server)
                original.assert_called_once()
            server.app._speak(platform, 'it')
            self.assertEqual(self.host.language, 'it')
            self.host.language = None

    def test_two_tabs_do_not_fight_over_the_language(self):
        with patch.object(desktop, 'update_preferences') as saved:
            for _ in range(3):
                self.host.speak('one', 'de')
                self.host.speak('two', 'fr')
            self.assertEqual((self.host.language, saved.call_count), ('fr', 2))
            for wrong in (None, '', 'xx', '../de'):
                self.host.speak('one', wrong)
            self.host.speak('one', 'pl')
        self.assertEqual(self.host.language, 'pl')

    def test_the_page_and_its_packs_have_the_same_words(self):
        tool = run_path(str(Path(__file__).parents[2] / 'packaging' / 'locale_coverage.py'))
        catalog = tool['catalogs'](tool['UI'])
        for language, position in (('ru', 0), ('en', 1)):
            self.assertEqual({key[5:]: text for key, text in catalog[language][0].items() if key.startswith('tray.')},
                             {key: texts[position] for key, texts in tray_texts.TEXTS.items()})
        for language in tray_texts.LANGUAGES - {'en', 'ru'}:
            self.assertEqual(tray_texts._pack(language).keys(), tray_texts.TEXTS.keys(), language)

    def test_a_click_works_once_and_an_old_menu_changes_nothing(self):
        self.host.handle(dict(action=START))
        self.panel.switch.assert_called_once_with(True)
        self.host.handle(dict(action=STOP))
        self.tell('connected')
        self.host.handle(dict(action=START))
        self.assertEqual(self.panel.switch.call_count, 1)
        self.host.handle(dict(action=STOP))
        self.panel.switch.assert_called_with(False)
        self.browser.assert_not_called()

    def test_a_refusal_opens_the_page_with_the_reason(self):
        self.panel.switch.return_value = dict(ok=False, code='core_missing')
        self.host.handle(dict(action=START))
        self.browser.assert_called_once_with('http://127.0.0.1:1/#unblock')


class PanelTests(Case):
    def test_one_click_connects_as_the_last_time(self):
        panel = service.Panel(SimpleNamespace(app=SimpleNamespace()))
        self.assertIsNone(panel.brief())
        panel.service = self.service
        self.assertEqual(panel.brief(), dict(
            phase='stopped', stopping=False, failed=False, ready=False, server=False, country=None, moving=False, other=False))
        self.assertEqual(panel.switch(True)['code'], 'invalid_domain')
        self.ok('add', text=link('One'))
        self.ok('save_options', system_proxy=False)
        self.assertTrue(panel.brief()['ready'])
        self.assertTrue(panel.switch(True)['ok'])
        until(lambda: panel.brief()['phase'] == 'connected')
        self.assertNotIn('One', json.dumps(panel.brief()))
        self.assertEqual([panel.brief()[name] for name in ('server', 'country')], [True, None])
        ident = self.view()['current']['id']
        self.service.private.set(promised={ident: 'FR'})        # The seller says so, and nobody has looked.
        self.assertIsNone(panel.brief()['country'])
        self.service.private.set(seen={ident: 'NL'})
        self.assertEqual(panel.brief()['country'], 'NL')
        self.assertFalse(panel.moving)
        self.assertTrue(panel.switch(False)['ok'])
        until(lambda: panel.brief()['phase'] == 'stopped')

    @unittest.skipUnless('countries.other' in service.ACTIONS, 'the action comes with the window Countries')
    def test_another_server_from_the_menu(self):
        panel = service.Panel(SimpleNamespace(app=SimpleNamespace()))
        panel.service = self.service
        self.connect('One', 'Two')
        before = until(lambda: panel.brief()['other'] and self.view()['current']['id'])
        self.assertTrue(panel.other()['ok'])
        until(lambda: self.view()['current']['id'] != before)
        self.assertFalse(panel.moving)
