"""OS-backed key sealing for user secrets, plus private file and hardening helpers.

The lock is opt-in (off by default). When enabled, a random 256-bit profile key
protects local secret files with AES-256-GCM while the key itself is stored in
or wrapped by the operating system's secret store (Windows DPAPI, macOS
Keychain via Security.framework, or Linux Secret Service). No new dependencies
are required and plaintext passwords are never passed on command-line arguments.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager, suppress
import ctypes
import ctypes.util
import errno
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import struct
import subprocess
import sys
import threading

from .held import BRIEF, patiently


MAGIC = b'PWBOSVAULT\x01'
STATE_FILE = 'vault-state.json'
KEYCHAIN_SERVICE = 'proxy-workbench.vault'
MAX_SEALED_BYTES = 64 * 1024 * 1024
MAX_HEADER_BYTES = 16 * 1024
NONCE_BYTES = 12
KEY_BYTES = 32
ENVELOPE_VERSION = 1

PROTECTED_FILES = (
    ('nodes', 'unblock/nodes.json'),
    ('gateway_password', 'gateway-password.json'),
    ('warp', 'unblock/warp.json'),
    ('warp2', 'unblock/warp2.json'),
)
_PROTECTED_BY_ITEM = dict(PROTECTED_FILES)

_PROFILE_RE = re.compile(r'^[0-9a-f]{32}$')
_ITEM_RE = re.compile(r'^[a-z][a-z0-9_]{0,31}$')

_SECRET_DICT_KEY_RE = re.compile(
    r'(?:^|[_\-.])(?:password|passwd|pwd|secret|token|api[_\-]?key|apikey|'
    r'authorization|private[_\-]?key|cookie|credential)(?:$|[_\-.])',
    re.I,
)
_URL_USERINFO_RE = re.compile(r'\b([a-z][a-z0-9+.\-]*://)([^\s/@?#]+)@', re.I)
_VPN_SECRET_URI_RE = re.compile(
    r'\b(vless|vmess|trojan|ssr?|hysteria2?|hy2|tuic|anytls|wireguard)://[^\s"\'<>]+',
    re.I,
)
_PWK_TOKEN_RE = re.compile(r'\bpwk_[A-Za-z0-9_\-]{8,}\b')
_BEARER_RE = re.compile(r'\b(Bearer\s+)[^\s"\'<>]+', re.I)

_SYSTEM_KEYRING_MODULES = ('keyring.backends.SecretService', 'keyring.backends.kwallet')

# Optional test hook so integration paths can avoid real OS secret stores.
_BACKEND_OVERRIDE = None


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class VaultError(Exception):
    """Base error with a closed code suitable for UI and CLI messages."""

    code = 'vault_storage'

    def __init__(self, message='', *, code=None):
        self.code = code or self.code
        super().__init__(message or self.code)


class VaultUnavailableError(VaultError):
    code = 'vault_unavailable'


class VaultLockedError(VaultError):
    code = 'vault_locked'


class VaultKeyLostError(VaultError):
    code = 'vault_key_lost'


class VaultCorruptError(VaultError):
    code = 'vault_corrupt'


# ---------------------------------------------------------------------------
# File permissions, atomic private writes, core dumps and redaction
# ---------------------------------------------------------------------------

def ensure_private_dir(path, mode: int = 0o700) -> Path:
    """Create a directory and tighten permissions on POSIX when owned by us."""
    target = Path(path)
    target.mkdir(mode=mode, parents=True, exist_ok=True)
    if os.name == 'posix':
        with suppress(OSError):
            info = target.lstat()
            if stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid():
                if stat.S_IMODE(info.st_mode) != mode:
                    os.chmod(target, mode)
    return target


def restrict_path(path, mode: int = 0o600) -> bool:
    """Restrict an existing regular file (never a symlink) on POSIX."""
    if os.name != 'posix':
        return False
    target = Path(path)
    try:
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
            return False
        if stat.S_IMODE(info.st_mode) != mode:
            os.chmod(target, mode)
        return True
    except OSError:
        return False


def atomic_write_private(path, data: bytes, *, dir_mode: int = 0o700, file_mode: int = 0o600) -> Path:
    """Write bytes atomically via a random owner-only sibling with fsync."""
    target = Path(path)
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError('data must be bytes-like')
    payload = bytes(data)
    target.parent.mkdir(mode=dir_mode, parents=True, exist_ok=True)
    tmp = target.with_name(f'.pwb-tmp-{secrets.token_hex(8)}')
    flags = (
        os.O_CREAT
        | os.O_EXCL
        | os.O_WRONLY
        | getattr(os, 'O_BINARY', 0)
        | getattr(os, 'O_NOFOLLOW', 0)
    )
    created = False
    try:
        fd = os.open(tmp, flags, file_mode)
        created = True
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == 'posix':
            with suppress(OSError):
                os.chmod(tmp, file_mode)
        patiently(lambda: os.replace(tmp, target), BRIEF)
        return target
    except BaseException:
        if created:
            with suppress(OSError):
                patiently(lambda: tmp.unlink(missing_ok=True), BRIEF)
        raise


def disable_core_dumps() -> dict:
    """Best-effort suppression of core dumps and crash dialogs that hold keys."""
    result = {'rlimit_core': False, 'dumpable': False, 'error_mode': False}
    if os.name == 'posix':
        try:
            import resource
            try:
                resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
                result['rlimit_core'] = True
            except (OSError, ValueError) as exc:
                if getattr(exc, 'errno', None) == errno.EPERM:
                    with suppress(OSError, ValueError):
                        _soft, hard = resource.getrlimit(resource.RLIMIT_CORE)
                        resource.setrlimit(resource.RLIMIT_CORE, (0, hard))
                        result['rlimit_core'] = True
        except (ImportError, OSError, ValueError):
            pass
    if sys.platform.startswith('linux'):
        with suppress(OSError, AttributeError, ValueError):
            libc = ctypes.CDLL(None)
            # PR_SET_DUMPABLE = 4
            if hasattr(libc, 'prctl') and libc.prctl(4, 0, 0, 0, 0) == 0:
                result['dumpable'] = True
    if sys.platform == 'win32':
        with suppress(OSError, AttributeError, ValueError):
            # SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX
            ctypes.windll.kernel32.SetErrorMode(0x8003)
            result['error_mode'] = True
    return result


def _redact_string(text: str) -> str:
    cleaned = _VPN_SECRET_URI_RE.sub(lambda m: f'{m.group(1)}://***', text)
    cleaned = _URL_USERINFO_RE.sub(lambda m: f'{m.group(1)}***@', cleaned)
    cleaned = _PWK_TOKEN_RE.sub('pwk_***', cleaned)
    cleaned = _BEARER_RE.sub(lambda m: f'{m.group(1)}***', cleaned)
    return cleaned


def redact_record(value):
    """Recursively scrub secret-looking keys and tokens from log/journal data."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            key_str = str(key)
            if _SECRET_DICT_KEY_RE.search(key_str):
                out[key] = '***'
            else:
                out[key] = redact_record(item)
        return out
    if isinstance(value, list):
        return [redact_record(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_record(item) for item in value)
    if isinstance(value, str):
        return _redact_string(value)
    return value


# ---------------------------------------------------------------------------
# Envelope helpers
# ---------------------------------------------------------------------------

def is_sealed(raw) -> bool:
    return isinstance(raw, (bytes, bytearray, memoryview)) and bytes(raw).startswith(MAGIC)


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


def _b64u_decode(text: str) -> bytes:
    if not isinstance(text, str) or not text:
        raise VaultCorruptError('invalid base64url field')
    padded = text + '=' * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode('ascii'))
    except (ValueError, UnicodeError) as exc:
        raise VaultCorruptError('invalid base64url field') from exc


def _aesgcm(key: bytes):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except (ImportError, OSError) as exc:
        raise VaultUnavailableError('cryptography AESGCM is unavailable') from exc
    if not isinstance(key, (bytes, bytearray)) or len(key) != KEY_BYTES:
        raise VaultCorruptError('invalid vault key length')
    return AESGCM(bytes(key))


def _encode_envelope(plaintext: bytes, key: bytes, *, backend: str, profile: str,
                     item: str, wrapped_key: str | None = None) -> bytes:
    if not _PROFILE_RE.fullmatch(profile) or not _ITEM_RE.fullmatch(item):
        raise VaultCorruptError('invalid envelope metadata')
    header_obj = {'v': ENVELOPE_VERSION, 'backend': backend, 'profile': profile, 'item': item}
    if wrapped_key is not None:
        header_obj['wrapped_key'] = wrapped_key
    header = json.dumps(header_obj, separators=(',', ':'), sort_keys=True).encode('utf-8')
    if len(header) > MAX_HEADER_BYTES:
        raise VaultCorruptError('envelope header too large')
    aad = MAGIC + struct.pack('>I', len(header)) + header
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = _aesgcm(key).encrypt(nonce, bytes(plaintext), aad)
    blob = aad + nonce + ciphertext
    if len(blob) > MAX_SEALED_BYTES:
        raise VaultError('sealed payload exceeds limit', code='vault_storage')
    return blob


def _parse_envelope(raw: bytes):
    if not is_sealed(raw):
        raise VaultCorruptError('not a sealed vault file')
    data = bytes(raw)
    if len(data) > MAX_SEALED_BYTES or len(data) < len(MAGIC) + 4 + NONCE_BYTES + 16:
        raise VaultCorruptError('sealed vault file has invalid size')
    offset = len(MAGIC)
    (header_len,) = struct.unpack('>I', data[offset:offset + 4])
    offset += 4
    if not 0 < header_len <= MAX_HEADER_BYTES or offset + header_len + NONCE_BYTES + 16 > len(data):
        raise VaultCorruptError('sealed vault header has invalid size')
    header_bytes = data[offset:offset + header_len]
    aad = data[:offset + header_len]
    nonce = data[offset + header_len:offset + header_len + NONCE_BYTES]
    ciphertext = data[offset + header_len + NONCE_BYTES:]
    try:
        header = json.loads(header_bytes.decode('utf-8'))
    except (ValueError, RecursionError) as exc:
        raise VaultCorruptError('sealed vault header is not valid JSON') from exc
    if (type(header) is not dict or header.get('v') != ENVELOPE_VERSION
            or not isinstance(header.get('backend'), str)
            or not _PROFILE_RE.fullmatch(str(header.get('profile', '')))
            or not _ITEM_RE.fullmatch(str(header.get('item', '')))):
        raise VaultCorruptError('sealed vault header fields are invalid')
    return header, aad, nonce, ciphertext


# ---------------------------------------------------------------------------
# OS key backends
# ---------------------------------------------------------------------------

class KeyBackend:
    """Interface for OS-backed key storage or key wrapping."""

    name = 'abstract'
    uses_wrapped_key = False

    def available(self) -> bool:
        return False

    def load_key(self, profile: str) -> bytes:
        raise NotImplementedError

    def store_key(self, profile: str, key: bytes) -> None:
        raise NotImplementedError

    def delete_key(self, profile: str) -> bool:
        return False

    def wrap_key(self, profile: str, key: bytes) -> str:
        raise NotImplementedError

    def unwrap_key(self, profile: str, wrapped: str) -> bytes:
        raise NotImplementedError


def _dpapi_entropy(profile: str) -> bytes:
    return b'proxy-workbench-vault-v1:' + profile.encode('ascii')


def _dpapi_native_protect(data: bytes, entropy: bytes) -> bytes:
    class _DataBlob(ctypes.Structure):
        _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_wchar_p, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DataBlob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
    ent_buf = ctypes.create_string_buffer(entropy, len(entropy))
    ent_blob = _DataBlob(len(entropy), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DataBlob()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    ok = crypt32.CryptProtectData(ctypes.byref(in_blob), 'Proxy Workbench Vault',
                                  ctypes.byref(ent_blob), None, None, 0x1, ctypes.byref(out_blob))
    if not ok:
        raise VaultLockedError('DPAPI refused to protect the vault key')
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)


def _dpapi_native_unprotect(data: bytes, entropy: bytes) -> bytes:
    class _DataBlob(ctypes.Structure):
        _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.POINTER(ctypes.c_wchar_p), ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DataBlob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
    ent_buf = ctypes.create_string_buffer(entropy, len(entropy))
    ent_blob = _DataBlob(len(entropy), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DataBlob()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    ok = crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, ctypes.byref(ent_blob),
                                    None, None, 0x1, ctypes.byref(out_blob))
    if not ok:
        raise VaultKeyLostError('DPAPI could not unwrap the vault key')
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)


class DpapiBackend(KeyBackend):
    """Windows DPAPI key wrapper via crypt32 (zero dependencies)."""

    name = 'dpapi'
    uses_wrapped_key = True

    def __init__(self, *, protect=None, unprotect=None, platform=None):
        self._protect = protect
        self._unprotect = unprotect
        self._platform = sys.platform if platform is None else platform

    def available(self) -> bool:
        if self._protect is not None and self._unprotect is not None:
            return True
        if self._platform != 'win32':
            return False
        return hasattr(ctypes, 'windll') and hasattr(ctypes.windll, 'crypt32')

    def wrap_key(self, profile: str, key: bytes) -> str:
        if not self.available():
            raise VaultUnavailableError('DPAPI is not available')
        fn = self._protect or _dpapi_native_protect
        try:
            wrapped = fn(bytes(key), _dpapi_entropy(profile))
        except VaultError:
            raise
        except Exception as exc:
            raise VaultLockedError(f'DPAPI protect failed: {type(exc).__name__}') from exc
        if not isinstance(wrapped, (bytes, bytearray)) or not wrapped:
            raise VaultLockedError('DPAPI returned empty wrapped key')
        return _b64u_encode(bytes(wrapped))

    def unwrap_key(self, profile: str, wrapped: str) -> bytes:
        if not self.available():
            raise VaultUnavailableError('DPAPI is not available')
        blob = _b64u_decode(wrapped)
        fn = self._unprotect or _dpapi_native_unprotect
        try:
            key = fn(blob, _dpapi_entropy(profile))
        except VaultError:
            raise
        except Exception as exc:
            raise VaultKeyLostError(f'DPAPI unprotect failed: {type(exc).__name__}') from exc
        if not isinstance(key, (bytes, bytearray)) or len(key) != KEY_BYTES:
            raise VaultKeyLostError('DPAPI returned invalid key length')
        return bytes(key)


# macOS Security.framework status codes
_ERR_SEC_SUCCESS = 0
_ERR_SEC_DUPLICATE_ITEM = -25299
_ERR_SEC_ITEM_NOT_FOUND = -25300
_ERR_SEC_AUTH_FAILED = -25293
_ERR_SEC_USER_CANCELED = -128
_ERR_SEC_INTERACTION_NOT_ALLOWED = -25308
_ERR_SEC_NOT_AVAILABLE = -25291
_LOCKED_SEC_STATUSES = frozenset({
    _ERR_SEC_AUTH_FAILED,
    _ERR_SEC_USER_CANCELED,
    _ERR_SEC_INTERACTION_NOT_ALLOWED,
    _ERR_SEC_NOT_AVAILABLE,
})


_ASKS = threading.local()


@contextmanager
def may_ask():
    """Somebody has just pressed a button about the lock, so the system may show its own question.

    macOS knows an application by its signature. After an update it is another one for the keychain, and reading the key opens
    a question. At a start nobody waits for it, and the application would stand still behind it. So without this the key
    counts as locked, the servers stay in their file, and the page offers to try again.
    """
    before = getattr(_ASKS, 'now', False)
    _ASKS.now = True
    try:
        yield
    finally:
        _ASKS.now = before


class _MacSecurityCtypesApi:
    """Thin ctypes wrapper around Security.framework generic password calls."""

    _quiet = threading.Lock()                   # The switch counts for the whole process.

    def __init__(self):
        self._sec = ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
        self._cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')

        c_void_p = ctypes.c_void_p
        c_uint32 = ctypes.c_uint32
        c_int32 = ctypes.c_int32
        c_char_p = ctypes.c_char_p

        self._sec.SecKeychainFindGenericPassword.argtypes = [
            c_void_p, c_uint32, c_char_p, c_uint32, c_char_p,
            ctypes.POINTER(c_uint32), ctypes.POINTER(c_void_p), ctypes.POINTER(c_void_p),
        ]
        self._sec.SecKeychainFindGenericPassword.restype = c_int32

        self._sec.SecKeychainAddGenericPassword.argtypes = [
            c_void_p, c_uint32, c_char_p, c_uint32, c_char_p,
            c_uint32, c_void_p, ctypes.POINTER(c_void_p),
        ]
        self._sec.SecKeychainAddGenericPassword.restype = c_int32

        self._sec.SecKeychainItemModifyAttributesAndData.argtypes = [
            c_void_p, c_void_p, c_uint32, c_void_p,
        ]
        self._sec.SecKeychainItemModifyAttributesAndData.restype = c_int32

        self._sec.SecKeychainItemDelete.argtypes = [c_void_p]
        self._sec.SecKeychainItemDelete.restype = c_int32

        self._sec.SecKeychainItemFreeContent.argtypes = [c_void_p, c_void_p]
        self._sec.SecKeychainItemFreeContent.restype = c_int32

        self._sec.SecKeychainSetUserInteractionAllowed.argtypes = [ctypes.c_ubyte]
        self._sec.SecKeychainSetUserInteractionAllowed.restype = c_int32

        self._cf.CFRelease.argtypes = [c_void_p]
        self._cf.CFRelease.restype = None

    def find(self, service: bytes, account: bytes):
        if getattr(_ASKS, 'now', False):
            return self._find(service, account)
        with self._quiet:
            self._sec.SecKeychainSetUserInteractionAllowed(0)
            try:
                return self._find(service, account)
            finally:
                self._sec.SecKeychainSetUserInteractionAllowed(1)

    def _find(self, service: bytes, account: bytes):
        length = ctypes.c_uint32(0)
        data_ptr = ctypes.c_void_p()
        item_ref = ctypes.c_void_p()
        status = self._sec.SecKeychainFindGenericPassword(
            None, len(service), service, len(account), account,
            ctypes.byref(length), ctypes.byref(data_ptr), ctypes.byref(item_ref),
        )
        return status, length.value, data_ptr, item_ref

    def add(self, service: bytes, account: bytes, data: bytes):
        item_ref = ctypes.c_void_p()
        buf = ctypes.create_string_buffer(data, len(data))
        status = self._sec.SecKeychainAddGenericPassword(
            None, len(service), service, len(account), account,
            len(data), ctypes.cast(buf, ctypes.c_void_p), ctypes.byref(item_ref),
        )
        return status, item_ref

    def modify(self, item_ref, data: bytes):
        buf = ctypes.create_string_buffer(data, len(data))
        return self._sec.SecKeychainItemModifyAttributesAndData(
            item_ref, None, len(data), ctypes.cast(buf, ctypes.c_void_p),
        )

    def delete(self, item_ref):
        return self._sec.SecKeychainItemDelete(item_ref)

    def free_content(self, data_ptr):
        if data_ptr:
            self._sec.SecKeychainItemFreeContent(None, data_ptr)

    def release(self, item_ref):
        if item_ref:
            self._cf.CFRelease(item_ref)

    def read_bytes(self, data_ptr, length: int) -> bytes:
        return ctypes.string_at(data_ptr, length)


def _mac_status_error(status: int, action: str) -> VaultError:
    if status == _ERR_SEC_ITEM_NOT_FOUND:
        return VaultKeyLostError(f'macOS Keychain item not found during {action}')
    if status in _LOCKED_SEC_STATUSES:
        return VaultLockedError(f'macOS Keychain is locked or denied during {action} ({status})')
    return VaultLockedError(f'macOS Keychain error during {action} ({status})')


class MacKeychainBackend(KeyBackend):
    """macOS Keychain via Security.framework ctypes (never invokes `security` CLI)."""

    name = 'macos_keychain'

    def __init__(self, *, service: str = KEYCHAIN_SERVICE, api=None, platform=None):
        self.service = service
        self._api = api
        self._platform = sys.platform if platform is None else platform

    def available(self) -> bool:
        if self._api is not None:
            return True
        if self._platform != 'darwin':
            return False
        # Since macOS 11 the library itself is no file any more, so only its folder says that it is there.
        return Path('/System/Library/Frameworks/Security.framework').is_dir()

    def _client(self):
        if self._api is not None:
            return self._api
        if not self.available():
            raise VaultUnavailableError('macOS Keychain is not available')
        try:
            self._api = _MacSecurityCtypesApi()
        except (OSError, AttributeError) as exc:
            raise VaultUnavailableError('Security.framework could not be loaded') from exc
        return self._api

    @staticmethod
    def _account(profile: str) -> bytes:
        return f'vault:{profile}'.encode('ascii')

    def load_key(self, profile: str) -> bytes:
        api = self._client()
        service = self.service.encode('utf-8')
        account = self._account(profile)
        status, length, data_ptr, item_ref = api.find(service, account)
        try:
            if status != _ERR_SEC_SUCCESS:
                raise _mac_status_error(status, 'load')
            if not data_ptr or length <= 0:
                raise VaultKeyLostError('macOS Keychain returned empty vault key')
            raw = api.read_bytes(data_ptr, length)
        finally:
            if data_ptr:
                api.free_content(data_ptr)
            if item_ref:
                api.release(item_ref)
        if len(raw) != KEY_BYTES:
            raise VaultKeyLostError('macOS Keychain returned invalid vault key length')
        return bytes(raw)

    def store_key(self, profile: str, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            raise VaultCorruptError('invalid vault key length')
        api = self._client()
        service = self.service.encode('utf-8')
        account = self._account(profile)
        status, item_ref = api.add(service, account, bytes(key))
        try:
            if status == _ERR_SEC_SUCCESS:
                return
            if status != _ERR_SEC_DUPLICATE_ITEM:
                raise _mac_status_error(status, 'store')
        finally:
            if item_ref:
                api.release(item_ref)
        # Update existing item in place without deleting first.
        find_status, _length, data_ptr, existing_ref = api.find(service, account)
        try:
            if find_status != _ERR_SEC_SUCCESS:
                raise _mac_status_error(find_status, 'update-find')
            mod_status = api.modify(existing_ref, bytes(key))
            if mod_status != _ERR_SEC_SUCCESS:
                raise _mac_status_error(mod_status, 'update')
        finally:
            if data_ptr:
                api.free_content(data_ptr)
            if existing_ref:
                api.release(existing_ref)

    def delete_key(self, profile: str) -> bool:
        api = self._client()
        service = self.service.encode('utf-8')
        account = self._account(profile)
        status, _length, data_ptr, item_ref = api.find(service, account)
        try:
            if status == _ERR_SEC_ITEM_NOT_FOUND:
                return False
            if status != _ERR_SEC_SUCCESS:
                raise _mac_status_error(status, 'delete-find')
            del_status = api.delete(item_ref)
            if del_status == _ERR_SEC_ITEM_NOT_FOUND:
                return False
            if del_status != _ERR_SEC_SUCCESS:
                raise _mac_status_error(del_status, 'delete')
            return True
        finally:
            if data_ptr:
                api.free_content(data_ptr)
            if item_ref:
                api.release(item_ref)


def _import_linux_keyring():
    try:
        import keyring
        backend = keyring.get_keyring()
        for candidate in getattr(backend, 'backends', [backend]):
            if type(candidate).__module__ in _SYSTEM_KEYRING_MODULES and candidate.priority > 0:
                return candidate
    except Exception:
        return None
    return None


class LinuxSecretServiceBackend(KeyBackend):
    """Linux Secret Service via `secret-tool` (stdin only) or system `keyring`."""

    name = 'linux_secret_service'

    def __init__(self, *, service: str = KEYCHAIN_SERVICE, runner=None, which=None,
                 environ=None, keyring_backend=None, platform=None):
        self.service = service
        self._runner = runner
        self._which = shutil.which if which is None else which
        self._environ = os.environ if environ is None else environ
        self._keyring_backend = keyring_backend
        self._platform = sys.platform if platform is None else platform

    def _has_secret_tool(self) -> bool:
        if self._platform != 'linux' and self._runner is None:
            return False
        if not self._environ.get('DBUS_SESSION_BUS_ADDRESS'):
            return False
        return bool(self._which('secret-tool'))

    def _keyring(self):
        if self._keyring_backend is not None:
            module = type(self._keyring_backend).__module__
            priority = getattr(self._keyring_backend, 'priority', 1)
            if module in _SYSTEM_KEYRING_MODULES and priority > 0:
                return self._keyring_backend
            return None
        if self._platform != 'linux':
            return None
        return _import_linux_keyring()

    def available(self) -> bool:
        return self._has_secret_tool() or self._keyring() is not None

    @staticmethod
    def _account(profile: str) -> str:
        return f'vault:{profile}'

    def _run(self, args, *, input_text: str | None = None):
        runner = self._runner or subprocess.run
        return runner(
            args,
            input=input_text,
            text=True,
            capture_output=True,
            timeout=15,
            check=False,
        )

    def load_key(self, profile: str) -> bytes:
        account = self._account(profile)
        if self._has_secret_tool():
            try:
                proc = self._run(['secret-tool', 'lookup', 'service', self.service, 'account', account])
            except (OSError, subprocess.SubprocessError) as exc:
                raise VaultLockedError(f'secret-tool lookup failed: {type(exc).__name__}') from exc
            if proc.returncode == 0 and proc.stdout.strip():
                raw = _b64u_decode(proc.stdout.strip())
                if len(raw) != KEY_BYTES:
                    raise VaultKeyLostError('Secret Service returned invalid key length')
                return raw
            stderr = (proc.stderr or '').lower()
            if 'locked' in stderr or 'denied' in stderr or 'cancel' in stderr or 'dbus' in stderr:
                raise VaultLockedError('Secret Service is locked or unavailable')
            raise VaultKeyLostError('Secret Service key not found')
        kr = self._keyring()
        if kr is None:
            raise VaultUnavailableError('Linux Secret Service is not available')
        try:
            stored = kr.get_password(self.service, account)
        except Exception as exc:
            raise VaultLockedError(f'Secret Service read failed: {type(exc).__name__}') from exc
        if not stored:
            raise VaultKeyLostError('Secret Service key not found')
        raw = _b64u_decode(stored.strip())
        if len(raw) != KEY_BYTES:
            raise VaultKeyLostError('Secret Service returned invalid key length')
        return raw

    def store_key(self, profile: str, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            raise VaultCorruptError('invalid vault key length')
        account = self._account(profile)
        encoded = _b64u_encode(bytes(key))
        if self._has_secret_tool():
            try:
                # Secret travels over stdin only, never in argv.
                proc = self._run(
                    ['secret-tool', 'store', '--label=Proxy Workbench Vault',
                     'service', self.service, 'account', account],
                    input_text=encoded,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise VaultLockedError(f'secret-tool store failed: {type(exc).__name__}') from exc
            if proc.returncode != 0:
                raise VaultLockedError('Secret Service refused to store the vault key')
            return
        kr = self._keyring()
        if kr is None:
            raise VaultUnavailableError('Linux Secret Service is not available')
        try:
            kr.set_password(self.service, account, encoded)
        except Exception as exc:
            raise VaultLockedError(f'Secret Service write failed: {type(exc).__name__}') from exc

    def delete_key(self, profile: str) -> bool:
        account = self._account(profile)
        if self._has_secret_tool():
            try:
                proc = self._run(['secret-tool', 'clear', 'service', self.service, 'account', account])
            except (OSError, subprocess.SubprocessError) as exc:
                raise VaultLockedError(f'secret-tool clear failed: {type(exc).__name__}') from exc
            return proc.returncode == 0
        kr = self._keyring()
        if kr is None:
            return False
        try:
            kr.delete_password(self.service, account)
            return True
        except Exception:
            return False


class MemoryBackend(KeyBackend):
    """In-memory backend for tests; never touches any OS secret store."""

    name = 'memory'

    def __init__(self, *, uses_wrapped_key: bool = False):
        self.uses_wrapped_key = uses_wrapped_key
        self._keys: dict[str, bytes] = {}
        self._locked = False
        self._lock = threading.RLock()

    def available(self) -> bool:
        return True

    def lock(self):
        with self._lock:
            self._locked = True

    def unlock(self):
        with self._lock:
            self._locked = False

    def lose_key(self, profile: str):
        with self._lock:
            self._keys.pop(profile, None)

    def clear(self):
        with self._lock:
            self._keys.clear()

    def load_key(self, profile: str) -> bytes:
        with self._lock:
            if self._locked:
                raise VaultLockedError('memory backend is locked')
            if profile not in self._keys:
                raise VaultKeyLostError('memory backend key not found')
            return self._keys[profile]

    def store_key(self, profile: str, key: bytes) -> None:
        with self._lock:
            if self._locked:
                raise VaultLockedError('memory backend is locked')
            if len(key) != KEY_BYTES:
                raise VaultCorruptError('invalid vault key length')
            self._keys[profile] = bytes(key)

    def delete_key(self, profile: str) -> bool:
        with self._lock:
            if self._locked:
                raise VaultLockedError('memory backend is locked')
            return self._keys.pop(profile, None) is not None

    def wrap_key(self, profile: str, key: bytes) -> str:
        with self._lock:
            if self._locked:
                raise VaultLockedError('memory backend is locked')
            if len(key) != KEY_BYTES:
                raise VaultCorruptError('invalid vault key length')
            master = self._keys.setdefault(profile, secrets.token_bytes(KEY_BYTES))
            nonce = secrets.token_bytes(NONCE_BYTES)
            ct = _aesgcm(master).encrypt(nonce, bytes(key), _dpapi_entropy(profile))
            return _b64u_encode(nonce + ct)

    def unwrap_key(self, profile: str, wrapped: str) -> bytes:
        with self._lock:
            if self._locked:
                raise VaultLockedError('memory backend is locked')
            master = self._keys.get(profile)
            if master is None:
                raise VaultKeyLostError('memory wrap key not found')
            blob = _b64u_decode(wrapped)
            if len(blob) < NONCE_BYTES + 16:
                raise VaultKeyLostError('wrapped key truncated')
            try:
                key = _aesgcm(master).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], _dpapi_entropy(profile))
            except Exception as exc:
                raise VaultKeyLostError('wrapped key decryption failed') from exc
            if len(key) != KEY_BYTES:
                raise VaultKeyLostError('wrapped key has invalid length')
            return key


def detect_backend(*, platform=None) -> KeyBackend | None:
    """Return the native OS secret store for this platform, or None."""
    if _BACKEND_OVERRIDE is not None:
        return _BACKEND_OVERRIDE
    target = sys.platform if platform is None else platform
    candidates = {
        'win32': (DpapiBackend,),
        'darwin': (MacKeychainBackend,),
        'linux': (LinuxSecretServiceBackend,),
    }.get(target, ())
    for cls in candidates:
        backend = cls(platform=target)
        if backend.available():
            return backend
    return None


# ---------------------------------------------------------------------------
# ProfileVault
# ---------------------------------------------------------------------------

class ProfileVault:
    """Coordinates opt-in OS-backed sealing for one Proxy Workbench data folder."""

    def __init__(self, data_dir, *, backend: KeyBackend | None = None):
        self.data_dir = Path(data_dir)
        self.state_path = self.data_dir / STATE_FILE
        self._explicit_backend = backend
        self._cached_profile: str | None = None
        self._cached_key: bytes | None = None
        self._lock = threading.RLock()

    def close(self):
        with self._lock:
            self._cached_profile = None
            self._cached_key = None

    def _read_state(self) -> dict | None:
        try:
            # Whoever takes a state that is held for a moment for none writes the keys in plain sight.
            fd = patiently(lambda: os.open(
                self.state_path,
                os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0),
            ))
            with os.fdopen(fd, 'rb') as stream:
                raw = stream.read(16 * 1024 + 1)
            if len(raw) > 16 * 1024:
                return None
            data = json.loads(raw.decode('utf-8'))
            if (type(data) is not dict or data.get('enabled') is not True
                    or not _PROFILE_RE.fullmatch(str(data.get('profile', '')))
                    or not isinstance(data.get('backend'), str)):
                return None
            return data
        except FileNotFoundError:
            return None
        except (OSError, ValueError, UnicodeError):
            return None

    def _backend(self, expected_name: str | None = None) -> KeyBackend | None:
        if self._explicit_backend is not None:
            return self._explicit_backend
        detected = detect_backend()
        if expected_name and detected is not None and detected.name != expected_name:
            return None
        return detected

    def _require_backend(self, expected_name: str | None = None) -> KeyBackend:
        backend = self._backend(expected_name)
        if backend is None or not backend.available():
            raise VaultUnavailableError('OS secret store is not available on this computer')
        return backend

    def is_enabled(self) -> bool:
        """True only when the user explicitly enabled the lock for this profile."""
        return self._read_state() is not None

    def _read_raw(self, path: Path) -> bytes:
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(MAX_SEALED_BYTES + 1)
        if len(raw) > MAX_SEALED_BYTES:
            raise VaultCorruptError('file exceeds maximum sealed size')
        return raw

    def _profile_key_and_wrap(self) -> tuple[str, str, bytes, str | None]:
        state = self._read_state()
        if state is None:
            raise VaultUnavailableError('vault is not enabled')
        profile = state['profile']
        backend_name = state['backend']
        wrapped = state.get('wrapped_key') if isinstance(state.get('wrapped_key'), str) else None
        with self._lock:
            if self._cached_profile == profile and self._cached_key is not None:
                return profile, backend_name, self._cached_key, wrapped
        backend = self._require_backend(backend_name)
        if backend.uses_wrapped_key:
            if not wrapped:
                raise VaultKeyLostError('wrapped vault key is missing from state file')
            key = backend.unwrap_key(profile, wrapped)
        else:
            key = backend.load_key(profile)
        with self._lock:
            self._cached_profile = profile
            self._cached_key = key
        return profile, backend_name, key, wrapped

    def seal_bytes(self, raw: bytes, *, item: str) -> bytes:
        """Seal bytes for `item` using this profile's active vault key."""
        profile, backend_name, key, wrapped = self._profile_key_and_wrap()
        return _encode_envelope(bytes(raw), key, backend=backend_name, profile=profile,
                                item=item, wrapped_key=wrapped)

    def unseal_bytes(self, raw: bytes, *, item: str | None = None) -> bytes:
        """Return plaintext bytes. Plain (unsealed) input passes through unchanged."""
        if not is_sealed(raw):
            return bytes(raw)
        header, aad, nonce, ciphertext = _parse_envelope(raw)
        if item is not None and header['item'] != item:
            raise VaultCorruptError('sealed item name mismatch')
        profile = header['profile']
        backend_name = header['backend']
        wrapped = header.get('wrapped_key') if isinstance(header.get('wrapped_key'), str) else None
        with self._lock:
            key = self._cached_key if self._cached_profile == profile else None
        if key is None:
            backend = self._require_backend(backend_name)
            if backend.uses_wrapped_key or wrapped is not None:
                if not wrapped:
                    raise VaultKeyLostError('wrapped vault key is missing')
                key = backend.unwrap_key(profile, wrapped)
            else:
                key = backend.load_key(profile)
            with self._lock:
                self._cached_profile = profile
                self._cached_key = key
        try:
            return _aesgcm(key).decrypt(nonce, ciphertext, aad)
        except Exception as exc:
            raise VaultCorruptError('sealed file integrity check failed') from exc

    def _existing_protected(self) -> list[tuple[str, str, Path]]:
        found = []
        for item, rel in PROTECTED_FILES:
            path = self.data_dir / rel
            if path.is_file() and not path.is_symlink():
                found.append((item, rel, path))
        return found

    def enable(self) -> dict:
        """Opt in: generate a profile key, seal existing secret files, and save state."""
        existing_state = self._read_state()
        backend = self._require_backend(existing_state['backend'] if existing_state else None)
        if existing_state is not None:
            return self.status(probe=True)

        profile = secrets.token_hex(16)
        key = secrets.token_bytes(KEY_BYTES)
        wrapped = None
        stored = False
        if backend.uses_wrapped_key:
            wrapped = backend.wrap_key(profile, key)
        else:
            backend.store_key(profile, key)
            stored = True

        originals: list[tuple[Path, bytes]] = []
        try:
            with self._lock:
                self._cached_profile = profile
                self._cached_key = key
            for item, _rel, path in self._existing_protected():
                raw = self._read_raw(path)
                if is_sealed(raw):
                    continue
                sealed = _encode_envelope(raw, key, backend=backend.name, profile=profile,
                                          item=item, wrapped_key=wrapped)
                # Verify roundtrip in memory before replacing the file on disk.
                if self.unseal_bytes(sealed, item=item) != raw:
                    raise VaultError('vault verification failed', code='vault_storage')
                originals.append((path, raw))
                atomic_write_private(path, sealed, dir_mode=0o700, file_mode=0o600)
            state_doc = {'v': ENVELOPE_VERSION, 'enabled': True, 'backend': backend.name, 'profile': profile}
            if wrapped is not None:
                state_doc['wrapped_key'] = wrapped
            ensure_private_dir(self.data_dir, 0o700)
            atomic_write_private(
                self.state_path,
                json.dumps(state_doc, sort_keys=True, separators=(',', ':')).encode('utf-8'),
                dir_mode=0o700,
                file_mode=0o600,
            )
        except BaseException:
            for path, raw in reversed(originals):
                with suppress(OSError):
                    atomic_write_private(path, raw, dir_mode=0o700, file_mode=0o600)
            if stored:
                with suppress(VaultError, OSError):
                    backend.delete_key(profile)
            self.close()
            raise
        return self.status(probe=True)

    def disable(self) -> dict:
        """Decrypt all sealed files back to owner-only plaintext and drop the OS key."""
        state = self._read_state()
        sealed_entries: list[tuple[str, str, Path, bytes]] = []
        for item, rel, path in self._existing_protected():
            raw = self._read_raw(path)
            if is_sealed(raw):
                sealed_entries.append((item, rel, path, raw))

        if state is None and not sealed_entries:
            self.close()
            return self.status(probe=False)

        # Decrypt everything in memory first so a locked/lost key never mutates disk.
        decrypted: list[tuple[Path, bytes]] = []
        for item, _rel, path, raw in sealed_entries:
            decrypted.append((path, self.unseal_bytes(raw, item=item)))

        for path, plaintext in decrypted:
            atomic_write_private(path, plaintext, dir_mode=0o700, file_mode=0o600)

        if state is not None:
            backend = self._backend(state['backend'])
            if backend is not None and not backend.uses_wrapped_key:
                with suppress(VaultError, OSError):
                    backend.delete_key(state['profile'])
        with suppress(FileNotFoundError):
            patiently(lambda: self.state_path.unlink(missing_ok=True), BRIEF)
        self.close()
        return self.status(probe=False)

    def reset(self) -> dict:
        """Move unreadable sealed files aside safely (never deleted) and turn lock off.

        A file that can still be read goes back to plain text, as `disable` does it. The OS key stays as long as a file
        needs it: the store may only be locked today, and without the key nobody ever reads that file again.
        """
        state = self._read_state()
        moved_aside: list[str] = []
        for item, rel, path in self._existing_protected():
            try:
                raw = self._read_raw(path)
            except (OSError, VaultError):
                continue
            if not is_sealed(raw):
                continue
            with suppress(VaultError):
                atomic_write_private(path, self.unseal_bytes(raw, item=item), dir_mode=0o700, file_mode=0o600)
                continue
            aside = path.with_name(f'{path.stem}.locked-{secrets.token_hex(4)}.vault')
            patiently(lambda: os.replace(path, aside), BRIEF)
            restrict_path(aside, 0o600)
            moved_aside.append(str(aside.relative_to(self.data_dir)))

        if state is not None and not moved_aside:
            backend = self._backend(state['backend'])
            if backend is not None and not backend.uses_wrapped_key:
                with suppress(VaultError, OSError):
                    backend.delete_key(state['profile'])
        with suppress(FileNotFoundError):
            patiently(lambda: self.state_path.unlink(missing_ok=True), BRIEF)
        self.close()
        return dict(self.status(probe=False), moved_aside=moved_aside)

    def forget_key(self) -> tuple[int, int]:
        """Remove this profile's OS key for 'Erase everything'. Returns `(deleted, left)`."""
        state = self._read_state()
        if state is None:
            return 0, 0
        backend = self._backend(state['backend'])
        if backend is None:
            return 0, 1
        if backend.uses_wrapped_key:
            return 0, 0
        try:
            backend.delete_key(state['profile'])
        except VaultError:
            return 0, 1
        # Verify the key is really gone.
        self.close()
        try:
            backend.load_key(state['profile'])
            return 0, 1
        except VaultKeyLostError:
            return 1, 0
        except VaultError:
            return 0, 1

    def keychain_reference(self) -> tuple[str, str] | None:
        """Return `(service, account)` if an OS keychain key is registered for this profile."""
        state = self._read_state()
        if state is None:
            return None
        if state['backend'] == 'dpapi':
            return None
        return (KEYCHAIN_SERVICE, f'vault:{state["profile"]}')

    def status(self, *, probe: bool = False) -> dict:
        """Report vault status. Never prompts the OS keychain unless `probe=True`."""
        state = self._read_state()
        available_backend = self._backend()
        existing = self._existing_protected()
        sealed_files = []
        for _item, rel, path in existing:
            with suppress(OSError):
                fd = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
                with os.fdopen(fd, 'rb') as stream:
                    head = stream.read(len(MAGIC))
                if head == MAGIC:
                    sealed_files.append(rel)

        enabled = state is not None
        backend_name = state['backend'] if state is not None else None
        avail = available_backend is not None and available_backend.available()
        avail_name = available_backend.name if avail else None

        if not enabled and not sealed_files:
            lock_state = 'off'
        elif not avail and (state is None or self._backend(state['backend']) is None):
            lock_state = 'unavailable'
        elif probe:
            try:
                if sealed_files:
                    rel = sealed_files[0]
                    item = next(i for i, r, _ in existing if r == rel)
                    self.unseal_bytes(self._read_raw(self.data_dir / rel), item=item)
                elif enabled:
                    self._profile_key_and_wrap()
                lock_state = 'ok'
            except VaultLockedError:
                lock_state = 'locked'
            except VaultKeyLostError:
                lock_state = 'key_lost'
            except VaultError:
                lock_state = 'corrupt'
        else:
            lock_state = 'ok'

        return {
            'enabled': enabled,
            'backend': backend_name,
            'available': avail,
            'available_backend': avail_name,
            'state': lock_state,
            'sealed_files': sealed_files,
            'protected_files': [rel for _item, rel, _path in existing],
        }


__all__ = [
    'ENVELOPE_VERSION',
    'KEYCHAIN_SERVICE',
    'KEY_BYTES',
    'MAGIC',
    'MAX_HEADER_BYTES',
    'MAX_SEALED_BYTES',
    'NONCE_BYTES',
    'PROTECTED_FILES',
    'STATE_FILE',
    'DpapiBackend',
    'KeyBackend',
    'LinuxSecretServiceBackend',
    'MacKeychainBackend',
    'MemoryBackend',
    'ProfileVault',
    'VaultCorruptError',
    'VaultError',
    'VaultKeyLostError',
    'VaultLockedError',
    'VaultUnavailableError',
    'atomic_write_private',
    'detect_backend',
    'disable_core_dumps',
    'ensure_private_dir',
    'is_sealed',
    'redact_record',
    'restrict_path',
]
