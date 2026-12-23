"""Private subscription continuation via the public CLI and a loopback HTTPS publisher."""
import asyncio
import base64
import hashlib
import os
import signal
import socket
import ssl
import sys
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac_fetch as feed
from proxy_workbench.base import local_network
from tests.vpn.clients import test_nodes201 as nodes, test_resumeprofile213 as resume
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _EchoHandler, _leaf_cert


_HOST = 'profiles.invalid'
_PATH = '/private/hidden-source-214'
_BODY = base64.b64encode(nodes._LIST)
_PIN = hashlib.sha256(_BODY).hexdigest()


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class PrivateSubscription(unittest.TestCase):
    def setUp(self):
        resume.Resume.setUp(self)
        self.conf.write_text('https://' + _HOST + _PATH + '\n')
        self.options = ['--subscription-host', _HOST, '--fetch-sha256', _PIN]
        self.mode = ['--resumable']

    def cli(self, *args, expected=0):
        result = nodes.Commands.cli(self, *self.options, *self.mode, *args, expected=expected)
        for value in ('hidden-source-214', _BODY.decode(), _PIN):
            self.assertNotIn(value, str(result))
        return result

    def apply(self, plan, expected=0):
        return self.cli('--confirm-owner', '--confirm-credentials', '--confirm', plan['confirm'], expected=expected)

    def interrupt(self, plan=None):
        def stop(*args):
            signal.raise_signal(signal.SIGINT)
            return self.probe.return_value
        self.probe.side_effect = stop
        result = self.apply(plan or self.apply(self.cli()), expected=2)
        self.probe.side_effect = None
        self.assertEqual(result['state'], 'interrupted')
        self.mode = ['--resume', result['resume']]
        return result

    def publisher(self):
        root = issue('Local subscription CA')
        leaf = _leaf_cert(root, _HOST)
        cert, key = self.home/'cert.pem', self.home/'key.pem'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        server = self.enterContext(local_network.LocalHTTPServer(('127.0.0.1', 0), _EchoHandler))
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.lock, server.requests, server.answers = threading.Lock(), [], [(200, _BODY)] * 4
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)

        # Only the synthetic DNS answer and TCP destination are substituted.
        # The HTTP Host, TLS SNI and certificate verification stay intact.
        transport = feed.httpx.AsyncHTTPTransport
        original = transport.handle_async_request
        lookup = asyncio.BaseEventLoop.getaddrinfo

        async def route(instance, request):
            self.assertEqual(request.url.host, nodes._SERVER)
            request.url = request.url.copy_with(host='127.0.0.1', port=server.server_port)
            return await original(instance, request)

        async def dns(loop, host, port, **kwargs):
            if host == _HOST + '.' and port == 443:
                return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (nodes._SERVER, port))]
            return await lookup(loop, host, port, **kwargs)

        self.enterContext(patch.object(feed, '_context', side_effect=lambda:
                                       ssl.create_default_context(cadata=pem(root).decode())))
        self.enterContext(patch.object(transport, 'handle_async_request', route))
        self.enterContext(patch.object(asyncio.BaseEventLoop, 'getaddrinfo', dns))
        return server

    def test_https_review_interrupt_and_resume(self):
        server = self.publisher()
        files = set(self.home.iterdir())
        first = self.cli()
        self.assertEqual(first['state'], 'subscription_preview')
        self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                         'confirmation_required')
        self.assertEqual(server.requests, [])
        plan = self.apply(first)
        self.assertEqual(self.apply(first, expected=2)['code'], 'confirmation_used')
        self.assertEqual([x['protocol'] for x in plan['rows']], ['vless', 'vmess', 'trojan'])
        self.assertEqual(len(server.requests), 1)
        self.start.assert_not_called()
        stop = self.interrupt(plan)
        preview = self.cli()
        self.assertEqual(len(server.requests), 2)
        tail = self.apply(preview)
        self.assertEqual(tail['completed'], stop['rows'])
        self.assertEqual(tail['expires_at'], first['expires_at'])
        self.assertEqual([x['row'] for x in tail['rows']], [2, 3])
        self.assertEqual(self.apply(preview, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.cli('--confirm-credentials', '--confirm', tail['confirm'], expected=2)['code'],
                         'confirmation_required')
        result = self.apply(tail)
        self.assertEqual(result['rows'][:1], stop['rows'])
        self.assertEqual(self.probe.call_count, 3)
        self.assertEqual(self.apply(tail, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertEqual([(path, headers['Host']) for path, headers in server.requests], [(_PATH, _HOST)] * 4)
        markers = list(self.home.glob('.pwb-node-used-*'))
        self.assertEqual(set(self.home.iterdir()) - files, set(markers))
        self.assertEqual([m.read_bytes() for m in markers], [b''] * 4)

    def test_changed_scope_fails_before_download(self):
        with patch.object(feed, 'download', return_value=_BODY) as download:
            stop = self.interrupt()
            plan = self.cli()
            with patch.object(time, 'time', return_value=stop['expires_at']):
                self.assertEqual(self.apply(plan, expected=2)['code'], 'review_expired')
            self.routes.return_value = ('192.0.2.45',)
            self.cli(expected=2)
            self.routes.return_value = ('192.0.2.44',)
            self.options[-1] = 'f' * 64
            self.cli(expected=2)
            self.options[-1] = _PIN
            self.args[-1] = 'other.invalid'
            self.cli(expected=2)
            self.args[-1] = 'owner.invalid'
            self.mode[-1] = stop['resume'].replace('.204-8.', '.t.')
            self.cli(expected=2)
            self.mode[-1] = stop['resume']
            self.conf.write_text('https://' + _HOST + '/different')
            self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
            (self.home/'denylist.txt').write_text(_HOST + '\n')
            self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
            self.assertEqual(download.call_count, 2)

    def test_changed_body_at_execution_and_replay(self):
        with patch.object(feed, 'download', return_value=_BODY) as download:
            self.interrupt()
            plan = self.apply(self.cli())
            download.return_value = _BODY + b'\n'
            self.assertEqual(self.apply(plan, expected=2)['code'], 'subscription_changed')
            self.assertEqual(self.apply(plan, expected=2)['code'], 'confirmation_used')
            self.assertEqual(download.call_count, 4)
            self.assertEqual(self.probe.call_count, 1)

    def test_mode_conflicts_policy_and_inflight_changes(self):
        with patch.object(feed, 'download', return_value=_BODY) as download:
            for opts in (['--serve', '1'], ['--tun', '1'], ['--output', str(self.home/'out')],
                         ['--password-stdin'], ['--confirm-route'], ['--port', '2048']):
                self.cli(*opts, expected=2)
            self.mode = []
            self.cli(expected=2)
            self.mode = ['--resumable']
            self.options[1] = 'other.invalid'
            self.cli(expected=2)
            self.options[1] = _HOST
            download.assert_not_called()
            deny = self.home/'denylist.txt'
            deny.write_text(nodes._SERVER + '\n')
            self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'local_policy')
            deny.write_text('')

            def changed(*args):
                self.routes.return_value = ('192.0.2.45',)
                return _BODY

            plan = self.apply(self.cli())
            download.side_effect = changed
            self.assertEqual(self.apply(plan, expected=2)['code'], 'network_changed')
            self.start.assert_not_called()

    def test_an_invalid_pinned_list_or_failed_get_cannot_approve_nodes(self):
        invalid = nodes._LIST + b'\n' + nodes._TROJAN.encode()
        self.options[-1] = hashlib.sha256(invalid).hexdigest()
        with patch.object(feed, 'download', return_value=invalid) as download:
            plan = self.cli()
            self.assertEqual(self.apply(plan, expected=2)['code'], 'invalid_node_list')
            self.assertEqual(self.apply(plan, expected=2)['code'], 'confirmation_used')
            download.side_effect = feed.DownloadError(_PATH)
            self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'subscription_failed')
            self.assertEqual(download.call_count, 2)
            self.start.assert_not_called()

    def test_refusal_prevents_other_approved_tail(self):
        with patch.object(feed, 'download', return_value=_BODY) as download:
            self.interrupt()
            plan, competing = self.apply(self.cli()), self.apply(self.cli())
            self.probe.return_value = dict(result='target_refused', http_status=429)
            result = self.apply(plan, expected=1)
            self.assertEqual(result['skipped'], 1)
            self.assertNotIn('resume', result)
            self.assertEqual(self.apply(competing, expected=2)['code'], 'confirmation_used')
            self.assertEqual(download.call_count, 5)
            self.assertEqual(self.probe.call_count, 2)
