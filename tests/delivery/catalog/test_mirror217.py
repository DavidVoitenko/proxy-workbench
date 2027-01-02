"""Owner-approved HTTPS roots for signed releases. No external DNS or connections."""
from http.client import IncompleteRead
import json
import os
import socket
import ssl
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.delivery.catalog import mirrors
from proxy_workbench.vpn import distribution as dist
from tests.delivery.catalog import test_asset_catalog149 as assets, test_resumeproxy213 as desktop


_ROOT = 'https://mirror.team.example/releases/main'
_HOST = 'mirror.team.example'


def _row(address):
    ipv6 = ':' in address
    return (socket.AF_INET6 if ipv6 else socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP,
            '', (address, 443, 0, 0) if ipv6 else (address, 443))


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorTests(unittest.TestCase):
    def setUp(self):
        self.app = assets.AssetCatalogTests()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        self.lookup = self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.connect = self.enterContext(patch('socket.socket.connect', side_effect=AssertionError('unexpected TCP')))

    def test_validate_entire_list_before_contact(self):
        for bad in ('http://mirror.example/public', 'https://mirror.example', _ROOT + '/', _ROOT + '//b',
                    _ROOT + '/./x', _ROOT + '/../x', _ROOT + '/%2e%2e/x', _ROOT + '?q=PRIVATE',
                    _ROOT + '#x', _ROOT + '\n', _ROOT + '/a' * 257,
                    'https://user@mirror.example/files', 'https://mirror.example:443/files',
                    'https://mirror.example./files', 'https://127.1/x', 'https://[::1]/x',
                    'https://metadata.goog/x', 'https://server.internal/x', 'https://example.local/x',
                    'https://0x7f000001/x', 'https://kubernetes.default.svc/x', _ROOT):
            with self.subTest(bad=bad):
                self.assertEqual(self.app.fetch(mirrors=(_ROOT, bad))['code'], 'invalid_mirrors')
        self.assertFalse(self.app.cache.exists())
        self.app.http.assert_not_called()
        self.lookup.assert_not_called()

    def test_entire_dns_answer_is_checked_and_refusal_stops_failover(self):
        self.lookup.side_effect = None
        for ip in ('127.0.0.1', '10.0.0.1', '169.254.169.254', '147.75.207.207', '168.63.129.16',
                   '100.64.0.1', '192.0.0.9', '192.0.2.1', '224.0.0.1', '::1', 'fc00::1',
                   '::ffff:7f00:1', '64:ff9b::a00:1', '2002:7f00:1::1', '2001:db8::1'):
            with self.subTest(ip=ip):
                self.lookup.return_value = [_row('93.184.216.34'), _row(ip)]
                self.assertEqual(self.app.fetch(mirrors=(_ROOT, 's3:backup-bucket'))['code'], 'download_refused')
        self.connect.assert_not_called()
        self.app.http.assert_not_called()

    def test_numeric_connection_tls_name_and_certificate_failure(self):
        self.lookup.side_effect = [[_row('93.184.216.34')]]
        self.connect.side_effect = None
        with patch.object(ssl.SSLContext, 'wrap_socket', side_effect=ssl.SSLCertVerificationError) as wrap:
            self.assertEqual(self.app.fetch(mirrors=(_ROOT, 'gcs:backup-bucket'))['code'], 'download_refused')
        self.lookup.assert_called_once_with(_HOST + '.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        self.connect.assert_called_once_with(('93.184.216.34', 443))
        self.assertEqual(wrap.call_args.kwargs['server_hostname'], _HOST)
        self.app.http.assert_not_called()

    def test_a_line_cut_during_the_handshake_asks_the_next_mirror(self):
        self.app.create()
        self.app.serve(*self.app.release_bytes())
        self.lookup.side_effect = None
        self.lookup.return_value = [_row('93.184.216.34')]
        self.connect.side_effect = None
        with patch.object(ssl.SSLContext, 'wrap_socket', side_effect=ssl.SSLEOFError('EOF occurred')) as wrap:
            self.assertEqual(self.app.fetch(mirrors=(_ROOT, 'gcs:backup-bucket'))['code'], 'catalog_fetched')
        self.assertEqual(wrap.call_count, 1)

    def test_a_line_cut_in_a_chunked_file_asks_the_next_mirror_but_never_for_the_catalog(self):
        self.app.create()
        raw, sig, geo = self.app.release_bytes()

        def cut():
            response = assets.Response(**{'Transfer-Encoding': 'chunked'})
            response.read = Mock(side_effect=IncompleteRead(b'half'))
            return response

        self.app.serve(raw, sig, cut(), geo)
        self.assertEqual(self.app.fetch()['code'], 'catalog_fetched')
        self.assertEqual(len(self.app.calls), 4)
        self.app.serve(cut(), raw)
        self.assertEqual(self.app.fetch(version=8)['code'], 'asset_mismatch')

    def test_signed_metadata_survives_mixed_failover_but_corruption_stops(self):
        self.app.create()
        raw, sig, geo = self.app.release_bytes()
        choices = (_ROOT, 'gcs:bucket-a')
        for responses, expected in (([raw, bytes(64)], 'invalid_catalog_signature'),
                                    ([raw, sig, bytes(len(geo))], 'asset_mismatch'),
                                    ([raw, sig, assets.Response(status=302)], 'download_refused')):
            with patch.object(mirrors, '_https', side_effect=[assets.Response(x) if isinstance(x, bytes) else x
                                                             for x in responses]):
                self.assertEqual(self.app.fetch(mirrors=choices)['code'], expected)
                self.app.http.assert_not_called()
                self.assertFalse((self.app.cache / 'v7').exists())
        self.app.serve(geo)
        with patch.object(mirrors, '_https', side_effect=[assets.Response(raw), assets.Response(sig),
                                                         assets.Response(status=503)]) as owner:
            self.assertEqual(self.app.fetch(mirrors=choices)['code'], 'catalog_fetched')
        self.assertEqual(owner.call_args.args[:2], (_HOST, '/releases/main/proxy-workbench/assets/v7/geodata.json'))
        self.assertEqual(len(self.app.calls), 1)
        self.assertEqual(self.app.verify(self.app.cache / 'v7')['code'], 'catalog_verified')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopApproval(unittest.TestCase):
    def test_root_bound_to_download_approval_and_separate_install(self):
        app = desktop.DesktopCore()
        self.addCleanup(app.doCleanups)
        app.setUp()
        app.plan['mirrors'] = [_ROOT]
        app.source.write_text(json.dumps(app.plan))
        request = app.download()
        app.source.write_text(json.dumps(dict(app.plan, mirrors=[_ROOT + '/other'])))
        app.post(request, 'install_plan_mismatch')
        app.source.write_text(json.dumps(app.plan))

        def answer(host, path, deadline, offset):
            self.assertEqual(host, _HOST)
            self.assertTrue(path.startswith('/releases/main/'))
            return app.reply('storage.googleapis.com', path.replace('/releases/main/', '/first-bucket/'),
                             deadline, offset=offset)

        with patch.object(mirrors, '_https', side_effect=answer) as owner:
            request = app.download()
            owner.assert_not_called()
            install = app.install(request)
            self.assertIn('/releases/main/mihomo/', owner.call_args.args[1])
            self.assertFalse(app.live.exists())
            owner.reset_mock()
            app.post(install, 'core_installed')
            owner.assert_not_called()
        app.http.assert_not_called()
        self.assertTrue(dist.status(app.home)['ok'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class MirrorBrowser(desktop.Fixture, unittest.TestCase):
    def test_owner_sees_exact_roots_before_dns_and_can_cancel(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.prepare()
        approved = [_ROOT, 's3:backup-bucket']
        self.source.write_text(json.dumps(dict(self.plan, mirrors=approved)))
        area = self.page.locator('#asset-review')
        PersonalBrowser.button(area, 'Signed Mihomo core').click()
        with patch.object(mirrors, '_address', side_effect=mirrors.VpnError('download_refused')) as lookup:
            PersonalBrowser.button(area, 'Review approved mirrors').click()
            expect(area).to_contain_text(_ROOT)
            download = PersonalBrowser.button(area, 'Download or resume and verify')
            messages = []

            def cancel(dialog):
                messages.append(dialog.message.splitlines())
                dialog.dismiss()

            self.page.once('dialog', cancel)
            download.click()
            self.assertEqual(messages[0][-3:], [*approved, self.plan['catalog_sha256']])
            lookup.assert_not_called()
            self.page.once('dialog', lambda dialog: dialog.accept())
            download.click()
            expect(area.get_by_role('status')).to_contain_text('Download refused')
            lookup.assert_called_once_with(_HOST)
            self.http.assert_not_called()
            self.assertFalse(self.live.exists())
