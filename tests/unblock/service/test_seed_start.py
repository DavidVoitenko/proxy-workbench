"""First press via auto.start, with a simulated network and no system proxy."""
from __future__ import annotations

import asyncio
import random
import time
from unittest import mock

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import public_nodes, reliable, seed
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import auto, reserve, sites
from tests.unblock.nodes.test_reliable import node, packed, stamp
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_unblock_service import Session


class FirstPress(ladder.Case):
    def setUp(self):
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
        self.packed = rows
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
                    self.opens.add(f'{public_nodes._flag("NL")} {item.server}')
            reply = self.start(allow_public=True)
            self.assertEqual(reply.get('result'), dict(way='public'), reply)
            state = self.ok('state')
            self.assertEqual(state['session']['phase'], 'connected')
            self.assertIn(state['session']['current']['name'], self.opens)
            self.assertEqual(waves, [reliable.WAVE])
            self.assertEqual(len(state['nodes']), 1)
            elapsed.append(state['auto']['timings_ms']['total'])
        self.assertGreaterEqual(sum(0 < ms <= 3000 for ms in elapsed), 9, elapsed)
        self.assertFalse(self.adapter.writes)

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
              mock.patch.object(seed, 'shortlist', return_value=reliable.Snapshot(stamp(), (working,)))):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual(done, [True])
        self.assertEqual(self.view()['current']['name'], working.name)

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
