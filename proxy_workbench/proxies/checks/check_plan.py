"""Review normalized GUI settings without starting a check."""
from __future__ import annotations

import hashlib

from . import engine as proxytool
from proxy_workbench.base.branding import merge_headers


_EMPTY_SHA256 = hashlib.sha256(b'').hexdigest()


def _issues(settings):
    issues = []

    def report(code, target=None, related=None):
        issues.append(dict(code=code, target=target, related=related))

    seen = {}
    for index, target in enumerate(settings['targets']):
        url, _, fragment = target['url'].partition('#')
        statuses = frozenset(target['statuses'])
        contains = target['contains']
        digest = (target['sha256'] or '').casefold()
        needs_body = bool(contains) or digest not in ('', _EMPTY_SHA256)
        if target['method'] == 'HEAD' and needs_body:
            report('head_body', index)
        if contains and len(contains.encode('utf-8')) > settings['max_bytes']:
            report('contains_limit', index)
        if target['method'] == 'GET' and needs_body and statuses <= {204, 205, 304}:
            report('bodyless_status', index)

        # Compare what request_once sends, including profile defaults and
        # case-insensitive overrides. No request values leave this function.
        headers = merge_headers(settings['request_profile'], target['headers'])
        fields = frozenset((name.lower(), value) for name, value in headers.items())
        key = (url, target['method'], fields, statuses, contains, digest)
        first = seen.setdefault(key, index)
        if first != index:
            report('duplicate_target', index, first)
        if fragment:
            report('url_fragment', index)
        if len(statuses) != len(target['statuses']):
            report('repeated_status', index)

    if settings['connect_timeout'] > settings['timeout']:
        report('connect_capped')
    if settings['min_anonymity'] != 'any' and not settings['anonymity']['judge_url']:
        report('missing_judge')
    return issues


def review(settings):
    """Return per-target thresholds and per-address target request counts."""
    attempts = settings['attempts']
    targets = len(settings['targets'])
    fail_fast = settings['fail_fast']
    # Disabling early termination changes scheduling, not the pass threshold.
    threshold = dict(min_success=settings['min_success'])
    allowed = proxytool.allowed_failures(dict(attempts=attempts, fail_fast=threshold))
    maximum = attempts * targets
    # Each complete round checks every target. The next failure on the first
    # target can terminate the check before the rest of that round.
    minimum = allowed * targets + 1 if fail_fast else maximum
    return dict(attempts=attempts, targets=targets, required=attempts - allowed, allowed=allowed,
                minimum_requests=minimum, maximum_requests=maximum, timeout_s=settings['timeout'],
                connect_s=min(settings['connect_timeout'], settings['timeout']),
                max_body_bytes=settings['max_bytes'], fail_fast=fail_fast, issues=_issues(settings))
