"""The gateway for the home as its people meet it: the wall in two forms, the page of a device, the list of devices."""
from contextlib import redirect_stderr, redirect_stdout
import http.client
import io
import math
from types import SimpleNamespace
import threading
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.service import home, rules
from proxy_workbench.vpn import container, home_devices, home_page


ENV = {'PW_VPN_MODE': 'gateway', 'PW_NET_ADDRESS': '192.168.1.250', 'PW_NET_SUBNET': '192.168.1.0/24',
       'PW_NET_ROUTER': '192.168.1.1', 'PW_VPN_DEVICES': '192.168.1.50 192.168.1.60', 'PW_VPN_DIRECT_DEVICES': '192.168.1.70',
       'PW_VPN_DIRECT_WHEN_DOWN': '192.168.1.80', 'PW_VPN_KIDS': '192.168.1.60', 'PW_VPN_BLOCK_ADS': 'yes'}


def view(**changes):
    return dict(dict(phase='connected', country='DE', delay=48, udp='pass', udp_delay=None, spared=False, tells=True, ads=9,
                     kids=7, devices=[]), **changes)


def lang(code):
    return mock.patch('proxy_workbench.base.i18n.LANG', code)


class SettingsTests(unittest.TestCase):
    def test_the_lists_of_devices(self):
        found = container.gateway_settings(ENV)
        self.assertEqual((found['direct_when_down'], found['kid_devices'], found['block_ads']),
                         (('192.168.1.80/32',), ('192.168.1.60/32',), True))
        self.assertEqual(container._wall_args(ENV), ('closed', tuple(f'192.168.1.{end}/32' for end in (50, 60, 70, 80))))
        self.assertFalse(container.gateway_settings({})['block_ads'])
        for name in ('PW_VPN_DIRECT_WHEN_DOWN', 'PW_VPN_KIDS'):
            with self.assertRaisesRegex(ValueError, name):
                container.gateway_settings({name: '8.8.8.8'})

    def told(self, **env):
        out = io.StringIO()
        with lang('en'), redirect_stdout(out):
            container._tell_lists(container.gateway_settings(env), profile.past_a_closed_gateway(container._options_of(env)))
        return out.getvalue()

    def test_two_lists_that_contradict_each_other_are_named_at_the_start(self):
        self.assertIn('It stays closed', self.told(PW_VPN_DEVICES='192.168.1.0/24', PW_VPN_DIRECT_WHEN_DOWN='192.168.1.80'))
        self.assertIn('adds nothing', self.told(PW_VPN_WHEN_DOWN='direct', PW_VPN_DIRECT_WHEN_DOWN='192.168.1.80'))
        fine = self.told(PW_VPN_DEVICES='192.168.1.50', PW_VPN_DIRECT_WHEN_DOWN='192.168.1.80', PW_VPN_KIDS='192.168.1.50')
        self.assertNotIn('stays closed', fine)
        self.assertIn('without the VPN: 192.168.1.80/32', fine)
        self.assertIn('Kids mode for the devices: 192.168.1.50/32', fine)
        self.assertEqual(self.told(), '')


class AcceptanceTests(unittest.TestCase):
    def test_the_test_in_docker_asks_the_address_of_the_program(self):
        from tests.vpn import test_container_gateway_docker as docker
        self.assertEqual((docker.INSIDE, docker.INSIDE_NAME), (profile.INSIDE, profile.INSIDE_NAME))


class GateTests(unittest.TestCase):
    def setUp(self):
        self.now, self.loads, self.fails = 1000.0, [], False
        test = self

        class Wall:
            notes, found = True, {'192.168.1.99': 5.0}

            def load(self, allowed, pages=(), notes=False):
                if test.fails:
                    raise OSError(1, 'refused')
                test.loads.append((allowed, pages, notes))
                self.found = {}                 # The notes go with the table.

            def refused(self):
                return self.found
        self.wall = Wall()
        self.gate = home_devices.Gate(self.wall, ('a', 'b'), ('b',), lambda: self.now)

    def test_the_direct_way_waits_until_the_last_question_of_the_others_is_over(self):
        self.assertEqual(self.gate(True), 0)
        self.assertEqual(self.loads, [])
        self.assertEqual(self.gate(False), home_devices.Gate.QUIET)
        self.now += 3
        self.assertEqual(self.gate(False), home_devices.Gate.QUIET - 3)
        self.now += 60
        self.assertEqual(self.gate(False), 0)
        self.gate(True)
        self.assertEqual(self.loads, [(('b',), ('a', 'b'), True), (('a', 'b'), ('a', 'b'), True)])
        self.assertEqual(self.gate(False), home_devices.Gate.QUIET)     # The next time counts anew.
        self.assertGreater(home_devices.Gate.QUIET, 5)                  # What the core gives a question.

    def test_at_the_start_nobody_has_asked_yet(self):
        self.gate.begin()
        self.assertEqual((self.gate(False), len(self.loads)), (0, 1))

    def test_a_wall_that_does_not_close_opens_nothing(self):
        self.fails = True
        self.assertEqual(self.gate(False), math.inf)
        self.fails = False
        self.assertEqual(self.gate(False), home_devices.Gate.QUIET)
        self.fails = True
        self.gate(True)
        self.fails = False
        self.gate(True)                         # Asked again at the next look.
        self.assertEqual(self.loads[-1][0], ('a', 'b'))

    def test_whom_the_wall_has_refused_survives_a_change_of_it(self):
        self.gate(False)
        self.now += 10
        self.assertEqual(self.gate.refused(), {'192.168.1.99': 15.0})
        self.wall.found = {'192.168.1.99': 1.0}
        self.assertEqual(self.gate.refused(), {'192.168.1.99': 1.0})
        self.wall.found = {}
        self.now += 600
        self.assertEqual(self.gate.refused(), {})


class SeenTests(unittest.TestCase):
    def test_ten_minutes_and_not_more_devices_than_a_home_has(self):
        now = [0.0]
        seen = home.Seen(lambda: now[0])
        seen.note('192.168.1.9', 'vpn')
        seen.note('192.168.1.10', 'direct')
        seen.note('192.168.1.9', 'refused', 30)
        now[0] = 100
        self.assertEqual(seen.rows(), [dict(address='192.168.1.9', vpn=100, direct=None, refused=130),
                                       dict(address='192.168.1.10', vpn=None, direct=100, refused=None)])
        now[0] = 650
        seen.note('192.168.1.10', 'vpn')
        self.assertEqual(seen.rows(), [dict(address='192.168.1.10', vpn=0, direct=None, refused=None)])
        for number in range(home.MOST + 20):
            seen.note(f'10.0.{number >> 8}.{number & 255}', 'refused')
        self.assertEqual(len(seen.rows()), home.MOST)


class ListTests(unittest.TestCase):
    def test_a_site_for_adults_stands_for_everything_below_it(self):
        raw = b'# Title\n0.0.0.0 0.0.0.0\n127.0.0.1 localhost\n0.0.0.0 adult.example\n0.0.0.0 www.adult.example\n0.0.0.0 a.host.example\n'
        self.assertEqual(rules.compiled(raw, below=True), ('+.a.host.example', '+.adult.example'))
        self.assertEqual(rules.compiled(raw), ('a.host.example', 'adult.example', 'www.adult.example'))

    def test_the_two_lists_do_not_share_a_file(self):
        ads, kids = rules.Names('folder'), rules.Names('folder', 'kids', rules.KIDS, below=True)
        self.assertNotEqual(ads.path, kids.path)
        self.assertTrue(ads.url.startswith('https://') and kids.url.startswith('https://raw.githubusercontent.com/StevenBlack/'))


class GamesTests(unittest.TestCase):
    def setUp(self):
        self.now, self.asked, self.lines, self.job = 0.0, [], [], SimpleNamespace(state='running', code=None, result=None)

        def act(payload):
            self.asked.append(payload)
            return dict(ok=True, job='j')
        service = SimpleNamespace(act=act, jobs=SimpleNamespace(get=lambda _: self.job))
        self.games = home_devices.Games(service, self.lines.append, lambda: self.now)
        self.enterContext(lang('en'))

    def test_the_quickest_server_is_looked_for_once_for_each_change(self):
        self.games.tick('a', dict(calls=None))              # Nobody has been measured yet.
        self.assertEqual(self.asked, [])
        self.games.tick('a', dict(calls='pass'))
        self.assertEqual(self.asked, [dict(action='calls.server', quickest=True)])
        self.assertTrue(self.games.trying)
        self.games.tick('b', dict(calls='pass'))
        self.job.state, self.job.result = 'done', dict(id='c')
        self.assertFalse(self.games.trying)
        self.games.tick('c', dict(calls='pass', calls_loss=dict(delay_ms=31)))
        self.assertEqual(self.lines, ['The quickest server with UDP is chosen for games: delay 31 ms.'])
        self.now += 10_000
        self.games.tick('c', dict(calls='pass'))
        self.assertEqual(len(self.asked), 1)
        self.games.tick('d', dict(calls='pass'))            # That one has died, and another took over.
        self.assertEqual(len(self.asked), 2)

    def test_somebody_who_plays_is_left_alone_and_silence_is_said_once(self):
        self.games.tick('a', dict(calls='pass'))
        self.job.state, self.job.code = 'failed', 'busy'
        self.games.tick('a', dict(calls='pass'))
        self.now += self.games.LATER - 1
        self.games.tick('a', dict(calls='pass'))
        self.assertEqual((len(self.asked), self.lines), (1, []))
        self.now += 2
        self.games.tick('a', dict(calls='pass'))
        self.assertEqual(len(self.asked), 2)
        self.job.code = 'no_calls_server'
        for _ in range(3):
            self.games.tick('a', dict(calls='blocked'))
            self.now += self.games.LATER
        self.assertEqual(self.lines, ['No server with UDP was found, but regular TCP connections still work.'])


class TextTests(unittest.TestCase):
    def test_the_list_answers_whether_the_console_goes_through_the_vpn(self):
        settings = container.gateway_settings(ENV)
        rows = [dict(address='192.168.1.50', vpn=5, direct=None, refused=None), dict(address='192.168.1.60', vpn=70, direct=None, refused=9),
                dict(address='192.168.1.70', vpn=None, direct=61, refused=None), dict(address='192.168.1.99', vpn=None, direct=None, refused=130)]
        for code, words in (('en', ('Now: the VPN works, Germany, delay 48 ms, UDP for games gets through.', '5 s ago', '2 min ago',
                                    'kids mode', 'always directly', 'http://192.168.1.250')),
                            ('ru', ('Сейчас: VPN работает, Германия, задержка 48 мс, UDP для игр проходит.', '5 с назад', '2 мин назад',
                                    'детский режим', 'всегда напрямую', 'http://192.168.1.250'))):
            with lang(code), mock.patch.object(home_devices, 'ask', return_value=view(devices=rows)):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(container.main(ENV, ['devices']), 0)
            for word in (*words, *(row['address'] for row in rows)):
                self.assertIn(word, out.getvalue())
            lines = [line for line in out.getvalue().splitlines() if line.startswith('  ')]
            self.assertEqual(len({line.index(mark) for line, mark in zip(lines[1:3], ('5 ', '1 '))}), 1)    # Columns.
        with lang('en'):
            text = home_devices.devices_text(view(kids=0, ads=0, tells=False), settings, '192.168.1.250')
            self.assertIn('so these devices are closed', text)
            self.assertIn('No device has used', text)
            self.assertIn('strange devices are missing', text)

    def test_steps_and_devices_without_a_running_gateway(self):
        with lang('en'), mock.patch.object(home_devices, 'ask', return_value=None):
            for env, args, code, word in ((ENV, ['steps'], 0, ''), (ENV, ['devices'], 1, 'does not answer yet'),
                                          ({}, ['devices'], 1, 'compose.gateway.yml')):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(container.main(env, args), code)
                self.assertIn(word, err.getvalue())
        out = io.StringIO()
        with lang('en'), mock.patch.object(home_devices, 'ask', return_value=view(udp_delay=31)), redirect_stdout(out):
            container.main(ENV, ['steps'])
        self.assertIn('delay 31 ms', out.getvalue().splitlines()[-1])


class PageTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(lang('en'))
        self.view, self.now = view(), 0.0
        self.settings = dict(container.gateway_settings(ENV), banks=False)
        self.open()

    def open(self, allowed=('127.0.0.0/8',), inside='127.0.0.1'):
        self.page = home_page.Page(lambda: self.view, self.settings, allowed, '192.168.1.250', 0, host='127.0.0.1', inside=inside,
                                   clock=lambda: self.now)
        thread = threading.Thread(target=self.page.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(self.page.close)

    def get(self, path='/', host='192.168.1.250', method='GET'):
        self.now += 2                           # What the gateway knows is asked again.
        connection = http.client.HTTPConnection('127.0.0.1', self.page.server_address[1], timeout=10)
        self.addCleanup(connection.close)
        connection.request(method, path, headers={'Host': host})
        reply = connection.getresponse()
        return reply.status, reply.read().decode('utf-8', 'replace'), reply.headers

    def fetch_pictures(self):
        return [self.get(path, host)[0] for path, host in ((home_page.ROUTER, profile.INSIDE), (home_page.NAMES, profile.INSIDE_NAME))]

    def test_a_device_whose_router_is_another_one_is_told_so(self):
        status, text, headers = self.get()
        self.assertEqual(status, 200)
        self.assertIn('Checking this device', text)
        self.assertIn(f'<img src="http://{profile.INSIDE}{home_page.ROUTER}"', text)
        self.assertNotIn('<script', text)
        self.assertNotRegex(text, '<(?:form|button|input|a) ')
        self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.now += home_page.PATIENCE
        text = self.get()[1]
        self.assertIn('does not go through the VPN', text)
        self.assertIn('Enter the gateway 192.168.1.250', text)

    def test_the_pictures_are_the_proof(self):
        self.get()
        self.assertEqual(self.fetch_pictures(), [200, 200])
        text = self.get()[1]
        self.assertIn('This device goes through the VPN, country: Germany.', text)
        self.assertIn('Delay: 48 ms.', text)
        self.assertNotIn('Secure DNS', text)
        self.now += home_page.PROOF + 1         # An old proof is none.
        self.get()
        self.now += home_page.PATIENCE
        self.assertIn('does not go through the VPN', self.get()[1])

    def test_a_device_that_asks_somebody_else_for_names_hears_of_it(self):
        self.get()
        self.assertEqual(self.get(home_page.ROUTER, profile.INSIDE)[0], 200)
        self.assertEqual(self.get(home_page.NAMES, profile.INSIDE)[0], 404)       # Without the name it proves nothing.
        self.now += home_page.PATIENCE
        text = self.get()[1]
        self.assertIn('goes through the VPN, country', text)
        self.assertIn('Secure DNS', text)

    def test_a_picture_from_the_outer_address_proves_nothing(self):
        self.open(inside='198.18.0.1')
        self.assertEqual(self.fetch_pictures(), [404, 404])

    def test_a_strange_device_gets_no_answer(self):
        self.open(allowed=('192.168.1.0/24',))
        with self.assertRaises((http.client.HTTPException, OSError)):
            self.get()

    def test_nothing_else_is_there(self):
        self.assertEqual(self.get('/status')[0], 404)
        self.assertEqual(self.get('/', method='HEAD')[1], '')
        self.assertEqual(self.get('/', method='POST')[0], 501)
        self.page._view = mock.Mock(side_effect=RuntimeError('between two cores'))
        self.assertEqual(self.get()[0], 503)

    def test_what_each_device_is_told(self):
        def said(address, *, router=True, names=True, waiting=False, **changes):
            return home_page.answer(view(**changes), self.settings, address, '192.168.1.250', router=router, names=names, waiting=waiting)
        console, kid, direct, tv = (f'192.168.1.{end}' for end in (50, 60, 70, 80))
        down = dict(phase='reconnecting', country=None, delay=None)
        self.assertEqual(said(console)[0], 'good')
        self.assertIn('closed, and nothing goes past the VPN', said(console, **down)[1])
        self.assertIn('In a few seconds', said(tv, **down)[1])
        self.assertIn('goes online directly, without the VPN', said(tv, **down, spared=True)[1])
        self.assertIn('nothing goes past the VPN', said(console, **down, spared=True)[1])
        self.assertIn('PW_VPN_DIRECT_DEVICES', said(direct)[1])
        self.assertIn('closed for now', said(kid, kids=0)[1])
        self.assertTrue(any('Kids mode is on' in line for line in said(kid)[2]))
        self.settings['banks'] = True
        self.assertTrue(any('Banks' in line for line in said(console)[2]))
        self.settings['when_down'] = 'direct'
        self.assertIn('goes online directly', said(console, **down)[1])


if __name__ == '__main__':
    unittest.main()
