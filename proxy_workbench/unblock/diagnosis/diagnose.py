"""Find out how a network blocks a site and name the methods that can help.

    report = await diagnose('example.org')
    advise(report, has_nodes=True, has_own_server=False, has_domain=False)
    rank_nodes(nodes, report)

`diagnose` opens at most MAX_CONNECTIONS sockets and reports nothing anywhere.
The host is sent to the system resolver, to the two public DoH services and to
the site itself. When an open site sends its visitors to another host, that host
is judged, because the person ends up there. A conclusion never says more than the
probes in `evidence`: one vantage point cannot tell a dead address from a blocked
one, for example, so such a result has a low or medium confidence.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
import ipaddress
import os
import re
import secrets
import sys

from ..nodes import model
from . import trust
from .diagnose_net import ANSWERED, DNS, RESOLVERS, SAMPLE, Ask, Network, Visit


MAX_CONNECTIONS = 12
#: `sni_blocked` is a block by name: SNI in TLS, or Host in plain HTTP on port 80.
CODES = ('ok', 'dns_poisoned', 'ip_blocked', 'sni_blocked', 'throttled', 'tls_intercepted', 'block_page',
         'quic_blocked', 'whitelist_only', 'site_refused', 'site_rate_limited', 'offline', 'unknown')
CONFIDENCE = ('low', 'medium', 'high')
UDP = ('open', 'filtered', 'closed', 'unknown')
ACTIONS = ('encrypted_dns', 'desync', 'use_node', 'use_tcp_node', 'use_reality', 'cdn_front', 'chain',
           'dns_tunnel', 'turn_relay', 'change_exit_ip', 'wait_retry_after')

#: Services that stay open in the "allowed sites only" mode of a country. They are asked and never recommended. A name
#: that is closed there after all costs nothing: the answer is then the same as without a list.
#: RU: opened under limits through many phones, see whitelist_data.json. IR: a volunteer's list of June 2026
#: (github.com/AsmrCodeZ-YT/WhiteList). MM: press reports about the list of 2021, which named the banks.
ALLOWED_IN = {'RU': ('ya.ru', 'vk.com', 'max.ru'), 'IR': ('aparat.com', 'bale.ai', 'digikala.com'),
              'MM': ('kbzbank.com', 'ayabank.com', 'www.kbzpay.com')}
ALLOWED = ALLOWED_IN['RU']
#: Clocks of countries with a list of their own: the names of the system for them, on Windows and elsewhere.
_CLOCKS = {'Asia/Tehran': 'IR', 'Iran': 'IR', 'Iran Standard Time': 'IR',
           'Asia/Yangon': 'MM', 'Asia/Rangoon': 'MM', 'Myanmar Standard Time': 'MM'}
NEUTRAL = 'example.com'
#: Independent foreign services, by name and by address. The first one has nothing to
#: censor: the others are blocked one by one in some countries that have no allowed list.
CONTROL = (NEUTRAL, 'github.com', 'www.wikipedia.org', '1.1.1.1', '8.8.8.8')
#: Large services that networks with an approved list have left open themselves (GitHub and Google, early 2026).
#: When nothing else abroad answers they prove no open network, and `OTHERS` are asked: nobody approves those.
COMMON = frozenset({'github.com', '8.8.8.8', '2001:4860:4860::8888'})
OTHERS = ('www.iana.org', 'www.debian.org', 'www.openstreetmap.org', '9.9.9.9')

_NEUTRAL_PAGE = re.compile('Example Domain')
BUSY = 1.5                  # seconds until a router that refuses everything has room for new connections
_MAX_NAMES = 5              # per list: 5 + 5 + two follow-up probes = MAX_CONNECTIONS
_FREEZE = 12 * 1024         # a stall before this many raw bytes is not the 16-20 KiB pattern
#: Nothing at all came back from the other side. 'error' is a local failure and proves nothing.
_SILENT = frozenset({'timeout', 'refused', 'reset', 'unreachable', 'not_tls', 'unresolved'})
#: Fake-IP ranges: the common IPv4 one, the sing-box default and the ones of our own profiles.
_FAKE = tuple(ipaddress.ip_network(net) for net in ('198.18.0.0/15', 'fc00::/18', 'fdfe:dcba::/32'))
#: Known DNS substitutes and non-routable sinkholes: OONI fingerprints_dns.csv and RFC loopback/unspecified.
_SINKHOLES = frozenset({'10.10.34.34', '10.10.34.35', '10.10.34.36', 'd0::11',
                        '0.0.0.0', '::', '127.0.0.1', '::1', '127.0.0.2'})


@dataclass(frozen=True)
class Evidence:
    """One probe. `stage` is dns, tcp, tls, http or udp, and `outcome` is a closed word."""

    probe: str
    stage: str
    outcome: str
    target: str = ''
    detail: str = ''        # an issuer name comes from the network: escape it in an interface

    def public(self):
        return dict(probe=self.probe, stage=self.stage, outcome=self.outcome, target=self.target, detail=self.detail)


@dataclass(frozen=True)
class WhitelistReport:
    """`active` is None when the probes prove neither mode.

    `name_passes`: an allowed name opens at a foreign address, so SNI alone decides.
    `address_passes`: an allowed address accepts a foreign name, so the address alone decides.
    """

    active: bool | None
    confidence: str
    names: tuple[str, ...] = ()
    addresses: tuple[str, ...] = ()
    name_passes: bool | None = None
    address_passes: bool | None = None
    blocked: tuple[str, ...] = ()       # control sites that gave no answer
    evidence: tuple[Evidence, ...] = ()
    opened: tuple[str, ...] = ()        # control sites that opened: under limits too some lists can be downloaded
    udp: str = 'unknown'                # a word of `UDP`. It only decides which servers are tried first

    def public(self):
        return dict(active=self.active, confidence=self.confidence, names=list(self.names),
                    passed=list(self.names or self.addresses), blocked=list(self.blocked),
                    addresses=list(self.addresses), name_passes=self.name_passes,
                    address_passes=self.address_passes, evidence=[item.public() for item in self.evidence])


@dataclass(frozen=True)
class Report:
    """`code` is the obstacle to solve first, `also` lists other proven findings."""

    host: str
    port: int
    code: str
    confidence: str
    evidence: tuple[Evidence, ...] = ()
    also: tuple[str, ...] = ()
    udp: str = 'unknown'            # 'filtered': UDP passes, but QUIC version 1 does not
    retry_after: int | None = None
    addresses: tuple[str, ...] = ()
    via_tunnel: bool = False        # a local VPN answered DNS, so this describes the VPN route
    whitelist: WhitelistReport | None = None
    redirect: str | None = None     # the site opened and led here, and the rest is about this host

    def __post_init__(self):
        if (self.code not in CODES or set(self.also) - set(CODES) or self.confidence not in CONFIDENCE
                or self.udp not in UDP):
            raise ValueError('invalid report')

    @property
    def codes(self):
        return (self.code, *self.also)

    def saw(self, probe, outcome):
        return any(item.probe == probe and item.outcome == outcome for item in self.evidence)

    def public(self):
        body = dict(host=self.host, port=self.port, code=self.code, confidence=self.confidence, also=list(self.also),
                    udp=self.udp, retry_after=self.retry_after, addresses=list(self.addresses),
                    via_tunnel=self.via_tunnel, evidence=[item.public() for item in self.evidence],
                    whitelist=self.whitelist and self.whitelist.public(), redirect=self.redirect)
        # The existing desktop also shows the details as plain text. Never load the link here.
        if issue := trust.site_issue(self):
            body['certificate'] = dict(issue=issue, advice=trust.certificate_advice(issue))
            body['evidence'].append(Evidence('certificate_help', 'tls', issue, detail=body['certificate']['advice']).public())
        if self.code != 'ok' and (url := trust.measurements(self.redirect or self.host)):
            body['ooni_url'] = url
            body['evidence'].append(Evidence('OONI', 'link', '', detail=url).public())
        return body


@dataclass(frozen=True)
class Advice:
    """`needs` names what is missing: node, own_server or domain. Empty means ready to use."""

    action: str
    reason: str
    needs: tuple[str, ...] = ()
    seconds: int | None = None      # wait_retry_after only: the pause the site asked for

    def public(self):
        return dict(action=self.action, reason=self.reason, needs=list(self.needs), seconds=self.seconds)


def _literal(value):
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _public(ip):
    return ipaddress.ip_address(ip).is_global


def _fake(ip):
    address = ipaddress.ip_address(ip)
    return any(address in net for net in _FAKE if net.version == address.version)


def _target(ip, port):
    return f'[{ip}]:{port}' if ':' in ip else f'{ip}:{port}'


def _opened(visit):
    """The site itself was reached: TLS verified its name, or plain HTTP answered."""
    return visit is not None and (visit.tls == 'ok' or visit.tls is None and visit.http is not None
                                  and visit.http.status > 0)


def _progress(visit):
    if visit is None or visit.tcp != 'ok':
        return 0
    return 2 if _opened(visit) else 1


def _cut(visit):
    """The other side gave no sign of life on this connection."""
    if visit.tcp != 'ok':
        return visit.tcp in _SILENT
    if visit.tls is not None:
        return visit.tls in _SILENT
    return visit.http is None or not visit.http.status


def _frozen(visit):
    http = visit.http
    return http is not None and _FREEZE <= http.size < SAMPLE and http.outcome in ('stalled', 'reset', 'truncated')


class _Run:
    """Keeps the connection budget and the evidence in the order the probes were started."""

    def __init__(self, network, timeout):
        if type(timeout) not in (int, float) or not 0.05 <= timeout <= 60:
            raise model.UnblockError('invalid_timeout')
        self.network, self.timeout, self.left, self._slots = network, timeout, MAX_CONNECTIONS, []

    @property
    def evidence(self):
        return tuple(item for item in self._slots if item is not None)

    def rename(self, prefix):
        """Set the probes made so far apart from those of the next host."""
        self._slots = [item and replace(item, probe=prefix + item.probe) for item in self._slots]

    def _slot(self):
        self._slots.append(None)
        return len(self._slots) - 1

    def _take(self):
        if not self.left:
            return False
        self.left -= 1
        return True

    async def system_dns(self, probe, name):
        """The operating system asks its own resolver, so this is not one of our connections."""
        slot = self._slot()
        answer = await self.network.system_dns(name, timeout=self.timeout)
        self._slots[slot] = Evidence(probe, 'dns', answer.outcome, name, ' '.join(answer.addresses[:4]))
        return answer

    async def doh(self, name, resolver):
        slot = self._slot()
        if not self._take():
            return DNS('skipped')
        answer = await self.network.doh(name, resolver, timeout=self.timeout)
        self._slots[slot] = Evidence('doh', 'dns', answer.outcome, resolver, ' '.join(answer.addresses[:4]))
        return answer

    async def visit(self, probe, ip, port, name, **options):
        slot = self._slot()
        if not self._take():
            return Visit('skipped')
        visit = await self.network.visit(ip, port, name, timeout=self.timeout, **options)
        target = _target(ip, port)
        if visit.http is not None:
            http = visit.http
            complete = http.status and http.outcome in ('complete', 'sample')
            detail = f'{http.status} {http.size}' if http.status else str(http.size)
            self._slots[slot] = Evidence(probe, 'http', 'ok' if complete else http.outcome, target, detail)
        elif visit.tls is not None:
            self._slots[slot] = Evidence(probe, 'tls', visit.tls, target, name)
        else:
            self._slots[slot] = Evidence(probe, 'tcp', visit.tcp, target)
        return visit

    async def certificate(self, probe, ip, port, name):
        slot = self._slot()
        if not self._take():
            return None
        found = await self.network.certificate(ip, port, name, timeout=self.timeout)
        self._slots[slot] = Evidence(probe, 'tls', 'read' if found else 'no_answer', _target(ip, port),
                                     found.issuer if found else '')
        return found

    async def quic(self, probe, ip, name=None):
        slot = self._slot()
        if not self._take():
            return 'skipped'
        outcome = await self.network.quic(ip, 443, name, timeout=self.timeout)
        self._slots[slot] = Evidence(probe, 'udp', outcome, _target(ip, 443), name or '')
        return outcome


async def _together(*operations):
    """gather() that also waits for its children after a failure or a cancellation."""
    tasks = [asyncio.ensure_future(operation) for operation in operations]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _nothing():
    return None


# Allowed-sites mode ---------------------------------------------------------

def here():
    """The country of a list in `ALLOWED_IN` that the clock of this computer points to, else None. Asks nobody."""
    try:
        if sys.platform == 'win32':
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r'SYSTEM\CurrentControlSet\Control\TimeZoneInformation') as key:
                name = str(winreg.QueryValueEx(key, 'TimeZoneKeyName')[0]).partition('\0')[0]
        else:
            name = os.path.realpath('/etc/localtime').rpartition('zoneinfo/')[2]
    except OSError:
        return None
    return _CLOCKS.get(name)


def approved(country=None):
    """The approved sites of a country, empty when nobody has described them. Without a country the clock chooses
    the list, and the first one stays the default, because the sites themselves then prove it: they open while
    everything foreign is silent."""
    if country is None:
        return ALLOWED_IN[here() or 'RU']
    if type(country) is not str or not re.fullmatch('[A-Za-z]{2}', country):
        raise model.UnblockError('invalid_country')
    return ALLOWED_IN.get(country.upper(), ())


def _entries(values):
    if isinstance(values, (str, bytes)):
        raise model.UnblockError('invalid_list')
    names = tuple(dict.fromkeys(model.host(value).rstrip('.') for value in values))
    if not names:
        raise model.UnblockError('invalid_list')
    return names[:_MAX_NAMES]


async def _reach(run, probe, name):
    """TLS only. Return (name, address, outcome), where an unresolved name has no address."""
    if _literal(name):
        address = name
    else:
        answer = await run.system_dns(f'{probe}_dns', name)
        usable = [ip for ip in answer.addresses if _public(ip) or _fake(ip)]
        if not usable:
            return name, None, 'unresolved'
        address = next((ip for ip in usable if ':' not in ip), usable[0])
    visit = await run.visit(probe, address, 443, name, fetch=False)
    return name, address, visit.tls or visit.tcp


async def _judge(run, allowed, control):
    passed = [(name, address) for name, address, outcome in allowed if outcome == 'ok']
    names = tuple(name for name, _ in passed if not _literal(name))
    addresses = tuple(dict.fromkeys(address for _, address in passed))
    # A foreign certificate at a control address may be a portal or an interception: not a silent block.
    silent = [item for item in control if item[2] in _SILENT]
    blocked = tuple(name for name, _, _ in silent)
    if opened := tuple(name for name, _, outcome in control if outcome == 'ok'):
        return WhitelistReport(False, 'high', names, addresses, blocked=blocked, opened=opened)
    if not passed or len(silent) != len(control):
        return WhitelistReport(None, 'low', names, addresses, blocked=blocked)
    by_address = [item for item in silent if _literal(item[0])]
    if len(passed) >= 2 and by_address and len(by_address) < len(silent):
        confidence = 'high'
    else:
        confidence = 'medium' if len(passed) >= 2 and len(silent) >= 2 else 'low'
    foreign = next((address for _, address, _ in by_address or silent if address), None)

    async def crosses(probe, address, name):
        if not address or not name:
            return None
        visit = await run.visit(probe, address, 443, name, fetch=False)
        return None if visit.tcp == 'skipped' else visit.tls in ANSWERED

    name_passes, address_passes = await _together(
        crosses('allowed_name_foreign_address', foreign, names[0] if names else None),
        crosses('foreign_name_allowed_address', addresses[0], NEUTRAL))
    return WhitelistReport(True, confidence, names, addresses, name_passes, address_passes, blocked)


async def whitelist(network=Network(), allowed=None, control=CONTROL, *, timeout=5.0, country=None) -> WhitelistReport:
    """Tell whether only allowed sites work here. The first five entries of each list are used.

    `country` is a two-letter code. Without a list for it the answer is True only when a service opens that such
    networks approve themselves, while seven others from different networks are silent.
    """
    allowed, control = approved(country) if allowed is None else _entries(allowed), _entries(control)
    twins = dict(zip((ip for ip, _ in RESOLVERS), (ip for ip, _ in _resolvers(network))))
    control = tuple(twins.get(name, name) for name in control)      # A network may have only IPv6.
    udp = asyncio.ensure_future(_datagrams(network, min(timeout, 1.5)))      # A search waits for it, only for an order.
    try:
        report = await _ask_whitelist(network, allowed, control, timeout)
        if report.opened and set(report.opened) <= COMMON and not set(control) <= COMMON:
            report = await _ask_others(network, report, timeout)
        return replace(report, udp=await udp)
    finally:
        udp.cancel()


async def _datagrams(network, timeout):
    """What becomes of UDP here, by the better one of two services: a word of `UDP`."""
    if not hasattr(network, 'quic'):            # A network that is only a script.
        return 'unknown'
    found = await _together(*(_udp(_Run(network, timeout), resolver) for resolver in _resolvers(network)))
    return min(found, key=UDP.index)


async def _ask_others(network, report, timeout):
    """Only services have opened that an approved list may contain. Others from different networks decide."""
    run = _Run(network, timeout)
    found = await _together(*(_reach(run, 'other', name) for name in OTHERS))
    report = replace(report, evidence=(*report.evidence, *run.evidence))
    if any(outcome == 'ok' for _, _, outcome in found):
        return report
    if any(outcome not in _SILENT for _, _, outcome in found):
        return replace(report, active=None, confidence='low')
    return replace(report, active=True, confidence='medium' if report.names else 'low',
                   blocked=(*report.blocked, *(name for name, _, _ in found)))


async def portal(network=Network(), *, timeout=4.0):
    """Whether the network answers for a plain page with one of its own: it wants a sign-in or a payment first."""
    visit = await network.visit(NEUTRAL, 80, NEUTRAL, secure=False, timeout=timeout, ask=Ask(find=_NEUTRAL_PAGE))
    page = visit.http
    if page is None or not page.status or page.block_page:
        return False
    away = page.target is not None and page.target[0] != NEUTRAL
    return page.status == 511 or away or page.status == 200 and page.found is None


async def names_answer(network=Network(), *, timeout=4.0):
    """Whether the resolver of the network still reaches the world. Without a network it does not.

    The name is new each time, so no answer comes from a memory on the way. github.io answers for every name.
    """
    found = await network.system_dns(f'{secrets.token_hex(6)}.github.io', timeout=timeout)
    return any(_public(ip) for ip in found.addresses)


async def _ask_whitelist(network, allowed, control, timeout):
    for pause in (BUSY, None):
        run = _Run(network, timeout)
        results = await _together(*(_reach(run, 'allowed', name) for name in allowed),
                                  *(_reach(run, 'control', name) for name in control))
        report = await _judge(run, results[:len(allowed)], results[len(allowed):])
        # Refusals from everywhere at once come from a busy router, not from the sites. It may have let the first
        # connections through, and those are the approved sites.
        outcomes = [outcome for _, _, outcome in results]
        busy = set(outcomes[len(allowed):]) == {'refused'} if report.addresses else 'refused' in outcomes
        if pause is None or report.active is False or not busy:
            break
        await asyncio.sleep(pause)
    return replace(report, evidence=run.evidence)


# Diagnosis ------------------------------------------------------------------

@dataclass
class _Case:
    """What is known so far about one host."""

    run: _Run
    name: str
    port: int
    allowed: tuple
    control: tuple
    trusted: tuple = ()                         # addresses believed to belong to the site
    known: tuple = ()                           # those of them that an encrypted resolver named
    foreign_roots: bool = False                 # even the DoH service showed an untrusted certificate
    online: str | None = None                   # the address of a DoH service that answered with its own certificate
    also: list = field(default_factory=list)
    retry_after: int | None = None
    whitelist: WhitelistReport | None = None
    page: Visit | None = None                   # the visit that opened the site, at whichever address

    @property
    def secure(self):
        return self.port != 80

    def other(self, ip):
        return next((item for item in self.trusted if item != ip), None)

    # The site answered -----------------------------------------------------

    async def answered(self, ip, visit):
        http, self.page = visit.http, visit
        if http is None:
            return 'ok', 'low'
        if _frozen(visit):
            again = await self.run.visit('site_repeat', ip, self.port, self.name, secure=self.secure)
            if _frozen(again):
                sure = not http.padded and http.outcome == again.http.outcome == 'stalled'
                return 'throttled', 'high' if sure else 'medium'
            return ('ok', 'medium') if _opened(again) and again.http.outcome in ('complete', 'sample') \
                else ('unknown', 'low')
        if http.status == 0:
            return 'unknown', 'low'             # connected, but no response head
        if not self.secure and http.block_page:
            return 'block_page', 'high'
        # Behind a verified certificate only the site can refuse. Without one it may be the network.
        certain = 'high' if self.secure else 'medium'
        if http.status == 429:
            self.retry_after = http.retry_after
            return 'site_rate_limited', certain
        if http.status == 451:
            return ('site_refused', 'high') if self.secure else ('block_page', 'low')
        if http.status == 403 or http.captcha:
            return 'site_refused', 'medium'     # a site may refuse this plain client and accept a browser
        if http.status >= 500 or http.outcome not in ('complete', 'sample') and not http.padded:
            return 'unknown', 'low'
        if http.padded:
            return 'ok', 'medium'               # the page came whole, only our extra requests got no answer
        return 'ok', certain

    # The connection failed -------------------------------------------------

    async def failed(self, ip, visit, plain=None):
        if visit.tcp != 'ok':
            return await self._no_connection(ip, visit)
        if not self.secure:
            return await self._name_or_address(ip, visit.http.outcome if visit.http else 'reset', None)
        if _literal(self.name) and visit.tls in ANSWERED and not (visit.tls == 'untrusted' and self.foreign_roots):
            return 'ok', 'medium'               # certificates rarely cover an address, but it answers
        if visit.tls == 'untrusted':
            return await self._foreign_certificate(ip, plain)
        if visit.tls == 'alert' and visit.early:
            return await self._refused_name(ip, plain)
        if visit.tls in ('mismatch', 'expired', 'alert'):
            plain = plain or await self.run.visit('site_plain', ip, 80, self.name, secure=False)
            return self._page(plain) or ('unknown', 'low')
        return await self._name_or_address(ip, visit.tls, plain)

    @staticmethod
    def _page(plain):
        if plain is not None and plain.http is not None and plain.http.block_page:
            return 'block_page', 'high'
        return None

    async def _neutral(self, ip):
        """Ask the same address for a neutral name: (did it answer, how TCP went)."""
        visit = await self.run.visit('site_neutral_name', ip, self.port, NEUTRAL, secure=self.secure,
                                     fetch=not self.secure)
        if visit.tcp == 'skipped':
            return None, visit.tcp
        return visit.tls in ANSWERED if self.secure else bool(visit.http and visit.http.status), visit.tcp

    async def _refused_name(self, ip, plain):
        """An alert in reply to the first message comes from the server or from a filter that read the name in it."""
        run = self.run
        neutral, found = await _together(
            run.visit('site_neutral_name', ip, self.port, NEUTRAL, fetch=False),
            run.visit('site_plain', ip, 80, self.name, secure=False) if plain is None else _nothing())
        page = self._page(plain or found)
        if neutral.tls in ANSWERED and neutral.tls != 'alert':
            again = await run.visit('site_repeat', ip, self.port, self.name, fetch=False)
            if again.tls == 'alert' and again.early:
                if page:
                    self.also.append('block_page')
                # A server that shows a certificate for a foreign name and refuses its own is broken or not itself.
                return 'sni_blocked', 'high' if page else 'medium' if ip in self.known else 'low'
        return page or ('unknown', 'low')

    async def _name_or_address(self, ip, outcome, plain):
        run, name = self.run, self.name
        (neutral, tcp), found = await _together(
            self._neutral(ip),
            run.visit('site_plain', ip, 80, name, secure=False) if self.secure and plain is None else _nothing())
        plain = plain or found
        page = self._page(plain)
        if neutral and _literal(name):
            return 'ok', 'low'                  # the address works, its server only wants some name
        if neutral:
            again = await run.visit('site_repeat', ip, self.port, name, secure=self.secure, fetch=not self.secure)
            if _cut(again):
                if page:
                    self.also.append('block_page')
                return 'sni_blocked', 'high' if page or (again.tls or again.tcp) == outcome else 'medium'
            return page or ('unknown', 'low')
        if page:
            return page
        # A filter may punish the whole address for a while after the first name, so ask another one.
        other = self.other(ip)
        if other and neutral is False and run.left >= 2 and (await self._neutral(other))[0]:
            second = await run.visit('site_other_address', other, self.port, name, secure=self.secure,
                                     fetch=not self.secure)
            if _opened(second):
                return 'ip_blocked', 'low'      # a browser does not leave an address that accepted TCP
            return ('sni_blocked', 'medium') if _cut(second) else ('unknown', 'low')
        works = plain is not None and plain.http is not None and plain.http.status > 0
        if outcome == 'reset' and tcp in ('timeout', 'reset', 'refused') and not _literal(name):
            # The address accepted TCP until it was sent the name: the same punishment, with nothing to compare.
            return 'sni_blocked', 'medium' if works else 'low'
        if works:
            return 'unknown', 'low'             # HTTP works here, so the address is not blocked as a whole
        return ('ip_blocked', 'medium' if plain is not None else 'low') if neutral is False else ('unknown', 'low')

    async def _foreign_certificate(self, ip, plain):
        run = self.run
        local, own, neutral, found = await _together(
            run.visit('system_trust', ip, self.port, self.name, fetch=False, trust='system'),
            run.certificate('certificate', ip, self.port, self.name),
            run.certificate('certificate_neutral', ip, self.port, NEUTRAL),
            run.visit('site_plain', ip, 80, self.name, secure=False) if plain is None else _nothing())
        if page := self._page(plain or found):
            return page
        # A certificate made on the fly for a name the site does not own is the sign of a middlebox.
        forged = bool(own and neutral and neutral.covers and own.issuer == neutral.issuer and own.leaf != neutral.leaf)
        if self.foreign_roots or forged:
            return 'tls_intercepted', 'high'
        # A root installed here is a filter, or a site with a private or national authority. Filters
        # seldom spare the DoH services, so their own certificates speak for the second.
        return 'tls_intercepted', 'medium' if local.tls == 'ok' and not self.online else 'low'

    async def _no_connection(self, ip, visit):
        run, other = self.run, self.other(ip)
        second, plain = await _together(
            run.visit('site_other_address', other, self.port, self.name, secure=self.secure) if other else _nothing(),
            run.visit('site_plain', ip, 80, self.name, secure=False) if self.secure else _nothing())
        if _opened(second):                     # a browser also moves on to the next address
            code, confidence = await self.answered(other, second)
            return code, 'medium' if confidence == 'high' else confidence
        if page := self._page(plain):
            return page
        if second is not None and second.tcp == 'ok':
            return await self.failed(other, second, plain)
        if plain is not None and plain.tcp == 'ok':
            return ('unknown', 'low') if visit.tcp == 'refused' else ('ip_blocked', 'low')
        tried = [item.tcp for item in (visit, second, plain) if item is not None]
        failures = {'timeout', 'reset', 'refused'}
        if self.online and (':' in ip) == (':' in self.online):
            failures.add('unreachable')         # this IP version works, so a router on the way rejects the address
        if not failures & set(tried):
            return 'unknown', 'low'             # no route from this computer, for example an IPv6-only site
        return 'ip_blocked', 'medium' if sum(item in ('timeout', 'reset') for item in tried) >= 2 else 'low'

    # Nothing foreign has answered yet --------------------------------------

    async def isolated(self, resolvers, visit):
        """Return None when an independent site opens, so the problem is about this host."""
        run = self.run
        names = [name for name in self.control if not _literal(name)][:3]
        by_address = [(ip, ip, answer.outcome) for ip, answer in resolvers]
        found = await _together(*(_reach(run, 'control', name) for name in names),
                                run.system_dns('system_dns_control', NEUTRAL))
        control, dns = [*found[:-1], *by_address], found[-1]
        if any(outcome == 'ok' for _, _, outcome in control):
            return None
        allowed = await _together(*(_reach(run, 'allowed', name) for name in self.allowed[:3]))
        report = await _judge(run, allowed, control)
        self.whitelist = replace(report, evidence=tuple(
            item for item in run.evidence if item.probe.startswith(('allowed', 'control', 'foreign', 'doh'))))
        if report.active:
            return 'whitelist_only', report.confidence
        if visit is not None and visit.tcp == 'ok' or any(
                outcome not in _SILENT for _, _, outcome in (*allowed, *control)):
            return 'unknown', 'low'             # something answered, but the picture is not clear
        if not self.allowed:                    # the approved sites of this country are not known, so nobody asked them
            return 'offline', 'low' if dns.addresses else 'medium'
        return 'offline', 'medium' if dns.addresses else 'high'


def _bare(ip):
    """The IPv4 address that NAT64 has put into the end of an IPv6 one (RFC 6052), to compare answers."""
    address = ipaddress.ip_address(ip)
    inside = int(address) & 0xffffffff if address.version == 6 else 0
    return str(ipaddress.IPv4Address(inside)) if inside >> 24 else ip


def _dns_sign(system, truth):
    """How the system answer contradicts DoH, or None."""
    if _SINKHOLES & set(system.addresses):
        return 'private'                        # a published substitute needs no comparison
    if truth.outcome != 'ok':
        return None
    if system.outcome in ('not_found', 'no_data'):
        return 'missing'
    if system.outcome != 'ok':
        return 'no_answer'
    if any(map(_fake, system.addresses)) or set(map(_bare, system.addresses)) & set(map(_bare, truth.addresses)):
        return None
    if not any(map(_public, system.addresses)):
        return 'private' if all(map(_public, truth.addresses)) else None
    return 'differs'


def _merge(answers):
    addresses = tuple(dict.fromkeys(ip for answer in answers if answer.outcome == 'ok' for ip in answer.addresses))
    if addresses:
        return DNS('ok', addresses)
    return next((answer for answer in answers if answer.answered), answers[0])


async def _udp(run, resolver):
    """Ask a service that is known to speak QUIC, with version 1 and with an unknown version."""
    if resolver is None:
        return 'unknown'
    ip, name = resolver
    first, version = await _together(run.quic('quic_control', ip, name), run.quic('udp_control', ip))
    if first == 'answered':
        return 'open'
    if first not in ('silent', 'refused'):      # the service listens, so a refusal comes from a filter
        return 'unknown'
    return {'answered': 'filtered', 'silent': 'closed', 'refused': 'closed'}.get(version, 'unknown')


@dataclass(frozen=True)
class _Known:
    """What the first host showed about the network. The second one does not measure it again."""

    alive: tuple | None
    foreign_roots: bool
    udp: str


async def diagnose(host, *, port=443, network=Network(), timeout=5.0, country=None, allowed=None,
                   control=CONTROL) -> Report:
    """Measure one host. `allowed` and `control` are used only when nothing foreign answers.

    An open site takes about a second, or two when it leads to another host. On a network
    that drops everything the steps wait one after another, up to about eight times
    `timeout`. `country` is a two-letter code: without a list of approved sites for it
    `whitelist_only` is never reported.
    """
    name, port = model.host(host).rstrip('.'), model.port(port)
    run = _Run(network, timeout)
    lists = approved(country) if allowed is None else _entries(allowed), _entries(control)
    first, target, known = await _host(run, name, port, lists)
    if target is None:
        return first
    run.rename('redirect_')
    second, _, _ = await _host(run, *target, lists, known)
    code, confidence = second.code, second.confidence
    if code == 'offline':
        code, confidence = 'unknown', 'low'     # the first site has just answered
    elif code == 'ok':
        confidence = min(first.confidence, confidence, key=CONFIDENCE.index)
    also = tuple(dict.fromkeys(item for item in (*first.also, *second.also) if item != code))
    return replace(second, host=name, port=port, code=code, confidence=confidence, also=also,
                   via_tunnel=first.via_tunnel or second.via_tunnel, redirect=target[0])


def _resolvers(network):
    """The encrypted DNS to ask. A network that is only a script has no routes to choose from."""
    return network.resolvers() if hasattr(network, 'resolvers') else RESOLVERS


def _elsewhere(name, visit, code):
    """The other host an open site leads to, if it is not one inside the local network."""
    target = visit.http.target if visit is not None and visit.http is not None and code == 'ok' else None
    if target is None or target[0] == name or _literal(target[0]) and not _public(target[0]):
        return None
    return target


async def _host(run, name, port, lists, before=None):
    """One host: the report, where it leads to, and what is known about the network. `before` marks the second host."""
    case = _Case(run, name, port, *lists)
    literal = _literal(name) is not None

    # 1. DNS. For a literal address DoH only shows whether the internet is there at all.
    asked = _resolvers(run.network) if before is None else (before.alive,) if before.alive and not literal else ()
    system, *answers = await _together(
        _nothing() if literal else run.system_dns('system_dns', name),
        *(run.doh(NEUTRAL if literal else name, ip) for ip, _ in asked))
    resolvers = [(ip, answer) for (ip, _), answer in zip(asked, answers)]
    alive = before.alive if before else next((item for item, answer in zip(asked, answers) if answer.answered), None)
    case.online = alive and alive[0]
    case.foreign_roots = before.foreign_roots if before else any(answer.outcome == 'untrusted' for answer in answers)
    truth = DNS('ok', (name,)) if literal else _merge(answers or [DNS('skipped')])
    system = system or truth
    sign = None if literal else _dns_sign(system, truth)
    if sign == 'no_answer':                     # one lost datagram must not look like a block
        system = await run.system_dns('system_dns_repeat', name)
        sign = _dns_sign(system, truth)
    tunnel = any(map(_fake, system.addresses))
    mine, case.known = () if sign == 'private' else system.addresses, truth.addresses
    if before:                                  # a site must not point the probes at the local network
        mine, case.known = (tuple(ip for ip in found if _public(ip) or _fake(ip)) for found in (mine, case.known))
    mine = tuple(sorted(mine, key=lambda ip: (ip not in case.known, ':' in ip)))
    six = case.online is not None and ':' in case.online
    # Without IPv4 the addresses of the system come first: NAT64 has made them of those that DoH names.
    case.trusted = mine if tunnel or not case.known or six and sign is None else tuple(
        sorted(case.known, key=lambda ip: (':' in ip) != six))

    # 2. The site at the address applications use and, if they differ, at the address from DoH.
    ip = mine[0] if mine else None
    real = case.trusted[0] if case.trusted and (sign or not ip) else None
    first, second, udp = await _together(
        run.visit('site', ip, port, name, secure=case.secure) if ip else _nothing(),
        run.visit('site_real_address', real, port, name, secure=case.secure) if real else _nothing(),
        _nothing() if before else _udp(run, alive))
    udp = udp or before.udp
    poisoned = sign is not None and (sign != 'differs' or _progress(second) == 2 > _progress(first))
    if sign == 'differs' and max(_progress(first), _progress(second)) < 2:
        # Different answers are normal for a CDN. A block page at the system answer is not.
        stub = await run.visit('system_plain', ip, 80, name, secure=False)
        poisoned = stub.http is not None and stub.http.block_page
    if _progress(first) == 2 or second is None:
        real, second = ip, first

    # 3. The verdict.
    verdict = None
    if second is None:
        verdict = 'unknown', 'low'              # the name does not exist, or no resolver answered
        if alive is None:
            verdict = await case.isolated(resolvers, None) or verdict
    elif _opened(second):
        verdict = await case.answered(real, second)
    else:
        if alive is None and second.tls not in ANSWERED:
            verdict = await case.isolated(resolvers, second)
        if verdict is None and (truth.outcome in ('nxdomain', 'no_data') or not tunnel and not _public(real)):
            verdict = 'unknown', 'low'          # no such public name, or a local service: nothing to block
        verdict = verdict or await case.failed(real, second)
    code, confidence = verdict
    if code == 'ip_blocked' and truth.outcome != 'ok' or tunnel and code in ('ip_blocked', 'sni_blocked'):
        confidence = 'low'                      # the address may be a substitute, or belongs to the VPN

    # 4. QUIC to the site itself matters only when the site offers it and is not just a signpost.
    target = None if before or poisoned else _elsewhere(name, case.page, code)
    if (port == 443 and second is not None and second.http is not None and second.http.h3 and code != 'throttled'
            and target is None):
        answer = await run.quic('quic', real, name)
        if answer == 'answered':
            udp = 'open' if udp == 'unknown' else udp
        elif answer == 'silent' and code == 'ok':
            code, confidence = 'quic_blocked', 'high' if udp in ('closed', 'filtered') else 'medium'
        elif answer == 'silent':
            case.also.append('quic_blocked')
    if udp in ('closed', 'filtered'):
        case.also.append('quic_blocked')
    if poisoned:
        # Encrypted DNS is the whole answer only when the real address then works.
        # A silent system address may also be one blocked address of a CDN, not a substitute.
        proven = _progress(second) == 2 and (sign != 'differs' or first.tls in ANSWERED)
        certain = 'high' if proven else 'medium'
        if sign in ('missing', 'no_answer') and not (await run.system_dns('system_dns_control', NEUTRAL)).addresses:
            certain = 'low'                     # the resolver fails for every name: broken, not necessarily poisoned
        if code in ('ok', 'quic_blocked', 'site_refused', 'site_rate_limited', 'unknown'):
            case.also.insert(0, code)
            code, confidence = 'dns_poisoned', certain
        else:
            case.also.insert(0, 'dns_poisoned')
    also = tuple(dict.fromkeys(item for item in case.also if item not in (code, 'ok', 'unknown')))
    report = Report(name, port, code, confidence, run.evidence, also, udp, case.retry_after, case.trusted, tunnel,
                    case.whitelist)
    return report, target, _Known(alive, case.foreign_roots, udp)


# Advice ---------------------------------------------------------------------

_NEEDS = {'use_node': ('node',), 'use_tcp_node': ('node',), 'chain': ('node',), 'use_reality': ('own_server',),
          'turn_relay': ('own_server',), 'cdn_front': ('own_server', 'domain'), 'dns_tunnel': ('own_server', 'domain')}
#: The first action is the best one. Splitting packets does not help against a byte limit
#: (net4people/bbs#490), and nothing local helps against a blocked address.
_PLANS = {
    'dns_poisoned': ('encrypted_dns', 'use_node'),
    'sni_blocked': ('desync', 'use_node', 'use_reality', 'cdn_front'),
    'ip_blocked': ('use_node', 'use_reality', 'cdn_front', 'chain'),
    'throttled': ('use_node', 'chain', 'use_reality'),
    'tls_intercepted': ('use_node', 'use_reality'),
    'block_page': ('desync', 'use_node', 'use_reality'),
    'quic_blocked': ('use_tcp_node',),
    'site_refused': ('change_exit_ip',),
    'site_rate_limited': ('wait_retry_after', 'change_exit_ip'),
}


def _whitelist_plan(report):
    plan = ['use_node']
    if report is not None and report.name_passes:
        plan.append('use_reality')              # a Reality server may show an allowed name
    if report is not None and report.address_passes:
        plan.append('chain')                    # an entry at an allowed address forwards to any other
    return (*plan, 'cdn_front', 'turn_relay', 'dns_tunnel')


def advise(report, *, has_nodes, has_own_server, has_domain) -> tuple[Advice, ...]:
    """Ordered actions. Those that lack a node, a server or a domain come last and say so."""
    if isinstance(report, WhitelistReport):
        codes, udp, rules = ('whitelist_only',) if report.active else (), 'unknown', report
    else:
        if report.code == 'unknown' and trust.site_issue(report) in ('clock', 'dates', 'mismatch'):
            return ()
        codes, udp, rules = report.codes, report.udp, report.whitelist
    steps = []
    asked = [item.outcome for item in report.evidence if item.probe == 'doh']
    deaf = asked and not {'ok', 'nxdomain', 'no_data'} & set(asked)     # public encrypted DNS is blocked too
    if 'dns_poisoned' in codes:                 # name resolution comes before any other step
        steps.extend((action, 'dns_poisoned') for action in (('use_node',) if deaf else ()) + ('encrypted_dns',))
        codes = (*(code for code in codes if code != 'dns_poisoned'), 'dns_poisoned')
    for code in codes:
        if code == 'whitelist_only':
            plan = _whitelist_plan(rules)
        elif code == 'offline':
            # Names still resolve, so a tunnel inside DNS is worth a try.
            plan = ('dns_tunnel',) if any(item.stage == 'dns' and item.probe.startswith('system')
                                          and item.outcome == 'ok' for item in report.evidence) else ()
        elif code == 'unknown':
            pages = ('site', 'site_real_address', 'site_other_address')
            reached = any(item.stage == 'http' and item.probe in pages and item.outcome == 'ok'
                          for item in report.evidence)
            absent = report.saw('doh', 'nxdomain') or report.saw('doh', 'no_data')
            plan = () if reached or absent else ('use_node',)
        elif code == 'quic_blocked' and udp == 'open':
            plan = ()                           # only this site's QUIC is closed: a browser falls back to TCP
        elif code == 'block_page' and not report.saw('doh', 'ok'):
            # The address itself may be a substitute.
            plan = ('use_node', 'encrypted_dns', *_PLANS[code]) if deaf else ('encrypted_dns', *_PLANS[code])
        else:
            plan = _PLANS.get(code, ())
        steps.extend((action, code) for action in plan)
    if 'tls_intercepted' in codes:              # a local change keeps the traffic readable
        steps = [step for step in steps if step[0] not in ('desync', 'encrypted_dns')]
    if udp in ('closed', 'filtered'):
        steps = [('use_tcp_node' if action == 'use_node' else action, code) for action, code in steps]
    have = {'node': has_nodes, 'own_server': has_own_server, 'domain': has_domain}
    result = {}
    for action, code in steps:
        needs = tuple(item for item in _NEEDS.get(action, ()) if not have[item])
        seconds = report.retry_after if action == 'wait_retry_after' else None
        result.setdefault(action, Advice(action, code, needs, seconds))
    return tuple(sorted(result.values(), key=lambda item: bool(item.needs)))


# Node order -----------------------------------------------------------------

def _udp_rank(node, udp):
    """Zero for TCP. Plain QUIC is the easiest to filter, obfuscated UDP may still pass."""
    alpn = node.options.get('alpn')
    quic = node.transport == 'quic' or node.transport == 'xhttp' and alpn == ['h3']
    if not quic and node.transport != 'udp':
        return 0
    if udp == 'filtered' and (node.options.get('obfs') or node.transport == 'udp'):
        return 1
    return 2


def _fronted(node):
    """TLS with an HTTP transport and a domain: the shape a CDN can carry."""
    name = node.sni or node.server
    return node.security == 'tls' and node.transport in ('ws', 'grpc', 'xhttp') and _literal(name) is None


def _name_rank(node):
    if node.security == 'reality' or _fronted(node):
        return 0
    open_text = node.kind in ('socks5', 'http') or node.kind == 'vless' and node.options.get('encryption') in (
        None, '', 'none')
    return 2 if node.security == 'none' and open_text else 1       # the filter would see the inner name


def _trust_rank(node):
    """A middlebox cannot imitate Reality or a pre-shared key. It can read TLS without checks."""
    if node.security == 'reality' or node.kind in ('ss', 'wireguard', 'vmess'):
        return 0
    if node.options.get('skip-cert-verify') or _name_rank(node) == 2:
        return 2
    return 1


def _allowed_rank(node, rules):
    def inside(name):
        return name is not None and any(name.lower() == item or name.lower().endswith('.' + item)
                                        for item in rules.names)

    sni = inside(node.sni)
    address = node.server in rules.addresses or inside(node.server)
    if sni and address or sni and rules.name_passes or address and rules.address_passes:
        return 0
    if sni or address:
        return 1
    return 2 if _fronted(node) else 3


def rank_nodes(nodes, report) -> list[model.Node]:
    """Probe order for this network. Equal nodes keep their given order; none are removed."""
    nodes = list(nodes)
    rules = report if isinstance(report, WhitelistReport) else report.whitelist
    codes = () if isinstance(report, WhitelistReport) else report.codes
    udp = report.udp
    active = rules is not None and rules.active

    def key(node):
        return (_udp_rank(node, udp) if udp in ('closed', 'filtered') else 0,
                _allowed_rank(node, rules) if active else 0,
                1 if active and _udp_rank(node, 'closed') else 0,
                _trust_rank(node) if 'tls_intercepted' in codes else 0,
                _name_rank(node) if 'sni_blocked' in codes or 'block_page' in codes else 0,
                node.server in report.addresses if {'ip_blocked', 'throttled'} & set(codes) else False)

    return sorted(nodes, key=key)
