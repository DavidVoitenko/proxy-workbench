"""Private Mihomo handoff through ssh-port host with synthetic SSH credentials and offline TLS."""
from contextlib import redirect_stderr
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as check
from proxy_workbench.vpn.ssh import host as ssh_host
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from tests.vpn.clients import test_host_sing_box162 as lab
from tests.integrations.telegram.test_telegram_profile139 import Page


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary Linux or macOS login')
class MihomoHost(unittest.TestCase):
    cli = lab.SingBoxHost.cli
    exchange = lab.SingBoxHost.exchange
    process = lab.SingBoxHost.process
    save = lab.SingBoxHost.save

    def setUp(self):
        lab.SingBoxHost.setUp(self)
        self.args.append('--mihomo')
        self.folder = self.base / 'profiles'
        self.policy = self.base / 'requirements.json'

    def approve(self):
        flags = lab.SingBoxHost.approve(self)
        if '--check-subscription' in self.args:
            flags.append('--confirm-client-check')
        return flags

    def policy_file(self, **minimum):
        self.policy.write_text(json.dumps(dict(schema=1, serverVersion='1.14.11',
                                               minClientVer=minimum or {'mihomo': '1.19.35'})))
        self.policy.chmod(0o600)

    def enable_check(self):
        self.policy_file()
        self.args.extend(['--check-subscription', 'installed', str(self.policy)])

    def simulate(self):
        self.enable_check()
        self.binary = self.base / 'fixture'
        self.binary.write_bytes(b'local validator fixture')
        self.binary.chmod(0o500)
        self.selection = self.base / 'active.json'
        self.selection.write_bytes(b'fixture')
        self.pin = (self.binary, hashlib.sha256(self.binary.read_bytes()).hexdigest(), 'v1.19.35')
        self.enterContext(patch.object(vpn_distribution, 'resolve_pinned', return_value=self.pin))
        success = dict(status='passed', installed_version='1.19.35')
        return self.enterContext(patch.object(check, 'check', return_value=success))

    def test_exclusive_format_changes_approval_for_both_saved_and_manual_hosts(self):
        for profile in (['--saved', 'files'], self.manual):
            self.args[2:self.args.index('--tls-name')] = profile
            self.assertEqual(self.cli('--sing-box', expected=2)['code'], 'invalid_arguments')
            approved = self.approve()
            self.args.pop()
            self.assertEqual(self.cli()['subscription_format'], 'base64')
            self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
            self.assertEqual(self.cli('--sing-box', *approved, expected=2)['code'], 'review_changed')
            self.args.append('--mihomo')
            self.assertEqual(self.cli('--confirm-client-check', expected=2)['code'], 'invalid_arguments')
        self.spawn.assert_not_called()

    def test_only_the_two_reviewed_choices_and_the_exact_service(self):
        with (patch.object(ssh_host, '_check_nodes', side_effect=AssertionError),
              patch.object(vpn_distribution, 'resolve_pinned', side_effect=AssertionError)):
            settings, (ready, closed) = self.exchange()
        self.assertEqual((ready['state'], ready['subscription_format'], ready['nodes']), ('serving', 'mihomo', 2))
        self.assertTrue(closed['cleanup_confirmed'])
        self.assertEqual({p.name for p in self.folder.iterdir()},
                         {'nodes.conf', 'subscription.conf', 'invite.html', 'mihomo.json'})
        self.assertTrue(all(not p.stat().st_mode & 0o077 for p in self.folder.iterdir()))
        body = (self.folder / 'mihomo.json').read_bytes()
        self.assertEqual(body, settings['body'].encode('ascii'))
        self.assertEqual(hashlib.sha256(body).hexdigest(), ready['subscription_sha256'])
        nodes = vpn_nodes.parse((self.folder / 'nodes.conf').read_bytes())
        self.assertEqual([node.credential for node in nodes], [settings['quic'], settings['tcp']])
        choices = ['Hysteria 2', 'Shadowsocks 2022']
        endpoint = dict(server=self.spec['server'], port=18443, udp=False)
        self.assertEqual(json.loads(body), {
            'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'log-level': 'silent',
            'find-process-mode': 'off', 'geo-auto-update': False, 'profile': {'store-selected': False},
            'proxies': [
                {**endpoint, 'type': 'hysteria2', 'name': choices[0], 'password': settings['quic'],
                 'sni': 'node.example.test', 'skip-cert-verify': False, 'alpn': ['h3']},
                dict(endpoint, type='ss', name=choices[1], password=settings['tcp'], cipher='2022-blake3-aes-256-gcm'),
            ],
            'proxy-groups': [dict(name='Personal', type='select', proxies=choices)],
            'rules': ['NETWORK,UDP,REJECT', 'AND,((NETWORK,TCP),(DOMAIN,service.example.test),(DST-PORT,443)),Personal',
                      'MATCH,REJECT'],
        })
        page = self.folder / 'invite.html'
        url = (self.folder / 'subscription.conf').read_text().strip()
        self.assertEqual(Page(page).links, [url])
        self.assertEqual(url, 'https://node.example.test:19443' + settings['path'])
        self.assertIn('Manually import mihomo.json', page.read_text())
        for secret in ('sing-box', settings['quic'], settings['tcp']):
            self.assertNotIn(secret, page.read_text())
        self.args = [*self.args[:4], '--data', str(self.base), '--check-closure', ready['receipt']]
        self.assertEqual(self.cli('--mihomo', expected=2)['code'], 'invalid_arguments')

    def test_incorrect_media_type_withholds_all_four_files(self):
        with redirect_stderr(io.StringIO()) as err:
            _, events = self.exchange(mismatch='type')
        self.assertEqual(events, [])
        self.assertEqual(json.loads(err.getvalue()), {'code': 'subscription_failed'})

    def test_minimum_and_explicit_validator_consent(self):
        probe = self.simulate()
        for policy, code in (({'sing-box': '1.14.9'}, 'invalid_server_requirements'),
                             ({'mihomo': '1.19.34'}, 'invalid_client_minimum'),
                             ({'mihomo': '1.19.36'}, 'version_too_old')):
            self.policy_file(**policy)
            self.assertEqual(self.cli(expected=2)['code'], code)
        self.policy_file()
        self.args[-2] = str(self.binary)
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_client_pin')
        self.args[-2] = 'installed'
        preview = self.cli()
        self.assertEqual(preview['service_requests'], 0)
        self.assertEqual(preview['subscription_client'], dict(program='mihomo', platform=vpn_distribution._target(),
                         version='1.19.35', minimum='1.19.35', sha256=self.pin[1], status='pending',
                         network_access=False, policy_sha256=hashlib.sha256(self.policy.read_bytes()).hexdigest()))
        self.assertEqual(self.cli(*self.approve()[:-1], expected=2)['code'], 'confirmation_required')
        approved = self.approve()
        self.assertEqual(self.cli('--check-nodes', *approved, expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli('--check-nodes')['service_requests'], 2)
        probe.assert_not_called()
        self.spawn.assert_not_called()

    def test_changed_files_failed_validation_or_different_banner_prevent_ssh(self):
        probe = self.simulate()
        for path in (self.policy, self.binary, self.selection):
            approved = self.approve()
            replacement = self.base / 'replacement'
            replacement.write_bytes(path.read_bytes())
            replacement.chmod(path.stat().st_mode & 0o777)
            replacement.replace(path)
            self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        probe.assert_not_called()
        probe.return_value = dict(status='invalid_config')
        self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'invalid_config')
        probe.return_value = dict(status='passed', installed_version='1.19.36')
        self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'version_mismatch')

        def changed(*args, **kwargs):
            self.selection.write_bytes(b'new selection')
            return dict(status='passed', installed_version='1.19.35')

        probe.side_effect = changed
        self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()
        self.assertFalse(self.folder.exists())

    def test_strict_check_uses_original_links_and_withholds_json_if_one_path_fails(self):
        probe = self.simulate()
        self.args.extend(['--check-nodes', '--require-all-nodes'])
        preview = self.cli()
        self.assertEqual(preview['service_requests'], 2)
        proc = self.process()
        proc.stdout.read.return_value = b''
        results = dict(checks=[dict(row=1, result='passed'), dict(row=2, result='path_unconfirmed')])
        with (patch.object(ssh_host, '_check_subscription'),
              patch.object(ssh_host, '_check_nodes', return_value=results) as checks):
            failure = self.cli('--confirm', preview['confirm'], '--confirm-client-check',
                               '--confirm-credentials', '--confirm-deploy', '--confirm-owner', expected=2)
        self.assertEqual(failure['code'], 'not_all_nodes_passed')
        probe.assert_called_once()
        checks.assert_called_once()
        _, _, raw, site, pin, _ = checks.call_args.args
        self.assertEqual((site, pin), ('service.example.test', self.pin))
        profile = json.loads(probe.call_args.args[3])
        self.assertEqual(vpn_nodes.parse(raw), vpn_nodes.parse(json.dumps({'proxies': profile['proxies']}).encode()))
        self.assertFalse(self.folder.exists())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'), 'requires pinned local Mihomo')
    def test_installed_mihomo_validates_exact_bytes_offline_before_ssh(self):
        self.enable_check()
        self.assertEqual(self.cli(expected=2)['code'], 'not_installed')
        vpn_distribution.install(self.base, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, tag = vpn_distribution.resolve_pinned(self.base)
        original = check._invoke
        profiles = []

        def validate(command, directory, *, version):
            self.spawn.assert_not_called()
            self.assertFalse(self.folder.exists())
            self.assertEqual(command[:len(check._isolation())], check._isolation())
            if not version:
                self.assertEqual(command[-5:], ['-t', '-d', '.', '-f', 'config.yaml'])
                profiles.append((directory / 'config.yaml').read_bytes())
            return original(command, directory, version=version)

        with patch.object(check, '_invoke', side_effect=validate) as probe:
            preview = self.cli()
            probe.assert_not_called()
            approved = self.approve()
            binary.chmod(0o700)
            with binary.open('r+b') as stream:
                changed = stream.read(1)[0] ^ 1
                stream.seek(0)
                stream.write(bytes([changed]))
            binary.chmod(0o500)
            self.assertEqual(self.cli(*approved, expected=2)['code'], 'binary_mismatch')
            probe.assert_not_called()
            self.spawn.assert_not_called()
            binary.chmod(0o700)
            with binary.open('r+b') as stream:
                stream.write(bytes([changed ^ 1]))
            binary.chmod(0o500)
            settings, (ready, _) = self.exchange()
        self.assertEqual(probe.call_count, 2)
        self.assertEqual(profiles, [settings['body'].encode('ascii')])
        self.assertEqual(profiles, [(self.folder / 'mihomo.json').read_bytes()])
        client = ready['subscription_client']
        self.assertEqual(client, dict(preview['subscription_client'], status='passed'))
        self.assertEqual((client['sha256'], client['version']), (digest, tag[1:]))
