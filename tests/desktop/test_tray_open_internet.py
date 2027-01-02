"""The connection of the page "Internet" in the menu of the computer. Simulated application, nothing is connected."""
import json
from pathlib import Path
import re
from runpy import run_path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, platform_tray, tray, tray_texts
from proxy_workbench.base import i18n
from proxy_workbench.unblock.service import service, actions as service_actions  # noqa: F401  (it registers the actions)
from tests.support.offline_guard import offline_network
from tests.unblock.service import test_unblock_service as base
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
        self.panel = SimpleNamespace(brief=lambda: self.state, service=SimpleNamespace(act=Mock(return_value=dict(ok=True))), **{
            name: Mock(return_value=dict(ok=True)) for name in ('switch', 'other', 'back', 'rest', 'go')})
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
        self.assertEqual([row['label'] for row in self.host.status()['menu'] if row.get('label')][:3],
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
            self.tell('stopped', ready=False)           # Who uses only the VPN does not see the line about the pool.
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

    def test_no_language_of_the_page_lacks_a_language_of_the_menu(self):
        page = (Path(__file__).parents[2] / 'frontend' / 'app' / 'language-and-api.js').read_text('utf-8')
        listed = re.search(r'const LANGS = \[(.*?)\];', page, re.S)[1]
        self.assertEqual(set(re.findall(r"code: '(\w+)'", listed)), tray_texts.LANGUAGES)
        from proxy_workbench.proxies.checks.geography.geo import COUNTRIES
        for language in tray_texts.LANGUAGES:
            with self.subTest(language=language):
                self.assertEqual(self.host.speak(language, language), None)
                self.assertEqual(self.host.language, language)
                if language != 'en':
                    self.assertNotEqual(tray_texts.words(language)('internetDisconnect'), 'Internet: disconnect')
                names = {item.code: tray_texts.country_name(item.code, language) for item in COUNTRIES}
                self.assertTrue(all(name and name != code for code, name in names.items()), names)
                if language != 'en':
                    self.assertGreater(sum(names[item.code] != item.name_en for item in COUNTRIES), 10)
        self.assertEqual((tray_texts.country_name('DE', 'ja'), tray_texts.country_name('DE', 'ar'), tray_texts.country_name('ZZ', 'ja')),
                         ('ドイツ', 'ألمانيا', 'ZZ'))

    def entries(self, label):
        row = next(row for row in platform_tray.normalize_menu(self.host.status()['menu']) if row['label'] == label)
        return [(item['label'], item['action'], item['checked']) for item in row.get('items', ()) if not item['separator']]

    def test_the_pause_in_the_menu(self):
        pause = dict(kind=None, until=None, can=True)
        self.tell('connected', pause=pause)
        self.assertEqual(self.entries('Pause'), [
            ('5 minutes', 'open-internet-pause:5', None), ('15 minutes', 'open-internet-pause:15', None),
            ('1 hour', 'open-internet-pause:60', None), ('Turn off in an hour', 'open-internet-later', None)])
        for action, call in (('open-internet-pause:15', ((15,), {})), ('open-internet-later', ((60,), dict(later=True)))):
            self.host.handle(dict(action=action))
            self.assertEqual((self.panel.rest.call_args.args, self.panel.rest.call_args.kwargs), call)
        for wrong in ('open-internet-pause:', 'open-internet-pause:600', 'open-internet-pause:-5', 'open-internet-resume', 'open-internet-later-off'):
            self.host.handle(dict(action=wrong))
        self.assertEqual(self.panel.rest.call_count, 2, 'what does not fit the state comes from an old menu')
        # The menu cannot ask, so the page does.
        self.panel.rest.return_value = dict(ok=False, code='shows_address')
        self.host.handle(dict(action='open-internet-pause:60'))
        self.browser.assert_called_once_with('http://127.0.0.1:1/?ob=pause-60#unblock')
        until = 1_800_000_000
        self.tell('connected', pause=dict(kind='off', until=until, can=True))
        time_of_day = tray.clock(until)
        self.assertRegex(time_of_day, r'^\d\d:\d\d$')
        self.assertIn('Turns off at ' + time_of_day, [row.get('label') for row in self.host.status()['menu']])
        self.assertEqual(self.entries('Pause')[-1], ('Cancel auto turn off', 'open-internet-later-off', None))
        self.tell('paused', pause=dict(kind='pause', until=until, can=True))
        status = self.host.status()
        self.assertEqual((status['connection'], status['tip']), ('off', 'Paused until ' + time_of_day))
        rows = [(row['label'], row['action']) for row in platform_tray.normalize_menu(status['menu'])]
        self.assertEqual(rows[:3], [(f'Paused until {time_of_day}. Sites can see your address.', ''), ('Turn on now', 'open-internet-resume'),
                                     ('Internet: disconnect', STOP)])
        self.panel.rest.return_value = dict(ok=True)
        self.host.handle(dict(action='open-internet-resume'))
        self.assertEqual(self.panel.rest.call_args.args, (0,))
        self.host.handle(dict(action=STOP))
        self.panel.switch.assert_called_once_with(False)

    def test_countries_in_the_menu(self):
        places = dict(chosen='NL', recent=['DE', 'NL'], others=['JP', 'FI'])
        for phase in ('stopped', 'connected'):
            self.tell(phase, places=places)
            self.assertEqual(self.entries('Country'), [
                ('The fastest one', 'open-internet-country:', False), ('Germany', 'open-internet-country:DE', False),
                ('Netherlands', 'open-internet-country:NL', True), ('Finland', 'open-internet-country:FI', False),
                ('Japan', 'open-internet-country:JP', False), ('All countries…', 'open-internet-countries', None),
                ('Clear the last countries', 'open-internet-forget', None)])
        for value in ('DE', ''):
            self.host.handle(dict(action='open-internet-country:' + value))
            self.panel.go.assert_called_with(value)
        for wrong in ('open-internet-country:de', 'open-internet-country:DEU', 'open-internet-country:../'):
            self.host.handle(dict(action=wrong))
        self.assertEqual(self.panel.go.call_count, 2)
        self.host.handle(dict(action='open-internet-forget'))
        self.panel.service.act.assert_called_once_with(dict(action='countries.forget'))
        self.host.handle(dict(action='open-internet-countries'))
        self.browser.assert_called_once_with('http://127.0.0.1:1/?ob=countries#unblock')
        self.panel.go.return_value = dict(ok=False, code='no_server_there')
        self.host.handle(dict(action='open-internet-country:JP'))
        self.assertEqual(self.browser.call_count, 2)
        self.tell('connected', places=dict(chosen='', recent=[], others=[]))
        self.assertEqual(self.entries('Country'), [('The fastest one', 'open-internet-country:', True),
                                                   ('All countries…', 'open-internet-countries', None)])
        self.tell('connected', places=None)
        self.assertNotIn('Country', [row.get('label') for row in self.host.status()['menu']])
        self.assertFalse(self.host.handle(dict(action='open-internet-anything'))['ok'])

    def test_the_server_from_before_in_the_menu(self):
        self.tell('connected', server=True, country='NL', other=True, previous=True)
        self.assertEqual(self.shown(), [('Connected: Netherlands', ''), ('Return to the previous server', 'open-internet-back'),
                                        ('Another server', OTHER), ('Internet: disconnect', STOP)])
        self.host.handle(dict(action='open-internet-back'))
        until(lambda: self.panel.back.call_count == 1)
        self.tell('connected', server=True, country='NL', previous=False)
        self.host.handle(dict(action='open-internet-back'))
        self.tell('connected', server=True, previous=True, moving=True)
        self.assertNotIn('open-internet-back', [action for _, action in self.shown()])
        self.host.handle(dict(action='open-internet-back'))
        self.assertEqual(self.panel.back.call_count, 1)

    def test_the_small_window_of_windows_connects_and_disconnects(self):
        from proxy_workbench.desktop import windows_status_window as window
        def slot():
            return window._slots_from_items(platform_tray.normalize_menu(self.host.status()['menu']))[window.ID_INTERNET]
        self.assertEqual(slot(), ('Internet: connect', START, True))
        self.tell('connected', pause=dict(kind=None, until=None, can=True))
        self.assertEqual(slot(), ('Internet: disconnect', STOP, True))
        self.tell('paused', pause=dict(kind='pause', until=1_800_000_000, can=True))
        self.assertEqual(slot(), ('Turn on now', 'open-internet-resume', True))
        self.tell('stopped', ready=False)
        self.assertEqual(slot(), ('Internet', '', False))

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
            phase='stopped', stopping=False, failed=False, ready=False, server=False, country=None, moving=False, other=False,
            pause=dict(kind=None, until=None, can=False), previous=False, places=None))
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
        self.assertTrue(panel.rest(15)['ok'])
        self.assertEqual((panel.brief()['phase'], panel.brief()['pause']['kind']), ('paused', 'pause'))
        self.assertTrue(panel.rest(0)['ok'])
        until(lambda: panel.brief()['phase'] == 'connected')
        self.assertTrue(panel.rest(60, later=True)['ok'])
        self.assertEqual(panel.brief()['pause']['kind'], 'off')
        self.assertTrue(panel.rest(0, later=True)['ok'])
        self.assertTrue(panel.switch(False)['ok'])
        until(lambda: panel.brief()['phase'] == 'stopped')

    def test_a_country_from_the_menu(self):
        panel = service.Panel(SimpleNamespace(app=SimpleNamespace()))
        panel.service = self.service
        base.Session.alive = {'Germany', 'Netherlands'}
        self.connect('Germany', 'Netherlands')
        until(lambda: 'DE' in (panel.brief()['places'] or {}).get('others', ()))
        self.assertEqual(set(panel.brief()['places']['others']), {'DE', 'NL'})
        self.ok('select', id=self.ident('Germany'))
        self.assertTrue(panel.go('NL')['ok'])
        until(lambda: (self.view()['current'] or {}).get('name') == 'Netherlands')
        self.assertEqual(self.ok('state')['options']['country'], 'NL')
        self.assertTrue(panel.go('')['ok'])
        until(lambda: self.ok('state')['options']['country'] == '' and not self.service.connection.starting)
        self.assertFalse(panel.go('JP')['ok'])
        self.assertEqual(self.view()['phase'], 'connected', 'a country without a server takes nothing away')
        self.ok('save_options', chain=[self.ident('Germany'), self.ident('Netherlands')])
        self.assertIsNone(panel.brief()['places'])
        self.assertEqual(panel.go('DE')['code'], 'not_allowed')

    @unittest.skipUnless('countries.other' in service.ACTIONS, 'the action comes with the window Countries')
    def test_another_server_from_the_menu(self):
        panel = service.Panel(SimpleNamespace(app=SimpleNamespace()))
        panel.service = self.service
        self.connect('One', 'Two')
        before = until(lambda: panel.brief()['other'] and self.view()['current']['id'])
        self.assertTrue(panel.other()['ok'])
        until(lambda: self.view()['current']['id'] != before)
        self.assertFalse(panel.moving)
