"""CLI selection, publication and reading of local exports.

Resolve engine helpers through proxytool at call time to keep existing overrides.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path


class _SelectionError(ValueError):
    """Public guidance for selecting rows again. The selection is single-use."""


def read_selection_file(path):
    """Read and remove the short-lived GUI allowlist passed to an export worker."""
    from proxy_workbench.proxies.checks.engine import _SelectionError, normalize, tr

    path = Path(path)
    try:
        if path.stat().st_size > 1_000_000:
            raise _SelectionError(tr('Список выбранных прокси превышает 1 000 000 байт. Уменьшите выборку.',
                                'The selection exceeds 1,000,000 bytes. Reduce the selection.'))
        values = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise _SelectionError(tr('Файл выбранных прокси не найден. Повторите выбор.',
                            'Selection file not found. Make a new selection.')) from None
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise _SelectionError(tr('Не удалось прочитать список выбранных прокси. Повторите выбор.',
                            'Could not read the selection. Make a new selection.')) from None
    finally:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    if not isinstance(values, list) or not 1 <= len(values) <= 1000:
        raise _SelectionError(tr('Выберите от 1 до 1000 прокси.', 'Select between 1 and 1000 proxies.'))
    normalized = [normalize(value) for value in values]
    if any(value is None for value in normalized):
        raise _SelectionError(tr('Выберите поддерживаемые адреса без данных входа.',
                            'Select supported addresses without credentials.'))
    return list(dict.fromkeys(normalized))


def prepare_export(p, args, *, countries, country_exclude, country_basis, country_unknown):
    """Consume the selection once before locking, then use the resolved scope at each export."""
    from proxy_workbench.proxies.checks.engine import _SelectionError, read_selection_file, tr

    if args.command != 'export' and (args.selection_file is not None or args.export_query
                                     or args.export_hosting or args.export_quick):
        p.reject('--selection-file/--export-query/--export-hosting/--export-quick ' +
                 tr('доступны только для export.', 'require export.'))
    if len(args.export_query) > 100:
        p.reject(tr('Сократите --export-query до 100 символов.', 'Shorten --export-query to 100 characters.'))
    export_query = args.export_query.strip().lower()
    export_quick = args.export_quick.strip().lower()
    allowed_proxies = None
    if args.selection_file is not None:
        try:
            allowed_proxies = read_selection_file(args.selection_file)
        except _SelectionError as exc:
            p.reject(str(exc))
        except (ValueError, RecursionError):
            p.reject(tr('Проверьте --selection-file и повторите выбор.', 'Check --selection-file and make a new selection.'))

    def export_now(db, profile, *, denylist, country_of, provider_of, run_state=None, diagnostic=False):
        # The published generation is a statement about one scope: a row
        # measured in another collection is not part of it.  Without
        # ``--collection`` the scope is the public base, exactly as before.
        from proxy_workbench.proxies.export import service as exportsvc
        from proxy_workbench.proxies.checks.engine import export

        credentials = getattr(args, 'credentials', exportsvc.CREDENTIALS_REDACT) \
            or exportsvc.CREDENTIALS_REDACT
        return export(db, profile, args.data / 'exports', top=args.top,
                      sort=args.sort, min_success=args.min_success, denylist=denylist,
                      local_override=args.local_denylist, min_anonymity=args.min_anonymity,
                      protocol=args.protocol, max_latency=args.max_latency or None,
                      countries=countries, country_exclude=country_exclude,
                      country_basis=country_basis, country_unknown=country_unknown,
                      country_of=country_of,
                      exclude_hosting=args.no_hosting or args.export_hosting == 'hide',
                      provider_of=provider_of, watch_minutes=args.watch, query=export_query, quick=export_quick,
                      allowed_proxies=allowed_proxies, run_state=run_state, diagnostic=diagnostic,
                      collection_id=args.collection or None,
                      credentials=credentials,
                      client_target=getattr(args, 'client_target', None),
                      client_binary=getattr(args, 'client_binary', None),
                      secret_grant=(exportsvc.SecretGrant(allowed=True, issued_by='local-cli')
                                    if credentials == exportsvc.CREDENTIALS_REFERENCE else None),
                      active_profile_path=None if diagnostic else args.data / 'last-profile.txt')

    return export_now


def print_export_summary(report, command=None):
    from proxy_workbench.proxies.checks.engine import tr

    print(tr(f'Проверено {report["checked"]}/{report["scope_candidates"]}; '
             f'подходят {report["passed"]}; сохранено {report["exported"]}',
             f'Checked {report["checked"]}/{report["scope_candidates"]}; '
             f'matching {report["passed"]}; saved {report["exported"]}'), flush=True)
    if command == 'scan' and not report['scope_candidates']:
        print(tr('Проверять нечего: scan берёт адреса, собранные раньше. Свой список проверит команда run --no-sources --input ФАЙЛ.',
                 'Nothing to check: scan takes the addresses collected earlier. To check your own list, use run --no-sources --input FILE.'),
              file=sys.stderr, flush=True)


def print_proxies(args, countries):
    """Working proxies from the latest export for shell scripts; like serve, no data lock."""
    from proxy_workbench.web.api import server as api
    from proxy_workbench.proxies.checks.engine import country_criterion, filter_by_country, geoip, tr

    rows, _ = api.Exports(args.data / 'exports').load()
    query = {
        'protocol': args.protocol, 'countries': (), 'anonymity': args.min_anonymity,
        'max_latency': args.max_latency, 'min_mbps': 0, 'hosting': '0' if args.no_hosting else '',
    }
    selected = api.select(rows, query)
    exclude = geoip.parse_countries(args.country_exclude or '')
    if countries or exclude:
        selected = list(filter_by_country(selected, country_criterion(
            countries, exclude, args.country_basis, args.country_unknown)).kept)
    if args.random:
        random.shuffle(selected)
    if args.top:
        selected = selected[:args.top]
    if not selected:
        print(tr('Нет подходящих прокси: запустите проверку или ослабьте фильтры.',
                 'No matching proxies: run a check or relax the filters.'), file=sys.stderr)
        return 1
    if args.json or args.format == 'json':
        print(json.dumps(selected, ensure_ascii=False, indent=1))
    else:
        for row in selected:
            print(row['proxy'] if args.format == 'txt' else row['proxy'].partition('://')[2])
    return 0
