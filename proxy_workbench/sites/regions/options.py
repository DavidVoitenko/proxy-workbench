"""Desktop review, local package installation, selection and separate mirror approval."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
from pathlib import Path
import re
from types import SimpleNamespace

from . import presets as region_presets
from .presets import PresetError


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
    if type(payload) is not dict or payload.get('action') not in (
            'show', 'apply', 'preview', 'install', 'preview_mirrors', 'apply_mirrors'):
        raise PresetError('invalid_request')
    fields = {'action', 'country', 'public_key'}
    operation = payload['action']
    upload = operation in ('preview', 'install')
    mirrors = operation in ('preview_mirrors', 'apply_mirrors')
    if upload:
        fields.add('package')
    if mirrors:
        fields.add('language')
        if payload.get('language') not in ('en', 'ru'):
            raise PresetError('invalid_language')
    if operation in ('install', 'apply', 'apply_mirrors'):
        if payload.get('confirm') is not True:
            raise PresetError('confirmation_required')
        fields.add('confirm')
    if mirrors or operation in ('install', 'apply'):
        fields.add('revision')
        revision = payload.get('revision')
        if type(revision) is not int or not 1 <= revision <= 2**53 - 1:
            raise PresetError('invalid_request')
        # Existing callers can still apply an installed revision by number.
        if mirrors or upload or 'digest' in payload:
            fields.add('digest')
        if operation in ('install', 'apply_mirrors'):
            fields.add('preview_sha256')
        for field in fields & {'digest', 'preview_sha256'}:
            if type(payload.get(field)) is not str or not re.fullmatch('[0-9a-f]{64}', payload[field]):
                raise PresetError('invalid_request')
    if payload.keys() != fields:
        raise PresetError('invalid_request')
    if mirrors:
        from . import mirrors as region_mirrors
        args = SimpleNamespace(data=app.data, country=payload['country'], public_key=payload['public_key'],
                               language=payload['language'], confirm_mirrors=(
                                   [payload['preview_sha256']] if operation == 'apply_mirrors' else None))
        return region_mirrors.run(args, reviewed=(revision, payload['digest']))
    key = _publisher(app.data, payload['public_key'])
    if upload:
        preview = getattr(app, 'vpn_preview', None)
        with ExitStack() as locks:
            if preview is not None:
                # Match the owner action lock order and pin this listener through publication.
                locks.enter_context(preview.lock)
                locks.enter_context(preview.subscriptions._lock)
                locks.enter_context(preview.desk.lock)
            result = region_presets.desktop_package(
                app.data, payload['package'], payload['country'], key, install_digest=payload.get('digest'),
                revision=payload.get('revision'), preview_sha256=payload.get('preview_sha256'), preview=preview)
    else:
        result = region_presets.desktop_selection(
            app.data, payload['country'], key, revision=payload.get('revision'), digest=payload.get('digest'))
    return dict(result, publisher=hashlib.sha256(bytes.fromhex(key)).hexdigest())
