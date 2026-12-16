"""Translate a pinned, host-only PAC allowlist into a group destination policy."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from . import corporate_bundle
from . import corporate_pac as pac
from . import route_policy as routes
from .workload_proxy import FORBIDDEN_HOSTS


def _patterns(expr, program):
    """Expand only positive tests whose entire match set fits group patterns."""
    if isinstance(expr, pac._LogicalExpr) and expr.op == '||':
        yield from _patterns(expr.left, program)
        yield from _patterns(expr.right, program)
        return

    def is_host(node):
        return (isinstance(node, pac._Ident) and len(program.params) == 2
                and node.name == program.params[1])

    def literal(node):
        if isinstance(node, pac._StrLiteral):
            return node.value
        if node.name in program.consts:
            return program.consts[node.name]
        raise ValueError('unsupported_destination_condition')

    wildcard = include_parent = False
    if isinstance(expr, pac._EqExpr) and expr.op in ('==', '===') and is_host(expr.left):
        name = literal(expr.right)
    elif isinstance(expr, pac._EqExpr) and expr.op in ('==', '===') and is_host(expr.right):
        name = literal(expr.left)
    elif (isinstance(expr, pac._CallExpr) and expr.name in ('dnsDomainIs', 'shExpMatch')
          and is_host(expr.args[0])):
        pattern = literal(expr.args[1])
        if expr.name == 'dnsDomainIs':
            wildcard = True
            include_parent = not pattern.startswith('.')
            name = pattern.removeprefix('.').lower()
        else:
            wildcard = pattern.startswith('*.')
            name = pattern.removeprefix('*.')
    else:
        raise ValueError('unsupported_destination_condition')

    # Equality and shell patterns are case-sensitive. Never normalize a
    # nonmatching PAC literal into a permission (e.g. upper case or final dot).
    if (not pac._is_valid_dns_host(name) or name != name.lower()
            or not pac._public_service_name(name)
            or (wildcard and any(h.endswith('.' + name) for h in FORBIDDEN_HOSTS))):
        raise ValueError('unsupported_destination_name')
    if include_parent or not wildcard:
        yield name
    if wildcard:
        yield '*.' + name


def _compile(program):
    rules = []

    def statements(items):
        for stmt in items:
            if isinstance(stmt, pac._ReturnStmt):
                raise pac.CorporatePACError('unconditional_proxy_not_representable', rule_line=stmt.line)
            if len(stmt.then_branch) != 1 or not isinstance(stmt.then_branch[0], pac._ReturnStmt):
                raise ValueError('unsupported_destination_branch')
            for pattern in _patterns(stmt.condition, program):
                rules.append({'match': pattern, 'action': 'allow'})
            # A matching branch always returns, so a following else-if
            # or independent if is evaluated only after a miss.
            if stmt.else_branch is not None:
                statements(stmt.else_branch)

    statements(program.body)
    if not rules:
        raise ValueError('empty_destination_policy')
    return routes.Policy({'schema': 1, 'rules': rules})


def _preview(program, digest, policy, targets):
    rows = []
    for line, url in targets:
        normalized, host = pac._parse_target_url(url)
        if not pac._public_service_name(host):
            raise ValueError('unsupported_destination_name')
        decision = routes.dry_run(policy, url, public_gateway=True)
        try:
            match = pac._match(program, digest, normalized, host)
        except pac.CorporatePACError as exc:
            if exc.code != 'no_matching_rule':
                raise
            match = None
        if (policy._decide(host)['action'] == 'allow') != (match is not None):
            raise ValueError('destination_policy_mismatch')
        rows.append({
            'input_line': line, 'pac_rule_line': match.rule_line if match else None,
            'action': decision['action'], 'rule': decision['rule'], 'reason': decision['reason'],
        })
    return rows


def convert(args):
    """Report only line numbers and decisions. The new JSON contains only rules."""
    approved, _, proxy_host, _ = pac._parse_proxy_uri(args.approved_proxy)
    if not pac._public_service_name(proxy_host):
        raise ValueError('unsupported_proxy_name')
    program, digest = pac._load_program(args.pac, args.confirm_sha256, require_pin=True, only_proxy=approved)
    policy = _compile(program)
    rows = _preview(program, digest, policy, pac._read_targets(args.urls_file))
    raw = (json.dumps(policy.document(), indent=2) + '\n').encode('utf-8')
    if len(raw) > routes.MAX_BYTES:
        raise ValueError('invalid_policy')
    if args.save_destinations is not None:
        routes.verify_policy_pin(raw, args.confirm_policy_sha256)
        if not Path(args.save_destinations).is_absolute():
            raise ValueError('local_output_required')
        try:
            path = corporate_bundle.local_path(args.save_destinations)
        except ValueError:
            raise ValueError('local_output_required') from None
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        with os.fdopen(os.open(path, flags, 0o600), 'wb') as stream:
            stream.write(raw)
    elif args.confirm_policy_sha256 is not None:
        raise ValueError('specify_output')
    return {
        'mode': 'destinations_only', 'upstream_pinned': False, 'applied': False,
        'saved': args.save_destinations is not None, 'pac_sha256': digest,
        'policy_sha256': hashlib.sha256(raw).hexdigest(), 'rule_count': len(policy.rules), 'rows': rows,
    }
