"""The kill switch of the whole-computer mode on Linux: rules of the routing and a filter behind them.

The rules lead the traffic into the adapter. They cannot hold a program that binds its socket to a card or to its
address: where they refuse, the kernel takes the target for a neighbour of that card and sends all the same.
systemd-resolved asks in this way the servers of every card that NetworkManager has given the domain `~.`. So a
filter of nf_tables looks at every packet that leaves. It belongs to this process, and since Linux 5.12 the
kernel removes it together with the process, however that ends.

A computer without a screen is reached over the internet itself, usually by SSH. Its answers go to a public address,
so a closed wall would lock the administrator out. `answers` are the TCP ports of such services: what leaves from them
may pass as long as it answers somebody. A connection that begins here carries no ACK, and stays inside.

Standard library only, see `elevated_host`.
"""
from __future__ import annotations

from contextlib import closing, suppress
import errno
import ipaddress
import os
from pathlib import Path
import socket
import struct

from proxy_workbench.network.dns import guard
from . import elevated_host as host
from ..nodes import profile
from ..nodes.model import UnblockError


ACCEPT, DROP = 1, 0
NOTE = 'note'                       # No verdict: the sender is written down, and the next rule decides.
_TABLE = 'proxy-workbench-device'
_GATEWAY_TABLE = 'proxy-workbench-gateway'
_REFUSED = 'refused'                # The set with the senders that got nothing, for `NOTED` seconds each.
NOTED, _MOST = 600, 512
_UDP, _TCP, _ICMP, _ICMP6 = 17, 6, 1, 58
_ICMP_REDIRECT, _ICMP6_REDIRECT = 5, 137
_ACK = 0x10                         # Of the flags of TCP. Only the very first packet of a connection has it not.


# -- the filter --------------------------------------------------------------

def filters(outside, lan, everything=True, answers=(), dns_guard=False):
    """What may leave, as (conditions, verdict). The first match counts, and the rest may pass."""
    rows = [([('card', 'lo')], ACCEPT), ([('card', profile.DEVICE)], ACCEPT), ([('mark', host.MARK)], ACCEPT)]
    rows += [([('protocol', kind), ('port', port)], DROP)
             for port in (guard.PORTS if dns_guard else (53,)) for kind in (_UDP, _TCP)]
    if dns_guard:
        rows += [([('protocol', kind), ('port', 443), ('to', ip)], DROP)
                 for ip in guard.BROWSER_IPS for kind in (_UDP, _TCP)]
    if everything:
        rows += [([('protocol', _UDP), ('port', port)], ACCEPT) for port in (67, 547)]          # DHCP
        rows += [([('protocol', _ICMP6), ('kind', kind)], ACCEPT) for kind in (133, 135, 136)]  # Neighbours of IPv6.
        rows += [([('protocol', _TCP), ('from port', port), ('answer', _ACK)], ACCEPT) for port in answers]
        rows += [([('to', network)], ACCEPT) for network in (*outside, *(profile.PRIVATE_NETWORKS if lan else ()))]
        rows.append(([], DROP))
    return rows


def _pack(kind, value):
    """One attribute of netlink: a number in network order, text, bytes or a list of attributes."""
    if isinstance(value, list):
        kind, value = kind | 0x8000, b''.join(value)
    elif isinstance(value, int):
        value = struct.pack('!I', value)
    elif isinstance(value, str):
        value = value.encode() + b'\0'
    return struct.pack('=HH', 4 + len(value), kind) + value + bytes(-len(value) % 4)


def _expression(name, *attributes):
    return _pack(1, [_pack(1, name), _pack(2, list(attributes))])


def _meta(key):
    return _expression('meta', _pack(1, 1), _pack(2, key))


def _payload(base, offset, size):
    return _expression('payload', _pack(1, 1), _pack(2, base), _pack(3, offset), _pack(4, size))


def _equals(value):
    return _expression('cmp', _pack(1, 1), _pack(2, 0), _pack(3, [_pack(1, value)]))


def _masked(mask):
    """Keep only these bits of the first register."""
    size = len(mask)
    return _expression('bitwise', _pack(1, 1), _pack(2, 1), _pack(3, size), _pack(4, [_pack(1, mask)]),
                       _pack(5, [_pack(1, bytes(size))]))


def _condition(name, value):
    """Load a part of the packet into the first register and compare it. The numbers are those of nf_tables.h."""
    if name == 'family':
        return [_meta(15), _equals(bytes([2 if value == 4 else 10]))]
    if name == 'card':
        return [_meta(7), _equals(value.encode().ljust(16, b'\0'))]
    if name == 'in card':
        return [_meta(6), _equals(value.encode().ljust(16, b'\0'))]
    if name == 'mark':
        return [_meta(3), _equals(struct.pack('=I', value))]
    if name == 'protocol':
        return [_meta(16), _equals(bytes([value]))]
    if name == 'port':
        return [_payload(2, 2, 2), _equals(struct.pack('!H', value))]
    if name == 'from port':
        return [_payload(2, 0, 2), _equals(struct.pack('!H', value))]
    if name == 'kind':
        return [_payload(2, 0, 1), _equals(bytes([value]))]
    if name == 'answer':
        return [_payload(2, 13, 1), _masked(bytes([value])), _equals(bytes([value]))]
    if name == 'from':
        network = ipaddress.ip_network(value)
        four, size = network.version == 4, network.max_prefixlen // 8
        return [_meta(15), _equals(bytes([2 if four else 10])), _payload(1, 12 if four else 8, size),
                _masked(network.netmask.packed), _equals(network.network_address.packed)]
    network = ipaddress.ip_network(value)
    four, size = network.version == 4, network.max_prefixlen // 8
    return [_meta(15), _equals(bytes([2 if four else 10])), _payload(1, 16 if four else 24, size),
            _masked(network.netmask.packed), _equals(network.network_address.packed)]


def _rule_in(table, chain, conditions, verdict):
    found = [part for condition in conditions for part in _condition(*condition)]
    if verdict == NOTE:                 # The address of the sender goes into the set, or its time there begins anew.
        found += [_payload(1, 12, 4), _expression('dynset', _pack(1, _REFUSED), _pack(3, 1), _pack(4, 1))]
    else:
        found.append(_expression('immediate', _pack(1, 0), _pack(2, [_pack(2, [_pack(1, verdict)])])))
    return [_pack(1, table), _pack(2, chain), _pack(4, found)]


def _rule(conditions, verdict):
    return _rule_in(_TABLE, 'out', conditions, verdict)


def gateway_filters(allowed_sources, pages=(), notes=False):
    """Rules for the home-gateway container: (forward_rows, input_rows, output_rows).

    `pages`: who may open the page of the gateway about his own device, also while he gets nothing else. Then nobody else
    reaches it. With `notes` the senders in this home that are refused are written down, see `GatewayFilter.refused`.
    """
    v4_sources = tuple(net for net in allowed_sources if ':' not in net)
    home = [[('family', 4), ('from', net)] for net in profile.PRIVATE_UNICAST if ':' not in net] if notes else []
    # Refuse IPv6 forwarding explicitly: the gateway handles IPv4 only.
    forward = [([('family', 6)], DROP), ([('in card', profile.DEVICE)], ACCEPT)]
    forward += [([('card', profile.DEVICE), ('from', net)], ACCEPT) for net in v4_sources]
    forward += [(sender, NOTE) for sender in home]
    incoming = [([('in card', 'lo')], ACCEPT), ([('in card', profile.DEVICE)], ACCEPT)]
    for proto in (_UDP, _TCP):
        incoming += [([('protocol', proto), ('port', 53), ('from', net)], ACCEPT) for net in v4_sources]
        incoming += [([('protocol', proto), ('port', 53), *sender], NOTE) for sender in home]
        incoming.append(([('protocol', proto), ('port', 53)], DROP))
    if pages:
        incoming += [([('protocol', _TCP), ('port', 80), ('from', net)], ACCEPT) for net in pages if ':' not in net]
        incoming.append(([('protocol', _TCP), ('port', 80)], DROP))
    output = [([('protocol', _ICMP), ('kind', _ICMP_REDIRECT)], DROP),
              ([('protocol', _ICMP6), ('kind', _ICMP6_REDIRECT)], DROP)]
    return forward, incoming, output


class Filter:
    """One table of nf_tables that this process owns. Every change is one step for the kernel."""

    def __init__(self):
        self._socket = None
        self._flags = None

    def _send(self, sock, *messages):
        """Raises OSError with the first refusal. Then nothing of the messages has happened."""
        raw, last = b'', len(messages) + 1
        batch = [(0x10, 0, []), *((10 << 8 | kind, flags, body) for kind, flags, body in messages), (0x11, 0, [])]
        for number, (kind, flags, body) in enumerate(batch):
            # The family is `inet`, both protocols of the internet. The two ends of a batch name the subsystem.
            edge = number in (0, last)
            text = struct.pack('!BBH', 0 if edge else 1, 0, 10 if edge else 0) + b''.join(body)
            flags |= 1 | (4 if number == last - 1 else 0)
            raw += struct.pack('=IHHII', 16 + len(text), kind, flags, number, 0) + text
        sock.sendto(raw, (0, 0))
        while True:
            answer = sock.recv(65536)
            while len(answer) >= 36:
                size, kind = struct.unpack_from('=IH', answer)
                code, number = struct.unpack_from('=i', answer, 16)[0], struct.unpack_from('=I', answer, 28)[0]
                if kind == 2 and code:
                    raise OSError(-code, os.strerror(-code))
                if kind == 2 and number == last - 1:
                    return
                answer = answer[max(size + 3 & ~3, 16):]

    @staticmethod
    def _open():
        sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW | socket.SOCK_CLOEXEC, 12)      # NETLINK_NETFILTER
        sock.settimeout(5)
        return sock

    def load(self, rows, *, retain=False):
        """Replace the whole table. There is no moment without one."""
        self._socket = self._socket or self._open()
        for flags in (self._flags,) if retain and self._flags is not None else (2, 0):
            table = (0, 0x400, [_pack(1, _TABLE), _pack(2, flags)])
            hook = [_pack(1, 3), _pack(2, struct.pack('!i', -300))]     # What leaves, before every other filter.
            chain = (3, 0x400, [_pack(1, _TABLE), _pack(3, 'out'), _pack(4, hook), _pack(5, ACCEPT),
                                _pack(7, 'filter')])
            try:
                self._send(self._socket, table, (2, 0, [_pack(1, _TABLE)]), table, chain,
                           *((6, 0xC00, _rule(*row)) for row in rows))
                self._flags = flags
                return
            except OSError as exc:
                # Closing an owner socket would also remove the table we still need.
                if retain and self._flags is not None:
                    self._drain()
                    raise
                # On Linux < 5.12 a rejected batch leaves extra error datagrams on the socket.
                sock, self._socket = self._socket, None
                if sock is not None:
                    with suppress(OSError):
                        sock.close()
                if not flags or exc.errno not in (errno.EINVAL, errno.EOPNOTSUPP):
                    raise
                self._socket = self._open()

    def _drain(self):
        """What a refused batch has left behind would be taken for the answer to the next one."""
        with suppress(OSError):
            self._socket.settimeout(0)
            while self._socket.recv(65536):
                pass
        with suppress(OSError):
            self._socket.settimeout(5)

    def clear(self):
        """Also what a process on an old kernel has left behind."""
        self._flags = None
        sock, self._socket = self._socket, None
        with suppress(OSError), closing(sock or self._open()) as sock:
            self._send(sock, (2, 0, [_pack(1, _TABLE)]))


class GatewayFilter(Filter):
    """nf_tables guard for the home-gateway container: forward policy DROP, input port 53 allowlist, no redirects."""

    def __init__(self):
        super().__init__()
        self._form = None                       # What this kernel has taken: the flags of the table, and whether it notes.

    @property
    def notes(self):
        """Whether the kernel writes down who was refused."""
        return self._form is not None and self._form[1]

    def _table(self, flags, notes, allowed_sources, pages):
        rows = zip(('forward', 'input', 'output'), gateway_filters(allowed_sources, pages, notes))
        table = (0, 0x400, [_pack(1, _GATEWAY_TABLE), _pack(2, flags)])
        chains = [(3, 0x400, [_pack(1, _GATEWAY_TABLE), _pack(3, name), _pack(4, [
            _pack(1, hook), _pack(2, struct.pack('!i', 0))]), _pack(5, policy), _pack(7, 'filter')])
            for name, hook, policy in (('forward', 2, DROP), ('input', 1, ACCEPT), ('output', 3, ACCEPT))]
        # Addresses of IPv4, each with its own time to live, written by the rules themselves.
        noted = [(9, 0x400, [_pack(1, _GATEWAY_TABLE), _pack(2, _REFUSED), _pack(3, 0x30), _pack(4, 7), _pack(5, 4),
                             _pack(9, [_pack(1, _MOST)]), _pack(10, 1), _pack(11, struct.pack('!Q', NOTED * 1000))])]
        return (table, (2, 0, [_pack(1, _GATEWAY_TABLE)]), table, *(noted if notes else ()), *chains,
                *((6, 0xC00, _rule_in(_GATEWAY_TABLE, chain, *row)) for chain, part in rows for row in part))

    def load(self, allowed_sources, pages=(), notes=False):
        """Atomically replace the gateway nf_tables table.

        The table goes with its socket. So once one stands, a refused change keeps both, and the old table goes on.
        """
        if self._form is not None:
            try:
                return self._send(self._socket, *self._table(*self._form, allowed_sources, pages))
            except OSError:
                self._drain()
                raise
        # NFT_TABLE_F_OWNER, which an old kernel does not know. And one without sets of this kind still has to close.
        forms = [(flags, noted) for noted in ((True, False) if notes else (False,)) for flags in (2, 0)]
        for place, form in enumerate(forms):
            self._socket = self._socket or self._open()
            try:
                self._send(self._socket, *self._table(*form, allowed_sources, pages))
                self._form = form
                return
            except OSError as exc:
                # On Linux < 5.12 a rejected batch leaves extra error datagrams on the socket.
                sock, self._socket = self._socket, None
                if sock is not None:
                    with suppress(OSError):
                        sock.close()
                if place == len(forms) - 1 or not form[1] and form[0] and exc.errno not in (errno.EINVAL, errno.EOPNOTSUPP):
                    raise

    def refused(self):
        """{address: seconds since its last packet} of the senders in this home that got nothing in the last ten minutes."""
        if not self.notes:
            return {}
        found, ask = {}, struct.pack('!BBH', 1, 0, 0) + _pack(1, _GATEWAY_TABLE) + _pack(2, _REFUSED)
        with closing(self._open()) as sock:         # The answer is a list, and the other socket belongs to the table.
            sock.sendto(struct.pack('=IHHII', 16 + len(ask), 10 << 8 | 13, 0x301, 1, 0) + ask, (0, 0))
            while True:
                answer = sock.recv(1 << 17)
                while len(answer) >= 16:
                    size, kind = struct.unpack_from('=IH', answer)
                    if kind in (2, 3) or size < 16:     # An error, or the end of the list.
                        return found
                    for elements in _attributes(answer[20:size], 3):
                        for element in _attributes(elements, 1):
                            address = next((value for key in _attributes(element, 1) for value in _attributes(key, 1)), b'')
                            left = next(iter(_attributes(element, 5)), b'')
                            if len(address) == 4 and len(left) == 8:
                                found[socket.inet_ntoa(address)] = max(NOTED - struct.unpack('!Q', left)[0] / 1000, 0.0)
                    answer = answer[size + 3 & ~3:]

    def clear(self):
        sock, self._socket, self._form = self._socket, None, None
        with suppress(OSError), closing(sock or self._open()) as sock:
            self._send(sock, (2, 0, [_pack(1, _GATEWAY_TABLE)]))


def _attributes(raw, wanted):
    """The values of the attributes of this kind in a netlink message."""
    found = []
    while len(raw) >= 4:
        size, kind = struct.unpack_from('=HH', raw)
        if size < 4:
            break
        if kind & 0x3FFF == wanted:
            found.append(raw[4:size])
        raw = raw[size + 3 & ~3:]
    return found


# -- the rules ---------------------------------------------------------------

class Wall:
    """Policy rules in front of those of the core. They are always there, so a core that crashed leaves no gap.

    The core sends everything into its adapter that has no route of its own in the main table. The network itself
    can add such routes (DHCP option 121, router advertisements) and lead any address past the adapter. So these
    rules come first and leave the main table to the core, which marks its connections, and to private networks.
    The rest finds the table of the adapter or nothing.

    An answer to the core is looked up from the address of this computer, and with `rp_filter` the kernel drops
    it when that lookup fails, so for IPv4 the rules leave alone a lookup that names this address. Every new
    connection begins with one that does not, and the filter stops the others.
    """

    _TABLE, _CORE = 2022, range(9000, 9011)     # `iproute2-table-index` and `iproute2-rule-index`, by default.
    _OWN = range(8700, 9000)

    def __init__(self):
        self._tool = next((path for path in ('/usr/sbin/ip', '/sbin/ip', '/usr/bin/ip', '/bin/ip',
                                             '/run/current-system/sw/bin/ip') if os.access(path, os.X_OK)), None)
        self._now, self._filter = None, Filter()
        self.dns_guard = False
        self.answers, self.multicast = (), False        # TCP ports, see the head of this module; opt-in LAN multicast.
        self._before = {family: self._list(family) for family in (4, 6)}

    def _ip(self, family, *rest):
        return host._run([self._tool, f'-{family}', 'rule', *rest]) if self._tool else (-1, '')

    def _list(self, family):
        return [int(row.partition(':')[0]) for row in self._ip(family, 'show')[1].splitlines()
                if row.partition(':')[0].isdigit()]

    def rules(self, family, outside, lan, everything=True):
        """In the order of their numbers, but the last one comes first: a jump needs its target."""
        main, last = ('lookup', 'main'), str(self._OWN[-1])
        near = (*main, 'suppress_prefixlength', '0')            # A route of its own, not the default one.
        closed = (('lookup', str(self._TABLE)), ('unreachable',))       # Without the core that table is empty.

        def of(networks):
            return [('to', item) for item in networks if (':' in item) == (family == 6)]

        rows = [(*to, *main) for to in of(outside)]
        if everything:
            rows += [('ipproto', 'tcp', 'sport', str(port), *main) for port in self.answers]
        # The kernel looks for the gateway of the adapter in this way when the core adds its routes.
        rows += [('fwmark', str(host.MARK), *main), ('iif', profile.DEVICE, *near), ('oif', profile.DEVICE, *near)]
        if family == 4:
            rows += [('from', profile.TUN_NETWORKS[0], *way) for way in closed]
            after = str(self._OWN[0] + len(rows) + 2)
            rows += [('from', '0.0.0.0', 'goto', after), ('iif', 'lo', 'goto', last)]
        rows += [('ipproto', kind, 'dport', '53', *way) for kind in ('udp', 'tcp') for way in closed]
        if everything:
            if lan and self.multicast:
                from .nearby import MULTICAST_ROUTES
                rows += [(*to, *main) for to in of(MULTICAST_ROUTES)]
            rows += [(*to, *near) for to in of(profile.PRIVATE_NETWORKS)] if lan else []
            rows += closed
        if len(rows) >= len(self._OWN):
            raise UnblockError('kill_switch_unavailable', 'too many addresses')
        rows = [('add', 'pref', str(self._OWN[0] + place), *row) for place, row in enumerate(rows)]
        return [('add', 'pref', last, 'nop'), *rows]

    def build(self, outside, lan, core, everything=True):
        wanted = tuple(outside), lan, everything
        now = *wanted, *self.answers, self.multicast, self.dns_guard
        if now == self._now:
            return
        keep = self.dns_guard and self._filter._flags is not None
        try:
            rows = filters(*wanted, self.answers, self.dns_guard)
            if keep:
                self._filter.load(rows, retain=True)
            self._withdraw()
            if not keep:
                self._filter.load(rows)
            for family in (4, 6) if Path('/proc/net/if_inet6').exists() else (4,):
                for rule in self.rules(family, *wanted):
                    if self._ip(family, *rule)[0]:
                        raise UnblockError('kill_switch_unavailable', f'ipv{family} rule {rule[2]}')
        except OSError as exc:
            if not keep:
                self.drop()
            raise UnblockError('kill_switch_unavailable', f'nf_tables {errno.errorcode.get(exc.errno)}') from None
        except UnblockError:
            if not keep:
                self.drop()
            raise
        self._now = now

    def open(self, outside):
        """No kill switch, only the questions for names stay inside."""
        if self.dns_guard:
            return self.build(outside, True, None, everything=False)
        with suppress(UnblockError):            # An old system that cannot do that is no reason to refuse.
            self.build(outside, True, None, everything=False)

    def opened(self):
        """The adapter of the core exists. Its table and its name are known in advance."""

    def _withdraw(self):
        self._now = None
        for family in (4, 6):
            for number in self._list(family):
                if number in self._OWN:
                    self._ip(family, 'del', 'pref', str(number))

    def drop(self):
        """Open the way again. The core may be running and keeps its own rules."""
        self._withdraw()
        self._filter.clear()

    def clear(self, receipt=None):
        """The same after the last core, with what a killed one has left behind.

        Nobody else could have added rules with its numbers while the session lasted.
        """
        self.drop()
        for family in (4, 6):
            left = list(self._before[family])
            for number in self._list(family):
                if number in self._CORE and number not in left:
                    self._ip(family, 'del', 'pref', str(number))
                elif number in left:
                    left.remove(number)
