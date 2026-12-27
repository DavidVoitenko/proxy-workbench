"""Desktop actions exercised against local stores and offline doubles only."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.network.dns import guard, system
from proxy_workbench.unblock.nodes import formats, profile
from proxy_workbench.unblock.servers import install, server, strong, strong_actions
from proxy_workbench.unblock.service.service import Service
from tests.support.offline_guard import offline_network
from tests.unblock.servers import test_strong as fixtures
from tests.unblock.service import test_unblock_service as desktop


class Choices(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.service = Service(Path(self.enterContext(tempfile.TemporaryDirectory())).resolve())
        self.addCleanup(self.service.close)
        self.enterContext(patch.object(self.service, 'open'))
        self.enterContext(patch.object(self.service, 'network', return_value='home'))

    def act(self, action, **data):
        return self.service.act(dict(action=action, **data))

    def test_dns_choice_checks_only_the_requested_operator_and_off_restores_the_original(self):
        original = profile.Options()
        data = self.service.data
        from proxy_workbench.unblock.nodes.dns_guard import apply_saved
        self.assertEqual(self.act('dnsguard.status'), dict(ok=True, provider='off'))
        self.assertIs(apply_saved(data, original), original)
        with patch.object(system, 'check', return_value=SimpleNamespace(ok=True, latency_ms=27)) as check:
            self.assertEqual(self.act('dnsguard.set', provider='google')['code'], 'consent_required')
            self.assertEqual(self.act('dnsguard.set', provider='custom', agree=True)['code'], 'invalid_dns_options')
            check.assert_not_awaited()
            for provider in guard.SERVICES:
                result = self.act('dnsguard.set', provider=provider, agree=True)
                self.assertEqual(result, dict(ok=True, checked=True, ms=27, provider=provider))
                self.assertEqual(check.await_args.args[0].resolver, system.load().resolvers[provider])
                self.assertEqual(guard.read(data), (provider, 'doh'))
            check.return_value = SimpleNamespace(ok=False)
            self.assertEqual(self.act('dnsguard.set', provider='google', agree=True)['code'], 'no_working_resolver')
            self.assertEqual(guard.read(data), ('quad9', 'doh'))
            check.reset_mock()
            self.service.private.set(options=dict(kill_switch=True))
            self.assertEqual(self.act('dnsguard.set', provider='google', agree=True)['code'], 'address_visible')
            self.assertTrue(self.act('dnsguard.set', provider='off')['ok'])
            check.assert_not_awaited()
        self.assertIs(apply_saved(data, original), original)

    def test_dns_does_not_save_a_result_if_protection_was_enabled_during_the_probe(self):
        async def change(*_):
            self.service.private.set(options=dict(shield='tor'))
            return SimpleNamespace(ok=True, latency_ms=1)
        with patch.object(system, 'check', change):
            self.assertEqual(self.act('dnsguard.set', provider='google', agree=True)['code'], 'address_visible')
        self.assertIsNone(guard.read(self.service.data))

    def review(self):
        return self.act('strong.preview', host=fixtures.ADDRESS, user='root', identity='example',
                        cover=fixtures.local.COVER, agree=True)

    def test_no_go_or_missing_sources_stop_before_a_network_request(self):
        with patch.object(install, 'scan_host_key') as scan, patch.object(strong_actions.shutil, 'which') as which:
            which.return_value = None
            self.assertEqual(self.act('strong.status')['code'], 'program_missing')
            self.assertEqual(self.review()['code'], 'program_missing')
            which.return_value = '/example/go'
            with patch.object(strong, 'sources', side_effect=strong.UnblockError('source_checkout_required')):
                self.assertEqual(self.review()['code'], 'source_checkout_required')
            scan.assert_not_awaited()

    def test_review_is_pinned_and_single_use_and_both_transfers_are_private(self):
        self.enterContext(patch.object(strong_actions, 'ready'))
        self.enterContext(patch.object(install, 'scan_host_key', return_value=dict(host_key=fixtures.local.KEY)))
        self.enterContext(patch.object(server, 'check_cover', return_value=server.Cover(fixtures.local.COVER)))
        remote = self.enterContext(patch.object(install, '_remote', AsyncMock(side_effect=[
            fixtures.facts(), dict(applied=True)])))
        build = self.enterContext(patch.object(strong, 'build_awg', return_value=b'fixture'))
        result = self.review()
        self.assertTrue(result['ok'], result.get('code'))
        self.assertEqual((result['port'], result['awg_port']), (443, 51820))
        self.assertTrue(result['fingerprint'].startswith('SHA256:'))
        remote.assert_not_awaited()
        build.assert_not_awaited()
        self.assertNotIn(result['confirm'], str(self.service.jobs.rows()))

        def start(agree):
            action = self.act('strong.install', confirm=result['confirm'], agree=agree)
            job = self.service.jobs.get(action['job'])
            self.assertTrue(self.service.jobs.wait(job, 15))
            return job
        self.assertEqual(start(False).code, 'consent_required')
        remote.assert_not_awaited()
        job = start(True)
        self.assertEqual((job.state, job.done, job.total), ('done', 4, 4), job.code)
        self.assertEqual([call.args[1]['action'] for call in remote.await_args_list], ['inspect', 'install'])
        self.assertEqual(remote.await_args.args[0].fingerprint, result['fingerprint'])
        build.assert_awaited_once_with(fixtures.TARGET)
        self.assertIsNone(job.public()['result'])
        answer = self.act('answer', job=job.id)
        self.assertNotIn('kits', self.act('answer', job=job.id))
        self.assertEqual(set(answer['kits']), {'computer', 'phone'})
        nodes = []
        for device, kit in answer['kits'].items():
            nodes.append(formats.parse(kit['text']).nodes)
            self.assertEqual(len(nodes[-1]), 3)
            self.assertIn('<svg', kit['qr'])
            self.assertNotIn(kit['text'], str(self.service.jobs.rows()))
            self.assertTrue((Path(answer['folder']) / (device + '.svg')).is_file())
        self.assertFalse(set(nodes[0]) & set(nodes[1]))
        self.assertEqual(start(True).code, 'confirm_expired')
        self.assertEqual(remote.await_count, 2)


class SingleConnection(desktop.Case):
    def test_fingerprint_is_used_for_one_session_without_rewriting_the_server(self):
        service = self.service
        self.ok('save_options', system_proxy=False)
        self.ok('add', text='trojan://sample@192.0.2.1:443?sni=site.test#One')
        node, = service.store.nodes()
        original = service.options()
        offer = service.confirm.issue('stealth', (service.place(), original, (node.key[:16], 'firefox')))
        self.ok('stealth.use', agree=True, confirm=offer)
        self.phase('connected')
        opts = self.sessions[-1].loaded
        self.assertEqual(opts.trial, (node.key[:16], 'firefox'))
        doc = profile.build([node], opts, mixed_port=8888)
        self.assertEqual(doc['proxies'][0]['client-fingerprint'], 'firefox')
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(service.store.nodes(), (node,))
        self.assertEqual(service.options(), original)
        self.ok('start', system_proxy=False)
        self.phase('connected')
        self.assertFalse(self.sessions[-1].loaded.trial)
        self.assertFalse(self.adapter.writes)
