"""Ordered, local destination checks for a single group port. No DNS or direct route."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


MAX_RULES = 256
MAX_BYTES = 128 * 1024
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_AUTHORITY = re.compile(r'(\[[^\[\]]+\]|[^:\[\]]+)(?::([0-9]{1,5}))?')


def unique_fields(pairs):
    """JSON parsers normally keep the last duplicate, including duplicate actions."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_field')
        result[key] = value
    return result


def _host(text):
    if (not isinstance(text, str) or not text.isascii() or not 1 <= len(text) <= 254
            or '%' in text):
        raise ValueError('invalid_target')
    text = text.lower().removesuffix('.')
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        labels = text.split('.')
        # Numeric, octal and hex shorthand may be parsed as an IP by the next hop.
        if (len(text) > 253 or not all(_LABEL.fullmatch(label) for label in labels)
                or re.fullmatch(r'(?:[0-9]+|0x[0-9a-f]+)', labels[-1])):
            raise ValueError('invalid_target') from None
        return text
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        raise ValueError('invalid_target')
    return address


def _authority(text, default_port):
    match = _AUTHORITY.fullmatch(text)
    if not match:
        raise ValueError('invalid_target')
    name, number = match.groups()
    bracketed = name.startswith('[')
    host = _host(name[1:-1] if bracketed else name)
    port = int(number) if number is not None else default_port
    if bracketed != isinstance(host, ipaddress.IPv6Address) or not 1 <= port <= 65535:
        raise ValueError('invalid_target')
    return host, port


def _target(text):
    if (not isinstance(text, str) or not 1 <= len(text) <= 4096
            or any(c.isspace() or ord(c) < 32 or c in '\\?#@' for c in text)):
        raise ValueError('invalid_target')
    if '://' in text:
        parts = urlsplit(text)
        if parts.scheme not in ('http', 'https'):
            raise ValueError('invalid_target')
        return _authority(parts.netloc, 443 if parts.scheme == 'https' else 80)[0]
    if text.count(':') > 1 and not text.startswith('['):
        return _host(text)
    return _authority(text, 80)[0]


def _pattern(text):
    if not isinstance(text, str) or not text.isascii() or not 1 <= len(text) <= 256:
        raise ValueError('invalid_policy')
    if '/' in text:
        literal, _, prefix = text.partition('/')
        if not re.fullmatch(r'0|[1-9][0-9]{0,2}', prefix) or isinstance(_host(literal), str):
            raise ValueError('invalid_policy')
        return ipaddress.ip_network(text, strict=True)
    if text.startswith('*.'):
        suffix = _host(text[2:])
        if not isinstance(suffix, str) or '.' not in suffix:
            raise ValueError('invalid_policy')
        return '*.' + suffix
    return _host(text)


def http_endpoints(authority, fields, host, port, default_port):
    """Parse both visible destinations before a policy can discard either name."""
    target = _authority(authority, default_port)
    if target != (_host(host), port):
        raise ValueError('invalid_target')
    headers = [line.partition(b':')[2].strip(b' \t').decode('ascii')
               for name, line in fields if name == b'host']
    if len(headers) > 1:
        raise ValueError('invalid_target')
    return target, _authority(headers[0], default_port) if headers else None


def http_target(authority, fields, host, port, default_port):
    """Require the destination, parsed endpoint and forwarded Host to agree."""
    target, header = http_endpoints(authority, fields, host, port, default_port)
    if header is not None and header != target:
        raise ValueError('invalid_target')
    return target[0]


class Policy:
    """A missing policy is handled by the group manager. An empty policy blocks all."""

    def __init__(self, value):
        try:
            if isinstance(value, str):
                if len(value.encode('utf-8')) > MAX_BYTES:
                    raise ValueError
                value = json.loads(value, object_pairs_hook=unique_fields)
            if (not isinstance(value, dict) or set(value) != {'schema', 'rules'}
                    or type(value['schema']) is not int or value['schema'] != 1
                    or not isinstance(value['rules'], list) or len(value['rules']) > MAX_RULES):
                raise ValueError
            rules = []
            for item in value['rules']:
                if (not isinstance(item, dict) or set(item) != {'match', 'action'}
                        or item['action'] not in ('allow', 'block')):
                    raise ValueError
                rules.append((_pattern(item['match']), item['action']))
            self.rules = tuple(rules)
        except (ValueError, RecursionError):
            raise ValueError('invalid_policy') from None

    def document(self):
        return dict(schema=1, rules=[dict(match=str(pattern), action=action) for pattern, action in self.rules])

    def _decide(self, host):
        for index, (pattern, action) in enumerate(self.rules, 1):
            if isinstance(pattern, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
                matches = not isinstance(host, str) and host in pattern
            elif isinstance(pattern, str) and pattern.startswith('*.'):
                matches = isinstance(host, str) and host.endswith(pattern[1:])
            else:
                matches = host == pattern
            if matches:
                return dict(host=str(host), action=action, rule=index, reason='matched')
        return dict(host=str(host), action='block', rule=None, reason='default_block')

    def allows(self, host, port):
        try:
            return 1 <= port <= 65535 and self._decide(_host(host))['action'] == 'allow'
        except ValueError:
            return False

    def allows_http(self, authority, fields, host, port, default_port):
        """Refuse ambiguous routing between the request target and forwarded Host field."""
        try:
            target = http_target(authority, fields, host, port, default_port)
            return self._decide(target)['action'] == 'allow'
        except ValueError:
            return False


def requires_personal_exit(host):
    """Check a client-supplied name only. An IP is not evidence of a domain."""
    from . import vpn_sensitive
    if isinstance(host, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
        return False
    try:
        # SOCKS5 can hand us an already decoded IDNA name. Normalize it by
        # the same route as the outgoing request before comparing suffixes.
        canonical = _host(host.encode('idna').decode('ascii') if not host.isascii() else host)
    except (UnicodeError, ValueError, AttributeError):
        return True
    return isinstance(canonical, str) and vpn_sensitive.matches(canonical)


def dry_run(policy, target, *, public_gateway=False):
    try:
        host = _target(target)
    except ValueError:
        raise ValueError('invalid_target') from None
    if public_gateway and requires_personal_exit(host):
        return dict(host=str(host), action='block', rule=None, reason='personal_only')
    if policy is None:
        return dict(host=str(host), action='allow', rule=None, reason='unrestricted')
    return policy._decide(host)


def verify_policy_pin(raw, expected):
    if not isinstance(expected, str) or not re.fullmatch('[a-fA-F0-9]{64}', expected):
        raise ValueError('policy_pin_required')
    if hashlib.sha256(raw).hexdigest() != expected.lower():
        raise ValueError('policy_pin_mismatch')


def _read_file(path, confirm_policy_sha256=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError('invalid_file')
    with path.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('invalid_policy')
    if confirm_policy_sha256 is not None:
        verify_policy_pin(raw, confirm_policy_sha256)
    try:
        return Policy(raw.decode('utf-8'))
    except UnicodeError:
        raise ValueError('invalid_policy') from None


def _run(args):
    if args.command == 'from-pac':
        from .corporate_pac_policy import convert
        return convert(args)
    if args.command == 'validate':
        return dict(valid=True, rule_count=len(_read_file(args.file).rules))
    if args.command == 'dry-run' and args.file:
        if args.group or args.data:
            raise ValueError('choose_file_or_group')
        return dry_run(_read_file(args.file), args.target, public_gateway=True)
    if args.command == 'import' and args.confirm_policy_sha256 is not None:
        from .corporate_bundle import local_path
        try:
            args.file = local_path(args.file)
            args.data = local_path(args.data / 'gui-instance.lock').parent
        except ValueError:
            raise ValueError('invalid_file') from None
    if not args.data or not args.data.is_dir() or (args.command != 'list' and not args.group):
        raise ValueError('specify_data_and_group')
    from .group_ports import GroupPorts
    from .maintenance import exclusive_lock

    if args.command in ('import', 'clear'):
        # The GUI owns its manager, including listener state, for its entire
        # lifetime. Never let a second manager edit a live profile behind it.
        lock = args.data / 'gui-instance.lock'
        if lock.is_symlink():
            raise ValueError('invalid_file')
        policy = (_read_file(args.file, args.confirm_policy_sha256).document()
                  if args.command == 'import' else None)
        try:
            with exclusive_lock(lock):
                manager = GroupPorts(args.data)
                payload = dict(action='policy-clear', id=args.group)
                if policy is not None:
                    payload.update(action='policy-set', policy=policy)
                manager.action(payload)
        except RuntimeError:
            raise ValueError('gui_or_manager_busy') from None
        return dict(saved=True, rule_count=None if policy is None else len(policy['rules']))

    manager = GroupPorts(args.data)
    if args.command == 'list':
        return [{'id': row['id'], 'name': row['name'], 'port': row['port'], 'rule_count': row['rule_count']}
                for row in manager.status()['groups']]
    if args.command == 'dry-run':
        return manager.action(dict(action='policy-test', id=args.group, target=args.target))
    policy = manager.action(dict(action='policy-get', id=args.group))['policy']
    if policy is None:
        raise ValueError('no_policy')
    # Exclusive creation protects existing files, including the group config.
    with args.file.open('x', encoding='utf-8') as stream:
        json.dump(policy, stream, indent=2)
        stream.write('\n')
    return dict(exported=True, rule_count=len(policy['rules']))


class _RouteParser(argparse.ArgumentParser):
    def error(self, message):
        # Bad arguments can include credentials, PAC paths and target URLs.
        super().error('invalid arguments for route_policy')


def _parser():
    from .corporate_pac import _SingleValue

    parser = _RouteParser(description=__doc__, prog='proxy-workbench route-policy')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('list', 'validate', 'dry-run', 'import', 'export', 'clear'):
        command = commands.add_parser(name)
        if name != 'validate':
            command.add_argument('--data', type=Path, action=_SingleValue, required=name != 'dry-run')
        if name not in ('list', 'validate'):
            command.add_argument('--group', action=_SingleValue, required=name != 'dry-run', help='Group ID from list')
        if name in ('validate', 'import', 'export'):
            command.add_argument('file', type=Path)
        if name == 'import':
            command.add_argument('--confirm-policy-sha256', action=_SingleValue,
                                 help='Require the exact JSON bytes reviewed before import')
        if name == 'dry-run':
            command.add_argument('target', help='Host, IP address or HTTP(S) URL without credentials or query')
            command.add_argument('--file', type=Path, help='Test a JSON policy before importing it')
    command = commands.add_parser('from-pac', allow_abbrev=False,
                                  help='Preview destination rules only. The group still chooses its upstream.')
    command.add_argument('--pac', required=True, action=_SingleValue, help='Absolute local PAC path')
    command.add_argument('--confirm-sha256', required=True, action=_SingleValue, help='Approved PAC SHA-256')
    command.add_argument('--approved-proxy', required=True, action=_SingleValue,
                         help='One approved HTTP(S) proxy URI with port, checked against every return')
    command.add_argument('--urls-file', required=True, action=_SingleValue, help='Local list of your HTTP(S) URLs')
    command.add_argument('--save-destinations', action=_SingleValue, metavar='FILE',
                         help='Create new JSON with destination rules only. No upstream or group change.')
    command.add_argument('--confirm-policy-sha256', action=_SingleValue,
                         help='Required to save. Use policy_sha256 from the preview.')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result = _run(args)
    except (OSError, ValueError) as exc:
        error = 'file_error' if isinstance(exc, OSError) else str(exc)
        print(json.dumps(dict(error=error)), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
