"""Bind a verified HTTPS service reply to one encrypted personal history entry."""
from __future__ import annotations

import hashlib
import json
import sqlite3

from proxy_workbench.reports import check_explanation
from . import history as personal_history
from ..checks import wire_report


def verified_reply(sample, endpoint, method):
    """Match the recorded HTTP request with its completed proxy handshake."""
    if (not sample or sample.get('ok') is not True or sample.get('outcome') != 'passed'
            or sample.get('status') != 200 or sample.get('method') != method
            or sample.get('headers_sent') is not True or sample.get('reference_status') not in (None, 'matched')
            or any(key in sample for key in ('error', 'error_code', 'error_stage', 'budget_limited', 'proxy_status'))):
        return False
    scheme = endpoint.partition(':')[0]
    wire = sample.get('wire', {})
    if scheme in ('http', 'https'):
        if wire.get('connect') is not True or wire.get('status') != 200:
            return False
    elif (scheme != 'socks5' or wire.get('selection') != [5, 2] or wire.get('command') != [5, 1]
          or wire.get('reply') != [5, 0]):
        return False
    return True


def _proof(sample, access_id, revision, endpoint, event):
    """The encrypted file authenticates this record. The digest prevents accidental reassociation."""
    if (event.status != 'passed' or not event.origin.startswith('https://')
            or not verified_reply(sample, endpoint, 'GET')):
        return None
    fields = ['personal-https-1', access_id, revision, endpoint, event, sample]
    return hashlib.sha256(json.dumps(fields, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def bind(sample, observed, access_id, revision, endpoint, event, target):
    """Only invoked for the actual TLS observation, before sealing the personal file."""
    if (type(target) is not dict or target.get('method', 'GET') != 'GET'
            or any(key in target for key in ('reference_pair', '_personal_ca_id', 'ipv6_pin'))
            or observed != wire_report.tls_binding(endpoint, target['url'])):
        return
    if proof := _proof(sample, access_id, revision, endpoint, event):
        sample['service_tls'] = proof


def evidence(desk, item):
    """Under the owner's lock. Require a unique latest pass and its unchanged transport evidence."""
    if item['storage'] != 'file' or not item['auth'] or item['status'] != 'passed':
        return None
    try:
        access_id, revision, stamp = item['id'], item['revision'], item['checked_at']
        rows = desk._db['file'].execute("""
            SELECT l.task, l.sample, h.events
              FROM personal_lessons l
              JOIN personal_history h ON h.id=l.id AND h.revision=l.revision
              JOIN personal p ON p.id=l.id AND p.revision=l.revision AND p.checked_at=l.checked_at
              JOIN accesses a ON a.id=l.id AND a.access_revision=l.revision
              JOIN endpoints e ON e.id=a.endpoint_id
             WHERE l.id=? AND l.revision=? AND l.checked_at=? AND p.status='passed' AND e.canonical=?
               AND (h.trimmed_at IS NULL OR h.trimmed_at<l.checked_at)
               AND (a.rotated_at IS NULL OR a.rotated_at<=l.checked_at)
               AND length(l.sample)<=512 LIMIT 2
            """, (access_id, revision, stamp, item['proxy']))
        (task, raw, events), = rows
        event, = (e for e in personal_history._events(events) if e.at >= stamp)
        if event.at != stamp or event.task != task or event.latency != item['latency_ms']:
            return None
        sample = json.loads(raw, object_pairs_hook=check_explanation._unique_fields)
        proof = sample.pop('service_tls')
        # Reject any contradictory, malformed or unexpected fields, even if a
        # presentation-only reader could salvage a subset of the lesson.
        clean = wire_report.private_sample(sample, item['proxy'].partition(':')[0], 'https')
        if (type(proof) is str and clean == sample
                and proof == _proof(sample, access_id, revision, item['proxy'], event)):
            return task, proof
        return None
    except (sqlite3.Error, KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError, OverflowError):
        return None


def matches(desk, item):
    return evidence(desk, item) is not None
