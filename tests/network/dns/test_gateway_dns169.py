"""Private CLI listener and disposable loopback TLS servers. No external traffic."""
import asyncio
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.dns import gateway as dns_gateway, lab
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.proxies.own import test_broker_serve168 as broker
from tests.network.dns import test_dns_lab_encrypted as tls
from tests.proxies.own.test_ca_integration import service_cert
from tests.network.corporate.test_corporate_ca import issue, pem
from tests.network.dns.test_dns_lab import case, cases


NAME = 'private.invalid'
# Synthetic answers are validated normally. Redirect the final numeric
# connection to our local fixture before it reaches any socket.
PUBLIC = '93.184.216.34'


@contextmanager
def _workspace():
    # Earlier Windows Pythons can ignore mkdir(0700). Give the synthetic
    # fixture a real protected inheritable DACL from the start.
    with tempfile.TemporaryDirectory() as root:
        path = Path(root).resolve()
        if os.name == 'nt':
            from proxy_workbench.base.storage.private_windows import _Windows
            path /= 'DNS stand'
            _Windows(path)._mkdir(path)
        yield path


@unittest.skipUnless(file_vault.supported(), 'file vault support required')
class GatewayDNS(unittest.TestCase):
    free_port = staticmethod(broker.Serve.free_port)
    command = broker.Serve.command
    serve = tls.EncryptedComparisonTests.serve

    def setUp(self):
        with patch.object(broker, 'tempfile', TemporaryDirectory=_workspace):
            broker.Serve.setUp(self)  # includes the offline socket guard
        self.directory = self.data
        self.ca = issue('Synthetic CA')
        self.ca_file = self.data / 'lab.pem'
        self.ca_file.write_bytes(pem(self.ca))
        self.trusted = issue('Synthetic server', self.ca, is_ca=False)
        self.zone = self.answers(A=[PUBLIC])
        self.entry = personal.parse_entry(
            f'http://test:local-test-secret@{NAME}:{self.upstream.getsockname()[1]}')
        self.source = self.data / 'device.yaml'
        self.questions = self.data / 'cases.json'
        self.questions.write_text(json.dumps(cases(case(NAME, addresses=[PUBLIC]))))
        for module, attribute in ((personal_check, 'resolve_address'), (lab, '_exchange_udp'), (lab, '_exchange_tcp')):
            blocked = self.enterContext(patch.object(module, attribute, side_effect=AssertionError))
            self.addCleanup(blocked.assert_not_called)

    @staticmethod
    def answers(**records):
        return lab.LoopbackZone({NAME: records}, zones=(NAME,))

    def select_dns(self, transport='dot', *, entry=None, credentials=False, pair=False):
        node = vpn_exits.Exit(entry or self.entry, vpn_exits.Source.OWNER_APPROVED)
        self.source.write_bytes(vpn_devices.render_clash(
            [node], include_credentials=credentials, confirm=credentials).to_bytes())
        self.source.chmod(0o600)
        self.saved = self.data / (transport + '.json')
        self.server = self.serve(doh=transport == 'doh')
        other = self.serve(doh=transport == 'doh', zone=self.answers(A=[]))
        approved = ['--confirm-credentials'] if credentials else []
        mode = '--save-client-pair' if pair else '--save-lab-profile'
        if pair:
            approved.extend(['--confirm-mihomo-ca-sha256',hashlib.sha256(self.ca_file.read_bytes()).hexdigest()])
        with redirect_stdout(StringIO()) as output:
            code = __main__.main(['dns-lab', 'servers', '--server', other.address, '--server', self.server.address,
                                  '--transport', transport, '--ca-file', str(self.ca_file), '--rounds', '2',
                                  '--cases', str(self.questions), '--confirm-owner', mode,
                                  str(self.source), str(self.saved), *approved])
        self.assertEqual(code, 1, output.getvalue())  # Server 1 deliberately failed both cases.
        self.assertEqual(json.loads(output.getvalue())['profile']['server'], 'server_2')
        self.server.received.clear()
        self.server.http.clear()
        other.received.clear()
        self.addCleanup(self.assertEqual, other.received, [])
        if pair:
            self.assertEqual(json.loads(output.getvalue())['profile']['target'], 'mihomo_and_gateway')
            self.assertEqual({p.name for p in self.saved.iterdir()}, {'gateway.json', 'mihomo.json'})
            approved = []
            self.saved = self.saved/'gateway.json'
        self.profile = [str(self.source), str(self.saved)]
        self.options = ['--dns-profile', *self.profile, '--ca-file', str(self.ca_file), '--confirm-dns', *approved]

    def request(self, *, success):
        dialled, responses = [], []
        original = asyncio.open_connection
        upstream = self.upstream

        async def local_socket(host, port, **kwargs):
            dialled.append((host, port))
            return await original(lab.HOST, upstream.getsockname()[1], **kwargs)

        class Output(StringIO):
            def flush(self):
                if responses or 'http://127.0.0.1' not in self.getvalue():
                    return
                port = int(json.loads(self.getvalue())['address'].split(':')[-1])
                with socket.create_connection((lab.HOST, port), timeout=5) as client:
                    client.sendall(b'GET http://service.invalid/marker HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
                    if success:
                        with upstream.accept()[0] as peer:
                            peer.settimeout(3)
                            with peer.makefile('rb') as lines:
                                while (line := lines.readline()) and line != b'\r\n':
                                    pass
                            peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK')
                    with client.makefile('rb') as reader:
                        responses.append(reader.read())

        with (patch.object(asyncio, 'open_connection', local_socket),
              patch.object(sys, 'stdin', StringIO(broker.PASSWORD + '\n')),
              redirect_stdout(Output()) as output, redirect_stderr(StringIO()) as errors):
            code = __main__.main([*self.args, *self.select, *self.options, '--seconds', '1', '--json'])
        self.assertEqual((code, errors.getvalue()), (0, ''))
        self.assertEqual(set(json.loads(output.getvalue())), {'address', 'seconds'})
        self.assertEqual(dialled, [(PUBLIC, upstream.getsockname()[1])] if success else [])
        self.assertTrue(responses[0].startswith(b'HTTP/1.1 200' if success else b'HTTP/1.1 502'))
        if success:
            self.assertTrue(responses[0].endswith(b'\r\n\r\nOK'))

    def test_one_decision_supplies_both_clients(self):
        for kind in ('dot', 'doh'):
            with self.subTest(kind=kind):
                self.select_dns(kind, pair=True)
                guide = json.loads((self.saved.parent / 'mihomo.json').read_bytes())
                choice = json.loads(self.saved.read_bytes())
                self.assertEqual(choice['server'], self.server.address)
                endpoint = ('tls://' + self.server.address if kind == 'dot'
                            else 'https://' + self.server.address + '/dns-query')
                self.assertEqual(guide['dns']['nameserver'], [endpoint])
                self.request(success=True)
                self.assertEqual(len(self.server.received), 2)

    def test_no_options_preserve_normal_resolution(self):
        self.options = []
        with patch.object(personal_check, 'resolve_address', return_value=PUBLIC) as resolver:
            self.request(success=True)
            resolver.assert_awaited_once_with(self.entry.endpoint, dual=True)

    def test_existing_lab_reuse_and_gateway_numeric_denylist(self):
        self.select_dns()
        with redirect_stdout(StringIO()) as output:
            code = __main__.main(['dns-lab', 'run-profile', '--profile', *self.profile, '--confirm-owner',
                                  '--ca-file', str(self.ca_file), '--cases', str(self.questions)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())['verdict'], 'pass')
        self.assertEqual(len(self.server.received), 1)
        self.questions.write_text(json.dumps(cases(case('unapproved.example'))))
        with redirect_stdout(StringIO()):
            code = __main__.main(['dns-lab', 'run-profile', '--profile', *self.profile, '--confirm-owner',
                                  '--ca-file', str(self.ca_file), '--cases', str(self.questions)])
        self.assertEqual(code, 2)
        self.assertEqual(len(self.server.received), 1)
        (self.data / 'denylist.txt').write_text(PUBLIC + '\n')
        self.request(success=False)
        self.assertEqual(len(self.server.received), 3)

    def test_cli_selected_server_only_and_numeric_pin(self):
        for kind in ('dot', 'doh'):
            with self.subTest(kind=kind):
                self.select_dns(kind)
                self.request(success=True)
                self.assertEqual([(m.flags, m.question) for m in self.server.received],
                                 [(0, (NAME, 1, 1)), (0, (NAME, 28, 1))])
                self.assertEqual([line for line, _ in self.server.http],
                                 [b'POST /dns-query HTTP/1.1\r\n'] * (2 if kind == 'doh' else 0))

    def test_no_fallback_after_cert_change_or_private_second_family(self):
        self.select_dns('doh')
        original = self.server.context
        self.server.context = self.serve(leaf=service_cert(self.ca)).context
        self.request(success=False)
        self.assertEqual(self.server.received, [])
        self.server.context = original
        self.server.zone = self.answers(A=[PUBLIC], AAAA=['::ffff:127.0.0.1'])
        self.request(success=False)
        self.assertEqual(len(self.server.received), 2)

    def test_selection_consent_binding_and_mismatched_upstream(self):
        self.select_dns()
        self.command(*self.select, *self.options[:-1], error='dns_confirmation_required')
        self.command(*self.select, *self.options[:-3], error='invalid_arguments')
        self.command(*self.select, *self.options, *self.options, error='invalid_arguments')
        self.command('--list-accounts', *self.options, error='invalid_arguments')
        for path, addition in ((self.source, b'\n'), (self.ca_file, pem(issue('Other CA')))):
            original = path.read_bytes()
            path.write_bytes(original + addition)
            self.command(*self.select, *self.options, error='invalid_lab_profile')
            path.write_bytes(original)
        self.assertEqual(self.server.received, [])
        self.select_dns('doh', entry=personal.parse_entry('http://other.invalid:8181'))
        self.command(*self.select, *self.options, error='dns_upstream_mismatch')
        self.assertEqual(self.server.received, [])

    def test_credentials_and_fresh_resolution_for_each_connection(self):
        self.select_dns(credentials=True)
        self.command(*self.select, *self.options[:-1], error='credentials_confirmation_required')
        resolve = dns_gateway.bind(self.entry, self.profile, str(self.ca_file), confirm_credentials=True)
        other = personal.parse_entry('http://other.invalid:8181')
        with self.assertRaises(ValueError):
            asyncio.run(resolve(other.endpoint))
        self.assertEqual(self.server.received, [])
        self.assertEqual(asyncio.run(resolve(self.entry.endpoint)), PUBLIC)
        for zone in (self.answers(A=[]), self.answers(A=[PUBLIC, '10.0.0.1']),
                     lab.LoopbackZone({}, zones=(NAME,)),
                     *(lab.LoopbackZone({NAME: {'A': [PUBLIC]}}, zones=(NAME,), faults={NAME: {fault}})
                       for fault in ('wrong_id', 'wrong_question', 'tc_tcp', 'no_aa', 'servfail'))):
            self.server.zone = zone
            with self.assertRaisesRegex(ValueError, 'upstream_dns_failed'):
                asyncio.run(resolve(self.entry.endpoint))
        self.server.context = self.serve(leaf=issue('Untrusted', is_ca=False)).context
        before = len(self.server.received)
        with self.assertRaisesRegex(ValueError, 'upstream_dns_failed'):
            asyncio.run(resolve(self.entry.endpoint))
        self.assertEqual(len(self.server.received), before)

    def test_reject_ambiguous_or_local_upstream_and_local_destination_dns(self):
        for proxy in ('http://127.0.0.1:8080', 'http://127.1:8080', 'https://proxy.local:443',
                      'socks5://proxy.test:8080'):
            with self.subTest(proxy=proxy), self.assertRaisesRegex(lab.LabInputError, 'unsupported_dns_upstream'):
                dns_gateway.bind(personal.parse_entry(proxy), (), None, confirm_credentials=False)
