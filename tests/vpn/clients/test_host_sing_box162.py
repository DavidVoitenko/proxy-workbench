"""Private temporary subscriptions through the CLI with synthetic identities and offline SSH/TLS."""
import asyncio
import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import shutil
import ssl
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import quote

from proxy_workbench import __main__
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from tests.vpn.ssh import test_host232 as manual, test_savedhost235 as saved
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX login')
class SingBoxHost(unittest.TestCase):
    setUp = saved.SavedHost.setUp
    save = saved.SavedHost.save
    cli = saved.SavedHost.cli
    approve = saved.SavedHost.approve
    process = saved.SavedHost.process

    def test_format_requires_its_own_approval_and_never_grants_service_checks(self):
        for profile in (['--saved', 'files'], self.manual):
            self.args = [*self.args[:2], *profile, *manual.extra(self.base)]
            self.assertEqual(self.cli()['subscription_format'], 'base64')
            original = self.approve()
            self.args.append('--sing-box')
            review = self.cli()
            self.assertEqual(review['subscription_format'], 'sing-box')
            self.assertFalse(review['system_routes'])
            self.assertEqual(review['service_requests'], 0)
            self.assertEqual(self.cli(*original, expected=2)['code'], 'review_changed')
            new = self.approve()
            for flag in new[2:]:
                self.assertEqual(self.cli(*(v for v in new if v != flag), expected=2)['code'],
                                 'confirmation_required')
            self.args.pop()
            self.assertEqual(self.cli(*new, expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()

    def exchange(self, *, mismatch=None, name='node.example.test'):
        proc = self.process()
        proc.stdout.read.return_value = b''
        output = io.StringIO()
        approval = self.approve()
        folder = self.base / 'profiles'

        async def open_tls(ip, port, *, server_hostname, ssl, limit):
            self.assertFalse(folder.exists())
            settings = json.loads(proc.stdin.write.call_args_list[0].args[0])
            self.assertEqual((ip, port, server_hostname), (self.spec['server'], 19443, name))
            self.assertTrue(ssl.check_hostname)
            self.assertEqual(ssl.verify_mode, verify)
            body = settings['body'].encode('ascii')
            media = 'text/plain' if mismatch == 'type' else 'application/json'
            header = (f'HTTP/1.1 200 OK\r\nCache-Control: no-store\r\nContent-Type: {media}\r\n'
                      f'Connection: close\r\nContent-Length: {len(body)}\r\n\r\n')
            if mismatch == 'body':
                body = body.replace(b'"port":443', b'"port":444')
            elif mismatch == 'revoked':
                self.bookmarks.forget('files')
            stream = asyncio.StreamReader()
            stream.feed_data(header.encode() + body)
            stream.feed_eof()
            return stream, writer

        verify = ssl.CERT_REQUIRED
        writer = Mock(drain=AsyncMock())
        with patch.object(asyncio, 'open_connection', open_tls), redirect_stdout(output):
            self.assertEqual(__main__.main([*self.args, *approval]), 2 if mismatch else 0)
        settings = json.loads(proc.stdin.write.call_args_list[0].args[0])
        self.assertIn('StrictHostKeyChecking=yes', self.spawn.call_args.args)
        writer.write.assert_called_once_with(
            f'GET {settings["path"]} HTTP/1.1\r\nHost: {name}:19443\r\nConnection: close\r\n\r\n'.encode())
        writer.close.assert_called_once()
        proc.stdin.close.assert_called_once()
        self.assertEqual(folder.exists(), mismatch is None)
        for key in ('body', 'path', 'tcp', 'quic'):
            self.assertNotIn(settings[key], output.getvalue())
            self.assertNotIn(settings[key], str(self.spawn.call_args))
        return settings, list(map(json.loads, output.getvalue().splitlines()))

    def test_content_and_bookmark_checked_before_publish(self):
        self.args.append('--sing-box')
        for change in ('type', 'body', 'revoked'):
            with self.subTest(change=change), redirect_stderr(io.StringIO()) as err:
                _, events = self.exchange(mismatch=change)
                self.assertEqual(events, [])
                expected = 'review_changed' if change == 'revoked' else 'subscription_failed'
                self.assertEqual(json.loads(err.getvalue()), {'code': expected})

    def test_saved_session_uses_same_two_credentials_and_only_approved_destination(self):
        self.args.append('--sing-box')
        settings, (ready, closed) = self.exchange()
        self.assertEqual((ready['state'], ready['subscription_format'], ready['nodes']), ('serving', 'sing-box', 2))
        self.assertEqual(ready['subscription_sha256'], hashlib.sha256(settings['body'].encode()).hexdigest())
        self.assertTrue(closed['cleanup_confirmed'])
        folder = self.base / 'profiles'
        self.assertEqual({p.name for p in folder.iterdir()}, {'nodes.conf', 'subscription.conf', 'invite.html'})
        self.assertTrue(all(not p.stat().st_mode & 0o077 for p in folder.iterdir()))
        nodes = vpn_nodes.parse((folder / 'nodes.conf').read_bytes())
        selector, quic, tcp = json.loads(settings['body'])['outbounds']
        self.assertEqual(vpn_nodes.parse(json.dumps(dict(outbounds=[quic, tcp])).encode()), nodes)
        self.assertEqual([entry.credential for entry in nodes], [settings['quic'], settings['tcp']])
        for item in (quic, tcp):
            self.assertEqual((item['network'], item['server'], item['server_port']),
                             ('tcp', self.spec['server'], 18443))
        self.assertEqual(quic['tls'], dict(enabled=True, server_name='node.example.test', insecure=False, alpn=['h3']))
        self.assertEqual(tcp['method'], '2022-blake3-aes-256-gcm')
        self.assertEqual(selector, dict(type='selector', tag='Personal', default=quic['tag'],
                                        outbounds=[quic['tag'], tcp['tag']]))
        self.assertEqual(json.loads(settings['body']), dict(log=dict(disabled=True), outbounds=[selector, quic, tcp],
                         route=dict(rules=[dict(domain=['service.example.test'], port=443, network='tcp',
                                                action='route', outbound='Personal'), dict(action='reject')])))
        self.args = [*self.args[:4], '--data', str(self.base), '--check-closure', ready['receipt']]
        self.assertEqual(self.cli('--sing-box', expected=2)['code'], 'invalid_arguments')
        self.assertTrue(self.cli()['read_only'])

    @unittest.skipUnless(shutil.which('node'), 'QR decoder requires Node')
    def test_qr_imports_exact_https_subscription_without_inline_credentials(self):
        long_name = 'x' * 63 + '.example.test'
        self.args += ['--sing-box', '--tls-name', long_name]
        self.assertEqual(self.cli('--tls-name', 'x.' + long_name, expected=2)['code'], 'qr_too_long')
        self.spawn.assert_not_called()
        settings, _ = self.exchange(name=long_name)
        folder = self.base / 'profiles'
        page = folder / 'invite.html'
        parsed = Page(page)
        url = (folder / 'subscription.conf').read_text().strip()
        self.assertEqual(url, f'https://{long_name}:19443{settings["path"]}')
        expected = 'sing-box://import-remote-profile?url=' + quote(url, safe='') + '#Proxy%20Workbench'
        self.assertEqual(parsed.links, [expected])
        self.assertEqual(len(expected), 210)
        for value in (settings['quic'], settings['tcp']):
            self.assertNotIn(value.encode(), page.read_bytes())
        self.assertIn(base64.b64encode(hashlib.sha256(parsed.script.encode()).digest()).decode(), parsed.policy)
        script = 'const link = ' + json.dumps(parsed.links[0]) + ';' + """
        const result = {};
        const section = {querySelector: item => item === 'a' ? { getAttribute: () => link } : result};
        const document = {querySelectorAll: () => [section]};
        """ + parsed.script + "\nprocess.stdout.write(result.innerHTML);"
        self.assertEqual(web_support.decode_qr(web_support.node_ok(script)), expected)
