"""Review and explicitly install one local or HTTPS PAC for an existing personal gateway."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from contextlib import ExitStack, suppress
from pathlib import Path

from . import corporate_bundle, corporate_pac_policy, group_plan
from . import corporate_pac as pac
from .corporate_pac_gateway import check_owned_host, connect_matches, direct_hosts
from .corporate_pac_port import _stamp
from .maintenance import exclusive_lock
from .proxybroker_serve import _regular


def _backup(path, stamp, content, digest):
    """Reuse only an identical private snapshot. Never overwrite another file."""
    target = path.with_name(f'previous-{digest}.pac')
    try:
        parent = path.parent.lstat()
        if (parent.st_dev, parent.st_ino) != stamp[:2] or _stamp(path) != stamp:
            raise ValueError
        try:
            target.lstat()
        except FileNotFoundError:
            corporate_bundle.publish_private_file(target, content, expected_parent=parent)
        saved = _stamp(target)
        if saved[:2] != stamp[:2] or pac._read_local_bytes(target, 'pac') != content or _stamp(target) != saved:
            raise ValueError
        return target, saved
    except (OSError, RuntimeError, ValueError):
        raise pac.CorporatePACError('pac_backup_failed') from None


def _replace(path, stamp, content, checks):
    """Stage in the same private directory. Never truncate the active file."""
    with corporate_bundle._directory(path.parent) as fd:
        if fd is not None:
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != stamp[:2]:
                raise pac.CorporatePACError('pac_changed')
        name = '.pac-' + os.urandom(16).hex()
        stage = name if fd is not None else path.parent / name
        created = {}
        try:
            corporate_bundle._write(fd, stage, content, created)
            staged = path.parent / name
            stage_stamp = _stamp(staged)
            if (not os.path.samestat(created[stage], staged.lstat())
                    or pac._read_local_bytes(staged, 'pac') != content
                    or _stamp(staged) != stage_stamp
                    or any(_stamp(file) != expected for file, expected in checks)
                    or _stamp(path) != stamp):
                raise pac.CorporatePACError('pac_changed')
            os.replace(stage, path.name if fd is not None else path, src_dir_fd=fd, dst_dir_fd=fd)
        except BaseException:
            if stage in created:
                with suppress(OSError):
                    if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(stage, dir_fd=fd)
            raise


def _compare(previous, current, hosts, mixed, rotating):
    rows = []
    summary = {'total': len(hosts), 'unchanged': 0, 'newly_allowed': 0, 'newly_blocked': 0, 'blocked': 0}
    if rotating:
        summary['proxy_changed'] = 0
    if mixed:
        summary.update(new_direct=0, to_proxy=0)
    for position, host in enumerate(hosts, 1):
        before, after = previous[host], current[host]
        change = 'unchanged'
        if (before is None) != (after is None):
            change = 'newly_blocked' if after is None else 'newly_allowed'
        elif before != after:
            change = pac._change(before, after)
        summary[change] += 1
        summary['blocked'] += after is None
        row = dict(position=position, previous_rule_line=before.rule_line if before else None,
                   rule_line=after.rule_line if after else None, change=change, action='allow' if after else 'block')
        if mixed:
            if before is None and after and after.decision == 'direct':
                summary['new_direct'] += 1
            row.update(previous_route=before.decision if before else None, route=after.decision if after else None)
        rows.append(row)
    return rows, summary


def _review(args, remote, path, proxy, old_proxy):
    hosts = args.confirm_owned_host
    direct = direct_hosts(hosts, args.confirm_direct_host)
    old_direct = direct_hosts(hosts, args.expect_direct_host)
    stamp = _stamp(path)
    try:
        installed = pac._read_local_bytes(path, 'pac')
        previous = pac._program_bytes(installed, args.expect_pac_sha256, require_pin=True, only_proxy=None)
        before = connect_matches(previous, old_proxy, hosts, old_direct, allow_missing=True)
    except pac.CorporatePACError as exc:
        return {**pac._error_report(exc), 'source': 'previous_pac'}
    if _stamp(path) != stamp:
        raise pac.CorporatePACError('pac_changed')

    # Bind approval to the existing file instance as well as both pins.
    # A stale review cannot authorize even another GET under different inputs.
    if not pac._SHA256_RE.fullmatch(args.confirm_sha256 or ''):
        raise pac.CorporatePACError('pac_pin_required')
    checks = []
    candidate = None
    source = args.pac_url
    if remote is None:
        if not Path(args.pac).is_absolute():
            raise pac.CorporatePACError('local_pac_required')
        candidate = corporate_bundle.local_path(args.pac)
        candidate_stamp = _stamp(candidate)
        checks.append((candidate, candidate_stamp))
        source = ['local', str(candidate), candidate_stamp]
    inputs = ['personal-pac-v2', str(path), stamp, previous[1], source,
              args.confirm_sha256.lower(), old_proxy, proxy, hosts, args.expect_direct_host,
              args.confirm_direct_host, args.keep_previous]
    token = hashlib.sha256(json.dumps(inputs, separators=(',', ':')).encode()).hexdigest()
    confirm = args.confirm_update_sha256
    if confirm is not None and (not pac._SHA256_RE.fullmatch(confirm)
                                or not hmac.compare_digest(token, confirm.lower())):
        raise pac.CorporatePACError('pac_update_mismatch')

    raw = pac._download(remote) if remote is not None else pac._read_local_bytes(candidate, 'pac')
    current = pac._program_bytes(raw, args.confirm_sha256, require_pin=True, only_proxy=None)
    after = connect_matches(current, proxy, hosts, direct, allow_missing=True)
    rows, summary = _compare(before, after, hosts, bool(direct or old_direct), old_proxy != proxy)
    if _stamp(path) != stamp or any(_stamp(file) != expected for file, expected in checks):
        raise pac.CorporatePACError('pac_changed')
    report = {'ok': not summary['blocked'], 'applied': False, 'upstream_pinned': True, 'fallback_disabled': True,
              'proxy_redacted': True, 'target_redacted': True, 'previous_pac_sha256': previous[1],
              'pac_sha256': current[1], 'rows': rows, 'summary': summary,
              'upstream_changed': old_proxy != proxy, 'previous_proxy_scheme': old_proxy.split(':')[0],
              'proxy_scheme': proxy.split(':')[0], 'keep_previous': args.keep_previous}
    if summary['blocked']:
        return dict(report, code='pac_update_blocked')
    if previous[1] == current[1]:
        return dict(report, code='pac_unchanged')
    if confirm is None:
        return dict(report, code='pac_update_preview', update_sha256=token)
    try:
        if args.keep_previous:
            checks.append(_backup(path, stamp, installed, previous[1]))
            report['backup_sha256'] = previous[1]
        _replace(path, stamp, raw, checks)
    except (OSError, RuntimeError, ValueError) as exc:
        code = exc.code if isinstance(exc, pac.CorporatePACError) else 'pac_update_failed'
        if report.pop('backup_sha256', None):
            backup, saved = checks[-1]
            with suppress(OSError, RuntimeError, ValueError):
                if _stamp(backup) == saved:
                    report['backup_sha256'] = previous[1]
        return dict(report, ok=False, code=code)
    return {**report, 'code': 'pac_updated', 'applied': True}


def _installed_state(path, expected):
    # Never claim the original survived a concurrent file change.
    with suppress(OSError, RuntimeError, ValueError):
        stamp = _stamp(path)
        content = pac._read_local_bytes(path, 'pac')
        pac._verify_sha256_pin(expected, hashlib.sha256(content).hexdigest())
        if _stamp(path) == stamp:
            return 'previous'
    return 'unverified'


def update(args, remote):
    for name in args.confirm_owned_host:
        check_owned_host(name)
    try:
        proxy = corporate_pac_policy.approved_proxy(args.approved_proxy[0])
        old_proxy = proxy if args.expect_proxy is None else corporate_pac_policy.approved_proxy(args.expect_proxy)
    except ValueError:
        raise pac.CorporatePACError('invalid_approved_proxy') from None
    if not Path(args.personal_pac).is_absolute():
        raise pac.CorporatePACError('local_data_required')
    try:
        data = group_plan._check_folder(corporate_bundle.local_path(args.personal_pac))
        path = data / 'corporate-pac' / 'proxy.pac'
        with ExitStack() as stack:
            if args.confirm_update_sha256 is not None:
                lock = data / group_plan.LOCK
                _regular(lock, missing=True)
                try:
                    stack.enter_context(exclusive_lock(lock))
                except RuntimeError:
                    raise pac.CorporatePACError('gui_or_manager_busy') from None
            try:
                result = _review(args, remote, path, proxy, old_proxy)
            except pac.CorporatePACError as exc:
                result = pac._error_report(exc)
            except (OSError, RuntimeError, ValueError):
                result = pac._error_report(pac.CorporatePACError('private_pac_required'))
            if args.confirm_update_sha256 is not None and not result['ok']:
                result['installed_pac'] = _installed_state(path, args.expect_pac_sha256)
            return result
    except pac.CorporatePACError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise pac.CorporatePACError('private_pac_required') from None
