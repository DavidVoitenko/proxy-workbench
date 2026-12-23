"""Write a ZeroOmega schema 2 backup for a confirmed, local HTTP gateway."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.sites import integrity


MAX_BYTES = 1024 * 1024
_MAX_PROFILES = 256
_BUILTINS = {'direct', 'system'}
_PROXY_FIELDS = {'proxyForHttp', 'proxyForHttps', 'proxyForFtp', 'fallbackProxy'}
_DEFAULTS = {
    'schemaVersion': 2,
    '-startupProfileName': '',
    '-quickSwitchProfiles': [],
    '-enableQuickSwitch': False,
    '-refreshOnProfileChange': True,
    '-revertProxyChanges': True,
    '-confirmDeletion': True,
    '-showInspectMenu': True,
    '-addConditionsToBottom': False,
    '-showResultProfileOnActionBadgeText': False,
    '-showExternalProfile': True,
    '-downloadInterval': 0,
}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo an unrecognized value, URI, credential or file name.
        raise ValueError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench omega-profile', allow_abbrev=False,
                     description='Write a ZeroOmega backup with one fixed 127.0.0.1 HTTP gateway. '
                                 'Restoring this file replaces extension settings. Make a backup first.')
    parser.add_argument('--port', required=True, action='append', metavar='PORT',
                        help='port of your running local gateway')
    parser.add_argument('--output', required=True, action='append', metavar='FILE', help='new local .bak file')
    parser.add_argument('--base-backup', action='append', metavar='FILE',
                        help='preserve a trusted local schema 2 .bak without auth, scripts or subscriptions')
    parser.add_argument('--profile-name', action='append', metavar='NAME',
                        help='new profile label, up to 64 characters (default Workbench)')
    parser.add_argument('--on-conflict', action='append', choices=('fail', 'rename'),
                        help='when adding to a backup, fail (default) or append a number to the new name')
    parser.add_argument('--confirm-local', action='store_true',
                        help='I confirmed this port belongs to my own running HTTP gateway')
    return parser


def _valid_name(name):
    return (isinstance(name, str) and 1 <= len(name) <= 64 and name[0].isalnum()
            and name == name.rstrip() and re.fullmatch(r'[\w .-]+', name)
            and name.casefold() not in _BUILTINS and not backup_guard.contains_credential(name))


def _valid_proxy(proxy):
    if (not isinstance(proxy, dict) or set(proxy) != {'scheme', 'host', 'port'}
            or proxy['scheme'] not in ('http', 'https', 'socks4', 'socks5')
            or type(proxy['port']) is not int or not 1 <= proxy['port'] <= 65535):
        return False
    host = proxy['host']
    if not isinstance(host, str) or not 1 <= len(host) <= 253 or '%' in host:
        return False
    if ':' in host:
        ipaddress.IPv6Address(host[1:-1] if host.startswith('[') and host.endswith(']') else host)
        return True
    return all(re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', label)
               for label in host.split('.'))


def _condition(value, kind):
    return (isinstance(value, dict) and set(value) == {'conditionType', 'pattern'}
            and value['conditionType'] == kind and isinstance(value['pattern'], str)
            and (value['pattern'] == '<local>' or re.fullmatch(r'[a-zA-Z0-9.*?_:\[\]-]{1,255}', value['pattern'])))


def _valid_profile(profile, name, fixed):
    common = {'name', 'profileType', 'color', 'revision'}
    if (not isinstance(profile, dict) or profile.get('name') != name or not _valid_name(name)
            or not re.fullmatch(r'#[a-fA-F0-9]{6}', profile.get('color', '#000000'))
            or not re.fullmatch(r'[a-fA-F0-9]{1,16}', profile.get('revision', '0'))):
        return False
    if profile.get('profileType') == 'FixedProfile':
        endpoints = _PROXY_FIELDS.intersection(profile)
        bypass = profile.get('bypassList', [])
        return (set(profile) <= common | _PROXY_FIELDS | {'bypassList'}
                and endpoints and all(_valid_proxy(profile[key]) for key in endpoints)
                and isinstance(bypass, list) and len(bypass) <= 1024
                and all(_condition(item, 'BypassCondition') for item in bypass))
    if profile.get('profileType') == 'SwitchProfile':
        # Only direct or fixed destinations. No nested switches, cycles or dangling references.
        rules = profile.get('rules')
        return (set(profile) <= common | {'defaultProfileName', 'rules'}
                and profile.get('defaultProfileName') in fixed
                and isinstance(rules, list) and len(rules) <= 1024
                and all(isinstance(rule, dict) and set(rule) == {'profileName', 'condition'}
                        and rule['profileName'] in fixed and _condition(rule['condition'], 'HostWildcardCondition')
                        for rule in rules))
    return False


def _validate_options(options):
    if (not isinstance(options, dict) or len(options) < 2
            or type(options.get('schemaVersion')) is not int or options['schemaVersion'] != 2):
        raise ValueError
    profiles = {key[1:]: value for key, value in options.items() if key.startswith('+')}
    if len(profiles) >= _MAX_PROFILES or len({name.casefold() for name in profiles}) != len(profiles):
        raise ValueError
    fixed = {'direct'} | {name for name, profile in profiles.items()
                          if isinstance(profile, dict) and profile.get('profileType') == 'FixedProfile'}
    names = _BUILTINS.union(profiles)
    for key, value in options.items():
        if key.startswith('+'):
            if not _valid_profile(value, key[1:], fixed):
                raise ValueError
        elif key == '-startupProfileName':
            if value != '' and value not in names:
                raise ValueError
        elif key == '-quickSwitchProfiles':
            if not isinstance(value, list) or len(value) > len(names) or any(item not in names for item in value):
                raise ValueError
        elif key in ('-downloadInterval', '-showConditionTypes'):
            if type(value) is not int or not 0 <= value <= 2**31 - 1:
                raise ValueError
        elif type(_DEFAULTS.get(key)) is bool or key in ('-monitorWebRequests', '-exportLegacyRuleList'):
            if type(value) is not bool:
                raise ValueError
        elif key != 'schemaVersion':
            raise ValueError
    if backup_guard.contains_credential(options):
        raise ValueError


def _bak_path(value):
    # Reject Windows alternate data streams and device names as well as UNC paths.
    path = Path(value)
    if os.name == 'nt':
        for part in path.parts[1 if path.anchor else 0:]:
            reserved = os.path.isreserved(part) if hasattr(os.path, 'isreserved') else Path(part).is_reserved()
            if ':' in part or reserved:
                return False
    return path.suffix.lower() == '.bak'


def _read_backup(source):
    try:
        if not _bak_path(source):
            raise ValueError
        path = corporate_bundle.local_path(source)
        before = path.lstat()
        if before.st_nlink != 1 or getattr(before, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError
        raw = integrity.read_reference(path, MAX_BYTES, stable=True)
        after = path.lstat()
        if not os.path.samestat(before, after) or before.st_ctime_ns != after.st_ctime_ns:
            raise ValueError
        return _parse_backup(raw)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError('invalid_or_unsupported_backup') from None


def _parse_backup(raw):
    try:
        if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES:
            raise ValueError
        options = json.loads(raw.decode('utf-8'), object_pairs_hook=backup_guard.unique_members)
        _validate_options(options)
        return options
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError('invalid_or_unsupported_backup') from None


def merge_backup(raw, name, port):
    """Preview the next free label using bytes only, never a path from the desktop API."""
    _validate_gateway(port, name)
    return _add_profile(port, name, _parse_backup(raw), 'rename')


def _validate_gateway(port, name):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid_port')
    if not _valid_name(name):
        raise ValueError('invalid_profile_name')


def _export(port, confirm_local, name, base, conflict):
    if confirm_local is not True:
        raise ValueError('confirmation_required')
    _validate_gateway(port, name)
    options = dict(_DEFAULTS) if base is None else _read_backup(base)
    data, suffix, _ = _add_profile(port, name, options, conflict)
    return data, suffix


def _add_profile(port, name, options, conflict):
    used = {key[1:].casefold() for key in options if key.startswith('+')}
    suffix = None
    if name.casefold() in used:
        if conflict != 'rename':
            raise ValueError('profile_exists: choose another --profile-name or use --on-conflict rename')
        suffix = 2
        while f'{name} {suffix}'.casefold() in used:
            suffix += 1
        name = f'{name} {suffix}'
        if not _valid_name(name):
            raise ValueError('invalid_profile_name')
    options['+' + name] = dict(
        name=name, profileType='FixedProfile', color='#99ccee',
        fallbackProxy=dict(scheme='http', host='127.0.0.1', port=port),
        bypassList=[dict(conditionType='BypassCondition', pattern=host)
                    for host in ('127.0.0.1', '::1', 'localhost')])
    # Options.parseOptions detects plain JSON by the very first character.
    data = json.dumps(options, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(data) > MAX_BYTES:
        raise ValueError('result_too_large')
    return data, suffix, len(used)


def render(port, *, confirm_local=False):
    """No browser access, network probes or external profile data."""
    return _export(port, confirm_local, 'Workbench', None, 'fail')[0]


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if (any(values and len(values) != 1 for values in (
                args.port, args.output, args.base_backup, args.profile_name, args.on_conflict))
                or (args.on_conflict and not args.base_backup)):
            raise ValueError('invalid_arguments')
        if not re.fullmatch('[1-9][0-9]{0,4}', args.port[0]):
            raise ValueError('invalid_port')
        if args.base_backup and not _bak_path(args.output[0]):
            raise ValueError('output_unavailable')
        data, suffix = _export(int(args.port[0]), args.confirm_local, (args.profile_name or ['Workbench'])[0],
                               args.base_backup[0] if args.base_backup else None, (args.on_conflict or ['fail'])[0])
    except ValueError as exc:
        error = str(exc)
    else:
        try:
            corporate_bundle.publish_private_file(args.output[0], data)
        except FileExistsError:
            error = 'output_exists'
        except (OSError, ValueError, NotImplementedError):
            error = 'output_unavailable'
        else:
            if suffix is not None:
                print(f'Added numeric suffix {suffix} to the new profile name.')
            print('ZeroOmega backup saved. Restore replaces extension settings. Make a backup first.')
            return 0
    print(error, file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
