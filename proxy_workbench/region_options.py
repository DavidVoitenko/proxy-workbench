"""Desktop review of an installed signed regional preset. No settings writes."""
from __future__ import annotations

import re

from . import region_presets
from .region_presets import PresetError


def action(app, payload):
    """Return only the selected check parameters and the two signed warnings."""
    if type(payload) is not dict or payload.get('action') not in ('show', 'apply'):
        raise PresetError('invalid_request')
    apply = payload['action'] == 'apply'
    fields = {'action', 'country', 'public_key'}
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
