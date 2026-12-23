"""Read-only proof of a single, owner-approved service POST per target."""
from __future__ import annotations

import sys

from proxy_workbench.proxies.checks import probes, wire_report
from proxy_workbench.base.storage.backup_guard import contains_credential
from .history import observation_digest, scan_profile
from proxy_workbench.proxies.sources.catalog_settings import _parse_source_url


# A successful body-free POST from request_once. Unknown request overrides,
# redirect destinations and TLS assertions must not override its target.
_ATTEMPT_FIELDS = frozenset(('ok', 'status', 'ms', 'bytes', 'error', 'method', 'headers_sent', 'outcome',
                             'target', 'attempt', 'timeout_s', 'wire', 'reference'))


def _approved(target, secure):
    # Reject body and auth fields before calling the target validator, which
    # would otherwise build a request body or a secret reference.
    if (type(target) is not dict or target.get('own') is not True or target.get('scope') != 'trusted'
            or 'body' in target or 'auth' in target or target.get('body_bytes', 0) != 0
            or target.get('auth_configured', False) is not False or target.get('max_redirects') not in (0, None)
            or target.get('method') != 'POST' or type(target.get('statuses')) is not list
            or type(target.get('headers')) is not dict or contains_credential(target)):
        return False
    checked = probes.validate_target(target)
    parsed, _, _ = _parse_source_url(checked.url)
    return (parsed.scheme == ('https' if secure else 'http')
            and checked.url == target['url'] and 200 in checked.statuses
            and all(name.lower() in probes.SAFE_HEADERS for name, _ in checked.headers))


def _passed(item, count, field):
    return (type(item) is dict and type(item.get('reliability')) in (int, float)
            and item['reliability'] == 1 and item.get('outcomes') == {'passed': count}
            and type(item['outcomes']['passed']) is int
            and all(type(item.get(k)) is int and item[k] == count for k in (field, 'successes', 'http_responses')))


def _clean(item):
    return (item.get('budget_limited', False) is False and item.get('aborted', False) is False
            and item.get('skipped', False) is False and item.get('insecure', False) is False
            and item.get('verify_ssl', True) is True and item.get('confirmed', True) is True
            and item.get('method', 'POST') == 'POST' and item.get('headers_sent', True) is True
            and item.get('outcome', 'passed') == 'passed' and item.get('reference', 'matched') == 'matched'
            and all(item.get(k) is None for k in ('error', 'error_code', 'code', 'error_stage', 'stage',
                                                  'proxy_status', 'socks5_rep', 'tls_binding', 'tls_verified',
                                                  'body', 'auth', 'redirect', 'final_url')))


class PostEvidence:
    """Check the selected profile once per read transaction. No transport or vault."""

    def __init__(self, conn, identity, config, at, *, secure=False):
        self.secure = secure
        targets = config.get('targets')
        if (not scan_profile(conn, identity.profile_id, config, identity.profile_revision)
                or config.get('mode', 'services') not in ('custom', 'services')
                or type(config.get('attempts')) is not int or config['attempts'] != 1
                or config.get('confirm_passed', False) is not False
                or type(targets) is not list or not 1 <= len(targets) <= probes.MAX_TARGETS
                or type(config.get('max_bytes')) is not int or config['max_bytes'] <= 0
                or secure and (len(targets) != 1 or config.get('tls_verified', True) is not True
                               or config.get('insecure', False) is not False)):
            raise ValueError
        self.indices = []
        seen = set()
        for index, target in enumerate(targets):
            if type(target) is dict and target.get('method', 'GET') in ('GET', 'HEAD'):
                continue
            if not _approved(target, secure) or target['url'] in seen:
                raise ValueError
            self.indices.append(index)
            seen.add(target['url'])
        if not self.indices:
            raise ValueError
        self.conn = conn
        self.config = config
        self.at = at

    def bind(self, row):
        targets = self.config['targets']
        samples, outcomes = row.get('samples'), row.get('probe_targets')
        if (row.get('check_passed') is not True or row.get('last_observation_state') != 'measured'
                or row.get('mode') != self.config.get('mode', 'services') or not _clean(row)
                or type(row.get('min_target_reliability')) not in (int, float) or row['min_target_reliability'] != 1
                or not _passed(row, len(targets), 'requests') or type(samples) is not list
                or type(outcomes) is not list or len(samples) != len(targets) or len(outcomes) != len(targets)):
            return None
        # The scan writes a single round in target order. A reordered, repeated
        # or missing attempt must never pick up a sibling target's URL.
        for index, sample in enumerate(samples):
            if (type(sample) is not dict or type(sample.get('target')) is not int or sample['target'] != index
                    or type(sample.get('attempt')) is not int or sample['attempt'] != 1
                    or sample.get('confirmation', False) is not False or sample.get('ok') is not True
                    or sample.get('method') != targets[index].get('method', 'GET')):
                return None
        scheme = row['proxy'].partition(':')[0]
        for index in self.indices:
            target, sample, outcome = targets[index], samples[index], outcomes[index]
            cap = min(self.config['max_bytes'], target.get('max_body_bytes') or self.config['max_bytes'])
            if self.secure:
                expected = wire_report.post_tls_binding(row['proxy'], target['url'])
                if sample.get('tls_verified') is not True or sample.get('tls_binding') != expected:
                    return None
                sample = {k: v for k, v in sample.items() if k not in ('tls_verified', 'tls_binding')}
            if (sample.keys() - _ATTEMPT_FIELDS or not _clean(sample)
                    or not _passed(outcome, 1, 'attempts') or not _clean(outcome)
                    or outcome.get('url') != target['url']
                    or outcome.get('target_id') != str(target.get('name') or index)
                    or outcome.get('ok') is not True or outcome.get('skipped') is not False
                    or sample.get('headers_sent') is not True or sample.get('outcome') != 'passed'
                    or any(type(item.get('status')) is not int or item['status'] != 200 for item in (sample, outcome))
                    or type(sample.get('bytes')) is not int or type(outcome.get('bytes')) is not int
                    or type(outcome.get('body_limit')) is not int or outcome['body_limit'] != cap
                    or not (target.get('min_body_bytes') or 0) <= sample['bytes'] == outcome['bytes'] <= cap
                    or type(sample.get('ms')) not in (int, float) or not 0 <= sample['ms'] <= sys.float_info.max
                    or type(outcome.get('total_ms')) not in (int, float) or outcome['total_ms'] != sample['ms']):
                return None
            if scheme == 'socks5':
                wire = wire_report.clean(sample.get('wire'), scheme, 'http')
                if (wire != sample.get('wire') or wire.get('hello') != [5, 1, 0]
                        or wire.get('selection') != [5, 0] or wire.get('reply') != [5, 0]):
                    return None
            elif scheme != 'http':
                return None
            elif self.secure:
                wire = wire_report.clean(sample.get('wire'), scheme, 'https')
                if wire != sample.get('wire') or wire.get('status') != 200:
                    return None
            elif 'wire' in sample:
                return None
        return observation_digest(self.conn, row, measured_at=row['checked_at'], now=self.at, require_job=True)
