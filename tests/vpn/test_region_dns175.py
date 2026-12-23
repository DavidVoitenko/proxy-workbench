"""One offline CLI flow with disposable TLS stands and an in-memory mirror."""
import base64
from contextlib import redirect_stdout
from io import StringIO
import json
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.delivery.catalog import releases as asset_catalog
from proxy_workbench.network.dns import lab
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.network.dns import test_dns_lab_encrypted as tls
from tests.network.dns.test_dns_lab import case, cases


class RegionalDNS(unittest.TestCase):
    serve = tls.EncryptedComparisonTests.serve

    def cli(self, *args, status=0):
        with redirect_stdout(StringIO()) as out:
            code = __main__.main(list(map(str, args)))
        self.assertEqual(code, status, out.getvalue())
        tls.EncryptedComparisonTests.private(self, out.getvalue().encode())
        return json.loads(out.getvalue())

    def test_signed_update_chooses_only_a_locally_pinned_selection(self):
        tls.EncryptedComparisonTests.setUp(self)  # includes the offline socket guard
        source = self.directory / 'input.yaml'
        node = vpn_exits.parse_exit('https://proxy.test:8443', source=vpn_exits.Source.OWNER_APPROVED)
        source.write_bytes(vpn_devices.render_clash([node]).to_bytes())
        questions = self.directory / 'cases.json'
        questions.write_text(json.dumps(cases(case())))
        inputs = ['--cases', questions, '--ca-file', self.ca_file]
        profiles = []
        winners = []
        for name, transport in (('office', 'dot'), ('home', 'doh')):
            selection = self.directory / f'{name}.json'
            wrong = self.serve(doh=transport == 'doh', zone=lab.LoopbackZone({}))
            winner = self.serve(doh=transport == 'doh')
            # One wrong answer source deliberately fails. The other wins on coverage.
            saved = self.cli('dns-lab', 'servers', '--server', wrong.address, '--server', winner.address,
                             '--transport', transport, '--rounds', '2', '--save-lab-profile', source,
                             selection, '--confirm-owner', *inputs, status=1)
            self.assertEqual(saved['profile']['server'], 'server_2')
            pin = json.loads(selection.read_bytes())['binding_sha256']
            profiles.extend(['--local-profile', name, source, selection, pin])
            winner.received.clear()
            winners.append(winner)

        secret = Ed25519PrivateKey.generate()
        key = secret.public_key().public_bytes_raw().hex()
        data = ['--data', self.directory]
        operator = [*data, '--public-key', key, '--country', 'DE']
        approved = ['--confirm-region', '--confirm-owner']
        run = ['dns-lab', 'run-region', *inputs, *data, '--region-preset', 'DE', '--region-key', key,
               '--region-revision', '7']

        def update(revision, ref, status=0):
            now = int(time.time())
            options = dict(rate=5, workers=4, timeout=1, max_bytes=1024, request_profile='minimal')
            settings = dict(options=options, warning=dict(en='Review', ru='Проверьте'))
            if ref is not None:
                settings['dns_lab'] = ref
            doc = dict(schema=1, issued_at=now - 60, expires_at=now + 600,
                       revision=revision, countries=dict(DE=settings))
            doc['signature'] = base64.b64encode(secret.sign(region_presets.signing_bytes(doc))).decode()
            with patch.object(asset_catalog._Mirrors, 'get', return_value=json.dumps(doc).encode()):
                return self.cli('region-presets', 'update', '--mirror', 'gcs:bucket-a',
                                '--allow-download', '--confirm', *operator, status=status)

        home = dict(profile='home', transport='doh')
        update(7, home)
        self.assertEqual(self.cli('region-presets', 'show', *operator)['dns_lab'], home)
        for change in (dict(profile='https://invalid.test'), dict(transport='udp'),
                       dict(server='127.0.0.1:53'), dict(route='default'), dict(confirm=True)):
            self.assertEqual(update(8, dict(home, **change), status=2)['error'], 'invalid_dns_reference')

        def refuse(reason, *args):
            self.assertEqual(self.cli(*run, *args, status=2)['reason'], reason)

        refuse('confirmation_required', *profiles, '--confirm-owner')
        refuse('profile_confirmation_required', *profiles, '--confirm-region')
        refuse('dns_profile_unapproved', *profiles[:5], *approved)
        refuse('invalid_local_profile', *profiles, *profiles, *approved)
        refuse('lab_binding_mismatch', *profiles[:-1], '0' * 64, *approved)
        refuse('dns_transport_mismatch', '--local-profile', 'home', *profiles[2:5], *approved)
        self.assertEqual([len(s.received) for s in winners], [0, 0])
        self.assertEqual(self.cli(*run, *profiles, *approved)['transport'], 'doh')
        update(8, dict(profile='office', transport='dot'))
        refuse('revision_changed', *profiles, *approved)
        run[-1] = '8'
        self.assertEqual(self.cli(*run, *profiles, *approved)['transport'], 'dot')
        source.write_bytes(source.read_bytes() + b'\n')
        refuse('invalid_lab_profile', *profiles, *approved)
        update(9, None)
        run[-1] = '9'
        refuse('dns_reference_unavailable', *profiles, *approved)
        self.assertEqual([len(s.received) for s in winners], [1, 1])
