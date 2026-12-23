"""One-shot trust in disposable workspaces, using synthetic CA material only."""
from contextlib import closing, redirect_stdout
import hashlib
import http.client
from http.server import HTTPServer
import io
import json
import os
from pathlib import Path
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as bundle
from proxy_workbench.network.corporate import ca
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import Handler, issue, pem, private_key


FILES = {'company-ca.pem', 'README.md', 'session.env', 'compose.example.yaml', 'Dockerfile.example'}
VARS = {'SSL_CERT_FILE', 'REQUESTS_CA_BUNDLE', 'PIP_CERT', 'NODE_EXTRA_CA_CERTS', 'GIT_SSL_CAINFO'}


class BundleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = issue('Synthetic $(private-marker)')
        self.input = self.home / 'source file.pem'
        self.input.write_bytes(pem(self.root).replace(b'\n', b'\r\n'))
        self.pin = hashlib.sha256(self.input.read_bytes()).hexdigest()
        self.dest = self.home / "Team 'A' $HOME $(private-marker)"

    def create(self):
        return ca.create_bundle(self.input, self.pin, self.dest)

    def cli(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith('PROXY_WORKBENCH_')}
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-ca',
                              '--pem', str(self.input), *args], env=env, capture_output=True, timeout=15)
        self.assertEqual(run.stderr, b'')
        self.assertNotIn(str(self.home).encode(), run.stdout)
        self.assertNotIn(b'BEGIN CERTIFICATE', run.stdout)
        return run.returncode, json.loads(run.stdout)

    def test_cli_requires_confirmation_and_preserves_original_modes(self):
        status, original = self.cli()
        self.assertEqual((status, original['code']), (0, 'preview'))
        status, confirmed = self.cli('--confirm-sha256', self.pin)
        self.assertEqual((status, confirmed), (0, dict(original, code='confirmed')))
        args = ['--bundle-dir', str(self.dest)]
        for pin, reason in ((None, 'pem_pin_required'), ('bad', 'pem_pin_required'), ('00'*32, 'pem_pin_mismatch')):
            options = [] if pin is None else ['--confirm-sha256', pin]
            self.assertEqual(self.cli(*args, *options), (1, dict(ok=False, code=reason)))
            self.assertEqual(list(self.home.iterdir()), [self.input])
        status, result = self.cli(*args, '--confirm-sha256', self.pin.upper())
        self.assertEqual((status, result), (0, dict(ok=True, code='bundle_created', sha256=self.pin, count=1,
                                                ca_sha256=hashlib.sha256(pem(self.root)).hexdigest(),
                                                files=sorted(FILES))))
        self.assertNotIn('private-marker', json.dumps(result))
        self.assertEqual(self.cli(*args, '--confirm-sha256', self.pin), (1, dict(ok=False, code='bundle_exists')))

    def test_only_canonical_public_bytes_and_relocatable_examples(self):
        before = os.environ.copy()
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected network')), \
                patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected tool')):
            self.create()
        self.assertEqual(os.environ, before)
        moved = self.home / 'relocated'
        self.dest.rename(moved)
        self.assertEqual({p.name for p in moved.iterdir()}, FILES)
        self.assertEqual((moved / 'company-ca.pem').read_bytes(), pem(self.root))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(moved.stat().st_mode), 0o700)
        for file in moved.iterdir():
            self.assertTrue(file.is_file() and not file.is_symlink())
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
            text = file.read_text(encoding='utf-8')
            for marker in ('private-marker', str(self.home), 'PRIVATE KEY', 'verify=False', 'SSL_NO_VERIFY',
                           'NODE_TLS_REJECT_UNAUTHORIZED', 'update-ca-certificates', 'trusted-host', 'sslVerify=false'):
                self.assertNotIn(marker, text)
        variables = dict(row.split('=', 1) for row in (moved / 'session.env').read_text().splitlines())
        self.assertEqual(variables, dict.fromkeys(VARS, './company-ca.pem'))
        for name in VARS:
            self.assertIn(name, (moved / 'README.md').read_text())
        docker = (moved / 'Dockerfile.example').read_text()
        self.assertIn('RUN --mount=type=secret,id=company_ca,required=true', docker)
        self.assertNotRegex(docker, '(?m)^(ADD|COPY|ENV) ')
        compose = (moved / 'compose.example.yaml').read_text()
        for setting in ('source: ./company-ca.pem', 'read_only: true', 'create_host_path: false',
                        'pull_policy: never', 'network_mode: none', 'SSL_CERT_FILE: /run/company-ca.pem'):
            self.assertIn(setting, compose)

    def test_source_replacement_after_validation_cannot_change_export(self):
        create_context = ca.tls.default_context

        def change_path():
            self.input.write_bytes(pem(issue('Unconfirmed replacement')))
            return create_context()

        with patch.object(ca.tls, 'default_context', side_effect=change_path):
            self.create()
        self.assertEqual((self.dest / 'company-ca.pem').read_bytes(), pem(self.root))

    def test_key_leaf_and_untrusted_paths_leave_no_output(self):
        for raw, error in ((pem(self.root) + private_key(self.root), 'certificates_only'),
                           (pem(issue('Service', self.root, is_ca=False)), 'ca_required')):
            self.input.write_bytes(raw)
            with self.assertRaisesRegex(ca.CorporateCAError, error):
                ca.create_bundle(self.input, hashlib.sha256(raw).hexdigest(), self.dest)
            self.assertFalse(self.dest.exists())
        for path in ('//host.invalid/share/bundle', r'\\host.invalid\share\bundle', '../relative', 'bad\nname'):
            with self.assertRaises(ValueError):
                bundle.local_path(path)

    def test_symlinked_parents_and_existing_destination_are_refused(self):
        real = self.home / 'real'
        real.mkdir()
        alias = self.home / 'alias'
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest('symlinks unavailable')
        linked = real / 'input.pem'
        linked.write_bytes(self.input.read_bytes())
        with self.assertRaisesRegex(ca.CorporateCAError, 'local_pem_required'):
            ca.create_bundle(alias / linked.name, self.pin, self.dest)
        with self.assertRaisesRegex(ca.CorporateCAError, 'local_bundle_required'):
            ca.create_bundle(self.input, self.pin, alias / 'bundle')
        self.assertFalse((real / 'bundle').exists())
        self.dest.symlink_to(self.home / 'not-created')
        with self.assertRaisesRegex(ca.CorporateCAError, 'bundle_exists'):
            self.create()
        self.assertTrue(self.dest.is_symlink())
        self.assertFalse((self.home / 'not-created').exists())

    def test_empty_directory_created_during_commit_survives_unchanged(self):
        publish = bundle._publish
        marker = []

        def collide(*args):
            self.dest.mkdir()
            marker.append(self.dest.stat())
            return publish(*args)

        with patch.object(bundle, '_publish', side_effect=collide), self.assertRaisesRegex(
                ca.CorporateCAError, 'bundle_exists'):
            self.create()
        self.assertTrue(os.path.samestat(marker[0], self.dest.stat()))
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertEqual(set(self.home.iterdir()), {self.input, self.dest})

    def test_write_failure_or_missing_exclusive_rename_never_publishes_partial_files(self):
        interrupted = patch.object(bundle.os, 'fsync', side_effect=[None, OSError('private-marker')])
        unavailable = patch.object(bundle, '_publish', side_effect=NotImplementedError)
        for failure, code in ((interrupted, 'bundle_write_failed'), (unavailable, 'bundle_unsupported')):
            with failure, redirect_stdout(io.StringIO()) as out:
                status = ca.main(['--pem', str(self.input), '--confirm-sha256', self.pin,
                                  '--bundle-dir', str(self.dest)])
                self.assertEqual((status, json.loads(out.getvalue())), (1, dict(ok=False, code=code)))
            self.assertEqual(list(self.home.iterdir()), [self.input])

    def test_truncated_staging_file_is_not_published(self):
        write = bundle._write

        def truncate(directory_fd, name, data, created):
            self.assertFalse(self.dest.exists())
            write(directory_fd, name, data[:-1], created)

        with patch.object(bundle, '_write', truncate), self.assertRaises(ca.CorporateCAError):
            self.create()
        self.assertEqual(list(self.home.iterdir()), [self.input])

    def test_real_https_only_trusts_the_ca_in_the_selected_context(self):
        self.create()
        leaf = issue('Loopback service', self.root, is_ca=False)
        cert = self.home / 'service.pem'
        key = self.home / 'service.key'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(cert, key)
        server = self.enterContext(HTTPServer(('127.0.0.1', 0), Handler))
        server.socket = server_context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)

        def fetch(context):
            with closing(http.client.HTTPSConnection('127.0.0.1', server.server_port, context=context,
                                                      timeout=3)) as client:
                client.request('GET', '/')
                return client.getresponse().read()

        ordinary = ssl.create_default_context()
        with self.assertRaises(ssl.SSLCertVerificationError):
            fetch(ordinary)
        with patch.dict(os.environ, SSL_CERT_FILE=str(self.dest / 'company-ca.pem')):
            self.assertEqual(fetch(ssl.create_default_context()), b'local-fixture')
        with self.assertRaises(ssl.SSLCertVerificationError):
            fetch(ssl.create_default_context())
