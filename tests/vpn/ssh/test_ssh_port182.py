"""Private temporary files and a local, non-forwarding SOCKS client only."""

import asyncio
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import port as ssh_port
from tests.support.offline_guard import offline_network


@unittest.skipUnless(os.name == 'posix', 'Unix socket ownership')
class SingleServer(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(ssh_port.sys, 'platform', 'linux'))
        if os.getuid() == 0:
            self.enterContext(patch.object(os, 'getuid', return_value=1000))
            self.enterContext(patch.object(os, 'geteuid', return_value=1000))
            self.enterContext(patch.object(Path, 'lstat', autospec=True, side_effect=self.user_info))
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.identity = self.base / 'test_ssh'
        self.host = self.base / 'host.pub'
        self.host.write_bytes(
            Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH)
        )
        self.identity.write_bytes(
            Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption())
        )
        self.identity.chmod(0o600)
        self.host.chmod(0o600)
        self.args = [
            'ssh-port',
            '--server',
            '93.184.216.34',
            '--user',
            'test',
            '--identity',
            str(self.identity),
            '--server-key',
            str(self.host),
            '--allow',
            'service.example.test=93.184.216.35:443',
        ]
        self.enterContext(patch.object(ssh_port.os, 'access', return_value=True))
        self.launch = self.enterContext(patch.object(ssh_port, '_start'))

    def user_info(self, path):
        from types import SimpleNamespace

        value = os.lstat(path)
        fields = {k: getattr(value, k) for k in dir(value) if k.startswith('st_')}
        return SimpleNamespace(**dict(fields, st_uid=1000))

    def call(self, args, code=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(__main__.main(args), code)
        for secret in (
            str(self.identity),
            str(self.host),
            'PRIVATE KEY',
            '93.184.216.',
            'service.example.test',
        ):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        body = err.getvalue() if code else out.getvalue()
        return json.loads(body) if body else {}

    def test_preview_approval_pinning_and_no_remote_command(self):
        review = self.call(self.args)
        self.assertEqual(review['state'], 'preview')
        self.assertTrue(review['host_fingerprint'].startswith('SHA256:'))
        token = review['confirm']
        self.call(self.args + ['--confirm', token], 2)
        approved = self.args + ['--confirm', token, '--confirm-owner']
        self.call(approved + ['--port', '8191'], 2)
        self.launch.assert_not_called()
        self.call(approved)
        self.launch.assert_called_once()
        options, plan = self.launch.call_args.args
        cmd = ssh_port._command(options, plan, self.base)
        self.assertEqual(cmd[-1], '93.184.216.34')
        self.assertIn('StrictHostKeyChecking=yes', cmd)
        self.assertIn('IdentityAgent=none', cmd)
        self.assertIn('-N', cmd)
        self.assertNotIn('-D', cmd)
        self.assertIn(str(self.base / 'channel') + ':93.184.216.35:443', cmd)
        self.assertIn(self.host.read_bytes(), (self.base / 'known_hosts').read_bytes())

    def test_changes_identity_expiry_and_unsafe_inputs_stop_startup(self):
        with patch.object(ssh_port.time, 'time', return_value=1800000000):
            token = self.call(self.args)['confirm']
        approve = self.args + ['--confirm-owner', '--confirm', token]
        with patch.object(ssh_port.time, 'time', return_value=1800000300):
            self.assertEqual(self.call(approve, 2)['code'], 'review_expired')
        with patch.object(ssh_port.time, 'time', return_value=1800000001):
            self.host.write_bytes(
                Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH)
            )
            self.assertEqual(self.call(approve, 2)['code'], 'review_changed')
        for flag, value in (
            ('--server', '127.0.0.1'),
            ('--server', 'localhost'),
            ('--user', 'root'),
            ('--allow', '169.254.169.254:80'),
            ('--allow', '10.0.0.1:8000'),
            ('--allow', '93.184.216.34:22'),
            ('--port', '80'),
            ('--seconds', '86401'),
        ):
            changed = self.args.copy()
            if flag in changed:
                changed[changed.index(flag) + 1] = value
            else:
                changed.extend([flag, value])
            self.call(changed, 2)
        self.identity.chmod(0o644)
        self.assertEqual(self.call(self.args, 2)['code'], 'private_identity_required')
        self.launch.assert_not_called()

    def test_only_approved_socks5_name_and_authenticated_user(self):
        class Writer:
            def __init__(self):
                self.buf = bytearray()

            def write(self, data):
                self.buf.extend(data)

            async def drain(self):
                pass

        password = b'local-test-password-123'
        name = b'service.example.test'
        plan = {'label': name.decode(), 'address': '93.184.216.35', 'service': 443}

        async def sample():
            for auth, host, port, ok in (
                (password, name, 443, True),
                (password, b'other.test', 443, False),
                (password, name, 80, False),
                (b'bad', name, 443, False),
            ):
                reader = asyncio.StreamReader()
                writer = Writer()
                reader.feed_data(
                    b'\x05\x01\x02\x01\x09workbench'
                    + bytes([len(auth)])
                    + auth
                    + b'\x05\x01\x00\x03'
                    + bytes([len(host)])
                    + host
                    + port.to_bytes(2, 'big')
                )
                reader.feed_eof()
                self.assertIs(await ssh_port._authenticate(reader, writer, password, plan), ok)
                self.assertNotIn(password, writer.buf)

        asyncio.run(sample())
