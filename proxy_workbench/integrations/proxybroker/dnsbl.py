"""Offline DNSBL evidence for the private ProxyBroker adapter."""
from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.checks import reputation
from .history import observation_digest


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
        try:
            ipaddress.ip_address(urlsplit(row['proxy']).hostname)
        except ValueError:
            return None
        digest = observation_digest(self.conn, row)
        return (digest, at + core.DEFAULT_MAX_AGE_SECONDS) if digest else None
