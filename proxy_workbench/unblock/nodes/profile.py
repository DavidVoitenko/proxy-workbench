"""A complete Mihomo configuration from nodes and a few plain choices.

Pure functions: no network, files or processes. The field names were checked
against MetaCubeX/mihomo v1.19.35.

Three properties of the core shape the rules below:

* A UDP packet whose outbound cannot carry UDP skips that rule, and a packet
  that matches nothing goes out directly. Every tunnel rule is therefore
  followed by a REJECT of the same traffic.
* `udp` defaults to off for most outbound types, so it is set here.
* A TUN answers a ping through the real network card unless ICMP forwarding is
  disabled.

Rules by program depend on the system telling the core who opened a connection.
macOS 27 refuses that to most programs without an error, and the rule then never
matches. `bypass_addresses` and binding a helper to the network card do not
depend on it.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, field, fields
from functools import lru_cache
import ipaddress
import json
import re
from typing import NamedTuple
from urllib.parse import urlsplit

from ..connection import pins
from . import modern, openvpn
from .model import CLOSED, MAX_NAME, Node, UnblockError, host, port, unique


OPEN, AUTO, DESYNC, STOPPED = 'Open', 'Auto', 'Desync', 'Stopped'
#: The way of those who may go directly while no server works, and the same for ports without encryption. `Session` turns
#: both. Until then they lead where everybody goes, and a new document begins like that too.
SPARE, SPARE_PLAIN = 'Spare', 'Spare-Plain'
LOOPBACK = '127.0.0.1'
MAX_TARGETS = 200_000
MAX_FIRST = 200                     # names that go another way for a while, see `Options.first_direct`
#: Names the core or this module already uses for something else.
RESERVED = frozenset({OPEN, AUTO, DESYNC, STOPPED, SPARE, SPARE_PLAIN, 'DIRECT', 'REJECT', 'REJECT-DROP', 'COMPATIBLE', 'PASS',
                      'PASS-RULE', 'GLOBAL'})
DEFAULT_DNS = ('https://1.1.1.1/dns-query', 'https://8.8.8.8/dns-query', 'https://9.9.9.9/dns-query')

#: Where programs send everything unencrypted: files, terminals, mail, pages, news, directories, devices, screens. Other
#: ports stay open, because encrypted traffic uses them too.
PLAIN_PORTS = (21, 23, 25, 80, 81, 110, 119, 143, 389, 587, 591, 1883, 2323, 5900, 8000, 8008, 8080, 8081)
PAGE_PORTS = (80, 81, 591, 8000, 8008, 8080, 8081)

STRATEGIES = {'auto': 'url-test', 'fallback': 'fallback', 'balance': 'load-balance', 'manual': None}
MODES = ('all', 'blocked', 'except')
PLATFORMS = (None, 'linux', 'macos', 'windows')
FRAGMENTS = (None, 'record', 'tcp')

#: Names that only exist inside a home or office network.
LOCAL_NAMES = ('lan', 'local', 'localdomain', 'internal', 'home.arpa')
LOOPBACK_NETWORKS = ('127.0.0.0/8', '::1/128')
#: Sources of what the programs of this computer send into the TUN. The local network cannot use them.
TUN_NETWORKS = ('198.18.0.0/15', 'fdfe:dcba:9876::/126')
PRIVATE_NETWORKS = ('10.0.0.0/8', '100.64.0.0/10', '169.254.0.0/16', '172.16.0.0/12', '192.168.0.0/16',
                    '224.0.0.0/4', '255.255.255.255/32', 'fc00::/7', 'fe80::/10', 'ff00::/8')
#: Unicast private/local networks (no multicast or limited broadcast).
PRIVATE_UNICAST = tuple(item for item in PRIVATE_NETWORKS if item not in ('224.0.0.0/4', '255.255.255.255/32', 'ff00::/8'))
_PRIVATE_UNICAST_NETS = tuple(ipaddress.ip_network(item) for item in PRIVATE_UNICAST)
#: Documentation networks with the addresses that `local_network.route_addresses` asks the system about. Left outside
#: a TUN they go on naming the real network, so the supervisor sees when it changes. Nothing is ever sent there.
ROUTE_PROBES = ('192.0.2.0/24', '2001:db8::/32')
#: What the core routes into a TUN of macOS by default, and NAT64. The core leaves out everything below 100::, and a
#: network without IPv4 reaches every IPv4 address through 64:ff9b::/96. Without that route it would go past the TUN.
MACOS_IPV6 = ('64:ff9b::/32', '100::/8', '200::/7', '400::/6', '800::/5', '1000::/4', '2000::/3', '4000::/2',
              '8000::/1')
DEVICE = 'pwbopen0'                 # The adapter on Linux and Windows. macOS numbers its own.
#: The address that the core gives the adapter. A device of the home reaches it only when the gateway is its router, and
#: finds it by this name only when the gateway answers its questions for names. `vpn/home_page.py` asks both.
INSIDE, INSIDE_NAME = '198.18.0.1', 'workbench-vpn.home.arpa'
#: Ways past every node. A group with protected traffic never keeps one of them.
DIRECT = frozenset({'DIRECT', 'PASS', 'COMPATIBLE'})
#: Country domains that do not follow from the two-letter code.
_COUNTRY_NAMES = {'RU': ('ru', 'su', 'xn--p1ai'), 'BY': ('by', 'xn--90ais'), 'KZ': ('kz', 'xn--80ao21a'),
                  'UA': ('ua', 'xn--j1amh'), 'CN': ('cn', 'xn--fiqs8s', 'xn--fiqz9s'),
                  'IR': ('ir', 'xn--mgba3a4f16a'), 'GB': ('uk',), 'AE': ('ae', 'xn--mgbaam7a8h'),
                  'SA': ('sa', 'xn--mgberp4a5d4ar'), 'PK': ('pk', 'xn--mgbai9azgqp6j')}

_TAIL, _WILDCARD = re.compile(r'(?::\d+)?(?:/.*)?$'), re.compile(r'^(?:\*\.|\+\.|\.)')
#: Go refuses such an address, and the core would then not start or call every node dead.
BAD_ESCAPE = re.compile('%(?![0-9A-Fa-f]{2})')
#: One name a line, alone or with all names below it.
_PATTERN = r'(?:\+?\.)?[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?'
_PATTERNS = re.compile(f'{_PATTERN}(?:\n{_PATTERN})*')
_UDP_OPTION = frozenset({'vless', 'vmess', 'trojan', 'ss', 'ssr', 'snell', 'mieru', 'anytls', 'wireguard', 'openvpn',
                         'trusttunnel', 'shadowquic', 'sudoku'})
#: Kinds that carry addresses only, so they look up every site themselves.
TUNNELS = frozenset({'wireguard', 'openvpn'})


@dataclass(frozen=True)
class Options:
    """What the person chose. JSON lists are accepted where a tuple is expected.

    `domains`, `apps` go through the VPN and `direct_*` stay outside it. In
    'blocked' mode the direct lists are the exceptions, in 'except' mode the
    tunnel lists are. 'all' knows only `direct_apps`, so the mode can be switched
    without losing the lists of sites. A domain covers its subdomains; addresses
    and networks are accepted next to names.
    """

    strategy: str = 'auto'
    mode: str = 'all'
    domains: tuple = ()
    direct_domains: tuple = ()
    direct_private: bool = True
    chain: tuple = ()                   # node keys or their public ids, entry first
    pairs: tuple = ()                   # 'entry:exit' by those ids: ways through two servers, the best first
    allow_public: bool = False
    allow_plain_http: bool = False      # the ports of `PLAIN_PORTS`, when a public node can read the traffic
    strangers: tuple = ()               # keys of own nodes behind which a stranger stands all the same, as with Tor
    plain_port: int | None = None       # our own port that tells the person what was stopped there
    plain_sites: tuple = ()             # pages without encryption that the person has opened all the same
    ipv6: bool = False
    udp: bool = True
    block_quic: bool = False
    test_url: str = 'https://www.gstatic.com/generate_204'
    interval: int = 300
    tolerance: int = 50
    dns: tuple = DEFAULT_DNS            # DoH, DoH3, DoT or DoQ, asked through the VPN
    direct_dns: tuple = ()              # asked outside it: direct sites and names of the nodes
    near_dns: tuple = ()                # resolvers of this very network by address, with a TUN; `Session` finds them
    tun: bool = False
    platform: str | None = None
    lan: bool = False                   # other devices may use the port; what they ask by name never goes out directly
    desync_port: int | None = None
    dns_upstream_via_proxy: bool = True
    apps: tuple = ()                    # process names, or paths when they contain a separator
    direct_apps: tuple = ()
    local_apps: tuple = ()              # our own helpers, whose connections must not re-enter a TUN
    bypass_addresses: tuple = ()        # servers of those helpers; the TUN does not take them at all
    answer_ports: tuple = ()            # TCP ports of this computer that answer the internet past a kill switch (Linux)
    direct_countries: tuple = ()        # ISO codes
    geoip: bool = False                 # the core folder holds a GeoIP database
    fragment: str | None = None         # hide the TLS handshake with the nodes themselves
    refused_domains: tuple = ()         # patterns of the core: ads and trackers, answered by nobody
    needed_domains: tuple = ()          # open although a pattern refuses them
    guests: tuple = ()                  # 'login>key>key': candidates beside the route, entry first, see `guests`
    proving: str = ''                   # The route is still being proved: only this login gets in, and no program
    hosts: tuple = ()                   # 'name=address,address' of the nodes: the core looks up none of these itself
    gateway: bool = False               # home-network gateway container: accepts routed LAN traffic and DNS on :53
    gateway_devices: tuple = ()         # private IPs/CIDRs allowed to use the gateway (empty = PRIVATE_UNICAST)
    direct_devices: tuple = ()          # private IPs/CIDRs routed DIRECT through the gateway
    fail_open: bool = False             # in gateway mode, route DIRECT when no server works (default fail closed)
    gateway_dns: tuple = ()             # optional DNS upstreams for gateway mode (plain/encrypted)
    direct_when_down: tuple = ()        # private IPs/CIDRs that go directly while no server works, see `spared`
    kid_devices: tuple = ()             # private IPs/CIDRs for which `kid_domains` are refused, or everything without a list
    kid_domains: tuple = ()             # patterns of the core: sites for adults

    weak_link: bool = False
    two_paths: bool = False
    game_mode: bool = False
    site_paths: tuple = ()             # 'site>server id', from the two successful site checks of this session

    site_countries: dict[str, str] = field(default_factory=dict, hash=False)
    country_exits: tuple = ()          # 'CC>key', with ! before a key used only for this country
    site_pins: dict[str, str] = field(default_factory=dict, hash=False)
    pin_exits: tuple = ()              # 'id16>key', with ! before a key used only for pinned sites
    nearby: bool = False              # desktop discovery or isolation, selected by direct_private
    trial: tuple = ()                  # One approved server and its temporary TLS settings.
    dns_guard: bool = False
    dns_search: tuple = ()             # Suffixes the system may append before asking the tunnel.
    first_login: str = ''              # Our own two questions about a new site get in by it, see `service.first_way`.
    first_direct: tuple = ()           # Exact names whose pages open better past the server, for now
    first_vpn: tuple = ()              # The same for the other way, where only listed sites go through the server
    paused: bool = False               # For some minutes everything of this computer goes directly, see `service.pause`
    sign_in_login: str = ''            # The window with the sign-in page of a hotel goes past the server by it, for some minutes

    def __post_init__(self):
        for item in fields(self):
            value = getattr(self, item.name)
            if type(item.default) is tuple:
                if type(value) not in (tuple, list) or any(type(entry) is not str for entry in value):
                    raise UnblockError('invalid_option', item.name)
                object.__setattr__(self, item.name, tuple(value))
            elif type(item.default) is bool and type(value) is not bool:
                raise UnblockError('invalid_option', item.name)
        for name, allowed in (('strategy', STRATEGIES), ('mode', MODES), ('platform', PLATFORMS),
                              ('fragment', FRAGMENTS)):
            if getattr(self, name) not in tuple(allowed):
                raise UnblockError('invalid_option', name)
        if self.trial and (len(self.trial) != 2 or not re.fullmatch('[a-f0-9]{16}', self.trial[0])
                           or self.trial[1] not in ('records', 'chrome', 'firefox')
                           or (self.trial[1] == 'records' and (not self.fragment or self.mode == 'blocked'))):
            raise UnblockError('invalid_option', 'trial')
        if self.two_paths and (self.strategy != 'auto' or self.pairs or self.chain or self.proving):
            raise UnblockError('invalid_option', 'two_paths')
        if self.site_paths and (not self.two_paths or len(self.site_paths) > 8):
            raise UnblockError('invalid_option', 'site_paths')
        seen = set()
        for item in self.site_paths:
            name, _, ident = item.partition('>')
            if (not re.fullmatch('[a-f0-9]{16}', ident) or name in seen or '.' not in name
                    or ':' in name or name.endswith('.') or name.rpartition('.')[2].isdigit() or name != host(name)):
                raise UnblockError('invalid_option', 'site_paths')
            seen.add(name)
        if type(self.first_login) is not str or self.first_login and not re.fullmatch('[a-z0-9-]{8,56}', self.first_login):
            raise UnblockError('invalid_option', 'first_login')
        if (self.first_login or self.first_direct or self.first_vpn) and (
                self.pairs or self.chain or self.proving or self.gateway or self.lan):
            raise UnblockError('invalid_option', 'first_login')
        if self.paused and (self.gateway or self.lan or self.proving or self.dns_guard):
            raise UnblockError('invalid_option', 'paused')      # Another device never asked for it, and a proof goes on.
        if type(self.sign_in_login) is not str or self.sign_in_login and not re.fullmatch('signin-[a-f0-9]{16}', self.sign_in_login):
            raise UnblockError('invalid_option', 'sign_in_login')
        for name in ('first_direct', 'first_vpn'):
            value = getattr(self, name)
            if len(value) > MAX_FIRST or len(set(value)) != len(value) or not all(map(_page_name, value)):
                raise UnblockError('invalid_option', name)
        object.__setattr__(self, 'site_countries', site_countries(self.site_countries))
        codes, keys = set(), set()
        for item in self.country_exits:
            code, _, key = item.partition('>')
            if (code not in self.site_countries.values() or not re.fullmatch('!?[a-f0-9]{64}', key)
                    or code in codes or key.lstrip('!') in keys):
                raise UnblockError('invalid_option', 'country_exits')
            codes.add(code)
            keys.add(key.lstrip('!'))
        object.__setattr__(self, 'site_pins', site_pins(self.site_pins))
        pin_ids, pin_keys = set(), set()
        for item in self.pin_exits:
            ident, _, key = item.partition('>')
            bare = key.lstrip('!')
            if (ident not in self.site_pins.values() or not re.fullmatch('!?[a-f0-9]{64}', key)
                    or bare[:16] != ident or ident in pin_ids or bare in pin_keys):
                raise UnblockError('invalid_option', 'pin_exits')
            pin_ids.add(ident)
            pin_keys.add(bare)
        if self.pairs and self.chain:
            raise UnblockError('invalid_option', 'pairs')
        for name, low, high in (('interval', 10, 86400), ('tolerance', 0, 65535)):
            if type(getattr(self, name)) is not int or not low <= getattr(self, name) <= high:
                raise UnblockError('invalid_option', name)
        if self.desync_port is not None:
            object.__setattr__(self, 'desync_port', port(self.desync_port))
        if self.plain_port is not None:
            object.__setattr__(self, 'plain_port', port(self.plain_port))
        if not _is_url(self.test_url):
            raise UnblockError('invalid_test_url')
        if not self.dns or self.dns_guard and (self.gateway or len(self.dns) > 8):
            raise UnblockError('invalid_dns')
        if self.dns_search:
            from proxy_workbench.network.dns import guard
            if guard.suffixes(self.dns_search) != self.dns_search:
                raise UnblockError('invalid_dns')
            if not self.dns_guard:
                object.__setattr__(self, 'dns_search', ())
        # Fail while the form is open, not when the tunnel starts.
        for value in self.dns:
            if not resolver(value).literal and self.dns_guard:
                raise UnblockError('invalid_dns')
        for value in self.direct_dns:
            resolver(value, plain=True)
        if any(resolver(value, plain=True).scheme != 'udp' for value in self.near_dns):
            raise UnblockError('invalid_dns')
        targets(self.plain_sites)
        targets(self.domains), targets(self.direct_domains), country_names(self.direct_countries)
        if targets(self.bypass_addresses)[0]:
            raise UnblockError('invalid_address')
        if len(self.answer_ports) > 16 or any(
                not (re.fullmatch('[1-9][0-9]{0,4}', value) and int(value) < 65536) for value in self.answer_ports):
            raise UnblockError('invalid_port')
        for value in (*self.apps, *self.direct_apps, *self.local_apps):
            if not value.strip() or ',' in value or not value.isprintable():
                raise UnblockError('invalid_app')
        # A long list becomes a part of the document as it is, also in the process of the administrator.
        _patterns(self.refused_domains)
        _patterns(self.kid_domains)
        if targets(self.needed_domains)[1]:
            raise UnblockError('invalid_domain')
        if self.fail_open and not self.gateway:
            raise UnblockError('invalid_option', 'fail_open')
        if self.gateway and not self.tun or not self.gateway and (self.direct_when_down or self.kid_devices):
            raise UnblockError('invalid_option', 'gateway')
        for value in (self.gateway_devices, self.direct_devices, self.direct_when_down, self.kid_devices):
            _private_cidrs(value)
        for value in self.gateway_dns:
            resolver(value, plain=True)


def _page_name(name):
    """One exact name of a site in the form in which the core sees it."""
    try:
        return (len(name) <= 253 and '.' in name and ':' not in name and not name.endswith('.')
                and not name.rpartition('.')[2].isdigit() and name == name.lower() == host(name))
    except UnblockError:
        return False


def _is_url(value):
    if type(value) is not str or len(value) > 2048 or not value.isascii() or re.search(r'[\s"\\]', value) or (
            BAD_ESCAPE.search(value)):
        return False
    try:
        parts = urlsplit(value)
        return parts.scheme in ('http', 'https') and bool(parts.hostname) and parts.username is None and (
            parts.port is None or parts.port > 0)
    except ValueError:
        return False


class Resolver(NamedTuple):
    scheme: str
    host: str
    port: int
    path: str

    @property
    def literal(self):
        try:
            return bool(ipaddress.ip_address(self.host))
        except ValueError:
            return False

    @property
    def url(self):
        return self.via('')

    def via(self, fragment):
        if self.scheme == 'system':
            return 'system'
        name = f'[{self.host}]' if ':' in self.host else self.host
        scheme = self.scheme
        if scheme == 'h3':
            scheme = 'https'
            fragment += ('&' if fragment else '#') + 'h3=true'
        return f'{scheme}://{name}:{self.port}{self.path}{fragment}'


_DNS_PORTS = {'https': 443, 'h3': 443, 'tls': 853, 'quic': 853}
_PLAIN_PORTS = {**_DNS_PORTS, 'udp': 53, 'tcp': 53}


def resolver(value, plain=False):
    """Parse encrypted DNS. `plain` also admits 'system' and unencrypted DNS by address."""
    if type(value) is not str:
        raise UnblockError('invalid_dns')
    if plain and value == 'system':
        return Resolver('system', '', 0, '')
    ports = _PLAIN_PORTS if plain else _DNS_PORTS
    try:
        if plain and '%' not in value:
            try:
                return Resolver('udp', str(ipaddress.ip_address(value)), 53, '')
            except ValueError:
                pass
        if len(value) > 2048 or not value.isascii() or not value.isprintable() or re.search(r'[ "\\#?@]', value) or (
                BAD_ESCAPE.search(value)):
            raise ValueError
        parts = urlsplit(value)
        if parts.scheme not in ports or parts.port == 0 or parts.netloc.endswith(':') or '%' in parts.netloc:
            raise ValueError
        found = Resolver(parts.scheme, host(parts.hostname), port(parts.port or ports[parts.scheme]),
                         parts.path)
    except (ValueError, KeyError, UnblockError):
        raise UnblockError('invalid_dns') from None
    if found.scheme in ('https', 'h3'):
        return found if len(found.path) > 1 else found._replace(path='/dns-query')
    if found.path not in ('', '/') or (found.scheme in ('udp', 'tcp') and not found.literal):
        raise UnblockError('invalid_dns')
    return found._replace(path='')


@lru_cache(maxsize=4)
def _patterns(values):
    if len(values) > MAX_TARGETS:
        raise UnblockError('too_many_domains')
    text = '\n'.join(values)
    if values and (text.count('\n') >= len(values) or not _PATTERNS.fullmatch(text)):
        raise UnblockError('invalid_domain')


def _private_cidrs(values):
    """Normalize IPv4/IPv6 addresses or CIDRs strictly inside PRIVATE_UNICAST."""
    result = {}
    for raw in values:
        text = raw.strip()
        if not text:
            continue
        if '%' in text:
            raise UnblockError('invalid_address')
        try:
            network = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise UnblockError('invalid_address') from None
        if not any(network.version == allowed.version and network.subnet_of(allowed)
                   for allowed in _PRIVATE_UNICAST_NETS):
            raise UnblockError('invalid_address')
        result[str(network)] = None
    return tuple(result)


def gateway_allowed_sources(options):
    """Private source CIDRs allowed to use the container gateway. Who is named in any of the lists belongs to them."""
    if options.gateway_devices:
        return _private_cidrs((*options.gateway_devices, *options.direct_devices, *options.direct_when_down,
                               *options.kid_devices))
    return PRIVATE_UNICAST


def without(networks, others):
    """These networks without the addresses of the others."""
    left = [ipaddress.ip_network(item) for item in networks]
    for gone in map(ipaddress.ip_network, others):
        left = [part for item in left for part in (
            [item] if item.version != gone.version or not item.overlaps(gone) else
            () if item.subnet_of(gone) else sorted(item.address_exclude(gone)))]
    return tuple(map(str, left))


def spared(options):
    """Devices of a closed gateway that go directly while no server works. Who is in the list of the VPN too stays closed."""
    if not options.gateway or options.fail_open:
        return ()
    return without(_private_cidrs(options.direct_when_down), _private_cidrs(options.gateway_devices))


def past_a_closed_gateway(options):
    """Everybody whom a closed gateway serves although no server works: with `spared` also who always goes directly.

    Without `spared` nobody, and the gateway keeps no way open for names either.
    """
    found = spared(options)
    return tuple(dict.fromkeys((*_private_cidrs(options.direct_devices), *found))) if found else ()


def _network(text):
    # The last label of a name is never a number, so most of a long list is not parsed twice. An IPv6 address may
    # end with `%` and any text at all, and these lines also become rules of the firewall.
    if '%' not in text and (':' in text or text[-1:].isdigit()):
        with suppress(ValueError):
            return str(ipaddress.ip_network(text, strict=False))
    return None


@lru_cache(maxsize=8)
def targets(values):
    """Split a pasted list into domain names and networks. Links, ports and wildcards are cleaned up."""
    names, networks = {}, {}
    if len(values) > MAX_TARGETS:
        raise UnblockError('too_many_domains')
    for number, value in enumerate(values, 1):
        text = value.strip()
        if not text or text.startswith('#'):
            continue
        network = _network(text)
        if network is None:
            try:
                text = (urlsplit(text).hostname or '') if '://' in text else _TAIL.sub('', text)
                text = host(_WILDCARD.sub('', text)).rstrip('.')
                if '%' in text:
                    raise ValueError
            except (ValueError, UnblockError):
                raise UnblockError('invalid_domain', number) from None
            network = _network(text)
        if network is None:
            names[text] = None
        else:
            networks[network] = None
    return tuple(names), tuple(networks)


def site_countries(values):
    """A site is a DNS suffix, never an address, a rule fragment or a network-local name."""
    if type(values) is not dict or len(values) > 20:
        raise UnblockError('invalid_option', 'site_countries')
    result = {}
    for raw, code in values.items():
        if type(raw) is not str or len(raw) > 253 or not raw.isprintable() or raw != raw.strip(' []'):
            raise UnblockError('invalid_domain')
        try:
            name = host(raw).rstrip('.')
        except UnblockError:
            raise UnblockError('invalid_domain') from None
        if (name in result or '.' not in name or ':' in name or name.rpartition('.')[2].isdigit()
                or _under(name, ('localhost', *LOCAL_NAMES))):
            raise UnblockError('invalid_domain')
        if type(code) is not str or not re.fullmatch('[a-zA-Z]{2}', code):
            raise UnblockError('invalid_country')
        result[name] = code.upper()
    if len(set(result.values())) > 4:
        raise UnblockError('invalid_option', 'site_countries')
    return result


def _under(name, suffixes):
    return any(name == suffix or name.endswith('.' + suffix) for suffix in suffixes)


def country_sites(options):
    """Only sites already covered by the VPN. An explicit direct exception keeps its scope."""
    if (not options.site_countries or options.chain or options.pairs or options.proving or options.gateway
            or options.strategy == 'manual' or _only_apps(options)):
        return {}
    listed = targets(options.domains)[0] if options.mode == 'blocked' else ()
    direct = (*targets(options.direct_domains)[0], *country_names(options.direct_countries)) if options.mode != 'all' else ()
    return {name: options.site_countries[name] for name in sorted(options.site_countries, key=len, reverse=True)
            if (options.mode != 'blocked' or _under(name, listed)) and not _under(name, direct)}


def country_groups(route, options, missing=()):
    """A single proved exit per country. Unresolved sites get only a refusal."""
    sites = country_sites(options)
    if not sites:
        return {}
    known = {link.node.key: link for link in route.links if link.name not in missing}
    result = {}
    taken = {link.name for link in route.links}
    for item in options.country_exits:
        code, _, key = item.partition('>')
        link = known.get(key.lstrip('!'))
        if link is None or code not in sites.values() or is_local(link.node.server):
            continue
        group = 'From-' + code
        while group in taken:
            group += '+'
        result[code] = group, link
    return result


def site_pins(values):
    """Domain -> 16-hex server id. Strict DNS suffixes only, never local names or addresses."""
    if type(values) is not dict or len(values) > 20:
        raise UnblockError('invalid_option', 'site_pins')
    result = {}
    for raw, ident in values.items():
        if type(raw) is not str or len(raw) > 253 or not raw.isprintable() or raw != raw.strip(' []'):
            raise UnblockError('invalid_domain')
        try:
            name = host(raw).rstrip('.')
        except UnblockError:
            raise UnblockError('invalid_domain') from None
        if (name in result or '.' not in name or ':' in name or name.rpartition('.')[2].isdigit()
                or _under(name, ('localhost', *LOCAL_NAMES))):
            raise UnblockError('invalid_domain')
        if type(ident) is not str or not re.fullmatch('[a-f0-9]{16}', ident):
            raise UnblockError('invalid_option', 'site_pins')
        result[name] = ident
    return result


def pinned_sites(options):
    """Pinned sites covered by the VPN. Protection modes and explicit direct rules take priority."""
    if (not options.site_pins or options.chain or options.pairs or options.proving or options.gateway
            or options.strategy == 'manual' or _only_apps(options)):
        return {}
    listed = targets(options.domains)[0] if options.mode == 'blocked' else ()
    direct = (*targets(options.direct_domains)[0], *country_names(options.direct_countries)) if options.mode != 'all' else ()
    return {name: options.site_pins[name] for name in sorted(options.site_pins, key=len, reverse=True)
            if (options.mode != 'blocked' or _under(name, listed)) and not _under(name, direct)}


def pin_groups(route, options, missing=()):
    """A single pinned exit per server id. Unresolved sites get only a refusal."""
    sites = pinned_sites(options)
    if not sites:
        return {}
    known = {link.node.key: link for link in route.links if link.name not in missing}
    result = {}
    taken = {link.name for link in route.links} | {group for group, _ in country_groups(route, options, missing).values()}
    for item in options.pin_exits:
        ident, _, key = item.partition('>')
        link = known.get(key.lstrip('!'))
        if link is None or ident not in sites.values() or is_local(link.node.server):
            continue
        group = 'Pin-' + ident
        while group in taken:
            group += '+'
        taken.add(group)
        result[ident] = group, link
    return result


def site_rules(options):
    """Match the longest suffix of each kind. A narrower rule cannot erase the other choice."""
    countries = country_sites(options) if getattr(options, 'site_countries', None) else {}
    pins = pinned_sites(options) if getattr(options, 'site_pins', None) else {}

    def match(name, choices):
        return next((value for suffix, value in choices.items() if _under(name, (suffix,))), None)

    return {name: (match(name, countries), match(name, pins)) for name in sorted(pins | countries, key=len, reverse=True)}


def site_targets(options, countries, pins):
    """An overlapping pin and country must agree on one available server."""
    for name, (code, ident) in site_rules(options).items():
        country, pin = countries.get(code), pins.get(ident)
        if code and ident and (not country or not pin or country[1].node.key != pin[1].node.key):
            yield name, None
        else:
            yield name, country or pin


def country_names(codes):
    """Top-level domains of the countries."""
    result = {}
    for code in codes:
        if not re.fullmatch('[A-Za-z]{2}', code):
            raise UnblockError('invalid_country')
        result.update(dict.fromkeys(_COUNTRY_NAMES.get(code.upper(), (code.lower(),))))
    return tuple(result)


def named(nodes):
    """The same nodes under the names a configuration gives them. Duplicates are merged."""
    distinct = unique(nodes)
    result, taken = [], {*RESERVED, *(node.name for node in distinct)}
    for node in distinct:
        name, number = node.name, 2
        while node.name in RESERVED and name in taken:
            suffix = f' ({number})'
            name, number = node.name[:MAX_NAME - len(suffix)] + suffix, number + 1
        taken.add(name)
        result.append(node if name == node.name else Node(name, node.options, node.source))
    return tuple(result)


class Link(NamedTuple):
    name: str
    node: Node
    via: str | None                     # the outbound that carries the connection to this node


class Plan(NamedTuple):
    links: tuple                        # every outbound of the configuration
    exits: tuple                        # names a person can choose from
    readable: bool                      # a stranger's server can read unencrypted traffic


def carries_udp(node):
    """Whether datagrams can pass through this node."""
    options, mux = node.options, node.options.get('smux') or {}
    if node.kind in ('hysteria', 'hysteria2', 'tuic') or (mux.get('enabled') and not mux.get('only-tcp')):
        return True
    if node.kind in ('http', 'ssh'):
        return False
    return options.get('udp', udp_default(node)) is True


def udp_default(node):
    if node.kind == 'snell' and node.options.get('version', 1) < 3:
        return False                    # The core stops when an old version is asked for UDP.
    # A plugin carries only the TCP stream, so plain UDP would reach a closed port.
    return node.kind in _UDP_OPTION and not (node.options.get('plugin') and not node.options.get('udp-over-tcp'))


def single_key(node):
    """What only one connection at a time may use, or None. With two of them the server answers just the last one."""
    if node.kind == 'wireguard':
        return node.options.get('private-key')
    return openvpn.account(node.options) if node.kind == 'openvpn' else None


def _asked_for(node):
    """Whether the core itself looks up the name of this server as soon as a program sends datagrams through it.

    It does that for Shadowsocks, also behind another server. Then a DNS server learns who goes to the second one.
    """
    with suppress(ValueError):
        ipaddress.ip_address(node.server)
        return False
    mux = node.options.get('smux') or {}
    return node.kind in ('ss', 'ssr') and not node.options.get('udp-over-tcp') and not (
        mux.get('enabled') and not mux.get('only-tcp'))


def needs_udp(node):
    """Whether a connection to the server itself uses UDP. XHTTP may download over HTTP/3 and upload over TCP."""
    download = (node.options.get('xhttp-opts') or {}).get('download-settings') or {}
    return node.over_udp or download.get('alpn') == ['h3']


def encrypted(node, shared=False):
    """Protected from a server in front of this node, including one that impersonates it.

    `shared`: others know the account too, as everybody does for a server from a public list. A password opens the
    traffic of some kinds to whoever knows it, so then only a key or a checked certificate of the server counts.
    """
    options = node.options
    if node.kind == 'vless' and options.get('encryption') not in (None, '', 'none'):
        return True
    if modern.download_unverified(options) or modern.unencrypted(node):
        return False
    if node.kind == 'wireguard' or node.security == 'reality' or (node.kind == 'ssh' and options.get('host-key')):
        return True
    if node.kind == 'openvpn':              # The core checks who signed the certificate, but not whose name it carries.
        return not openvpn.public_authority(options)
    if node.kind == 'sudoku' and options.get('server-key'):
        return True
    if node.kind in ('mieru', 'shadowquic', 'sudoku') and not shared:
        return True
    if node.kind == 'snell' and not shared:
        return options.get('mode') != 'unsafe-raw'      # that mode of version 6 has no encryption
    if not shared and node.kind in ('vmess', 'ss', 'ssr') and options.get('cipher') not in ('none', 'plain', 'dummy', 'zero'):
        return True
    return _certified(node)


def _certified(node):
    """Whether the core checks the certificate of this server."""
    options = node.options
    # For TUIC the core stops checking the certificate as soon as the name is hidden.
    unchecked = options.get('skip-cert-verify') or options.get('disable-sni')
    return node.security == 'tls' and not options.get('shadow-tls-opts') and (not unchecked or bool(options.get('fingerprint')))


_MODERN_SS = re.compile(
    r'2022-blake3-|aes-(?:128|192|256)-(?:gcm|gcm-siv|ccm)|x?chacha(?:8|20)-ietf-poly1305|'
    r'rabbit128-poly1305|aegis-|aez-|deoxys-|lea-|ascon')


def proven(node):
    """Whether nobody on the way can pretend to be this server.

    A shared password proves nothing when it stands in a public list: everybody has it, and could answer with it.
    """
    if node.kind in ('ss', 'ssr'):
        if node.source == 'public':
            return node.security == 'reality' or _certified(node)
        return node.security == 'reality' or _certified(node) or bool(
            _MODERN_SS.match(str(node.options.get('cipher', '')).lower()))
    if node.source == 'public' and (node.kind in ('vmess', 'snell', 'mieru', 'shadowquic')
                                    or node.kind == 'sudoku' and not node.options.get('server-key')):
        return node.security == 'reality' or _certified(node)
    return encrypted(node)


def way_encrypted(node):
    """Whether traffic to this server is encrypted, even if the server identity is not checked."""
    options = node.options
    if modern.unencrypted(node):
        return False
    if node.security != 'none' or node.kind in (
            'wireguard', 'mieru', 'ssh', 'hysteria', 'hysteria2', 'tuic', 'trojan', 'anytls', 'openvpn', 'shadowquic', 'sudoku'):
        return True
    if node.kind == 'snell':
        return options.get('mode') != 'unsafe-raw'
    if node.kind in ('vmess', 'ss', 'ssr'):
        return str(options.get('cipher', '')).lower() not in ('none', 'plain', 'dummy', 'zero')
    if node.kind == 'vless':
        return options.get('encryption') not in (None, '', 'none')
    return False


def transport_quality(node):
    """One word for the link to this server: 'checked', 'unverified' or 'plain'."""
    if proven(node):
        return 'checked'
    return 'unverified' if way_encrypted(node) else 'plain'


def is_local(address):
    """Does this address mean the computer that uses it?"""
    try:
        found = ipaddress.ip_address(address)
        found = getattr(found, 'ipv4_mapped', None) or found
        return found.is_loopback or found.is_unspecified
    except ValueError:
        name = address.rstrip('.').lower()
        return name == 'localhost' or name.endswith('.localhost')


def _readable(route, strangers=()):
    """Can a stranger's server on this route see the traffic after the last encryption is removed?"""
    for node in reversed(route):
        if node.source == 'public' or node.key in strangers:
            return True
        if encrypted(node):
            return False
    return False


def _paired(pool, pairs):
    """Several ways, each through two servers. Only the second ones can be chosen, and each has one first one.

    No server is a first one here and a second one there: it would see who asks and what is asked for.
    """
    known, firsts, seconds = {}, {}, {}
    for node in pool:
        known[node.key] = known[node.key[:16]] = node
    for pair in pairs:
        before, node = (known.get(item) for item in pair.partition(':')[::2])
        if before is None or node is None:
            raise UnblockError('chain_unknown_node')
        if node.name in seconds:
            raise UnblockError('chain_repeats')
        if is_local(node.server):
            raise UnblockError('chain_local_not_first')
        if needs_udp(node) and not carries_udp(before):
            raise UnblockError('chain_needs_udp')
        if not encrypted(node, node.source == 'public'):        # Else the first server reads the names of the sites on their way.
            raise UnblockError('exit_not_encrypted')
        firsts[before.name], seconds[node.name] = before, (node, before.name)
    if {node.server for node in firsts.values()} & {node.server for node, _ in seconds.values()}:
        raise UnblockError('chain_repeats')
    return Plan((*(Link(name, node, None) for name, node in firsts.items()),
                 *(Link(name, node, via) for name, (node, via) in seconds.items())), tuple(seconds),
                any(_readable((firsts[via], node)) for node, via in seconds.values()))


def plan(nodes, options):
    """Check consent and the chain, then name every outbound."""
    if type(options) is not Options or any(type(node) is not Node for node in nodes):
        raise UnblockError('invalid_option')
    if not options.allow_public and any(node.source == 'public' for node in nodes):
        raise UnblockError('public_nodes_need_consent')
    away = visitors(options)
    pool = named([node for node in nodes if node.key not in away] if away else nodes)
    active_codes = set(country_sites(options).values())
    active_pins = set(pinned_sites(options).values())
    country_extra = {key[1:] for item in options.country_exits if (key := item.partition('>')[2]).startswith('!')}
    pin_extra = {key[1:] for item in options.pin_exits if (key := item.partition('>')[2]).startswith('!')}
    active_extra = (
        {key[1:] for item in options.country_exits
         if (code := item.partition('>')[0]) in active_codes and (key := item.partition('>')[2]).startswith('!')}
        | {key[1:] for item in options.pin_exits
           if (ident := item.partition('>')[0]) in active_pins and (key := item.partition('>')[2]).startswith('!')}
    )
    inactive_extra = (country_extra | pin_extra) - active_extra
    if inactive_extra:
        pool = tuple(node for node in pool if node.key not in inactive_extra)
    extra = country_extra | pin_extra
    if options.pairs:
        return _paired(pool, options.pairs)
    if not options.chain:
        main = [node for node in pool if node.key not in extra] if extra else pool
        if extra and not main:
            raise UnblockError('no_nodes')
        return Plan(tuple(Link(node.name, node, None) for node in pool), tuple(node.name for node in main),
                    any(_readable((node,), options.strangers) for node in main))
    if len(options.chain) < 2:
        raise UnblockError('chain_too_short')
    route = []
    for wanted in options.chain:
        found = [node for node in pool if wanted in (node.key, node.key[:16])]
        if len(found) != 1:
            raise UnblockError('chain_unknown_node')
        if found[0] in route:
            raise UnblockError('chain_repeats')
        route.append(found[0])
    for before, node in zip(route, route[1:]):
        # A loopback address in the middle would mean the previous server, not this computer.
        if is_local(node.server):
            raise UnblockError('chain_local_not_first')
        if needs_udp(node) and not carries_udp(before):
            raise UnblockError('chain_needs_udp')
    names = [node.name for node in route]
    return Plan(tuple(map(Link, names, route, [None, *names])), (names[-1],), _readable(route, options.strangers))


def with_own_dns(proxy, dns=DEFAULT_DNS):
    """Let a WireGuard or OpenVPN outbound ask its DNS through its own tunnel.

    It carries addresses only, so it looks up every site itself, the address of the node test
    included. The core would send those questions through the main group. With the kill switch on,
    the group refuses everything until this very node has passed the test.
    """
    if proxy.get('type') in TUNNELS:
        proxy.setdefault('udp', True)       # Off by default, and then a plain DNS server in the tunnel is out of reach.
        if not (proxy.get('remote-dns-resolve') and proxy.get('dns')):
            proxy.update({'remote-dns-resolve': True, 'dns': list(dns)})
    return proxy


def _numeric(resolvers):
    """Those that need no other resolver to be found."""
    return [item.url for item in resolvers if item.literal] or list(DEFAULT_DNS)


def visitors(options):
    """Keys of the nodes that are in the configuration as guests only. A node of the route is never one of them."""
    return frozenset(item[1:] for row in options.guests for item in row.split('>')[1:] if item.startswith('!'))


def guests(nodes, options, *, taken=()):
    """(outbounds, rules) of candidates that are measured beside the route.

    None of them is in a group, so no program can reach one. The only way to a guest is the login of the measurement,
    which is random and of one use.
    """
    known, rows, rules, used = {node.key: node for node in nodes}, [], [], set(taken)
    for number, row in enumerate(options.guests):
        login, *keys = row.split('>')
        way = [known.get(key.lstrip('!')) for key in keys]
        if not re.fullmatch('[a-z0-9-]{8,64}', login) or None in way:
            raise UnblockError('invalid_option', 'guests')
        if not way:                             # The question what sites see without any server.
            rules.append(f'IN-USER,{login},DIRECT')
            continue
        if options.tun and is_local(way[0].server):
            raise UnblockError('local_helper_needs_bypass')
        via = None
        for place, node in enumerate(way):
            name = f'Guest-{number}-{place}'
            while name in used:
                name += '+'
            used.add(name)
            proxy = with_own_dns(node.outbound(name, via), _numeric(map(resolver, options.dns)))
            if udp_default(node):
                proxy.setdefault('udp', True)
            rows.append(proxy)
            via = name
        rules += [f'IN-USER,{login},{via}', *_line(login, via)]
    return rows, rules


def _line(login, via):
    """The core does not know the login of a datagram, only the port it came from. So that port is a part of the login."""
    port = re.search(r'-u(\d{1,5})$', login)
    same = port and f'AND,((NETWORK,UDP),(SRC-IP-CIDR,{LOOPBACK}/32),(SRC-PORT,{port[1]}))'
    return [f'{same},{via}', f'{same},REJECT'] if port else []


def _hosts(nodes, options):
    """The addresses of servers whose names were looked up before, see `pins`. Only for the nodes of this document."""
    result, mine = {}, {name for node in nodes for name in pins.names(node)}
    for row in options.hosts:
        name, _, found = row.partition('=')
        try:
            addresses = [str(ipaddress.ip_address(item)) for item in found.split(',')]
        except ValueError:
            raise UnblockError('invalid_option', 'hosts') from None
        if name in mine and all(map(pins.public, addresses)):
            result[name] = addresses
    return result


def _outbounds(route, options):
    result, own = [], _numeric(map(resolver, options.dns))
    for link in route.links:
        via = link.via
        proxy = with_own_dns(link.node.outbound(link.name, via), own)
        if via is None:
            trial_proxy(proxy, link.node, options)
        if options.pairs and link.via is not None and _asked_for(link.node):
            proxy['udp'] = False
        if udp_default(link.node):
            proxy.setdefault('udp', True)
        if link.node.kind == 'trojan' and proxy.get('network') == 'ws':
            # The core offers this list as is, and a server that picks h2 refuses a WebSocket.
            proxy.pop('alpn', None)
        result.append(proxy)
    if options.desync_port is not None:
        result.append(dict(name=DESYNC, type='socks5', server=LOOPBACK, port=options.desync_port, udp=False))
    if _guarded(route, options) and options.plain_port is not None:
        result.append(dict(name=STOPPED, type='socks5', server=LOOPBACK, port=options.plain_port, udp=False))
    return result


def trial_proxy(proxy, node, options):
    # Apply changes to the outbound only: selections, pin proofs and stored keys keep their identity.
    if options.trial:
        ident, method = options.trial
        if node.key[:16] != ident:
            return
        if method in ('chrome', 'firefox'):
            proxy['client-fingerprint'] = method
            return
    if options.fragment and fragmentable(node):
        proxy['dialer-proxy'] = DESYNC


def fragmentable(node):
    # REALITY shows an allowed name on purpose, and its server reads the handshake record as is.
    return node.security == 'tls' and not needs_udp(node) and not is_local(node.server)


def _no_core_check(route, options):
    """Whether the core must not run its own group health checks on `route.exits`.

    A WireGuard peer replies only to the last endpoint that shook hands with its key, so
    health checks across sealed pairs or duplicate WireGuard keys steal replies from the
    active tunnel. An OpenVPN server throws out the first connection of an account in the same way.
    """
    exits = set(route.exits)
    wg_keys = [
        single_key(link.node)
        for link in route.links
        if link.name in exits and link.node.kind in TUNNELS
    ]
    if options.pairs and wg_keys:
        return True
    non_empty = [key for key in wg_keys if key]
    return len(non_empty) != len(set(non_empty))


def _site_groups(route, options):
    """Only named sites that have already opened on both paths. All other traffic follows Open."""
    if not options.site_paths or options.mode != 'all' or options.gateway or len(route.exits) != 2:
        return
    taken = {link.name for link in route.links}
    for link in route.links:
        group = 'Site-' + link.node.key[:16]
        names = [item.partition('>')[0] for item in options.site_paths if item.endswith('>' + link.node.key[:16])]
        if names:
            while group in taken:
                group += '+'
            taken.add(group)
            yield group, link.name, names


def _groups(route, options):
    """The main group and the automatic one below it.

    A group picks just one member. The session races checks and selects their winners without duplicating user data.
    """
    exits, groups = list(route.exits), []
    kind = None if _no_core_check(route, options) else STRATEGIES[options.strategy]
    if kind and exits:
        auto = dict(name=AUTO, type=kind, proxies=exits[:2] if options.two_paths else list(exits),
                    url=options.test_url, interval=options.interval,
                    lazy=False, timeout=12000 if options.weak_link else 8000)
        # Two failures inside the timeout start a check at once instead of waiting for the interval. The
        # core gives up on a silent node after 5 seconds, so a shorter timeout never sees two of them.
        auto.update({'max-failed-times': 2, 'empty-fallback': 'REJECT'})
        if urlsplit(options.test_url).path.endswith('/generate_204'):
            auto['expected-status'] = '204'     # a block page or a login portal answers 200
        if kind == 'url-test':
            auto['tolerance'] = options.tolerance
        elif kind == 'load-balance':
            auto['strategy'] = 'consistent-hashing'     # one site keeps one exit, so logins survive
        groups.append(auto)
        exits.insert(0, AUTO)
    if options.two_paths and exits:
        # A reload resets the selector. No traffic before the supervisor sees a permitted answer.
        exits.insert(0, 'REJECT')
        for group, target, _ in _site_groups(route, options):
            groups.append(dict(name=group, type='select', proxies=[OPEN, target]))
    for group, link in country_groups(route, options).values():
        groups.append(dict(name=group, type='select', proxies=[link.name], **{'empty-fallback': 'REJECT'}))
    for group, link in pin_groups(route, options).values():
        groups.append(dict(name=group, type='select', proxies=[link.name], **{'empty-fallback': 'REJECT'}))
    if past_a_closed_gateway(options):
        groups.append({'name': SPARE, 'type': 'select', 'proxies': [OPEN, 'DIRECT']})
        if _guarded(route, options):
            groups.append({'name': SPARE_PLAIN, 'type': 'select', 'proxies': ['REJECT', 'DIRECT']})
    return [{'name': OPEN, 'type': 'select', 'proxies': exits or [DESYNC], 'empty-fallback': 'REJECT'}, *groups]


def _guarded(route, options):
    """Whether traffic without encryption has to stay away from the servers of this route."""
    return route.readable and not options.allow_plain_http


def _program(item):
    """The rule for one program. An application of macOS is a folder with several programs."""
    item = item.strip()
    if re.search(r'/[^/]+\.app/?$', item):
        return f"PROCESS-PATH-REGEX,^{re.escape(item.rstrip('/'))}/"
    return ('PROCESS-PATH,' if re.search(r'[\\/]', item) else 'PROCESS-NAME,') + item


class _Rules:
    """Rules with their inline rule sets. A set keeps a long list to one lookup."""

    def __init__(self, guard_plain, told=False, opened=()):
        self.lines, self.sets, self.guard_plain, self.told = [], {}, guard_plain, told
        names, networks = targets(opened)
        self.opened = [*(f'(DOMAIN-SUFFIX,{name})' for name in names),
                       *(f'(IP-CIDR{6 if ":" in item else ""},{item},no-resolve)' for item in networks)]

    def _conditions(self, name, names=(), networks=(), apps=()):
        for kind, behavior, payload in (
                ('domains', 'domain', ['+.' + item for item in names]),
                ('networks', 'ipcidr', list(networks)),
                ('apps', 'classical', list(map(_program, apps)))):
            if payload:
                self.sets[f'{name}-{kind}'] = dict(type='inline', behavior=behavior, payload=payload)
                yield f'RULE-SET,{name}-{kind}', ',no-resolve' if kind == 'networks' else ''

    def refuse(self, patterns, needed):
        """Nobody answers these names, unless they belong to a site that the person needs."""
        self.sets['refused'] = dict(type='inline', behavior='domain', payload=list(patterns))
        keep = ''.join(f'(NOT,(({rule}))),' for rule, _ in self._conditions('needed', names=needed))
        self.lines.append(f'AND,({keep}(RULE-SET,refused)),REJECT' if keep else 'RULE-SET,refused,REJECT')

    def kids(self, devices, patterns):
        """These names are closed for these devices. Without a list nobody knows what to close, so everything is."""
        if patterns:
            self.sets['kids'] = dict(type='inline', behavior='domain', payload=list(patterns))
        self.lines += [f'AND,((SRC-IP-CIDR,{item}),(RULE-SET,kids)),REJECT' if patterns else f'SRC-IP-CIDR,{item},REJECT'
                       for item in devices]

    def direct(self, name, udp=True, whose='', **match):
        """With `udp` off nobody's datagrams go there, or only not those of `whose`, a further condition."""
        for rule, tail in self._conditions(name, **match):
            if not udp:
                self.lines.append(f'AND,((NETWORK,UDP),({rule}{tail}){whose}),REJECT')
            self.lines.append(f'{rule},DIRECT{tail}')

    def tunnel(self, name=None, **match):
        for rule, tail in self._conditions(name, **match) if name else (('MATCH', ''),):
            self.through(rule, tail)

    def sites(self, route, options):
        for name, target in site_targets(options, country_groups(route, options), pin_groups(route, options)):
            rule = f'DOMAIN-SUFFIX,{name}'
            if not target:
                self.lines.append(rule + ',REJECT')
                continue
            group, link = target
            guard = not options.allow_plain_http and _readable((link.node,), options.strangers)
            self.through(rule, target=group, guard=guard)

    def first(self, names, target):
        """Exact names that have answered better this way: their pages only, TLS on its own port, as they were compared.

        QUIC is refused, so a browser takes the way that was compared. Datagrams never go directly for one more reason: the
        core sends all of one local socket the way of the first.
        """
        if not names:
            return
        self.sets['first-sites'] = dict(type='inline', behavior='domain', payload=list(names))
        page = '(DST-PORT,443),(RULE-SET,first-sites)'
        self.lines += [f'AND,((NETWORK,UDP),{page}),REJECT', f'AND,((NETWORK,TCP),{page}),{target}']
        if target != 'DIRECT':
            self.lines.append(f'AND,((NETWORK,TCP),{page}),REJECT')

    def through(self, rule, tail='', paths=(), *, target=OPEN, guard=False):
        if self.guard_plain or guard:
            this, ports = '' if rule == 'MATCH' else f',({rule}{tail})', '/'.join(map(str, PLAIN_PORTS))
            pages = '/'.join(map(str, PAGE_PORTS))
            self.lines += [f'AND,((NETWORK,TCP),(DST-PORT,{pages}),{site}{this}),{target}' for site in self.opened]
            if self.told:                       # A port of ours that is gone refuses as well.
                self.lines.append(f'AND,((NETWORK,TCP),(DST-PORT,{ports}){this}),{STOPPED}')
            self.lines.append(f'AND,((DST-PORT,{ports}){this}),REJECT' if this else f'DST-PORT,{ports},REJECT')
        # After every refusal and exception, including the plain HTTP guard.
        for group, _, names in paths:
            for site in names:
                self.lines += [f'DOMAIN,{site},{group}', f'DOMAIN,{site},REJECT']
        self.lines += [f'{rule},{target}{tail}', f'{rule},REJECT{tail}']

    def spare(self, source):
        """The same for who may go directly while no server works."""
        if self.guard_plain:
            self.lines.append(f"AND,((DST-PORT,{'/'.join(map(str, PLAIN_PORTS))}),(SRC-IP-CIDR,{source})),{SPARE_PLAIN}")
        self.lines += [f'SRC-IP-CIDR,{source},{SPARE}', f'SRC-IP-CIDR,{source},REJECT']


#: What enters by our own port, not by the card.
PORT_TYPES = 'IN-TYPE,HTTP/HTTPS/SOCKS'


def _only_apps(options):
    """True when the profile routes only listed programs through the VPN and everything else directly."""
    return options.mode == 'blocked' and bool(options.apps) and not any(targets(options.domains)) and (
        options.desync_port is None)


def _rules(route, options):
    rules = _Rules(_guarded(route, options), options.plain_port is not None, options.plain_sites)
    add = rules.lines.append
    only_apps, mine = _only_apps(options), ''
    if only_apps:
        # Register tunnel-apps before the scoped guards below reference it.
        tuple(rules._conditions('tunnel', apps=options.apps))
        # Who asks our port means the VPN, first of all our own questions: whether the server answers and what sites see.
        mine = f',(OR,((RULE-SET,tunnel-apps),({PORT_TYPES})))'
    rules.direct('helpers', networks=targets(options.bypass_addresses)[1], apps=options.local_apps)
    if options.paused:
        # The servers stay in the document and are asked as before, so the way back needs no search and no password.
        add('MATCH,DIRECT')
        return rules
    if options.gateway:
        allowed_src = (*LOOPBACK_NETWORKS, *TUN_NETWORKS, *gateway_allowed_sources(options))
        not_allowed = ','.join(f'(NOT,((SRC-IP-CIDR,{item})))' for item in allowed_src)
        add(f'AND,({not_allowed}),REJECT')
    # True for the traffic of another device.
    outside = ''.join(f',(NOT,((SRC-IP-CIDR,{item})))'
                      for item in (*LOOPBACK_NETWORKS, *(TUN_NETWORKS if options.tun else ())))
    if options.lan or options.gateway:
        # Another device must not reach services that trust this computer, by address or as localhost. Any other
        # name could lead there too: the core resolves it again for a direct connection, so no rule can rely on
        # an answer it has seen. A local name is refused, because each device of the network can answer for it.
        for network in (*LOOPBACK_NETWORKS, '0.0.0.0/32', '::/128'):
            add(f'AND,((IP-CIDR,{network},no-resolve){outside}),REJECT')
        if options.direct_private:
            for rule, tail in rules._conditions('private', names=LOCAL_NAMES):
                add(f'AND,(({rule}{tail}){outside}),REJECT')
    # The core sends every datagram of one local socket the way of the first. A direct way for a near address would
    # take the later ones past the VPN, to anybody, and a web page can arrange that order (WebRTC). The devices of
    # this very network are not affected: the system itself reaches them past a TUN.
    near = options.mode == 'blocked' and not only_apps
    rules.direct('loopback', udp=near, whose=mine, names=('localhost',), networks=LOOPBACK_NETWORKS)
    if options.tun:
        # In apps-only mode only listed programs are blocked from raw port 53; unlisted ones go directly.
        add(f'AND,((DST-PORT,53){mine}),REJECT' if only_apps else 'DST-PORT,53,REJECT')
    if options.direct_private:
        rules.direct('private', udp=near, whose=mine, names=LOCAL_NAMES, networks=PRIVATE_NETWORKS)
    if not options.ipv6:
        add(f'AND,((IP-CIDR6,::/0,no-resolve){mine}),REJECT' if only_apps
            else 'IP-CIDR6,::/0,REJECT,no-resolve')
    if not options.udp:
        add(f'AND,((NETWORK,UDP){mine}),REJECT' if only_apps else 'NETWORK,UDP,REJECT')
    elif options.block_quic:
        add(f'AND,((NETWORK,UDP),(DST-PORT,443){mine}),REJECT' if only_apps
            else 'AND,((NETWORK,UDP),(DST-PORT,443)),REJECT')
    if options.gateway:                         # Both lists first: they are for the devices that go directly too.
        rules.kids(_private_cidrs(options.kid_devices), options.kid_domains)
    if options.refused_domains:
        rules.refuse(options.refused_domains, targets(options.needed_domains)[0])
    if options.gateway and options.direct_devices:
        for item in _private_cidrs(options.direct_devices):
            add(f'SRC-IP-CIDR,{item},DIRECT')
    if options.lan and options.mode != 'all':
        # Other names go to the node, whatever the lists say, and are resolved behind it.
        rules.through(f'AND,((NOT,((IP-CIDR,0.0.0.0/0,no-resolve))),(NOT,((IP-CIDR6,::/0,no-resolve))){outside})')
    tunnel_names, tunnel_networks = targets(options.domains)
    direct_names, direct_networks = targets(options.direct_domains)
    direct_names += country_names(options.direct_countries)
    if options.mode == 'blocked':
        rules.direct('direct', udp=not only_apps, whose=mine, names=direct_names, networks=direct_networks, apps=options.direct_apps)
        rules.sites(route, options)
        rules.tunnel('tunnel', names=tunnel_names, networks=tunnel_networks, apps=options.apps)
        if only_apps:
            rules.through(PORT_TYPES)
        elif options.desync_port is None:
            rules.first(options.first_vpn, OPEN)
        if options.desync_port is not None:
            # The local bypass handles TCP only, and a blocked site usually has blocked QUIC as well.
            rules.lines += ['AND,((NETWORK,UDP),(DST-PORT,443)),REJECT', f'NETWORK,TCP,{DESYNC}']
        add('MATCH,DIRECT')
        return rules
    if options.mode == 'except':
        rules.sites(route, options)
        rules.tunnel('tunnel', names=tunnel_names, networks=tunnel_networks, apps=options.apps)
        rules.direct('direct', names=direct_names, networks=direct_networks, apps=options.direct_apps)
        if options.geoip:
            # Resolves unknown names, but through the VPN resolver.
            rules.lines += [f'GEOIP,{code.upper()},DIRECT' for code in options.direct_countries]
    else:
        rules.direct('direct', apps=options.direct_apps)
        rules.sites(route, options)
    rules.first(options.first_direct, 'DIRECT')     # After every list of the person: those have the last word.
    if past_a_closed_gateway(options):
        # The container itself looks for the next server, and with the adapter in place its questions come from there.
        for item in (TUN_NETWORKS[0], *spared(options)):
            rules.spare(item)
    rules.through('MATCH', paths=_site_groups(route, options))
    return rules


def _dns(options):
    # The core does not tell who asks for a name. While its questions go directly only those may ask who go directly
    # themselves, and that is up to the wall of the gateway, see `Session.gate`.
    through = '#' + (SPARE if past_a_closed_gateway(options) else OPEN) if (
        options.dns_upstream_via_proxy and not options.paused) else ''
    encrypted = [resolver(value) for value in options.dns]
    chosen = [resolver(value, plain=True) for value in options.direct_dns]
    if options.gateway:
        upstream = [resolver(value, plain=True) for value in options.gateway_dns] if options.gateway_dns else encrypted
        nodes = [item.url for item in chosen or upstream]
        literal = _numeric((*chosen, *upstream))
        near = [resolver(value, plain=True).url for value in options.near_dns]
        if chosen:
            direct = nodes
        elif options.gateway_dns:
            direct = [item.url for item in upstream]
        else:
            direct = (nodes + near) or ['system']
        dns = {
            'enable': True, 'ipv6': options.ipv6, 'prefer-h3': False, 'use-hosts': True, 'use-system-hosts': False,
            'listen': '0.0.0.0:53', 'enhanced-mode': 'redir-host',
            'nameserver': [item.via(through) for item in upstream], 'default-nameserver': literal,
            'proxy-server-nameserver': nodes, 'direct-nameserver': direct,
        }
        policy = {}
        if options.direct_private and near:
            local = ['+.' + name for name in LOCAL_NAMES]
            policy[','.join(['*', *local])] = near
        if options.mode == 'except' and options.direct_domains:
            direct_names = targets(options.direct_domains)[0]
            if direct_names:
                policy.update({'+.' + name: direct for name in direct_names})
        if policy:
            dns['nameserver-policy'] = policy
            dns['direct-nameserver-follow-policy'] = True
        return dns
    # A name of a node is asked before the VPN exists. The provider's resolver may lie about it.
    nodes = [item.url for item in chosen or encrypted]
    literal = _numeric((*chosen, *encrypted))
    near, direct = [resolver(value, plain=True).url for value in options.near_dns] if options.tun else [], ['system']
    if chosen:
        direct = nodes
    elif options.tun:
        # The system resolver may lead back into the TUN, so ask for direct names ourselves. Some countries close
        # every encrypted resolver. There the one of the network answers, as it does without any VPN.
        direct = nodes + near
    dns = {
        'enable': True, 'ipv6': options.ipv6, 'prefer-h3': False, 'use-hosts': True, 'use-system-hosts': False,
        'enhanced-mode': 'fake-ip', 'fake-ip-range': '198.18.0.1/16',
        # Windows probes this name to decide whether there is a network at all.
        'fake-ip-filter': ['dns.msftncsi.com', 'www.msftncsi.com', 'www.msftconnecttest.com'],
        'nameserver': [item.via(through) for item in encrypted], 'default-nameserver': literal,
        'proxy-server-nameserver': nodes, 'direct-nameserver': direct,
    }
    if options.ipv6:
        dns['fake-ip-range6'] = 'fdfe:dcba:9877::1/64'
    policy = {}
    if options.direct_private:
        local = ['+.' + name for name in LOCAL_NAMES]
        dns['fake-ip-filter'] += ['*', *local]
        policy[','.join(['*', *local])] = near or ['system']
    if _only_apps(options):
        # Keep OS connectivity probes resolving directly even when no VPN server answers.
        policy['dns.msftncsi.com,www.msftncsi.com,www.msftconnecttest.com'] = direct
    if policy:
        dns['nameserver-policy'] = policy
        dns['direct-nameserver-follow-policy'] = True
    return dns


def _tun(options):
    if not options.tun:
        return {'enable': False}
    tun = {
        'enable': True, 'stack': 'gvisor', 'auto-route': True, 'auto-detect-interface': True,
        'auto-redirect': False, 'strict-route': True, 'dns-hijack': ['any:53', 'tcp://any:53'],
        # IPv6 is always captured. Without it the system would use the real connection.
        'inet6-address': ['fdfe:dcba:9876::1/126'], 'disable-icmp-forwarding': True,
    }
    if options.bypass_addresses:
        tun['route-exclude-address'] = list(targets(options.bypass_addresses)[1])
    if options.platform in ('linux', 'windows'):
        tun['device'] = DEVICE
    if options.platform == 'macos':
        tun['route-address'] = list(MACOS_IPV6)     # The list for IPv4 stays that of the core.
    if options.platform in ('macos', 'windows'):
        tun['dns-mode'] = {'macos': 'native', 'windows': 'hijack'}[options.platform]
    return tun


def lan_password(text):
    """The password that other devices of the network need, or a refusal. One rule for the page, the terminal, the ordinary core
    and the administrator's process. The devices type it by hand, and who hears the network may try many of them."""
    if text is None or text == '':
        raise UnblockError('lan_needs_password')
    if type(text) is not str or not 12 <= len(text) <= 255 or not text.isascii() or not text.isprintable() or ' ' in text:
        raise UnblockError('weak_secret')
    return text


def _listeners(route, options, mixed_port, control_port, secret, password):
    mixed_port, control_port = port(mixed_port), None if control_port is None else port(control_port)
    used = [value for value in (mixed_port, control_port, options.desync_port, options.plain_port) if value is not None]
    if len(set(used)) != len(used):
        raise UnblockError('invalid_port')
    if any(is_local(link.node.server) and link.node.port in used for link in route.links):
        raise UnblockError('node_loops_back')
    if options.lan:
        lan_password(password)
    for value in (secret, password):
        if value is not None and (type(value) is not str or not value.isprintable()):
            raise UnblockError('invalid_secret')
    result = {'mixed-port': mixed_port, 'allow-lan': options.lan, 'bind-address': '*' if options.lan else LOOPBACK}
    if options.lan:
        result['lan-allowed-ips'] = [*LOOPBACK_NETWORKS, *PRIVATE_UNICAST]
    if password == '':
        raise UnblockError('invalid_secret')
    if password is not None:
        result['authentication'] = ['workbench:' + password]
        if options.lan:
            # Browsers cannot send a password to a system proxy; other devices still have to.
            result['skip-auth-prefixes'] = list(LOOPBACK_NETWORKS)
    if control_port is not None and secret is None:
        raise UnblockError('control_secret_required')
    if control_port is not None and secret:     # an empty secret means a draft without a controller
        result.update({'external-controller': f'{LOOPBACK}:{control_port}', 'secret': secret,
                       'external-controller-cors': {'allow-origins': [f'http://{LOOPBACK}'],
                                                    'allow-private-network': False}})
    return result


#: The largest document for a core. Both sides build it here, so both refuse the same one.
MAX_DOCUMENT = 24 << 20


def _fits(nodes, options):
    """Refuse a small wish for a huge document before it is built. Each guest writes its servers down once more, so a server
    counts as often as it is named. What is built is measured itself, see `encode`."""
    sizes = {node.key: len(json.dumps(node.options, ensure_ascii=False).encode()) for node in nodes}
    guest_bytes = sum(64 + sum(128 + sizes.get(key.lstrip('!'), 0) for key in row.split('>')[1:]) for row in options.guests)
    if sum(sizes.values()) + guest_bytes > MAX_DOCUMENT:
        raise UnblockError('profile_too_large')


def build(nodes, options, *, mixed_port, control_port=None, secret=None, password=None) -> dict:
    """The whole configuration as plain data. It contains account data: never log or show it."""
    nodes = list(nodes)
    _fits(nodes, options)
    route = plan(nodes, options)
    # Without a node the names of other devices could only go out directly, see `_rules`.
    if not route.links and (options.desync_port is None or options.mode != 'blocked' or options.lan):
        raise UnblockError('no_nodes')
    if options.fragment and options.desync_port is None:
        raise UnblockError('fragment_needs_desync')
    # A pasted list can consist of comments only. Everything would go out directly without a word.
    if options.mode == 'blocked' and options.desync_port is None and not (
            any(targets(options.domains)) or options.apps):
        raise UnblockError('domains_required')
    if options.tun and not (options.local_apps or options.bypass_addresses) and (
            any(is_local(link.node.server) and link.node.key != CLOSED.key for link in route.links)):
        # The helper's own connection would enter the TUN and return to the helper forever. The bypass behind
        # `desync_port` binds its connections to the network card itself, see `elevated.outside`.
        raise UnblockError('local_helper_needs_bypass')
    config = _listeners(route, options, mixed_port, control_port, secret, password)
    rules, (more, first) = _rules(route, options), guests(nodes, options, taken={link.name for link in route.links})
    if more and password is not None:
        config['authentication'] += [f'{login}:{login}' for login in (row.partition('>')[0] for row in options.guests)]
    if options.first_login:
        direct, vpn = (f'{options.first_login}-{way}' for way in ('direct', 'vpn'))
        first += [f'IN-USER,{direct},DIRECT', f'IN-USER,{vpn},{OPEN}', f'IN-USER,{vpn},REJECT']
        if password is not None:
            config['authentication'] += [f'{login}:{login}' for login in (direct, vpn)]
    if options.proving:
        if not re.fullmatch('[a-z0-9-]{8,64}', options.proving):
            raise UnblockError('invalid_option', 'proving')
        first = [f'IN-USER,{options.proving},{OPEN}', 'MATCH,REJECT']
        if password is not None:
            config['authentication'].append(f'{options.proving}:{options.proving}')
    if options.sign_in_login and password is not None:      # Without accounts nobody could be told apart by a login.
        first.insert(0, f'IN-USER,{options.sign_in_login},DIRECT')
        config['authentication'].append(f'{options.sign_in_login}:{options.sign_in_login}')
    config.update({
        'mode': 'rule', 'log-level': 'silent', 'tcp-concurrent': True,
        # On even when the person turned IPv6 off: a node may only have an IPv6 address, and the
        # TUN has to capture the protocol to be able to refuse it.
        'ipv6': True,
        'find-process-mode': 'strict' if options.apps or options.direct_apps or options.local_apps else 'off',
        'geo-auto-update': False, 'profile': {'store-selected': False, 'store-fake-ip': False},
        'hosts': {'+.localhost': LOOPBACK, **({INSIDE_NAME: INSIDE} if options.gateway else {}), **_hosts(nodes, options)},
        # Finds the site name when a program connects to an address it resolved itself.
        # Two sites can share an address, and then the last question about it has named the wrong one. For a child's device
        # the name in the connection itself counts.
        'sniffer': {'enable': options.mode != 'all' or bool(options.refused_domains or options.kid_devices
                                                                  or options.site_paths or country_sites(options)
                                                                  or pinned_sites(options) or options.first_login
                                                                  or options.first_direct or options.first_vpn),
                    'parse-pure-ip': True, 'force-dns-mapping': bool(options.kid_devices), 'override-destination': False,
                    'sniff': {'TLS': {'ports': [443, 8443]}, 'HTTP': {'ports': [80, 8080]},
                              'QUIC': {'ports': [443]}}},
        'dns': _dns(options), 'tun': _tun(options),
        'proxies': [*_outbounds(route, options), *more], 'proxy-groups': _groups(route, options),
        'rule-providers': rules.sets, 'rules': [*first, *rules.lines],
    })
    if options.nearby:
        from ..connection import nearby
        nearby.configure(config, options)
    if options.dns_guard:
        from . import dns_guard
        dns_guard.configure(config, options)
    return config


def sealed(config, *, allow_direct=False, hold=False):
    """Leave no direct way out of the group that carries protected traffic, and allow refusing it."""
    groups = {group['name']: group for group in config.get('proxy-groups') or ()}
    if config.get('mode', 'rule') != 'rule' or OPEN not in groups:    # The group of 'global' starts at DIRECT.
        raise UnblockError('invalid_core_config')
    waiting, seen = [OPEN], set()
    while waiting:
        name = waiting.pop()
        if name in seen or name not in groups:
            continue
        seen.add(name)
        members = [item for item in groups[name].get('proxies') or ()
                   if item not in DIRECT or (allow_direct and name == OPEN and item == 'DIRECT')]
        groups[name]['proxies'] = members
        waiting += members
    if not groups[OPEN]['proxies']:
        raise UnblockError('invalid_core_config')
    if 'REJECT' not in groups[OPEN]['proxies']:
        groups[OPEN]['proxies'].append('REJECT')
    if hold:
        groups[OPEN]['proxies'].remove('REJECT')
        groups[OPEN]['proxies'].insert(0, 'REJECT')
    if allow_direct and 'DIRECT' not in groups[OPEN]['proxies']:
        groups[OPEN]['proxies'].append('DIRECT')
    # The supervisor opens an independent site selector only after a successful probe.
    for name, group in groups.items():
        if name.startswith(('From-', 'Pin-')) and 'REJECT' not in group['proxies']:
            group['proxies'].insert(0, 'REJECT')
    return config


def captured(config, *, ipv6=True):
    """A TUN that leaves the question about the network outside. `ipv6` is False when the system has none."""
    tun = config.get('tun') or {}
    if tun.get('enable'):
        tun = dict(tun, **{'route-exclude-address': [*tun.get('route-exclude-address', ()), *ROUTE_PROBES]})
        if not ipv6:
            tun['inet6-address'] = []           # The core cannot give the adapter such an address, and has a default.
        config['tun'] = tun
    return config


_UNSAFE = re.compile('[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]')


def encode(config) -> bytes:
    """JSON that the core reads as YAML. Characters YAML forbids are escaped, emoji stay as text."""
    try:
        text = json.dumps(config, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        raw = (_UNSAFE.sub(lambda found: f'\\u{ord(found[0]):04x}', text) + '\n').encode()
    except (TypeError, ValueError):
        raise UnblockError('invalid_field') from None
    if len(raw) > MAX_DOCUMENT:
        raise UnblockError('profile_too_large')
    return raw
