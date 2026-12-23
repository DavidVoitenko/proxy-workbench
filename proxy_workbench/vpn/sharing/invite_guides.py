"""Signed, offline installation notes for the invitation page and printed guide."""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.sites.regions import presets as releases
from .. import distribution as storage
from proxy_workbench.base.file_vault import _sync_directory
from proxy_workbench.base.route_policy import unique_fields
from ..exits import VpnError


PUBLIC_KEY = 'PROXY_WORKBENCH_INVITE_GUIDES_KEY'
_SING = 'https://sing-box.sagernet.org/'
_SOURCES = {
    ('android', 'sing-box'): _SING,
    ('ios', 'sing-box'): _SING,
    ('android', 'clash'): 'https://github.com/MetaCubeX/ClashMetaForAndroid',
    ('android', 'hiddify'): 'https://hiddify.com/app/How-to-install-Hiddify-app/',
    ('linux', 'clash'): None,
}
_FIELDS = {'schema', 'revision', 'issued_at', 'expires_at', 'entries'}
# Plain sentences only. Addresses, markup and invitation IDs cannot be notes.
_NOTE = re.compile(r"""[а-яА-ЯёЁA-Za-z0-9 ,.!?'’«»"()–—-]+""")
_LIMIT = 16384


def signing_bytes(payload):
    return b'proxy-workbench/invite-guides/v1\0' + json.dumps(
        payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def _validate(payload):
    if (type(payload['schema']) is not int or payload['schema'] != 1
            or type(payload['revision']) is not int or not 1 <= payload['revision'] < 2**53
            or type(payload['issued_at']) is not int or type(payload['expires_at']) is not int
            or not 0 < payload['issued_at'] < payload['expires_at'] < 253402300800
            or type(payload['entries']) is not list or not 1 <= len(payload['entries']) <= 2 * len(_SOURCES)):
        raise VpnError('invalid_catalog')
    seen = set()
    for row in payload['entries']:
        if type(row) is not dict or row.keys() != {'platform', 'language', 'client', 'note', 'url'}:
            raise VpnError('invalid_guide')
        pair = row['platform'], row['client']
        key = (*pair, row['language'])
        note = row['note']
        if (not all(type(field) is str for field in key) or pair not in _SOURCES
                or row['language'] not in ('ru', 'en') or key in seen or row['url'] != _SOURCES[pair]
                or type(note) is not str or not 1 <= len(note) <= 300 or note != note.strip()
                or not _NOTE.fullmatch(note) or re.search(r'\.\S', note)):
            raise VpnError('invalid_guide')
        seen.add(key)


def _read(path, public_key):
    if type(public_key) is not str or not re.fullmatch('[a-fA-F0-9]{64}', public_key):
        raise VpnError('invalid_public_key')
    with storage._read(storage._local(path), private=False) as (stream, info):
        if not 0 < info.st_size <= _LIMIT:
            raise VpnError('invalid_file')
        raw = stream.read(_LIMIT + 1)
        if len(raw) != info.st_size:
            raise VpnError('invalid_file')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if type(doc) is not dict or doc.keys() != _FIELDS | {'signature'}:
            raise ValueError
        encoded = doc.pop('signature')
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode('ascii') != encoded:
            raise ValueError
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(signature, signing_bytes(doc))
    except (ValueError, TypeError, RecursionError, InvalidSignature, UnsupportedAlgorithm):
        raise VpnError('invalid_signed_catalog') from None
    _validate(doc)
    return raw, doc


def _latest(folder, public_key):
    storage._safe(folder.lstat(), directory=True)
    path = releases._latest(folder)
    if path is None:
        return None
    raw, payload = _read(path, public_key)
    if releases._filename(payload, raw) != path.name:
        raise VpnError('invalid_store')
    return payload


def install(data, source, *, now=None):
    """The newest immutable file sets the floor even after it expires."""
    public_key = os.environ.get(PUBLIC_KEY)
    raw, payload = _read(source, public_key)
    releases._current(payload, releases._clock(now))
    folder = storage._local(data) / 'invite-guides'
    folder.mkdir(mode=0o700, exist_ok=True)
    before = folder.lstat()
    storage._safe(before, directory=True)
    with releases._install_lock(folder, blocking=True):
        previous = _latest(folder, public_key)
        if previous and previous['revision'] >= payload['revision']:
            raise VpnError('revision_not_newer')
        releases._current(payload, releases._clock(now))
        corporate_bundle.publish_private_file(folder / releases._filename(payload, raw), raw, expected_parent=before)
        _sync_directory(folder)
    return payload['revision']


def for_page(data, now):
    """None preserves the unconfigured page. An unavailable configured catalog has no links."""
    public_key = os.environ.get(PUBLIC_KEY)
    try:
        if public_key is None and not os.path.lexists(Path(data) / 'invite-guides'):
            return None
        payload = _latest(storage._local(data) / 'invite-guides', public_key)
        if payload:
            releases._current(payload, releases._clock(now))
            return dict(revision=payload['revision'], entries=payload['entries'], expires_at=payload['expires_at'],
                        ttl_ms=int((payload['expires_at'] - now) * 1000))
    except (OSError, ValueError, TypeError, RuntimeError):
        pass
    return {}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True)
    parser.add_argument('--install', required=True)
    args = parser.parse_args(argv)
    try:
        revision = install(args.data, args.install)
    except (VpnError, releases.PresetError) as error:
        print(json.dumps(dict(ok=False, code=error.code)))
    except (OSError, ValueError, TypeError, RuntimeError):
        print(json.dumps(dict(ok=False, code='storage_error')))
    else:
        print(json.dumps(dict(ok=True, revision=revision)))
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
