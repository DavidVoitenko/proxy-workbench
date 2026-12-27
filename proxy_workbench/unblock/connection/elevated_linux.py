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
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import struct
import tempfile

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

    def __init__(self, prefix=_TABLE):
        self._name = prefix + '-' + secrets.token_hex(12)
        self._socket = self._flags = self._handle = None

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

    def _lookup(self, sock):
        """Only old kernels need a handle. Never delete a replacement that reused the name."""
        ask = struct.pack('!BBH', 1, 0, 0) + _pack(1, self._name)
        sock.sendto(struct.pack('=IHHII', 16 + len(ask), 10 << 8 | 1, 1, 1, 0) + ask, (0, 0))
        answer = sock.recv(65536)
        if len(answer) >= 20:
            size, kind = struct.unpack_from('=IH', answer)
            body = answer[20:size]
            if (kind == 10 << 8 and size <= len(answer) and answer[16] == 1
                    and _attributes(body, 1) == [self._name.encode() + b'\0']):
                handles = _attributes(body, 4)
                if len(handles) == 1 and len(handles[0]) == 8:
                    return handles[0]
        raise OSError(errno.ENOENT, 'nf_tables handle')

    def _replace(self, flags):
        # NLM_F_EXCL makes a collision abort the entire batch, including any preceding delete.
        create = (0, 0x600, [_pack(1, self._name), _pack(2, flags)])
        if self._flags is None:
            return (create,)
        which = _pack(1, self._name) if self._flags else _pack(4, self._handle)
        return (2, 0, [which]), create

    def _installed(self, flags):
        if not flags:
            self._handle = self._lookup(self._socket)
        self._flags = flags

    def load(self, rows):
        """Replace the whole table. There is no moment without one."""
        hook = [_pack(1, 3), _pack(2, struct.pack('!i', -300))]   # Output, before other filters.
        chain = (3, 0x400, [_pack(1, self._name), _pack(3, 'out'), _pack(4, hook), _pack(5, ACCEPT),
                            _pack(7, 'filter')])
        for flags in (2, 0) if self._flags is None else (self._flags,):
            self._socket = self._socket or self._open()
            try:
                self._send(self._socket, *self._replace(flags), chain,
                           *((6, 0xC00, _rule_in(self._name, 'out', *row)) for row in rows))
                self._installed(flags)
                return
            except OSError as exc:
                if self._flags is not None:
                    self._drain()
                    raise
                # A rejected batch can leave more errors queued on an old kernel.
                self.clear()
                if not flags or exc.errno not in (errno.EINVAL, errno.EOPNOTSUPP):
                    raise

    def _drain(self):
        """What a refused batch has left behind would be taken for the answer to the next one."""
        with suppress(OSError):
            self._socket.settimeout(0)
            while self._socket.recv(65536):
                pass
        with suppress(OSError):
            self._socket.settimeout(5)

    def clear(self):
        """The kernel drops a socket-owned table. On older kernels use only its original handle."""
        sock, handle = self._socket, self._handle
        self._socket = self._flags = self._handle = None
        if sock is None and handle is None:
            return
        with suppress(OSError), closing(sock or self._open()) as sock:
            if handle is not None and self._lookup(sock) == handle:
                self._send(sock, (2, 0, [_pack(4, handle)]))


class GatewayFilter(Filter):
    """nf_tables guard for the home-gateway container: forward policy DROP, input port 53 allowlist, no redirects."""

    def __init__(self):
        super().__init__(_GATEWAY_TABLE)
        self._form = None                       # What this kernel has taken: the flags of the table, and whether it notes.

    @property
    def notes(self):
        """Whether the kernel writes down who was refused."""
        return self._form is not None and self._form[1]

    def _table(self, flags, notes, allowed_sources, pages):
        rows = zip(('forward', 'input', 'output'), gateway_filters(allowed_sources, pages, notes))
        chains = [(3, 0x400, [_pack(1, self._name), _pack(3, name), _pack(4, [
            _pack(1, hook), _pack(2, struct.pack('!i', 0))]), _pack(5, policy), _pack(7, 'filter')])
            for name, hook, policy in (('forward', 2, DROP), ('input', 1, ACCEPT), ('output', 3, ACCEPT))]
        # Addresses of IPv4, each with its own time to live, written by the rules themselves.
        noted = [(9, 0x400, [_pack(1, self._name), _pack(2, _REFUSED), _pack(3, 0x30), _pack(4, 7), _pack(5, 4),
                             _pack(9, [_pack(1, _MOST)]), _pack(10, 1), _pack(11, struct.pack('!Q', NOTED * 1000))])]
        return (*self._replace(flags), *(noted if notes else ()), *chains,
                *((6, 0xC00, _rule_in(self._name, chain, *row)) for chain, part in rows for row in part))

    def load(self, allowed_sources, pages=(), notes=False):
        """Atomically replace the gateway nf_tables table.

        The table goes with its socket. So once one stands, a refused change keeps both, and the old table goes on.
        """
        if self._form is not None:
            try:
                self._send(self._socket, *self._table(*self._form, allowed_sources, pages))
                self._installed(self._form[0])
                return
            except OSError:
                self._drain()
                raise
        # NFT_TABLE_F_OWNER, which an old kernel does not know. And one without sets of this kind still has to close.
        forms = [(flags, noted) for noted in ((True, False) if notes else (False,)) for flags in (2, 0)]
        for place, form in enumerate(forms):
            self._socket = self._socket or self._open()
            try:
                self._send(self._socket, *self._table(*form, allowed_sources, pages))
                self._installed(form[0])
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
        found, ask = {}, struct.pack('!BBH', 1, 0, 0) + _pack(1, self._name) + _pack(2, _REFUSED)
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
        self._form = None
        super().clear()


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

    def __init__(self, folder=None):
        self._tool = next((path for path in ('/usr/sbin/ip', '/sbin/ip', '/usr/bin/ip', '/bin/ip',
                                             '/run/current-system/sw/bin/ip') if os.access(path, os.X_OK)), None)
        self._now, self._filter = None, Filter()
        self.dns_guard = False
        self.answers, self.multicast = (), False
        self._owned = set()
        self._proto = str(192 + secrets.randbelow(60))     # FRA_PROTOCOL is an owner tag, not a packet selector.
        self._table, self._start, self._loading = self._TABLE, None, False
        self._journal = folder / 'linux-wall.json' if folder else None

    @staticmethod
    def _scope():
        with open('/proc/sys/kernel/random/boot_id', encoding='ascii') as stream:
            return [stream.read(64).strip(), os.stat('/proc/self/ns/net').st_ino]

    def _save(self, pending=None):
        # The watcher was forked before any rule existed. It must see either complete version.
        if self._journal is None:
            return
        old = self._filter._handle
        rows = list(self._owned)
        if pending:
            rows.append(pending)      # A kill can follow the kernel's add before ip acknowledges it.
        data = {'scope': self._scope(), 'rows': rows, 'start': self._start, 'table': self._table,
                'loading': self._loading,
                'proto': self._proto, 'nft': [self._filter._name, old.hex()] if old else None}
        fd, temp = tempfile.mkstemp(dir=self._journal.parent)
        try:
            with os.fdopen(fd, 'w', encoding='ascii') as stream:
                json.dump(data, stream)
            os.replace(temp, self._journal)
        finally:
            Path(temp).unlink(missing_ok=True)

    def recover(self):
        """Only from the locked administrator directory, in the same boot and network namespace."""
        if self._journal is None:
            return
        try:
            fd = os.open(self._journal, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077
                        or info.st_nlink != 1 or info.st_size > 131072):
                    return
                data = json.loads(stream.read(131073))
            if not isinstance(data, dict) or data['scope'] != self._scope():
                return
            start, table, rows, proto = data['start'], data['table'], data['rows'], data['proto']
            if (start is not None and (type(start) is not int or not 9000 <= start < 10000)
                    or type(table) is not int or not 2022 <= table < 4096
                    or type(data['loading']) is not bool or data['loading'] and start is None
                    or type(proto) is not str or not re.fullmatch('[0-9]{3}', proto) or not 192 <= int(proto) <= 251
                    or type(rows) is not list or len(rows) > 640):
                return
            core = self._core_rules(start, table) if start else set()
            for row in rows:
                if (type(row) is not list or not 5 <= len(row) <= 20 or type(row[0]) is not int or row[0] not in (4, 6)
                        or type(row[1]) is not int
                        or any(type(word) is not str or not re.fullmatch(r'[a-zA-Z0-9.:/_-]{1,64}', word) for word in row[2:])
                        or not (tuple(row) in core or self._wall_row(row, table, proto))):
                    return
            if data['nft'] is not None:
                name, handle = data['nft']
                if not re.fullmatch(_TABLE + '-[0-9a-f]{24}', name) or not re.fullmatch('[0-9a-f]{16}', handle):
                    return
                self._filter._name, self._filter._handle = name, bytes.fromhex(handle)
            self._owned = set(map(tuple, rows))
            self._table, self._start, self._proto = table, start, proto
            if data['loading']:
                self._owned.update(self._confirmed_core(core))
            return True
        except (OSError, KeyError, TypeError, ValueError, RecursionError, UnblockError):
            return

    def _wall_row(self, row, table, proto):
        """A receipt cannot turn arbitrary ip arguments into a deletion."""
        family, pref, *body = row[:-2]
        if pref not in self._OWN or row[-2:] != ['proto', proto]:
            return False
        main, near = ['lookup', '254'], ['lookup', '254', 'suppress_prefixlength', '0']
        if body[0] == 'to' and len(body) >= 4:
            return ipaddress.ip_network(body[1]).version == family and body[2:] in (main, near)
        if len(body) == 6 and body[:3] == ['ipproto', '6', 'sport']:
            return body[4:] == main and 0 < int(body[3]) <= 65535
        if body[:3] in (['iif', 'lo', 'goto'], ['from', '0.0.0.0', 'goto']):
            return family == 4 and len(body) == 4 and pref < int(body[3]) < self._OWN.stop
        if body[:2] in (['iif', profile.DEVICE], ['oif', profile.DEVICE]):
            return body[2:] == near
        if body == ['nop'] or body == ['fwmark', str(host.MARK), *main]:
            return True
        if body[:4] in (['ipproto', '17', 'dport', '53'], ['ipproto', '6', 'dport', '53']):
            body = body[4:]
        elif family == 4 and body[:2] == ['from', profile.TUN_NETWORKS[0]]:
            body = body[2:]
        return body in (['unreachable'], ['lookup', str(table)])

    def _ip(self, family, *rest):
        if not self._tool:
            return -1, ''
        return host._run([self._tool, f'-{family}', '-N', '-d', 'rule', *rest], limit=4 << 20)

    @staticmethod
    def _row(family, pref, words):
        """The same selectors in an add command and in numeric 'ip -details rule show' output."""
        words = list(words)
        for flag in ('[detached]', '[unresolved]'):
            if flag in words:
                words.remove(flag)
        i = int(words[:1] == ['not'])
        if words[i:i + 2] == ['from', 'all']:
            del words[i:i + 2]
        if words[-3:-1] == ['7', 'proto'] and (len(words) == 3 or words[-4] not in ('lookup', 'goto')):
            words[-3] = 'unreachable'         # -Numeric also prints RTN_UNREACHABLE as 7.
        for i in range(1, len(words)):
            key, value = words[i - 1], words[i]
            if key in ('from', 'to'):
                words[i] = value.removesuffix('/32' if family == 4 else '/128')
            elif key == 'lookup' and value == 'main':
                words[i] = '254'
            elif key == 'fwmark' and re.fullmatch('0x[0-9a-f]{1,8}', value):
                words[i] = str(int(value, 16))
            elif key == 'ipproto':
                # iproute2 -Numeric can print "ipproto ipproto-17" even for UDP.
                words[i] = {'udp': '17', 'tcp': '6', 'ipproto-17': '17', 'ipproto-6': '6'}.get(value, value)
        return family, int(pref), *words

    def _list(self, family):
        status, output = self._ip(family, 'show')
        if status:
            raise UnblockError('kill_switch_unavailable', f'ipv{family} rules')
        rows = []
        for line in output.splitlines():
            pref, sep, body = line.partition(':')
            if not sep or not re.fullmatch('[0-9]{1,10}', pref) or not body.strip():
                raise UnblockError('kill_switch_unavailable', f'ipv{family} rules')
            rows.append(self._row(family, pref, body.split()))
        return rows

    @staticmethod
    def _families():
        return (4, 6) if Path('/proc/net/if_inet6').exists() else (4,)

    def _occupied_tables(self, rows):
        used = {row[row.index('lookup') + 1] for row in rows if row not in self._owned and 'lookup' in row[:-1]}
        running = any(row[1] >= self._CORE.start for row in self._owned)
        for family in self._families():
            status, output = host._run([self._tool, f'-{family}', '-N', 'route', 'show', 'table', 'all'], limit=8 << 20)
            if status:
                raise UnblockError('kill_switch_unavailable', f'ipv{family} routes')
            for line in output.splitlines():
                if not running or f' dev {profile.DEVICE} ' not in f' {line} ':
                    used.update(re.findall(r'\btable (\d+)\b', line))
        return used

    def prepare(self, tun):
        """sing-tun removes every priority in its eleven-slot window, even before its first add."""
        rows = [row for family in self._families() for row in self._list(family)]
        used = self._occupied_tables(rows)
        if self._start is None:
            busy = {row[1] for row in rows}
            table = next((i for i in range(self._TABLE, 4096) if str(i) not in used), None)
            start = next((i for i in range(self._CORE.start, 10000) if busy.isdisjoint(range(i, i + 11))), None)
            if table is None or start is None:
                raise UnblockError('kill_switch_unavailable', 'routing table or rules')
            self._table, self._start = table, start
        elif not self._safe(rows) or str(self._table) in used:
            raise UnblockError('kill_switch_unavailable', 'routing conflict')
        tun.update({'iproute2-table-index': self._table, 'iproute2-rule-index': self._start})

    def _safe(self, rows):
        ours = self._owned.copy()
        for row in rows:
            if self._start <= row[1] <= self._start + 10:
                if row not in ours:
                    return False
                ours.remove(row)
        return True

    def safe_to_stop(self):
        """A graceful shutdown would ask sing-tun to sweep a window now shared with someone else."""
        if self._start is None:
            return True
        with suppress(UnblockError):
            return self._safe([row for f in self._families() for row in self._list(f)])
        return False

    @staticmethod
    def _core_rules(first, table):
        """Exact shapes of the pinned sing-tun auto-route rules. The core sends FRA_PROTOCOL 0."""
        jump, lookup = f'goto {first + 10}', f'lookup {table}'
        near = 'not dport 53 lookup 254 suppress_prefixlength 0'
        device = f'iif {profile.DEVICE} {jump}'
        four = [(0, f'to 198.18.0.0/30 {lookup}'), (1, near), (1, device), (2, f'not iif lo {lookup}'),
                (2, f'from 0.0.0.0 iif lo {lookup}'), (2, f'from 198.18.0.0/30 iif lo {lookup}'), (10, 'nop')]
        six = [(0, near), (0, f'from {profile.TUN_NETWORKS[1]} iif lo {lookup}'), (1, device),
               (1, f'from ::/1 iif lo {jump}'), (1, f'from 8000::/1 iif lo {jump}'), (2, lookup), (10, 'nop'),
               (0, 'unreachable')]  # Strict route on an IPv4-only machine.
        return {(f, first + offset, *body.split(), 'proto', '0') for f, rules in ((4, four), (6, six))
                for offset, body in rules}

    def core_loading(self):
        rows = [row for family in self._families() for row in self._list(family)]
        if not self._safe(rows) or str(self._table) in self._occupied_tables(rows):
            raise UnblockError('kill_switch_unavailable', 'routing conflict')
        self._loading = True
        self._save()

    def _confirmed_core(self, expected):
        # sing-tun has no dedicated protocol tag. A lone nop or lookup is not a receipt.
        found = set()
        for family in self._families():
            matches = expected.intersection(self._list(family))
            if any(profile.DEVICE in row for row in matches) and any(str(self._table) in row for row in matches):
                found.update(matches)
            elif family == 6 and found:
                found.update(row for row in matches if 'unreachable' in row)
        return found

    def core_loaded(self):
        # A proposed configuration is not evidence that the kernel accepted those rules.
        expected = self._core_rules(self._start, self._table)
        confirmed = self._confirmed_core(expected)
        self._owned.difference_update(expected)
        self._owned.update(confirmed)
        self._loading = False
        self._save()

    def rules(self, family, outside, lan, everything=True, *, occupied=()):
        """In the order of their numbers, but the last one comes first: a jump needs its target."""
        free = [number for number in self._OWN if number not in occupied]
        if len(free) < 2:
            raise UnblockError('kill_switch_unavailable', 'no free priority')
        main, last = ('lookup', 'main'), str(free[-1])
        near = (*main, 'suppress_prefixlength', '0')            # A route of its own, not the default one.
        closed = (('lookup', str(self._table)), ('unreachable',))       # Without the core that table is empty.

        def of(networks):
            return [('to', item) for item in networks if (':' in item) == (family == 6)]

        rows = [(*to, *main) for to in of(outside)]
        if everything:
            rows += [('ipproto', 'tcp', 'sport', str(port), *main) for port in self.answers]
        # The kernel looks for the gateway of the adapter in this way when the core adds its routes.
        rows += [('fwmark', str(host.MARK), *main), ('iif', profile.DEVICE, *near), ('oif', profile.DEVICE, *near)]
        if family == 4:
            rows += [('from', profile.TUN_NETWORKS[0], *way) for way in closed]
            if len(rows) + 2 >= len(free):
                raise UnblockError('kill_switch_unavailable', 'too many addresses')
            after = str(free[len(rows) + 2])
            rows += [('from', '0.0.0.0', 'goto', after), ('iif', 'lo', 'goto', last)]
        rows += [('ipproto', kind, 'dport', '53', *way) for kind in ('udp', 'tcp') for way in closed]
        if everything:
            if lan and self.multicast:
                from .nearby import MULTICAST_ROUTES
                rows += [(*to, *main) for to in of(MULTICAST_ROUTES)]
            rows += [(*to, *near) for to in of(profile.PRIVATE_NETWORKS)] if lan else []
            rows += closed
        if len(rows) >= len(free):
            raise UnblockError('kill_switch_unavailable', 'too many addresses')
        rows = [('add', 'pref', str(free[place]), *row) for place, row in enumerate(rows)]
        return [('add', 'pref', last, 'nop'), *rows]

    def build(self, outside, lan, core, everything=True):
        wanted = tuple(outside), lan, everything
        now = *wanted, *self.answers, self.multicast, self._table, self.dns_guard
        if now == self._now:
            return
        keep = self.dns_guard and self._filter._flags is not None
        try:
            rows = filters(*wanted, self.answers, self.dns_guard)
            if keep:
                self._filter.load(rows)
            self._withdraw()
            plans = {f: self.rules(f, *wanted, occupied={row[1] for row in self._list(f)}) for f in self._families()}
            if not keep:
                self._filter.load(rows)
            for family, rules in plans.items():
                for rule in rules:
                    args = *rule, 'proto', self._proto
                    row = self._row(family, rule[2], args[3:])
                    self._save(row)
                    status, _ = self._ip(family, *args)
                    if status == -1:   # A timeout can also lose the acknowledgement.
                        self._owned.add(row)
                    if status:
                        raise UnblockError('kill_switch_unavailable', f'ipv{family} rule {rule[2]}')
                    self._owned.add(row)
        except OSError as exc:
            if not keep:
                self.drop()
            raise UnblockError('kill_switch_unavailable', f'linux {errno.errorcode.get(exc.errno)}') from None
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
        """The adapter of the core exists."""

    def _withdraw(self, *, core=False):
        self._now = None
        for family in (4, 6):
            wanted = {row for row in self._owned if row[0] == family and (core or row[1] in self._OWN)}
            if not wanted:
                continue
            try:
                live = self._list(family)
            except UnblockError:
                continue
            self._owned.difference_update(wanted)
            # Linux treats omitted selectors as wildcards. Do not match through an earlier foreign rule.
            blocked = set()
            for row in live:
                _, number, *args = row
                if row not in wanted:
                    blocked.add(number)
                    continue
                wanted.remove(row)
                if number in blocked or self._ip(family, 'del', 'pref', str(number), *args)[0]:
                    self._owned.add(row)
                    blocked.add(number)
        with suppress(OSError):
            self._save()

    def drop(self):
        """Open the way again. The core may be running and keeps its own rules."""
        self._withdraw()
        self._filter.clear()
        with suppress(OSError):
            self._save()

    def clear(self, receipt=None):
        """Also remove confirmed leftovers of the last core."""
        self._withdraw(core=True)
        self._filter.clear()
        self._start, self._loading = None, False
        with suppress(OSError):
            self._save()
