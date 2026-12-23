"""Profile-specific CONNECT checks through a single isolated Mihomo PID."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle, bundle_loopback as loopback
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.devices.bundle_running import Running
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices import test_bundle232 as batch
from tests.vpn import test_servercheck214 as live

_EXCHANGE = '--confirm-running-exchange'
_PROTOCOLS = '--confirm-running-protocols'


class ProtocolGuards(unittest.TestCase):
    def test_require_both_flags_and_reject_weakened_manifest(self):
        args = bundle._parser().parse_args([_PROTOCOLS])
        with self.assertRaisesRegex(VpnError, 'running_exchange_confirmation_required'):
            bundle._bundle(args)
        doc = dict(schema='device-bundle-check/1', server_source='running_core', server_sha256='0' * 64,
                   profiles={'clash': dict(installed='1.19.35', sha256='1' * 64)}, running_protocols_required=True)
        for changes in ({}, {'running_exchange_required': True, 'running_protocols_required': 1},
                        {'running_exchange_required': True, 'server_source': 'snapshot'}):
            raw = json.dumps({**doc, **changes}).encode()
            with self.assertRaisesRegex(VpnError, 'invalid_manifest'):
                bundle._approved_profiles(raw, hashlib.sha256(raw).hexdigest())

    def test_only_unauthenticated_socks5_upstream(self):
        ports = vpn_core.Bindings(32001, 32002)
        for kind in ('clash', 'sing-box'):
            config = loopback._client(kind, ports, 32003, 'socks5', upstream_auth=False)
            if kind == 'clash':
                proxy, = config['proxies']
                self.assertEqual((proxy['type'], proxy['port'], proxy['udp']), ('socks5', 32002, False))
            else:
                _, proxy = config['outbounds']
                self.assertEqual((proxy['type'], proxy['version'], proxy['server_port']), ('socks', '5', 32002))
            self.assertEqual(proxy['server'], '127.0.0.1')
            self.assertNotIn('username', proxy)
            self.assertNotIn('password', proxy)
            self.assertNotIn(ports.secret, json.dumps(config))
        for protocol in ('https', 'socks5h', 'unknown'):
            self.assertEqual(loopback.running_exchange(None, None, None, None, protocol=protocol),
                             'running_exchange_unsupported')

    def test_failed_second_hop_keeps_http_result_and_blocks_approval(self):
        running = Running(42, Path('PRIVATE'), b'a' * 32, 7890)
        server = bundle._Server({}, None, None, None, None, None, running, running_protocols=True)
        check = dict(status='passed', installed_version='1.19.35', compatibility='compatible')
        with patch.object(loopback, 'running_exchange', side_effect=['passed', 'running_exchange_failed']) as run:
            server.check_exchange('clash', None, check, ['http', 'socks5'])
            self.assertEqual([call.kwargs['protocol'] for call in run.call_args_list], ['http', 'socks5'])
        self.assertEqual(check['running_exchange_protocols'], {'http': 'passed', 'socks5': 'running_exchange_failed'})
        self.assertEqual(check['compatibility'], 'unverified')
        self.assertEqual(bundle._client_outcome([{'client_check': check}], False), 'client_unverified')
        self.assertIn('socks5=running_exchange_failed', bundle._exchange_label(check, running=True))
        with patch.object(loopback, 'running_exchange', side_effect=AssertionError):
            server.check_exchange('clash', None, check, ['socks5'])
        self.assertEqual(check['running_exchange_protocols'], {'http': 'not_run', 'socks5': 'not_run'})


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get(live._ARCHIVE) and os.environ.get(live._SING)
                     and socket.if_nameindex() == [(1, 'lo')], 'isolated Linux with both local cores')
class RunningProtocols(unittest.TestCase):
    setUp = live.RunningExchange.setUp
    start = live.RunningExchange.start
    cli = batch.RunningBatch.cli

    def export_bundle(self, directory, source, *flags):
        Path(self.export[1]).write_text(source)
        self.export[self.export.index('--output') + 1] = str(directory)
        plan = self.cli(*self.export, *flags)
        result = self.cli(*self.export, *flags, '--confirm', plan['confirmation'])
        self.assertTrue(result['written'])
        return ['--recheck-bundle', str(directory), plan['manifest_sha256']]

    def test_batch_same_pid_reissue_and_no_downgrade(self):
        config = self.start()
        original = config.read_bytes()
        other = self.home / 'other'
        flags = [_EXCHANGE, _PROTOCOLS]
        pairs = self.export_bundle(self.bundle, 'socks5://127.0.0.1:1080\n', *flags)
        pairs += self.export_bundle(other, 'http://127.0.0.1:8080\n')
        denied = self.cli(*pairs, _EXCHANGE, error=True)
        self.assertEqual([b['code'] for b in denied['bundles']], ['running_protocols_confirmation_required', 'not_run'])
        output = self.home / 'new'
        args = [*pairs, *flags, '--reissue-batch', str(output)]
        plan = self.cli(*args)
        self.assertFalse(output.exists())
        result = self.cli(*args, '--confirm', plan['confirmation'])
        self.assertTrue(result['written'])
        renewed = []
        for bundle in result['bundles']:
            raw = (output / bundle['directory'] / 'bundle.json').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), bundle['manifest_sha256'])
            self.assertTrue(json.loads(raw)['running_protocols_required'])
            self.assertNotIn(self.secret, raw)
            renewed.extend(['--recheck-bundle', str(output / bundle['directory']), bundle['manifest_sha256']])
        for doc in (plan, result, self.cli(*renewed, *flags)):
            self.assertTrue(doc['running_protocols_required'])
            for item, expected in zip(doc['bundles'], [{'http': 'passed', 'socks5': 'passed'}, {'http': 'passed'}],
                                      strict=True):
                checks = [row['client_check'] for row in item['clients']]
                self.assertEqual([r['program'] for r in checks], ['mihomo', 'sing-box'])
                for check in checks:
                    self.assertEqual(check['running_exchange_protocols'], expected)
                    self.assertEqual(check['running_exchange'], 'passed')
        self.assertEqual(config.read_bytes(), original)

    def test_https_is_not_plain_connect(self):
        self.start()
        pairs = self.export_bundle(self.bundle, 'http://127.0.0.1:8080\nsocks5://127.0.0.1:1080\n')
        pairs += self.export_bundle(self.home / 'other', 'https://127.0.0.1:8443\n')
        self.export[self.export.index('--output') + 1] = str(self.home / 'preview')
        refused = self.cli(*self.export, _EXCHANGE, _PROTOCOLS, error=True)
        self.assertEqual(refused['code'], 'running_exchange_incomplete')
        self.assertIsNone(refused['confirmation'])
        output = self.home / 'blocked'
        args = [*pairs, _EXCHANGE, '--reissue-batch', str(output)]
        old = self.cli(*args)
        result = self.cli(*args, _PROTOCOLS, '--confirm', old['confirmation'], error=True)
        self.assertFalse(output.exists())
        self.assertNotIn('confirmation', result)
        self.assertEqual(result['code'], 'batch_failed')
        first, second = result['bundles']
        for row in first['clients']:
            self.assertEqual(row['client_check']['running_exchange_protocols'], {'http': 'passed', 'socks5': 'passed'})
        for row in second['clients']:
            check = row['client_check']
            self.assertEqual(check['running_exchange_protocols']['https'], 'running_exchange_unsupported')
            self.assertEqual(check['compatibility'], 'unverified')
