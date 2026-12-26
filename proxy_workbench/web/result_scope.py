"""Result filters, local network data and pinned selection plans."""
from __future__ import annotations

import math
import os
import time
import weakref
from contextlib import closing, nullcontext

from proxy_workbench.base import http_outcomes
from proxy_workbench.network import facts as network_facts
from .documents import digest_of
from .publication import SNAPSHOT_BROKEN
from .result_pages import PAGE_SIZE_MAX, RESULT_VIEWS, FRESHNESS_FRESH
from .views import ViewManagementError, _MISSING


# The result table loads one page at a time.  50 keeps the existing density of
# the user's table; the ceiling exists so a request cannot ask for everything.
PAGE_SIZE = 50


RESULT_ORDERS = {
    # Re-sorted in Python by the recommended score; SQL only gives a stable start.
    'recommended': "json_extract(payload,'$.score') DESC, proxy",
    'quality': "json_extract(payload,'$.score') DESC, json_extract(payload,'$.latency_ms'), proxy",
    'speed': "json_extract(payload,'$.latency_ms'), json_extract(payload,'$.reliability') DESC, proxy",
    'stability': "json_extract(payload,'$.jitter_ms'), json_extract(payload,'$.latency_ms'), proxy",
    'uptime': "1.0*json_extract(payload,'$.history.passes')/json_extract(payload,'$.history.checks') DESC, "
              "json_extract(payload,'$.history.checks') DESC, json_extract(payload,'$.score') DESC, proxy",
    'bandwidth': "json_extract(payload,'$.speed.mbps') IS NULL, json_extract(payload,'$.speed.mbps') DESC, "
                 "json_extract(payload,'$.score') DESC, proxy",
}


def normalize_hosting_filter(value):
    """Map the two UI labels to the backend's canonical keep/hide values."""
    if value in ('', 'any', 'keep'):
        return ''
    if value in ('hide', 'exclude'):
        return 'hide'
    raise ValueError('Неверный фильтр провайдера для экспорта.')


class ResultScopeMixin:
    # -- result scope -----------------------------------------------------
    #
    # The table, the row details, the matrix and every bulk action resolve the
    # same plan first.  A plan is derived from one pinned generation and one
    # profile, it carries a digest, and nothing downstream re-reads the pointer
    # (defect 5: no writer lock; F19: selection cannot silently move to another
    # scope).

    @staticmethod
    def query_of(raw):
        """Accept both a query string and the JSON form the page posts."""
        if not isinstance(raw, dict):
            raise ValueError('Некорректные условия выборки.')
        out = {}
        for key, value in raw.items():
            if key == 'stable_only' and not isinstance(value, str):
                raise ValueError('Некорректный фильтр стабильности.')
            if key == 'network_type' and not isinstance(value, str):
                raise ValueError('Некорректный тип сети.')
            if isinstance(value, (list, tuple)):
                out[key] = [str(item) for item in value]
            elif value is None:
                out[key] = ['']
            else:
                out[key] = [str(value)]
        return out

    def parse_results_query(self, query):
        from proxy_workbench.proxies.checks import anonymity, engine as core
        from proxy_workbench.proxies.checks.geography import geoip
        """Validate one set of table controls.  Unknown values are never ignored."""
        from .app import COUNTRY_BASES, COUNTRY_UNKNOWNS
        sort = query.get('sort', ['quality'])[0]
        order = RESULT_ORDERS.get(sort)
        view = query.get('view', [FRESHNESS_FRESH])[0]
        stable = query.get('stable_only', [''])
        if not isinstance(stable, (tuple, list)) or len(stable) != 1 or stable[0] not in ('', '1'):
            raise ValueError('Некорректный фильтр стабильности.')
        kinds = query.get('network_type', [''])
        if not isinstance(kinds, (tuple, list)) or len(kinds) != 1 or kinds[0] not in ('', *network_facts.TYPES):
            raise ValueError('Некорректный тип сети.')
        personal = {}
        for key, maximum in (('mark', 10), ('tag', 40), ('note_q', 200)):
            values = query.get(key, [''])
            if (not isinstance(values, (list, tuple)) or len(values) != 1
                    or not isinstance(values[0], str) or len(values[0]) > maximum):
                raise ValueError('Некорректный фильтр пометок.')
            personal[key] = values[0].strip()
        if personal['mark'] not in ('', 'favorite', 'tagged', 'noted', 'unmarked'):
            raise ValueError('Неизвестный фильтр пометок.')
        try:
            threshold = float(query.get('min_success', [2/3])[0])
            offset = max(0, int(query.get('offset', ['0'])[0]))
            limit = int(query.get('limit', [PAGE_SIZE])[0])
            min_anonymity = anonymity.validate_min_level(query.get('min_anonymity', ['any'])[0])
            protocol = query.get('protocol', ['all'])[0]
            quick_values = query.get('quick', [''])
            if not isinstance(quick_values, (list, tuple)) or len(quick_values) != 1:
                raise ValueError
            quick = quick_values[0]
            max_latency = float(query.get('max_latency', ['0'])[0])
            search = query.get('q', [''])[0].strip().lower()[:100]
            countries = frozenset(geoip.parse_countries(query.get('country', [''])[0][:1000]))
            # F08 parity: the same three knobs the CLI and the API already
            # accept.  Their defaults are what this page has always done --
            # the endpoint's own country, an unknown one excluded -- so a link
            # without them selects the same rows it always did.
            country_basis = (query.get('country_basis', ['endpoint'])[0] or 'endpoint').strip()
            country_unknown = (query.get('country_unknown', ['exclude'])[0] or 'exclude').strip()
            hide_hosting = normalize_hosting_filter(query.get('hosting', [''])[0]) == 'hide'
            # F02: the table can be about one collection.  An empty value is
            # every collection the profile measured, which is what the scope
            # was before collections were selectable here.
            collection = query.get('collection', [''])[0].strip()[:128]
        except ValueError:
            raise ValueError('Неверные параметры рейтинга.') from None
        if (not 0 <= threshold <= 1 or order is None or protocol not in core.PROTOCOLS
                or view not in RESULT_VIEWS
                or quick not in http_outcomes.QUICK_FILTERS
                or not math.isfinite(max_latency) or max_latency < 0):
            raise ValueError('Неверные параметры рейтинга.')
        # Named separately so the message says which control was wrong; a
        # filter that silently kept the default would be a filter the user
        # cannot steer.
        if country_basis not in COUNTRY_BASES:
            raise ValueError('country_basis: ' + ', '.join(COUNTRY_BASES) + '.')
        if country_unknown not in COUNTRY_UNKNOWNS:
            raise ValueError('country_unknown: ' + ', '.join(COUNTRY_UNKNOWNS) + '.')
        limit = max(1, min(limit, PAGE_SIZE_MAX))
        return dict(sort=sort, order=order, view=view, min_success=threshold, offset=offset, limit=limit,
                    min_anonymity=min_anonymity, protocol=protocol, quick=quick, max_latency=max_latency,
                    search=search, countries=countries, hide_hosting=hide_hosting, collection=collection,
                    network_type=kinds[0], stable_only=stable[0] == '1',
                    country_basis=country_basis, country_unknown=country_unknown,
                    mark=personal['mark'], tag=personal['tag'].casefold(), note_q=personal['note_q'].casefold())

    def result_plan(self, query, *, now=None, conn=None):
        """One validated description of "which rows the table is about"."""
        parsed = self.parse_results_query(query)
        # A collection that does not exist is refused, not answered with an
        # empty table: an empty table would read as "nothing passed here".
        if parsed['collection']:
            own_connection = conn is None
            if own_connection:
                conn = self.read_connection()
            if conn is not None:
                try:
                    if self.collection_row(conn, parsed['collection']) is None:
                        if not own_connection:
                            raise ViewManagementError('scope_changed')
                        raise ValueError(f"Коллекция не найдена: {parsed['collection']}")
                finally:
                    if own_connection:
                        conn.close()
                        conn = None
        snapshot, status = self._publication(now=now)
        published = bool(status.get('published')) and status.get('state') != 'error'
        profile = status.get('profile') if published else None
        visible = snapshot.visible if published else None
        if not profile:
            # A legacy database stays readable until the first coherent export
            # exists; a broken publication must never reach arbitrary rows.
            if snapshot.state == SNAPSHOT_BROKEN:
                profile = None
            else:
                profile_path = self.data/'last-profile.txt'
                try:
                    profile = profile_path.read_text(encoding='utf-8').strip() or None
                except (OSError, UnicodeError):
                    profile = None
        digest = digest_of('results-v2', profile, snapshot.generation, parsed['view'], parsed['sort'],
                           parsed['min_success'], parsed['min_anonymity'], parsed['protocol'],
                           parsed['quick'], parsed['max_latency'], parsed['search'],
                           sorted(parsed['countries']), parsed['hide_hosting'], published,
                           parsed['collection'], parsed['country_basis'], parsed['country_unknown'])
        if parsed['mark'] or parsed['tag'] or parsed['note_q']:
            entries, _, revision = self._annotation_snapshot()
            parsed.update(annotation_entries=entries, annotation_revision=revision)
            digest = digest_of(digest, parsed['mark'], parsed['tag'], parsed['note_q'], revision)
        if parsed['network_type'] or os.environ.get(network_facts.ENV_NAME):
            parsed.update(self._network_snapshot())
            digest = digest_of(digest, 'network_type', parsed['network_type'], parsed['network_revision'])
        parsed.update(profile=profile, generation=snapshot.generation, snapshot=snapshot, status=status,
                      published=published, visible=visible, digest=digest,
                      failures=(status.get('collection_id') or '') if published else None,
                      measured_collection=(status.get('collection_id') or ''),
                      available=bool((self.data/'proxies.sqlite3').is_file()))
        if parsed['stable_only']:
            self._prepare_stability(parsed, conn, time.time() if now is None else now)
            # Binding the measurement and both time windows prevents an old
            # selection from silently becoming a different set of addresses.
            parsed['digest'] = digest_of(digest, 'stable_only', parsed['stable_revision'])
        return parsed

    def _prepare_stability(self, plan, conn, now):
        from .app import MAX_INDEXED_RESULTS
        from proxy_workbench.proxies.results import result_stability

        status = dict(plan['status'] or {}, visible=plan['visible'])
        plan['stable_status'] = status
        plan['stable_members'] = {}
        plan['stable_revision'] = None
        visible = plan['visible']
        if not plan['published'] or not visible or not plan['profile']:
            return
        index = getattr(self, '_stability_pages', None)
        use_index = (conn is None and index is not None and isinstance(visible, frozenset)
                     and len(visible) <= MAX_INDEXED_RESULTS and index.lock.acquire(blocking=False))
        try:
            if use_index:
                conn = index.begin(self.data / 'proxies.sqlite3')
                if conn is None:
                    return
            with closing(self.read_connection()) if conn is None else nullcontext(conn) as reader:
                if reader is None:
                    return
                cfg = self.profile_config(reader, plan['profile'], required=True)
                access = self.snapshot_access()
                if use_index:
                    # The profile lookup pinned the read transaction. SQLite
                    # data_version is compared only on this very connection.
                    version = reader.execute('PRAGMA data_version').fetchone()[0]
                    if index.saved is not None:
                        saved, members, start, end, rows, revision = index.saved
                        if saved == version and members() is visible and start <= now < end:
                            plan.update(stable_members=rows, stable_revision=revision)
                            return
                rows = result_stability.stable_addresses(reader, cfg, status, access, now)
                revision = digest_of(rows)
                plan.update(stable_members=rows, stable_revision=revision)
                if use_index:
                    until = result_stability.next_boundary(reader, plan['profile'], rows, now)
                    index.saved = version, weakref.ref(visible), now, until, rows, revision
        finally:
            if use_index:
                index.release()

    def _stability_changed(self, plan):
        if not plan.get('stable_only'):
            return False
        # Called at the end of bulk operations. Readers may have passed
        # a boundary or a retained observation may have been corrected.
        now = time.time()
        current, status = self._publication(now=now)
        if current.generation != plan['generation'] or current.visible != plan['visible']:
            return True
        fresh = dict(plan, status=status)
        self._prepare_stability(fresh, None, now)
        return plan['stable_revision'] != fresh['stable_revision']

    def geo(self):
        from proxy_workbench.proxies.checks.geography import geoip
        """The offline country database, reloaded when the file changes."""
        path = geoip.default_path(self.data)
        try:
            stamp = geoip.country_revision(path)
        except (OSError, ValueError):
            self.geo_cache = (None, None)
            return None
        if self.geo_cache[0] != stamp:
            try:
                database = geoip.CountryDB.from_file(path)
                if geoip.country_revision(path) != stamp:
                    raise ValueError('geoip_changed')
                self.geo_cache = (stamp, database)
            except (OSError, EOFError, UnicodeError, ValueError):
                self.geo_cache = (None, None)
        return self.geo_cache[1]

    def asn(self):
        from proxy_workbench.proxies.checks.geography import geoip
        """The offline provider (ASN) database, reloaded when the file changes."""
        path = geoip.asn_path(self.data)
        try:
            info = path.stat()
            stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        except OSError:
            return None
        if self.asn_cache[0] != stamp:
            try:
                self.asn_cache = (stamp, geoip.AsnDB.from_file(path))
            except (OSError, EOFError, UnicodeError, ValueError):
                self.asn_cache = (stamp, None)
        return self.asn_cache[1]

    def geo_status(self):
        from proxy_workbench.proxies.checks.geography import geoip
        database, providers = self.geo(), self.asn()
        return dict(available=database is not None, ranges=database.size if database else 0,
                    providers=providers is not None, provider_ranges=providers.size if providers else 0,
                    attribution=geoip.ATTRIBUTION)

    def provider_resolver(self):
        from proxy_workbench.proxies.checks import engine as core
        return core.provider_resolver(self.asn())

    def _network_snapshot(self):
        """Pin the two local indexes once per query. Raw file identities stay private."""
        from functools import lru_cache
        facts, error = network_facts.configured()
        asn = self.asn() if facts and facts.with_asn else None
        revision = (getattr(facts, 'revision', None), error, self.asn_cache[0] if asn else None)
        lookup = asn.lookup if asn else None

        @lru_cache(maxsize=4096)
        def classify(ip):
            return network_facts.network_type(ip, facts, asn_lookup=lookup)

        def by_endpoint(proxy):
            return classify(network_facts.endpoint_ip(proxy)) if facts else 'unknown'

        return dict(network_facts=network_facts.status(facts, error), network_revision=revision,
                    network_lookup=by_endpoint)

    def _network_changed(self, plan):
        return bool(plan.get('network_type')
                    and plan['network_revision'] != self._network_snapshot()['network_revision'])

    def _result_country_lookup(self, geo=_MISSING):
        """Bounded per-read cache, including misses for repeated exit IPs."""
        from functools import lru_cache
        if geo is _MISSING:
            geo = self.geo()
        return lru_cache(maxsize=4096)(geo.country_of) if geo else None
