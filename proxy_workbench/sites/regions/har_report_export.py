"""Export saved region-report/1 redirect traces to private HAR 1.2 files offline."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
import uuid

from proxy_workbench.base import branding
from .. import browser_check
from . import report as region_report
from .redirect_compare import write_new_file
from .redirect_report import InputError, REDIRECT_STATUSES


def _entry(url, status, target=''):
    # Required HAR fields have no null representation. Mark the synthetic
    # zero timings explicitly so a comparison never treats them as measured.
    return {
        'startedDateTime': '1970-01-01T00:00:00.000Z',
        'time': 0, '_timingsUnavailable': True,
        'timings': {'send': 0, 'wait': 0, 'receive': 0},
        'request': {'method': 'UNKNOWN', 'url': url, 'httpVersion': '',
                    'headers': [], 'cookies': [], 'queryString': [], 'headersSize': -1, 'bodySize': -1},
        'response': {'status': status, 'statusText': '', 'httpVersion': '', 'redirectURL': target,
                     'headers': [], 'cookies': [], 'headersSize': -1, 'bodySize': -1,
                     'content': {'size': -1, 'mimeType': ''}},
        'cache': {},
    }


def _entries(number, observation, resources):
    issue = observation.get('issue')
    if issue == 'trace_missing':
        raise InputError('missing redirect trace, use a report saved with --trace-redirects')
    if issue:
        raise InputError('cannot identify a verified, fresh, unambiguous trace for every country '
                         f'({issue})')

    # A direct visit has no saved path. Its start must still match the
    # first request of a visit which redirected in the other run.
    root = f'https://trace.invalid/c{number}'
    url = f'{root}/start'
    occurrences = Counter()
    hops = observation['redirects']
    for hop in hops:
        target = ''
        if hop['to'] is not None:
            # Owned chains can distinguish two approved pages with one
            # path. Never serialize even their original page identifiers.
            key = (hop['to'], hop.get('next_page'))
            alias = resources.setdefault(key, len(resources) + 1)
            occurrences[alias] += 1
            target = f'{root}/r{alias}-{occurrences[alias]}'
        yield _entry(url, hop['status'], target)
        url = target

    final = observation['final']
    status = final['http_status']
    if final['resource'] is not None and status is not None:
        yield _entry(url, status)
    elif not hops or (status is not None and status != hops[-1]['status']):
        raise InputError('missing or inconsistent final HTTP observation')
    # A blocked navigation can repeat the last 3xx as http_status.
    # No terminal request can be inferred from that or from a timeout.


def _document(namespace, entries):
    return {'log': {
        'version': '1.2',
        'creator': {'name': branding.PRODUCT_NAME, 'version': branding.PRODUCT_VERSION},
        '_workbenchAliasSet': namespace,
        'comment': 'Saved main-document HTTP responses only. URLs and start dates are placeholders. '
                   'Request methods, HTTP versions, sizes and timings are unknown. '
                   'Zero durations are placeholders. No headers, cookies or bodies included.',
        'entries': entries,
    }}


def check_layout(document):
    """Rebuild the export using only numbered aliases and HTTP codes."""
    log = document['log']
    namespace = log['_workbenchAliasSet']
    rows = log['entries']
    if (not re.fullmatch('[a-f0-9]{32}', namespace) or type(rows) is not list
            or len(rows) > region_report.MAX_COUNTRIES * (browser_check.MAX_REDIRECTS + 2)):
        raise ValueError
    expected = []
    country = 0
    target = ''
    for row in rows:
        url = row['request']['url']
        if url == f'https://trace.invalid/c{country + 1}/start':
            country += 1
            visits = Counter()
            hops = 0
        elif not country or not target or url != target:
            raise ValueError
        status = row['response']['status']
        target = row['response']['redirectURL']
        if type(status) is not int or not 100 <= status <= 599 or type(target) is not str:
            raise ValueError
        if status in REDIRECT_STATUSES:
            hops += 1
            if hops > browser_check.MAX_REDIRECTS + 1:
                raise ValueError
        if target:
            match = re.fullmatch(rf'https://trace\.invalid/c{country}/r([1-9][0-9]{{0,2}})-([1-9])', target)
            if not match or status not in REDIRECT_STATUSES:
                raise ValueError
            alias, visit = match.groups()
            visits[alias] += 1
            if (int(visit) != visits[alias]
                    or int(alias) > 2 * region_report.MAX_COUNTRIES * (browser_check.MAX_REDIRECTS + 1)):
                raise ValueError
        expected.append(_entry(url, status, target))
    if (not region_report.MIN_COUNTRIES <= country <= region_report.MAX_COUNTRIES
            or json.dumps(document, sort_keys=True, allow_nan=False)
            != json.dumps(_document(namespace, expected), sort_keys=True)):
        raise ValueError
    return country


def build_hars(reports):
    """Use one alias namespace per export, shared by both sides of a pair."""
    try:
        if len(reports) == 2:
            countries = region_report.compare_reports(reports)['countries']
        elif len(reports) == 1:
            summary = region_report.watch_summary(reports[0], 1, None)
            countries = [{'history': [row['observation']]}
                         for row in sorted(summary['countries'], key=lambda row: row['country'])]
        else:
            raise InputError('expected one report or a pair')
    except (KeyError, TypeError, AttributeError, RecursionError):
        raise region_report.RegionReportError('invalid_saved_report') from None

    namespace = uuid.uuid4().hex
    resources = {}
    documents = []
    for index in range(len(reports)):
        entries = [entry for number, country in enumerate(countries, 1)
                   for entry in _entries(number, country['history'][index], resources)]
        documents.append(_document(namespace, entries))
    return documents


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError('invalid arguments, see --help')


def _parser():
    parser = _Parser(prog='proxy-workbench har-export', description=__doc__, allow_abbrev=False,
                     epilog='Export both runs together to compare with har-compare --domain trace.invalid.')
    parser.add_argument('--input', required=True, metavar='JSON', help='linked region-report/1 with redirect traces')
    parser.add_argument('--output', required=True, metavar='HAR', help='new private HAR file')
    parser.add_argument('--after', metavar='JSON', help='later report from the same traced series')
    parser.add_argument('--after-output', metavar='HAR', help='new private HAR file for the later report')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if (args.after is None) != (args.after_output is None):
            raise InputError('give --after and --after-output together')
        paths = [region_report._validate_output_path(args.output)]
        reports = [region_report._load_json_file(args.input)]
        if args.after is not None:
            paths.append(region_report._validate_output_path(args.after_output))
            if paths[0].resolve() == paths[1].resolve():
                raise InputError('give two distinct output paths')
            reports.append(region_report._load_json_file(args.after))
        documents = build_hars(reports)
        for path, document in zip(paths, documents):
            write_new_file(path, json.dumps(document, indent=2, allow_nan=False) + '\n')
    except region_report.RegionReportError as exc:
        reason = ('use reports from the same traced series' if exc.code == 'different_pages' else exc.reason)
        print(f'error: {reason}', file=sys.stderr)
        return 2
    except InputError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError):
        print('error: cannot read or write local file', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
