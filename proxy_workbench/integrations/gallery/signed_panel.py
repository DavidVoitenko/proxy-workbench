"""Local Desktop adapter for signed gallery releases. No client paths."""
import base64
import re
import sqlite3

from proxy_workbench.base.storage import db
from . import profiles as profile_gallery, signed
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog


def _decode(value, limit):
    if type(value) is not str or not 0 < len(value) <= 4 * ((limit + 2) // 3):
        raise signed.ReleaseError('invalid_release')
    raw = base64.b64decode(value, validate=True)
    if len(raw) > limit or base64.b64encode(raw).decode('ascii') != value:
        raise signed.ReleaseError('invalid_release')
    return raw


def handler(app, payload):
    if type(payload) is not dict or payload.get('action') not in ('plan', 'install'):
        return dict(ok=False, code='invalid_request')
    install = payload['action'] == 'install'
    fields = {'action', 'content', 'public_key', 'publisher'}
    if install:
        fields.update(('confirm', 'confirm_sha256'))
    if (payload.keys() != fields or install and (
            payload['confirm'] is not True or type(payload['confirm_sha256']) is not str
            or not re.fullmatch('[a-f0-9]{64}', payload['confirm_sha256']))):
        return dict(ok=False, code='invalid_request')
    try:
        public = signed._parse_public(_decode(payload['public_key'], 66))
        raw = _decode(payload['content'], signed._LIMIT)
        envelope, doc, entries, result = signed._review(raw, payload['publisher'], public)
        folder = signed._folder(app.data)
        confirmation = signed._plan(folder, doc, result['sha256'])
        if not install:
            return dict(result, confirm_sha256=confirmation,
                        entries=[entry.as_dict() for entry in entries])
        if confirmation != payload['confirm_sha256']:
            return dict(ok=False, code='confirmation_changed')
        signed._check_lock(folder)
        with profile_gallery._desktop_lock(app):
            signed._commit(app.data, folder, envelope, doc, public, result['sha256'], confirmation)
        return dict(result, installed=True)
    except signed.ReleaseError as exc:
        return dict(ok=False, code=str(exc))
    except (profile_gallery.GalleryError, profiles.ProfileError, servicecatalog.CatalogError,
            TypeError, ValueError, OverflowError):
        return dict(ok=False, code='invalid_release')
    except (OSError, sqlite3.Error, db.DbError, RuntimeError):
        return dict(ok=False, code='unavailable')
