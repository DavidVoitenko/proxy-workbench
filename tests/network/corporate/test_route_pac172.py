"""Portable, opt-in DIRECT routes for explicitly listed LAN devices."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac as corporate_pac
from tests.support.offline_guard import offline_network


class LocalDirect(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        for call in ('socket.getaddrinfo', 'socket.create_connection', 'http.client.HTTPConnection'):
            self.enterContext(patch(call, side_effect=AssertionError('unexpected network or DNS lookup')))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.folder / 'devices.json'
        self.out = self.folder / 'client.pac'

    def tearDown(self):
        self.assertEqual(self.guard, [])

    def cli(self, *args, error=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(['route-policy', *map(str, args)])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        self.assertEqual((out if error else err).getvalue(), '')
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
        else:
            return json.loads(out.getvalue())

    def test_create_copy_review_export_and_check_pac(self):
        create = ['local-direct', '--host', '192.168.1.20', '--host', 'Printer.LOCAL.',
                  '--host', 'nas.home.arpa', '--host', 'box.lan', '--out', self.source]
        report = self.cli(*create)
        self.assertEqual(report, dict(saved=True, rule_count=4,
                                      policy_sha256=hashlib.sha256(self.source.read_bytes()).hexdigest()))
        self.cli(*create, error='output_exists')
        if os.name == 'posix':
            self.assertEqual(self.source.stat().st_mode & 0o777, 0o600)
        devices = ['192.168.1.20', 'printer.local', 'nas.home.arpa', 'box.lan']
        self.assertEqual(json.loads(self.source.read_bytes()), dict(
            schema=1, rules=[dict(match=host, action='local-direct') for host in devices]))
        moved = self.folder / 'copy.json'
        moved.write_bytes(self.source.read_bytes())
        args = ['to-pac', moved]
        for host in devices:
            args.extend(['--approved-local', host])
        review = self.cli(*args, '--target', 'https://PRINTER.local.:8443/a')
        self.assertEqual(review['decision'], dict(action='direct', reason='approved_local', rule=2))
        save = ['--out', self.out, '--confirm', review['confirm']]
        self.cli(*args, '--target', 'printer.local', *save)
        program, digest = corporate_pac._load_program(self.out, review['pac_sha256'], require_pin=True)
        for marker in ('dnsResolve', 'isInNet', 'shExpMatch', 'isPlainHostName', '; DIRECT'):
            self.assertNotIn(marker, self.out.read_text(encoding='ascii'))
        other = ['192.168.1.21', 'other.local', 'a.box.lan', 'printer.local.test', '127.0.0.1',
                 '169.254.169.254', 'metadata.google.internal', 'localhost', 'fe80::1', 'mail.google.com']
        for host in [*devices, 'printer.local.', *other]:
            with self.subTest(host=host):
                result = self.cli(*args, '--target', host)['decision']
                direct = host not in other
                self.assertEqual(result['action'], 'direct' if direct else 'block')
                self.assertEqual(corporate_pac._evaluate(program, '', host, digest)[0],
                                 'DIRECT' if direct else 'PROXY 127.0.0.1:9')

    def test_first_match_separate_approvals_and_exact_pin(self):
        rows = [dict(match='10.1.2.3', action='block'), dict(match='10.1.2.3', action='local-direct'),
                dict(match='172.31.0.2', action='local-direct'), dict(match='172.31.0.2', action='block'),
                dict(match='own.example', action='direct')]
        self.source.write_text(json.dumps(dict(schema=1, rules=rows)), encoding='utf-8')
        base = ['to-pac', self.source, '--target', '10.1.2.3']
        local = ['--approved-local', '10.1.2.3', '--approved-local', '172.31.0.2']
        self.cli(*base, *local, error='direct_approval_required')
        base.extend(['--approved-direct', 'own.example'])
        for bad in ([], local[2:], local[:2] * 2, local + ['--approved-local', 'extra.local']):
            self.cli(*base, *bad, error='local_approval_required')
        review = self.cli(*base, *local)
        self.assertEqual(review['decision'], dict(action='block', rule=1, reason='matched'))
        base[3] = '172.31.0.2'
        self.assertEqual(self.cli(*base, *local)['decision'], dict(action='direct', rule=3, reason='approved_local'))
        save = ['--confirm', review['confirm'], '--out', self.out]
        self.cli(*base, *save, error='local_approval_required')
        self.source.write_bytes(self.source.read_bytes() + b' ')
        self.cli(*base, *local, *save, error='confirmation_mismatch')
        self.assertFalse(self.out.exists())

    def test_reject_unsafe_creation_and_import(self):
        for host in ('10.0.0.0/8', '10.1.2.3/32', '*.home.arpa', '*.local', 'localhost', 'printer',
                     'metadata.local', 'instance-data.lan', 'imds.home.arpa', 'kubernetes.default.svc.cluster.local',
                     'metadata.google.internal', '127.0.0.1', '127.1', '0x7f000001', '169.254.169.254',
                     '100.100.100.200', '168.63.129.16', '224.0.0.1', '0.0.0.0', '192.168.1.255', '172.32.0.1',
                     '::1', '::ffff:10.1.1.2', 'fe80::1', 'fd00:ec2::254', 'mail.google.com', 'own.example',
                     'https://user:secret@nas.local', 'nas.local:80', 'nas.local"; return "DIRECT'):
            with self.subTest(host=host):
                self.cli('local-direct', '--host', host, '--out', self.source, error='invalid_client_policy')
                self.assertFalse(self.source.exists())
                self.out.write_text(json.dumps(dict(schema=1, rules=[dict(action='local-direct', match=host)])),
                                    encoding='utf-8')
                self.cli('to-pac', self.out, '--target', 'other.local', '--approved-local', host,
                         error='invalid_client_policy')
        self.cli('local-direct', '--host', 'box.local', '--host', 'BOX.LOCAL.', '--out', self.source,
                 error='invalid_client_policy')
        for rule in (dict(action='direct', match='box.local'), dict(action='direct', match='10.1.1.2'),
                     dict(action='group', group='a'*16, match='nas.local')):
            self.source.write_text(json.dumps(dict(schema=1, rules=[rule])), encoding='utf-8')
            self.cli('to-pac', self.source, '--target', 'box.local', error='invalid_client_policy')
