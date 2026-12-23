"""Read-only VPN readiness diagnostics. No command or report authorizes a tunnel."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path

from . import conflicts as vpn_conflicts, distribution as vpn_distribution, leaks as vpn_leaks
from .policy import policy as vpn_policy
from .exits import Exit, Trust
from .personal import MAX_SELECTION


# Build facts, independent of user input and of the external core's features.
# The Unix command gate has no privileged executor. The desktop config is
# explicitly TUN/DNS-off, rejects UDP in the core only and has no kill switch.
_MISSING = {
    'helper': 'privileged_helper_unavailable',
    'tun': 'system_tunnel_unavailable',
    'firewall': 'kill_switch_unavailable',
    'dns': 'system_dns_enforcement_unavailable',
    'ipv6': 'system_ipv6_enforcement_unavailable',
    'datagrams': 'system_udp_quic_enforcement_unavailable',
    'recovery': 'tunnel_recovery_unavailable',
}
_CORE_FAILURES = {
    'not_installed', 'unsupported_platform', 'invalid_manifest', 'unsafe_path',
    'unsafe_permissions', 'private_storage_unavailable', 'changed_file',
    'untrusted_version', 'binary_mismatch',
}


def _item(state, code, **details):
    return dict(state=state, code=code, **details)


def _core(data):
    try:
        status = vpn_distribution.status(data)
    except (OSError, ValueError, TypeError, RuntimeError):
        return _item('unknown', 'core_status_unavailable')
    if type(status) is not dict or type(status.get('code')) is not str:
        return _item('unknown', 'core_status_unavailable')
    code = status['code']
    if status.get('ok') is True and code == 'ok':
        return _item('passed', 'pinned_binary_verified')
    if status.get('ok') is False and code in _CORE_FAILURES:
        return _item('failed', code)
    return _item('unknown', 'storage_error' if code == 'storage_error' else 'core_status_unavailable')


def _selection(exits):
    # Only an in-process selection resolved by the trusted caller. Do not
    # decrypt, serialize, log or even inspect credentials for diagnostics.
    if exits is None:
        return _item('unknown', 'selection_not_supplied', count=None)
    if type(exits) not in (list, tuple):
        return _item('failed', 'invalid_selection', count=None)
    count = len(exits)
    if not 1 <= count <= MAX_SELECTION:
        return _item('failed', 'selection_size', count=count)
    if any(type(item) is not Exit or item.trust is not Trust.OWN for item in exits):
        return _item('failed', 'unapproved_exit', count=count)
    if len({item.id for item in exits}) != count:
        return _item('failed', 'duplicate_exit', count=count)
    return _item('passed', 'approved_selection', count=count)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class DestinationReview:
    """Trusted application inputs, never a request body or a saved verdict."""
    policy: vpn_policy.Policy
    app: str
    target: str
    revision: int
    profile_id: str
    check: vpn_policy.ExitCheck
    resolution: vpn_policy.Resolution
    pinned_addresses: tuple[str, ...]


def _destination(review, exits):
    if (type(review) is not DestinationReview or type(review.policy) is not vpn_policy.Policy
            or type(review.profile_id) is not str or type(review.resolution) is not vpn_policy.Resolution):
        return _item('failed', 'invalid_destination_review')
    if type(exits) not in (tuple, list) or len(exits) != 1:
        return _item('failed', 'destination_exit_required')
    # Re-evaluate the exact selected object with the current clock. An exit ID
    # or a previously successful decision cannot establish today's binding.
    result = review.policy.decide(review.target, app=review.app, exit=exits[0], revision=review.revision,
                                  profile_id=review.profile_id, check=review.check, resolution=review.resolution)
    if not result:
        return _item('failed', result.reason)
    pins = review.pinned_addresses
    if (type(pins) is not tuple or len(pins) != len(result.addresses)
            or any(type(pin) is not str or len(pin) > 45 for pin in pins)
            or tuple(sorted(pins)) != result.addresses):
        return _item('failed', 'destination_pins_changed')
    return _item('passed', 'destination_checked')


def _leaks(raw):
    if raw is None:
        return _item('unknown', 'not_supplied', channels={}, complete=False)
    return leak_check(vpn_leaks.evaluate_json(raw))


def leak_check(report):
    """Project the local evaluator's result onto the redacted desktop fields."""
    verdict = report['verdict']
    if verdict == 'invalid_input':
        return _item('failed', verdict, reason=report['reason'], channels={}, complete=False)
    states = {'no_leak_observed': 'passed', 'leak_signal': 'failed', 'incomplete': 'unknown'}
    channels = {}
    for name, row in report['checks'].items():
        # A known leak can take precedence over a missing baseline or policy.
        # Keep coverage separate from the verdict even in that case.
        complete = (row['verdict'] != 'incomplete' and row['before_count'] > 0
                    and row['outside_count'] is not None)
        channels[name] = _item(states[row['verdict']], row['reason'], complete=complete,
                               before_state=row['before_state'], after_state=row['after_state'],
                               before_count=row['before_count'], after_count=row['after_count'])
    complete = all(channels[name]['complete'] for name in vpn_leaks.CHANNELS)
    return _item(states[verdict], verdict, channels=channels, complete=complete,
                 address_kind=report['address_kind'],
                 **({'timezone': report['timezone']} if 'timezone' in report else {}))


def _conflicts(raw):
    if raw is None:
        return _item('unknown', 'not_supplied', findings=[], complete=False)
    try:
        # Deliberately omit data_dir. Only the supplied snapshot is in scope.
        report = vpn_conflicts.analyze_bytes(raw)
    except (TypeError, ValueError, KeyError, OverflowError):
        # Malformed nested fields can fail inside a format-specific parser.
        return _item('failed', 'invalid_input', reason='invalid_document', findings=[], complete=False)
    verdict = report['verdict']
    if verdict == 'invalid_input':
        return _item('failed', verdict, reason=report['reason'], findings=[], complete=False)
    states = {'no_conflict_observed': 'passed', 'conflict_signal': 'failed',
              'review_needed': 'unknown', 'incomplete': 'unknown'}
    findings = [{key: row[key] for key in ('code', 'basis', 'severity', 'count')}
                for row in report['findings']]
    return _item(states[verdict], verdict, findings=findings, complete=report['complete'])


def evidence_checks(*, leaks=None, conflicts=None):
    """Analyze the submitted bytes without inspecting the installation or vault."""
    return dict(leaks=_leaks(leaks), conflicts=_conflicts(conflicts))


def assess(data, *, exits=None, leaks=None, conflicts=None, destination=None):
    """Assess a pinned installation, resolved Exit objects and original export bytes.

    The caller owns approval and revalidation. No credentials, pool handles,
    file names or commands can be supplied through either evidence document.
    """
    checker = os.name == 'posix' and hasattr(os, 'O_NOFOLLOW')
    if os.name == 'nt':
        from .windows import core as vpn_core_windows
        checker = vpn_core_windows.supported()
    checks = dict(core=_core(data),
                  checker=_item('passed', 'checker_supported') if checker else _item('failed', 'check_unavailable'),
                  exits=_selection(exits), **evidence_checks(leaks=leaks, conflicts=conflicts))
    required = ['core', 'checker', 'exits']
    if destination is not None:
        checks['destination'] = _destination(destination, exits)
        required.append('destination')
    checks.update({name: _item('failed', code) for name, code in _MISSING.items()})
    return dict(version=1, checks=checks,
                can_check_config=all(checks[name]['state'] == 'passed' for name in required),
                leak_evidence_complete=checks['leaks']['complete'],
                can_enable_tunnel=False)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"code":"invalid_arguments","can_enable_tunnel":false}\n')


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.vpn_readiness', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, type=Path, help='Workbench data folder for pinned core status')
    parser.add_argument('--leaks', help='paired observations JSON, see docs/vpn/vpn-leaks.md')
    parser.add_argument('--conflicts', help='saved route export, see docs/vpn/vpn-conflicts.md')
    args = parser.parse_args(argv)
    exports, errors = {}, {}
    for name in ('leaks', 'conflicts'):
        path = getattr(args, name)
        if path is None:
            continue
        try:
            if path.startswith(('//', '\\\\')):
                raise vpn_conflicts.ExportError('unsafe_path')
            exports[name] = vpn_conflicts.read_export(path)
        except vpn_conflicts.ExportError as exc:
            errors[name] = exc.reason
    report = assess(args.data, **exports)
    for name, reason in errors.items():
        report['checks'][name].update(state='failed', code='invalid_input', reason=reason)
    print(json.dumps(report, sort_keys=True))
    return 3 if any(row['code'] == 'invalid_input' for row in report['checks'].values()) else 0


if __name__ == '__main__':
    raise SystemExit(main())
