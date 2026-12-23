"""Two independent stores, synthetic signatures and loopback TLS only."""
import base64
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
import sys
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.network.dns import lab_refresh as dns_lab_refresh
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.sites.regions import presets as region_presets
from tests.network.dns import test_dns_lab_encrypted as tls, test_gateway_dns169 as fixture
from tests.network.dns.test_dns_lab import case, cases


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class RegionalTransfer(unittest.TestCase):
    serve = tls.EncryptedComparisonTests.serve
    answers = staticmethod(fixture.GatewayDNS.answers)
    select_dns = fixture.GatewayDNS.select_dns

    def setUp(self):
        tls.EncryptedComparisonTests.setUp(self)  # includes the offline socket guard
        self.sender = self.directory / 'sender'
        self.data = self.directory / 'receiver'
        self.signer = Ed25519PrivateKey.generate()
        self.key = self.signer.public_key().public_bytes_raw().hex()
        self.now = int(time.time())
        self.operator = ['--public-key', self.key, '--country', 'DE']

    def cli(self, *args, status=0):
        with redirect_stdout(StringIO()) as out:
            code = __main__.main(list(map(str, args)))
        self.assertEqual(code, status, out.getvalue())
        for marker in (str(self.directory), self.key, '"signature"', '127.0.0.1', 'local-test-secret'):
            self.assertNotIn(marker, out.getvalue())
        return json.loads(out.getvalue())

    def release(self, revision, transport='dot', **changes):
        item = dict(warning=dict(en='Review', ru='Проверьте'),
                    options=dict(rate=5, workers=4, timeout=1, max_bytes=1024, request_profile='minimal'))
        countries = {'DE': dict(item, dns_lab=dict(profile='office', transport=transport)),
                     'NL' if revision == 7 else 'FR': item}
        doc = dict(schema=1, revision=revision, countries=countries,
                   issued_at=self.now - 60, expires_at=self.now + 600)
        doc.update(changes)
        signature = self.signer.sign(region_presets.signing_bytes(doc))
        return json.dumps(dict(doc, signature=base64.b64encode(signature).decode()), indent=2).encode()

    def send(self, revision, transport='dot'):
        raw = self.release(revision, transport)
        original = self.directory / 'original.json'
        original.write_bytes(raw)
        self.cli('region-presets', 'install', original, '--data', self.sender,
                 '--public-key', self.key, '--confirm')
        package = self.directory / f'{revision}.json'
        export = ['region-presets', 'export-dns', '--data', self.sender, *self.operator,
                  '--revision', revision, '--output', package]
        reply = self.cli(*export)
        self.assertEqual(reply['publisher_sha256'], digest(bytes.fromhex(self.key)))
        self.assertEqual(reply['release_sha256'], digest(raw))
        self.assertEqual(package.read_bytes(), raw)
        if os.name == 'posix':
            self.assertEqual(package.stat().st_mode & 0o077, 0)
        self.assertEqual(self.cli(*export, status=2)['error'], 'output_exists')
        return ['region-presets', 'import-dns', package, '--data', self.data,
                *self.operator, '--sha256', reply['release_sha256']]

    def test_exact_bytes_trust_time_and_no_writes_during_review(self):
        command = self.send(7)
        preview = self.cli(*command)
        self.assertEqual(preview['status'], 'preview')
        self.assertEqual(preview['added'], ['DE', 'NL'])
        self.assertEqual(self.cli(*command, '--confirm-import', '0' * 64, status=2)['error'], 'plan_changed')
        fake = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        self.assertEqual(self.cli(*(fake if a == self.key else a for a in command), status=2)['error'],
                         'invalid_signature')
        self.assertEqual(self.cli(*('NL' if a == 'DE' else a for a in command), status=2)['error'],
                         'dns_reference_unavailable')
        package = command[2]
        raw = package.read_bytes()
        package.write_bytes(raw + b'\n')
        self.assertEqual(self.cli(*command, status=2)['error'], 'release_digest_mismatch')
        for altered, reason in ((raw.replace(b'office', b'other'), 'invalid_signature'),
                                (self.release(7, expires_at=self.now), 'expired'),
                                (self.release(7, issued_at=self.now + 300), 'not_yet_valid'),
                                (self.release(7, 'udp'), 'invalid_dns_reference')):
            package.write_bytes(altered)
            self.assertEqual(self.cli(*command[:-1], digest(altered), status=2)['error'], reason)
        self.assertFalse(self.data.exists())

    def test_review_binds_history_and_failed_publication_preserves_floor(self):
        first, next_release = self.send(7), self.send(9, 'doh')
        stale = self.cli(*next_release)['preview_sha256']
        confirm = [*first, '--confirm-import', self.cli(*first)['preview_sha256']]
        self.assertEqual(self.cli(*confirm)['status'], 'installed')
        self.assertEqual(self.cli(*confirm)['status'], 'unchanged')
        self.assertEqual(self.cli(*next_release, '--confirm-import', stale, status=2)['error'], 'plan_changed')
        review = self.cli(*next_release)
        self.assertEqual((review['changed'], review['removed'], review['added']), (['DE'], ['NL'], ['FR']))
        self.assertEqual(review['previous_dns_lab']['transport'], 'dot')
        retry = [*next_release, '--confirm-import', review['preview_sha256']]
        with patch.object(region_presets.os, 'replace', side_effect=OSError):
            self.assertEqual(self.cli(*retry, status=2)['error'], 'storage_error')
        self.assertEqual(self.cli(*first)['status'], 'unchanged')
        self.assertEqual(self.cli(*retry)['status'], 'installed')
        self.assertEqual(self.cli(*first, status=2)['error'], 'revision_not_newer')
        other = self.release(9)
        next_release[2].write_bytes(other)
        self.assertEqual(self.cli(*next_release[:-1], digest(other), status=2)['error'], 'revision_conflict')

    def apply_command(self, revision, transport):
        delivery = self.send(revision, transport)
        review = self.cli(*delivery)
        self.cli(*delivery, '--confirm-import', review['preview_sha256'])
        self.select_dns(transport, credentials=True)
        binding = json.loads(self.saved.read_bytes())['binding_sha256']
        return ['dns-lab', 'run-region', '--data', self.data, '--region-preset', 'DE',
                '--region-key', self.key, '--region-revision', revision, '--confirm-region',
                '--local-profile', 'office', self.source, self.saved, binding, '--ca-file', self.ca_file,
                '--cases', self.questions, '--rounds', 2, '--confirm-owner', '--confirm-credentials',
                '--confirm-mihomo-ca-sha256', digest(self.ca_file.read_bytes()), '--region-sha256', delivery[-1]]

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'directory exchange')
    def test_receiver_refresh_retries_before_and_after_atomic_exchange(self):
        self.source = self.directory / 'input.yaml'
        self.questions = self.directory / 'cases.json'
        self.questions.write_text(json.dumps(cases(case())))
        self.entry = personal.parse_entry('http://test:local-test-secret@private.invalid:8080')
        pair = self.data / 'dns-lab'

        def snapshot():
            return {p.name: p.read_bytes() for p in pair.iterdir()}

        initial = self.apply_command(7, 'dot')
        self.cli(*initial, '--save-desktop-pair', self.source, self.data)
        old = snapshot()
        pin = json.loads(old['gateway.json'])['binding_sha256']
        run = self.apply_command(8, 'doh')
        refresh = ['--refresh-desktop-pair', '7', pin]
        self.assertEqual(self.cli(*run[:-1], '0' * 64, *refresh, status=2)['reason'], 'release_digest_mismatch')
        self.assertEqual(self.cli(*('other' if a == 'office' else a for a in run), *refresh,
                                  status=2)['reason'], 'dns_profile_unapproved')
        self.assertEqual(self.server.received, [])
        with patch.object(dns_lab_refresh, '_exchange', side_effect=InterruptedError):
            self.assertEqual(self.cli(*run, *refresh, status=2)['reason'], 'output_unwritable')
        self.assertEqual(snapshot(), old)
        self.assertEqual(self.cli(*run, *refresh)['profile']['status'], 'updated')
        ino = pair.stat().st_ino
        updated = snapshot()
        self.assertIn(b'local-test-secret', updated['mihomo.json'])
        self.assertEqual(json.loads(updated['gateway.json'])['transport'], 'doh')
        self.assertEqual(json.loads(updated['mihomo.json'])['dns']['nameserver'],
                         ['https://' + self.server.address + '/dns-query'])
        self.assertEqual(self.cli(*run, *refresh)['profile']['status'], 'unchanged')
        self.assertEqual(pair.stat().st_ino, ino)
        self.assertEqual(snapshot(), updated)
        (pair / 'mihomo.json').write_bytes(updated['mihomo.json'] + b' ')
        self.assertEqual(self.cli(*run, *refresh, status=2)['reason'], 'invalid_previous_pair')
        self.assertEqual(len(self.server.received), 6)
