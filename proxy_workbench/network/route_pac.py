"""Client routes to explicitly approved local group ports or owner domains."""
from __future__ import annotations

from contextlib import closing
import hashlib
import http.client
import ipaddress
import json
import re
import string

from proxy_workbench.base import local_files as corporate_bundle, route_policy as routes
from .corporate import pac
from proxy_workbench.vpn import sensitive as vpn_sensitive
from proxy_workbench.integrations.workload_proxy import FORBIDDEN_HOSTS

# Same discard endpoint as formats.pac([]). PAC has no portable REJECT directive.
_BLOCK = 'PROXY 127.0.0.1:9'


_LAN = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
_RESERVED = {'localhost', 'localhost6', 'ip6-localhost', 'ip6-loopback', 'cluster', 'wpad', 'isatap', 'imds'}


def _local_device(pattern):
    """Only exact device identifiers. No implicit bypass for a subnet or suffix."""
    if isinstance(pattern, ipaddress.IPv4Address):
        return pattern.packed[-1] not in (0, 255) and any(pattern in network for network in _LAN)
    if not isinstance(pattern, str):
        return False
    label, _, suffix = pattern.partition('.')
    return (suffix in ('local', 'lan', 'home.arpa') and label[:1].isalpha()
            and not label.startswith('xn--') and label not in _RESERVED and label not in FORBIDDEN_HOSTS
            and pattern not in FORBIDDEN_HOSTS and not vpn_sensitive.covers_builtin(pattern))


def _rules(raw):
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=routes.unique_fields)
        if (type(doc) is not dict or set(doc) != {'schema', 'rules'}
                or type(doc['schema']) is not int or doc['schema'] != 1
                or type(doc['rules']) is not list or len(doc['rules']) > routes.MAX_RULES):
            raise ValueError
        rules = []
        devices = set()
        for row in doc['rules']:
            if type(row) is not dict:
                raise ValueError
            action = row.get('action')
            fields = {'match', 'action', 'group'} if action == 'group' else {'match', 'action'}
            if set(row) != fields or action not in ('block', 'direct', 'local-direct', 'group'):
                raise ValueError
            group = row.get('group')
            if action == 'group' and (type(group) is not str or not re.fullmatch('[a-f0-9]{16}', group)):
                raise ValueError
            pattern = routes._pattern(row['match'])
            if action in ('local-direct', 'block') and _local_device(pattern):
                if action == 'local-direct':
                    if str(pattern) in devices:
                        raise ValueError
                    devices.add(str(pattern))
                rules.append((str(pattern), action, None))
                continue
            if action == 'local-direct' or not isinstance(pattern, str):
                raise ValueError
            name = pattern.removeprefix('*.')
            if (not pac._public_service_name(name) or vpn_sensitive._name(name) != name
                    or action == 'direct' and pattern != name
                    or action != 'block' and vpn_sensitive.covers_builtin(pattern)
                    or pattern != name and any(host.endswith('.' + name) for host in FORBIDDEN_HOSTS)):
                raise ValueError
            rules.append((pattern, action, group))
        return rules
    except (ValueError, RecursionError):
        raise ValueError('invalid_client_policy') from None


def _approvals(rules, approved_group, approved_direct, approved_local):
    direct = {pattern for pattern, action, _ in rules if action == 'direct'}
    approved = approved_direct or []
    if len(approved) != len(direct) or set(approved) != direct:
        raise ValueError('direct_approval_required')
    devices = {pattern for pattern, action, _ in rules if action == 'local-direct'}
    approved_local = approved_local or []
    if len(approved_local) != len(devices) or set(approved_local) != devices:
        raise ValueError('local_approval_required')
    ports = {}
    for pair in approved_group or []:
        match = re.fullmatch('([a-f0-9]{16}):([1-9][0-9]{0,4})', pair)
        if not match or match[1] in ports or not 1 <= int(match[2]) <= 65535 or int(match[2]) == 9:
            raise ValueError('invalid_group_approval')
        ports[match[1]] = int(match[2])
    if set(ports) != {key for _, _, key in rules if key}:
        raise ValueError('group_approval_required')
    return ports


def _groups(data, ports, manager=None):
    if not ports and data is None:
        return {}, []
    from proxy_workbench.gateway import browser_groups

    folder, groups = browser_groups._snapshot(routes._local_data(data))
    if any(group['port'] == 9 for group in groups.values()):
        raise ValueError('discard_port_conflict')
    selected = {}
    revisions = []
    for key, port in sorted(ports.items()):
        group = groups.get(key)
        if not group or group['port'] != port:
            raise ValueError('group_port_mismatch')
        if manager is not None and not manager.route_binding(key):
            raise ValueError('group_not_running_or_mismatch')
        selected[key] = group
        revisions.append(browser_groups._selection(folder, group, manager))
    return selected, revisions


def _running(group):
    """Use only the listener's relative status route. Never send a target or credentials."""
    try:
        with closing(http.client.HTTPConnection('127.0.0.1', group['port'], timeout=2)) as conn:
            conn.request('GET', '/status')
            with conn.getresponse() as response:
                if response.status != 200 or response.headers.get_content_type() != 'application/json':
                    raise ValueError
                raw = response.read(routes.MAX_BYTES + 1)
        if len(raw) > routes.MAX_BYTES:
            raise ValueError
        status = json.loads(raw.decode(), object_pairs_hook=routes.unique_fields)
        if (status['binding']['pool_id'] != (group['pool_id'] or group['id'])
                or status['binding']['policy'] != {}
                or type(status['available']) is not int or type(status['proxies']) is not int
                or not 0 <= status['available'] <= status['proxies']):
            raise ValueError
    except (http.client.HTTPException, OSError, TypeError, KeyError, ValueError, RecursionError):
        raise ValueError('group_not_running_or_mismatch') from None


def _test(name):
    literal = json.dumps(name)
    if name.startswith('*.'):
        return f'shExpMatch(host, {literal})'
    return f'host === {literal}'


def _compile(rules, ports):
    lines = ['function FindProxyForURL(url, host) {']
    # Browser hosts are normally lowercase. A mixed-case exact denial must
    # never fall through into a broader, case-sensitive suffix permission.
    if any(pattern.startswith('*.') and action == 'group' for pattern, action, _ in rules):
        lines.extend(f'  if (shExpMatch(host, "*{letter}*")) return "{_BLOCK}";'
                     for letter in string.ascii_uppercase)
    first = len(lines) + 1
    for pattern, action, key in rules:
        condition = _test(pattern) + ' || ' + _test(pattern + '.')
        directive = 'DIRECT' if action in ('direct', 'local-direct') else _BLOCK
        if action == 'group':
            directive = f'PROXY 127.0.0.1:{ports[key]}'
        lines.append(f'  if ({condition}) return "{directive}";')
    lines.extend([f'  return "{_BLOCK}";', '}', ''])
    source = '\n'.join(lines)
    content = source.encode('ascii')
    if len(content) > pac.MAX_PAC_BYTES:
        raise ValueError('pac_too_large')
    digest = hashlib.sha256(content).hexdigest()
    program = pac._Parser(pac._tokenize(source, digest), digest).parse()
    pac._validate_program(program, digest)
    return content, digest, program, first


def _publish(path, content):
    try:
        corporate_bundle.publish_private_file(path, content)
    except FileExistsError:
        raise ValueError('output_exists') from None
    except (ValueError, OSError, NotImplementedError):
        raise ValueError('invalid_output') from None


def create_local(args):
    if not args.out.is_absolute() or args.out.suffix.lower() != '.json':
        raise ValueError('local_json_required')
    rows = [dict(match=host, action='local-direct') for host in args.host]
    rules = _rules(json.dumps(dict(schema=1, rules=rows)).encode())
    # Check parser limits before publishing a file intended for to-pac.
    _compile(rules, {})
    canonical = [dict(match=pattern, action=action) for pattern, action, _ in rules]
    content = (json.dumps(dict(schema=1, rules=canonical), indent=2) + '\n').encode()
    _publish(args.out, content)
    return dict(saved=True, rule_count=len(rules), policy_sha256=hashlib.sha256(content).hexdigest())


def convert(args):
    if (args.out is None) != (args.confirm is None):
        raise ValueError('output_and_confirmation_required')
    raw = pac._read_local_bytes(args.file, 'policy', limit=routes.MAX_BYTES)
    result, content = _review(raw, args.target, args.data, args.approved_group, args.approved_direct,
                              args.approved_local, confirm=args.confirm, out=args.out)
    if args.out is not None:
        _publish(args.out, content)
    return dict(result, saved=args.out is not None)


def _decision(host, rules, ports, groups, compiled):
    digest, program, first = compiled
    # Explain the serialized PAC using the local restricted parser. No JS VM.
    _, line, _ = pac._evaluate(program, '', host, digest)
    index = line - first
    decision = dict(action='block', rule=None, reason='default_block')
    if 0 <= index < len(rules):
        _, action, key = rules[index]
        decision.update(action=action, rule=index + 1, reason='matched')
        if action == 'local-direct':
            decision.update(action='direct', reason='approved_local')
        if key:
            saved = groups[key].get('route_policy')
            policy = routes.Policy(saved) if saved is not None else None
            check = routes.dry_run(policy, host, public_gateway=True)
            del check['host']
            decision.update(group=key, port=ports[key], group_policy=check)
    return decision


def _review(raw, target, data, approved_group, approved_direct, approved_local, *,
            confirm=None, out=None, manager=None, routing=False):
    """Compile and check the same bytes and local status for CLI and Desktop."""
    try:
        host = str(routes._target(target))
    except ValueError:
        raise ValueError('invalid_target') from None
    rules = _rules(raw)
    ports = _approvals(rules, approved_group, approved_direct, approved_local)
    groups, revisions = _groups(data, ports, manager)
    content, digest, program, first = _compile(rules, ports)
    compiled = digest, program, first
    decision = _decision(host, rules, ports, groups, compiled)

    approval = [hashlib.sha256(raw).hexdigest(), digest, revisions]
    if manager is not None:
        # A Desktop preview also pins the test address and the listener instance.
        approval.append(target)
    token = hashlib.sha256(json.dumps(approval, sort_keys=True).encode()).hexdigest()
    if confirm is not None and confirm != token:
        raise ValueError('confirmation_mismatch')
    if out is not None and (not out.is_absolute() or out.suffix.lower() != '.pac'):
        raise ValueError('local_pac_required')
    if not routing:
        for group in groups.values():
            _running(group)
    if groups and revisions != _groups(data, ports, manager)[1]:
        raise ValueError('confirmation_mismatch')
    result = dict(decision=decision, rule_count=len(rules), groups=len(groups), confirm=token,
                  pac_sha256=digest)
    if routing:
        # The Desktop router checks the actual in-process listener and TCP pair.
        return result, (rules, ports, groups, compiled)
    return result, content


def desktop(manager, payload):
    """No client-supplied paths. Only release PAC bytes after a confirmed review."""
    action = payload['action']
    fields = {'action', 'id', 'policy'}
    if action != 'pac-validate':
        fields.update(('target', 'approved_group', 'approved_direct', 'approved_local'))
    routing = action in ('router-preview', 'router-start')
    if routing:
        fields.update(('approved_address', 'own_targets'))
    if action in ('pac-export', 'router-start'):
        fields.add('confirm')
    if set(payload) != fields or not isinstance(payload['policy'], str):
        raise ValueError('invalid_client_policy')
    raw = payload['policy'].encode('utf-8')
    if len(raw) > routes.MAX_BYTES:
        raise ValueError('invalid_client_policy')
    if action == 'pac-validate':
        rules = [dict(match=name, action=mode, **({'group': key} if key else {}))
                 for name, mode, key in _rules(raw)]
        return dict(policy=dict(schema=1, rules=rules))
    for key in ('approved_group', 'approved_direct', 'approved_local'):
        values = payload[key]
        if (type(values) is not list or len(values) > routes.MAX_RULES
                or not all(isinstance(value, str) for value in values)):
            raise ValueError('invalid_client_policy')
    if 'confirm' in fields and not isinstance(payload['confirm'], str):
        raise ValueError('confirmation_mismatch')
    result, content = _review(raw, payload['target'], manager.data, payload['approved_group'],
                              payload['approved_direct'], payload['approved_local'],
                              confirm=None if routing else payload.get('confirm'), manager=manager,
                              routing=routing)
    if routing:
        from . import route_listener
        return route_listener.review(manager, payload, result, content)
    if action == 'pac-export':
        result['pac'] = content.decode('ascii')
    return result
