"""The ordinary service action, with no external network or changes to the computer."""
import asyncio
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, Mock, patch

from proxy_workbench.unblock.diagnosis import passing, stealth
from proxy_workbench.unblock.diagnosis.diagnose_net import Ask, HTTP, Network, SAMPLE, Visit, _Stream
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service.service import Service
from proxy_workbench.unblock.ways.stealth import Choice, find
from tests.support.offline_guard import offline_network


OPEN = Visit('ok', 'ok', HTTP(200, SAMPLE, 'sample'))
RESET = Visit('ok', 'reset')


class ServiceTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.service = Service(Path(self.enterContext(tempfile.TemporaryDirectory())).resolve())
        self.addCleanup(self.service.close)
        self.enterContext(patch.object(self.service, 'open'))
        self.network = self.enterContext(patch.object(self.service, 'network', return_value='home'))
        self.cores = self.enterContext(patch.object(stealth.controller, 'Cores'))
        self.core = self.enterContext(patch.object(stealth.controller, 'Core')).return_value
        self.probe = self.enterContext(patch.object(stealth._Probe, '_visit', new_callable=AsyncMock))
        self.probe.return_value = OPEN
        self.service.store.add_text('trojan://sample@192.0.2.1:443?sni=site.test#One\n'
                                    'trojan://sample@192.0.2.2:8443?sni=other.test#Two')
        self.nodes = self.service.connection.candidates(self.service.options())
        self.assertEqual(len(self.nodes), 2)

    def find(self, **fields):
        return self.service.act({'action': 'stealth.find', **fields})

    def test_requires_an_explicit_yes_and_an_enabled_node(self):
        self.assertEqual(self.find()['code'], 'consent_required')
        self.assertEqual(self.find(agree=1)['code'], 'invalid_request')
        self.assertEqual(self.find(agree=True, host='other.test')['code'], 'invalid_request')
        self.assertEqual(self.find(agree=True, id='bad')['code'], 'unknown_node')
        self.service.save_options(dict(strict_network=True))
        self.assertEqual(self.find(agree=True, id=self.nodes[1].key[:16])['code'], 'unknown_node')
        self.cores.assert_not_called()
        self.probe.assert_not_awaited()

    def test_protection_and_interrupted_connection_win(self):
        for options in (dict(kill_switch=True), dict(hide_address=True), dict(chain=['a', 'b']),
                        dict(shield='two'), dict(shield='tor')):
            with self.subTest(options=options):
                self.service.private.set(options=options)
                self.assertEqual(self.find(agree=True)['code'], 'address_visible')
        self.service.private.set(options={})
        self.service.marks.set(system_proxy=8899)
        self.assertEqual(self.find(agree=True)['code'], 'busy')
        self.cores.assert_not_called()

    def test_memory_is_local_expires_and_does_not_change_connection_or_options(self):
        options = self.service.options()
        self.probe.side_effect = [RESET, OPEN, OPEN]
        with patch.object(passing, 'time') as clock:
            clock.time.return_value = 10000
            result = self.find(agree=True)
            self.assertEqual(result['method'], 'records', result)
            self.assertEqual(result['direct'], dict(servers=True, encrypted_dns=False))
            self.assertFalse(result['applied'])
            saved = self.service.passing.known('stealth')
            self.assertEqual(set(saved), {'at', 'id', 'method'})
            self.assertEqual(len(self.find(agree=True)['trials']), 1)
            self.network.return_value = 'work'
            self.assertIsNone(self.service.passing.stealth())
            self.network.return_value = 'home'
            clock.time.return_value += passing.STEALTH_AGE - 1
            self.service.passing.note(other=True)
            self.assertEqual(passing.Passing(self.service).stealth(), (result['id'], 'records'))
            clock.time.return_value += 1
            self.assertIsNone(self.service.passing.stealth())
        self.assertEqual(self.service.connection.candidates(options), self.nodes)
        self.assertEqual(self.service.options(), options)
        self.assertEqual(self.service.connection.view()['phase'], 'stopped')
        self.assertNotIn('sample', str(self.service.jobs.rows()))
        self.assertNotIn('site.test', str(self.service.jobs.rows()))
        self.assertEqual(self.core.close.call_count, 3)

    def test_explicit_selection_wins_and_forgetting_only_affects_this_network(self):
        one, two = self.nodes
        self.service.passing.passed(one, 'tcp')
        self.network.return_value = 'work'
        self.service.passing.passed(two, 'records')
        self.network.return_value = 'home'
        self.assertEqual(self.find(agree=True, id=two.key[:16])['id'], two.key[:16])
        self.assertEqual(self.service.passing.stealth(), (one.key[:16], 'tcp'))
        self.assertTrue(self.service.act(dict(action='stealth.forget'))['ok'])
        self.assertIsNone(self.service.passing.stealth())
        self.network.return_value = 'work'
        self.assertEqual(self.service.passing.stealth(), (two.key[:16], 'records'))

    def test_use_is_one_connection_with_the_proven_split_and_both_network_modes(self):
        from proxy_workbench.unblock.nodes import profile
        self.service.save_options(dict(weak_link=True, strict_network=True, system_proxy=False))
        before = self.service.options()
        self.probe.side_effect = [RESET, OPEN]
        connection = self.service.connection
        with patch.object(connection, 'begin') as begin, patch.object(self.service, 'core', return_value={'installed': True}):
            found = self.find(agree=True, offer=True)
            self.assertEqual(found['method'], 'records')
            begin.assert_not_called()
            self.assertNotIn(found['confirm'], str(self.service.jobs.rows()))
            reply = self.service.act(dict(action='stealth.use', agree=True, confirm=found['confirm']))
            self.assertTrue(reply['ok'], reply)
            settings = begin.call_args.args[0]
            self.assertTrue(settings['once'])
            nodes, options = connection.prepare(settings, 8899)
            self.assertEqual(nodes, self.nodes[:1])
            self.assertTrue(options.weak_link)
            self.assertEqual(options.fragment, 'record')
            config = profile.build(nodes, options, mixed_port=8888)
            self.assertEqual(config['proxies'][0]['dialer-proxy'], profile.DESYNC)
            self.assertEqual(self.service.options(), before)
            self.assertIsNone(connection.options(before).fragment)

    def test_forget_or_a_new_protection_invalidates_the_use_button(self):
        with patch.object(self.service.connection, 'start') as start:
            for forget in (True, False):
                result = self.find(agree=True, offer=True)
                if forget:
                    self.assertTrue(self.service.act(dict(action='stealth.forget'))['ok'])
                else:
                    self.service.private.set(options=dict(shield='two'))
                reply = self.service.act(dict(action='stealth.use', agree=True, confirm=result['confirm']))
                self.assertEqual(reply['code'], 'confirm_expired' if forget else 'address_visible')
            start.assert_not_called()

    def test_failed_hint_is_not_replayed_forever(self):
        self.service.passing.passed(self.nodes[0], 'records')
        self.probe.side_effect = [RESET, OPEN]
        self.assertEqual(self.find(agree=True)['method'], 'original')
        self.assertIsNone(self.service.passing.stealth())

    def test_an_unknown_network_cannot_lend_its_hint_to_another_one(self):
        self.network.return_value = ''
        self.probe.side_effect = [RESET, OPEN, OPEN]
        self.assertEqual(self.find(agree=True)['method'], 'records')
        self.assertIsNone(self.service.passing.known('stealth'))
        hint = dict(id=self.nodes[0].key[:16], method='records', at=int(passing.time.time()))
        self.service.passing.note(stealth=hint)
        self.assertEqual(self.find(agree=True)['method'], 'original')

    def test_forget_restores_the_original_first_trial_and_preserves_ordinary_history(self):
        self.service.passing.note(ports={'443': [1, 2]})
        before = self.find(agree=True)
        self.service.passing.passed(self.nodes[0], 'firefox')
        self.assertEqual(self.find(agree=True)['method'], 'firefox')
        self.assertTrue(self.service.act(dict(action='stealth.forget'))['ok'])
        after = self.find(agree=True)
        for field in ('id', 'method', 'code', 'suspect'):
            self.assertEqual(before[field], after[field])
        self.assertEqual(after['method'], 'original')
        self.assertEqual(self.service.passing.known('ports'), {'443': [1, 2]})

    def test_untrusted_or_oversized_saved_choices_cannot_supply_core_options(self):
        with patch.object(passing, 'time') as clock:
            clock.time.return_value = 100
            for ident, method in (([], 'ws'), ('bad', 'ws'), (self.nodes[0].key[:16], ['chrome']),
                                  (self.nodes[0].key[:16], 'a' * 1000)):
                self.service.passing.note(stealth=dict(id=ident, method=method, at=100))
                self.assertIsNone(self.service.passing.stealth())
            self.service.passing.passed(self.nodes[0], 'anything')
            self.assertEqual(self.find(agree=True)['method'], 'original')

    def test_changed_network_or_new_protection_discards_even_a_success(self):
        def move(*_):
            self.network.return_value = 'work'
            return OPEN

        def protect(*_):
            self.service.private.set(options=dict(hide_address=True))
            return OPEN

        for change, code in ((move, 'busy'), (protect, 'address_visible')):
            self.probe.side_effect = change
            self.assertEqual(self.find(agree=True)['code'], code)
            self.assertIsNone(self.service.passing.stealth())
        self.assertEqual(self.core.close.call_count, 2)

    def test_a_server_disabled_during_a_trial_is_not_retried_or_remembered(self):
        def disable(*_):
            self.service.store.enable(self.nodes[0], enabled=False)
            return RESET

        self.probe.side_effect = disable
        self.assertEqual(self.find(agree=True)['code'], 'busy')
        self.probe.assert_awaited_once()
        self.assertIsNone(self.service.passing.stealth())

    def test_unconfirmed_cleanup_stops_the_search(self):
        self.core.close.return_value = False
        self.probe.side_effect = [RESET, OPEN]
        self.assertEqual(self.find(agree=True)['code'], 'cleanup_unconfirmed')
        self.probe.assert_awaited_once()
        self.assertIsNone(self.service.passing.stealth())

    def test_cancel_closes_the_core_and_does_not_learn(self):
        started, closed = threading.Event(), threading.Event()
        self.core.close.side_effect = closed.set

        async def stall(*_):
            started.set()
            await asyncio.Event().wait()

        self.probe.side_effect = stall
        ident = self.find(agree=True, **{'async': True})['job']
        self.assertTrue(started.wait(5))
        job = self.service.jobs.cancel(ident)
        self.assertTrue(self.service.jobs.wait(job, 5))
        self.assertEqual(job.state, 'cancelled')
        # Jobs marks the future cancelled before the coroutine finishes its cleanup.
        self.assertTrue(closed.wait(5))
        self.core.close.assert_called_once()
        self.assertIsNone(self.service.passing.stealth())


class ProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_split_helper_only_dials_the_approved_endpoint_with_the_selected_dns(self):
        from proxy_workbench.network.dns import guard
        from proxy_workbench.unblock.ways import desync
        with tempfile.TemporaryDirectory() as folder:
            guard.save(folder, 'google')
            node = Node.build(dict(type='trojan', server='edge.example', port=443, password='sample'))
            bridge = stealth.Bridge(folder, node)
            try:
                self.assertEqual({server.address for server in bridge._resolver._servers}, {'8.8.8.8', '8.8.4.4'})
                with patch.object(desync.Proxy, '_open') as connect:
                    for host, port in (('other.example', 443), ('edge.example', 80)):
                        with self.assertRaises(desync._Refused):
                            await bridge._open(desync._Request(host, port, desync._socks_reply), None)
                    connect.assert_not_awaited()
                    await bridge._open(desync._Request(node.server, node.port, desync._socks_reply), None)
                    connect.assert_awaited_once()
            finally:
                await bridge.close()

    async def test_slow_page_keeps_the_status_and_byte_count_before_the_trial_expires(self):
        reader, writer = asyncio.StreamReader(), Mock(drain=AsyncMock())
        partial = b'HTTP/1.1 200 OK\r\nContent-Length: 65536\r\n\r\n' + b'x' * 8192
        reader.feed_data(partial)
        network = Network()
        network._open = AsyncMock(return_value=('ok', _Stream(reader, writer)))
        network._handshake = AsyncMock(return_value='ok')
        # Already buffered data can be read. The next read hits the absolute deadline.
        ask = Ask(deadline=asyncio.get_running_loop().time())
        visit = await network.visit('entry.test', 443, 'entry.test', ask=ask)
        self.assertEqual((visit.http.status, visit.http.outcome), (200, 'slow'))
        self.assertGreaterEqual(visit.http.size, len(partial))
        writer.transport.abort.assert_called_once()

    async def test_resolver_timeout_is_not_a_hello_failure(self):
        probe = stealth._Probe(None, Mock(), lambda: None)
        probe.resolver = AsyncMock()
        probe.resolver.resolve.side_effect = TimeoutError
        nodes = [Node.build(dict(type='trojan', server='entry.test', port=port)) for port in (443, 80)]
        result = await find(nodes, probe)
        self.assertEqual([row['code'] for row in result.trials], ['dns_failed'])
        self.assertEqual(result.suspect, 'unknown')
        probe.resolver.resolve.assert_awaited_once_with('entry.test')
        probe.network.assert_not_called()

    async def test_no_repeated_lookup_after_failure(self):
        probe = stealth._Probe(None, Mock(), lambda: None)
        probe.resolver = AsyncMock()
        probe.resolver.resolve.side_effect = UnblockError('dns_failed')
        for port in (443, 80):
            node = Node.build(dict(type='trojan', server='entry.test', port=port))
            self.assertEqual(await probe(Choice(node, 'original')), Visit('dns'))
        probe.resolver.resolve.assert_awaited_once_with('entry.test')
        probe.network.assert_not_called()

    async def test_private_answers_for_public_nodes_never_reach_the_core(self):
        probe = stealth._Probe(None, Mock(), lambda: None)
        probe.resolver = AsyncMock()
        probe.resolver.resolve.return_value = ('127.0.0.1',)
        for host in ('entry.test', '192.168.1.1'):
            node = Node.build(dict(type='trojan', server=host, port=443), source='public')
            self.assertEqual(await probe(Choice(node, 'original')), Visit('dns'))
        probe.network.assert_not_called()
        with self.assertRaisesRegex(UnblockError, 'not_allowed'):
            await probe.resolve('destination.test')

    async def test_core_and_bridge_do_not_outlive_cancellation_during_reload(self):
        probe = stealth._Probe(None, Mock(), lambda: None)
        started, finish, closed = threading.Event(), threading.Event(), threading.Event()

        def load(node):
            started.set()
            finish.wait(5)
            closed.set()

        probe._load_one = load
        choice = Choice(Node.build(dict(type='trojan', server='192.0.2.1', port=443, sni='site.test')), 'records')
        task = asyncio.create_task(probe(choice))
        self.assertTrue(await asyncio.to_thread(started.wait, 5))
        task.cancel()
        finish.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(closed.is_set())
        self.assertFalse(probe.bridge.state()['running'])
        probe.network.assert_not_called()
