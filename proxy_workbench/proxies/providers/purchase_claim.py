"""Owner-only, read-only evidence for a locally composed provider review request.

A purchase is selected by an exact saved provider label, one open store and
an import interval. Only the current revision's saved checks are used. The
browser owns the editable prose. It never needs to send it to this module.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import re
import sqlite3
import time

from ..own import history as personal_history
from . import purchase_acceptance, purchase_history, renewal_panel
from .report import _provider_label


_STORES = ('session', 'system', 'file')
_REQUIRED = {'provider', 'purchased_from', 'purchased_until', 'checks_from', 'checks_until'}
_OPTIONAL = {'refund_until', 'country', 'traffic_limit_mb', 'acceptance_stale_hours'}
_SERVICE = personal_history.SITE_FAILURES | {'rate_limit', 'rate_limited', 'target_unavailable'}
_NETWORK = {'network_down', 'dns_error'}
_REASONS = {
    'auth_failed': 'authentication', 'auth_required': 'authentication',
    'connect_refused': 'refused', 'proxy_timeout': 'proxy_timeout', 'proxy_error': 'proxy_error',
}


class _Refusal(ValueError):
    pass


def _batches(connections, provider, now):
    # A calendar day is a starting point for the owner, not an invoice ID.
    result = []
    for storage in _STORES:
        conn = connections.get(storage)
        if conn is None:
            continue
        days = {}
        for label, added in conn.execute(
                "SELECT p.provider,a.created_at FROM personal p JOIN accesses a ON a.id=p.id "
                "WHERE p.status!='delete_pending' AND p.revision=a.access_revision ORDER BY a.created_at"):
            if (not isinstance(label, str) or label.strip() != provider or not personal_history._number(added)
                    or added > now):
                continue
            day = datetime.fromtimestamp(added, timezone.utc).date().isoformat()
            batch = days.setdefault(day, dict(storage=storage, date=day, count=0,
                                              first=math.floor(added), last=math.ceil(added)))
            batch['count'] += 1
            batch['last'] = math.ceil(added)
        result.extend(days.values())
    result.sort(key=lambda batch: batch['last'], reverse=True)
    return dict(ok=True, batches=result, now=int(now))


def _failure_pair(item):
    # Only called for acceptance-confirmed failures. Do not select two events
    # at the same instant, and never expose the site or the access identity.
    by_time = {}
    for event in item['timeline']:
        if event['status'] in _REASONS:
            by_time.setdefault(event['at'], set()).add(_REASONS[event['status']])
    return [dict(at=at, reason=next(iter(by_time[at])) if len(by_time[at]) == 1 else 'multiple')
            for at in sorted(by_time)[-2:]]


def _facts(report, quantity, percent):
    assessment = report['acceptance_summary']
    total = assessment['summary']['items']
    if not total:
        raise _Refusal('empty_batch')
    checks = Counter()
    reasons = Counter()
    findings = []
    for record, entry in zip(report['items'], assessment['items'], strict=True):
        if record['item'] != entry['item']:
            raise _Refusal('unavailable')
        for status, n in record['statuses'].items():
            if status in _SERVICE:
                checks['service'] += n
            elif status in _NETWORK:
                checks['network'] += n
            elif status in personal_history.PROXY_FAILURES:
                checks['access'] += n
            elif status == 'passed':
                checks['passed'] += n
            else:
                checks['other'] += n
        evidence = entry['checks']
        failures = _failure_pair(record) if evidence['availability']['proof_of_fault'] else []
        if failures:
            reasons[failures[-1]['reason']] += 1
        country = evidence.get('country')
        mismatch = bool(country and country['status'] == 'order_mismatch' and country['proves_exit'])
        if failures or mismatch:
            findings.append(dict(number=record['item'], failures=failures, country_mismatch=mismatch,
                                 mixed_country=mismatch and country['needs_recheck']))
    availability = assessment['by_check_type']['availability']
    required = (quantity * percent + 99) // 100
    confirmed = availability['order_mismatch']
    # Unchecked, disputed and stale items could all work. A different import
    # count alone cannot show whether the provider delivered the order.
    if total != quantity:
        floor = 'size_differs'
    elif availability['sufficient'] >= required:
        floor = 'met'
    elif total - confirmed < required:
        floor = 'below'
    else:
        floor = 'unknown'
    terms = report['conditions']
    review = assessment['recheck']
    traffic = review['traffic_limit']
    return dict(
        schema='purchase-claim/1',
        conditions={name: terms.get(name) for name in (
            'purchased_from', 'purchased_until', 'checks_from', 'checks_until',
            'refund_until', 'country', 'acceptance_stale_hours')},
        quantity=quantity, percent=percent, required=required, floor=floor,
        items=total, findings=findings, recheck=assessment['summary']['recheck_needed'],
        availability={key: availability[key] for key in purchase_acceptance.STATUSES},
        country_mismatch=sum(item['country_mismatch'] for item in findings),
        reasons={key: reasons[key] for key in ('authentication', 'refused', 'proxy_timeout', 'proxy_error', 'multiple')},
        observations={key: checks[key] for key in ('passed', 'access', 'service', 'network', 'other')},
        refund=review['refund_window']['state'],
        traffic={key: traffic[key] for key in ('state', 'limit_bytes', 'total_bytes', 'lower_bound')},
        truncated=report['coverage']['truncated_items'], rotated=report['coverage']['rotated_items'],
    )


def _read(connections, body, now):
    operation = body.get('action')
    if operation == 'batches' and set(body) == {'action', 'provider'}:
        return _batches(connections, _provider_label(body['provider']), now)
    fields = {'action', 'storage', 'request', 'quantity', 'percent'}
    if operation == 'confirm':
        fields.add('review')
        if type(body.get('review')) is not str or not re.fullmatch('[a-f0-9]{64}', body['review']):
            raise _Refusal('invalid_request')
    if operation not in ('preview', 'confirm') or set(body) != fields:
        raise _Refusal('invalid_request')
    storage, request = body['storage'], body['request']
    quantity, percent = body['quantity'], body['percent']
    if (storage not in _STORES or type(request) is not dict or not _REQUIRED <= set(request) <= _REQUIRED | _OPTIONAL
            or type(quantity) is not int or not 1 <= quantity <= purchase_history.MAX_ITEMS
            or type(percent) is not int or not 1 <= percent <= 100):
        raise _Refusal('invalid_request')
    if storage not in connections:
        raise _Refusal('unavailable')
    options = dict(request, acceptance_summary=True, include_timeline=True)
    options.setdefault('acceptance_stale_hours', purchase_acceptance.DEFAULT_STALE_HOURS)
    # The history contract needs either a deadline or a renewal window.
    # An absent refund deadline must stay unknown in the claim.
    if 'refund_until' not in options:
        options['renewal_days'] = 1
    report = purchase_history.build([connections[storage]], options, now=now)
    facts = _facts(report, quantity, percent)
    # Rebuild from the live store before releasing a download. Bind the
    # chosen source and evidence privately, excluding the moving countdown.
    binding = [storage, request['provider'], facts]
    review = hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if operation == 'confirm':
        if not hmac.compare_digest(review, body['review']):
            raise _Refusal('stale_review')
        return dict(ok=True)
    return dict(ok=True, review=review, generated_at=int(now), report=facts)


def handler(app, payload):
    """Build anonymous facts only. No submitted reports, notes or file paths are accepted."""
    if type(payload) is not dict:
        return dict(ok=False, code='invalid_request')
    try:
        desk = app.personal
        with desk.lock:
            if desk.closed:
                raise _Refusal('unavailable')
            with renewal_panel._connections(desk) as connections:
                return _read(connections, payload, time.time())
    except _Refusal as exc:
        return dict(ok=False, code=str(exc))
    except purchase_history.PurchaseError as exc:
        return dict(ok=False, code='too_many_items' if exc.code == 'too_many_items' else 'invalid_request')
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError, KeyError, AttributeError):
        return dict(ok=False, code='unavailable')
