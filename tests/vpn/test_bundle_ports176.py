"""Preserve destination TCP filters across private selectors and checked reissues."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.sharing import server as vpn_subscription, region as vpn_subscription_region
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn.devices import test_client_versions149 as clients, test_devicecompat199 as native
from tests.vpn.devices import test_server_compat192 as snapshots


_KINDS = ('clash', 'sing-box')
_TARGETS = ['--client', 'clash', '--client', 'sing-box@1.14.0']
_PORTS = (1, 443, 8443, 65535)
_POOL = tuple(parse_exit(f'https://PRIVATE-login:PRIVATE-password@{host}.invalid:8443',
                         source=Source.OWNER_APPROVED) for host in ('private-host', 'second'))


def issued(kind, ports=_PORTS, *, credentials=True, pool=_POOL):
    # Use the same transformations as a regional refresh, including the
    # empty list which is always delivered as explicit site rejections.
    policy = dict(schema=1, rules=[dict(match=name + '.invalid', action=action)
                                   for name, action in [('stop', 'allow'), ('first', 'allow'),
                                                        ('blocked', 'block'), ('last', 'allow')]])
    rules = dict(count=4, block=[1])
    if ports is not None:
        rules['allowed_ports'] = list(ports)
    narrowed = vpn_subscription_region._restrict(policy, dict(subscription_rules=rules))
    return vpn_subscription.render_profile(pool, kind, credentials, credentials, narrowed,
                                           allowed_ports=ports or None)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private directory creation unavailable')
class PortSelectors(unittest.TestCase):
    cli = clients.ClientVersions.cli

    def setUp(self):
        clients.ClientVersions.setUp(self)
        self.source = Path(self.base[2])
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))

    def test_round_trip_full_profiles_with_and_without_saved_logins(self):
        for kind in _KINDS:
            for index, (ports, credentials) in enumerate([(_PORTS, True), (tuple(range(1, 33)), False),
                                                           ((), True), (None, True)]):
                with self.subTest(kind=kind, ports=ports, credentials=credentials):
                    self.base[4] = kind
                    output = self.home / f'out-{kind}-{index}'
                    self.base[6] = str(output)
                    self.source.write_bytes(issued(kind, ports, credentials=credentials))
                    args = [*_TARGETS, '--client', 'links', '--client', 'base64', '--client', 'sing-box@1.10.0']
                    preview = self.cli(*args)
                    self.assertTrue(preview['destination_restricted'])
                    self.assertFalse(output.exists())
                    self.assertNotIn('.invalid', json.dumps(preview))
                    if ports is None:
                        self.assertNotIn('allowed_tcp_port_count', preview)
                    else:
                        self.assertEqual(preview['allowed_tcp_port_count'], len(ports))
                        self.assertIn(f'Allowed TCP destination ports (count) {len(ports)}',
                                      self.cli(*args, '--table'))
                    rows = preview['clients']
                    self.assertEqual([r['ready'] for r in rows], [True, True, False, False, False])
                    for row in rows[2:4]:
                        self.assertEqual(row['rejected'], {'unsupported_policy': [1, 2]})
                    self.assertEqual(rows[-1]['rejected'], {'incompatible_target': [1, 2]})
                    self.assertTrue(self.cli(*args, '--confirm', preview['confirmation'])['written'])
                    self.assertEqual({p.name for p in output.iterdir()}, {r['filename'] for r in rows[:2]})
                    for target, row in zip(_KINDS, rows[:2], strict=True):
                        # Omitting usernames reverses the order of the recomputed
                        # exit IDs in this fixture. Keep the original default.
                        self.assertEqual((output / row['filename']).read_bytes(),
                                         issued(target, ports, credentials=credentials))

    def test_confirmations_bind_ports_and_credentials_and_cannot_approve_lost_rules(self):
        self.base[4] = 'clash'
        self.source.write_bytes(issued('clash'))
        self.base.pop()
        self.assertEqual(self.cli(*_TARGETS, error=True)['code'], 'confirmation_required')
        self.base.pop()
        preview = self.cli(*_TARGETS)
        self.assertFalse(preview['include_credentials'])
        confirm = ['--confirm', preview['confirmation']]
        self.assertEqual(self.cli(*_TARGETS, '--include-credentials', '--confirm-credentials', *confirm,
                                  error=True)['code'], 'plan_changed')
        self.source.write_bytes(issued('clash', (1, 443, 8444, 65535)))
        self.assertEqual(self.cli(*_TARGETS, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())
        self.source.write_bytes(issued('clash'))
        self.assertTrue(self.cli(*_TARGETS, *confirm)['written'])
        for kind, row in zip(_KINDS, preview['clients'], strict=True):
            self.assertEqual((self.output / row['filename']).read_bytes(), issued(kind, credentials=False))

    def test_selectors_without_site_rules_keep_the_old_udp_only_restriction(self):
        for kind in _KINDS:
            self.base[4] = kind
            self.source.write_bytes(vpn_devices.RENDERERS[kind](_POOL).to_bytes())
            preview = self.cli(*_TARGETS, '--client', 'links')
            self.assertFalse(preview['destination_restricted'])
            self.assertNotIn('allowed_tcp_port_count', preview)
            self.assertEqual([r['ready'] for r in preview['clients']], [True, True, False])
            self.assertEqual(preview['clients'][-1]['rejected'], {'udp_policy_not_representable': [1, 2]})

    def test_hiddify_refused_without_starting_the_parser(self):
        for kind in _KINDS:
            self.base[4] = kind
            self.source.write_bytes(issued(kind))
            plan = self.cli('--client', 'hiddify', '--check-client', 'hiddify', str(self.home / 'absent'),
                            '0' * 64, '--confirm-client-check')
            row, = plan['clients']
            self.assertEqual(row['rejected'], {'unsupported_policy': [1, 2]})
            self.assertEqual(row['client_check']['status'], 'not_run')
            self.assertIsNone(plan['confirmation'])

    def test_stripping_logins_cannot_create_an_unreadable_selector(self):
        other = parse_exit('https://PRIVATE-new:PRIVATE-password@private-host.invalid:8443',
                           source=Source.OWNER_APPROVED)
        self.base[4] = 'clash'
        self.source.write_bytes(issued('clash', pool=[_POOL[0], other]))
        self.assertTrue(all(row['ready'] for row in self.cli(*_TARGETS)['clients']))
        self.base = self.base[:-2]
        self.assertEqual(self.cli(*_TARGETS, error=True)['code'], 'duplicate_exit')
        self.assertFalse(self.output.exists())

    def test_adjacent_allowed_sites_at_the_maximum_rule_count(self):
        ports = tuple(range(1, 33))
        policy = dict(schema=1, rules=[dict(match=f'site{i}.invalid', action='allow') for i in range(256)])
        self.base[4] = 'clash'
        self.source.write_bytes(vpn_subscription.render_profile(_POOL, 'clash', True, True, policy,
                                                                 allowed_ports=ports))
        plan = self.cli(*_TARGETS)
        self.assertEqual(plan['allowed_tcp_port_count'], 32)
        self.assertTrue(self.cli(*_TARGETS, '--confirm', plan['confirmation'])['written'])
        sing = json.loads((self.output / 'sing-box-1.14.0.json').read_bytes())
        self.assertEqual(len(sing['route']['rules']), 258)
        for i, row in enumerate(sing['route']['rules'][1:-1]):
            self.assertEqual(row, dict(action='route', outbound='Personal', domain=[f'site{i}.invalid'],
                                       network='tcp', port=list(ports)))

    def refuse(self, data):
        self.source.write_bytes(data)
        self.assertIn(self.cli(*_TARGETS, error=True)['code'], ('invalid_profile', 'invalid_policy'))
        self.assertFalse(self.output.exists())

    def test_port_groups_must_be_uniform_complete_and_canonical(self):
        self.base[4] = 'clash'
        self.refuse(b'mode: rule\nrules:\n  - MATCH,DIRECT\n')
        clash = json.loads(issued('clash', (443, 8443)))
        start, block, first, second, denied, third, fourth, end = clash['rules']
        for allows in ([second, first], [first, first], [first], ['DOMAIN,first.invalid,Personal'],
                       [first.replace('443', '0443'), second], [first.replace('TCP', 'UDP'), second],
                       [first.replace('443', '65536')], [first.replace('DOMAIN,', 'DOMAIN-SUFFIX,'), second],
                       [first, second, denied, first, second], [first.replace('443', str(p)) for p in range(1, 34)]):
            clash['rules'] = [start, block, *allows, denied, third, fourth, end]
            self.refuse(json.dumps(clash).encode())
        self.base[4] = 'sing-box'
        for ports in ([], 443, None, [False], [True], [443.0], ['443'], [-1], [0], [65536], [443, 80],
                      [443, 443], [443], list(range(1, 34))):
            doc = json.loads(issued('sing-box', (443, 8443)))
            doc['route']['rules'][2]['port'] = ports
            self.refuse(json.dumps(doc).encode())
        for fields in (dict(network='udp'), dict(port_range=['1:443']), dict(outbound='direct'),
                       dict(domain=['first.invalid', 'last.invalid']), dict(domain=['last.invalid'])):
            doc = json.loads(issued('sing-box'))
            doc['route']['rules'][2].update(fields)
            self.refuse(json.dumps(doc).encode())
        for key in ('network', 'port'):
            doc = json.loads(issued('sing-box'))
            del doc['route']['rules'][2][key]
            self.refuse(json.dumps(doc).encode())

    def test_reject_other_exits_direct_routes_and_extra_fields(self):
        for kind in _KINDS:
            self.base[4] = kind
            data = issued(kind)
            self.refuse(data.replace(b'"rules":', b'"rules":[],"rules":', 1))
            for variant in ('extra', 'direct', 'http', 'udp', 'selector', 'dns'):
                doc = json.loads(data)
                clash = kind == 'clash'
                members = doc['proxies'] if clash else doc['outbounds']
                rules = doc.get('route', doc)['rules']
                if variant == 'extra':
                    members.append(deepcopy(members[-1]))
                if variant == 'direct':
                    rules[-1] = 'MATCH,DIRECT' if clash else dict(action='route', outbound='direct')
                if variant == 'http':
                    if clash:
                        members[-1].pop('skip-cert-verify')
                        members[-1]['tls'] = False
                    else:
                        members[-1].pop('tls')
                if variant == 'udp':
                    rules.pop(0)
                if variant == 'selector':
                    (doc['proxy-groups'][0]['proxies'] if clash else members[0]['outbounds']).append('DIRECT')
                if variant == 'dns':
                    doc['dns'] = {}
                self.refuse(json.dumps(doc).encode())

    def test_renderer_must_keep_ports_on_each_member_group_and_final_write(self):
        self.base[4] = 'clash'
        self.source.write_bytes(issued('clash'))
        args = _TARGETS[2:]
        confirmation = self.cli(*args)['confirmation']
        for changed_call in (1, 3, 4):
            calls = 0

            def change(pool, **options):
                nonlocal calls
                calls += 1
                if calls == changed_call:
                    options.pop('allowed_ports')
                return vpn_devices.render_sing_box(pool, **options)

            with patch.dict(vpn_devices.RENDERERS, {'sing-box': change}):
                if changed_call == 4:
                    result = self.cli(*args, '--confirm', confirmation, error=True)
                    self.assertEqual(result['code'], 'render_mismatch')
                else:
                    plan = self.cli(*args)
                    self.assertIsNone(plan['confirmation'])
                    self.assertIn('render_mismatch', plan['clients'][0]['rejected'])
                self.assertFalse(self.output.exists())

    def test_extra_choice_cannot_be_hidden_by_restoring_the_original_tags(self):
        self.base[4] = 'clash'
        self.source.write_bytes(issued('clash', credentials=False))
        confirmation = self.cli(*_TARGETS[2:])['confirmation']
        calls = 0

        def extra_choice(pool, **options):
            nonlocal calls
            calls += 1
            result = vpn_devices.render_sing_box(pool, **options)
            if calls == 4:
                doc = json.loads(result.to_bytes())
                doc['outbounds'][0]['outbounds'].append('direct')
                return type(result)(json.dumps(doc).encode())
            return result

        with patch.dict(vpn_devices.RENDERERS, {'sing-box': extra_choice}):
            outcome = self.cli(*_TARGETS[2:], '--confirm', confirmation, error=True)
            self.assertEqual(outcome['code'], 'invalid_policy')
            self.assertFalse(self.output.exists())


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class CheckedReissue(snapshots.SnapshotCommands, unittest.TestCase):
    pin = clients.ClientVersions.pin

    def test_saved_files_require_consent_and_the_reissue_keeps_verified_bytes(self):
        clients.ClientVersions.setUp(self)
        self.base[4] = 'sing-box'
        Path(self.base[2]).write_bytes(issued('sing-box', pool=_POOL[:1]))
        self.save(self.pin()[-2:], self.pin('sing-box@1.14.0', name='sing')[-2:], '1.14.0')
        files = self.cli('--verify-files', error=True)
        self.assertEqual(files['bundles'][0]['code'], 'credential_confirmation_required')
        self.base.append('--confirm-credentials')
        self.assertTrue(self.cli('--verify-files')['ok'])
        self.assertTrue(self.cli(*self.options)['ok'])
        output = self.home / 'new'
        options = [*self.options, '--reissue', str(output)]
        plan = self.cli(*options)
        self.assertFalse(output.exists())
        self.assertTrue(self.cli(*options, '--confirm', plan['confirmation'])['written'])
        for row in plan['clients']:
            name = row['filename']
            data = (output / name).read_bytes()
            self.assertEqual(data, (self.output / name).read_bytes())
            self.assertEqual(data, issued(row['client'], pool=_POOL[:1]))
        self.base[2:5] = [str(output), '--manifest-sha256', plan['manifest_sha256']]
        self.assertTrue(self.cli('--verify-files')['ok'])
        (output / 'personal-device.yaml').write_bytes(issued('clash', None, pool=_POOL[:1]))
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            self.assertEqual(self.cli(*self.options, error=True)['code'], 'profile_mismatch')


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mihomo and sing-box')
class InstalledChecks(unittest.TestCase):
    setUp = native.InstalledPairTests.setUp
    cli = clients.ClientVersions.cli

    def test_offline_validators_accept_both_conversions(self):
        args = ['--client', 'clash', '--client', self.target, *self.mihomo, *self.sing]
        for kind in _KINDS:
            self.base[4] = kind
            self.base[6] = str(self.home / kind)
            Path(self.base[2]).write_bytes(issued(kind))
            plan = self.cli(*args)
            self.assertEqual([row['client_check']['status'] for row in plan['clients']], ['passed'] * 2)
            result = self.cli(*args, '--confirm', plan['confirmation'])
            self.assertTrue(result['written'])
            for row in result['clients']:
                self.assertEqual((Path(self.base[6]) / row['filename']).read_bytes(), issued(row['client']))
