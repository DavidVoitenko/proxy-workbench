"""The gateway for the home as its people meet it: the wall in two forms, the page of a device, the list of devices."""
from contextlib import redirect_stderr, redirect_stdout
import http.client
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import math
import os
from pathlib import Path
import re
from types import SimpleNamespace
import socketserver
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import controller, runtime, runtime_apart
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import home, rules
from proxy_workbench.vpn import container, home_devices, home_page

CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


ENV = {'PW_VPN_MODE': 'gateway', 'PW_NET_ADDRESS': '192.168.1.250', 'PW_NET_SUBNET': '192.168.1.0/24',
       'PW_NET_ROUTER': '192.168.1.1', 'PW_VPN_DEVICES': '192.168.1.50 192.168.1.60', 'PW_VPN_DIRECT_DEVICES': '192.168.1.70',
       'PW_VPN_DIRECT_WHEN_DOWN': '192.168.1.80', 'PW_VPN_KIDS': '192.168.1.60', 'PW_VPN_BLOCK_ADS': 'yes'}


def view(**changes):
    return dict(dict(phase='connected', country='DE', delay=48, udp='pass', udp_delay=None, spared=False, card=False, tells=True, ads=9,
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


class ApartTests(unittest.TestCase):
    """The end of a direct time, with the real controller and an imagined list of connections."""

    def setUp(self):
        test = self
        self.chains = dict(a=('DIRECT', 'Spare'), b=('DIRECT', 'Spare-Plain'), c=('One', 'Auto', 'Open', 'Spare'),
                           d=('DIRECT',), e=('One', 'Open'))
        self.log, self.late, self.fails = [], {}, False

        class Core(controller.Controller):
            def __init__(self):
                pass

            def connections(self):
                return [controller.Connection(name, chain) for name, chain in test.chains.items()]

            def close_rows(self, idents):
                if test.fails:
                    raise UnblockError('controller_unavailable')
                for ident in idents:
                    del test.chains[ident]
                test.chains.update(test.late)       # Somebody was still dialling.
                test.late = {}

            def select(self, group, name):
                test.log.append((group, name))

        class Session(runtime_apart.Apart):
            _spared, _spare_at, _direct_names, _tidy, _state, _op = False, None, False, 0.0, 'no_node', threading.RLock()
            _groups = dict.fromkeys(('Open', 'Spare', 'Spare-Plain'))
            open = False

            def _fail_open(self):
                return self.open

            def gate(self, wide):
                test.log.append(wide)
                return 0.0
        self.session, self.core = Session(), SimpleNamespace(controller=Core())

    def test_everything_that_went_directly_ends_with_the_direct_time(self):
        self.session._begin_spare(self.core)
        self.assertTrue(self.session.spared)
        self.session._direct_names, self.late = False, dict(f=('DIRECT', 'Spare'))     # As after the new document.
        self.session._end_spare(self.core)
        self.assertEqual(sorted(self.chains), ['c', 'd', 'e'])
        self.assertEqual(self.log[-3:], [('Spare', 'Open'), ('Spare-Plain', 'REJECT'), True])
        self.session._state, self.chains['g'] = 'on', ('DIRECT', 'Spare')               # A dial that took its time.
        self.session._tend_spare(self.core)
        self.assertNotIn('g', self.chains)

    def test_the_wall_waits_for_a_new_resolver_and_for_the_last_connection(self):
        self.session._begin_spare(self.core)
        self.session._end_spare(self.core)
        self.assertNotIn(True, self.log)                    # The old resolver may still hold a direct connection.
        self.session._state = 'on'
        self.session._tend_spare(self.core)
        self.assertNotIn(True, self.log)
        self.session._state, self.session._direct_names, self.fails = 'no_node', False, True
        self.chains['b'] = ('DIRECT', 'Spare-Plain')
        with self.assertRaises(UnblockError):
            self.session._end_spare(self.core)
        self.assertNotIn(True, self.log)
        self.fails = False
        self.session._end_spare(self.core)                  # The next look for a server comes here again.
        self.assertNotIn('b', self.chains)
        self.assertEqual(self.log[-1], True)

    def test_where_everybody_goes_directly_a_late_connection_is_closed_too(self):
        self.session.open, self.session._groups = True, dict(Open=None)
        self.session._begin_spare(self.core)
        self.chains['f'] = ('DIRECT', 'Open')
        self.session._end_spare(self.core)
        self.assertNotIn('f', self.chains)
        self.session._state, self.chains['g'] = 'on', ('DIRECT', 'Open')
        self.session._tend_spare(self.core)
        self.assertNotIn('g', self.chains)
        self.assertEqual(self.log, [])


@unittest.skipUnless(CORE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with the pinned core')
class RealNamesTests(unittest.TestCase):
    """The real session and the real core on 127.0.0.1, only without the adapter. The resolver is asked over HTTP, which keeps
    its connection open like HTTPS does."""

    def resolver(self):
        asked = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def do_GET(self):
                text = self.path.partition('dns=')[2]
                query = base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))
                asked.append(query[12:-4])
                known = query[-4:-2] == b'\0\1'
                body = (query[:2] + b'\x81\x80\0\1' + (b'\0\1' if known else b'\0\0') + bytes(4) + query[12:]
                        + (b'\xc0\x0c\0\1\0\1\0\0\0\0\0\4\x7f\0\0\1' if known else b''))
                self.send_response(200)
                self.send_header('Content-Type', 'application/dns-message')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        class Web(ThreadingHTTPServer):
            daemon_threads, server_bind = True, socketserver.TCPServer.server_bind
        web = Web(('127.0.0.1', 0), Handler)
        threading.Thread(target=web.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        return web.server_address[1], asked

    def until(self, check, seconds=40):
        end = time.monotonic() + seconds
        while not check():
            self.assertLess(time.monotonic(), end, 'nothing happened in time')
            time.sleep(.03)

    def test_no_name_is_asked_directly_once_a_server_is_back(self):
        from tests.unblock.connection.test_unblock_recovery import CLOSED, PASSING, Line
        from tests.unblock.nodes.test_unblock_profile import Socks, ask, node
        (near, directly), (far, through) = self.resolver(), self.resolver()
        tunnel = Socks('tunnel', relay={'127.0.0.1': far})          # What goes through the server ends at the other one.
        line = Line(tunnel.port)
        for item in (tunnel, line):
            self.addCleanup(item.close)
        names, gates = controller._free_port(), []

        def build(*args, **options):
            config = profile.build(*args, **options)
            config['tun'] = {'enable': False}
            config['dns'].update(listen=f'127.0.0.1:{names}', nameserver=[f'http://127.0.0.1:{near}/dns-query#Spare'])
            return config
        for name, value in (('_privileged', lambda: True), ('_near_dns', lambda: ()), ('_past_the_adapter', lambda _on: None)):
            self.enterContext(mock.patch.object(runtime, name, value))
        self.enterContext(mock.patch.object(runtime.Session, '_confirm', staticmethod(lambda core, _: core.controller.groups())))
        session = runtime.Session(Path(CORE), device=False, kill_switch=True, timing=runtime.Timing(
            tick=.05, probe=.3, retry=.05, timeout=2, failures=2, rescan=(.3,)))
        session._profile = SimpleNamespace(build=build, encode=profile.encode, Options=profile.Options)
        session._route = lambda: ['10.0.0.2']
        session.gate = lambda wide: gates.append(wide) or 0.0
        self.addCleanup(session.stop)
        state = session.start([node('socks5', 'tunnel', '127.0.0.1', line.port)], profile.Options(
            tun=True, gateway=True, platform='linux', direct_when_down=('192.168.1.80',), local_apps=('x',),
            test_url='http://check.example/generate_204'))
        self.assertEqual(state['state'], 'on')
        self.assertEqual(ask(names, 'first.example', 1), '127.0.0.1')
        self.assertEqual((len(through) > 0, directly), (True, []))
        line.mode = CLOSED
        self.until(lambda: session.spared)
        self.until(lambda: directly or not ask_quietly(ask, names, 'second.example'))
        self.assertTrue(any(row.chain == ('DIRECT', 'Spare') for row in session._core.controller.connections()))
        line.mode, before = PASSING, len(gates)
        self.until(lambda: session.state()['state'] == 'on' and True in gates[before:])
        count, gone = len(directly), len(through)
        for number in range(10):
            self.assertEqual(ask(names, f'later{number}.example', 1), '127.0.0.1')
        self.assertEqual((len(directly) - count, len(through) - gone), (0, 10))
        self.assertFalse(any(row.chain[:1] == ('DIRECT',) for row in session._core.controller.connections()))


def ask_quietly(ask, port, name):
    try:
        return not ask(port, name, 1)
    except OSError:                             # The way has just changed.
        return False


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


    def test_what_the_container_stops_is_no_proof_of_the_vpn(self):
        found = home.Home(None, 'folder')
        for end, way in ((50, 'Stopped'), (51, 'Open[REJECT]'), (52, 'Spare-Plain[REJECT]'), (53, 'Spare-Plain[DIRECT]'),
                         (54, 'Desync'), (55, 'Spare[One]'), (56, 'One')):
            found.arrived(controller._visit(f'[TCP] 192.168.1.{end}:50000 --> site.example:80 match DstPort(80/81) using {way}'))
        ways = {row['address'][-2:]: next(way for way in home.WAYS if row[way] is not None) for row in found.seen.rows()}
        self.assertEqual(ways, {'50': 'refused', '51': 'refused', '52': 'refused', '53': 'direct', '54': 'direct', '55': 'vpn',
                                '56': 'vpn'})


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

    def pictures(self):
        """The two addresses in the page, with the word that only this page knows."""
        found = re.findall(r'<img src="http://([^/"]+)([^"]+)"', self.get()[1])
        self.assertEqual([host for host, _ in found], [profile.INSIDE, profile.INSIDE_NAME])
        return found[0][1], found[1][1]

    def fetch_pictures(self):
        router, names = self.pictures()
        return [self.get(router, self.page.inside)[0], self.get(names, profile.INSIDE_NAME)[0]]

    def test_a_device_whose_router_is_another_one_is_told_so(self):
        status, text, headers = self.get()
        self.assertEqual(status, 200)
        self.assertIn('Checking this device', text)
        self.assertIn(f'<img src="http://{profile.INSIDE}{home_page.ROUTER}?', text)
        self.assertNotIn('<script', text)
        self.assertNotRegex(text, '<(?:form|button|input|a) ')
        self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.now += home_page.PATIENCE
        text = self.get()[1]
        self.assertIn('does not go through the VPN', text)
        self.assertIn('Enter the gateway 192.168.1.250', text)

    def test_success_card_needs_both_proofs_and_a_working_vpn(self):
        def card():
            return '<figure' in self.get()[1]

        self.assertFalse(card())
        router, names = self.pictures()
        self.get(router, self.page.inside)
        self.assertFalse(card())
        self.get(names, profile.INSIDE_NAME)
        text = self.get()[1]
        self.assertIn('<figure', text)
        self.assertIn('VPN is working', text)
        self.assertEqual(text.count('<li>'), 3)
        figure = re.search(r'<figure>.*?</figure>', text, re.S).group(0)
        self.assertIn('<svg', figure)
        self.assertIn('aria-hidden="true"', figure)
        self.assertNotIn('http://', figure)
        self.assertNotIn('https://', figure)
        self.assertNotIn('127.0.0.1', figure)
        with lang('ru'):
            self.assertIn('VPN работает', self.get()[1])
        self.settings['kid_devices'] = ('127.0.0.1/32',)
        self.view['kids'] = 0
        self.assertFalse(card())
        self.settings['kid_devices'] = ('192.168.1.60/32',)
        self.view['kids'] = 7
        self.settings['direct_devices'] = ('127.0.0.1/32',)
        self.assertFalse(card())
        self.settings['direct_devices'] = ()
        self.view['phase'] = 'blocked'
        self.assertFalse(card())
        self.view['phase'] = 'connected'
        self.now += home_page.PROOF + 1
        self.assertFalse(card())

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
        router, names = self.pictures()
        self.assertEqual(self.get(router, self.page.inside)[0], 200)
        self.assertEqual(self.get(names, self.page.inside)[0], 404)     # Without the name it proves nothing.
        self.now += home_page.PATIENCE
        text = self.get()[1]
        self.assertIn('goes through the VPN, country', text)
        self.assertIn('Secure DNS', text)

    def test_a_picture_from_the_outer_address_proves_nothing(self):
        self.open(inside='198.18.0.1')
        self.assertEqual(self.fetch_pictures(), [404, 404])

    def test_a_website_learns_nothing_here(self):
        """A name that a site has pointed at the gateway, and a picture that a site shows."""
        router, names = self.pictures()
        for host in ('evil.example', 'evil.example:80', '192.168.1.250.evil.example', ''):
            for path in ('/', router, names):
                status, text, _ = self.get(path, host)
                self.assertEqual((status, text), (404, '404'), (host, path))
        for path in (home_page.ROUTER, home_page.NAMES, home_page.ROUTER + '?' + '0' * 24):
            for host in (self.page.inside, profile.INSIDE_NAME):
                self.assertEqual(self.get(path, host)[0], 404, (host, path))
        self.assertNotEqual(self.page.word('192.168.1.50'), self.page.word('192.168.1.51'))
        for host in ('192.168.1.250', '192.168.1.250:80', self.page.inside, profile.INSIDE_NAME.upper()):
            self.assertEqual(self.get('/', host)[0], 200, host)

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
        # The core goes on without a server, and this device goes past it. Only names are not answered.
        _, headline, more = said(direct, **down, card=True)
        self.assertIn('goes directly, past the VPN', headline)
        self.assertIn('no questions for names', more[0])
        self.assertEqual(said(direct, **down, spared=True, card=True)[2], [])
        self.assertIn('nothing goes past the VPN', said(direct, **down)[1])          # No core, no way.
        self.assertIn('closed for now', said(kid, kids=0)[1])
        self.settings['direct_devices'] += ('192.168.1.60/32',)
        self.assertIn('closed for now', said(kid, **down, kids=0, card=True)[1])
        self.settings['direct_devices'] = self.settings['direct_devices'][:-1]
        self.assertTrue(any('Kids mode is on' in line for line in said(kid)[2]))
        self.settings['banks'] = True
        line = next(line for line in said(console)[2] if 'Banks' in line)
        for word in ('payment services', 'seller accounts', 'state services', 'real address'):
            self.assertIn(word, line)
        self.settings['when_down'] = 'direct'
        self.assertIn('goes online directly', said(console, **down)[1])


if __name__ == '__main__':
    unittest.main()
