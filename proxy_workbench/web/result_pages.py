"""Read and rank result pages from a single SQLite snapshot.

App supplies the plan and session state for pages, matrices and bulk reads.
"""
from __future__ import annotations

import dataclasses
import json
import sqlite3
import threading
import time
import weakref

from proxy_workbench.base import admission
from proxy_workbench.base import http_outcomes
from .views import COMPACT_COLUMNS
from proxy_workbench.base.i18n import state_detail_text


PAGE_SIZE_MAX = 200
RESULT_VIEWS = ('fresh', 'stale', 'failed', 'rejected', 'unknown', 'all')
# A policy rejection is separate from a failed measurement.
FRESHNESS_FRESH = 'fresh'
FRESHNESS_STALE = 'stale'
FRESHNESS_FAILED = 'failed'
FRESHNESS_UNKNOWN = 'unknown'
FRESHNESS_REJECTED = 'rejected'

# A temporary page locator must never collide with a stored JSON field.
_DETAIL_ROW = object()


#: The same question as `core.observation_state(row) == OBSERVATION_FAILED`, for a scan of a whole folder.
#: Lists of public proxies are mostly dead, and decoding each of them only to count it would be slow.
def _ratio_sql(name):
    return f"json_type(payload,'$.{name}') IN ('integer','real') AND json_extract(payload,'$.{name}')=0"


_FAILED_SQL = f"""CASE WHEN json_valid(payload) THEN coalesce(
    coalesce(json_type(payload,'$.check_passed'),'true')<>'true'
    OR coalesce(json_extract(payload,'$.error'),'') NOT IN ('',0)
    OR coalesce(json_extract(payload,'$.error_code'),'') NOT IN ('',0)
    OR CASE WHEN json_type(payload,'$.min_target_reliability') IS NOT NULL
       THEN {_ratio_sql('min_target_reliability')} ELSE {_ratio_sql('reliability')} END, 0)
    AND json_extract(payload,'$.proxy')=proxy
    AND (?='' OR coalesce(json_extract(payload,'$.collection_id'),'') IN ('',?)) ELSE 0 END"""


def failed_check(row, collection=''):
    """Whether a saved address failed its last check of this collection."""
    return (admission.observation_state(row) == admission.OBSERVATION_FAILED
            and (not collection or row.get('collection_id') in (None, '', collection)))


def in_results(conn, plan, proxies):
    from proxy_workbench.base.storage import db as schema
    """Whether the results page may show all these addresses.

    An export holds only what passed. An address that failed is never in it,
    so its measurement is looked up in the database.
    """
    visible = plan['visible']
    left = [] if visible is None else [proxy for proxy in proxies if proxy not in visible]
    if not left:
        return True
    if plan.get('failures') is None or conn is None:
        return False
    keyed = 'endpoint_id' in schema.columns(conn, 'results')
    sql = 'SELECT payload FROM results WHERE profile=? AND proxy=?' + (' AND endpoint_id=?' if keyed else '')
    for proxy in left:
        found = False
        for (raw,) in conn.execute(sql, (plan['profile'], proxy, *([schema.endpoint_id(proxy)] if keyed else ()))):
            try:
                row = json.loads(raw)
            except (TypeError, ValueError, RecursionError):
                continue
            found = found or isinstance(row, dict) and row.get('proxy') == proxy and failed_check(row, plan['failures'])
        if not found:
            return False
    return True


def _set_reference_state(row):
    # Derive the label from recorded evidence. An imported display string
    # cannot authorize a match, and samples may be dropped before paging.
    row.pop('reference_state', None)
    if state := http_outcomes.reference_state(row):
        row['reference_state'] = state


def freshness_of(verdict, row):
    """Classify a saved row by measurement state and policy outcome."""
    reason = verdict.reason_code
    if verdict.time_state in (admission.TIME_UNKNOWN, admission.CLOCK_ROLLBACK) or (
            verdict.observation_state == admission.OBSERVATION_MISSING):
        return FRESHNESS_UNKNOWN
    if verdict.observation_state == admission.OBSERVATION_FAILED:
        return FRESHNESS_FAILED
    if reason in ('E_TIME_TTL_EXPIRED', 'E_TIME_TTL_MISSING', 'E_TIME_FUTURE') or (
            verdict.time_state == admission.TIME_EXPIRED):
        return FRESHNESS_STALE
    if verdict.admitted:
        return FRESHNESS_FRESH
    if row.get('min_target_reliability') is None and row.get('error'):
        return FRESHNESS_FAILED
    return FRESHNESS_REJECTED


class _PageReader:
    """One reusable SQLite reader. Never hold a transaction between page requests."""

    def __init__(self):
        self.lock = threading.Lock()
        self.closed = False
        self.conn = self.identity = self.saved = None

    def _drop(self):
        if self.conn is not None:
            self.conn.close()
        self.conn = self.identity = self.saved = None

    def begin(self, path):
        if self.closed or not path.is_file():
            return None
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        if self.conn is None or self.identity != identity:
            self._drop()
            self.conn = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2, check_same_thread=False)
            self.identity = identity
        self.conn.execute('BEGIN')
        return self.conn

    def release(self):
        try:
            if self.conn is not None:
                self.conn.rollback()
        except sqlite3.Error:
            self._drop()
            raise
        finally:
            self.lock.release()

    def forget(self):
        """Let go of the file. The next page opens it again."""
        with self.lock:
            self._drop()

    def close(self):
        with self.lock:
            self.closed = True
            self._drop()


class _CountryDirectory:
    """Sparse endpoint countries collected during an existing unfiltered read.

    Keep only SQLite row IDs. An unknown code or an invalid measurement must
    still reach the live reader for geography fallback or diagnostics.
    """
    def __init__(self, plan, version, capacity):
        self.visible = weakref.ref(plan['visible'])
        self.profile = plan['profile']
        self.version = version
        self.capacity = capacity
        self.total = 0
        self.groups = {}

    def add(self, rowid, row):
        code = row.get('country') if row else None
        if not (isinstance(code, str) and len(code) == 2 and code.isascii() and code.isalpha()):
            code = ''
        else:
            code = code.upper()
        self.total += 1
        if code not in self.groups:
            self.groups[code] = []
        ids = self.groups[code]
        if ids is not None:
            if len(ids) >= self.capacity:
                self.groups[code] = None  # broad selections take the normal path
            else:
                ids.append(rowid)

    def candidates(self, plan, version, countries):
        if (self.version != version or self.profile != plan['profile']
                or self.visible() is not plan['visible']):
            return None
        selected = []
        for code in (*countries, ''):
            ids = self.groups.get(code, ())
            if ids is None or len(ids) + len(selected) > self.capacity:
                return None
            selected.extend(ids)
        return (json.dumps(sorted(selected), separators=(',', ':')) if selected else '',
                self.total - len(selected))


class _CountryIndex(_PageReader):
    """Keep only possible row IDs for the next page of a large country filter.

    The SQLite data version is meaningful only on the same connection. Never
    retain a transaction between pages. A concurrent reader uses the normal
    stateless path instead of waiting for the first page to finish.
    """
    max_results: int  # Supplied by the GUI's publication policy.
    minimum = 10_000
    capacity = 8192
    directory = None

    def _drop(self):
        self.directory = None
        super()._drop()

    def claim(self, plan, limit, counts, current_file):
        visible = plan.get('visible')
        return (counts is not None and not current_file and limit and 0 < limit <= PAGE_SIZE_MAX
                and plan['sort'] == 'recommended' and plan['country_basis'] == 'endpoint'
                and not plan['search'] and not plan['quick'] and not plan.get('network_type')
                and 'annotation_entries' not in plan and not plan['collection'] and not plan.get('stable_only')
                and isinstance(visible, frozenset) and self.minimum <= len(visible) <= self.max_results
                and self.lock.acquire(blocking=False))

    def scan(self, profile, projection, country_miss):
        """Recognize repeated measurements in one scan, never across snapshots."""
        select = 'SELECT CAST(payload AS BLOB), proxy, rowid, CASE '
        tail = f'{projection} END FROM results WHERE profile=?'
        rows = self.conn.execute(select + tail + ' ORDER BY rowid', (profile,))
        # Probe a bounded prefix. An import may contain many identical records
        # except for the address. Reuse only a proven miss, never an admission.
        previous = None
        for position, row in enumerate(rows):
            yield row
            if position >= 15:
                break
            raw, proxy, rowid, code = row
            if not raw or len(raw) > 4096 or not country_miss(raw, proxy, code):
                continue
            prefix = b'{"proxy": ' + json.dumps(proxy).encode()
            if not raw.startswith(prefix):
                continue
            suffix = raw[len(prefix):]
            if suffix == previous:
                # Quoting the live address preserves JSON structure even for
                # escaped characters. Read the proven suffix once by ID so
                # no payload goes into a query parameter or SQL trace. The
                # matched prefix is ASCII and SQLite offsets start at one.
                repeated = """WHEN typeof(proxy)='text' AND payload COLLATE BINARY =
                              ('{"proxy": ' || json_quote(proxy) ||
                               (SELECT substr(payload, ?) FROM results WHERE rowid=?)) THEN 1 """
                rows = self.conn.execute(select + repeated + tail + ' AND rowid>? ORDER BY rowid',
                                         (len(prefix) + 1, rowid, profile, rowid))
                break
            previous = suffix
        yield from rows

    def lookup(self, plan, countries):
        # The profile read has already pinned this transaction's snapshot.
        version = self.conn.execute('PRAGMA data_version').fetchone()[0]
        signature = version, plan['profile'], countries
        if self.saved is not None:
            old, visible, ids, misses = self.saved
            if old == signature and visible() is plan['visible']:
                return signature, ids, misses
        if self.directory is not None:
            match = self.directory.candidates(plan, version, countries)
            if match is not None:
                return signature, *match
        return signature, None, 0


class _FailureIndex(_PageReader):
    """Where the exported rows are, and how many other addresses failed.

    Lists of public proxies are mostly dead. A page without filters only counts those, so it does not have to look
    at each of them again until the table or the export changes. Until then only exported rows are read.
    """
    minimum = 4 * 1024 * 1024   # A smaller table is read at once.
    capacity = 50_000

    def claim(self, plan, counts, path):
        if (counts is None or plan.get('failures') is None or not isinstance(plan.get('visible'), frozenset)
                or len(plan['visible']) > self.capacity):
            return False
        try:
            large = path.stat().st_size >= self.minimum
        except OSError:
            return False
        return large and self.lock.acquire(blocking=False)

    def key(self, plan, collection):
        # A read of the profile has already pinned the snapshot of this transaction.
        version = self.conn.execute('PRAGMA data_version').fetchone()[0]
        return version, plan['profile'], plan['failures'], collection

    def known(self, key, visible):
        """Row IDs of the export as JSON and the failed addresses by protocol, or None."""
        if self.saved is not None and self.saved[0] == key and self.saved[1]() is visible:
            return self.saved[2:]
        return None

    def keep(self, key, visible, rowids, failed):
        if len(rowids) <= self.capacity:
            self.saved = key, weakref.ref(visible), json.dumps(rowids, separators=(',', ':')), failed


class ResultPagesMixin:
    def scoped_rows(self, plan, *, limit=None, offset=0, counts=None, include_samples=False,
                    regions=None, filter_stats=None, current_file=False, file_info=None, detail_tokens=False,
                    diagnostics=None):
        from proxy_workbench.proxies.checks import engine as core
        """One ordered window and the full matching total, optionally counting every view.

        Bulk operations still request the complete scope by omitting the window.
        Matching and counting share a read transaction, policy and clock. Only
        the matrix needs individual samples in the returned rows.
        """
        if counts is not None:
            counts.clear()
            counts.update(dict.fromkeys(RESULT_VIEWS, 0))
        if regions is not None:
            regions.clear()
        if not plan.get('profile') or not plan.get('available'):
            return [], 0, 0, {}
        index = getattr(self, '_country_pages', None)
        indexed = index and index.claim(plan, limit, counts, current_file)
        path = self.data / 'proxies.sqlite3'
        reader = index if indexed else getattr(self, '_failure_pages', None)
        if not indexed and reader and not reader.claim(plan, counts, path):
            reader = None
        conn = None
        try:
            conn = reader.begin(path) if reader else self.read_connection()
            if conn is None:
                return [], 0, 0, {}
            cfg = self.profile_config(conn, plan['profile'])
            denylist = core.load_local_denylist(self.data)
            if denylist.error:
                raise ValueError('Не удалось прочитать локальный denylist; обновите список.')
            policy = self.result_policy(plan, cfg, denylist=denylist if denylist.rules else None)
            provider_of = self.provider_resolver()
            if policy.exclude_hosting:
                policy = dataclasses.replace(policy, hosting_of=lambda proxy: core.is_hosting(proxy, provider_of))
            ranked = plan['sort'] == 'recommended' and limit != 0
            page = not current_file and limit is not None and 0 < limit <= PAGE_SIZE_MAX
            deep = ranked and offset >= PAGE_SIZE_MAX
            # Only a bounded page can fetch its exact rows in one indexed batch.
            keep_rowids = page and (deep or include_samples) and self._has_result_rowid(conn)
            defer_rows = deep and keep_rowids
            defer_samples = include_samples and keep_rowids
            page_sources = not ranked and page
            full_sources = not ranked and not current_file and not page_sources
            source_keys = self.source_keys(conn, plan['profile']) if limit != 0 and full_sources else {}
            seen = 0
            stop = None if limit is None else offset + limit
            criterion = policy.country_criterion
            endpoint_checked = criterion.active and criterion.basis != 'exit'
            exit_checked = criterion.active and criterion.basis != 'endpoint'

            # A large Fresh page needs full admission explanations only
            # for its ranked winners. Keep one clock for both steps.
            batch_fresh = (indexed and plan['view'] == FRESHNESS_FRESH
                           and not include_samples and not deep)

            def candidates():
                nonlocal seen
                matches = self._result_matches(conn, plan, policy, counts, filter_stats,
                                               batch_fresh=batch_fresh,
                                               detail_tokens=detail_tokens and not current_file, keep_rowids=keep_rowids,
                                               diagnostics=diagnostics, summary_only=not include_samples,
                                               defer_samples=defer_samples)
                for row, verdict, bucket in matches:
                    if current_file or file_info is not None:
                        allowed = bucket == FRESHNESS_FRESH and row['proxy'] in plan['snapshot'].admitted
                        if current_file and not allowed:
                            continue
                        if file_info is not None and allowed:
                            file_info['rows'] += 1
                    seen += 1
                    if current_file and seen > self._bulk_copy_limit:
                        raise ValueError(f'В файле может быть не более {self._bulk_copy_limit} строк. Сузьте фильтры.')
                    if regions is not None:
                        # The active view is already applied, the page is not.
                        # Keep the original country value for the table itself.
                        country = row['country'] if endpoint_checked else core.row_country(row, policy.country_of)
                        row['country'] = country
                        code = self.region_code(country)
                        if code not in regions:
                            regions[code] = dict(country=code, total=0, fresh=0, stale=0,
                                                 failed=0, unknown=0, rejected=0)
                        regions[code]['total'] += 1
                        regions[code][bucket] += 1
                    if not ranked and (seen <= offset or (stop is not None and seen > stop)):
                        continue
                    if not current_file and not defer_rows:
                        _set_reference_state(row)
                    if not include_samples:
                        row.pop('samples', None)
                    yield row, verdict, bucket

            def file_row(row, verdict):
                country = row['country'] if endpoint_checked else core.row_country(row, policy.country_of)
                record = dict(proxy=row['proxy'], country=self.region_code(country),
                            checked_at=verdict.checked_at, valid_until=verdict.valid_until,
                            latency_ms=row.get('latency_ms'), min_target_reliability=row.get('min_target_reliability'),
                            recommended=row.get('recommended'))
                if plan.get('exit_region'):
                    record['exit_country'] = admission.row_exit_country(row, policy)
                    record['exit_city'] = row.get('exit_city')
                return record

            window = candidates()
            if ranked:
                window = self._recommended_window(conn, plan, window, offset, stop,
                                                  file_row if current_file else None, defer_rows=defer_rows,
                                                  include_samples=include_samples, detail_tokens=detail_tokens)
            elif page_sources:
                # Consume the full iterator for view totals. It yields only
                # the requested window for these SQL-ordered pages.
                window = list(window)
                source_keys = self.source_keys(conn, proxies=[item[0].get('proxy', '') for item in window])

            if current_file:
                compact = [item[0] if ranked else file_row(item[0], item[1]) for item in window]
                return compact, seen, len(compact), cfg
            entries = plan.get('annotation_entries')
            if entries is None:
                entries = self._annotation_snapshot(strict=False)[0] if limit != 0 else {}
            matched = []
            for summary, verdict, bucket in window:
                if batch_fresh and callable(verdict):
                    verdict = verdict(summary)
                proxy = summary.get('proxy', '')
                summary.update(verdict.as_dict())
                summary['freshness'] = bucket
                if regions is None and not endpoint_checked:
                    summary['country'] = core.row_country(summary, policy.country_of)
                if not exit_checked:
                    resolved = policy.exit_country_of(admission.exit_address_of_row(summary))
                    summary['exit_country'] = self.region_code(resolved) or self.region_code(summary.get('exit_country'))
                if not criterion.active:
                    summary.pop('country_match', None)
                if not ranked:
                    summary['source_keys'] = list(dict.fromkeys(source_keys.get(proxy, ())))
                    summary.pop('recommendation', None)
                summary['provider'] = provider_of(proxy) if provider_of else None
                # Even a stored payload from another device cannot provide
                # this local label. Unfiltered reads classify only this page.
                summary.pop('network_type', None)
                if 'network_lookup' in plan:
                    summary['network_type'] = plan['network_lookup'](proxy)
                annotation = entries.get(proxy) or {}
                summary['tags'] = list(annotation.get('tags') or [])
                summary['favorite'] = bool(annotation.get('favorite'))
                summary['note'] = annotation.get('note') or ''
                summary.pop('detail_token', None)
                matched.append(summary)
            load_samples = defer_samples and not defer_rows
            if matched and (detail_tokens or load_samples):
                self._finish_detail_page(conn, plan, cfg, matched, tokens=detail_tokens, samples=load_samples)
            return matched, seen, len(matched), cfg
        finally:
            if reader:
                reader.release()
            elif conn is not None:
                conn.close()

    def _recommended_window(self, conn, plan, candidates, offset, stop, file_row, *,
                            defer_rows=False, include_samples=False, detail_tokens=False):
        from proxy_workbench.proxies.checks import engine as core
        """Score only matches, retaining provenance only through the requested window."""
        import heapq
        from itertools import islice

        quality = (plan.get('status') or {}).get('source_quality')
        listed, sources = {}, {}
        scorer = core.recommender(quality, listed, sources, plan['min_success'])

        def scored():
            revisions = None
            while block := list(islice(candidates, 256)):
                proxies = [row['proxy'] for row, _, _ in block]
                if quality:
                    if revisions is None:
                        # The newer key starts with profile_id, not profile.
                        # One count avoids a full results scan per source block.
                        revisions = dict(conn.execute(
                            'SELECT proxy, COUNT(*) FROM results WHERE profile=? '
                            'GROUP BY proxy HAVING COUNT(*) > 1', (plan['profile'],)))
                    keys, families = core.recommendation_sources(conn, proxies, revisions)
                    sources.update(keys)
                    listed.update(families)
                    del keys, families
                else:
                    # The source factor is constant. Defer labels to the final page.
                    listed.update(core.listed_counts(conn, proxies=proxies))
                for row, verdict, bucket in block:
                    proxy = row['proxy']
                    row['recommended'] = scorer(row)
                    if file_row:
                        yield file_row(row, verdict), None, bucket
                    else:
                        yield row, verdict, bucket, sources.get(proxy, ()), listed.get(proxy, 0)
                # Drop the old block before advancing the database cursor.
                sources.clear()
                listed.clear()
                del block, proxies

        def rank(item):
            return -(item[0]['recommended'] or 0.0), item[0].get('proxy') or ''

        if defer_rows:
            best = self._recommended_page(conn, plan['profile'], scored(), offset, stop,
                                          include_samples=include_samples, detail_tokens=detail_tokens)
        else:
            best = (sorted(scored(), key=rank) if stop is None
                    else heapq.nsmallest(stop, scored(), key=rank))
            del best[:offset]
        if file_row:
            return best
        labels = {} if quality else self.source_keys(conn, proxies=[item[0]['proxy'] for item in best])
        for i, (row, verdict, bucket, keys, families) in enumerate(best):
            proxy = row['proxy']
            # Reuse the exact scoring inputs of this winner, including primary
            # source multiplicity. Visible source labels remain unique.
            sources[proxy] = keys
            listed[proxy] = families
            row['recommendation'] = scorer.explain(row)
            row['source_keys'] = list(dict.fromkeys(keys if quality else labels.get(proxy, ())))
            best[i] = (row, verdict, bucket)
        return best

    def _recommended_page(self, conn, profile, scored, offset, stop, *, include_samples, detail_tokens):
        from proxy_workbench.proxies.checks import engine as core
        """Retain admission and country decisions while deferring payloads to the final page."""
        import heapq

        seen = 0

        def compact():
            nonlocal seen
            for seen, (row, verdict, bucket, keys, families) in enumerate(scored, 1):
                # The original scan order resolves fully tied revisions.
                yield (-row['recommended'], row['proxy'] or '', seen, row[_DETAIL_ROW], verdict, bucket,
                       row.get('country'), row.get('exit_country'), row.get('country_match'), keys, families)

        # A result can match at most once. SQLite's unfiltered count bounds
        # the suffix without decoding any payload. Use the smaller heap and
        # the actual match count to convert offsets measured from the end.
        suffix = conn.execute('SELECT COUNT(*) FROM results').fetchone()[0] - offset
        if suffix < stop:
            last = heapq.nlargest(max(1, suffix), compact())
            page = last[max(0, seen - stop):max(0, seen - offset)][::-1]
            del last
        else:
            page = heapq.nsmallest(stop, compact())[offset:]
        if not page:
            return []
        rowids = [item[3] for item in page]
        payloads = {rid: (raw, identity) for rid, _, raw, *identity
                    in self._page_measurements(conn, profile, rowids, detail_tokens)}
        best = []
        for score, proxy, _, rowid, verdict, bucket, country, observed, match, keys, families in page:
            raw, identity = payloads.pop(rowid)
            row = self._measurement_decoder(raw)
            if (row.get('proxy') or '') != proxy:
                raise ValueError('Сохранённый результат повреждён.')
            _set_reference_state(row)
            if not include_samples:
                row.pop('samples', None)
            if detail_tokens:
                # Sign from this batch instead of reading the same row again.
                row[_DETAIL_ROW] = (rowid, self._detail_digest(raw), identity)
            row.update(recommended=-score, country=country, exit_country=observed, country_match=match)
            best.append((row, verdict, bucket, keys, families))
        return best

    def _result_matches(self, conn, plan, policy, counts, filter_stats=None, *,
                        now=None, excluded=None, ordered=True, detail_tokens=False, keep_rowids=False,
                        diagnostics=None, summary_only=False, defer_samples=False, batch_fresh=False):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        """Classify once, counting across tabs before applying the active view."""
        status = plan.get('status') or {}
        scope, access = self.snapshot_scope(status), self.snapshot_access()
        collection = plan.get('collection')
        if excluded is None:
            excluded = frozenset(str(item.get('proxy')) for item in self.scope_exclusion_rows())
        hidden = None
        if filter_stats is not None:
            hidden = filter_stats['hidden']
            controls = {
                'E_SCOPE_PROTOCOL': 'protocol',
                'E_SCOPE_HOSTING': 'hosting',
                'E_STATE_ANONYMITY': 'min_anonymity',
                'E_STATE_LATENCY': 'max_latency',
                'E_STATE_MIN_SUCCESS': 'min_success',
            }
        if now is None:
            now = time.time()
        # The country decision must precede freshness, including for failed
        # and expired rows. Admission then only needs the remaining checks.
        remaining = (dataclasses.replace(policy, country_criterion=None, countries=frozenset())
                     if policy.country_criterion.active else policy)
        # Preserve the fresh view's SQL predicate (including legacy rows
        # without min_target_reliability) without discarding other tabs' rows.
        eligibility_sql = '1'
        params = [plan['profile']]
        if plan['view'] == FRESHNESS_FRESH:
            # Above the tolerance, passing the sum already implies a
            # positive value. Keep both tests at or below the boundary.
            eligibility_sql = "json_extract(payload,'$.min_target_reliability')+1e-12>=?"
            if plan['min_success'] <= 1e-12:
                eligibility_sql = "json_extract(payload,'$.min_target_reliability')>0 AND " + eligibility_sql
            params.insert(0, plan['min_success'])
        # Restrict the SQL sort and payload decoding to members of this list.
        # Read membership in the same transaction as the measurements. Legacy
        # results have no endpoint key and still match by canonical address.
        members = None
        by_rowid = keep_rowids or (detail_tokens and self._has_result_rowid(conn))
        locator = 'results.rowid' if by_rowid else 'NULL'
        search = plan['search']
        criterion = policy.country_criterion
        # A known endpoint country outside the include set is definitive.
        # Earlier filters must retain their first-miss counts. Exit-country,
        # missing and ambiguous facts still use the full geography policy.
        country_first = (criterion.basis == 'endpoint' and bool(criterion.include)
                         and not search and not plan['quick'] and 'annotation_entries' not in plan)
        identity = "json_type(payload,'$.proxy')='text' AND json_extract(payload,'$.proxy')=proxy"
        country = "CAST(json_extract(payload,'$.country') AS BLOB)"
        visible = plan['visible']
        # An address that failed is not in the export, so the table finds it here.
        failures = plan.get('failures') if visible is not None and (counts is not None or plan['view'] in (
            'all', FRESHNESS_FAILED)) else None
        only = plan.get('only')
        # Without a filter to test, a failed address is only one more in two counters.
        count_only = (counts is not None and plan['view'] not in ('all', FRESHNESS_FAILED) and not search
                      and not plan['quick'] and not criterion.active and 'annotation_entries' not in plan
                      and not plan.get('network_type') and not plan.get('stable_only'))
        if country_first:
            included_codes = frozenset(code.encode('utf-8') for code in criterion.include)

        def country_miss(raw, proxy, projected):
            if projected == 1:  # Exact repeat of a miss from this scan.
                return bool(proxy.strip())
            # SQLite takes the first duplicate key, Python the last. Leave
            # ambiguous keys and invalid UTF-8 to the full decoder.
            if (projected and len(projected) == 2 and projected.isalpha()
                    and projected.upper() not in included_codes and isinstance(proxy, str) and proxy.strip()
                    and raw.count(b'"proxy"') == 1 and raw.count(b'"country"') == 1
                    and (b'\\' not in raw or b'\\u' not in raw) and b'\0' not in raw):
                if not raw.isascii():
                    try:
                        raw.decode('utf-8')
                    except UnicodeDecodeError:
                        return False
                return True
            return False

        index = getattr(self, '_country_pages', None)
        directory = None
        if (index is not None and conn is index.conn and not excluded and not collection
                and counts is not None and not plan['countries'] and not criterion.active
                and (by_rowid or self._has_result_rowid(conn))):
            version = conn.execute('PRAGMA data_version').fetchone()[0]
            directory = index.new_directory(plan, version)
            locator = 'results.rowid'
        pending_index = None
        saved_ids = resume_after = None
        if (country_first and index is not None and conn is index.conn and not excluded
                and not collection and counts is not None and (by_rowid or self._has_result_rowid(conn))):
            signature, saved_ids, misses = index.lookup(plan, criterion.include)
            if saved_ids is None:
                # The first page needs neither the Fresh gate nor the samples
                # of a definitive miss. Reuse the normal indexed query for the
                # remaining IDs in this snapshot. Fall back for broad filters.
                candidates = []
                projection = f'WHEN json_valid(payload) AND {identity} THEN {country}'
                for raw, proxy, rowid, projected in index.scan(plan['profile'], projection, country_miss):
                    if proxy not in visible:
                        if failures is None or country_miss(raw, proxy, projected):
                            continue
                        # Perhaps a failed address. The query below knows.
                        candidates.append(rowid)
                        if len(candidates) > index.capacity:
                            resume_after = rowid
                            break
                        continue
                    if country_miss(raw, proxy, projected):
                        misses += 1
                    else:
                        candidates.append(rowid)
                        if len(candidates) > index.capacity:
                            # Keep the prefix bounded. Scan the rest normally
                            # without reevaluating any definitive misses.
                            resume_after = rowid
                            break
                if misses:
                    saved_ids = json.dumps(candidates, separators=(',', ':')) if candidates else ''
                    if resume_after is None:
                        pending_index = signature, weakref.ref(visible), saved_ids, misses
            if saved_ids is not None:
                if hidden is not None:
                    filter_stats['in_scope'] += misses
                    hidden['country'] += misses
                if not saved_ids:
                    if pending_index is not None:
                        index.saved = pending_index
                    return
                country_first = resume_after is not None
        # What this page only counts may be known already from an earlier page of the same table and export.
        dead = getattr(self, '_failure_pages', None)
        dead_key = known = None
        if (dead is not None and conn is dead.conn and failures is not None and count_only and only is None
                and not excluded and not remaining.exclude_hosting
                and (not collection or 'endpoint_id' in schema.columns(conn, 'results'))
                and (by_rowid or self._has_result_rowid(conn))):
            dead_key = dead.key(plan, collection or '')
            known = dead.known(dead_key, visible)
            if known is not None:
                dead_key = None
            else:
                locator = 'results.rowid'
                listed_rows, dead_rows = [], {}
        sql_order = ordered and plan['sort'] != 'recommended'
        # Sorting and Fresh eligibility both use json_extract before Python
        # sees a row. Leave an invalid payload as NULL so its key can still
        # be checked against the publication, collection and exclusions.
        value = 'results.payload'
        # Page tokens for legacy views hash the full payload in this loop.
        # A modern table signs the winners later, against their original bytes.
        omit_samples = summary_only and not search and (by_rowid or not detail_tokens)
        if omit_samples or defer_samples or search or country_first or sql_order or plan['view'] == FRESHNESS_FRESH:
            value = 'CASE WHEN json_valid(results.payload) THEN results.payload END'
        source = f'SELECT results.proxy, {locator} AS locator, {value} AS payload FROM results '
        if collection and 'endpoint_id' in schema.columns(conn, 'results'):
            source += ('JOIN membership m ON m.endpoint_id = results.endpoint_id '
                       'JOIN endpoints e ON e.id = m.endpoint_id AND e.canonical = results.proxy '
                       'WHERE profile=? AND m.collection_id=?')
            params.append(collection)
        else:
            source += 'WHERE profile=?'
            if saved_ids is not None:
                prefix = source + ' AND results.rowid IN (SELECT value FROM json_each(?))'
                params.append(saved_ids)
                if resume_after is not None:
                    prefix += ' UNION ALL ' + source + ' AND results.rowid > ?'
                    params.extend((plan['profile'], resume_after))
                source = prefix
            if collection:
                members = frozenset(row[0] for row in conn.execute(
                    'SELECT e.canonical FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
                    'WHERE m.collection_id=?', (collection,)))
        if known is not None:
            source += ' AND results.rowid IN (SELECT value FROM json_each(?))'
            params.append(known[0])
            for scheme, number in known[1].items():
                if remaining.protocol in (None, 'all', scheme):
                    counts[FRESHNESS_FAILED] += number
                    counts['all'] += number
                    if filter_stats is not None:
                        filter_stats['in_scope'] += number
            failures = None
        projection = identity if search else 'NULL'
        if country_first:
            projection = f"CASE WHEN {identity} THEN {country} END"
        # Keep SQLite from flattening the subquery and repeating json_valid
        # for each sort key and filter. Decode the bytes per row so invalid
        # UTF-8 inside a stored JSON string cannot abort the SQLite iterator.
        # Skip constructing the complete attempt tree for every candidate.
        # For short records a second SQLite projection costs more than it saves.
        # Retain the raw bytes to detect invalid UTF-8 even in omitted samples.
        summary = 'NULL'
        if defer_samples:
            summary = "CAST(json_remove(payload,'$.samples') AS BLOB)"
            if search:
                # A nonmatching address only needs its key, not another JSON
                # projection. Python remains the authority for Unicode search.
                summary = f'CASE WHEN instr(lower(proxy), ?) THEN {summary} END'
                params.insert(0, search)
        elif omit_samples:
            needed = '1'
            if (country_first or pending_index is not None) and len(criterion.include) <= 32:
                # A shorter copy only helps a row Python decodes. Rows with a
                # foreign endpoint country are nearly all definitive misses.
                # Any row without the copy still decodes the full payload.
                needed = ("coalesce(upper(CAST(json_extract(payload,'$.country') AS BLOB)) IN ("
                          + ','.join('?' for _ in criterion.include) + '), 1)')
                params[0:0] = sorted(criterion.include)
            summary = (f"CASE WHEN length(CAST(payload AS BLOB)) >= 1024 AND {needed} "
                       "THEN CAST(json_remove(payload,'$.samples') AS BLOB) END")
        needs_attempts = plan['quick'] in http_outcomes.ATTEMPT_FILTERS
        reference_filter = plan['quick'] in http_outcomes.REFERENCE_FILTERS
        failed_sql = '0'
        if failures is not None:
            failed_sql = _FAILED_SQL
            params[0:0] = [failures, failures]
        sql = (f'SELECT {failed_sql}, CAST(payload AS BLOB), {summary}, {eligibility_sql}, proxy, locator, {projection} '
               f'FROM ({source} LIMIT -1 OFFSET 0)')
        if sql_order:
            sql += ' ORDER BY ' + plan['order']

        def explain(row):
            return admission.admit(row, scope, access, remaining, now, published_at=status.get('generated_at'))

        def classify(row, eligible, listed=True):
            verdict = explain(row)
            bucket = freshness_of(verdict, row)
            if not listed:
                if bucket != FRESHNESS_FAILED:
                    return None
                if filter_stats is not None:
                    filter_stats['in_scope'] += 1
            if filter_stats is not None and bucket == FRESHNESS_REJECTED:
                # Only the actual first policy rejection counts. Failed, stale
                # and time-unknown observations have their own tabs.
                filter_stats['rejected'][controls.get(verdict.reason_code, 'other')] += 1
            if counts is not None:
                counts[bucket] = counts.get(bucket, 0) + 1
                counts['all'] += 1
            if eligible and plan['view'] in ('all', bucket):
                return row, verdict, bucket

        # Reuse the core's all-fresh proof on live SQLite records. Remove
        # only resolvers whose corresponding rules cannot run. A failed
        # proof or an active callback keeps the ordinary per-row decisions.
        proof_policy = None
        # Both sparse and broad selections apply matches_filters before
        # testing the remaining policy on this read's live records.
        indexed_country = saved_ids is not None or resume_after is not None
        if (batch_fresh and (directory is not None or indexed_country)
                and remaining.deny_match is None and remaining.protocol in (None, 'all')
                and not remaining.exclude_hosting and not remaining.countries):
            proof_policy = dataclasses.replace(remaining, country_criterion=None, protocol_of=None,
                                               country_of=None, exit_country_of=None, hosting_of=None)

        def fresh_block(block):
            rows = [row for row, _ in block]
            if admission.current_publication(rows, scope, access, proof_policy, now,
                                             published_at=status.get('generated_at'), generation=plan['generation']):
                counts[FRESHNESS_FRESH] += len(rows)
                counts['all'] += len(rows)
                for row, eligible in block:
                    if eligible:
                        # Defer only the explanation, using the same scope,
                        # policy and timestamp. The SQL gate stays separate.
                        yield row, explain, FRESHNESS_FRESH
            else:
                for row, eligible in block:
                    if match := classify(row, eligible):
                        yield match

        # Only a declared endpoint code is independent of the address.
        # Cache its normalized spelling for this scan, never the record.
        endpoint_hits = {} if indexed_country and not criterion.exclude else None
        block = []
        for failed, raw, short, eligible, proxy, rowid, projected in conn.execute(sql, params):
            if not eligible and counts is None:
                continue
            if only is not None and proxy not in only:
                continue
            listed = visible is None or proxy in visible
            if not listed and not failed:
                continue
            if (members is not None and proxy not in members) or proxy in excluded:
                continue
            if dead_key is not None:
                if listed:
                    listed_rows.append(rowid)
                else:
                    scheme = core.proxy_protocol(proxy)
                    dead_rows[scheme] = dead_rows.get(scheme, 0) + 1
            if not listed:
                directory = None        # It indexes the export only.
                if (remaining.protocol not in (None, 'all') and core.proxy_protocol(proxy) != remaining.protocol
                        or remaining.exclude_hosting and remaining.hosting_of and remaining.hosting_of(proxy)):
                    continue
                if count_only:
                    counts[FRESHNESS_FAILED] += 1
                    counts['all'] += 1
                    if filter_stats is not None:
                        filter_stats['in_scope'] += 1
                    continue
            try:
                if country_first and country_miss(raw, proxy, projected):
                    if hidden is not None and listed:
                        filter_stats['in_scope'] += 1
                        hidden['country'] += 1
                    continue
                payload = raw.decode('utf-8') if raw is not None else None
                if (search and projected and isinstance(proxy, str) and search not in proxy.lower()
                        and payload.count('"proxy"') == 1
                        and ('\\' not in payload or '\\u' not in payload) and '\0' not in payload):
                    row = {'proxy': proxy}
                else:
                    content = short if short and '\0' not in payload else payload
                    row = self._measurement_decoder(content) if content is not None else None
                    if short and isinstance(row, dict) and (
                            (needs_attempts and not http_outcomes.has_counts(row))
                            or ((reference_filter or counts is not None) and core._may_have_reference(payload))):
                        # Legacy samples and newer summary counters may
                        # disagree. Compare both before discarding attempts.
                        row = self._measurement_decoder(payload)
            except (TypeError, ValueError, RecursionError):
                row = None
            valid = (isinstance(row, dict) and isinstance(proxy, str) and proxy.strip()
                     and row.get('proxy') == proxy)
            if directory is not None:
                if directory.total >= index.max_results:
                    directory = None
                else:
                    directory.add(rowid, row if valid else None)
            if not valid:
                if diagnostics is not None and listed:
                    diagnostics['skipped_invalid'] = diagnostics.get('skipped_invalid', 0) + 1
                continue
            if filter_stats is not None and listed:
                filter_stats['in_scope'] += 1
            misses_of = hidden if listed else None
            if 'annotation_entries' in plan:
                entry = plan['annotation_entries'].get(proxy) or {}
                tags = entry.get('tags') or ()
                note = (entry.get('note') or '').strip()
                mark = plan['mark']
                missed = None
                if ((mark == 'favorite' and not entry.get('favorite'))
                        or (mark == 'noted' and not note) or (mark == 'tagged' and not tags)
                        or (mark == 'unmarked' and (entry.get('favorite') or tags or note))):
                    missed = 'mark'
                elif plan['tag'] and not any(tag.strip().casefold() == plan['tag'] for tag in tags):
                    missed = 'tag'
                elif plan['note_q'] and plan['note_q'] not in note.casefold():
                    missed = 'note_q'
                if missed:
                    if misses_of is not None:
                        misses_of[missed] += 1
                    continue
            if not self.matches_filters(plan, row, policy, misses_of, now=now, endpoint_hits=endpoint_hits):
                continue
            if proof_policy is not None and listed:
                if by_rowid:
                    row[_DETAIL_ROW] = rowid
                block.append((row, eligible))
                # Do not keep a batch of large attempt trees alive.
                if len(block) == 32 or ('samples' in row and len(raw) >= 1024):
                    yield from fresh_block(block)
                    block.clear()
            elif match := classify(row, eligible, listed):
                if by_rowid or detail_tokens:
                    row[_DETAIL_ROW] = rowid if by_rowid else self._detail_digest(payload)
                yield match
        if block:
            yield from fresh_block(block)
        # Publish only a completely consumed scan. Abandoned generators and
        # failed queries cannot replace a known-good index.
        if directory is not None:
            index.directory = directory
        if pending_index is not None:
            index.saved = pending_index
        if dead_key is not None:
            dead.keep(dead_key, visible, listed_rows, dead_rows)

    @staticmethod
    def region_code(country):
        from proxy_workbench.proxies.checks.geography import geoip
        code = country.strip().upper() if isinstance(country, str) and country.isascii() else ''
        return code if geoip.COUNTRY_CODE.fullmatch(code) else None

    def matches_filters(self, plan, row, policy, hidden=None, *, now=None, endpoint_hits=None):
        from proxy_workbench.proxies.checks import engine as core
        """Apply shared filters in order, optionally counting only the first miss."""
        proxy = row.get('proxy', '')
        if plan['search'] and plan['search'] not in proxy.lower():
            if hidden is not None:
                hidden['q'] += 1
            return False
        quick = plan['quick']
        if quick == 'speed':
            speed = row.get('speed') if isinstance(row.get('speed'), dict) else {}
            speed_mbps = speed.get('mbps', row.get('mbps'))
            quick_match = speed_mbps is not None and speed_mbps > 0
        elif quick == 'http':
            quick_match = core.proxy_protocol(proxy) in ('http', 'https')
        elif quick == 'clean':
            quick_match = core.reputation_status(row) == 'clean'
        elif quick in http_outcomes.ATTEMPT_FILTERS or quick in http_outcomes.REFERENCE_FILTERS:
            quick_match = http_outcomes.matches(row, quick)
        else:
            quick_match = True
        if not quick_match:
            if hidden is not None:
                hidden['quick'] += 1
            return False
        criterion = policy.country_criterion
        code = row.get('country') if endpoint_hits is not None else None
        if isinstance(code, str) and code in endpoint_hits:
            row['country'] = endpoint_hits[code]
            row['country_match'] = 'endpoint'
        elif criterion.active:
            decision, endpoint, observed = admission.country_verdict(row, policy, now)
            if not decision.matched:
                if hidden is not None:
                    hidden['country'] += 1
                return False
            if criterion.basis != 'exit':
                row['country'] = endpoint
            if criterion.basis != 'endpoint':
                row['exit_country'] = observed
            if decision.unknown:
                row['country_match'] = 'needs_measurement' if decision.needs_measurement else 'unverified'
            elif criterion.basis == 'either':
                if endpoint in criterion.include and observed in criterion.include:
                    row['country_match'] = 'both'
                else:
                    row['country_match'] = 'endpoint' if endpoint in criterion.include else 'exit'
            else:
                row['country_match'] = criterion.basis
                if isinstance(code, str) and len(code) == 2 and code.isascii() and code.isalpha():
                    endpoint_hits[code] = endpoint
        if plan.get('network_type') and plan['network_lookup'](proxy) != plan['network_type']:
            if hidden is not None:
                hidden['network_type'] += 1
            return False
        if plan.get('stable_only'):
            from proxy_workbench.proxies.results import result_stability

            entry = plan['stable_members'].get(proxy)
            if (entry is None or entry[0] != row.get('checked_at') or now >= entry[1]
                    or not result_stability.public_scope_matches(
                        row, plan['stable_status'], self.snapshot_access(), now)):
                if hidden is not None:
                    hidden['stable_only'] += 1
                return False
        return True

    def source_keys(self, conn, profile=None, *, proxies=None):
        from proxy_workbench.proxies.checks import engine as core
        try:
            return core.source_map(conn, profile, proxies=proxies)
        except sqlite3.Error:
            return {}

    def results(self, query):
        from proxy_workbench.proxies.checks import engine as core
        """One page of the current scope, with a digest the client must reuse."""
        plan = self.result_plan(query)
        scope = dict(collection=plan['collection'], measured_collection=plan.get('measured_collection') or '')
        if 'network_facts' in plan:
            scope['network_facts'] = plan['network_facts']
        regions = {} if query.get('regions') == ['1'] else None
        if query.get('fresh_file') == ['1'] and plan['view'] == FRESHNESS_FRESH and plan['published']:
            scope['fresh_file'] = dict(rows=0, limit=self._bulk_copy_limit)
        if query.get('explain') == ['1']:
            scope['filter_stats'] = dict(
                in_scope=0, hidden=dict(q=0, quick=0, country=0),
                rejected=dict(protocol=0, hosting=0, min_anonymity=0, max_latency=0, min_success=0, other=0))
            for key in ('mark', 'tag', 'note_q', 'network_type', 'stable_only'):
                if plan[key]:
                    scope['filter_stats']['hidden'][key] = 0
        if not plan['profile'] or not plan['available']:
            if regions is not None:
                scope['regions'] = []
            return dict(rows=[], total=0, targets=[], profile=plan['profile'], offset=plan['offset'],
                        limit=plan['limit'], view=plan['view'], scope_digest=plan['digest'],
                        generation=plan['generation'], published=plan['published'], **scope,
                        state=(plan.get('status') or {}).get('state'),
                        state_detail=(plan.get('status') or {}).get('state_detail'),
                        state_detail_label=state_detail_text((plan.get('status') or {}).get('state_detail')),
                        counts={}, columns=list(COMPACT_COLUMNS), snapshot_state=plan['snapshot'].state)
        counts = {}
        with_matrix = query.get('matrix') == ['1']
        window, total, _, cfg = self.scoped_rows(plan, offset=plan['offset'], limit=plan['limit'],
                                                  counts=counts, include_samples=with_matrix, regions=regions,
                                                  filter_stats=scope.get('filter_stats'), file_info=scope.get('fresh_file'),
                                                  detail_tokens=query.get('detail_tokens') == ['1'], diagnostics=scope)
        if regions is not None:
            scope['regions'] = sorted(regions.values(),
                                      key=lambda r: (-r['total'], r['country'] is None, r['country']))
        if with_matrix:
            scope['matrix'] = self._matrix_rows(window, cfg)
        targets = [dict(name=item.get('name', ''), url=core.public_url(item['url']))
                   for item in cfg.get('targets', []) if isinstance(item, dict) and item.get('url')]
        return dict(rows=window, total=total, targets=targets, profile=plan['profile'],
                    offset=plan['offset'], limit=plan['limit'], view=plan['view'],
                    scope_digest=plan['digest'], generation=plan['generation'],
                    published=plan['published'], snapshot_state=plan['snapshot'].state, **scope,
                    state=(plan.get('status') or {}).get('state'),
                    state_detail=(plan.get('status') or {}).get('state_detail'),
                    state_detail_label=state_detail_text((plan.get('status') or {}).get('state_detail')),
                    counts=counts, columns=list(COMPACT_COLUMNS),
                    request_profile=cfg.get('request_profile', 'workbench'),
                    reputation_policy=cfg.get('reputation', {}), anonymity=bool(cfg.get('anonymity')),
                    stale=False, favorites_only=plan['mark'] == 'favorite')

    def view_counts(self, plan):
        """How many rows each freshness view holds; drives the view tabs."""
        counts = {}
        self.scoped_rows(plan, limit=0, counts=counts)
        return counts

    def iter_buckets(self, plan):
        """Freshness bucket of every row in scope, ignoring the active view."""
        probe = dict(plan, view='all', offset=0, limit=PAGE_SIZE_MAX)
        rows, _, _, _ = self.scoped_rows(probe, limit=None)
        return (row.get('freshness') for row in rows)

    @staticmethod
    def _matrix_rows(page, config=None):
        from proxy_workbench.proxies.health import summary as target_health
        """Project just the attempts for the selected window, in its exact order."""
        rows = []
        for row in page:
            samples = (target_health.valid_attempts(row, config) if config is not None
                       else row.get('samples'))
            row.pop('samples', None)
            cells = []
            for sample in samples if isinstance(samples, list) else ():
                if not isinstance(sample, dict):
                    continue
                ms = next((sample[k] for k in ('ms', 'elapsed_ms', 'latency_ms')
                           if sample.get(k) is not None), None)
                cells.append(dict(target=sample.get('target'), attempt=sample.get('attempt'),
                                  ok=bool(sample.get('ok')), status=sample.get('status'),
                                  ms=ms, error=sample.get('error')))
            rows.append(dict(proxy=row.get('proxy'), cells=cells, error=row.get('error'),
                             reliability=row.get('min_target_reliability')))
            if 'network_type' in row:
                rows[-1]['network_type'] = row['network_type']
        return rows

    def matrix(self, query):
        """Compatibility route using the same scope, window and sample projection as Results."""
        data = self.results(dict(query, matrix=['1'], detail_tokens=['0']))
        matrix = dict(rows=data.get('matrix', []), targets=data['targets'], generation=data['generation'],
                      scope_digest=data['scope_digest'], profile=data['profile'])
        if 'network_facts' in data:
            matrix['network_facts'] = data['network_facts']
        return matrix

    def _page_measurements(self, conn, profile, rowids, tokens):
        from proxy_workbench.base.storage import db as schema
        """One indexed batch in the same transaction, after filtering and paging."""
        marks = ','.join('?' * len(rowids))
        extra = self._detail_identity_columns(schema.columns(conn, 'results')) if tokens else ''
        sql = f'SELECT rowid, proxy, payload{extra} FROM results WHERE profile=? AND rowid IN ({marks})'
        return conn.execute(sql, (profile, *rowids))

    def _finish_detail_page(self, conn, plan, cfg, rows, *, tokens, samples):
        """Use the same original measurement for matrix attempts and the signed detail token."""
        context = self._detail_context(plan, cfg) if tokens else None
        pending = {}
        for row in rows:
            handle = row.pop(_DETAIL_ROW)
            if isinstance(handle, bytes):
                row['detail_token'] = self._detail_token(context, row['proxy'], None, handle)
            elif isinstance(handle, tuple):
                row['detail_token'] = self._detail_token(context, row['proxy'], *handle)
            else:
                pending[handle] = row
        if not pending:
            return
        for rowid, proxy, raw, *identity in self._page_measurements(conn, plan['profile'], pending, tokens):
            row = pending.pop(rowid)
            if row.get('proxy') != proxy:
                raise ValueError('Сохранённый результат повреждён.')
            if samples:
                record = self._measurement_decoder(raw)
                if 'samples' in record:
                    row['samples'] = record['samples']
            if tokens:
                row['detail_token'] = self._detail_token(context, proxy, rowid, self._detail_digest(raw), identity)
        if pending:
            raise ValueError('Не удалось прочитать выбранные результаты.')
