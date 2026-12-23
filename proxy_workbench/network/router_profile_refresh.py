"""Owner-approved local router refresh. No subscription client or router access."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import hashlib
import json
import os
import time

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.vpn.clients import policy_review as device_policy_review
from proxy_workbench.vpn import distribution as vpn_distribution
from .router_profile import MAX_BYTES, MAX_SELECTION, _prepare, _review
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.grants import DEFAULT_TTL


_SCHEMA = 'openclash-refresh/1'
_REVIEW_SCHEMAS = {'homeproxy': 'homeproxy-refresh/1', 'passwall2': 'passwall2-refresh/1',
                   'podkop': 'podkop-refresh/1', 'openclash': 'openclash-personal-refresh/1'}
_PREVIEW_TTL = 120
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
    path = corporate_bundle.local_path(path)
    if previous is None:
        current = vpn_distribution._destination(path)
    else:
        # Compare two handle revisions. On Windows lstat's ctime can be the
        # creation time, while fstat records metadata changes. _read also
        # checks that the path still names the opened file.
        try:
            with vpn_distribution._read(path) as (_, info):
                current = _revision(info)
        except FileNotFoundError:
            current = None
    if current != previous:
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


def _load(state, binding, schema, *, revoking=False):
    raw, info = _read(state, _STATE_LIMIT, 'approval_unavailable')
    try:
        record = json.loads(raw.decode('ascii'), object_pairs_hook=route_policy.unique_fields)
        checksum = record.pop('checksum')
        if checksum != _digest(record) or record['schema'] not in (_SCHEMA, *_REVIEW_SCHEMAS.values()):
            raise ValueError
        # Withdrawal only needs the original target and paths, even when
        # the personal database has disappeared.
        if revoking and schema == _SCHEMA and record['schema'] == _REVIEW_SCHEMAS['openclash']:
            schema = record['schema']
        if record['schema'] != schema or record['binding'] != binding:
            raise VpnError('approval_mismatch')
        if record.get('revoked') is True:
            raise VpnError('refresh_revoked')
        fields = {'schema', 'binding', 'options', 'policy', 'members', 'count', 'outputs'}
        if schema in _REVIEW_SCHEMAS.values():
            if type(record['issued']) is not int:
                raise ValueError
            if set(record) == {'schema', 'binding', 'preview', 'issued'} and type(record['preview']) is str:
                return record, _revision(info)
            fields.add('issued')
        if (set(record) != fields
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


def _client(values):
    name, path, digest = values
    kind, _, version = name.partition('@')
    if kind != 'sing-box':
        raise VpnError('invalid_client_pin')
    device_bundle_check.approved_minimum(kind, version)
    return version, device_bundle_check.Pin(path, digest.lower())


def _validate(output, version, pin):
    # Podkop supplies the tag. Wrap just the exported object for sing-box check.
    config = _encode(dict(outbounds=[dict(json.loads(output), tag='podkop')]))
    checked = device_bundle_check.check('sing-box', version, pin, config)
    if checked['status'] != 'passed':
        raise VpnError(checked['status'])
    return dict(program='sing-box', installed_version=checked['installed_version'], status='passed')


def _approval(record):
    # A legitimate local watch may replace the file while keeping the
    # exact same grant. Changes to any approved input require a new URL.
    return _digest({key: value for key, value in record.items() if key != 'outputs'})


def _pass(args, source, target, state, fd, parent, measurements, deliver=None):
    live = args.personal_checks is not None
    reviewed = args.target != 'openclash' or live
    schema = _REVIEW_SCHEMAS[args.target] if reviewed else _SCHEMA
    preview = args.preview or args.preview_refresh
    confirming = args.save or args.enable_refresh
    once = args.preview or args.save
    binding = _digest([str(source), str(target), parent.st_dev, parent.st_ino])
    settings = [args.max_exits, args.max_bytes, args.include_credentials]
    if reviewed:
        settings.extend([args.input_format, str(measurements)])
    if live:
        settings.append('personal-checks')
    if args.check_client:
        version, pin = _client(args.check_client[0])
        settings.append(['sing-box', version, pin.path, pin.sha256])
    if once:
        settings.append('one-time')
    options = _digest(settings)
    previous = current = old_state = None
    enrolling = preview or confirming
    if enrolling:
        if os.path.lexists(target) or (not reviewed and os.path.lexists(state)):
            raise VpnError('output_exists')
        if reviewed and (confirming or os.path.lexists(state)):
            pending, old_state = _load(state, binding, schema)
            if 'preview' not in pending:
                raise VpnError('output_exists')
            if confirming and not pending['issued'] <= time.time() < pending['issued'] + _PREVIEW_TTL:
                raise VpnError('preview_expired')
    else:
        record, old_state = _load(state, binding, schema, revoking=args.revoke_refresh)
        if args.revoke_refresh:
            _save(fd, parent, state, old_state, dict(schema=record['schema'], binding=binding, revoked=True))
            return dict(code='refresh_revoked')
        if 'preview' in record:
            raise VpnError('confirmation_required')
        if options != record['options']:
            raise VpnError('approval_mismatch')
        if reviewed and not record['issued'] <= time.time() < record['issued'] + DEFAULT_TTL:
            raise VpnError('approval_expired')
        current, current_info = _read(target, MAX_BYTES, 'refresh_conflict')
        previous = _revision(current_info)
        if _stamp(current, current_info) not in record['outputs']:
            raise VpnError('refresh_conflict')

    raw, source_info = _read(source, device_policy_review._MAX_BYTES, 'input_unavailable')
    inputs = {source: _revision(source_info)}
    if reviewed:
        from . import router_profile_home, router_profile_personal

        if args.target == 'openclash':
            entries, tags = router_profile_personal.clash_candidates(raw)
        else:
            entries, trim = router_profile_home.candidates(args, raw, measured=measurements is not None)
        evidence = results = None
        if live:
            if any(entry.username is not None for entry in entries):
                raise VpnError('personal_selection_unavailable')
            endpoints = [entry.endpoint.canonical for entry in entries]
            if not enrolling and [_digest(endpoint) for endpoint in endpoints] != record['members']:
                # Never look up other accounts if someone edits the approved selection.
                raise VpnError('selection_changed')
            identities, results = router_profile_personal.snapshot(measurements, endpoints)
        elif measurements is not None:
            evidence, info = _read(measurements, MAX_BYTES, 'measurements_unavailable')
            inputs[measurements] = _revision(info)
        if args.target == 'openclash':
            rows = endpoints
            output, report, profile, deadline = router_profile_personal.prepare_clash(args, raw, tags, results)
        else:
            output, report, rows, profile, deadline = router_profile_home.prepare(
                args, raw, source_info, entries, trim, evidence, results)
        if live:
            report['check_source'] = 'personal'
            profile = [profile, identities, hashlib.sha256(raw).hexdigest()]
        policy = _digest([args.input_format, profile])
    else:
        doc = _review(raw)
        rows = doc['proxies']
        if len(rows) > MAX_SELECTION:
            raise VpnError('invalid_limit')
        policy = _digest(['proxy-groups' in doc, doc['rules']])
    members = [_digest(row) for row in rows]
    if not enrolling:
        if policy != record['policy']:
            raise VpnError('policy_changed')
        if not set(members).issubset(record['members']):
            raise VpnError('unapproved_exit')
        # Only an unranked OpenClash subscription can supply a subset.
        if len(members) != len(record['members']) and (reviewed or len(members) != record['count']):
            raise VpnError('incomplete_selection')
        if reviewed and measurements and members != record['members']:
            raise VpnError('selection_changed')
    if not reviewed:
        output, report = _prepare(raw, args.max_exits, args.max_bytes, args.include_credentials)
    if enrolling:
        record = dict(schema=schema, binding=binding, options=options, policy=policy,
                      members=members, count=report['exits'])
    elif report['exits'] != record['count']:
        raise VpnError('profile_too_large')

    if reviewed and enrolling:
        # Keep the proof private. The receipt only carries a random review
        # code, never a public digest of credentials or of the source file.
        token = os.urandom(16).hex() if preview else args.confirm_preview
        issued = int(time.time()) if preview else pending['issued']
        proof = _digest([token, issued, record, report, list(inputs.values()), hashlib.sha256(output).hexdigest(),
                         hashlib.sha256(evidence).hexdigest() if evidence else results])
        if confirming and proof != pending['preview']:
            raise VpnError('preview_expired')
        record['issued'] = issued

    if args.check_client:
        report['client_check'] = _validate(output, version, pin)

    def check_inputs():
        if live and router_profile_personal.snapshot(measurements, endpoints) != (identities, results):
            raise VpnError('selection_changed')
        for path, stamp in inputs.items():
            _check(path, stamp)
        if reviewed:
            now = time.time()
            if enrolling and not issued <= now < issued + _PREVIEW_TTL:
                raise VpnError('preview_expired')
            if not record['issued'] <= now < record['issued'] + DEFAULT_TTL:
                raise VpnError('approval_expired')
            if now >= deadline:
                raise VpnError('checks_expired' if measurements else 'snapshot_expired')

    check_inputs()
    _check(target, previous)
    _check(state, old_state)
    if reviewed and not once:
        report['expires_at'] = record['issued'] + DEFAULT_TTL
    if preview:
        _save(fd, parent, state, old_state, dict(schema=schema, binding=binding, preview=proof, issued=issued))
        return dict(report, code='preview', preview_token=token, preview_expires_at=issued + _PREVIEW_TTL)
    if deliver is not None:
        # Keep the publisher lock through delivery. A remote read cannot
        # trigger a local output replacement, reapproval or executable.
        if not live or enrolling or args.check_client or args.include_credentials:
            raise VpnError('invalid_arguments')
        return deliver(output, record, min(deadline, report['expires_at']))
    if output == current:
        return dict(report, code='unchanged')

    with _stage(fd, target, output) as staged:
        if args.save:
            # Consume only our pending review. A one-time export never creates
            # a refresh grant, even if publishing fails and must be retried.
            check_inputs()
            _check(state, old_state)
            os.unlink(state if fd is None else state.name, dir_fd=fd)
            _publish(fd, parent, staged, target, previous)
            return dict(report, code='saved')
        # Journal both sides before the single atomic profile commit. If
        # replacement fails, the exact old file remains eligible for retry.
        record['outputs'] = [_stamp(output, staged[1])]
        if current is not None:
            record['outputs'].append(_stamp(current, current_info))
        state_info = _save(fd, parent, state, old_state, record)
        try:
            persisted, published = _load(state, binding, schema)
            if persisted != record or published[:2] != (state_info.st_dev, state_info.st_ino):
                raise VpnError('refresh_conflict')
            check_inputs()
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


def run(args, *, deliver=None):
    try:
        source = corporate_bundle.local_path(args.input)
        checks = args.personal_checks if args.personal_checks is not None else args.measurements
        measurements = corporate_bundle.local_path(checks) if checks is not None else None
    except (OSError, ValueError):
        raise VpnError('input_unavailable') from None
    try:
        target = corporate_bundle.local_path(args.output)
        state = target.with_name('.' + target.name + '.refresh.json')
        paths = [source, target, state] + ([measurements] if measurements else [])
        if len(set(paths)) != len(paths) or any(path.name == '.pwb-router.lock' for path in paths):
            raise VpnError('invalid_arguments')
        if args.personal_checks is not None:
            reserved = {measurements.with_name(measurements.name + ext) for ext in ('-journal', '-wal', '-shm')}
            reserved.add(measurements.with_name('denylist.txt'))
            if reserved.intersection((source, target, state)):
                raise VpnError('invalid_arguments')
        with _locked(target.parent) as (fd, parent):
            return _pass(args, source, target, state, fd, parent, measurements, deliver)
    except VpnError:
        raise
    except FileExistsError:
        raise VpnError('refresh_conflict') from None
    except (OSError, ValueError, NotImplementedError):
        raise VpnError('output_unavailable') from None
