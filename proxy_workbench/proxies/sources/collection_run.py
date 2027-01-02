"""Collect local files and remote feeds with shared budgets, checkpoints and reports.

The live run and preview share the same collector. Resolve overridable readers,
normalizers and writers at the start of the operation through proxytool.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from proxy_workbench.cli import messages as cli_messages
from ..checks.geography import geoip
from proxy_workbench.base import http_outcomes, local_network
from proxy_workbench.network import pace
from proxy_workbench.base.storage import db as schema
from proxy_workbench.base.i18n import tr
from ..checks.reputation import Denylist
from .catalog_settings import CATALOG_ADAPTER_KINDS, SourcePlan
from .http import (
    COLLECT_BUDGET_ERRORS, DEFAULT_SOURCE_MAX_BYTES, DEFAULT_SOURCE_MAX_CANDIDATES,
    DEFAULT_SOURCE_MAX_LINE_BYTES, DEFAULT_SOURCE_MAX_REDIRECTS, DEFAULT_SOURCE_PAGES,
    PREVIEW_MAX_BYTES, PREVIEW_MAX_CANDIDATES, SOURCE_LIMIT_ERRORS, SourceFetchError,
)


#: Addresses ``collect`` buffers before one set-based write and commit.
COLLECT_WRITE_BATCH = 10_000
#: A list with more addresses is written between two batches of checks.
LONG_LIST = 10_000
#: Local rows retained while resolving an item limit. Independent of commits.
LOCAL_ITEM_WINDOW = 256
# Coalesce repeated addresses across lookahead windows in the same transaction.
LOCAL_WRITE_WINDOW = 1024
# Distinct local addresses remembered across committed batches.
_PUBLISHED_LIMIT = 65_536


#: Backoff after N consecutive failures of one source, and the quarantine that
#: follows when they keep coming.  F13 asks for both: a provider that is down
#: must not be asked every second, and a source that keeps failing must stop
#: being asked at all until something says it is worth trying again.
SOURCE_BACKOFF_S = (60.0, 300.0, 1800.0, 7200.0, 21600.0)
SOURCE_QUARANTINE_AFTER = 3
SOURCE_QUARANTINE_S = 3600.0
#: A last attempt further ahead than this means that the clock was set back since.
SOURCE_CLOCK_SLACK_S = 3600.0


def _source_backoff_seconds(failures):
    from ..checks.engine import SOURCE_BACKOFF_S

    index = max(0, min(len(SOURCE_BACKOFF_S) - 1, int(failures) - 1))
    return SOURCE_BACKOFF_S[index]


def _without_network(exc):
    """The computer itself has no network, so the failure says nothing about the list.

    Counted against the lists it paused every one of them for hours: a laptop
    that was offline over night had nothing to search in the next morning.
    """
    from ..checks.engine import _network_down, local_os_error

    local = local_os_error(exc)
    return ((local is not None and _network_down(local) or getattr(exc, 'code', None) == 'SOURCE_DNS_ERROR')
            and not local_network.route_addresses())


async def collect_to_size(db, collection_id, sources, inputs, *, want=0, max_items=None,
                          collector=None, on_checkpoint=None, **options):
    """Top up an existing collection. Resolve feeds only if more members are needed."""
    from ..checks.engine import _require_readable_denylist, collect, ensure_collection

    collection_id = ensure_collection(db, collection_id)

    def size():
        return db.execute('SELECT COUNT(*) FROM membership WHERE collection_id=?',
                          (collection_id,)).fetchone()[0]

    before = size()
    missing = max(0, want - before)
    if want:
        max_items = min(max_items, missing) if max_items is not None else missing
    if max_items == 0:
        # Do not even open a list, resolve the catalogue or touch source health.
        budget = dict(max_items=0, max_requests=options.get('max_requests'),
                      max_bytes=options.get('max_bytes'), requests=0, bytes=0, items=0, exhausted=[])
        result = dict(raw_rows=0, blocked=0, sources_total=0, sources=[], budget=budget,
                      unique=db.execute('SELECT COUNT(*) FROM candidates').fetchone()[0],
                      denylist_error=getattr(options.get('denylist'), 'error', None), budget_exhausted=False)
    else:
        _require_readable_denylist(options.get('denylist'))
        if on_checkpoint is not None:
            def save_progress(counters):
                counters.update(collection_before=before, collection_size=before + counters['added'])
                if want:
                    counters.update(requested=want, goal_met=counters['collection_size'] >= want)
                on_checkpoint(counters)

            options['on_checkpoint'] = save_progress
        if max_items is not None:
            options['max_items'] = max_items
        if want and max_items == missing and (collector is None or collector is collect):
            # A local list can satisfy the goal without even opening the
            # source catalogue. Keep one budget if more input is needed.
            result = await collect(db, (), inputs, collection_id=collection_id,
                                   _refill_sources=sources, **options)
        else:
            result = await (collector or collect)(db, sources(), inputs, collection_id=collection_id, **options)
    after = size()
    result.update(collection_id=collection_id, collection_size=after, collection_before=before,
                  added=result.get('budget', {}).get('items', max(0, after - before)))
    if want:
        result.update(requested=want, goal_met=after >= want,
                      stop_reason='want_reached' if after >= want else 'want_short_endpoint')
    return result


class _LocalGoalReached(Exception):
    """Stop a refill even in the middle of expanding one line into protocols."""


async def collect(db, urls, inputs, timeout=60, on_progress=None, denylist=None,
                  allow_private_sources=False, detect_protocols=False,
                  max_source_bytes=DEFAULT_SOURCE_MAX_BYTES,
                  max_source_line_bytes=DEFAULT_SOURCE_MAX_LINE_BYTES,
                  max_source_candidates=DEFAULT_SOURCE_MAX_CANDIDATES,
                  max_source_redirects=DEFAULT_SOURCE_MAX_REDIRECTS,
                  collection_id=None, origin='public', allow_private_endpoints=False,
                  plans=None, now=None, record_provenance=True,
                  *, preview=False, bounded_prefix=False, max_pages=DEFAULT_SOURCE_PAGES,
                  sleep=None, sample_limit=50, quiet=False,
                  max_requests=None, max_items=None, max_bytes=None, _refill_sources=None, on_checkpoint=None,
                  _completed_feeds=None, _completed_inputs=None, _batches=None, _keep_completed_page=False,
                  _open_input=None, _input_prefix=None, _verify_completed=None, polite=None, bot_signer=None):
    """Download every source and put the addresses into one collection.

    ``urls`` is the flat ``--sources`` list; ``plans`` is the same thing after
    the source catalog resolved the user's selection.  Both go through
    :func:`source_spec`, so one fetch path serves both and a catalog entry is
    read by the adapter the catalog names for it.

    What a source offered is recorded, not just consumed: an observation with
    its counters, a generation (an immutable answer), and the cache validators
    plus backoff and quarantine of the next attempt.

    ``preview`` runs the identical fetch/adapter/limit path against a private
    temporary database, so a check of a source can answer every question a real
    collection would and still not touch candidates, provenance or last-good.
    ``bounded_prefix`` is that check's read mode: past the byte budget it keeps
    the prefix it read and reports the truncation as a fact about the *check*,
    where a real collection still refuses the whole body so a public list
    cannot fill memory.

    ``max_requests`` counts all requests, including redirects, retries and
    mirrors. ``max_bytes`` bounds decoded source payload across the run;
    ``max_items`` counts new memberships in the target collection, so existing
    members do not consume a refill's capacity. Zero permits no work in that
    dimension. Exhaustion is reported in ``budget`` and never penalizes the
    source's failure/backoff state.
    """
    from ..checks.engine import (
        COLLECT_WRITE_BATCH, DETECT_PROTOCOLS, HTTP_FIELDS_LINE, INLINE_COMMENT, LOCAL_ITEM_WINDOW,
        LOCAL_WRITE_WINDOW, MAX_SOURCE_BYTES, MAX_SOURCE_CANDIDATES, MAX_SOURCE_LINE_BYTES, MAX_SOURCE_PAGES,
        MAX_SOURCE_REDIRECTS, SCAN_CHECKPOINT_S, SCAN_IDLE_COMMIT_S, SCHEMES, SOURCE_REDIRECT_STATUSES, TLS,
        _collection_body_budget, _collection_budget_error, _collection_specs, _feed_digest, _input_fingerprint,
        _insert_feed_rows, _local_address, _local_normalizer, _matches_local_input, _parse_source_url,
        _read_bounded_body, _read_bounded_lines, _resume_cli_input, _source_headers, _source_limit,
        _source_state_for_fetch, _source_stream, _write_local_candidates, _write_source_provenance,
        adopt_legacy_membership, asyncio, collect, endpoint_columns, ensure_collection, loose_addresses,
        meta_columns, normalize, normalize_custom, open_db, record_source_identity, source_key, source_outcome,
        stored_generation, time,
    )

    if not isinstance(allow_private_sources, bool):
        raise ValueError('allow_private_sources: ожидается bool')
    if not isinstance(allow_private_endpoints, bool):
        raise ValueError('allow_private_endpoints: ожидается bool')
    max_source_bytes = _source_limit(max_source_bytes, 'max_source_bytes', maximum=MAX_SOURCE_BYTES)
    max_source_line_bytes = _source_limit(max_source_line_bytes, 'max_source_line_bytes', maximum=MAX_SOURCE_LINE_BYTES)
    max_source_candidates = _source_limit(max_source_candidates, 'max_source_candidates', maximum=MAX_SOURCE_CANDIDATES)
    max_source_redirects = _source_limit(max_source_redirects, 'max_source_redirects', minimum=0, maximum=MAX_SOURCE_REDIRECTS)
    if max_pages is not None:
        max_pages = _source_limit(max_pages, 'max_pages', minimum=1, maximum=MAX_SOURCE_PAGES)
    for label, value in (('max_requests', max_requests), ('max_items', max_items), ('max_bytes', max_bytes)):
        if value is not None:
            _source_limit(value, label, minimum=0)
    collection_budget = dict(max_requests=max_requests, max_items=max_items, max_bytes=max_bytes,
                             requests=0, items=0, bytes=0, exhausted=[])
    line_limit = min(max_source_line_bytes, max_source_bytes)

    reports = []
    total_rows = 0
    denylist = denylist or Denylist.empty()
    clock = now or time.time
    if preview:
        with tempfile.TemporaryDirectory(prefix='proxy-workbench-preview-') as directory:
            with contextlib.closing(open_db(Path(directory) / 'preview.sqlite3')) as temporary:
                try:
                    answer = await collect(
                        temporary, urls, inputs, timeout, on_progress, denylist, allow_private_sources,
                        detect_protocols, max_source_bytes, max_source_line_bytes, max_source_candidates,
                        max_source_redirects, collection_id=None, origin=origin,
                        allow_private_endpoints=allow_private_endpoints, plans=plans, now=now,
                        record_provenance=record_provenance, bounded_prefix=bounded_prefix,
                        max_pages=max_pages, sleep=sleep, quiet=quiet,
                        max_requests=max_requests, max_items=max_items, max_bytes=max_bytes,
                        _refill_sources=_refill_sources, polite=polite, bot_signer=bot_signer)
                finally:
                    sample = [row[0] for row in temporary.execute(
                        'SELECT proxy FROM candidates ORDER BY proxy LIMIT ?', (int(sample_limit),))]
        answer['preview'] = True
        answer['sample'] = sample
        answer['limits'] = {'max_bytes': max_source_bytes, 'max_candidates': max_source_candidates}
        return answer
    refill = _refill_sources is not None
    specs = [] if refill else _collection_specs(urls, plans)
    run_id = f'src-{int(clock() * 1000)}-{os.urandom(8).hex()}'
    # Collecting into a named list writes membership there; the public source
    # lists keep filling the public base.  Nothing is ever copied between the two.
    collection_id = ensure_collection(db, collection_id)
    if origin not in schema.COLLECTION_ORIGINS:
        raise ValueError('origin: неизвестное происхождение членства коллекции')
    pending_writes = 0
    active_requests = saved_reports = saved_sources = saved_blocked = saved_reused = 0
    prefix_rows = prefix_blocked = 0

    def save_cost():
        nonlocal saved_reports, saved_sources, saved_blocked, saved_reused
        # Source URLs, response content and per-source diagnostics never
        # belong in a worker checkpoint. Include attempts still in flight.
        while saved_reports < len(reports):
            report = reports[saved_reports]
            saved_sources += int('source' in report)
            saved_reused += int('source' in report and report.get('resumed') is True)
            saved_blocked += report.get('blocked', 0)
            saved_reports += 1
        on_checkpoint(dict(requests=collection_budget['requests'], bytes=collection_budget['bytes'],
                           active_requests=active_requests, added=collection_budget['items'],
                           raw_rows=total_rows + prefix_rows, blocked=saved_blocked + prefix_blocked,
                           sources_done=saved_sources, sources_total=len(specs),
                           **({'sources_reused': saved_reused} if saved_reused else {})))

    def publish():
        if on_progress:
            on_progress(dict(phase="collecting", sources_done=sum("source" in r for r in reports),
                             sources_total=len(specs), sources=reports, raw_rows=total_rows,
                             blocked=sum(r.get('blocked', 0) for r in reports),
                             candidates=db.execute("SELECT count(*) FROM candidates").fetchone()[0]))

    local = {}
    published = set() if _input_prefix is not None and len(inputs) > 1 else None
    published_version = None
    local_reserved = None
    parse_local = _local_normalizer(allow_private_endpoints, batch=local)
    window = []
    local_transaction = None
    goal_reached = False
    tasks = []
    if _batches is not None:
        _batches.readers = tasks
        # A check may commit while a list has only delivered a prefix.
        # Save its transport usage on that same connection for CLI runs too.
        if on_checkpoint is not None:
            _batches.collect_cost = save_cost

    def close_local(*, rollback=False):
        nonlocal local_transaction
        if local_transaction and db.in_transaction:
            if local_transaction == 'savepoint':
                if rollback:
                    db.execute('ROLLBACK TO collect_local')
                db.execute('RELEASE collect_local')
            elif rollback:
                db.rollback()
            # commit() below closes a successful stand-alone transaction.
        local_transaction = None

    def flush_local(*, buffer=False):
        nonlocal local_transaction, local_reserved, count, invalid, blocked, check_early, published_version
        if not window and not local:
            return
        # A membership lookup can now precede its write by several event
        # loop turns. Reserve the writer before reading so a concurrent
        # commit cannot invalidate the snapshot while we buffer duplicates.
        if not local_transaction:
            if db.in_transaction:
                db.execute('SAVEPOINT collect_local')
                local_transaction = 'savepoint'
                # The caller may have opened a deferred transaction. Put
                # the first window on disk before yielding in that case.
                buffer = False
            else:
                db.execute('BEGIN IMMEDIATE')
                local_transaction = 'transaction'
        overflow = False
        if window:
            # None means the batch fits without any membership lookups.
            # In a narrow window reserve only the IDs still to be inserted.
            if local_reserved is None:
                local_reserved = set()
            remaining = max_items - collection_budget['items'] - len(local_reserved)
            before = remaining
            # A name retained from an earlier window has already been
            # charged if new. Its next occurrence only updates last_seen.
            addresses = dict.fromkeys(entry[0] for entry in window if entry[0] not in local)
            endpoints = {address: schema.endpoint_id(address) for address in addresses}
            known = set()
            if endpoints and (buffer or len(endpoints) > remaining or (refill and len(endpoints) == remaining)):
                ids = list(endpoints.values())
                size = max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 1)
                for start in range(0, len(ids), size):
                    chunk = ids[start:start + size]
                    marks = ','.join('?' * len(chunk))
                    known.update(row[0] for row in db.execute(
                        f'SELECT endpoint_id FROM membership WHERE collection_id=? AND endpoint_id IN ({marks})',
                        (collection_id, *chunk)))
            for proxy, line_number, bad, denied, position in window:
                prior = local.get(proxy)
                if prior is None:
                    endpoint = endpoints[proxy]
                    if endpoint not in known:
                        if not remaining:
                            # The report includes the first excess address's
                            # line, never any lookahead or its timestamps.
                            count, invalid, blocked = line_number, bad, denied
                            collection_budget['bytes'] = position
                            overflow = True
                            break
                        remaining -= 1
                        local_reserved.add(endpoint)
                    first = clock()
                    local[proxy] = endpoint, first, first
                else:
                    local[proxy] = prior[0], prior[1], clock()
                if refill and remaining == 0:
                    # The bounded lookahead can include duplicates and invalid
                    # lines after the match. Do not count them or update their dates.
                    count, invalid, blocked = line_number, bad, denied
                    collection_budget['bytes'] = position
                    break
            window.clear()
            if buffer and not overflow and len(local) <= LOCAL_WRITE_WINDOW and not (refill and remaining == 0):
                check_early = refill and remaining < before
                return
        if local:
            if published is not None:
                # Check under the writer lock. After any external commit,
                # eviction or restart take the ordinary path, including any
                # repairs to legacy rows for an existing manual membership.
                version = db.execute('PRAGMA data_version').fetchone()[0]
                if version != published_version:
                    published.clear()
                    published_version = version
            stamp = clock() if max_items is None else None
            added = _write_local_candidates(db, local, collection_id, origin, stamp, meta_has_source,
                                            membership_candidates=local_reserved, published=published)
            collection_budget['items'] += added
            if published is not None:
                # Even a full cache remains valid for this transaction.
                # Count only distinct additions before deciding to evict.
                slots = _PUBLISHED_LIMIT - len(published)
                if len(local) > slots and len(local.keys() - published) > slots:
                    published.clear()
                published.update(local)
            local.clear()
            local_reserved = None
            if refill:
                if collection_budget['items'] >= max_items:
                    raise _LocalGoalReached
                # Check as soon as the remaining slots could be full. During
                # a long run of existing members, keep using batched lookups.
                check_early = added > 0
        if overflow:
            _collection_budget_error(collection_budget, 'SOURCE_ITEM_BUDGET')

    def queue_local(proxy):
        nonlocal pending_writes
        remaining = None if max_items is None else max_items - collection_budget['items'] - len(local_reserved or ())
        if remaining is not None and remaining < LOCAL_ITEM_WINDOW:
            window.append((proxy, count, invalid, blocked, collection_budget['bytes']))
        else:
            prior = local.get(proxy)
            if prior is None:
                stamp = clock() if max_items is not None else None
                local[proxy] = schema.endpoint_id(proxy), stamp, stamp
            elif max_items is not None:
                local[proxy] = prior[0], prior[1], clock()
        pending_writes += 1
        if pending_writes >= COLLECT_WRITE_BATCH and _input_prefix is None:
            commit()
        elif window:
            if len(window) >= LOCAL_ITEM_WINDOW or (check_early and len(window) >= remaining):
                flush_local(buffer=True)
        elif remaining is not None and (len(local) >= remaining or len(local) > LOCAL_WRITE_WINDOW):
            flush_local()
        return 'accepted'

    known_members = set()

    def prefetch_members(rows, index, *, replay=False):
        # A long known prefix can precede a one-item refill. Look ahead only
        # within the current write transaction, without accepting any rows.
        if len(pending) + len(rows) - index <= max_items - collection_budget['items']:
            return
        # Keep earlier windows until commit. The join proves both rows
        # exist in this transaction, including on migrated databases.
        batch = rows[index:index + min(LOCAL_ITEM_WINDOW, COLLECT_WRITE_BATCH - pending_writes)]
        ids = [row[0] if replay else schema.endpoint_id(row) for row in batch]
        if not db.in_transaction:
            db.execute('BEGIN')
        size = max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 1)
        for start in range(0, len(ids), size):
            chunk = ids[start:start + size]
            marks = ','.join('?' * len(chunk))
            known_members.update(row[0] for row in db.execute(
                'SELECT m.endpoint_id FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id '
                f'WHERE m.collection_id=? AND m.endpoint_id IN ({marks})',
                (collection_id, *chunk)))

    def queue_candidate(proxy, country=None, source=None, seen=None):
        nonlocal pending_writes
        endpoint = schema.endpoint_id(proxy)
        # Until the batch could fill the remaining slots, every row fits
        # even if all of them are new. Beyond that point only known members
        # can join it without first settling the actual cost of its prefix.
        if (max_items is not None and len(pending) >= max_items - collection_budget['items']
                and endpoint not in known_members):
            flush()
            # The prefix itself may have added this address.
            if collection_budget['items'] >= max_items and not db.execute(
                    'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                    (collection_id, endpoint)).fetchone():
                if refill:
                    # Trim the source without exhausting a hard run budget.
                    raise SourceFetchError('SOURCE_ITEM_BUDGET')
                _collection_budget_error(collection_budget, 'SOURCE_ITEM_BUDGET')
        if not (isinstance(country, str) and geoip.COUNTRY_CODE.fullmatch(country.upper())):
            country = None
        pending.append((proxy, endpoint, country and country.upper(), source,
                        seen if source else None))
        pending_writes += 1
        if len(pending) >= COLLECT_WRITE_BATCH:
            flush()
        if pending_writes >= COLLECT_WRITE_BATCH:
            commit()
        return 'accepted'

    def add(value, protocol='http', country=None, source=None, public_only=True, seen=None):
        value = value.strip()
        raw = value if '://' in value else protocol+'://'+value
        # A remote source never gets to name a hostname or a private address,
        # whatever the flag says: only a list the user handed over locally does.
        if source == 'local' and seen is None:
            proxy = raw if published and raw in published else parse_local(raw)
        elif seen is not None and raw in seen['values']:
            # Only an exact canonical spelling already accepted from this
            # feed can skip parsing. Denials and row counts still apply.
            proxy = raw
        else:
            proxy = normalize(raw) if public_only else normalize_custom(raw)
        if not proxy:
            return 'invalid'
        if denylist.match(proxy):
            return 'blocked'
        if source == 'local' and seen is None:
            return queue_local(proxy)
        if seen is not None and proxy in seen['values']:
            seen['duplicate'] += 1
            return 'accepted'
        if seen is not None and seen.get('defer'):
            # A streamed response can break after thousands of complete lines.
            # Keep its candidates aside until the HTTP body finishes; a retry
            # may return a different list and must not leave the broken prefix
            # in the collection or its source provenance.
            # One insertion-ordered map supplies deduplication, publication
            # order and optional country claims while the response is open.
            seen['values'][proxy] = country
            return 'accepted'
        outcome = queue_candidate(proxy, country, source, seen)
        if source and seen is not None:
            seen['values'][proxy] = None
        return outcome

    pending = []
    country_columns = [name for name in ('country', 'country_at', 'country_source')
                       if name in endpoint_columns(db)]
    meta_has_source = 'source' in meta_columns(db)

    def flush():
        """Write the buffered addresses with one statement per table.

        The same rows and the same conflict rules as one address at a time,
        in a single short transaction: a row-by-row writer spent most of a
        large collection in SQLite call overhead and page writes.
        """
        nonlocal pending
        if not pending:
            return
        rows, pending = pending, []
        # Cleanup can still checkpoint transport use after a failed write.
        # A statement-level ABORT must not leave half a batch for that commit,
        # or roll back measurements already waiting on the shared connection.
        if not db.in_transaction:
            db.execute('BEGIN')
        db.execute('SAVEPOINT collect_feed')
        try:
            added = write_feed_batch(rows)
            db.execute('RELEASE collect_feed')
        except BaseException:
            if db.in_transaction:
                db.execute('ROLLBACK TO collect_feed')
                db.execute('RELEASE collect_feed')
            raise
        collection_budget['items'] += added

    def write_feed_batch(rows):
        ids = list(dict.fromkeys(row[1] for row in rows))
        # The budget lookup already verified a matching endpoint and
        # membership for an overlapping list. Still publish every source
        # link, country claim and legacy candidate, even for manual members.
        unchecked = [key for key in ids if key not in known_members] if known_members else ids
        existing = set()
        size = min(500, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
        for start in range(0, len(unchecked), size):
            chunk = unchecked[start:start + size]
            existing.update(row[0] for row in db.execute(
                f'SELECT id FROM endpoints WHERE id IN ({",".join("?" * len(chunk))})', chunk))
        for _proxy, endpoint, _country, source, seen in rows:
            if endpoint not in known_members and endpoint not in existing:
                existing.add(endpoint)
                if seen is not None:
                    seen['new'] = seen.get('new', 0) + 1
        # Keep capped observations in arrival order even when writes are sorted.
        stamps = {endpoint: clock() for endpoint in ids} if max_items is not None else {}
        # Key order keeps the B-tree writes local; the conflict rules do not
        # depend on the order within one batch.
        rows.sort(key=lambda row: row[1])
        stamp = clock() if max_items is None else None
        # One endpoint entity per canonical address; the collection membership
        # is the scope, and the legacy ``candidates`` row keeps the old readers
        # working.
        unverified = [row for row in rows if row[1] not in known_members] if known_members else rows
        _insert_feed_rows(db, 'INSERT OR IGNORE INTO endpoints(id, canonical)', 2,
                          ((endpoint, proxy) for proxy, endpoint, *_ in unverified))
        if country_columns:
            # A publisher's country claim is written when there is one; a list
            # without countries leaves what an earlier source or import said.
            values = {'country': None, 'country_at': time.time(), 'country_source': 'source'}
            assignments = ', '.join(f'"{name}" = ?' for name in country_columns)
            db.executemany(f'UPDATE endpoints SET {assignments} WHERE id = ?',
                           [[country if name == 'country' else values[name] for name in country_columns]
                            + [endpoint] for _proxy, endpoint, country, *_ in rows if country])
        _insert_feed_rows(db, 'INSERT OR IGNORE INTO candidates(proxy, endpoint_id)', 2,
                          ((proxy, endpoint) for proxy, endpoint, *_ in rows))
        added = _insert_feed_rows(
            db, 'INSERT OR IGNORE INTO membership(collection_id, endpoint_id, added_at, origin)', 4,
            ((collection_id, endpoint, stamps.get(endpoint, stamp), origin)
             for _proxy, endpoint, *_ in unverified))
        sourced = [row for row in rows if row[3]]
        if sourced:
            # How many lists offer an address: rare ones are less crowded and tend to live longer.
            _insert_feed_rows(db, 'INSERT OR IGNORE INTO candidate_seen(proxy, source, endpoint_id)', 3,
                              ((proxy, source, endpoint) for proxy, endpoint, _country, source, _seen in sourced))

            def source_links(replay):
                for _proxy, endpoint, _country, source, seen in sourced:
                    if bool((seen or {}).get('replay')) == replay:
                        observed = stamps.get(endpoint, stamp)
                        yield collection_id, endpoint, source, origin, observed, observed

            links = 'membership_source(collection_id, endpoint_id, source_id, origin, added_at, last_seen_at)'
            _insert_feed_rows(db, 'INSERT OR REPLACE INTO ' + links, 6, source_links(False),
                              ' ON CONFLICT(collection_id, endpoint_id, source_id) DO UPDATE SET'
                              ' last_seen_at=excluded.last_seen_at')
            # A replayed generation (a 304) restores what is missing and leaves
            # the rest as it was: nothing was seen again, so nothing is dated.
            _insert_feed_rows(db, 'INSERT OR IGNORE INTO ' + links, 6, source_links(True))
        # ``record_candidate_meta``, set-based.
        if meta_has_source:
            _insert_feed_rows(
                db, 'INSERT INTO candidate_meta(proxy, country, source)', 3,
                ((proxy, country, source) for proxy, _endpoint, country, source, _seen in rows if country or source),
                ' ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country),'
                ' source=COALESCE(candidate_meta.source, excluded.source)')
        else:
            _insert_feed_rows(db, 'INSERT INTO candidate_meta(proxy, country)', 2,
                              ((proxy, country) for proxy, _endpoint, country, *_ in rows if country),
                              ' ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country)')

        return added

    def commit():
        nonlocal pending_writes, goal_reached
        flush_local()
        close_local()
        flush()
        if _batches is not None:
            # Drain pending verdicts alongside their observations before
            # a failed collection checkpoint can roll both back.
            _batches.before_commit()
        if on_checkpoint is not None:
            save_cost()
        db.commit()
        if _batches is not None and pending_writes:
            _batches.ready.set()
        known_members.clear()
        pending_writes = 0
        # Only committed new memberships count. Stop siblings before they
        # can take a released HTTP slot, retry, or start another page.
        if refill and not goal_reached and collection_budget['items'] >= max_items:
            goal_reached = True
            current = asyncio.current_task()
            for task in tasks:
                if task is not current and not task.done():
                    task.cancel()

    async def before_writing(count):
        if _batches is not None and count > LONG_LIST:
            await _batches.between_checks()

    def add_detected(value, source=None, public_only=True, seen=None):
        """Unlabeled addresses are tried as every protocol; the checks show which one works."""
        value = value.strip()
        if '://' in value:
            return add(value, source=source, public_only=public_only, seen=seen)
        outcomes = [add(value, protocol, source=source, public_only=public_only, seen=seen)
                    for protocol in DETECT_PROTOCOLS]
        return next((o for o in ('accepted', 'blocked') if o in outcomes), 'invalid')

    def cli_readers_stopped():
        return _batches is not None and not _batches.single_job and _batches.stopped

    def collection_deadline_expired():
        if _open_input and _batches is not None and _batches.stopped:
            return True
        if (_batches is not None and _batches.deadline is not None
                and time.monotonic() >= _batches.deadline):
            _batches.stop_readers('DEADLINE_EXCEEDED')
            return True
        return False

    def input_rules(index):
        return _input_fingerprint(index, denylist, allow_private_endpoints, detect_protocols,
                                  line_limit, max_source_candidates)

    def report_resumed_input(index):
        reports.append(dict(input=f'local-input-{index}', rows=0, invalid=0,
                            blocked=0, complete=True, error=None, resumed=True))

    if not refill or inputs:
        publish()
    # Give the first probe an early turn, then amortize commits across
    # larger pages. Keep the larger size for subsequent reviewed files.
    input_batch = 1024 if _input_prefix is None else min(128 if _batches is not None else 1024,
                                                       COLLECT_WRITE_BATCH)
    for input_index, path in enumerate(inputs, 1):
        if input_index > 1:
            await asyncio.sleep(0)
        if collection_deadline_expired():
            break
        count = invalid = blocked = 0
        input_error = None
        check_early = refill
        input_key = str(input_index)
        fingerprint = staged_digest = None
        start_bytes = collection_budget['bytes']
        offset = previous_rows = 0
        try:
            saved = _completed_inputs.get(input_key) if _completed_inputs is not None else None
            if _open_input and _verify_completed and saved and saved[0] == path[1]:
                from ..jobs import run_inputs
                # One-block snapshots already fit the verification bound. For
                # larger files, only a stale proof needs a snapshot for parsing.
                if path[1] > run_inputs.VERIFY_BLOCK_BYTES:
                    fingerprint = input_rules(input_index)
                    if _verify_completed(path, fingerprint, saved):
                        report_resumed_input(input_index)
                        continue
                    saved = None
                    if collection_deadline_expired():
                        break
            # Validate UTF-8 per line. A broken byte beyond a budget boundary
            # must not fail the accepted prefix when the text reader buffers ahead.
            source_file = (_open_input(path) if _open_input else
                           Path(path).open(encoding='utf-8', errors='surrogateescape', newline=''))
            with source_file as handle:
                if _completed_inputs is not None and handle.seekable():
                    if _open_input:
                        # The trusted opener returns a verified in-memory snapshot.
                        input_size = handle.buffer.getbuffer().nbytes
                    else:
                        info = os.fstat(handle.fileno())
                        input_size = info.st_size if stat.S_ISREG(info.st_mode) else None
                    if input_size is not None:
                        if fingerprint is None:
                            fingerprint = input_rules(input_index)
                        if _open_input:
                            from ..jobs import run_inputs
                            staged_digest = run_inputs.completed_digest(fingerprint, path)
                        if saved and saved[0] == input_size:
                            # Ordinary files and legacy staged checkpoints
                            # still need the combined hash of rules + bytes.
                            verified = staged_digest and saved == [input_size, staged_digest]
                            if verified or await _matches_local_input(
                                    handle, fingerprint, *saved, collection_deadline_expired):
                                report_resumed_input(input_index)
                                continue
                            if collection_deadline_expired():
                                break
                if _completed_inputs is not None:
                    _completed_inputs.pop(input_key, None)
                if _input_prefix and fingerprint is not None:
                    if _open_input:
                        offset, fingerprint = run_inputs.resume_prefix(handle, fingerprint, _input_prefix, input_index)
                    else:
                        offset, fingerprint = await _resume_cli_input(
                            handle, fingerprint, _input_prefix, input_index, input_size, collection_deadline_expired)
                    if offset:
                        previous_rows = _input_prefix.get('rows', 0)
                        # Recover the previous queue before a later arrival
                        # can take a slot from an already committed batch.
                        await asyncio.sleep(0)
                        if collection_deadline_expired():
                            break
                    else:
                        _input_prefix.clear()
                        if collection_deadline_expired():
                            break
                elif _input_prefix:
                    _input_prefix.clear()
                # Bound allocation before reading a possibly unterminated line.
                # The extra character distinguishes a full line from a longer one.
                def read_line():
                    limit = line_limit if max_bytes is None else min(line_limit, max_bytes - collection_budget['bytes'])
                    return handle.readline(limit + 1)

                turn = input_batch
                hashed = offset
                for position, line in enumerate(iter(read_line, '')):
                    if position == turn:
                        if _input_prefix is not None:
                            # A scanner can commit on the shared connection
                            # while we yield. Publish the exact complete lines,
                            # their costs and the restart point together first.
                            flush_local()
                            prefix_rows, prefix_blocked = count, blocked
                            end = offset + collection_budget['bytes'] - start_bytes
                            if staged_digest:
                                # Hash just the newly admitted slice of the verified
                                # snapshot, preserving the existing prefix proof.
                                with handle.buffer.getbuffer() as content:
                                    fingerprint.update(content[hashed:end])
                                hashed = end
                            if fingerprint is not None:
                                _input_prefix.update(index=input_index, offset=end, rows=previous_rows + count,
                                                     digest=fingerprint.hexdigest())
                            commit()
                            input_batch = min(turn, COLLECT_WRITE_BATCH)
                        turn += input_batch
                        # Let stop-file and job cancellation run between chunks,
                        # even when every input is a duplicate or a comment.
                        await asyncio.sleep(0)
                        if collection_deadline_expired():
                            input_error = 'SOURCE_DEADLINE'
                            break
                    if window and position % LOCAL_ITEM_WINDOW == 0:
                        flush_local(buffer=True)
                    raw = None if line.isascii() else line.encode('utf-8', errors='surrogateescape')
                    size = len(line) if raw is None else len(raw)
                    if max_bytes is not None and size > max_bytes - collection_budget['bytes']:
                        flush_local()
                    _collection_body_budget(collection_budget, size)
                    if raw is not None:
                        try:
                            raw.decode('utf-8')
                        except UnicodeDecodeError:
                            if window:
                                flush_local()
                            raise
                    if size > line_limit:
                        if window:
                            flush_local()
                        raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
                    if fingerprint is not None and not staged_digest:
                        # newline='' preserves CR/LF and the first line still
                        # includes the BOM. Hash exactly what was admitted.
                        fingerprint.update(line.encode() if raw is None else raw)
                    if not position and not offset:
                        line = line.removeprefix('\ufeff')
                    line = _local_address(line)
                    if not line:
                        continue
                    if previous_rows + count >= max_source_candidates:
                        if window:
                            flush_local()
                        raise SourceFetchError('SOURCE_CANDIDATE_LIMIT')
                    count += 1
                    outcome = (add_detected(line, source='local', public_only=not allow_private_endpoints)
                               if detect_protocols else add(line, source='local',
                                                            public_only=not allow_private_endpoints))
                    invalid += outcome == 'invalid'
                    blocked += outcome == 'blocked'
            flush_local()
        except _LocalGoalReached:
            goal_reached = True
        except SourceFetchError as exc:
            if exc.code not in COLLECT_BUDGET_ERRORS:
                close_local(rollback=True)
                raise
            input_error = exc.code
        except BaseException:
            close_local(rollback=True)
            raise
        report = dict(input=f'local-input-{input_index}', rows=count, invalid=invalid,
                      blocked=blocked, complete=input_error is None and not goal_reached, error=input_error)
        if offset and not _open_input:
            report.update(resumed_bytes=offset, resumed_rows=previous_rows)
        if goal_reached:
            report['stop_reason'] = 'want_reached'
        if report['complete'] and fingerprint is not None:
            size = offset + collection_budget['bytes'] - start_bytes
            _completed_inputs[input_key] = [size, staged_digest or fingerprint.hexdigest()]
            if _input_prefix is not None:
                _input_prefix.clear()
        prefix_rows = prefix_blocked = 0
        reports.append(report)
        total_rows += count
        commit()
        if input_error or goal_reached:
            break
    if refill and not goal_reached and not collection_budget['exhausted']:
        specs = _collection_specs(_refill_sources(), plans)
        publish()
    if _completed_feeds is not None:
        # The worker and CLI pass this set. Retire obsolete plans,
        # and count exact matches without touching source health or HTTP.
        digests = [_feed_digest(plan, denylist) for _, _, plan in specs]
        _completed_feeds.intersection_update(digests)
    gate = asyncio.Semaphore(8)
    # After an interruption every current list can already be committed.
    # Preserve the individual resume records without building an HTTP client.
    needs_transport = specs and (_completed_feeds is None or any(key not in _completed_feeds for key in digests))
    transport = (pace.paced(httpx.AsyncClient(trust_env=False, verify=TLS, follow_redirects=False, timeout=15))
                 if needs_transport else contextlib.nullcontext())
    async with transport as client:
        async def fetch(index, kind, url, plan=None):
            from . import adapters as source_adapters
            nonlocal total_rows
            plan = plan or SourcePlan(source_key(url), url, kind, custom=True)
            if kind in CATALOG_ADAPTER_KINDS and not plan.profile:
                # The string named a catalog format but carried no profile.
                # ``source_adapters`` ships a documented ``generic-v1`` profile
                # for each of the four, so the format is readable and the only
                # thing missing was a name; refusing here made
                # ``source add --source-format json-records`` produce a source
                # the collector then declined to fetch.  A format the adapters
                # do not know still ends up here with no profile, because
                # ``source_spec`` refuses unknown kinds earlier.
                plan.profile = {'kind': kind, 'profile': 'generic-v1', 'config': {}}
            if record_provenance:
                # The identity a previous flat run wrote under the spec hash
                # belongs to this catalog source, and the move is made before
                # the network so it is visible even when the fetch fails.
                adopt_legacy_membership(db, plan)
            key = plan.source_id
            count = invalid = blocked = pages = attempts = 0
            candidate_count = 0
            endpoint_count = 0
            budget = {'used': 0}
            error = None
            started_at = clock()
            state = _source_state_for_fetch(db, key) if record_provenance else None
            if state and (state.get('last_attempt_at') or 0) > started_at + SOURCE_CLOCK_SLACK_S:
                # Written while the clock of the computer was ahead. Its pauses
                # would keep the list silent until that day comes.
                state.update(quarantine_until=None, backoff_until=None, retry_after=None)
            # The worker must refetch after a plan or local rule changes.
            # Legacy collectors share validators by catalog ID.
            feed_digest = digests[index - 1] if _completed_feeds is not None else None
            previous_digest = (state or {}).get('profile_digest')
            changed_plan = feed_digest and previous_digest and previous_digest != feed_digest
            streamed = kind not in CATALOG_ADAPTER_KINDS and kind != 'geonode'
            seen = {'values': {}, 'new': 0, 'duplicate': 0, 'metadata': {}, 'defer': streamed}
            received = recognized = status_code = 0
            reject_reasons = {}
            body_digest = None
            final_url = url
            not_modified = False
            whole_feed = True
            fallback_used = False
            retry_after = None
            parse_state = 'pending'
            http_state = 'not_run'
            response_etag = None
            response_modified = None
            if record_provenance:
                record_source_identity(db, plan)
            # A quarantined source is not asked at all: three failures in a row
            # means the provider is gone, and asking again every collection
            # spends the budget of the sources that are alive.
            if state and (state.get('quarantine_until') or 0) > clock():
                reports.append(dict(source=index, source_id=key, rows=0, invalid=0, blocked=0,
                                    pages=0, attempts=0, complete=False, format=kind,
                                    error='SOURCE_QUARANTINED',
                                    quarantine_until=state.get('quarantine_until'),
                                    next_attempt_at=state.get('quarantine_until')))
                commit()
                publish()
                return
            next_attempt = max((state or {}).get('backoff_until') or 0,
                               (state or {}).get('retry_after') or 0)
            if next_attempt > clock():
                cached = stored_generation(db, key, clock)
                reports.append(dict(source=index, source_id=key, rows=0, invalid=0, blocked=0,
                                    accepted=0, recognized=0, rejected=0, pages=0, attempts=0,
                                    complete=False, format=kind, error='SOURCE_BACKOFF',
                                    http_state='not_attempted', parse_state='not_run',
                                    cache_state='stale_last_good' if cached else 'none',
                                    outcome='unavailable', retry_after=(state or {}).get('retry_after'),
                                    next_attempt_at=next_attempt))
                commit()
                publish()
                return

            def reapply_generation(generation_id):
                """Write a stored generation into the target collection again.

                The same writer as a fetched list -- denylist, item budget and
                per-source membership included -- but on a counter of its own:
                nothing was read, so the report's read counters stay at zero.
                """
                replay = {'values': {}, 'new': 0, 'duplicate': 0, 'metadata': {}, 'replay': True}
                after = ''
                while True:
                    # Keyset pages, each read whole before it is written: the
                    # writer commits, and a statement still reading across a
                    # commit is not something to rely on.
                    rows = db.execute('SELECT g.endpoint_id, e.canonical FROM source_generation_entry g'
                                      ' JOIN endpoints e ON e.id=g.endpoint_id'
                                      ' WHERE g.generation_id=? AND g.endpoint_id>?'
                                      ' ORDER BY g.endpoint_id LIMIT ?',
                                      (generation_id, after, COLLECT_WRITE_BATCH)).fetchall()
                    if not rows:
                        return
                    after = rows[-1][0]
                    for index, (_endpoint, canonical) in enumerate(rows):
                        if max_items is not None and index % LOCAL_ITEM_WINDOW == 0:
                            prefetch_members(rows, index, replay=True)
                        add(canonical, source=key, seen=replay)

            def attempt_checkpoint():
                """The per-source counters a page read starts from."""
                # Only a streamed list adds addresses while it is being read;
                # a document is parsed after its read succeeded.
                return (dict(budget), count, invalid, blocked, recognized, candidate_count,
                        endpoint_count, seen['duplicate'], seen['values'].copy() if streamed else None)

            def restore_attempt(checkpoint):
                nonlocal count, invalid, blocked, recognized, candidate_count, endpoint_count, parse_state
                (saved_budget, count, invalid, blocked, recognized, candidate_count,
                 endpoint_count, seen['duplicate'], values) = checkpoint
                budget.clear()
                budget.update(saved_budget)
                if values is not None:
                    seen['values'] = values.copy()
                if parse_state == 'empty':
                    parse_state = 'pending'

            def publish_staged():
                """Publish only a fully read streamed attempt's candidates."""
                if not streamed:
                    return
                staged = seen['values']
                # Only a tight item budget needs an indexable lookahead.
                capped = max_items is not None and len(pending) + len(staged) > max_items - collection_budget['items']
                rows = list(staged) if capped else staged
                index = 0
                try:
                    # Restart lookahead at each commit, even when a write
                    # batch does not contain a whole number of windows.
                    for index, proxy in enumerate(rows):
                        if capped and pending_writes % LOCAL_ITEM_WINDOW == 0:
                            prefetch_members(rows, index)
                        queue_candidate(proxy, staged[proxy], key, seen)
                except SourceFetchError:
                    # An item budget may stop publication halfway through.
                    # The accepted counter must describe the stored prefix.
                    while len(staged) > index:
                        staged.popitem()
                    raise

            def consume_candidate():
                nonlocal candidate_count
                if candidate_count >= max_source_candidates:
                    raise SourceFetchError('SOURCE_CANDIDATE_LIMIT')
                candidate_count += 1

            line_config = ((plan.profile or {}).get('config') or {}) if kind == 'line' else {}
            # The catalog's `line` adapter carries the flat format it replaced
            # in `legacy_kind`; that is how a line of the list is read.
            line_kind = line_config.get('legacy_kind') if kind == 'line' else kind

            def consume_line(raw):
                nonlocal count, invalid, blocked, recognized
                if line_kind == 'text':
                    # Web pages may use any encoding and are mostly markup: keep only addresses.
                    for address in loose_addresses(raw.decode('utf-8', errors='replace')):
                        consume_candidate()
                        count += 1
                        recognized += 1
                        outcome = add(address, source=key, seen=seen)
                        invalid += outcome == 'invalid'
                        blocked += outcome == 'blocked'
                    return
                try:
                    line = raw.decode('utf-8')
                except UnicodeDecodeError as exc:
                    raise SourceFetchError('SOURCE_INVALID_UTF8') from exc
                if not line.strip() or line.lstrip().startswith('#'):
                    return
                if '#' in line:
                    # "1.2.3.4:8080 # HTTP [ID]": a trailing comment is a note.
                    line = INLINE_COMMENT.split(line, 1)[0].rstrip()
                consume_candidate()
                count += 1
                recognized += 1
                if line_kind == 'http-fields':
                    match = HTTP_FIELDS_LINE.fullmatch(line.strip())
                    outcome = add(match[1], source=key, seen=seen) if match else 'invalid'
                elif kind == 'auto':
                    outcome = add_detected(line, source=key, seen=seen)
                elif kind in SCHEMES:
                    outcome = add(line, kind, source=key, seen=seen)
                elif kind == 'line':
                    # The catalog's `line` adapter means a plain list of
                    # addresses, and its own record says how to read one: the
                    # protocol the list publishes, whether the address is only
                    # the first token of a line that also carries a note, and
                    # whether the list is unlabelled.  Reading the record
                    # instead of assuming HTTP is what makes a SOCKS5 list
                    # arrive as SOCKS5 rather than as 5000 unusable HTTP rows.
                    config = line_config
                    if config.get('line_address') == 'first-token':
                        # "address<tab>free-form note" is the one shape a line
                        # list uses; only the leading token is the address.
                        line = line.split(None, 1)[0]
                    if config.get('legacy_kind') == 'auto' or config.get('default_protocol') == 'auto':
                        outcome = add_detected(line, source=key, seen=seen)
                    else:
                        outcome = add(line, config.get('default_protocol') or 'http',
                                      source=key, seen=seen)
                else:
                    outcome = add(line, kind, source=key, seen=seen)
                invalid += outcome == 'invalid'
                blocked += outcome == 'blocked'

            def consume_record(record):
                nonlocal count, invalid, blocked, recognized, endpoint_count
                protocols = []
                if isinstance(record, dict) and isinstance(record.get('protocols', []), list):
                    protocols = [protocol for protocol in record['protocols']
                                 if protocol in ('http', 'https', 'socks4', 'socks5')]
                if endpoint_count + len(protocols) > max_source_candidates:
                    raise SourceFetchError('SOURCE_CANDIDATE_LIMIT')
                consume_candidate()
                count += 1
                recognized += 1
                accepted = False
                blocked_here = False
                if isinstance(record, dict):
                    host = str(record.get('ip', ''))
                    if ':' in host and not host.startswith('['):
                        host = '['+host+']'
                    for protocol in protocols:
                        # GeoNode https denotes CONNECT capability.
                        endpoint_count += 1
                        outcome = add(f"{host}:{record.get('port')}", 'http' if protocol == 'https' else protocol,
                                      record.get('country'), key, seen=seen)
                        accepted = accepted or outcome == 'accepted'
                        blocked_here = blocked_here or outcome == 'blocked'
                if not accepted:
                    blocked += blocked_here
                    invalid += not blocked_here

            def consume_adapter_records(result):
                """Feed ``source_adapters`` records into the one membership writer.

                The adapter decides what an address is (and what the publisher
                *claims* about it); normalization, the denylist and the
                collection stay here, so an adapter can never write straight
                into the database or add a private address.
                """
                nonlocal count, invalid, blocked, recognized
                for record in result.get('records') or ():
                    if isinstance(record, str):
                        candidates, country = [record], None
                        declared = {}
                    elif isinstance(record, dict):
                        # `source_adapters` returns a normalized record: `values`
                        # are the addresses it read and `value` is the same
                        # address without its protocol.  Only `values` are
                        # stored.  Adding `value` as well would invent an HTTP
                        # proxy in front of every SOCKS record, so a SOCKS-only
                        # list would deliver twice its size and half of it would
                        # not exist.  `declared` is what the *publisher* claimed;
                        # a claim is stored as a claim
                        # (`country_source='source'`), never as a measurement.
                        candidates = [item for item in (record.get('values') or ()) if item]
                        if not candidates and record.get('value'):
                            candidates = [record['value']]
                        declared = record.get('declared') if isinstance(record.get('declared'), dict) else {}
                        country = declared.get('country') or record.get('country')
                    else:
                        continue
                    if not candidates:
                        continue
                    consume_candidate()
                    count += 1
                    recognized += 1
                    outcomes = []
                    for candidate in candidates:
                        scheme = str(candidate).split('://')[0] if '://' in str(candidate) else None
                        protocol = scheme if scheme in SCHEMES else 'http'
                        outcome = add(candidate, protocol, country, key, seen=seen)
                        outcomes.append(outcome)
                        if outcome == 'accepted' and declared:
                            canonical = normalize(candidate if '://' in candidate else protocol + '://' + candidate)
                            seen['metadata'][canonical] = {'origin': 'source_claimed', **declared}
                    outcome = next((o for o in ('accepted', 'blocked') if o in outcomes), 'invalid')
                    invalid += outcome == 'invalid'
                    blocked += outcome == 'blocked'
                    if outcome == 'invalid':
                        reject_reasons['not_a_public_proxy'] = reject_reasons.get('not_a_public_proxy', 0) + 1
                # Records the adapter read and refused on sight -- a URL with
                # credentials, a row without a port -- are rejections too.  A
                # report that counted only what the barrier refused would say a
                # list of unusable rows was empty.
                for name, number in (result.get('rejects') or {}).items():
                    if isinstance(number, int) and number > 0:
                        reject_reasons[name] = reject_reasons.get(name, 0) + number
                        invalid += number

            # A return expression runs before the response's async __aexit__.
            # None is itself a valid result for a streamed list or a 304.
            unread = object()
            page_result = unread

            def received_page(data=None):
                nonlocal page_result
                page_result = data
                return data

            async def request_source(request_url, expected_page=None, headers=None):
                nonlocal attempts
                current_url = request_url
                for redirect_count in range(max_source_redirects + 1):
                    # A response close can consume cancellation. Check again
                    # before charging the next page, redirect or retry.
                    if cli_readers_stopped() or collection_deadline_expired():
                        raise asyncio.CancelledError
                    for limit_name, used_name, code in (
                            ('max_items', 'items', 'SOURCE_ITEM_BUDGET'),
                            ('max_bytes', 'bytes', 'SOURCE_BYTE_BUDGET'),
                            ('max_requests', 'requests', 'SOURCE_REQUEST_BUDGET')):
                        limit = collection_budget[limit_name]
                        if limit is not None and collection_budget[used_name] >= limit:
                            _collection_budget_error(collection_budget, code)
                    if 'SOURCE_BYTE_BUDGET' in collection_budget['exhausted']:
                        _collection_budget_error(collection_budget, 'SOURCE_BYTE_BUDGET')
                    async def _fetch_robots(robots_url):
                        from .polite import MAX_ROBOTS_BYTES
                        req_limit = collection_budget['max_requests']
                        if req_limit is not None and collection_budget['requests'] >= req_limit:
                            _collection_budget_error(collection_budget, 'SOURCE_REQUEST_BUDGET')
                        collection_budget['requests'] += 1
                        async with _source_stream(client, robots_url, allow_private_sources) as robots_resp:
                            body = b''
                            if 200 <= robots_resp.status_code < 300:
                                try:
                                    body = await _read_bounded_body(
                                        robots_resp, {'used': 0}, MAX_ROBOTS_BYTES, collection_budget=collection_budget)
                                except SourceFetchError as exc:
                                    if exc.code in COLLECT_BUDGET_ERRORS:
                                        raise
                                    raise SourceFetchError('SOURCE_ROBOTS_UNAVAILABLE') from None
                            return robots_resp.status_code, robots_resp.headers, body

                    async with contextlib.AsyncExitStack() as fetch_stack:
                        if polite is not None:
                            await fetch_stack.enter_async_context(
                                polite.request(current_url, fetch_robots=_fetch_robots)
                            )
                            byte_limit = collection_budget['max_bytes']
                            if ('SOURCE_BYTE_BUDGET' in collection_budget['exhausted']
                                    or byte_limit is not None and collection_budget['bytes'] >= byte_limit):
                                _collection_budget_error(collection_budget, 'SOURCE_BYTE_BUDGET')
                        req_limit = collection_budget['max_requests']
                        if req_limit is not None and collection_budget['requests'] >= req_limit:
                            _collection_budget_error(collection_budget, 'SOURCE_REQUEST_BUDGET')
                        collection_budget['requests'] += 1
                        attempts += 1
                        request_headers = dict(headers or {})
                        if bot_signer is not None:
                            from . import polite_hints
                            request_headers.update(polite_hints.maybe_sign_headers(bot_signer, 'GET', current_url))
                        response = await fetch_stack.enter_async_context(
                            _source_stream(client, current_url, allow_private_sources, headers=request_headers)
                        )
                        status = response.status_code
                        if polite is not None:
                            polite.observe_response(current_url, status, response.headers)
                        # The validators the *response* carries are what make the
                        # next conditional request possible; a digest of the body
                        # is a different thing and would never match.
                        nonlocal response_etag, response_modified, status_code, retry_after
                        status_code = status
                        if status == 206:
                            budget['partial_content'] = True
                        response_etag = response.headers.get('etag')
                        response_modified = response.headers.get('last-modified')
                        if status == 304:
                            if changed_plan:
                                raise SourceFetchError('SOURCE_HTTP_ERROR')
                            # A 304 is a validation of the transport, not an
                            # answer: nothing is parsed and, further down, no
                            # new generation is written.
                            nonlocal not_modified, final_url
                            not_modified = True
                            final_url = current_url
                            return received_page()
                        if status in SOURCE_REDIRECT_STATUSES:
                            location = response.headers.get('location')
                            location = location.strip() if isinstance(location, str) else location
                            if not location:
                                raise SourceFetchError('SOURCE_REDIRECT_INVALID')
                            if redirect_count >= max_source_redirects:
                                raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')
                            try:
                                next_url = urljoin(current_url, location)
                                current_parsed, _, _ = _parse_source_url(current_url)
                                next_parsed, _, _ = _parse_source_url(next_url)
                            except (TypeError, ValueError) as exc:
                                raise SourceFetchError('SOURCE_URL_INVALID') from exc
                            if current_parsed.scheme == 'https' and next_parsed.scheme != 'https':
                                raise SourceFetchError('SOURCE_REDIRECT_DOWNGRADE')
                            current_url = next_url
                            continue
                        if 300 <= status < 400:
                            raise SourceFetchError('SOURCE_REDIRECT_INVALID')
                        if status == 429 or status in http_outcomes.TRANSIENT_TARGET_STATUSES:
                            from . import desk as sourcedesk
                            retry_after = sourcedesk.retry_after_from_response(response.headers, now=clock())
                            if status == 429:
                                raise SourceFetchError('SOURCE_RATE_LIMITED')
                            if retry_after is not None and retry_after > clock():
                                raise SourceFetchError('SOURCE_HTTP_ERROR')
                        response.raise_for_status()
                        if kind in CATALOG_ADAPTER_KINDS:
                            # The catalog formats are documents, not streams: the
                            # adapter needs the whole page, and its own byte
                            # budget is applied by `_read_bounded_body`.
                            nonlocal parse_state
                            body = await _read_bounded_body(response, budget, max_source_bytes,
                                                            keep_prefix=bounded_prefix, collection_budget=collection_budget)
                            if not body.strip():
                                # A 200 with no bytes is its own outcome, not a
                                # broken format (area-sources §2.2).
                                parse_state = 'empty'
                                return received_page()
                            return received_page(body)
                        if kind == 'geonode':
                            body = await _read_bounded_body(response, budget, max_source_bytes,
                                                            keep_prefix=bounded_prefix, collection_budget=collection_budget)
                            try:
                                data = json.loads(body.decode('utf-8'))
                            except UnicodeDecodeError as exc:
                                raise SourceFetchError('SOURCE_INVALID_UTF8') from exc
                            except RecursionError as exc:
                                raise ValueError('Invalid JSON page') from exc
                            if not isinstance(data, dict) or not isinstance(data.get('data'), list):
                                raise ValueError('Invalid JSON page')
                            if int(data.get('page', expected_page)) != expected_page:
                                raise ValueError('Wrong page returned')
                            return received_page(data)
                        if kind == 'text':
                            # Whole page at once: HTML tables often split host and port across lines.
                            consume_line(await _read_bounded_body(response, budget, max_source_bytes,
                                                                 keep_prefix=bounded_prefix,
                                                                 collection_budget=collection_budget))
                            return received_page()
                        await _read_bounded_lines(response, budget, max_source_bytes, line_limit, consume_line,
                                                   keep_prefix=bounded_prefix, collection_budget=collection_budget)
                        return received_page()
                raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')

            async def read_pages():
                nonlocal active_requests, whole_feed, page_result, interrupted
                nonlocal pages, error, fallback_used, final_url, http_state, parse_state
                nonlocal received, status_code, body_digest
                page = 1
                expected_total = None
                signatures = set()
                page_url = url
                while True:
                    data = None
                    succeeded = False
                    # The stored validators describe page one only: sending
                    # them on page two would ask a provider whether *that* URL
                    # changed, which it never said anything about.
                    headers = _source_headers(plan, state) if (page == 1 and not changed_plan) else {}
                    if kind == 'geonode':
                        parsed = urlsplit(page_url)
                        query = dict(parse_qsl(parsed.query))
                        query.update(page=str(page))
                        query.setdefault('limit', '500')
                        page_url = urlunsplit(parsed._replace(query=urlencode(query)))
                    # A mirror of the same list is the same source: it is tried
                    # once, after the primary has failed its retry, and whatever
                    # it delivers is credited to the same id -- two URLs, one
                    # source, and the report says which one answered.
                    candidates = [page_url]
                    if page == 1 and plan.fallbacks:
                        candidates.extend(plan.fallbacks)
                    # One baseline per page, shared by retries and the optional mirror.
                    checkpoint = attempt_checkpoint()
                    for mirror, candidate in enumerate(candidates):
                        if mirror:
                            fallback_used = True
                            final_url = candidate
                        for retry in range(2):
                            if retry or mirror:
                                # A new attempt reads the page from its first
                                # byte: the bytes and candidates the failed one
                                # counted are not this source's, and keeping
                                # them made a large list fail its own size
                                # limit on the retry.
                                restore_attempt(checkpoint)
                            try:
                                page_result = unread
                                try:
                                    # One slot per active attempt, including its redirects.
                                    # Neither backoff nor page pacing holds a slot.
                                    async with gate, asyncio.timeout(timeout):
                                        active_requests += 1
                                        try:
                                            data = await request_source(candidate, page, headers)
                                        finally:
                                            active_requests -= 1
                                except (asyncio.CancelledError, httpx.CloseError) as exc:
                                    # After EOF a close failure cannot change the
                                    # page. Apply the normal parser and budgets,
                                    # then propagate any stop after the commit.
                                    if not _keep_completed_page or page_result is unread:
                                        raise
                                    # The API runner decides at close time, when
                                    # a concurrent check may have reached its goal.
                                    if callable(_keep_completed_page) and not _keep_completed_page():
                                        raise
                                    data = page_result
                                    if isinstance(exc, asyncio.CancelledError):
                                        interrupted = exc
                                if interrupted is None:
                                    await before_writing(len(seen['values']))
                                publish_staged()
                                page_url = candidate
                                succeeded = True
                                error = None
                                break
                            except asyncio.CancelledError:
                                raise
                            except (httpx.HTTPError, TimeoutError, OSError, ValueError, OverflowError) as exc:
                                error = exc.code if isinstance(exc, SourceFetchError) else type(exc).__name__
                                if _without_network(exc):
                                    error = 'DEVICE_NETWORK_DOWN'
                                    break
                                if isinstance(exc, SourceFetchError) and not exc.retryable:
                                    break
                                if cli_readers_stopped():
                                    raise asyncio.CancelledError
                                if retry == 0:
                                    # Injected so a test can exercise a retry
                                    # without spending a wall-clock second.
                                    await (sleep(1) if sleep is not None else asyncio.sleep(1))
                        if succeeded or error in COLLECT_BUDGET_ERRORS or error == 'SOURCE_RATE_LIMITED' or (
                                retry_after is not None and retry_after > clock()):
                            break
                    if not succeeded:
                        if error == 'SOURCE_CANDIDATE_LIMIT' and seen['values']:
                            # A streamed page cut off by the candidate limit
                            # was read, and what it delivered is kept.
                            await before_writing(len(seen['values']))
                            try:
                                publish_staged()
                            except SourceFetchError as exc:
                                error = exc.code
                            pages += 1
                        elif error not in COLLECT_BUDGET_ERRORS:
                            # A failed retry or mirror is not the source's
                            # answer. Earlier completed pages remain intact.
                            restore_attempt(checkpoint)
                        break
                    pages += 1
                    # The last page's status alone cannot certify the whole
                    # feed for a resumed job. Keep partial pages retryable.
                    if status_code == 206 or (not_modified and pages > 1):
                        whole_feed = False
                    if not_modified:
                        # 304: nothing was parsed and nothing changed.  The run
                        # ends here so a "not modified" answer can never be
                        # mistaken for a page that delivered nothing.
                        http_state = 'not_modified'
                        break
                    if kind in CATALOG_ADAPTER_KINDS:
                        if data is None:
                            # A 200 with no bytes: its own outcome, already
                            # recorded as `empty` by `request_source`.
                            break
                        received = budget.get('used', 0)
                        status_code = 200
                        body_digest = hashlib.sha256(data).hexdigest()
                        limits = {'max_bytes': max_source_bytes,
                                  'max_records': max_source_candidates}
                        if budget.get('truncated'):
                            # The check stopped at its own bound.  The prefix of
                            # a JSON document is not a valid document, so
                            # whatever the parser makes of it, the report is
                            # the check's truncation and never a verdict on the
                            # source's format.
                            try:
                                consume_adapter_records(source_adapters.parse_page(
                                    data, plan.profile or {'kind': kind},
                                    page_context={'page': page}, limits=limits))
                            except SourceFetchError as exc:
                                error = exc.code
                                parse_state = 'partial'
                                break
                            except source_adapters.AdapterError:
                                pass
                            error = 'SOURCE_TRUNCATED'
                            parse_state = 'partial'
                            break
                        try:
                            result = source_adapters.parse_page(
                                data, plan.profile or {'kind': kind},
                                page_context={'page': page, 'keep_document': True}, limits=limits)
                        except source_adapters.AdapterError as exc:
                            error = exc.args[0] if exc.args else 'SOURCE_ADAPTER_ERROR'
                            # A document that is refused for exceeding its
                            # budget is not a broken document, and saying so
                            # is the difference between "raise the limit" and
                            # "the source is malformed".
                            parse_state = ('budget_exceeded'
                                           if error in ('SOURCE_RECORD_LIMIT', 'SOURCE_TOO_LARGE')
                                           else 'invalid')
                            break
                        except Exception:  # noqa: BLE001 - one bad source must not cancel the others
                            # An adapter that raises something it never declared
                            # is a broken adapter, not a broken source.  Letting
                            # it out would tear down the whole run and lose
                            # every other source's answer with it.
                            error, parse_state = 'SOURCE_ADAPTER_ERROR', 'invalid'
                            break
                        parse_state = str(result.get('state') or 'complete')
                        if parse_state != 'complete':
                            whole_feed = False
                        if interrupted is None:
                            await before_writing(len(result.get('records') or ()))
                        try:
                            consume_adapter_records(result)
                        except SourceFetchError as exc:
                            error, parse_state = exc.code, 'partial'
                            break
                        if result.get('truncated'):
                            error = result.get('reason') or 'SOURCE_RECORD_LIMIT'
                            break
                        # The adapter's own pagination.  ``page_info`` and
                        # ``next_page_url`` were in the tree from the start and
                        # nothing called them, so a paginated catalog source
                        # was read as its first page and reported as complete:
                        # a source that publishes 162 records over two pages
                        # contributed 100 and looked finished.
                        # The JSON adapters hand back the document they parsed;
                        # only a format that is not JSON itself (a table inside
                        # a JSON envelope) is parsed again, and only when the
                        # body can be JSON at all.
                        document = result.pop('document', None)
                        try:
                            if document is None and data.lstrip()[:1] in (b'{', b'['):
                                document = json.loads(data.decode('utf-8'))
                            info = (source_adapters.page_info(document, plan.profile or {'kind': kind})
                                    if document is not None else {})
                        except (source_adapters.AdapterError, UnicodeDecodeError, ValueError, RecursionError):
                            info = {}
                        if max_pages is not None and pages >= max_pages:
                            if info.get('has_more') or info.get('next'):
                                whole_feed = False
                            if info.get('total') is not None and count < int(info['total']):
                                error = 'SOURCE_PAGE_LIMIT'
                            break
                        if info.get('total') is not None and count >= int(info['total']):
                            break
                        if info.get('has_more') is False or not info.get('records'):
                            if info.get('total') is not None and count < int(info['total']):
                                error = 'SOURCE_PAGINATION_EMPTY'
                            break
                        try:
                            following = source_adapters.next_page_url(
                                page_url, info, plan.profile or {'kind': kind}, page + 1)
                        except source_adapters.AdapterError as exc:
                            error = exc.args[0] if exc.args else 'SOURCE_PAGINATION_NEXT_INVALID'
                            break
                        if not following:
                            break
                        page_url = following
                        page += 1
                        commit()
                        if interrupted is not None:
                            raise interrupted
                        if goal_reached:
                            error = 'SOURCE_ITEM_BUDGET'
                            break
                        await asyncio.sleep(.1)
                        continue
                    if kind != 'geonode':
                        break
                    if max_pages is not None and pages >= max_pages:
                        # The caller's own page budget, reported as a budget
                        # rather than as a provider that stopped answering.
                        error = 'SOURCE_PAGE_LIMIT'
                        break
                    batch = data['data']
                    try:
                        if expected_total is None:
                            expected_total = max(0, int(data['total']))
                        signature = hashlib.sha256(json.dumps(batch, sort_keys=True).encode()).hexdigest()
                        if batch and signature in signatures:
                            error = 'REPEATED_PAGE'
                            break
                        signatures.add(signature)
                        for record in batch:
                            consume_record(record)
                        if count >= expected_total:
                            break
                        if not batch:
                            error = 'INCOMPLETE_PAGINATION'
                            break
                    except SourceFetchError as exc:
                        error = exc.code
                        break
                    except (KeyError, ValueError, TypeError, OverflowError, RecursionError):
                        error = 'INVALID_PAGINATION'
                        break
                    page += 1
                    commit()
                    if interrupted is not None:
                        raise interrupted
                    if goal_reached:
                        error = 'SOURCE_ITEM_BUDGET'
                        break
                    await asyncio.sleep(.1)

            interrupted = None
            try:
                await read_pages()
            except asyncio.CancelledError as exc:
                if status_code == 429 or (status_code in http_outcomes.TRANSIENT_TARGET_STATUSES
                                          and retry_after is not None and retry_after > clock()):
                    # The rejection was already received. Closing the response
                    # can still be cancelled before the ordinary error handler
                    # records its cooldown. Persist it before propagating stop.
                    error = 'SOURCE_RATE_LIMITED' if status_code == 429 else 'SOURCE_HTTP_ERROR'
                    interrupted = exc
                elif not goal_reached or not pages:
                    raise
                else:
                    # Another source filled the collection between pages.
                    error = 'SOURCE_ITEM_BUDGET'
            total_rows += count
            if (bounded_prefix and budget.get('truncated')) or (
                    budget.get('partial_content') and error is None and not not_modified):
                # Keep recognised lines, but never let a byte range replace
                # a complete generation or supply validators for a later 304.
                error, parse_state = 'SOURCE_TRUNCATED', 'partial'
            elif not not_modified and error is None and parse_state == 'pending':
                parse_state = 'complete'
            elif error in SOURCE_LIMIT_ERRORS and parse_state == 'pending':
                parse_state = 'partial' if seen['values'] else 'budget_exceeded'
            # The three fetch states the source views know
            # (``source_management.FETCH_STATES``) are named here, not invented
            # per report: a 200 with no addresses and a 200 that failed to parse
            # are different statements about a source.
            if not_modified:
                http_state = 'not_modified'
            elif error is None:
                http_state = 'empty_body' if parse_state == 'empty' else 'http_2xx_nonempty'
            elif parse_state == 'budget_exceeded' or status_code == 429 or error in (
                    'SOURCE_TRUNCATED', 'SOURCE_PAGE_LIMIT', 'SOURCE_RECORD_LIMIT') or (
                    error in SOURCE_LIMIT_ERRORS and 200 <= (status_code or 0) < 300):
                # The transport worked; the budget did not fit.  Reporting it as
                # `http_error` would send the user to look at a provider that
                # answered perfectly.
                http_state = 'http_429' if status_code == 429 else 'http_2xx_nonempty'
            else:
                http_state = 'http_error' if status_code else 'error'
            served = stored_generation(db, key, clock) if not_modified else None
            if served is not None:
                # "Not modified" means the list is still the last good one, so
                # the target collection gets that list, exactly as a 200 with
                # the same body would have given it: a second collection, or
                # one a member was removed from, is otherwise left without it
                # until the provider happens to change the file.
                try:
                    reapply_generation(served['generation_id'])
                except SourceFetchError as exc:
                    if exc.code not in COLLECT_BUDGET_ERRORS:
                        raise
                    error = exc.code
            # Buffered rows first: the report's "new" counter is decided there.
            flush()
            stopped_for_goal = refill and error == 'SOURCE_ITEM_BUDGET'
            delivered = not not_modified and error is None and bool(seen['values'])
            if stopped_for_goal:
                error = None
                if not not_modified:
                    parse_state, http_state = 'partial', 'http_2xx_nonempty'
            if served is not None:
                # 304 is an answer, not the absence of one.  The source still
                # offers everything its last good generation holds, so the run
                # reports that set, with its age and an explicit marker, instead
                # of counting zero rows and leaving the operator to wonder why a
                # source that was fine yesterday delivered nothing today.  The
                # counters this run measured stay at zero on purpose: nothing
                # was read, and only what was read may be counted.
                count = served['rows']
                total_rows += served['rows']
                parse_state = 'not_modified'
            report = dict(source=index, source_id=key, rows=count, invalid=invalid, blocked=blocked,
                          pages=pages, attempts=attempts, complete=error is None and not stopped_for_goal, error=error,
                          format=kind, http_state=http_state, parse_state=parse_state,
                          cache_state='none', new=seen['new'], duplicate=seen['duplicate'],
                          accepted=len(seen['values']), recognized=recognized,
                          rejected=invalid, reject_reasons=reject_reasons,
                          bytes=budget.get('used', 0),
                          partial=stopped_for_goal or error in COLLECT_BUDGET_ERRORS or error in (
                              'SOURCE_TRUNCATED', 'SOURCE_PAGE_LIMIT', 'SOURCE_RECORD_LIMIT')
                          # The addresses before the candidate limit were stored.
                          or (error == 'SOURCE_CANDIDATE_LIMIT' and bool(seen['values'])),
                          truncated=bool(budget.get('truncated')),
                          fallback_used=fallback_used,
                          retry_after=retry_after,
                          endpoint_url=final_url or url)
            if stopped_for_goal:
                report['stop_reason'] = 'want_reached'
            if served is not None:
                report['served_from_cache'] = True
                report['cache_age_seconds'] = served['age_seconds']
                report['cache_generation'] = served['generation_id']
            if record_provenance:
                # A fetch that failed while a previous answer is still on disk
                # serves that answer rather than reporting an empty source.
                # "Stale" is the whole point: the data is real, its age is
                # stated, and the failure is not hidden behind it.
                served_after_failure = served is not None or (
                    not delivered and stored_generation(db, key, clock) is not None)
                observation = _write_source_provenance(
                    db, run_id, plan, url, started_at=started_at, clock=clock,
                    http_state=http_state, parse_state=parse_state, outcome=(
                        'not_modified' if not_modified else
                        'empty' if parse_state == 'empty' else
                        'partial' if report.get('partial') else
                        'delivered' if delivered else 'failed'),
                    status=status_code or None, attempts=attempts, pages=pages,
                    nbytes=budget.get('used', 0), received=received, recognized=recognized,
                    accepted=len(seen['values']), rejected=invalid, duplicate=seen['duplicate'],
                    blocked=blocked, new_endpoints=seen['new'],
                    partial=report.get('partial', False), error=error,
                    body_sha256=body_digest, delivered=delivered, values=seen['values'],
                    metadata=seen['metadata'],
                    retry_after=retry_after,
                    etag=response_etag, last_modified=response_modified,
                    previous=state, final_url=final_url, not_modified=not_modified,
                    stale=served_after_failure, feed_digest=feed_digest)
                report.update(observation)
            # Last, because the observation above is what names the outcome the
            # source views filter on and it must agree with the error.
            report['outcome'] = source_outcome(report)
            reports.append(report)
            if (_completed_feeds is not None and whole_feed and report['complete'] and not report['truncated']
                    and ((delivered and parse_state == 'complete') or served is not None)):
                _completed_feeds.add(digests[index - 1])
            commit()
            if interrupted is not None:
                raise interrupted
            if record_provenance:
                # Right after the new generation is committed, the ones past the
                # bound go: every run used to add a full copy of every list.
                # Housekeeping never fails a collection; the next run retries.
                with contextlib.suppress(sqlite3.Error, schema.DbError):
                    schema.prune_source_history(db, source_ids=[key])
            publish()
            if not quiet:
                reason, hint = cli_messages.source_failure(error) if error else (None, None)
                print(tr(f'Источник {index}: строк {count}, заблокировано {blocked}, страниц {pages}, ошибка {reason or "нет"}',
                         f'Source {index}: rows {count}, blocked {blocked}, pages {pages}, error {reason or "none"}'), flush=True)
                if hint:
                    print(tr(f'Источник {index}. ', f'Source {index}. ') + hint, file=sys.stderr)
        try:
            async with asyncio.TaskGroup() as group:
                for index, (kind, url, plan) in enumerate(specs, 1):
                    # The CLI can stop checking while a later local file is
                    # still being read, before there were any tasks to cancel.
                    if goal_reached or cli_readers_stopped() or collection_deadline_expired():
                        break
                    if _completed_feeds is not None and digests[index - 1] in _completed_feeds:
                        reports.append(dict(source=index, rows=0, attempts=0, bytes=0, complete=True, resumed=True))
                        continue
                    tasks.append(group.create_task(fetch(index, kind, url, plan)))
                if on_checkpoint is not None:
                    # Long first reads and retry delays may have no writes
                    # to commit yet. Sample the shared budget at most once
                    # per interval without waiting for any particular feed.
                    interval = SCAN_IDLE_COMMIT_S
                    while tasks:
                        _, tasks = await asyncio.wait(tasks, timeout=interval)
                        if tasks and not db.in_transaction:
                            save_cost()
                        interval = SCAN_CHECKPOINT_S
        except BaseException:
            # A stopped run keeps the addresses it already read, as it did
            # when every batch was committed on its own.
            with contextlib.suppress(sqlite3.Error):
                commit()
            raise
    commit()
    publish()
    return dict(raw_rows=total_rows, unique=db.execute('SELECT count(*) FROM candidates').fetchone()[0],
                blocked=sum(r.get('blocked', 0) for r in reports), denylist_error=denylist.error,
                sources_total=len(specs), sources=reports, budget=collection_budget,
                budget_exhausted=bool(collection_budget['exhausted']))


#: How a fetch error becomes the one-word outcome a source view can filter on.
SOURCE_OUTCOMES = {
    **{code: 'limit_exceeded' for code in COLLECT_BUDGET_ERRORS},
    'SOURCE_TOO_LARGE': 'limit_exceeded', 'SOURCE_LINE_TOO_LARGE': 'limit_exceeded',
    'SOURCE_RECORD_LIMIT': 'limit_exceeded', 'SOURCE_CANDIDATE_LIMIT': 'limit_exceeded',
    'SOURCE_TRUNCATED': 'partial', 'SOURCE_PAGE_LIMIT': 'partial',
    'SOURCE_QUARANTINED': 'unavailable', 'SOURCE_RATE_LIMITED': 'rate_limited',
    'SOURCE_ROBOTS_DISALLOWED': 'robots_disallowed', 'SOURCE_ROBOTS_UNAVAILABLE': 'unavailable',
    'SOURCE_TIMEOUT': 'timeout', 'SOURCE_DEADLINE': 'partial',
    'SOURCE_HTML_PLACEHOLDER': 'html_placeholder', 'SOURCE_INVALID_JSON': 'invalid_json',
}


def source_outcome(entry):
    """The outcome word for one report row, in one place.

    The catalog screen, the CLI and ``source_management.preview_view`` all have
    to say the same thing about the same fetch, so the mapping lives beside the
    collector that produces the errors and not in each reader.
    """
    if not isinstance(entry, dict):
        return 'unavailable'
    if entry.get('served_from_cache'):
        return 'not_modified'
    if entry.get('stop_reason') == 'want_reached':
        return 'partial'
    error = entry.get('error')
    if not error:
        return 'empty' if entry.get('parse_state') == 'empty' else 'available'
    return SOURCE_OUTCOMES.get(error, 'unavailable')


def run_preview(db, values, **kwargs):
    """Check a list of sources (strings, plans or catalog records) and report.

    The synchronous entry point the GUI uses: :func:`preview_collect` wrapped so
    a request handler does not have to own an event loop.  ``db`` is only used
    for its schema -- the check itself runs against a private temporary
    database, so nothing it finds can reach the user's collection.
    """
    from ..checks.engine import asyncio, preview_collect

    return asyncio.run(preview_collect(db, values, **kwargs))


async def preview_collect(db, urls, timeout=60, denylist=None, allow_private_sources=False,
                          *, sample_limit=50, max_source_bytes=PREVIEW_MAX_BYTES,
                          max_source_candidates=PREVIEW_MAX_CANDIDATES, **kwargs):
    """Check sources without writing anything a real collection would keep.

    The same fetch, the same adapters and the same limits run against a private
    temporary database, so a check can answer for every list the collector can
    read and cannot leave candidates, provenance, observations or last-good
    behind.  Past the byte budget the check keeps the prefix it managed to read
    and says so; a real collection still refuses the whole body.
    """
    from ..checks.engine import collect

    kwargs.setdefault('quiet', True)
    return await collect(db, urls, [], timeout, None, denylist, allow_private_sources,
                         preview=True, bounded_prefix=True, sample_limit=sample_limit,
                         max_source_bytes=max_source_bytes,
                         max_source_candidates=max_source_candidates, **kwargs)
