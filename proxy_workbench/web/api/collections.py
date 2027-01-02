"""Collection, membership and import operations for the local /v1 API.

The router checks permissions and the scope of named collections before
dispatch. WorkbenchService supplies list filtering, pagination, database
access, workbench error translation and job recording.
"""
from __future__ import annotations

import sqlite3
import time

from . import v1 as apiv1
from proxy_workbench.base.i18n import tr


#: The API says "own" and "public" in the user's words; the schema stores the
#: kinds of the contract.  An unknown kind is an error, never a silent default.
COLLECTION_KINDS = {'own': 'private', 'private': 'private',
                    'public': 'public', 'legacy': 'public'}


def schema_public_collection():
    from proxy_workbench.base.storage import db as schema
    return schema.PUBLIC_COLLECTION_ID


def collection_kind(value):
    text = str(value or 'own').strip().lower()
    if text not in COLLECTION_KINDS:
        raise apiv1.field_error('kind', tr('public или own', 'public or own'))
    return COLLECTION_KINDS[text]


#: The routes that really decide whether a collection may hold private addresses.
#: ``allow_private_endpoints`` reaches ``importer.DEFAULT_POLICY``, is recorded in
#: the audit log and is the choice the CLI spells ``--allow-private-endpoints``.
PRIVATE_ENDPOINTS_FIELD = 'allow_private_endpoints'


def _refuse_unsupported_allow_private(body):
    """Refuse a collection-level ``allow_private`` instead of dropping it.

    ``allow_private`` was declared on ``POST /v1/collections`` and
    ``PATCH /v1/collections/{id}`` while the ``collections`` table has no such
    column .  The handlers read ``name``
    and ``kind``, ignored the flag and answered 200, so a client that sent
    ``{"name": "priv", "kind": "own", "allow_private": true}`` was told the
    collection was created and then kept sending private addresses to an import
    that refuses them.  F07 says a parameter is never ignored silently, and
    the cheaper of the two honest answers is a refusal that names the field
    that does work.

    Implementing the flag for real is not a matter of adding a column: the
    policy has to reach every path that writes a member -- ``members``,
    ``imports``, ``merge`` and ``replace`` -- and each of them is a different
    writer.  A flag that is stored but not consulted is the same silent lie
    with a longer fuse, so the field stays refused until the schema and the
    membership writers can honour it together.
    """
    if not isinstance(body, dict) or 'allow_private' not in body:
        return
    value = body.get('allow_private')
    if value is None or value is False:
        # The schema's own default: nothing was asked for, so nothing is
        # refused.  Only an affirmative request can be the wrong promise.
        return
    raise apiv1.field_error(
        'allow_private',
        tr('у коллекции нет такого поля: `collections` хранит только имя и вид, '
           'а приватные адреса разрешаются импорту',
           'a collection has no such column: `collections` stores only a name '
           'and a kind, and private addresses are decided at import time'),
        action=tr(f'передайте `{PRIVATE_ENDPOINTS_FIELD}: true` в '
                  f'`POST /v1/collections/{{id}}/imports` или '
                  f'`POST /v1/collections/{{id}}/imports/preview`',
                  f'send `{PRIVATE_ENDPOINTS_FIELD}: true` to '
                  f'`POST /v1/collections/{{id}}/imports` or '
                  f'`POST /v1/collections/{{id}}/imports/preview` instead'))


def _endpoint_values(body):
    """The endpoint list of a request body, in the shape the route declares.

    ``endpoint_ids`` is declared as a string, so a caller sends
    ``"id1,id2"``; a list is accepted too because the same helper serves the
    internal callers that already hold one.  Both spellings go through the one
    parser, so a value never reaches the membership writer half-read.
    """
    raw = (body or {}).get('endpoint_ids')
    if raw is None:
        return []
    items = raw if isinstance(raw, (list, tuple)) else str(raw).replace('\n', ',').split(',')
    return [str(item).strip() for item in items if str(item).strip()]


def _schema_rows(conn, table):
    if conn is None:
        return []
    try:
        return conn.execute(f'SELECT * FROM {table}').fetchall()
    except sqlite3.Error:
        return []


def _close(conn):
    if conn is not None:
        try:
            conn.close()
        except sqlite3.Error:
            pass


class CollectionOperationsMixin:
    """Handlers for the /v1/collections routes on WorkbenchService."""

    # -- collections --------------------------------------------------------

    def _op_collections_list(self, call):
        conn = self.connection()
        try:
            rows = [dict(row) for row in _schema_rows(conn, 'collections')]
        finally:
            _close(conn)
        return self._paged(call, self._guard_objects(rows, call, 'id', 'collections'), 'collections')

    def _op_collections_get(self, call):
        wanted = call.params.get('id')
        conn = self.connection()
        try:
            rows = [dict(row) for row in _schema_rows(conn, 'collections')]
        finally:
            _close(conn)
        for row in rows:
            if row.get('id') == wanted:
                return self._guard_objects([row], call, 'id', 'collections')[0]
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})

    def _op_collections_create(self, call):
        from proxy_workbench.base.storage import db as schema
        body = call.body or {}
        _refuse_unsupported_allow_private(body)
        name = str(body.get('name') or '').strip()
        if not name:
            raise apiv1.field_error('name', tr('имя коллекции обязательно',
                                                'a collection needs a name'))
        conn = self.writable_connection()
        try:
            identifier = schema.create_collection(
                conn, name, kind=collection_kind(body.get('kind')))
            conn.commit()
        except schema.DbError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc), details={'name': name}) from None
        finally:
            _close(conn)
        return {'id': identifier, 'name': name, 'kind': collection_kind(body.get('kind')),
                'created_at': time.time()}

    @staticmethod
    def _collection_row(conn, identifier):
        """One collection with its revision, or 404; an old file reads as revision 1."""
        row = conn.execute('SELECT * FROM collections WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': identifier})
        found = dict(row)
        found['revision'] = int(found.get('revision') or 1)
        found['archived'] = found.get('archived_at') is not None
        return found

    @staticmethod
    def _check_collection_revision(call, current):
        """``If-Match`` (or ``revision``) must name the revision that is stored now."""
        expected = call.expected_revision
        if expected is not None and int(expected) != current['revision']:
            raise apiv1.ApiError(
                'E_CONFLICT_REVISION', status=409,
                details={'expected': int(expected), 'stored': current['revision']},
                action=tr('перечитайте коллекцию и повторите с её ревизией',
                          'read the collection again and retry with its revision'))

    def _op_collections_update(self, call):
        """Rename, archive or restore a collection under its revision.

        The revision is ``collections.revision`` (migration 20); every change
        moves it by one.  A request that changes nothing leaves it alone.
        """
        from proxy_workbench.base.storage import db as schema
        identifier = call.params.get('id')
        body = call.body or {}
        _refuse_unsupported_allow_private(body)
        conn = self.writable_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            current = self._collection_row(conn, identifier)
            self._check_collection_revision(call, current)
            if body.get('name') is not None:
                name = str(body['name']).strip()
                if not name:
                    raise apiv1.field_error('name', tr('имя не может быть пустым',
                                                        'the name must not be blank'))
                if name != current['name']:
                    schema.rename_collection(conn, identifier, name)
            archived = body.get('archived')
            if archived is True and not current['archived']:
                schema.archive_collection(conn, identifier)
            elif archived is False and current['archived']:
                schema.unarchive_collection(conn, identifier)
            conn.execute('COMMIT')
            return self._collection_row(conn, identifier)
        except schema.DbError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc)) from None
        finally:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            _close(conn)

    def _op_collections_archive(self, call):
        from proxy_workbench.base.storage import db as schema
        identifier = call.params.get('id')
        conn = self.writable_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            current = self._collection_row(conn, identifier)
            self._check_collection_revision(call, current)
            if not current['archived']:
                schema.archive_collection(conn, identifier)
            conn.execute('COMMIT')
            fresh = self._collection_row(conn, identifier)
        except schema.DbError as exc:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'id': identifier}, action=str(exc)) from None
        finally:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            _close(conn)
        return {'id': identifier, 'archived': True, 'revision': fresh['revision']}

    def _op_collections_matches(self, call):
        from proxy_workbench.proxies.own.search import api as private_find_api
        return private_find_api.cached(self, call)

    def _op_collections_matches_batch(self, call):
        from proxy_workbench.proxies.own.search import api as private_find_api
        return private_find_api.cached_batch(self, call)

    def _op_collections_members(self, call):
        wanted = call.params.get('id')
        conn = self.connection()
        try:
            rows = conn.execute(
                'SELECT e.id AS endpoint_id, e.canonical AS canonical, m.origin AS origin, '
                'm.added_at AS added_at FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
                'WHERE m.collection_id = ? ORDER BY e.canonical', (wanted,)).fetchall()
            items = [dict(row) for row in rows]
        except sqlite3.Error:
            items = []
        finally:
            _close(conn)
        # The route already refused a collection outside the key's scope.  The
        # rows used to be filtered once more by comparing each *endpoint id*
        # with the allowed *collection ids*, so a scoped key always saw an
        # empty member list of its own collection.
        return self._paged(call, items, f'collection:{wanted}')

    # -- imports ------------------------------------------------------------

    def _import_source(self, call, workbench):
        """The import source out of a request body, in the route's own shape.

        ``content`` is the field the route documents; a document format the
        importer does not own (a Clash or sing-box config) is the CLI's
        ``import --import-format``, so the two are not two normalizers.
        """
        from proxy_workbench.proxies.sources import importer
        body = call.body or {}
        content = body.get('content')
        if not isinstance(content, str) or not content:
            raise apiv1.field_error('content', tr('нужен текст списка', 'the list content is required'))
        return importer.ImportSource.from_text(content, name=str(body.get('name') or 'api-import'),
                                               channel='clipboard')

    def _import_collection(self, call):
        """The collection the route addresses; the body never overrides the path."""
        return str(call.params.get('id') or (call.body or {}).get('collection_id')
                   or schema_public_collection())

    def _import_format(self, call):
        from proxy_workbench.proxies.sources import importer
        wanted = str((call.body or {}).get('format') or 'txt')
        return wanted if wanted in importer.FORMATS else None

    def _import_policy(self, call):
        """The endpoint policy of an import, from the request body.

        ``importer.DEFAULT_POLICY`` refuses hostnames, private addresses and the
        RFC 5737 documentation ranges.  The CLI has ``--allow-private-endpoints``
        and the GUI has had a checkbox since the defect was found -- but no call
        from this file ever passed a policy, so a user's own gateway list
        imported through the API was accepted by the form and dropped by the
        importer, with no way to say otherwise.  The choice is now an explicit
        request field, and it is written to the audit log, because "this
        collection is deliberately local" is a statement about trust.
        """
        from proxy_workbench.proxies.sources import importer
        body = call.body or {}
        wanted = body.get('allow_private_endpoints')
        if wanted is None:
            return importer.DEFAULT_POLICY
        if not isinstance(wanted, bool):
            raise apiv1.field_error('allow_private_endpoints',
                                    tr('ожидается true или false', 'expected true or false'))
        return importer.EndpointPolicy(public_only=not wanted)

    def _audit_import_policy(self, workbench, call, collection_id, policy):
        """Record the endpoint policy an import ran under."""
        try:
            workbench.keys()._audit(
                getattr(getattr(call, 'principal', None), 'key_id', None),
                'import.policy',
                object_kind='collection', object_id=collection_id,
                scope={'allow_private_endpoints': not policy.public_only,
                       'credentials': policy.credentials})
        except Exception:  # noqa: BLE001 - an audit that cannot be written is not an import failure
            pass

    def _op_imports_preview(self, call):
        def action(workbench):
            collection = self._import_collection(call)
            policy = self._import_policy(call)
            self._audit_import_policy(workbench, call, collection, policy)
            plan = workbench.import_preview(self._import_source(call, workbench), collection,
                                            mode=str((call.body or {}).get('mode') or 'merge'),
                                            fmt=self._import_format(call), policy=policy)
            if call.body.get('stage_for_run'):
                from proxy_workbench.proxies.jobs import run_inputs
                return run_inputs.prepare(self, workbench, call, plan, commit=False)
            body = plan.to_dict()
            body['allow_private_endpoints'] = not policy.public_only
            return body
        return self._with_workbench(action)

    def _op_imports_commit(self, call):
        def action(workbench):
            collection = self._import_collection(call)
            if call.expected_revision is not None:
                self._check_collection_revision(call, self._collection_row(workbench.conn, collection))
            policy = self._import_policy(call)
            self._audit_import_policy(workbench, call, collection, policy)
            plan = workbench.import_preview(self._import_source(call, workbench), collection,
                                            mode=str((call.body or {}).get('mode') or 'merge'),
                                            fmt=self._import_format(call),
                                            idempotency_key=call.idempotency_key,
                                            policy=policy)
            if call.body.get('stage_for_run'):
                from proxy_workbench.proxies.jobs import run_inputs
                return run_inputs.prepare(self, workbench, call, plan, commit=True)
            if plan.needs_mapping:
                raise apiv1.ApiError('E_VALIDATION_SCHEMA', status=422,
                                     details={'needs_mapping': True})
            report = workbench.import_commit(plan, allow_partial=bool((call.body or {}).get('allow_partial')))
            # The route is an async job: a long operation answers with a job id
            # and never holds the request open.
            body = report.to_dict()
            body['allow_private_endpoints'] = not policy.public_only
            body['job_id'] = self._record_job(workbench, 'import', collection, len(report.added or ()))
            return body
        return self._with_workbench(action)

    # -- collections: membership -------------------------------------------

    def _op_collections_member_add(self, call):
        return self._with_workbench(lambda workbench: self._membership(call, workbench, add=True))

    def _op_collections_member_remove(self, call):
        return self._with_workbench(lambda workbench: self._membership(call, workbench, add=False))

    def _membership(self, call, workbench, *, add):
        from proxy_workbench.base.storage import db as schema
        collection = str(call.params.get('id') or schema_public_collection())
        body = call.body or {}
        # The add route names one endpoint, the remove route names it in the
        # path; both end up in the same one-call change list.
        values = _endpoint_values(body)
        if body.get('endpoint'):
            values.append(str(body['endpoint']))
        if call.params.get('endpoint_id'):
            values.append(str(call.params['endpoint_id']))
        values = list(dict.fromkeys(values))
        if not values:
            raise apiv1.field_error('endpoint', tr('нужен адрес', 'an address is required'))
        from proxy_workbench.proxies.checks import engine
        conn = workbench.conn
        if conn.execute('SELECT 1 FROM collections WHERE id=?', (collection,)).fetchone() is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': collection})
        changed = []
        if add:
            # The one normalizer decides what an address is; a value it cannot
            # read ("not an endpoint") used to be stored verbatim as a member.
            # Credentials are refused structurally by it.  Every value is
            # checked before the first one is written.
            values = [engine.normalize_custom(value) or value for value in values]
            bad = [value for value in values if engine.normalize_custom(value) != value]
            if bad:
                raise apiv1.ApiError(
                    'E_VALIDATION_FIELD', status=400,
                    details={'field': 'endpoint', 'reason': 'not a proxy address',
                             'value': str(bad[0])[:128]},
                    action=tr('укажите scheme://host:port', 'send scheme://host:port'))
        for value in values:
            if add:
                canonical = value
                endpoint = schema.upsert_endpoint(conn, canonical)
                schema.add_member(conn, collection, endpoint,
                                  origin=str(body.get('origin') or 'manual'), now=workbench.clock())
                changed.append(canonical)
                continue
            # The path names an endpoint *id*; hashing it again as if it were
            # an address never matched a row.  An address is still accepted
            # and resolved through the normalizer.
            endpoint = value
            if conn.execute('SELECT 1 FROM endpoints WHERE id=?', (endpoint,)).fetchone() is None:
                canonical = engine.normalize_custom(value)
                endpoint = schema.endpoint_id(canonical) if canonical else None
            if endpoint is None or not schema.remove_member(conn, collection, endpoint):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'endpoint_id': value, 'collection_id': collection})
            changed.append(endpoint)
        conn.commit()
        return {'collection_id': collection, 'changed': changed, 'added': bool(add)}

    def _op_collections_merge(self, call):
        """Copy the members of ``from_collection_id`` into this collection.

        The route declares ``from_collection_id`` and no content; the handler
        used to run an import and demand ``content``, so the documented body
        was always refused.  Nothing is removed from either collection.
        """
        def action(workbench):
            conn = workbench.conn
            target = str(call.params.get('id') or '')
            source = str((call.body or {}).get('from_collection_id') or '').strip()
            if not source:
                raise apiv1.field_error('from_collection_id', tr('укажите исходную коллекцию',
                                                                  'name the source collection'))
            if source == target:
                raise apiv1.field_error('from_collection_id',
                                        tr('коллекция не сливается сама с собой',
                                           'a collection cannot be merged into itself'))
            self._check_collection_revision(call, self._collection_row(conn, target))
            self._collection_row(conn, source)

            def count():
                return conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                    (target,)).fetchone()[0]
            before = count()
            conn.execute('INSERT OR IGNORE INTO membership(collection_id, endpoint_id, added_at, origin) '
                         "SELECT ?, endpoint_id, ?, 'import' FROM membership WHERE collection_id=?",
                         (target, workbench.clock(), source))
            conn.commit()
            after = count()
            return {'collection_id': target, 'from_collection_id': source,
                    'added': after - before, 'members': after,
                    'job_id': self._record_job(workbench, 'merge', target, after - before)}
        return self._with_workbench(action)

    def _op_collections_replace(self, call):
        """Replace the members of one collection with a list, as a job.

        The route is ``async_job``; the report carried no ``job_id``, so a
        successful replace was answered with 503.
        """
        def action(workbench):
            collection = str(call.params.get('id') or schema_public_collection())
            self._check_collection_revision(call, self._collection_row(workbench.conn, collection))
            source = self._import_source(call, workbench)
            policy = self._import_policy(call)
            self._audit_import_policy(workbench, call, collection, policy)
            plan = workbench.import_preview(source, collection, mode='replace',
                                            fmt=self._import_format(call), policy=policy,
                                            idempotency_key=call.idempotency_key)
            if plan.needs_mapping:
                raise apiv1.ApiError('E_VALIDATION_SCHEMA', status=400,
                                     details={'needs_mapping': True})
            report = workbench.import_commit(plan)
            body = report.to_dict()
            body['job_id'] = self._record_job(workbench, 'replace', collection,
                                              len(report.added or ()))
            return body
        return self._with_workbench(action)
