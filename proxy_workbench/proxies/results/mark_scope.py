"""Resolve the addresses covered by a mark preview or edit without writing."""
from contextlib import closing, nullcontext
import time

from ..checks import engine as proxytool


class ScopeChanged(ValueError):
    def __init__(self):
        super().__init__('Условия выборки изменились. Обновите результаты.')


def _selected(values, maximum):
    if not isinstance(values, list) or not 1 <= len(values) <= maximum:
        raise ValueError(f'Выберите от 1 до {maximum} прокси.')
    addresses = []
    for value in values:
        proxy = proxytool.normalize_custom(value)
        if not proxy or not value.isprintable() or '%' in proxy:
            raise ValueError('Некорректный адрес в выделении.')
        addresses.append(proxy)
    return addresses


def _matches(app, conn, plan, now, page, offset, limit, maximum):
    # The analysis reader includes legacy exclusions without migrating them.
    _, matches = app._analysis_reader(conn, plan['profile'], now, hosting=plan['hide_hosting'])
    if not page:
        addresses = []
        for row, _, _ in matches(plan):
            if len(addresses) >= maximum:
                raise ValueError('Слишком много строк. Сузьте фильтры.')
            addresses.append(row['proxy'])
        return addresses

    rows = matches(plan, ordered=True)
    stop = offset + limit
    if plan['sort'] == 'recommended':
        # Retain just the fields used for ranking, omitting labels and samples.
        def compact(row, verdict):
            return dict(proxy=row['proxy'], recommended=row['recommended'])

        rows = app._recommended_window(conn, plan, rows, offset, stop, compact)
        return [row['proxy'] for row, _, _ in rows]
    addresses = []
    for index, (row, _, _) in enumerate(rows):
        if index >= offset:
            addresses.append(row['proxy'])
            if len(addresses) == limit:
                break
    return addresses


def resolve(app, payload):
    """Keep row multiplicity for the preview. Explicit selections span pages."""
    from proxy_workbench.web import app as gui

    scope = payload.get('scope')
    expected = payload.get('scope_digest')
    raw = payload.get('query')
    if (scope not in ('page', 'selected', 'all_matching') or not isinstance(raw, dict)
            or not isinstance(expected, str) or not expected.strip()):
        raise ValueError('Некорректные условия выборки.')
    controls = raw.copy()
    offset = controls.pop('offset', 0)
    limit = controls.pop('limit', gui.PAGE_SIZE)
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= gui.PAGE_SIZE_MAX:
        raise ValueError('Некорректные параметры страницы.')
    query = app._table_controls(controls)
    now = time.time()
    conn = app.read_connection() if scope != 'selected' or controls.get('collection') else None
    with closing(conn) if conn is not None else nullcontext():
        try:
            plan = app.result_plan(query, now=now, conn=conn)
        except gui.ViewManagementError as exc:
            if exc.code == 'scope_changed':
                raise ScopeChanged() from None
            raise
        except ValueError:
            raise ValueError('Некорректные условия выборки.') from None
        if expected != plan['digest']:
            raise ScopeChanged()
        if scope == 'selected':
            addresses = _selected(payload.get('proxies'), gui.MAX_SELECTION)
            if plan.get('stable_only') and any(p not in plan['stable_members'] for p in addresses):
                raise ScopeChanged()
            return addresses
        if not plan['profile'] or not plan['available']:
            return []
        if conn is None:
            raise ScopeChanged()
        addresses = _matches(app, conn, plan, now, scope == 'page', offset, limit, gui.MAX_BULK_SELECTION)
    if plan.get('stable_only') and app._stability_changed(plan):
        raise ScopeChanged()
    if 'annotation_revision' in plan and app._annotation_snapshot()[2] != plan['annotation_revision']:
        raise ScopeChanged()
    return addresses
