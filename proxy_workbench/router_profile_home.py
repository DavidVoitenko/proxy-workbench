"""Private on-disk evidence for ranked HomeProxy exports."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time

from . import route_policy
from .router_profile import MAX_BYTES, MAX_SELECTION, _homeproxy, _homeproxy_entries, _homeproxy_report, _review
from .vpn_exits import VpnError
from .vpn_personal import MAX_AGE


def _ranking(raw, evidence, count):
    """Match every observation to its original position in one exact snapshot."""
    now = time.time()
    try:
        doc = json.loads(evidence.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if (type(doc) is not dict or set(doc) != {'schema', 'source_sha256', 'results'}
                or doc['schema'] != 'homeproxy-checks/1'
                or doc['source_sha256'] != hashlib.sha256(raw).hexdigest()
                or type(doc['results']) is not list or len(doc['results']) != count):
            raise ValueError
        scores, profile = [], None
        for row in doc['results']:
            if (type(row) is not dict or set(row) != {'profile_id', 'status', 'checked_at', 'checks',
                                                       'success_rate', 'avg_latency_ms'}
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
        return sorted(range(count), key=scores.__getitem__), profile, min(-s[3] for s in scores) + MAX_AGE
    except VpnError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise VpnError('incomparable_checks') from None


def prepare(args, raw, source_info, evidence):
    entries = _homeproxy_entries(raw, args.input_format)
    if len(entries) > MAX_SELECTION:
        raise VpnError('invalid_limit')
    # Validate *all* nodes before ranking, including collisions after password
    # removal. A future selection must never silently merge two accounts.
    if len({item.key for item in entries}) != len(entries):
        raise VpnError('homeproxy_duplicate_node')
    _, full = _homeproxy(entries, MAX_SELECTION, MAX_BYTES, args.include_credentials)
    trim = len(entries) > args.max_exits or full['bytes'] > args.max_bytes or full['omitted']
    order = list(range(len(entries)))
    profile = None
    if evidence is not None:
        ranking, profile, deadline = _ranking(raw, evidence, len(entries))
        if trim:
            order = ranking
    elif trim and len(entries) > 1:
        raise VpnError('measurements_required')
    else:
        deadline = source_info.st_mtime + MAX_AGE
        if not source_info.st_mtime <= time.time() < deadline:
            raise VpnError('snapshot_expired')
    output, report = _homeproxy([entries[i] for i in order], args.max_exits, args.max_bytes, args.include_credentials)
    _homeproxy_report(report, entries, order, args.max_exits, args.include_credentials)
    rows = (_review(raw)['proxies'] if args.input_format == 'clash' else
            [item.endpoint.url(item if item.username is not None else None) for item in entries])
    return output, report, rows, profile, deadline
