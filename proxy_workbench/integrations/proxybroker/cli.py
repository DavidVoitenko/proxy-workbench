"""ProxyBroker argument parsing, local reports and the 0.3.2 script CLI."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import contextmanager
from dataclasses import replace
import io
import json
import logging
import os
import stat
import sys
from weakref import WeakValueDictionary

from proxy_workbench import __version__
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage.backup_guard import contains_credential
from .selection import (
    BrokerError, _HTTP_LEVELS, _MAX_PAGE, _TYPES, _addresses, _codes, _dnsbl, _judges, _local_path,
)
from .sources import PrivateCollection, _check_source


_FORMATS = ('default', 'text', 'txt', 'json')
_LOG_LEVELS = ('NOTSET', 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')
_LOOPBACK = '127.0.0.1'


def _output_rows(rows, legacy):
    # Convert only the admitted rows. Never change selection, identity or a pinned snapshot.
    return [replace(row, _legacy_output=True) for row in rows] if legacy else rows


def _render(rows, format, page_size=None, next_cursor=None, *, legacy_output=False):
    if page_size is not None:
        return json.dumps(dict(items=[row.as_json() for row in rows], next_cursor=next_cursor)) + '\n'
    if format == 'json':
        if legacy_output:
            # Match handle()/outformat() down to the empty array and final byte.
            return '[\n' + ',\n'.join(json.dumps(row.as_json()) for row in rows) + '\n]'
        return json.dumps([row.as_json() for row in rows]) + '\n'
    if format == 'txt':
        return ''.join(row.uri.partition('://')[2] + '\n' for row in rows)
    if format == 'text':
        return ''.join(row.uri + '\n' for row in rows)
    return ''.join(f'{row}\n' for row in rows)


def _destination(outfile, format, page_size=None):
    if format is not None and (type(format) is not str or format not in _FORMATS
                               or page_size is not None and format != 'json'):
        raise BrokerError('invalid_arguments')
    if outfile is None:
        if format is not None:
            raise BrokerError('invalid_arguments')
        return None
    try:
        path = _local_path(outfile)
        if (path == '-' or ':' in os.path.splitdrive(path)[1] or os.path.basename(path) in ('', '.', '..')
                or contains_credential(path)):
            raise ValueError
        target = corporate_bundle.local_path(path)
        if os.path.lexists(target):
            raise FileExistsError
        return target, target.parent.lstat()
    except FileExistsError:
        raise BrokerError('output_exists') from None
    except (OSError, ValueError, RecursionError):
        raise BrokerError('output_unavailable') from None


def _save(destination, content):
    target, parent = destination
    try:
        corporate_bundle.publish_private_file(target, content.encode('utf-8'), expected_parent=parent)
    except FileExistsError:
        raise BrokerError('output_exists') from None
    except (OSError, ValueError, NotImplementedError):
        raise BrokerError('output_unavailable') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BrokerError('invalid_arguments') from None


def _ssl_option(parser, dest):
    parser.add_argument('--verify-ssl', '-ssl', dest=dest, action='count',
                        help='Require verified HTTPS evidence for a private collection or a verified personal GET before serve')


def _judge_option(parser, dest, *, multiple=False):
    # A positional script path follows run options. Leave it untouched.
    values = dict(action='extend', nargs='+') if multiple else dict(action='append')
    parser.add_argument('--judge', '--judges', dest=dest, metavar='URL', **values,
                        help='Require a saved echo from this exact private profile judge URL (repeatable)')


def _level_option(command):
    command.add_argument('--lvl', '--level', dest='anon_lvl', nargs='+', type=str.title,
                         choices=tuple(_HTTP_LEVELS.values()),
                         help='Select recorded HTTP levels with --judge and an owned scan profile')


def _post_option(command):
    command.add_argument('--post', action='store_true',
                         help='Read a saved owned HTTP POST, or a verified HTTPS POST with --verify-ssl. No requests sent')


def _cli_types(args, judges):
    levels = getattr(args, 'anon_lvl', None)
    if not levels:
        return args.types
    types = [name.upper() for name in args.types or ()]
    if judges is None or types.count('HTTP') != 1:
        raise BrokerError('invalid_arguments')
    types.remove('HTTP')
    return [*types, ('HTTP', levels)]


def _source_options(command, *, launch=False):
    _ssl_option(command, 'verify_ssl')
    _judge_option(command, 'judges', multiple=not launch)
    mode = command.add_mutually_exclusive_group(required=True) if launch else command
    if launch:
        mode.add_argument('--port', action='append', type=int, metavar='PORT',
                          help='Running personal port, only with main(..., app=app) inside Desktop')
    command.add_argument('--verified-types', action='store_true',
                         help='Match any requested protocol proven by a private collection, or all in strict mode')
    command.add_argument('--legacy-output', action='store_true',
                         help='Use ProxyBroker 0.3.2 display and nested JSON for saved results')
    mode.add_argument('--file', help='Workbench Fresh JSON for your own endpoints')
    mode.add_argument('--data', action='store' if launch else 'append',
                      help='Local Workbench directory' + ('' if launch else ' or, with --file or --workbench-data, one address list'))
    if not launch:
        _workbench_directory(command)
    command.add_argument('-i', '--input-file', action='append', metavar='FILE',
                         help='Filter by a local list (host:port or IPv4 and port columns), '
                              'ProxyBroker report, saved JSON page or - for redirected stdin')
    command.add_argument('--collection', help='Private collection ID from proxybroker scopes')
    command.add_argument('--collection-revision', type=int, help='Approved collection revision')
    command.add_argument('--profile', help='Saved profile ID without revision suffix')
    command.add_argument('--profile-revision', type=int, help='Approved profile revision')
    command.add_argument('--confirm-owner', required=launch, action='store_true',
                         help='Confirm permission for every endpoint (required for --data and run)')
    command.add_argument('--max-latency-ms', '--max-latency', type=float, metavar='MS',
                         help='Require a recorded latency at or below this positive millisecond value')
    command.add_argument('--sort', choices=('latency', 'speed'),
                         help='Fastest measured results first, unknown timings last')


def _workbench_directory(command):
    command.add_argument('--workbench-data', action='append', metavar='DIR',
                         help='Use this private directory and keep the original --data FILE address filter')


def _split_directory(args):
    """Keep 0.3.2 --data FILE independent of the approved Workbench source."""
    if args.workbench_data:
        if (len(args.workbench_data) != 1 or getattr(args, 'file', None) is not None
                or args.data and (len(args.data) != 1 or args.input_file)):
            raise BrokerError('invalid_arguments')
        args.input_file = args.data or args.input_file
        args.data = args.workbench_data[0]
    elif getattr(args, 'file', None) is not None:
        if args.data:
            if len(args.data) != 1 or args.input_file:
                raise BrokerError('invalid_arguments')
            args.input_file, args.data = args.data, None
    elif not args.data or args.command == 'serve' and len(args.data) != 1:
        raise BrokerError('invalid_arguments')
    else:
        args.data = args.data[-1]


def _cli_source(args):
    selection = (args.collection, args.collection_revision, args.profile, args.profile_revision)
    if args.command in ('find', 'grab'):
        _split_directory(args)
    if args.data is None:
        if any(value is not None for value in selection):
            raise BrokerError('invalid_arguments')
        return None
    source = PrivateCollection(args.data, *selection)
    _check_source(None, source, args.confirm_owner)
    return source


def _log_option(parser, dest):
    parser.add_argument('--log', dest=dest, choices=_LOG_LEVELS, nargs='?', action='append', const='WARNING',
                        help='Log local selection or listener status on stderr at this level (default CRITICAL)')


def _local_logger(level):
    # Keep host logging configuration and potentially sensitive library logs
    # out of this invocation, even at DEBUG or NOTSET.
    logger = logging.Logger('proxybroker', level)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(name)s - %(message)s', '[%H:%M:%S]'))
    logger.addHandler(handler)
    return logger


def _log_selection(level, command, source, count):
    logger = _local_logger(level)
    logger.debug('%s source: %s', command, 'private collection' if source else 'Fresh JSON')
    if not count:
        logger.warning('%s: no matching saved results', command)
    logger.info('%s: selected %d', command, count)


def _parser() -> argparse.ArgumentParser:
    from . import queue as proxybroker

    parser = _Parser(prog='proxy-workbench proxybroker', description=proxybroker.__doc__, allow_abbrev=False)
    _log_option(parser, 'global_log')
    _ssl_option(parser, 'global_ssl')
    _judge_option(parser, 'global_judges')
    parser.add_argument('-v', '--version', action='version', version=f'Proxy Workbench {__version__}')
    parser.add_argument('--provider', '--providers', dest='provider_files', action='append', metavar='FILE',
                        help='One or more local .txt or .list filters for find/grab/serve')
    parser.add_argument('--show-stats', action='store_true',
                        help='Print local find/grab selection counts as JSON on stderr')
    parser.add_argument('-t', '--timeout', dest='global_timeout', action='append', type=int,
                        help='Personal listener timeout in seconds (find/grab accept only the legacy default 8)')
    parser.add_argument('--max-conn', dest='global_connections', action='append', type=int,
                        help='Concurrent listener clients (find/grab accept only the legacy default 200)')
    parser.add_argument('--max-tries', dest='global_tries', action='append', choices=('1', '2', '3'),
                        help='Pre-connection dial cap for serve, legacy default 3 for offline find/grab')
    commands = parser.add_subparsers(dest='command', required=True)
    launch = commands.add_parser('run', allow_abbrev=False,
                                 help='Run a trusted local Python script with the temporary proxybroker import')
    _source_options(launch, launch=True)
    _post_option(launch)
    launch.add_argument('script', help='Trusted local .py script, executed with your normal Python permissions')
    launch.add_argument('script_args', nargs=argparse.REMAINDER, help='Arguments passed to the script')
    scopes = commands.add_parser('scopes', allow_abbrev=False, help='List private collection and profile revisions')
    scopes.add_argument('--data', required=True, help='Local Workbench data directory')
    review = commands.add_parser('preflight', allow_abbrev=False,
                                 help='Check a ProxyBroker 0.3.2 serve command offline, without opening a port',
                                 epilog='Example: preflight -- proxybroker serve --types HTTP --port 8181')
    _workbench_directory(review)
    review.add_argument('--account', action='append', help='Optionally compare one file-vault account by ID')
    review.add_argument('--revision', action='append', type=int, help='Approved revision of this account')
    review.add_argument('--confirm-owner', action='store_true', help='Approve reading the selected account')
    review.add_argument('--passphrase-stdin', action='store_true', help='Read the vault passphrase from a private pipe')
    review.add_argument('--check-files', action='store_true',
                        help='Read the named local filters for a confirmed account and pin a matching review')
    review.add_argument('--line-stdin', action='store_true', help='Read a single quoted command from stdin instead of -- ARGS')
    review.add_argument('legacy', nargs=argparse.REMAINDER, help='Use -- followed by the old serve command and arguments')
    proof = commands.add_parser('post-check', allow_abbrev=False,
                                help='Review or separately approve one empty POST to your own checked HTTPS service')
    proof.add_argument('--workbench-data', dest='data', required=True, action='append', metavar='DIR')
    proof.add_argument('--account', action='append', required=True)
    proof.add_argument('--revision', type=int, action='append', required=True)
    proof.add_argument('--target', action='append', required=True, metavar='HTTPS_URL',
                       help='Your exact previously verified GET URL without a query')
    proof.add_argument('--passphrase-stdin', action='store_true', help='Read one line from a private pipe')
    proof.add_argument('--confirm-owner', action='count', required=True, help='Confirm ownership of account and service')
    proof.add_argument('--confirm-post', action='append', metavar='REVIEW_SHA256',
                       help='Send one empty POST. Use only a test path where this cannot cause an unwanted action')
    serve = commands.add_parser('serve', allow_abbrev=False,
                                help='Serve one recently checked account from your encrypted file on loopback')
    for command in (review, serve):
        command.add_argument('--script', action='append', metavar='FILE.py',
                             help='Pin a trusted server script with --check-files, or run it with --confirm-preflight')
        command.add_argument('--script-arg', dest='script_args', action='append', metavar='ARG',
                             help='One script argument in order (repeatable). Use {port} for the assigned port')
    serve.add_argument('--data', action='append',
                       help='Private directory with Desktop stopped, or an address filter with --workbench-data')
    _workbench_directory(serve)
    serve.add_argument('--post', action='count',
                       help='Require the matching verified post-check result. The listener never sends a POST')
    serve.add_argument('-i', '--input-file', action='append', metavar='FILE',
                       help='Require the selected account in this local address list, report or redirected stdin (-)')
    serve.add_argument('--provider', '--providers', dest='providers', nargs='+', action='extend', metavar='FILE',
                       help='Require the selected account in at least one of these local .txt or .list files')
    serve.add_argument('-s', '--strict', action='store_true',
                       help='Require every named scheme to match the one selected account transport')
    _log_option(serve, 'log')
    serve.add_argument('--host', default=_LOOPBACK, help='Only 127.0.0.1 is allowed')
    serve.add_argument('--port', type=int, default=0, help='0 for automatic allocation or a free port 1024–65535')
    serve.add_argument('--seconds', type=int, default=300, help='Listener lifetime in seconds (1–900)')
    serve.add_argument('-t', '--timeout', type=int, action='append', metavar='SECONDS',
                       help='Bound each handshake, upstream connection, HTTP response header and relay idle wait (1–8)')
    serve.add_argument('--max-conn', type=int, action='append', metavar='N',
                       help='Accept at most N concurrent TCP clients, including handshakes (1–24)')
    serve.add_argument('--max-tries', action='append', choices=('1', '2', '3'),
                       help='Limit pre-connection TCP dials to the same account. Never replay a request')
    serve.add_argument('--min-req-proxy', type=int, action='append', metavar='N',
                       help='Evaluate the selected account after at least N requests (default 5)')
    serve.add_argument('--max-error-rate', type=float, action='append', metavar='FRACTION',
                       help='Stop accepting clients above this fraction of failed exchanges (0–1)')
    serve.add_argument('--http-allowed-codes', type=int, nargs='+', action='append', metavar='CODE',
                       help='Allow only these final plain HTTP codes (200–599). TLS remains opaque')
    serve.add_argument('--backlog', type=int, action='append', metavar='N',
                       help='Requested TCP listen queue length (1–100, default 100)')
    serve.add_argument('--prefer-connect', action='count',
                       help='Require CONNECT for plain HTTP on this HTTP(S) account, with no fallback')
    serve.add_argument('--types', nargs='+', help='Require the selected account to use one of these upstream schemes')
    serve.add_argument('--max-resp-time', type=float, action='append', metavar='SECONDS',
                       help='Require the latest account check to be at or below this response time')
    serve.add_argument('-c', '--countries', nargs='+', help='Require a matching recorded country on the selected account')
    serve.add_argument('-l', '--limit', type=int, help='Positive pool cap. Only one selected account can be used')
    mode = serve.add_mutually_exclusive_group(required=True)
    mode.add_argument('--list-accounts', action='store_true', help='Show account IDs and revisions locally, without serving')
    mode.add_argument('--account', help='One account ID from --list-accounts')
    serve.add_argument('--revision', type=int, help='Approved revision of this account')
    serve.add_argument('--confirm-owner', action='store_true', help='Approve local use of this personal account')
    serve.add_argument('--dns-profile', nargs=2, metavar=('EXPORT', 'SELECTION'), action='append',
                       help='Use a saved DNS Lab DoT/DoH selection for this upstream only')
    serve.add_argument('--ca-file', action='append', metavar='PEM', help='Local CA bound to the DNS selection')
    serve.add_argument('--confirm-dns', action='store_true', help='Approve this local DNS server and CA')
    serve.add_argument('--confirm-credentials', action='store_true', help='Allow a private export containing logins')
    serve.add_argument('--udp-target', action='append', metavar='IPv4:PORT',
                       help='Serve UDP ASSOCIATE only, to one application on your UDP echo host')
    serve.add_argument('--confirm-udp', action='store_true',
                       help='Approve the live authenticated UDP check and this exact destination')
    serve.add_argument('--pac', action='append', metavar='FILE', help='Use one local host-only corporate PAC')
    serve.add_argument('--confirm-sha256', action='append', metavar='HASH', help='Approved SHA-256 of that PAC')
    serve.add_argument('--approved-proxy', action='append', metavar='URI', help='One matching employer proxy URI')
    serve.add_argument('--confirm-owned-host', action='append', metavar='NAME',
                       help='Allow CONNECT to this exact owned name on port 443 if the PAC agrees (repeatable)')
    serve.add_argument('--confirm-direct-host', action='append', metavar='NAME',
                       help='Require an explicit PAC DIRECT decision for this exact confirmed owned host only (repeatable)')
    serve.add_argument('--preview-pac', action='store_true', help='Verify PAC and selected account without listening')
    serve.add_argument('--confirm-preflight', action='append', metavar='SHA256',
                       help='Require the matching preflight digest and monitor the TLS requirement or approved local files')
    serve.add_argument('--passphrase-stdin', action='store_true', help='Read one line from a private pipe')
    serve.add_argument('--json', action='store_true', help='Emit the local address as JSON')
    for name in ('find', 'grab'):
        command = commands.add_parser(name, allow_abbrev=False, help='Filter local checked results')
        _source_options(command)
        if name == 'find':
            _level_option(command)
            _post_option(command)
            command.add_argument('--dnsbl', nargs='+', action='extend', metavar='ZONE',
                                 help='Require saved clear DNSBL answers for all named zones in a private collection')
        _log_option(command, 'log')
        command.add_argument('--provider', '--providers', dest='providers', nargs='+', action='extend', metavar='FILE',
                             help='Select entries in any of these local .txt or .list files (up to 16)')
        command.add_argument('-p', '--types', nargs='+', help='Endpoint schemes: ' + ', '.join(_TYPES))
        command.add_argument('-s', '--strict', action='store_true',
                             help='Require all requested HTTP, HTTPS or SOCKS5 checks in one private result')
        command.add_argument('-c', '--countries', nargs='+', help='Two-letter endpoint country codes')
        command.add_argument('-l', '--limit', type=int, default=0, help='Maximum results, 0 for all')
        for flag, value in (('--timeout', '8'), ('--max-conn', '200'), ('--max-tries', '3')):
            names = ('-t', flag) if flag == '--timeout' else (flag,)
            command.add_argument(*names, choices=(value,), action='append',
                                 help='Accept the legacy default only. No connections are made')
        command.add_argument('--show-stats', action='store_true', default=argparse.SUPPRESS,
                             help='Print local selection counts as JSON on stderr')
        command.add_argument('--page-size', type=int, help=f'JSON page of 1–{_MAX_PAGE} items, requires limit 0')
        command.add_argument('--cursor', help='Resume a JSON page with the same source and filters')
        command.add_argument('-o', '--outfile', action='append', metavar='FILE',
                             help='Write a new private local file atomically (default: stdout)')
        output = command.add_mutually_exclusive_group()
        output.add_argument('-f', '--format', type=str.lower, choices=_FORMATS, action='append', nargs='?', const='default',
                            help='default/text: URI lines, txt: host:port lines, json: array or page')
        output.add_argument('--json', dest='format', action='append_const', const='json')
    return parser


def _provider_args(argv):
    """Expand provider and judge lists and keep a bare --log from consuming the command name."""
    argv = list(sys.argv[1:] if argv is None else argv)
    repeat = None
    options = ('--provider', '--providers', '--judge', '--judges')
    for index, token in enumerate(argv):
        if token in ('find', 'grab', 'serve', 'scopes', 'run', 'preflight'):
            # Refuse malformed SSL switches before argparse can expand
            # -ssl1 to -s -s -l1. Never interpret a 'run' script's own args.
            if token in ('find', 'grab', 'serve') and any(
                    part.startswith('-ssl') and (token == 'serve' or part != '-ssl') for part in argv[index + 1:]):
                raise BrokerError('invalid_arguments')
            yield from argv[index:]
            return
        if token == '--log' and index + 1 < len(argv) and argv[index + 1] in ('find', 'grab', 'serve'):
            token = '--log=WARNING'
        if token.startswith('-'):
            repeat = token if token in options else None
        elif repeat and argv[index - 1] not in options:
            yield repeat
        yield token


def _connection_value(before, after):
    """A connection option can occur once, on either side of the command."""
    values = (before or []) + (after or [])
    if len(values) > 1:
        raise BrokerError('invalid_arguments')
    return int(values[0]) if values else None


def _write_stream(stream, content):
    try:
        if stream is not sys.stdout and type(stream) not in (io.StringIO, _ScriptReport):
            if type(stream) is not io.TextIOWrapper or not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError
        if stream is None or stream.write(content) != len(content):
            raise ValueError
    except (OSError, ValueError, TypeError):
        raise BrokerError('output_unavailable') from None


def _script_format(format):
    if format is not None and (type(format) is not str or format not in ('default', 'json')):
        raise BrokerError('invalid_arguments')


class _ScriptReport(io.StringIO):
    """A named output is published only on successful completion of its writer."""

    def __init__(self, destination, check_scope):
        self.check_scope = check_scope
        super().__init__()
        self.destination = destination


@contextmanager
def _report(outfile):
    if type(outfile) is not _ScriptReport:
        yield
        return
    outfile.check_scope()
    if outfile.closed:
        raise BrokerError('output_unavailable')
    with outfile:
        yield
        if outfile.closed:
            raise BrokerError('output_unavailable')
        _save(outfile.destination, outfile.getvalue())


def _script_data(paths):
    from .queue import _input_data

    # Snapshot through EOF once. Never expose a file to reopen after validation.
    data = _input_data(argparse.Namespace(input_file=paths))
    _addresses(data)
    return io.StringIO(data) if data is not None else None


def _script_output(path, check_scope):
    return sys.stdout if path == '-' else _ScriptReport(_destination(path, None), check_scope)


class _ScriptOption(argparse.Action):
    """Apply saved-result rules inside an ordinary caller-owned argparse group."""

    def __init__(self, *args, check_scope, convert=None, repeat=False, **kwargs):
        self._check_scope = check_scope
        self._convert = convert
        self._repeat = repeat
        # A parser can be reused. Track explicit options per namespace without
        # polluting vars(args), retaining old streams or confusing -l0 with omission.
        self._seen = WeakValueDictionary()
        super().__init__(*args, **kwargs)

    @property
    def default(self):
        # Even a parse using only defaults needs a live temporary import.
        self._check_scope()
        return self._default

    @default.setter
    def default(self, value):
        self._default = value

    def __call__(self, parser, namespace, values, option_string=None):
        self._check_scope()
        if self.dest == argparse.SUPPRESS:
            if option_string in ('-v', '--version'):
                print(f'{parser.prog} Proxy Workbench {__version__}')
            else:
                parser.print_help()
            parser.exit()
        if not self._repeat and self._seen.get(id(namespace)) is namespace:
            raise BrokerError('invalid_arguments')
        self._seen[id(namespace)] = namespace
        value = self.const if self.nargs == 0 else values
        if self._repeat:
            value = [*(getattr(namespace, self.dest, None) or ()), value]
        if self._convert:
            try:
                value = self._convert(value)
            except BrokerError:
                raise
            except (TypeError, ValueError, OverflowError):
                raise BrokerError('invalid_arguments') from None
        setattr(namespace, self.dest, value)


def _script_log(value):
    if value is not None and value not in _LOG_LEVELS:
        raise BrokerError('invalid_arguments')
    return value


def _script_limit(value):
    limit = int(value)
    if limit < 0:
        raise BrokerError('invalid_limit')
    return limit


class _ScriptArguments:
    """Composable 0.3.2 options for trusted wrappers in one saved-result scope."""

    def __init__(self, check_scope, source):
        self.check_scope = check_scope
        self.source = source

    def _add(self, group, *names, **kwargs):
        self.check_scope()
        group.add_argument(*names, action=_ScriptOption, check_scope=self.check_scope, **kwargs)

    def _private(self, value):
        if self.source is None:
            raise BrokerError('unsupported_mode')
        return value

    def _providers(self, paths):
        if len(paths) > 16 or not _local_path(paths[-1]).lower().endswith(('.txt', '.list')):
            raise BrokerError('unsupported_mode')
        return paths

    def _judges(self, urls):
        _judges(urls, self.source)
        return urls

    def add_broker_args(self, group):
        def fixed(value, expected):
            if value != str(expected):
                raise BrokerError('invalid_arguments')
            return expected

        for name, default in (('--timeout', 8), ('--max-conn', 200), ('--max-tries', 3)):
            aliases = ('-t',) if name == '--timeout' else ()
            self._add(group, name, *aliases, default=default, convert=lambda v, d=default: fixed(v, d),
                      help=f'Saved results accept only the legacy default {default}')
        self._add(group, '--judge', dest='judges', repeat=True, convert=self._judges,
                  help='Require saved evidence for this exact private judge URL')
        self._add(group, '--provider', dest='providers', repeat=True, convert=self._providers,
                  help='Restrict results to a local .list or .txt file')
        self._add(group, '--verify-ssl', '-ssl', nargs=0, const=True, default=False, convert=self._private,
                  help='Require saved verified HTTPS evidence')
        self._add(group, '--log', nargs='?', default=logging.CRITICAL, convert=_script_log,
                  help='Logging level: ' + ', '.join(_LOG_LEVELS))
        self._add(group, '--version', '-v', dest=argparse.SUPPRESS, default=argparse.SUPPRESS, nargs=0,
                  help='Show the Workbench version and exit')

    def add_find_args(self, group):
        def protocols(values):
            _codes(values)
            return [value.upper() for value in values]

        def levels(values):
            if any(not value.isascii() or value.title() not in _HTTP_LEVELS.values() for value in values):
                raise BrokerError('invalid_arguments')
            return self._private([value.title() for value in values])

        def dnsbl(values):
            _dnsbl(values, self.source)
            return values

        self._add(group, '--types', nargs='+', required=True, convert=protocols,
                  help='Saved protocols: ' + ', '.join(_TYPES))
        self._add(group, '--lvl', dest='anon_lvl', nargs='+', convert=levels,
                  help='Recorded HTTP levels for a private judge')
        self._add(group, '--data', convert=lambda path: _script_data([path]), help='Local address list or -')
        self._add(group, '--dnsbl', nargs='+', convert=dnsbl, help='Require saved DNSBL answers')
        self._add(group, '--post', nargs=0, const=True, default=False, convert=self._private,
                  help='Select saved POST evidence')
        self._add(group, '--strict', '-s', nargs=0, const=True, default=False,
                  help='Require every protocol in one private result')

    def add_grab_args(self, group):
        def countries(values):
            _codes(values, countries=True)
            return values

        self._add(group, '--countries', '-c', nargs='+', convert=countries, help='Two-letter country codes')

    def add_serve_args(self, group):
        # Data only. No listener or serve command is installed in this scope.
        def loopback(value):
            if value != _LOOPBACK:
                raise BrokerError('unsupported_mode')
            return value

        self._add(group, '--host', default=_LOOPBACK, convert=loopback, help='Local configuration only')
        self._add(group, '--port', default=8888, convert=int)
        self._add(group, '--max-tries', dest='srv_max_tries', convert=int)
        self._add(group, '--min-req-proxy', default=5, convert=int)
        self._add(group, '--max-error-rate', default=0.5, convert=float)
        self._add(group, '--max-resp-time', default=8, convert=int)
        self._add(group, '--prefer-connect', nargs=0, const=True, default=False)
        self._add(group, '--http-allowed-codes', nargs='+', convert=lambda values: list(map(int, values)))
        self._add(group, '--backlog', default=100, convert=int)

    def add_limit_arg(self, group, _def=0, _help='The maximum number of working proxies'):
        self._add(group, '--limit', '-l', default=_def, convert=_script_limit, help=_help)

    def add_outfile_arg(self, group):
        self._add(group, '--outfile', '-o', default=sys.stdout,
                  convert=lambda path: _script_output(path, self.check_scope),
                  help='Write a new private report with handle or outformat')

    def add_format_arg(self, group):
        def output_format(value):
            if value is not None:
                value = value.lower()
            _script_format(value)
            return value

        self._add(group, '--format', '-f', nargs='?', convert=output_format,
                  help='Queue report format: default or json')

    def add_show_stats_arg(self, group):
        self._add(group, '--show-stats', nargs=0, const=True, default=False,
                  help='Request selection statistics from the wrapper')

    def add_help_arg(self, group):
        self._add(group, '--help', '-h', dest=argparse.SUPPRESS, default=argparse.SUPPRESS,
                  nargs=0, help='Show this help message and exit')


class _ScriptParser(_Parser):
    """The saved-result subset of the 0.3.2 namespace for queue scripts."""

    def __init__(self, check_scope, *, private):
        super().__init__(prog='proxybroker', allow_abbrev=False)
        self._check_scope = check_scope
        self.add_argument('-v', '--version', action='version', version=f'Proxy Workbench {__version__}')
        _log_option(self, 'log')
        _ssl_option(self, 'verify_ssl')
        _judge_option(self, 'judges')
        self.add_argument('--provider', dest='providers', action='append')
        self.add_argument('-t', '--timeout', choices=('8',), action='append')
        self.add_argument('--max-conn', choices=('200',), action='append')
        self.add_argument('--max-tries', choices=('3',), action='append')
        commands = self.add_subparsers(dest='command', required=True, parser_class=_Parser)
        for name in ('find', 'grab'):
            command = commands.add_parser(name, allow_abbrev=False)
            if name == 'find':
                # Reject filters requiring evidence absent from Fresh JSON
                # before reading stdin or accepting an output path.
                if private:
                    _level_option(command)
                    _post_option(command)
                else:
                    command.set_defaults(anon_lvl=None, post=False)
                command.add_argument('--types', nargs='+', required=True, action='append')
                command.add_argument('--data', dest='input_file', action='append')
                command.add_argument('--dnsbl', nargs='+', action='extend')
                command.add_argument('-s', '--strict', action='store_true')
            command.add_argument('-c', '--countries', nargs='+', action='append')
            command.add_argument('-l', '--limit', type=int, action='append')
            command.add_argument('-f', '--format', type=str.lower, nargs='?', const='default',
                                 choices=('default', 'json'), action='append')
            command.add_argument('-o', '--outfile', action='append')
            command.add_argument('--show-stats', action='store_true')

    def parse_args(self, args=None, namespace=None):
        self._check_scope()
        if args is not None and (type(args) not in (list, tuple) or any(type(arg) is not str for arg in args)):
            raise BrokerError('invalid_arguments')
        ns = super().parse_args(_provider_args(args), namespace)
        if (ns.verify_ssl or 0) > 1:
            raise BrokerError('invalid_arguments')
        ns.verify_ssl = bool(ns.verify_ssl)
        for key, default in (('timeout', '8'), ('max_conn', '200'), ('max_tries', '3'),
                             ('log', logging.CRITICAL), ('countries', None), ('limit', 0),
                             ('outfile', '-'), ('format', None), ('types', None)):
            if hasattr(ns, key):
                values = getattr(ns, key)
                if len(values or ()) > 1:
                    raise BrokerError('invalid_arguments')
                setattr(ns, key, values[0] if values else default)
        ns.timeout, ns.max_conn, ns.max_tries = int(ns.timeout), int(ns.max_conn), int(ns.max_tries)
        if ns.command == 'find':
            _codes(ns.types)
            ns.types = [name.upper() for name in ns.types]
            ns.data = _script_data(ns.input_file)
            del ns.input_file
        _script_format(ns.format)
        ns.outfile = _script_output(ns.outfile, self._check_scope)
        return ns


def _script_cli(parser, argv, broker_class, source):
    """Run a 0.3.2 command inside the already pinned import, never reopen its source."""
    from .queue import _legacy_rows, _summary

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise BrokerError('wrong_loop')
    args = parser.parse_args(argv)
    broker = broker_class(providers=args.providers, judges=args.judges, verify_ssl=args.verify_ssl,
                          timeout=args.timeout, max_conn=args.max_conn, max_tries=args.max_tries)
    filters = dict(countries=args.countries, limit=args.limit)
    if args.command == 'find':
        filters.update(types=_cli_types(args, broker._judges), data=args.data, strict=args.strict,
                       dnsbl=args.dnsbl, post=args.post)

    async def select():
        # The private queue is unbounded. Await success before publishing any
        # bytes, including the opening JSON bracket on a failed selection.
        await getattr(broker, args.command)(**filters)
        return await _legacy_rows(broker.queue)

    # Preserve the idle loop used by module-level gather in older scripts.
    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        rows = runner.run(select())
    with _report(args.outfile):
        _write_stream(args.outfile, _render(rows, args.format, legacy_output=True))
    if args.log != logging.CRITICAL:
        _log_selection(args.log, args.command, source, len(rows))
    if args.show_stats:
        print(json.dumps(_summary(rows), sort_keys=True), file=sys.stderr)
