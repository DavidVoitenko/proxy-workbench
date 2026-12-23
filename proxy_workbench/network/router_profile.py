"""Prepare local router profiles or explicitly share a reviewed selection over private HTTPS."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from urllib.parse import quote

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from proxy_workbench.vpn.clients import policy_review as device_policy_review, devices as vpn_devices
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn import distribution as vpn_distribution, exits as vpn_exits, sensitive as vpn_sensitive
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.personal import MAX_SELECTION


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
                     description='Prepare a personal router export offline or serve a reviewed selection on private HTTPS.')
    parser.add_argument('--target', choices=('openclash', 'homeproxy', 'passwall2', 'podkop'), default='openclash')
    parser.add_argument('--input-format', choices=('clash', 'links'), default='clash',
                        help='Workbench personal export format. Links are accepted for all targets except OpenClash.')
    parser.add_argument('--input', required=True, metavar='FILE', help='reviewed Workbench personal export')
    parser.add_argument('--output', required=True, metavar='FILE', help='private destination, new unless refreshing')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--preview', action='store_true', help='review a one-time Passwall2 or Podkop export for 120 seconds')
    mode.add_argument('--save', action='store_true', help='save a confirmed Passwall2 or Podkop preview without refresh')
    mode.add_argument('--preview-refresh', action='store_true',
                      help='review a refresh approval for 120 seconds (OpenClash requires --personal-checks)')
    parser.add_argument('--confirm-preview', metavar='CODE',
                        help='confirm the preview with --save or --enable-refresh')
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument('--measurements', metavar='FILE', help='private local check results for ranked selection')
    checks.add_argument('--personal-checks', metavar='FILE',
                        help='follow personal.sqlite3 for approved password-free Clash profiles (OpenClash) or links')
    parser.add_argument('--check-client', nargs=3, action='append', metavar=('CLIENT@VERSION', 'PATH', 'SHA256'),
                        help='validate the Podkop outbound with a pinned local sing-box before writing')
    parser.add_argument('--confirm-client-check', action='store_true',
                        help='allow running the pinned client in network isolation for each pass')
    mode.add_argument('--enable-refresh', action='store_true',
                      help='approve a new local router file for refresh')
    mode.add_argument('--refresh', action='store_true',
                      help='update only the previously approved router file from disk')
    mode.add_argument('--revoke-refresh', action='store_true',
                      help='end local refresh approval without changing the router file')
    mode.add_argument('--serve-https', metavar='NEW_DIRECTORY',
                      help='share a previously approved personal selection, writing the private URL here')
    parser.add_argument('--confirm-router-ip', metavar='IPV4',
                        help='only this approved router may request the HTTPS subscription')
    parser.add_argument('--serve-seconds', type=int, metavar='SECONDS',
                        help='expire the private router URL after 30 to 86400 seconds')
    parser.add_argument('--watch', type=int, metavar='SECONDS',
                        help='with --refresh, repeat every 1–86400 seconds until stopped or refused')
    parser.add_argument('--max-exits', type=int, default=DEFAULT_EXITS,
                        help='1–30 exits, default 8. Podkop accepts one outbound per file.')
    parser.add_argument('--max-bytes', type=int, default=DEFAULT_BYTES, help='output byte cap, default 65536')
    parser.add_argument('--confirm-owner', action='store_true', help='I reviewed and own all exits in this file')
    parser.add_argument('--confirm-nodes-only', action='store_true',
                        help='For nodes only, I manage routing, DNS, UDP refusal and LAN/IPv6 policy separately')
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


def _clash_entry(row):
    """Read an already validated proxy. The tag must separately attest SOCKS DNS semantics."""
    scheme = 'https' if row.get('tls') else row['type']
    host = row['server']
    authority = f'[{host}]' if ':' in host else host
    endpoint = personal.parse_entry(f"{scheme}://{authority}:{row['port']}").endpoint
    return personal.Entry(endpoint, row.get('username'), row.get('password'))


def _node_entries(content, source_format, target):
    """Parse node inputs only. Never flatten a destination or application policy."""
    try:
        if source_format == 'links':
            lines = content.decode('utf-8').replace('\r\n', '\n').removesuffix('\n').split('\n')
            if not 1 <= len(lines) <= personal.MAX_ROWS:
                raise ValueError
            entries = []
            for line in lines:
                if line.startswith('socks4://'):
                    raise VpnError(f'{target}_scheme_unsupported')
                entry = personal.parse_entry(line)
                canonical = entry.endpoint.url(entry if entry.username is not None else None)
                if line != canonical:
                    raise ValueError
                entries.append(entry)
            return entries

        obj = json.loads(content.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(obj) is not dict or set(obj) != _FIELDS | {'proxy-groups'}
                or obj.get('rules') != ['NETWORK,UDP,REJECT', 'MATCH,Personal']):
            raise VpnError(f'{target}_policy_not_representable')
        doc = _review(content)
        entries = []
        for row in doc['proxies']:
            entry = _clash_entry(row)
            if entry.endpoint.scheme == 'socks5':
                # Clash serializes socks5h and socks5 identically. The original
                # ID includes the scheme and username. If we cannot reproduce
                # the plain SOCKS5 identity, never guess its DNS semantics.
                identity = vpn_exits.Exit(entry, vpn_exits.Source.IMPORT)
                if row['name'] != 'exit-' + identity.id:
                    raise VpnError(f'{target}_socks_dns_unproven')
            entries.append(entry)
        return entries
    except VpnError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, personal.PersonalError):
        raise VpnError('invalid_profile') from None


def _node_schemes(entries, target):
    if any(entry.endpoint.scheme == 'socks5h' for entry in entries):
        raise VpnError(f'{target}_remote_dns_unsupported')
    if any(entry.endpoint.scheme not in ('http', 'https', 'socks5') for entry in entries):
        raise VpnError(f'{target}_scheme_unsupported')


def _node_links(entries, max_exits, max_bytes, credentials, *, target='homeproxy'):
    """One explicit-port share link per line. Labels carry no source identifiers."""
    _node_schemes(entries, target)
    for entry in entries:
        endpoint = entry.endpoint
        if not endpoint.is_hostname:
            continue
        # LuCI rejects numeric names. HomeProxy's URL parser treats even
        # a numeric final label as IPv4, rewriting e.g. 127.1 to 127.0.0.1.
        if target == 'homeproxy' and re.fullmatch(r'[0-9]+|0x[0-9a-f]*', endpoint.host.rpartition('.')[2]):
            raise VpnError('homeproxy_ambiguous_address')
        if target == 'passwall2' and re.fullmatch(r'[0-9.]+', endpoint.host):
            raise VpnError('passwall2_ambiguous_address')
    return _render_node_links(entries, max_exits, max_bytes, credentials, target=target)


def _render_node_links(entries, max_exits, max_bytes, credentials, *, target):
    # Passwall2's manual importer discards this literal address.
    if target == 'passwall2' and any(entry.endpoint.host == '127.0.0.1' for entry in entries):
        raise VpnError('passwall2_address_unsupported')
    lines, seen, exposed = [], set(), False
    size = 0
    for pos, entry in enumerate(entries, 1):
        auth = entry if credentials and entry.username is not None else None
        url = entry.endpoint.url(auth)
        if target == 'passwall2' and entry.endpoint.scheme == 'https':
            # subscribe.lua defaults to accepting unverified certificates.
            url += '?allowinsecure=0'
        label = quote(f'PWB {pos:02d}', safe='')
        line = f'{url}#{label}\n'.encode('ascii')
        if len(lines) >= max_exits or size + len(line) > max_bytes:
            break
        # Do not silently merge two distinct accounts after omitting secrets.
        identity = entry.endpoint.canonical, auth.username if auth is not None else None
        if identity in seen:
            raise VpnError(f'{target}_duplicate_node')
        seen.add(identity)
        lines.append(line)
        size += len(line)
        exposed |= auth is not None
    if not lines:
        raise VpnError('profile_too_large')
    return b''.join(lines), dict(target=target, nodes_only=True, rules_exported=False,
                                 exits=len(lines), source_exits=len(entries), omitted=len(entries) - len(lines),
                                 bytes=size, credentials=exposed)


def _node_report(report, entries, order, max_exits, credentials):
    """Use the same zero-based positions in desktop and disk review receipts."""
    count = report['exits']
    included = order[:count]
    report['included_positions'] = included
    report['omitted_positions'] = sorted(order[count:])
    report['limit_reason'] = ('count' if count == max_exits else 'bytes') if report['omitted'] else None
    with_auth = sum(entries[i].username is not None for i in included)
    report['credentials_included'] = with_auth if credentials else 0
    report['credentials_omitted'] = 0 if credentials else with_auth
    report['policy_omissions'] = ['routing', 'dns', 'udp_rejection', 'lan', 'ipv6']


def _approved_nodes(pool, approved, max_exits, max_bytes, credentials, target):
    from . import router_profile_home
    from proxy_workbench.vpn.personal import _selection

    exits = tuple(pool.resolve())
    keys = _selection(approved)
    if len(exits) != len(keys):
        raise VpnError('approval_expired')
    # Keep the private desk's original schemes. In particular, never infer
    # SOCKS DNS behavior from a Clash rendering of the selection.
    ordered = vpn_devices._approved(exits)
    # Validate every candidate before reducing the list. Even a discarded
    # account must not collapse onto another one after password removal.
    entries = [item.entry for item in exits]
    if target == 'podkop':
        router_profile_home.validate_podkop(entries, credentials)
        max_exits = 1
        trim = True
    else:
        _, full = _node_links([item.entry for item in ordered], MAX_SELECTION, MAX_BYTES, credentials, target=target)
        trim = len(entries) > max_exits or full['bytes'] > max_bytes or full['omitted']
    selected = ordered
    if trim and len(ordered) > 1:
        ranking = _selection(pool.rank(approved, limit=len(approved)))
        if set(ranking) != set(keys):
            raise VpnError('approval_expired')
        by_key = dict(zip(keys, exits, strict=True))
        selected = [by_key[key] for key in ranking]
    if target == 'podkop':
        raw, report = router_profile_home.podkop(selected[0].entry, len(entries), max_bytes, credentials)
        filename = 'podkop.json'
    else:
        raw, report = _node_links([item.entry for item in selected], max_exits, max_bytes, credentials, target=target)
        filename = f'{target}-links.txt'
    if tuple(pool.resolve()) != exits:
        raise VpnError('approval_expired')
    positions = {item.id: i for i, item in enumerate(exits)}
    _node_report(report, entries, [positions[item.id] for item in selected], max_exits, credentials)
    return dict(filename=filename, content=raw.decode('utf-8'), report=report)


def export_selection(pool, approved, *, max_exits, max_bytes, include_credentials,
                     confirm_credentials, document=None, country_plan=None,
                     target='openclash', confirm_nodes_only=False):
    """Render under the desk lock using this request's existing approval."""
    from proxy_workbench.vpn.personal import _selection
    from proxy_workbench.vpn.sharing.server import render_profile

    if (type(max_exits) is not int or not 1 <= max_exits <= MAX_SELECTION or
            type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BYTES):
        raise VpnError('invalid_limit')
    if (type(include_credentials) is not bool or type(confirm_credentials) is not bool or
            include_credentials != confirm_credentials):
        raise VpnError('confirmation_required')
    if target in ('homeproxy', 'passwall2', 'podkop'):
        if document is not None or country_plan is not None:
            raise VpnError(f'{target}_policy_not_representable')
        if confirm_nodes_only is not True:
            raise VpnError('nodes_only_confirmation_required')
        return _approved_nodes(pool, approved, max_exits, max_bytes, include_credentials, target)
    if target != 'openclash' or confirm_nodes_only is not False:
        raise VpnError('invalid_arguments')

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
    if args.target == 'openclash' and (args.input_format != 'clash' or args.confirm_nodes_only):
        raise VpnError('invalid_arguments')
    if args.watch is not None and (not args.refresh or not 1 <= args.watch <= 86400):
        raise VpnError('invalid_arguments')
    sharing = args.serve_https is not None
    if sharing:
        if (not args.confirm_router_ip or args.serve_seconds is None or not 30 <= args.serve_seconds <= 86400
                or not args.personal_checks or args.check_client or args.confirm_preview is not None):
            raise VpnError('invalid_arguments')
    elif args.confirm_router_ip is not None or args.serve_seconds is not None:
        raise VpnError('invalid_arguments')
    refresh = args.preview_refresh or args.enable_refresh or args.refresh or args.revoke_refresh or sharing
    if args.target != 'openclash' and not args.revoke_refresh and not args.confirm_nodes_only:
        raise VpnError('nodes_only_confirmation_required')
    once = args.preview or args.save
    if args.personal_checks is not None:
        required_format = 'clash' if args.target == 'openclash' else 'links'
        if not refresh or args.revoke_refresh or args.input_format != required_format or args.include_credentials:
            raise VpnError('invalid_arguments')
    if bool(args.check_client) != args.confirm_client_check:
        raise VpnError('client_confirmation_required')
    if args.check_client and (len(args.check_client) != 1 or args.target != 'podkop' or args.revoke_refresh):
        raise VpnError('invalid_arguments')
    reviewed = args.target in ('passwall2', 'podkop')
    if once and not reviewed:
        raise VpnError('invalid_arguments')
    if reviewed and not (once or refresh):
        raise VpnError('confirmation_required')
    if (args.target == 'openclash' and args.personal_checks is None) or not (once or refresh):
        if args.preview_refresh or args.confirm_preview is not None or args.measurements is not None:
            raise VpnError('invalid_arguments')
    elif ((args.save or args.enable_refresh) != (args.confirm_preview is not None)
          or (args.revoke_refresh and args.measurements is not None)):
        raise VpnError('invalid_arguments')
    if sharing:
        from . import router_profile_https
        return router_profile_https.serve(args)
    if once or refresh:
        from . import router_profile_refresh
        return router_profile_refresh.run(args)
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
    if args.target == 'homeproxy':
        entries = _node_entries(content, args.input_format, args.target)
        content, report = _node_links(entries, args.max_exits, args.max_bytes, args.include_credentials)
    else:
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
        args = _parser().parse_args(argv)
        while True:
            report = _export(args)
            print(json.dumps(dict(ok=True, **report)), flush=True)
            if args.watch is None:
                return 0
            time.sleep(args.watch)
    except KeyboardInterrupt:
        return 130
    except VpnError as exc:
        print(json.dumps(dict(ok=False, code=exc.code)), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
