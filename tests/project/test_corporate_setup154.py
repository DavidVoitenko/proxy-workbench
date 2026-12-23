"""Opt-in test of the actual OpenSSL default CA file in a disposable Linux guest."""
import http.client
import os
import socket
import ssl
import sys
import unittest
from pathlib import Path

from tests.base import test_corporate_setup150 as setup
from tests.network.corporate.test_corporate_ca import pem
from tests.network.corporate.test_corporate_chain import cert_sha256


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_TRUST') == '1',
                     'requires explicitly selected disposable offline Linux VM')
class CorporateSystemTrust(unittest.TestCase):
    def test_guest_default_store(self):
        self.assertNotEqual(os.geteuid(), 0)
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        self.assertNotIn('SSL_CERT_FILE', os.environ)
        self.assertNotIn('SSL_CERT_DIR', os.environ)
        # Only accept a dedicated, empty RAM mount prepared by the VM's init.
        directory = Path('/etc/ssl')
        self.assertEqual(directory.resolve(strict=True), directory)
        mounts = [line.split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
        self.assertEqual([row[-3:-1] for row in mounts if row[4] == str(directory)], [['tmpfs', 'pwb-trust']])
        self.assertEqual(list(directory.iterdir()), [])
        store = directory / 'cert.pem'
        self.assertEqual(ssl.get_default_verify_paths().openssl_cafile, str(store))
        self.assertEqual(ssl.create_default_context().get_ca_certs(), [])

        fixture = setup.CorporateSetupTests()
        self.addCleanup(lambda: self.assertTrue(fixture.doCleanups()))
        fixture.start_service()  # No SSL hook, only the loopback guard.
        root = cert_sha256(fixture.root)
        pins = ['--root-sha256', root, '--confirm-sha256', fixture.pin,
                '--expected-leaf-sha256', cert_sha256(fixture.leaf)]
        denied = fixture.home / 'denied'

        def refused():
            fixture.cli(*pins, '--bundle-dir', str(denied), status=1, code='tls_certificate_rejected')
            self.assertFalse(denied.exists())
            client = http.client.HTTPSConnection('127.0.0.1', fixture.server.server_port, timeout=5)
            try:
                with self.assertRaises(ssl.SSLCertVerificationError):
                    client.request('GET', '/check')
            finally:
                client.close()
            self.assertEqual(fixture.server.requests, [])

        with store.open('xb') as stream:
            self.addCleanup(store.unlink, missing_ok=True)
            stream.write(pem(fixture.other))
            stream.flush()
            refused()
            stream.write(pem(fixture.root))

        self.assertEqual(ssl.get_default_verify_paths().cafile, str(store))
        preview = fixture.cli()
        self.assertEqual(preview['system_root_count'], 2)
        self.assertEqual(preview['verified_chain_sha256'], list(map(cert_sha256, (
            fixture.leaf, fixture.issuer, fixture.root))))
        self.assertEqual(preview['anchor_sha256'], root)
        self.assertEqual(preview['root_pem_sha256'], fixture.pin)
        self.assertFalse(preview['confirmed'])
        fixture.cli('--root-sha256', cert_sha256(fixture.other), '--confirm-sha256', fixture.pin,
                    '--bundle-dir', str(denied), status=1, code='root_fingerprint_mismatch')
        self.assertFalse(denied.exists())
        report = fixture.cli(*pins, '--bundle-dir', str(fixture.target), code='bundle_created')
        self.assertTrue(report['confirmed'])
        self.assertTrue(report['leaf_matches_expected'])
        exported = fixture.target / 'company-ca.pem'
        self.assertEqual(exported.read_bytes(), pem(fixture.root))
        self.assertEqual(store.read_bytes(), pem(fixture.other) + pem(fixture.root))
        client = http.client.HTTPSConnection('127.0.0.1', fixture.server.server_port, timeout=5)
        try:
            client.request('GET', '/check')
            response = client.getresponse()
            self.assertEqual((response.status, response.read()), (200, b'local-fixture'))
        finally:
            client.close()
        self.assertEqual(fixture.server.requests, [b'GET /check HTTP/1.1\r\n'])
        fixture.server.requests.clear()

        store.unlink()
        refused()
        self.assertEqual(exported.read_bytes(), pem(fixture.root))
        self.assertEqual(list(directory.iterdir()), [])
        print('Default CA file: rejected / selected 1 of 2, HTTP 200 / rejected with bundle still present',
              flush=True)
