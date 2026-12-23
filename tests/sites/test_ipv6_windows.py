"""Private IPv6 CLI on Windows, including split path/handle timestamps on every host."""
import os
from pathlib import Path
import ssl
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle, paths
from proxy_workbench.sites import integrity, ipv6_pair
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_family226 as saved, test_ipv6218 as site
from tests.sites import test_ipv6_pair197 as pair
from tests.proxies.history import test_winfiles323 as win


class WindowsSite(unittest.TestCase):
    _serve = saved.SiteExport._serve
    setUp = saved.SiteExport.setUp
    cli = saved.SiteExport.cli
    private = saved.SiteExport.private
    export = saved.SiteExport.export
    write = saved.SiteExport.write

    def args(self, mode='--resume', name='morning'):
        targets = [site.SITE.replace('echo.', 'site.'), site.IP, pair.URL, pair.IP]
        return saved.SiteExport.args(self, mode, name, targets)

    def test_crlf_pause_resume_and_publish_on_two_tls_names(self):
        # The echo certificate must fail for the site, and vice versa.
        root = tls.issue('Test Site CA')
        leaf = tls._leaf_cert(root, 'site.example.test')
        certificate = self.home / 'site.pem'
        certificate.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate)
        personal_check.engine.TLS.load_verify_locations(cadata=tls.pem(root).decode('ascii'))

        def select_certificate(sock, hostname, _):
            self.sni.append(hostname)
            if hostname == 'site.example.test':
                sock.context = context

        self.tls.set_servername_callback(select_certificate)
        server = self._serve(saved.PASS + [(403, b''), (200, b'ok')] + saved.PASS)
        lines = [f'http://hidden-{i}:hidden-password@proxy.invalid:{server.server_port}' for i in range(3)]
        self.input = self.input.with_name('список IPv6.txt')
        self.input.write_bytes(('\r\n'.join(lines) + '\r\n').encode('utf-8-sig'))
        windows = win._windows_os()
        with (patch.object(ipv6_pair, 'os', windows), patch.object(paths, 'os', windows),
              win.WindowsSnapshots().samples(integrity)):
            paused = self.cli(3, '--checkpoint')
            self.assertEqual(paused['stop_reason'], 'TARGET_UNAVAILABLE')
            self.assertEqual(paused['progress']['remaining'], 3)
            self.assertEqual(paused['matching_lines']['both_ipv6'], [1])
            self.private(self.path.read_text())
            stale, = self.export(0)['rows']
            self.assertEqual(len(server.requests), 3)
            resumed = self.cli(3)
            self.assertEqual(resumed['progress']['reused'], 3)
            self.assertEqual(resumed['progress']['remaining'], 0)
            self.assertEqual(resumed['matching_lines']['both_ipv6'], [1, 3])
            self.assertEqual(resumed['rows'][1]['echo']['http_status'], 403)
            self.assertEqual(self.write(2, stale['token'])['error'], 'selection_changed')
            self.assertFalse(self.output.exists())
            rows = self.export(0)['rows']
            self.assertEqual([row['line'] for row in rows], [1, 3])
            # Windows may publish the final mtime only when the writer closes.
            writer = win._windows_os(fstat=lambda fd: win.WindowsSnapshots.provisional(os.fstat(fd)))
            with (patch.object(workspace_transfer, 'os', writer), patch.object(corporate_bundle, 'os', windows)):
                self.assertEqual(self.write(0, rows[1]['token'], rows[0]['token'])['exported'], 2)
        self.assertEqual(self.output.read_text().splitlines(), lines[::-2])
        self.assertEqual(self.sni, ['echo.example.test', 'site.example.test'] * 3)
        self.assertEqual([h['Host'] for _, h in server.requests], [name + ':8443' for name in self.sni])
        self.assertEqual([p for p, _ in server.tunnels], [f'[{pair.IP}]:8443', f'[{site.IP}]:8443'] * 3)
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 3)

    def test_changed_windows_input_rejected_before_save_or_lookup(self):
        with patch.object(paths, 'os', win._windows_os()):
            for change in ('path', 'handle'):
                with self.subTest(change=change), win.WindowsSnapshots().samples(integrity, change=change):
                    self.assertEqual(self.cli(2, '--checkpoint')['error'], 'invalid_input')
        self.lookup.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_reparse_ancestors_and_denylist_rejected_before_checkpoint(self):
        inputs = self.input.parent / 'inputs'
        inputs.mkdir()
        self.input = self.input.rename(inputs / self.input.name)
        lstat = Path.lstat
        deny = self.home / 'denylist.txt'
        deny.write_bytes(b'')
        for component in (self.input.parent, self.home, deny):
            def reparse(path):
                info = lstat(path)
                if path == component:
                    return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return info

            with (self.subTest(component=component), patch.object(ipv6_pair, 'os', win._windows_os()),
                  patch.object(Path, 'lstat', reparse)):
                self.assertEqual(self.cli(2, '--checkpoint')['error'], 'unsafe_path')
        self.lookup.assert_not_called()
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.with_suffix('.lock').exists())
