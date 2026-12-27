"""Validate the exact generated file locally before a simulated SSH session."""
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as check
from proxy_workbench.vpn.clients import sing_box_pins
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.vpn.clients import test_host_sing_box162 as lab
from tests.vpn.ssh import test_host232 as manual


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary Linux or macOS login')
class SubscriptionGate(unittest.TestCase):
    cli = lab.SingBoxHost.cli
    exchange = lab.SingBoxHost.exchange
    process = lab.SingBoxHost.process
    save = lab.SingBoxHost.save

    def setUp(self):
        lab.SingBoxHost.setUp(self)
        self.policy = self.base / 'requirements.json'
        self.write_policy()
        self.target = vpn_distribution._target()
        self.binary = self.base / 'validator'
        self.binary.write_bytes(b'local validator fixture')
        self.binary.chmod(0o700)
        self.args.extend(['--sing-box', '--check-subscription', str(self.binary), str(self.policy)])

    def approve(self):
        return [*manual.HostReview.approve(self), '--confirm-client-check']

    def write_policy(self, version='1.14.11', **limits):
        self.policy.write_text(json.dumps(dict(schema=1, serverVersion=version,
                                               minClientVer=limits or {'sing-box': '1.14.11'})))
        self.policy.chmod(0o600)

    def simulate(self):
        pin = sing_box_pins.SING[self.target]
        data = self.binary.read_bytes()
        self.enterContext(patch.dict(sing_box_pins.SING, {
            self.target: dataclasses.replace(pin, sha256=hashlib.sha256(data).hexdigest(), size=len(data))}))
        return self.enterContext(patch.object(check, 'check', return_value=dict(status='passed')))

    def test_exact_arguments_review_and_same_profile_read_back(self):
        verify = self.simulate()
        review = self.cli()
        self.assertEqual(review['service_requests'], 0)
        client = review['subscription_client']
        self.assertEqual(client['status'], 'pending')
        self.assertFalse(client['network_access'])
        self.assertEqual(client['minimum'], '1.14.11')
        self.assertEqual(client['policy_sha256'], hashlib.sha256(self.policy.read_bytes()).hexdigest())
        self.assertNotIn(str(self.binary), json.dumps(review))
        self.assertEqual(self.cli(*self.approve()[:-1], expected=2)['code'], 'confirmation_required')
        verify.assert_not_called()
        self.spawn.assert_not_called()
        settings, reports = self.exchange()
        ready = reports[0]
        self.assertEqual(ready['subscription_client'], dict(client, status='passed'))
        verify.assert_called_once()
        self.assertEqual(verify.call_args.args[3], settings['body'].encode('ascii'))
        self.assertEqual(verify.call_args.kwargs['server'], (1, 14, 11))

    def test_policy_archive_and_declared_program_must_agree_without_starting_any_process(self):
        with patch.object(check, 'check', side_effect=AssertionError):
            for version, limits, failure in (
                ('1.14.10', {}, 'server_version_mismatch'),
                ('1.14.11', {'mihomo': '1.19.35'}, 'invalid_server_requirements'),
                ('1.14.11', {'sing-box': '1.14.12'}, 'version_too_old'),
                ('1.14.11', {'sing-box': '1.0.0'}, 'invalid_client_minimum'),
            ):
                self.write_policy(version, **limits)
                self.assertEqual(self.cli(expected=2)['code'], failure)
            self.write_policy()
            self.assertEqual(self.cli(expected=2)['code'], 'invalid_binary')
            self.assertEqual(self.cli('--confirm-client-check', expected=2)['code'], 'invalid_arguments')
            self.assertEqual(self.cli(*self.args[-3:], expected=2)['code'], 'invalid_arguments')
            self.args.remove('--sing-box')
            self.assertEqual(self.cli(expected=2)['code'], 'invalid_arguments')
        self.spawn.assert_not_called()

    def test_mihomo_requires_its_own_minimum_for_explicit_service_checks(self):
        verify = self.simulate()
        self.args.append('--check-nodes')
        with patch.object(vpn_distribution, 'resolve_pinned', return_value=(self.base/'core', 'a'*64, 'v1.19.35')):
            self.assertEqual(self.cli(expected=2)['code'], 'invalid_server_requirements')
            self.write_policy(**{'sing-box':'1.14.11', 'mihomo':'1.19.36'})
            self.assertEqual(self.cli(expected=2)['code'], 'version_too_old')
            self.write_policy(**{'sing-box':'1.14.11', 'mihomo':'1.19.35'})
            result = self.cli()
            self.assertEqual(result['subscription_client']['mihomo_minimum'], '1.19.35')
            self.assertEqual(result['service_requests'], 2)
        verify.assert_not_called()
        self.spawn.assert_not_called()

    def test_replaced_inputs_and_failed_or_invalidated_validation_do_not_contact_server(self):
        verify = self.simulate()
        for value in (self.binary, self.policy):
            approved = self.approve()
            new = self.base/'replacement'
            new.write_bytes(value.read_bytes())
            new.chmod(value.stat().st_mode & 0o777)
            new.replace(value)
            self.assertEqual(self.cli(*approved, expected=2)['code'], 'review_changed')
        verify.assert_not_called()
        verify.return_value = dict(status='invalid_profile')
        self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'invalid_profile')
        def change(*args, **kwargs):
            self.write_policy(**{'sing-box':'1.14.8'})
            return dict(status='passed')
        verify.side_effect = change
        self.assertEqual(self.cli(*self.approve(), expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()
        self.assertFalse((self.base/'profiles').exists())

    def test_strict_readiness_is_reviewed_and_an_incomplete_pair_cannot_publish(self):
        from proxy_workbench.vpn.ssh import host as ssh_host
        self.simulate()
        self.assertEqual(self.cli('--require-all-nodes', expected=2)['code'], 'invalid_arguments')
        self.args.append('--check-nodes')
        flags = ['--confirm-owner', '--confirm-deploy', '--confirm-credentials', '--confirm-client-check']
        with (patch.object(vpn_distribution, 'resolve_pinned', return_value=(self.base/'core', 'a'*64, 'v1.19.35')),
              patch.object(ssh_host, '_check_subscription'), patch.object(ssh_host, '_check_nodes') as check_nodes):
            self.write_policy(**{'sing-box':'1.14.11', 'mihomo':'1.19.35'})
            previous = self.cli()
            self.assertNotIn('all_nodes_required', previous)
            self.args.append('--require-all-nodes')
            plan = self.cli()
            self.assertTrue(plan['all_nodes_required'])
            self.assertEqual(plan['service_requests'], 2)
            self.assertEqual(self.cli(*flags, '--confirm', previous['confirm'], expected=2)['code'], 'review_changed')
            self.spawn.assert_not_called()
            proc = self.process()
            proc.stdout.read.return_value = b''
            check_nodes.return_value = dict(checks=[dict(row=1, result='path_unconfirmed'),
                                                     dict(row=2, result='passed')], preferred_row=2)
            result = self.cli(*flags, '--confirm', plan['confirm'], expected=2)
            self.assertEqual(result['code'], 'not_all_nodes_passed')
            proc.stdin.close.assert_called_once()
            proc.wait.assert_awaited_once()
            check_nodes.assert_called_once()
            self.assertFalse((self.base/'profiles').exists())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'), 'requires pinned local sing-box')
    def test_native_client_checks_the_exact_generated_file_before_ssh(self):
        self.args[-2] = str(Path(os.environ['PROXY_WORKBENCH_TEST_SING_BOX']).resolve())
        original = check.check
        def validate(*args, **kwargs):
            self.spawn.assert_not_called()
            self.assertFalse((self.base/'profiles').exists())
            return original(*args, **kwargs)
        with patch.object(check, 'check', side_effect=validate) as probe:
            settings, reports = self.exchange()
        self.assertEqual(probe.call_args.args[3], settings['body'].encode('ascii'))
        self.assertEqual(reports[0]['subscription_client']['status'], 'passed')
        self.assertEqual(reports[0]['subscription_client']['version'], '1.14.11')
