"""Apple `.mobileconfig` IKEv2 VPN profiles: build, validate against Apple's schema, save and share.

Reuses `ios_profile.ikev2_profile`, `ios_profile.as_file`, `ios_profile.profile_steps` and
`share_page.SharePage`.
"""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import plistlib
import tempfile
import uuid

from proxy_workbench.base.held import patiently
from . import ios_profile, share
from .share_page import SharePage
from ..nodes.model import UnblockError
from ..servers.ikev2 import PLATFORMS


MAX_PROFILE_BYTES = 1024 * 1024
_ALLOWED_PAYLOADS = frozenset({
    'com.apple.vpn.managed',
    'com.apple.security.root',
    'com.apple.security.pkcs12',
})
_ALLOWED_ACTIONS = frozenset({'Connect', 'Disconnect', 'EvaluateConnection', 'Ignore'})
_ALLOWED_INTERFACES = frozenset({'WiFi', 'Cellular', 'Ethernet'})
_BOOL_INT_KEYS = (
    'IncludeAllNetworks', 'ExcludeLocalNetworks', 'EnablePFS',
    'DisableMOBIKE', 'DisableRedirect', 'EnableCertificateRevocationCheck', 'OnDemandEnabled',
)


def _resolve_device(plan, device):
    return plan.device(device) if type(device) is str else plan.device(device.name)


def build_profile(plan, device, *, always=True, all_traffic=True, except_wifi=(), title=None) -> bytes:
    """Build an Apple IKEv2 `.mobileconfig` for one device in `plan`."""
    dev = _resolve_device(plan, device)
    authority = plan.ca_certificate if plan.cert_mode == 'ca' else None
    label = title or f'VPN {plan.remote_address} ({dev.name})'
    body = ios_profile.ikev2_profile(
        plan.remote_address,
        remote_id=plan.remote_id,
        username=dev.username,
        password=dev.password,
        authority=authority,
        always=always,
        all_traffic=all_traffic,
        except_wifi=except_wifi,
        title=label,
    )
    if not plan.modern:
        return body
    doc = plistlib.loads(body)
    ike = doc['PayloadContent'][-1]['IKEv2']
    for name in ('IKESecurityAssociationParameters', 'ChildSecurityAssociationParameters'):
        ike[name].update(IntegrityAlgorithm='SHA2-384', DiffieHellmanGroup=20)
    return plistlib.dumps(doc)


def profile_file(plan, device, *, always=True, all_traffic=True, except_wifi=(), title=None) -> share.File:
    """Return a `share.File` ready for `SharePage` with Safari's `.mobileconfig` MIME type."""
    dev = _resolve_device(plan, device)
    body = build_profile(plan, dev, always=always, all_traffic=all_traffic, except_wifi=except_wifi, title=title)
    return ios_profile.as_file(body, f'vpn-{plan.remote_address}-{dev.name}')


def save_profile(path, body: bytes) -> Path:
    """Write a `.mobileconfig` atomically with owner-only (0600) permissions."""
    target = Path(path)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.ikev2-', suffix='.mobileconfig', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        patiently(lambda: os.replace(temp, target))
    except BaseException:
        with suppress(OSError):
            patiently(lambda: os.unlink(temp))
        raise
    return target


def _require(ok, detail):
    if not ok:
        raise UnblockError('invalid_profile', detail)


def _is_nonempty_str(value):
    return type(value) is str and bool(value.strip())


def _is_uuid(value):
    if type(value) is not str:
        return False
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False


def _is_flag(value):
    return type(value) is int and value in (0, 1)


def _check_sa(params, label):
    _require(type(params) is dict, f'{label}_not_dict')
    _require(params.get('EncryptionAlgorithm') == 'AES-256-GCM', f'{label}_encryption')
    integrity = params.get('IntegrityAlgorithm')
    _require(integrity in ('SHA2-384', 'SHA2-256'), f'{label}_integrity')
    group = params.get('DiffieHellmanGroup')
    groups = (20, 31) if integrity == 'SHA2-384' else (19,)
    _require(type(group) is int and group in groups, f'{label}_dh_group')
    life = params.get('LifeTimeInMinutes')
    _require(type(life) is int and 10 <= life <= 1440, f'{label}_lifetime')
    return integrity


def _check_on_demand(rules):
    _require(type(rules) is list and len(rules) >= 1, 'on_demand_rules')
    for rule in rules:
        _require(type(rule) is dict, 'on_demand_rule')
        action = rule.get('Action')
        _require(type(action) is str and action in _ALLOWED_ACTIONS, 'on_demand_action')
        iface = rule.get('InterfaceTypeMatch')
        if iface is not None:
            _require(type(iface) is str and iface in _ALLOWED_INTERFACES, 'on_demand_interface')
        ssids = rule.get('SSIDMatch')
        if ssids is not None:
            _require(
                type(ssids) is list and len(ssids) >= 1
                and all(type(s) is str and 1 <= len(s.encode('utf-8')) <= 32 for s in ssids),
                'on_demand_ssid',
            )


def _check_root_cert(data):
    from cryptography import x509

    _require(type(data) is bytes and len(data) > 0, 'root_cert_type')
    try:
        cert = x509.load_der_x509_certificate(data)
        bc = cert.extensions.get_extension_for_class(x509.BasicConstraints).value
    except Exception:
        raise UnblockError('invalid_profile', 'root_cert_invalid') from None
    _require(bool(bc.ca), 'root_cert_not_ca')


def validate_profile(body: bytes) -> dict:
    """Validate an XML `.mobileconfig` IKEv2 profile against Apple's published schema.

    Raises `UnblockError('invalid_profile', detail)` on any violation.
    Returns a safe summary without passwords or private keys.
    """
    _require(type(body) is bytes and 0 < len(body) <= MAX_PROFILE_BYTES, 'profile_size')
    try:
        doc = plistlib.loads(body, fmt=plistlib.FMT_XML)
    except Exception:
        raise UnblockError('invalid_profile', 'invalid_plist') from None

    _require(type(doc) is dict, 'root_not_dict')
    _require(doc.get('PayloadType') == 'Configuration', 'root_payload_type')
    _require(doc.get('PayloadVersion') == 1 and type(doc.get('PayloadVersion')) is int, 'root_version')
    _require(_is_nonempty_str(doc.get('PayloadIdentifier')), 'root_identifier')
    _require(_is_uuid(doc.get('PayloadUUID')), 'root_uuid')
    _require(_is_nonempty_str(doc.get('PayloadDisplayName')), 'root_display_name')

    content = doc.get('PayloadContent')
    _require(type(content) is list and len(content) >= 1, 'payload_content')

    seen_uuids = {doc['PayloadUUID'].upper()}
    seen_ids = {doc['PayloadIdentifier']}
    vpn_payloads = []
    p12_uuids = set()
    root_ca_count = 0

    for item in content:
        _require(type(item) is dict, 'payload_not_dict')
        ptype = item.get('PayloadType')
        _require(type(ptype) is str and ptype in _ALLOWED_PAYLOADS, 'payload_type')
        _require(item.get('PayloadVersion') == 1 and type(item.get('PayloadVersion')) is int, 'payload_version')
        pid = item.get('PayloadIdentifier')
        puuid = item.get('PayloadUUID')
        _require(_is_nonempty_str(pid) and pid not in seen_ids, 'payload_identifier')
        _require(_is_uuid(puuid) and puuid.upper() not in seen_uuids, 'payload_uuid')
        _require(_is_nonempty_str(item.get('PayloadDisplayName')), 'payload_display_name')
        seen_ids.add(pid)
        seen_uuids.add(puuid.upper())

        if ptype == 'com.apple.vpn.managed':
            vpn_payloads.append(item)
        elif ptype == 'com.apple.security.pkcs12':
            _require(type(item.get('PayloadContent')) is bytes and len(item['PayloadContent']) > 0, 'pkcs12_content')
            p12_uuids.add(puuid.upper())
        elif ptype == 'com.apple.security.root':
            _check_root_cert(item.get('PayloadContent'))
            root_ca_count += 1

    _require(len(vpn_payloads) == 1, 'vpn_payload_count')
    vpn = vpn_payloads[0]
    _require(vpn.get('VPNType') == 'IKEv2', 'vpn_type')
    _require(_is_nonempty_str(vpn.get('UserDefinedName')), 'vpn_name')

    ike = vpn.get('IKEv2')
    _require(type(ike) is dict, 'ikev2_missing')
    _require(_is_nonempty_str(ike.get('RemoteAddress')), 'remote_address')
    _require(_is_nonempty_str(ike.get('RemoteIdentifier')), 'remote_identifier')

    _require(type(ike.get('LocalIdentifier')) is str, 'local_identifier')
    auth = ike.get('AuthenticationMethod')
    _require(auth in ('None', 'SharedSecret', 'Certificate'), 'auth_method')
    if auth == 'None':
        _require(_is_flag(ike.get('ExtendedAuthEnabled')) and bool(ike.get('ExtendedAuthEnabled')), 'eap_disabled')
        _require(_is_nonempty_str(ike.get('AuthName')), 'auth_name')
        _require(_is_nonempty_str(ike.get('AuthPassword')), 'auth_password')
    elif auth == 'SharedSecret':
        _require(_is_nonempty_str(ike.get('SharedSecret')), 'shared_secret')
    else:
        cert_uuid = ike.get('PayloadCertificateUUID')
        _require(_is_uuid(cert_uuid) and cert_uuid.upper() in p12_uuids, 'certificate_uuid')

    for key in _BOOL_INT_KEYS:
        if key in ike:
            _require(_is_flag(ike[key]), f'flag_{key}')

    _require(ike.get('EnablePFS') == 1, 'pfs_disabled')
    ike_hash = _check_sa(ike.get('IKESecurityAssociationParameters'), 'ike_sa')
    child_hash = _check_sa(ike.get('ChildSecurityAssociationParameters'), 'child_sa')
    _require(ike_hash == child_hash, 'sa_mismatch')

    on_demand = bool(ike.get('OnDemandEnabled'))
    if on_demand:
        _check_on_demand(ike.get('OnDemandRules'))

    return dict(
        identifier=doc['PayloadIdentifier'],
        display_name=doc['PayloadDisplayName'],
        remote_address=ike['RemoteAddress'],
        remote_identifier=ike['RemoteIdentifier'],
        auth_method=auth,
        all_traffic=bool(ike.get('IncludeAllNetworks')),
        exclude_local=bool(ike.get('ExcludeLocalNetworks')),
        on_demand=on_demand,
        has_root_ca=root_ca_count > 0,
        payload_count=len(content),
    )


def install_steps(platform='iphone', *, trusted=False, has_ca=False) -> list:
    """Installation steps for iPhone, iPad, Mac or Apple TV."""
    if type(platform) is not str or platform.lower() not in PLATFORMS:
        raise UnblockError('invalid_platform')
    plat = platform.lower()
    if plat in ('iphone', 'ipad'):
        return ios_profile.profile_steps('ikev2', trusted=trusted)
    if plat == 'mac':
        return [
            dict(do='open_file', file_type='mobileconfig'),
            dict(do='open_settings', path=['system_settings', 'general', 'device_management']),
            dict(do='install_profile', unsigned=not has_ca, passcode=True),
            dict(do='turn_on_vpn', path=['system_settings', 'vpn']),
            dict(do='check'),
            dict(do='remove', path=['system_settings', 'general', 'device_management']),
        ]
    # Apple TV has no Safari browser; profiles are installed via Apple Configurator or MDM URL.
    return [
        dict(do='install_via_configurator', tool='apple_configurator'),
        dict(do='open_settings', path=['settings', 'general', 'privacy_security', 'profiles']),
        dict(do='install_profile', unsigned=not has_ca, passcode=False),
        dict(do='turn_on_vpn', path=['settings', 'general', 'network', 'vpn']),
        dict(do='check'),
        dict(do='remove', path=['settings', 'general', 'privacy_security', 'profiles']),
    ]


def share_page(plan, device, *, minutes=10, always=True, all_traffic=True, except_wifi=(),
               title=None, **page_options) -> SharePage:
    """Return a short-lived local Wi-Fi `SharePage` serving this device's `.mobileconfig`."""
    dev = _resolve_device(plan, device)
    file = profile_file(plan, dev, always=always, all_traffic=all_traffic, except_wifi=except_wifi, title=title)
    label = title or f'VPN {plan.remote_address} ({dev.name})'
    return SharePage(files=[file], minutes=minutes, title=label, profile_kind='ikev2', **page_options)
