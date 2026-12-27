"""Saved result views for the desktop GUI.

App owns the sidecar, session keys and result reader. Comparisons use the
table filters and read both sides within one transaction.
"""
from __future__ import annotations

import hmac
import json
import math
import re
import secrets
import sqlite3
import sys
import time
from contextlib import closing

from proxy_workbench.base import http_outcomes


VIEWS_KIND = 'proxy-workbench-saved-views'
INVALID_VIEWS_FILE = 'Некорректный файл представлений.'
VIEW_FILTERS = frozenset({'sort', 'view', 'min_success', 'min_anonymity', 'protocol', 'quick', 'filter_chip', 'mark', 'tag',
                          'network_type', 'stable_only',
                          'max_latency', 'q', 'country', 'country_basis', 'country_unknown', 'hosting', 'collection'})

# Compact is the default column set of the user's table (defect: F19).
COMPACT_COLUMNS = ('check', 'num', 'proxy', 'score', 'latency', 'success', 'cleanliness', 'country', 'actions')
ALL_COLUMNS = ('check', 'num', 'proxy', 'score', 'latency', 'jitter', 'speed', 'success', 'uptime',
               'cleanliness', 'anonymity', 'country', 'provider', 'network_type', 'age', 'actions')


# The HTTP handler and manage_views must distinguish an omitted payload from JSON null.
class _Missing:
    __slots__ = ()

    def __repr__(self):
        return '<missing>'


_MISSING = _Missing()


class ViewsImportChanged(ValueError):
    def __init__(self):
        super().__init__('Представления изменились. Повторите предпросмотр.')


class ViewManagementError(ValueError):
    """Fixed public messages never include a stored name or search term."""

    def __init__(self, code):
        self.code = code
        super().__init__({
            'name_conflict': 'Представление с таким названием уже существует.',
            'view_changed': 'Представление изменено или удалено. Обновите список.',
            'unsafe_view': 'Проверьте название и фильтры. Учётные данные и поиск по заметкам сохранять нельзя.',
            'snapshot_unavailable': 'Нет доступного снимка результатов для сравнения.',
            'collection_missing': 'Не найдена коллекция из сохранённого представления.',
            'scope_changed': 'Условия выборки изменились. Обновите результаты.',
            'no_transfer': 'В этом режиме доступность сервисов не проверялась.',
        }[code])


def _view_plan(existing, requested, names):
    """Reserve all original names and recognize old copies even after a deletion."""
    by_name = {item['name']: item for item in existing}
    copies = {}
    for name in by_name:
        match = re.fullmatch(r'(.+)( \(([1-9][0-9]*)\))', name)
        if match and match[3] != '1' and name not in names:
            copies.setdefault(len(match[2]), {}).setdefault(match[1], []).append(name)

    entries, additions = [], []
    for item in requested:
        name = item['name']
        final = name if by_name.get(name) == item else None
        # A suffix may have shortened a name to fit the 80-character field.
        for width, stems in copies.items():
            if final:
                break
            previous = stems.get(name[:80 - width].rstrip(), [])
            final = next((other for other in previous if by_name[other] == dict(item, name=other)), None)
            if final:
                previous.remove(final)
        if final:
            entries.append(dict(name=name, final_name=final, action='skip'))
            continue
        final = name
        number = 1
        while final in by_name or (number > 1 and final in names):
            number += 1
            suffix = f' ({number})'
            final = name[:80 - len(suffix)].rstrip() + suffix
        by_name[final] = dict(item, name=final)
        additions.append(by_name[final])
        entries.append(dict(name=name, final_name=final, action='add'))
    return entries, additions


class SavedViewsMixin:
    """Manage saved views under the sidecar lock and compare their results."""

    def saved_views(self):
        document = self.views.read()
        views = [item for item in (document.get('views') or []) if isinstance(item, dict)]
        return [dict(item, id=str(item.get('id') or '')) for item in views if item.get('id')]

    def _views_document(self, *, strict=False):
        # A read error must never turn a merge into a replacement of the whole file.
        def unique_object(pairs):
            obj = dict(pairs)
            if len(obj) != len(pairs):
                raise ValueError(INVALID_VIEWS_FILE)
            return obj

        def finite_number(text):
            number = float(text)
            if not math.isfinite(number):
                raise ValueError(INVALID_VIEWS_FILE)
            return number

        try:
            # The manager cannot safely edit an id if the decoder silently
            # discards one of two identically named fields.
            options = (dict(object_pairs_hook=unique_object, parse_constant=finite_number,
                            parse_float=finite_number) if strict else {})
            document = json.loads(self.views.path.read_text(encoding='utf-8'), **options)
        except FileNotFoundError:
            return {'views': []}
        except (ValueError, RecursionError):
            raise ValueError(INVALID_VIEWS_FILE) from None
        if (not isinstance(document, dict) or not isinstance(document.get('views'), list)
                or any(not isinstance(item, dict) or not item.get('id') for item in document['views'])):
            raise ValueError(INVALID_VIEWS_FILE)
        return document

    def _portable_view(self, item, *, stored=False):
        """Project legacy query-string values onto the same filters the table restores."""
        if not isinstance(item, dict) or (not stored and set(item) != {'name', 'query', 'columns'}):
            raise ValueError(INVALID_VIEWS_FILE)
        name = item.get('name')
        raw = item.get('query', {})
        columns = item.get('columns')
        if stored and (columns is None or isinstance(columns, list)):
            columns = list(dict.fromkeys(key for key in columns or [] if key in ALL_COLUMNS)) or list(COMPACT_COLUMNS)
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not isinstance(raw, dict)
                or not isinstance(columns, list) or not columns or any(key not in ALL_COLUMNS for key in columns)
                or len(set(columns)) != len(columns)):
            raise ValueError(INVALID_VIEWS_FILE)
        query = {}
        for key, value in raw.items():
            if stored:
                if key not in VIEW_FILTERS:
                    continue
                if isinstance(value, list):
                    value = value[0] if value else None
                if value is None:
                    continue
                if type(value) in (int, float, bool) and key not in ('min_success', 'max_latency'):
                    value = str(value)
            if key not in VIEW_FILTERS or not (isinstance(value, str) or
                    (key in ('min_success', 'max_latency') and type(value) in (int, float))):
                raise ValueError(INVALID_VIEWS_FILE)
            query[key] = value
        if (query.get('filter_chip', 'all') not in ('all', 'fast', 'elite', 'socks5', *http_outcomes.QUICK_FILTERS[1:])
                or len(query.get('country', '')) > 1000
                or not re.fullmatch(r'(?:[A-Za-z0-9][A-Za-z0-9._:-]{0,127})?', query.get('collection', ''))):
            raise ValueError(INVALID_VIEWS_FILE)
        try:
            self.parse_results_query(self.query_of(query))
            json.dumps([name, query], ensure_ascii=False, allow_nan=False).encode()
        except (ValueError, OverflowError):
            raise ValueError(INVALID_VIEWS_FILE) from None
        return dict(name=name.strip(), query=query, columns=columns)

    def _check_view_credentials(self, views):
        from .api import keys as apikeys
        from proxy_workbench.base import diagnostics

        for view in views:
            for value in (view['name'], view['query'].get('q', ''), view['query'].get('collection', ''),
                          view['query'].get('tag', '')):
                if (apikeys.redact(value) != value or diagnostics.redact_value('?' + value) != '?' + value
                        or ('@' in value and ':' in value.partition('@')[0])
                        or self.token in value or any(password in value for password in self.gateway_passwords())):
                    raise ValueError('Проверьте названия и фильтры представлений на наличие учётных данных.')

    def _checked_view_id(self, identifier):
        # An unavailable view still exposes its id as the handle for deletion.
        if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', identifier):
            raise ValueError(INVALID_VIEWS_FILE)
        self._check_view_credentials([dict(name=identifier, query={})])
        return identifier

    def _managed_view_data(self, item, *, stored=False):
        """Validate a new view strictly, or safely project a legacy entry."""
        name, raw = item.get('name'), item.get('query', {})
        if not isinstance(name, str) or not name.isprintable() or not isinstance(raw, dict):
            raise ValueError(INVALID_VIEWS_FILE)
        if raw.get('note_q') or (not stored and 'note_q' in raw):
            raise ViewManagementError('unsafe_view')
        view = self._portable_view(item, stored=True) if stored else item
        try:
            self._check_view_credentials([view])
        except ValueError:
            raise ViewManagementError('unsafe_view') from None
        if not stored:
            view = self._portable_view(item)
        query = view['query']
        if (len(query.get('q', '')) > 100 or
                any(isinstance(v, str) and not v.isprintable() for v in query.values())):
            raise ValueError(INVALID_VIEWS_FILE)
        return view

    def _managed_view(self, item):
        # Include every stored field, even those omitted from the safe projection.
        data = json.dumps(item, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        revision = hmac.digest(self._view_key, data, 'sha256').hex()
        try:
            view = self._managed_view_data(item, stored=True)
        except (ValueError, TypeError, OverflowError):
            return dict(id=item['id'], revision=revision, unavailable=True)
        return dict(view, id=item['id'], revision=revision)

    def _view_positions(self, views):
        positions = {self._checked_view_id(item['id']): i for i, item in enumerate(views)}
        if len(positions) != len(views):
            raise ValueError(INVALID_VIEWS_FILE)
        return positions

    def _view_at_revision(self, views, positions, reference):
        identifier = self._checked_view_id(reference['id'])
        supplied = reference['revision']
        if not isinstance(supplied, str) or not supplied.strip():
            raise ValueError(INVALID_VIEWS_FILE)
        index = positions.get(identifier)
        if index is None:
            raise ViewManagementError('view_changed')
        projected = self._managed_view(views[index])
        if not supplied.isascii() or not hmac.compare_digest(supplied, projected['revision']):
            raise ViewManagementError('view_changed')
        return index, projected

    def manage_views(self, payload=_MISSING):
        """Serialize read/check/write, but scope each revision to one entry."""
        with self.views.lock:
            document = self._views_document(strict=True)
            views = document['views']
            positions = self._view_positions(views)
            if payload is _MISSING:
                return dict(views=[self._managed_view(item) for item in views])

            fields = {
                'create': {'op', 'name', 'query', 'columns'},
                'rename': {'op', 'id', 'revision', 'name'},
                'duplicate': {'op', 'id', 'revision', 'name'},
                'update': {'op', 'id', 'revision', 'query', 'columns'},
                'delete': {'op', 'id', 'revision'},
            }
            op = payload.get('op') if isinstance(payload, dict) else None
            if not isinstance(op, str) or payload.keys() != fields.get(op):
                raise ValueError(INVALID_VIEWS_FILE)
            if op != 'create':
                index, projected = self._view_at_revision(views, positions, payload)
                original = views[index]
                if op == 'delete':
                    views.pop(index)
                    self.views.write(document)
                    return dict(removed=projected['id'])
                if projected.get('unavailable'):
                    raise ViewManagementError('unsafe_view')

            source = projected if op in ('duplicate', 'rename') else payload
            name = projected['name'] if op == 'update' else payload['name']
            checked = self._managed_view_data(dict(name=name, query=source['query'], columns=source['columns']))
            if op != 'update':
                folded = checked['name'].casefold()
                for item in views:
                    if op == 'rename' and item is original:
                        continue
                    existing = item.get('name')
                    if isinstance(existing, str) and existing.strip().casefold() == folded:
                        raise ViewManagementError('name_conflict')
            if op in ('create', 'duplicate'):
                identifier = secrets.token_hex(8)
                while identifier in positions:
                    identifier = secrets.token_hex(8)
                saved = dict(checked, id=identifier, created_at=time.time())
                views.append(saved)
            elif op == 'rename':
                saved = views[index] = dict(original, name=checked['name'])
            else:
                saved = views[index] = dict(original, query=checked['query'], columns=checked['columns'])
            result = self._managed_view(saved)
            self.views.write(document)
            return dict(view=result)

    def _comparison_filters(self, payload):
        if (not isinstance(payload, dict) or payload.keys() != {'left', 'right'}
                or any(not isinstance(ref, dict) or ref.keys() != {'id', 'revision'}
                       for ref in payload.values())
                or payload['left']['id'] == payload['right']['id']):
            raise ValueError(INVALID_VIEWS_FILE)
        filters = []
        with self.views.lock:
            views = self._views_document(strict=True)['views']
            positions = self._view_positions(views)
            for side in ('left', 'right'):
                _, view = self._view_at_revision(views, positions, payload[side])
                if view.get('unavailable'):
                    raise ViewManagementError('unsafe_view')
                plan = self.parse_results_query(self.query_of(view['query']))
                # Sorting, columns and paging cannot affect membership or metrics.
                for key in ('sort', 'order', 'offset', 'limit'):
                    plan.pop(key)
                filters.append(plan)
        return filters

    @staticmethod
    def _view_metrics(matches, addresses, side):
        """One bit per side in a shared address index. Keep only latency samples."""
        stats = dict(rows=0, addresses=0, fresh=0, stale=0, failed=0, rejected=0, unknown=0)
        values = []
        for row, _, bucket in matches:
            stats['rows'] += 1
            stats[bucket] += 1
            proxy = row.get('proxy')
            seen = addresses.get(proxy, 0)
            if proxy and not (seen & side):
                stats['addresses'] += 1
                addresses[proxy] = seen | side
            latency = row.get('latency_ms')
            if type(latency) in (float, int) and 0 <= latency <= sys.float_info.max:
                values.append(latency)
        n = len(values)
        median = p95 = None
        if n:
            values.sort()
            lo, hi = values[(n - 1) // 2], values[n // 2]
            # Use the ordinary midpoint without overflowing on two large
            # but individually finite measurements.
            if n % 2:
                median = hi
            else:
                median = (lo + hi) / 2 if hi <= sys.float_info.max / 2 else lo / 2 + hi / 2
            p95 = values[(95 * n - 1) // 100]
        return dict(stats, latency_samples=n, median_ms=median, p95_ms=p95)

    def compare_views(self, payload):
        left, right = self._comparison_filters(payload)
        now = time.time()
        try:
            base = self.result_plan({}, now=now)
            if not base['profile'] or not base['available']:
                raise ViewManagementError('snapshot_unavailable')
            conn = self.read_connection()
            if conn is None:
                raise ViewManagementError('snapshot_unavailable')
            with closing(conn):
                _, matches = self._analysis_reader(conn, base['profile'], now,
                                                   hosting=left['hide_hosting'] or right['hide_hosting'])
                for collection in {left['collection'], right['collection']} - {''}:
                    if self.collection_row(conn, collection) is None:
                        raise ViewManagementError('collection_missing')
                entries = None
                if any(p['mark'] or p['tag'] or p['note_q'] for p in (left, right)):
                    entries = self._annotation_snapshot()[0]
                if (left['network_type'] or right['network_type']) and 'network_lookup' not in base:
                    base.update(self._network_snapshot())
                if left['stable_only'] or right['stable_only']:
                    self._prepare_stability(base, conn, now)
                addresses = {}

                def measure(filters, side):
                    plan = dict(filters, profile=base['profile'], visible=base['visible'], failures=base['failures'],
                                status=base['status'])
                    if filters['network_type']:
                        plan['network_lookup'] = base['network_lookup']
                    if filters['stable_only']:
                        plan.update(stable_members=base['stable_members'], stable_status=base['stable_status'])
                    if filters['mark'] or filters['tag'] or filters['note_q']:
                        plan['annotation_entries'] = entries
                    return self._view_metrics(matches(plan), addresses, side)

                a = measure(left, 1)
                b = a if left == right else measure(right, 2)
        except ViewManagementError:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            raise ViewManagementError('snapshot_unavailable') from None
        union = len(addresses)
        shared = a['addresses'] + b['addresses'] - union
        return dict(as_of=now, published=base['published'], left=a, right=b,
                    overlap=dict(left_only=union - b['addresses'], shared=shared,
                                 right_only=union - a['addresses'], union=union))

    def export_views(self):
        views = [self._portable_view(item, stored=True) for item in self._views_document()['views']]
        self._check_view_credentials(views)
        return dict(kind=VIEWS_KIND, version=1, views=views)

    def views_import(self, payload, *, apply=False):
        incoming = payload.get('document') if isinstance(payload, dict) else None
        if (not isinstance(incoming, dict) or set(incoming) != {'kind', 'version', 'views'}
                or incoming['kind'] != VIEWS_KIND or type(incoming['version']) is not int
                or incoming['version'] != 1 or not isinstance(incoming['views'], list)):
            raise ValueError(INVALID_VIEWS_FILE)
        requested = [self._portable_view(item) for item in incoming['views']]
        names = {item['name'] for item in requested}
        if len(names) != len(requested):
            raise ValueError(INVALID_VIEWS_FILE)
        self._check_view_credentials(requested)

        with self.views.lock:
            document = self._views_document()
            state = json.dumps([VIEWS_KIND, document, requested], sort_keys=True, separators=(',', ':'))
            token = hmac.digest(self.settings_import_key, state.encode(), 'sha256').hex()
            if apply:
                expected = payload.get('preview_token')
                if not isinstance(expected, str) or not expected.isascii() or not hmac.compare_digest(expected, token):
                    raise ViewsImportChanged()

            existing = [self._portable_view(item, stored=True) for item in document['views']]
            entries, additions = _view_plan(existing, requested, names)
            skipped = [entry['final_name'] for entry in entries if entry['action'] == 'skip']
            result = dict(added=[item['name'] for item in additions], skipped=skipped)
            if not apply:
                return dict(result, entries=entries, preview_token=token)
            if additions:
                document['views'].extend(dict(item, id=secrets.token_hex(8), created_at=time.time())
                                         for item in additions)
                self.views.write(document)
            return result

    def store_view(self, payload):
        name = str((payload or {}).get('name') or '').strip()[:80]
        if not name:
            raise ValueError('Дайте представлению название.')
        query = (payload or {}).get('query') or {}
        if not isinstance(query, dict):
            raise ValueError('Некорректные условия представления.')
        if query.get('note_q'):
            raise ValueError('Поиск по тексту заметки действует только в этом окне.')
        try:
            self.parse_results_query(self.query_of(query))
        except ValueError:
            raise ValueError('Некорректные условия представления.') from None
        columns = [str(name) for name in ((payload or {}).get('columns') or []) if str(name) in ALL_COLUMNS]
        view = dict(id=secrets.token_hex(4), name=name, query=query, columns=columns or list(COMPACT_COLUMNS),
                    created_at=time.time())
        with self.views.lock:
            document = self._views_document()
            views = [item for item in document['views'] if item.get('name') != name] + [view]
            self.views.write(dict(document, views=views))
        return view

    def delete_view(self, payload):
        target = str((payload or {}).get('id') or '')
        with self.views.lock:
            document = self._views_document()
            views = document['views']
            remaining = [item for item in views if str(item.get('id')) != target]
            if len(remaining) == len(views):
                raise ValueError('Представление не найдено.')
            self.views.write(dict(document, views=remaining))
        return dict(removed=target)
