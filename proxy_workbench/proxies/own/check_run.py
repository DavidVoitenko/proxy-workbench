"""Provider limits, check dispatch and durable result handling on the private desk."""
from __future__ import annotations

import asyncio
from collections import Counter
import json
from pathlib import Path
import sqlite3
import threading
import time

from . import history as personal_history
from ..checks import engine
from proxy_workbench.base import secrets as vaults


def _scan_check_certificates(data_dir):
    """Read the saved Scan certificate switch without importing the web layer."""
    settings_path = Path(data_dir) / 'gui-settings.json'
    try:
        if settings_path.is_symlink() or not settings_path.is_file():
            return True
        raw = json.loads(settings_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return True
    if isinstance(raw, dict) and raw.get('check_certificates') is False:
        return False
    return True


class PersonalChecksMixin:
    """Run a selection against the owning desk's lock, queue and vaults."""

    def _save_provider_limits(self, limits):
        from .desk import PersonalError, _limit_digest
        # The file vault serializes the whole RAM database. Its normal save
        # path re-locks on failure and discards the unsaved in-memory copy.
        conn = self._db['file']
        try:
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('CREATE TABLE IF NOT EXISTS private_provider_limits('
                             'digest BLOB PRIMARY KEY NOT NULL, ceiling INTEGER NOT NULL)')
                # An incompatible schema must not be reported as a successful reset.
                conn.execute('SELECT digest, ceiling FROM private_provider_limits LIMIT 0')
                conn.execute('DELETE FROM private_provider_limits')
                conn.executemany('INSERT INTO private_provider_limits(digest, ceiling) VALUES(?,?)',
                                 ((_limit_digest(key), count) for key, count in limits.items()))
        except sqlite3.Error:
            raise PersonalError('vault_write') from None
        self._save_file()

    def _limits(self, body):
        from .desk import (
            CHECK_WORKERS, MAX_ROWS, PersonalError, _connect, _effective_limits,
            _file_limits, _provider_labels, _provider_name,
        )
        if self.closed:
            raise PersonalError('unavailable')
        storage = body.get('storage', 'session')
        if body:
            if 'limits' not in body or set(body) - {'limits', 'storage'}:
                raise PersonalError('invalid_request')
            if self.running or self.sync.busy:
                raise PersonalError('busy')
            if storage not in ('session', 'file'):
                raise PersonalError('select_storage')
            if storage == 'file' and self._file is None:
                raise PersonalError('vault_locked')
            if type(body['limits']) is not dict or len(body['limits']) > MAX_ROWS:
                raise PersonalError('invalid_limits')
        if 'system' not in self._db and self.path.exists():
            self._db['system'] = _connect(self.path)
        names, file_names = {}, {}
        for store, conn in self._db.items():
            labels = _provider_labels(conn)
            if store == 'file':
                file_names = labels
            for key, label in labels.items():
                names[key] = min(label, names.get(key, label))
        saved = _file_limits(self._db['file'], file_names) if self._file is not None else {}
        if body:
            replacement = {}
            allowed = file_names if storage == 'file' else names
            for name, count in body['limits'].items():
                if (type(name) is not str or not 1 <= len(name) <= 80 or not name.isprintable()
                        or type(count) is not int or not 1 <= count <= CHECK_WORKERS):
                    raise PersonalError('invalid_limits')
                key = _provider_name(name).casefold()
                if key not in allowed:
                    raise PersonalError('unknown_provider')
                if key in replacement:
                    raise PersonalError('invalid_limits')
                replacement[key] = count
            if storage == 'file':
                if saved is None and replacement:
                    raise PersonalError('invalid_limits')
                self._save_provider_limits(replacement)
                saved = replacement
            else:
                self._provider_limits = replacement
        limits = _effective_limits(self._provider_limits, saved or {})
        if body and storage == 'session' and self.listener:
            self._refresh_listener_limit()
        queue = self._check_queue
        active, queued, limited = {}, {}, []
        if queue is not None:
            for key, pending in queue.pending.items():
                if key not in names:
                    continue
                if queue.active[key]:
                    active[names[key]] = queue.active[key]
                if pending:
                    queued[names[key]] = len(pending)
                    shared_full = (queue.slots is not None and queue.slots.key == key
                                   and queue.slots.snapshot()['limited'])
                    if shared_full or queue.active[key] == queue.limits.get(key):
                        limited.append(names[key])
        result = dict(providers=sorted(names.values(), key=str.casefold),
                      limits={names[k]: n for k, n in limits.items() if k in names},
                      global_limit=CHECK_WORKERS, running=self.running, active=active, queued=queued,
                      limited=limited)
        if self._file is not None:
            result.update(file_unlocked=True, file_limits_invalid=saved is None,
                          file_providers=sorted((names[key] for key in file_names), key=str.casefold),
                          file_limits={names[k]: n for k, n in (saved or {}).items()},
                          session_limits={names[k]: n for k, n in self._provider_limits.items() if k in names})
        return result

    def _admission_limits(self, items):
        from .desk import PersonalError, _effective_limits, _file_limits, _provider_labels, _provider_name
        # Checks and listener creation can both be the first action after unlock.
        if self._file is None:
            return self._provider_limits
        conn = self._db['file']
        labels = _provider_labels(conn)
        saved = _file_limits(conn, labels)
        if saved is None and any(item['storage'] == 'file' or _provider_name(item['provider']).casefold() in labels
                                 for item in items):
            raise PersonalError('invalid_limits')
        return _effective_limits(self._provider_limits, saved or {})

    def _refresh_listener_limit(self):
        from .desk import PersonalError
        listener = self.listener
        if listener is None:
            return
        key = listener.slots.key
        try:
            limits = self._admission_limits([dict(storage=listener.storage, provider=key)])
        except (PersonalError, sqlite3.Error):
            listener.slots.set_limit(0)
        else:
            listener.slots.set_limit(limits.get(key))

    def start(self, items, body, *, launch_limits=None, manual=False, original=None, scheduled=None,
              reviewed_task=None):
        from .desk import PersonalError, _CheckQueue, _effective_limits, in_use
        from . import profiles as personal_profiles, recovery as personal_recovery
        if (getattr(self.listener, 'scrapoxy_members', None) or getattr(self.listener, 'via', None)) and any(
                in_use(self.listener, row['id']) for row in items):
            raise PersonalError('disconnect_first')
        keep = body.get('keep_remaining', False)
        if type(keep) is not bool or (keep and (not manual or original is not None)):
            raise PersonalError('invalid_request')
        stores = {row['storage'] for row in items}
        savable = stores in ({'system'}, {'file'})
        if keep and not savable:
            raise PersonalError('check_plan_storage')
        try:
            task, config, minutes = personal_profiles.validate(body)
            if 'check_certificates' not in body and not _scan_check_certificates(self.path.parent):
                config['check_certificates'] = False
            if manual:
                from . import check as personal_check
                task = personal_check.bind_manual_ca(self.path.parent, task, config)
                if reviewed_task is not None and task != reviewed_task:
                    raise PersonalError('check_profile_changed')
                if original is not None and (task, config['exit_lookup'], minutes) != original.spec:
                    raise PersonalError('check_profile_changed')
        except (ValueError, KeyError, TypeError):
            raise PersonalError('invalid_target') from None
        personal_recovery.check_delay(self, items, config)
        rules = engine.load_local_denylist(self.path.parent)
        engine._require_readable_denylist(rules)
        if any(item['status'] in ('expired', 'delete_pending') for item in items):
            raise PersonalError('invalid_selection')
        retry = body.get('retry_quarantined', False)
        if type(retry) is not bool:
            raise PersonalError('invalid_request')
        count = len(items)
        items = list(personal_profiles.eligible(items, task, minutes, retry, time.time()))
        if not items:
            raise PersonalError('interval_active')
        # File labels may have expired since the last listener update.
        # Validate its own provider even when the selection is unrelated.
        self._refresh_listener_limit()
        limits = self._admission_limits(items)
        remaining = None
        if manual or scheduled:
            remaining = personal_recovery.Remaining(items, task, config, minutes, retry, original=original)
        if scheduled:
            limits = scheduled.begin(remaining, items, limits)
        if keep:
            remaining.saved = personal_recovery.Saved.create(self, items, remaining, limits)
        elif isinstance(original, personal_recovery.Saved):
            remaining.saved = original
            limits = _effective_limits(limits, original.ceilings)
        elif manual and savable and (original is None or original.storage):
            if original:
                limits = _effective_limits(limits, original.ceilings)
            remaining.pin(self, items, config, limits, original)
        self.stop.clear()
        self.progress = dict(checked=0, total=len(items), skipped=count - len(items))
        # A schedule can still be collecting the previous job's result when
        # a new manual check starts. Each worker owns a fresh pair of counters.
        self.outcomes = Counter()
        self._check_queue = _CheckQueue(items, limits, self.listener.slots if self.listener else None,
                                       launch_limits=launch_limits, manual=manual)
        self._check_queue.remaining = remaining
        self._check_queue.scheduled = scheduled
        resuming = original is not None or bool(scheduled and scheduled.resuming)
        self._check_queue.network = (personal_recovery.NetworkWindow(items, task, resuming=resuming)
                                     if remaining else None)
        self._check_queue.batch = (personal_recovery.EncryptedBatch(self._file, config)
                                   if remaining and remaining.saved and remaining.saved.storage == 'file' else None)
        self.worker = threading.Thread(target=self._worker, args=(items, config, rules), daemon=True,
                                       name='personal-check')
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = self._check_queue = None
            raise PersonalError('unavailable') from None
        # The desk lock still excludes the worker's first admission and save.
        if self._check_queue.batch:
            self._file.reuse_check_credentials(True)
        if manual:
            self._remaining = None if remaining.saved else remaining
        return dict(started=True)

    def _require_batch_vault(self, batch):
        from .desk import PersonalError
        if self._file is None or self._file.unlock_id != batch.unlock_id:
            self.stop.set()
            self.progress['error'] = 'vault_locked'
            raise PersonalError('vault_locked')
        try:
            self._file.require_current(batch.unlock_id)
        except Exception as exc:
            self.stop.set()
            self.progress['error'] = 'vault_locked'
            self._discard_file(exc)

    def _flush_checks(self, queue):
        """One short private transaction and one complete seal before acknowledging any row."""
        batch = queue.batch
        if not batch or not batch.rows:
            return
        rows = batch.drain()
        try:
            self._require_batch_vault(batch)
            self._commit_checks(queue, batch.config, rows)
        except Exception:
            self.stop.set()
            self.progress['error'] = 'vault_locked' if self._file is None else 'unavailable'
            raise

    def _commit_checks(self, queue, config, rows):
        """Called under the desk lock. Ordinary checks supply a single receipt."""
        from . import check as personal_check
        from .desk import PersonalError, _skip_checks
        saved = queue.remaining.saved if queue.remaining else None
        conn = self._db[rows[0].storage]
        confirmed = []
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            for row in rows:
                if row.status is not None:
                    if not personal_history.record(conn, row.identifier, row.revision, config['targets'][0],
                                                   row.observation, row.latency, row.stamp, country=row.country,
                                                   **row.facts):
                        if queue.batch:
                            raise PersonalError('check_selection_changed')
                        continue
                    changed = conn.execute('UPDATE personal SET checked_at=?,latency_ms=?,status=?,country=? '
                                           'WHERE id=? AND revision=?',
                                           (row.stamp, row.latency, row.status, row.country,
                                            row.identifier, row.revision))
                    if changed.rowcount != 1:
                        raise PersonalError('check_selection_changed')
                if saved:
                    saved.consume_id(conn, row.identifier)
                confirmed.append(row)
            # Approval may have changed between the reply and the group
            # boundary. Reject the entire unsealed group in that case.
            if queue.batch and '_manual_ca' in config:
                personal_check.require_current_ca(config)
        if queue.batch:
            # A SQLite commit in this vault is still RAM only. No reader,
            # pool or progress callback sees it before durable replacement.
            self._save_file()
        for row in confirmed:
            if queue.remaining:
                queue.remaining.finished(row.identifier)
            if row.status is None:
                _skip_checks(self.progress, 'expired_skipped')
                continue
            comparison = row.facts.get('reference_status')
            if comparison in ('matched', 'changed', 'unverified'):
                counter = 'reference_skipped' if comparison == 'unverified' else 'reference_' + comparison
                self.progress[counter] = self.progress.get(counter, 0) + 1
            self.progress['checked'] += 1
            self.outcomes[row.status] += 1
            for wake, identities in self._pool_wakes.items():
                if (row.identifier, row.revision, row.storage) in identities:
                    wake.set()
            self.trial.on_recorded(row.identifier, row.stamp)

    def _worker(self, items, config, rules, *, check=None):
        from .desk import PersonalError
        try:
            asyncio.run((check or self._check)(items, config, rules))
        except Exception:
            # Never carry a raw transport exception out of this thread.
            with self.lock:
                if self.progress.get('error') != 'vault_locked':
                    self.progress['error'] = 'unavailable'
        finally:
            with self.lock:
                remaining = self._check_queue.remaining
                if remaining is not None and remaining is self._remaining:
                    remaining.settle(self.progress)
                    if not remaining.pending:
                        self._remaining = None
                try:
                    if self._check_queue.batch:
                        self._flush_checks(self._check_queue)
                    else:
                        self._save_file()
                except PersonalError:
                    self.progress['error'] = 'vault_locked'
                except Exception:
                    self.progress['error'] = 'unavailable'
                finally:
                    if self._check_queue.batch and self._file is not None:
                        self._file.reuse_check_credentials(False)
                    self._check_queue = None
                    self.trial.on_finished()

    async def _check(self, items, config, rules):
        from .desk import PersonalError, _PrivateCheckRun, _skip_checks
        from . import desk as personal, check as personal_check, recovery as personal_recovery
        queue = self._check_queue
        reference = personal_check.content_reference(config)
        limiter = _PrivateCheckRun(queue.rate, config, self.stop, items)
        network = queue.network
        limiter.scheduled = queue.scheduled

        def record(rows):
            for row in rows:
                if queue.batch:
                    queue.batch.add(row)
                    if queue.batch.due():
                        self._flush_checks(queue)
                else:
                    self._commit_checks(queue, config, (row,))

        saved = queue.remaining.saved if queue.remaining is not None else None
        if queue.remaining is not None:
            def remember_delay(when):
                # Persist the header immediately, even when stopping the
                # response races the completion of a different worker.
                with self.lock:
                    self.progress['retry_at'] = when
                    if queue.scheduled:
                        queue.scheduled.delay(self, config, when)
                    if saved and saved.storage in self._db:
                        if queue.batch:
                            self._require_batch_vault(queue.batch)
                        saved.delay(self, config, when)
            limiter.on_delay = remember_delay
        countries = quality = run = None
        if config.get('exit_lookup'):
            from .exit_country import ExitCountries
            from .trial_exit_quality import Snapshot
            # The trial pins its sources before launching this worker. Never
            # take a second snapshot or inherit a previous worker's tags.
            with self.lock:
                run = self.trial._worker_run()
            quality = Snapshot.configured() if run is None else run.get('exit_quality')
            countries = ExitCountries(self.path.parent)
            if countries.problem:
                with self.lock:
                    self.progress['error'] = 'geo_unavailable'

        async def consume():
            while True:
                with self.lock:
                    if queue.scheduled and not queue.scheduled.permitted():
                        self.stop.set()
                    if self.closed or self.stop.is_set() or limiter.backoff:
                        return
                    if queue.batch and queue.batch.due():
                        self._flush_checks(queue)
                    selected = queue.take(self.progress)
                    if selected is None and not queue.ready:
                        return
                if selected is None:
                    await asyncio.sleep(.05)
                    continue
                key, item = selected
                measurement = None
                try:
                    with self.lock:
                        if self.closed or self.stop.is_set():
                            return
                        if queue.batch:
                            self._require_batch_vault(queue.batch)
                        if item['expires'] and personal.date.fromisoformat(item['expires']) < personal.date.today():
                            if queue.batch:
                                queue.batch.add(personal_recovery.Receipt(
                                    item['id'], item['revision'], item['storage'], time.time()))
                                continue
                            if saved:
                                conn = self._db[saved.storage]
                                with conn:
                                    conn.execute('BEGIN IMMEDIATE')
                                    saved.consume(conn, item)
                            if queue.remaining is not None:
                                queue.remaining.finished(item['id'])
                            _skip_checks(self.progress, 'expired_skipped')
                            continue
                        store = self._store(item['storage'])
                        access = self._access(store, item)
                        options = {'countries': countries} if countries else {}
                        if run is not None:
                            self.trial.prepare_exit_observer(options)
                        elif quality is not None:
                            options['exit_observer'] = quality.observe
                    endpoint = vaults.parse_endpoint(item['proxy'], normalizer=engine.normalize_custom)
                    measurement = await personal_check.check_one(
                        store, access, endpoint, config, limiter, rules, check_certificates=True, **options)
                    status, latency, country, observation, transferred, family = measurement
                    # A trace locates the TCP deadline but cannot distinguish
                    # a lost route from a dead proxy. Keep the raw lesson and
                    # no_reply signal even when the outage window never fills.
                    if observation == 'proxy_timeout':
                        observation = 'timeout'
                except (PersonalError, vaults.SecretError):
                    status, latency, country, observation, transferred, family = 'vault_locked', None, None, 'vault_locked', 0, None
                finally:
                    with self.lock:
                        queue.release(key)
                with self.lock:
                    if self.closed or self.stop.is_set():
                        return
                    if '_manual_ca' in config:
                        personal_check.require_current_ca(config)
                    comparison = None
                    if reference is not None:
                        comparison = getattr(measurement, 'reference_status', None)
                        if comparison not in ('matched', 'changed'):
                            comparison = 'unverified'
                    # A companion file can request a pause after the primary GET
                    # succeeded. Keep the service result and stop future dispatch.
                    pause = getattr(measurement, 'reference_pause', None)
                    if network and (limiter.backoff or status == 'network_down' or pause == 'network_down'):
                        # The first explicit pause also protects pending
                        # observations and later errors already in flight.
                        network.pause()
                        if (not limiter.backoff.get('proxy_status') and limiter.backoff.get('target_status')
                                and config['targets'][0]['url'].lower().startswith('https://')):
                            self.progress['target_pause'] = limiter.backoff['target_status']
                    if limiter.backoff.get('proxy_status'):
                        self.progress['proxy_pause'] = limiter.backoff['proxy_status']
                    else:
                        self.progress.pop('proxy_pause', None)
                    if pause and limiter.backoff:
                        self.progress['error'] = pause
                        if limiter.backoff.get('next_attempt_at'):
                            self.progress['retry_at'] = limiter.backoff['next_attempt_at']
                    if status in ('target_unavailable', 'network_down', 'network_uncertain', 'unavailable'):
                        self.progress['error'] = status
                        if status == 'network_down' and limiter.backoff.get('local_resource'):
                            self.progress['local_resource'] = limiter.backoff['local_resource']
                        else:
                            self.progress.pop('local_resource', None)
                        if limiter.backoff:
                            # No receipt is committed during service backoff.
                            if reference is not None:
                                self.progress['reference_skipped'] = self.progress.get('reference_skipped', 0) + 1
                            if limiter.backoff.get('next_attempt_at'):
                                self.progress['retry_at'] = limiter.backoff['next_attempt_at']
                                if saved:
                                    remember_delay(self.progress['retry_at'])
                            return
                    labels = None
                    if quality is not None and observation == 'passed' and family:
                        tag = item['id'] if run is None else run.get('exit_tags', {}).get(item['id'])
                        labels = quality.observation(tag)
                    if saved and saved.storage not in self._db:
                        return
                    receipt = personal_recovery.Receipt(
                        item['id'], item['revision'], item['storage'], time.time(), status, observation, latency,
                        country, dict(traffic_bytes=transferred, family=family, exit_quality=labels,
                                      lesson=getattr(measurement, 'lesson', None),
                                      service_tls=getattr(measurement, 'service_tls', None),
                                      country_evidence=getattr(measurement, 'country_evidence', None),
                                      reference_status=comparison,
                                      reference_parts=getattr(measurement, 'reference_parts', None),
                                      reference_encoding=getattr(measurement, 'reference_encoding', None),
                                      https_connect=getattr(measurement, 'https_connect', None),
                                      cert_forged=getattr(measurement, 'cert_forged', None)))
                    rows = [receipt]
                    if network:
                        no_reply = getattr(measurement, 'no_reply', status in ('timeout', 'dns_error'))
                        refusal = getattr(measurement, 'target_refusal', None)
                        host = endpoint.host if no_reply or refusal else None
                        rows = network.observe(host, receipt, no_reply, refusal)
                        if network.paused and not limiter.backoff:
                            limiter.pause_window(refusal)
                            if refusal is None:
                                self.progress['error'] = 'network_uncertain'
                            else:
                                self.progress.update(error='target_unavailable', target_pause=refusal,
                                                     repeated_status=refusal)
                    record(rows)

        async with asyncio.TaskGroup() as group:
            # Only these tasks and their shared lookups inherit manual DNS.
            token = personal_check.manual_dns.set(queue.remaining is not None and queue.scheduled is None)
            try:
                workers = [group.create_task(consume()) for _ in range(min(queue.workers, len(items)))]
            finally:
                personal_check.manual_dns.reset(token)
            while workers:
                if self.stop.is_set():
                    for task in workers:
                        task.cancel()
                    break
                _, workers = await asyncio.wait(workers, timeout=.1)
                # Even a single fast result before a stalled reply is sealed
                # on time. No timer thread, extra writer or background key.
                if queue.batch:
                    with self.lock:
                        if queue.batch.due():
                            self._flush_checks(queue)
        with self.lock:
            if reference is not None and network and network.deferred_replies:
                self.progress['reference_skipped'] = (self.progress.get('reference_skipped', 0)
                                                       + network.deferred_replies)
            if network and network.held and not self.closed and not self.stop.is_set():
                if '_manual_ca' in config:
                    personal_check.require_current_ca(config)
                record(network.release())
