"""Offline comparison of an inert 0.3.2 serve invocation with one personal TCP account."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import sys

from proxy_workbench.base import file_vault, secrets
from . import queue as broker, serve
from proxy_workbench.workspace import transfer as workspace_transfer
from proxy_workbench.gateway.rotation.broker_limits import Limits

_MAX_CHARS = 65536
_MISSING = {
    'judge': 'Personal history has no verified echo from the requested judge URL for this access.',
    'lvl': 'Personal history has no HTTP level measured against a verified judge baseline for this access.',
    'dnsbl': 'Personal history has no dated clear DNSBL answers for every requested zone and this access.',
}


def _parser():
    # Keep the release grammar separate from the executable parser. In particular,
    # --data is only a string. Never install FileType, help, version or run actions.
    settings = dict(add_help=False, allow_abbrev=False, argument_default=argparse.SUPPRESS)
    parser = broker._Parser(prog='proxybroker', **settings)
    command = parser.add_subparsers(required=True).add_parser('serve', **settings)
    flag = dict(action='append_const', const=True)
    for target, prefix in ((parser, 'global_'), (command, '')):
        for name in ('timeout', 'max-conn', 'max-tries'):
            alias = ['-t'] if name == 'timeout' else []
            target.add_argument('--' + name, *alias, type=str if name == 'max-tries' else int, action='append',
                                dest=prefix + name.replace('-', '_'))
        target.add_argument('--help', '-h', **flag)
    parser.add_argument('--version', '-v', **flag)
    parser.add_argument('--provider', action='append')
    parser.add_argument('--judge', action='append')
    parser.add_argument('--verify-ssl', '-ssl', **flag)
    parser.add_argument('--log', action='append', nargs='?', const='WARNING')
    for name in ('host', 'data'):
        command.add_argument('--' + name, action='append')
    for name in ('port', 'backlog', 'min-req-proxy'):
        command.add_argument('--' + name, action='append', type=int)
    for name in ('max-error-rate', 'max-resp-time'):
        command.add_argument('--' + name, action='append', type=float)
    for name in ('types', 'lvl', 'dnsbl'):
        command.add_argument('--' + name, action='append', nargs='+')
    command.add_argument('--countries', '-c', action='append', nargs='+')
    command.add_argument('--http-allowed-codes', type=int, nargs='+', action='append')
    command.add_argument('--limit', '-l', action='append', type=int)
    command.add_argument('--strict', '-s', **flag)
    command.add_argument('--prefer-connect', **flag)
    command.add_argument('--post', **flag)
    return parser


def _arguments(argv):
    if type(argv) is str:
        line = argv.removesuffix('\n').removesuffix('\r')
        if len(argv) > _MAX_CHARS or '\n' in line or '\r' in line:
            raise broker.BrokerError('invalid_arguments')
        try:
            argv = shlex.split(line)
        except ValueError:
            raise broker.BrokerError('invalid_arguments') from None
    if (type(argv) not in (tuple, list) or not 1 <= len(argv) <= 1024
            or any(type(word) is not str or not word or not word.isprintable() for word in argv)
            or sum(map(len, argv)) > _MAX_CHARS):
        raise broker.BrokerError('invalid_arguments')
    words = list(argv)
    if words[0] == 'proxybroker':
        words.pop(0)
    elif words[0] in ('python', 'python3') and words[1:3] == ['-m', 'proxybroker']:
        del words[:3]
    options = vars(_parser().parse_args(broker._provider_args(words)))
    for key in ('timeout', 'max_conn', 'max_tries'):
        prefix = options.pop('global_' + key, [])
        if prefix:
            options[key] = prefix + options.get(key, [])
    if 'max_tries' in options:
        options['max_tries'] = [int(value) if value in ('1', '2', '3') else 0 for value in options['max_tries']]
    return options


def _local(files, *, providers=False):
    try:
        return (len(files) <= 16 and all(
            broker._local_path(path).lower().endswith(('.txt', '.list')) if providers
            else bool(broker._local_path(path)) for path in files))
    except broker.BrokerError:
        return False


def _script_args(script, arguments):
    if (type(arguments) not in (list, tuple) or len(arguments) > 1024
            or any(type(arg) is not str or not arg.isprintable() for arg in arguments)
            or sum(map(len, arguments)) > _MAX_CHARS or arguments and script is None):
        raise broker.BrokerError('invalid_arguments')
    return tuple(arguments)


class _Filters:
    """Bind the settings, file identities and bytes used for one comparison."""

    def __init__(self, values):
        self.files = {}
        self.settings = {key: values.get(key) for key in (
            'timeout', 'max_conn', 'max_tries', 'backlog', 'types', 'countries', 'limit', 'log',
            'min_req_proxy', 'max_error_rate', 'max_resp_time', 'http_allowed_codes')}
        for key in ('verify_ssl', 'post'):
            if values.get(key):
                self.settings[key] = True
        self.settings.update(host=values.get('host', broker._LOOPBACK), port=values.get('port', 0),
                             strict=bool(values.get('strict')), prefer_connect=bool(values.get('prefer_connect')))

    @staticmethod
    def _read(name, limit):
        try:
            name = broker._local_path(name)
            if name == '-' or ':' in os.path.splitdrive(name)[1]:
                raise ValueError
            path = workspace_transfer._local_path(name)
            raw, info = workspace_transfer._read_regular_file(path, limit)
            return raw, dict(path=str(path), size=info.st_size, stat=workspace_transfer._stat_stamp(info),
                             sha256=hashlib.sha256(raw).hexdigest())
        except (workspace_transfer.WorkspaceTransferError, OSError, ValueError):
            raise broker.BrokerError('invalid_filter') from None

    def pin_script(self, path, arguments):
        if not broker._local_path(path).endswith('.py'):
            raise broker.BrokerError('invalid_script')
        raw, stamp = self._read(path, broker.personal.MAX_INPUT)
        self.files['script'] = [stamp]
        self.settings['script_args'] = arguments
        return raw, stamp['path']

    def matches(self, item, key, value):
        remaining = broker.personal.MAX_INPUT
        records = self.files[key] = []

        def read(name):
            nonlocal remaining
            raw, stamp = self._read(name, remaining)
            remaining -= len(raw)
            records.append(stamp)
            return raw

        if key == 'provider':
            addresses = broker._provider_lists(value, cli=True, reader=read)
        else:
            try:
                addresses = broker._addresses(read(value).decode('ascii'), personal_port=True)
            except UnicodeError:
                raise broker.BrokerError('invalid_filter') from None
        return broker._selected_uri(item['proxy'], addresses)

    def confirm(self, item, vault, args):
        # Wait for the selected account and revision before reading any list.
        try:
            if (args.input_file and not self.matches(item, 'data', args.input_file[0])
                    or args.provider_files and not self.matches(item, 'provider', args.provider_files)):
                raise serve.ServeError('account_filter_mismatch')
            if args.script:
                raw, path = self.pin_script(args.script[0], args.script_args)
        except broker.BrokerError:
            raise serve.ServeError('invalid_filter') from None
        if self.digest(vault, item) != args.confirm_preflight[0]:
            raise serve.ServeError('preflight_mismatch')
        if args.script:
            # Compile the approved bytes only after confirmation. Never reopen
            # the entry path for execution, even if it is swapped after review.
            try:
                self.program = compile(raw, path, 'exec', dont_inherit=True)
            except (SyntaxError, ValueError, OverflowError, RecursionError):
                raise serve.ServeError('invalid_script') from None

    def require_current(self):
        for records in self.files.values():
            for record in records:
                try:
                    _, current = self._read(record['path'], record['size'])
                except broker.BrokerError:
                    raise serve.ServeError('filter_changed') from None
                if current != record:
                    raise serve.ServeError('filter_changed')

    def digest(self, vault, item):
        approved = (str(vault.path), vault.stamp, item['id'], item['revision'], item['proxy'],
                    item['checked_at'], item['expires'], item['country'], item['latency_ms'])
        payload = ('proxybroker-preflight-1', approved, self.settings, self.files)
        return hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


def confirmed_filters(args, providers, log):
    """Bind the reviewed TCP listener to its TLS requirement and any explicitly selected files."""
    if (len(args.confirm_preflight) != 1 or not re.fullmatch('[a-f0-9]{64}', args.confirm_preflight[0])
            or args.list_accounts or args.pac or args.udp_target or args.dns_profile
            or not (args.script or args.input_file or providers or args.verify_ssl or args.post) or len(args.input_file or ()) > 1):
        raise broker.BrokerError('invalid_arguments')
    args.script_args = _script_args(args.script, args.script_args or ())
    if args.script and (len(args.script) != 1 or args.json):
        raise broker.BrokerError('invalid_arguments')
    values = vars(args).copy()
    values['log'] = log[0] if log else None
    for key in ('max_resp_time', 'min_req_proxy', 'max_error_rate', 'http_allowed_codes'):
        if values[key]:
            values[key] = values[key][0]
    args.provider_files = providers
    return _Filters(values)


def _account(item):
    if item is None:
        return 'pending', 'Supply --workbench-data, --account, --revision and --confirm-owner before --.'
    if serve._fresh(item):
        return 'matched', 'This authenticated file account has a fresh check and matching history.'
    if not item['auth']:
        return 'blocked', 'A personal listener requires an authenticated file account.'
    if item['over_limit']:
        return 'blocked', 'The account traffic allowance is exhausted or reserved.'
    if item['status'] != 'passed':
        return 'blocked', 'This revision has no current successful check on an unexpired account.'
    history = item.get('history') or {}
    if history.get('quarantined'):
        return 'blocked', 'The account is quarantined.'
    if history.get('revision') != item['revision'] or history.get('last_ok') != item['checked_at']:
        return 'blocked', 'The latest successful history entry must match this check and access revision.'
    return 'blocked', 'The saved check falls outside the freshness window.'


def _report(options, item, piped, *, desk=None, review=None, line_stdin=False, script=None, script_args=()):
    checks = []

    def add(key, status, detail):
        checks.append(dict(option='--' + key.replace('_', '-'), status=status, detail=detail))

    def test(key, ok, detail):
        add(key, 'supported' if ok else 'blocked', detail)

    def match(key, predicate, detail):
        add(key, 'pending' if item is None else 'matched' if predicate(item) else 'blocked', detail)

    add('account', *_account(item))
    values = {}
    for key, entries in options.items():
        if key in _MISSING:
            add(key, 'blocked', _MISSING[key])
        elif key in ('version', 'help'):
            add(key, 'blocked', 'This switch exits before a server can start.')
        elif len(entries) > 1 and key != 'provider':
            add(key, 'blocked', 'Supply this option once across the entire command.')
        else:
            values[key] = entries if key == 'provider' else entries[0]

    if values.get('post'):
        from proxy_workbench.proxies.own import post as personal_post
        if options.keys() & _MISSING.keys():
            add('post', 'blocked', 'A personal HTTP POST result cannot prove level, DNSBL answers or a judge verdict.')
        else:
            match('post', lambda row: personal_post.matches(desk, row, values.get('max_resp_time')),
                  'Require an approved HTTP POST result for the latest verified GET on this file account.')
    if values.get('verify_ssl'):
        from proxy_workbench.proxies.own import tls as personal_tls
        if options.keys() & _MISSING.keys():
            add('verify_ssl', 'blocked', 'A personal HTTPS check cannot establish TLS for a separate judge.')
        else:
            match('verify_ssl', lambda row: personal_tls.matches(desk, row),
                  'The latest check must be a verified HTTPS GET with status 200 through this file account.')

    for key, low, high, detail in (
        ('timeout', 1, 8, 'Seconds per listener stage, 1–8.'),
        ('max_conn', 1, 24, 'Concurrent TCP clients including handshakes, 1–24.'),
        ('max_tries', 1, 3, 'Pre-connection dials to the same account, 1–3. No request replay.'),
        ('backlog', 1, 100, 'TCP listen queue length, 1–100.'),
    ):
        if key in values:
            test(key, low <= values[key] <= high, detail)
    if 'host' in values:
        test('host', values['host'] == broker._LOOPBACK, 'Only IPv4 loopback 127.0.0.1 is allowed.')
    if 'port' in values:
        port = values['port']
        test('port', port == 0 or 1024 <= port <= 65535, 'Use 0 for automatic allocation or a free port 1024–65535.')
    if 'limit' in values:
        test('limit', values['limit'] > 0, 'Use a positive cap. A personal port always has one account.')
    if 'log' in values:
        test('log', values['log'] in broker._LOG_LEVELS, 'Use one of ' + ', '.join(broker._LOG_LEVELS) + '.')
    for key, detail in (
        ('provider', 'Use up to 16 local .txt or .list files. The account must match their union. '
                     'URLs cannot be fetched.'),
        ('data', 'Use one local address filter with --workbench-data DIR. The account must also match this '
                 'list. A passphrase, command and address list cannot share stdin.'),
    ):
        if key not in values:
            continue
        value = values[key]
        valid = (_local(value, providers=True) if key == 'provider' else
                 _local([value]) and not (value == '-' and (piped or line_stdin or review is not None)))
        if not valid or review is None:
            add(key, 'pending' if valid else 'blocked', detail)
            continue
        try:
            included = review.matches(item, key, value)
        except broker.BrokerError:
            add(key, 'blocked', 'Use readable, bounded local files with valid credential-free entries. '
                'Links and stdin are unavailable for file review.')
        else:
            add(key, 'matched' if included else 'blocked', detail)

    if script is not None:
        try:
            review.pin_script(script, script_args)
        except broker.BrokerError:
            add('script', 'blocked', 'Use a readable, bounded local .py file without links.')
        else:
            add('script', 'matched', 'Pinned the entry file and arguments. Review all code and imports yourself.')

    prefer = values.get('prefer_connect', False)
    strict = values.get('strict', False)
    types = values.get('types')
    if 'types' not in options:
        add('types', 'blocked', 'The original 0.3.2 serve command requires --types.')
    if types:
        try:
            matches = broker._serve_filter(types, None, 1, prefer_connect=prefer, strict=strict)
            schemes = broker._serve_protocols(types, prefer and not strict)
            if strict and len(schemes) != 1 or prefer and not schemes.intersection(('HTTP', 'HTTPS')):
                raise broker.BrokerError('invalid_filter')
        except broker.BrokerError:
            add('types', 'blocked', 'Use HTTP(S) with --prefer-connect. SOCKS4 and CONNECT:25 are unavailable. '
                'CONNECT:80 needs --prefer-connect without --strict. Strict mode permits only one scheme.')
        else:
            match('types', matches, 'A selected scheme must match the stored account transport.')
    if strict:
        test('strict', types and len(set(t.upper() for t in types)) == 1 and types[0].upper() in broker._TYPES,
             'All named schemes must be the same stored transport. CONNECT labels cannot qualify.')
    if prefer:
        match('prefer_connect', lambda row: row['proxy'].startswith(('http://', 'https://')),
              'Require CONNECT on an HTTP(S) account with no fallback.')
    if 'countries' in values:
        try:
            matches = broker._serve_filter(None, values['countries'], 1)
        except broker.BrokerError:
            add('countries', 'blocked', 'Use two-letter country codes.')
        else:
            if item is not None and not item.get('country'):
                add('countries', 'blocked', 'The selected account has no saved country.')
            else:
                match('countries', matches, 'The recorded account country must be selected.')
    quality = {'min_req_proxy': 'Use 1–1,000,000 completed requests before evaluating quality.',
               'max_error_rate': 'Use a fraction from 0 to 1 for the listener error ceiling.',
               'http_allowed_codes': 'Use distinct plain HTTP codes from 200 to 599. TLS responses stay opaque.'}
    for key, detail in quality.items():
        if key in values:
            try:
                Limits.parse({key: values[key]})
            except ValueError:
                add(key, 'blocked', detail)
            else:
                add(key, 'supported', detail)
    if 'max_resp_time' in values:
        seconds = values['max_resp_time']
        monitored = quality.keys() & values.keys() or values.get('max_tries', 1) > 1
        if not broker._number(seconds) or seconds <= 0 or monitored and seconds > 86400:
            add('max_resp_time', 'blocked', 'Use positive finite seconds, at most 86400 with quality monitoring.')
        elif item is not None and not broker._number(item.get('latency_ms')):
            add('max_resp_time', 'blocked', 'The selected account has no saved latency.')
        else:
            match('max_resp_time', broker._serve_filter(None, None, 1, seconds),
                  'The latest successful latency must be within this many seconds. Monitoring also limits the mean.')

    statuses = {row['status'] for row in checks}
    result = 'blocked' if 'blocked' in statuses else 'pending' if 'pending' in statuses else 'matched'
    return dict(result=result, checks=checks, applied=False,
                at_start='Close Desktop. Supply --workbench-data, --account, --revision and --confirm-owner to serve. '
                         'The listener rechecks policy, budget, freshness and port availability. '
                         'The default is an automatic port for 300 seconds. No rotation.')


def check(argv, data, account, revision, confirm_owner, piped, *, check_files=False, line_stdin=False,
          script=None, script_args=()):
    options = _arguments(argv)
    script_args = _script_args(script, script_args)
    if (type(piped) is not bool or type(confirm_owner) is not bool or type(check_files) is not bool
            or script is not None and not check_files
            or check_files and (line_stdin or script is None and not options.keys() & {'data', 'provider', 'verify_ssl', 'post'})):
        raise broker.BrokerError('invalid_arguments')
    if data is account is revision is None and not confirm_owner and not piped and not check_files:
        return _report(options, None, False, line_stdin=line_stdin)
    if (data is None or not confirm_owner or type(account) is not str or not re.fullmatch('acc_[a-f0-9]{24}', account)
            or type(revision) is not int or revision < 1):
        raise broker.BrokerError('confirmation_required')
    try:
        with serve._file_desk(data, piped) as desk, desk.lock:
            desk._db['file'].execute('PRAGMA query_only=ON')
            vault = desk._file
            unlock = vault.unlock_id
            item, = desk._selected(dict(ids=[account], expected_accesses=[['file', revision]]))
            store = desk._store('file')
            if not store.usable(desk._access(store, item)):
                raise serve.ServeError('check_first')
            pin = check_files or (options.keys() & {'verify_ssl', 'post'} and not options.keys() & {'data', 'provider'})
            review = _Filters({k: entries[0] for k, entries in options.items()}) if pin else None
            report = _report(options, item, piped, desk=desk, review=review, line_stdin=line_stdin,
                             script=script, script_args=script_args)
            if review and report['result'] == 'matched':
                review.require_current()
                if not serve._fresh(item):
                    raise serve.ServeError('check_first')
                report['preflight_sha256'] = review.digest(vault, item)
                report['at_start'] += ' Pass preflight_sha256 to serve with --confirm-preflight and the same filters.'
                if script is not None:
                    report['at_start'] += ' Repeat --script and its arguments to execute the trusted file.'
            try:
                vault.require_current(unlock)
            except file_vault.VaultError:
                raise serve.ServeError('vault_changed') from None
            return report
    except serve.ServeError as exc:
        raise broker.BrokerError(str(exc)) from None
    except (secrets.SecretError, KeyError, TypeError, OverflowError):
        raise broker.BrokerError('gateway_unavailable') from None


def run(args):
    if any(len(group or ()) > 1 for group in (args.workbench_data, args.account, args.revision, args.script)):
        raise broker.BrokerError('invalid_arguments')
    if args.line_stdin:
        if args.legacy or args.passphrase_stdin or args.check_files:
            raise broker.BrokerError('invalid_arguments')
        try:
            candidate = sys.stdin.read(_MAX_CHARS + 1)
        except (OSError, ValueError):
            raise broker.BrokerError('invalid_arguments') from None
    elif args.legacy[:1] == ['--']:
        candidate = args.legacy[1:]
    else:
        raise broker.BrokerError('invalid_arguments')
    report = check(candidate, *(group[0] if group else None for group in (
        args.workbench_data, args.account, args.revision)), args.confirm_owner, args.passphrase_stdin,
        check_files=args.check_files, line_stdin=args.line_stdin,
        script=args.script[0] if args.script else None, script_args=args.script_args or ())
    print(json.dumps(report, ensure_ascii=True))
    return 1 if report['result'] == 'blocked' else 0
