"""Record or repeat a signed GET through Desktop, or review and replay private HARs offline."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import ctypes
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys

import httpx

from proxy_workbench.base.paths import snapshot_time_ns
from .regions import har_report_compare
from . import owner_fetch, owner_fetch_har, owner_fetch_receipts, web_bot_keys
from . import owner_fetch_har_series as series
from proxy_workbench.base.route_policy import unique_fields


REPLAY_URL = series.REPLAY_URL


class _Error(Exception):
    """Only fixed messages may reach the console."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Error('invalid arguments, see owner-har --help')


class _Selection(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise _Error('choose only one recording and one entry to repeat')
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(prog='proxy-workbench owner-har', description=__doc__, allow_abbrev=False,
                     epilog='For live GETs, set PROXY_WORKBENCH_FETCH_URL and PROXY_WORKBENCH_FETCH_GROUP as on Desktop.')
    parser.add_argument('--port', type=int, help='trusted Desktop GUI port on 127.0.0.1, except offline review')
    parser.add_argument('--header-file', help='private fetch.header file (mode 0600), except offline review')
    parser.add_argument('--save-receipt', metavar='FILE', action=_Selection,
                        help='save a private review receipt with --save-session or --report-unavailable')
    parser.add_argument('--review-session', metavar='FILE', nargs='+', action=_Selection,
                        help='offline only, check private receipts from the first request in order')
    parser.add_argument('--diagnostics', action='store_true',
                        help='record one GET or refused CONNECT with observation time and normalized Retry-After')
    monitor = parser.add_mutually_exclusive_group()
    monitor.add_argument('--monitor', action='store_true',
                         help='journal this diagnostic or pinned JSON GET on Desktop, optional --output for this row')
    monitor.add_argument('--export-monitor', action='store_true',
                         help='save the Desktop journal to --output without a GET, add --fixture-sha256 for JSON')
    monitor.add_argument('--clear-monitor', action='store_true',
                         help='discard the diagnostic journal, or the JSON journal with --fixture-sha256, without a GET')
    parser.add_argument('--review-failures', metavar='HAR', nargs='+', action=_Selection,
                        help='offline only, review a journal or ordered diagnostic HARs and estimate the longest wait')
    parser.add_argument('--series-before', metavar='HAR', nargs='+', action=_Selection,
                        help='offline baseline, one timeline, one journal or ordered diagnostic HARs, with --series-after')
    parser.add_argument('--series-after', metavar='HAR', nargs='+', action=_Selection,
                        help='offline later series of the same kind and scope, with --series-before')
    parser.add_argument('--max-success-drop-pp', metavar='N', action=_Selection,
                        help='allowed drop in success rate for series, in percentage points (default 0)')
    parser.add_argument('--max-median-rise-ms', metavar='N', action=_Selection,
                        help='allowed increase in median successful transfer time for series, in ms (default 0)')
    parser.add_argument('--preset', help='named preset configured on Desktop')
    parser.add_argument('--country', help='two-letter uppercase group filter, if set')
    parser.add_argument('--output', help='new private HAR, or a new private response body for offline replay')
    parser.add_argument('--save-session', metavar='FILE', action=_Selection,
                        help='save a new private session file alongside one successful HAR')
    parser.add_argument('--session-file', metavar='FILE', action=_Selection,
                        help='read latest delivery locally, or continue with --save-session and a GET')
    parser.add_argument('--include-upstream', action='store_true',
                        help='print the private upstream address for this exact saved delivery, no new GET')
    parser.add_argument('--remember-exit-ip', action='store_true',
                        help='keep the IP reported by your service in memory for a saved session delivery')
    parser.add_argument('--include-exit-ip', action='store_true',
                        help='print the IP reported by your service for this exact saved delivery')
    parser.add_argument('--report-refused', action='store_true',
                        help='pause this proxy for the approved service using the latest saved delivery')
    parser.add_argument('--report-unavailable', action='store_true',
                        help='pause the service for the latest delivery in --session-file, without a GET')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--before', help='compare with an earlier private HAR after the GET')
    source.add_argument('--repeat', metavar='HAR', action=_Selection,
                        help='require a matching private HAR scope before the GET')
    source.add_argument('--fixture-sha256', action=_Selection, metavar='HEX',
                        help='save selected headers and verified test JSON for this one GET')
    parser.add_argument('--fixture-before', nargs=2, metavar=('HAR', 'SHA256'), action=_Selection,
                        help='compare verified test fields with an earlier private fixture and its approved pin')
    parser.add_argument('--fixture-after', nargs=2, metavar=('HAR', 'SHA256'), action=_Selection,
                        help='offline only, compare two pinned samples or two pinned journals with --fixture-before')
    journal = parser.add_mutually_exclusive_group()
    journal.add_argument('--fixture-log', action='store_true',
                         help='start a private HAR of verified GETs with --fixture-sha256')
    journal.add_argument('--append-fixture', metavar='HAR', action=_Selection,
                         help='add one pinned GET to a fixture log in a new file')
    journal.add_argument('--repeat-fixture', metavar='HAR', action=_Selection,
                         help='repeat one fixture log entry with --entry and --fixture-sha256 in a new file')
    parser.add_argument('--text-sha256', action=_Selection, metavar='HEX',
                        help='approve test text for a group comparison or exchange operation')
    parser.add_argument('--exchange', action='store_true',
                        help='record one pinned GET with a private tunnel tag and redaction details')
    parser.add_argument('--review-exchange', nargs=2, metavar=('HAR', 'HAR_SHA256'), action=_Selection,
                        help='offline only, inspect one exchange with its file digest and approved body pin')
    parser.add_argument('--replay-exchange', nargs=2, metavar=('HAR', 'HAR_SHA256'), action=_Selection,
                        help='offline only, replay one pinned exchange to --output with --confirm-replay')
    parser.add_argument('--replay-series', nargs=4, action='append',
                        metavar=('HAR', 'HAR_SHA256', 'FORMAT', 'BODY_SHA256'),
                        help='offline only, repeat for 2 to 32 exchanges (json or text), '
                             'use --confirm-replay with --entry N --output FILE or --replay-all')
    parser.add_argument('--save-manifest', metavar='FILE', action=_Selection,
                        help='verify --replay-series and save a new private JSON manifest beside the HARs, '
                             'offline on POSIX or Windows')
    parser.add_argument('--replay-manifest', nargs=2, metavar=('FILE', 'MANIFEST_SHA256'), action=_Selection,
                        help='verify a saved series with its separately approved digest, --replay-all --confirm-replay')
    parser.add_argument('--replay-all', action='store_true',
                        help='run the full verified --replay-series offline and print a body-free report. '
                             'Also accepts --replay-series HAR HAR_SHA256 diagnostic - for a status only')
    parser.add_argument('--confirm-replay', action='store_true',
                        help='authorize one offline replay of the approved selection')
    parser.add_argument('--compare-group', metavar='ID', action=_Selection,
                        help='record the primary group, or with --repeat test the separately approved group once')
    parser.add_argument('--entry', type=int, metavar='N', action=_Selection,
                        help='select one timeline, fixture log or replay series entry, numbered from 1')
    parser.add_argument('--timeline', action='store_true',
                        help='save local UTC start times and extend the timeline from --before in a new file')
    parser.add_argument('--confirm-get', action='store_true',
                        help='authorize a single signed GET to your configured page')
    return parser


def _request(args):
    if not args.confirm_get or not args.preset or not (args.output or args.monitor):
        raise _Error('recording requires --confirm-get, --preset and either --output or --monitor')
    url = os.getenv('PROXY_WORKBENCH_FETCH_URL', '')
    group = os.getenv('PROXY_WORKBENCH_FETCH_GROUP', '')
    if (not 1 <= args.port <= 65535 or not owner_fetch._LABEL.fullmatch(args.preset)
            or args.country is not None and not re.fullmatch('[A-Z]{2}', args.country)):
        raise _Error('check the GUI port, preset name and country filter')
    if not owner_fetch._GROUP.fullmatch(group):
        raise _Error('check PROXY_WORKBENCH_FETCH_GROUP')
    try:
        if '?' in url or len(url) > 2048:
            raise ValueError
        owner_fetch._target(url)
    except ValueError:
        raise _Error('check PROXY_WORKBENCH_FETCH_URL') from None
    body = dict(url=url, group=group, preset=args.preset, record_har=True, retries=0)
    if args.exchange:
        body.update(har_exchange=True, confirm_get=True)
    if args.diagnostics:
        body['har_diagnostics'] = True
    if args.monitor:
        body['har_monitor'] = 'append'
    if args.fixture_sha256 is not None:
        if (args.compare_group is not None or args.timeline
                or not re.fullmatch('[0-9a-f]{64}', args.fixture_sha256)):
            raise _Error('use --fixture-sha256 with one recording and 64 lowercase hex characters')
        body['fixture_sha256'] = args.fixture_sha256
    if args.compare_group is not None:
        if (not owner_fetch._GROUP.fullmatch(args.compare_group) or args.compare_group == group
                or args.before is not None or args.timeline or args.entry is not None):
            raise _Error('use a distinct --compare-group with a single recording or --repeat')
        body['compare_group'] = args.compare_group
    if args.text_sha256 is not None:
        if not (args.exchange or args.compare_group) or not re.fullmatch('[a-f0-9]{64}', args.text_sha256):
            raise _Error('use --text-sha256 with --compare-group or --exchange and 64 lowercase hex characters')
        body['text_sha256'] = args.text_sha256
    if args.country:
        body['country'] = args.country
    return body


def _read(path, limit=owner_fetch_har.MAX_HAR_BYTES):
    with web_bot_keys._parent(path) as (parent, name):
        return _read_at(parent, name, limit)


def _read_at(parent, name, limit):
    # Keep the key reader's 0600 and single-link rules but allow longer timelines.
    def snapshot(info):
        web_bot_keys._private_file(info)
        if not 0 < info.st_size <= limit:
            raise ValueError
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, snapshot_time_ns(info)

    before = snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, 'rb') as stream:
        if snapshot(os.fstat(fd)) != before:
            raise ValueError
        data = stream.read(limit + 1)
        if (len(data) != before[2]
                or snapshot(os.fstat(fd)) != before
                or snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False)) != before):
            raise ValueError
        return data


def _header_token(path):
    try:
        header = _read(path)
        match = re.fullmatch(rb'X-Workbench-Fetch-Token: (pwb_fetch_[0-9a-f]{64})\n?', header)
        if not match:
            raise ValueError
    except (OSError, ValueError):
        raise _Error('check the private 0600 fetch header file') from None
    return match[1].decode('ascii')


def _monitor_limit(pin):
    return owner_fetch_har.MAX_FIXTURE_ENTRIES if pin is not None else owner_fetch_har.MAX_TIMELINE_ENTRIES


def _post(port, token, body):
    headers = {'X-Workbench-Fetch-Token': token, 'Accept-Encoding': 'identity'}
    url = f'http://127.0.0.1:{port}/api/fetch'
    limit = owner_fetch_har.MAX_HAR_BYTES
    if body.get('har_monitor') == 'export':
        limit *= _monitor_limit(body.get('fixture_sha256'))
    with httpx.stream('POST', url, headers=headers, json=body, timeout=15,
                      trust_env=False, follow_redirects=False) as response:
        delay = response.headers.get('retry-after')
        if delay is not None:
            if not re.fullmatch('[1-9][0-9]{0,11}', delay):
                raise _Error('invalid Desktop pause, stop requests and check the service')
            print(f'Retry-After: {delay} seconds', file=sys.stderr)
        if response.status_code != 200:
            reason = {
                400: 'check the request settings', 403: 'check the capability, scope, preset and HAR permission',
                404: 'signed fetch is disabled', 409: 'check the running group, filter and pending requests',
                429: 'service paused, wait for the full Retry-After before a new manual request',
                502: 'check the transfer and HAR storage',
                503: 'stop requests and check the signing key and pause storage before resuming',
                504: 'transfer timed out',
            }.get(response.status_code, 'unexpected Desktop response')
            if response.status_code == 503 and delay:
                reason = ('pause storage error, the request may have reached the service. '
                          'Check disk space and permissions and wait the full Retry-After even after restart')
            if response.status_code == 502 and ('fixture_sha256' in body or 'text_sha256' in body):
                reason = 'check transfer, fixture consent, headers, body and SHA-256'
            if response.status_code == 403 and 'har_monitor' in body:
                reason = 'check access, HAR and monitor permission, matching scope and journal capacity or contents'
            if response.status_code == 403 and ('client_session' in body or 'save_session' in body):
                reason = 'check access, HAR and feedback permission, scope and session expiry or reuse'
            if body.get('include_exit_ip') and response.status_code in (403, 409):
                reason = ('check exit IP permission and current delivery' if response.status_code == 403
                          else 'no unambiguous service IP was retained for this delivery')
            if body.get('include_upstream') and response.status_code in (403, 409):
                reason = ('check upstream permission, session expiry and delivery ID' if response.status_code == 403
                          else 'no unambiguous upstream was recorded for this delivery')
            raise _Error(f'Desktop HTTP {response.status_code}, {reason}')
        if (response.headers.get('content-type', '').split(';')[0] != 'application/json'
                or response.headers.get('content-encoding', 'identity') != 'identity'):
            raise _Error('expected an uncompressed Desktop JSON response')
        raw = bytearray()
        for chunk in response.iter_raw():
            if len(raw) + len(chunk) > limit:
                raise _Error('Desktop recording too large')
            raw.extend(chunk)
        return raw, int(delay or 0)


def _sample(raw, *, timeline=False, entry=None, fixture_sha256=None, text_role=None, diagnostics=False, exchange=False):
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    if timeline:
        log = doc['log']
        if log['comment'] != owner_fetch_har.TIMELINE_COMMENT:
            raise ValueError
        # Validate all rows, even when comparing just one selected entry.
        har_report_compare.analyze(doc, 'timeline', {'owner.invalid'})
        if entry is not None and not 1 <= entry <= len(log['entries']):
            raise _Error('choose an existing timeline entry, numbered from 1')
        row = log['entries'][-1 if entry is None else entry - 1]
        sample = owner_fetch_har.timeline_sample(log, row)
    elif diagnostics:
        if doc['log']['comment'] != owner_fetch_har.DIAGNOSTIC_COMMENT:
            raise ValueError
        # analyze validates the entire diagnostic layout, including CONNECT.
        sample = doc
    else:
        owner_fetch_har.check_layout(doc, fixture_sha256=fixture_sha256, text_role=text_role, exchange=exchange)
        sample = doc
    return doc, har_report_compare.analyze(sample, 'recording', {'owner.invalid'})


def _read_fixture(source, *, offline=False):
    path, pin = source
    try:
        if not re.fullmatch('[0-9a-f]{64}', pin):
            raise ValueError
        limit = owner_fetch_har.MAX_HAR_BYTES
        raw = _read(path, limit * owner_fetch_har.MAX_FIXTURE_ENTRIES if offline else limit)
        return series.parse_fixture(raw, pin, offline=offline)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        raise _Error('expected a new private 0600 fixture recording with its approved SHA-256') from None


def _load_fixture_log(path, entry, body):
    records = []
    if path is not None:
        try:
            limit = owner_fetch_har.MAX_HAR_BYTES * owner_fetch_har.MAX_FIXTURE_ENTRIES
            doc = json.loads(_read(path, limit).decode('utf-8'), object_pairs_hook=unique_fields)
            records = owner_fetch_har.unpack_fixture_log(doc)
            for sample, _ in records:
                har_report_compare.analyze(sample, 'recording', {'owner.invalid'})
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            raise _Error('expected a private 0600 fixture log with room for another entry') from None
    if entry is not None:
        if not 1 <= entry <= len(records):
            raise _Error('choose an existing fixture log entry, numbered from 1')
        body['repeat_entry'] = entry
    body['fixture_log'] = owner_fetch_har.fixture_proofs(records)
    return records


def _fixture_report(before, after):
    try:
        if type(before) is list or type(after) is list:
            if type(before) is not list or type(after) is not list:
                raise ValueError
            return series.compare_fixture_logs(before, after)
        return owner_fetch_har.compare_fixtures(before, after)
    except (ValueError, KeyError):
        raise _Error('use two distinct fixture recordings with matching page, group, signer and preset') from None


def _summary(item):
    return dict(result=item['_result'], status=item['response']['status'],
                received_bytes=item['response']['_receivedBytes'], time_ms=item['time'],
                **owner_fetch_har.response_sizes(item['response']))


def _group_comparison(first, second):
    primary = dict(_summary(first), wait_ms=first['timings']['wait'])
    comparison = dict(_summary(second), wait_ms=second['timings']['wait'])
    return dict(primary=primary, comparison=comparison,
                delta_ms=round(comparison['time_ms'] - primary['time_ms'], 3),
                wait_delta_ms=round(comparison['wait_ms'] - primary['wait_ms'], 3))


def _session_file(path):
    try:
        pair = json.loads(_read(path, 256).decode('ascii'), object_pairs_hook=unique_fields)
        if (type(pair) is dict and set(pair) == {'client_session', 'delivery_id'}
                and re.fullmatch('[a-f0-9]{64}', pair['client_session']) and owner_fetch._valid_delivery(pair)):
            return pair
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    raise _Error('check the private 0600 session file')


def _public_card(card):
    fields = {'delivery_id', 'listener_tag', 'status', 'bytes', 'expires_in'}
    if 'exit_tag' in card:
        fields.update(('exit_tag', 'exit_tag_source'))
        if (card['exit_tag_source'] != owner_fetch._IP_SOURCE
                or not re.fullmatch('[0-9a-f]{32}', card['exit_tag'])):
            raise ValueError
    if (type(card) is not dict or set(card) != fields or not owner_fetch._valid_delivery(card)
            or not re.fullmatch('[0-9a-f]{32}', card['listener_tag'])
            or type(card['status']) is not int or not 200 <= card['status'] < 300
            or type(card['bytes']) is not int or not 0 <= card['bytes'] <= owner_fetch.MAX_BODY
            or type(card['expires_in']) is not int or not 1 <= card['expires_in'] <= owner_fetch._RECEIPT_TTL):
        raise ValueError
    return {k: v for k, v in card.items() if k != 'delivery_id'}


def _checked_endpoint(row):
    """Never copy unvalidated fields, credentials or a mismatched ID into the terminal."""
    from proxy_workbench.base.storage import db
    from proxy_workbench.gateway import server as gateway

    if type(row) is not dict or set(row) != {'endpoint_id', 'protocol', 'host', 'port'}:
        raise ValueError
    scheme, host, port = row['protocol'], row['host'], row['port']
    if (type(scheme) is not str or scheme not in gateway.SUPPORTED or type(port) is not int
            or not 1 <= port <= 65535 or type(host) is not str or not 1 <= len(host) <= 253):
        raise ValueError
    authority = f'[{host}]' if ':' in host else host
    uri = f'{scheme}://{authority}:{port}'
    if gateway._relay_exit(uri) != uri or db.endpoint_id(uri) != row['endpoint_id']:
        raise ValueError
    return row


def _local(args, token, pair, receipt):
    body = dict(pair, feedback='unavailable') if args.report_unavailable else dict(client_session=pair['client_session'])
    if args.report_refused:
        body = dict(pair, feedback='refused', pause_upstream=True)
    elif args.include_upstream or args.include_exit_ip:
        body = dict(pair)
        if args.include_upstream:
            body['include_upstream'] = True
        if args.include_exit_ip:
            body['include_exit_ip'] = True
    try:
        raw, delay = _post(args.port, token, body)
        result = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if args.report_unavailable or args.report_refused:
            fields = {'paused', 'retry_after'}
            if args.report_refused:
                fields.add('scope')
                if type(result) is not dict or result.get('scope') != 'endpoint_service':
                    raise ValueError
            if (not delay or set(result) != fields or result['paused'] is not True
                    or type(result['retry_after']) is not int or not 300 <= result['retry_after'] < 10**12):
                raise ValueError
            report = result
        else:
            if args.include_upstream or args.include_exit_ip:
                if type(result) is not dict or result.get('delivery_id') != pair['delivery_id']:
                    raise ValueError
            if args.include_exit_ip:
                address = result.pop('exit_ip')
                if (type(address) is not str or '%' in address or str(ipaddress.ip_address(address)) != address
                        or result.pop('exit_ip_source') != owner_fetch._IP_SOURCE):
                    raise ValueError
            if args.include_upstream:
                endpoint = _checked_endpoint(result.pop('upstream'))
            report = _public_card(result)
            report['current'] = result['delivery_id'] == pair['delivery_id']
            if args.include_exit_ip:
                report.update(exit_ip=address, exit_ip_source=owner_fetch._IP_SOURCE)
            if args.include_upstream:
                report['upstream'] = endpoint
    except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, RecursionError):
        raise _Error('session operation failed, check Desktop and service pause') from None
    if receipt:
        try:
            owner_fetch_receipts.save(receipt, pair, None, 'unavailable', 0, 'unknown',
                                      max(delay, report['retry_after']))
        except (OSError, ValueError):
            raise _Error('report accepted, honor Retry-After. Could not save the receipt') from None
    print(json.dumps(report))
    return int(not report.get('current', True))


def _destination(stack, path):
    parent, name = stack.enter_context(web_bot_keys._parent(path))
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return parent, name
    raise _Error('choose a new --output, --save-session or --save-receipt file')


def _compare_series(args):
    allowed = {'series_before', 'series_after', 'max_success_drop_pp', 'max_median_rise_ms'}
    if (not args.series_before or not args.series_after or any(
            value is not None and value is not False for name, value in vars(args).items() if name not in allowed)):
        raise _Error('use --series-before and --series-after with optional series limits only')
    try:
        drop = series.limit(args.max_success_drop_pp, 100)
        rise = series.limit(args.max_median_rise_ms, 2**53 - 1)
    except ValueError:
        raise _Error('use nonnegative limits with up to three decimal places and at most 100 percentage points') from None
    try:
        report = series.compare(args.series_before, args.series_after, _read, drop, rise)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise _Error('check private 0600 timelines or diagnostic HARs, matching scope, duplicates and order') from None
    print(json.dumps(report, allow_nan=False))
    return int(report['review_required'])


def _monitor_control(args):
    allowed = {'port', 'header_file', 'export_monitor', 'clear_monitor', 'output', 'fixture_sha256'}
    group = os.getenv('PROXY_WORKBENCH_FETCH_GROUP', '')
    if (not args.header_file or not args.port or not 1 <= args.port <= 65535 or not owner_fetch._GROUP.fullmatch(group)
            or args.export_monitor != (args.output is not None)
            or any(value is not None and value is not False for key, value in vars(args).items() if key not in allowed)):
        raise _Error('check the group, use --port and --header-file with --export-monitor --output or --clear-monitor')
    body = dict(group=group, record_har=True, har_monitor='export' if args.export_monitor else 'clear')
    if args.fixture_sha256 is not None:
        if not re.fullmatch('[a-f0-9]{64}', args.fixture_sha256):
            raise _Error('use the approved SHA-256 with 64 lowercase hex characters')
        body['fixture_sha256'] = args.fixture_sha256
    token = _header_token(args.header_file)
    with ExitStack() as stack:
        if args.export_monitor:
            destination = _destination(stack, args.output)
        try:
            raw, delay = _post(args.port, token, body)
        except (httpx.HTTPError, OSError, ValueError):
            raise _Error('Desktop connection failed, check the journal before continuing') from None
        try:
            document = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
            if delay or type(document) is not dict:
                raise ValueError
            if args.clear_monitor:
                if (set(document) != {'cleared'} or type(document['cleared']) is not int
                        or not 0 <= document['cleared'] <= _monitor_limit(args.fixture_sha256)):
                    raise ValueError
                report = document
            else:
                if args.fixture_sha256 is not None:
                    series.fixture_samples(document, args.fixture_sha256)
                else:
                    series.review_monitor(document)
                report = dict(monitor_entries=len(document['log']['entries']))
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            raise _Error('invalid Desktop journal, check the Desktop version') from None
        if args.export_monitor:
            web_bot_keys._publish(*destination, json.dumps(document, allow_nan=False).encode('ascii'))
    print(json.dumps(report))
    return 0


def _review_recordings(paths):
    if len(paths) == 1:
        raw = _read(paths[0], owner_fetch_har.MAX_HAR_BYTES * owner_fetch_har.MAX_TIMELINE_ENTRIES)
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if doc['log']['comment'] == owner_fetch_har.MONITOR_COMMENT:
            return series.review_monitor(doc)
        if len(raw) > owner_fetch_har.MAX_HAR_BYTES:
            raise ValueError
        return owner_fetch_har.review_failures([_sample(raw, diagnostics=True)[0]])
    return owner_fetch_har.review_failures(_sample(_read(path), diagnostics=True)[0] for path in paths)


def _verified_exchange(path, har_sha256, fixture_sha256, text_sha256):
    if (fixture_sha256 is None) == (text_sha256 is None):
        raise ValueError('choose one approved body SHA-256')
    plain = text_sha256 is not None
    try:
        _, report = series.review_exchange(_read(path), har_sha256, text_sha256 if plain else fixture_sha256,
                                           plain=plain)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise ValueError('check the private 0600 exchange, original HAR digest and approved body SHA-256') from None
    return report


def replay_transport(path, har_sha256, *, fixture_sha256=None, text_sha256=None,
                     confirm_replay=False) -> httpx.MockTransport:
    """Build a one-use HTTPX transport for a bodyless GET to REPLAY_URL only.

    Supply the original exchange digest and one independently approved body
    digest. The first request consumes permission even if it is rejected.
    """
    if confirm_replay is not True:
        raise ValueError('confirm one offline replay')
    report = _verified_exchange(path, har_sha256, fixture_sha256, text_sha256)
    return series._replay_transport(report)


def _series_reports(items, *, diagnostics=False, read=None):
    if read is None:
        read = _read
    if type(items) not in (list, tuple) or not 2 <= len(items) <= owner_fetch_har.MAX_FIXTURE_ENTRIES:
        raise ValueError
    originals = []
    for item in items:
        if type(item) not in (list, tuple):
            raise ValueError
        path, digest, format_name, pin = item
        if diagnostics and format_name == 'diagnostic' and pin == '-':
            originals.append({'diagnostic': read(path), 'har_sha256': digest})
            continue
        field = {'json': 'fixture_sha256', 'text': 'text_sha256'}[format_name]
        originals.append({'har': read(path).decode('utf-8'), 'har_sha256': digest, field: pin})
    return series.review_exchange_series(originals, diagnostics=diagnostics)


def _approved_series(items, confirm_replay):
    if confirm_replay is not True:
        raise ValueError('confirm one offline replay of the series')
    try:
        return tuple(series._reply(report) for report in _series_reports(items, diagnostics=True))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError, NotImplementedError):
        raise ValueError('check each private recording, format and approved SHA-256 values') from None


def replay_series_transport(items, *, confirm_replay=False) -> httpx.MockTransport:
    """Verify all (path, HAR digest, format, body pin) rows before serving one ordered pass.

    Send bodyless GETs to REPLAY_URL. A request mismatch cancels the rest of the pass.
    """
    return series._series_transport(_approved_series(items, confirm_replay))


def _replay_exchange(args):
    if not args.confirm_replay or not args.output:
        raise _Error('offline replay requires --confirm-replay and a new --output file')
    selected = {}
    try:
        if args.replay_series is not None:
            if not 1 <= args.entry <= len(args.replay_series):
                raise ValueError
            report = _series_reports(args.replay_series)[args.entry - 1]
            selected.update(entry=args.entry, entries=len(args.replay_series), result=report['result'])
        else:
            report = _verified_exchange(*args.replay_exchange, args.fixture_sha256, args.text_sha256)
        with ExitStack() as stack:
            destination = _destination(stack, args.output)
            response = series.replay_once(series._replay_transport(report))
            content = report['response']['content']
            if (response.status_code != report['status'] or response.headers.get('content-type') != content['mimeType']
                    or response.content != content['text'].encode('ascii')):
                raise ValueError
            web_bot_keys._publish(*destination, response.content)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError, NotImplementedError, httpx.HTTPError):
        raise _Error('offline replay failed, check each private exchange, both SHA-256 values and output') from None
    print(json.dumps(dict(kind='offline_replay', status=response.status_code,
                          content_type=response.headers['content-type'], bytes=len(response.content),
                          body_sha256=hashlib.sha256(response.content).hexdigest(), **selected)))
    return 0


_HAR_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.har')
_MANIFEST_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.json')
_DIGEST = re.compile('[0-9a-f]{64}')
_MANIFEST_LIMIT = 12 * 1024


def _manifest_path(raw, pattern):
    if os.name == 'nt':
        from .owner_manifest_windows import local_path
        path = local_path(raw)
    else:
        if (not raw or not raw.isprintable() or raw.startswith('//') or '..' in Path(raw).parts
                or os.path.basename(raw) != Path(raw).name or any(char in raw for char in ':~$*?[]{}\\`')):
            raise ValueError
        path = Path(raw).absolute()
    if not pattern.fullmatch(path.name):
        raise ValueError
    return path


class _PosixManifest:
    def __init__(self, stack, path):
        self.parent, self.name = stack.enter_context(web_bot_keys._parent(path))
        self.inputs = {}
        self.check()

    def check(self):
        info = os.fstat(self.parent)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError
        for name, raw in self.inputs.items():
            if _read_at(self.parent, name, len(raw)) != raw:
                raise ValueError

    def read(self, name, limit):
        raw = _read_at(self.parent, name, limit)
        self.inputs[name] = raw
        return raw

    def publish(self, raw):
        web_bot_keys._publish(self.parent, self.name, raw)


def _new_manifest(target, items):
    if not 2 <= len(items) <= owner_fetch_har.MAX_FIXTURE_ENTRIES:
        raise ValueError
    entries = []
    for filename, digest, representation, pin in items:
        source = _manifest_path(filename, _HAR_NAME)
        # Compare spelling even where Windows path equality ignores case.
        if str(source.parent) != str(target.parent):
            raise ValueError
        entries.append(dict(name_sha256=hashlib.sha256(source.name.encode('ascii')).hexdigest(),
                            har_sha256=digest, format=representation, body_sha256=pin))
    return dict(schema=1, kind='owner_replay_manifest', entries=entries)


def _manifest_reports(files, manifest):
    if (type(manifest) is not dict or set(manifest) != {'schema', 'kind', 'entries'}
            or type(manifest['schema']) is not int or manifest['schema'] != 1
            or manifest['kind'] != 'owner_replay_manifest'):
        raise ValueError
    entries = manifest['entries']
    if type(entries) is not list or not 2 <= len(entries) <= owner_fetch_har.MAX_FIXTURE_ENTRIES:
        raise ValueError
    pending = set()
    for row in entries:
        if (type(row) is not dict or set(row) != {'name_sha256', 'har_sha256', 'format', 'body_sha256'}
                or not _DIGEST.fullmatch(row['name_sha256']) or row['name_sha256'] in pending
                or not _DIGEST.fullmatch(row['har_sha256'])
                or row['format'] not in ('json', 'text', 'diagnostic')
                or (row['body_sha256'] != '-' if row['format'] == 'diagnostic'
                    else not _DIGEST.fullmatch(row['body_sha256']))):
            raise ValueError
        pending.add(row['name_sha256'])

    # The manifest never supplies a path. Match exact names in the pinned
    # directory, then open only selected files, in approved playback order.
    names = {}
    with os.scandir(files.parent) as listing:
        for file in listing:
            if _HAR_NAME.fullmatch(file.name):
                key = hashlib.sha256(file.name.encode('ascii')).hexdigest()
                if key in pending:
                    names[key] = file.name
                    pending.remove(key)
                    if not pending:
                        break
    if pending:
        raise ValueError
    items = [(names[row['name_sha256']], row['har_sha256'], row['format'], row['body_sha256'])
             for row in entries]
    return _series_reports(items, diagnostics=True, read=lambda name: files.read(name, owner_fetch_har.MAX_HAR_BYTES))


def _manifest(args):
    saving = args.save_manifest is not None
    allowed = {'save_manifest', 'replay_series'} if saving else {'replay_manifest', 'replay_all', 'confirm_replay'}
    ready = args.replay_series if saving else args.replay_all and args.confirm_replay
    if (not ready
            or any(v is not None and v is not False for key, v in vars(args).items() if key not in allowed)):
        raise _Error('use --save-manifest with --replay-series only, '
                     'or --replay-manifest with --replay-all --confirm-replay only')
    try:
        if saving:
            target = _manifest_path(args.save_manifest, _MANIFEST_NAME)
            manifest = _new_manifest(target, args.replay_series)
        else:
            path, digest = args.replay_manifest
            if not _DIGEST.fullmatch(digest):
                raise ValueError
            target = _manifest_path(path, _MANIFEST_NAME)
        with ExitStack() as stack:
            if os.name == 'nt':
                from .owner_manifest_windows import WindowsManifest
                files = WindowsManifest(stack, target)
            else:
                files = _PosixManifest(stack, target)
            if not saving:
                raw = files.read(target.name, _MANIFEST_LIMIT)
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError
                manifest = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
            reports = _manifest_reports(files, manifest)
            files.check()
            if saving:
                raw = (json.dumps(manifest, separators=(',', ':')) + '\n').encode('ascii')
                files.publish(raw)
                result = dict(kind=manifest['kind'], entries=len(reports),
                              manifest_sha256=hashlib.sha256(raw).hexdigest())
            else:
                result = series._replay_all(tuple(series._reply(report) for report in reports))
                files.check()
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError, NotImplementedError,
            AttributeError, ctypes.ArgumentError, httpx.HTTPError):
        storage = 'fixed local drive and owner-only ACLs' if os.name == 'nt' else '0700 folder, 0600 files'
        raise _Error(f'offline manifest failed, check the {storage}, names and SHA-256 values') from None
    print(json.dumps(result, allow_nan=False))
    return 0


def _run(args):
    if args.save_manifest is not None or args.replay_manifest is not None:
        return _manifest(args)
    if args.replay_all:
        allowed = {'replay_series', 'replay_all', 'confirm_replay'}
        if (not args.replay_series or not args.confirm_replay or any(
                v is not None and v is not False for name, v in vars(args).items() if name not in allowed)):
            raise _Error('use --replay-all only with --replay-series and --confirm-replay')
        try:
            report = series._replay_all(_approved_series(args.replay_series, args.confirm_replay))
        except (ValueError, httpx.HTTPError):
            raise _Error('offline series replay failed, check each private recording, format and SHA-256 values') from None
        print(json.dumps(report, allow_nan=False))
        return 0
    if args.replay_series is not None:
        allowed = {'replay_series', 'entry', 'confirm_replay', 'output'}
        if args.entry is None or any(v is not None and v is not False
                                     for name, v in vars(args).items() if name not in allowed):
            raise _Error('use --replay-series only with --entry N --confirm-replay --output FILE')
        return _replay_exchange(args)
    if args.exchange or args.review_exchange is not None or args.replay_exchange is not None or args.confirm_replay:
        allowed = {'fixture_sha256', 'text_sha256'}
        if args.exchange:
            allowed.update(('exchange', 'port', 'header_file', 'preset', 'country', 'confirm_get', 'output'))
        elif args.replay_exchange is not None:
            allowed.update(('replay_exchange', 'confirm_replay', 'output'))
        else:
            allowed.add('review_exchange')
        if ((args.fixture_sha256 is None) == (args.text_sha256 is None)
                or any(v is not None and v is not False for name, v in vars(args).items() if name not in allowed)):
            raise _Error('use one exchange operation and exactly one of --fixture-sha256 or --text-sha256')
        if args.replay_exchange is not None:
            return _replay_exchange(args)
        if args.review_exchange is not None:
            try:
                report = _verified_exchange(*args.review_exchange, args.fixture_sha256, args.text_sha256)
            except ValueError as exc:
                raise _Error(str(exc)) from None
            print(json.dumps(report, allow_nan=False))
            return 0
    if any(value is not None for value in (args.series_before, args.series_after,
                                           args.max_success_drop_pp, args.max_median_rise_ms)):
        return _compare_series(args)
    if args.review_failures is not None:
        if (not 1 <= len(args.review_failures) <= owner_fetch_har.MAX_TIMELINE_ENTRIES or any(
                value is not None and value is not False for name, value in vars(args).items()
                if name != 'review_failures')):
            raise _Error('use --review-failures alone with 1 to 100 private diagnostic HARs')
        try:
            report = _review_recordings(args.review_failures)
        except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
            raise _Error('check private 0600 diagnostic HARs, order, duplicates and matching scope') from None
        print(json.dumps(report))
        return int(report['review_required'])
    if args.export_monitor or args.clear_monitor:
        try:
            return _monitor_control(args)
        except (OSError, ValueError, NotImplementedError):
            raise _Error('check the private journal destination and available space') from None
    if args.monitor and args.fixture_sha256 is not None:
        allowed = {'monitor', 'port', 'header_file', 'preset', 'country', 'confirm_get', 'output', 'fixture_sha256'}
        if any(v is not None and v is not False for name, v in vars(args).items() if name not in allowed):
            raise _Error('use --monitor with --fixture-sha256 for one approved JSON GET only')
    elif args.monitor:
        args.diagnostics = True
    if args.diagnostics and any(value is not None and value is not False for name, value in vars(args).items()
                                if name not in {'diagnostics', 'monitor', 'port', 'header_file', 'preset', 'country',
                                                'confirm_get', 'output'}):
        raise _Error('use --diagnostics with a single recording only')
    if args.review_session is not None:
        if any(value is not None and value is not False for name, value in vars(args).items()
               if name != 'review_session'):
            raise _Error('use --review-session alone with private receipts in order')
        try:
            report = owner_fetch_receipts.review(args.review_session, _read)
        except (OSError, ValueError, TypeError, RecursionError):
            raise _Error('check private 0600 receipts, start at the first request and keep one session in order') from None
        print(json.dumps(report))
        return int(report['review_required'])
    if args.fixture_after is not None:
        if args.fixture_before is None or any(
                value is not None and value is not False for name, value in vars(args).items()
                if name not in ('fixture_before', 'fixture_after')):
            raise _Error('offline comparison requires only --fixture-before and --fixture-after')
        report = _fixture_report(_read_fixture(args.fixture_before, offline=True),
                                 _read_fixture(args.fixture_after, offline=True))
        print(json.dumps(report))
        return int(report['review_required'])
    if args.fixture_before is not None and args.fixture_sha256 is None:
        raise _Error('--fixture-before requires --fixture-after or a recording with --fixture-sha256')
    if args.port is None or not args.header_file:
        raise _Error('Desktop operations require --port and --header-file')
    if args.save_receipt is not None and args.save_session is None and not args.report_unavailable:
        raise _Error('--save-receipt requires --save-session or --report-unavailable')
    if args.repeat is not None and args.timeline:
        raise _Error('use --repeat without --timeline, choose --entry N for a saved timeline')
    journal = args.fixture_log or args.append_fixture is not None or args.repeat_fixture is not None
    if journal and (args.fixture_sha256 is None or args.fixture_before is not None
                    or (args.entry is None) != (args.repeat_fixture is None)):
        raise _Error('use --fixture-sha256 and select --entry only and always with --repeat-fixture')
    if args.entry is not None and args.repeat is None and args.repeat_fixture is None:
        raise _Error('--entry requires --repeat or --repeat-fixture')
    local = args.session_file is not None and args.save_session is None
    if args.remember_exit_ip and args.save_session is None:
        raise _Error('--remember-exit-ip requires --save-session')
    if args.report_refused and (not local or args.report_unavailable or args.include_upstream
                                or args.include_exit_ip or args.save_receipt is not None):
        raise _Error('use --report-refused only with the latest --session-file')
    if args.include_exit_ip and (not local or args.report_unavailable):
        raise _Error('--include-exit-ip requires a read-only --session-file lookup')
    if args.include_upstream and (not local or args.report_unavailable):
        raise _Error('--include-upstream requires a read-only --session-file lookup')
    if args.report_unavailable and not local:
        raise _Error('--report-unavailable requires --session-file without a recording')
    if local or args.save_session is not None:
        if (not 1 <= args.port <= 65535 or args.timeline
                or any(v is not None for v in (args.before, args.repeat, args.fixture_sha256, args.text_sha256,
                                               args.compare_group))):
            raise _Error('check the port and use session options without comparison, timeline or fixture')
        if local and (args.confirm_get or any(v is not None for v in (args.preset, args.country, args.output))):
            raise _Error('use --session-file alone for lookup, add --save-session for another recording')
    pair = _session_file(args.session_file) if args.session_file is not None else {}
    body = None if local else _request(args)
    if args.save_session is not None:
        body.update(save_session=True, **pair)
        if args.remember_exit_ip:
            body['remember_exit_ip'] = True
    capability = _header_token(args.header_file)
    if local:
        with ExitStack() as stack:
            receipt = _destination(stack, args.save_receipt) if args.save_receipt is not None else None
            return _local(args, capability, pair, receipt)
    previous_fixture = _read_fixture(args.fixture_before) if args.fixture_before is not None else None
    if journal:
        path = args.repeat_fixture if args.repeat_fixture is not None else args.append_fixture
        records = _load_fixture_log(path, args.entry, body)
        if args.entry is not None:
            previous_fixture = records[args.entry - 1][0]
    before = None
    history = []
    source = args.repeat if args.repeat is not None else args.before
    text_role = None
    if args.text_sha256 is not None:
        text_role = 'comparison' if args.repeat is not None else 'primary'
    if source is not None:
        timeline = args.timeline or args.entry is not None
        limit = owner_fetch_har.MAX_HAR_BYTES * (owner_fetch_har.MAX_TIMELINE_ENTRIES if timeline else 1)
        try:
            prior, before = _sample(_read(source, limit), timeline=timeline, entry=args.entry,
                                    fixture_sha256=args.text_sha256, text_role='primary' if text_role else None)
            if args.repeat is not None:
                body['repeat_scope'] = prior['log'][owner_fetch_har.SCOPE_FIELD]
                if args.compare_group is not None:
                    if prior['log']['entries'][0]['_result'] != 'success':
                        raise _Error('first GET did not succeed, stop the comparison')
                    body['repeat_digest'] = owner_fetch_har.recording_digest(prior)
            elif args.timeline:
                history = prior['log']['entries']
                if len(history) >= owner_fetch_har.MAX_TIMELINE_ENTRIES:
                    raise _Error('timeline full, start a new one without --before')
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            if args.repeat is not None:
                raise _Error('expected a private 0600 signed GET for --repeat or a timeline with --entry N') from None
            if args.timeline:
                raise _Error('expected a private 0600 --timeline file for --before') from None
            raise _Error('expected a private 0600 signed GET recording for --before') from None
    with ExitStack() as stack:
        if args.output is not None:
            parent, name = _destination(stack, args.output)
        if args.save_session is not None:
            folder, filename = _destination(stack, args.save_session)
            if name.casefold() == filename.casefold() and os.path.samestat(os.fstat(parent), os.fstat(folder)):
                raise _Error('use separate HAR and session files')
        if args.save_receipt is not None:
            receipt = _destination(stack, args.save_receipt)
            for directory, basename in ((parent, name), (folder, filename)):
                if (basename.casefold() == receipt[1].casefold()
                        and os.path.samestat(os.fstat(directory), os.fstat(receipt[0]))):
                    raise _Error('use separate HAR, session and receipt files')
            if pair:
                body['compare_exit'] = True
        if args.timeline:
            started = owner_fetch_har.utc_start()
            previous = history[-1]['startedDateTime'] if history else owner_fetch_har.PLACEHOLDER_DATE
            if started <= previous:
                raise _Error('check the local clock, timeline starts must increase')
        try:
            raw, delay = _post(args.port, capability, body)
        except (httpx.HTTPError, OSError, ValueError):
            raise _Error('Desktop connection failed, the GET may already have been sent') from None
        try:
            if (args.fixture_sha256 is not None or text_role) and delay:
                raise _Error('service paused, no fixture saved')
            if journal:
                envelope = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
                if (type(envelope) is not dict or set(envelope) != {'recording', 'fixture_seal'}
                        or not re.fullmatch('[a-f0-9]{64}', envelope['fixture_seal'])):
                    raise ValueError
                raw = json.dumps(envelope['recording']).encode('ascii')
            if args.monitor:
                envelope = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
                if (type(envelope) is not dict or set(envelope) != {'recording', 'monitor_entries'}
                        or type(envelope['monitor_entries']) is not int
                        or not 1 <= envelope['monitor_entries'] <= _monitor_limit(args.fixture_sha256)):
                    raise ValueError
                raw = json.dumps(envelope['recording']).encode('ascii')
            session = None
            exit_comparison = 'unknown'
            if args.save_session is not None:
                envelope = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
                if type(envelope) is dict and 'recording' in envelope:
                    token = envelope['client_session']
                    card = envelope['delivery']
                    fields = {'recording', 'client_session', 'delivery'}
                    if body.get('compare_exit'):
                        fields.add('exit_comparison')
                        exit_comparison = envelope['exit_comparison']
                        if exit_comparison not in ('unknown', 'same', 'changed') or (
                                exit_comparison != 'unknown' and 'exit_tag' not in card):
                            raise ValueError
                    if (set(envelope) != fields or delay
                            or not re.fullmatch('[0-9a-f]{64}', token)
                            or pair and (token != pair['client_session'] or card['delivery_id'] == pair['delivery_id'])):
                        raise ValueError
                    public = _public_card(card)
                    session = dict(client_session=token, delivery_id=card['delivery_id'])
                    raw = json.dumps(envelope['recording']).encode('ascii')
            document, after = _sample(raw, fixture_sha256=args.fixture_sha256 or args.text_sha256,
                                      text_role=text_role, diagnostics=args.diagnostics, exchange=args.exchange)
            if ((journal or args.monitor and args.fixture_sha256 is not None)
                    and owner_fetch_har.FIXTURE_SCOPE_FIELD not in document['log']):
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            raise _Error('invalid Desktop HAR, check the Desktop version') from None
        item = document['log']['entries'][0]
        report = _summary(item)
        if args.monitor:
            report['monitor_entries'] = envelope['monitor_entries']
        if args.diagnostics:
            report.update(owner_fetch_har.diagnosis(item))
            if report['retry_after'] != delay:
                raise _Error('inconsistent Desktop pause, stop requests and check the service')
        review = item['_result'] != 'success' or bool(delay)
        if args.save_session is not None:
            if review:
                if session is not None:
                    raise _Error('unexpected delivery for failed recording')
                report['session_saved'] = False
            elif session is None or public['status'] != report['status'] or public['bytes'] != report['received_bytes']:
                raise _Error('missing or inconsistent delivery, check Desktop version')
            else:
                report.update(session_saved=True, delivery=public)
        if previous_fixture is not None:
            report = _fixture_report(previous_fixture, document)
            review = report['review_required']
        if journal:
            records.append((document, envelope['fixture_seal']))
            document = owner_fetch_har.fixture_log(records)
            report['fixture_entries'] = len(records)
            if args.entry is not None:
                report['repeat_entry'] = args.entry
        if args.compare_group is not None and before is None:
            report['comparison_ready'] = not review
        if before is not None:
            try:
                comparison = har_report_compare.compare_samples(before, after)
            except ValueError:
                raise _Error('incompatible recordings, check scope and preset. GET sent, no file saved') from None
            if args.entry is not None:
                comparison['repeat_entry'] = args.entry
            if args.compare_group is not None:
                comparison['group_comparison'] = _group_comparison(prior['log']['entries'][0], item)
                comparison['review_required'] |= review
            review = review or comparison['review_required']
            if args.timeline:
                report['comparison_to_previous'] = comparison
            else:
                report = comparison
        if args.timeline:
            item['startedDateTime'] = started
            document['log'].update(comment=owner_fetch_har.TIMELINE_COMMENT, entries=[*history, item])
            report['timeline_entries'] = len(history) + 1
        if args.output is not None:
            payload = json.dumps(document, allow_nan=False).encode('ascii')
            web_bot_keys._publish(parent, name, payload)
            if args.exchange:
                report['har_sha256'] = hashlib.sha256(payload).hexdigest()
        if session is not None:
            web_bot_keys._publish(folder, filename, json.dumps(session).encode('ascii'))
        if args.save_receipt is not None:
            owner_fetch_receipts.save(receipt, pair, session, report['result'], report['status'], exit_comparison, delay)
    print(json.dumps(report, allow_nan=False))
    return int(review)


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        windows_manifest = os.name == 'nt' and (args.save_manifest is not None or args.replay_manifest is not None)
        if not windows_manifest and (os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW')):
            raise _Error('private recording requires POSIX file protection')
        return _run(args)
    except _Error as exc:
        print(f'error: {exc}', file=sys.stderr)
    except (OSError, ValueError, NotImplementedError):
        print('error: check the private output directory and available space. GET may have been sent',
              file=sys.stderr)
    return 2
