"""The ordinary offline router-profile command emits a single Podkop outbound."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn import test_router182 as router


class Podkop(unittest.TestCase):
    # Share the private CLI fixture, socket guard and receipt leak checks.
    write = router.Passwall2.write
    measure = router.Passwall2.measure
    cli = router.Passwall2.cli

    def setUp(self):
        router.Passwall2.setUp(self)
        self.args[self.args.index('passwall2')] = 'podkop'

    def test_https_private_one_time_and_consent(self):
        self.write(self.links[:1])
        self.cli(error='confirmation_required')
        self.cli('--preview', '--include-credentials', error='confirmation_required')
        self.cli('--preview', '--confirm-credentials', error='confirmation_required')
        preview = self.cli('--preview')
        self.assertEqual(preview['target'], 'podkop')
        self.assertEqual(preview['credentials_omitted'], 1)
        self.assertFalse(preview['rules_exported'])
        self.assertIn('udp_rejection', preview['policy_omissions'])
        self.assertFalse(self.out.exists())
        save = ['--save', '--confirm-preview', preview['preview_token']]
        self.cli(*save, '--target', 'passwall2', error='approval_mismatch')
        self.cli(*save, '--include-credentials', '--confirm-credentials', error='preview_expired')
        with patch.object(time, 'time', return_value=preview['preview_expires_at']):
            self.cli(*save, error='preview_expired')
        self.assertEqual(self.cli(*save)['code'], 'saved')
        self.assertFalse(self.state.exists())
        self.assertEqual(json.loads(self.out.read_bytes()), dict(
            type='http', server='first.invalid', server_port=9443,
            tls=dict(enabled=True, insecure=False, server_name='first.invalid')))
        self.assertEqual(self.out.stat().st_size, preview['bytes'])
        if os.name == 'posix':
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
        self.cli(*save, error='output_exists')
        self.cli('--refresh', error='approval_unavailable')

    def test_rank_and_refresh_single_outbound_with_desktop_measurements(self):
        self.cli('--preview', error='measurements_required')
        self.write([f'{link}#PWB%20{i:02}' for i, link in enumerate(self.links, 1)])
        self.measure([4, 1, 3])
        options = ['--measurements', str(self.checks), '--include-credentials', '--confirm-credentials']
        review = self.cli('--preview-refresh', *options)
        self.assertEqual(review['included_positions'], [1])
        self.assertEqual(review['omitted_positions'], [0, 2])
        self.assertEqual(review['limit_reason'], 'count')
        self.cli('--enable-refresh', '--confirm-preview', review['preview_token'], *options)
        self.assertEqual(json.loads(self.out.read_bytes()), dict(
            type='socks', version='5', network='tcp', server='2001:db8::1', server_port=1080))
        self.measure([1, 4, 3])
        self.assertEqual(self.cli('--refresh', *options)['credentials_included'], 1)
        obj = json.loads(self.out.read_bytes())
        self.assertEqual((obj['username'], obj['password']), ('LOGIN+', 'PASS?@#:%'))
        self.measure([4, 3, 1], age=905)
        self.cli('--refresh', *options, error='checks_expired')
        self.cli('--revoke-refresh')
        self.cli('--refresh', *options, error='refresh_revoked')
        self.assertEqual(json.loads(self.out.read_bytes()), obj)

    def test_http_clash_policy_and_exact_byte_limit(self):
        self.args.extend(['--input-format', 'clash'])
        node = parse_exit(self.links[2], source=Source.OWNER_APPROVED)
        self.source.write_bytes(vpn_devices.render_clash([node], destination_policy=dict(schema=1, rules=[])).to_bytes())
        self.cli('--preview', error='podkop_policy_not_representable')
        remote = parse_exit('socks5h://dns.invalid:1080', source=Source.OWNER_APPROVED)
        self.source.write_bytes(vpn_devices.render_clash([remote]).to_bytes())
        self.cli('--preview', error='podkop_socks_dns_unproven')
        self.source.write_bytes(vpn_devices.render_clash([node]).to_bytes())
        expected = b'{"server":"third.invalid","server_port":80,"type":"http"}\n'
        self.cli('--preview', '--max-bytes', str(len(expected) - 1), error='profile_too_large')
        self.args.extend(['--max-bytes', str(len(expected))])
        token = self.cli('--preview')['preview_token']
        self.cli('--save', '--confirm-preview', token)
        self.assertEqual(self.out.read_bytes(), expected)

    def test_reject_omitted_candidates_and_unconfirmed_policy(self):
        for link, code in [('socks5h://dns.invalid:1080', 'podkop_remote_dns_unsupported'),
                           ('socks4://old.invalid:1080', 'podkop_scheme_unsupported'),
                           ('https://first.invalid:9443', 'podkop_duplicate_node')]:
            self.write([*self.links, link])
            self.cli('--preview', error=code)
        self.args.remove('--confirm-nodes-only')
        self.cli('--preview', error='nodes_only_confirmation_required')
        self.args.remove('--confirm-owner')
        self.cli('--preview', error='confirmation_required')
        self.assertFalse(self.state.exists())
        self.assertFalse(self.out.exists())

    def test_recheck_omitted_candidate_and_private_source(self):
        if os.name == 'posix':
            self.source.chmod(0o644)
            self.cli('--preview', error='unsafe_permissions')
            self.source.chmod(0o600)
        self.measure([1, 2, 3])
        self.args.extend(['--measurements', str(self.checks)])
        token = self.cli('--preview')['preview_token']
        self.write([*self.links[:2], 'http://changed.invalid:80'])
        self.measure([1, 2, 3])
        self.cli('--save', '--confirm-preview', token, error='preview_expired')
        self.assertFalse(self.out.exists())
