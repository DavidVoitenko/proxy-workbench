"""Named profile documents, revision selection and profile operations for /v1."""
from __future__ import annotations

import sqlite3

from . import v1 as apiv1
from .collections import _close
from proxy_workbench.base.i18n import tr


def _profile_dict(record):
    return record.as_dict() if hasattr(record, 'as_dict') else {
        'id': getattr(record, 'id', None), 'name': getattr(record, 'name', None),
        'revision': getattr(record, 'revision', None)}


def spec_of(body, base=None):
    """The profile document out of a request body.

    The route declares the fields of a profile in the flat shape the user edits
    (targets, rule, k, attempts); the store takes the structured spec. Updates
    retain fields that the caller did not change.
    """
    body = dict(body or {})
    body.pop('name', None)
    body.pop('revision', None)
    for field in ('max_age_seconds', 'connect_timeout_s', 'timeout_s', 'max_bytes', 'parent_id'):
        if body.get(field) is not None:
            raise apiv1.field_error(field, 'this option is not supported by named profiles')
        body.pop(field, None)
    rule = body.pop('rule', None)
    k = body.pop('k', None)
    spec = base.as_dict() if base is not None else {}
    spec.pop('version', None)
    spec.update({name: value for name, value in body.items() if value is not None})
    if base is not None and rule is None and k is None:
        return spec
    # The route speaks the service-set vocabulary (all/any/at_least_k) and the
    # store speaks the optional-target rule (none/all/any/at_least).  "all"
    # over an empty optional set is not a weaker rule, it is an impossible one,
    # so it is carried as "none" there; the required targets combine through
    # their own ``min_success``.
    optional = [item for item in (spec.get('targets') or [])
                if isinstance(item, dict) and item.get('kind') == 'optional']
    mode = {'at_least_k': 'at_least'}.get(rule, rule) or (
        base.optional_rule.mode if base is not None else 'all')
    if mode != 'none' and not optional:
        mode = 'none'
    spec['optional_rule'] = {'mode': mode, 'k': int(k if k is not None else (
        base.optional_rule.k if base is not None else 1))}
    return spec


class ProfileOperationsMixin:
    """Read, validate and update named profiles through their store."""

    def _profile_store(self):
        from proxy_workbench.proxies.checks import profiles as profiles_module
        try:
            conn = self.writable_connection()
        except apiv1.ApiError:
            return None, None
        try:
            profiles_module.verify_schema(conn)
            return profiles_module.ProfileStore(conn), conn
        except Exception:
            _close(conn)
            return None, None

    def _op_profiles_create(self, call):
        from proxy_workbench.proxies.checks import profiles as profiles_module
        store, conn = self._profile_store()
        if store is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no writable database'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        body = call.body or {}
        name = str(body.get('name') or '').strip()
        try:
            spec = profiles_module.create_spec(**spec_of(body))
            ref = store.create(name, spec)
        except profiles_module.ProfileError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc),
                                 details={'name': name}) from None
        finally:
            _close(conn)
        return {'id': ref.profile_id, 'revision': ref.revision, 'name': name}

    def _op_profiles_update_version(self, call):
        from proxy_workbench.proxies.checks import profiles as profiles_module
        store, conn = self._profile_store()
        if store is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no writable database'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        identifier = str(call.params.get('id') or '')
        profile_id, _, revision = identifier.partition('@')
        body = call.body or {}
        try:
            current = store.head(profile_id)
            if call.expected_revision is not None and \
                    int(call.expected_revision) != int(current.revision):
                # The caller edited an older version: refuse instead of
                # overwriting what it never saw.
                raise apiv1.ApiError(
                    'E_CONFLICT_REVISION',
                    details={'expected': call.expected_revision, 'current': current.revision,
                             'profile_id': profile_id},
                    action=tr('перечитайте профиль и повторите',
                              'read the profile again and retry'))
            ref = store.update(profile_id, profiles_module.create_spec(**spec_of(body, current.spec)),
                               base_revision=current.revision, name=body.get('name'))
        except profiles_module.ProfileError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc),
                                 details={'profile_id': profile_id}) from None
        finally:
            _close(conn)
        return {'id': ref.profile_id, 'revision': ref.revision,
                'name': body.get('name') or current.name,
                'profile_id': ref.profile_id, 'profile_revision': ref.revision}

    def _op_profiles_list(self, call):
        conn = self.connection()
        try:
            rows = [dict(row) for row in conn.execute(
                'SELECT id, name, revision, parent_id, digest, created_at, archived_at, is_default '
                'FROM profiles WHERE name IS NOT NULL ORDER BY created_at, id')] if conn is not None else []
        except sqlite3.Error:
            rows = []
        finally:
            _close(conn)
        return self._paged(call, self._guard_objects(rows, call, 'id', 'profiles'), 'profiles')

    def _op_profiles_get(self, call):
        """One profile version, or its head when the caller does not name one.

        Rows are stored as ``<profile_id>@<revision>``, so a bare id addresses
        the head: the newest version, which is the one a reader means.
        """
        from proxy_workbench.proxies.checks import profiles as profiles_module
        wanted = str(call.params.get('id') or '')
        profile_id, _, revision = wanted.partition('@')
        store, conn = self._profile_store()
        try:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
            record = store.get(profile_id, int(revision)) if revision else store.head(profile_id)
        except profiles_module.ProfileError as exc:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted},
                                 action=str(exc)) from None
        except ValueError:
            raise apiv1.field_error('id', 'profile revision must be an integer') from None
        finally:
            _close(conn)
        item = dict(id=record.ref.profile_id, profile_id=record.ref.profile_id,
                    revision=record.ref.revision, name=record.name, digest=record.digest,
                    created_at=record.created_at, archived_at=record.archived_at,
                    is_default=record.is_default)
        guarded = self._guard_objects([item], call, 'id', 'profiles')
        if not guarded:
            # A forbidden object and a missing one answer alike.
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return guarded[0]

    def _op_profiles_presets(self, call):
        """The ready sets of checks, with ``targets`` and ``rule`` as ``POST /v1/profiles`` takes them."""
        from proxy_workbench.proxies.checks import service_catalog as servicecatalog
        items = []
        for item in servicecatalog.load_catalog().service_sets:
            preset = {'id': item.set_id, 'version': item.version, 'name': tr(item.title_ru, item.title_en),
                      'description': tr(item.description_ru, item.description_en),
                      'targets': [{'id': name, 'kind': kind} for kind in ('required', 'optional')
                                  for name in getattr(item, kind)],
                      'rule': {'at_least': 'at_least_k', 'none': 'all'}.get(item.combination, item.combination)}
            if item.combination == 'at_least':
                preset['k'] = item.min_passes
            items.append(preset)
        return {'items': items, 'stream_id': 'presets', 'next_seq': None}

    def _op_profiles_validate(self, call):
        from proxy_workbench.proxies.checks import profiles as profiles_module
        def action(workbench):
            store = workbench.profiles()
            record = self._selected_profile(store, call)
            record.spec.validate()
            return {'valid': True, 'profile': profiles_module.export_profile(
                store, record.profile_id, revision=record.revision)}
        return self._with_workbench(action)

    @staticmethod
    def _selected_profile(store, call):
        """Resolve the named profile or explicit revision addressed by a route."""
        from proxy_workbench.proxies.checks import profiles as profiles_module
        wanted = str(call.params.get('id') or '')
        profile_id, _, revision = wanted.partition('@')
        try:
            return store.get(profile_id, int(revision) if revision else None)
        except profiles_module.ProfileError as exc:
            if exc.code == profiles_module.E_STATE_PROFILE_UNKNOWN:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'id': wanted}) from None
            raise
        except ValueError:
            raise apiv1.field_error('id', 'profile revision must be an integer') from None

    def _op_profiles_clone(self, call):
        def action(workbench):
            store = workbench.profiles()
            source = self._selected_profile(store, call)
            name = str((call.body or {}).get('name') or f'{source.name} copy')
            ref = store.copy(source.profile_id, new_name=name, revision=source.revision)
            return {'id': ref.profile_id, 'revision': ref.revision, 'name': name,
                    'profile_id': ref.profile_id, 'profile_revision': ref.revision}
        return self._with_workbench(action)

    def _op_profiles_archive(self, call):
        def action(workbench):
            store = workbench.profiles()
            record = self._selected_profile(store, call)
            store.archive(record.profile_id)
            return {'id': record.profile_id, 'archived': True}
        return self._with_workbench(action)
