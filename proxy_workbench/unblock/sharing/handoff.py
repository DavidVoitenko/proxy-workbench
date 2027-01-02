"""Hand the application and fresh keys to a person who cannot open GitHub or a store.

A `.pwopen` file is a plain ZIP with a manifest, installers and an encrypted set of
nodes. It travels on a USB stick or through any chat. `qr_chunks` splits a small set
of keys into a series of QR codes. `mirrors` and `download` take a release from any
place that has a copy. Nothing here uploads, installs or starts a file.
What is checked, and by whom:
* An installer is genuine only when its SHA-256 is in a list this copy of the
  application already holds, in a release catalog signed by the publisher, or in the
  list that `download` has read from the project's own release on GitHub. Sums inside
  a bundle or on a mirror never count: whoever changed the file could change them too.
  Everything else is `unverified`.
* The password protects the keys and also covers the manifest, so the receiver sees
  that nobody replaced a file on the way. It does not make an installer official.
* `expires` is kept by this application, not by the encryption.
Keys are the `pool.pwb`, version 2, of the Android application (PoolFile.java, OpenNodes.java).
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
import hashlib
import inspect
import io
import json
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import sys
import time
from urllib.parse import quote, unquote_to_bytes, urlsplit
import zipfile
import zlib

from ..nodes.model import UnblockError, unique


FORMAT = 'proxy-workbench/open/v1'
SUFFIX = '.pwopen'
MIME = 'application/octet-stream'
MANIFEST, SEAL, KEYS, FILES = 'manifest.json', 'seal.pwb', 'pool.pwb', 'files/'
EVIDENCE = 'updates.json'               # the publisher's signed catalog, a normal file of a release
SETTINGS = 'workbench-settings.pwb'     # the rest for another computer of the same person, see `moving`
SUMS = 'SHA256SUMS'                     # the checksums of a release, trusted only from GitHub itself
MAX_FILES = 12
MAX_FILE = 256 << 20
MAX_BUNDLE = 512 << 20
MAX_KEYS = 1 << 20                      # both limits are those of the Android application
MAX_NODES = 512
MAX_LIFETIME = 366 * 86400
_MAX_MANIFEST = 64 << 10
_MAX_TEXT = 8 << 20                     # a longer list of keys does not exist
_ATTRIBUTES = (stat.S_IFREG | 0o600) << 16
_NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._+-]{0,118}[A-Za-z0-9_]')
_RESERVED = re.compile(r'(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?', re.I)
#: Accounts of any client: links, WireGuard, Clash, Xray, sing-box and iPhone files, private keys of a server.
_ACCOUNT = re.compile(
    rb'(?<![a-z])(?:vless|vmess|trojan|ssr?|hysteria2?|hy2|tuic|anytls|wireguard|wg|ssh|vpn|juicity|mierus?)://'
    rb'[^\s"\'<>]{8}|socks[45]?[ah]?://[^\s"\'<>/@]+@|(?:https?|quic)://[^\s"\'<>/@:]+:[^\s"\'<>/@]+@|'
    rb'(?:tg://|t\.me/)(?:proxy|socks)\?|PrivateKey\s*=|PRIVATE KEY-----|"pwbpool"|'
    rb'["\s{,](?:uuid|password|(?:private|secret)[-_]?key)"?\s*:\s*[^\s,}\]]|"id"\s*:\s*"[0-9a-f]{8}-[0-9a-f]{4}-|'
    rb'<key>(?:(?:Auth)?Password|SharedSecret)</key>|com\.apple\.security\.pkcs12', re.I)
_SHA256 = re.compile('[0-9a-f]{64}')
_VERSION = re.compile(r'[0-9]{1,9}(?:\.[0-9]{1,9}){2}(?:(?:a|b|rc)[0-9]{1,9})?')
_BROKEN = (ValueError, KeyError, TypeError, AttributeError, RecursionError, struct.error, zipfile.BadZipFile,
           zipfile.LargeZipFile, NotImplementedError, EOFError, OverflowError)


# --- Is this file from the project? -------------------------------------------

@dataclass(frozen=True)
class Verdict:
    """What is known about a file.

    release     listed in the checksums that came with this application
    signed      listed in a catalog with the publisher's signature
    core        a Mihomo archive pinned by this application
    listed      listed in the checksums of the project's own release on GitHub
    given       equals a checksum the person typed in, nothing more
    altered     has the name of a known file and other content: never use it
    unverified  nothing to compare with
    """

    code: str
    version: str | None = None
    name: str | None = None             # the official name of a recognised file

    @property
    def verified(self):
        return self.code in ('release', 'signed', 'core', 'listed')


#: Since 4.0.0 these files of a release have the component of their own system inside.
_WITH_CORE = re.compile(r'proxy-workbench-(?:[4-9]|[1-9][0-9]+)(?:\.[0-9]+){2}-(?:(windows-(?:x64|arm64))-(?:setup\.exe|portable'
                        r'(?:-kit)?\.zip)|(macos-(?:arm64|x86_64))\.(?:dmg|zip)|(linux-(?:arm64|x86_64))\.AppImage)')


def brings(name):
    """The system whose component an installer already contains, such as `windows-amd64`, or None."""
    found = _WITH_CORE.fullmatch(name)
    system, _, processor = found[found.lastindex].partition('-') if found else ('', '', '')
    return f'{system.replace("macos", "darwin")}-{"arm64" if processor == "arm64" else "amd64"}' if found else None


#: What `download` has checked against the list on GitHub since the start: (version, name) -> digest.
_listed = {}


class _Known:
    """Every checksum that can be trusted without a network, and those of `listed`."""

    def __init__(self, evidence=(), listed=()):
        self.digests, self.sums, self._versions = {}, {}, {}
        self._lists()
        self._cores()
        for (version, name), digest in dict(listed).items():
            self._learn('listed', version, name, digest)
        for raw in evidence:
            self._signed(raw)

    def _learn(self, code, version, name, digest):
        self.digests.setdefault(digest, Verdict(code, version, name))
        self.sums.setdefault((version, name), digest)
        # `proxy-workbench-gui.exe` is in every release, so only a name with a version can prove a change.
        if version in name:
            self._versions[name.casefold()] = version

    def _lists(self):
        from proxy_workbench.web.assets import DEMO_DIR

        for path in sorted(DEMO_DIR.glob('checksums-v*.txt')):
            version = path.stem.removeprefix('checksums-v')
            with suppress(OSError):
                self._sums('release', version, path.read_bytes())

    def _sums(self, code, version, raw):
        with suppress(ValueError):
            rows = [re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_][A-Za-z0-9._-]{0,199})', line)
                    for line in raw.decode('ascii').splitlines()]
            if _VERSION.fullmatch(version) and all(rows):
                for row in rows:
                    self._learn(code, version, row[2], row[1])

    def _cores(self):
        from proxy_workbench.vpn import distribution as vpn_distribution
        from proxy_workbench.vpn.exits import VpnError

        with suppress(VpnError, OSError, *_BROKEN):
            manifest = vpn_distribution._manifest()
            for part in filter(None, (manifest, manifest.get('previous'))):
                for pin in (*part['targets'].values(), *part.get('compatible', {}).values()):
                    if _SHA256.fullmatch(pin['archive_sha256']):
                        self._learn('core', part['version'], pin['archive'], pin['archive_sha256'])

    def _signed(self, raw):
        from proxy_workbench.delivery import spare_note, update_preflight

        if spare_note.ours(raw):
            with suppress(spare_note.Refused):
                for name, item in spare_note.read(raw).files.items():
                    self._learn('signed', item.version, name, item.sha256)
            return
        with suppress(Exception):       # the text comes from anywhere: whatever is wrong with it, it proves nothing
            payload = json.loads(raw, object_pairs_hook=_pairs)
            found = update_preflight._verify_catalog(payload, None, require_newer=False)
            for name, item in found.items():
                self._learn('signed', item.version, name, item.sha256.lower())

    def verdict(self, name, digest):
        if digest in self.digests:
            return self.digests[digest]
        # The mark of a second copy, "name (1).exe" or "name copy.dmg", must not hide a known name.
        plain = re.sub(r'(?:-copy)?(?:-\d{1,3})?(?=(?:\.[A-Za-z]\w*)?$)', '', name)
        version = self._versions.get(name.casefold()) or self._versions.get(plain.casefold())
        return Verdict('altered', version, name) if version else Verdict('unverified')


def _pairs(items):
    if len(dict(items)) != len(items):
        raise ValueError
    return dict(items)


# --- Files --------------------------------------------------------------------

def _stamp(stream):
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode):
        raise UnblockError('invalid_file')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@dataclass(frozen=True)
class Item:
    """One file to give or one that was received."""

    name: str
    size: int
    sha256: str
    verdict: Verdict
    path: Path | None = field(default=None, repr=False)
    stamp: tuple | None = field(default=None, repr=False)
    content: bytes | None = field(default=None, repr=False)

    def open(self):
        """A stream of exactly the bytes that were checked, or `file_changed`."""
        if self.content is not None:
            return io.BytesIO(self.content)
        with suppress(OSError, UnblockError):
            stream = open(self.path, 'rb')
            if self.unchanged(stream):
                return stream
            stream.close()
        raise UnblockError('file_changed', self.name)

    def unchanged(self, stream):
        return self.content is not None or _stamp(stream) == self.stamp

    def read(self):
        with self.open() as stream:
            data = stream.read(self.size + 1)
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise UnblockError('file_changed', self.name)
        return data

    def public(self):
        return dict(name=self.name, size=self.size, sha256=self.sha256, status=self.verdict.code,
                    verified=self.verdict.verified, version=self.verdict.version)


def _file_name(name):
    """A name that is valid on every system and in a URL. Names of a release do not change."""
    stem, dot, tail = name.rpartition('.')
    parts = (stem, tail) if dot else (name, '')
    stem, tail = (re.sub(r'[^A-Za-z0-9._+-]+', '-', part).strip('.+-') for part in parts)
    clean = (stem[:100].rstrip('.+-') or 'file') + ('.' + tail[:16].rstrip('.+-') if tail else '')
    return clean if _NAME.fullmatch(clean) and not _RESERVED.fullmatch(clean) else 'file-' + clean


def _measure(source):
    """Name, size, digest and how to read the file again."""
    if hasattr(source, 'content') and hasattr(source, 'name'):      # share.File
        content = bytes(source.content)
        return source.name, len(content), hashlib.sha256(content).hexdigest(), dict(content=content)
    path = Path(source)
    try:
        with open(path, 'rb') as stream:
            stamp = _stamp(stream)
            if stamp[2] > MAX_FILE:
                raise UnblockError('file_too_large', _file_name(path.name))
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if _stamp(stream) != stamp:
                raise UnblockError('file_changed', _file_name(path.name))
    except (OSError, ValueError):       # a zero byte in the path is a ValueError
        raise UnblockError('file_unreadable', _file_name(path.name)) from None
    return path.name, stamp[2], digest, dict(path=path, stamp=stamp)


def inspect_files(sources) -> tuple:
    """`Item` for each path or `share.File`: what the interface shows before anything is sent.

    A file named `updates.json` with a valid publisher signature vouches for the others.
    """
    found, evidence, result, names = [], [], [], set()
    for source in sources:
        if isinstance(source, Item):
            found.append((source.name, source.size, source.sha256,
                          dict(path=source.path, stamp=source.stamp, content=source.content)))
        else:
            found.append(_measure(source))
        if len(found) > MAX_FILES:
            raise UnblockError('too_many_files')
    for name, size, digest, place in found:
        if name == EVIDENCE and size <= _MAX_MANIFEST:
            evidence.append(Item(name, size, digest, Verdict('unverified'), **place).read())
    known = _Known(evidence, _listed)
    for name, size, digest, place in found:
        if not 0 < size <= MAX_FILE:
            raise UnblockError('file_too_large' if size else 'empty_file', _file_name(name))
        verdict = known.verdict(_file_name(name), digest)
        # A browser adds " (1)". The checksum says what the file really is.
        name = _file_name(verdict.name or name)
        if name.casefold() in names:
            raise UnblockError('duplicate_file', name)
        names.add(name.casefold())
        result.append(Item(name, size, digest, verdict, **place))
    return tuple(result)


def _refuse_altered(items):
    for item in items:
        if item.verdict.code == 'altered':
            raise UnblockError('file_altered', item.name)


def _texts(item):
    """What a person can read in a file or in the files of a small ZIP, such as several tunnels."""
    with item.open() as stream:
        raw = stream.read(_MAX_TEXT)
    if item.size <= MAX_KEYS or b'\0' not in raw or raw[:2] in (b'\xff\xfe', b'\xfe\xff'):      # else an installer
        yield raw
    raw = raw if item.size <= MAX_KEYS else b''
    with suppress(RuntimeError, OSError, zlib.error, *_BROKEN), zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for info in archive.infolist()[:MAX_NODES]:
            with archive.open(info) as stream:
                yield stream.read(MAX_KEYS)


def _refuse_open_keys(items):
    """The password covers only `nodes`. A list of keys among the files would travel readable."""
    for item in items:
        for text in _texts(item) if not item.verdict.verified else ():
            text = text.replace(b'\0', b'')     # Notepad's "Unicode" is UTF-16
            packed = b''.join(text.split()).translate(bytes.maketrans(b'-_', b'+/')).rstrip(b'=')
            with suppress(ValueError):  # a subscription is a list of links in base64, often without the padding
                text += b'\n' + base64.b64decode(packed + b'=' * (-len(packed) % 4), validate=True)
            # A link to add a node carries the escaped link of the node.
            if _ACCOUNT.search(text) or _ACCOUNT.search(unquote_to_bytes(unquote_to_bytes(text))):
                raise UnblockError('keys_not_encrypted', item.name)


# --- Keys ---------------------------------------------------------------------

_ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'      # no I, L, O and U


def new_password() -> str:
    """Twenty symbols, 100 random bits, easy to read out by phone."""
    return '-'.join(''.join(secrets.choice(_ALPHABET) for _ in range(5)) for _ in range(4))


def _spellings(password):
    """The password as typed and, for one of ours, as it was printed."""
    yield password
    plain = re.sub(r'[\s-]+', '', password).upper().translate(str.maketrans('ILO', '110'))
    if len(plain) == 20 and set(plain) <= set(_ALPHABET):
        yield '-'.join(plain[at:at + 5] for at in range(0, 20, 5))


def _valid_password(password):
    from proxy_workbench.vpn.clients import android_pool

    with suppress(android_pool.VpnError, UnicodeError):
        android_pool.validate_passphrase(password)
        return bool(password.encode('utf-8'))
    return False


def _derive(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 600_000, dklen=32)


_MAGIC, _HEADER, _TAG = b'PWBPOOL', 36, 16         # magic, version, salt 16, nonce 12


def _seal(raw, password):
    """android_pool.encrypt with version 2: PBKDF2-SHA256 and AES-256-GCM over the whole header."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not _valid_password(password):
        raise UnblockError('weak_password')
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    header = _MAGIC + b'\x02' + salt + nonce
    return header + AESGCM(_derive(password, salt)).encrypt(nonce, raw, header)


def _unseal(data, password, limit=MAX_KEYS):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if password is None:
        raise UnblockError('password_required')
    if not _HEADER + _TAG < len(data) <= _HEADER + limit + _TAG or not data.startswith(_MAGIC):
        raise UnblockError('keys_damaged')
    if data[7] != 2:
        raise UnblockError('unsupported_version')
    header, salt, nonce = data[:_HEADER], data[8:24], data[24:_HEADER]
    for text in dict.fromkeys(_spellings(password)) if type(password) is str else ():
        if _valid_password(text):
            with suppress(InvalidTag):
                return AESGCM(_derive(text, salt)).decrypt(nonce, data[_HEADER:], header)
    raise UnblockError('wrong_password')


@dataclass(frozen=True)
class Unpacked:
    nodes: tuple = field(repr=False)
    skipped: int = 0                    # nodes this version cannot use


def pack_nodes(nodes, password=None) -> bytes:
    """`{"pwbpool": 2, "nodes": [...]}`, encrypted when there is a password.

    The encrypted form is the `pool.pwb` of the Android application. Without a password
    the bytes are readable keys: only for a QR series shown face to face.
    """
    from ..nodes import profile

    found = unique(nodes)
    if not found:
        raise UnblockError('no_nodes')
    if len(found) > MAX_NODES:
        raise UnblockError('too_many_nodes')
    for node in found:
        if profile.is_local(node.server):
            raise UnblockError('local_only', node.key[:16])     # a helper on this computer, useless elsewhere
    document = {'pwbpool': 2, 'nodes': [node.outbound() for node in found]}
    public = [index for index, node in enumerate(found) if node.source == 'public']
    if public:                          # the phone reads this field and says whose servers they are
        document['public'] = public
    raw = json.dumps(document, ensure_ascii=False, separators=(',', ':')).encode()
    if len(raw) > MAX_KEYS:
        raise UnblockError('keys_too_large')
    return raw if password is None else _seal(raw, password)


def unpack_nodes(data, password=None) -> Unpacked:
    from ..nodes import links

    data = bytes(data)
    if data.startswith(_MAGIC):
        data = _unseal(data, password)
    elif password is not None:
        raise UnblockError('not_encrypted')
    nodes, skipped = [], 0
    try:
        document = json.loads(data.decode('utf-8'), object_pairs_hook=_pairs)
        entries, public = document['nodes'], document.get('public', [])
        if (type(document['pwbpool']) is not int or document.keys() - {'pwbpool', 'nodes', 'public'}
                or type(entries) is not list or type(public) is not list or any(type(i) is not int for i in public)):
            raise ValueError
        if document['pwbpool'] != 2:
            raise UnblockError('unsupported_version')
        if not 0 < len(entries) <= MAX_NODES:
            raise ValueError
        public = set(public)
    except _BROKEN:
        raise UnblockError('keys_damaged') from None
    for index, entry in enumerate(entries):
        try:
            options = {key: value for key, value in entry.items() if key != 'name'}
            nodes.append(links.make(options, entry.get('name', ''), 'public' if index in public else 'personal'))
        except (UnblockError, *_BROKEN):
            skipped += 1
    if not nodes:
        raise UnblockError('nothing_supported', str(skipped))
    return Unpacked(tuple(unique(nodes)), skipped)


# --- The bundle ---------------------------------------------------------------

def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def _archive(members):
    """Stored members in a fixed order: the reader accepts no other layout."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', allowZip64=False) as archive:
        for name, content in members:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system, info.external_attr = 3, _ATTRIBUTES
            archive.writestr(info, content() if callable(content) else content)
    return buffer.getvalue()


def bundle(nodes, files, *, password=None, expires=None, clock=time.time) -> bytes:
    """One `.pwopen` file. `files` are paths or `share.File`, `expires` is a Unix time.

    Nodes need a password. The files are not encrypted, so one with keys inside is refused,
    and so is an installer that differs from the official one.
    """
    nodes, items = tuple(nodes), inspect_files(files)
    if not nodes and not items:
        raise UnblockError('nothing_to_share')
    if nodes and password is None:
        raise UnblockError('password_required')
    now = clock()
    if expires is not None and (type(expires) is not int or not now < expires <= now + MAX_LIFETIME):
        raise UnblockError('invalid_lifetime')
    _refuse_altered(items)
    _refuse_open_keys(items)
    if sum(item.size for item in items) > MAX_BUNDLE - 2 * MAX_KEYS:
        raise UnblockError('bundle_too_large')
    from proxy_workbench.base.branding import PRODUCT_VERSION

    keys = pack_nodes(nodes, password) if nodes else None
    manifest = _json(dict(
        format=FORMAT, app=PRODUCT_VERSION, expires=expires, sealed=password is not None,
        keys=dict(size=len(keys), sha256=hashlib.sha256(keys).hexdigest()) if keys else None,
        files=[dict(name=item.name, size=item.size, sha256=item.sha256, version=item.verdict.version)
               for item in items]))
    members = [(MANIFEST, manifest)]
    if password is not None:
        seal = _json(dict(manifest=hashlib.sha256(manifest).hexdigest(), created=int(now)))
        members.append((SEAL, _seal(seal, password)))
    if keys:
        members.append((KEYS, keys))
    return _archive(members + [(FILES + item.name, item.read) for item in items])


@dataclass(frozen=True)
class Opened:
    """A checked bundle. `sealed` means that the password confirmed every byte of it."""

    files: tuple
    nodes: tuple = field(default=(), repr=False)
    skipped: int = 0
    sealed: bool = False
    expired: bool = False               # then the nodes were not read
    created: int | None = None          # only known when sealed
    expires: int | None = None
    moving: dict | None = field(default=None, repr=False)       # settings of the person's other computer

    def public(self):
        from . import moving
        return dict(files=[item.public() for item in self.files], nodes=[node.public() for node in self.nodes],
                    skipped=self.skipped, sealed=self.sealed, expired=self.expired, created=self.created,
                    expires=self.expires, moving=moving.summary(self.moving) if self.moving else None)


def _load(data):
    if isinstance(data, (bytes, bytearray, memoryview)):
        raw = bytes(data[:MAX_BUNDLE + 1])
    else:
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)
        try:
            fd = os.open(data, flags)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise UnblockError('file_unreadable')
                if info.st_size > MAX_BUNDLE:
                    raise UnblockError('bundle_too_large')
                raw = stream.read(MAX_BUNDLE + 1)
        except UnblockError:
            raise
        except (OSError, ValueError):
            raise UnblockError('file_unreadable') from None
    if len(raw) > MAX_BUNDLE:
        raise UnblockError('bundle_too_large')
    return raw


def _directory(raw):
    """Bound the entry table before `zipfile` allocates it, then require the layout of `_archive`."""
    magic, disk, start, count, total, size, offset, comment = struct.unpack_from('<4s4H2LH', raw, len(raw) - 22)
    if (magic != b'PK\x05\x06' or disk or start or comment or count != total or not 1 <= count <= MAX_FILES + 3
            or size > 16 << 10 or offset + size != len(raw) - 22 or raw[-42:-38] == b'PK\x06\x07'):
        raise ValueError
    archive, position, found = zipfile.ZipFile(io.BytesIO(raw)), 0, {}
    for info in archive.infolist():
        name = info.orig_filename
        if (name in found or info.header_offset != position or info.compress_type != zipfile.ZIP_STORED
                or info.flag_bits or info.extra or info.comment or info.file_size != info.compress_size
                or info.external_attr != _ATTRIBUTES
                or raw[position + 26:position + 30] != struct.pack('<2H', len(name), 0)):
            raise ValueError
        position += 30 + len(name) + info.file_size
        found[name] = info
    if position != offset or len(found) != count:       # nothing may hide between or before the entries
        raise ValueError
    return archive, found


def _read_manifest(archive, found):
    if next(iter(found)) != MANIFEST or found[MANIFEST].file_size > _MAX_MANIFEST:
        raise ValueError
    raw = archive.read(MANIFEST)
    document = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs)
    if document['format'] != FORMAT:
        if re.fullmatch(r'proxy-workbench/open/v[0-9]{1,4}', document['format']):
            raise UnblockError('unsupported_version')
        raise ValueError
    keys, files, expires = document['keys'], document['files'], document['expires']
    if (document.keys() != {'format', 'app', 'expires', 'sealed', 'keys', 'files'} or type(files) is not list
            or type(document['sealed']) is not bool or type(document['app']) is not str
            or expires is not None and (type(expires) is not int or not 0 < expires < 1 << 40)
            or keys is not None and not document['sealed']):
        raise ValueError
    wanted = [MANIFEST] + [SEAL] * document['sealed'] + [KEYS] * (keys is not None)
    names = set()
    for row in files:
        if (row.keys() != {'name', 'size', 'sha256', 'version'} or not _NAME.fullmatch(row['name'])
                or _RESERVED.fullmatch(row['name']) or row['name'].casefold() in names):
            raise ValueError
        names.add(row['name'].casefold())
        wanted.append(FILES + row['name'])
    for name, row in ((KEYS, keys), *((FILES + row['name'], row) for row in files)):
        if row is not None and (type(row['size']) is not int or not 0 < row['size'] <= MAX_FILE
                                or not _SHA256.fullmatch(row['sha256']) or found[name].file_size != row['size']):
            raise ValueError
    if list(found) != wanted or any(found[name].file_size > _HEADER + MAX_KEYS + _TAG
                                    for name in (SEAL, KEYS) if name in found):
        raise ValueError
    return raw, document


def _sealed_at(archive, manifest, password):
    """The time of sealing. Raises when the manifest is not the one that was sealed."""
    text = _unseal(archive.read(SEAL), password)
    document = json.loads(text, object_pairs_hook=_pairs)
    if type(document['created']) is not int:
        raise ValueError
    if document['manifest'] != hashlib.sha256(manifest).hexdigest():
        raise UnblockError('bundle_altered')
    return document['created']


def _member(archive, name, digest):
    content = archive.read(name)
    # The CRC of the entry was right, so this is not a bad USB stick.
    if hashlib.sha256(content).hexdigest() != digest:
        raise UnblockError('bundle_altered')
    return content


def open_bundle(data, password=None, *, clock=time.time) -> Opened:
    """Check a `.pwopen` file, given as bytes or a path. Nothing is written or started.

    Files are judged by the checksums of this application, never by those of the bundle.
    """
    raw = _load(data)
    try:
        archive, found = _directory(raw)
        with archive:
            manifest, document = _read_manifest(archive, found)
            if password is not None and not document['sealed']:
                raise UnblockError('not_encrypted')     # somebody may have removed the protection
            created = _sealed_at(archive, manifest, password) if document['sealed'] else None
            items = [Item(row['name'], row['size'], row['sha256'], Verdict('unverified'),
                          content=_member(archive, FILES + row['name'], row['sha256'])) for row in document['files']]
            keys, expires, unpacked = document['keys'], document['expires'], Unpacked(())
            expired = expires is not None and clock() >= expires
            items, settings = _settings(items, password if document['sealed'] and not expired else None)
            if keys is not None:
                content = _member(archive, KEYS, keys['sha256'])
                try:
                    unpacked = unpacked if expired else unpack_nodes(content, password)
                except UnblockError as exc:
                    if exc.code != 'nothing_supported':
                        raise           # an older application still gets the installer of the newer one
                    unpacked = Unpacked((), int(exc.detail))
    except _BROKEN:
        raise UnblockError('bundle_damaged') from None
    items = inspect_files(items)
    _refuse_altered(items)
    return Opened(items, unpacked.nodes, unpacked.skipped, document['sealed'], expired, created, expires, settings)


def _settings(items, password):
    """Take the settings of another computer out of the files. Of a newer version they stay an unknown file."""
    from . import moving

    for item in items if password is not None else ():
        if item.name == SETTINGS and (found := moving.unpack(item.content, password)) is not None:
            return [other for other in items if other is not item], found
    return items, None


# --- Saving -------------------------------------------------------------------

def _mark_downloaded(path):
    """Keep Gatekeeper and SmartScreen in play: the file came from another computer."""
    with suppress(OSError, AttributeError):         # a USB stick with FAT cannot hold the mark
        if sys.platform == 'darwin':
            import ctypes

            library = ctypes.CDLL(None)
            library.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t,
                                         ctypes.c_uint32, ctypes.c_int]
            value = f'0081;{int(time.time()):08x};Proxy Workbench;'.encode()
            library.setxattr(os.fsencode(path), b'com.apple.quarantine', value, len(value), 0, 0)
        if sys.platform == 'win32':
            with open(f'{path}:Zone.Identifier', 'w', encoding='ascii') as stream:
                stream.write('[ZoneTransfer]\nZoneId=3\n')


@contextmanager
def _new_file(path, content):
    """All or nothing, private, and never over a file that is already there."""
    temporary = path.with_name(f'.{path.name[:80]}-{secrets.token_hex(6)}.tmp')
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        with os.fdopen(os.open(temporary, flags, 0o600), 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        yield temporary
        if os.path.lexists(path):
            raise UnblockError('file_exists', path.name)
        os.replace(temporary, path)
    except OSError:
        raise UnblockError('file_unwritable', path.name) from None
    finally:
        with suppress(OSError):
            temporary.unlink(missing_ok=True)


def save_bundle(data, path) -> Path:
    """Write the bytes of `bundle` to a new file, readable only by this user."""
    with _new_file(Path(path), data):
        return Path(path)


def save(item, folder, *, allow_unverified=False) -> Path:
    """Put one received file into `folder`. The person starts it, not this application.

    An unverified file needs `allow_unverified`, which the interface sets after asking.
    Then the call is repeated, so a file that is already there with these bytes is a success.
    """
    content = item.read()
    _refuse_altered((item,))
    if not (item.verdict.verified or item.verdict.code == 'given' or allow_unverified or item.name == EVIDENCE):
        raise UnblockError('unverified', item.name)
    path = Path(folder) / _file_name(item.name)
    with suppress(UnblockError):
        if not path.is_symlink() and _measure(path)[2] == item.sha256:
            return path
    with _new_file(path, content) as temporary:
        _mark_downloaded(temporary)
    return path


# --- A series of QR codes -----------------------------------------------------

MAX_QR = 16 << 10
QR_BYTES = 240                          # version 14 at level M: a phone reads it from a screen


def qr_chunks(data, *, size=QR_BYTES) -> list:
    """Texts for a series of QR codes: `PWQ1/<set>/<number>/<total>/<checksum>/<data>`.

    Draw each with `share.qr_svg`. A photo of them is the data itself: give `pack_nodes` a
    password when other people can see the screen.
    """
    data = bytes(data)
    if type(size) is not int or not 32 <= size <= 700:
        raise UnblockError('invalid_size')
    if not 0 < len(data) <= MAX_QR:
        raise UnblockError('too_large_for_qr' if data else 'nothing_to_share')
    packed = zlib.compress(data, 9)
    body = b'z' + packed if len(packed) < len(data) else b'r' + data
    parts = [body[at:at + size] for at in range(0, len(body), size)]
    ident, result = hashlib.sha256(data).hexdigest()[:16], []
    for number, part in enumerate(parts, 1):
        head, text = f'PWQ1/{ident}/{number}/{len(parts)}/', base64.urlsafe_b64encode(part).decode().rstrip('=')
        result.append(f'{head}{zlib.crc32((head + text).encode()):08x}/{text}')
    return result


@dataclass(frozen=True)
class Collected:
    total: int
    parts: dict = field(repr=False)     # number -> bytes
    ident: str = ''
    damaged: int = 0                    # texts of a series with a wrong checksum

    @property
    def missing(self):
        return tuple(sorted(set(range(1, self.total + 1)) - self.parts.keys()))

    def public(self):
        return dict(total=self.total, have=len(self.parts), missing=list(self.missing), damaged=self.damaged)


def collect_chunks(texts) -> Collected:
    """What has been scanned so far, in any order, with repeats and unrelated codes in between."""
    if isinstance(texts, str):
        texts = texts.split()
    series, damaged, parts = None, 0, {}
    for text in texts:
        text = text.strip() if isinstance(text, str) else ''
        if not text.startswith('PWQ'):
            continue
        if not text.startswith('PWQ1/'):
            raise UnblockError('unsupported_version')
        match = re.fullmatch(r'(PWQ1/([0-9a-f]{16})/([1-9][0-9]{0,2})/([1-9][0-9]{0,2})/)([0-9a-f]{8})/([\w-]+)', text,
                             re.ASCII)
        try:
            if not match or f'{zlib.crc32((match[1] + match[6]).encode()):08x}' != match[5]:
                raise ValueError
            if len(match[6]) > 4 * ((MAX_QR + 64) // 3):
                raise ValueError
            part = base64.b64decode(match[6] + '=' * (-len(match[6]) % 4), b'-_', validate=True)
        except ValueError:
            damaged += 1
            continue
        ident, number, total = match[2], int(match[3]), int(match[4])
        if series not in (None, (ident, total)) or number > total or parts.setdefault(number, part) != part:
            raise UnblockError('different_series')
        if sum(len(item) for item in parts.values()) > MAX_QR + 64:
            raise UnblockError('chunk_damaged')
        series = ident, total
    if series is None:
        raise UnblockError('chunk_damaged' if damaged else 'no_chunks')
    return Collected(series[1], parts, series[0], damaged)


def join_chunks(texts) -> bytes:
    """The data of `qr_chunks`. While codes are missing, the error lists their numbers."""
    found = collect_chunks(texts)
    if found.missing:
        raise UnblockError('chunk_damaged' if found.damaged else 'chunks_missing', ', '.join(map(str, found.missing)))
    body = b''.join(found.parts[number] for number in range(1, found.total + 1))
    if body[:1] not in (b'z', b'r'):
        raise UnblockError('chunk_damaged')
    data, unpacker = body[1:], zlib.decompressobj()
    if body[:1] == b'z':
        try:
            data = unpacker.decompress(data, MAX_QR + 1)
            if not unpacker.eof or unpacker.unused_data:
                data = b''
        except zlib.error:
            data = b''
    if not 0 < len(data) <= MAX_QR or hashlib.sha256(data).hexdigest()[:16] != found.ident:
        raise UnblockError('chunk_damaged')
    return data


# --- Mirrors of a release -----------------------------------------------------

@dataclass(frozen=True)
class Mirror:
    """One place with the files of one release. `base` may be private, so it stays out of repr."""

    id: str
    version: str
    base: str = field(repr=False)

    def url(self, name):
        return self.base + quote(name)


def _base(text):
    valid = False
    with suppress(TypeError, ValueError, AttributeError):
        parts = urlsplit(text)
        valid = (parts.scheme == 'https' and parts.hostname and parts.username is None and not parts.query
                 and not parts.fragment and len(text) <= 2048 and re.fullmatch(r'[\x21-\x7e]+', text)
                 and '..' not in parts.path.split('/') and parts.port != 0)     # a broken port raises here
    if not valid:
        raise UnblockError('invalid_url')
    return text.rstrip('/') + '/'


def mirrors(version=None, *, github=True, gitlab=None, archive=None, own=(), ipfs=None) -> tuple:
    """Where the files of a release may be. Only GitHub is known to exist, the owner names the rest.

    gitlab   the project's address. Its release needs links with `direct_asset_path` "/<file name>"
             (docs.gitlab.com, Release links API)
    archive  the identifier of an archive.org item
    own      one https folder address or several
    ipfs     (gateway address, CID of a folder), as in the IPFS path gateway specification
    """
    from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL

    version = PRODUCT_VERSION if version is None else version
    if type(version) is not str or not _VERSION.fullmatch(version):
        raise UnblockError('invalid_release')
    found = []
    if github:
        found.append(('github', f'{PROJECT_URL}/releases/download/v{version}/'))
    if gitlab is not None:
        found.append(('gitlab', _base(gitlab) + f'-/releases/v{version}/downloads/'))
    if archive is not None:
        if type(archive) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}', archive):
            raise UnblockError('invalid_mirror')
        found.append(('archive', f'https://archive.org/download/{archive}/'))
    for number, address in enumerate((own,) if isinstance(own, str) else own, 1):
        found.append((f'own-{number}', _base(address)))
    if ipfs is not None:
        gateway, cid = ipfs
        if type(cid) is not str or not re.fullmatch('Qm[1-9A-HJ-NP-Za-km-z]{44}|b[a-z2-7]{58,110}', cid):
            raise UnblockError('invalid_mirror')
        found.append(('ipfs', _base(gateway) + f'ipfs/{cid}/'))
    if not found:
        raise UnblockError('no_mirrors')
    return tuple(Mirror(ident, version, base) for ident, base in found)


def fetcher(proxy=None, timeout=900):
    """A `fetch` with room for an installer, directly or through a node that already works."""
    from ..nodes import public_nodes

    return public_nodes.fetcher(proxy=proxy, max_bytes=MAX_FILE, timeout=timeout)


async def _get(fetch, url):
    """The body, or a code. One broken mirror must not stop the others."""
    try:
        quick = inspect.iscoroutinefunction(fetch) or inspect.iscoroutinefunction(getattr(fetch, '__call__', None))
        body = fetch(url) if quick else await asyncio.to_thread(fetch, url)
        if inspect.isawaitable(body):
            body = await body
        if not isinstance(body, (bytes, bytearray)) or not body:
            return None, 'wrong_answer'
        return bytes(body), 'file_too_large' if len(body) > MAX_FILE else None
    except UnblockError as exc:
        return None, exc.code
    except Exception:                   # the text of a network error contains the address
        return None, 'unreachable'


@dataclass(frozen=True)
class Downloaded:
    item: Item
    mirror: str
    failures: dict                      # mirror id -> code, for the places tried before


async def download(name, sources, fetch, *, sha256=None) -> Downloaded:
    """One file of a release from the first mirror that has the right bytes.

    The checksum comes from this application, from a signed `updates.json` on any of the
    mirrors, or from `sha256`, which the person got in a way they trust. No copy holds the
    sums of its own release, so for that one the list on GitHub counts too. Without a sum
    nothing is downloaded: the code is `unverified`. `fetch(url)` returns bytes and may
    be async. https alone proves nothing here, a mirror can hold a changed file.
    """
    from proxy_workbench.base.branding import PRODUCT_VERSION

    sources = tuple(sources)
    if not sources:
        raise UnblockError('no_mirrors')
    if type(name) is not str or not _NAME.fullmatch(name):
        raise UnblockError('invalid_file_name')
    version = sources[0].version
    if any(source.version != version for source in sources):
        raise UnblockError('invalid_release')
    if sha256 is not None:
        sha256 = str(sha256).strip().lower()
        if not _SHA256.fullmatch(sha256):
            raise UnblockError('invalid_checksum')
    known = await asyncio.to_thread(_Known)
    expected = known.sums.get((version, name))
    if expected is None and sha256 is None:
        for source in sources:
            raw, code = await _get(fetch, source.url(EVIDENCE))
            if code is None and len(raw) <= _MAX_MANIFEST:
                known._signed(raw)
                expected = known.sums.get((version, name))
            if expected is not None:
                break
        else:
            official = mirrors(version)[0]
            if version == PRODUCT_VERSION and official in sources:
                raw, code = await _get(fetch, official.url(SUMS))
                if code is None and len(raw) <= _MAX_MANIFEST:
                    known._sums('listed', version, raw)
                    expected = known.sums.get((version, name))
            if expected is None:
                raise UnblockError('unverified', name)
    if sha256 is not None and expected not in (None, sha256):
        raise UnblockError('wrong_checksum', name)      # the person was given the sum of another file
    verdict = known.digests[expected] if expected else Verdict('given', version, name)
    failures = {}
    for source in sources:
        body, code = await _get(fetch, source.url(name))
        if code is None:
            digest = (await asyncio.to_thread(hashlib.sha256, body)).hexdigest()
            if digest == (expected or sha256):
                if verdict.code == 'listed':
                    _listed[version, name] = digest
                return Downloaded(Item(name, len(body), digest, verdict, content=body), source.id, failures)
            # A page about an error or a block is not an attack.
            code = 'wrong_answer' if body[:256].lstrip()[:1] == b'<' else 'altered'
        failures[source.id] = code
    raise UnblockError('mirrors_failed', ', '.join(f'{ident}: {code}' for ident, code in failures.items()))
