"""One outbound Kerberos-only SSPI step. No application credentials or delegation."""
from __future__ import annotations

import ctypes as c
import sys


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


def initial_token(dll, spn):
    # No Negotiate SSP: Windows cannot select NTLM. No input token, retry,
    # explicit principal, password, prompting, or delegated credentials.
    credentials, context = _Handle(), _Handle()
    output = c.create_string_buffer(65536)
    token = _Buffer(len(output), 2, c.addressof(output))  # SECBUFFER_TOKEN
    buffers = _Descriptor(0, 1, c.pointer(token))
    attributes, expiry = c.c_uint32(), c.c_int64()
    if dll.AcquireCredentialsHandleW(None, 'Kerberos', 2, None, None, None, None,
                                     c.byref(credentials), c.byref(expiry)) != 0:  # SECPKG_CRED_OUTBOUND
        raise OSError('kerberos_unavailable')
    try:
        # ISC_REQ_CONNECTION, SECURITY_NATIVE_DREP. The proxy authenticates via TLS.
        status = dll.InitializeSecurityContextW(
            c.byref(credentials), None, spn, 0x800, 0, 0x10, None, 0,
            c.byref(context), c.byref(buffers), c.byref(attributes), c.byref(expiry))
        try:
            if status != 0 or not 0 < token.size <= len(output):
                raise OSError('kerberos_failed')
            return output[:token.size]
        finally:
            if status >= 0:
                dll.DeleteSecurityContext(c.byref(context))
    finally:
        c.memset(output, 0, len(output))
        dll.FreeCredentialsHandle(c.byref(credentials))
