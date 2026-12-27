"""Desktop collections and their import previews, reports and recovery.

App owns the SQLite connections, locks, session keys and pending previews.
"""
from __future__ import annotations

import dataclasses
import hmac
import json
import re
import secrets
import sqlite3
from contextlib import closing


class ImportPreviewChanged(ValueError):
    """A compact confirmation must refer to the exact preview still in memory."""

    def __init__(self):
        super().__init__('Предпросмотр устарел или не найден. Повторите предпросмотр.')


class CollectionsMixin:
    # -- collections -------------------------------------------------
    #
    # A collection is the scope of a check: the public base, the migrated
    # legacy list and a personal list are different rows of the same table, so
    # choosing one cannot show the others.  Membership is the scope, and a
    # collection with no members yields nothing rather than falling back to
    # every address ever collected.

    def collection_items(self, conn):
        """Every collection with the number of its own members.

        The read connection of the interface is a plain one without a row
        factory, so the columns are read by position.  The SQL is the one the
        schema uses: this is not a second definition of a collection.
        """
        items = []
        for identifier, name, kind, archived_at, members in conn.execute(
                'SELECT c.id, c.name, c.kind, c.archived_at, COUNT(m.endpoint_id) '
                'FROM collections c LEFT JOIN membership m ON m.collection_id = c.id '
                'GROUP BY c.id ORDER BY c.kind, c.name'):
            items.append(dict(id=identifier, name=name, kind=kind, archived=bool(archived_at),
                              members=members))
        items.sort(key=lambda item: (item['archived'], item['kind'], item['name']))
        return items

    @staticmethod
    def collection_options(conn):
        try:
            return [{'id': row[0], 'name': row[1], 'kind': row[2]}
                    for row in conn.execute(
                        'SELECT id, name, kind FROM collections ORDER BY kind, name')]
        except sqlite3.Error:
            return []

    @staticmethod
    def collection_member_rows(conn, collection_id):
        """``(endpoint_id, canonical, origin, added_at)`` of exactly one collection."""
        return conn.execute(
            'SELECT e.id, e.canonical, m.origin, m.added_at FROM membership m '
            'JOIN endpoints e ON e.id = m.endpoint_id WHERE m.collection_id = ? '
            'ORDER BY e.canonical', (collection_id,)).fetchall()

    @staticmethod
    def collection_row(conn, collection_id):
        """One collection as a plain row, or None."""
        return conn.execute('SELECT id, name, kind, archived_at FROM collections WHERE id = ?',
                            (collection_id,)).fetchone()

    def collections(self, query=None):
        from proxy_workbench.base.storage import db as schema
        """The list the interface needs to offer an explicit scope."""
        selected = str((query or {}).get('selected', [''])[0] or '').strip()
        conn = self.read_connection()
        if conn is None:
            return dict(collections=[], selected='', default_id=schema.PUBLIC_COLLECTION_ID)
        try:
            items = self.collection_items(conn)
            if selected and not any(item['id'] == selected for item in items):
                raise ValueError(f'Коллекция не найдена: {selected}')
        finally:
            conn.close()
        return dict(collections=items, selected=selected,
                    default_id=schema.PUBLIC_COLLECTION_ID)

    def require_collection(self, conn, collection_id):
        from proxy_workbench.base.storage import db as schema
        """One existing, not archived collection or an honest refusal."""
        wanted = str(collection_id or '').strip()
        if not wanted:
            wanted = schema.PUBLIC_COLLECTION_ID
        row = self.collection_row(conn, wanted)
        if row is None or row[3] is not None:
            raise ValueError(f'Коллекция не найдена: {wanted}')
        return wanted

    def compare_collections(self, query):
        """Compare two explicit memberships in one read-only SQLite snapshot."""
        allowed = {'left', 'right', 'group', 'q', 'limit', 'offset'}
        if query.keys() - allowed or any(len(values) != 1 for values in query.values()):
            raise ValueError('Укажите только допустимые параметры сравнения, каждый один раз.')
        params = {key: values[0] for key, values in query.items()}
        left, right = params.get('left', '').strip(), params.get('right', '').strip()
        if not left or not right or left == right:
            raise ValueError('Выберите две разные коллекции.')
        group = params.get('group', 'all')
        buckets = ('left', 'shared', 'right')
        if group not in (*buckets, 'all', 'different'):
            raise ValueError('Неизвестная группа сравнения.')
        search = params.get('q', '').strip()
        if len(search) > 128:
            raise ValueError('Поиск по адресам ограничен 128 символами.')
        default_limit, maximum = self._collection_page_limits
        limit, offset = params.get('limit', str(default_limit)), params.get('offset', '0')
        if not re.fullmatch(r'[0-9]+', limit) or not re.fullmatch(r'[0-9]+', offset):
            raise ValueError('Укажите целые неотрицательные размер страницы и смещение.')
        limit, offset = int(limit), int(offset)
        if not 1 <= limit <= maximum:
            raise ValueError(f'Размер страницы должен быть от 1 до {maximum}.')

        # Two indexed membership ranges. Test the opposite endpoint id rather
        # than added_at, which can be NULL even for a present member.
        pair = """
            WITH pair(endpoint_id, bucket, left_added_at, right_added_at) AS (
                SELECT a.endpoint_id, CASE WHEN b.endpoint_id IS NULL THEN 'left' ELSE 'shared' END,
                       a.added_at, b.added_at
                FROM membership a LEFT JOIN membership b
                  ON b.collection_id=:right AND b.endpoint_id=a.endpoint_id
                WHERE a.collection_id=:left
                UNION ALL
                SELECT b.endpoint_id, 'right', NULL, b.added_at
                FROM membership b
                WHERE b.collection_id=:right AND NOT EXISTS (
                    SELECT 1 FROM membership a
                    WHERE a.collection_id=:left AND a.endpoint_id=b.endpoint_id
                )
            )
        """
        source = ' FROM pair p JOIN endpoints e ON e.id=p.endpoint_id '
        match = 'instr(lower(e.canonical), lower(:q)) > 0' if search else '1'
        args = dict(left=left, right=right, group=group, q=search)
        missing = 'Выбранная коллекция отсутствует или архивирована.'
        conn = self.read_connection()
        if conn is None:
            raise ValueError(missing)
        with closing(conn):
            active = conn.execute('SELECT COUNT(*) FROM collections WHERE archived_at IS NULL '
                                  'AND id IN (:left, :right)', args).fetchone()[0]
            if active != 2:
                raise ValueError(missing)
            counts, filtered = dict.fromkeys(buckets, 0), dict.fromkeys(buckets, 0)
            totals = pair + 'SELECT bucket, COUNT(*), SUM(' + match + ')' + source + 'GROUP BY bucket'
            for bucket, total, found in conn.execute(totals, args):
                counts[bucket], filtered[bucket] = total, found
            if group == 'all':
                matched = sum(filtered.values())
            elif group == 'different':
                matched = filtered['left'] + filtered['right']
            else:
                matched = filtered[group]
            if offset >= matched:
                offset = max(0, matched - 1) // limit * limit
            page = pair + 'SELECT e.canonical, bucket, left_added_at, right_added_at' + source + """
                WHERE (:group='all' OR bucket=:group OR (:group='different' AND bucket<>'shared'))
                AND """ + match + ' ORDER BY e.canonical LIMIT :limit OFFSET :offset'
            rows = [dict(proxy=canonical, group=bucket, left_added_at=a, right_added_at=b)
                    for canonical, bucket, a, b in conn.execute(page, dict(args, limit=limit, offset=offset))]
        return dict(left=left, right=right, group=group, counts=counts, filtered=filtered,
                    matched=matched, offset=offset, limit=limit, rows=rows)

    def collection_members(self, payload):
        """Page the addresses first, then attach every collection of each address.

        A caller without page options still gets the complete legacy response.
        Counts and the requested page use the same read-only SQLite snapshot.
        """
        payload = payload or {}
        paged = any(key in payload for key in ('limit', 'offset', 'q', 'overlap'))
        query = payload.get('q', '')
        if not isinstance(query, str) or len(query.strip()) > 128:
            raise ValueError('Поиск по адресам ограничен 128 символами.')
        query = query.strip()
        overlap = payload.get('overlap', 'all')
        if overlap not in ('all', 'shared', 'unique'):
            raise ValueError('Допустимые значения overlap — all, shared, unique.')
        default_limit, maximum = self._collection_page_limits
        limit, offset = payload.get('limit', default_limit), payload.get('offset', 0)
        if not all(re.fullmatch(r'[0-9]+', str(value)) for value in (limit, offset)):
            raise ValueError('Размер страницы и смещение должны быть целыми неотрицательными числами.')
        limit, offset = int(limit), int(offset)
        if not 1 <= limit <= maximum:
            raise ValueError(f'Размер страницы должен быть от 1 до {maximum}.')
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана. Сначала соберите адреса.')
        try:
            wanted = self.require_collection(conn, payload.get('collection'))
            scope = (' FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
                     'WHERE m.collection_id = ?')
            params = [wanted]
            if query:
                # Canonical addresses are ASCII. instr treats '%' and '_' literally.
                scope += ' AND instr(lower(e.canonical), lower(?)) > 0'
                params.append(query)
            if overlap != 'all':
                scope += ' AND ' if overlap == 'shared' else ' AND NOT '
                scope += ('EXISTS (SELECT 1 FROM membership x WHERE x.endpoint_id = m.endpoint_id '
                          'AND x.collection_id <> m.collection_id)')
            if paged:
                total = conn.execute('SELECT COUNT(*) FROM membership WHERE collection_id = ?',
                                     (wanted,)).fetchone()[0]
                matched = total
                if query or overlap != 'all':
                    matched = conn.execute('SELECT COUNT(*)' + scope, params).fetchone()[0]
                if offset >= matched:
                    offset = max(0, matched - 1) // limit * limit
            sql = ('WITH page AS (SELECT e.id, e.canonical, m.origin, m.added_at' + scope +
                   ' ORDER BY e.canonical LIMIT ? OFFSET ?) '
                   'SELECT p.canonical, p.origin, p.added_at, x.collection_id FROM page p '
                   'JOIN membership x ON x.endpoint_id = p.id ORDER BY p.canonical, x.collection_id')
            rows = []
            for canonical, origin, added_at, collection in conn.execute(
                    sql, (*params, limit if paged else -1, offset)):
                if not rows or rows[-1]['proxy'] != canonical:
                    rows.append(dict(proxy=canonical, origin=origin, added_at=added_at, collections=[]))
                rows[-1]['collections'].append(collection)
        finally:
            conn.close()
        if paged:
            return dict(collection=wanted, members=rows, total=total, matched=matched,
                        offset=offset, limit=limit)
        return dict(collection=wanted, members=rows, total=len(rows))

    def create_collection(self, payload):
        from proxy_workbench.base.storage import db as schema
        """Create a personal list. It starts empty and stays separate."""
        payload = payload or {}
        name = payload.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            raise ValueError('Название коллекции: от 1 до 160 символов.')
        kind = payload.get('kind') or 'private'
        if kind not in schema.COLLECTION_KINDS:
            raise ValueError(f'Неизвестный вид коллекции: {kind}')
        with self.collection_write() as conn:
            try:
                identifier = schema.create_collection(conn, name, kind=kind)
                conn.commit()
            except schema.DbError as exc:
                raise ValueError(f'Не удалось создать коллекцию: {exc}') from None
        return dict(collection=identifier, name=name.strip(), kind=kind, members=0,
                    collections=self.collections().get('collections', []))

    def collection_from_selection(self, payload, *, apply=False):
        from proxy_workbench.proxies.own.search import selection_collection
        name, pairs = selection_collection.request(payload, apply=apply, maximum=self._selection_limit)
        key = self._selection_collection_key
        if name is not None:
            token = selection_collection.preview_token(key, name, pairs, payload.get('preview_token'))

        def resolve(conn):
            endpoints = selection_collection.verify(self, conn, name, pairs)
            if name is None:
                return selection_collection.extend(conn, payload, pairs, endpoints, key)
            if apply:
                return selection_collection.create(conn, name, endpoints, token)
            return dict(name=name, members=len(pairs), preview_token=token)

        unavailable = 'collection_changed' if name is None else 'selection_changed'
        if not apply:
            conn = self.read_connection()
            if conn is None:
                raise selection_collection.Conflict(unavailable)
            with closing(conn):
                return resolve(conn)
        if not (self.data/'proxies.sqlite3').is_file():
            raise selection_collection.Conflict(unavailable)
        with self.collection_write() as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            return resolve(conn)

    def add_collection_members(self, payload):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        """Add addresses to one collection only, skipping repeats and bad lines."""
        payload = payload or {}
        raw = payload.get('proxies')
        if isinstance(raw, str):
            values = [line.strip() for line in raw.splitlines()]
        elif isinstance(raw, list):
            values = [str(line).strip() for line in raw]
        else:
            raise ValueError('Список адресов ожидается текстом или массивом.')
        # A paste is bounded, and the bound is reported: dropping addresses
        # without saying so is the silent parameter loss F07 forbids.
        values = [value for value in values if value]
        maximum = self._collection_member_limit
        dropped = max(0, len(values) - maximum)
        values = values[:maximum]
        with self.collection_write() as conn:
            try:
                wanted = self.require_collection(conn, payload.get('collection'))
                added, rejected, known = 0, [], 0
                for value in values:
                    # A user list may name a private or hostname endpoint, the
                    # same rule the own-list field follows (validate()).
                    canonical = core.normalize_custom(value)
                    if canonical is None:
                        rejected.append(value[:120])
                        continue
                    endpoint = schema.upsert_endpoint(conn, canonical)
                    member = conn.execute(
                        'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                        (wanted, endpoint)).fetchone()
                    if member is not None:
                        known += 1
                        continue
                    schema.add_member(conn, wanted, endpoint, origin='manual')
                    added += 1
                conn.commit()
            except (schema.DbError, sqlite3.Error) as exc:
                raise ValueError(f'Не удалось изменить коллекцию: {exc}') from None
        body = dict(collection=wanted, added=added, already=known, rejected=rejected[:20],
                    rejected_total=len(rejected), dropped=dropped)
        if payload.get('include_members') is not False:
            body['members'] = self.collection_members({'collection': wanted})
        return body

    def remove_collection_member(self, payload):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        """Drop one address from one collection; every other list keeps it."""
        payload = payload or {}
        value = payload.get('proxy')
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Укажите адрес прокси.')
        canonical = core.normalize_custom(value)
        if canonical is None:
            raise ValueError('Нужен адрес прокси в виде host:port или protocol://host:port.')
        with self.collection_write() as conn:
            try:
                wanted = self.require_collection(conn, payload.get('collection'))
                removed = schema.remove_member(conn, wanted, schema.endpoint_id(canonical))
                conn.commit()
            except (schema.DbError, sqlite3.Error) as exc:
                raise ValueError(f'Не удалось изменить коллекцию: {exc}') from None
        if not removed:
            raise ValueError(f'Адреса {canonical} нет в коллекции {wanted}.')
        body = dict(collection=wanted, removed=1, proxy=canonical)
        if payload.get('include_members') is not False:
            body['members'] = self.collection_members({'collection': wanted})
        return body

    # -- import previews, commits and recovery -----------------------

    @staticmethod
    def import_source_of(payload):
        from proxy_workbench.proxies.sources import importer
        text = payload.get('text')
        name = str(payload.get('name') or 'clipboard')
        channel = str(payload.get('channel') or 'clipboard')
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Вставьте список адресов или выберите файл.')
        return importer.ImportSource.from_text(text, name=name, channel=channel)

    @staticmethod
    def import_mapping_of(payload):
        from proxy_workbench.proxies.sources import importer
        """The column mapping the page sends, or None when it sends none."""
        raw = payload.get('mapping')
        if not isinstance(raw, dict) or not any(raw.get(role) is not None for role in importer.ROLES):
            return None
        return importer.ColumnMapping(**{role: raw.get(role) for role in importer.ROLES})

    def import_policy_of(self, collection_id):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.sources import importer
        """Public-only for the public base, permissive for a personal list."""
        if collection_id == schema.PUBLIC_COLLECTION_ID:
            return importer.DEFAULT_POLICY
        return importer.EndpointPolicy(public_only=False)

    def remember_import_plan(self, plan, token=None, previous_token=None):
        from proxy_workbench.proxies.sources import importer
        # An issue needs only two 32-bit positions (state and reason). Paging
        # then touches at most the requested 200 rows, even on the last page.
        index = {}
        if token is not None:
            for position, row in enumerate(plan.rows):
                if row.state in (importer.REJECTED, importer.DUPLICATE):
                    for reason in (('', row.reason) if row.reason else ('',)):
                        key = (row.state, reason)
                        if key not in index:
                            index[key] = self._new_issue_positions()
                        index[key].append(position)
        with self.mutex:
            # A correction supersedes this tab's original preview. Retaining
            # every version would keep several copies of a large file alive.
            stored = [item for item in self._import_plans if item[0] != plan.batch_id and not (
                token and previous_token and item[2] == previous_token
                and item[1].source_digest == plan.source_digest
                and item[1].collection_id == plan.collection_id)]
            stored.append((plan.batch_id, plan, token, index))
            self._import_plans = stored[-self._import_plan_limit:]
        return plan.batch_id

    def _import_plan(self, payload, *, issues=False):
        """Check the stored mode even when the caller omits compact on commit."""
        batch_id = payload.get('batch_id')
        with self.mutex:
            found = next((item for item in self._import_plans if item[0] == batch_id), None)
        if found is None:
            raise ImportPreviewChanged()
        _, plan, token, index = found
        if token is not None:
            supplied = payload.get('preview_token')
            if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(token, supplied):
                raise ImportPreviewChanged()
        elif issues or 'preview_token' in payload or payload.get('compact') is True:
            # A regular preview may have replaced the same batch id.
            raise ImportPreviewChanged()
        return plan, token is not None, index

    def import_preview(self, payload):
        from proxy_workbench.proxies.sources import importer
        """Read an import and say what it would do. Writes nothing at all."""
        if not isinstance(payload, dict) or type(payload.get('compact', False)) is not bool:
            raise ValueError('Некорректные параметры предпросмотра.')
        compact = payload.get('compact', False)
        options = {'corrections': payload['corrections']} if 'corrections' in payload else {}
        mode = str(payload.get('mode') or 'merge')
        fmt = str(payload.get('format') or '') or None
        if fmt and fmt not in importer.FORMATS:
            raise ValueError('Неизвестный формат импорта.')
        source = self.import_source_of(payload)
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана. Сначала соберите адреса.')
        try:
            wanted = self.require_collection(conn, payload.get('collection'))
            plan = importer.preview(conn, source, collection_id=wanted, mode=mode, fmt=fmt,
                                    mapping=self.import_mapping_of(payload),
                                    policy=self.import_policy_of(wanted),
                                    idempotency_key=payload.get('idempotency_key') or None, **options)
        except importer.ImportProblem as exc:
            if compact or options:
                raise
            raise ValueError(str(exc)) from None
        finally:
            conn.close()
        token = secrets.token_urlsafe(32) if compact else None
        result = self.import_plan_view(plan, token=token, corrected=len(options.get('corrections') or []))
        self.remember_import_plan(plan, token, payload.get('previous_token'))
        return result

    @staticmethod
    def import_plan_view(plan, *, token=None, corrected=0):
        from proxy_workbench.proxies.sources import importer
        if token is None:
            body = plan.to_dict()
        else:
            # Do not build, serialize or retain full lists just to discard them.
            body = dataclasses.replace(plan, rows=(), added=(), unchanged=(), removed=()).to_dict()
            for key in ('rows', 'added', 'unchanged', 'removed'):
                body.pop(key, None)
            body.update(counts=plan.counts, reasons=plan.reasons, source={'digest': plan.source_digest},
                        preview_token=token, corrected_count=corrected)
        # `Preview.to_dict` describes the problem but not the proposal, and the
        # page cannot offer a column picker without knowing which columns the
        # header had and which role each one could take.  Both come from the
        # module's own `MappingSuggestion`; nothing here re-guesses a role.
        suggestion = plan.mapping_suggestion
        body['mapping_suggestion'] = suggestion.to_dict() if suggestion is not None else None
        body['columns'] = list(suggestion.columns) if suggestion is not None else list(plan.header)
        body['can_commit'] = not plan.needs_mapping
        body['modes'] = list(importer.MODES)
        body['formats'] = list(importer.FORMATS)
        return body

    def import_issues(self, payload):
        from proxy_workbench.proxies.sources import importer
        """Return only line numbers and reason codes from the pinned preview."""
        keys = {'batch_id', 'preview_token', 'state', 'reason', 'offset', 'limit'}
        if not isinstance(payload, dict) or payload.keys() - keys:
            raise ValueError('Некорректные параметры списка строк.')
        plan, _, index = self._import_plan(payload, issues=True)
        state, reason = payload.get('state'), payload.get('reason', '')
        default_limit, maximum = self._collection_page_limits
        offset, limit = payload.get('offset', 0), payload.get('limit', default_limit)
        if state not in (importer.REJECTED, importer.DUPLICATE) or not isinstance(reason, str):
            raise ValueError('Выберите отклонённые строки или дубликаты и укажите причину строкой.')
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= maximum:
            raise ValueError(f'Укажите смещение от нуля и размер страницы от 1 до {maximum}.')

        positions = index.get((state, reason), ())
        matched = len(positions)
        if offset >= matched:
            offset = max(0, matched - 1) // limit * limit
        rows = []
        for i in positions[offset:offset + limit]:
            row = plan.rows[i]
            rows.append(dict(line=row.line, state=row.state, reason=row.reason, duplicate_of=row.duplicate_of))
        return dict(batch_id=plan.batch_id, state=state, offset=offset, limit=limit, matched=matched, rows=rows)

    def import_commit(self, payload):
        """Apply exactly the plan the page was shown.

        The plan object is the one `preview()` returned: a `Preview` cannot be
        rebuilt from JSON, so keeping it here is what makes "apply" mean the
        numbers above the button rather than a second, possibly different
        computation.  A repeated commit of the same plan replays (F29
        idempotency) and adds nothing.
        """
        if not isinstance(payload, dict) or type(payload.get('compact', False)) is not bool:
            raise ValueError('Некорректные параметры импорта.')
        # A concurrent preview cannot replace the checked plan before commit.
        with self.mutex:
            plan, compact, index = self._import_plan(payload)
            report = self._commit_import_plan(payload, plan, compact, index)
        if compact:
            return dict(batch_id=report.batch_id, replayed=report.replayed, counts=report.counts,
                        reasons=report.reasons, rejected_lines=[row['line'] for row in report.rejected[:50]])
        body = report.to_dict()
        if payload.get('include_members') is not False:
            body['members'] = self.collection_members({'collection': plan.collection_id})
        return body

    def _commit_import_plan(self, payload, plan, compact, index):
        from proxy_workbench.proxies.sources import importer
        partial = payload.get('allow_partial')
        allow_partial = partial is True if compact else bool(partial)
        if compact and plan.mode == 'replace' and plan.removed:
            confirm = payload.get('confirm_removed')
            if type(confirm) is not int or confirm != len(plan.removed):
                raise ValueError('Подтвердите точное количество удаляемых адресов.')
        if not allow_partial:
            rejected = len(index.get((importer.REJECTED, ''), ())) if compact else len(plan.rejected)
            if rejected:
                raise ValueError('В файле %d непригодных строк. Подтвердите импорт только пригодных '
                                 'или исправьте файл.' % rejected)
        # Read the reason before the write lock: `importer.commit` wants a
        # callable, and the callable must not open a second connection to the
        # file the writer already holds.
        busy_reason = self.busy_collection(plan.collection_id)
        with self.collection_write() as conn:
            try:
                return importer.commit(conn, plan, allow_partial=allow_partial,
                                       busy=lambda: busy_reason)
            except importer.ImportProblem as exc:
                if compact and isinstance(exc, importer.ImportRevisionConflict):
                    raise ImportPreviewChanged() from None
                raise ValueError(str(exc)) from None

    def busy_collection(self, collection_id):
        from proxy_workbench.proxies.checks import engine as core
        """Why a collection cannot take members right now, or None.

        Read *before* the write lock is taken: opening a second connection to
        the same file from inside `collection_write()` would run the migrator
        again while the writer holds the lock.
        """
        try:
            with closing(core.Workbench(self.data)) as workbench:
                return core._busy_collection(workbench, collection_id)
        except (OSError, ValueError, sqlite3.Error):
            return None

    def import_batches(self, query=None):
        from proxy_workbench.proxies.sources import importer
        """Recent import batches with their report, newest first."""
        query = query or {}
        wanted = str((query.get('batch') or [''])[0] or '')
        conn = self.read_connection()
        if conn is None:
            return dict(batches=[], report=None)
        try:
            if wanted:
                report = importer.load_report(conn, wanted)
                if report is None:
                    raise ValueError('Отчёта об импорте нет: ' + wanted)
                return dict(batches=[], report=report.to_dict())
            # The read connection of the interface has no row factory, so the
            # columns are read by position.
            rows = [{'id': row[0], 'collection_id': row[1], 'state': row[2],
                     'revision': row[3], 'created_at': row[4]}
                    for row in conn.execute(
                        'SELECT id, collection_id, state, revision, created_at FROM import_batch '
                        'ORDER BY created_at DESC LIMIT 20').fetchall()]
        except sqlite3.Error as exc:
            raise ValueError('Не удалось прочитать историю импортов: %s' % exc) from None
        finally:
            conn.close()
        return dict(batches=rows, report=None, limits=dict(
            modes=list(importer.MODES), formats=list(importer.FORMATS)))

    def import_history(self, query, *, report=False, csv=False):
        from proxy_workbench.proxies.sources import import_history
        """Only the new GUI views use the private history projection."""
        conn = self.read_connection()
        try:
            if report or csv:
                return import_history.report(conn, query, csv=csv)
            return import_history.batches(conn, query)
        except (sqlite3.Error, UnicodeError, json.JSONDecodeError, RecursionError, OverflowError):
            raise ValueError('Не удалось прочитать историю импорта или отчёт повреждён.') from None
        finally:
            if conn is not None:
                conn.close()

    def recover_import(self, payload, *, apply=False):
        from proxy_workbench.proxies.sources import import_history
        batch, name, scope = import_history.recovery_request(payload, apply=apply)
        if not apply:
            conn = self.read_connection()
            if conn is None:
                raise import_history.RecoveryInput('Отчёт об импорте не найден.')
            with closing(conn):
                return import_history.recovery_plan(conn, batch, name, scope, self._import_recovery_key)
        if not (self.data/'proxies.sqlite3').is_file():
            raise import_history.RecoveryInput('Отчёт об импорте не найден.')
        # Re-evaluate the exact signed selection only after acquiring the
        # writer reservation. The connection context rolls back both inserts.
        with self.collection_write() as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            plan = import_history.recovery_plan(conn, batch, name, scope, self._import_recovery_key,
                                                confirmation=payload['preview_token'])
            return import_history.recover(conn, plan, payload)
