"""Review and explicitly install one HTTPS PAC for an existing personal gateway."""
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


def _replace(path, stamp, content):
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
                    or _stamp(staged) != stage_stamp or _stamp(path) != stamp):
                raise pac.CorporatePACError('pac_changed')
            os.replace(stage, path.name if fd is not None else path, src_dir_fd=fd, dst_dir_fd=fd)
        except BaseException:
            if stage in created:
                with suppress(OSError):
                    if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(stage, dir_fd=fd)
            raise


def _compare(previous, current, hosts, mixed):
    rows = []
    summary = {'total': len(hosts), 'unchanged': 0, 'newly_allowed': 0, 'newly_blocked': 0, 'blocked': 0}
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


def _review(args, remote, path, proxy):
    hosts = args.confirm_owned_host
    direct = direct_hosts(hosts, args.confirm_direct_host)
    old_direct = direct_hosts(hosts, args.expect_direct_host)
    stamp = _stamp(path)
    try:
        previous = pac._program_bytes(pac._read_local_bytes(path, 'pac'), args.expect_pac_sha256,
                                      require_pin=True, only_proxy=None)
        before = connect_matches(previous, proxy, hosts, old_direct, allow_missing=True)
    except pac.CorporatePACError as exc:
        return {**pac._error_report(exc), 'source': 'previous_pac'}
    if _stamp(path) != stamp:
        raise pac.CorporatePACError('pac_changed')

    # Bind approval to the existing file instance as well as both pins.
    # A stale review cannot authorize even another GET under different inputs.
    inputs = ['personal-pac-v1', str(path), stamp, previous[1], args.pac_url,
              args.confirm_sha256.lower(), proxy, args.confirm_owned_host]
    if direct or old_direct:
        inputs.extend((args.expect_direct_host, args.confirm_direct_host))
    token = hashlib.sha256(json.dumps(inputs, separators=(',', ':')).encode()).hexdigest()
    confirm = args.confirm_update_sha256
    if confirm is not None and (not pac._SHA256_RE.fullmatch(confirm)
                                or not hmac.compare_digest(token, confirm.lower())):
        raise pac.CorporatePACError('pac_update_mismatch')

    raw = pac._download(remote)
    current = pac._program_bytes(raw, args.confirm_sha256, require_pin=True, only_proxy=None)
    after = connect_matches(current, proxy, hosts, direct, allow_missing=True)
    rows, summary = _compare(before, after, hosts, bool(direct or old_direct))
    if _stamp(path) != stamp:
        raise pac.CorporatePACError('pac_changed')
    report = {'ok': not summary['blocked'], 'applied': False, 'upstream_pinned': True, 'fallback_disabled': True,
              'proxy_redacted': True, 'target_redacted': True, 'previous_pac_sha256': previous[1],
              'pac_sha256': current[1], 'rows': rows, 'summary': summary}
    if summary['blocked']:
        return dict(report, code='pac_update_blocked')
    if previous[1] == current[1]:
        return dict(report, code='pac_unchanged')
    if confirm is None:
        return dict(report, code='pac_update_preview', update_sha256=token)
    try:
        _replace(path, stamp, raw)
    except OSError:
        raise pac.CorporatePACError('pac_update_failed') from None
    return {**report, 'code': 'pac_updated', 'applied': True}


def update(args, remote):
    for name in args.confirm_owned_host:
        check_owned_host(name)
    try:
        proxy = corporate_pac_policy.approved_proxy(args.approved_proxy[0])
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
            return _review(args, remote, path, proxy)
    except pac.CorporatePACError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise pac.CorporatePACError('private_pac_required') from None
