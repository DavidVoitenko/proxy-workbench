"""Read-only Desktop adapter for the same saved measurements as vpn-policy admission."""
from __future__ import annotations

from . import vpn_admission, vpn_policy
from .vpn_exits import VpnError


def _capture_bytes(value, code):
    # Never pass user-supplied strings to a filesystem reader. Keep duplicate
    # fields intact so the admission parser sees and rejects them.
    if type(value) is str:
        try:
            return value.encode('utf-8')
        except UnicodeError:
            pass
    raise VpnError(code)


def handler(app, payload):
    fields = {'target', 'app', 'transport', 'policy', 'blocklist', 'reference', 'measurements', 'history'}
    if (type(payload) is not dict or payload.keys() not in (fields, fields | {'reference_sha256'})
            or ('reference_sha256' in payload and type(payload['reference_sha256']) is not str)
            or type(payload['policy']) is not str
            or (payload['blocklist'] is not None and type(payload['blocklist']) is not str)
            or type(payload['target']) is not str or not 1 <= len(payload['target']) <= 4096
            or type(payload['app']) is not str or not vpn_policy._APP.fullmatch(payload['app'])
            or payload['transport'] not in ('tcp', 'udp', 'quic')
            or type(payload['history']) is not list or len(payload['history']) > 8):
        raise VpnError('invalid_request')
    policy = vpn_policy.Policy(payload['policy'], blocklist=payload['blocklist'])
    return vpn_admission.report(
        policy, payload['target'], app=payload['app'], transport=payload['transport'],
        reference=_capture_bytes(payload['reference'], 'invalid_reference'),
        reference_sha256=payload.get('reference_sha256'),
        measurements=_capture_bytes(payload['measurements'], 'invalid_measurements'),
        history=[_capture_bytes(entry, 'invalid_measurements') for entry in payload['history']],
    )
