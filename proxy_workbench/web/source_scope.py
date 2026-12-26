"""Source recovery and stored scope exclusions."""
from __future__ import annotations

import sqlite3
import time
from contextlib import suppress


# The scope exclusions live in `db.candidate_scope_exclusion` (migration 18).
# The file below is only where a build from before that migration kept them, and
# `App.import_scope_sidecar` moves its contents across once; nothing reads it
# after that.
SCOPE_EXCLUSIONS_FILE = 'gui-scope-exclusions.json'
SCOPE_EXCLUSION_LIMIT = 20_000


class SourceScopeMixin:
    # --- source recovery and scope exclusions -----------------------------
    #
    # These four used to answer a fixed "ok" body no matter what the database
    # held, which is worse than no route at all: the page showed an action as
    # done when nothing had happened.  They now do the work they name, and when
    # the work is not possible they say so with a reason instead of a smile.
    #
    # The exclusions live in `db.candidate_scope_exclusion` (migration 18), so
    # they are read by the same names the rest of the storage uses and undo is
    # a delete.  The addresses themselves are never deleted: an exclusion
    # removes an address from the user's *scope*, and `scoped_rows` is what
    # every read of the results and of the export goes through, so the
    # exclusion is real where the user meets it.

    def source_scope_keys(self, source_id):
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.sources import catalog as source_catalog
        """The ``candidate_seen`` keys of one source, resolved from the catalog.

        A catalog source is stored under its own id -- that is what makes the
        same list one source whether it was reached from the flat URL file or
        from the catalog screen -- so the id is a key in its own right.  The
        short digest of each configured entry is kept alongside it, because a
        collection made before the catalog existed has its membership under
        that digest and this must still be able to exclude, recover or count
        it.  A source that resolves to nothing is reported as unknown rather
        than silently excluding zero addresses.
        """
        source_id = str(source_id or '').strip()
        if not source_id:
            raise ValueError('Укажите источник.')
        keys = {source_id}
        try:
            catalog = self.source_document()
        except (OSError, ValueError):
            catalog = {}
        item = source_catalog.source_by_id(catalog, source_id) if catalog else None
        if item is not None:
            for endpoint in (item.get('endpoints') or []):
                url = endpoint.get('url') if isinstance(endpoint, dict) else None
                if url:
                    keys.add(core.source_key(url))
            for spec in (item.get('legacy_specs') or []):
                if isinstance(spec, str) and spec.strip():
                    keys.add(core.source_key(spec.strip()))
            if item.get('url'):
                keys.add(core.source_key(item['url']))
        settings = self.settings()
        selection = settings.get('source_selection') or {}
        for custom in (selection.get('custom_sources') or []):
            if isinstance(custom, dict) and custom.get('id') == source_id and custom.get('url'):
                keys.add(core.source_key(custom['url']))
        return source_id, sorted(keys)

    def recover_source(self, payload):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.sources import catalog as source_catalog
        """Clear the failure state of one source and re-check it once.

        Recovery is a state transition with evidence behind it: the runtime
        table of the source is reset (quarantine and backoff gone) and the one
        availability check that follows is a real request.  Without a catalog
        entry there is nothing to recover and the route says so.
        """
        source_id, keys = self.source_scope_keys((payload or {}).get('id'))
        catalog = self.source_document()
        item = source_catalog.source_by_id(catalog, source_id) if catalog else None
        known = item is not None and bool(item.get('endpoints') or item.get('url'))
        cleared = 0
        if known and keys:
            placeholders = ','.join('?' * len(keys))
            try:
                with self.collection_write() as conn:
                    # What "cleared" counts is the pause itself: the backoff,
                    # the quarantine and the failure counter of this source.
                    # The metadata the source wrote is cleaned with it, but it
                    # is not what recovery is about, and counting it made the
                    # answer say "0 cleared" for a source whose quarantine had
                    # just been lifted.
                    cleared = conn.execute(
                        'DELETE FROM source_state WHERE source_id IN (%s)' % placeholders,
                        keys).rowcount or 0
                    conn.execute('DELETE FROM candidate_meta WHERE source IN (%s)' % placeholders,
                                 keys)
                    conn.commit()
            except (schema.DbError, sqlite3.Error, ValueError):
                cleared = 0
        if not known:
            return dict(id=source_id, recovered=False, cleared=cleared, known=False,
                        error='Такого источника нет в каталоге; восстанавливать нечего.',
                        check=None)
        try:
            # ``preview_source`` answers with the flat preview view, so the
            # re-check read a key that view never had and reported nothing
            # after every request it had just made.
            outcome = self.preview_source({'id': source_id}) or {}
            report = {'http_state': outcome.get('http_state'),
                      'parse_state': outcome.get('parse_state'),
                      'status': outcome.get('status'),
                      'recognized': outcome.get('recognized'),
                      'accepted': outcome.get('accepted'),
                      'complete': outcome.get('complete'),
                      'error': outcome.get('error')}
        except ValueError as exc:
            # The state was cleared and the single check that follows refused
            # the source.  Both facts are reported: a recovery that half
            # happened is neither a failure nor a success.
            report = {'http_state': 'refused', 'parse_state': None, 'status': None,
                      'recognized': 0, 'complete': False, 'error': str(exc)}
        return dict(id=source_id, recovered=True, cleared=cleared, known=True,
                    name=item.get('name') or source_id, check=report)

    def import_scope_sidecar(self):
        from proxy_workbench.base.storage import db as schema
        """Move exclusions written by a build without the table into it, once.

        The previous storage was `gui-scope-exclusions.json`; the table arrived
        with migration 18.  The addresses in the sidecar were the user's own
        decision, so they are carried over rather than dropped, and the import
        is keyed the same way the table is -- one row per (address, scope) --
        so running it twice adds nothing.
        """
        if self._scope_sidecar_imported:
            return 0
        self._scope_sidecar_imported = True
        legacy = [item for item in (self.scope_exclusions_doc.read().get('exclusions') or [])
                  if isinstance(item, dict) and item.get('proxy')]
        if not legacy:
            return 0
        try:
            with self.collection_write() as conn:
                for item in legacy[:SCOPE_EXCLUSION_LIMIT]:
                    try:
                        schema.add_scope_exclusion(
                            conn, str(item['proxy']), source_id=item.get('source'),
                            as_seen=item.get('as_seen'),
                            reason=str(item.get('reason') or 'source_scope'),
                            shared=bool(item.get('shared')))
                    except (schema.DbError, sqlite3.Error, ValueError):
                        continue
                conn.commit()
        except (schema.DbError, sqlite3.Error, OSError):
            return 0
        return len(legacy)

    def scope_exclusion_rows(self):
        from proxy_workbench.base.storage import db as schema
        """The exclusions as they are stored, newest last, bounded.

        Read through `db.scope_exclusions`, so a row written by anything else
        (a second window of the same application, a restore) is visible here
        too.  A database that is not there yet is an empty scope, not an
        error: the page says "nothing excluded" and the collection is intact.
        """
        self.import_scope_sidecar()
        conn = self.read_rows_connection()
        if conn is None:
            return []
        try:
            rows = schema.scope_exclusions(conn)
        except (schema.DbError, sqlite3.Error):
            rows = []
        finally:
            with suppress(sqlite3.Error):
                conn.close()
        return [dict(proxy=row.get('proxy'), as_seen=row.get('as_seen'),
                     source=row.get('source_id'), reason=row.get('reason'),
                     created_at=row.get('created_at'), shared=bool(row.get('shared')))
                for row in rows if row.get('proxy')]

    def scope_exclusions(self, query=None):
        """What is excluded from the user's scope right now, and by whom."""
        rows = self.scope_exclusion_rows()
        sources = sorted({str(item.get('source') or '') for item in rows} - {''})
        return dict(count=len(rows), proxies=rows[:SCOPE_EXCLUSION_LIMIT], sources=sources,
                    limit=SCOPE_EXCLUSION_LIMIT, truncated=len(rows) > SCOPE_EXCLUSION_LIMIT,
                    storage='database')

    def exclude_source_scope(self, payload):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        """Exclude the addresses one source delivered from the current scope.

        Only *exclusive* addresses go by default: an address another source
        also delivered is not this source's to remove, and a shared address
        needs an explicit ``include_shared`` (source-system-design §12.3).
        """
        payload = payload or {}
        source_id, keys = self.source_scope_keys(payload.get('id'))
        if not keys:
            return dict(id=source_id, excluded=0, delivered=0, shared=0, already_excluded=0,
                        exclusive=0, error='Источник ничего не доставлял; исключать нечего.')
        include_shared = bool(payload.get('include_shared'))
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана. Сначала соберите адреса.')
        try:
            placeholders = ','.join('?' * len(keys))
            delivered = [row[0] for row in conn.execute(
                'SELECT proxy FROM candidate_seen WHERE source IN (%s) ORDER BY proxy' % placeholders,
                keys)]
            shared = set()
            for row in conn.execute(
                    'SELECT proxy, COUNT(DISTINCT source) AS n FROM candidate_seen '
                    'WHERE proxy IN (SELECT proxy FROM candidate_seen WHERE source IN (%s)) '
                    'GROUP BY proxy HAVING n > 1' % placeholders, keys):
                shared.add(row[0])
        except sqlite3.Error:
            delivered, shared = [], set()
        finally:
            with suppress(sqlite3.Error):
                conn.close()
        already = {str(item.get('proxy')) for item in self.scope_exclusion_rows()}
        exclusive = [value for value in delivered if value not in shared]
        chosen = delivered if include_shared else exclusive
        added, present = [], 0
        stamp = time.time()
        with self.collection_write() as writer:
            for value in chosen:
                # `candidate_seen.proxy` is the address exactly as a list
                # published it (`198.51.100.1:8080`), while a results row and
                # `endpoints.canonical` carry the normalised one
                # (`http://198.51.100.1:8080`).  The exclusion is stored in the
                # normalised form, because that is the form `scoped_rows`
                # compares against; without this the list would be right and
                # the exclusion would hide nothing.
                canonical = core.normalize_custom(value) or value
                if canonical in already:
                    present += 1
                    continue
                try:
                    schema.add_scope_exclusion(
                        writer, canonical, source_id=source_id, as_seen=value,
                        reason='source_scope', shared=value in shared, now=stamp)
                except (schema.DbError, sqlite3.Error):
                    continue
                already.add(canonical)
                added.append(canonical)
            writer.commit()
        return dict(id=source_id, excluded=len(added), delivered=len(delivered),
                    exclusive=len(exclusive), shared=len(shared & set(delivered)) - present,
                    already_excluded=present, include_shared=include_shared,
                    excluded_total=len(self.scope_exclusion_rows()),
                    sample=[{'proxy': value, 'shared': value in shared} for value in added[:20]])

    def clear_scope_exclusions(self, payload):
        from proxy_workbench.base.storage import db as schema
        """Remove exclusions, either all of them or those of one source."""
        payload = payload or {}
        source_id = payload.get('source')
        if source_id:
            source_id, _keys = self.source_scope_keys(source_id)
        with self.collection_write() as conn:
            try:
                removed = schema.clear_scope_exclusions(conn, source_id=source_id or None)
                conn.commit()
            except (schema.DbError, sqlite3.Error) as exc:
                raise ValueError('Не удалось вернуть адреса в область: %s' % exc) from None
        return dict(removed=removed, remaining=len(self.scope_exclusion_rows()),
                    source=str(source_id) if source_id else None)
