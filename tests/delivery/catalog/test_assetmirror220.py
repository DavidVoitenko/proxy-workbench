"""Signed data from pinned jsDelivr trees through the CLI, with synthetic TLS peers."""
import io
import json
import os
import ssl
import sys
import unittest
from unittest.mock import Mock, call, patch

from proxy_workbench.delivery.catalog import mirrors
from tests.delivery.catalog import test_mirror217 as dns, test_mirrors209 as sets
from tests.delivery.catalog import test_resumeproxy213 as desktop
from tests.vpn import test_signedmirror212 as core
from tests.delivery.catalog.test_asset_catalog149 import Response


_COMMIT = 'a3' * 20
_TREE = 'jsdelivr:Team-A/Workbench.data@' + _COMMIT
_HOST = 'cdn.jsdelivr.net'
_PREFIX = '/gh/Team-A/Workbench.data@' + _COMMIT
_ASSETS = '/proxy-workbench/assets/v7/'
_IP = '93.184.216.34'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class TreeMirror(unittest.TestCase):
    def setUp(self):
        self.fx = sets.SetUpdate()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.fx.publish(7)
        self.app = self.fx.app
        self.addCleanup(self.app.http.assert_not_called)
        self.files = {p.name: p.read_bytes() for p in (self.app.home / 'v7').iterdir()}
        self.lookup = self.enterContext(patch('socket.getaddrinfo', return_value=[dns._row(_IP)]))
        self.connect = self.enterContext(patch('socket.socket.connect'))
        self.tls = self.enterContext(patch.object(ssl.SSLContext, 'wrap_socket',
                                                  side_effect=AssertionError('unexpected TLS')))

    def fetch(self, *choices, digest=None):
        return self.app.asset('fetch', 7, '--cache', self.app.cache, '--confirm-sha256',
                              digest or self.app.pins[7], *(x for item in choices for x in ('--mirror', item)))

    def test_approved_trees_only_checked_before_io(self):
        for bad in ('jsdelivr:', _TREE.lower(), _TREE, _TREE[:-1], _TREE + 'a', _TREE + '/sub',
                    _TREE + '?token=PRIVATE', _TREE + '#fragment', _TREE + '\n',
                    _TREE.replace(_COMMIT, _COMMIT.upper()), _TREE.replace(_COMMIT, 'main'),
                    _TREE.replace(_COMMIT, 'v1.0.0'), _TREE.replace('Team-A', 'a' * 40),
                    _TREE.replace('Team-A', 'a--b'), _TREE.replace('Team-A', 'user@host'),
                    _TREE.replace('Workbench.data', '..'), _TREE.replace('Workbench.data', 'a%2fb'),
                    'https://cdn.jsdelivr.net/gh/owner/repo', 'https://' + _HOST + _PREFIX):
            with self.subTest(bad=bad):
                self.assertEqual(self.fetch(_TREE, bad)['code'], 'invalid_mirrors')
        self.assertEqual(self.fetch('s3:backup-bucket', _TREE, 'https://s3.amazonaws.com/backup-bucket')['code'],
                         'invalid_mirrors')
        self.lookup.assert_not_called()
        self.assertFalse(self.app.cache.exists())

    def test_primary_and_backup_switch_on_catalog_then_object_and_apply_offline(self):
        names = ['catalog.json', 'catalog.json', 'catalog.sig', 'check_bundle.json',
                 'dbip-country-lite.csv.gz', 'dbip-country-lite.csv.gz', 'source_bundle.json']
        hosts = ['storage.googleapis.com'] + [_HOST] * 4 + ['s3.amazonaws.com'] * 2
        prefixes = ['/first-bucket'] + [_PREFIX] * 4 + ['/backup-bucket'] * 2
        peers = []
        for index, name in enumerate(names):
            status, body = (503, b'') if index in (0, 4) else (200, self.files[name])
            reply = f'HTTP/1.1 {status} Test\r\nContent-Length: {len(body)}\r\n\r\n'.encode() + body
            peer = Mock()
            peer.makefile.return_value = io.BytesIO(reply)
            peers.append(peer)
        self.tls.side_effect = peers
        plan = self.fx.update(7, '--preview', '--resume', '--mirror', 'gcs:first-bucket',
                              '--mirror', _TREE, '--mirror', 's3:backup-bucket')
        self.assertEqual(plan['code'], 'set_planned')
        self.assertFalse(self.app.selection.exists())
        self.assertEqual(self.fx.update(7, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.assertEqual([c.args[0] for c in self.lookup.call_args_list], [h + '.' for h in hosts])
        self.assertEqual(self.connect.call_args_list, [call((_IP, 443))] * len(names))
        self.assertEqual([c.kwargs['server_hostname'] for c in self.tls.call_args_list], hosts)
        for peer, name, host, prefix in zip(peers, names, hosts, prefixes, strict=True):
            expected = (f'GET {prefix}{_ASSETS}{name} HTTP/1.1\r\nHost: {host}\r\n'
                        'Accept-Encoding: identity\r\nUser-Agent: ProxyWorkbench\r\n\r\n')
            peer.sendall.assert_called_once_with(expected.encode())

    def test_cdn_primary_fetch_and_verify_offline(self):
        def serve(host, path, deadline, offset):
            self.assertEqual(host, _HOST)
            self.assertTrue(path.startswith(_PREFIX + _ASSETS))
            return Response(self.files[path.split('/')[-1]])

        with patch.object(mirrors, '_https', side_effect=serve) as request:
            self.assertEqual(self.fetch(_TREE, 's3:backup-bucket')['code'], 'catalog_fetched')
            self.assertEqual(self.app.asset('verify', 7, '--directory', self.app.cache / 'v7',
                                            '--confirm-sha256', self.app.pins[7])['code'], 'catalog_verified')
            self.assertEqual(request.call_count, len(self.files))

    def test_unsafe_dns_or_certificate_stops_mixed_plan(self):
        for first, last in ((_TREE, 'gcs:first-bucket'), ('gcs:first-bucket', _TREE)):
            self.lookup.return_value = [dns._row(_IP), dns._row('::1')]
            self.assertEqual(self.fetch(first, last)['code'], 'download_refused')
            self.connect.assert_not_called()
        self.lookup.return_value = [dns._row(_IP)]
        self.tls.side_effect = ssl.SSLCertVerificationError
        self.assertEqual(self.fetch(_TREE, 's3:backup-bucket')['code'], 'download_refused')
        self.tls.assert_called_once()
        self.assertEqual(self.tls.call_args.kwargs['server_hostname'], _HOST)

    def test_redirect_signature_manifest_and_object_mismatch_are_terminal(self):
        raw, sig = self.files['catalog.json'], self.files['catalog.sig']
        for replies, digest, code in (
                ([Response(status=302, Location='https://other.example/')], None, 'download_refused'),
                ([Response(raw), Response(bytes(64))], None, 'invalid_catalog_signature'),
                ([Response(raw), Response(sig)], '0' * 64, 'catalog_mismatch'),
                ([Response(raw), Response(sig), Response(bytes(len(self.files['check_bundle.json'])))],
                 None, 'asset_mismatch')):
            with self.subTest(code=code), patch.object(mirrors, '_https', side_effect=replies) as request:
                self.assertEqual(self.fetch(_TREE, 's3:backup-bucket', digest=digest)['code'], code)
                self.assertEqual(request.call_count, len(replies))
                self.assertFalse((self.app.cache / 'v7').exists())


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class CoreTree(unittest.TestCase):
    def test_verified_core_range_resumes_from_pinned_backup(self):
        fx = core.SignedCore()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.publish()
        archive = fx.archive.read_bytes()

        def serve(host, path, deadline, offset):
            if '/mihomo/' not in path:
                return fx.reply(host, path, deadline)
            if host == 'storage.googleapis.com':
                return Response(archive[:13], **{'Content-Length': str(len(archive))})
            self.assertEqual((host, offset), (_HOST, 13))
            self.assertEqual(path, _PREFIX + '/mihomo/v1.0.0/mihomo-linux-amd64-v1.0.0.gz')
            return Response(archive[13:], 206, **{'Content-Range': f'bytes 13-{len(archive)-1}/{len(archive)}'})

        with patch.object(mirrors, '_https', side_effect=serve) as request:
            plan = fx.update('--preview', '--resume', '--mirror', 'gcs:first-bucket', '--mirror', _TREE)
            self.assertEqual(plan['code'], 'core_planned')
            self.assertEqual(request.call_count, 5)
            request.reset_mock()
            self.assertEqual(fx.update('--install-core', plan['install_sha256'])['code'], 'core_installed')
            request.assert_not_called()

    def test_desktop_approval_binds_the_commit(self):
        app = desktop.DesktopCore()
        self.addCleanup(app.doCleanups)
        app.setUp()
        app.plan['mirrors'] = [_TREE]
        app.source.write_text(json.dumps(app.plan))
        request = app.download()
        app.source.write_text(json.dumps(dict(app.plan, mirrors=[_TREE[:-1] + 'f'])))
        app.post(request, 'install_plan_mismatch')
        app.http.assert_not_called()
