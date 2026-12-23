"""Desktop access to an operator-pinned local main. No client-supplied paths or refs."""
from __future__ import annotations

import contextlib
import hashlib
import os
from pathlib import Path
import sqlite3

from proxy_workbench.base.storage import db
from . import profiles as gallery
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog
from .git import LocalGallery, RepositoryError


def _catalog():
    path = os.environ.get('PROXY_WORKBENCH_GALLERY_REPOSITORY', '')
    if not Path(path).is_absolute():
        raise RepositoryError('absolute local clone required')
    repo = LocalGallery(path, os.environ.get('PROXY_WORKBENCH_GALLERY_APPROVED_COMMIT', ''))
    previous = os.environ.get('PROXY_WORKBENCH_GALLERY_FROM_COMMIT') or None
    files, old = repo.read_catalog(previous)
    return repo, previous, files, old


def _entry(raw, filename):
    entry = gallery.validate_entry(gallery._parse_entry_bytes(raw, filename))
    if entry.entry_id + '.json' != filename:
        raise RepositoryError('mismatched gallery ID')
    return entry


def _review(store, filename, raw, old, approved, previous):
    entry = _entry(raw, filename)
    current = store.find(entry.name) if store else None
    update = None
    action = 'create'
    try:
        if current:
            # Even reuse must still match the exact revision seen before the click.
            if current.digest == entry.digest:
                base = entry
            elif old is not None:
                base = _entry(old, filename)
            else:
                raise gallery.GalleryError(gallery.E_GALLERY_SHADOW, 'conflict')
            update = gallery._SyncUpdate(base, current.row_id, None, reviewed=current)
            action, _ = gallery._sync_decision(store, entry, update)
        elif store:
            gallery._install_decision(store, entry, 'fail')
    except gallery.GalleryError as exc:
        if exc.code != gallery.E_GALLERY_SHADOW:
            raise
        action = 'conflict'
    item = dict(id=entry.entry_id, name=entry.name, title=entry.title, summary=entry.summary,
                kind=entry.entry_class, config=entry.spec.as_dict(), action=action,
                sha256=hashlib.sha256(raw).hexdigest())
    if current and action != 'conflict':
        item.update(existing=current.row_id, is_default=current.is_default)
    if action != 'conflict':
        binding = [approved, previous, item]
        item['confirm_sha256'] = hashlib.sha256(gallery._dumps(binding).encode()).hexdigest()
    return item, entry, update


@contextlib.contextmanager
def _reader(app):
    conn = app.read_connection()
    if conn is None:
        yield None
        return
    with contextlib.closing(conn):
        db.assert_current(conn)
        yield profiles.ProfileStore(conn)


def preview(app):
    """Keep bundled and signed choices available if the optional clone is unusable."""
    try:
        repo, previous, files, old = _catalog()
        with _reader(app) as store:
            items = [_review(store, name, raw, old.get(name), repo.approved, previous)[0]
                     for name, raw in files.items()]
        return dict(approved=repo.approved, previous=previous, items=items)
    except (OSError, sqlite3.Error, db.DbError, ValueError, RuntimeError,
            profiles.ProfileError, servicecatalog.CatalogError):
        return dict(unavailable=True)


def apply(app, payload):
    if (set(payload) != {'action', 'id', 'confirm', 'confirm_sha256'}
            or payload['confirm'] is not True
            or type(payload['id']) is not str or not gallery._ENTRY_ID.fullmatch(payload['id'])
            or type(payload['confirm_sha256']) is not str
            or not gallery._SHA256.fullmatch(payload['confirm_sha256'])):
        raise gallery.GalleryError(gallery.E_GALLERY_SCHEMA, 'invalid request')
    try:
        repo, previous, files, old = _catalog()
        name = payload['id'] + '.json'
        if name not in files:
            raise RepositoryError('missing profile')
        with gallery._desktop_lock(app):
            repo.check_main()
            with _reader(app) as store:
                item, entry, update = _review(store, name, files[name], old.get(name), repo.approved, previous)
            if item.get('confirm_sha256') != payload['confirm_sha256']:
                raise RepositoryError('selection changed')
            with app.writable_connection() as conn:
                db.assert_current(conn)
                action, _, ref = gallery._write_install(conn, entry, 'fail', update=update,
                                                       before_commit=repo.check_main)
        return dict(action=action, profile_id=ref.profile_id, revision=ref.revision)
    except RepositoryError as exc:
        raise gallery.GalleryError(gallery.E_GALLERY_CONFIRM, 'changed') from exc
