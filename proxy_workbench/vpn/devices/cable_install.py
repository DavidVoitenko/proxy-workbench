"""Install Workbench VPN on an Android phone over USB cable.

Reuses the local Android SDK discovery conventions and mobile_install safety
rules (no silent adb download, no uninstall, no downgrade, no wireless ADB),
and verifies APK Signature Scheme v2/v3 signatures in pure Python against the
pinned release certificate.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from proxy_workbench.base import branding
from proxy_workbench.delivery import offline_delivery
from proxy_workbench.unblock.nodes.model import UnblockError
from . import mobile_install, mobile_kit


PACKAGE_ID = 'org.proxyworkbench.vpn'
MAIN_ACTIVITY = 'org.proxyworkbench.vpn/.MainActivity'
MIN_SDK = 26                     # Android 8
V3_SDK = 28                      # Android 9 is the first that reads this kind of signature, Android 8 reads the older one
# Matches native/android-vpn/release/certificate.sha256.
ANDROID_CERT_SHA256 = '3ed7510d0b2e2af22d72f6940f709210cb58ca39e4b594cba25ffcf553f8445d'
PLATFORM_TOOLS_URL = 'https://developer.android.com/tools/releases/platform-tools'
ABI_TO_KIND = {
    'arm64-v8a': 'arm64',
    'armeabi-v7a': 'armv7',
    'x86_64': 'x86_64',
}

_VERSION_RE = re.compile(r'([1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})')
_ADB_VERSION_RE = re.compile(r'Android Debug Bridge version 1\.0\.([0-9]+)\b')
_TRANSPORT_RE = re.compile(r'transport_id:([1-9][0-9]{0,18})')
_DEVPATH_RE = re.compile(r'usb:[A-Za-z0-9./:_-]{1,180}')
_PACKAGE_LINE_RE = re.compile(r'package:([A-Za-z0-9_.]+)\s+versionCode:([0-9]{1,19})')
_HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

_SIG_BLOCK_MAGIC = b'APK Sig Block 42'
_SIG_V2_ID = 0x7109871a
_SIG_V3_ID = 0xf05368c0
_SIG_V31_ID = 0x1b93ad61
_STRIPPING_ATTR_ID = 0x3ba06f8c
_CHUNK_SIZE = 1024 * 1024
_MAX_APK = mobile_kit.MAX_APK
_MIN_ADB_PROTOCOL = 40

# Supported APK Signature Scheme v2/v3 algorithms: (digest_kind, verify_kind).
_ALGORITHMS = {
    0x0101: ('sha256', 'rsa_pss'),
    0x0102: ('sha512', 'rsa_pss'),
    0x0103: ('sha256', 'rsa_pkcs1'),
    0x0104: ('sha512', 'rsa_pkcs1'),
    0x0201: ('sha256', 'ecdsa'),
    0x0202: ('sha512', 'ecdsa'),
}


@dataclass(frozen=True)
class CablePlan:
    serial: str
    transport: str
    fingerprint: str
    abi: str
    apk_name: str
    version: str
    target_version_code: int
    installed_version_code: int | None
    adb_path: Path
    adb_stamp: tuple
    protocol: int
    sdk: int = 29

    @property
    def action(self) -> str:
        return 'install' if self.installed_version_code is None else 'update'

    @property
    def signature(self) -> tuple:
        return (self.serial, self.transport, self.fingerprint, self.abi, self.apk_name,
                self.version, self.target_version_code, self.installed_version_code,
                str(self.adb_path), self.adb_stamp, self.protocol, self.sdk)


@dataclass(frozen=True)
class ProbeResult:
    state: str
    code: str | None = None
    model: str | None = None
    android_version: str | None = None
    sdk_int: int | None = None
    abi: str | None = None
    apk_name: str | None = None
    version: str | None = None
    action: str | None = None
    installed_version_code: int | None = None
    target_version_code: int | None = None
    newer: bool | None = None
    count: int | None = None
    download_url: str | None = None
    plan: CablePlan | None = None

    def public(self) -> dict:
        data = {'state': self.state}
        for key in ('code', 'model', 'android_version', 'sdk_int', 'abi', 'apk_name',
                    'version', 'action', 'installed_version_code', 'target_version_code',
                    'newer', 'count', 'download_url'):
            value = getattr(self, key)
            if value is not None:
                data[key] = value
        return data


def version_code(version: str) -> int:
    match = _VERSION_RE.fullmatch(version or '')
    if not match:
        raise UnblockError('invalid_release')
    major, minor, patch = (int(part) for part in match.groups())
    code = major * 1_000_000 + minor * 1000 + patch
    if code > 2_100_000_000:
        raise UnblockError('invalid_release')
    return code


def apk_name(version: str, abi: str) -> str:
    if abi not in ABI_TO_KIND:
        raise UnblockError('unsupported_abi')
    version_code(version)
    return f'workbench-vpn-{version}-android-{ABI_TO_KIND[abi]}.apk'


def pick_abi(abilist: str) -> str | None:
    for item in (abilist or '').split(','):
        abi = item.strip()
        if abi in ABI_TO_KIND:
            return abi
    return None


def _hash_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sanitize_text(text: str, limit: int = 80) -> str:
    cleaned = ' '.join(ch for ch in (text or '') if ch.isprintable()).strip()
    return cleaned[:limit]


# --- Pure-Python APK Signature Scheme v2 / v3 verification --------------------

def _read_u32_lp(buf: bytes | memoryview, pos: int, end: int) -> tuple[memoryview, int]:
    if pos + 4 > end:
        raise UnblockError('apk_signature_failed')
    (length,) = struct.unpack_from('<I', buf, pos)
    pos += 4
    if pos + length > end:
        raise UnblockError('apk_signature_failed')
    return memoryview(buf)[pos:pos + length], pos + length


def _iter_u32_lp(buf: memoryview) -> list[memoryview]:
    items, pos, end = [], 0, len(buf)
    while pos < end:
        item, pos = _read_u32_lp(buf, pos, end)
        items.append(item)
    return items


def _find_zip_sections(raw: bytes) -> tuple[int, int, int]:
    """Return (sig_block_offset, cd_offset, eocd_offset)."""
    size = len(raw)
    if not 22 <= size <= _MAX_APK or raw[:4] != b'PK\x03\x04':
        raise UnblockError('invalid_apk')
    search_start = max(0, size - 65557)
    rel = raw.rfind(b'PK\x05\x06', search_start)
    if rel < 0 or size - rel < 22:
        raise UnblockError('invalid_apk')
    eocd = rel
    disk, start, count, total, cd_size, cd_offset, comment_len = struct.unpack_from('<4H2LH', raw, eocd + 4)
    if (disk or start or count != total or not 1 <= count < 65535
            or cd_offset + cd_size != eocd or size - eocd != 22 + comment_len
            or (eocd >= 20 and raw[eocd - 20:eocd - 16] == b'PK\x06\x07')):
        raise UnblockError('invalid_apk')
    # APK Signing Block ends immediately before Central Directory.
    if cd_offset < 24 or raw[cd_offset - 16:cd_offset] != _SIG_BLOCK_MAGIC:
        raise UnblockError('apk_signature_failed')
    (block_size_tail,) = struct.unpack_from('<Q', raw, cd_offset - 24)
    if block_size_tail < 24:
        raise UnblockError('apk_signature_failed')
    total_block = block_size_tail + 8
    sig_offset = cd_offset - total_block
    if sig_offset < 0:
        raise UnblockError('apk_signature_failed')
    (block_size_head,) = struct.unpack_from('<Q', raw, sig_offset)
    if block_size_head != block_size_tail:
        raise UnblockError('apk_signature_failed')
    return sig_offset, cd_offset, eocd


def _parse_sig_block_pairs(raw: bytes, sig_offset: int, cd_offset: int) -> dict[int, bytes]:
    pairs: dict[int, bytes] = {}
    pos = sig_offset + 8
    end = cd_offset - 24
    while pos < end:
        if pos + 8 > end:
            raise UnblockError('apk_signature_failed')
        (entry_len,) = struct.unpack_from('<Q', raw, pos)
        pos += 8
        if entry_len < 4 or pos + entry_len > end:
            raise UnblockError('apk_signature_failed')
        (pair_id,) = struct.unpack_from('<I', raw, pos)
        if pair_id in pairs:
            raise UnblockError('apk_signature_failed')
        pairs[pair_id] = raw[pos + 4:pos + entry_len]
        pos += entry_len
    return pairs


def _chunked_digest(sections: tuple[bytes | memoryview, ...], kind: str) -> bytes:
    """APK Signature Scheme v2/v3 chunked Merkle digest over the three ZIP sections."""
    new_hash = hashlib.sha256 if kind == 'sha256' else hashlib.sha512
    digests = bytearray()
    chunks = 0
    for section in sections:
        view = memoryview(section)
        offset = 0
        length = len(view)
        while offset < length:
            part = view[offset:offset + _CHUNK_SIZE]
            h = new_hash()
            h.update(b'\xa5')
            h.update(struct.pack('<I', len(part)))
            h.update(part)
            digests.extend(h.digest())
            chunks += 1
            offset += len(part)
    top = new_hash()
    top.update(b'\x5a')
    top.update(struct.pack('<I', chunks))
    top.update(digests)
    return top.digest()


def _verify_signature_over_signed_data(pub_key, sig_bytes: bytes, signed_data: bytes, digest_kind: str,
                                       verify_kind: str) -> bool:
    hash_alg = hashes.SHA256() if digest_kind == 'sha256' else hashes.SHA512()
    try:
        if verify_kind == 'rsa_pss':
            if not isinstance(pub_key, rsa.RSAPublicKey):
                return False
            salt_len = 32 if digest_kind == 'sha256' else 64
            pub_key.verify(sig_bytes, signed_data,
                           padding.PSS(mgf=padding.MGF1(hash_alg), salt_length=salt_len), hash_alg)
            return True
        if verify_kind == 'rsa_pkcs1':
            if not isinstance(pub_key, rsa.RSAPublicKey):
                return False
            pub_key.verify(sig_bytes, signed_data, padding.PKCS1v15(), hash_alg)
            return True
        if verify_kind == 'ecdsa':
            if not isinstance(pub_key, ec.EllipticCurvePublicKey):
                return False
            pub_key.verify(sig_bytes, signed_data, ec.ECDSA(hash_alg))
            return True
    except (InvalidSignature, ValueError, TypeError):
        return False
    return False


def _check_scheme_block(block: bytes, sections: tuple[bytes | memoryview, ...], expected_cert: str,
                        *, is_v3: bool) -> bool:
    """Verify one v2 or v3 signing block. Returns True if v2 asks for v3 stripping protection."""
    signers_outer = _iter_u32_lp(memoryview(block))
    if len(signers_outer) != 1:
        raise UnblockError('apk_signature_failed')
    signers = _iter_u32_lp(signers_outer[0])
    if len(signers) != 1:
        raise UnblockError('apk_signature_failed')

    signer = signers[0]
    pos, end = 0, len(signer)
    signed_data, pos = _read_u32_lp(signer, pos, end)
    outer_min = outer_max = None
    if is_v3:
        if pos + 8 > end:
            raise UnblockError('apk_signature_failed')
        outer_min, outer_max = struct.unpack_from('<II', signer, pos)
        pos += 8
    signatures_buf, pos = _read_u32_lp(signer, pos, end)
    public_key_buf, pos = _read_u32_lp(signer, pos, end)
    if pos != end:
        raise UnblockError('apk_signature_failed')

    # Parse signed_data fields.
    sd_pos, sd_end = 0, len(signed_data)
    digests_buf, sd_pos = _read_u32_lp(signed_data, sd_pos, sd_end)
    certs_buf, sd_pos = _read_u32_lp(signed_data, sd_pos, sd_end)
    if is_v3:
        if sd_pos + 8 > sd_end:
            raise UnblockError('apk_signature_failed')
        inner_min, inner_max = struct.unpack_from('<II', signed_data, sd_pos)
        sd_pos += 8
        if (inner_min != outer_min or inner_max != outer_max
                or not inner_min <= V3_SDK <= inner_max):
            raise UnblockError('apk_signature_failed')
    attrs_buf, sd_pos = _read_u32_lp(signed_data, sd_pos, sd_end)
    if sd_pos != sd_end:
        raise UnblockError('apk_signature_failed')

    certs = _iter_u32_lp(certs_buf)
    if not certs:
        raise UnblockError('apk_signature_failed')
    cert_der = bytes(certs[0])
    if not hmac.compare_digest(_hash_bytes(cert_der), expected_cert):
        raise UnblockError('signer_mismatch')
    try:
        cert = x509.load_der_x509_certificate(cert_der)
        pub_key = cert.public_key()
        spki = pub_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    except (ValueError, TypeError):
        raise UnblockError('apk_signature_failed') from None
    if not hmac.compare_digest(spki, bytes(public_key_buf)):
        raise UnblockError('apk_signature_failed')

    # Map algorithm_id -> digest bytes.
    digests: dict[int, bytes] = {}
    for entry in _iter_u32_lp(digests_buf):
        if len(entry) < 8:
            raise UnblockError('apk_signature_failed')
        (alg_id,) = struct.unpack_from('<I', entry, 0)
        digest_bytes, e_pos = _read_u32_lp(entry, 4, len(entry))
        if e_pos != len(entry):
            raise UnblockError('apk_signature_failed')
        digests[alg_id] = bytes(digest_bytes)

    # Check stripping protection attribute in v2 (attr 0x3ba06f8c with uint32 value 3).
    needs_v3 = False
    for attr in _iter_u32_lp(attrs_buf):
        if len(attr) < 4:
            raise UnblockError('apk_signature_failed')
        (attr_id,) = struct.unpack_from('<I', attr, 0)
        if not is_v3 and attr_id == _STRIPPING_ATTR_ID and len(attr) == 8:
            (target_scheme,) = struct.unpack_from('<I', attr, 4)
            if target_scheme == 3:
                needs_v3 = True

    signed_bytes = bytes(signed_data)
    computed: dict[str, bytes] = {}
    verified = False
    for sig_entry in _iter_u32_lp(signatures_buf):
        if len(sig_entry) < 8:
            raise UnblockError('apk_signature_failed')
        (alg_id,) = struct.unpack_from('<I', sig_entry, 0)
        sig_bytes_view, s_pos = _read_u32_lp(sig_entry, 4, len(sig_entry))
        if s_pos != len(sig_entry):
            raise UnblockError('apk_signature_failed')
        spec = _ALGORITHMS.get(alg_id)
        if spec is None or alg_id not in digests:
            continue
        digest_kind, verify_kind = spec
        if not _verify_signature_over_signed_data(pub_key, bytes(sig_bytes_view), signed_bytes,
                                                  digest_kind, verify_kind):
            raise UnblockError('apk_signature_failed')
        if digest_kind not in computed:
            computed[digest_kind] = _chunked_digest(sections, digest_kind)
        if not hmac.compare_digest(digests[alg_id], computed[digest_kind]):
            raise UnblockError('apk_signature_failed')
        verified = True

    if not verified:
        raise UnblockError('apk_signature_failed')
    return needs_v3


def verify_apk_bytes(raw: bytes, *, abi: str, expected_cert_sha256: str | None = None) -> None:
    """Verify APK ZIP structure, required ABI library, and v2/v3 signing certificate."""
    if abi not in ABI_TO_KIND:
        raise UnblockError('unsupported_abi')
    if expected_cert_sha256 is None:
        expected_cert_sha256 = ANDROID_CERT_SHA256
    expected = expected_cert_sha256.strip().lower()
    if not re.fullmatch(r'[a-f0-9]{64}', expected):
        raise UnblockError('apk_signature_failed')
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise UnblockError('invalid_apk')
    data = bytes(raw)
    sig_offset, cd_offset, eocd_offset = _find_zip_sections(data)

    needed_lib = f'lib/{abi}/libowned.so'
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            if not names:
                raise UnblockError('invalid_apk')
            for name in names:
                if name.startswith('/') or '\\' in name or '..' in name.split('/'):
                    raise UnblockError('invalid_apk')
            if 'AndroidManifest.xml' not in names or needed_lib not in names:
                raise UnblockError('invalid_apk')
    except UnblockError:
        raise
    except (zipfile.BadZipFile, ValueError, KeyError, NotImplementedError, OSError):
        raise UnblockError('invalid_apk') from None

    pairs = _parse_sig_block_pairs(data, sig_offset, cd_offset)
    # Releases do not rotate signing keys; refuse v3.1 so Android 13+ cannot prefer a foreign signer.
    if _SIG_V31_ID in pairs:
        raise UnblockError('apk_signature_failed')
    has_v2 = _SIG_V2_ID in pairs
    has_v3 = _SIG_V3_ID in pairs
    if not has_v2 and not has_v3:
        raise UnblockError('apk_signature_failed')

    # Section 4 is EOCD with Central Directory offset patched to the signing block start.
    patched_eocd = bytearray(data[eocd_offset:])
    struct.pack_into('<I', patched_eocd, 16, sig_offset)
    sections = (memoryview(data)[:sig_offset], memoryview(data)[cd_offset:eocd_offset], patched_eocd)

    if has_v2:
        needs_v3 = _check_scheme_block(pairs[_SIG_V2_ID], sections, expected, is_v3=False)
        if needs_v3 and not has_v3:
            raise UnblockError('apk_signature_failed')
    if has_v3:
        _check_scheme_block(pairs[_SIG_V3_ID], sections, expected, is_v3=True)


# --- Local ADB discovery and isolated execution -------------------------------

def _adb_filename() -> str:
    return 'adb.exe' if os.name == 'nt' else 'adb'


def find_adb() -> Path | None:
    """Locate a local platform-tools adb executable without downloading anything."""
    name = _adb_filename()
    folders: list[tuple[Path, bool]] = []
    for var in ('ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        value = os.environ.get(var)
        if value:
            folders.append((Path(value) / 'platform-tools', False))
    default_sdk = {'darwin': '~/Library/Android/sdk',
                   'win32': r'~\AppData\Local\Android\Sdk'}.get(sys.platform, '~/Android/Sdk')
    folders.append((Path(os.path.expanduser(default_sdk)) / 'platform-tools', False))
    if os.name == 'posix':
        folders.extend([(Path('/opt/homebrew/bin'), False), (Path('/usr/local/bin'), False)])
    for entry in os.get_exec_path():
        if entry and os.path.isabs(entry):
            folders.append((Path(entry), False))
    downloads = Path(os.path.expanduser('~/Downloads'))
    system = {'darwin': 'darwin', 'win32': 'windows'}.get(sys.platform, 'linux')
    # "Extract all" of Windows makes a folder with the name of the archive around it.
    folders += [(downloads / 'platform-tools', True), (downloads / f'platform-tools-latest-{system}' / 'platform-tools', True)]

    seen: set[str] = set()
    for folder, is_downloads in folders:
        candidate = folder / name
        key = str(candidate)
        if key in seen or not folder.is_absolute():
            continue
        seen.add(key)
        if is_downloads and candidate.is_symlink():
            continue
        try:
            real = candidate.resolve(strict=True)
            info = real.lstat()
            parent_info = real.parent.lstat() if is_downloads else None
        except OSError:
            continue
        if is_downloads and os.name == 'posix':
            uid = os.geteuid()
            if (info.st_uid != uid or (info.st_mode & stat.S_IWOTH)
                    or parent_info is None or parent_info.st_uid != uid
                    or (parent_info.st_mode & stat.S_IWOTH)):
                continue
        if stat.S_ISREG(info.st_mode) and os.access(real, os.X_OK):
            return real
    return None


def _clean_env() -> dict[str, str]:
    keep = ('HOME', 'USERPROFILE', 'ANDROID_USER_HOME', 'SystemRoot', 'WINDIR',
            'LOCALAPPDATA', 'TMPDIR', 'TEMP', 'TMP')
    env = {key: os.environ[key] for key in keep if key in os.environ}
    env.update(LANG='C', LC_ALL='C', ADB_MDNS_AUTO_CONNECT='0', ADB_INSTALL_TIMEOUT='5')
    return env


def _probe_server(timeout: float = 3.0) -> int | None:
    """Return the local ADB server protocol version, or None when no server is listening."""
    try:
        with socket.create_connection(('127.0.0.1', 5037), timeout=timeout) as sock:
            sock.sendall(b'000chost:version')
            with sock.makefile('rb') as reply:
                response = reply.read(12)
    except OSError:
        return None
    if not re.fullmatch(rb'OKAY0004[0-9a-fA-F]{4}', response):
        raise UnblockError('adb_server_required')
    return int(response[-4:], 16)


def _adb_stamp(path: Path) -> tuple:
    try:
        return offline_delivery._file_stamp(path.lstat())
    except (OSError, Exception):
        raise UnblockError('android_tools_changed') from None


def _adb_version(adb_path: Path) -> int:
    try:
        proc = subprocess.run([str(adb_path), 'version'], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=_clean_env(), shell=False, close_fds=True,
                              timeout=10, creationflags=_HIDDEN)
    except subprocess.TimeoutExpired:
        raise UnblockError('tool_timeout') from None
    except OSError:
        raise UnblockError('adb_command_failed') from None
    if proc.returncode:
        raise UnblockError('adb_command_failed')
    text = proc.stdout[:4096].decode('utf-8', errors='replace')
    match = _ADB_VERSION_RE.match(text.strip())
    if not match:
        raise UnblockError('unsupported_adb')
    protocol = int(match[1])
    if protocol < _MIN_ADB_PROTOCOL:
        raise UnblockError('unsupported_adb')
    return protocol


def _ensure_server(adb_path: Path, protocol: int) -> None:
    current = _probe_server()
    if current is not None:
        if current != protocol:
            raise UnblockError('adb_server_version_mismatch')
        return
    try:
        subprocess.run([str(adb_path), '-H', '127.0.0.1', '-P', '5037', 'start-server'],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env=_clean_env(), shell=False, close_fds=True,
                       timeout=15, creationflags=_HIDDEN)
    except subprocess.TimeoutExpired:
        raise UnblockError('tool_timeout') from None
    except OSError:
        raise UnblockError('adb_server_required') from None
    started = _probe_server()
    if started is None:
        raise UnblockError('adb_server_required')
    if started != protocol:
        raise UnblockError('adb_server_version_mismatch')


def _run_adb(adb_path: Path, stamp: tuple, protocol: int, *args: str,
             apk_stream=None, timeout: int = 15) -> str:
    if _adb_stamp(adb_path) != stamp:
        raise UnblockError('android_tools_changed')
    server_protocol = _probe_server()
    if server_protocol is None:
        raise UnblockError('adb_server_required')
    if server_protocol != protocol:
        raise UnblockError('adb_server_version_mismatch')
    command = [str(adb_path), '-H', '127.0.0.1', '-P', '5037', *args]
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            proc = subprocess.run(command, env=_clean_env(), shell=False, close_fds=True,
                                  stdin=apk_stream if apk_stream is not None else subprocess.DEVNULL,
                                  stdout=out, stderr=err,
                                  timeout=180 if apk_stream is not None else timeout,
                                  creationflags=_HIDDEN)
            out.seek(0)
            err.seek(0)
            raw, errors = out.read(2**20 + 1), err.read(65537)
    except subprocess.TimeoutExpired:
        raise UnblockError('tool_timeout') from None
    except OSError:
        raise UnblockError('adb_command_failed') from None
    if len(raw) > 2**20 or len(errors) > 65536:
        raise UnblockError('adb_command_failed')
    if apk_stream is not None:
        failure = re.search(rb'Failure \[([A-Z_]+)(?:[:\]])', raw + b'\n' + errors)
        if failure:
            return mobile_install._FAILURES.get(failure[1].decode('ascii'), 'android_install_refused')
        if proc.returncode or raw.strip() != b'Success':
            return 'installation_unconfirmed'
        return 'success'
    if proc.returncode:
        raise UnblockError('adb_command_failed')
    return raw.decode('utf-8', errors='replace').strip()


def _is_usb_serial(serial: str) -> bool:
    if (not mobile_install._SERIAL.fullmatch(serial)
            or serial.startswith('emulator-')
            or '_adb-tls-' in serial
            or ':' in serial):
        return False
    return True


def _parse_devices(output: str) -> list[tuple[str, str, str | None]]:
    lines = output.splitlines()
    if not lines or lines[0].strip() != 'List of devices attached':
        raise UnblockError('adb_command_failed')
    devices = []
    for line in lines[1:]:
        row = line.split()
        if len(row) < 2:
            continue
        serial, state = row[0], row[1]
        if not _is_usb_serial(serial):
            continue
        ids = [word for word in row[2:] if word.startswith('transport_id:')]
        tid = None
        if len(ids) == 1:
            match = _TRANSPORT_RE.fullmatch(ids[0])
            if match:
                tid = match[1]
        devices.append((serial, state, tid))
    return devices


def _installed_version(adb_path: Path, stamp: tuple, protocol: int, transport: str) -> int | None:
    def find(include_retained: bool) -> int | None:
        args = ['-t', transport, 'shell', 'pm', 'list', 'packages', '--user', '0',
                '--show-versioncode', *(['-u'] if include_retained else []), PACKAGE_ID]
        text = _run_adb(adb_path, stamp, protocol, *args)
        versions = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            match = _PACKAGE_LINE_RE.fullmatch(line)
            if not match:
                raise UnblockError('package_state_unavailable')
            if match[1] == PACKAGE_ID:
                versions.append(int(match[2]))
        if len(versions) > 1:
            raise UnblockError('package_state_unavailable')
        return versions[0] if versions else None

    installed = find(False)
    if find(True) != installed:
        raise UnblockError('retained_package_or_state_changed')
    return installed


def _device_identity(adb_path: Path, stamp: tuple, protocol: int, serial: str, transport: str) -> str:
    usb = _run_adb(adb_path, stamp, protocol, '-t', transport, 'get-devpath')
    if not _DEVPATH_RE.fullmatch(usb):
        raise UnblockError('no_phone')
    if _run_adb(adb_path, stamp, protocol, '-t', transport, 'get-serialno') != serial:
        raise UnblockError('device_changed')
    if _run_adb(adb_path, stamp, protocol, '-t', transport, 'shell', 'am', 'get-current-user') != '0':
        raise UnblockError('primary_user_required')
    build = _run_adb(adb_path, stamp, protocol, '-t', transport, 'shell', 'getprop', 'ro.build.fingerprint')
    if not build or not build.isprintable() or len(build) > 512:
        raise UnblockError('device_changed')
    return _hash_bytes(json.dumps([serial, usb, transport, build]).encode())


# --- Public API ---------------------------------------------------------------

def probe(version: str | None = None, *, find=None) -> ProbeResult:
    """Inspect connected USB Android phones without downloading or changing anything."""
    target_version = version or branding.PRODUCT_VERSION
    target_code = version_code(target_version)
    adb_path = (find or find_adb)()
    if adb_path is None:
        return ProbeResult(state='no_adb', download_url=PLATFORM_TOOLS_URL)
    try:
        stamp = _adb_stamp(adb_path)
        protocol = _adb_version(adb_path)
        _ensure_server(adb_path, protocol)
        devices = _parse_devices(_run_adb(adb_path, stamp, protocol, 'devices', '-l'))
        if not devices:
            return ProbeResult(state='no_phone')
        if len(devices) > 1:
            return ProbeResult(state='multiple_phones', count=len(devices))
        serial, state, transport = devices[0]
        if state in ('unauthorized', 'authorizing'):
            return ProbeResult(state='unauthorized')
        if state != 'device' or not transport:
            return ProbeResult(state='failed', code='device_offline')
        try:
            fingerprint = _device_identity(adb_path, stamp, protocol, serial, transport)
        except UnblockError as exc:
            if exc.code == 'no_phone':
                return ProbeResult(state='no_phone')
            raise
        sdk_text = _run_adb(adb_path, stamp, protocol, '-t', transport,
                            'shell', 'getprop', 'ro.build.version.sdk')
        if not re.fullmatch(r'[0-9]{1,3}', sdk_text):
            return ProbeResult(state='failed', code='adb_command_failed')
        sdk_int = int(sdk_text)
        android_ver = _sanitize_text(_run_adb(adb_path, stamp, protocol, '-t', transport,
                                              'shell', 'getprop', 'ro.build.version.release'), 24)
        model = _sanitize_text(_run_adb(adb_path, stamp, protocol, '-t', transport,
                                        'shell', 'getprop', 'ro.product.model'), 64)
        if sdk_int < MIN_SDK:
            return ProbeResult(state='android_too_old', sdk_int=sdk_int,
                               android_version=android_ver or str(sdk_int), model=model or None)
        abilist = _run_adb(adb_path, stamp, protocol, '-t', transport,
                           'shell', 'getprop', 'ro.product.cpu.abilist')
        abi = pick_abi(abilist)
        if abi is None:
            return ProbeResult(state='failed', code='unsupported_abi',
                               android_version=android_ver or None, model=model or None)
        current = _installed_version(adb_path, stamp, protocol, transport)
        if current is not None and current >= target_code:
            return ProbeResult(state='already_installed', newer=current > target_code,
                               version=target_version, installed_version_code=current,
                               target_version_code=target_code, model=model or None,
                               android_version=android_ver or None, abi=abi)
        name = apk_name(target_version, abi)
        plan = CablePlan(serial=serial, transport=transport, fingerprint=fingerprint,
                         abi=abi, apk_name=name, version=target_version,
                         target_version_code=target_code, installed_version_code=current,
                         adb_path=adb_path, adb_stamp=stamp, protocol=protocol, sdk=sdk_int)
        return ProbeResult(state='ready', action=plan.action, abi=abi, apk_name=name,
                           version=target_version, installed_version_code=current,
                           target_version_code=target_code, model=model or None,
                           android_version=android_ver or None, plan=plan)
    except UnblockError as exc:
        return ProbeResult(state='failed', code=exc.code)


def install_words(sdk: int, size: int, *, update: bool = False) -> tuple[str, ...]:
    """The command that takes an APK of this size from its input and never replaces another copy by accident.

    Since Android 9 a new copy replaces the old one unless -R forbids it, and Android 9 listens to -R only when it is the
    first option. Android 8 replaces only with -r and does not know -R. The size alone says that the file comes from the input.
    The help of Android names a dash for that too, but its reader takes the dash for an unknown option and refuses everything.
    """
    return ('cmd', 'package', 'install', *(('-r',) if update else ('-R',) if sdk >= 28 else ()), '--user', '0',
            '-S', str(size))


def install_apk(plan: CablePlan, apk_bytes: bytes, *, progress=None) -> dict:
    """Verify and install apk_bytes onto the exact reviewed USB phone, then launch it."""
    if progress is not None:
        progress(2)
    verify_apk_bytes(apk_bytes, abi=plan.abi)
    if _adb_stamp(plan.adb_path) != plan.adb_stamp:
        raise UnblockError('android_tools_changed')
    devices = _parse_devices(_run_adb(plan.adb_path, plan.adb_stamp, plan.protocol, 'devices', '-l'))
    matches = [row for row in devices if row[0] == plan.serial]
    if len(matches) != 1 or matches[0][1] != 'device' or matches[0][2] != plan.transport:
        raise UnblockError('device_changed')
    fingerprint = _device_identity(plan.adb_path, plan.adb_stamp, plan.protocol,
                                   plan.serial, plan.transport)
    if fingerprint != plan.fingerprint:
        raise UnblockError('device_changed')
    current = _installed_version(plan.adb_path, plan.adb_stamp, plan.protocol, plan.transport)
    if current != plan.installed_version_code:
        raise UnblockError('device_changed')
    if progress is not None:
        progress(3)
    with tempfile.TemporaryFile() as stream:
        stream.write(apk_bytes)
        stream.flush()
        stream.seek(0)
        # Only a higher version may replace the app (and keeps its data).
        # Never uninstall, pass -d or -g.
        words = install_words(plan.sdk, len(apk_bytes), update=plan.installed_version_code is not None)
        status = _run_adb(plan.adb_path, plan.adb_stamp, plan.protocol,
                          '-t', plan.transport, 'shell', '-T', '-e', 'none', *words, apk_stream=stream)
    if status != 'success':
        raise UnblockError(status)
    after_fp = _device_identity(plan.adb_path, plan.adb_stamp, plan.protocol,
                                plan.serial, plan.transport)
    after_ver = _installed_version(plan.adb_path, plan.adb_stamp, plan.protocol, plan.transport)
    if after_fp != plan.fingerprint or after_ver != plan.target_version_code:
        raise UnblockError('installation_unconfirmed')
    if progress is not None:
        progress(4)
    launched = False
    try:
        out = _run_adb(plan.adb_path, plan.adb_stamp, plan.protocol,
                       '-t', plan.transport, 'shell', 'am', 'start',
                       '--user', '0', '-n', MAIN_ACTIVITY, timeout=15)
        launched = 'Error' not in out and 'Exception' not in out
    except UnblockError:
        launched = False
    return {
        'installed': True,
        'action': plan.action,
        'version': plan.version,
        'abi': plan.abi,
        'apk_name': plan.apk_name,
        'launched': launched,
    }
