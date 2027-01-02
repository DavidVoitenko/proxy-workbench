"""What the VPN is for: the rules of the phone, the measurements, and a choice that stays without weakening anything."""
from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.quality import loss as service_loss, purpose as service_purpose
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.datagram_port import ECHOES, Port, Server
from tests.unblock.service.test_unblock_service import link, until

ENGINE = Path(__file__).resolve().parents[3] / 'native/android-vpn/engine'


class RuleTests(unittest.TestCase):
    """The limits and the order of `native/android-vpn/engine/task.go`."""

    def test_clean_and_defaults(self):
        self.assertEqual(service_purpose.clean(None), 'everything')
        self.assertEqual(service_purpose.clean(''), 'everything')
        for item in ('everything', 'video', 'calls', 'games', 'ai'):
            self.assertEqual(service_purpose.clean(item), item)
        self.assertEqual(service_purpose.clean(' CALLS '), 'calls')
        with self.assertRaises(UnblockError):
            service_purpose.clean('downloads')

    def test_fits_matches_android_task_go(self):
        # Video threshold: >= 2000 kbps
        self.assertFalse(service_purpose.fits('video', kbps=1999))
        self.assertTrue(service_purpose.fits('video', kbps=2000))
        # Calls threshold: udp <= 250, spread <= 80, loss <= 5
        self.assertTrue(service_purpose.fits('calls', udp_ms=250, spread_ms=80, loss_pct=5))
        self.assertFalse(service_purpose.fits('calls', udp_ms=251, spread_ms=10, loss_pct=0))
        self.assertFalse(service_purpose.fits('calls', udp_ms=50, spread_ms=81, loss_pct=0))
        self.assertFalse(service_purpose.fits('calls', udp_ms=50, spread_ms=10, loss_pct=6))
        self.assertFalse(service_purpose.fits('calls', udp_ms=0, spread_ms=0, loss_pct=0))
        # Games threshold: udp <= 180, spread <= 60, loss <= 5
        self.assertTrue(service_purpose.fits('games', udp_ms=180, spread_ms=60, loss_pct=5))
        self.assertFalse(service_purpose.fits('games', udp_ms=181, spread_ms=10, loss_pct=0))
        self.assertFalse(service_purpose.fits('games', udp_ms=50, spread_ms=61, loss_pct=0))
        self.assertFalse(service_purpose.fits('games', udp_ms=50, spread_ms=10, loss_pct=6))
        # Unknown loss (-1) matches Go taskFits (<= 5 is True)
        self.assertTrue(service_purpose.fits('calls', udp_ms=50, spread_ms=10, loss_pct=-1))

    def test_rank_video_unverified_85_pct_penalty(self):
        metrics = {
            'unv': dict(kbps=5000, udp_ms=0, spread_ms=-1, loss_pct=-1),  # effective 4250
            'ver': dict(kbps=4500, udp_ms=0, spread_ms=-1, loss_pct=-1),  # effective 4500
            'slow': dict(kbps=1000, udp_ms=0, spread_ms=-1, loss_pct=-1),
        }
        ordered, matched = service_purpose.rank_candidates(
            'video', ['slow', 'unv', 'ver'], metrics, unverified_fn=lambda x: x == 'unv',
        )
        self.assertTrue(matched)
        self.assertEqual(ordered, ['ver', 'unv', 'slow'])

    def test_rank_calls_vs_games_spread_weight_and_loss_penalty(self):
        # a: udp=50, spread=40, loss=0 -> calls score = 50 + 80 = 130; games score = 50 + 40 = 90
        # b: udp=80, spread=10, loss=0 -> calls score = 80 + 20 = 100; games score = 80 + 10 = 90
        # tie-break for games on equal score=90: loss(0==0), then udp(50 < 80) -> a wins for games, b wins for calls!
        metrics = {
            'a': dict(kbps=0, udp_ms=50, spread_ms=40, loss_pct=0),
            'b': dict(kbps=0, udp_ms=80, spread_ms=10, loss_pct=0),
            'lossy': dict(kbps=0, udp_ms=40, spread_ms=5, loss_pct=4),  # penalty +60
        }
        calls_ord, matched = service_purpose.rank_candidates('calls', ['a', 'b', 'lossy'], metrics)
        self.assertTrue(matched)
        self.assertEqual(calls_ord[0], 'b')
        games_ord, matched = service_purpose.rank_candidates('games', ['a', 'b', 'lossy'], metrics)
        self.assertTrue(matched)
        self.assertEqual(games_ord[0], 'a')

    def test_unverified_udp_penalty_and_fallback(self):
        metrics = {
            'unv': dict(kbps=0, udp_ms=40, spread_ms=5, loss_pct=0),  # +120 => 170
            'ver': dict(kbps=0, udp_ms=100, spread_ms=5, loss_pct=0),  # 110
        }
        ordered, matched = service_purpose.rank_candidates(
            'calls', ['unv', 'ver'], metrics, unverified_fn=lambda x: x == 'unv',
        )
        self.assertTrue(matched)
        self.assertEqual(ordered, ['ver', 'unv'])

        # Fallback when nothing fits preserves order and returns matched=False.
        bad = {'x': dict(kbps=500, udp_ms=0, spread_ms=-1, loss_pct=100), 'y': dict(kbps=800, udp_ms=0, spread_ms=-1, loss_pct=100)}
        ordered, matched = service_purpose.rank_candidates('video', ['x', 'y'], bad)
        self.assertFalse(matched)
        self.assertEqual(ordered, ['x', 'y'])

    def test_the_numbers_are_those_of_the_phone(self):
        text = ''.join((ENGINE / name).read_text(encoding='utf-8') for name in ('task.go', 'loss.go'))

        def go(name):
            return re.search(rf'^\t{name}\s*=\s*(.+?)(?:\s*//.*)?$', text, re.M)[1]
        for name, value in dict(
                taskCandidates='TASK_CANDIDATES', taskVideoMinKbps='TASK_VIDEO_MIN_KBPS', taskCallsMaxMs='TASK_CALLS_MAX_MS',
                taskCallsMaxSpread='TASK_CALLS_MAX_SPREAD', taskGamesMaxMs='TASK_GAMES_MAX_MS', taskGamesMaxSpread='TASK_GAMES_MAX_SPREAD',
                lossFairMax='TASK_CALLS_MAX_LOSS', lossPenaltyPerPct='LOSS_PENALTY_PER_PCT', lossQuickProbes='TASK_UDP_PROBES').items():
            self.assertEqual(int(go(name)), getattr(service_purpose, value), name)
        for name, value in dict(lossQuickWindow='TASK_UDP_WINDOW', lossQuickStep='TASK_UDP_STEP', lossQuickTail='TASK_UDP_TAIL').items():
            self.assertEqual(int(go(name).partition(' *')[0]) / 1000, getattr(service_purpose, value), name)
        self.assertEqual((go('taskVideoBytes'), go('taskVideoWait')), ('int64(1_000_000)', '4 * time.Second'))

    def test_one_late_answer_does_not_count(self):
        found = service_loss.summarize_loss(8, [10, 12, 13, 14, 15, 16, 18, 999])
        self.assertEqual((found['ok'], found['spread_ms'], found['loss_pct']), (True, 8, 0))


class MeasureTests(unittest.TestCase):
    def site(self, size, pause=0.0, status=200):
        case = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                case.asked.append((self.path, self.headers.get('Range')))
                self.send_response(status)
                self.send_header('Content-Length', str(size))
                self.end_headers()
                try:
                    for _ in range(0, size, 16384):
                        self.wfile.write(b'x' * 16384)
                        time.sleep(pause)
                except OSError:
                    pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.asked = getattr(self, 'asked', [])
        return f'http://127.0.0.1:{server.server_address[1]}'

    def test_the_speed_of_a_short_download(self):
        quick = service_purpose.measure_video(None, sources=((self.site(1 << 20) + '/down?bytes={bytes}', False),))
        slow = service_purpose.measure_video(None, sources=((self.site(1 << 20, .1) + '/part', True),), timeout=1.5)
        self.assertGreater(quick, slow)
        self.assertTrue(300 < slow < 2500, slow)            # 16 KB each tenth of a second, and the first ones at once.
        self.assertEqual(self.asked, [('/down?bytes=1000000', None), ('/part', 'bytes=0-999999')])

    def test_never_more_than_a_megabyte(self):
        reply = SimpleNamespace(iter_raw=lambda chunk_size: iter([b'x' * 400_000] * 100))
        with mock.patch.object(service_purpose, 'kilobits', lambda got, took: got):
            self.assertEqual(service_purpose._rate(reply, 1_000_000, 0, time.monotonic() + 60), 1_000_000)

    def test_a_site_that_refuses(self):
        bad, good = self.site(1 << 20, status=403), self.site(1 << 20)
        self.assertGreater(service_purpose.measure_video(None, sources=((bad, True), (good, True))), 0)
        self.assertEqual(service_purpose.measure_video(None, sources=((bad, True),)), 0)
        self.assertEqual(service_purpose.measure_video('http://guest:guest@127.0.0.1:9', sources=((good, True),), timeout=1), 0)
        self.assertEqual(service_purpose.measure_video(None, sources=((self.site(20_000), True),)), 0, 'a few bytes say nothing')

    def test_datagrams_of_a_candidate_go_through_the_candidate(self):
        from proxy_workbench.unblock.service.quality.test_call import own_line
        port, other = Port(self), Server(lose=0)
        line = own_line()
        self.addCleanup(line.close)
        port.lines[line.getsockname()[1]] = other
        found = service_purpose.measure_udp(port.number, login=('guest', 'guest'), line=line, echoes=ECHOES)
        self.assertEqual((found['loss_pct'], bool(other.asked), port.server.asked), (0, True, []))
        self.assertNotEqual(line.fileno(), -1, 'the caller closes it')

    def test_a_server_that_has_to_open_its_own_line_first(self):
        """Over TCP the first question waits for the greeting. As on the phone it goes ahead and is not counted."""
        found = service_purpose.measure_udp(Port(self, Server(greets=.5)).number, echoes=ECHOES)
        self.assertEqual(found['loss_pct'], 0)
        self.assertLess(found['udp_ms'], 250)
        without = service_loss.probe_loss(Port(self, Server(greets=.5)).number, echoes=ECHOES, probes=10, window=1.2, interval=.06)
        self.assertGreater(without['spread_ms'], 250, 'this is what the first question is for')

    def test_a_busy_computer_is_no_uneven_server(self):
        rows = dict(busy=[dict(udp_ms=40, spread_ms=90, loss_pct=0), dict(udp_ms=42, spread_ms=4, loss_pct=0)],
                    uneven=[dict(udp_ms=40, spread_ms=90, loss_pct=0), dict(udp_ms=41, spread_ms=95, loss_pct=10)],
                    even=[dict(udp_ms=40, spread_ms=3, loss_pct=0)], dead=[dict(udp_ms=0, spread_ms=-1, loss_pct=100)])
        nodes = [SimpleNamespace(key=name * 16, name=name) for name in rows]
        session = SimpleNamespace(beside=lambda ways, ask, lines: ask([(way, 1080, way[0].name, 'guest') for way in ways]))
        with mock.patch.object(service_purpose, 'measure_udp', lambda port, login, line: rows[login[0]].pop(0)):
            found = service_purpose._compare(session, 'calls', nodes)
        self.assertEqual({name: tuple(found[(name * 16)[:16]].values()) for name in rows}, dict(
            busy=(40, 4, 0), uneven=(40, 90, 5), even=(40, 3, 0), dead=(0, -1, 100)))

    def test_a_server_without_datagrams(self):
        self.assertEqual(service_purpose.measure_udp(Port(self, Server(passes=False)).number, echoes=ECHOES),
                         dict(udp_ms=0, spread_ms=-1, loss_pct=100))
        self.assertEqual(service_purpose.measure_udp(9, echoes=ECHOES), dict(udp_ms=0, spread_ms=-1, loss_pct=-1))


class Session(base.Session):
    """The fake session with candidates beside it, and a server that can be preferred."""
    numbers, metered = {}, None             # Name -> what a measurement would find there.

    def __init__(self, *args):
        super().__init__(*args)
        self.visits, self.places, self.offer, self.dismissed, self.suits = [], [], None, 0, None

    def settle(self):
        super().settle()
        if self.suits in self.nodes and not self.chosen:        # As the real one: see `runtime_faster`.
            self.now = self.suits

    def beside(self, ways, ask, lines=None):
        self.visits.append([way[0].name for way in ways])
        return {way[0].key[:16]: self.numbers[way[0].name] for way in ways}

    def prefer(self, places):
        self.places.append({next(node.name for node in self.nodes if node.key[:16] == ident): place for ident, place in places.items()})
        if places:
            best = min(places, key=places.get)
            self.now = self.suits = next(node for node in self.nodes if node.key[:16] == best)
        return True

    def state(self):
        return dict(super().state(), metered=self.metered)

    def faster_offer(self):
        return self.offer

    def dismiss_faster(self):
        self.offer, self.dismissed = None, self.dismissed + 1

    def take_faster(self, ident):
        self.offer = None
        return self.prefer({ident: 1})


class ChoiceTests(base.Case):
    """The whole service with a fake session."""

    def setUp(self):
        self.enterContext(mock.patch.object(base, 'Session', Session))
        super().setUp()
        self.enterContext(mock.patch.object(base.Session, 'alive', {'A', 'B', 'C'}))
        self.enterContext(mock.patch.object(base.Session, 'numbers', dict(
            A=dict(kbps=900, udp_ms=20, spread_ms=5, loss_pct=40), B=dict(kbps=9000, udp_ms=300, spread_ms=5, loss_pct=0),
            C=dict(kbps=3000, udp_ms=60, spread_ms=9, loss_pct=0))))
        self.talks = False

        async def talking():
            return self.talks
        self.service.truth.talking = talking

    def connect(self, **wishes):
        self.ok('add', text='\n'.join(link(name, number) for number, name in enumerate('ABC', 1)))
        self.ok('start', mode='all', **wishes)
        until(lambda: self.view()['phase'] == 'connected' and self.service.connection.steady())
        return self.sessions[-1]

    def page(self):
        return self.ok('state')['truth']['purpose']

    def name(self):
        return self.view()['current']['name']

    def test_without_a_choice_nobody_is_asked(self):
        session = self.connect()
        time.sleep(2.5)
        self.assertEqual((session.visits, session.places), ([], []))
        self.assertEqual(self.page(), dict(purpose='everything', busy=False, matched=None, note=None, numbers=None, faster_auto=False))

    def test_each_choice_has_its_server(self):
        session = self.connect()
        for purpose, name in (('video', 'B'), ('calls', 'C'), ('games', 'C')):
            row = self.job('purpose.apply', purpose=purpose)
            self.assertEqual((row['state'], row['result']['matched'], self.name()), ('done', True, name), row)
            self.assertEqual({key: self.page()[key] for key in ('purpose', 'matched', 'note')}, dict(purpose=purpose, matched=True, note=None))
            self.assertEqual(self.page()['numbers'], session.numbers[name])
        self.assertEqual(session.places[0], dict(B=1, C=2))
        self.ok('purpose.set', purpose='everything')
        self.assertEqual((session.places[-1], self.name()), ({}, 'C'), 'nothing is cut off')
        self.assertEqual(self.service.private.get('purpose'), None)

    def test_the_next_connection_follows_the_saved_choice(self):
        self.ok('purpose.set', purpose='calls')
        session = self.connect()
        until(lambda: session.places == [dict(C=1)])
        until(lambda: self.page()['matched'] is True)
        time.sleep(2.5)
        self.assertEqual(len(session.visits), 1, 'once for a connection')

    def test_nobody_fits(self):
        self.enterContext(mock.patch.object(base.Session, 'numbers', {name: dict(kbps=5, udp_ms=0, spread_ms=-1, loss_pct=100) for name in 'ABC'}))
        session = self.connect()
        before = self.name()
        result = self.job('purpose.apply', purpose='games')['result']
        self.assertEqual((result['matched'], result['note'], self.name(), session.places), (False, 'fallback', before, [{}]))
        self.assertEqual((self.page()['matched'], self.page()['note']), (False, 'fallback'))

    def test_who_is_held_stays(self):
        session = self.connect()
        self.ok('select', id=next(row['id'] for row in self.ok('state')['nodes'] if row['name'] == 'A'))
        until(lambda: session.chosen)
        result = self.job('purpose.apply', purpose='calls')['result']
        self.assertEqual((result['note'], self.name(), session.visits, session.places), ('held', 'A', [], []))
        self.assertEqual(self.page()['note'], 'held')

    def test_ai_goes_where_most_services_open(self):
        from proxy_workbench.unblock.service import sites as service_sites
        session, asked = self.connect(), []
        session.beside = lambda ways, ask, lines=None: ask([(way, 1080, way[0].name, 'guest') for way in ways])
        closed = dict(A=('claude.ai', 'chatgpt.com'), B=('claude.ai',), C=('claude.ai', 'chatgpt.com', 'grok.com'))

        async def visits(network, sites, timeout):
            name, _ = network._login
            asked.append((name, len(sites)))
            return {site: 'site_country' if site in closed[name] else None for site in sites}
        with mock.patch.object(service_sites, 'visits', visits):
            result = self.job('purpose.apply', purpose='ai')['result']
            self.assertEqual((result['matched'], self.name(), sorted(asked)), (True, 'B', [('A', 9), ('B', 9), ('C', 9)]))
            self.assertEqual(self.page()['numbers'], dict(opened=8, asked=9))
            # Who has named his services in the settings is asked about these only.
            self.service.connection.settings['must_open'] = ['chatgpt.com', 'example.org']
            asked.clear()
            self.assertEqual(self.job('purpose.apply', purpose='ai')['result']['matched'], True)
            self.assertEqual((sorted(asked), self.name()), ([('A', 1), ('B', 1), ('C', 1)], 'B'))
            closed['B'] += 'chatgpt.com',
            result = self.job('purpose.apply', purpose='ai')['result']
            self.assertEqual((result['matched'], result['note'], self.name()), (False, 'fallback', 'B'))

    def test_why_this_one_does_not_fit(self):
        session = self.connect()
        self.job('purpose.apply', purpose='calls')
        session.suits = None
        session.now = next(node for node in session.nodes if node.name == 'A')      # C has died, and B did not fit either.
        self.assertEqual((self.page()['matched'], self.page()['note']), (False, 'another'))
        ident = next(row['id'] for row in self.ok('state')['nodes'] if row['name'] == 'A')
        self.ok('select', id=ident)
        self.assertEqual((self.page()['matched'], self.page()['note']), (None, 'held'), 'nobody has died, the person has chosen')

    def test_an_order_of_the_person_stays(self):
        session = self.connect(strategy='fallback')
        self.assertEqual(self.job('purpose.apply', purpose='calls')['result']['note'], 'held')
        self.assertEqual(session.visits, [])

    def test_where_every_megabyte_costs(self):
        self.enterContext(mock.patch.object(base.Session, 'metered', True))
        session = self.connect()
        self.assertEqual((self.job('purpose.apply', purpose='video')['result']['note'], session.visits), ('metered', []))
        self.assertEqual(self.page()['matched'], None)
        self.assertEqual(self.job('purpose.apply', purpose='calls')['result']['matched'], True, 'a few questions cost nothing')

    def later(self, seconds):
        """The clock of the choice goes on by so many seconds."""
        self.service.truth.chosen.at -= seconds

    def test_a_talk_is_not_cut_by_a_new_connection(self):
        self.talks = True
        self.ok('purpose.set', purpose='calls')
        session = self.connect()
        until(lambda: self.page()['note'] == 'talking')
        self.assertEqual((session.places, self.name() != 'C'), ([], True))
        self.later(31)
        time.sleep(2.5)
        self.assertEqual((session.places, self.page()['note']), ([], 'talking'))
        self.talks = False
        self.later(31)
        until(lambda: self.name() == 'C')
        self.assertEqual(len(session.visits), 1, 'the servers were known already')
        self.talks = True
        self.ok('purpose.set', purpose='games')
        self.assertEqual(self.job('purpose.apply', purpose='video')['result']['moved'], True, 'but a press is a press')

    def test_a_forbidden_country_never_gets_the_traffic(self):
        self.service.exits.lately = lambda node: SimpleNamespace(country={'A': 'DE', 'B': 'DE', 'C': 'FR'}[node.name])
        session = self.connect()
        self.ok('save_options', avoid_countries=['FR'])
        result = self.job('purpose.apply', purpose='calls')['result']
        self.assertEqual((result['matched'], session.visits[-1]), (False, ['A', 'B']))

    def test_a_hidden_address_stays_hidden(self):
        """Only who has shown another address may be compared, as everywhere."""
        session = self.connect()
        asked = []

        async def proven(nodes, options, *, cached_address=False):
            asked.append(cached_address)
            return [node for node in nodes if node.name != 'C']
        with mock.patch.object(self.service.exits, 'needed', lambda settings: True), \
                mock.patch.object(self.service.connection, '_proven', proven):
            result = self.job('purpose.apply', purpose='calls')
        self.assertEqual((result['state'], asked, session.visits[-1]), ('done', [True], ['A', 'B']), result)

    def test_the_connection_changes_meanwhile(self):
        session, asked = self.connect(), []
        session.beside = lambda *args: asked.append(1)
        self.assertEqual(self.job('purpose.apply', purpose='calls')['result']['note'], 'changed')
        self.assertEqual(session.places, [])
        chosen = self.service.truth.chosen
        for vain, pause in ((1, 5), (2, 20), (3, 80), (4, 320), (9, 900)):      # It may have loaded something each time.
            chosen.vain = vain
            for later, wanted in ((pause - 1, None), (pause + 1, 'compare')):
                with mock.patch.object(service_purpose.time, 'monotonic', lambda now=chosen.at: now + later):
                    self.assertEqual(chosen.next(self.service, session, 'calls'), wanted, (vain, later))
        chosen.vain = 1
        self.later(6)
        until(lambda: len(asked) == 2)
        until(lambda: chosen.vain == 2)

    def test_what_held_the_server_ends(self):
        session = self.connect()
        ident = next(row['id'] for row in self.ok('state')['nodes'] if row['name'] == 'A')
        self.ok('select', id=ident)
        until(lambda: session.chosen)
        self.job('purpose.apply', purpose='calls')
        self.ok('select', id='auto')
        until(lambda: not session.chosen)
        self.later(6)
        until(lambda: self.name() == 'C')
        self.assertEqual(self.page()['matched'], True)

    def test_an_error_is_not_repeated_every_second(self):
        session, asked = self.connect(), []

        def broken(*args):
            asked.append(1)
            raise UnblockError('controller_failed')
        session.beside = broken
        self.assertEqual(self.job('purpose.apply', purpose='calls')['code'], 'controller_failed')
        time.sleep(2.5)
        self.assertEqual((len(asked), self.page()['busy'], self.page()['matched']), (1, False, None))

    def test_back_to_everything_while_the_connection_ends(self):
        session = self.connect()
        self.job('purpose.apply', purpose='calls')
        with mock.patch.object(session, 'prefer', side_effect=UnblockError('not_running')) as asked:
            self.assertEqual(self.ok('purpose.set', purpose='everything')['purpose']['purpose'], 'everything')
            self.assertEqual(self.job('purpose.apply', purpose='everything')['state'], 'done')
        self.assertEqual(asked.call_count, 2)
        self.assertIsNone(self.service.private.get('purpose'))

    def test_only_known_choices(self):
        for wrong in ('downloads', 5, None):
            self.assertFalse(self.act('purpose.set', purpose=wrong)['ok'])
        self.service.private.set(purpose='of a later version')
        self.assertEqual(self.page()['purpose'], 'everything')

    def test_a_better_one_is_looked_for_only_when_this_one_does_not_fit(self):
        session = self.connect()
        self.job('purpose.apply', purpose='calls')
        chosen = self.service.truth.chosen
        for later, fits, again in ((10, False, None), (901, False, 'compare'), (90000, True, None)):
            session.now = next(node for node in session.nodes if node.name == ('C' if fits else 'A'))
            with mock.patch.object(service_purpose.time, 'monotonic', lambda now=chosen.at: now + later):
                self.assertEqual(chosen.next(self.service, session, 'calls'), again, (later, fits))

    def test_a_faster_server(self):
        session = self.connect()
        ids = {node.name: node.key[:16] for node in session.nodes}
        before = self.name()
        session.offer = dict(id=ids['C'], name='C', current_kbps=900, spare_kbps=9000)
        self.assertEqual(self.ok('state')['truth']['faster'], session.offer)
        time.sleep(2.5)
        self.assertEqual((self.name(), session.offer is not None), (before, True), 'nothing changes by itself')
        self.ok('faster.dismiss')
        self.assertEqual((self.ok('state')['truth']['faster'], session.dismissed), (None, 1))
        self.assertEqual(self.job('faster.switch')['code'], 'no_working_node')
        session.offer = dict(id=ids['C'], name='C', current_kbps=900, spare_kbps=9000)
        self.assertEqual((self.job('faster.switch')['state'], self.name()), ('done', 'C'))

    def test_a_faster_server_by_itself_only_after_a_word_and_never_in_a_talk(self):
        session, self.talks = self.connect(), True
        ids = {node.name: node.key[:16] for node in session.nodes}
        self.ok('faster.auto', enabled=True)
        self.assertTrue(self.page()['faster_auto'])
        session.offer = dict(id=ids['B'], name='B', current_kbps=900, spare_kbps=9000)
        time.sleep(2.5)
        self.assertNotEqual(self.name(), 'B')
        self.talks = False
        until(lambda: self.name() == 'B')
        self.ok('faster.auto', enabled=False)
        self.assertEqual(self.service.private.get('faster_auto'), None)

    def test_a_faster_server_that_is_not_allowed_any_more(self):
        session = self.connect()
        ids = {node.name: node.key[:16] for node in session.nodes}
        session.offer = dict(id=ids['C'], name='C', current_kbps=900, spare_kbps=9000)
        self.service.exits.lately = lambda node: SimpleNamespace(country={'C': 'FR'}.get(node.name, 'DE'))
        self.ok('save_options', avoid_countries=['FR'])
        self.assertEqual(self.job('faster.switch')['code'], 'no_working_node')
        self.assertNotEqual(self.name(), 'C')
        self.assertIsNone(session.offer)


if __name__ == '__main__':
    unittest.main()
