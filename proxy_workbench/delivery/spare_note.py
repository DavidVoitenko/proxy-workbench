"""The signed note of the spare places: the newest version, its files and the versions that were taken back.

GitHub names a version itself, and TLS proves that. A spare place is somebody else, or a copy that has stayed behind. So
the note is signed with the dedicated update key SPARE_SIGNING_KEY (separate from LIST_SIGNING_KEY for server lists):

    {"format": "proxy-workbench/spare/v1", "text": "<JSON>", "signature": "<base64>"}

The signature covers PURPOSE and the bytes of `text`. The text of a list begins with "# signed 1 ", that of its manifest with
"version 1" and that of a file without internet with its own purpose. None of them can begin like this one, so a list never
passes for a program, and a note never passes for a list.

The same rule is in native/android-vpn/src/update/SpareNote.java, and tests/fixtures/spare/ is read by the tests of both.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
import json
import re

FORMAT = 'proxy-workbench/spare/v1'
PURPOSE = FORMAT.encode('ascii') + b'\0'
NAME = 'updates.json'
MAX_NOTE = 64 << 10
#: A file larger than 100 MiB is refused by a branch of GitHub, and a small piece is soon repeated after a break.
PIECE = 16 << 20
#: The phone takes its file in one piece. GitHub warns about everything above 50 MiB.
WHOLE = 48 << 20
MAX_FILE = 512 << 20
MAX_WITHDRAWN = 32
#: Whoever signs a new version has the first. The second lies apart, for the day when the first is lost.
#: Run `python packaging/spare_key.py` before releasing 4.8.0; until then these stay placeholders.
KEYS = ('UNSET_SPARE_KEY_PRIMARY',
        'UNSET_SPARE_KEY_BACKUP')
#: Places that may hold the files. Every other place has the note alone.
HOLDERS = ('github_raw', 'jsdelivr')

_HEX64 = re.compile(r'[0-9a-f]{64}')

_VERSION = re.compile(r'(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}')
_FILE = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._-]{0,118}[A-Za-z0-9]')
_DIGEST = re.compile(r'[0-9a-f]{64}')
_COMMIT = re.compile(r'(?:[0-9a-f]{40})?')


class Refused(Exception):
    """`foreign`: not a note at all. `not_signed`: somebody else wrote it. `unavailable`: nothing here can check it."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Piece:
    path: str               # below the folder of the files
    size: int
    sha256: str


@dataclass(frozen=True)
class File:
    version: str
    name: str
    size: int
    sha256: str
    pieces: tuple[Piece, ...]


@dataclass(frozen=True)
class Note:
    version: str            # empty when nothing is offered and the note only takes versions back
    made: int
    withdrawn: tuple[str, ...]
    places: dict = field(hash=False)
    files: dict = field(hash=False)


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _need(valid):
    if not valid:
        raise ValueError


def _whole(value, limit):
    _need(type(value) is int and 0 < value <= limit)
    return value


def _file(version, name, row):
    _need(_FILE.fullmatch(name) and version in name and type(row) is dict)
    size, digest, sizes = _whole(row['size'], MAX_FILE), row['sha256'], row['pieces']
    _need(type(digest) is str and _DIGEST.fullmatch(digest) and type(sizes) is list and 0 < len(sizes) <= 99)
    pieces = []
    for number, (length, part) in enumerate(sizes, 1):
        _need(type(part) is str and _DIGEST.fullmatch(part))
        ending = f'.{number:02d}' if len(sizes) > 1 else ''
        pieces.append(Piece(f'v{version}/{name}{ending}', _whole(length, WHOLE), part))
    _need(sum(piece.size for piece in pieces) == size and (len(pieces) > 1 or pieces[0].sha256 == digest))
    return File(version, name, size, digest, tuple(pieces))


def understand(text):
    """What a text says whose signature was checked. Fields of a later version are passed over."""
    row = json.loads(text, object_pairs_hook=_unique)
    _need(type(row) is dict)
    version, withdrawn, places, files = row['version'], row['withdrawn'], row['places'], row['files']
    _need(type(version) is str and (not version or _VERSION.fullmatch(version)))
    _need(type(withdrawn) is list and len(withdrawn) <= MAX_WITHDRAWN
          and all(type(item) is str and _VERSION.fullmatch(item) for item in withdrawn) and version not in withdrawn)
    _need(type(places) is dict and type(files) is dict and len(files) <= 40 and bool(files) == bool(version))
    _need(all(type(ref) is str and _COMMIT.fullmatch(ref) for ref in places.values()))
    return Note(version, _whole(row['made'], 1 << 40), tuple(withdrawn),
                {kind: ref for kind, ref in places.items() if kind in HOLDERS},
                {name: _file(version, name, item) for name, item in files.items()})


def ours(raw):
    """Whether this claims to be such a note. An older catalogue under the same name is read as before."""
    try:
        row = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return False
    return type(row) is dict and type(row.get('format')) is str and row['format'].startswith('proxy-workbench/spare/')


def configured(keys=None):
    """Whether real 64-hex Ed25519 public keys are configured instead of placeholders."""
    keys = KEYS if keys is None else keys
    return bool(keys) and all(type(key) is str and bool(_HEX64.fullmatch(key)) for key in keys)


def release_ready(keys=None):
    """Whether the spare update keys are valid, distinct, configured and separate from server-list keys."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from proxy_workbench.unblock.nodes import signed_list

    keys = KEYS if keys is None else keys
    if len(keys) != 2 or not configured(keys) or keys[0] == keys[1]:
        return False
    list_keys = set(signed_list.KEYS)
    if any(key in list_keys for key in keys):
        return False
    for key in keys:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key))
        except ValueError:
            return False
    return True


def _keys(keys):
    if keys is None:
        keys = KEYS
    return [bytes.fromhex(key) for key in keys if type(key) is str and _HEX64.fullmatch(key)]


def verified(purpose, message, signature, keys=None):
    """Whether one of the keys of the project has signed `message` for this purpose."""
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except (ImportError, OSError):
        raise Refused('unavailable') from None
    for key in _keys(keys):
        try:
            Ed25519PublicKey.from_public_bytes(key).verify(signature, purpose + message)
            return True
        except (InvalidSignature, ValueError):
            continue
        except UnsupportedAlgorithm:
            raise Refused('unavailable') from None
    return False


def read(raw, keys=None):
    """The note, or Refused. Nothing in it counts before its signature does."""
    if len(raw) > MAX_NOTE:
        raise Refused('foreign')
    try:
        row = json.loads(raw, object_pairs_hook=_unique)
        _need(type(row) is dict and row['format'] == FORMAT and type(row['text']) is str and type(row['signature']) is str)
        text, signature = row['text'], base64.b64decode(row['signature'], validate=True)
        message = text.encode('utf-8')
    except (ValueError, KeyError, TypeError, RecursionError, binascii.Error):
        raise Refused('foreign') from None
    if len(signature) != 64 or not verified(PURPOSE, message, signature, keys):
        raise Refused('not_signed')
    try:
        return understand(text)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Refused('foreign') from None


def write(*, version, made, withdrawn, places, files, sign):
    """The bytes of a note. `sign(message)` returns the 64 bytes of the signature. For the publisher only."""
    text = json.dumps(dict(version=version, made=made, withdrawn=list(withdrawn), places=places, files=files),
                      sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    understand(text)
    raw = json.dumps(dict(format=FORMAT, text=text, signature=base64.b64encode(sign(PURPOSE + text.encode('utf-8'))).decode('ascii')),
                     indent=1).encode('ascii') + b'\n'
    _need(len(raw) <= MAX_NOTE)
    return raw


def folder(kind, base, ref):
    """Where a place keeps the files. A commit never changes, so no cache can mix two versions there.

    `base` is the address of the note, whose last part is the branch: `.../proxy-workbench/spare` on GitHub and
    `.../proxy-workbench@spare` at jsDelivr.
    """
    base = base.rstrip('/')
    if not ref:
        return base
    return base.rpartition('@' if kind == 'jsdelivr' else '/')[0] + ('@' if kind == 'jsdelivr' else '/') + ref
