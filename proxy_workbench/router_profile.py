"""Offline, size-bounded OpenClash candidate from a reviewed Workbench Clash export."""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
import sys

from . import corporate_bundle, device_policy_review, personal, route_policy, vpn_core, vpn_distribution, vpn_sensitive
from .vpn_exits import VpnError
from .vpn_personal import MAX_SELECTION


DEFAULT_EXITS = 8
DEFAULT_BYTES = 64 * 1024
MAX_BYTES = 256 * 1024
_FIELDS = {'mode', 'allow-lan', 'ipv6', 'proxies', 'rules'}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can include an untrusted argument or filename in its diagnostic.
        raise VpnError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench router-profile', allow_abbrev=False,
                     description='Limit an approved local Workbench Clash export for OpenClash. No network or router access.')
    parser.add_argument('--input', required=True, metavar='FILE', help='reviewed Workbench Clash JSON/YAML file')
    parser.add_argument('--output', required=True, metavar='FILE', help='new private destination, never overwritten')
    parser.add_argument('--max-exits', type=int, default=DEFAULT_EXITS, help='1–30 exits, default 8')
    parser.add_argument('--max-bytes', type=int, default=DEFAULT_BYTES, help='output byte cap, default 65536')
    parser.add_argument('--confirm-owner', action='store_true', help='I reviewed and own all exits in this file')
    parser.add_argument('--include-credentials', action='store_true', help='keep credentials already in the input')
    parser.add_argument('--confirm-credentials', action='store_true', help='I accept writing plaintext credentials')
    return parser


def _review(content):
    """Allow only the manual selector or the exact site-to-exit renderer's shape."""
    try:
        doc = json.loads(content.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(doc) is not dict or set(doc) not in (_FIELDS, _FIELDS | {'proxy-groups'})
                or doc['mode'] != 'rule' or doc['allow-lan'] is not False or doc['ipv6'] is not False):
            raise ValueError
        tags = device_policy_review._members(doc['proxies'], clash=True)
        rules = doc['rules']
        if (type(rules) is not list or not 2 <= len(rules) <= route_policy.MAX_RULES + 2
                or rules[0] != 'NETWORK,UDP,REJECT'):
            raise ValueError
        if 'proxy-groups' in doc:
            if doc['proxy-groups'] != [dict(name='Personal', type='select', proxies=tags)]:
                raise ValueError
            if rules != ['NETWORK,UDP,REJECT', 'MATCH,Personal']:
                policy = dict(schema=1, rules=[dict(match=host, action=action)
                                              for host, action in device_policy_review._clash(doc)])
                if not device_policy_review.verify(content, 'clash', policy):
                    raise ValueError
        else:
            if rules[-1] != 'MATCH,REJECT' or len(tags) > MAX_SELECTION:
                raise ValueError
            used, names = set(), set()
            for rule in rules[1:-1]:
                kind, domain, name = rule.split(',')
                if kind != 'DOMAIN' or domain != vpn_sensitive._name(domain) or domain in names:
                    raise ValueError
                used.add(name)
                names.add(domain)
            if used != set(tags):
                raise ValueError
        return doc
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError,
            OverflowError, personal.PersonalError):
        raise VpnError('invalid_profile') from None


def _prepare(content, max_exits, max_bytes, credentials):
    doc = _review(content)
    rows = doc['proxies']
    source_count = len(rows)
    if not credentials:
        for row in rows:
            row.pop('username', None)
            row.pop('password', None)
    if 'proxy-groups' in doc:
        # Keep a prefix, including the original default. Workbench's tags
        # are identity-sorted and never represent a performance ranking.
        del rows[max_exits:]
        group = doc['proxy-groups'][0]
        while rows:
            group['proxies'] = [row['name'] for row in rows]
            raw = vpn_core._encode(doc).to_bytes()
            if len(raw) <= max_bytes:
                break
            rows.pop()
        else:
            raise VpnError('profile_too_large')
    else:
        # All members are referenced by exact domain rules. No reassignment.
        raw = vpn_core._encode(doc).to_bytes()
        if len(rows) > max_exits or len(raw) > max_bytes:
            raise VpnError('pinned_routes_exceed_limit')
    if _review(raw) != doc:
        raise VpnError('invalid_profile')
    return raw, dict(exits=len(rows), source_exits=source_count, bytes=len(raw),
                     credentials=any('username' in row for row in rows))


def _publish(target, content):
    """Publish a complete owner-only sibling without overwriting an existing file."""
    parent = target.parent
    before = parent.lstat()
    with corporate_bundle._directory(parent) as fd:
        if fd is not None and not os.path.samestat(before, os.fstat(fd)):
            raise ValueError
        name = '.pwb-router-' + os.urandom(16).hex()
        stage = name if fd is not None else parent / name
        created = {}
        try:
            corporate_bundle._write(fd, stage, content, created)
            info = os.stat(stage, dir_fd=fd, follow_symlinks=False)
            if (not os.path.samestat(info, created[stage]) or info.st_nlink != 1 or info.st_size != len(content)
                    or not os.path.samestat(before, corporate_bundle.local_path(target).parent.lstat())):
                raise ValueError
            corporate_bundle._publish(fd, stage, target.name if fd is not None else target)
        except BaseException:
            if stage in created:
                with suppress(OSError):
                    if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(stage, dir_fd=fd)
            raise


def _export(args):
    if not args.confirm_owner or args.include_credentials != args.confirm_credentials:
        raise VpnError('confirmation_required')
    if not (1 <= args.max_exits <= MAX_SELECTION and 1 <= args.max_bytes <= MAX_BYTES):
        raise VpnError('invalid_limit')
    try:
        source = corporate_bundle.local_path(args.input)
        with vpn_distribution._read(source, private=args.include_credentials) as (stream, info):
            if not 0 < info.st_size <= device_policy_review._MAX_BYTES:
                raise VpnError('invalid_profile')
            content = stream.read(info.st_size + 1)
            if len(content) != info.st_size:
                raise ValueError
    except (OSError, ValueError):
        raise VpnError('input_unavailable') from None
    content, report = _prepare(content, args.max_exits, args.max_bytes, args.include_credentials)
    try:
        _publish(corporate_bundle.local_path(args.output), content)
    except FileExistsError:
        raise VpnError('output_exists') from None
    except (OSError, ValueError, NotImplementedError):
        raise VpnError('output_unavailable') from None
    return report


def main(argv=None):
    try:
        report = _export(_parser().parse_args(argv))
    except VpnError as exc:
        print(json.dumps(dict(ok=False, code=exc.code)), file=sys.stderr)
        return 2
    print(json.dumps(dict(ok=True, **report)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
