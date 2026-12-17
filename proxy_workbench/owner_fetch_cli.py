"""Record one signed GET through a trusted Desktop preset, optionally comparing an earlier sample."""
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


def _arguments(argv):
    parser = _Parser(prog='proxy-workbench owner-har', description=__doc__, allow_abbrev=False,
                     epilog='Set PROXY_WORKBENCH_FETCH_URL and PROXY_WORKBENCH_FETCH_GROUP as on Desktop.')
    parser.add_argument('--port', required=True, type=int, help='trusted Desktop GUI port on 127.0.0.1')
    parser.add_argument('--header-file', required=True, help='private fetch.header file (mode 0600)')
    parser.add_argument('--preset', required=True, help='named preset configured on Desktop')
    parser.add_argument('--country', help='two-letter uppercase group filter, if set')
    parser.add_argument('--output', required=True, help='new private HAR file')
    parser.add_argument('--before', help='earlier private HAR from the same configuration')
    parser.add_argument('--confirm-get', action='store_true', required=True,
                        help='authorize a single signed GET to your configured page')
    return parser.parse_args(argv)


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
    if args.country:
        body['country'] = args.country
    return body


def _read(path):
    # Apply the signing key's pinned-directory, 0600 and single-link rules.
    with web_bot_keys._parent(path) as (parent, name):
        before = web_bot_keys._snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False))
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            if web_bot_keys._snapshot(os.fstat(fd)) != before:
                raise ValueError
            data = stream.read(owner_fetch_har.MAX_HAR_BYTES + 1)
            if (not 0 < len(data) <= owner_fetch_har.MAX_HAR_BYTES or len(data) != before[2]
                    or web_bot_keys._snapshot(os.fstat(fd)) != before
                    or web_bot_keys._snapshot(os.stat(name, dir_fd=parent, follow_symlinks=False)) != before):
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
            raise _Error(f'Desktop HTTP {response.status_code}, {reason}')
        if (response.headers.get('content-type', '').split(';')[0] != 'application/json'
                or response.headers.get('content-encoding', 'identity') != 'identity'):
            raise _Error('expected an uncompressed Desktop JSON response')
        raw = bytearray()
        for chunk in response.iter_raw():
            if len(raw) + len(chunk) > owner_fetch_har.MAX_HAR_BYTES:
                raise _Error('Desktop recording too large')
            raw.extend(chunk)
        return raw


def _sample(raw):
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
    owner_fetch_har.check_layout(doc)
    analysis = har_report_compare.analyze(doc, 'recording', {'owner.invalid'})
    return doc, analysis


def _run(args):
    body = _request(args)
    try:
        header = _read(args.header_file)
        match = re.fullmatch(rb'X-Workbench-Fetch-Token: (pwb_fetch_[0-9a-f]{64})\n?', header)
        if not match:
            raise ValueError
    except (OSError, ValueError):
        raise _Error('check the private 0600 fetch header file') from None
    before = None
    if args.before is not None:
        try:
            _, before = _sample(_read(args.before))
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            raise _Error('expected a private 0600 signed GET recording for --before') from None
    with web_bot_keys._parent(args.output) as (parent, name):
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise _Error('choose a new --output file')
        try:
            raw = _post(args.port, match[1].decode('ascii'), body)
        except (httpx.HTTPError, OSError, ValueError):
            raise _Error('Desktop connection failed, the GET may already have been sent') from None
        try:
            document, after = _sample(raw)
        except (ValueError, KeyError, TypeError, RecursionError):
            raise _Error('invalid Desktop HAR, check the Desktop version') from None
        item = document['log']['entries'][0]
        report = dict(result=item['_result'], status=item['response']['status'],
                      received_bytes=item['response']['_receivedBytes'], time_ms=item['time'])
        review = item['_result'] != 'success'
        if before is not None:
            try:
                report = har_report_compare.compare_samples(before, after)
            except ValueError:
                raise _Error('incompatible recordings, check scope and preset. GET sent, no file saved') from None
            review = review or report['review_required']
        web_bot_keys._publish(parent, name, json.dumps(document, allow_nan=False).encode('ascii'))
    print(json.dumps(report, allow_nan=False))
    return int(review)


def main(argv=None):
    try:
        args = _arguments(argv)
        if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
            raise _Error('private recording requires POSIX file protection')
        return _run(args)
    except _Error as exc:
        print(f'error: {exc}', file=sys.stderr)
    except (OSError, ValueError, NotImplementedError):
        print('error: check the private output directory and available space. GET may have been sent',
              file=sys.stderr)
    return 2
