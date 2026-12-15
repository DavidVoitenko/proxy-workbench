"""Private offline device exports. Only compatibility() is public metadata."""
from __future__ import annotations

import base64
from . import exportsvc, personal, vpn_core
from .vpn_exits import Exit, Trust, VpnError


_SCHEMES = ('http', 'https', 'socks5', 'socks5h')
_GROUP = 'Personal'


def _approved(exits):
    # The caller binds ownership to a current access revision. Never promote
    # raw URIs, dictionaries, or imported exits while preparing an export.
    if type(exits) not in (tuple, list) or not 1 <= len(exits) <= personal.MAX_ROWS:
        raise VpnError('invalid_pool')
    pool = {}
    for item in exits:
        if type(item) is not Exit or item.trust is not Trust.OWN:
            raise VpnError('unapproved_exit')
        if item.entry.endpoint.scheme not in _SCHEMES:
            raise VpnError('invalid_exit')
        if item.id in pool:
            raise VpnError('duplicate_exit')
        pool[item.id] = item
    return [pool[key] for key in sorted(pool)]


def _check_consent(include_credentials, confirm):
    if type(include_credentials) is not bool or type(confirm) is not bool or (include_credentials and not confirm):
        raise VpnError('confirmation_required')


def _outbound(item, include_credentials):
    entry = item.entry
    endpoint = entry.endpoint
    outbound = dict(tag='exit-' + item.id, server=endpoint.host, server_port=endpoint.port)
    if endpoint.scheme in ('http', 'https'):
        outbound.update(type='http')
        if endpoint.scheme == 'https':
            outbound['tls'] = dict(enabled=True, server_name=endpoint.host, insecure=False)
    else:
        # Both inputs use SOCKS v5. This field cannot attest where DNS runs.
        outbound.update(type='socks', version='5')
    if include_credentials and entry.username is not None:
        outbound.update(username=entry.username, password=entry.password)
    return outbound


def _document(pool, include_credentials):
    members = [_outbound(item, include_credentials) for item in pool]
    tags = [member['tag'] for member in members]
    selector = dict(type='selector', tag=_GROUP, outbounds=tags, default=tags[0])
    # A client fragment: no listener, controller, test URL or automatic refresh.
    return dict(outbounds=[selector, *members],
                route=dict(final=_GROUP, rules=[dict(network='udp', action='reject')]))


def _structure_ok(document, version):
    # The UDP reject uses rule actions. When the client is unknown check
    # only the minimum schema for this shape, without asserting client support.
    if version is not None and (type(version) is not str or len(version) > 32):
        return False
    baseline = '.'.join(map(str, exportsvc.SINGBOX_RULE_ACTIONS_FROM))
    target = exportsvc.singbox_target(baseline if version is None else version)
    return target.uses_rule_actions and exportsvc.check_singbox(document, target)[0]


def render_sing_box(exits, *, include_credentials=False, confirm=False, version=None) -> vpn_core.PrivateConfig:
    """Return a deterministic selector and routes for an owner's device."""
    _check_consent(include_credentials, confirm)
    document = _document(_approved(exits), include_credentials)
    if not _structure_ok(document, version):
        raise VpnError('incompatible_target')
    return vpn_core._encode(document)


def render_links(exits, *, include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """One canonical, percent-encoded private proxy URI per line."""
    _check_consent(include_credentials, confirm)
    lines = []
    for item in _approved(exits):
        entry = item.entry
        credentials = entry if include_credentials and entry.username is not None else None
        lines.append(entry.endpoint.url(credentials))
    return vpn_core.PrivateConfig(('\n'.join(lines) + '\n').encode('utf-8'))


def render_clash(exits, *, include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """Portable YAML-compatible JSON. No controller, inbound or automatic health URL."""
    _check_consent(include_credentials, confirm)
    members = vpn_core._proxies(_approved(exits), include_credentials=include_credentials)
    group = dict(name=_GROUP, type='select', proxies=[proxy['name'] for proxy in members])
    return vpn_core._encode({'mode':'rule','allow-lan':False,'ipv6':False,'proxies':members,
                             'proxy-groups':[group], 'rules':['NETWORK,UDP,REJECT', 'MATCH,' + _GROUP]})


def render_base64(exits, *, include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """Encode the same authorized URI list. Base64 is readable, not encryption."""
    data = render_links(exits, include_credentials=include_credentials, confirm=confirm)
    return vpn_core.PrivateConfig(base64.b64encode(data.to_bytes()) + b'\n')


RENDERERS = {'links':render_links, 'sing-box':render_sing_box, 'clash':render_clash, 'base64':render_base64}
FILENAMES = {'links':'personal-device.txt','sing-box':'personal-device.json',
             'clash':'personal-device.yaml','base64':'personal-device-base64.txt'}


def compatibility(exits, *, version=None) -> dict:
    """Static format checks only. No command execution or address-bearing diagnostics."""
    pool = _approved(exits)
    schemes = sorted({item.entry.endpoint.scheme for item in pool})
    valid = _structure_ok(_document(pool, False), version)
    return dict(operation='device_compatibility', count=len(pool), schemes=schemes,
                credentials_required=any(item.entry.username is not None for item in pool),
                sing_box_structure='ok' if valid else 'incompatible_target',
                client_import='unknown', dns='unknown', udp='unknown', ipv6='unknown')
