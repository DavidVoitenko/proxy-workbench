"""Desktop review, local package installation and selection. No settings writes."""
from __future__ import annotations

import hashlib
import re

from . import region_presets
from .region_presets import PresetError


def action(app, payload):
    """Never accept a filesystem path from the desktop form."""
    if type(payload) is not dict or payload.get('action') not in ('show', 'apply', 'preview', 'install'):
        raise PresetError('invalid_request')
    apply = payload['action'] == 'apply'
    fields = {'action', 'country', 'public_key'}
    upload = payload['action'] in ('preview', 'install')
    if upload:
        fields.add('package')
    if payload['action'] == 'install':
        fields.update(('digest', 'confirm'))
        if payload.get('confirm') is not True:
            raise PresetError('confirmation_required')
        if type(payload.get('digest')) is not str or not re.fullmatch('[0-9a-f]{64}', payload['digest']):
            raise PresetError('invalid_request')
    if apply:
        if payload.get('confirm') is not True:
            raise PresetError('confirmation_required')
        fields.update(('revision', 'confirm'))
        revision = payload.get('revision')
        if type(revision) is not int or not 1 <= revision <= 2**53 - 1:
            raise PresetError('invalid_request')
    if payload.keys() != fields:
        raise PresetError('invalid_request')
    country, key = payload['country'], payload['public_key']
    if type(key) is not str or not re.fullmatch('[a-fA-F0-9]{64}', key):
        raise PresetError('invalid_public_key')
    if upload:
        result = region_presets.desktop_package(app.data, payload['package'], country, key,
                                                install_digest=payload.get('digest'))
        return dict(result, publisher=hashlib.sha256(bytes.fromhex(key)).hexdigest())

    # The public preset API returns one language per read. Never mix two
    # releases if another process installs a package between those reads.
    english = region_presets.show(app.data, country, key, language='en')
    if apply:
        if english['revision'] != revision:
            raise PresetError('revision_changed')
        russian = region_presets.select(app.data, country, key, language='ru', confirmed=True)
    else:
        russian = region_presets.show(app.data, country, key, language='ru')
    if any(english[field] != russian[field] for field in ('country', 'revision', 'expires_at', 'options')):
        raise PresetError('revision_changed')
    return dict(english, warning={'en': english['warning'], 'ru': russian['warning']})
