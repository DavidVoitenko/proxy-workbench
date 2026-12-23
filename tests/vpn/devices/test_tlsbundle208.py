"""Authenticated TLS to the pinned local proxy, via both native client renderers."""
import os
import sys
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from proxy_workbench.vpn.devices import bundle_loopback as loopback
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.devices import test_devicecompat199 as fixture


class TLSGuards(unittest.TestCase):
    def test_renderer_must_enable_certificate_verification(self):
        ports = vpn_core.Bindings(55501, 55502)
        for kind in ('clash', 'sing-box'):
            with self.subTest(kind=kind):
                client = loopback._client(kind, ports, 55503, 'https')
                if kind == 'clash':
                    client['proxies'][0]['skip-cert-verify'] = True
                else:
                    client['outbounds'][1]['tls']['insecure'] = True
                with self.assertRaisesRegex(VpnError, 'loopback_failed'):
                    loopback._https(kind, {'port': ports.control_port}, client, ports.secret)

    def test_no_https_if_sandbox_is_unavailable(self):
        with (patch.object(loopback.sys, 'platform', 'linux'),
              patch.object(loopback.os, 'geteuid', return_value=1000, create=True),
              patch.object(loopback, '_identity', side_effect=AssertionError)):
            self.assertEqual(loopback.check('clash', None, None, 'https'), 'loopback_unavailable')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(fixture._ARCHIVE) and os.environ.get(fixture._SING),
                     'requires local macOS Mihomo archive and pinned sing-box')
class HTTPSPairTests(unittest.TestCase):
    cli = fixture.InstalledPairTests.cli

    def setUp(self):
        fixture.InstalledPairTests.setUp(self)
        source = self.home / 'PRIVATE-file'
        source.write_text(source.read_text().replace('http://', 'https://'))
        self.options = [*self.mihomo, *self.sing, fixture._FLAG]
        self.args = ['--client', 'clash', '--client', self.target, *self.options]

    def test_https_preview_write_and_reissue(self):
        with patch.object(loopback, '_run', wraps=loopback._run) as launches:
            preview = self.cli(*self.args)
        for row in preview['clients']:
            self.assertEqual(row['client_check']['loopback_protocols'], {'https': 'passed'}, preview)
        self.assertEqual(launches.call_count, 4)
        certificates = set()
        for i, kind in enumerate(('clash', 'sing-box')):
            server, client = [call.args for call in launches.call_args_list[i * 2:i * 2 + 2]]
            for args in (server, client):
                self.assertFalse(args[0].exists())
                self.assertNotIn('PRIVATE-login', str(args[-1]))
                self.assertNotIn('.invalid', str(args[-1]))
            self.assertNotIn('port', server[-1])
            listener, = server[-1]['listeners']
            self.assertEqual(listener['listen'], '127.0.0.1')
            self.assertEqual(listener['port'], client[3])
            self.assertEqual(client[1], kind)
            self.assertNotIn('PRIVATE KEY', str(client[-1]))
            cert = x509.load_pem_x509_certificate(listener['certificate'].encode())
            fingerprint = cert.fingerprint(hashes.SHA256()).hex()
            certificates.add(fingerprint)
            if kind == 'clash':
                proxy, = client[-1]['proxies']
                self.assertIs(proxy['tls'], True)
                self.assertIs(proxy['skip-cert-verify'], False)
                self.assertEqual(proxy['fingerprint'], fingerprint)
            else:
                tls = client[-1]['outbounds'][1]['tls']
                self.assertIs(tls['enabled'], True)
                self.assertIs(tls['insecure'], False)
                self.assertEqual(tls['certificate'], listener['certificate'])
        self.assertEqual(len(certificates), 2)
        written = self.cli(*self.args, '--confirm', preview['confirmation'])
        self.assertTrue(written['written'])
        for path in self.output.iterdir():
            for marker in ('CERTIFICATE', 'PRIVATE KEY', 'fingerprint', *certificates):
                self.assertNotIn(marker, path.read_text())

        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', preview['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        new = self.home / 'reissued'
        args = [*self.options, '--reissue', str(new)]
        plan = self.cli(*args)
        self.assertTrue(plan['confirmation'])
        self.assertFalse(new.exists())
        reissued = self.cli(*args, '--confirm', plan['confirmation'])
        self.assertTrue(reissued['written'])
        for row in reissued['clients']:
            self.assertEqual(row['client_check']['loopback_protocols'], {'https': 'passed'})
            self.assertEqual((self.output / row['filename']).read_bytes(), (new / row['filename']).read_bytes())

    def test_native_clients_reject_different_certificate_for_same_loopback_ip(self):
        configure = loopback._https

        def wrong_trust(kind, server, client, password):
            configure(kind, server, client, password)
            # Replace only the client trust material. Both certificates are
            # freshly generated for the correct IP and cover the test time.
            configure(kind, {'port': server['listeners'][0]['port']}, client, password)

        with patch.object(loopback, '_https', side_effect=wrong_trust):
            failed = self.cli(*self.args)
        for row in failed['clients']:
            check = row['client_check']
            self.assertIn(check['loopback_protocols']['https'], ('loopback_timeout', 'loopback_failed'))
            self.assertEqual(check['compatibility'], 'unverified')
            self.assertFalse(row['ready'])
        self.assertEqual(failed['code'], 'loopback_incomplete')
        self.assertIsNone(failed['confirmation'])
        self.assertFalse(self.output.exists())
