"""Review and compile local domain lists, or explicitly fetch one known preset.

The compiler itself uses local inputs only: hosts files that sink names to 0.0.0.0/127.0.0.1/::/::1,
plain domain lists and the ``||domain^`` subset of the adblock syntax. Every other
adblock rule, including ``@@`` exceptions from a list, is refused and counted.

Integration interface (stable, offline, no side effects):

    load(sources, fmt='auto', plain='exact', exceptions=(), except_names=())
        -> (Blocklist, report)          sources/exceptions: iterables of pathlib.Path
    parse_text(text, fmt='auto', plain='exact') -> (patterns, stats)
    Blocklist.match(host) -> dict(blocked, rule, exception)
    Blocklist.blocks(host) -> bool
    Blocklist.document() / Blocklist.from_document(dict | str)
    merge_policy(blocklist, base_document) -> (document, report)

Patterns use the route_policy syntax: ``name`` is the exact name, ``*.name`` covers
subdomains only. ``||name^`` produces both. ``merge_policy`` prepends only block rules
to an existing route_policy or vpn_policy document, never adds an allow rule, and
validates the result with that module's own Policy class. Both policies block
unmatched destinations, so only blocks under an allow rule are emitted.

CLI: python -m proxy_workbench.domain_blocklist preset|inspect|compile|check|dns-export|policy --help
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys

from proxy_workbench.base import route_policy


SCHEMA = 1
KIND = 'proxy-workbench-domain-blocklist'
MAX_SOURCES = 32
MAX_SOURCE_BYTES = 32 * 1024 * 1024
MAX_DOCUMENT_BYTES = 64 * 1024 * 1024
MAX_ENTRIES = 1_000_000
MAX_LINE = 4096
SAMPLE_LINES = 10
FORMATS = ('auto', 'hosts', 'domains', 'adblock')
PLAIN = ('exact', 'subdomains')

# Typical hosts-file preamble, never a blocking decision.
_BOILERPLATE = frozenset((
    'localhost', 'localhost.localdomain', 'local', 'broadcasthost', 'ip6-localhost',
    'ip6-loopback', 'ip6-localnet', 'ip6-mcastprefix', 'ip6-allnodes', 'ip6-allrouters',
    'ip6-allhosts', '0.0.0.0',
))
_LOCAL = ('localhost', 'local', 'internal', 'lan', 'home.arpa', 'arpa')
# Element hiding and scriptlets: ##, #@#, #?#, #$#, #%# and their #@ forms.
_COSMETIC_START = re.compile(r'#@?[?$%]?#[^\s#]')
_COSMETIC_INLINE = re.compile(r'[^\s#]#@?[?$%]?#')
_ADBLOCK = re.compile(r'\|\|([^|^/$*@#\s]+)\^')


class BlocklistError(ValueError):
    """Fixed codes only, never file contents."""

    def __init__(self, code, **details):
        self.code = code
        self.details = details
        super().__init__(code)


class _Unsupported(Exception):
    def __init__(self, reason):
        self.reason = reason


def _name(text):
    """Normalize one DNS name: ASCII, lower case, no final dot, at least two labels."""
    if not text.isascii():
        raise _Unsupported('non_ascii_name')
    try:
        host = route_policy._host(text)
    except ValueError:
        raise _Unsupported('invalid_name') from None
    if not isinstance(host, str):
        raise _Unsupported('ip_address')
    if '.' not in host:
        raise _Unsupported('single_label')
    if host in _LOCAL or host.endswith(tuple('.' + s for s in _LOCAL)):
        raise _Unsupported('local_name')
    return host


def _plain(token, plain):
    if token.startswith('*.'):
        return ('*.' + _name(token[2:]),)
    if token.startswith('.'):
        raise _Unsupported('ambiguous_pattern')
    if '*' in token:
        raise _Unsupported('wildcard_pattern')
    if any(c in token for c in '/:|^$@'):
        raise _Unsupported('url_pattern')
    name = _name(token)
    return (name, '*.' + name) if plain == 'subdomains' else (name,)


def _adblock(line):
    if line.startswith('@@'):
        raise _Unsupported('list_exception_ignored')
    if _COSMETIC_START.match(line) or _COSMETIC_INLINE.search(line):
        raise _Unsupported('cosmetic')
    if len(line) > 1 and line.startswith('/') and line.endswith('/'):
        raise _Unsupported('regex')
    if '$' in line:
        raise _Unsupported('modifier')
    match = _ADBLOCK.fullmatch(line)
    if not match:
        raise _Unsupported('url_pattern')
    name = _name(match.group(1))
    return (name, '*.' + name)


def _hosts(tokens):
    if len(tokens) < 2:
        raise _Unsupported('ip_address' if _ip_like(tokens[0]) else 'malformed')
    try:
        if '%' in tokens[0]:
            raise ValueError
        sink = ipaddress.ip_address(tokens[0])
    except ValueError:
        raise _Unsupported('malformed') from None
    if not (sink.is_unspecified or sink.is_loopback):
        # Mapping a name to a real address is DNS substitution, which is out of scope.
        raise _Unsupported('redirect')
    result = []
    for token in tokens[1:]:
        if token.lower() in _BOILERPLATE:
            result.append(('boilerplate', None))
            continue
        try:
            result.append(('block', (_name(token),)))
        except _Unsupported as exc:
            result.append(('unsupported', exc.reason))
    return result


def _ip_like(token):
    try:
        ipaddress.ip_address(token.split('%')[0])
        return True
    except ValueError:
        return False


def _strip_comment(line):
    """An inline ``#`` comment needs preceding whitespace; ``a##b`` is a cosmetic rule."""
    return re.split(r'\s#', line, maxsplit=1)[0].strip()


def parse_line(line, fmt='auto', plain='exact'):
    """Return a list of events: ('block', patterns) | ('comment'|'blank'|'boilerplate', None)
    | ('unsupported', reason)."""
    line = line.strip()
    if not line:
        return [('blank', None)]
    if len(line) > MAX_LINE:
        return [('unsupported', 'line_too_long')]
    if any((ord(c) < 32 and c != '\t') or c == '\x7f' for c in line):
        return [('unsupported', 'control_characters')]
    try:
        if line.startswith('#'):
            if fmt in ('auto', 'adblock') and _COSMETIC_START.match(line):
                raise _Unsupported('cosmetic')
            return [('comment', None)]
        if fmt in ('auto', 'adblock') and (line.startswith('!') or re.fullmatch(r'\[[^\]]*\]', line)):
            return [('comment', None)]
        if fmt == 'adblock' or (fmt == 'auto' and (line[0] in '|@/' or '^' in line or '$' in line
                                                     or _COSMETIC_INLINE.search(line))):
            return [('block', _adblock(line))]
        line = _strip_comment(line)
        if not line:
            return [('comment', None)]
        tokens = line.split()
        if fmt == 'hosts' or (fmt == 'auto' and _ip_like(tokens[0])):
            return _hosts(tokens)
        if line.startswith(('||', '@@')):
            raise _Unsupported('wrong_format')
        if len(tokens) > 1:
            raise _Unsupported('wrong_format' if _ip_like(tokens[0]) else 'malformed')
        return [('block', _plain(line, plain))]
    except _Unsupported as exc:
        return [('unsupported', exc.reason)]


def _new_stats():
    return dict(lines=0, blank=0, comments=0, boilerplate=0, accepted=0, unsupported={})


def parse_text(text, fmt='auto', plain='exact', stats=None):
    if fmt not in FORMATS or plain not in PLAIN:
        raise BlocklistError('invalid_arguments')
    stats = _new_stats() if stats is None else stats
    patterns = []
    for number, line in enumerate(text.splitlines(), 1):
        stats['lines'] += 1
        for kind, value in parse_line(line, fmt, plain):
            if kind == 'block':
                stats['accepted'] += 1
                patterns.extend(value)
                if len(patterns) > MAX_ENTRIES:
                    raise BlocklistError('too_many_entries')
            elif kind == 'unsupported':
                entry = stats['unsupported'].setdefault(value, dict(count=0, lines=[]))
                entry['count'] += 1
                if len(entry['lines']) < SAMPLE_LINES and number not in entry['lines']:
                    entry['lines'].append(number)
            else:
                stats[{'blank': 'blank', 'comment': 'comments', 'boilerplate': 'boilerplate'}[kind]] += 1
    return patterns, stats


def _suffixes(name):
    """Proper parent names with at least two labels, nearest first."""
    labels = name.split('.')
    return ('.'.join(labels[i:]) for i in range(1, len(labels) - 1))


def _wild_parent(name, wild):
    return next((s for s in _suffixes(name) if s in wild), None)


def _split(patterns):
    exact, wild = set(), set()
    for pattern in patterns:
        if pattern.startswith('*.'):
            wild.add(pattern[2:])
        else:
            exact.add(pattern)
    return exact, wild


def _reduce(exact, wild):
    """Drop names already covered by a broader ``*.`` pattern."""
    wild_kept = {w for w in wild if _wild_parent(w, wild) is None}
    exact_kept = {n for n in exact if _wild_parent(n, wild_kept) is None}
    return exact_kept, wild_kept, len(exact) - len(exact_kept) + len(wild) - len(wild_kept)


@dataclass(frozen=True, slots=True, init=False, repr=False, eq=False)
class Blocklist:
    """Immutable snapshot of exact names, subdomain patterns and user exceptions."""
    _exact: frozenset[str]
    _wild: frozenset[str]
    _except_exact: frozenset[str]
    _except_wild: frozenset[str]

    def __init__(self, block=(), exceptions=()):
        exact, wild, _ = _reduce(*_split(block))
        object.__setattr__(self, '_exact', frozenset(exact))
        object.__setattr__(self, '_wild', frozenset(wild))
        exact, wild, _ = _reduce(*_split(exceptions))
        object.__setattr__(self, '_except_exact', frozenset(exact))
        object.__setattr__(self, '_except_wild', frozenset(wild))

    def __len__(self):
        return len(self._exact) + len(self._wild)

    def patterns(self):
        return sorted(self._exact) + sorted('*.' + w for w in self._wild)

    def exceptions(self):
        return sorted(self._except_exact) + sorted('*.' + w for w in self._except_wild)

    @staticmethod
    def _hit(host, exact, wild):
        if host in exact:
            return host
        parent = _wild_parent(host, wild)
        return None if parent is None else '*.' + parent

    def match(self, host):
        """``host`` is a name or HTTP(S) URL. IP literals never match a domain list."""
        try:
            target = route_policy._target(host)
        except ValueError:
            raise BlocklistError('invalid_target') from None
        if not isinstance(target, str):
            return dict(host=str(target), blocked=False, rule=None, exception=None, reason='ip_literal')
        rule = self._hit(target, self._exact, self._wild)
        if rule is None:
            return dict(host=target, blocked=False, rule=None, exception=None, reason='not_listed')
        exception = self._hit(target, self._except_exact, self._except_wild)
        if exception is not None:
            return dict(host=target, blocked=False, rule=rule, exception=exception, reason='user_exception')
        return dict(host=target, blocked=True, rule=rule, exception=None, reason='listed')

    def blocks(self, host):
        try:
            return self.match(host)['blocked']
        except BlocklistError:
            return False

    def document(self):
        return dict(schema=SCHEMA, kind=KIND, block=self.patterns(), exceptions=self.exceptions())

    @classmethod
    def from_document(cls, value):
        try:
            if isinstance(value, (str, bytes)):
                if len(value) > MAX_DOCUMENT_BYTES:
                    raise ValueError
                value = json.loads(value, object_pairs_hook=route_policy.unique_fields)
            if (type(value) is not dict or set(value) != {'schema', 'kind', 'block', 'exceptions'}
                    or type(value['schema']) is not int or value['schema'] != SCHEMA or value['kind'] != KIND
                    or type(value['block']) is not list or type(value['exceptions']) is not list
                    or len(value['block']) + len(value['exceptions']) > MAX_ENTRIES):
                raise ValueError
            lists = []
            for items in (value['block'], value['exceptions']):
                parsed = []
                for item in items:
                    if type(item) is not str:
                        raise ValueError
                    parsed.extend(_plain(item, 'exact'))
                if parsed != items or len(set(parsed)) != len(parsed):
                    raise ValueError
                lists.append(parsed)
        except (ValueError, _Unsupported, RecursionError):
            raise BlocklistError('invalid_blocklist') from None
        result = cls(*lists)
        # Only the canonical form written by document(): sorted, reduced, no duplicates.
        if result.patterns() != lists[0] or result.exceptions() != lists[1]:
            raise BlocklistError('invalid_blocklist')
        return result


def _read_text(path, limit, *, confirm_sha256=None):
    path = Path(path)
    if str(path).startswith(('//', '\\\\')):
        raise BlocklistError('invalid_file')
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise BlocklistError('invalid_file')
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise BlocklistError('invalid_file')
            raw = stream.read(limit + 1)
    except OSError:
        raise BlocklistError('file_error') from None
    if len(raw) > limit:
        raise BlocklistError('file_too_large')
    # Check the very bytes we will decode, including a possible UTF-8 BOM.
    if confirm_sha256 is not None:
        if not re.fullmatch('[a-f0-9]{64}', confirm_sha256):
            raise BlocklistError('invalid_digest')
        if hashlib.sha256(raw).hexdigest() != confirm_sha256:
            raise BlocklistError('preview_changed')
    if b'\0' in raw:
        raise BlocklistError('binary_file')
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise BlocklistError('invalid_encoding') from None


def read_document(path, *, confirm_sha256=None):
    """Read bounded local JSON text for validation by Blocklist.from_document."""
    return _read_text(path, MAX_DOCUMENT_BYTES, confirm_sha256=confirm_sha256)


def load(sources, fmt='auto', plain='exact', exceptions=(), except_names=()):
    """Read local files only. ``exceptions`` and ``except_names`` are the user's own choices."""
    sources, exceptions, except_names = list(sources), list(exceptions), list(except_names)
    if not sources or len(sources) + len(exceptions) > MAX_SOURCES:
        raise BlocklistError('invalid_sources')
    return _compile(((Path(path).name, _read_text(path, MAX_SOURCE_BYTES)) for path in sources),
                    fmt, plain, (_read_text(path, MAX_SOURCE_BYTES) for path in exceptions), except_names)


def compile_texts(sources, exceptions=(), *, plain='exact'):
    """Compile already decoded local file contents. Never interpret client data as paths."""
    if not sources or len(sources) + len(exceptions) > MAX_SOURCES:
        raise BlocklistError('invalid_sources')
    for group in (sources, exceptions):
        for text in group:
            if type(text) is not str or '\0' in text or len(text.encode('utf-8')) > MAX_SOURCE_BYTES:
                raise BlocklistError('invalid_file')
    return _compile((('', text.removeprefix('\ufeff')) for text in sources), 'auto', plain,
                    (text.removeprefix('\ufeff') for text in exceptions), ())


def _compile(sources, fmt, plain, exceptions, except_names):
    report = dict(sources=[], exceptions=None, result=None, coverage=None)
    block = []
    for index, (name, text) in enumerate(sources, 1):
        patterns, stats = parse_text(text, fmt, plain)
        block.extend(patterns)
        if len(block) > MAX_ENTRIES:
            raise BlocklistError('too_many_entries')
        report['sources'].append(dict(source=index, name=name, **stats))

    allow, exception_stats = [], _new_stats()
    for text in exceptions:
        patterns, _ = parse_text(text, 'auto', 'exact', exception_stats)
        allow.extend(patterns)
    for text in except_names:
        patterns, _ = parse_text(text, 'auto', 'exact', exception_stats)
        allow.extend(patterns)
    if exception_stats['unsupported']:
        # A user exception that cannot be understood must not be silently dropped.
        raise BlocklistError('invalid_exception', unsupported=exception_stats['unsupported'])

    exact, wild = _split(block)
    duplicates = len(block) - len(exact) - len(wild)
    exact, wild, redundant = _reduce(exact, wild)
    exc_exact, exc_wild, _ = _reduce(*_split(allow))

    used = set()
    excepted = 0
    for name in list(exact):
        hit = name if name in exc_exact else _wild_parent(name, exc_wild)
        if hit is not None:
            used.add(hit if hit == name and name in exc_exact else '*.' + hit)
            exact.discard(name)
            excepted += 1
    for name in list(wild):
        hit = name if name in exc_wild else _wild_parent(name, exc_wild)
        if hit is not None:
            used.add('*.' + hit)
            wild.discard(name)
            excepted += 1
    # Keep only exceptions that carve a hole into a remaining ``*.`` block.
    kept = [e for e in exc_exact if _wild_parent(e, wild) is not None]
    kept += ['*.' + e for e in exc_wild if _wild_parent(e, wild) is not None]
    blocklist = Blocklist(sorted(exact) + ['*.' + w for w in sorted(wild)], kept)
    total_exceptions = len(exc_exact) + len(exc_wild)
    report['exceptions'] = dict(**exception_stats, patterns=total_exceptions, removed_blocks=excepted,
                                kept_inside_subdomain_blocks=len(kept),
                                unused=total_exceptions - len(used | set(kept)))
    report['result'] = dict(patterns=len(blocklist), exact=len(exact), subdomain_patterns=len(wild),
                            duplicates=duplicates, redundant=redundant, excepted=excepted)
    supported = sum(s['accepted'] for s in report['sources'])
    unsupported = sum(v['count'] for s in report['sources'] for v in s['unsupported'].values())
    report['coverage'] = dict(supported_rules=supported, unsupported_rules=unsupported,
                              ratio=round(supported / (supported + unsupported), 4) if supported + unsupported else None)
    return blocklist, report


# --- Compilation into an existing route_policy / vpn_policy document ---------------------------

def _key(pattern):
    return '.'.join(pattern.removeprefix('*.').split('.')[-2:])


def _covers(left, right):
    """Every name matched by ``right`` is matched by ``left``."""
    if not left.startswith('*.'):
        return left == right
    suffix = left[1:]
    return right[1:].endswith(suffix) if right.startswith('*.') else right.endswith(suffix)


def _intersects(left, right):
    """Name patterns form a suffix tree, so any overlap means one covers the other."""
    return _covers(left, right) or _covers(right, left)


def _base(value):
    if isinstance(value, (str, bytes)):
        if len(value) > route_policy.MAX_BYTES:
            raise BlocklistError('invalid_base')
        try:
            value = json.loads(value, object_pairs_hook=route_policy.unique_fields)
        except (ValueError, RecursionError):
            raise BlocklistError('invalid_base') from None
    if type(value) is not dict:
        raise BlocklistError('invalid_base')
    if 'app' in value:
        from proxy_workbench.vpn.policy.policy import Policy as VpnPolicy

        def check(document):
            VpnPolicy(document)
        kind = 'vpn_policy'
    else:
        check = route_policy.Policy
        kind = 'route_policy'
    try:
        check(value)
        rules = route_policy.Policy(dict(schema=value.get('schema'), rules=value.get('rules'))).document()['rules']
    except ValueError:
        raise BlocklistError('invalid_base') from None
    return value, rules, check, kind


def merge_policy(blocklist, base):
    """Prepend only the relevant block rules. The returned document passes ``check``."""
    if not isinstance(blocklist, Blocklist):
        raise BlocklistError('invalid_blocklist')
    value, rules, check, kind = _base(base)
    names = [(i, r) for i, r in enumerate(rules) if not _is_ip(r['match'])]
    allows, blocks = {}, {}
    for index, rule in names:
        (allows if rule['action'] == 'allow' else blocks).setdefault(_key(rule['match']), []).append(
            (index, rule['match']))

    emitted, default_blocked, shadowed = [], 0, 0
    for pattern in blocklist.patterns():
        key = _key(pattern)
        hits = [i for i, a in allows.get(key, ()) if _intersects(pattern, a)]
        if not hits:
            default_blocked += 1
            continue
        if all(any(j < i and _covers(b, pattern) for j, b in blocks.get(key, ())) for i in hits):
            shadowed += 1
            continue
        emitted.append(pattern)

    _, emitted_wild = _split(emitted)
    holes = [e for e in blocklist.exceptions()
             if ((e.startswith('*.') and e[2:] in emitted_wild)
                 or _wild_parent(e.removeprefix('*.'), emitted_wild) is not None)
             and any(_intersects(e, a) for _, a in allows.get(_key(e), ()))]
    if holes:
        # A first-match list of block rules cannot carve a user exception out of ``*.name``
        # without adding an allow rule, and this tool never widens a policy.
        raise BlocklistError('exception_inside_subdomain_block', count=len(holes))

    if len(emitted) > route_policy.MAX_RULES:
        raise BlocklistError('too_many_rules', needed=len(emitted), limit=route_policy.MAX_RULES)
    by_key = {}
    for pattern in emitted:
        by_key.setdefault(_key(pattern), []).append(pattern)
    kept, subsumed_blocks, blocked_allows = [], 0, 0
    for rule in rules:
        if not _is_ip(rule['match']) and any(_covers(p, rule['match']) for p in by_key.get(_key(rule['match']), ())):
            if rule['action'] == 'block':
                subsumed_blocks += 1
            else:
                blocked_allows += 1
            continue
        kept.append(rule)
    merged = [dict(match=p, action='block') for p in emitted] + kept
    if len(merged) > route_policy.MAX_RULES:
        raise BlocklistError('too_many_rules', needed=len(merged), limit=route_policy.MAX_RULES)
    document = dict(value, rules=merged)
    try:
        check(document)
    except ValueError:
        raise BlocklistError('incompatible_result') from None
    report = dict(policy=kind, emitted_blocks=len(emitted), already_blocked_by_default=default_blocked,
                  already_blocked_by_base=shadowed, base_blocks_subsumed=subsumed_blocks,
                  allow_rules_fully_blocked=blocked_allows, rule_count=len(merged))
    return document, report


def _is_ip(pattern):
    try:
        ipaddress.ip_network(pattern, strict=False)
        return True
    except ValueError:
        return False


# --- CLI --------------------------------------------------------------------------------------

def _write_new(path, document):
    path = Path(path)
    data = json.dumps(document, indent=2, ensure_ascii=True) + '\n'
    with path.open('x', encoding='utf-8') as stream:  # never overwrite
        try:
            stream.write(data)
        except BaseException:
            stream.close()
            path.unlink(missing_ok=True)
            raise


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BlocklistError('invalid_arguments')


def _load_args(args):
    return load(args.sources, fmt=args.format, plain=args.plain,
                exceptions=args.except_file or (), except_names=args.except_name or ())


def _run(args):
    if args.command == 'preset':
        from . import filter_presets
        return filter_presets.prepare(args), 0
    if args.command == 'inspect':
        return _load_args(args)[1], 0
    if args.command == 'compile':
        blocklist, report = _load_args(args)
        if args.strict and report['coverage']['unsupported_rules']:
            return dict(error='unsupported_rules', report=report), 2
        _write_new(args.output, blocklist.document())
        return dict(written=True, report=report), 0
    reviewed = args.confirm_sha256 if args.command == 'dns-export' else None
    if args.signed_filter is not None:
        from proxy_workbench.delivery.catalog import filter as asset_catalog_filter
        blocklist = asset_catalog_filter.read(args.signed_filter, confirm_sha256=reviewed)
    else:
        blocklist = Blocklist.from_document(read_document(args.list, confirm_sha256=reviewed))
    if args.command == 'dns-export':
        from . import filter_presets
        return filter_presets.export(blocklist, args.output), 0
    if args.command == 'check':
        return blocklist.match(args.target), 0
    document, report = merge_policy(blocklist, _read_text(args.base, route_policy.MAX_BYTES))
    _write_new(args.output, document)
    return dict(written=True, **report), 0


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.domain_blocklist', description=__doc__.split('\n')[0],
                     allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    from . import filter_presets
    presets = commands.add_parser('preset', allow_abbrev=False,
                                  help='list available presets offline or download one with explicit permission')
    presets.add_argument('--name', choices=tuple(filter_presets.PRESETS))
    presets.add_argument('--download', action='store_true', help='contact the selected HostlistsRegistry URL')
    presets.add_argument('--except-file', action='append', type=Path)
    presets.add_argument('--confirm-sha256', help='reviewed compiled list digest')
    presets.add_argument('--output', type=Path)
    export = commands.add_parser('dns-export', allow_abbrev=False, help='save AdGuard Home rules without global exceptions')
    export.add_argument('--confirm-sha256', help='require the reviewed SHA-256 of the compiled JSON file')
    export.add_argument('--output', type=Path, required=True)
    for name in ('inspect', 'compile'):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument('sources', nargs='+', type=Path, help='Saved local list files')
        command.add_argument('--format', choices=FORMATS, default='auto')
        command.add_argument('--plain', choices=PLAIN, default='exact',
                             help='How a bare domain line applies: exact name only, or name plus subdomains')
        command.add_argument('--except-file', action='append', type=Path, help='Your own exception list')
        command.add_argument('--except-name', action='append', help='One exception: name, *.name or ||name^')
        if name == 'compile':
            command.add_argument('--output', type=Path, required=True)
            command.add_argument('--strict', action='store_true', help='Fail on any unsupported rule')
    check = commands.add_parser('check', allow_abbrev=False)
    check.add_argument('target', help='Host name or HTTP(S) URL without credentials')
    policy = commands.add_parser('policy', allow_abbrev=False)
    for command in (check, export, policy):
        source = command.add_mutually_exclusive_group(required=True)
        source.add_argument('--list', type=Path, help='Compiled blocklist JSON')
        source.add_argument('--signed-filter', type=Path, metavar='DATA',
                            help='verify and use the signed filter selected in this Workbench folder')
    policy.add_argument('--base', type=Path, required=True, help='route_policy or vpn_policy JSON')
    policy.add_argument('--output', type=Path, required=True)
    try:
        result, status = _run(parser.parse_args(argv))
    except FileExistsError:
        print(json.dumps(dict(error='output_exists')), file=sys.stderr)
        return 2
    except OSError:
        print(json.dumps(dict(error='file_error')), file=sys.stderr)
        return 2
    except BlocklistError as exc:
        print(json.dumps(dict(error=exc.code, **exc.details)), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False), file=sys.stdout if status == 0 else sys.stderr)
    return status


if __name__ == '__main__':
    # Keep one BlocklistError identity when filter_presets imports this module.
    sys.modules.setdefault(__spec__.name, sys.modules[__name__])
    raise SystemExit(main())
