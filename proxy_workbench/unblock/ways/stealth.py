"""Short, opt-in trials of a server and the alternatives already allowed for this connection.

Only the browser hello and TLS record boundaries can change on the client alone.
Another transport, port, ECH configuration or multiplex protocol needs a matching server.
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from itertools import islice
import re
import time

from ..diagnosis.blocked_sites import REFUSALS
from ..diagnosis.diagnose import _frozen, _literal
from ..diagnosis.diagnose_net import SAMPLE, Visit
from ..nodes import options, profile
from ..nodes.model import MAX_NODES, Node, UnblockError


TRIES, SECONDS, BUDGET = 5, 3.0, 12.0
_BROWSERS = ('chrome', 'firefox')


@dataclass(frozen=True)
class Choice:
    original: Node = field(repr=False)
    method: str

    @property
    def node(self):
        if self.method in _BROWSERS:
            return self.original.replace(client_fingerprint=self.method)
        return self.original

    @property
    def fragment(self):
        return 'record' if self.method == 'records' else None

    @property
    def key(self):
        return self.original.key[:16], self.method


@dataclass(frozen=True)
class Result:
    choice: Choice | None
    suspect: str
    trials: tuple[dict, ...]
    ms: int

    def public(self):
        return dict(code='found' if self.choice else 'failed', suspect=self.suspect, ms=self.ms,
                    id=self.choice and self.choice.key[0], method=self.choice and self.choice.method,
                    trials=list(self.trials))


def _usable(node):
    opts = node.options
    for key in ('xhttp-opts', 'ech-opts', 'smux', 'reality-opts'):
        fields = opts.get(key, {})
        if type(fields) is not dict or fields.keys() - options.OPTIONS[key].keys():
            return False
    # Older stores may hold raw fields. A string such as "false" must not enable TLS here.
    flags = ('tls', 'skip-cert-verify', 'disable-sni', 'global-padding')
    if any(type(opts.get(key, False)) is not bool for key in flags):
        return False
    if any(type(opts.get('smux', {}).get(key, False)) is not bool for key in ('enabled', 'padding')):
        return False
    if any(type(opts.get(key, '')) is not str for key in ('network', 'sni', 'servername', 'fingerprint')):
        return False
    if 'fingerprint' in opts and not re.fullmatch('[a-fA-F0-9]{64}', opts['fingerprint']):
        return False
    if node.security == 'reality':
        key = opts['reality-opts'].get('public-key')
        if type(key) is not str or not options.decode(key, 32) or not (opts.get('tls') or node.kind == 'trojan'):
            return False
    if (node.security != 'reality' and not profile._certified(node)) or profile.is_local(node.server):
        return False
    # No extra discovery services or second endpoint in a short comparison.
    if opts.get('realm-opts') or opts.get('ip') or 'download-settings' in opts.get('xhttp-opts', {}):
        return False
    ech = opts.get('ech-opts', {})
    return (ech.get('enable', False) is False or ech.get('enable') is True
            and type(ech.get('config')) is str and bool(options.decode(ech['config'])))


def _method(node):
    opts = node.options
    if node.kind == 'hysteria2' and opts.get('ports'):
        return 'hopping'
    if (opts.get('ech-opts') or {}).get('enable') and node.security == 'tls':
        return 'ech'
    if node.transport in ('xhttp', 'ws'):
        return node.transport
    mux = opts.get('smux') or {}
    if mux.get('enabled'):
        return 'mux_padding' if mux.get('padding') else 'mux'
    if opts.get('global-padding'):
        return 'padding'
    if node.security == 'reality':
        return 'reality'
    if profile.needs_udp(node):
        return 'udp'
    return 'tcp'


def _changes(node):
    if profile.needs_udp(node):
        return
    if profile.fragmentable(node) and not _literal(node.sni or node.server):
        yield Choice(node, 'records')
    if node.kind in ('vless', 'vmess', 'trojan', 'anytls') and not (node.options.get('ech-opts') or {}).get('enable'):
        before = node.options.get('client-fingerprint')
        for browser in _BROWSERS:
            if browser != before:
                yield Choice(node, browser)


def _previous(nodes, remembered):
    """Reconstruct only choices still supported by an allowed server."""
    if remembered:
        for node in nodes:
            if node.key[:16] == remembered[0]:
                if remembered[1] == 'encrypted_dns' and not _literal(node.server):
                    return Choice(node, 'encrypted_dns')
                return next((item for item in (Choice(node, _method(node)), *_changes(node))
                             if item.key == remembered), None)


def _order(others, suspect):
    """Keep the original order within a method. Sample different methods before trying another of a kind."""
    prefer = ('xhttp', 'ws', 'ech', 'reality', 'tcp', 'mux_padding', 'padding', 'mux', 'hopping')
    if suspect in ('cut', 'throttled'):
        prefer = ('xhttp', 'ws', 'hopping', 'mux_padding', 'padding', 'mux', 'ech')
    elif suspect == 'sni_blocked':
        prefer = ('ech', 'reality', 'xhttp', 'ws')
    counts, rows = {}, []
    for choice in others:
        node, method = choice.original, choice.method
        key = method, node.port if node.port in (443, 80) else None
        count = counts.get(key, 0)
        counts[key] = count + 1
        rows.append(((suspect in ('dns_poisoned', 'dns_failed') and not _literal(node.server),
                      suspect == 'udp_blocked' and profile.needs_udp(node), count,
                      prefer.index(method) if method in prefer else len(prefer),
                      0 if node.port == 443 else 1 if node.port == 80 else 2), choice))
    return [choice for _, choice in sorted(rows, key=lambda row: row[0])]


def _hint(report):
    if getattr(report, 'via_tunnel', False):
        return 'unknown'
    codes = getattr(report, 'codes', ())
    return next((code for code in ('dns_poisoned', 'sni_blocked', 'throttled') if code in codes), 'unknown')


def _cut(first, again):
    return (_frozen(first) and _frozen(again) and not first.http.padded and not again.http.padded
            and all(page.outcome in ('reset', 'truncated') for page in (first.http, again.http))
            and abs(first.http.size - again.http.size) <= 1024)


def _outcome(visit, full):
    from ..service.sites import judge

    if visit.tcp in ('dns', 'invalid', 'unsupported', 'unreachable', 'refused'):
        return 'dns_failed' if visit.tcp == 'dns' else visit.tcp
    code = judge(visit)
    if (code == 'site_unreachable' and visit.tls == 'ok' and visit.http
            and (visit.http.outcome == 'slow' or _frozen(visit) and visit.http.outcome == 'stalled')):
        # A stall inside the first large TLS record can hide even the HTTP response head.
        return 'throttled'
    if code is None and (not 200 <= visit.http.status < 300 or full and visit.http.size < SAMPLE):
        return 'site_error'
    return code


def _endpoint(node):
    return node.server.rstrip('.'), node.port, profile.needs_udp(node)


def _alternatives(base, others, visit, suspect):
    priority = 'udp_blocked' if profile.needs_udp(base) else suspect
    alternatives = _order(others, 'dns_failed' if visit.tcp == 'dns' else priority)
    if visit.tcp in ('dns', 'invalid', 'unreachable', 'refused'):
        return alternatives
    changes = list(_changes(base))
    if suspect in ('cut', 'throttled', 'dns_poisoned') or visit.http:
        return [*alternatives, *changes]
    if suspect == 'sni_blocked' and changes and changes[0].fragment:
        return [changes[0], *alternatives, *changes[1:]]
    return [*changes[:2], *alternatives[:1], *changes[2:], *alternatives[1:]]


async def find(nodes, probe, *, report=None, remembered=None, selected=False, guard=lambda: None):
    """Probe the first server, or recheck a previous winner. `probe(choice)` opens HTTPS through that node.

    A reset alone does not identify a filter. The cause is a suspicion, inferred from a controlled
    change on the same server, a repeated cut, or a previous diagnosis of the network.
    """
    started = time.monotonic()
    udp = getattr(report, 'udp', None) if not getattr(report, 'via_tunnel', False) else None
    available = [node for node in dict.fromkeys(islice(nodes, MAX_NODES)) if _usable(node)]
    if not available:
        raise UnblockError('no_working_node')
    prefer_tcp = not selected and udp in ('closed', 'filtered') and any(map(profile.needs_udp, available))
    if prefer_tcp:
        available.sort(key=profile.needs_udp)
    base = available[0]
    # Use the existing direct diagnosis. Never disclose a server name to the system DNS to compare it.
    hint = _hint(report)
    ordinary = Choice(base, 'original')
    if (hint == 'dns_poisoned' and getattr(report, 'host', None) == base.server.rstrip('.')
            and not _literal(base.server) and not report.redirect and report.confidence != 'low'):
        ordinary = Choice(base, 'encrypted_dns')
    elif prefer_tcp and not profile.needs_udp(base):
        ordinary = Choice(base, _method(base))
        hint = 'udp_blocked'
    others = [Choice(node, _method(node)) for node in available[1:]]
    previous = _previous(available, remembered)
    if previous and previous.node == base and not previous.fragment:
        previous = None  # The same request as the ordinary one.
    pending = deque([previous, ordinary] if previous else [ordinary])
    suspect = hint
    full = suspect == 'throttled'
    trials, first, winner = [], None, None
    tried, missing, unreachable = set(), set(), set()

    def failed(node):
        return node.server.rstrip('.') in missing or _endpoint(node) in unreachable

    while pending and len(trials) < TRIES:
        choice = pending.popleft()
        if failed(choice.original):
            continue
        guard()
        wire = choice.node.key, choice.fragment
        if wire in tried and choice != ordinary:
            continue
        tried.add(wire)
        begin = time.monotonic()
        left = BUDGET - (begin - started)
        if left <= 0:
            break
        try:
            async with asyncio.timeout(min(SECONDS, left)):
                visit = await probe(choice)
        except TimeoutError:
            visit = Visit('timeout')
        except OSError:
            visit = Visit('reset')
        guard()
        code = _outcome(visit, full)
        size = visit.http.size if visit.http else 0
        trials.append(dict(method=choice.method, port=choice.original.port, code=code or 'ok', size=size,
                           ms=round(1000 * (time.monotonic() - begin))))
        if code is None:
            winner = choice
            if first is None:
                # A cached success alone does not establish a cause on this run.
                suspect = hint if choice == ordinary and ordinary.method != 'original' else 'unknown'
            elif first.http is None and first.tcp in ('ok', 'reset', 'timeout'):
                if choice.fragment:
                    suspect = 'sni_blocked'
                elif choice.method in _BROWSERS:
                    suspect = 'fingerprint'
                elif profile.needs_udp(base) and not profile.needs_udp(choice.original):
                    suspect = 'udp_blocked'
            break
        if code in REFUSALS or code == 'tls_intercepted':
            break
        full = full or _frozen(visit) or code == 'throttled'
        if visit.tcp == 'dns':
            missing.add(choice.original.server.rstrip('.'))
        elif visit.tcp in ('unreachable', 'refused'):
            unreachable.add(_endpoint(choice.original))
        # A remembered change can fail before sending anything. Skip even the original on that endpoint.
        if choice != ordinary and (first is not None or not failed(base)):
            continue
        if first is None:
            first = visit
            if _frozen(visit):
                pending.append(ordinary)
                continue
        if _cut(first, visit):
            suspect = 'cut'
        elif code == 'throttled':
            suspect = 'throttled'
        pending = deque(_alternatives(base, others, visit, suspect))
    return Result(winner, suspect if first or winner else 'unknown', tuple(trials),
                  round(1000 * (time.monotonic() - started)))
