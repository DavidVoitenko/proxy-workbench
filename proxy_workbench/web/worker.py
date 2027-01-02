"""Worker commands, data locks and deferred rechecks.

Resolve the worker environment, limits and validator when starting a run.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
from contextlib import contextmanager

from .documents import atomic_write, loaded_errors
from . import rechecks as gui_rechecks
from proxy_workbench.base import http_outcomes
from proxy_workbench.base import paths
from .result_scope import normalize_hosting_filter
from proxy_workbench.base.maintenance import clear_runtime, exclusive_lock


MAX_SELECTION = 1000


class WorkerMixin:
    def running(self):
        return self._pending_rechecks.active or (
            self.process is not None and (self.process.poll() is None or self.log_handle is not None))

    @contextmanager
    def data_lock(self):
        with self.mutex:
            with exclusive_lock(self.data/'workbench.lock'):
                yield

    def start(self, payload, max_selection=MAX_SELECTION):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.sources import catalog as source_catalog
        from .app import (
            CHILD_ENV, COUNTRY_BASES, COUNTRY_UNKNOWNS, MAX_BULK_SELECTION, ROOT, secrets, threading, validate,
        )
        with self.mutex:
            if not isinstance(payload, dict):
                raise ValueError('Ожидается JSON объект.')
            if self.running():
                raise ValueError('Проверка уже идёт. Сначала остановите её.')
            action = payload.get('action', 'run')
            if action not in ('run', 'scan', 'recheck', 'recheck_passing', 'collect', 'export'):
                raise ValueError('Неизвестное действие.')

            overlap = payload.get('check_as_collected', False)
            if (type(overlap) is not bool or ('check_as_collected' in payload and
                    (action != 'run' or payload.get('quick_start') is True))):
                raise ValueError('check_as_collected: выберите обычный запуск поиска.')

            selection = None
            export_query = ''
            export_hosting = ''
            export_quick = ''
            if action == 'export':
                if any(isinstance(source, dict) and (source.get('network_type') or 'stable_only' in source)
                       for source in (payload, payload.get('settings'), payload.get('query'))):
                    raise ValueError('Передайте фильтры в условиях текущей выборки.')
                # The worker does not read notes or network facts. Resolve the matching
                # addresses locally, before creating any job or writing files.
                if 'result_query' in payload:
                    if 'selection' in payload or not payload.get('scope_digest'):
                        raise ValueError('Обновите таблицу перед экспортом выборки.')
                    matching = self.resolve_scope(dict(scope='all_matching', query=payload['result_query'],
                                                       scope_digest=payload['scope_digest']))
                    if not matching:
                        raise ValueError('В этой выборке нет строк для экспорта.')
                    payload = dict(payload, selection=matching)
                    max_selection = MAX_BULK_SELECTION
                if 'selection' in payload:
                    values = payload.get('selection')
                    if not isinstance(values, list) or not 1 <= len(values) <= max_selection:
                        raise ValueError(f'Выберите от 1 до {max_selection} прокси для экспорта.')
                    selection = []
                    seen = set()
                    for value in values:
                        if not isinstance(value, str):
                            raise ValueError('Выбран список содержит некорректный адрес прокси.')
                        normalized = core.normalize(value)
                        if normalized is None:
                            raise ValueError('Нужен публичный IP-адрес, порт и протокол без логина или пароля.')
                        if normalized not in seen:
                            seen.add(normalized)
                            selection.append(normalized)
                export_query = payload.get('q', '')
                if not isinstance(export_query, str) or len(export_query) > 100:
                    raise ValueError('Поиск экспорта слишком длинный: максимум 100 символов.')
                export_query = export_query.strip()
                export_hosting = normalize_hosting_filter(payload.get('hosting', ''))
                export_quick = payload.get('quick', '')
                if export_quick not in http_outcomes.QUICK_FILTERS:
                    raise ValueError('Неверный быстрый фильтр экспорта.')
                export_basis = payload.get('country_basis', 'endpoint')
                export_unknown = payload.get('country_unknown', 'exclude')
                if export_basis not in COUNTRY_BASES or export_unknown not in COUNTRY_UNKNOWNS:
                    raise ValueError('Проверьте правила отбора по стране.')
                try:
                    active_profile = (self.data/'last-profile.txt').read_text(encoding='utf-8').strip()
                except (OSError, UnicodeError):
                    active_profile = ''
                if not active_profile or not (self.data/'proxies.sqlite3').is_file():
                    raise ValueError('Сначала запустите проверку.')
                try:
                    db = sqlite3.connect((self.data/'proxies.sqlite3').as_uri()+'?mode=ro', uri=True, timeout=2)
                    try:
                        active = db.execute('SELECT 1 FROM profiles WHERE id=?', (active_profile,)).fetchone()
                    finally:
                        db.close()
                except sqlite3.Error:
                    raise ValueError('Не удалось прочитать активный профиль. Перезапустите проверку.') from None
                if active is None:
                    raise ValueError('Активный профиль не найден. Сначала запустите проверку.')
            elif 'selection' in payload:
                raise ValueError('Выбранные адреса можно экспортировать только действием export.')

            submitted = payload.get('settings')
            if action == 'export':
                # Export controls are deliberately transient. Only scans and collection
                # update the settings that define the next profile.
                settings = validate(self.settings() if submitted is None else submitted)
                if 'hosting' in payload:
                    settings['exclude_hosting'] = export_hosting == 'hide'
                if selection is not None:
                    if 'result_query' in payload and settings['top'] > 0:
                        selection = selection[:settings['top']]
                    settings['top'] = 0
            elif payload.get('quick_start') is True:
                # A wizard run writes the normal transient worker inputs and
                # profile, but never replaces the user's form or local rules.
                if action != 'run' or not isinstance(submitted, dict):
                    raise ValueError('Quick start requires a run with settings.')
                saved = self._read_settings()[0]
                settings = self._prepare_settings(submitted)
                if not settings['want']:
                    raise ValueError('Quick start requires a positive goal.')
                # At its deadline the worker publishes what it has found. A stop would discard that.
                deadline = payload.get('quick_deadline', 180)
                if type(deadline) is not int or not 10 <= deadline <= 180:
                    raise ValueError('Quick start: the deadline is 10 to 180 seconds.')
                settings['watch'] = 0
                settings['use_sources'] = settings['use_sources'] and saved['use_sources']
                catalog = self.source_document()
                enabled = source_catalog.selection_ids(saved)
                if payload.get('quick_all_sources') is not True:
                    quick = next((s for s in catalog['sets'] if s['id'] == 'quick'), None)
                    members = set(source_catalog.set_members(quick)) if quick else set()
                    enabled = [key for key in enabled if key in members]
                selection_doc = dict(saved['source_selection'], selected_ids=enabled)
                allowed = source_catalog.migrate_settings(
                    dict(saved, source_selection=selection_doc), catalog, upgrade_defaults=False)
                # The editor may have removed URLs since the last save.
                allowed_specs = set(allowed['sources']).intersection(saved['sources'])
                settings['sources'] = [spec for spec in settings['sources'] if spec in allowed_specs]
                if not settings['sources']:
                    settings['use_sources'] = False
            else:
                settings = self.save(self.settings() if submitted is None else submitted)
            # F02: the scope of the check is decided before the worker starts,
            # and an unknown collection is refused here instead of becoming a
            # scan of something else.  The publication carries the same scope,
            # so the results table and the export agree with the check.
            scope_collection, saved_list = '', False
            if settings['collection']:
                conn = self.read_connection()
                if conn is not None:
                    try:
                        scope_collection = self.require_collection(conn, settings['collection'])
                        saved_list = scope_collection != schema.PUBLIC_COLLECTION_ID and conn.execute(
                            'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1', (scope_collection,)).fetchone()
                    finally:
                        conn.close()
                elif settings['collection'] != schema.PUBLIC_COLLECTION_ID:
                    raise ValueError('Коллекция не найдена. Проверьте выбранный список.')
            if action in ('run', 'collect') and not settings['proxies'].strip() and (not settings['use_sources'] or not settings['sources']):
                if action == 'collect' or not saved_list:
                    raise ValueError('Включите источники или добавьте свой список прокси.')
                # The chosen list is already saved, so there is nothing to collect. Check it.
                action, overlap = 'scan', False

            selection_path = self.data/'gui-selection.json'
            selection_path.unlink(missing_ok=True)
            if selection is not None:
                core.atomic(selection_path, json.dumps(selection, ensure_ascii=False))
            core.atomic(self.data/'gui-targets.json', json.dumps({
                'targets': settings['targets'], 'request_profile': settings['request_profile'],
                'reputation': settings['reputation'], 'anonymity': settings['anonymity'],
                'speedtest': settings['speedtest']}, ensure_ascii=False))
            core.atomic(self.data/'gui-sources.json', json.dumps(settings['sources']))
            core.atomic(self.data/'gui-input.txt', settings['proxies'])
            self.stop_path.unlink(missing_ok=True)
            core.atomic(self.progress_path, json.dumps(dict(phase='starting', checked=0, candidates=0)))
            command = paths.worker_command('scan' if action in ('recheck', 'recheck_passing') else action,
                       '--data', str(self.data), '--config', str(self.data/'gui-targets.json'),
                       '--sources', str(self.data/'gui-sources.json'), '--input', str(self.data/'gui-input.txt'),
                       '--denylist-file', str(self.data/'denylist.txt'),
                       '--progress-file', str(self.progress_path), '--stop-file', str(self.stop_path))
            if action == 'run' and payload.get('quick_start') is True:
                command.extend(['--check-as-collected', '--cancel-on-goal', '--deadline', str(deadline)])
                if payload.get('quick_no_socks4') is True:
                    command.append('--no-socks4')
            elif overlap:
                # The full form retains its selected sources, goal, pacing,
                # watch interval and protocol. Only overlap the two stages.
                command.append('--check-as-collected')
            elif action == 'run' and 'check_as_collected' in payload:
                # The person cleared the box: every list first, then the check.
                command.append('--no-check-as-collected')
            if selection is not None:
                command.extend(['--selection-file', str(selection_path)])
            if scope_collection and action in ('collect', 'run', 'scan', 'recheck', 'recheck_passing'):
                # A check is a measurement of one collection; the worker reads
                # membership as the candidate set.
                command.extend(['--collection', scope_collection])
            if action == 'export':
                if scope_collection:
                    # The published generation is a statement about the same
                    # collection the check measured.
                    command.extend(['--collection', scope_collection])
                if 'q' in payload:
                    command.extend(['--export-query', export_query])
                if 'hosting' in payload:
                    command.extend(['--export-hosting', export_hosting])
                if 'quick' in payload:
                    command.extend(['--export-quick', export_quick])
                if export_basis != 'endpoint':
                    command.extend(['--country-basis', export_basis])
                if export_unknown != 'exclude':
                    command.extend(['--country-unknown', export_unknown])
            eco_limits = {}
            if getattr(self, 'eco_enabled', False) is True and action in ('run', 'scan', 'recheck', 'recheck_passing'):
                from proxy_workbench.proxies.jobs import eco
                eco_limits = eco.limits(settings)
            for key in ('attempts', 'timeout', 'connect_timeout', 'workers', 'rate', 'max_bytes', 'source_timeout',
                        'min_success', 'top', 'sort', 'min_anonymity', 'protocol', 'max_latency', 'want', 'watch', 'prefilter'):
                command.extend(['--'+key.replace('_', '-'), str(eco_limits.get(key, settings[key]))])
            command.append('--fail-fast' if settings['fail_fast'] else '--no-fail-fast')
            if not settings.get('check_certificates', True):
                command.append('--no-check-certificates')
            elif scope_collection and scope_collection != schema.PUBLIC_COLLECTION_ID:
                command.append('--check-certificates')
            if settings['detect_protocols']:
                command.append('--detect-protocols')
            if settings['exclude_hosting']:
                command.append('--no-hosting')
            command.extend(['--country', settings['countries']])
            reputation = settings['reputation']
            command.append('--local-denylist' if reputation['local_enabled'] else '--no-local-denylist')
            if reputation['dnsbl_enabled']:
                command.append('--dnsbl')
            for zone in reputation['dnsbl_zones']:
                command.extend(['--dnsbl-zone', zone])
            command.extend(['--reputation-timeout', str(reputation['timeout'])])
            if reputation['strict']:
                command.append('--strict-clean')
            if not settings['use_sources']:
                command.append('--no-sources')
            if action == 'recheck':
                command.append('--recheck')
            if action == 'recheck_passing':
                command.append('--recheck-passing')
            self._pending_rechecks = gui_rechecks.PendingRechecks()
            self.job = dict(id=secrets.token_hex(8), action=action, started_at=time.time(),
                            targets=[dict(name=t.get('name', ''), url=core.public_url(t['url'])) for t in settings['targets']],
                            min_success=settings['min_success'], sort=settings['sort'], top=settings['top'],
                            request_profile=settings['request_profile'], reputation=reputation,
                            anonymity=bool(settings['anonymity']['judge_url']), min_anonymity=settings['min_anonymity'],
                            collection=scope_collection or schema.PUBLIC_COLLECTION_ID,
                            selection_requested=len(selection) if selection is not None else 0)
            if action == 'run' and payload.get('quick_start') is not True:
                self.job['check_as_collected'] = overlap
            if eco_limits:
                self.job['eco'] = eco_limits
            if self.log_handle:
                self.log_handle.close()
            from proxy_workbench.base import vault as os_vault
            log_path = self.data / 'gui-run.log'
            os_vault.ensure_private_dir(self.data, 0o700)
            self.log_handle = None
            try:
                self.log_handle = open(log_path, 'wb', opener=lambda path, flags: os.open(
                    path, flags | getattr(os, 'O_NOFOLLOW', 0), 0o600))
                os_vault.restrict_path(log_path, 0o600)
                self.process = subprocess.Popen(command, stdout=self.log_handle, stderr=subprocess.STDOUT,
                                                stdin=subprocess.DEVNULL, cwd=ROOT.parent, env=CHILD_ENV)
            except BaseException as exc:
                if self.log_handle is not None:
                    self.log_handle.close()
                self.log_handle = None
                selection_path.unlink(missing_ok=True)
                if not isinstance(exc, OSError):
                    raise
                raise ValueError('Не удалось запустить проверку.') from None
            # The worker is already running. A failed metadata write must
            # never prevent reaping it and releasing its log and queue.
            self._wait_thread = threading.Thread(target=self._wait, args=(self.process,), daemon=True)
            self._wait_thread.start()
            try:
                core.atomic(self.data/'gui-job.json', json.dumps(self.job))
            except OSError:
                self.job['metadata_error'] = True
            self.live_state.wake()
            return self.job

    def _wait(self, process):
        from proxy_workbench.proxies.jobs.store import JobError
        code = process.wait()
        with self.mutex:
            if self.process is not process:
                return
            self.job.update(exit_code=code, finished_at=time.time())
            queue = self._pending_rechecks
            log, self.log_handle = self.log_handle, None
            try:
                try:
                    atomic_write(self.data/'gui-job.json', json.dumps(self.job))
                    (self.data/'gui-selection.json').unlink(missing_ok=True)
                finally:
                    if log:
                        log.close()
            except OSError:
                self.job['metadata_error'] = True
            if (not queue.items or code or self.job.get('metadata_error')
                    or self.job.get('stopping') or getattr(self, '_gateway_closing', False)):
                queue.cancel()
                self.live_state.wake()
                return
            queue.active = True
        self.live_state.wake()
        checked = 0
        try:
            # Do not keep the GUI mutex during network I/O.
            with exclusive_lock(self.data / 'workbench.lock'):
                from .app import MAX_DEFERRED_RECHECKS
                checked = queue.run(self, MAX_DEFERRED_RECHECKS)
        except (ValueError, RuntimeError, OSError, sqlite3.Error, JobError,
                *loaded_errors(('proxy_workbench.base.storage.db', 'DbError'))):
            # A stale snapshot or another writer leaves the previous verdicts intact.
            pass
        finally:
            with self.mutex:
                queue.done += checked
                queue.active = False
                queue.skipped += len(queue.items) - checked
                queue.items.clear()
                queue.scope = None
            self.live_state.wake()

    def defer_recheck(self, payload):
        from .app import MAX_DEFERRED_RECHECKS
        with self.mutex:
            queue = self._pending_rechecks
            if (isinstance(payload, dict) and payload.get('op') == 'cancel'
                    and set(payload) == {'op', 'job'} and payload['job'] and payload['job'] == queue.job):
                queue.cancel()
                answer = queue.summary()
            else:
                answer = queue.add(self, payload, MAX_DEFERRED_RECHECKS)
            self.live_state.wake()
            return answer

    def stop(self):
        with self.mutex:
            self._pending_rechecks.cancel()
            if self.running():
                if not self._pending_rechecks.active:
                    atomic_write(self.stop_path, 'stop')
                self.job['stopping'] = True
            return dict(stopping=self.running())

    def update_geo(self):
        from .app import CHILD_ENV, ROOT
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
        # Not under the mutex: the download can take a while and the UI keeps
        # polling. The CLI takes the data-folder lock, so a scan cannot overlap.
        try:
            done = subprocess.run(paths.worker_command('update-geoip', '--data', str(self.data)),
                                  capture_output=True, text=True, timeout=600, cwd=ROOT.parent, stdin=subprocess.DEVNULL,
                                  env=CHILD_ENV)
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError('Не удалось скачать базу стран.') from None
        if done.returncode:
            lines = (done.stderr or done.stdout).strip().splitlines()
            raise ValueError(lines[-1] if lines else 'Не удалось скачать базу стран.')
        return self.geo_status()

    def clear_data(self):
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                with self.data_lock():
                    removed = clear_runtime(self.data, keep_lock=True)
            except RuntimeError as exc:
                raise ValueError(str(exc)) from None
            # The measurement event log is machine runtime data and follows the
            # clear.  Tags, favourites, notes and saved views are user documents
            # and stay, exactly like the settings and the denylist.
            with self._publication_lock:
                self._publication_cache = (None, None)
            self.events_path.unlink(missing_ok=True)
            self.event_seq, self.event_seen, self.events_loaded = {}, set(), False
            return dict(removed=removed)
