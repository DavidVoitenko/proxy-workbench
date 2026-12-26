"""A Desktop signing delegation for one release. Only the installed pin grants trust."""
from __future__ import annotations

import json
import re
import time


FORMAT = 'proxy-workbench-desktop-key-v2'
DAY = 86400
_FIELDS = {'format', 'predecessor', 'successor', 'version', 'issued_at', 'expires_at'}


def message(fields):
    if (type(fields) is not dict or fields.keys() != _FIELDS or fields['format'] != FORMAT
            or any(type(fields[k]) is not str or not re.fullmatch('[a-f0-9]{64}', fields[k])
                   for k in ('predecessor', 'successor'))
            or fields['predecessor'] == fields['successor']
            or type(fields['version']) is not str or len(fields['version']) > 29
            or type(fields['issued_at']) is not int or type(fields['expires_at']) is not int
            or not 0 < fields['issued_at'] < fields['expires_at'] <= fields['issued_at'] + 90 * DAY):
        raise ValueError('bad transition')
    return FORMAT.encode('ascii') + b'\0' + json.dumps(fields, sort_keys=True, separators=(',', ':')).encode('ascii')


def verify(document, trusted, version, *, allow_successor=False, archived=False):
    """Detached exports may omit a version. The updater always requires an exact match."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if (type(document) is not dict or document.keys() != _FIELDS | {'signature'}
            or type(document['signature']) is not str or not re.fullmatch('[a-f0-9]{128}', document['signature'])):
        raise ValueError('bad transition')
    data = message({k: document[k] for k in _FIELDS})
    old, new = (bytes.fromhex(document[k]) for k in ('predecessor', 'successor'))
    if trusted != old and (not allow_successor or trusted != new):
        raise InvalidSignature
    Ed25519PublicKey.from_public_bytes(old).verify(bytes.fromhex(document['signature']), data)
    if document['version'] != version:
        raise ValueError('wrong transition version')
    # A receipt signed by the key already in this build needs no delegation.
    if not (archived and trusted == new) and not document['issued_at'] <= time.time() < document['expires_at']:
        raise ValueError('transition outside validity period')
    return new
