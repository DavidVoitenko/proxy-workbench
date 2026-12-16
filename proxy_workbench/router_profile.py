"""Offline, size-bounded OpenClash candidate from a reviewed Workbench Clash export."""
from __future__ import annotations

import argparse
import json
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


def _prepare(content, max_exits, max_bytes, credentials, *, priority=None):
    doc = _review(content)
    rows = doc['proxies']
    source_count = len(rows)
    if not credentials:
        for row in rows:
            row.pop('username', None)
            row.pop('password', None)
    if 'proxy-groups' in doc:
        group = doc['proxy-groups'][0]
        # A file alone has no quality evidence, so the CLI retains its
        # original prefix. The desk can supply a rank for this exact set.
        order = group['proxies'] if priority is None else priority
        if len(order) != source_count or set(order) != set(group['proxies']):
            raise VpnError('invalid_profile')
        for count in range(min(max_exits, source_count), 0, -1):
            keep = set(order[:count])
            # The profile verifier requires canonical ID order, even when
            # the choice of which members to retain is based on quality.
            doc['proxies'] = [row for row in rows if row['name'] in keep]
            group['proxies'] = [row['name'] for row in doc['proxies']]
            raw = vpn_core._encode(doc).to_bytes()
            if len(raw) <= max_bytes:
                break
        else:
            raise VpnError('profile_too_large')
    else:
        # All members are referenced by exact domain rules. No reassignment.
        raw = vpn_core._encode(doc).to_bytes()
        if len(rows) > max_exits or len(raw) > max_bytes:
            raise VpnError('pinned_routes_exceed_limit')
    if _review(raw) != doc:
        raise VpnError('invalid_profile')
    rows = doc['proxies']
    return raw, dict(exits=len(rows), source_exits=source_count, bytes=len(raw),
                     credentials=any('username' in row for row in rows))


def export_selection(pool, approved, *, max_exits, max_bytes, include_credentials,
                     confirm_credentials, document=None, country_plan=None):
    """Render under the desk lock using this request's existing approval."""
    from .vpn_personal import _selection
    from .vpn_subscription import render_profile

    if (type(max_exits) is not int or not 1 <= max_exits <= MAX_SELECTION or
            type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BYTES):
        raise VpnError('invalid_limit')
    if (type(include_credentials) is not bool or type(confirm_credentials) is not bool or
            include_credentials != confirm_credentials):
        raise VpnError('confirmation_required')

    priority = None
    tags = []
    if country_plan is not None:
        if len(approved) > max_exits:
            raise VpnError('pinned_routes_exceed_limit')
        content = country_plan.render(pool, 'clash', document, include_credentials, confirm_credentials)
    else:
        exits = tuple(pool.resolve())
        content = render_profile(exits, 'clash', include_credentials, confirm_credentials, document)
        if len(exits) > 1 and (len(exits) > max_exits or len(content) > max_bytes):
            ranked = pool.rank(approved, limit=len(approved))
            tags = ['exit-' + item.id for item in exits]
            by_key = dict(zip(_selection(approved), tags, strict=True))
            priority = [by_key[key] for key in _selection(ranked)]
    raw, report = _prepare(content, max_exits, max_bytes, include_credentials, priority=priority)
    if country_plan is not None:
        country_plan.check(pool)
    else:
        if document is not None and not device_policy_review.verify(raw, 'clash', document):
            raise VpnError('invalid_policy')
        if tuple(pool.resolve()) != exits:
            raise VpnError('approval_expired')
    omitted = set(priority[report['exits']:]) if priority is not None else set()
    report['omitted_positions'] = [i for i, tag in enumerate(tags) if tag in omitted]
    return dict(filename='openclash.yaml', content=raw.decode('utf-8'), report=report)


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
        corporate_bundle.publish_private_file(args.output, content)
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
