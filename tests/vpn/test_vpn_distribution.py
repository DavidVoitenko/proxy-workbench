"""Private release storage using synthetic bytes only. No core is executed."""
from contextlib import redirect_stderr, redirect_stdout
import errno
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


UNIX = 'linux-amd64'
WIN = 'windows-arm64'
BODY = b'PRIVATE-simulated-binary'
CDN = 'https://release-assets.githubusercontent.com/github-production-release-asset/42/asset?sig=PRIVATE'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(*entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for name in entries:
            archive.writestr(name, BODY)
    return stream.getvalue()


class Response(io.BytesIO):
    def __init__(self, content=b'', status=200, **headers):
        super().__init__(content)
        self.status = status
        self.getheader = headers.get


class PlatformTests(unittest.TestCase):
    @patch.object(dist, '_translated_mac', return_value=False)
    def test_exact_package_targets_and_unsupported_architecture(self, _translation):
        with offline_network() as guard:
            for system, prefix in [('darwin', 'darwin'), ('linux', 'linux')]:
                for machine, arch in [('AMD64', 'amd64'), ('arm64', 'arm64'), ('aarch64', 'arm64'),
                                      ('x86_64', 'amd64')]:
                    with patch.object(dist.sys, 'platform', system), patch.object(dist.platform, 'machine',
                                                                                 return_value=machine):
                        target = dist._target()
                        self.assertEqual(target, prefix + '-' + arch)
                        self.assertTrue(dist._pins(target))
            with (patch.object(dist.sys, 'platform', 'linux'),
                  patch.object(dist.platform, 'machine', return_value='unknown'), self.assertRaises(VpnError)):
                dist._target()
            self.assertEqual(guard, [])

    def test_translated_desktop_selects_the_native_core_only_on_macos(self):
        with patch.object(dist.platform, 'machine', return_value='x86_64'), \
                patch.object(dist, '_translated_mac', return_value=True) as translated:
            with patch.object(dist.sys, 'platform', 'darwin'):
                self.assertEqual(dist._target(), 'darwin-arm64')
            with patch.object(dist.sys, 'platform', 'linux'):
                self.assertEqual(dist._target(), 'linux-amd64')
            translated.assert_called_once_with()

    def test_rosetta_kernel_result_is_explicit_and_bounded(self):
        import ctypes
        import errno

        def result(status, value, length, error):
            def read(name, out, size, source, count):
                self.assertEqual((name, source, count), (b'sysctl.proc_translated', None, 0))
                ctypes.cast(out, ctypes.POINTER(ctypes.c_int))[0] = value
                ctypes.cast(size, ctypes.POINTER(ctypes.c_size_t))[0] = length
                ctypes.set_errno(error)
                return status
            with patch.object(ctypes, 'CDLL') as library:
                library.return_value.sysctlbyname.side_effect = read
                return dist._translated_mac()

        self.assertTrue(result(0, 1, 4, 0))
        self.assertFalse(result(0, 0, 4, 0))
        self.assertFalse(result(-1, 0, 4, errno.ENOENT))
        for values in ((0, 2, 4, 0), (0, 1, 2, 0), (-1, 1, 4, errno.EPERM)):
            with self.subTest(values=values), self.assertRaisesRegex(VpnError, 'unsupported_platform'):
                result(*values)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class Distribution(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'PRIVATE-data'
        self.archive = self.home / 'PRIVATE-archive'
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target', return_value=UNIX))
        self.http = self.enterContext(patch.object(dist, 'HTTPSConnection', side_effect=AssertionError('network')))
        self.first = self.release()

    def release(self, *, target=UNIX, version='v1.0.0', binary=BODY, content=None, previous=None):
        self.target.return_value = target
        member = f'mihomo-{target}.exe' if target == WIN else None
        if content is None:
            content = package(member) if member else gzip.compress(binary)
        self.archive.write_bytes(content)
        filename = f'mihomo-{target}-{version}.' + ('zip' if member else 'gz')
        info = dict(archive=filename, archive_size=len(content), archive_sha256=sha(content),
                    size=len(binary), sha256=sha(binary), member=member)
        manifest = dict(version=version, targets={target: info}, previous=previous)
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        return manifest

    def install(self):
        return dist.install(self.data, archive=self.archive)

    def cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            code = dist.main(['--data', str(self.data), *map(str, args)])
        body = json.loads(output.getvalue())
        self.assertEqual(code, 0 if body['ok'] else 1)
        for marker in ('PRIVATE', str(self.home), sha(BODY)):
            self.assertNotIn(marker, output.getvalue())
        return body

    def watched(self, *replies, detours=()):
        """Install with somebody watching. Each reply is (status, begin, end of the body), or None for a blocked host."""
        self.release(binary=os.urandom(4000))
        body, asked, seen, self.ways = self.archive.read_bytes(), [], [], []
        ways = self.ways

        class Connection:
            def __init__(self, host, port=None, timeout=None):
                self.sock, self.way = SimpleNamespace(shutdown=lambda how: None), (host, port)

            def set_tunnel(self, host, port):
                self.way += (host, port)

            def connect(self):
                ways.append(self.way)
                if replies[len(ways) - 1] is None:
                    raise ConnectionResetError

            def close(self):
                pass

            def request(self, method, path, headers):
                asked.append(headers.get('Range'))

            def getresponse(self):
                status, start, end = replies[len(ways) - 1]
                headers = {'Content-Length': str(len(body) - start)}
                if status == 206:
                    headers['Content-Range'] = f'bytes {start}-{len(body) - 1}/{len(body)}'
                return Response(body[start:end], status=status, **headers)
        with patch.object(dist, 'HTTPSConnection', Connection), patch.object(dist, 'sleep'), \
                patch.object(dist, '_CHUNK', 700):
            result = dist.install(self.data, download=True, progress=lambda done, total: seen.append((done, total)),
                                  detours=detours)
        return result, asked, seen, len(body)

    def test_a_watched_download_tells_its_bytes_and_goes_on_after_a_cut(self):
        result, asked, seen, size = self.watched((200, 0, 1000), (206, 1000, 2500), (206, 2500, None))
        self.assertTrue(result['ok'])
        self.assertEqual(asked, [None, 'bytes=1000-', 'bytes=2500-'])
        self.assertEqual((seen[0], seen[-1]), ((0, size), (size, size)))
        self.assertEqual([done for done, _ in seen], sorted(done for done, _ in seen))

    def test_a_blocked_host_is_reached_through_a_detour_that_stays_in_use(self):
        copy = 'downloads.sourceforge.net'
        result, asked, _, _ = self.watched(None, None, None, (200, 0, 1000), (206, 1000, None),
                                           detours=[lambda: 1111, lambda: 2222])
        self.assertTrue(result['ok'])
        self.assertEqual(self.ways, [('github.com', None), (copy, None), ('127.0.0.1', 1111, 'github.com', 443),
                                     *[('127.0.0.1', 2222, 'github.com', 443)] * 2])
        self.assertEqual(asked, [None, 'bytes=1000-'])
        with self.assertRaisesRegex(dist.VpnError, 'download_failed'):
            self.watched(*[None] * 8, detours=[lambda: 1, lambda: 2, lambda: 3])
        self.assertEqual(len(set(self.ways)), len(self.ways))   # Every way once, both hosts through each detour.
        self.assertEqual(len(self.ways), 8)

    def test_the_copy_at_another_host_goes_on_where_github_was_cut(self):
        """GitHub ends every connection after some bytes, as some networks do. The rest comes from the copy."""
        result, asked, _, size = self.watched((200, 0, 20), None, (206, 20, 40), (206, 40, None))
        self.assertTrue(result['ok'])
        self.assertEqual([way[0] for way in self.ways], ['github.com', 'downloads.sourceforge.net'] * 2)
        self.assertEqual(asked, [None, 'bytes=20-', 'bytes=40-'])

    def test_a_connection_that_always_brings_a_few_bytes_is_no_progress(self):
        with self.assertRaisesRegex(dist.VpnError, 'download_failed'):
            self.watched((200, 0, 20), *((206, at, at + 20) for at in range(20, 400, 20)))
        self.assertLessEqual(len(self.ways), 6)                 # A bar that creeps for half an hour helps nobody.

    def test_the_copy_may_send_a_page_instead_of_the_file(self):
        result, asked, _, _ = self.watched(None, (404, 0, None), (200, 0, None))
        self.assertTrue(result['ok'])
        self.assertEqual(asked, [None, None])

    def test_the_copy_redirects_to_its_own_hosts_only(self):
        name = '/project/mihomo.mirror/v1.0.0/mihomo-linux-amd64-v1.0.0.gz'
        for host, path, good in (('master.dl.sourceforge.net', name, True), ('dl.sourceforge.net.example', name, False),
                                 ('master.dl.sourceforge.net', '/project/other/file.gz', False),
                                 ('release-assets.githubusercontent.com', name, False)):
            first, second = Mock(), Mock()
            first.getresponse.return_value = Response(status=302, Location=f'https://{host}{path}?viasf=1')
            body = self.archive.read_bytes()
            second.getresponse.return_value = Response(body, **{'Content-Length': str(len(body))})
            self.http.side_effect = [first, second]
            pin = next(iter(dist._pins(UNIX).values()))
            with self.subTest(host=host, path=path):
                if good:
                    self.assertEqual(dist._fetch(pin, 'copy', dist.monotonic() + 5).read(), self.archive.read_bytes())
                    self.assertEqual(first.request.call_args.args, ('GET', name))
                else:
                    with self.assertRaisesRegex(dist.VpnError, 'download_refused'):
                        dist._fetch(pin, 'copy', dist.monotonic() + 5)

    def test_a_packed_archive_needs_no_network_and_is_checked_like_any_other(self):
        folder = self.home / 'program'
        (folder / 'core').mkdir(parents=True)
        packed = folder / 'core' / 'mihomo-linux-amd64-v1.0.0.gz'
        with patch.object(dist, '__file__', str(folder / 'vpn/distribution.py')):
            packed.write_bytes(self.archive.read_bytes()[:-1] + b'X')
            self.http.side_effect = OSError
            self.assertFalse(dist.packed(packed.name) and self.cli('--download')['ok'])     # Damaged: it is downloaded.
            self.http.assert_called()
            self.http.reset_mock()
            packed.write_bytes(self.archive.read_bytes())
            self.assertTrue(self.cli('--download')['ok'])
        self.http.assert_not_called()
        self.assertEqual(dist.resolve(self.data).read_bytes(), BODY)

    def frozen(self, name='proxy-workbench-gui.exe'):
        """A program in one file: its modules are in a folder of the moment, the packed archive lies beside it."""
        folder = self.home / 'Installed'
        folder.mkdir()
        self.enterContext(patch.object(dist, '__file__', str(self.home / '_MEI1' / 'vpn_distribution.py')))
        self.enterContext(patch.object(dist.sys, 'executable', str(folder / name)))
        self.enterContext(patch.object(dist.sys, 'frozen', True, create=True))
        return folder / 'mihomo-linux-amd64-v1.0.0.gz'

    def test_the_archive_beside_the_program_needs_no_network(self):
        packed = self.frozen()
        self.assertIsNone(dist.packed(packed.name))
        self.assertIsNone(dist.packed(None))
        packed.write_bytes(self.archive.read_bytes())
        self.assertEqual(dist.packed(packed.name), packed)
        progress = Mock()
        self.assertTrue(dist.install(self.data, download=True, progress=progress)['ok'])
        self.http.assert_not_called()
        progress.assert_not_called()                            # Nothing came, so nothing is shown as coming.
        self.assertEqual(dist.resolve(self.data).read_bytes(), BODY)
        with patch.object(dist.sys, 'frozen', False):           # Python in a virtual environment is no program of ours.
            self.assertIsNone(dist.packed(packed.name))

    def test_a_packed_archive_that_an_antivirus_took_or_broke_is_downloaded(self):
        packed = self.frozen()
        for content in (None, b'', self.archive.read_bytes()[:-1]):
            if content is not None:
                packed.write_bytes(content)
            client = Mock()
            client.getresponse.return_value = Response(self.archive.read_bytes())
            self.http.side_effect = [client]
            self.http.reset_mock()
            self.assertTrue(self.cli('--download')['ok'])
            self.http.assert_called_once()

    def test_a_new_package_brings_its_own_version_and_never_takes_an_installed_one_away(self):
        packed = self.frozen()
        self.install()
        old = dist.resolve(self.data)
        self.release(version='v2.0.0', binary=b'new', previous=self.first)
        packed.with_name('mihomo-linux-amd64-v2.0.0.gz').write_bytes(self.archive.read_bytes())
        self.assertEqual(dist.resolve(self.data), old)          # The one of the person goes on until it is updated.
        result = dist.install(self.data, download=True)
        self.assertEqual((result['version'], result['previous']), ('v2.0.0', 'v1.0.0'))
        self.http.assert_not_called()

    def test_a_full_disk_is_named(self):
        packed = self.frozen()
        packed.write_bytes(self.archive.read_bytes())
        for number, code in ((errno.ENOSPC, 'disk_full'), (errno.EIO, 'storage_error')):
            with patch.object(dist.os, 'fsync', side_effect=OSError(number, 'PRIVATE')):
                self.assertEqual(self.cli('--download')['code'], code)
            self.assertFalse(list((self.data / 'vpn-core').glob('mihomo-*')))
        self.assertTrue(self.cli('--download')['ok'])

    def test_a_server_that_begins_again_and_one_that_sends_nothing(self):
        self.assertTrue(self.watched((200, 0, 1000), (200, 0, None))[0]['ok'])
        with self.assertRaisesRegex(dist.VpnError, 'download_failed'):
            self.watched(*[(200, 0, 0)] * 3)

    def test_cli_status_install_resolution_and_integrity_without_network(self):
        self.assertEqual(self.cli('--status')['code'], 'not_installed')
        self.assertFalse(self.data.exists())
        self.assertEqual(self.cli('--archive', self.archive),
                         dict(ok=True, code='ok', version='v1.0.0', previous=None,
                              rollback_available=False, platform=UNIX))
        path, digest, version = dist.resolve_pinned(self.data)
        self.assertEqual((path.read_bytes(), digest, version), (BODY, sha(BODY), 'v1.0.0'))
        self.assertEqual(path.parent, self.data / 'vpn-core')
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o500)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((path.parent / 'active.json').stat().st_mode), 0o600)
        self.assertEqual(self.cli('--rollback')['code'], 'rollback_unavailable')
        path.chmod(0o600)
        path.write_bytes(b'X' * len(BODY))
        path.chmod(0o500)
        self.assertEqual(self.cli('--status')['code'], 'binary_mismatch')
        with self.assertRaisesRegex(VpnError, 'binary_mismatch'):
            dist.resolve(self.data)
        self.http.assert_not_called()

    def selected_intel(self):
        intel = self.release(target='darwin-amd64')
        self.install()
        binary = dist.resolve(self.data)
        arm = self.release(target='darwin-arm64', binary=b'native-core')
        arm['targets'].update(intel['targets'])
        self.manifest.write_text(json.dumps(arm), encoding='utf-8')
        return binary, binary.with_name('active.json')

    def test_intel_move_requires_verification_and_preserves_old_file(self):
        old, selected = self.selected_intel()
        before = selected.read_bytes()
        self.assertEqual(self.cli('--inventory')['code'], 'platform_mismatch')
        good = self.archive.read_bytes()
        self.archive.write_bytes(good[:-1])
        self.assertEqual(self.cli('--move-from-intel', self.archive)['code'], 'archive_mismatch')
        self.assertEqual(selected.read_bytes(), before)
        self.archive.write_bytes(good)
        self.target.return_value = 'darwin-amd64'
        self.assertEqual(self.cli('--move-from-intel', self.archive)['code'], 'unsupported_platform')
        self.assertEqual(selected.read_bytes(), before)
        self.target.return_value = 'darwin-arm64'
        with patch.object(dist, '_select', side_effect=OSError):
            self.assertEqual(self.cli('--move-from-intel', self.archive)['code'], 'storage_error')
        self.assertEqual(selected.read_bytes(), before)
        with patch.object(dist, '_unpack', side_effect=AssertionError('already staged')):
            result = self.cli('--move-from-intel', self.archive)
        self.assertTrue(result['ok'])
        self.assertEqual(result['platform'], 'darwin-arm64')
        self.assertFalse(result['rollback_available'])
        self.assertEqual(old.read_bytes(), BODY)
        self.assertEqual(dist.resolve(self.data).read_bytes(), b'native-core')
        self.http.assert_not_called()

    def test_intel_move_never_repoints_a_concurrently_changed_selection(self):
        old, selected = self.selected_intel()
        replacement = b'{"changed":true}'
        unpack = dist._unpack

        def change(*args):
            unpack(*args)
            selected.write_bytes(replacement)

        with patch.object(dist, '_unpack', side_effect=change):
            self.assertEqual(self.cli('--move-from-intel', self.archive)['code'], 'changed_file')
        self.assertEqual(selected.read_bytes(), replacement)
        self.assertEqual(old.read_bytes(), BODY)

    def test_wrong_archive_size_or_hash_never_reaches_decompressor(self):
        correct = self.archive.read_bytes()
        with patch.object(dist, '_unpack', side_effect=AssertionError('unverified input')):
            for bad in (correct[:-1], correct + b'x', b'x' + correct[1:]):
                self.archive.write_bytes(bad)
                self.assertEqual(self.cli('--archive', self.archive)['code'], 'archive_mismatch')
        self.assertFalse(dist.status(self.data)['ok'])

    def test_bad_output_size_hash_or_container_never_replaces_selected_binary(self):
        self.install()
        for content in (gzip.compress(b'x'), gzip.compress(b'x' * len(BODY)), gzip.compress(BODY + b'x'), b'bad'):
            self.release(content=content)
            with self.assertRaises(VpnError):
                self.install()
            active = dist.resolve(self.data)
            self.assertEqual(active.read_bytes(), BODY)
            self.assertFalse(list(active.parent.glob('.stage-*')))

    def test_zip_uses_only_the_exact_regular_member_without_archive_paths(self):
        name = f'mihomo-{WIN}.exe'
        link = zipfile.ZipInfo(name)
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for entries in [(link,), ('../outside',), ('folder/' + name,), (name, 'extra')]:
            self.release(target=WIN, content=package(*entries))
            self.assertEqual(self.cli('--archive', self.archive)['code'], 'invalid_archive')
        self.assertFalse((self.data / 'outside').exists())
        self.release(target=WIN)
        self.assertTrue(self.install()['ok'])
        installed = dist.resolve(self.data)
        self.assertEqual((installed.suffix, installed.read_bytes()), ('.exe', BODY))

    def test_update_and_explicit_one_step_rollback_follow_only_packaged_versions(self):
        self.install()
        self.release(version='v2.0.0', binary=b'new', previous=self.first)
        selected = self.install()
        self.assertEqual((selected['version'], selected['previous']), ('v2.0.0', 'v1.0.0'))
        self.assertTrue(selected['rollback_available'])
        self.assertEqual(self.install(), selected)
        self.assertEqual(dist.resolve(self.data).read_bytes(), b'new')
        restored = self.cli('--rollback')
        self.assertEqual((restored['version'], restored['rollback_available']), ('v1.0.0', False))
        self.assertEqual(dist.resolve(self.data).read_bytes(), BODY)
        self.release(version='v2.0.0', binary=b'new')
        self.assertEqual(self.cli('--status')['code'], 'untrusted_version')

    def test_rollback_rechecks_previous_and_cannot_activate_changed_bytes(self):
        self.install()
        old = dist.resolve(self.data)
        self.release(version='v2.0.0', binary=b'new', previous=self.first)
        self.install()
        old.chmod(0o600)
        old.write_bytes(b'x' * len(BODY))
        old.chmod(0o500)
        self.assertFalse(dist.status(self.data)['rollback_available'])
        self.assertEqual(self.cli('--rollback')['code'], 'binary_mismatch')
        self.assertEqual(dist.resolve(self.data).read_bytes(), b'new')

    def test_failed_pointer_publication_leaves_last_verified_install_selected(self):
        self.install()
        old = dist.resolve(self.data)
        self.release(version='v2.0.0', binary=b'new', previous=self.first)
        replace = os.replace

        def fail_pointer(src, dst):
            if Path(dst).name == 'active.json':
                raise OSError('PRIVATE-error')
            replace(src, dst)

        with patch.object(dist.os, 'replace', fail_pointer):
            self.assertEqual(self.cli('--archive', self.archive)['code'], 'storage_error')
        self.assertEqual(dist.resolve(self.data), old)
        self.assertFalse(list(old.parent.glob('.stage-*')))
        self.assertTrue(self.install()['rollback_available'])

    @unittest.skipUnless(os.name == 'posix', 'POSIX file modes and links')
    def test_links_and_open_permissions_are_refused(self):
        self.data.symlink_to(self.home, target_is_directory=True)
        self.assertEqual(self.cli('--archive', self.archive)['code'], 'unsafe_path')
        self.data.unlink()
        self.install()
        binary = dist.resolve(self.data)
        root = binary.parent
        root.chmod(0o755)
        self.assertEqual(dist.status(self.data)['code'], 'unsafe_permissions')
        root.chmod(0o700)
        for path in (root / '.lock', root / 'active.json', binary, self.archive):
            original = path.with_suffix('.safe')
            path.rename(original)
            path.symlink_to(original)
            with self.assertRaisesRegex(VpnError, 'unsafe_path'):
                self.install()
            path.unlink()
            original.rename(path)
        self.assertEqual(dist.resolve(self.data), binary)

    def test_only_explicit_download_uses_github_and_the_verified_asset_redirect(self):
        for options in ({}, {'download': 1}, {'archive': self.archive, 'download': True}):
            with self.assertRaisesRegex(VpnError, 'choose_archive_or_download'):
                dist.install(self.data, **options)
        self.http.assert_not_called()
        first, second = Mock(), Mock()
        first.getresponse.return_value = Response(status=302, Location=CDN)
        second.getresponse.return_value = Response(self.archive.read_bytes())
        self.http.side_effect = [first, second]
        self.assertTrue(self.cli('--download')['ok'])
        self.assertEqual([call.args[0] for call in self.http.call_args_list],
                         ['github.com', 'release-assets.githubusercontent.com'])
        self.assertEqual(first.request.call_args.args,
                         ('GET', '/MetaCubeX/mihomo/releases/download/v1.0.0/mihomo-linux-amd64-v1.0.0.gz'))
        self.assertEqual(second.request.call_args.args, ('GET', CDN.split('.com', 1)[1]))

    def test_incomplete_or_conflicting_cli_never_echoes_arguments(self):
        for args in (['--down'], ['--download', '--archive', 'PRIVATE'], ['--status', 'PRIVATE']):
            output = io.StringIO()
            with redirect_stderr(output), self.assertRaises(SystemExit) as stopped:
                dist.main(['--data', str(self.data), *args])
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(json.loads(output.getvalue()), dict(ok=False, code='invalid_arguments'))
        self.http.assert_not_called()
        self.assertFalse(self.data.exists())

    def test_replacing_storage_during_download_cannot_redirect_the_writer(self):
        root = self.data / 'vpn-core'

        def delayed(pin):
            root.rename(self.data / 'original')
            root.mkdir(mode=0o700)
            return io.BytesIO(self.archive.read_bytes())

        with patch.object(dist, '_download', delayed):
            self.assertEqual(self.cli('--download')['code'], 'changed_file')
        self.assertEqual(list(root.iterdir()), [])

    def test_foreign_redirect_truncated_download_or_transport_error_is_private(self):
        for url in (CDN.replace('https:', 'http:'), CDN.replace('.com/', '.com.invalid/'),
                    CDN.replace('https://', 'https://userinfo@'), 'https://127.0.0.1/'):
            client = Mock()
            client.getresponse.return_value = Response(status=302, Location=url)
            self.http.side_effect = [client]
            self.assertEqual(self.cli('--download')['code'], 'download_refused')
        body = self.archive.read_bytes()
        for reply in (Response(body[:-1]), Response(body + b'x'), Response(body, **{'Content-Length': '1'}),
                      Response(b'X' * len(body)), Response(status=206)):
            client = Mock()
            client.getresponse.return_value = reply
            self.http.side_effect = [client]
            self.assertFalse(self.cli('--download')['ok'])
        self.http.side_effect = OSError('PRIVATE-error')
        self.assertEqual(self.cli('--download')['code'], 'download_failed')
        self.assertFalse(dist.status(self.data)['ok'])

    def test_manifest_target_and_install_record_cannot_supply_a_path_or_hash(self):
        self.install()
        path = dist.resolve(self.data)
        state = path.parent / 'active.json'
        state.write_text(json.dumps(dict(platform=UNIX, version='../../PRIVATE', previous=None, sha256=sha(BODY))))
        self.assertEqual(self.cli('--status')['code'], 'untrusted_version')
        self.first['targets'][UNIX]['archive'] = '../../PRIVATE'
        self.manifest.write_text(json.dumps(self.first))
        self.assertEqual(self.cli('--download')['code'], 'invalid_manifest')
        self.http.assert_not_called()
