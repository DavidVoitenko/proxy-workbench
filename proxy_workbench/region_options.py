"""Desktop review, local package installation and selection. No settings writes."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

from . import region_presets
from .region_presets import PresetError


PUBLIC_KEY = 'region-publisher.pub'


def _publisher(data, supplied):
    """A separately provisioned regional key takes precedence over the form."""
    if type(supplied) is not str or supplied and not re.fullmatch('[a-fA-F0-9]{64}', supplied):
        raise PresetError('invalid_public_key')
    path = Path(data) / PUBLIC_KEY
    try:
        path.lstat()
    except FileNotFoundError:
        if not supplied:
            raise PresetError('publisher_required') from None
        return supplied.lower()
    except OSError:
        raise PresetError('invalid_publisher') from None
    try:
        raw = region_presets._read(path)
    except PresetError:
        raise PresetError('invalid_publisher') from None
    if not re.fullmatch(rb'[a-fA-F0-9]{64}(?:\r?\n)?', raw):
        raise PresetError('invalid_publisher')
    key = raw.strip().decode('ascii').lower()
    if supplied and supplied.lower() != key:
        raise PresetError('invalid_publisher')
    return key


def action(app, payload):
    """Never accept a filesystem path from the desktop form."""
    if type(payload) is not dict or payload.get('action') not in ('show', 'apply', 'preview', 'install'):
        raise PresetError('invalid_request')
    fields = {'action', 'country', 'public_key'}
    upload = payload['action'] in ('preview', 'install')
    if upload:
        fields.add('package')
    if payload['action'] in ('install', 'apply'):
        if payload.get('confirm') is not True:
            raise PresetError('confirmation_required')
        fields.update(('revision', 'confirm'))
        revision = payload.get('revision')
        if type(revision) is not int or not 1 <= revision <= 2**53 - 1:
            raise PresetError('invalid_request')
        # Existing callers can still apply an installed revision by number.
        if upload or 'digest' in payload:
            fields.add('digest')
        if upload:
            fields.add('preview_sha256')
        for field in fields & {'digest', 'preview_sha256'}:
            if type(payload.get(field)) is not str or not re.fullmatch('[0-9a-f]{64}', payload[field]):
                raise PresetError('invalid_request')
    if payload.keys() != fields:
        raise PresetError('invalid_request')
    key = _publisher(app.data, payload['public_key'])
    if upload:
        result = region_presets.desktop_package(
            app.data, payload['package'], payload['country'], key, install_digest=payload.get('digest'),
            revision=payload.get('revision'), preview_sha256=payload.get('preview_sha256'))
    else:
        result = region_presets.desktop_selection(
            app.data, payload['country'], key, revision=payload.get('revision'), digest=payload.get('digest'))
    return dict(result, publisher=hashlib.sha256(bytes.fromhex(key)).hexdigest())
