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

    async def test_slow_data_inside_a_tls_record_does_not_trigger_browser_changes(self):
        slow = Visit('ok', 'ok', HTTP(0, 17000, 'slow'))
        found = await stealth.find([server(), server(network='ws')], AsyncMock(side_effect=[slow, OPEN]))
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

    async def test_encrypted_dns_is_a_result_only_for_a_matching_direct_diagnosis(self):
        node = server()
        for name, via, method in (('entry.test', False, 'encrypted_dns'), ('other.test', False, 'original'),
                                  ('entry.test', True, 'original')):
            report = Report(name, 443, 'dns_poisoned', 'high', via_tunnel=via)
            probe = AsyncMock(return_value=OPEN)
            found = await stealth.find([node], probe, report=report)
            self.assertEqual(found.choice.method, method)
            self.assertEqual(found.suspect, 'dns_poisoned' if method == 'encrypted_dns' else 'unknown')
            self.assertEqual(probe.await_count, 1)
        previous = node.key[:16], 'encrypted_dns'
        found = await stealth.find([server('second.test'), node], AsyncMock(return_value=OPEN), remembered=previous)
        self.assertEqual(found.choice.key, previous)
        self.assertEqual(found.suspect, 'unknown')

    async def test_no_hello_can_fix_an_unreachable_port(self):
        base = server(port=8443)
        nodes = [base, base.replace(network='ws'), server(port=80), server()]
        for stage in ('refused', 'unreachable'):
            result = await stealth.find(nodes, AsyncMock(side_effect=[Visit(stage), OPEN]))
            self.assertEqual([row['port'] for row in result.trials], [8443, 443])
            self.assertEqual(result.choice.method, 'tcp')
            self.assertEqual(result.suspect, 'unknown')

    async def test_bad_tls_flags_and_secondary_addresses_never_enter_a_trial(self):
        for options in ({'tls': 'false'}, {'skip-cert-verify': True, 'fingerprint': 'bad'},
                        {'network': ['ws']}, {'ech-opts': {'enable': 'false', 'config': ['x']}},
                        {'reality-opts': {'short-id': '00'}, 'skip-cert-verify': True}):
            probe = AsyncMock(return_value=OPEN)
            with self.subTest(options=options), self.assertRaisesRegex(UnblockError, 'no_working_node'):
                await stealth.find([server(**options)], probe)
            probe.assert_not_awaited()
        with self.assertRaisesRegex(UnblockError, 'no_working_node'):
            await stealth.find([server(kind='tuic', ip='127.0.0.1')], AsyncMock(return_value=OPEN))
        for extra in ({'Download-Settings': {'server': 'extra.test'}}, {'download_settings': {'port': 80}}):
            foreign = server(kind='vless', tls=True, network='xhttp', **{'xhttp-opts': extra})
            with self.assertRaisesRegex(UnblockError, 'no_working_node'):
                await stealth.find([foreign], AsyncMock(return_value=OPEN))

    async def test_known_name_block_prioritizes_ech_over_a_browser_change(self):
        report = Report('entry.test', 443, 'sni_blocked', 'high')
        ech = server('other.test', **{'ech-opts': dict(enable=True, config='AAEC')})
        found = await stealth.find([server(), server(network='ws'), ech],
                                   AsyncMock(side_effect=[RESET, RESET, OPEN]), report=report)
        self.assertEqual([row['method'] for row in found.trials], ['original', 'records', 'ech'])
        self.assertEqual(found.suspect, 'sni_blocked')

    async def test_known_closed_udp_gives_tcp_priority_without_banning_udp(self):
        report = Report('check.test', 443, 'quic_blocked', 'medium', udp='closed')
        udp = server(kind='hysteria2', ports='443-445')
        result = await stealth.find([udp, server()], AsyncMock(return_value=OPEN), report=report)
        self.assertEqual(result.choice.node, server())
        self.assertEqual((result.suspect, result.choice.method), ('udp_blocked', 'tcp'))
        result = await stealth.find([udp], AsyncMock(return_value=OPEN), report=report)
        self.assertEqual(result.choice.node, udp)
        result = await stealth.find([udp, server()], AsyncMock(return_value=OPEN), report=report, selected=True)
        self.assertEqual(result.choice.node, udp)

    async def test_failed_alternatives_do_not_spend_the_budget_on_the_same_dead_address(self):
        base = server()
        dead = server('dead.test', network='ws')
        live = server('live.test')
        for stage in ('unreachable', 'dns'):
            copies = [dead, dead.replace(network='tcp', smux=dict(enabled=True, padding=True)),
                      dead.replace(network='tcp', smux=dict(enabled=True))]
            result = await stealth.find([base, *copies, live], AsyncMock(side_effect=[CUT, CUT, Visit(stage), OPEN]))
            self.assertEqual(result.choice.node, live)
            self.assertEqual([row['method'] for row in result.trials], ['original', 'original', 'ws', 'tcp'])

    async def test_failed_remembered_method_does_not_repeat_an_unreachable_dial(self):
        base = server()
        result = await stealth.find([base, server(port=80)], AsyncMock(side_effect=[Visit('unreachable'), OPEN]),
                                    remembered=(base.key[:16], 'records'))
        self.assertEqual([row['port'] for row in result.trials], [443, 80])

    async def test_a_cut_on_a_cached_choice_still_needs_a_full_sample(self):
        base, cached = server(), server('other.test', network='ws')
        small = Visit('ok', 'ok', HTTP(200, 4096))
        result = await stealth.find([base, cached, server('third.test')], AsyncMock(side_effect=[CUT, small, OPEN]),
                                    remembered=(cached.key[:16], 'ws'))
        self.assertEqual(result.trials[1]['code'], 'site_error')
        self.assertEqual(result.choice.node.server, 'third.test')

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
