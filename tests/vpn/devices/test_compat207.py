"""One real, isolated server/client exchange per protocol of the approved device bundle."""
import json
import os
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_loopback as loopback
from proxy_workbench.vpn import core as vpn_core
from tests.vpn.devices import test_devicecompat199 as fixture


class ProtocolTests(unittest.TestCase):
    def test_unsupported_protocol_never_falls_back_to_plain_http(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for protocol in ('socks5h', 'unknown'):
                self.assertEqual(loopback.check('clash', None, None, protocol), 'loopback_unsupported')

    def test_synthetic_socks_selector_is_tcp_only(self):
        ports = vpn_core.Bindings(55501, 55502)
        clash = loopback._client('clash', ports, 55503, 'socks5')
        self.assertIs(clash['proxies'][0]['udp'], False)
        self.assertEqual(clash['rules'], ['NETWORK,UDP,REJECT', 'DST-PORT,55503,Personal', 'MATCH,REJECT'])
        sing = loopback._client('sing-box', ports, 55503, 'socks5')
        self.assertEqual(sing['route'], {'final': 'Personal', 'rules': [{'network': 'udp', 'action': 'reject'}]})
        self.assertEqual(sing['outbounds'][1]['version'], '5')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(fixture._ARCHIVE) and os.environ.get(fixture._SING),
                     'requires local macOS Mihomo archive and pinned sing-box')
class ProfileMatrixTests(unittest.TestCase):
    cli = fixture.InstalledPairTests.cli

    def setUp(self):
        fixture.InstalledPairTests.setUp(self)
        self.source = self.home / 'PRIVATE-file'
        self.source.write_text(self.source.read_text() +
                               'socks5://PRIVATE-login:PRIVATE-password@private-host.invalid:1080\n'
                               'socks5://second.invalid:1081\n')
        self.options = [*self.mihomo, *self.sing, fixture._FLAG]
        self.args = ['--client', 'clash', '--client', self.target, *self.options]

    def test_mixed_profiles_use_both_protocols_for_each_pinned_pair(self):
        launch = loopback._run

        def check_reservation(*args, reservation, **kwargs):
            address = ('127.0.0.1', args[2])
            self.assertEqual(reservation.getsockname(), address)
            with socket.socket() as other, self.assertRaises(OSError):
                other.bind(address)
            return launch(*args, reservation=reservation, **kwargs)

        with patch.object(loopback, '_run', side_effect=check_reservation) as launches:
            preview = self.cli(*self.args)
        for row in preview['clients']:
            self.assertEqual(row['client_check']['loopback_protocols'], {'http': 'passed', 'socks5': 'passed'}, row)
        calls = launches.call_args_list
        self.assertEqual(len(calls), 8)
        for i, kind in enumerate(('clash', 'sing-box')):
            for j, scheme in enumerate(('http', 'socks5')):
                server, client = [call.args for call in calls[i * 4 + j * 2:i * 4 + j * 2 + 2]]
                self.assertEqual(client[1], kind)
                for args in (server, client):
                    self.assertFalse(args[0].exists())
                    self.assertNotIn('.invalid', json.dumps(args[-1]))
                    self.assertNotIn('PRIVATE', json.dumps(args[-1]))
                inbound = 'port' if scheme == 'http' else 'socks-port'
                self.assertEqual(server[-1][inbound], client[3])
                self.assertNotIn('socks-port' if scheme == 'http' else 'port', server[-1])
                outbound = client[-1]['proxies'][0] if kind == 'clash' else client[-1]['outbounds'][1]
                self.assertEqual(outbound['server'], '127.0.0.1')
                self.assertEqual(outbound['type'], 'socks' if j and i else scheme)
        written = self.cli(*self.args, '--confirm', preview['confirmation'])
        self.assertTrue(written['written'])
        self.assertIs(json.loads((self.output / 'bundle.json').read_bytes())['loopback_required'], True)
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', preview['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        new = self.home / 'new'
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            for extra in ([], ['--reissue', str(new)]):
                refused = self.cli(*self.options[:-1], *extra, error=True)
                self.assertEqual(refused['code'], 'loopback_confirmation_required')
        table = self.cli(*self.options, '--reissue', str(new), '--table')
        self.assertEqual(table.count('http=passed, socks5=passed'), 2)
        self.assertFalse(new.exists())

    def test_one_failed_pair_blocks_initial_bundle_even_after_approval(self):
        self.source.write_text('socks5://private-host.invalid:1080\n')
        approved = self.cli(*self.args)
        self.assertTrue(approved['confirmation'])
        original = loopback._client

        def wrong_password(kind, *args):
            config = original(kind, *args)
            if kind == 'sing-box':
                config['outbounds'][1]['password'] = 'wrong'
            return config

        with patch.object(loopback, '_client', side_effect=wrong_password):
            preview = self.cli(*self.args)
            self.assertTrue(preview['clients'][0]['ready'])
            check = preview['clients'][1]['client_check']
            self.assertEqual(check['compatibility'], 'unverified')
            self.assertNotEqual(check['loopback_protocols']['socks5'], 'passed')
            self.assertIsNone(preview['confirmation'])
            self.assertNotIn('manifest_sha256', preview)
            failure = self.cli(*self.args, '--confirm', approved['confirmation'], error=True)
            self.assertEqual(failure['code'], 'loopback_incomplete')
        self.assertFalse(self.output.exists())

    def test_https_is_not_certified_by_an_http_probe(self):
        self.source.write_text('https://private-host.invalid:8443\n')
        original = loopback._client

        def downgrade(kind, ports, destination, protocol):
            self.assertEqual(protocol, 'https')
            return original(kind, ports, destination, 'http')

        with (patch.object(loopback, '_client', side_effect=downgrade),
              patch.object(loopback, '_run', side_effect=AssertionError('unexpected launch'))):
            plan = self.cli(*self.args)
        self.assertIsNone(plan['confirmation'])
        for row in plan['clients']:
            self.assertEqual(row['client_check']['loopback_protocols'], {'https': 'loopback_failed'})
            self.assertFalse(row['ready'])
