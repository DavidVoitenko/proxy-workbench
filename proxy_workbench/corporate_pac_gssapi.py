"""Linux MIT GSSAPI initiator for the explicitly confirmed HTTPS proxy."""
from __future__ import annotations

import ctypes as c
import os
from pathlib import Path
import stat
import sys
import threading

from .corporate_pac_sspi import MAX_TOKEN

_CONTINUE_NEEDED = 1
_MUTUAL = 2
_DELEGATE = 1
_INITIATE = 1
_Num = c.c_uint32
_Handle = c.c_void_p


class _Buffer(c.Structure):
    _fields_ = [('size', c.c_size_t), ('data', _Handle)]


class _OIDSet(c.Structure):
    _fields_ = [('count', c.c_size_t), ('elements', _Handle)]


class _Entry(c.Structure):
    _fields_ = [('key', c.c_char_p), ('value', c.c_char_p)]


class _Store(c.Structure):
    _fields_ = [('count', _Num), ('entries', c.POINTER(_Entry))]


def _library():
    if sys.platform != 'linux':
        raise OSError('linux_required')
    # Never search the working directory for the provider.
    for directory in (f'/usr/lib/{os.uname().machine}-linux-gnu', '/usr/lib64', '/usr/lib'):
        path = Path(directory) / 'libgssapi_krb5.so.2'
        if path.is_file():
            return c.CDLL(str(path))
    raise OSError('mit_gssapi_required')


def load():
    lib = _library()
    num, handle, buf = c.POINTER(_Num), c.POINTER(_Handle), c.POINTER(_Buffer)
    lib.gss_import_name.argtypes = [num, buf, _Handle, handle]
    lib.gss_acquire_cred_from.argtypes = [
        num, _Handle, _Num, c.POINTER(_OIDSet), c.c_int, c.POINTER(_Store), handle, handle, num]
    lib.gss_init_sec_context.argtypes = [
        num, _Handle, handle, _Handle, _Handle, _Num, _Num, _Handle, buf, handle, buf, num, num]
    lib.gss_release_buffer.argtypes = [num, buf]
    lib.gss_release_name.argtypes = [num, handle]
    lib.gss_release_cred.argtypes = [num, handle]
    lib.gss_delete_sec_context.argtypes = [num, handle, buf]
    lib.kerberos = _Handle.in_dll(lib, 'gss_mech_krb5')
    lib.principal = _Handle.in_dll(lib, 'GSS_KRB5_NT_PRINCIPAL_NAME')
    if not lib.kerberos or not lib.principal:
        raise OSError('mit_gssapi_required')
    return lib


def cache_name():
    name = os.environ.get('KRB5CCNAME', '')
    if not name.startswith('FILE:/') or name.startswith('FILE://') or os.environ.get('KRB5_TRACE'):
        raise OSError('private_cache_required')
    path = Path(name[5:])
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise OSError('private_cache_required')
    return os.fsencode(name)


class KerberosContext:
    """One explicit FILE cache and one Kerberos-only context per CONNECT."""

    def __init__(self, lib, spn, *, mutual):
        self.lib, self.spn = lib, spn
        self.credentials, self.context, self.target = _Handle(), _Handle(), _Handle()
        self._lock = threading.Lock()
        self._closed = self.complete = False
        if not mutual:
            raise ValueError('mutual_required')

    def _acquire(self, minor):
        # Use the literal principal, never a DNS-canonicalized host-based name.
        raw = c.create_string_buffer(self.spn.encode('ascii'))
        name = _Buffer(len(raw) - 1, c.addressof(raw))
        status = self.lib.gss_import_name(minor, c.byref(name), self.lib.principal, c.byref(self.target))
        if status or not self.target:
            raise OSError('kerberos_failed')
        # Restrict acquisition too. No default credential selection or client keytab refresh.
        mechanisms = _OIDSet(1, self.lib.kerberos)
        if cache_name() != self.lib.cache:
            raise OSError('private_cache_required')
        entries = (_Entry * 2)(_Entry(b'ccache', self.lib.cache), _Entry(b'client_keytab', b'FILE:/dev/null'))
        store = _Store(len(entries), entries)
        status = self.lib.gss_acquire_cred_from(
            minor, None, 0, c.byref(mechanisms), _INITIATE, c.byref(store), c.byref(self.credentials), None, None)
        if status or not self.credentials:
            raise OSError('kerberos_unavailable')

    def step(self, incoming):
        with self._lock:
            if self._closed or self.complete or bool(self.context) != (incoming is not None):
                raise OSError('kerberos_failed')
            minor = c.byref(_Num())
            if incoming is None:
                self._acquire(minor)
            source = c.create_string_buffer(incoming or b'')
            peer = _Buffer(len(source) - 1, c.addressof(source))
            flags, output = _Num(), _Buffer()
            try:
                status = self.lib.gss_init_sec_context(
                    minor, self.credentials, c.byref(self.context), self.target, self.lib.kerberos,
                    _MUTUAL, 0, None, c.byref(peer), None, c.byref(output), c.byref(flags), None)
                if (status not in (0, _CONTINUE_NEEDED) or flags.value & _DELEGATE or output.size > MAX_TOKEN
                        or not self.context or (output.size and not output.data)):
                    raise OSError('kerberos_failed')
                if status == 0 and (incoming is None or not flags.value & _MUTUAL):
                    raise OSError('kerberos_mutual_not_verified')
                self.complete = status == 0
                return c.string_at(output.data, output.size) if output.size else b''
            finally:
                c.memset(source, 0, len(source))
                self.lib.gss_release_buffer(minor, c.byref(output))

    def close(self):
        # A cancelled caller may still be in the native library on another thread.
        with self._lock:
            if self._closed:
                return
            self._closed = True
            minor = c.byref(_Num())
            if self.context:
                self.lib.gss_delete_sec_context(minor, c.byref(self.context), None)
            if self.credentials:
                self.lib.gss_release_cred(minor, c.byref(self.credentials))
            if self.target:
                self.lib.gss_release_name(minor, c.byref(self.target))
