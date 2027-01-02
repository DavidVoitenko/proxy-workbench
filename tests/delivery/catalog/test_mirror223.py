"""Pinned Desktop trees via CLI and the Desktop API. All CDN replies are synthetic."""
import io
import json
import os
import ssl
import sys
import unittest
from unittest.mock import Mock, call, patch

from proxy_workbench.delivery.catalog import mirrors
from tests.delivery.catalog import test_mirror217 as dns
from tests.desktop.updates import test_readiness203 as controls
from tests.delivery import test_update_mirrors170 as fixtures


_COMMIT = 'ab12' * 10
_TREE = 'jsdelivr:Team-A/Workbench.releases@' + _COMMIT
_PREFIX = '/gh/Team-A/Workbench.releases@' + _COMMIT
_HOST = 'cdn.jsdelivr.net'
_IP = '93.184.216.34'
_BACKUP = 's3:test-backup'


def _peer(status, body=b'', *, length=None, span=None):
    headers = f'HTTP/1.1 {status} Test\r\nContent-Length: {len(body) if length is None else length}\r\n'
    if span:
        headers += f'Content-Range: {span}\r\n'
    peer = Mock()
    peer.makefile.return_value = io.BytesIO((headers + '\r\n').encode() + body)
    return peer


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopTreeCLI(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.UpdateMirrors()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.addCleanup(self.fx.transport.assert_not_called)
        self.lookup = self.enterContext(patch('socket.getaddrinfo', return_value=[dns._row(_IP)]))
        self.connect = self.enterContext(patch('socket.socket.connect'))
        self.tls = self.enterContext(patch.object(ssl.SSLContext, 'wrap_socket',
                                                  side_effect=AssertionError('unexpected TLS')))

    def test_reject_unpinned_or_duplicate_sources_before_dns(self):
        for bad in (_TREE, _TREE.lower(), _TREE[:-1], _TREE + '/file', _TREE + '?q=PRIVATE',
                    _TREE.replace(_COMMIT, _COMMIT.upper()), _TREE.replace(_COMMIT, 'main'),
                    _TREE.replace(_COMMIT, 'v2.3.4'), _TREE.replace('Team-A', 'user@name'),
                    'https://cdn.jsdelivr.net/gh/owner/repo', 'https://' + _HOST + _PREFIX):
            with self.subTest(bad=bad):
                fx = self.fx
                result = fx.cli('--fetch-version', fx.version, '--cache', fx.cache, '--publisher-key', fx.public,
                                '--confirm-sha256', fixtures.digest(fx.catalog), '--mirror', _TREE, '--mirror', bad)
                self.assertEqual(result['code'], 'invalid_mirrors')
        self.lookup.assert_not_called()
        self.assertFalse(self.fx.cache.exists())

    def test_cli_bucket_and_tree_alternate_by_object_with_pinned_dns_and_exact_range(self):
        fx = self.fx
        name = f'proxy-workbench-{fx.version}-windows-x64-setup.exe'
        raw = fx.assets[name]
        split = 101
        peers = [_peer(503), _peer(200, fx.catalog), _peer(200, raw[:split], length=len(raw)),
                 _peer(206, raw[split:], span=f'bytes {split}-{len(raw)-1}/{len(raw)}')]
        self.tls.side_effect = peers
        report = fx.cli('--fetch-version', fx.version, '--cache', fx.cache, '--fetch-target', 'windows-x64',
                        '--publisher-key', fx.public, '--confirm-sha256', fixtures.digest(fx.catalog),
                        '--mirror', 'gcs:test-first', '--mirror', _TREE)
        self.assertEqual(report['code'], 'update_fetched')
        self.assertTrue(report['publisher_verified'] and report['package_verified'])
        self.assertEqual((fx.target / name).read_bytes(), raw)
        hosts = ['storage.googleapis.com', _HOST] * 2
        self.assertEqual([c.args[0] for c in self.lookup.call_args_list], [h + '.' for h in hosts])
        self.assertEqual(self.connect.call_args_list, [call((_IP, 443))] * 4)
        self.assertEqual([c.kwargs['server_hostname'] for c in self.tls.call_args_list], hosts)
        for peer, host, prefix, file, offset in zip(peers, hosts, ['/test-first', _PREFIX] * 2,
                                                    ['updates.json'] * 2 + [name] * 2, [0, 0, 0, split], strict=True):
            extra = f'Range: bytes={offset}-\r\n' if offset else ''
            expected = (f'GET {prefix}/proxy-workbench/desktop/v{fx.version}/{file} HTTP/1.1\r\nHost: {host}\r\n'
                        f'Accept-Encoding: identity\r\nUser-Agent: ProxyWorkbench\r\n{extra}\r\n')
            peer.sendall.assert_called_once_with(expected.encode())

    def test_unsafe_dns_and_certificate_abort_before_backup(self):
        self.lookup.return_value = [dns._row(_IP), dns._row('::1')]
        self.assertEqual(self.fx.fetch(mirror=_TREE)['code'], 'download_refused')
        self.connect.assert_not_called()
        self.lookup.return_value = [dns._row(_IP)]
        self.tls.side_effect = ssl.SSLCertVerificationError
        self.assertEqual(self.fx.fetch(mirror=_TREE)['code'], 'download_refused')
        self.tls.assert_called_once()
        self.assertEqual(self.tls.call_args.kwargs['server_hostname'], _HOST)

    def test_a_line_cut_during_the_handshake_asks_the_next_mirror(self):
        fx = self.fx
        self.tls.side_effect = [ssl.SSLEOFError('EOF occurred'), _peer(200, fx.catalog), _peer(200, fx.assets[fx.name])]
        result = fx.cli('--fetch-version', fx.version, '--cache', fx.cache, '--publisher-key', fx.public,
                        '--confirm-sha256', fixtures.digest(fx.catalog), '--mirror', _TREE, '--mirror', 'gcs:test-second')
        self.assertEqual(result['code'], 'update_fetched')

    def test_no_failover_on_refusal_bad_signature_size_or_bytes(self):
        fx = self.fx
        raw = fx.assets[fx.name]
        invalid = json.dumps(dict(json.loads(fx.catalog), signature='invalid')).encode()
        for peers, pin, code in (
                ([_peer(302)], None, 'download_refused'),
                ([_peer(403)], None, 'download_refused'),
                ([_peer(200, invalid)], fixtures.digest(invalid), 'invalid_publisher_signature'),
                ([_peer(200, fx.catalog)], '0' * 64, 'catalog_mismatch'),
                ([_peer(200, fx.catalog), _peer(200, raw[:-1])], None, 'artifact_mismatch'),
                ([_peer(200, fx.catalog), _peer(200, bytes(len(raw)))], None, 'artifact_mismatch')):
            with self.subTest(code=code):
                self.tls.reset_mock()
                self.tls.side_effect = peers
                self.assertEqual(fx.fetch(mirror=_TREE, pin=pin)['code'], code)
                self.assertEqual(self.tls.call_count, len(peers))
                self.assertFalse(fx.target.exists())


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopTreeApproval(unittest.TestCase):
    def test_commit_bound_review_and_resume_after_new_approval(self):
        app = controls.DesktopDownload()
        self.addCleanup(app.doCleanups)
        app.setUp()
        fx = app.fx
        app.plan['mirrors'] = [_TREE, _BACKUP]
        app.file.write_text(json.dumps(app.plan))
        raw = fx.assets[fx.name]
        split = 32003
        replies = [fixtures.Reply(fx.catalog), fixtures.Reply(raw[:split], **{'Content-Length': str(len(raw))}),
                   fixtures.Reply(status=503), fixtures.Reply(fx.catalog), fixtures.Reply(raw[split:], status=206,
                   **{'Content-Range': f'bytes {split}-{len(raw)-1}/{len(raw)}'})]
        with patch.object(mirrors, '_https', side_effect=replies) as request:
            approved = app.review()
            app.file.write_text(json.dumps(dict(app.plan, mirrors=[_TREE[:-1] + 'f', _BACKUP])))
            self.assertEqual(app.post(approved), dict(code='changed_during_check'))
            app.file.write_text(json.dumps(app.plan))
            approved = app.review()
            request.assert_not_called()
            self.assertEqual(app.post(approved), dict(code='download_failed'))
            app.post(approved, 400)
            self.assertEqual(app.buckets.partial().read_bytes(), raw[:split])
            result = app.post(app.review())
            self.assertTrue(result['publisher_verified'] and result['package_verified'] and result['stage_token'])
            self.assertEqual((fx.target / fx.name).read_bytes(), raw)
            self.assertFalse(list(fx.cache.glob('*.part')))
            self.assertEqual([(c.args[0], c.args[3]) for c in request.call_args_list],
                             [(_HOST, 0), (_HOST, 0), ('s3.amazonaws.com', split), (_HOST, 0), (_HOST, split)])
            self.assertEqual(request.call_args.args[1], f'{_PREFIX}/proxy-workbench/desktop/v{fx.version}/{fx.name}')
        self.assertEqual(app.buckets.requests, [])
