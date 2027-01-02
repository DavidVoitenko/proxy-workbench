"""A TV or a console goes online through the whole-computer VPN of this one: the administrator's half.

The named devices send their packets to this computer, and it passes them into the adapter of the VPN and the answers
back. The system does the passing, and here it gets three things in this order: a filter that stops everything from the
home network that is not such a packet, a journal with the old value, and only then the permission to pass packets on.

Without a working core, without the adapter of the VPN and after any mistake the filter has no way for the devices. They
have no internet then, and their packets never take the ordinary way out. Whoever else names this computer as a gateway
gets nothing either.

On macOS the filter is a PF anchor below Apple's own hook, and the second process of `elevated_host` puts everything back
after a kill. The permission counts there for every card at once, so the filter closes each of them, and the VPN of somebody
else with them. Windows has no second process: the closing filter stays in the system until the next start of this one or of
the computer, and what opens a way ends with the process. The permission itself does not survive a restart of the computer.

Nothing of a request is used as a word of a command: the addresses are parsed, and the adapters are found here.
"""
from __future__ import annotations

from contextlib import suppress
import ipaddress
import json
import os
import re
import secrets
import socket
import sys
import threading

from proxy_workbench.gateway import lan
from . import elevated_host as host
from ..nodes import profile
from ..nodes.model import UnblockError


#: Systems where a second device has gone through this on a machine of its own, see packaging/native_checks/home_gateway.py.
#: Linux has the container gateway for the same wish, and there other firewalls decide about packets that are passed on.
SYSTEMS = ('darwin', 'win32')
MAX_DEVICES = 8
HOME = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
EVERYBODY = ('224.0.0.0/4', '255.255.255.255/32')
JOURNAL = 'home.json'
_CARD = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,14}\d{1,5}', re.A)


def supported(platform=None):
    return (sys.platform if platform is None else platform) in SYSTEMS


def checked(own, devices, inventory):
    """The card of the home network and the addresses of the devices. Raises `UnblockError` with the reason."""
    card = inventory.get(own) if type(own) is str else None
    if card is None:
        raise UnblockError('not_a_home_address')
    network = ipaddress.IPv4Network(card.network)
    if not 16 <= network.prefixlen <= 30 or not any(network.subnet_of(wide) for wide in HOME):
        raise UnblockError('not_a_home_address')
    if type(devices) not in (list, tuple) or not 1 <= len(devices) <= MAX_DEVICES:
        raise UnblockError('invalid_device')
    taken, found = {ipaddress.IPv4Address(own), network.network_address, network.broadcast_address}, []
    for item in devices:
        try:
            address = ipaddress.IPv4Address(item if type(item) is str else None)
        except ValueError:
            raise UnblockError('invalid_device') from None
        if address not in network or address in taken:
            raise UnblockError('invalid_device')
        taken.add(address)
        found.append(str(address))
    return card, tuple(found)


def places(inventory, tunnels=()):
    """{card: what a packet that arrives there may name without being passed on}: its networks and every own address.

    `tunnels` are (card, own address) of the cards without a network, as a VPN has them.
    """
    own = [address + '/32' for address in sorted({*inventory, *(address for _, address in tunnels)})]
    return {name: [*sorted({item.network for item in inventory.values() if item.name == name}), *own, *EVERYBODY]
            for name in sorted({*(item.name for item in inventory.values()), *(name for name, _ in tunnels)})}


def past(options):
    """Whether a document of the core with these options leads other devices past every server: in a pause, when an ordinary
    connection has lost its last server, and while only chosen programs go through the VPN.
    """
    return bool(getattr(options, 'paused', False)) or profile._only_apps(options)


class Mac:
    """PF and `net.inet.ip.forwarding`."""

    #: PF reads the anchors below the hook by the alphabet, and the kill switch of `elevated_host.MacWall` lets everything
    #: out that goes to a private address. So this name comes before `proxy-workbench-device`.
    _TOOL, _ANCHOR, _KEY = '/sbin/pfctl', 'com.apple/proxy-workbench-at-home', 'net.inet.ip.forwarding'

    def __init__(self, folder, card, devices, inventory):
        self._folder, self._card, self._devices, self._places = folder, card.name, devices, self._everywhere(inventory)
        self.link, self._token, self._before = None, None, []

    @staticmethod
    def _tunnels():
        """(card, own address) of everything that leads to one other end: our adapter and the VPN of somebody else."""
        found, name = [], None
        for line in host._run(['/sbin/ifconfig', '-a', 'inet'])[1].splitlines():
            if head := re.match(r'(\w+): flags=\w+<(.*?)>', line):
                name = head[1] if 'POINTOPOINT' in head[2].split(',') else None
            elif name and (row := re.match(r'\s+inet (\d+(?:\.\d+){3}) ', line)):
                found.append((name, row[1]))
        return found

    @classmethod
    def _everywhere(cls, inventory):
        return places(inventory, cls._tunnels())

    @staticmethod
    def _bridges():
        """The cards of virtual machines and of the internet sharing of Apple."""
        return sorted(name for _, name in socket.if_nameindex() if re.fullmatch(r'bridge1\d\d', name))

    @classmethod
    def tunnel(cls):
        """The adapter of the core. With two that look like it nobody knows which is ours, and then there is none."""
        found = {name for name, address in cls._tunnels() if name.startswith('utun') and address.startswith('198.18.')}
        return found.pop() if len(found) == 1 else None

    @classmethod
    def passing(cls):
        """Whether the system passes packets on already. Then another program has asked for it, and it stays alone."""
        code, text = host._run(['/usr/sbin/sysctl', '-n', cls._KEY])
        if code or text.strip() not in ('0', '1'):
            raise UnblockError('device_failed', 'forwarding')
        return text.strip() == '1'

    def places(self, inventory):
        """Cards come and go. Whether the rules have to be written again."""
        before, self._places = self._places, self._everywhere(inventory)
        return before != self._places

    def stands(self):
        """Whether another program has taken a part of it away meanwhile."""
        rules = host._run([self._TOOL, '-a', self._ANCHOR, '-s', 'rules'])[1]
        return (self.passing() and 'Status: Enabled' in host._run([self._TOOL, '-s', 'info'])[1] and self._read()
                and len(re.findall('^(?:pass|block) ', rules, re.M)) >= len(self._rows(self.link)[1]))

    @classmethod
    def _read(cls):
        """Without Apple's hook in the main rules nobody would read this anchor."""
        return bool(re.search(r'^anchor "com\.apple/\*" all', host._run([cls._TOOL, '-s', 'rules'])[1], re.M))

    @classmethod
    def _pass(cls, on):
        return host._run(['/usr/sbin/sysctl', '-w', f'{cls._KEY}={int(on)}'])[0] == 0

    def _rows(self, link):
        """(tables, rules). No state is kept, so a closed way is closed for the calls and downloads of this moment too."""
        cards = [name for name in self._places if name != link]     # Into that one only the core writes: the answers.
        if not all(_CARD.fullmatch(name) for name in cards) or (link is not None and not _CARD.fullmatch(link)):
            raise UnblockError('kill_switch_unavailable', 'name of a card')
        names = {name: f'<here{number}>' for number, name in enumerate(cards)}
        devices, rows = '{ ' + ', '.join(self._devices) + ' }', []
        if link:
            rows.append(f'pass in quick on {self._card} inet from {devices} to ! {names[self._card]} no state')
        rows += [f'block drop in quick on {name} inet from any to ! {names[name]}' for name in cards]
        # Should the route into the adapter be gone, the packet stands before the ordinary card with its own sender.
        rows.append(f'block drop out quick on ! {link or "lo0"} inet from {devices} to any')
        return [f'table {names[name]} const {{ {", ".join(self._places[name])} }}' for name in cards], rows

    def rules(self, link):
        tables, rows = self._rows(link)
        return '\n'.join([*tables, *rows, ''])

    def load(self, link):
        if host._run([self._TOOL, '-a', self._ANCHOR, '-f', '-'], self.rules(link))[0]:
            raise UnblockError('kill_switch_unavailable', 'pf refused the rules')
        self.link = link

    def open(self, link):
        if not self._read():
            raise UnblockError('kill_switch_unavailable', 'pf without the hook')
        session, self._before = host._run(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'])[1].strip(), self._bridges()
        _write(self._folder, system='darwin', session=session, bridges=self._before)
        self.load(None)
        token = re.search(r'Token : (\d{1,30})', host._run([self._TOOL, '-E'])[1])
        if token is None:
            raise UnblockError('kill_switch_unavailable', 'pf was not enabled')
        self._token = token[1]
        _write(self._folder, system='darwin', session=session, bridges=self._before, token=self._token)
        if not self._pass(True):
            raise UnblockError('device_failed', 'forwarding')
        self.load(link)

    def close(self):
        self._back(self._token, self._before)
        self.link = self._token = None

    @classmethod
    def _back(cls, token, before):
        # A virtual machine or the internet sharing of Apple may have begun after us and needs the same permission. One that
        # was there before had none.
        if not set(cls._bridges()).difference(before):
            cls._pass(False)
        host._run([cls._TOOL, '-a', cls._ANCHOR, '-F', 'all'])
        if token:
            host._run([cls._TOOL, '-X', token])

    @classmethod
    def recover(cls, journal):
        token, bridges = journal.get('token'), journal.get('bridges')
        if journal.get('session') == host._run(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'])[1].strip():
            cls._back(token if type(token) is str and re.fullmatch(r'\d{1,30}', token) else None,
                      [name for name in bridges if type(name) is str] if type(bridges) is list else [])


class Windows:
    """The filtering platform and the forwarding of two adapters."""

    def __init__(self, folder, card, devices, inventory):
        self._folder, self._devices, self._index = folder, devices, card.marker[0]
        self.link = self._way = None

    @staticmethod
    def tunnel():
        return _windows().number(profile.DEVICE)

    def passing(self):
        return _windows().forwards(self._index)

    def places(self, _inventory):
        """The closing filter names the card itself, so other cards change nothing here."""

    def stands(self):
        """A new adapter of the VPN can get the number of the one before, and it passes nothing on yet."""
        system = _windows()
        return system.is_shut() and system.forwards(self._index) and system.forwards(self.link)

    def load(self, link):
        """The old way ends before the new one begins. Between the two the closing filter holds alone."""
        system, before = _windows(), self.link
        way, self._way, self.link = self._way, None, None
        if way is not None:
            way.close()
            if before != link:
                with suppress(UnblockError):    # That adapter may be gone already.
                    system.forward(before, False)
        if link:
            system.forward(link, True)
            self._way = system.way(self._index, link, self._devices)
            self.link = link

    def open(self, link):
        system = _windows()
        _write(self._folder, system='win32', index=self._index)
        system.shut(self._index)
        system.forward(self._index, True)
        self.load(link)

    def close(self):
        with suppress(UnblockError):
            self.load(None)
        self._back(self._index)

    @staticmethod
    def _back(index):
        """Only what this start of Windows still has is ours: the closing filter does not survive a restart either."""
        system = _windows()
        if system.is_shut():
            with suppress(UnblockError):        # The adapter may be gone.
                system.forward(index, False)
            system.unshut()

    @classmethod
    def recover(cls, journal):
        if type(journal.get('index')) is int:
            cls._back(journal['index'])


def _windows():
    from . import elevated_home_windows
    return elevated_home_windows


def _system():
    if not supported():
        raise UnblockError('device_unavailable', 'system')
    return Mac if sys.platform == 'darwin' else Windows


# -- the journal -----------------------------------------------------------

def _write(folder, **row):
    """What has to be put back, on the disk before the first change. Only the administrator reaches this folder."""
    place = folder / f'{JOURNAL}.{secrets.token_hex(4)}'
    with open(place, 'x', encoding='ascii') as stream:
        json.dump(row, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(place, folder / JOURNAL)


def _read(folder):
    with suppress(OSError, ValueError):
        row = json.loads((folder / JOURNAL).read_text(encoding='ascii'))
        if type(row) is dict and row.get('system') == sys.platform:
            return row
    return None


# -- the requests ----------------------------------------------------------

class Part(host.Part):
    """`home.open` names the own address and the devices, `home.look` tells whether they have a way now, `home.close` ends it.

    Every look also follows the core: a new one has a new adapter, and the devices get their way back only then.
    """

    operations = {'home.open': 'open', 'home.look': 'look', 'home.close': 'shut'}

    def __init__(self, folder, running):
        super().__init__(folder, running)
        self._road, self._wanted, self._turn = None, None, threading.RLock()

    def _link(self):
        return self._road.tunnel() if self.running() else None

    def open(self, message):
        inventory = lan.interfaces()
        card, devices = checked(message.get('host'), message.get('devices'), inventory)
        wanted = message['host'], card.name, card.network, devices
        with self._turn:
            if self._road is not None and self._wanted == wanted:
                return self.look(message)
            self._end()
            road = _system()(self.folder, card, devices, inventory)
            if road.passing():
                raise UnblockError('blocked_by_protection', 'forwarding')
            self._road, link = road, None
            try:
                link = self._link()
                if link is None:
                    raise UnblockError('controller_unavailable')
                road.open(link)
            except BaseException:
                self._end()
                raise
            self._wanted = wanted
            return dict(open=True)

    def look(self, _message):
        with self._turn:
            if self._road is None:
                return dict(open=False, known=False)
            inventory = lan.interfaces()
            card = inventory.get(self._wanted[0])
            if card is None or (card.name, card.network) != self._wanted[1:3]:      # Another network, or none.
                self._end()
                return dict(open=False, known=False)
            try:
                link, moved = self._link(), self._road.places(inventory)
                if moved or link != self._road.link:
                    self._road.load(link)
                elif link is not None and not self._road.stands():
                    self._end()                 # The application asks for it again.
                    return dict(open=False, known=False)
            except BaseException:
                self._end()
                raise
            return dict(open=link is not None, known=True)

    def shut(self, _message):
        with self._turn:
            self._end()
        return {}

    def _end(self):
        road, self._road, self._wanted = self._road, None, None
        if road is not None:
            road.close()
            with suppress(OSError):
                (self.folder / JOURNAL).unlink(missing_ok=True)

    def core_ended(self):
        with self._turn:
            if self._road is not None and self._road.link is not None:
                try:
                    self._road.load(None)
                except BaseException:
                    self._end()                 # Without its filter nothing may be passed on.
                    raise

    def close(self):
        with self._turn:
            self._end()

    @staticmethod
    def recover(folder):
        if journal := _read(folder):
            _system().recover(journal)
            with suppress(OSError):
                (folder / JOURNAL).unlink(missing_ok=True)
