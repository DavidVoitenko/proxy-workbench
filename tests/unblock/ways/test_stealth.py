"""Short comparisons. The wire tests with the real core are in diagnosis/test_stealth_loopback."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.unblock.diagnosis.diagnose import Report
from proxy_workbench.unblock.diagnosis.diagnose_net import HTTP, SAMPLE, Visit
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.ways import stealth


OPEN = Visit('ok', 'ok', HTTP(200, SAMPLE, 'sample'))
RESET = Visit('ok', 'reset')
CUT = Visit('ok', 'ok', HTTP(200, 16384, 'truncated'))


def server(address='entry.test', port=443, kind='trojan', **options):
    return Node.build(dict(type=kind, server=address, port=port, sni='site.test', **options))


class Compare(unittest.IsolatedAsyncioTestCase):
    async def test_one_success_needs_no_more_probes(self):
        probe = AsyncMock(return_value=OPEN)
        found = await stealth.find([server(), server('other.test')], probe)
        self.assertEqual(found.choice.method, 'original')
        self.assertEqual(probe.await_count, 1)

    async def test_a_change_on_the_same_server_only_changes_the_hello(self):
        base = server(**{'client-fingerprint': 'chrome', 'fingerprint': 'f' * 64})
        result = await stealth.find([base], AsyncMock(side_effect=[RESET, RESET, OPEN]))
        self.assertEqual(result.suspect, 'fingerprint')
        self.assertEqual(result.choice.node, base.replace(client_fingerprint='firefox'))
        self.assertEqual(base.options['client-fingerprint'], 'chrome')
        self.assertNotIn('site.test', str(result.public()))

    async def test_a_repeated_cut_needs_a_full_sample_not_a_redirect_or_small_reply(self):
        for status in (200, 302):
            small = Visit('ok', 'ok', HTTP(status, 8192))
            found = await stealth.find([server(), server('other.test', network='ws'), server('third.test')],
                                       AsyncMock(side_effect=[CUT, CUT, small, OPEN]))
            self.assertEqual((found.suspect, found.choice.method), ('cut', 'tcp'))
            self.assertEqual(found.trials[2]['code'], 'site_error')
        transient = await stealth.find([server()], AsyncMock(side_effect=[CUT, OPEN]))
        self.assertEqual((transient.suspect, transient.choice.method), ('unknown', 'original'))

    async def test_throttle_and_cut_are_different(self):
        slow = Visit('ok', 'ok', HTTP(200, 17000, 'stalled'))
        found = await stealth.find([server(), server(network='ws')], AsyncMock(side_effect=[slow, slow, OPEN]))
        self.assertEqual((found.suspect, found.choice.method), ('throttled', 'ws'))

    async def test_do_not_diagnose_an_invalid_profile_or_dns_error_as_a_fingerprint(self):
        for outcome in ('dns', 'invalid'):
            found = await stealth.find([server()], AsyncMock(side_effect=[Visit(outcome), OPEN]))
            self.assertIsNone(found.choice)
            self.assertEqual(len(found.trials), 1)
            self.assertEqual(found.suspect, 'unknown')

    async def test_encrypted_dns_failure_tries_an_address_before_another_name(self):
        nodes = [server(), server('other.test', network='ws'), server('192.0.2.1')]
        for via, suspect in ((False, 'dns_poisoned'), (True, 'unknown')):
            report = Report('check.test', 443, 'dns_poisoned', 'high', via_tunnel=via)
            result = await stealth.find(nodes, AsyncMock(side_effect=[Visit('dns'), OPEN]), report=report)
            self.assertEqual((result.suspect, result.choice.node), (suspect, nodes[2]))
            self.assertEqual(result.trials[0]['code'], 'dns_failed')

    async def test_known_closed_udp_gives_tcp_priority_without_banning_udp(self):
        report = Report('check.test', 443, 'quic_blocked', 'medium', udp='closed')
        udp = server(kind='hysteria2', ports='443-445')
        result = await stealth.find([udp, server()], AsyncMock(return_value=OPEN), report=report)
        self.assertEqual(result.choice.node, server())
        result = await stealth.find([udp], AsyncMock(return_value=OPEN), report=report)
        self.assertEqual(result.choice.node, udp)
        result = await stealth.find([udp, server()], AsyncMock(return_value=OPEN), report=report, selected=True)
        self.assertEqual(result.choice.node, udp)

    async def test_a_single_silent_server_is_not_proof_of_a_udp_filter(self):
        result = await stealth.find([server(kind='hysteria2')], AsyncMock(return_value=Visit('timeout')))
        self.assertEqual(result.suspect, 'unknown')

    async def test_an_existing_copy_of_the_same_browser_change_is_not_tried_twice(self):
        base = server()
        probe = AsyncMock(return_value=RESET)
        result = await stealth.find([base, base.replace(client_fingerprint='chrome')], probe)
        self.assertEqual([row['method'] for row in result.trials], ['original', 'records', 'chrome', 'firefox'])

    async def test_only_declared_server_features_and_ports(self):
        alternatives = {
            'xhttp': server(kind='vless', tls=True, network='xhttp'),
            'ws': server(network='ws'),
            'ech': server(**{'ech-opts': dict(enable=True, config='AAEC')}),
            'mux_padding': server(smux=dict(enabled=True, padding=True)),
            'mux': server(smux=dict(enabled=True)),
            'padding': server(kind='vmess', tls=True, **{'global-padding': True}),
            'hopping': server(kind='hysteria2', ports='443-445'),
        }
        for method, node in alternatives.items():
            with self.subTest(method=method):
                result = await stealth.find([server(), node], AsyncMock(side_effect=[CUT, CUT, OPEN]))
                self.assertEqual((result.choice.method, result.choice.node), (method, node))
        nodes = [server(port=8443), server(port=7443), server(port=80), server()]
        result = await stealth.find(nodes, AsyncMock(side_effect=[CUT, CUT, RESET, OPEN]))
        self.assertEqual([row['port'] for row in result.trials], [8443, 8443, 443, 80])

    async def test_no_discovery_or_unverified_tls(self):
        for node in (server('localhost'), server(**{'skip-cert-verify': True}),
                     server(kind='vmess', tls=True, **{'skip-cert-verify': True}),
                     server(**{'ech-opts': dict(enable=True)}),
                     server(kind='vless', tls=True, network='xhttp',
                            **{'xhttp-opts': {'download-settings': {'server': 'extra.test'}}}),
                     server(kind='hysteria2', **{'realm-opts': dict(enable=True)})):
            probe = AsyncMock(return_value=OPEN)
            with self.subTest(node=node), self.assertRaisesRegex(UnblockError, 'no_working_node'):
                await stealth.find([node], probe)
            probe.assert_not_awaited()

    async def test_refusal_or_certificate_error_cannot_be_a_success_or_trigger_retries(self):
        for visit in (Visit('ok', 'mismatch'), Visit('ok', 'ok', HTTP(429)),
                      Visit('ok', 'ok', HTTP(200, captcha=True)), Visit('ok', 'ok', HTTP(403))):
            found = await stealth.find([server()], AsyncMock(side_effect=[visit, OPEN]))
            self.assertIsNone(found.choice)
            self.assertEqual(len(found.trials), 1)

    async def test_remembered_change_is_rechecked_even_after_a_reorder(self):
        node = server()
        other = server('other.test')
        previous = node.key[:16], 'records'
        found = await stealth.find([other, node], AsyncMock(return_value=OPEN), remembered=previous)
        self.assertEqual(found.choice.key, previous)
        found = await stealth.find([node], AsyncMock(side_effect=[RESET, RESET, OPEN]), remembered=previous)
        self.assertEqual([row['method'] for row in found.trials], ['records', 'original', 'chrome'])
        found = await stealth.find([other], AsyncMock(return_value=OPEN), remembered=previous)
        self.assertEqual(found.choice.method, 'original')

    async def test_attempt_and_time_limits(self):
        nodes = [server(f'site{i}.test') for i in range(50)]
        probe = AsyncMock(side_effect=ConnectionResetError)
        result = await stealth.find(nodes, probe)
        self.assertEqual(len(result.trials), stealth.TRIES)
        self.assertIsNone(result.choice)
        with patch.object(stealth, 'BUDGET', 0):
            self.assertFalse((await stealth.find(nodes, probe)).trials)
        with self.assertRaises(asyncio.CancelledError):
            await stealth.find(nodes, AsyncMock(side_effect=asyncio.CancelledError))
