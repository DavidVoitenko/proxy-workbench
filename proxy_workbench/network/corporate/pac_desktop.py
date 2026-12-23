"""Local corporate PAC import under the Desktop group manager's lifecycle lock."""
from __future__ import annotations

import base64
import hashlib
import json
import re

from . import pac
from . import pac_policy as destinations
from proxy_workbench.base import route_policy
from proxy_workbench.gateway.group_ports import GroupPortError


def _upload(value):
    # Preserve the administrator's exact bytes, including BOM and CRLF.
    if not isinstance(value, str) or not 0 < len(value) <= 4 * ((pac.MAX_PAC_BYTES + 2) // 3):
        raise ValueError
    raw = base64.b64decode(value, validate=True)
    if not 0 < len(raw) <= pac.MAX_PAC_BYTES:
        raise ValueError
    return raw


def _review(manager, payload):
    group = payload['id']
    approved = destinations.approved_proxy(payload['approved_proxy'])
    program, digest = pac._program_bytes(_upload(payload['pac_base64']), payload['confirm_sha256'],
                                         require_pin=True, only_proxy=approved)
    policy = destinations._compile(program)
    urls = _upload(payload['urls_base64'])
    targets = pac._target_bytes(urls)
    rows = destinations._preview(program, digest, policy, targets)
    comparison = destinations.compare_group(manager, group, targets, rows)
    policy_digest = hashlib.sha256(destinations.policy_bytes(policy)).hexdigest()
    # Bind approval to the reviewed examples, current group and pool as well
    # as the exact source and resulting rules. Traffic counters can change.
    settings = manager._groups[group]
    context = [comparison['current_revision'], settings['name'], settings['pool_id'],
               digest, approved, hashlib.sha256(urls).hexdigest(), policy_digest]
    return dict(applied=False, upstream_pinned=False, rows=rows, policy=policy.document(), rule_count=len(policy.rules),
                policy_sha256=policy_digest, confirm=hashlib.sha256(json.dumps(context).encode()).hexdigest(),
                **comparison)


def action(manager, payload, *, include_dns):
    """Called for a known stopped group. No browser-supplied path is opened."""
    group = payload['id']
    operation = payload['action']
    fields = set(payload) - {'action', 'id'}
    if operation == 'corp-pac-restore':
        pin = payload.get('confirm_backup_sha256')
        if fields != {'confirm_backup_sha256'} or not isinstance(pin, str) or not re.fullmatch('[a-f0-9]{64}', pin):
            raise GroupPortError('pac_backup_failed')
        try:
            policy = route_policy.restore_policy(manager, group, manager.data / f'pac-{pin}.json', pin)
        except GroupPortError:
            raise
        except (ValueError, OSError):
            raise GroupPortError('pac_backup_failed') from None
        details = dict(restored=True)
    else:
        expected = {'pac_base64', 'urls_base64', 'approved_proxy', 'confirm_sha256'}
        if operation == 'corp-pac-import':
            expected.update({'confirm', 'expect_revision'})
        if fields != expected:
            raise GroupPortError('invalid_corporate_pac')
        try:
            review = _review(manager, payload)
        except GroupPortError:
            raise
        except (ValueError, RecursionError, OverflowError):
            raise GroupPortError('invalid_corporate_pac') from None
        if operation == 'corp-pac-preview':
            return review
        if payload['confirm'] != review['confirm'] or payload['expect_revision'] != review['current_revision']:
            raise GroupPortError('pac_review_changed')
        policy = review['policy']
        try:
            details = route_policy.backup_policy(manager, group, policy, payload['expect_revision'])
        except GroupPortError:
            raise
        except (ValueError, OSError):
            raise GroupPortError('pac_backup_failed') from None

    change = dict(action='policy-clear', id=group)
    if policy is not None:
        change.update(action='policy-set', policy=policy)
    result = manager.action(change, include_dns=include_dns)
    return dict(result, pac_result=details)
