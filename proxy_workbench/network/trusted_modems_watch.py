"""Private GSM evidence for one explicitly supervised group of USB ports."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re

from . import trusted_networks_linux as linux
from proxy_workbench.vpn.linux.host_vpn import _ACTIVE, _PROFILE, _SETTINGS, _bus
from proxy_workbench.vpn.exits import VpnError


@dataclass(frozen=True, repr=False)
class _WatchedRoute(linux.ModemRoute):
    activation: str
    profile: bytes
    sim: bytes
    path: bytes


def _digest(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).digest()


class ProfileReader(linux._Reader):
    def _route_evidence(self, physical, profile, device, identity, address, route, index):
        # Only the activation object and the kernel index may be replaced.
        # Keep the managers, NM device and profile revision, MM modem, USB
        # path, SIM object, carrier, APN, interface and IP route pinned.
        _, _, owner, modem, _, kind, _, _, iface = identity
        if kind != 'gsm':
            raise VpnError('mobile_gsm_required')
        settings = self._get(profile, _ACTIVE, 'Connection', 'o')
        linux._require(_PROFILE.fullmatch(settings))
        version = _bus('get-property', self.identity.owner, settings, _SETTINGS, 'VersionId',
                       signature='t', timeout=self._timeout())
        linux._require(type(version) is int and 0 < version < 2 ** 64)
        sim = self._get(modem, linux._MM + '.Modem', 'Sim', 'o', owner=owner)
        if not re.fullmatch(r'/org/freedesktop/ModemManager1/SIM/[0-9]+', sim):
            raise VpnError('mobile_sim_unavailable')
        iccid = self._get(sim, linux._MM + '.Sim', 'SimIdentifier', 's', owner=owner)
        if not re.fullmatch(r'89[0-9]{17,18}', iccid):
            raise VpnError('mobile_sim_unavailable')
        linux._require(self._get(modem, linux._MM + '.Modem', 'Sim', 'o', owner=owner) == sim
                       and self._get(device, linux._DEVICE, 'ActiveConnection', 'o') == profile)
        card = _digest(sim, iccid)
        approved = _digest(physical, settings, version, device, identity)
        path = _digest(address, route)
        # Preflight remains activation-specific. A normal review cannot opt
        # into reactivation, even when the SIM and profile happen to match.
        proof = _digest('watch-profile', profile, index, approved.hex(), card.hex(), path.hex())
        return _WatchedRoute(physical, iface, index, route[0], proof, profile, approved, card, path)

    def read_route(self, slot, address, previous=None, *, recovering=False):
        if previous is None:
            return self.modem_route(slot, address)
        # A slot can be renumbered during an outage. Follow only the original
        # USB path and require two consistent readings before classifying it.
        current = self._modem_route(slot, address, previous.physical)
        linux._require(current == self._modem_route(slot, address, previous.physical)
                       and self._identity() == self.identity)
        self._timeout()
        if current.sim != previous.sim:
            raise VpnError('mobile_sim_mismatch')
        if current.profile != previous.profile:
            raise VpnError('mobile_profile_mismatch')
        # On PPP a transport outage can temporarily remove the gateway.
        # Wait for the exact route to return within the original window.
        if current.path != previous.path:
            raise VpnError('mobile_path_mismatch')
        if current.activation == previous.activation:
            linux._require(current == previous)
        elif not recovering:
            # Even a complete down/up between polls must tear down old TCP.
            raise VpnError('mobile_activation_changed')
        return current
