"""Dispatch workspace management commands and handle imports and catalog queries.

Resolve shared helpers through proxytool at call time so existing overrides apply.
"""
from __future__ import annotations

#: Commands that talk to the modules through :class:`Workbench` instead of
#: driving a scan.  They run under the same data lock, on the same database.
MANAGEMENT_COMMANDS = ('import', 'source', 'api-key', 'pool', 'schedule', 'profile',
                       'preset', 'backup', 'geo', 'diagnose', 'where')


def management_command(args):
    """Run one management command and return the process exit code.

    Every branch here is the *user path* to a module: an import, a source, a
    key, a pool, a schedule, a profile, a preset, a backup, the country
    database.  They are grouped here so a command that has no route in the API
    and no button in the GUI still has one honest way in.
    """
    from proxy_workbench.web.api import keys as apikeys
    from proxy_workbench.proxies.checks.engine import (
        Workbench, WorkbenchError, _cli_failure, _cmd_api_key, _cmd_backup, _cmd_diagnose, _cmd_geo,
        _cmd_import, _cmd_pool, _cmd_preset, _cmd_profile, _cmd_schedule, _cmd_source, _print_code,
        importer_error, pools_error, profiles_error, scheduler_error, schema, secrets_error, sys, tr,
    )

    action = (args.items or [''])[0]
    source_check = args.command == 'source' and action == 'check'
    try:
        if args.command == 'where':
            from proxy_workbench.cli import where
            return where.run(args)
        if args.command == 'diagnose' and action == 'vpn-error':
            from proxy_workbench.unblock.diagnosis.windows_errors import CODES
            if len(args.items) != 2 or args.items[1] not in CODES:
                raise WorkbenchError(tr('Укажите код VPN', 'Choose a VPN error code') + ' (' + ', '.join(CODES) + ')',
                                     'E_VALIDATION_FIELD')
            code = args.items[1]
            advice = tr(*CODES[code])
            return emit(args, dict(code=code, advice=advice), f'{code}  {advice}')
        if args.command == 'diagnose' and action == 'antivirus':
            if len(args.items) != 1:
                raise WorkbenchError(tr('Команда diagnose antivirus не принимает аргументы.',
                                        'diagnose antivirus takes no extra arguments.'), 'E_VALIDATION_FIELD')
            from proxy_workbench.repair import antivirus
            from proxy_workbench.repair.host import Host
            host = Host()
            brands = antivirus.detect(host)
            info = antivirus.guidance(host.platform, brands)
            lines = [info['advice']]
            lines.extend(f"{item['name']}: {item['steps']}" for item in info['products'])
            return emit(args, dict(platform=host.platform, **info), '\n'.join(lines))
        if args.command == 'diagnose' and action == 'vpn-check':
            from proxy_workbench.unblock.diagnosis import vpn_check
            from proxy_workbench.unblock.nodes.model import UnblockError
            if len(args.items) not in (1, 2) or (len(args.items) == 2 and args.items[1] != 'show'):
                raise WorkbenchError(tr('Используйте: diagnose vpn-check [show] --yes',
                                        'Use: diagnose vpn-check [show] --yes'), 'E_VALIDATION_FIELD')
            if not getattr(args, 'yes', False):
                raise WorkbenchError(tr('Проверка отправит до 13 запросов через систему. Если VPN не защищает этот путь, сайты увидят ваш адрес. Для согласия повторите с --yes.',
                                        'The check sends up to 13 requests via the system. If the VPN does not cover this route, sites will see your address. Run again with --yes to agree.'),
                                     'E_CONFIRM_REQUIRED')
            before = None
            if getattr(args, 'input', None):
                if len(args.input) != 1:
                    raise WorkbenchError(tr('Укажите один файл --input с базовыми адресами JSON.',
                                            'Pass one --input JSON file with baseline addresses.'), 'E_VALIDATION_FIELD')
                try:
                    parsed = vpn_check.read_json(args.input[0], 16384)
                    vpn_check.baseline(parsed)
                    before = parsed
                except (OSError, ValueError, RecursionError, UnblockError):
                    raise WorkbenchError(tr('Некорректный файл --input для базовых адресов.',
                                            'Invalid --input baseline file.'), 'E_VALIDATION_FIELD')
            try:
                result = vpn_check.check_system(args.data, before=before, show=len(args.items) == 2)
            except UnblockError as exc:
                if exc.code in ('busy', 'address_visible'):
                    raise WorkbenchError(tr('Проверка остановлена. Не удалось подтвердить, что защита разрешает запросы через систему.',
                                            'Check stopped. Could not confirm that protection allows requests via the system.'),
                                         'E_DIAGNOSE_' + exc.code.upper()) from None
                raise WorkbenchError(exc.code, 'E_DIAGNOSE_' + exc.code.upper())
            lines = [
                f"{tr('Маршрут', 'Route')}: {result['route']}",
                f"IPv4: {result['ipv4']}",
                f"IPv6: {result['ipv6']}",
                f"DNS: {result['dns']}",
                f"{tr('Сертификаты', 'Certificates')}: {result['certificate']['state']}",
            ]
            if result['certificate'].get('advice'):
                lines.append(result['certificate']['advice'])
            if 'observed' in result:
                lines.append(f"{tr('Наблюдаемые адреса', 'Observed addresses')}: {result['observed']}")
            return emit(args, result, '\n'.join(lines))
        if args.command == 'schedule' and action == 'preview':
            return _cmd_schedule(None, args, action)
        with Workbench(args.data) as workbench:
            handler = {
                'import': _cmd_import, 'source': _cmd_source, 'api-key': _cmd_api_key,
                'pool': _cmd_pool, 'schedule': _cmd_schedule, 'profile': _cmd_profile,
                'preset': _cmd_preset, 'backup': _cmd_backup, 'geo': _cmd_geo,
                'diagnose': _cmd_diagnose,
            }[args.command]
            return handler(workbench, args, action)
    except (WorkbenchError, scheduler_error()) as exc:
        if args.command == 'import' or source_check:
            _cli_failure(exc, 'source check' if source_check else 'import')
            _print_code(exc.code)
            return 2
        print(tr(f'Ошибка: {exc}', f'Error: {exc}'), file=sys.stderr)
        _print_code(exc.code)
        return 2
    except apikeys.ApiKeyError as exc:
        print(tr(f'Ошибка ключа: {exc}', f'Key error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2
    except (schema.DbError, secrets_error()) as exc:
        if args.command == 'import' or source_check:
            _cli_failure(exc, 'storage')
        else:
            print(tr(f'Ошибка базы данных: {exc}', f'Database error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2
    except importer_error() as exc:
        # Every refusal of the importer is a subclass of ``ImportProblem``, and
        # each one names its own ``E_*`` code.  Enumerating a
        # few of them here is how a ``ImportPartialBlocked`` or a
        # ``ImportBusy`` escaped as a traceback instead of a message.
        _cli_failure(exc, 'import')
        _print_code(getattr(exc, 'code', None))
        return 2
    except profiles_error() as exc:
        print(tr(f'Ошибка профиля: {exc}', f'Profile error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2
    except pools_error() as exc:
        print(tr(f'Ошибка пула: {exc}', f'Pool error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2


def _print_code(code):
    """Print the stable ``E_*`` code of a refusal under its message.

    The code is machine-readable and the sentence is localizable, so a script
    can branch on the first line and a person reads the second.
    """
    from proxy_workbench.proxies.checks.engine import sys

    if isinstance(code, str) and code:
        print(code, file=sys.stderr)


def secrets_error():
    from proxy_workbench.base import secrets as secretstore
    return secretstore.SecretError


def importer_error():
    from proxy_workbench.proxies.sources import importer
    return importer.ImportProblem


def profiles_error():
    from proxy_workbench.proxies.checks import profiles
    return profiles.ProfileError


def pools_error():
    from proxy_workbench.gateway.rotation import pools
    return pools.PoolError


def emit(args, value, text=None):
    """Print a management result as JSON or as a human line."""
    from proxy_workbench.proxies.checks.engine import json

    if args.json or text is None:
        print(json.dumps(value, ensure_ascii=False, indent=1, default=str))
    else:
        print(text)
    return 0


def _resolve_collection(workbench, name, create=False):
    """A collection by id or by name; the public base when nothing was asked.

    With ``create`` a name that does not exist yet becomes a *private*
    collection, created empty.  It stays empty on purpose: the public base is
    not copied into it, because a personal list that silently starts as the
    public list is defect 11.
    """
    from proxy_workbench.proxies.checks.engine import _cli_collection_id

    return _cli_collection_id(workbench.conn, name, create=create)


def _cli_collection_id(conn, name, *, create=False):
    from proxy_workbench.proxies.checks.engine import _PublicRefusal, ensure_public_collection, tr

    if not name:
        return ensure_public_collection(conn)
    # Exact IDs take precedence over a display name, including for archived IDs.
    row = conn.execute('SELECT id, archived_at FROM collections WHERE id=?', (name,)).fetchone()
    if row is not None:
        if row[1] is not None:
            raise _PublicRefusal(tr('Коллекция в архиве. Выберите действующую через --collection.',
                                    'The collection is archived. Select an active one with --collection.'))
        return row[0]
    matches = conn.execute('SELECT id FROM collections WHERE name=? AND archived_at IS NULL LIMIT 2',
                           (name,)).fetchall()
    if len(matches) > 1:
        raise _PublicRefusal(tr('Найдено несколько коллекций. Укажите ID в --collection.',
                                'Ambiguous collection name. Use its ID with --collection.'))
    if matches:
        return matches[0][0]
    if not create:
        raise _PublicRefusal(tr('Коллекция не найдена. Проверьте --collection и --data.',
                                'Collection not found. Check --collection and --data.'))
    from proxy_workbench.proxies.sources import importer
    return importer.create_collection(conn, name, kind='private')


def _import_policy(args):
    """The endpoint policy of an import, from the command line.

    The public base takes globally routable addresses only.  A private
    collection may name a hostname or a private address, but only because the
    user said so with ``--allow-private-endpoints`` -- an explicit, recorded
    choice rather than a form that accepts what the collector later drops.
   Credentials are refused either way: the importer refuses
    them structurally, and no flag turns that off.
    """
    from proxy_workbench.proxies.sources import importer
    if not getattr(args, 'allow_private_endpoints', False):
        return importer.DEFAULT_POLICY
    return importer.EndpointPolicy(public_only=False)


def _cmd_import(workbench, args, action):
    """``import preview|commit|list`` -- the transactional importer."""
    from proxy_workbench.proxies.checks.engine import (
        Path, WorkbenchError, _PublicRefusal, _busy_collection, _import_policy, _resolve_collection, emit, tr,
    )

    if action not in ('', 'list', 'preview', 'commit'):
        raise _PublicRefusal(tr(f'Неизвестное действие import: {action}. Возможны: preview, commit, list.',
                                f'Unknown import action: {action}. Available: preview, commit, list.'))
    if action == 'list':
        rows = workbench.conn.execute(
            'SELECT id, collection_id, state, revision, created_at FROM import_batch '
            'ORDER BY created_at DESC LIMIT ?', (args.limit or 20,)).fetchall()
        return emit(args, [dict(row) for row in rows],
                    '\n'.join(f"{row['id']} {row['state']} {row['collection_id']} rev={row['revision']}"
                              for row in rows) or tr('Импортов пока нет.', 'no imports yet'))
    if not args.input:
        raise _PublicRefusal(tr('Укажите файл через --input.', 'Supply a file with --input.'))
    path = Path(args.input[0])
    if not path.is_file():
        raise _PublicRefusal(tr('Файл не найден. Проверьте --input и права чтения.',
                                'File not found. Check --input and read permissions.'))
    # ``--collection NAME`` is how a user names their own list, so a name that
    # does not exist yet becomes an empty private collection instead of a
    # refusal that leaves them with no CLI way to start one.
    policy = _import_policy(args)
    if action == 'preview':
        # Everything up to the answer is undone: also a collection named for the first time.
        workbench.conn.execute('BEGIN')
    collection_id = _resolve_collection(workbench, args.collection,
                                        create=bool(args.collection) and not policy.public_only)
    fmt = args.import_format or None
    if fmt in ('clash', 'singbox'):
        # A proxy-client document is parsed by the subscription adapter, and
        # its endpoints go into the same membership table as a flat list.
        document = path.read_text(encoding='utf-8', errors='strict')
        result = workbench.import_client_config(document, fmt)
        if action == 'preview':
            workbench.conn.rollback()
            return emit(args, {'outcome': result.outcome, 'collection_id': _known(workbench, collection_id),
                               'valid': len(result.endpoints), 'rejected': [str(item) for item in result.rejected],
                               'ignored': list(result.ignored)},
                        tr(f'Предпросмотр {fmt}: принято {len(result.endpoints)}, '
                           f'отклонено {len(result.rejected)}; ничего не записано',
                           f'{fmt} preview: {len(result.endpoints)} valid, '
                           f'{len(result.rejected)} rejected; nothing was written'))
        if busy := _busy_collection(workbench, collection_id):
            raise WorkbenchError(busy, 'E_CONFLICT_BUSY')
        added = workbench.add_members(collection_id, [item.endpoint for item in result.endpoints])
        return emit(args, {'outcome': result.outcome, 'collection_id': collection_id,
                           'added': added, 'rejected': [str(item) for item in result.rejected],
                           'ignored': list(result.ignored)},
                    tr(f'Формат {fmt}: принято {added}, отклонено {len(result.rejected)}; коллекция {collection_id}',
                       f'format {fmt}: {added} accepted, {len(result.rejected)} rejected; collection {collection_id}'))
    source = workbench.import_source(path)
    plan = workbench.import_preview(source, collection_id, mode=args.merge, fmt=fmt, policy=policy)
    if action == 'preview':
        workbench.conn.rollback()
        return emit(args, dict(plan.to_dict(), collection_id=_known(workbench, collection_id)),
                    tr(f'Предпросмотр: принято {len(plan.valid)}, дубликатов {len(plan.duplicates)}, '
                       f'отклонено {len(plan.rejected)}; ничего не записано',
                       f'preview: {len(plan.valid)} valid, {len(plan.duplicates)} duplicates, '
                       f'{len(plan.rejected)} rejected; nothing was written'))
    if plan.needs_mapping:
        raise WorkbenchError(tr('Файл требует сопоставления колонок; сначала preview.',
                                'the file needs a column mapping; run preview first'),
                             'E_VALIDATION_SCHEMA')
    report = workbench.import_commit(plan, allow_partial=args.allow_partial,
                                     busy=_busy_collection(workbench, collection_id))
    return emit(args, report.to_dict(),
                tr(f'Импорт {report.state}: добавлено {report.counts.get("added", 0)}, '
                   f'удалено {report.counts.get("removed", 0)}; коллекция {collection_id}',
                   f'import {report.state}: {report.counts.get("added", 0)} added, '
                   f'{report.counts.get("removed", 0)} removed; collection {collection_id}'))


def _known(workbench, collection_id):
    row = workbench.conn.execute('SELECT id FROM collections WHERE id=?', (collection_id,)).fetchone()
    return row[0] if row else None


def _busy_collection(workbench, collection_id):
    """Why a collection cannot take new members right now, or ``None``."""
    store = workbench.jobs()
    running = [job for job in store.jobs()
               if job.state in ('queued', 'running', 'paused')
               and getattr(job.scope, 'collection_id', '') == collection_id]
    if not running:
        return None
    return f'collection {collection_id} is being checked by job {running[0].id}'


def active_profile_id(workbench):
    """The profile of the published snapshot, or ``None`` if nothing was run."""
    try:
        text = (workbench.data / 'last-profile.txt').read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        return None
    if not text:
        return None
    row = workbench.conn.execute('SELECT 1 FROM profiles WHERE id=?', (text,)).fetchone()
    return text if row else None


def _cmd_profile(workbench, args, action):
    """``profile list|show`` -- named check profiles."""
    from proxy_workbench.proxies.checks.engine import emit, tr

    store = workbench.profiles()
    if action in ('', 'list'):
        rows = [item.as_dict() if hasattr(item, 'as_dict') else str(item) for item in store.list()]
        return emit(args, rows, '\n'.join(str(item) for item in rows)
                    or tr('Именованных профилей нет; используйте targets из run.', 'no named profiles yet; use the run targets.'))
    profile_id = args.name or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    from proxy_workbench.proxies.checks import profiles
    # Keep positional IDs unambiguous. --name can also disambiguate a live
    # profile whose name happens to equal another profile's ID.
    record = store.find(profile_id) if args.name else None
    if record is None:
        try:
            record = store.get(profile_id)
        except profiles.ProfileError as exc:
            if args.name or exc.code not in (profiles.E_STATE_PROFILE_UNKNOWN, profiles.E_VALIDATION_FIELD):
                raise
            record = store.find(profile_id)
            if record is None:
                raise
    return emit(args, record.as_dict() if hasattr(record, 'as_dict') else str(record),
                str(record))


def _cmd_preset(workbench, args, action):
    """``preset [поиск]`` -- versioned service sets and their probes.

    The list is deliberately one line per preset with its verification state:
    a preset whose definition was never checked against a live response says so
    here instead of looking as good as a documented one.
    """
    from proxy_workbench.proxies.checks.engine import emit, tr

    query = (args.items or [''])[1] if len(args.items) > 1 else args.name
    found = workbench.presets(query or '')
    rows = [{'id': preset.preset_id, 'version': preset.version, 'capability': preset.capability,
             'title': tr(preset.title_ru, preset.title_en), 'verification': preset.verification,
             'live_checked_on': preset.live_checked_on,
             'probes': [probe.url for probe in preset.probes]} for preset in found]
    return emit(args, rows, '\n'.join(
        f"{row['id']} v{row['version']} {row['capability']} {row['verification']} "
        f"{'live=' + str(row['live_checked_on']) if row['live_checked_on'] else 'live=never'} "
        + tr(f"проб {len(row['probes'])}", f"probes {len(row['probes'])}") for row in rows) or tr('Наборы не найдены.', 'no sets found'))


def _cmd_geo(workbench, args, action):
    """``geo status`` -- the country and provider databases, honestly."""
    from proxy_workbench.proxies.checks.geography import geo
    from proxy_workbench.proxies.checks.engine import _database_phrase, emit, geoip, tr

    now = workbench.clock()
    country = geo.database_status(geoip.default_path(workbench.data), 'country', now=now)
    provider = geo.database_status(geoip.asn_path(workbench.data), 'asn', now=now)
    return emit(args, {'country': country.as_dict(), 'provider': provider.as_dict(),
                       'data': str(workbench.data)},
                tr(f'База стран: {_database_phrase(country)}; база провайдеров: {_database_phrase(provider)}',
                   f'country database: {_database_phrase(country)}; provider database: {_database_phrase(provider)}'))


def _database_phrase(status):
    """One honest sentence about a country/provider database.

    A missing or stale database is never reported as a ready one: the age and
    the error, if any, travel with the state.
    """
    from proxy_workbench.proxies.checks.engine import tr

    if not status.present:
        return tr('не установлена', 'not installed')
    if status.error:
        return f'{status.kind}: {status.error}'
    if status.stale:
        return tr(f'устарела ({status.version}, {int(status.age_seconds or 0)} с)',
                  f'stale ({status.version}, {int(status.age_seconds or 0)} s)')
    return tr(f'готова ({status.version})', f'ready ({status.version})')


def _as_json(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value

    from proxy_workbench.proxies.checks.engine import _as_json

    if isinstance(value, dict):
        return {key: _as_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_json(item) for item in value]
    return str(value)
