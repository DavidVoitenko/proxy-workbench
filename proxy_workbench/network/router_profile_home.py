"""Private evidence for ranked HomeProxy, Passwall2 and Podkop exports."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time

from proxy_workbench.base import route_policy
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.clients import devices as vpn_devices
from .router_profile import (MAX_BYTES, MAX_SELECTION, _node_entries, _node_links, _node_report,
                             _node_schemes, _render_node_links, _review)
from proxy_workbench.vpn.exits import Exit, Source, VpnError
from proxy_workbench.vpn.personal import MAX_AGE


_CHECK_FIELDS = ('profile_id', 'status', 'checked_at', 'checks', 'success_rate', 'avg_latency_ms')


def check_row(item, *, strict):
    history, stamp = item['history'], item['checked_at']
    sites = history.get('sites')
    if strict and (not sites or sites[0].get('checked_at') != stamp or sites[0].get('last_ok') != stamp
            or history.get('last_ok') != stamp or history.get('trimmed_at') == stamp
            or (len(sites) > 1 and sites[1].get('checked_at') == stamp)):
        raise VpnError('incomparable_checks')
    return {field: sites[0].get(field) for field in _CHECK_FIELDS} if sites else None


def desktop_checks(pool, rendered, *, include_measurements):
    """Bind the entire selection to review. Only export checks for retained nodes."""
    grants = pool._approved
    available = pool._available({grant.key for grant in grants})
    if any(grant.key not in available or available[grant.key][0] != grant for grant in grants):
        raise VpnError('approval_expired')
    report = rendered['report']
    strict = (include_measurements or report['target'] == 'podkop'
              or (report['target'] == 'passwall2' and report['omitted']))
    results = [check_row(available[grant.key][1], strict=strict) for grant in grants]
    if strict:
        # Apply the CLI constraints to all candidates, including omitted ones.
        ranking, _, _ = _scores(results)
        if report['omitted'] and ranking[:report['exits']] != report['included_positions']:
            raise VpnError('selection_changed')
    if include_measurements:
        raw = rendered['content'].encode('ascii')
        document = dict(schema='homeproxy-checks/1', source_sha256=hashlib.sha256(raw).hexdigest(),
                        results=[results[i] for i in report['included_positions']])
        rendered['measurements'] = json.dumps(document, separators=(',', ':')) + '\n'
    return results


def _ranking(raw, evidence, count):
    """Match every observation to its original position in one exact snapshot."""
    try:
        doc = json.loads(evidence.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(doc) is not dict or set(doc) != {'schema', 'source_sha256', 'results'}
                or doc['schema'] != 'homeproxy-checks/1'
                or doc['source_sha256'] != hashlib.sha256(raw).hexdigest()
                or type(doc['results']) is not list or len(doc['results']) != count):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise VpnError('incomparable_checks') from None
    return _scores(doc['results'])


def _scores(results):
    now = time.time()
    try:
        scores, profile = [], None
        for row in results:
            if (type(row) is not dict or row.keys() != set(_CHECK_FIELDS)
                    or row['status'] != 'passed' or not re.fullmatch('[a-f0-9]{24}', row['profile_id'])
                    or profile is not None and row['profile_id'] != profile):
                raise ValueError
            profile = row['profile_id']
            rate, latency, checks, stamp = (row[k] for k in ('success_rate', 'avg_latency_ms', 'checks', 'checked_at'))
            if (type(rate) not in (int, float) or not 0 < rate <= 1
                    or type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0
                    or type(checks) is not int or checks < 1
                    or type(stamp) not in (int, float) or not 0 < stamp <= now):
                raise ValueError
            if now - stamp >= MAX_AGE:
                raise VpnError('checks_expired')
            scores.append((-rate, latency, -checks, -stamp))
        # Match PersonalPool.rank, including stable owner order for ties.
        return sorted(range(len(scores)), key=scores.__getitem__), profile, min(-s[3] for s in scores) + MAX_AGE
    except VpnError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise VpnError('incomparable_checks') from None


def validate_podkop(entries, credentials):
    _node_schemes(entries, 'podkop')
    if not credentials and len({item.endpoint.canonical for item in entries}) != len(entries):
        raise VpnError('podkop_duplicate_node')


def podkop(entry, count, max_bytes, credentials):
    """Podkop assigns a section tag to a single sing-box outbound object."""
    outbound = vpn_devices._outbound(Exit(entry, Source.IMPORT), credentials)
    del outbound['tag']
    if outbound['type'] == 'socks':
        outbound['network'] = 'tcp'
    raw = vpn_core._encode(outbound).to_bytes()
    if len(raw) > max_bytes:
        raise VpnError('profile_too_large')
    return raw, dict(target='podkop', nodes_only=True, rules_exported=False, exits=1, source_exits=count,
                     omitted=count - 1, bytes=len(raw), credentials='username' in outbound)


def candidates(args, raw, *, measured):
    source, labelled = raw, None
    if measured and args.input_format == 'links' and b'#' in raw:
        # A Desktop snapshot must round-trip byte for byte with the original
        # sequential labels. Keep the labelled bytes for the evidence digest.
        if len(raw) > MAX_BYTES or raw.count(b'\n') > MAX_SELECTION:
            raise VpnError('invalid_limit')
        urls = [line.partition(b'#')[0] for line in raw.removesuffix(b'\n').split(b'\n')]
        # Accept either Desktop pair for Passwall2 or Podkop. Once any TLS
        # flag appears, require the entire Passwall2 representation.
        labelled = 'passwall2' if args.target in ('passwall2', 'podkop') and b'?' in raw else 'homeproxy'
        if labelled == 'passwall2':
            urls = [url.removesuffix(b'?allowinsecure=0') for url in urls]
        source = b'\n'.join(urls) + b'\n'
    entries = _node_entries(source, args.input_format, args.target)
    if len(entries) > MAX_SELECTION:
        raise VpnError('invalid_limit')
    # Validate *all* nodes before ranking, including collisions after password
    # removal. A future selection must never silently merge two accounts.
    if len({item.key for item in entries}) != len(entries):
        raise VpnError(f'{args.target}_duplicate_node')
    if args.target == 'podkop':
        validate_podkop(entries, args.include_credentials)
        # One Outbound Config field takes one object, even with a larger CLI cap.
        trim = len(entries) > 1
    else:
        _, full = _node_links(entries, MAX_SELECTION, MAX_BYTES, args.include_credentials, target=args.target)
        trim = len(entries) > args.max_exits or full['bytes'] > args.max_bytes or full['omitted']
    # Without HTTPS both formats have identical bytes. Only the actual
    # export target above determines which client's address rules apply.
    if labelled is not None and _render_node_links(entries, MAX_SELECTION, MAX_BYTES, True, target=labelled)[0] != raw:
        raise VpnError('invalid_profile')
    return entries, trim


def prepare(args, raw, source_info, entries, trim, evidence, personal_results):
    order = list(range(len(entries)))
    profile = None
    if personal_results is not None or evidence is not None:
        ranking, profile, deadline = (_scores(personal_results) if personal_results is not None
                                      else _ranking(raw, evidence, len(entries)))
        if trim:
            order = ranking
    elif trim and len(entries) > 1:
        raise VpnError('measurements_required')
    else:
        deadline = source_info.st_mtime + MAX_AGE
        now = time.time()
        lead = source_info.st_mtime - now
        # On Windows the filesystem may tick before the process wall clock.
        # Wait at most once, then apply the original strict freshness bounds.
        if os.name == 'nt' and 0 < lead <= 0.032:
            time.sleep(lead + 0.017)
            now = time.time()
        if not source_info.st_mtime <= now < deadline:
            raise VpnError('snapshot_expired')
    if args.target == 'podkop':
        output, report = podkop(entries[order[0]], len(entries), args.max_bytes, args.include_credentials)
    else:
        output, report = _node_links([entries[i] for i in order], args.max_exits, args.max_bytes,
                                     args.include_credentials, target=args.target)
    _node_report(report, entries, order, 1 if args.target == 'podkop' else args.max_exits, args.include_credentials)
    rows = (_review(raw)['proxies'] if args.input_format == 'clash' else
            [item.endpoint.url(item if item.username is not None else None) for item in entries])
    return output, report, rows, profile, deadline
