"""Private, linked summaries for offline review of one signed GET session."""
from __future__ import annotations

import hmac
import json
import math
import re
import time

from . import owner_fetch_har, web_bot_keys
from proxy_workbench.base.route_policy import unique_fields


def _link(pair):
    # Link adjacent recordings without copying either credential to disk.
    if not pair:
        return None
    return hmac.digest(bytes.fromhex(pair['client_session']),
                       b'owner-har receipt v1\0' + bytes.fromhex(pair['delivery_id']), 'sha256').hex()


def save(destination, previous, current, result, status, comparison, delay):
    receipt = dict(previous=_link(previous), current=_link(current), result=result, status=status,
                   exit_comparison=comparison, retry_after=delay, recorded_at=math.ceil(time.time()))
    web_bot_keys._publish(*destination, json.dumps(receipt).encode('ascii'))


def review(paths, read):
    if not 1 <= len(paths) <= owner_fetch_har.MAX_TIMELINE_ENTRIES:
        raise ValueError
    rows = []
    changes = []
    failures = []
    seen = set()
    prior = None
    stamp = 0
    for number, path in enumerate(paths, 1):
        item = json.loads(read(path, 512).decode('ascii'), object_pairs_hook=unique_fields)
        if (type(item) is not dict or set(item) != {'previous', 'current', 'result', 'status',
                                                    'exit_comparison', 'retry_after', 'recorded_at'}
                or item['previous'] != prior or number > 1 and prior is None):
            raise ValueError
        status, result = item['status'], item['result']
        current, comparison = item['current'], item['exit_comparison']
        delay, at = item['retry_after'], item['recorded_at']
        if (type(at) is not int or not stamp <= at < 10**12 or at <= 0
                or type(delay) is not int or not 0 <= delay < 10**12
                or type(status) is not int or status != 0 and not 100 <= status <= 599
                or type(result) is not str):
            raise ValueError
        if result == 'unavailable':
            # Client feedback concerns the preceding GET. It isn't another GET.
            if not prior or current is not None or status or delay < 300 or comparison != 'unknown':
                raise ValueError
            rows[-1]['feedback'] = result
            failures.append(number - 1)
        else:
            if result not in owner_fetch_har.TRANSFER_ERRORS and (
                    not status or result != owner_fetch_har.result_for_status(status)):
                raise ValueError
            delivered = result == 'success' and delay == 0
            if delivered:
                if not re.fullmatch('[a-f0-9]{64}', current) or current in seen:
                    raise ValueError
                seen.add(current)
            elif current is not None:
                raise ValueError
            if comparison != 'unknown' and (not prior or not delivered or comparison not in ('same', 'changed')):
                raise ValueError
            if comparison == 'changed':
                changes.append(number)
            if result != 'success':
                failures.append(number)
            rows.append(dict(request=number, status=status, result=result, exit_comparison=comparison))
        stamp, prior = at, current

    # Only the last receipt may contain a wait. Round up on save and review.
    remaining = max(0, stamp + delay - math.floor(time.time())) if delay else 0
    pause = 'active' if remaining else 'elapsed' if delay else 'unobserved'
    return dict(requests=rows, exit_changes=changes, failures=failures, recorded_pause=pause,
                retry_after=remaining, review_required=bool(changes or failures or delay))
