"""Record or repeat one signed GET through a trusted Desktop preset and compare private HAR samples."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import httpx

from . import har_report_compare, owner_fetch, owner_fetch_har, web_bot_keys
from .route_policy import unique_fields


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
                     epilog='Set PROXY_WORKBENCH_FETCH_URL and PROXY_WORKBENCH_FETCH_GROUP as on Desktop.')
    parser.add_argument('--port', required=True, type=int, help='trusted Desktop GUI port on 127.0.0.1')
    parser.add_argument('--header-file', required=True, help='private fetch.header file (mode 0600)')
    parser.add_argument('--preset', required=True, help='named preset configured on Desktop')
    parser.add_argument('--country', help='two-letter uppercase group filter, if set')
    parser.add_argument('--output', required=True, help='new private HAR file')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--before', help='compare with an earlier private HAR after the GET')
    source.add_argument('--repeat', metavar='HAR', action=_Selection,
                        help='require a matching private HAR scope before the GET')
    source.add_argument('--fixture-sha256', action=_Selection, metavar='HEX',
                        help='save selected headers and verified test JSON for this one GET')
    parser.add_argument('--compare-group', metavar='ID', action=_Selection,
                        help='record the primary group, or with --repeat test the separately approved group once')
    parser.add_argument('--entry', type=int, metavar='N', action=_Selection,
                        help='select one entry from a --repeat timeline, numbered from 1')
    parser.add_argument('--timeline', action='store_true',
                        help='save local UTC start times and extend the timeline from --before in a new file')
    parser.add_argument('--confirm-get', action='store_true', required=True,
                        help='authorize a single signed GET to your configured page')
    return parser


def _request(args):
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
    if args.country:
        body['country'] = args.country
    return body


def _read(path, limit=owner_fetch_har.MAX_HAR_BYTES):
    # Keep the key reader's 0600 and single-link rules but allow longer timelines.
    def snapshot(info):
        web_bot_keys._private_file(info)
        if not 0 < info.st_size <= limit:
            raise ValueError
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    with web_bot_keys._parent(path) as (parent, name):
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


def _post(port, token, body):
    headers = {'X-Workbench-Fetch-Token': token, 'Accept-Encoding': 'identity'}
    url = f'http://127.0.0.1:{port}/api/fetch'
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
                429: 'service paused, wait before another request', 502: 'check the transfer and HAR storage',
                503: 'check the signing key and pause storage', 504: 'transfer timed out',
            }.get(response.status_code, 'unexpected Desktop response')
            if response.status_code == 502 and 'fixture_sha256' in body:
                reason = 'check transfer, fixture consent, headers, body and SHA-256'
            raise _Error(f'Desktop HTTP {response.status_code}, {reason}')
        if (response.headers.get('content-type', '').split(';')[0] != 'application/json'
                or response.headers.get('content-encoding', 'identity') != 'identity'):
            raise _Error('expected an uncompressed Desktop JSON response')
        raw = bytearray()
        for chunk in response.iter_raw():
            if len(raw) + len(chunk) > owner_fetch_har.MAX_HAR_BYTES:
                raise _Error('Desktop recording too large')
            raw.extend(chunk)
        return raw, delay is not None


def _sample(raw, *, timeline=False, entry=None, fixture_sha256=None):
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
    else:
        owner_fetch_har.check_layout(doc, fixture_sha256=fixture_sha256)
        sample = doc
    return doc, har_report_compare.analyze(sample, 'recording', {'owner.invalid'})


def _summary(item):
    return dict(result=item['_result'], status=item['response']['status'],
                received_bytes=item['response']['_receivedBytes'], time_ms=item['time'])


def _group_comparison(first, second):
    primary = dict(_summary(first), wait_ms=first['timings']['wait'])
    comparison = dict(_summary(second), wait_ms=second['timings']['wait'])
    return dict(primary=primary, comparison=comparison,
                delta_ms=round(comparison['time_ms'] - primary['time_ms'], 3),
                wait_delta_ms=round(comparison['wait_ms'] - primary['wait_ms'], 3))


def _run(args):
    if args.repeat is not None and args.timeline:
        raise _Error('use --repeat without --timeline, choose --entry N for a saved timeline')
    if args.entry is not None and args.repeat is None:
        raise _Error('--entry requires --repeat')
    body = _request(args)
    try:
        header = _read(args.header_file)
        match = re.fullmatch(rb'X-Workbench-Fetch-Token: (pwb_fetch_[0-9a-f]{64})\n?', header)
        if not match:
            raise ValueError
    except (OSError, ValueError):
        raise _Error('check the private 0600 fetch header file') from None
    before = None
    history = []
    source = args.repeat if args.repeat is not None else args.before
    if source is not None:
        timeline = args.timeline or args.entry is not None
        limit = owner_fetch_har.MAX_HAR_BYTES * (owner_fetch_har.MAX_TIMELINE_ENTRIES if timeline else 1)
        try:
            prior, before = _sample(_read(source, limit), timeline=timeline, entry=args.entry)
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
    with web_bot_keys._parent(args.output) as (parent, name):
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise _Error('choose a new --output file')
        if args.timeline:
            started = owner_fetch_har.utc_start()
            previous = history[-1]['startedDateTime'] if history else owner_fetch_har.PLACEHOLDER_DATE
            if started <= previous:
                raise _Error('check the local clock, timeline starts must increase')
        try:
            raw, paused = _post(args.port, match[1].decode('ascii'), body)
        except (httpx.HTTPError, OSError, ValueError):
            raise _Error('Desktop connection failed, the GET may already have been sent') from None
        try:
            if args.fixture_sha256 is not None and paused:
                raise _Error('service paused, no fixture saved')
            document, after = _sample(raw, fixture_sha256=args.fixture_sha256)
        except (ValueError, KeyError, TypeError, RecursionError):
            raise _Error('invalid Desktop HAR, check the Desktop version') from None
        item = document['log']['entries'][0]
        report = _summary(item)
        review = item['_result'] != 'success' or paused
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
        web_bot_keys._publish(parent, name, json.dumps(document, allow_nan=False).encode('ascii'))
    print(json.dumps(report, allow_nan=False))
    return int(review)


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
            raise _Error('private recording requires POSIX file protection')
        return _run(args)
    except _Error as exc:
        print(f'error: {exc}', file=sys.stderr)
    except (OSError, ValueError, NotImplementedError):
        print('error: check the private output directory and available space. GET may have been sent',
              file=sys.stderr)
    return 2
