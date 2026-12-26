"""Short, opt-in trials of a server and the alternatives already allowed for this connection.

Only the browser hello and TLS record boundaries can change on the client alone.
Another transport, port, ECH configuration or multiplex protocol needs a matching server.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import ipaddress
from itertools import islice
import time

from ..diagnosis.blocked_sites import REFUSALS
from ..diagnosis.diagnose import _frozen
from ..diagnosis.diagnose_net import SAMPLE, Visit
from ..nodes import profile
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


def _literal(server):
    try:
        ipaddress.ip_address(server)
        return True
    except ValueError:
        return False


def _usable(node):
    if node.security not in ('tls', 'reality') or not profile.proven(node) or profile.is_local(node.server):
        return False
    opts = node.options
    # No extra discovery services or second endpoint in a short comparison.
    if opts.get('realm-opts') or (opts.get('xhttp-opts') or {}).get('download-settings'):
        return False
    ech = opts.get('ech-opts') or {}
    return not ech.get('enable') or bool(ech.get('config'))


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
        rows.append(((suspect == 'dns_poisoned' and not _literal(node.server),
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


async def find(nodes, probe, *, report=None, remembered=None, guard=lambda: None):
    """Probe the first server, or recheck a previous winner. `probe(choice)` opens HTTPS through that node.

    A reset alone does not identify a filter. The cause is a suspicion, inferred from a controlled
    change on the same server, a repeated cut, or a previous diagnosis of the network.
    """
    from ..service.sites import judge

    started = time.monotonic()
    udp = getattr(report, 'udp', None) if not getattr(report, 'via_tunnel', False) else None
    available = [node for node in dict.fromkeys(islice(nodes, MAX_NODES)) if _usable(node)
                 and not (udp == 'closed' and profile.needs_udp(node))]
    if not available:
        raise UnblockError('no_working_node')
    base = available[0]
    ordinary = Choice(base, 'original')
    changes = list(_changes(base))
    others = [Choice(node, _method(node)) for node in available[1:]]
    previous = next((item for item in [*changes, *others] if item.key == remembered), None)
    pending = [previous, ordinary] if previous else [ordinary]
    suspect = 'udp_blocked' if udp in ('closed', 'filtered') else _hint(report)
    trials, first, winner = [], None, None
    while pending and len(trials) < TRIES:
        guard()
        choice = pending.pop(0)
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
        code = judge(visit)
        size = visit.http.size if visit.http else 0
        if code is None and (not 200 <= visit.http.status < 400 or suspect == 'cut' and size < SAMPLE):
            code = 'site_error'
        trials.append(dict(method=choice.method, code=code or 'ok', size=size,
                           ms=round(1000 * (time.monotonic() - begin))))
        if code is None:
            winner = choice
            if first and first.http is None and first.tcp != 'dns':
                if choice.fragment:
                    suspect = 'sni_blocked'
                elif choice.method in _BROWSERS:
                    suspect = 'fingerprint'
                elif profile.needs_udp(base) and not profile.needs_udp(choice.original):
                    suspect = 'udp_blocked'
            break
        if code in REFUSALS or code == 'tls_intercepted':
            break
        if choice != ordinary:
            continue
        if first is None:
            first = visit
            if _frozen(visit):
                pending = [ordinary]
                continue
        if _cut(first, visit) and len(trials) >= 2 and trials[-2]['method'] == 'original':
            suspect = 'cut'
        elif code == 'throttled':
            suspect = 'throttled'
        elif profile.needs_udp(base):
            suspect = 'udp_blocked'
        alternatives = _order(others, suspect)
        if suspect in ('cut', 'throttled', 'dns_poisoned') or visit.tcp == 'dns':
            order = [*alternatives, *changes]
        else:
            order = [*changes[:2], *alternatives[:1], *changes[2:], *alternatives[1:]]
        pending = [item for item in order if item != previous]
    return Result(winner, suspect if first else 'unknown', tuple(trials), round(1000 * (time.monotonic() - started)))
