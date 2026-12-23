"""Simulated Windows file handles, disposable PEMs, real OpenSSL over memory BIOs."""
import ctypes
from datetime import datetime, timezone
import ntpath
import os
from pathlib import Path, PureWindowsPath
import ssl
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.sharing import share_tls as tls
from proxy_workbench.vpn.windows import share_tls as win
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.vpn.sharing.test_vpn_share_tls135 import CLIENTS, HOST, PREFIX, _material


_USER = 'S-1-5-21-555-777-888-1000'
_ACL = f'O:{_USER}D:P(A;;FA;;;{_USER})'
_HOME = PureWindowsPath(r'C:\Private TLS')


class WindowsShare(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cert, self.key, self.client = _material(self.home)
        paths = {str(_HOME): self.home, str(_HOME / self.cert.name): self.cert,
                 str(_HOME / self.key.name): self.key}

        class File(PureWindowsPath):
            def is_absolute(self):
                return PureWindowsPath(str(self)).is_absolute()

            def __fspath__(self):
                return str(paths[str(self)])

            def lstat(self):
                return paths[str(self)].lstat()

        self.enterContext(patch.object(tls, 'Path', File))
        self.enterContext(patch.object(tls, 'sys', SimpleNamespace(platform='win32')))
        self.enterContext(patch.object(win, 'sys', SimpleNamespace(version_info=(3, 13))))
        self.enterContext(patch.object(os.path, 'isreserved', getattr(ntpath, 'isreserved',
                                      lambda name: name == 'NUL' or ':' in name), create=True))
        self.enterContext(patch.dict(sys.modules, msvcrt=SimpleNamespace(get_osfhandle=int)))
        self.enterContext(patch.object(win.ssh_port_windows, '_user', return_value=_USER))
        self.acls = {self.cert.stat().st_ino: _ACL, self.key.stat().st_ino: _ACL}

        def descriptor(advapi, kernel, handle):
            return self.acls[os.fstat(handle.value).st_ino]

        self.enterContext(patch.object(win.ssh_port_windows, '_descriptor', side_effect=descriptor))
        self.opened = {}
        self.kernel = Mock()
        self.kernel.GetDriveTypeW.return_value = 3

        def create(name, access, share, attrs, mode, flags, template):
            handle = self.kernel.CreateFileW.call_count
            self.opened[handle] = (name, share, flags)
            return handle

        self.kernel.CreateFileW.side_effect = create
        self.kernel.CloseHandle.side_effect = self.opened.pop
        self.enterContext(patch.object(ctypes, 'WinDLL', return_value=self.kernel, create=True))
        load = ssl.SSLContext.load_cert_chain
        self.after_load = lambda: None

        def load_pinned(context, cert, key, *, password):
            self.assertCountEqual(self.opened.values(), [
                (str(_HOME), 3, 0x02200000), (cert, 1, 0x00200000),
                (str(_HOME), 3, 0x02200000), (key, 1, 0x00200000)])
            load(context, paths[cert], paths[key], password=password)
            self.after_load()

        self.enterContext(patch.object(ssl.SSLContext, 'load_cert_chain', load_pinned))
        env = dict(HOST=HOST, CLIENTS=CLIENTS, PORT='8443', CERT=str(_HOME / self.cert.name),
                   KEY=str(_HOME / self.key.name), CHECK_PORTS='8444')
        self.enterContext(patch.dict(os.environ, {PREFIX + k: v for k, v in env.items()}))

    def refused(self, action=tls.load_settings):
        with self.assertRaisesRegex(VpnError, '^invalid_share_settings$') as error:
            action()
        self.assertIsNone(error.exception.__context__)
        self.assertFalse(self.opened)

    def test_pinned_load_and_verified_handshake(self):
        settings = tls.load_settings()
        context = settings.context()
        self.assertIs(settings.context(), context)
        self.assertFalse(self.opened)
        self.assertTrue(settings.allows('192.168.40.3'))
        self.assertFalse(settings.allows('192.168.40.4'))
        self.assertEqual(settings.check_ports, (8444,))
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = self.client.wrap_bio(incoming, outgoing, server_hostname=HOST)
        server = context.wrap_bio(outgoing, incoming, server_side=True)
        for _ in range(10):
            for peer in (client, server):
                try:
                    peer.do_handshake()
                except ssl.SSLWantReadError:
                    pass
            if client.version() and server.version():
                break
        client.write(b'fixture')
        self.assertEqual(server.read(), b'fixture')

    def test_rejects_nonlocal_paths_before_open_and_old_python(self):
        for value in (r'\\server\share\key', r'\\?\C:\key', r'C:\..\key', r'C:\key:other',
                      r'C:\NUL', r'C:relative', r'C:\key.'):
            with self.subTest(value=value), patch.dict(os.environ, {PREFIX + 'CERT': value}):
                self.refused()
        with patch.object(win.sys, 'version_info', (3, 12)):
            self.refused()
        self.kernel.GetDriveTypeW.return_value = 4
        self.refused()
        self.kernel.CreateFileW.assert_not_called()

    def test_reparse_parent_and_oversize_pem(self):
        junction = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(tls.Path, 'lstat', return_value=junction):
            self.refused()
        self.assertEqual(self.kernel.CreateFileW.call_count, 1)
        self.cert.write_bytes(b' ' * (tls.corporate_ca.MAX_PEM_BYTES + 1))
        with patch.object(win, '_security') as security:
            self.refused()
            security.assert_not_called()

    def test_owner_protected_dacl_and_acl_changes(self):
        settings = tls.load_settings()
        for path in (self.key, self.cert):
            for acl in ('', _ACL.replace('O:' + _USER, 'O:SY'), _ACL.replace('D:P', 'D:'),
                        _ACL + '(A;;FR;;;WD)', _ACL.replace('(A;;', '(A;ID;')):
                with self.subTest(path=path.name, acl=acl), patch.dict(self.acls, {path.stat().st_ino: acl}):
                    self.refused()
                    self.refused(settings.context)
        self.after_load = lambda: self.acls.update({self.key.stat().st_ino: _ACL.replace('FA', 'FR')})
        self.refused()
        self.refused(settings.context)
        self.assertIsInstance(tls.load_settings().context(), ssl.SSLContext)

    def test_file_identity_hash_and_links(self):
        settings = tls.load_settings()
        info = self.key.stat()
        raw = self.key.read_bytes()
        self.key.write_bytes(raw[:-1] + b' ')
        # Simulate unchanged Windows timestamps on an in-place edit.
        snapshot = win._snapshot

        def frozen(stream, current):
            return snapshot(stream, info if current.st_ino == info.st_ino else current)

        with patch.object(win, '_snapshot', frozen):
            self.refused(settings.context)
        self.key.write_bytes(raw)
        settings = tls.load_settings()
        replacement = self.home / 'replacement'
        replacement.write_bytes(raw)
        self.acls[replacement.stat().st_ino] = _ACL
        replacement.replace(self.key)
        self.refused(settings.context)
        settings = tls.load_settings()
        (self.home / 'hardlink').hardlink_to(self.key)
        self.refused(settings.context)
        self.refused()

    def test_certificate_dates_ip_and_pair(self):
        settings = tls.load_settings()
        with patch.object(tls, 'datetime') as clock:
            clock.now.return_value = datetime(2099, 1, 1, tzinfo=timezone.utc)
            self.refused(settings.context)
        with patch.dict(os.environ, {PREFIX + 'HOST': '192.168.40.7'}):
            self.refused()
        for options in (dict(start=-2, end=-1), dict(start=1), dict(dns_only=True)):
            _material(self.home, **options)
            self.refused()
        _material(self.home)
        other = self.home / 'other'
        other.mkdir()
        self.key.write_bytes(_material(other)[1].read_bytes())
        self.refused()
