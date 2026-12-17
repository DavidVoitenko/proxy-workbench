"""Owner-approved local OpenClash refresh. No subscription client or router access."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import hashlib
import json
import os

from . import corporate_bundle, device_policy_review, route_policy, vpn_distribution
from .router_profile import MAX_BYTES, MAX_SELECTION, _prepare, _review
from .vpn_exits import VpnError


_SCHEMA = 'openclash-refresh/1'
_STATE_LIMIT = 8192


def _encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode('ascii')


def _digest(obj):
    return hashlib.sha256(_encode(obj)).hexdigest()


def _read(path, limit, code):
    try:
        with vpn_distribution._read(corporate_bundle.local_path(path)) as (stream, info):
            if not 0 < info.st_size <= limit:
                raise VpnError(code)
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size:
                raise VpnError(code)
            return raw, info
    except VpnError:
        raise
    except (OSError, ValueError):
        raise VpnError(code) from None


def _stamp(raw, info):
    # Rename may change ctime. Bind the exact staged inode and bytes across it.
    return _digest([info.st_dev, info.st_ino, info.st_mtime_ns, hashlib.sha256(raw).hexdigest()])


def _check(path, previous):
    if vpn_distribution._destination(corporate_bundle.local_path(path)) != previous:
        raise VpnError('refresh_conflict')


def _revision(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def _locked(parent):
    """Lock a stable object across replacements. Release it between polls."""
    before = parent.lstat()
    vpn_distribution._safe(before, directory=True)
    with corporate_bundle._directory(parent) as fd:
        if fd is not None:
            import fcntl
            if not os.path.samestat(before, os.fstat(fd)):
                raise VpnError('refresh_conflict')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise VpnError('refresh_busy') from None
            yield fd, before
        else:
            # Windows cannot lock the directory itself.
            import msvcrt
            lock = parent / '.pwb-router.lock'
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except FileExistsError:
                pass
            original = lock.lstat()
            vpn_distribution._safe(original)
            with lock.open('rb') as stream:
                if not os.path.samestat(original, os.fstat(stream.fileno())):
                    raise VpnError('refresh_conflict')
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise VpnError('refresh_busy') from None
                yield fd, before


@contextmanager
def _stage(fd, path, raw):
    name = '.pwb-router-' + os.urandom(16).hex()
    stage = path.parent / name
    relative = stage if fd is None else name
    created = {}
    try:
        corporate_bundle._write(fd, relative, raw, created)
        data, info = _read(stage, len(raw), 'output_unavailable')
        if not os.path.samestat(info, created[relative]) or data != raw:
            raise VpnError('refresh_conflict')
        yield stage, info
    finally:
        if relative in created:
            with suppress(OSError):
                if os.path.samestat(created[relative], os.stat(relative, dir_fd=fd, follow_symlinks=False)):
                    os.unlink(relative, dir_fd=fd)


def _publish(fd, parent, staged, target, previous):
    path, info = staged
    _check(path, _revision(info))
    if not os.path.samestat(parent, corporate_bundle.local_path(target).parent.lstat()):
        raise VpnError('refresh_conflict')
    vpn_distribution._safe(target.parent.lstat(), directory=True)
    _check(target, previous)
    if previous is None:
        corporate_bundle._publish(fd, path if fd is None else path.name, target if fd is None else target.name)
    elif fd is None:
        os.replace(path, target)
    else:
        os.replace(path.name, target.name, src_dir_fd=fd, dst_dir_fd=fd)


def _load(state, binding):
    raw, info = _read(state, _STATE_LIMIT, 'approval_unavailable')
    try:
        record = json.loads(raw.decode('ascii'), object_pairs_hook=route_policy.unique_fields)
        checksum = record.pop('checksum')
        if checksum != _digest(record) or record['schema'] != _SCHEMA:
            raise ValueError
        if record['binding'] != binding:
            raise VpnError('approval_mismatch')
        if record.get('revoked') is True:
            raise VpnError('refresh_revoked')
        if (set(record) != {'schema', 'binding', 'options', 'policy', 'members', 'count', 'outputs'}
                or type(record['count']) is not int or type(record['members']) is not list
                or not 1 <= record['count'] <= len(record['members']) <= MAX_SELECTION
                or type(record['outputs']) is not list or not 1 <= len(record['outputs']) <= 2):
            raise ValueError
        return record, _revision(info)
    except VpnError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
        raise VpnError('invalid_approval') from None


def _save(fd, parent, state, previous, record):
    raw = _encode(dict(record, checksum=_digest(record)))
    with _stage(fd, state, raw) as staged:
        _publish(fd, parent, staged, state, previous)
        return staged[1]


def _pass(args, source, target, state, fd, parent):
    binding = _digest([str(source), str(target), parent.st_dev, parent.st_ino])
    options = _digest([args.max_exits, args.max_bytes, args.include_credentials])
    previous = current = old_state = None
    if args.enable_refresh:
        if os.path.lexists(target) or os.path.lexists(state):
            raise VpnError('output_exists')
    else:
        record, old_state = _load(state, binding)
        if args.revoke_refresh:
            _save(fd, parent, state, old_state, dict(schema=_SCHEMA, binding=binding, revoked=True))
            return dict(code='refresh_revoked')
        if options != record['options']:
            raise VpnError('approval_mismatch')
        current, current_info = _read(target, MAX_BYTES, 'refresh_conflict')
        previous = _revision(current_info)
        if _stamp(current, current_info) not in record['outputs']:
            raise VpnError('refresh_conflict')

    raw, source_info = _read(source, device_policy_review._MAX_BYTES, 'input_unavailable')
    doc = _review(raw)
    if len(doc['proxies']) > MAX_SELECTION:
        raise VpnError('invalid_limit')
    # Bind entire original rows, including omitted credentials, and every
    # rule in order. _review verifies the selector against the ordered rows.
    members = [_digest(row) for row in doc['proxies']]
    policy = _digest(['proxy-groups' in doc, doc['rules']])
    if not args.enable_refresh:
        if policy != record['policy']:
            raise VpnError('policy_changed')
        if not set(members).issubset(record['members']):
            raise VpnError('unapproved_exit')
        if len(members) not in (record['count'], len(record['members'])):
            raise VpnError('incomplete_selection')
    output, report = _prepare(raw, args.max_exits, args.max_bytes, args.include_credentials)
    if args.enable_refresh:
        record = dict(schema=_SCHEMA, binding=binding, options=options, policy=policy,
                      members=members, count=report['exits'])
    elif report['exits'] != record['count']:
        raise VpnError('profile_too_large')

    _check(source, _revision(source_info))
    _check(target, previous)
    _check(state, old_state)
    if output == current:
        return dict(report, code='unchanged')

    with _stage(fd, target, output) as staged:
        # Journal both sides before the single atomic profile commit. If
        # replacement fails, the exact old file remains eligible for retry.
        record['outputs'] = [_stamp(output, staged[1])]
        if current is not None:
            record['outputs'].append(_stamp(current, current_info))
        state_info = _save(fd, parent, state, old_state, record)
        try:
            persisted, published = _load(state, binding)
            if persisted != record or published[:2] != (state_info.st_dev, state_info.st_ino):
                raise VpnError('refresh_conflict')
            _check(source, _revision(source_info))
            _check(state, published)
            _publish(fd, parent, staged, target, previous)
        except BaseException:
            if args.enable_refresh:
                with suppress(OSError, VpnError):
                    data, info = _read(state, _STATE_LIMIT, 'refresh_conflict')
                    if (os.path.samestat(parent, target.parent.lstat())
                            and os.path.samestat(state_info, info)
                            and data == _encode(dict(record, checksum=_digest(record)))):
                        os.unlink(state if fd is None else state.name, dir_fd=fd)
            raise
    return dict(report, code='refresh_enabled' if args.enable_refresh else 'updated')


def run(args):
    try:
        source = corporate_bundle.local_path(args.input)
    except (OSError, ValueError):
        raise VpnError('input_unavailable') from None
    try:
        target = corporate_bundle.local_path(args.output)
        state = target.with_name('.' + target.name + '.refresh.json')
        if source in (target, state) or '.pwb-router.lock' in (source.name, target.name):
            raise VpnError('invalid_arguments')
        with _locked(target.parent) as (fd, parent):
            return _pass(args, source, target, state, fd, parent)
    except VpnError:
        raise
    except FileExistsError:
        raise VpnError('refresh_conflict') from None
    except (OSError, ValueError, NotImplementedError):
        raise VpnError('output_unavailable') from None
