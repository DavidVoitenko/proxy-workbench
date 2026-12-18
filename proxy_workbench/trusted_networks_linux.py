"""Opt-in observation of the current primary Linux NetworkManager connection only."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import sys
import time

from . import host_vpn_linux as nm
from .route_policy import unique_fields
from .vpn_exits import VpnError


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
        expected = {'s': str, 'o': str, 'u': int, 'b': bool, 'ay': list, 'ao': list}[signature]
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

    def _mobile(self, primary, device, kind, families):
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
        owner = nm._bus('call', nm._BUS, nm._BUS_PATH, nm._BUS, 'GetNameOwner', 's', _MM,
                        signature='s', timeout=self._timeout())
        _require(nm.Identity(self.identity.bus, owner).valid())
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
        # A primary IPv4 connection can coexist with a different default
        # IPv6 connection. Reject parallel and split default routes.
        iface = get(device, _DEVICE, 'IpInterface', 's')
        _require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', iface))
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
        binding = (self.identity.bus, self.identity.owner, owner, modem, hardware,
                   kind, profile, network, iface, families)
        return hashlib.sha256(json.dumps(binding).encode('ascii')).digest()

    def _current(self):
        get = self._get
        primary = get(nm._ROOT, nm._NM, 'PrimaryConnection', 'o')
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

    def read(self):
        first = self._current()
        second = self._current()
        _require(first == second and self._identity() == self.identity)
        self._timeout()
        return first[1], first[2]


def snapshot(seq, *, with_path=False):
    """Return a short-lived internal event. Never serialize or log this result."""
    from .trusted_networks import parse_event

    started = time.time()
    try:
        row, path = _Reader().read()
        event = dict(row, type='snapshot', seq=seq, observed_at=started)
        parse_event(event)
        return (event, path) if with_path else event
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, LookupError, OverflowError, RecursionError):
        raise VpnError('network_ambiguous') from None
