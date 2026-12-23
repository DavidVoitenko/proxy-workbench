"""Private offline device exports. Only compatibility() is public metadata."""
from __future__ import annotations

import base64
import binascii
import ipaddress
import json

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import route_policy
from .. import core as vpn_core, sensitive as vpn_sensitive
from ..exits import Exit, Trust, VpnError


_SCHEMES = ('http', 'https', 'socks5', 'socks5h')
_GROUP = 'Personal'


def _genuine(item):
    # An Exit is frozen, but object.__setattr__ can still swap its entry or
    # source after approval. The identity must match the current endpoint/login.
    if type(item) is not Exit or item.trust is not Trust.OWN:
        raise VpnError('unapproved_exit')
    try:
        original = Exit(item.entry, item.source)
        if item.udp is not None:
            original.confirmed(udp=item.udp)  # Reject impossible or non-boolean evidence.
        same = original.id == item.id
    except VpnError:
        same = False
    if not same:
        raise VpnError('unapproved_exit')


def _selection(exits):
    """The whole group in caller order, or a fixed refusal for the whole group."""
    if type(exits) not in (tuple, list) or not 1 <= len(exits) <= personal.MAX_ROWS:
        raise VpnError('invalid_pool')
    pool, seen = tuple(exits), set()
    for item in pool:
        _genuine(item)
        if item.id in seen:
            raise VpnError('duplicate_exit')
        seen.add(item.id)
    return pool


def _approved(exits):
    # The caller binds ownership to a current access revision. Never promote
    # raw URIs, dictionaries, or imported exits while preparing an export.
    pool = _selection(exits)
    if any(item.entry.endpoint.scheme not in _SCHEMES for item in pool):
        raise VpnError('invalid_exit')
    return sorted(pool, key=lambda item: item.id)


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


def _destination_rules(document):
    """Only exact qualified DNS names have matching semantics in both clients."""
    try:
        if type(document) is not dict:
            raise ValueError
        rules = route_policy.Policy(document).rules
        for name, action in rules:
            if (type(name) is not str or name.startswith('*.') or type(action) is not str
                    or vpn_sensitive._name(name) != name):
                raise ValueError
        return rules
    except (ValueError, TypeError, RecursionError):
        raise VpnError('invalid_policy') from None


def _profile_pool(exits, destination_policy, allowed_ports):
    from .policy_review import valid_ports

    pool = _approved(exits)
    if allowed_ports is not None and (
            destination_policy is None or any(item.entry.endpoint.scheme != 'https' for item in pool)
            or type(allowed_ports) is not tuple or not allowed_ports or not valid_ports(allowed_ports)):
        raise VpnError('invalid_policy')
    return pool


def render_sing_box(exits, *, include_credentials=False, confirm=False, version=None,
                    destination_policy=None, allowed_ports=None) -> vpn_core.PrivateConfig:
    """Return a deterministic selector and routes for an owner's device."""
    _check_consent(include_credentials, confirm)
    document = _document(_profile_pool(exits, destination_policy, allowed_ports), include_credentials)
    if destination_policy is not None:
        # Keep the unconditional UDP rejection first. A supplied empty
        # policy is a deny-all policy, unlike an absent policy.
        route = document['route']
        del route['final']
        for name, action in _destination_rules(destination_policy):
            rule = (dict(domain=[name], action='route', outbound=_GROUP) if action == 'allow'
                    else dict(domain=[name], action='reject'))
            if action == 'allow' and allowed_ports is not None:
                rule.update(network='tcp', port=list(allowed_ports))
            route['rules'].append(rule)
        route['rules'].append(dict(action='reject'))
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


def render_clash(exits, *, include_credentials=False, confirm=False, destination_policy=None,
                 allowed_ports=None) -> vpn_core.PrivateConfig:
    """Portable YAML-compatible JSON. No controller, inbound or automatic health URL."""
    _check_consent(include_credentials, confirm)
    pool = _profile_pool(exits, destination_policy, allowed_ports)
    members = vpn_core._proxies(pool, include_credentials=include_credentials)
    group = dict(name=_GROUP, type='select', proxies=[proxy['name'] for proxy in members])
    rules = ['NETWORK,UDP,REJECT']
    if destination_policy is None:
        rules.append('MATCH,' + _GROUP)
    else:
        for name, action in _destination_rules(destination_policy):
            if action == 'allow' and allowed_ports is not None:
                rules.extend(f'AND,((NETWORK,TCP),(DOMAIN,{name}),(DST-PORT,{port})),{_GROUP}'
                             for port in allowed_ports)
                continue
            target = _GROUP if action == 'allow' else 'REJECT'
            rules.append(f'DOMAIN,{name},{target}')
        rules.append('MATCH,REJECT')
    return vpn_core._encode({'mode':'rule','allow-lan':False,'ipv6':False,'proxies':members,
                             'proxy-groups':[group], 'rules':rules})


def render_base64(exits, *, include_credentials=False, confirm=False) -> vpn_core.PrivateConfig:
    """Encode the same authorized URI list. Base64 is readable, not encryption."""
    data = render_links(exits, include_credentials=include_credentials, confirm=confirm)
    return vpn_core.PrivateConfig(base64.b64encode(data.to_bytes()) + b'\n')


RENDERERS = {'links':render_links, 'sing-box':render_sing_box, 'clash':render_clash, 'base64':render_base64}
FILENAMES = {'links':'personal-device.txt','sing-box':'personal-device.json',
             'clash':'personal-device.yaml','base64':'personal-device-base64.txt'}


_INCLUDED = ('ready', 'credentials_omitted')
_SKIP_CODES = frozenset(('invalid_exit', 'incompatible_target'))
_PARSE_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError, binascii.Error,
                 personal.PersonalError)


def _expected(kind, item, include_credentials):
    """What a device should receive for one access under this credential decision."""
    entry = item.entry
    endpoint = entry.endpoint
    scheme = endpoint.scheme
    if kind in ('sing-box', 'clash') and scheme == 'socks5h':
        scheme = 'socks5'  # Neither profile can express where DNS is resolved.
    auth = (entry.username, entry.password) if include_credentials and entry.username is not None else (None, None)
    return (scheme, endpoint.host, endpoint.port, *auth)


def _records(kind, data, pool, destination_policy=None, *, allowed_ports=None):
    """Parse generated bytes back into (scheme, host, port, user, password) rows."""
    if destination_policy is not None:
        from .policy_review import verify
        if not verify(data, kind, destination_policy, allowed_ports=allowed_ports):
            raise ValueError
    if kind == 'base64':
        data, kind = base64.b64decode(data.strip(), validate=True), 'links'
    rows = []
    if kind == 'links':
        text = data.decode('utf-8')
        if not text.endswith('\n'):
            raise ValueError
        for line in text[:-1].split('\n'):
            entry = personal.parse_entry(line)
            endpoint = entry.endpoint
            rows.append((endpoint.scheme, endpoint.host, endpoint.port, entry.username, entry.password))
        return rows
    document = json.loads(data)
    # A correct set of endpoints is insufficient if a manual choice by
    # tag can select a different access. Both renderers sort by exit ID.
    tags = ['exit-' + item.id for item in pool]
    if kind == 'sing-box':
        selector, *members = document['outbounds']
        if ([row['tag'] for row in members] != tags
                or selector != dict(type='selector', tag=_GROUP, outbounds=tags, default=tags[0])
                or (destination_policy is None and
                    document['route'] != dict(final=_GROUP, rules=[dict(network='udp', action='reject')]))):
            raise ValueError
        for row in members:
            tls = row.get('tls')
            if row['type'] == 'http' and 'tls' not in row:
                scheme = 'http'
            elif (row['type'] == 'http' and type(tls) is dict and tls['enabled'] is True
                  and tls['insecure'] is False and tls['server_name'] == row['server']
                  and len(tls) == 3):
                scheme = 'https'
            elif row['type'] == 'socks' and row['version'] == '5' and 'tls' not in row:
                scheme = 'socks5'
            else:
                raise ValueError
            rows.append((scheme, row['server'], row['server_port'], row.get('username'), row.get('password')))
        return rows
    if kind == 'clash':
        members = document['proxies']
        if ([row['name'] for row in members] != tags
                or document['proxy-groups'] != [dict(name=_GROUP, type='select', proxies=tags)]
                or document['mode'] != 'rule' or (destination_policy is None and
                    document['rules'] != ['NETWORK,UDP,REJECT', 'MATCH,' + _GROUP])):
            raise ValueError
        for row in members:
            # This renderer never overrides the certificate name.
            if 'sni' in row or 'servername' in row:
                raise ValueError
            if row['type'] == 'http' and row['tls'] is False and 'skip-cert-verify' not in row:
                scheme = 'http'
            elif row['type'] == 'http' and row['tls'] is True and row['skip-cert-verify'] is False:
                scheme = 'https'
            elif row['type'] == 'socks5' and row['udp'] is False:
                scheme = 'socks5'
            else:
                raise ValueError
            rows.append((scheme, row['server'], row['port'], row.get('username'), row.get('password')))
        return rows
    raise ValueError


def verify_restricted_profile(kind, data, exits, include_credentials, document, *, allowed_ports=None):
    """Match the actual exit identities, ports, credentials and policy after rendering."""
    ordered = _profile_pool(exits, document, allowed_ports)
    expected = [_expected(kind, item, include_credentials) for item in ordered]
    try:
        if document is not None and _records(kind, data, ordered, document, allowed_ports=allowed_ports) == expected:
            return
    except _PARSE_ERRORS:
        pass
    raise VpnError('invalid_policy')


def _transfer(kind, pool, include_credentials, confirm, version, destination_policy=None, *, allowed_ports=None):
    """Run the real renderer per access and for the group. Counts and positions only."""
    if allowed_ports is not None and destination_policy is None:
        raise VpnError('invalid_policy')
    if destination_policy is not None and kind not in ('sing-box', 'clash'):
        return dict(export='refused', refusal='unsupported_policy', included=0, skipped=len(pool),
                    credentials_omitted=0, identical=0, reasons={'unsupported_policy': len(pool)},
                    positions={'unsupported_policy': list(range(len(pool)))})
    render = RENDERERS[kind]
    options = dict(include_credentials=include_credentials, confirm=confirm)
    if destination_policy is not None:
        options['destination_policy'] = route_policy.Policy(destination_policy).document()
    if allowed_ports is not None:
        options['allowed_ports'] = allowed_ports
    if kind == 'sing-box':
        options['version'] = version
    outcomes, delivered = {}, []
    for position, item in enumerate(pool):
        expected = _expected(kind, item, include_credentials)
        try:
            data = render([item], **options).to_bytes()
        except VpnError as error:
            code = error.code if error.code in _SKIP_CODES else 'render_failed'
        except (ValueError, TypeError):
            code = 'render_failed'
        else:
            try:
                records = _records(kind, data, (item,), destination_policy, allowed_ports=allowed_ports)
                code = 'ready' if records == [expected] else 'render_mismatch'
            except _PARSE_ERRORS:
                code = 'render_mismatch'
        if code == 'ready' and item.entry.username is not None and not include_credentials:
            code = 'credentials_omitted'  # Present, but cannot authenticate by itself.
        if code in _INCLUDED:
            delivered.append(expected)
        outcomes.setdefault(code, []).append(position)
    skipped = len(pool) - len(delivered)
    # Existing policy: one unusable access refuses the whole file, never a partial
    # or empty one. The group render must also contain exactly the delivered rows.
    ordered = sorted(pool, key=lambda item: item.id)
    try:
        data = render(list(pool), **options).to_bytes()
    except VpnError as error:
        refusal = error.code
    except (ValueError, TypeError):
        refusal = 'render_failed'
    else:
        try:
            expected_rows = [_expected(kind, item, include_credentials) for item in ordered]
            complete = _records(kind, data, ordered, destination_policy, allowed_ports=allowed_ports) == expected_rows
        except _PARSE_ERRORS:
            complete = False
        refusal = 'render_mismatch' if not complete else 'incomplete_export' if skipped else None
    return dict(export='ready' if refusal is None else 'refused', refusal=refusal,
                included=len(delivered), skipped=skipped,
                credentials_omitted=len(outcomes.get('credentials_omitted', ())),
                identical=len(delivered) - len(set(delivered)),
                reasons={code: len(rows) for code, rows in sorted(outcomes.items()) if code not in _INCLUDED},
                positions={code: rows for code, rows in sorted(outcomes.items())})


def udp_policy():
    """Only these profiles install a reject rule, verified in _records."""
    return {kind: 'blocked' if kind in ('clash', 'sing-box') else 'unspecified' for kind in RENDERERS}


def render_udp_selection(exits, kind, *, destination_policy=None, include_credentials=False, confirm=False,
                         service=None, local_port=None, confirm_local=False):
    """Separate, one-shot export. Do not register this as a subscription renderer."""
    _check_consent(include_credentials, confirm)
    if confirm_local is not (local_port is not None):
        raise VpnError('confirmation_required')
    if local_port is not None and (service is None or type(local_port) is not int
                                   or not 49152 <= local_port <= 65535):
        raise VpnError('invalid_target')
    pool = _approved(exits)
    if any(item.udp is not True or item.entry.endpoint.scheme not in ('socks5', 'socks5h') for item in pool):
        raise VpnError('udp_unavailable')
    if kind in ('links', 'base64') and destination_policy is None and service is None:
        return RENDERERS[kind](pool, include_credentials=include_credentials, confirm=confirm)
    if kind != 'clash' or (destination_policy is None) == (service is None):
        raise VpnError('invalid_policy')
    if service is not None:
        if (len(pool) != 1 or type(service) is not tuple or len(service) != 2 or type(service[0]) is not str
                or type(service[1]) is not int or not 1024 <= service[1] <= 65535):
            raise VpnError('invalid_target')
        try:
            if str(ipaddress.IPv4Address(service[0])) != service[0]:
                raise ValueError
        except ValueError:
            raise VpnError('invalid_target') from None
        destinations = ()
    else:
        destinations = tuple(_destination_rules(destination_policy))
        if not any(action == 'allow' for _, action in destinations):
            raise VpnError('invalid_policy')
    # Scope the one opt-in UDP profile to exact destinations. No selector
    # default for other traffic, TCP fallback or direct routes.
    members = vpn_core._proxies(pool, include_credentials=include_credentials)
    for member in members:
        member['udp'] = True
    rules = ['NETWORK,TCP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve']
    if service:
        # The input comes only from Measurements.service after a live probe.
        host, port = service
        rules.append(f'AND,((NETWORK,UDP),(IP-CIDR,{host}/32,no-resolve),(DST-PORT,{port})),{_GROUP}')
    for name, action in destinations:
        if action == 'allow':
            rules.append(f'AND,((NETWORK,UDP),(DOMAIN,{name})),{_GROUP}')
        else:
            rules.append(f'DOMAIN,{name},REJECT')
    rules.append('MATCH,REJECT')
    group = dict(name=_GROUP, type='select', proxies=[row['name'] for row in members])
    document = {'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'proxies': members,
                'proxy-groups': [group], 'rules': rules}
    if local_port is not None:
        from proxy_workbench.base.browser_origin import public_ipv4
        try:
            address = public_ipv4(service[0])
        except ValueError:
            raise VpnError('invalid_target') from None
        # No client-supplied forwarding target. The same service bound to
        # the owner's live UDP measurement and destination rule is used.
        document['listeners'] = [dict(name='wb-service', type='tunnel', listen='127.0.0.1',
                                      port=local_port, network=['udp'], target=f'{address}:{service[1]}')]
    return vpn_core._encode(document)


def _transport(pool, formats):
    """Report input intent separately from what a client actually does."""
    remote = [i for i, item in enumerate(pool) if item.entry.endpoint.scheme == 'socks5h']
    markers = {}
    udp = udp_policy()
    for kind, info in formats.items():
        if info['export'] != 'ready':
            markers[kind] = 'refused'
            udp[kind] = 'refused'
        elif not remote:
            markers[kind] = 'not_requested'
        else:
            markers[kind] = 'retained' if kind in ('links', 'base64') else 'not_encoded'
    # A working test on one exit does not override the generated profile.
    checks = ['passed' if item.udp is True else 'failed' if item.udp is False else 'untested' for item in pool]
    return dict(socks5h=remote, socks5h_marker=markers, udp_policy=udp, udp_checks=checks,
                proxy_hostnames=[i for i, item in enumerate(pool) if item.entry.endpoint.is_hostname],
                proxy_dns='unknown', http_connect='unknown', tls_handshake='unknown')


def _recheck(pool, recheck):
    """Refuse if the approval was relocked, rotated or substituted meanwhile."""
    try:
        current = recheck()
        same = (type(current) in (list, tuple) and len(current) == len(pool)
                and all(type(now) is Exit and now.id == then.id and now.source is then.source
                        and now.entry == then.entry and now.udp is then.udp for now, then in zip(current, pool)))
    except Exception:
        same = False
    if not same:
        raise VpnError('approval_expired')


def compatibility(exits, *, version=None, include_credentials=None, confirm=False, recheck=None,
                  destination_policy=None) -> dict:
    """Offline checks only. No connection, command, address or credential in the result.

    Without include_credentials: static structure summary. With a boolean
    decision: what each supported format would really carry for each access.
    """
    ordered = _selection(exits)
    if destination_policy is not None:
        _destination_rules(destination_policy)
        if include_credentials is None:
            raise VpnError('invalid_policy')
    if include_credentials is None:
        pool = _approved(ordered)
        schemes = sorted({item.entry.endpoint.scheme for item in pool})
        valid = _structure_ok(_document(pool, False), version)
        report = dict(operation='device_compatibility', count=len(pool), schemes=schemes,
                      credentials_required=any(item.entry.username is not None for item in pool),
                      sing_box_structure='ok' if valid else 'incompatible_target',
                      client_import='unknown', dns='unknown', udp='unknown', ipv6='unknown')
    else:
        _check_consent(include_credentials, confirm)
        pool = ordered
        report = dict(operation='device_transfer', count=len(pool),
                      schemes=sorted({item.entry.endpoint.scheme for item in pool}),
                      credentials='included' if include_credentials else 'omitted',
                      credentials_required=any(item.entry.username is not None for item in pool),
                      formats={kind: _transfer(kind, pool, include_credentials, confirm, version, destination_policy)
                               for kind in RENDERERS},
                      device_tested=False, client_import='unknown', dns='unknown', udp='unknown', ipv6='unknown')
        report['transport'] = _transport(pool, report['formats'])
    if recheck is not None:
        _recheck(ordered, recheck)
    return report
