"""Source catalog commands, runtime status and comparison reports.

Resolve shared CLI helpers at call time so proxytool can import these handlers
before defining its errors and callers can override its preview and settings.
"""
from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path


#: Everything ``source`` can do.  The catalog half, the redaction half
#: and the comparison half answer different questions about the
#: same objects, so they share one command instead of two that disagree about
#: what a source is.
SOURCE_SUBCOMMANDS = ('list', 'show', 'sets', 'set', 'enable', 'disable', 'add', 'remove',
                      'check', 'update', 'recover', 'status', 'exclude-scope',
                      'health', 'redact', 'compare')


def _source_flag(args, *names, default=None):
    for name in names:
        value = getattr(args, name, None)
        if value:
            return value
    return default


def _source_text(args, index=1):
    items = list(getattr(args, 'items', None) or ())
    if len(items) > index:
        return items[index]
    text = list(getattr(args, 'text', None) or ())
    return text[0] if text else None


def _source_ids_argument(args):
    """The source ids of one subcommand, in every form the parser accepts."""
    values = []
    raw = _source_flag(args, 'id', 'name', 'ids', 'set_id', 'suppliers')
    if raw:
        values.extend(part.strip() for part in str(raw).replace(',', ' ').split() if part.strip())
    for extra in (getattr(args, 'items', None) or ())[1:]:
        values.extend(part.strip() for part in str(extra).replace(',', ' ').split() if part.strip())
    return list(dict.fromkeys(values))


def _cmd_source(workbench, args, action):
    from proxy_workbench.proxies.checks.engine import WorkbenchError, _source_command, tr

    if getattr(args, 'format', 'txt') == 'hostport':
        raise WorkbenchError(tr('source: формат вывода txt или json.',
                                'source: output format must be txt or json.'), 'E_VALIDATION_FIELD')
    if getattr(args, 'format', None) == 'json':
        args.json = True
    try:
        return _source_command(workbench, args, action or 'list')
    except (ValueError, OSError) as exc:
        raise WorkbenchError(str(exc), 'E_VALIDATION_FIELD') from None


def _source_command(workbench, args, action):
    """``source <subcommand>`` -- the source catalog and the subscriptions.

    The catalog half reads and writes the *selection* (``source_catalog``), the
    runtime half reports what the last collection actually did
    (``source_management`` over the tables ``collect`` wrote), and the
    redaction half is F27's.  All three are the same object seen from
    different sides, so they live behind one command.
    """
    from proxy_workbench.proxies.sources import (
        catalog as source_catalog, management as source_management, desk as sourcedesk,
    )
    from proxy_workbench.proxies.checks.engine import (
        PREVIEW_CHECK_CANDIDATES, SOURCE_SUBCOMMANDS, WorkbenchError, _PublicRefusal,
        _as_json, _cmd_source_compare, atomic, cli_messages, emit, ensure_public_collection,
        preview_collect, source_catalog_for, source_key, source_selection_view, sources_catalog,
        tr, write_source_settings,
    )

    if action not in SOURCE_SUBCOMMANDS:
        raise WorkbenchError(tr(f'Неизвестное действие source: {action}. Возможны: '
                                + ', '.join(SOURCE_SUBCOMMANDS),
                                f'unknown source action: {action}. Available: '
                                + ', '.join(SOURCE_SUBCOMMANDS)), 'E_VALIDATION_FIELD')
    data = workbench.data
    catalog = sources_catalog(data)
    settings = source_catalog_for(data)

    if action == 'redact':
        # ``--text`` is the option form because argparse keeps a positional run
        # only while the options do not interrupt it; both forms are accepted.
        values = list(args.text) + list(args.items[1:])
        redacted = [sourcedesk.redact_url(value) for value in values if value]
        leaks = sourcedesk.find_secret_leaks(redacted, values) if redacted else []
        if not getattr(args, 'include_secret', False):
            # The answer of this command is made to be passed on.
            leaks = [(place, '***') for place, _ in leaks]
        return emit(args, {'redacted': redacted, 'leaks': list(leaks)},
                    '\n'.join(redacted) or tr('Нечего редактировать.', 'nothing to redact'))

    if action == 'list':
        query = source_management.parse_query(args.query or '')
        for field in ('set', 'category', 'protocol', 'format', 'access', 'state'):
            value = getattr(args, 'source_' + ('format_filter' if field == 'format' else field), '')
            if value:
                query[field] = value
        if getattr(args, 'source_query', ''):
            query['q'] = args.source_query
        limit = getattr(args, 'source_limit', None)
        if limit is not None or args.limit:
            query['limit'] = limit if limit is not None else args.limit
        if getattr(args, 'source_offset', 0):
            query['offset'] = args.source_offset
        view = source_selection_view(data, catalog, query=query,
                                     db=workbench.conn, now=workbench.clock())
        rows = view.get('sources') or []
        view = dict(view, shown=len(rows))
        emit(args, view, '\n'.join(
            f"{item['id']:<12} {item.get('support', '?'):<14} {item.get('state', '?'):<14}"
            f" {item.get('name', '')}"
            + (tr(' — не список прокси-адресов', ' — not a list of proxy addresses')
               if item.get('not_proxy_source') else '') for item in rows)
            or tr('Каталог пуст.', 'the catalog is empty'))
        return 0 if rows else 1

    if action == 'show':
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source show ИД', 'name a source: source show ID'))
        detail = source_management.detail_view(catalog, settings, source_id,
                                               runtime=source_management.runtime_snapshot(
                                                   workbench.conn, now=workbench.clock(),
                                                   source_ids=[source_id]),
                                               db=workbench.conn, now=workbench.clock())
        if detail is None:
            raise WorkbenchError(tr(f'Источник не найден: {source_id}', f'source not found: {source_id}'),
                                 'E_STATE_NOT_FOUND')
        summary = '\n'.join(f"{key}: {_as_json(detail.get(key))}"
                            for key in ('id', 'name', 'support', 'dataset_group', 'access',
                                        'format', 'state', 'runtime')
                            if detail.get(key) is not None)
        summary += '\n' + tr('прокси проверены: нет', 'proxies verified: no')
        summary += '\n' + '\n'.join(f'{key}: {value.get("state", "not_run")}'
                                     for key, value in detail.get('evidence', {}).items())
        summary += '\n' + tr('первоисточник условий: ', 'terms: ') + (detail.get('terms_url') or '—')
        return emit(args, detail, summary)

    if action == 'sets':
        settings = source_catalog.migrate_settings(settings, catalog)
        sets = source_management.sets_view(catalog, settings)
        return emit(args, sets, '\n'.join(
            f"{item['id']:<16} {item['members']:>4} {item.get('name', '')}" for item in sets))

    if action in ('set', 'enable', 'disable', 'add', 'remove'):
        settings = source_catalog.migrate_settings(settings, catalog)
        changed = {}
        if action == 'set':
            set_id = _source_flag(args, 'set_id', 'name') or _source_text(args)
            if not set_id:
                raise WorkbenchError(tr('Укажите набор: source set ИМЯ',
                                        'name a set: source set NAME'), 'E_VALIDATION_FIELD')
            try:
                changed = source_management.apply_set(settings, set_id, catalog)
            except ValueError as exc:
                raise WorkbenchError(str(exc), 'E_VALIDATION_FIELD') from None
        elif action in ('enable', 'disable'):
            ids = _source_ids_argument(args)
            if not ids:
                raise WorkbenchError(tr('Укажите источник: source enable|disable ИД',
                                        'name sources: source enable|disable ID'), 'E_VALIDATION_FIELD')
            selection = settings.get('source_selection') or {}
            for source_id in ids:
                if source_catalog.source_by_id(catalog, source_id, selection.get('custom_sources')) is None \
                        and source_id not in selection.get('selected_ids', []):
                    raise WorkbenchError(tr(f'Источник не найден: {source_id}',
                                            f'source not found: {source_id}'), 'E_STATE_NOT_FOUND')
            changed = source_management.set_downloads(settings, ids, action == 'disable', catalog)
        elif action == 'add':
            url = _source_flag(args, 'source_url', 'url') or _source_text(args)
            if not url:
                raise WorkbenchError(tr('Укажите URL: source add URL', 'give a URL: source add URL'),
                                     'E_VALIDATION_FIELD')
            try:
                custom = source_catalog.custom_source(
                    url, getattr(args, 'source_format', 'http'),
                    allow_unsafe=bool(getattr(args, 'allow_private_sources', False)))
                custom['name'] = _source_flag(args, 'source_name', 'name') or custom['name']
                selection = settings.setdefault('source_selection', {})
                own = {item['id']: item for item in selection.get('custom_sources', [])}
                own[custom['id']] = source_catalog.normalize_custom(custom)
                selection['custom_sources'] = list(own.values())
                selection.setdefault('selected_ids', []).append(custom['id'])
                changed = source_management.select_ids(settings, [custom['id']], catalog)
            except ValueError as exc:
                raise WorkbenchError(str(exc), 'E_VALIDATION_FIELD') from None
        else:
            ids = _source_ids_argument(args)
            if not ids:
                raise WorkbenchError(tr('Укажите источник: source remove ИД',
                                        'name sources: source remove ID'), 'E_VALIDATION_FIELD')
            changed = source_management.remove_sources(settings, ids, catalog)
        changed = write_source_settings(data, changed)
        selection = changed.get('source_selection', {}) if isinstance(changed, dict) else {}
        detail = {
            'set': tr('Набор применён. Новые источники автоматически не добавляются.',
                      'Set applied. Nothing was added implicitly.'),
            'enable': tr('Загрузка включена.', 'Download enabled.'),
            'disable': tr('Загрузка выключена.', 'Download disabled.'),
            'add': tr('Источник добавлен.', 'Source added.'),
            'remove': tr('Удалён из набора.', 'Removed from the set.'),
        }[action]
        payload = {'selected': list(selection.get('selected_ids', ())),
                           'disabled': list(selection.get('download_disabled_ids', ())),
                           'custom': [item.get('id') for item in selection.get('custom_sources', ())]}
        if action == 'add':
            payload.update(id=custom['id'], adapter=custom['adapter']['kind'], added=True)
        return emit(args, payload, detail + '\n' +
                    tr(f'Выбрано {len(selection.get("selected_ids", ()))} источников, '
                       f'выключено {len(selection.get("download_disabled_ids", ()))}',
                       f'{len(selection.get("selected_ids", ()))} sources selected, '
                       f'{len(selection.get("download_disabled_ids", ()))} disabled'))

    if action == 'check':
        source_id = _source_flag(args, 'id', 'name', 'source_url') or _source_text(args)
        if not source_id:
            raise _PublicRefusal(tr('Укажите источник через source check ИД.', 'Supply a source with source check ID.'),
                                 'E_VALIDATION_FIELD')
        if '://' in source_id:
            descriptor = source_catalog.custom_source(
                source_id, getattr(args, 'source_format', 'http'),
                allow_unsafe=bool(getattr(args, 'allow_private_sources', False)))
            source_id, record = descriptor['id'], descriptor['record']
        else:
            selection = settings.get('source_selection') or {}
            record = source_catalog.source_by_id(catalog, source_id, selection.get('custom_sources'))
            if record and not record.get('endpoints'):
                record = source_catalog._custom_plan(source_id, record, [])
            spec = (selection.get('specs') or {}).get(source_id)
            if record and spec:
                record = source_catalog._plan_with_spec(source_id, record, spec) or record
        if record is None:
            raise _PublicRefusal(tr('Источник не найден. Уточните ID через source list.',
                                    'Source not found. Check the ID with source list.'),
                                 'E_STATE_NOT_FOUND')
        if not source_catalog.collectable_source(record):
            emit(args, {'source_id': source_id, 'collectable': False, 'proxies_checked': 0},
                 tr('Это не список прокси-адресов, доступный сборщику.',
                    'This is not a list of proxy addresses available to the collector.'))
            return 1
        report = asyncio.run(preview_collect(
            workbench.conn, [record], timeout=8,
            allow_private_sources=bool(getattr(args, 'allow_private_sources', False)),
            max_source_candidates=PREVIEW_CHECK_CANDIDATES))
        view = source_management.preview_view(report, source_id, record.get('name'))
        reason = ''
        if view.get('error'):
            name, hint = cli_messages.source_failure(view['error'])
            reason = f'\n{name}. {hint}'
        reasons = ', '.join(f'{key}={value}' for key, value in view['reject_reasons'].items())
        emit(args, view, tr(
            f'Распознано {view["recognized"]}, принято {view["accepted"]}, отклонено {view["rejected"]}; '
            'прокси не проверялись.',
            f'recognized {view["recognized"]}, accepted {view["accepted"]}, rejected {view["rejected"]}; '
            'no proxy was checked.') + (f'\n{reasons}' if reasons else '')
            + reason)
        return 0 if view['accepted'] else 1

    if action == 'update':
        incoming = Path(args.path or _source_text(args)) if args.path or _source_text(args) else None
        if incoming is None:
            raise WorkbenchError(tr('Укажите файл каталога: source update ФАЙЛ',
                                    'give a catalog file: source update FILE'), 'E_VALIDATION_FIELD')
        body = incoming.read_bytes()
        accepted = source_catalog.decode_catalog_bytes(body, current=catalog)
        verdict = source_catalog.catalog_diff(catalog, accepted)
        verdict.update(accepted=True, revision=accepted['revision'])
        target = Path(data) / 'source-catalog.json'
        atomic(target, json.dumps(accepted, ensure_ascii=False, indent=2) + '\n')
        return emit(args, dict(verdict, path=str(target)),
                    tr(f'Каталог обновлён: ревизия {verdict.get("revision", "?")}',
                       f'catalog updated: revision {verdict.get("revision", "?")}'))

    if action == 'recover':
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source recover ИД',
                                    'name a source: source recover ID'), 'E_VALIDATION_FIELD')
        selection = settings.get('source_selection') or {}
        record = source_catalog.source_by_id(catalog, source_id, selection.get('custom_sources'))
        if record is None:
            return emit(args, {'source_id': source_id, 'known': False, 'recovered': False, 'cleared': 0,
                               'reason': tr('источник не в каталоге или недоступен для сбора',
                                            'the source is not in the catalog or cannot be collected')},
                        tr(f'Восстанавливать нечего: {source_id}', f'nothing to recover: {source_id}'))
        keys = {source_id, *(source_key(spec) for spec in record.get('legacy_specs', []))}
        if record.get('url'):
            keys.add(source_key(record['url']))
            keys.add(source_key(source_catalog.custom_spec(record['url'], record.get('adapter'))))
        marks = ','.join('?' for _ in keys)
        cleared = workbench.conn.execute(
            'UPDATE source_state SET consecutive_failures=0, backoff_until=NULL,'
            ' quarantine_until=NULL, retry_after=NULL, last_error=NULL'
            f' WHERE source_id IN ({marks}) AND (consecutive_failures>0 OR backoff_until IS NOT NULL'
            ' OR quarantine_until IS NOT NULL OR retry_after IS NOT NULL OR last_error IS NOT NULL)',
            tuple(keys)).rowcount
        workbench.conn.commit()
        return emit(args, {'source_id': source_id, 'known': True, 'recovered': True, 'cleared': cleared},
                    tr(f'Карантин снят: {source_id}', f'quarantine cleared: {source_id}'))

    if action == 'status':
        from proxy_workbench.proxies.sources import management as sm
        snapshot = sm.runtime_snapshot(workbench.conn, now=workbench.clock())
        try:
            sm.attach_contributions(snapshot, workbench.conn,
                                    [key for key in snapshot if key])
        except Exception:  # noqa: BLE001 - contributions are a nicety, not the state
            pass
        rows = [{'source_id': key, **_as_json(value)} for key, value in sorted(snapshot.items())]
        return emit(args, {'sources': rows, 'count': len(rows)},
                    '\n'.join(f"{item['source_id']}: {_as_json(item.get('http_state'))} "
                              + tr(f"принято {item.get('accepted', 0)}", f"accepted {item.get('accepted', 0)}")
                              for item in rows)
                    or tr('Источники ещё не собирались.', 'no sources collected yet'))

    if action == 'exclude-scope':
        from proxy_workbench.base.storage import db as store
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source exclude-scope ИД',
                                    'name a source: source exclude-scope ID'), 'E_VALIDATION_FIELD')
        include_shared = bool(_source_flag(args, 'shared', default=False))
        candidates = source_management.source_addresses(
            workbench.conn, source_id, exclusive=not include_shared)
        rows = store.scope_exclusions(workbench.conn, now=workbench.clock())
        already = {item['proxy'] for item in rows}
        added = 0
        for value in candidates:
            if value in already:
                continue
            store.add_scope_exclusion(workbench.conn, value, source_id=source_id,
                                      now=workbench.clock(),
                                      reason='source_scope', shared=include_shared)
            added += 1
        workbench.conn.commit()
        return emit(args, {'source_id': source_id, 'delivered': len(candidates),
                           'excluded': added, 'already_excluded': len(candidates) - added,
                           'shared': include_shared},
                    tr(f'Исключено {added} адресов источника {source_id}',
                       f'excluded {added} addresses of source {source_id}'))

    if action == 'health':
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source health ИД', 'name a source: source health ID'))
        rows = workbench.conn.execute(
            'SELECT count(*) FROM candidate_seen WHERE source=?', (source_id,)).fetchone()[0]
        state = sourcedesk.FeedState(source_id=source_id, collection_id=ensure_public_collection(workbench.conn),
                                     active=(), last_attempt_at=rows and workbench.clock() or None)
        diagnostics = sourcedesk.feed_diagnostics(state, now=workbench.clock())
        return emit(args, [{'code': item.code, 'detail': item.detail} for item in diagnostics],
                    '\n'.join(f"{item.code}: {item.detail}" for item in diagnostics)
                    or tr('Диагностик нет.', 'no diagnostics'))

    if action == 'compare':
        return _cmd_source_compare(workbench, args)
    raise WorkbenchError(tr(f'Неизвестное действие source: {action}',
                            f'unknown source action: {action}'), 'E_VALIDATION_FIELD')


def _number(value, kind):
    number = float(value) if kind == 'number' else int(value)
    if not math.isfinite(number):
        raise ValueError(value)
    return number


def _source_comparison_args(args):
    """The comparison knobs, validated once, in the shape every surface uses."""
    from proxy_workbench.proxies.checks.engine import WorkbenchError, tr

    cohort_spec = {}
    for name, kind in (('since', 'number'), ('until', 'number'), ('profile_revision', 'int'),
                       ('min_success', 'number')):
        value = getattr(args, name, None)
        if value in (None, ''):
            continue
        try:
            field = {'since': 'start', 'until': 'end'}.get(name, name)
            cohort_spec[field] = _number(value, kind)
        except (TypeError, ValueError):
            raise WorkbenchError(tr(f'Неверное значение {name}: {value!r}',
                                    f'invalid {name}: {value!r}'), 'E_VALIDATION_FIELD') from None
    criterion = {}
    for name, kind in (('family_jaccard', 'number'), ('sample_floor', 'int')):
        value = getattr(args, name, None)
        if value in (None, ''):
            continue
        try:
            criterion[name] = _number(value, kind)
        except (TypeError, ValueError):
            raise WorkbenchError(tr(f'Неверное значение {name}: {value!r}',
                                    f'invalid {name}: {value!r}'), 'E_VALIDATION_FIELD') from None
    return cohort_spec, criterion


def _source_comparison_windows(args):
    """``--cohorts "s:e,s:e"`` as a list of ``(start, end)`` pairs."""
    from proxy_workbench.proxies.checks.engine import WorkbenchError, tr

    raw = _source_flag(args, 'cohorts') or ''
    spans = []
    for chunk in str(raw).replace(';', ',').split(','):
        text = chunk.strip()
        if not text:
            continue
        low, sep, high = text.partition(':')
        if not sep:
            raise WorkbenchError(
                tr(f'Окно {text!r} должно быть парой start:end (unix seconds).',
                   f'window {text!r} must be a start:end pair (unix seconds).'),
                'E_VALIDATION_FIELD')
        try:
            spans.append((_number(low, 'number'), _number(high, 'number')))
        except ValueError:
            raise WorkbenchError(tr(f'Окно {text!r}: границы должны быть числами.',
                                    f'window {text!r}: both bounds must be numbers.'),
                                 'E_VALIDATION_FIELD') from None
    if len(spans) < 2:
        raise WorkbenchError(
            tr('Для сравнения когорт нужно минимум два окна: --cohorts start:end,start:end',
               'comparing cohorts needs at least two windows: --cohorts start:end,start:end'),
            'E_VALIDATION_FIELD')
    return spans


def _cmd_source_compare(workbench, args):
    """``source compare`` -- F21, the comparison a user can actually run.

    Three questions, one command, because they are three readings of the same
    rows: how do these publishers compare inside one window, do my two
    suppliers look the same under identical terms, and what happened across
    the windows in between.  Every one of them prints the overlap, the unique
    contribution and the named biases next to the pass rate, so the copy case
    the research found is visible instead of averaged away.
    """
    from proxy_workbench.proxies.sources import desk as sourcedesk
    from proxy_workbench.proxies.checks.engine import WorkbenchError, _cli_collection_id, emit, schema, tr

    cohort_spec, criterion = _source_comparison_args(args)
    profile_id = _source_flag(args, 'profile_id', default='') or ''
    collection_id = _source_flag(args, 'collection', 'collection_id', default='') or ''

    if collection_id:
        collection_id = _cli_collection_id(workbench.conn, collection_id)

    if _source_flag(args, 'suppliers'):
        pair = _source_ids_argument(args)
        if len(pair) != 2:
            raise WorkbenchError(
                tr('Сравнение поставщиков — это ровно два источника: '
                   'source compare --suppliers "ИД1,ИД2"',
                   'a supplier comparison is exactly two sources: '
                   'source compare --suppliers "ID1,ID2"'), 'E_VALIDATION_FIELD')
        cohort = workbench.source_cohort(pair, profile_id=profile_id, collection_id=collection_id,
                                         label='suppliers', **cohort_spec)
        report = workbench.source_supplier_comparison(pair[0], pair[1], cohort=cohort, **criterion)
        return emit(args, report.as_dict(), _supplier_text(report.as_dict()))

    if getattr(args, 'cohorts', None):
        sources = _source_ids_argument(args)
        if not sources:
            raise WorkbenchError(
                tr('Укажите источники: source compare --cohorts ... ИД1 ИД2',
                   'name the sources: source compare --cohorts ... ID1 ID2'),
                'E_VALIDATION_FIELD')
        same = {name: value for name, value in cohort_spec.items() if name not in ('start', 'end')}
        cohorts = tuple(
            workbench.source_cohort(sources, profile_id=profile_id,
                                    collection_id=collection_id,
                                    label=f'window-{index + 1}', start=low, end=high, **same)
            for index, (low, high) in enumerate(_source_comparison_windows(args)))
        body = workbench.source_cohort_comparison(sources, cohorts, **criterion)
        return emit(args, body, _cohorts_text(body))

    sources = _source_ids_argument(args)
    if not sources:
        raise WorkbenchError(
            tr('Укажите источники: source compare ИД1 ИД2',
               'name the sources: source compare ID1 ID2'), 'E_VALIDATION_FIELD')
    cohort = workbench.source_cohort(sources, profile_id=profile_id, collection_id=collection_id,
                                     label='window-1', **cohort_spec)
    windows = max(0, int(getattr(args, 'survival_windows', 0) or 0))
    with_survival = bool(getattr(args, 'survival', False)) or bool(windows)
    # The curve is requested here rather than through ``compare_sources`` so the
    # number of windows is the user's; ``compare_sources`` would always split
    # into three, which is a detail of its default, not of the question.
    report = workbench.source_comparison(sources, cohort=cohort, **criterion)
    body = report.as_dict()
    floor = criterion.get('sample_floor', sourcedesk.SAMPLE_FLOOR)
    if profile_id:
        selected = collection_id or schema.PUBLIC_COLLECTION_ID
        body['efficiency_collection'] = selected
        body['sample_floor'] = max(1, floor)
        body['efficiency'] = sourcedesk.source_efficiency(
            workbench.conn, sources, collection_id=selected, profile_id=profile_id,
            profile_revision=cohort.profile_revision, min_success=cohort.min_success, sample_floor=floor)
        if with_survival:
            from dataclasses import replace
            body['survival_minutes'] = sourcedesk.survival_at_minutes(
                workbench.conn, sources=sources, cohort=replace(cohort, collection_id=selected), sample_floor=floor)
    else:
        body['warnings'].append(tr('Для оценки загрузок и выживаемости по минутам укажите --profile-id.',
                                   'Set --profile-id for download efficiency and survival by minute.'))
    if with_survival:
        body['survival'] = [step.as_dict() for step in sourcedesk.survival_across_windows(
            workbench.conn, sources=tuple(sorted(sources)),
            profile_id=cohort.profile_id, profile_revision=cohort.profile_revision,
            collection_id=cohort.collection_id, min_success=cohort.min_success,
            start=cohort.start, end=cohort.end, count=max(2, windows or 3))]
    return emit(args, body, _comparison_text(body))


def _percent(value):
    return '—' if value is None else f'{value * 100:.1f}%'


def _comparison_text(body):
    """One screen a person reads: the rate, then everything that qualifies it."""
    from proxy_workbench.base.i18n import tr

    cohort = body.get('cohort') or {}
    span = (f'{cohort.get("start", 0):.0f}..{cohort.get("end", 0):.0f}',
            f'{cohort.get("profile_id") or "—"}/r{cohort.get("profile_revision", 1)}', _percent(cohort.get("min_success")))
    lines = [tr('Окно {}, профиль {}, порог {}', 'Window {}, profile {}, threshold {}').format(*span)]
    for note in body.get('warnings') or ():
        lines.append(f'! {note}')
    for row in body.get('rows') or ():
        lines.append(f'{row["source_id"]:<14} {row.get("status", "?"):<13} ' + tr(
            'отдал {:>6}  измерено {:>6}  прошло {:>6}  неизвестно {:>6}  пригодно {:>5}  доля {:>6}  [{}, {}]  '
            'своих {:>6} (пригодных {:>5})  семейство {}',
            'offered {:>6}  measured {:>6}  passed {:>6}  unknown {:>6}  usable {:>5}  rate {:>6}  [{}, {}]  '
            'unique {:>6} (usable {:>5})  family {}').format(
            row.get("offered", 0), row.get("measured", 0), row.get("passed", 0), row.get("unknown", 0),
            row.get("admitted", 0), _percent(row.get("reliability")), _percent(row.get("reliability_low")),
            _percent(row.get("reliability_high")), row.get("unique_offered", 0), row.get("unique_admitted", 0),
            row.get("family_id") or "—"))
        for note in row.get('notes') or ():
            lines.append(f'    · {note}')
    for family in body.get('families') or ():
        if len(family.get('members') or ()) > 1:
            lines.append(tr('семейство {}: {}, адресов {}, своих {}', 'family {}: {}, addresses {}, unique {}').format(
                family["family_id"], " ".join(family["members"]), family.get("endpoints", 0),
                family.get("unique_endpoints", 0))
                + (tr(' (наборы одинаковые)', ' (identical lists)') if family.get('identical_group') else ''))
    for pair in body.get('overlaps') or ():
        lines.append(tr('пересечение {} / {}: общих {}, jaccard {}, только в первом {}, только во втором {}',
                        'overlap {} / {}: shared {}, jaccard {}, only in the first {}, only in the second {}').format(
            pair["left"], pair["right"], pair.get("shared", 0), _percent(pair.get("jaccard")),
            pair.get("left_only", 0), pair.get("right_only", 0))
            + (tr(' — ОДИНАКОВЫЕ НАБОРЫ', ' — IDENTICAL LISTS') if pair.get('identical') else ''))
    for cost, row in zip(body.get('cost') or (), body.get('rows') or ()):
        lines.append(tr('цена пригодного {}: секунд {}, байт {}, попыток {}',
                        'cost of one usable address, {}: seconds {}, bytes {}, attempts {}').format(
            row["source_id"], cost.get("seconds"), cost.get("bytes"), cost.get("attempts"))
            + (f', {cost["reason"]}' if cost.get('reason') else ''))
    if body.get('efficiency'):
        lines.append(tr('Сейчас в коллекции {}, минимум измерений {}', 'Now in collection {}, minimum measurements {}')
                     .format(body["efficiency_collection"], body["sample_floor"]))
        for row in body['efficiency']:
            rate, duration = row['per_second'], row['download_seconds']
            lines.append('{}  '.format(row["source_id"]) + tr(
                'загрузка {}, проверено {}, уникальных пригодных {}, {}',
                'download {}, checked {}, unique usable {}, {}').format(
                f'{duration:.3g} ' + tr('с', 's') if duration is not None else
                tr('нет свежей загрузки', 'no recent download'), row["measured"], row["unique_admitted"],
                f'{rate:.3g}/' + tr('с', 's') if rate is not None else tr('нет оценки', 'no estimate')))
    for step in body.get('survival_minutes') or ():
        lines.append(tr('Через {} мин (проверка в течение минуты) выжило {} из {}, {}, без проверки {}',
                        'After {} min (checked within a minute) {} of {} survived, {}, not checked {}').format(
            step["minutes"], step["alive"], step["sample_size"],
            _percent(step['rate']) if step['rate'] is not None else tr('нет оценки', 'no estimate'), step["censored"]))
    for step in body.get('survival') or ():
        lines.append(tr('окно {} [{:.0f}..{:.0f}]: вошло {}, выжило {}, умерло {}, не проверено {}, доля {}',
                        'window {} [{:.0f}..{:.0f}]: entered {}, alive {}, dead {}, not checked {}, rate {}').format(
            step["index"] + 1, step["start"], step["end"], step["entered"], step["alive"], step["dead"],
            step["censored"], _percent(step.get("rate"))))
    for note in body.get('biases') or ():
        lines.append(tr('СМЕЩЕНИЕ', 'BIAS') + f' {note["code"]}: {note["detail"]}')
    return '\n'.join(lines)


def _supplier_text(body):
    from proxy_workbench.base.i18n import tr

    lines = [tr('Поставщики {} / {}: одинаковые условия: {}', 'Suppliers {} / {}: equal terms: {}').format(
        body["left"]["source_id"], body["right"]["source_id"],
        tr('да', 'yes') if body.get("equal_terms") else tr('нет', 'no'))]
    lines.extend(_comparison_text(body.get('comparison') or {}).splitlines()[1:])
    overlap = body.get('overlap')
    if overlap is not None:
        lines.append(tr('пересечение: общих {}, jaccard {}', 'overlap: shared {}, jaccard {}').format(
            overlap.get("shared", 0), _percent(overlap.get("jaccard")))
            + (tr(' — ОДИНАКОВЫЕ НАБОРЫ, уникальный вклад второго равен нулю',
                  ' — IDENTICAL LISTS, the second one adds nothing of its own')
               if overlap.get('identical') else ''))
    for note in body.get('warnings') or ():
        lines.append(f'! {note}')
    return '\n'.join(lines)


def _cohorts_text(body):
    from proxy_workbench.base.i18n import tr

    lines = []
    for index, comparison in enumerate(body.get('cohorts') or ()):
        lines.append(tr('--- период {} ---', '--- period {} ---').format(index + 1))
        lines.extend(_comparison_text(comparison).splitlines())
    for note in body.get('warnings') or ():
        lines.append(f'! {note}')
    return '\n'.join(lines)
