"""One press names what to repair first, asks the network only when it may, and its report gives nobody away."""
from __future__ import annotations

from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import time
import unittest
from unittest import mock

from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.service import service, truth
from proxy_workbench.unblock.service.checkup import health
from proxy_workbench.unblock.service.checkup.health import Facts
from tests.unblock.service.test_unblock_service import link

ROOT = Path(__file__).parents[3]
NOW = 1798588800.0


def facts(**more):
    """A computer where everything is all right and nothing is connected."""
    return Facts(**dict(dict(now=NOW, asked=True, answered=True, clock=True, own=1, free=30, updated=NOW - 3600, space=90 << 30), **more))


class JudgeTests(unittest.TestCase):
    def first(self, **more):
        found = health.evaluate(facts(**more))
        return found['first'] and tuple(found['first'][name] for name in ('item', 'level', 'code', 'action'))

    def test_a_computer_without_a_fault_has_no_first_button(self):
        for more in ({}, dict(connected=True, phase='connected', asked=False, answered=False, clock=None),
                     dict(watched=False), dict(other_proxy=None), dict(public=False, free=0, updated=0)):
            found = health.evaluate(facts(**more))
            self.assertEqual((found['level'], found['first']), ('ok', None), more)
            self.assertEqual([row['item'] for row in found['rows']], [*health.ITEMS])

    def test_each_fault_names_its_repair(self):
        for more, wanted in (
                (dict(has_network=False, asked=False, answered=False), ('internet', 'problem', 'no_network', 'again')),
                (dict(answered=False, clock=None), ('internet', 'problem', 'no_internet', 'open_repair')),
                (dict(portal=True), ('internet', 'problem', 'sign_in', 'open_sign_in')),
                (dict(answered=False, limited=True), ('internet', 'attention', 'approved_only', 'open_closed_net')),
                (dict(clock=False), ('clock', 'problem', 'wrong', 'open_clock')),
                (dict(now=1e9, clock=None), ('clock', 'problem', 'wrong', 'open_clock')),
                (dict(left='proxy'), ('network', 'problem', 'recovery_proxy', 'recover_settings')),
                (dict(left='dns'), ('network', 'problem', 'recovery_dns', 'recover_settings')),
                (dict(other_vpn=True), ('other_vpn', 'problem', 'active', 'open_repair')),
                (dict(other_proxy=True), ('other_vpn', 'attention', 'other_proxy', 'open_repair')),
                (dict(updated=NOW - 4 * 86400), ('lists', 'attention', 'stale', 'refresh_lists')),
                (dict(updated=NOW + 9 * 86400), ('lists', 'attention', 'future_date', 'open_clock')),
                (dict(free=0), ('lists', 'attention', 'not_loaded', 'refresh_lists')),
                (dict(public=False, own=0), ('lists', 'attention', 'none', 'start_connection')),
                (dict(readable=False), ('lists', 'problem', 'store_unreadable', 'open_keys')),
                (dict(core=False), ('core', 'problem', 'missing', 'start_connection')),
                (dict(core=False, core_fault='changed_file'), ('core', 'problem', 'invalid', 'start_connection')),
                (dict(phase='blocked'), ('core', 'problem', 'blocked', 'start_connection')),
                (dict(phase='reconnecting'), ('core', 'problem', 'silent', 'open_keys')),
                (dict(phase='reconnecting', own=0), ('core', 'problem', 'silent', 'start_connection')),
                (dict(failed=True), ('core', 'problem', 'stopped', 'start_connection')),
                (dict(connected=True, forged=True), ('core', 'attention', 'forged', 'open_guard')),
                (dict(space=5 << 20), ('disk_space', 'problem', 'critical', 'open_storage')),
                (dict(space=60 << 20), ('disk_space', 'attention', 'low', 'open_storage')),
                (dict(writable=False), ('disk_space', 'problem', 'unwritable', 'open_storage')),
                (dict(writable=False, space=0), ('disk_space', 'problem', 'critical', 'open_storage')),
                (dict(newer='9.0.0'), ('version', 'attention', 'available', 'open_updates'))):
            with self.subTest(wanted=wanted):
                self.assertEqual(self.first(**more), wanted)

    def test_a_problem_comes_before_an_earlier_remark(self):
        self.assertEqual(self.first(other_proxy=True, space=0)[0], 'disk_space')

    def test_a_connection_that_works_settles_what_was_seen_before(self):
        found = health.evaluate(facts(connected=True, portal=True, asked=False, clock=None))
        self.assertEqual(found['level'], 'ok', found['first'])

    def test_every_answer_has_its_words_and_every_button_its_place(self):
        values = dict(has_network=[False], connected=[True], phase=['blocked', 'checking', 'reconnecting'], card=[True], asked=[False], answered=[False],
                      portal=[True], clock=[None, False], hidden=[True], limited=[True], left=['proxy', 'dns'], other_vpn=[None, True],
                      other_proxy=[None, True], readable=[False], public=[False], own=[0], free=[0], updated=[0, 1.0, NOW * 2],
                      core=[False], core_fault=['x'], failed=[True], forged=[True], plain=[True], space=[None, 0, 60 << 20],
                      writable=[False], newer=['9.0.0'], watched=[False])
        single = [{name: value} for name, rows in values.items() for value in rows]
        told = {(row['item'], row['code'], row['action']) for one in single for two in single for three in single[:12]
                for row in health.evaluate(facts(**one, **{key: value for key, value in {**two, **three}.items() if key not in one}))['rows']}
        page = (ROOT / 'frontend/app/health.js').read_text(encoding='utf-8')
        places = set(re.findall(r'(?m)^    ([a-z_]+): ', page.split('const ways = {')[1].split('\n  };')[0]))
        for name in ('en', 'ru'):
            keys = set(re.findall(r"(?m)^ *'workspace\.unblock\.health\.([^']+)'", (ROOT / f'frontend/app/{name}.mjs').read_text(encoding='utf-8')))
            self.assertEqual({f'msg.{item}.{code}' for item, code, _ in told}, {key for key in keys if key.startswith('msg.')}, name)
            actions = {action for *_, action in told if action}
            self.assertEqual({'btn.' + action for action in actions} | {'btn.consent'}, {key for key in keys if key.startswith('btn.')}, name)
            self.assertEqual(actions, places)


class ReportTests(unittest.TestCase):
    def test_it_is_made_of_fixed_words(self):
        found = health.evaluate(facts(source='https://secret.example/list', version='4.8.0', newer='http://10.0.0.2/evil',
                                      core_fault='/Users/somebody/core', core=False), system='darwin')['report']
        self.assertEqual(found.splitlines()[:4], ['Workbench self-check 1', 'version = 4.8.0', 'os = macos', 'week = 2026-W53'])
        for line in found.splitlines()[4:]:
            self.assertRegex(line, r'^(?:[a-z_]+) = (?:ok|attention|problem) \([a-z_]+\)$')
        self.assertIn('lists_source = github', health.evaluate(facts(source='github'))['report'])
        self.assertIn('version = unknown', health.evaluate(facts(version='home-wifi'))['report'])


class CollectTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.found = service.Service(Path(folder.name)).open()
        self.addCleanup(self.found.close)
        self.asked, self.portal, self.names, self.time = [], False, True, 2.0

        async def answer(name, value):
            self.asked.append(name)
            return value() if callable(value) else value
        for place, name, value in ((diagnose, 'portal', lambda: self.portal), (diagnose, 'names_answer', lambda: self.names),
                                   (truth, '_time', lambda: self.time)):
            self.enterContext(mock.patch.object(place, name, lambda *_, name=name, value=value, **__: answer(name, value)))
        self.vpn, self.proxy = None, False
        self.enterContext(mock.patch('proxy_workbench.unblock.connection.elevated.tunnel_name', lambda: self.vpn))
        self.enterContext(mock.patch.object(truth, '_foreign_proxy', lambda manager: self.proxy))
        self.enterContext(mock.patch.object(self.found, 'network', lambda: 'home'))
        self.enterContext(mock.patch.object(self.found, 'core', lambda: dict(installed=True)))

    def act(self, action='health.check', **fields):
        return self.found.act(dict(action=action, **fields))

    def row(self, item, **fields):
        return next(row['code'] for row in self.act(**fields)['rows'] if row['item'] == item)

    def test_nothing_is_asked_without_a_press(self):
        self.act('state')
        self.assertEqual(self.asked, [])
        self.assertEqual(self.act()['ok'], True)
        self.assertIn('portal', self.asked)

    def test_a_hidden_address_is_not_shown_without_a_yes(self):
        for wish in (dict(hide_address=True), dict(hide_address=False, kill_switch=True)):
            self.act('save_options', **wish)
            reply = self.act()
            self.assertEqual((self.asked, reply['hidden'], reply['first']['action']), ([], True, 'check_network_consent'))
        reply = self.act(agree=True)
        self.assertTrue(self.asked)
        self.assertEqual((reply['hidden'], reply['rows'][0]['code']), (False, 'ok'))

    def test_while_connected_nobody_is_asked(self):
        connection = self.found.connection
        view = dict(connection.view(), phase='connected')
        with mock.patch.object(connection, 'view', lambda: view):
            self.assertEqual(self.row('internet', agree=True), 'connected')
        self.assertEqual(self.asked, [])

    def test_behind_the_card_or_another_vpn_the_network_cannot_be_asked(self):
        with mock.patch.object(self.found.connection, 'captured', lambda: True):
            self.assertEqual(self.row('internet'), 'unasked')
            self.assertEqual(self.row('other_vpn'), 'ok', 'our own card is no other VPN')
        self.vpn = 'WireGuard'
        reply = self.act()
        self.assertEqual((reply['first']['item'], reply['first']['code'], self.asked), ('other_vpn', 'active', []))
        self.assertNotIn('WireGuard', reply['report'])

    def test_a_fresh_windows_has_no_proxy_of_another_program(self):
        from proxy_workbench.network import system_proxy_windows as windows
        self.proxy = True                       # What `truth` says of every setting but the plain direct one.
        for flags, code in ((1 | 8, 'ok'), (1 | 2, 'other_proxy'), (1 | 4 | 8, 'other_proxy'), (None, 'other_proxy')):
            with mock.patch.object(health.sys, 'platform', 'win32'), mock.patch.object(
                    windows, '_Native', lambda: SimpleNamespace(lan=lambda: (flags, ''))):
                self.assertEqual(health._conflicts(self.found)[1], code != 'ok', flags)

    def test_what_the_network_answers(self):
        self.portal = True
        self.assertEqual(self.act()['first']['action'], 'open_sign_in')
        self.portal, self.names, self.time = False, False, None
        self.assertEqual(self.act()['first']['code'], 'no_internet')
        self.names, self.time = True, 90000.0
        self.assertEqual(self.act()['first']['code'], 'wrong')
        self.time = 'dates'
        self.assertEqual(self.act()['first']['code'], 'wrong')
        self.time = None
        self.assertEqual(self.row('clock'), 'unverified')

    def test_a_clock_that_was_set_meanwhile_is_right_again(self):
        connection = self.found.connection
        view = dict(connection.view(), reason='clock_wrong')
        with mock.patch.object(connection, 'view', lambda: view):
            self.assertEqual(self.row('clock'), 'ok')
            self.act('save_options', hide_address=True)
            self.assertEqual(self.row('clock'), 'wrong')

    def test_servers_and_the_age_of_the_lists(self):
        self.assertEqual(self.row('lists'), 'none')
        self.found.act(dict(action='add', text=link('Mine')))
        self.assertEqual(self.row('lists'), 'own_only')
        self.act('save_options', allow_public=True)
        self.assertEqual(self.row('lists'), 'not_loaded')
        entries = [(SimpleNamespace(node=SimpleNamespace(source='public')), None)]
        for age, code in ((60, 'fresh'), (4 * 86400, 'stale'), (None, 'age_unknown')):
            lists = age and dict(at=int(time.time() - age), source='github')
            with mock.patch.object(self.found, 'entries', lambda: entries), mock.patch(
                    'proxy_workbench.delivery.fallback_sources.diagnostic_snapshot', lambda _: dict(lists=lists, updates=None)):
                self.assertEqual(self.row('lists'), code)

    def test_only_a_newer_version_counts(self):
        saved = dict(enabled=True, version='1.0.0', skipped_version='')
        with mock.patch('proxy_workbench.desktop.updates.version_notice._load', lambda _: saved):
            self.assertEqual(self.row('version'), 'ok')
            saved['version'] = '99.0.0'
            self.assertEqual(self.row('version'), 'available')
            saved['skipped_version'] = '99.0.0'
            self.assertEqual(self.row('version'), 'ok')
        self.assertEqual(self.row('version'), 'unwatched')

    def test_a_disk_without_space(self):
        usage = SimpleNamespace(free=3 << 20)
        with mock.patch.object(health.shutil, 'disk_usage', lambda _: usage):
            self.assertEqual(self.act()['first']['code'], 'critical')
        with mock.patch.object(health.tempfile, 'TemporaryFile', side_effect=OSError):
            self.assertEqual(self.act()['first']['code'], 'unwritable')

    def test_settings_of_an_earlier_run(self):
        self.found.marks.set(system_proxy=8899)
        self.assertEqual(self.act()['first']['code'], 'recovery_proxy')
        self.found.marks.forget('system_proxy')
        self.found.dns_recovery = True
        self.assertEqual(self.act()['first']['code'], 'recovery_dns')


if __name__ == '__main__':
    unittest.main()
