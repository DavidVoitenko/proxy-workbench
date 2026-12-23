"""Private Windows preflight. Synthetic release and Windows API doubles by default."""
from contextlib import contextmanager
import json
import os
from pathlib import Path, PureWindowsPath
import socket
import stat
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from proxy_workbench.desktop.updates import desktop_install as desktop_updates_install
from proxy_workbench.vpn import core
from proxy_workbench.vpn.windows import core as win
from proxy_workbench.vpn import distribution as dist, readiness as ready
from proxy_workbench.delivery.update_preflight import Refusal
from proxy_workbench.vpn.core import CheckStatus, Mihomo
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_distribution import BODY, WIN, sha


VERSION = 'v1.2.3'
BANNER = b'Mihomo Meta v1.2.3 windows arm64 PRIVATE-build\r\n'
POOL = [parse_exit('https://owner:PRIVATE-password@93.184.216.34:443', source=Source.OWNER_APPROVED)]
DNS = core.TunDns('1.1.1.1', '10.0.0.53', ('192.0.2.7',))


@unittest.skipIf(os.name == 'nt' and not win.supported(), 'requires Windows private mkdir support')
class WindowsCheck(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = self.home / 'vpn-core'
        root.mkdir(mode=0o700)
        self.binary = root / f'mihomo-{WIN}-{VERSION}.exe'
        self.binary.write_bytes(BODY)
        self.binary.chmod(0o500)
        active = root / 'active.json'
        active.write_text(json.dumps(dict(platform=WIN, version=VERSION, previous=None)))
        active.chmod(0o600)
        manifest = self.home / 'manifest.json'
        record = dict(archive=f'mihomo-{WIN}-{VERSION}.zip', member=f'mihomo-{WIN}.exe',
                      size=len(BODY), sha256=sha(BODY), archive_size=1, archive_sha256='0'*64)
        manifest.write_text(json.dumps(dict(version=VERSION, targets={WIN: record})))
        self.enterContext(patch.object(dist, '_MANIFEST', manifest))
        self.enterContext(patch.object(dist, '_target', return_value=WIN))
        self.enterContext(patch.object(core, 'os', SimpleNamespace(name='nt')))
        self.enterContext(patch.object(ready, 'os', SimpleNamespace(name='nt')))
        self.enterContext(patch.object(win, 'sys', SimpleNamespace(platform='win32', version_info=(3, 13))))
        self.enterContext(patch.object(win.vpn_local_routes, '_windows_directory',
                                       return_value=PureWindowsPath(r'D:\Windows\System32')))
        self.enterContext(patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')))
        self.enterContext(patch.object(subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True))
        self.acls = self.enterContext(patch.object(win, '_supports_acls', return_value=True))
        self.pinned = []
        self.pin = self.enterContext(patch.object(desktop_updates_install, '_pin', side_effect=self.lock))
        self.popen = self.enterContext(patch.object(subprocess, 'Popen', side_effect=self.spawn))
        self.addCleanup(self.assert_staging_removed)
        self.adapter = Mihomo(self.binary, sha(BODY), expected_version=VERSION)
        self.banner = BANNER
        self.payloads = []
        self.fail = self.block = None
        self.tamper = False
        self.killed = threading.Event()

    def assert_staging_removed(self):
        self.assertEqual(self.pinned, [])
        self.assertEqual(set(self.binary.parent.iterdir()), {self.binary, self.binary.parent / 'active.json'})

    @contextmanager
    def lock(self, path):
        self.pinned.append(path)
        try:
            yield
        finally:
            self.assertEqual(self.pinned.pop(), path)

    def spawn(self, args, *, cwd, env, shell, close_fds, creationflags, stdin, stdout, stderr):
        binary = cwd / 'core.exe'
        self.assertEqual(self.pinned, [self.binary, binary])
        self.assertEqual(cwd.parent, self.binary.parent)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(cwd.stat().st_mode), 0o700)
        self.assertEqual(list(cwd.iterdir()), [binary])
        self.assertEqual(binary.read_bytes(), BODY)
        self.assertFalse(shell)
        self.assertTrue(close_fds)
        self.assertEqual(creationflags, 0x08000000)
        self.assertEqual(env.pop('SystemRoot'), r'D:\Windows')
        self.assertEqual(set(env.values()), {str(cwd)})
        self.assertEqual(stderr, subprocess.DEVNULL)
        phase = args[1]
        child = MagicMock()
        child.__enter__.return_value = child
        child.poll.return_value = None if phase == self.block else 0
        child.wait.return_value = int(phase == self.fail)
        child.kill.side_effect = self.killed.set
        pipe = MagicMock()
        pipe.__enter__.return_value = pipe
        if phase == '-v':
            self.assertEqual(args, [str(binary), '-v'])
            self.assertEqual((stdin, stdout), (subprocess.DEVNULL, subprocess.PIPE))
            child.stdout = pipe
            if self.tamper:
                binary.write_bytes(b'X' * len(BODY))
            pipe.read.side_effect = lambda limit: self.banner[:limit]
        else:
            self.assertEqual(args, [str(binary), '-t', '-d', str(cwd), '-f', '-'])
            self.assertEqual((stdin, stdout), (subprocess.PIPE, subprocess.DEVNULL))
            child.stdin = pipe
            pipe.write.side_effect = lambda data: self.payloads.append(data) or len(data)
        if self.block == phase:
            pipe.write.side_effect = pipe.read.side_effect = self.stall
        return child

    def stall(self, _):
        self.killed.wait(5)
        raise BrokenPipeError

    def test_check_and_readiness_with_synthetic_installation(self):
        report = ready.assess(self.home, exits=POOL)
        self.assertTrue(report['can_check_config'])
        self.assertFalse(report['can_enable_tunnel'])
        self.popen.assert_not_called()
        path, digest, version = dist.resolve_pinned(self.home)
        result = Mihomo(path, digest, expected_version=version).check(POOL)
        self.assertIs(result, CheckStatus.OK)
        self.assertNotIn('PRIVATE', json.dumps(result.public()))
        self.assertEqual(self.popen.call_count, 2)
        profile = json.loads(self.payloads[0])
        self.assertEqual(profile['proxies'][0]['password'], 'PRIVATE-password')
        self.assertFalse(profile['tun']['enable'])
        self.assertFalse(profile['dns']['enable'])

    def test_both_tun_checks_send_exact_rendered_document_on_stdin(self):
        for options, document in (
            (dict(tun_dns=DNS, split_file=True), core.split_document(POOL, DNS)),
            (dict(target='windows', tun_dns=DNS, split_file=True), core.split_document(POOL, DNS, target='windows')),
            (dict(target='windows', default_resolver=DNS.upstream_ip),
             core.default_route_document(POOL, DNS.upstream_ip, target='windows')),
            (dict(default_resolver=DNS.upstream_ip), core.default_route_document(POOL, DNS.upstream_ip)),
        ):
            self.assertIs(self.adapter.check(POOL, **options), CheckStatus.OK)
            self.assertEqual(self.payloads.pop(), document.to_bytes())

    def test_baseline_requires_native_x64_active_selection_and_exact_filename(self):
        arch = 'windows-amd64-compatible'
        record = dict(archive=f'mihomo-{arch}-{VERSION}.zip', member=f'mihomo-{arch}.exe',
                      size=len(BODY), sha256=sha(BODY), archive_size=1, archive_sha256='0'*64)
        manifest = json.loads(dist._MANIFEST.read_text())
        manifest['compatible'] = {arch: record}
        manifest['targets'][WIN]['sha256'] = sha(b'other')
        dist._MANIFEST.write_text(json.dumps(manifest))
        self.binary = self.binary.rename(self.binary.with_name(f'mihomo-{arch}-{VERSION}.exe'))
        adapter = Mihomo(self.binary, sha(BODY), expected_version=VERSION)
        self.assertIs(adapter.check(POOL), CheckStatus.WRONG_HASH)  # Native ARM64.
        dist._target.return_value = 'windows-amd64'
        self.assertIs(adapter.check(POOL), CheckStatus.INVALID_BINARY)  # Still selects ARM64.
        active = self.binary.parent / 'active.json'
        active.write_text(json.dumps(dict(platform=arch, version=VERSION, previous=None)))
        other = self.home / self.binary.name
        other.write_bytes(BODY)
        self.assertIs(Mihomo(other, sha(BODY), expected_version=VERSION).check(POOL), CheckStatus.INVALID_BINARY)
        self.assertIs(Mihomo(self.binary, sha(b'other'), expected_version=VERSION).check(POOL), CheckStatus.WRONG_HASH)
        self.popen.assert_not_called()
        self.banner = BANNER.replace(b'arm64', b'amd64')
        self.assertIs(adapter.check(POOL), CheckStatus.OK)
        self.assertEqual(self.popen.call_count, 2)

    def test_no_launch_without_supported_runtime_valid_pool_and_pins(self):
        win.sys.version_info = (3, 12)
        self.assertFalse(ready.assess(self.home, exits=POOL)['can_check_config'])
        self.assertIs(self.adapter.check(POOL), CheckStatus.CHECK_UNAVAILABLE)
        win.sys.version_info = (3, 13)
        self.assertIs(self.adapter.check([]), CheckStatus.INVALID_POOL)
        self.assertIs(self.adapter.check(POOL, split_file=True), CheckStatus.INVALID_POOL)
        self.assertIs(Mihomo(self.binary, sha(BODY)).check(POOL), CheckStatus.INVALID_VERSION)
        self.assertIs(Mihomo(self.binary, '0'*64, expected_version=VERSION).check(POOL), CheckStatus.WRONG_HASH)
        self.acls.return_value = False
        self.assertIs(self.adapter.check(POOL), CheckStatus.CHECK_UNAVAILABLE)
        self.acls.return_value = True
        self.binary.chmod(0o600)
        self.binary.write_bytes(b'X' * len(BODY))
        self.assertIs(self.adapter.check(POOL), CheckStatus.WRONG_HASH)
        self.pin.side_effect = Refusal('local_file_required')
        self.assertIs(self.adapter.check(POOL), CheckStatus.INVALID_BINARY)
        self.popen.assert_not_called()

    def test_version_failure_or_changed_copy_never_sends_profile(self):
        for self.banner, self.fail in ((BANNER, '-v'), (BANNER + b'a'*4096, None), (b'Mihomo v1.2.30', None)):
            self.assertIs(self.adapter.check(POOL), CheckStatus.INVALID_VERSION)
        self.banner = BANNER
        self.tamper = True
        self.assertIs(self.adapter.check(POOL), CheckStatus.WRONG_HASH)
        self.assertEqual(self.payloads, [])

    def test_rejection_does_not_retry_or_leak_details(self):
        self.fail = '-t'
        self.assertIs(self.adapter.check(POOL), CheckStatus.INVALID_CONFIG)
        self.assertEqual(self.popen.call_count, 2)
        self.popen.side_effect = OSError('PRIVATE-error')
        self.assertIs(self.adapter.check(POOL), CheckStatus.CHECK_UNAVAILABLE)

    def test_blocked_pipe_in_either_phase_kills_child(self):
        for self.block in ('-v', '-t'):
            self.killed.clear()
            adapter = Mihomo(self.binary, sha(BODY), expected_version=VERSION, timeout=.25)
            self.assertIs(adapter.check(POOL), CheckStatus.TIMEOUT)
            self.assertTrue(self.killed.is_set())


@unittest.skipUnless(win.supported() and os.environ.get('PWB_WINDOWS_PREFLIGHT_DATA'),
                     'opt-in on Windows with an existing pinned core')
class InstalledWindowsCheck(unittest.TestCase):
    def test_pinned_release(self):
        path, digest, version = dist.resolve_pinned(Path(os.environ['PWB_WINDOWS_PREFLIGHT_DATA']))
        adapter = Mihomo(path, digest, expected_version=version, timeout=15)
        for options in ({}, dict(target='windows', split_file=True, tun_dns=DNS),
                        dict(target='windows', default_resolver=DNS.upstream_ip)):
            with self.subTest(options=tuple(options)):
                self.assertIs(adapter.check(POOL, **options), CheckStatus.OK)
