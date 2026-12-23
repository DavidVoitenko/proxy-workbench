"""Temporary personal server. No SSH connections, untrusted execution or live keys."""
from contextlib import redirect_stderr, redirect_stdout
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn.clients import node_port
from proxy_workbench.vpn.ssh import host, host_worker as worker
from proxy_workbench.vpn.ssh import port as ssh_port
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.ssh import test_ssh_port182 as local, test_ssh_port_windows as windows
from tests.support import web_support
from tests.integrations.telegram.test_telegram_profile139 import Page


def extra(base):
    return ['--tls-name', 'node.example.test', '--port', '18443', '--https-port', '19443',
            '--output', str(base / 'profiles'), '--core-archive', str(base / 'release.tar.gz'),
            '--data', str(base)]


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'ordinary POSIX owner')
class HostReview(unittest.TestCase):
    def setUp(self):
        native_platform = sys.platform
        local.SingleServer.setUp(self)
        # Use the real exclusive directory rename on this operating system.
        self.enterContext(patch.object(sys, 'platform', native_platform))
        self.args = ['ssh-port', 'host', *self.args[1:], *extra(self.base)]
        self.raw = b'not an executable'
        self.file = self.base / 'release.tar.gz'
        self.file.write_bytes(self.raw)
        self.enterContext(patch.object(worker, 'ARCHIVES',
                          {'arm64': (len(self.raw), hashlib.sha256(self.raw).hexdigest())}))
        self.spawn = self.enterContext(patch.object(host.asyncio, 'create_subprocess_exec',
                                                   side_effect=AssertionError('unexpected process')))

    def cli(self, *options, expected=0):
        output, err = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(err):
            self.assertEqual(__main__.main([*self.args, *options]), expected, err.getvalue())
        response = output.getvalue() if not expected else err.getvalue()
        for secret in (str(self.identity), str(self.host), 'OPENSSH PRIVATE KEY', 'ss://', 'hysteria2://'):
            self.assertNotIn(secret, response)
        return json.loads(response)

    def approve(self):
        review = self.cli()
        self.assertEqual((review['service_requests'], review['linux_arch']), (0, 'arm64'))
        return ['--confirm', review['confirm'], '--confirm-deploy', '--confirm-credentials', '--confirm-owner']

    def test_approval_requires_every_flag_and_is_not_a_forwarding_approval(self):
        values = self.approve()
        for option in values[2:]:
            self.assertEqual(self.cli(*[v for v in values if v != option], expected=2)['code'],
                             'confirmation_required')
        self.assertEqual(self.cli(*values, '--seconds', '120', expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli(*values, '--tls-name', 'next.example.test', expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli(*values, '--https-port', '13443', expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli(*values, '--output', str(self.base / 'other'), expected=2)['code'], 'review_changed')
        args = ssh_port._parser().parse_args(self.args[2:12] + ['--port','18443','--confirm',values[1]])
        with self.assertRaisesRegex(VpnError, 'review_changed'):
            ssh_port._plan(args)
        self.assertFalse((self.base / 'profiles').exists())

    def test_both_local_keys_and_archive_rechecked_before_transfer(self):
        values = self.approve()
        self.file.write_bytes(b'x' * len(self.raw))
        self.assertEqual(self.cli(*values, expected=2)['code'], 'archive_mismatch')
        self.file.write_bytes(self.raw)
        self.host.chmod(0o666)
        self.assertEqual(self.cli(*values, expected=2)['code'], 'unsafe_host_key')
        self.host.chmod(0o600)
        self.identity.chmod(0o644)
        self.assertEqual(self.cli(*values, expected=2)['code'], 'private_identity_required')

    def test_unsafe_host_destination_and_overwrite_refuse_offline(self):
        for flag, value in (('--port','22'), ('--https-port','18443'), ('--server','127.0.0.1'),
                            ('--allow','site.example.test=10.0.0.1:443'), ('--allow','93.184.216.35:443'),
                            ('--allow','site.example.test=93.184.216.35:8080'),
                            ('--allow','site.example.test=93.184.216.34:443'), ('--user','root'),
                            ('--seconds','3601'), ('--tls-name','invalid.test/unsafe')):
            self.cli(flag, value, expected=2)
        self.assertEqual(self.cli('--output', str(self.file), expected=2)['code'], 'output_exists')
        self.assertEqual(self.file.read_bytes(), self.raw)

    def test_fixed_remote_command_and_fresh_credentials(self):
        args = host.parser().parse_args(self.args[2:])
        plan = ssh_port._plan(args)
        command = host._command(args, plan, self.base)
        self.assertEqual(shlex.split(command[-1]), ['exec','/usr/bin/python3','-I','-u','-c',worker.PROGRAM])
        self.assertNotIn('-N', command)
        self.assertIn('StrictHostKeyChecking=yes', command)
        self.assertNotIn(args.allow, command[-1])
        self.assertNotIn(args.tls_name, command[-1])
        first, raw = host._settings(args, plan, 'arm64')
        second, _ = host._settings(args, plan, 'arm64')
        for key in ('path','tcp','quic'):
            self.assertNotEqual(first[key], second[key])
            self.assertNotIn(first[key], str(command))
        self.assertEqual([r.kind for r in vpn_nodes.parse(raw)], ['hysteria2','ss'])
        self.assertEqual(vpn_nodes.parse(raw), vpn_nodes.parse(first['body'].encode()))

    @unittest.skipUnless(shutil.which('node'), 'Node required for QR decoder')
    def test_subscription_qr_and_untrusted_ports(self):
        args = host.parser().parse_args(self.args[2:])
        conf, raw = host._settings(args, ssh_port._plan(args), 'arm64')
        files = host._files(conf, raw)
        url = files['subscription.conf'].decode().strip()
        self.assertEqual(node_port._resource(files['subscription.conf'], conf['authority']), conf['path'])
        for invalid in (url[:-1], url + '?data=1', url + '#part', url.replace('/profiles/', '/admin/')):
            with self.assertRaises(VpnError):
                node_port._resource(invalid.encode(), conf['authority'])
        for value in ('files.example.test:0', 'files.example.test:443', '127.0.0.1:9443',
                      'files.example.test:+9443', 'files.example.test:65536'):
            with self.assertRaises(ValueError):
                node_port._publisher(value)
        page = self.base / 'invite.html'
        page.write_bytes(files['invite.html'])
        parsed = Page(page)
        self.assertEqual(parsed.links, [url])
        self.assertIn(base64.b64encode(hashlib.sha256(parsed.script.encode()).digest()).decode(), parsed.policy)
        script = ('const link = ' + json.dumps(url) + ';' + """
        const result = {};
        const section = {querySelector: item => item === 'a' ? { getAttribute: () => link } : result};
        const document = {querySelectorAll: () => [section]};
        """ + parsed.script + "\nprocess.stdout.write(result.innerHTML);")
        self.assertEqual(web_support.decode_qr(web_support.node_ok(script)), url)

    def test_capture_and_close_only_after_tls_confirmation(self):
        async def one(settings, _):
            self.assertFalse((self.base / 'profiles').exists())
            self.assertTrue(settings['path'].startswith('/profiles/'))

        class Process:
            def __init__(instance):
                instance.returncode = None
                instance.stdout = AsyncMock()
                instance.stdout.readline.side_effect = [b'ready\n', b'closed\n']
                instance.stdin = io.BytesIO()
                instance.stdin.drain = AsyncMock()

            async def wait(instance):
                instance.returncode = 0
                return 0

        process = Process()
        self.spawn.side_effect = None
        self.spawn.return_value = process
        with patch.object(host, '_check_subscription', one):
            out = io.StringIO()
            args = self.approve()
            with redirect_stdout(out):
                self.assertEqual(__main__.main([*self.args, *args]), 0)
        events = list(map(json.loads, out.getvalue().splitlines()))
        self.assertEqual([event['state'] for event in events], ['serving','closed'])
        root = self.base / 'profiles'
        self.assertEqual(set(p.name for p in root.iterdir()), {'nodes.conf','subscription.conf','invite.html'})
        self.assertTrue(all(not p.stat().st_mode & 0o077 for p in root.iterdir()))
        for value in vpn_nodes.parse((root / 'nodes.conf').read_bytes()):
            self.assertNotIn(value.credential, out.getvalue())
        self.assertTrue(process.stdin.closed)


class WindowsCommand(unittest.TestCase):
    setUp = windows.WindowsPort.setUp
    read = windows.WindowsPort.read

    def test_only_the_system_openssh_and_pinned_host_file(self):
        with tempfile.TemporaryDirectory() as home:
            args = host.parser().parse_args(self.args[1:-1] + extra(Path(home)))
            command = host._command(args, dict(windows=self.session), Path(home))
        self.job.assert_called_once()
        self.assertEqual(command[0], str(self.session.exe))
        self.assertEqual(command[-2], '93.184.216.34')
        self.assertIn('StrictHostKeyChecking=yes', command)
        self.assertIn('IdentityAgent=none', command)
        self.assertNotIn('-N', command)
        self.assertNotIn('-W', command)
        self.assertNotIn('Key folder', command[-1])
        self.start.assert_not_called()
