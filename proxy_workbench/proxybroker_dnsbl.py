"""Offline DNSBL evidence for the private ProxyBroker adapter."""
from __future__ import annotations

import hashlib
import ipaddress
import json
from urllib.parse import urlsplit

from . import core, reputation
from .route_policy import unique_fields


def zones(values):
    """Parse the original list of zone names, allowing one DNS root dot."""
    if type(values) is str:
        values = [values]
    if type(values) not in (list, tuple, set, frozenset) or not 1 <= len(values) <= reputation.MAX_ZONES:
        raise ValueError
    names = []
    for value in values:
        if type(value) is not str or len(value) > 254 or not value.isascii() or value.strip() != value:
            raise ValueError
        name = value.removesuffix('.')
        if ('.' not in name or name.split('.')[-1].isdigit()
                or any(not label or label.startswith('-') or label.endswith('-') for label in name.split('.'))):
            raise ValueError
        names.append(name)
    return frozenset(reputation.normalize_zones(names))


class Screen:
    """Check the admitted result against its own observation in the same read transaction."""

    def __init__(self, conn, policy, requested, denylist):
        self.conn = conn
        self.digest = None
        if type(policy) is not dict or policy.get('dnsbl_enabled') is not True:
            return
        try:
            current = reputation.make_policy(policy, denylist)
        except (ValueError, TypeError, OverflowError):
            return
        self.names = current['dnsbl_zones']
        if policy.get('digest') == current['digest'] and requested.issubset(self.names):
            self.digest = current['digest']

    def bind(self, row):
        """Return only an opaque binding and the age ceiling of the earlier DNSBL screen."""
        report = row.get('reputation')
        if (not self.digest or type(report) is not dict or report.get('policy_digest') != self.digest
                or row.get('check_passed') is not True or row.get('aborted', False) is not False
                or report.get('status') != 'clean' or report.get('local_rule') is not None
                or report.get('queried', True) is not True
                or any(report.get(key) is not None for key in ('error', 'code', 'error_code'))):
            return None
        # screen_proxy runs before the service transfer. The service cannot renew its age.
        at = report.get('checked_at')
        if type(at) not in (int, float) or not 0 < at <= row['checked_at'] < at + core.DEFAULT_MAX_AGE_SECONDS:
            return None
        answers = report.get('dnsbl')
        if type(answers) is not list or len(answers) != len(self.names):
            return None
        for name, answer in zip(self.names, answers):
            if (type(answer) is not dict or answer.get('zone') != name or answer.get('status') != 'clear'
                    or answer.get('queried', True) is not True or answer.get('address') is not None
                    or any(answer.get(key) is not None for key in ('error', 'code', 'error_code'))):
                return None
        if (type(row.get('job_id')) is not str or not row['job_id'] or not row.get('endpoint_id')
                or type(row.get('valid_until')) not in (int, float)
                or type(row.get('profile_revision')) is not int or type(row.get('access_revision')) is not int):
            return None
        # No lookup by address alone. The full results key plus job also disambiguates
        # older schemas that retained several measurements for one endpoint.
        stored = self.conn.execute("""
            SELECT o.id, o.verdict, r.payload FROM results r JOIN observations o ON o.id=r.observation_id
            WHERE r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=?
              AND r.endpoint_id=? AND r.job_id=? AND r.profile=r.profile_id
              AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id AND o.profile_id=r.profile_id
              AND o.profile_revision=r.profile_revision AND o.started_at=r.checked_at
              AND r.checked_at=? AND r.valid_until=?""", (
                row['profile_id'], row['profile_revision'], row['access_id'], row['access_revision'],
                row['endpoint_id'], row['job_id'], row['checked_at'], row['valid_until'])).fetchone()
        if not stored or type(stored[0]) is not str or not stored[0]:
            return None
        try:
            ipaddress.ip_address(urlsplit(row['proxy']).hostname)
            observed = json.loads(stored[1], object_pairs_hook=unique_fields)
            if type(observed) is not dict:
                return None
            # record_observation may attach ASN metadata solely to the history copy.
            observed.pop('observed_asn', None)
            payload = json.dumps(observed, sort_keys=True, allow_nan=False)
            if payload != json.dumps(row, sort_keys=True, allow_nan=False):
                return None
            if stored[1] != stored[2]:
                # quick-find decoded the current payload with ordinary JSON semantics.
                # Reject conflicting keys even if the last value matches the observation.
                json.loads(stored[2], object_pairs_hook=unique_fields)
        except (TypeError, ValueError, RecursionError):
            return None
        digest = hashlib.sha256(json.dumps([stored[0], payload]).encode()).hexdigest()
        return digest, at + core.DEFAULT_MAX_AGE_SECONDS
