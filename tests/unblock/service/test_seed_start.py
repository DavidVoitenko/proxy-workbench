"""First press via auto.start, with a simulated network and no system proxy."""
from __future__ import annotations

import asyncio
import random
import time
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import links, public_nodes, reliable, seed, signed_list
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import auto, reserve, sites, steps
from tests.unblock.nodes.test_reliable import node, packed, stamp
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_unblock_service import Session


class FirstPress(ladder.Case):
    def setUp(self):
        self.bundled = seed.nodes
        super().setUp()
        self.lists = []
        self.enterContext(mock.patch.object(auto.Auto, '_warm', lambda owner: None))
        self.enterContext(mock.patch.object(controller, 'Cores'))

    def test_ten_cold_starts_with_half_dead_and_no_download(self):
        # The real chooser dispatches a batch and stops on a usable reply. Advance only the simulated
        # network clock to each completion: a dead server costs four seconds if the search waits for it.
        now = 100.0
        clock = mock.Mock(wraps=time)
        clock.monotonic.side_effect = lambda: now
        original_start = Session.start
        delays, waves = {}, []

        def start(session, nodes, options):
            nonlocal now
            now += .45
            return original_start(session, nodes, options)

        def run(scan, nodes):
            nonlocal now
            waves.append(len(nodes))
            for begin in range(0, len(nodes), scan.parallel):
                batch = nodes[begin:begin + scan.parallel]
                at = now
                for item in sorted(batch, key=lambda n: delays[n.key]):
                    if scan.stopped():
                        return
                    delay = delays[item.key]
                    now = at + min(delay, scan.timeout)
                    code = None if delay < scan.timeout else 'site_unreachable'
                    scan.found(sites.Seen(item, dict.fromkeys(scan.sites, code), behind=not code))

        rng = random.Random(253)
        rows = [node(i) for i in range(24)]
        short = reliable.Snapshot(stamp(), tuple(rows))
        base = self.data
        seed_file = base / 'seed_servers.json'
        packed.write(packed.build({'barabama': rows}, shortlist=short, alive=list), seed_file)
        self.enterContext(mock.patch.object(seed, 'PATH', seed_file))
        seed._data.cache_clear()
        self.addCleanup(seed._data.cache_clear)
        self.enterContext(mock.patch.object(seed, 'nodes', self.bundled))
        self.enterContext(mock.patch.object(auto, 'time', clock))
        self.enterContext(mock.patch.object(Session, 'start', start))
        self.enterContext(mock.patch.object(sites.Sites, '_look', self.real_look))
        self.enterContext(mock.patch.object(sites, 'time', clock))
        self.enterContext(mock.patch.object(sites._Scan, 'run', run))
        elapsed = []
        for trial in range(10):
            self.service.close()
            self.data = base / f'install-{trial}'
            self.service = self.make()
            self.service.private.set(spread_seed=1 + trial)
            self.opens.clear()
            delays.clear()
            waves.clear()
            live = set(rng.sample(rows, len(rows) // 2))
            for item in rows:
                delays[item.key] = rng.uniform(.7, 2.45) if item in live else 8.0
                if item in live:
                    # The same endpoint works under both the original label and the robot's country flag.
                    self.opens.add(f'NL · {item.server}')
                    self.opens.add(f'{public_nodes._flag("NL")} {item.server}')
            reply = self.start(allow_public=True)
            self.assertEqual(reply.get('result'), dict(way='public'), reply)
            state = self.ok('state')
            self.assertEqual(state['session']['phase'], 'connected')
            self.assertIn(state['session']['current']['name'], self.opens)
            self.assertEqual(waves, [reliable.WAVE])
            self.assertTrue(state['session']['current']['name'].startswith(public_nodes._flag('NL') + ' '))
            self.assertEqual(len(state['nodes']), 1)
            elapsed.append(state['auto']['timings_ms']['total'])
        self.assertGreaterEqual(sum(0 < ms <= 3000 for ms in elapsed), 9, elapsed)
        self.assertFalse(self.adapter.writes)

    def test_short_release_selection_still_tries_other_protocols_in_the_same_wave(self):
        ranked = [node(i) for i in range(4)]
        alternate = node(510, kind='hysteria2')
        reserve_only = node(770, kind='hysteria2')
        found = {'barabama': [*ranked, alternate, *(node(i) for i in range(20, 40))],
                 'myappvpn-mobile': [reserve_only]}
        path = self.data / 'seed_servers.json'
        packed.write(packed.build(found, shortlist=reliable.Snapshot(stamp(), tuple(ranked)), alive=list), path)
        self.enterContext(mock.patch.object(seed, 'PATH', path))
        self.enterContext(mock.patch.object(seed, 'nodes', self.bundled))
        seed._data.cache_clear()
        self.addCleanup(seed._data.cache_clear)
        self.opens.add(next(item.name for item in seed.nodes() if item == alternate))
        self.assertEqual(self.start(allow_public=True).get('result'), dict(way='public'))
        waves = [row for row in self.asked if type(row) is list]
        self.assertEqual([len(wave) for wave in waves], [reliable.WAVE])
        self.assertTrue(any(item.server in name for name in waves[0] for item in ranked))
        self.assertFalse(any(reserve_only.server in name for name in waves[0]))
        self.assertEqual(len(self.ok('state')['nodes']), 1)

    def test_winner_dies_at_core_start_while_github_is_closed(self):
        rows = (node(32), node(33))
        self.opens.update(item.name for item in rows)
        attempts, start = [], Session.start

        def fragile(session, nodes, options):
            attempts.append([item.key for item in nodes])
            if len(attempts) == 1:
                raise UnblockError('no_working_node')
            return start(session, nodes, options)

        def one(found, nodes, sites, options, stopped, want, in_order=False):
            found.keep(nodes[0], dict.fromkeys(sites))
            return nodes[:1]

        with (mock.patch.object(seed, 'shortlist', return_value=reliable.Snapshot(stamp(), rows)),
              mock.patch.object(Session, 'start', fragile), mock.patch.object(sites.Sites, '_look', one)):
            self.assertEqual(self.start(allow_public=True).get('result'), dict(way='public'))
        self.assertEqual(len(attempts), 2)
        self.assertCountEqual([key for group in attempts for key in group], [item.key for item in rows])

    def test_pairs_keep_their_normal_list_wait_and_arrival_result(self):
        async def run():
            arrived = asyncio.get_running_loop().create_future()
            arrived.set_result(None)
            with mock.patch.object(steps.asyncio, 'wait', wraps=asyncio.wait) as wait:
                self.assertTrue(await self.service.auto._first(arrived))
                self.assertEqual(wait.call_args.kwargs['timeout'], 5.0)
                self.assertTrue(await self.service.auto._first(arrived, cold=True))
                self.assertLess(wait.call_args.kwargs['timeout'], 1.0)
        asyncio.run(run())

    def test_does_not_wait_for_github_and_cancels_the_download(self):
        done = []
        working = node(42)
        self.opens.add(working.name)

        async def waiting(*args, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                done.append(True)
        with (mock.patch.object(public_nodes, 'collect', waiting),
              mock.patch.object(steps.Steps, '_first', side_effect=AssertionError('waited for a list')),
              mock.patch.object(seed, 'shortlist', return_value=reliable.Snapshot(stamp(), (working,)))):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
            self.assertEqual(done, [], 'a list was asked for although the selection has a server')
            self.assertEqual(self.view()['current']['name'], working.name)
            self.ok('stop')
            # Nobody at hand is quick enough: the lists begin beside the test, and its success ends them.
            self.service.sites.clear()
            slow, asked = sites.Sites.choose, []

            def choose(*args, **options):
                asked.append(True)
                time.sleep(.5)
                return slow(*args, **options)
            with mock.patch.object(steps, 'LISTS_LATER', .05), mock.patch.object(sites.Sites, 'choose', choose):
                self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
            self.assertTrue(asked)
        self.assertEqual(done, [True])

    def test_old_package_still_gets_a_small_first_probe_when_download_fails(self):
        self.packed = [node(i) for i in range(25)]
        self.opens.update(item.name for item in self.packed)
        with mock.patch.object(seed, 'shortlist', return_value=None):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual([len(group) for group in self.asked if type(group) is list], [reliable.WAVE])

    def test_complete_download_between_probe_and_start_keeps_the_winner(self):
        working, silent = node(42), node(43)
        self.opens.add(working.name)
        release = asyncio.Event()
        connect = auto.Auto._connect

        async def collect(*args, **kwargs):
            await release.wait()
            return public_nodes.Collected((silent,), ())

        async def after_download(owner, way, extra):
            if way == 'public':
                release.set()
                await owner._ready['public']
            return await connect(owner, way, extra)

        with (mock.patch.object(public_nodes, 'collect', collect),
              mock.patch.object(auto.Auto, '_connect', after_download),
              mock.patch.object(seed, 'shortlist', return_value=reliable.Snapshot(stamp(), (working,)))):
            self.assertEqual(self.start(allow_public=True).get('result'), dict(way='public'))
        self.assertEqual(self.view()['current']['name'], working.name)
        self.assertEqual({row['name'] for row in self.ok('state')['nodes']}, {working.name, silent.name})

    def test_first_wave_honours_game_suitability_and_never_tries_a_pinned_site_elsewhere(self):
        service = self.service
        pin, rejected, winner = node(11), node(12), node(13)
        service.store.save_public([pin])
        self.ok('save_options', allow_public=True, game_mode=True, must_open=['a.test', 'b.test'])
        self.ok('site.pin', site='a.test', id=pin.key[:16])
        service.game.record_nat((rejected.key[:16], service.network()), {'suitable': False})
        service.auto._settings = service.options()
        self.opens.add(winner.name)
        with mock.patch.object(service.sites, '_look', wraps=service.sites._look) as look:
            service.loop.run(service.auto._starters([rejected, winner]))
        self.assertEqual(list(look.call_args.args[0]), [winner])
        self.assertEqual(list(look.call_args.args[1]), ['b.test'])
        self.assertTrue(look.call_args.args[2].game_mode)
        self.assertEqual(service.pins.saved(), {'a.test': pin.key[:16]})

    def test_full_list_keeps_a_public_game_pin_added_during_download(self):
        service = self.service
        pin, winner, other = node(11), node(12), node(13)
        self.ok('save_options', allow_public=True, game_mode=True)
        service.auto._settings = service.options()

        async def collect(*args, **kwargs):
            service.store.save_public([pin, winner])
            service.private.set(site_pins={'a.test': pin.key[:16]})
            service.auto._first_picks = (winner,)
            return public_nodes.Collected((other,), ())

        with mock.patch.object(public_nodes, 'collect', collect):
            service.loop.run(service.auto._collect())
        self.assertEqual(set(service.store.nodes()), {pin, winner, other})

    def test_exclusions_and_previously_disabled_servers_are_never_probed(self):
        banned, excluded, skipped, working = node(1), node(2, 'DE'), node(3), node(4)
        self.service.private.set(banned={banned.key: 1})
        self.service.lists.skip = frozenset([skipped.key[:16]])
        disabled = node(5)
        self.service.store.save_public([disabled])
        self.service.store.enable(disabled.key[:16], enabled=False)
        self.ok('save_options', avoid_countries=['DE'])
        self.opens.update(n.name for n in (banned, excluded, skipped, working))
        short = reliable.Snapshot(stamp(), (banned, excluded, skipped, working, disabled))
        with mock.patch.object(seed, 'shortlist', return_value=short):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual([group for group in self.asked if type(group) is list], [[working.name]])

    def test_failed_wave_falls_back_to_the_normal_packed_servers(self):
        self.packed = [ladder.stranger('Older')]
        self.opens.add('Older')
        with mock.patch.object(seed, 'shortlist', return_value=reliable.Snapshot(stamp(), (node(1),))):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(self.view()['current']['name'], 'Older')
        self.assertEqual([group for group in self.asked if type(group) is list], [[node(1).name], ['Older']])

    def test_no_consent_or_withdrawal_leaves_the_shortlist_unused(self):
        self.bypass.add(ladder.desync.DEFAULTS[0].name)
        with mock.patch.object(reliable, 'current') as current:
            for enabled in (False, True):
                if enabled:
                    self.ok('save_options', allow_public=True)
                    self.ok('save_options', allow_public=False)
                self.assertEqual(self.start()['result'], dict(way='without_server'))
                self.ok('stop')
                self.phase('stopped')
            current.assert_not_called()
        self.assertFalse(self.service.reserve._may_update_seeds())
        self.assertFalse(self.ok('state')['nodes'])

    def test_public_node_that_shows_our_address_does_not_connect(self):
        leaky = node(4)
        self.opens.add(leaky.name)
        self.exits[None] = self.exits[leaky.name] = '203.0.113.5'
        with mock.patch.object(seed, 'shortlist', return_value=reliable.Snapshot(stamp(), (leaky,))):
            self.assertEqual(self.start(allow_public=True, hide_address=True)['code'], 'nothing_worked')
        self.assertNotEqual(self.view()['phase'], 'connected')


class Startup(ladder.Case):
    def test_signed_startup_update_is_used_on_the_next_offline_press(self):
        service, working = self.service, node(45)
        service.save_options(dict(allow_public=True))
        service.private.set(auto_asked=True)
        self.lists = []
        self.opens.add(working.name)
        signer = Ed25519PrivateKey.generate()
        body = (links.to_link(working) + '\n').encode()
        raw = signed_list.head(reliable.NAME, body, stamp(), signer.sign) + body
        fetch = mock.AsyncMock(return_value=raw)

        async def stop(seconds):
            raise asyncio.CancelledError

        with (mock.patch.object(signed_list, 'KEYS', (signer.public_key().public_bytes_raw().hex(),)),
              mock.patch.object(seed, 'shortlist', return_value=None)):
            with (mock.patch.object(reserve, 'asyncio', sleep=stop),
                  mock.patch.object(service, 'fetch', return_value=fetch) as route):
                with self.assertRaises(asyncio.CancelledError):
                    asyncio.run(service.reserve.keep())
                route.assert_called_once_with(strict=True)
            self.assertEqual(fetch.await_count, 1)
            self.assertEqual((service.folder / reliable.NAME).read_bytes(), raw)
            self.assertFalse(service.store.nodes(source='public'))
            self.assertEqual(self.start().get('result'), dict(way='public'))
            self.assertEqual(self.view()['current']['name'], working.name)

    def test_a_lost_connection_does_not_retry_the_mirror_directly(self):
        self.lists = [ladder.stranger('Public')]
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        service = self.service
        self.assertTrue(service.reserve._may_update_seeds())
        asked = []

        async def fail(url):
            asked.append(url)
            service.connection.session = None
            raise UnblockError('source_unreachable')

        async def stop(seconds):
            raise asyncio.CancelledError

        with (mock.patch.object(reserve, 'asyncio', sleep=stop),
              mock.patch.object(service.connection, 'session', service.connection.session),
              mock.patch.object(service, 'fetch', return_value=fail) as route):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(service.reserve.keep())
            route.assert_called_once_with(strict=True)
        self.assertEqual(len(asked), 1)

    def test_once_on_launch_only_after_saved_consent_and_no_direct_route_under_protection(self):
        service = self.service
        permitted = service.reserve._may_update_seeds
        self.assertFalse(permitted())
        service.save_options(dict(allow_public=True))
        self.assertFalse(permitted())
        service.private.set(auto_asked=True)
        self.assertTrue(permitted())
        for option in (dict(weak_link=True), dict(strict_network=True), dict(hide_address=True),
                       dict(kill_switch=True), dict(shield='two'), dict(shield='tor'), dict(allow_public=False)):
            service.private.set(options={'allow_public': True, **option})
            self.assertFalse(permitted(), option)
        service.private.set(options={'allow_public': True})

        async def run():
            ticks = 0

            async def sleep(seconds):
                nonlocal ticks
                ticks += 1
                if ticks == 2:
                    raise asyncio.CancelledError

            async def fetch(url):
                self.assertTrue(url.endswith('/reliable.txt'))
                raise UnblockError('source_unreachable')

            with (mock.patch.object(reserve, 'asyncio', sleep=sleep),
                  mock.patch.object(service.reserve, 'due', return_value=False),
                  mock.patch.object(service, 'fetch', return_value=fetch) as route,
                  mock.patch.object(reliable.opens, '_urls_for', return_value=('https://mirror.example/reliable.txt',))):
                with self.assertRaises(asyncio.CancelledError):
                    await service.reserve.keep()
                route.assert_called_once_with(strict=True)
        asyncio.run(run())
