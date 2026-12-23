"""Interrupted signed Mihomo transfers through the CLI and owner Desktop API."""
import io
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.delivery.catalog import mirrors
from proxy_workbench.delivery import pipx_mirror
from proxy_workbench.vpn import distribution as dist
from tests.delivery.catalog import test_resumeproxy213 as desktop
from tests.vpn import test_signedmirror212 as cli
from tests.delivery.catalog.test_asset_catalog149 import Response


_FETCH = ('--preview', '--resume', '--mirror', 'gcs:first-bucket')
_TAG = '"PRIVATE-etag"'


def _short(body, tag=_TAG, ranges='bytes', size=13):
    return Response(body[:size], **{'ETag': tag, 'Accept-Ranges': ranges, 'Content-Length': str(len(body))})


def _tail(body, offset=13, tag=_TAG):
    return Response(body[offset:], 206, ETag=tag, **{'Content-Range': f'bytes {offset}-{len(body)-1}/{len(body)}'})


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class CoreResume(unittest.TestCase):
    def setUp(self):
        self.fx = cli.SignedCore()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.fx.publish()
        self.body = self.fx.archive.read_bytes()
        self.http = self.fx.app.http
        self.replies = []
        self.calls = []

        def serve(host, path, deadline, **options):
            if '/mihomo/' not in path:
                return self.fx.reply(host, path, deadline)
            self.calls.append((host, options))
            return self.replies.pop(0)

        self.http.side_effect = serve

    def interrupt(self, **options):
        self.replies.append(_short(self.body, **options))
        self.assertEqual(self.fx.update(*_FETCH)['code'], 'download_failed')
        self.calls.clear()

    def test_resume_twice_verify_and_install_offline(self):
        self.interrupt()
        self.replies.append(Response(self.body[13:17], 206, ETag=_TAG,
                                     **{'Content-Range': f'bytes 13-{len(self.body)-1}/{len(self.body)}'}))
        self.assertEqual(self.fx.update(*_FETCH)['code'], 'download_failed')
        self.replies.append(_tail(self.body, 17))
        plan = self.fx.update(*_FETCH)
        self.assertEqual(plan['resume_offset'], 17)
        self.assertEqual([opts for _, opts in self.calls], [dict(offset=n, if_range=_TAG) for n in (13, 17)])
        self.assertEqual([p.suffix for p in self.fx.cache.iterdir()], ['.archive'])
        self.assertFalse(self.fx.live.exists())
        self.http.reset_mock()
        self.assertEqual(self.fx.update('--install-core', plan['install_sha256'])['code'], 'core_installed')
        self.http.assert_not_called()

    def test_full_restart_changes_validator_and_discards_old_prefix(self):
        self.interrupt()
        self.interrupt(tag='"new"', size=9)
        self.replies.append(_tail(self.body, 9, '"new"'))
        self.assertEqual(self.fx.update(*_FETCH)['resume_offset'], 9)
        self.assertEqual(self.calls[0][1], dict(offset=9, if_range='"new"'))

    def test_range_unsatisfied_retries_only_once_without_headers(self):
        self.interrupt()
        self.replies.extend([Response(status=416, **{'Content-Range': f'bytes */{len(self.body)}'}),
                             Response(status=416)])
        self.assertEqual(self.fx.update(*_FETCH)['code'], 'archive_mismatch')
        self.assertEqual([opts for _, opts in self.calls], [dict(offset=13, if_range=_TAG), {}])
        self.assertFalse(list(self.fx.cache.iterdir()))
        self.interrupt()
        self.replies.extend([Response(status=416), Response(self.body)])
        self.assertEqual(self.fx.update(*_FETCH)['code'], 'core_planned')
        self.assertEqual(self.calls[-1][1], {})

    def test_changed_tag_bad_range_and_different_bytes_fail_before_install(self):
        self.assertTrue(dist.install(self.fx.app.data, archive=self.fx.archive)['ok'])
        selection = self.fx.live / 'active.json'
        before = selection.read_bytes()
        for reply in (_tail(self.body, tag='"changed"'), _tail(self.body, tag=None),
                      _tail(self.body, tag='W/' + _TAG), _tail(self.body, 12),
                      Response(status=416, **{'Content-Range': 'bytes */1'}),
                      _tail(bytes(len(self.body))), Response(bytes(len(self.body)))):
            with self.subTest(reply=reply):
                self.interrupt()
                self.replies.append(reply)
                self.assertEqual(self.fx.update(*cli._FETCH)['code'], 'archive_mismatch')
                self.assertEqual(len(self.calls), 1)
                self.assertFalse(list(self.fx.cache.iterdir()))
                self.assertEqual(selection.read_bytes(), before)

    def test_tamper_detected_locally_and_checkpoint_is_private(self):
        for changed in ('part', 'resume'):
            self.interrupt()
            path, = self.fx.cache.glob('*.' + changed)
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            if changed == 'part':
                path.write_bytes(b'x' * 13)
            else:
                record = json.loads(path.read_text())
                path.write_text(json.dumps(dict(record, tag='"bad\r\nheader"')))
            self.assertEqual(self.fx.update(*_FETCH)['code'], 'archive_mismatch')
            self.assertFalse(self.calls)
            self.assertFalse(list(self.fx.cache.iterdir()))

    def test_no_validator_for_weak_or_ambiguous_headers(self):
        for tag, ranges in (('W/' + _TAG, 'bytes'), (_TAG, 'none'), (_TAG + ', "second"', 'bytes')):
            self.interrupt(tag=tag, ranges=ranges)
            self.replies.append(Response(status=416, **{'Content-Range': 'bytes */1'}))
            self.assertEqual(self.fx.update(*_FETCH)['code'], 'archive_mismatch')
            self.assertEqual(self.calls[0][1], dict(offset=13))

    def test_validator_never_sent_to_backup(self):
        self.interrupt()
        self.replies.extend([Response(status=503), _tail(self.body, tag='"other-origin"')])
        self.assertEqual(self.fx.update(*cli._FETCH)['code'], 'core_planned')
        self.assertEqual(self.calls, [('storage.googleapis.com', dict(offset=13, if_range=_TAG)),
                                      ('s3.amazonaws.com', dict(offset=13))])

    def test_changed_release_starts_from_scratch(self):
        self.interrupt()
        self.fx.publish(8)
        self.replies.append(Response(self.body))
        self.assertEqual(self.fx.update(*_FETCH, version=8)['resume_offset'], 0)
        self.assertEqual(self.calls[0][1], {})

    def test_expiry_during_transfer_rejects_cache_publication(self):
        self.interrupt()
        with patch.object(pipx_mirror, 'time', wraps=pipx_mirror.time) as clock:
            class Expires(Response):
                def read(self, *args):
                    clock.time.return_value = 10**11
                    return super().read(*args)

            self.replies.append(Expires(self.body))
            self.assertEqual(self.fx.update(*_FETCH)['code'], 'catalog_expired')
        self.assertFalse(list(self.fx.cache.iterdir()))
        self.assertFalse(self.fx.live.exists())

    def test_keyboard_interrupt_keeps_only_untrusted_bytes(self):
        class Cancel(Response):
            def read(self, *args):
                if self.tell():
                    raise KeyboardInterrupt
                return super().read(*args)

        self.replies.append(Cancel(self.body[:13], ETag=_TAG, **{'Accept-Ranges': 'bytes'}))
        with self.assertRaises(KeyboardInterrupt):
            self.fx.update(*_FETCH)
        self.assertFalse(self.fx.live.exists())
        self.assertFalse(list(self.fx.cache.glob('*.archive')))
        self.replies.append(_tail(self.body))
        self.assertEqual(self.fx.update(*_FETCH)['resume_offset'], 13)
        self.assertEqual(self.calls[-1][1], dict(offset=13, if_range=_TAG))


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopResume(unittest.TestCase):
    def test_renewed_download_approval_and_separate_offline_install(self):
        app = desktop.DesktopCore()
        self.addCleanup(app.doCleanups)
        app.setUp()
        body = app.archive.read_bytes()
        release = [Response(app.files[name]) for name in ('catalog.json', 'catalog.sig', 'mihomo.json')]
        app.http.side_effect = [*release, _short(body), _tail(body)]
        old = app.download()
        app.post(old, 'download_failed')
        app.post(old, 'install_plan_mismatch')
        plan = app.post(app.download(), 'core_planned')
        self.assertEqual(plan['resume_offset'], 13)
        self.assertNotIn('PRIVATE', json.dumps(plan))
        self.assertEqual(app.http.call_args.kwargs, dict(offset=13, if_range=_TAG))
        self.assertFalse(app.live.exists())
        app.http.reset_mock()
        app.post(dict(action='core-install', confirm=True, ticket=plan['ticket']), 'core_installed')
        app.http.assert_not_called()


class WireHeaders(unittest.TestCase):
    def test_buckets_and_pinned_https_send_if_range(self):
        until = dist.monotonic() + 60
        with patch.object(dist, 'HTTPSConnection') as http:
            connection = http.return_value
            connection.getresponse.return_value = Response()
            with mirrors.response('s3:public-test', '/object', until, offset=13, if_range=_TAG):
                pass
            headers = connection.request.call_args.kwargs['headers']
            self.assertEqual((headers['Range'], headers['If-Range']), ('bytes=13-', _TAG))
        peer = Mock()
        peer.makefile.return_value = io.BytesIO(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
        with (patch.object(mirrors, '_address', return_value='93.184.216.34'),
              patch.object(mirrors.socket, 'socket'), patch.object(mirrors.ssl, 'create_default_context') as tls):
            tls.return_value.wrap_socket.return_value = peer
            with mirrors.response('https://example.test/approved', '/object', until, offset=13, if_range=_TAG):
                pass
        self.assertIn(b'Range: bytes=13-\r\nIf-Range: "PRIVATE-etag"\r\n', peer.sendall.call_args.args[0])
