"""One outbound Kerberos-only SSPI context per CONNECT. No application credentials or delegation."""
from __future__ import annotations

import ctypes as c
import sys
import threading

_CONTINUE_NEEDED = 0x90312
_CONNECTION = 0x800
_MUTUAL_AUTH = 0x2
_DELEGATE = 0x1
MAX_TOKEN = 48 * 1024 - 512  # Leave room for the CONNECT headers after Base64.


class _Handle(c.Structure):
    _fields_ = [('lower', c.c_size_t), ('upper', c.c_size_t)]


class _Buffer(c.Structure):
    _fields_ = [('size', c.c_uint32), ('kind', c.c_uint32), ('data', c.c_void_p)]


class _Descriptor(c.Structure):
    _fields_ = [('version', c.c_uint32), ('count', c.c_uint32), ('buffers', c.POINTER(_Buffer))]


def load():
    if sys.platform != 'win32':
        raise OSError('windows_required')
    # LOAD_LIBRARY_SEARCH_SYSTEM32; never load a copy beside the PAC or in cwd.
    dll = c.WinDLL('secur32.dll', winmode=0x800)
    ptr, text, num = c.c_void_p, c.c_wchar_p, c.c_uint32
    handle = c.POINTER(_Handle)
    desc = c.POINTER(_Descriptor)
    dll.AcquireCredentialsHandleW.argtypes = [text, text, num, ptr, ptr, ptr, ptr, handle, ptr]
    dll.InitializeSecurityContextW.argtypes = [
        handle, handle, text, num, num, num, desc, num, handle, desc, c.POINTER(num), ptr]
    dll.DeleteSecurityContext.argtypes = [handle]
    dll.FreeCredentialsHandle.argtypes = [handle]
    return dll


class KerberosContext:
    """Sequential calls on one SSPI context, always with the same service name."""

    def __init__(self, dll, spn, *, mutual):
        self.dll, self.spn, self.mutual = dll, spn, mutual
        self.credentials, self.context = _Handle(), _Handle()
        self._acquired = self._started = self._closed = False
        self._lock = threading.Lock()
        self.complete = False

    def close(self):
        # A cancelled asyncio caller may still have a native call in progress.
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                if self._started:
                    self.dll.DeleteSecurityContext(c.byref(self.context))
            finally:
                if self._acquired:
                    self.dll.FreeCredentialsHandle(c.byref(self.credentials))

    def step(self, incoming):
        with self._lock:
            if self._closed or self.complete or self._started != (incoming is not None):
                raise OSError('kerberos_failed')
            expiry = c.c_int64()
            if not self._acquired:
                # The Kerberos package cannot select NTLM. No principal, password or UI.
                status = self.dll.AcquireCredentialsHandleW(
                    None, 'Kerberos', 2, None, None, None, None, c.byref(self.credentials), c.byref(expiry))
                if status != 0:
                    raise OSError('kerberos_unavailable')
                self._acquired = True
            return self._initialize(incoming, expiry)

    def _initialize(self, incoming, expiry):
        source = inputs = None
        if incoming is not None:
            source = c.create_string_buffer(incoming, len(incoming))
            peer = _Buffer(len(source), 2, c.addressof(source))  # SECBUFFER_TOKEN
            inputs = _Descriptor(0, 1, c.pointer(peer))
        output = c.create_string_buffer(65536)
        try:
            token = _Buffer(len(output), 2, c.addressof(output))
            buffers = _Descriptor(0, 1, c.pointer(token))
            attributes = c.c_uint32()
            flags = _CONNECTION | (_MUTUAL_AUTH if self.mutual else 0)
            status = self.dll.InitializeSecurityContextW(
                c.byref(self.credentials), c.byref(self.context) if self._started else None,
                self.spn, flags, 0, 0x10, c.byref(inputs) if inputs is not None else None, 0,
                c.byref(self.context), c.byref(buffers), c.byref(attributes), c.byref(expiry))
            if status >= 0:
                self._started = True
            if (status not in (0, _CONTINUE_NEEDED) or token.size > MAX_TOKEN
                    or attributes.value & _DELEGATE):
                raise OSError('kerberos_failed')
            self.complete = status == 0
            if self.complete and self.mutual and (incoming is None or not attributes.value & _MUTUAL_AUTH):
                raise OSError('kerberos_mutual_not_verified')
            result = output[:token.size]
            if b'NTLMSSP\0' in result:
                raise OSError('kerberos_failed')
            return result
        finally:
            c.memset(output, 0, len(output))
            if source is not None:
                c.memset(source, 0, len(source))
