"""One real OpenSSH connection. Only the test can connect to this inetd-style sshd."""
import asyncio
from contextlib import ExitStack, redirect_stdout, suppress
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from proxy_workbench.unblock.servers import server
from proxy_workbench.vpn.ssh import port, port_check


SSHD = shutil.which('sshd') or shutil.which('/usr/sbin/sshd')
SSH_AVAILABLE = sys.platform in ('linux', 'darwin') and bool(SSHD) and os.access(port._SSH, os.X_OK)
LOCAL = '127.0.0.1'
SITE = 'files.example.test'


def _pair(path):
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()))
    path.chmod(0o600)
    return key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode('ascii')


def _stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(3)


@unittest.skipUnless(SSH_AVAILABLE, 'Local POSIX OpenSSH ssh and sshd not installed')
class LocalHttps(unittest.TestCase):
    def test_pinned_ssh_socks_and_verified_tls(self):
        asyncio.run(self.run_check())

    def test_wrong_pinned_host_key_is_refused(self):
        asyncio.run(self.run_wrong_host_key())

    async def run_wrong_host_key(self):
        base = '/private/tmp' if sys.platform == 'darwin' else '/tmp'
        with tempfile.TemporaryDirectory(dir=base) as tmp, ExitStack() as stack:
            folder = Path(tmp)
            with socket.socket() as reserve:
                reserve.bind((LOCAL, 0))
                service = reserve.getsockname()[1]
            wrong = _pair(folder / 'wrong_host')
            with self.assertRaises(AssertionError):
                await self.tunnel(stack, folder, service, pinned_key=wrong.split()[1])
            self.assertFalse((folder / 'channel').exists())

    async def run_check(self):
        base = '/private/tmp' if sys.platform == 'darwin' else '/tmp'
        with tempfile.TemporaryDirectory(dir=base) as tmp, ExitStack() as stack:
            folder = Path(tmp)
            cert, key = server._certificate(SITE, int(time.time()))
            pem = folder / 'tls.pem'
            pem.write_text(cert + key, encoding='ascii')
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(pem)
            trusted = ssl.create_default_context(cadata=cert)
            seen = []

            async def answer(reader, writer):
                try:
                    async with asyncio.timeout(5):
                        seen.append(await reader.readuntil(b'\r\n\r\n'))
                        writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
                        await writer.drain()
                finally:
                    writer.close()
                    with suppress(OSError, TimeoutError):
                        await asyncio.wait_for(writer.wait_closed(), 2)

            async with await asyncio.start_server(answer, LOCAL, 0, ssl=context, ssl_handshake_timeout=5) as target:
                service = target.sockets[0].getsockname()[1]
                channel, plan, client = await self.tunnel(stack, folder, service)
                # Trust only the temporary certificate, without changing the system store.
                with patch.object(port_check.proxytool, 'TLS', trusted):
                    for label, expected in ((SITE, 'passed'), ('wrong.example.test', 'tls')):
                        output = io.StringIO()
                        args = SimpleNamespace(port=0, seconds=20, check_https=True)
                        with redirect_stdout(output):
                            await port._listen(args, dict(plan, label=label), secrets.token_hex(16).encode(),
                                               client, channel, [], lambda: '"state": "https"' not in output.getvalue())
                        listening, checked = map(json.loads, output.getvalue().splitlines())
                        self.assertEqual(listening['host'], LOCAL)
                        self.assertTrue(port_check.valid(checked['check']))
                        self.assertEqual(checked['check']['result'], expected)
                self.assertEqual(len(seen), 1)
                self.assertIn(f'GET / HTTP/1.1\r\nHost: {SITE}:{service}\r\n'.encode(), seen[0])

    async def tunnel(self, stack, folder, service, *, pinned_key=None):
        import pwd

        identity = folder / 'client'
        public = _pair(identity)
        host = _pair(folder / 'host')
        allowed = folder / 'allowed'
        allowed.write_text(public + '\n', encoding='ascii')
        allowed.chmod(0o600)
        config = folder / 'config'
        # TemporaryDirectory lives under /tmp, which is sticky world-writable;
        # folder is 0700 and this inetd sshd handles only the test's own socket.
        config.write_text(
            f'HostKey {folder}/host\nAuthorizedKeysFile {folder}/allowed\n'
            'StrictModes no\n'
            'AuthenticationMethods publickey\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n'
            'AllowTcpForwarding local\nMaxSessions 0\nPermitTTY no\n'
            f'PermitOpen {LOCAL}:{service}\n', encoding='ascii')
        plan = dict(key=pinned_key or host.split()[1], address=LOCAL, service=service, stamps=())
        options = dict(stderr=subprocess.DEVNULL, env={'HOME': str(folder), 'LC_ALL': 'C'}, cwd=folder)
        with socket.socket() as listener:
            listener.bind((LOCAL, 0))
            listener.listen(1)
            listener.setblocking(False)
            args = SimpleNamespace(server=LOCAL, ssh_port=listener.getsockname()[1], identity=str(identity),
                                   user=pwd.getpwuid(os.getuid()).pw_name)
            client = subprocess.Popen(port._command(args, plan, folder), stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, **options)
            stack.callback(_stop, client)
            async with asyncio.timeout(10):
                peer, _ = await asyncio.get_running_loop().sock_accept(listener)
            with peer:
                peer.setblocking(True)
                daemon = subprocess.Popen([SSHD, '-i', '-e', '-f', config], stdin=peer, stdout=peer, **options)
                stack.callback(_stop, daemon)
        channel = folder / 'channel'
        async with asyncio.timeout(15):
            while not channel.exists():
                self.assertIsNone(client.poll(), 'OpenSSH client exited before forwarding')
                self.assertIsNone(daemon.poll(), 'sshd exited before forwarding')
                await asyncio.sleep(.02)
        return dict(path=str(channel), pid=client.pid), plan, client
