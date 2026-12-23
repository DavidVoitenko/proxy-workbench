"""Opt-in observation of the Linux NetworkManager connections."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import ipaddress
import json
import os
import re
import socket
import sys
import time

from proxy_workbench.vpn.linux import host_vpn as nm
from proxy_workbench.base.route_policy import unique_fields
from proxy_workbench.vpn.exits import VpnError


_DEVICE = nm._NM + '.Device'
_WIRELESS = _DEVICE + '.Wireless'
_MM = 'org.freedesktop.ModemManager1'
_MODEM = _DEVICE + '.Modem'
_AP = nm._NM + '.AccessPoint'
_DEVICE_PATH = re.compile(nm._ROOT + r'/Devices/[0-9]+')
_AP_PATH = re.compile(nm._ROOT + r'/AccessPoint/[0-9]+')
_CONNECTIVITY = {0: (None, 'unknown'), 1: (False, 'no'), 2: (False, 'yes'),
                 3: (None, 'unknown'), 4: (True, 'no')}


def _require(condition):
    if not condition:
        raise VpnError('network_ambiguous')


@dataclass(frozen=True, repr=False)
class WifiActivation:
    """Transient evidence of a reconnection, separate from the trusted rule."""
    fingerprint: bytes


@dataclass(frozen=True, repr=False)
class ModemRoute:
    """Private, non-transferable activation and kernel egress evidence."""
    physical: str
    interface: str
    index: int
    source: str
    fingerprint: bytes


class _Reader:
    """Bound one observation to one bus owner. No commands or fields from the caller."""

    def __init__(self):
        if sys.platform != 'linux':
            raise VpnError('unsupported_platform')
        if os.getuid() != os.geteuid() or os.geteuid() == 0 or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        self.deadline = time.monotonic() + 8
        self.identity = self._identity()

    def _timeout(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise VpnError('manager_unavailable')
        return min(2, remaining)

    def _identity(self):
        bus = nm._bus('call', nm._BUS, nm._BUS_PATH, nm._BUS, 'GetId', signature='s', timeout=self._timeout())
        owner = nm._bus('call', nm._BUS, nm._BUS_PATH, nm._BUS, 'GetNameOwner', 's', nm._NM,
                        signature='s', timeout=self._timeout())
        identity = nm.Identity(bus, owner)
        _require(identity.valid())
        return identity

    def _get(self, path, interface, name, signature, *, owner=None):
        # Properties.Get can read the cached connectivity result without
        # requesting CheckConnectivity, RequestScan or any connection settings.
        raw = nm._run('busctl', '--system', '--no-pager', '--json=short', '--auto-start=no',
                      '--allow-interactive-authorization=no', '--timeout=2s', 'get-property',
                      owner or self.identity.owner, path, interface, name, timeout=self._timeout())
        _require(len(raw) <= 4096)
        reply = json.loads(raw, object_pairs_hook=unique_fields)
        _require(type(reply) is dict and reply.get('type') == signature)
        value = reply['data']
        if type(value) is list and len(value) == 1 and (signature not in ('ay', 'ao') or type(value[0]) is list):
            value = value[0]
        expected = {'s': str, 'o': str, 'u': int, 'i': int, 'b': bool, 'ay': list, 'ao': list}[signature]
        _require(type(value) is expected)
        return value

    def _wifi(self, device):
        _require(self._get(device, _WIRELESS, 'Mode', 'u') == 2)  # infrastructure
        ap = self._get(device, _WIRELESS, 'ActiveAccessPoint', 'o')
        _require(_AP_PATH.fullmatch(ap))
        octets = self._get(ap, _AP, 'Ssid', 'ay')
        _require(1 <= len(octets) <= 32 and all(type(n) is int and 0 <= n < 256 for n in octets))
        name = bytes(octets).decode('utf-8')
        _require(name.isprintable() and name.strip())
        anchor = self._get(ap, _AP, 'HwAddress', 's')
        # The old AP can remain in NetworkManager's scan cache after roaming.
        # Reading its properties alone does not confirm it is still associated.
        _require(self._get(device, _WIRELESS, 'ActiveAccessPoint', 'o') == ap)
        return ap, name, anchor

    def _ethernet(self, device, family):
        # Never use the local NIC's MAC as evidence of the network. A
        # neighbour-table lookup is passive and scoped to the current gateway.
        iface = self._get(device, _DEVICE, 'Interface', 's')
        _require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', iface))
        config = self._get(device, _DEVICE, f'Ip{family}Config', 'o')
        _require(re.fullmatch(nm._ROOT + f'/IP{family}Config/[0-9]+', config))
        gateway = self._get(config, nm._NM + f'.IP{family}Config', 'Gateway', 's')
        address = ipaddress.ip_address(gateway)
        _require(address.version == family and '%' not in gateway and not address.is_unspecified
                 and not address.is_multicast and not address.is_loopback)
        raw = nm._run('ip', '-j', f'-{family}', 'neigh', 'show', 'to', str(address), 'dev', iface,
                      timeout=self._timeout())
        _require(len(raw) <= 4096)
        rows = json.loads(raw, object_pairs_hook=unique_fields)
        _require(type(rows) is list and len(rows) == 1)
        row = rows[0]
        _require(type(row) is dict and row.get('dev', iface) == iface and row.get('dst') == str(address)
                 and row.get('state') in (['REACHABLE'], ['PERMANENT']))
        return config, (iface, str(address)), row['lladdr']

    def _modem_owner(self):
        owner = nm._bus('call', nm._BUS, nm._BUS_PATH, nm._BUS, 'GetNameOwner', 's', _MM,
                        signature='s', timeout=self._timeout())
        _require(nm.Identity(self.identity.bus, owner).valid())
        return owner

    def _usb(self):
        # Start from active NM profiles, never GetManagedObjects (which
        # would include SIM and bearer properties). Keep object paths private.
        get = self._get
        owner = self._modem_owner()
        primary = get(nm._ROOT, nm._NM, 'PrimaryConnection', 'o')
        active = get(nm._ROOT, nm._NM, 'ActiveConnections', 'ao')
        _require(len(active) <= 64 and all(type(p) is str and nm._SESSION.fullmatch(p) for p in active)
                 and len(set(active)) == len(active) and (primary == '/' or primary in active))
        rows = {}
        for profile in active:
            kind = get(profile, nm._ACTIVE, 'Type', 's')
            if kind not in ('gsm', 'cdma') or get(profile, nm._ACTIVE, 'State', 'u') != 2:
                continue
            devices = get(profile, nm._ACTIVE, 'Devices', 'ao')
            _require(len(devices) == 1 and type(devices[0]) is str and _DEVICE_PATH.fullmatch(devices[0]))
            device = devices[0]
            _require(get(device, _DEVICE, 'DeviceType', 'u') == 8
                     and get(device, _DEVICE, 'State', 'u') == 100
                     and get(device, _DEVICE, 'ActiveConnection', 'o') == profile)
            modem = get(device, _DEVICE, 'Udi', 's')
            _require(re.fullmatch(r'/org/freedesktop/ModemManager1/Modem/[0-9]+', modem))
            physical = get(modem, _MM + '.Modem', 'Device', 's', owner=owner)
            if not (physical.startswith('/sys/devices/') and re.search(r'/usb[0-9]+/[0-9]+-[0-9]+', physical)):
                continue
            _require(physical not in rows and get(modem, _MM + '.Modem', 'State', 'i', owner=owner) == 11)
            rows[physical] = (profile, device, modem, kind)
        return owner, primary, rows

    @staticmethod
    def _public_usb(inventory):
        _, primary, rows = inventory
        return [dict(slot=i, kind=rows[key][3], primary=rows[key][0] == primary)
                for i, key in enumerate(sorted(rows), 1)]

    def usb_profiles(self, slot=None):
        inventory = self._usb()
        rows = self._public_usb(inventory)
        if slot is not None:
            # Do not let a modem-only CLI query read an unrelated Wi-Fi
            # association or Ethernet neighbour when the primary changes.
            check_selection(rows, slot)
            event, path = self._read_current(inventory)
            if event['medium'] != 'cellular' or not path:
                raise VpnError('mobile_path_unavailable')
        else:
            _require(inventory == self._usb() and self._identity() == self.identity)
            self._timeout()
        return rows

    def _mobile_identity(self, primary, device, kind):
        # Consent covers a single NetworkManager profile on this modem and
        # serving network. Never request settings, phone numbers or SIM data.
        get = self._get
        _require(get(device, _DEVICE, 'DeviceType', 'u') == 8)  # NM_DEVICE_TYPE_MODEM
        profile = get(primary, nm._ACTIVE, 'Uuid', 's')
        _require(nm._UUID.fullmatch(profile) and profile.replace('-', '').strip('0'))
        modem = get(device, _DEVICE, 'Udi', 's')
        _require(re.fullmatch(r'/org/freedesktop/ModemManager1/Modem/[0-9]+', modem))
        hardware = get(device, _MODEM, 'DeviceId', 's')
        _require(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', hardware) and hardware.strip('0'))
        owner = self._modem_owner()
        _require(get(modem, _MM + '.Modem', 'DeviceIdentifier', 's', owner=owner) == hardware)
        if kind == 'gsm':
            interface = _MM + '.Modem.Modem3gpp'
            operator = get(modem, interface, 'OperatorCode', 's', owner=owner)
            _require(re.fullmatch(r'[0-9]{5,6}', operator) and operator[:3] != '000'
                     and get(modem, interface, 'RegistrationState', 'u', owner=owner) in (1, 5))
            reported = get(device, _MODEM, 'OperatorCode', 's')
            apn = get(device, _MODEM, 'Apn', 's')
            _require(reported in ('', operator) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}', apn))
            network = (operator, apn)
        else:
            interface = _MM + '.Modem.ModemCdma'
            sid = get(modem, interface, 'Sid', 'u', owner=owner)
            nid = get(modem, interface, 'Nid', 'u', owner=owner)
            _require(0 < sid < 32768 and 0 <= nid < 65535
                     and get(modem, interface, 'Cdma1xRegistrationState', 'u', owner=owner) in (1, 2, 3))
            network = (sid, nid)
        iface = get(device, _DEVICE, 'IpInterface', 's')
        _require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', iface))
        return self.identity.bus, self.identity.owner, owner, modem, hardware, kind, profile, network, iface

    def _mobile(self, primary, device, kind, families):
        get = self._get
        identity = self._mobile_identity(primary, device, kind)
        iface = identity[-1]
        # A primary IPv4 connection can coexist with a different default
        # IPv6 connection. Reject parallel and split default routes.
        for family in (4, 6):
            raw = nm._run('ip', '-j', f'-{family}', 'route', 'show', 'default', timeout=self._timeout())
            _require(len(raw) <= 4096)
            rows = json.loads(raw, object_pairs_hook=unique_fields)
            _require(type(rows) is list and len(rows) == int(family in families))
            if rows:
                _require(type(rows[0]) is dict and rows[0].get('dev') == iface
                         and rows[0].get('dst') == 'default' and 'nexthops' not in rows[0])
        _require(get(device, _DEVICE, 'ActiveConnection', 'o') == primary
                 and get(nm._ROOT, nm._NM, 'PrimaryConnection', 'o') == primary)
        # Activation paths and assigned IP addresses may change on reconnect.
        binding = (*identity, families)
        return hashlib.sha256(json.dumps(binding).encode('ascii')).digest()

    def _egress(self, address, iface):
        # Ask the kernel for this destination *on this interface*. Neither
        # the primary profile nor the globally preferred default is evidence.
        raw = nm._run('ip', '-j', '-4', 'route', 'get', address, 'oif', iface, timeout=self._timeout())
        _require(len(raw) <= 4096)
        rows = json.loads(raw, object_pairs_hook=unique_fields)
        _require(type(rows) is list and len(rows) == 1)
        row = rows[0]
        _require(type(row) is dict and row.get('dev') == iface and row.get('dst') == address
                 and row.get('type', 'unicast') == 'unicast' and row.get('flags', []) == []
                 and not {'nexthops', 'encap', 'via'} & row.keys())
        source = row['prefsrc']
        for value in (source, row.get('gateway', source)):
            ip = ipaddress.IPv4Address(value)
            _require(str(ip) == value and value != address and not (ip.is_unspecified or ip.is_loopback
                     or ip.is_multicast or ip.is_reserved or ip.is_link_local))
        return source, row.get('gateway'), row.get('table')

    def _modem_route(self, slot, address, physical):
        owner, _, rows = self._usb()
        if physical is None:
            if not 1 <= slot <= len(rows):
                raise VpnError('mobile_profile_missing')
            physical = sorted(rows)[slot - 1]
        if physical not in rows:
            raise VpnError('mobile_path_mismatch')
        profile, device, modem, kind = rows[physical]
        _require(self._get(nm._ROOT, nm._NM, 'ConnectivityCheckEnabled', 'b')
                 and self._get(device, _DEVICE, 'Ip4Connectivity', 'u') == 4)
        identity = self._mobile_identity(profile, device, kind)
        iface = identity[-1]
        _require(identity[2:4] == (owner, modem) and iface != 'lo')
        for key, (_, other, _, _) in rows.items():
            if key != physical:
                _require(self._get(other, _DEVICE, 'IpInterface', 's') != iface)
        index = socket.if_nametoindex(iface)
        route = self._egress(address, iface)
        return self._route_evidence(physical, profile, device, identity, address, route, index)

    def _route_evidence(self, physical, profile, device, identity, address, route, index):
        iface = identity[-1]
        evidence = (profile, device, identity, address, route)
        return ModemRoute(physical, iface, index, route[0], hashlib.sha256(json.dumps(evidence).encode()).digest())

    def modem_route(self, slot, address, previous=None):
        # A slot is only a starting selection. Removing another USB device
        # must neither retarget this port nor invalidate an unrelated one.
        physical = previous.physical if previous else None
        first = self._modem_route(slot, address, physical)
        second = self._modem_route(slot, address, physical)
        _require(first == second and self._identity() == self.identity)
        self._timeout()
        if previous is not None and previous != first:
            raise VpnError('mobile_path_mismatch')
        return first

    def _current(self, expected=None):
        get = self._get
        primary = get(nm._ROOT, nm._NM, 'PrimaryConnection', 'o')
        if expected is not None:
            _require(expected == primary)
        connectivity = get(nm._ROOT, nm._NM, 'Connectivity', 'u')
        _require(connectivity in _CONNECTIVITY)
        if primary == '/':
            _require(connectivity == 1)
            return (primary,), dict(medium='none', online=False, captive='unknown', name=None, anchors=[]), None
        _require(nm._SESSION.fullmatch(primary) and get(primary, nm._ACTIVE, 'State', 'u') == 2)
        kind = get(primary, nm._ACTIVE, 'Type', 's')
        _require(kind in ('802-11-wireless', '802-3-ethernet', 'gsm', 'cdma'))
        devices = get(primary, nm._ACTIVE, 'Devices', 'ao')
        _require(len(devices) == 1 and type(devices[0]) is str and _DEVICE_PATH.fullmatch(devices[0]))
        device = devices[0]
        _require(get(device, _DEVICE, 'State', 'u') == 100
                 and get(device, _DEVICE, 'ActiveConnection', 'o') == primary)
        families = [n for n, flag in ((4, 'Default'), (6, 'Default6')) if get(primary, nm._ACTIVE, flag, 'b')]
        _require(families)
        states = {get(device, _DEVICE, f'Ip{n}Connectivity', 'u') for n in families}
        _require(states <= _CONNECTIVITY.keys())
        # A portal on either active family takes priority. Mixed/limited
        # connectivity cannot establish an online, non-captive connection.
        if 2 in states or connectivity == 2:
            online, captive = False, 'yes'
        else:
            _require(states == {connectivity})
            online, captive = _CONNECTIVITY[connectivity]
            if online and not get(nm._ROOT, nm._NM, 'ConnectivityCheckEnabled', 'b'):
                online, captive = None, 'unknown'
        wifi = kind == '802-11-wireless'
        path = None
        if kind in ('gsm', 'cdma'):
            if online is True:
                path = self._mobile(primary, device, kind, families)
            return (primary, device, kind, tuple(families)), {
                'medium': 'cellular', 'name': None, 'anchors': [], 'captive': captive, 'online': online}, path
        if wifi:
            binding, name, anchor = self._wifi(device)
        elif online is True:
            peers = [self._ethernet(device, family) for family in families]
            _require(len({peer[2] for peer in peers}) == 1)
            binding, name, anchor = tuple(peer[0] for peer in peers), None, peers[0][2]
            # One router may serve several gateways with the same MAC.
            # Bind session consent to the route, excluding transient D-Bus
            # object paths so reconnecting to the original route can match.
            route = '\0'.join(part for _, pair, _ in peers for part in pair)
            path = hashlib.sha256(route.encode('ascii')).digest()
        else:
            binding = name = anchor = None
        return (primary, device, tuple(families), binding), dict(
            medium='wifi' if wifi else 'ethernet', name=name, anchors=[anchor] if anchor is not None else [],
            captive=captive, online=online), path

    def _read_current(self, inventory):
        expected = inventory[1] if inventory is not None else None
        first = self._current(expected)
        second = self._current(expected)
        if inventory is not None:
            _require(inventory == self._usb())
            for profile, device, _, kind in inventory[2].values():
                if profile == expected:
                    _require(first[0][:3] == (profile, device, kind))
        _require(first == second and self._identity() == self.identity)
        self._timeout()
        if first[1]['medium'] == 'wifi':
            # A missed D-Bus event can leave the SSID and BSSID unchanged
            # across a new activation. Never export the object paths.
            identity = self.identity.bus, self.identity.owner, first[0]
            return first[1], WifiActivation(hashlib.sha256(json.dumps(identity).encode()).digest())
        return first[1], first[2]

    def read(self, *, usb=None):
        inventory = self._usb() if usb is not None else None
        result = self._read_current(inventory)
        if usb is not None:
            usb.extend(self._public_usb(inventory))
        return result


def check_selection(profiles, slot):
    if not 1 <= slot <= len(profiles):
        raise VpnError('mobile_profile_missing')
    if not profiles[slot - 1]['primary']:
        raise VpnError('mobile_not_primary')


def snapshot(seq, *, with_path=False, usb=None):
    """Return a short-lived internal event. Never serialize or log this result."""
    from .trusted_networks import parse_event

    started = time.time()
    try:
        row, path = _Reader().read(usb=usb)
        event = dict(row, type='snapshot', seq=seq, observed_at=started)
        parse_event(event)
        return (event, path) if with_path else event
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, LookupError, OverflowError, RecursionError):
        raise VpnError('network_ambiguous') from None
