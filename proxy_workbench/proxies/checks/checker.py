"""One-command proxy list checker: alive, country, speed and site-forgery check.

Usage:
    python -m proxy_workbench.proxies.checks.checker [PROXY_OR_FILE ...]
    cat list.txt | python -m proxy_workbench.proxies.checks.checker --alive-only
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import errno
import io
import json
import math
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from proxy_workbench.base import paths
from proxy_workbench.base.i18n import tr
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.export import service as export_service

DEFAULT_URL = 'https://example.com/'
CSV_FIELDS = ('proxy', 'alive', 'country', 'latency_ms', 'mbps', 'forged', 'errors')
_DETECT_SCHEMES = ('http', 'socks5', 'socks4')


def _bounded_lines(stream, *, max_bytes: int, max_line_bytes: int, max_candidates: int, _state=None):
    """Read raw lines with strict byte, line and candidate limits."""
    state = _state if _state is not None else {'remaining': max_bytes, 'count': 0}
    first = True
    while True:
        remaining = state['remaining']
        limit = line_cap = min(max_line_bytes, remaining)
        if limit <= 0:
            if stream.read(1):
                raise ValueError('input size')
            break
        raw = stream.readline(line_cap + 1)
        if not raw:
            break
        if len(raw) > remaining or len(raw) > max_line_bytes:
            raise ValueError('input size')
        text = raw.decode('utf-8-sig' if first else 'utf-8', errors='strict')
        first = False
        state['remaining'] -= len(raw)
        value = engine._local_address(text)
        if not value:
            continue
        state['count'] += 1
        if state['count'] > max_candidates:
            raise ValueError('input count')
        yield value


def _read_inputs(items, input_files, *, max_bytes, max_line_bytes, max_candidates):
    """Collect candidate lines from positional args, --input files, or stdin."""
    state = {'remaining': max_bytes, 'count': 0}
    if not items and not input_files:
        yield from _bounded_lines(
            sys.stdin.buffer, max_bytes=max_bytes, max_line_bytes=max_line_bytes,
            max_candidates=max_candidates, _state=state,
        )
        return
    for item in items:
        candidate = Path(item)
        if candidate.is_file():
            with candidate.open('rb') as stream:
                yield from _bounded_lines(
                    stream, max_bytes=max_bytes, max_line_bytes=max_line_bytes,
                    max_candidates=max_candidates, _state=state,
                )
        else:
            # Every address has a port. Anything else can only be the name of a file.
            if '://' not in item and not re.search(r':\d', item):
                raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), item)
            raw_size = len(item.encode('utf-8'))
            if raw_size > max_line_bytes or raw_size > state['remaining']:
                raise ValueError('input size')
            state['remaining'] -= raw_size
            value = engine._local_address(item)
            if value:
                state['count'] += 1
                if state['count'] > max_candidates:
                    raise ValueError('input count')
                yield value
    for filename in input_files:
        if filename == '-':
            yield from _bounded_lines(
                sys.stdin.buffer, max_bytes=max_bytes, max_line_bytes=max_line_bytes,
                max_candidates=max_candidates, _state=state,
            )
            continue
        with Path(filename).open('rb') as stream:
            yield from _bounded_lines(
                stream, max_bytes=max_bytes, max_line_bytes=max_line_bytes,
                max_candidates=max_candidates, _state=state,
            )


def _normalize_candidates(raw_values, *, allow_private: bool, detect_protocols: bool, max_candidates=None):
    """Return (unique_canonical_list, invalid_count, duplicate_count)."""
    normalizer = engine._local_normalizer(allow_private, cache_canonical=False)
    seen = {}
    bad = duplicates = 0
    for raw in raw_values:
        if detect_protocols and '://' not in raw:
            expanded = [normalizer(f'{scheme}://{raw}') for scheme in _DETECT_SCHEMES]
            valid = [item for item in expanded if item]
            if not valid:
                bad += 1
                continue
            for proxy in valid:
                if proxy in seen:
                    duplicates += 1
                else:
                    if max_candidates is not None and len(seen) >= max_candidates:
                        raise ValueError('input count')
                    seen[proxy] = None
            continue
        proxy = normalizer(raw)
        if not proxy:
            bad += 1
        elif proxy in seen:
            duplicates += 1
        else:
            if max_candidates is not None and len(seen) >= max_candidates:
                raise ValueError('input count')
            seen[proxy] = None
    return list(seen), bad, duplicates


def _load_country_db(data_dir: Path | None):
    if data_dir is None:
        return None
    try:
        return geoip.CountryDB.load_optional(geoip.default_path(data_dir))
    except (OSError, ValueError):
        return None


def _validate_options(*, timeout, workers, rate, max_per_host, max_latency, deadline):
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('timeout must be > 0')
    if type(workers) is not int or workers < 1:
        raise ValueError('workers must be >= 1')
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate <= 0:
        raise ValueError('rate must be > 0')
    if type(max_per_host) is not int or max_per_host < 1:
        raise ValueError('max_per_host must be >= 1')
    if isinstance(max_latency, bool) or not isinstance(max_latency, (int, float)) or not math.isfinite(max_latency) or max_latency < 0:
        raise ValueError('max_latency must be >= 0')
    if isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline) or deadline < 0:
        raise ValueError('deadline must be >= 0')


def _build_args(ns):
    """Build a real CLI options namespace via engine.parser() so defaults stay in sync."""
    parsed = engine.parser().parse_args([
        'test',
        '--data', str(ns.data),
        '--url', str(ns.url),
    ])
    parsed.timeout = ns.timeout
    parsed.attempts = 1
    parsed.min_success = 1.0
    parsed.max_latency = ns.max_latency
    parsed.workers = ns.workers
    parsed.rate = ns.rate
    parsed.max_per_host = ns.max_per_host
    parsed.min_host_interval = 0.0
    parsed.deadline = ns.deadline
    parsed.passed_only = False
    parsed.json = True
    parsed.format = 'json'
    parsed.speedtest_url = ns.speedtest_url or (str(ns.url) if ns.speedtest else None)
    parsed.check_certificates = not ns.no_cert_check
    parsed.allow_private_endpoints = ns.allow_private_endpoints
    parsed.fail_fast = False
    return parsed


def _enrich_item(row: dict, country_db) -> dict:
    """Attach country, speed and explicit forgery flag; never count forged as alive."""
    proxy = str(row.get('proxy') or '')
    errors = list(row.get('errors') or ())
    warnings = list(row.get('warnings') or ())
    cert_forged = (
        'TLS_CERT_FORGED' in errors
        or 'TLS_CERT_FORGED' in warnings
        or row.get('cert_warning') == 'TLS_CERT_FORGED'
        or row.get('cert_check') == 'forged'
    )
    if cert_forged and 'TLS_CERT_FORGED' not in errors:
        errors.append('TLS_CERT_FORGED')
    forged = cert_forged or (row.get('reference_state') == 'changed')
    alive = bool(row.get('ok')) and not forged
    country = ''
    if country_db is not None and proxy:
        country = country_db.country_of(proxy) or ''
    speed = row.get('speed') if isinstance(row.get('speed'), dict) else {}
    mbps = row.get('mbps')
    if mbps is None and 'mbps' in speed:
        mbps = speed.get('mbps')
    return {
        'proxy': proxy,
        'alive': alive,
        'country': country,
        'latency_ms': row.get('latency_ms'),
        'mbps': mbps,
        'forged': forged,
        'errors': errors,
        # A plain SOCKS4 proxy takes no site names, so its certificates stay unknown.
        **({'cert_check': 'not_compared'} if row.get('cert_check') == 'not_compared' else {}),
    }


def _format_table(report: dict) -> str:
    lines = []
    for item in report['items']:
        label = 'FORGED' if item['forged'] else ('ALIVE ' if item['alive'] else 'FAIL  ')
        country = item['country'] or '--'
        latency = f"{item['latency_ms']:.0f} ms" if isinstance(item['latency_ms'], (int, float)) else '-'
        speed = f"{item['mbps']:.2f} Mbit/s" if isinstance(item['mbps'], (int, float)) else '-'
        notes = list(item['errors'])
        if item.get('cert_check') == 'not_compared':
            notes.append(tr('сертификаты не сверены', 'certificates not compared'))
        tail = ', '.join(notes)
        row = f"{label} {item['proxy']}  {country}  {latency}  {speed}"
        if tail:
            row += f'  {tail}'
        lines.append(row)
    summary = (
        f"total={report['total']} alive={report['alive']} "
        f"forged={report['forged']} failed={report['failed']}"
    )
    if report['invalid']:
        summary += f" invalid={report['invalid']}"
    if report['duplicates']:
        summary += f" duplicates={report['duplicates']}"
    lines.append(summary)
    return '\n'.join(lines) + '\n'


def _format_csv(items) -> str:
    buf = io.StringIO(newline='')
    writer = csv.writer(buf)
    writer.writerow(CSV_FIELDS)
    for item in items:
        row = [
            item['proxy'],
            item['alive'],
            item['country'],
            '' if item['latency_ms'] is None else item['latency_ms'],
            '' if item['mbps'] is None else item['mbps'],
            item['forged'],
            ','.join(item['errors']),
        ]
        writer.writerow([export_service._csv_safe(value) for value in row])
    return buf.getvalue()


def check_list(raw_values, *, url=DEFAULT_URL, data=None, speedtest=False, speedtest_url=None,
               timeout=10.0, workers=32, rate=20.0, max_per_host=1, max_latency=0.0, deadline=0.0,
               detect_protocols=True, allow_private_endpoints=False, alive_only=False,
               no_cert_check=False, max_candidates=None, runner=None) -> dict:
    """Run one bounded check over candidate strings and return a structured report."""
    _validate_options(
        timeout=timeout, workers=workers, rate=rate,
        max_per_host=max_per_host, max_latency=max_latency, deadline=deadline,
    )
    cap = engine.DEFAULT_SOURCE_MAX_CANDIDATES if max_candidates is None else max_candidates
    proxies, invalid, duplicates = _normalize_candidates(
        raw_values, allow_private=allow_private_endpoints, detect_protocols=detect_protocols,
        max_candidates=cap,
    )
    if not proxies:
        raise ValueError('NO_VALID_ADDRESSES')
    data_dir = Path(data) if data is not None else paths.default_data()
    ns = SimpleNamespace(
        data=data_dir, url=url, speedtest=speedtest, speedtest_url=speedtest_url,
        timeout=timeout, workers=workers, rate=rate, max_per_host=max_per_host,
        max_latency=max_latency, deadline=deadline, no_cert_check=no_cert_check,
        allow_private_endpoints=allow_private_endpoints,
    )
    check_args = _build_args(ns)
    denylist = engine.load_local_denylist(data_dir, None)
    config = engine.target_config(check_args, denylist=denylist)
    check_fn = runner or engine._direct_checks
    raw_report = asyncio.run(check_fn(proxies, config, check_args, denylist=denylist))
    country_db = _load_country_db(data_dir)
    all_items = [_enrich_item(row, country_db) for row in raw_report['items']]
    alive = sum(item['alive'] for item in all_items)
    forged = sum(item['forged'] for item in all_items)
    failed = len(all_items) - alive - forged
    shown = [item for item in all_items if item['alive']] if alive_only else all_items
    return {
        'total': len(all_items),
        'alive': alive,
        'forged': forged,
        'failed': failed,
        'invalid': invalid,
        'duplicates': duplicates,
        'items': shown,
    }


def _parser():
    p = argparse.ArgumentParser(
        prog='python -m proxy_workbench.proxies.checks.checker',
        description=tr(
            'Одна команда для проверки списка прокси: живые, страна, скорость и подмена сайтов.',
            'One-command proxy list checker: alive, country, speed and site forgery.',
        ),
    )
    p.add_argument('items', nargs='*', metavar='PROXY_OR_FILE',
                   help=tr('адреса прокси или пути к файлам', 'proxy addresses or file paths'))
    p.add_argument('--input', action='append', default=[], metavar='FILE',
                   help=tr('файл со списком прокси ("-" для stdin)', 'proxy list file ("-" for stdin)'))
    p.add_argument('--url', default=DEFAULT_URL,
                   help=tr('адрес проверочного сайта', 'target URL to check'))
    p.add_argument('--data', type=Path, default=paths.default_data(),
                   help=tr('папка данных (для базы стран)', 'data folder (for country database)'))
    p.add_argument('--detect-protocols', dest='detect_protocols', action='store_true', default=True,
                   help=tr('пробовать HTTP, SOCKS5 и SOCKS4 для строк без схемы', 'try HTTP, SOCKS5 and SOCKS4 for bare host:port'))
    p.add_argument('--no-detect-protocols', dest='detect_protocols', action='store_false',
                   help=tr('не подбирать схему для строк без протокола', 'do not expand bare host:port lines'))
    p.add_argument('--speedtest', action='store_true',
                   help=tr('измерить скорость загрузки', 'measure download speed'))
    p.add_argument('--speedtest-url', default=None,
                   help=tr('адрес файла для замера скорости', 'URL used for download speed test'))
    p.add_argument('--timeout', type=float, default=10.0,
                   help=tr('таймаут запроса, секунд', 'request timeout, seconds'))
    p.add_argument('--workers', type=int, default=32,
                   help=tr('число одновременных проверок', 'concurrent checks'))
    p.add_argument('--rate', type=float, default=20.0,
                   help=tr('предел запусков проверок в секунду', 'max check starts per second'))
    p.add_argument('--max-latency', type=float, default=0.0,
                   help=tr('предел задержки, мс', 'maximum latency, ms'))
    p.add_argument('--deadline', type=float, default=0.0,
                   help=tr('общий предел времени, секунд', 'overall deadline, seconds'))
    p.add_argument('--alive-only', action='store_true',
                   help=tr('вывести только живые (без подмен)', 'print only alive proxies (excludes forged)'))
    p.add_argument('--format', choices=('table', 'json', 'csv', 'txt', 'html'), default='table',
                   help=tr('формат вывода', 'output format'))
    p.add_argument('--lang', choices=('en', 'ru'), default='en',
                   help=tr('язык отчёта HTML', 'language for HTML report'))
    p.add_argument('--include-addresses', action='store_true',
                   help=tr('показывать публичные адреса прокси в HTML-отчёте', 'include public global proxy addresses in HTML report'))
    p.add_argument('--allow-private-endpoints', action='store_true',
                   help=tr('разрешить локальные адреса (для тестов)', 'allow loopback/private endpoints (for tests)'))
    p.add_argument('--no-cert-check', action='store_true',
                   help=tr('не выполнять проверку подмены сертификатов', 'skip TLS forgery check'))
    return p


def _explain(exc):
    """Our own codes in words; everything else already says what is wrong."""
    if isinstance(exc, UnicodeError):
        return tr('файл не в кодировке UTF-8. Сохраните его как обычный текст UTF-8.',
                  'the file is not UTF-8. Save it as plain UTF-8 text.')
    return {
        'NO_VALID_ADDRESSES': tr('нет ни одного адреса вида host:port. Передайте адреса, файл или --input.',
                                 'no address of the form host:port. Supply addresses, a file or --input.'),
        'input size': tr(f'список больше {engine.DEFAULT_SOURCE_MAX_BYTES // 1024 ** 2} МиБ или строка длиннее '
                         f'{engine.DEFAULT_SOURCE_MAX_LINE_BYTES // 1024} КиБ. Разделите его на части.',
                         f'the list is larger than {engine.DEFAULT_SOURCE_MAX_BYTES // 1024 ** 2} MiB or a line is longer '
                         f'than {engine.DEFAULT_SOURCE_MAX_LINE_BYTES // 1024} KiB. Split it into parts.'),
        'input count': tr(f'больше {engine.DEFAULT_SOURCE_MAX_CANDIDATES} адресов (строка без протокола считается '
                          'трижды). Разделите список на части.',
                          f'more than {engine.DEFAULT_SOURCE_MAX_CANDIDATES} addresses (a line without a scheme counts '
                          'three times). Split the list into parts.'),
    }.get(str(exc), exc)


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        raw_values = list(_read_inputs(
            args.items, args.input,
            max_bytes=engine.DEFAULT_SOURCE_MAX_BYTES,
            max_line_bytes=engine.DEFAULT_SOURCE_MAX_LINE_BYTES,
            max_candidates=engine.DEFAULT_SOURCE_MAX_CANDIDATES,
        ))
        report = check_list(
            raw_values,
            url=args.url,
            data=args.data,
            speedtest=args.speedtest,
            speedtest_url=args.speedtest_url,
            timeout=args.timeout,
            workers=args.workers,
            rate=args.rate,
            max_latency=args.max_latency,
            deadline=args.deadline,
            detect_protocols=args.detect_protocols,
            allow_private_endpoints=args.allow_private_endpoints,
            alive_only=args.alive_only,
            no_cert_check=args.no_cert_check,
        )
    except (OSError, ValueError, engine._PublicRefusal) as exc:
        reason = _explain(exc)
        print(tr(f'Ошибка ввода: {reason}', f'Input error: {reason}'), file=sys.stderr)
        return 2
    if args.format == 'json':
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    elif args.format == 'csv':
        sys.stdout.write(_format_csv(report['items']))
    elif args.format == 'txt':
        sys.stdout.write(''.join(f"{item['proxy']}\n" for item in report['items']))
    elif args.format == 'html':
        from proxy_workbench.proxies.providers import seller_report
        sys.stdout.write(seller_report.render_check_report_html(
            report,
            lang=args.lang,
            include_addresses=args.include_addresses,
        ))
    else:
        sys.stdout.write(_format_table(report))
    return 0 if report['alive'] > 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
