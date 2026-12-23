"""One owner-reviewed pair of fixed HTTPS targets through selected private accesses."""
from __future__ import annotations

import asyncio
from collections import Counter
from contextlib import nullcontext
from datetime import date
from functools import partial
import hashlib
import json
import secrets
import threading
import time

import httpx

from proxy_workbench.sites import ipv6_pair, ipv6_pair_site
from . import desk as personal, check as personal_check, check_ipv6 as personal_check_ipv6
from . import history_family as personal_history_family, pair_recheck as retry, recovery as personal_recovery
from . import pair_resume as resume
from ..checks import engine
from proxy_workbench.base import secrets as vaults
from .desk import PersonalError


_SELECTION = {'ids', 'expected_accesses'}
_DUAL = ('target', 'ipv4', 'ipv6')
_SITE = ('target', 'ipv6', 'echo', 'echo_ipv6')


def action(desk, items, name, body):
    """Called under the desk lock after checking the exact selection and revisions."""
    if len(items) > ipv6_pair.MAX_ROWS or not _SELECTION <= body.keys():
        raise PersonalError('family_selection')
    if name == 'family-history':
        if body.keys() != _SELECTION:
            raise PersonalError('invalid_request')
        rules = engine.load_local_denylist(desk.path.parent)
        result = retry.history_and_choices(desk, items, rules, changes=True)[0]
        if 'changes' in result and any(item['storage'] == 'file' for item in items):
            try:
                desk._file.require_current(desk._file.unlock_id)
            except (OSError, personal.file_vault.VaultError):
                raise PersonalError('vault_changed') from None
        return result
    preview = body.get('action') == 'preview'
    separate = 'echo' in body
    names = _SITE if separate else _DUAL
    echo = body.get('target_echo', False)
    fields = _SELECTION | {'action', *names}
    recheck = separate and 'select' in body
    resuming = separate and 'resume' in body
    if resuming:
        fields |= {'run', 'resume'}
    elif recheck:
        fields |= {'run', 'select'}
        if not preview and 'confirm_unconfirmed' in body:
            fields.add('confirm_unconfirmed')
    if not preview:
        fields |= {'ticket', 'trust_proxies', 'confirm_owned'}
    if not separate and 'target_echo' in body:
        fields.add('target_echo')
    if (not preview and body.get('action') != 'start'
            or type(echo) is not bool or body.keys() != fields):
        raise PersonalError('invalid_request')
    if any(item['status'] in ('expired', 'delete_pending') for item in items):
        raise PersonalError('family_selection')
    if desk.listener and desk.listener.access_id in body['ids']:
        raise PersonalError('disconnect_first')
    values = [body[k] for k in names]
    if not preview and (body['trust_proxies'] is not True or body['confirm_owned'] != values):
        raise PersonalError('family_stale')
    rules = engine.load_local_denylist(desk.path.parent)
    if rules.error or rules.invalid:
        raise PersonalError('invalid_denylist')
    try:
        if separate:
            hosts = {vaults.parse_endpoint(row['proxy'], normalizer=engine.normalize_custom).host for row in items}
            configs = ipv6_pair_site.configs_for(*values, rules, hosts)
        else:
            configs = ipv6_pair.configs_for(*values, values, target_echo=echo)
    except ValueError as exc:
        if separate and str(exc) == 'target_denied':
            raise PersonalError('family_denied') from None
        raise PersonalError('family_site' if separate else 'family_target') from None
    personal_recovery.check_delay(desk, items, configs[0])
    if separate:
        personal_recovery.check_delay(desk, items, configs[1])
    bindings = [(row['storage'], row['id'], row['revision'], row['proxy']) for row in items]
    jobs = last = None
    extra = {}
    original = items
    if resuming:
        jobs, started, last, missing, resume_scope = resume.plan(desk, items, rules, body, values)
        extra = dict(run=body['run'], resume=body['resume'], missing=missing)
        items = [item for item in items if item['id'] in jobs]
    elif recheck:
        jobs, started, duplicate = retry.plan(desk, items, rules, body, values)
        extra = dict(run=body['run'], select=body['select'], unconfirmed=duplicate)
        items = [item for item in items if item['id'] in jobs]
    scope = hashlib.sha256(json.dumps([bindings, values, echo, extra, rules.digest]).encode()).digest()
    v6 = configs[1]['targets'][0]['ipv6_pin']['address']
    identity = ([values[0], v6, values[2], configs[0]['targets'][0]['ipv6_pin']['address']]
                if separate else [*values[:2], v6])
    fingerprint = hashlib.sha256(json.dumps(identity).encode()).digest()
    code = fingerprint.hex()[:12]
    if preview:
        ticket = secrets.token_hex(16)
        desk._family_preview = ticket, scope, time.monotonic() + personal.PREVIEW_SECONDS
        count = sum(len(sides) for _, sides in jobs.values()) if jobs else 2 * len(items)
        return dict(ticket=ticket, code=code, requests=count, target_echo=echo, **extra)
    plan, desk._family_preview = desk._family_preview, None
    if not plan or body['ticket'] != plan[0] or scope != plan[1] or time.monotonic() >= plan[2]:
        raise PersonalError('family_stale')

    desk._refresh_listener_limit()
    queue = personal._CheckQueue(items, desk._admission_limits(items), desk.listener.slots if desk.listener else None,
                                 launch_limits=dict(workers=1, rate=ipv6_pair.RATE))
    queue.scheduled = queue.batch = queue.remaining = None
    uses_file = any(item['storage'] == 'file' for item in original)
    if uses_file:
        queue.unlock_id = desk._file.unlock_id
        desk._require_batch_vault(queue)
    queue.jobs = jobs
    queue.targets = values if separate else None
    queue.resuming = resuming
    queue.resume_scope = resume_scope if resuming else None
    queue.recheck = recheck
    queue.original = original
    queue.last = last
    queue.run = body['run'] if jobs else secrets.token_hex(16)
    queue.code = code
    queue.first_side = personal_history_family.ECHO_SIDE if separate else 4
    queue.started = started if jobs else time.time()
    if not jobs:
        if separate:
            resume.start(desk, queue, items)
        else:
            personal_history_family.start_dual(desk._db, items, queue.run, queue.started, fingerprint, echo)
        if uses_file:
            desk._save_file()
    desk.stop.clear()
    desk.progress = dict(checked=0, total=len(items), skipped=0, family_run=queue.run)
    desk.outcomes = Counter()
    desk._check_queue = queue
    desk.worker = threading.Thread(target=desk._worker, args=(items, configs, rules),
                                   kwargs=dict(check=partial(_check, desk)),
                                   name='private-family-check', daemon=True)
    try:
        desk.worker.start()
    except RuntimeError:
        desk.worker = desk._check_queue = None
        desk.progress = {}
        raise PersonalError('unavailable') from None
    return dict(started=True, run=queue.run)


class _Limiter(personal._PrivateCheckRun):
    """One sequential provider slot. Mark only an actual transport handoff."""

    dispatched_side = False
    reserve = None

    def dispatched(self):
        if self.reserve and not self.dispatched_side:
            self.reserve()
        super().dispatched()
        self.dispatched_side = True


async def _check(desk, items, configs, rules):
    queue = desk._check_queue
    targets = [config['targets'][0] for config in configs]
    limiter = _Limiter(queue.rate, dict(configs[0], targets=targets), desk.stop, items)

    if queue.last:
        limiter.next = time.perf_counter() + max(0, queue.last + limiter.interval - time.time())

    def delay(when):
        with desk.lock:
            if desk.closed:
                return
            desk.progress['retry_at'] = when
            for storage in {item['storage'] for item in queue.original}:
                conn = desk._db[storage]
                if queue.targets and personal_recovery._has(conn, 'private_family_resume'):
                    conn.execute('UPDATE private_family_resume SET retry_at=? WHERE run=?', (when, queue.run))
                personal_recovery.record_delay(desk, storage, secrets.token_bytes(16), limiter.current_config, when)

    limiter.on_delay = delay

    async def consume():
        while not limiter.backoff and not desk.stop.is_set():
            with desk.lock:
                selected = queue.take(desk.progress)
                if selected is None and not queue.ready:
                    return
            if selected is None:
                await asyncio.sleep(.05)
                continue
            key, item = selected
            try:
                with desk.lock:
                    if desk.closed or desk.stop.is_set():
                        return
                    if item['expires'] and date.fromisoformat(item['expires']) < date.today():
                        personal._skip_checks(desk.progress, 'expired_skipped')
                        continue
                    if item['storage'] == 'file':
                        desk._require_batch_vault(queue)
                    store = desk._store(item['storage'])
                    access = desk._access(store, item)
                    endpoint = vaults.parse_endpoint(item['proxy'], normalizer=engine.normalize_custom)
                network = nullcontext()
                if queue.resuming:
                    network = resume.Network(queue.run, queue.jobs[item['id']][0])
                elif configs[0]['exit_lookup']:
                    network = personal_check_ipv6.PairNetwork(queue.run)
                with network as path:
                    stop = await _pair(desk, queue, item, store, access, endpoint, configs, limiter, rules, path)
                with desk.lock:
                    desk.progress['checked'] += 1
                    if path and path.changed:
                        desk.progress['error'] = 'network_uncertain'
                        return
                if stop:
                    return
            finally:
                with desk.lock:
                    queue.release(key)

    try:
        async with asyncio.timeout(ipv6_pair.DEADLINE):
            async with asyncio.TaskGroup() as group:
                task = group.create_task(consume())
                while not task.done():
                    if desk.stop.is_set():
                        task.cancel()
                        break
                    await asyncio.wait([task], timeout=.05)
    except TimeoutError:
        with desk.lock:
            desk.progress['family_deadline'] = True
    with desk.lock:
        if desk.stop.is_set():
            desk.progress['family_stopped'] = True
        if limiter.backoff:
            detail = limiter.backoff
            if detail['stop_reason'] == 'LOCAL_NETWORK_UNAVAILABLE':
                desk.progress.update(error='network_down', local_resource=detail.get('local_resource'))
            else:
                desk.progress.update(error='target_unavailable', target_pause=detail.get('target_status'),
                                     proxy_pause=detail.get('proxy_status'))


async def _pair(desk, queue, item, store, access, endpoint, configs, limiter, rules, path):
    binding = None
    versions = (queue.first_side, 6)
    if queue.jobs:
        binding, versions = queue.jobs[item['id']]
        if not retry.current(desk, queue, item, binding, rules):
            return True
    elif queue.targets:
        binding = retry.Binding.create(queue.run, queue.targets, item, path.tag)
    observed_before = 0
    address = None

    def save(version, status, ms=None, size=0, observed=None):
        with desk.lock:
            if desk.closed:
                return
            echo = None
            if path:
                if binding:
                    binding.matches(queue.run, None, path)
                expected = observed_before + 1 if binding else (2 if version == 6 else 1)
                proof = path.proof(expected)
                echo = (observed if status == 'passed' else None, proof)
            update = queue.recheck or bool(binding and limiter.dispatched_side)
            personal_history_family.save_attempt(store.conn, item, queue.run, queue.started, queue.code,
                                                 version, status, ms, size, echo=echo, binding=binding,
                                                 recheck=update, targets=queue.targets,
                                                 address=address, resumed=queue.resuming,
                                                 socket_path=path.path if binding else None)
            if item['storage'] == 'file':
                desk._save_file()

    limiter.dispatched_side = False
    # Pin a single validated proxy address for both sequential requests.
    # An admission failure never triggers another lookup or another login.
    if rules.match(endpoint.canonical):
        if not queue.jobs:
            save(queue.first_side, 'local_denied')
        return False
    try:
        async with asyncio.timeout(configs[0]['connect_timeout']):
            address = await personal_check.resolve_address(endpoint)
        if queue.first_side == personal_history_family.ECHO_SIDE and any(
                address == config['targets'][0]['ipv6_pin']['address'] for config in configs):
            raise ValueError('proxy_matches_target')
        if binding and not binding.matches(queue.run, address, path):
            return True
    except ValueError:
        if queue.jobs:
            with desk.lock:
                desk.progress['error'] = 'local_denied'
            return True
        save(queue.first_side, 'local_denied')
        return False
    except OSError as exc:
        if (local := engine.local_os_error(exc)) is not None:
            personal_check._network_down(limiter, local)
            if not queue.jobs:
                save(queue.first_side, 'network_down')
            return True
        if queue.jobs:
            with desk.lock:
                desk.progress['error'] = 'dns_error'
            return True
        save(queue.first_side, 'dns_error')
        return False

    def reserve():
        with desk.lock:
            if not retry.current(desk, queue, item, binding, rules):
                raise asyncio.CancelledError
            if queue.resuming and not resume.current(desk, queue, configs):
                raise asyncio.CancelledError
            # A lost reply must require duplicate consent, even after a second interruption.
            save(version, 'interrupted')

    for version, config in zip((queue.first_side, 6), configs):
        if version not in versions:
            continue
        observed_before = path.observed if path else 0
        limiter.current_config = config
        limiter.reserve = reserve if binding else None
        if desk.stop.is_set() or limiter.backoff or path and path.changed:
            return True
        if item['storage'] == 'file':
            with desk.lock:
                desk._require_batch_vault(queue)
        limiter.dispatched_side = False
        refusal = None
        try:
            result = await personal_check._single(store, access, endpoint, config, limiter, rules, address=address)
            state, ms, _, status, size, observed = result
            lesson = getattr(result, 'lesson', None) or {}
            if lesson.get('status') in (401, 403, 451) and not lesson.get('proxy_status'):
                refusal = lesson['status']
            if state == 'timeout' or status == 'proxy_timeout':
                status = 'timeout'
        except asyncio.CancelledError:
            if limiter.dispatched_side:
                save(version, 'interrupted')
            raise
        except (OSError, httpx.TransportError) as exc:
            status = 'timeout' if isinstance(exc, (TimeoutError, httpx.TimeoutException)) else 'unknown'
            ms, size, observed = None, 0, None
        if queue.jobs and not limiter.dispatched_side:
            # A local denial must never replace an unconfirmed attempt.
            with desk.lock:
                desk.progress['error'] = status
            return True
        save(version, status, ms, size, observed)
        if refusal or limiter.backoff or status in ('target_unavailable', 'network_down', 'blocked', 'verification_required'):
            with desk.lock:
                desk.progress['error'] = 'network_down' if status == 'network_down' else 'target_unavailable'
                if refusal:
                    desk.progress['target_pause'] = refusal
            return True
        if status in ('auth_required', 'auth_failed', 'local_denied', 'vault_locked', 'proxy_error'):
            return False
    return False
