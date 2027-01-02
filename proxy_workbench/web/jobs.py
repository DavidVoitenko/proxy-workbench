"""Job management, progress, event pages and forecasts."""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing

from proxy_workbench.base.maintenance import exclusive_lock


def jobs_state_names():
    """The job and item state vocabularies, so a button knows what is legal."""
    from proxy_workbench.proxies.jobs import store as jobs_module
    return dict(job=list(jobs_module.JOB_STATES), item=list(jobs_module.ITEM_STATES),
                terminal=sorted(jobs_module.TERMINAL_JOB_STATES),
                active=sorted(jobs_module.ACTIVE_JOB_STATES))


class JobsMixin:
    # --- jobs --------------------------------------------------------
    #
    # `proxies/jobs/store.py` keeps a durable job, its items, structured progress and a
    # gapless event stream per job.  None of it had a route: the page showed
    # the worker log, so "пауза" was a word in a text box and the counters a
    # regex over it.  Everything below is read from the store, never parsed
    # out of a line of text.

    def job_store(self, workbench):
        return workbench.jobs()

    @staticmethod
    def job_event_page(conn, job_id, query):
        """Browse saved events by sequence. Never copy raw event data into the UI."""
        from proxy_workbench.base import diagnostics
        from proxy_workbench.proxies.jobs import store as jobs

        if not job_id or len(query.get('id', [])) != 1:
            raise ValueError('Укажите одно задание.')
        if not conn.execute('SELECT 1 FROM job WHERE id=?', (job_id,)).fetchone():
            raise ValueError('Задание не найдено.')
        kinds = ('job.state', 'job.progress', 'job.checkpoint', 'item.observation', 'item.verdict', 'item.state')
        # A payload can contain a user note, an address or an arbitrary log
        # message. Read only the state transition, and validate it below.
        transition = """CASE WHEN type IN ('job.state','item.state','item.verdict')
            AND length(CAST(data_json AS BLOB)) <= 65536 AND json_valid(data_json) THEN
            CASE WHEN type='job.state' THEN json_extract(data_json,'$.to')
                 WHEN type IN ('item.state','item.verdict') THEN json_extract(data_json,'$.state')
            END END"""
        filters = {
            'all': '1',
            'state': "type='job.state'",
            'verdict': "type='item.verdict'",
            'issues': f"""(code NOT IN ('OK','','complete','want_reached','recheck_passing')
                OR {transition} IN ('paused','failed','timed_out','partial','cancelled','blocked','unreachable'))""",
        }
        selected = query.get('event_filter', ['all'])
        if len(selected) != 1 or selected[0] not in filters:
            raise ValueError('Некорректный фильтр событий.')
        direction = [key for key in ('before', 'after') if key in query]
        if len(direction) > 1:
            raise ValueError('Выберите одно направление просмотра.')
        forward = direction == ['after']
        params = [job_id]
        predicate = filters[selected[0]]
        anchor = 0
        if direction:
            raw = query[direction[0]]
            if len(raw) != 1 or not re.fullmatch(r'[0-9]{1,16}', raw[0]) or int(raw[0]) > 2**53 - 1:
                raise ValueError('Некорректный номер события.')
            predicate += ' AND seq>?' if forward else ' AND seq<?'
            anchor = int(raw[0])
            params.append(anchor)
        limit = 50
        order = 'ASC' if forward else 'DESC'
        records = conn.execute(f"""SELECT seq, at, type, code, {transition}
            FROM job_event WHERE job_id=? AND {predicate} ORDER BY seq {order} LIMIT ?""",
                               (*params, limit + 1)).fetchall()
        more = len(records) > limit
        records = records[:limit]
        if forward:
            records.reverse()
        rows = []
        public = {jobs.CODE_OK, jobs.CODE_INTERRUPTED, jobs.CODE_OBSOLETE_MEMBERSHIP,
                  'complete', 'want_reached', 'recheck_passing', 'stopped', 'E_SCHEDULE_PAUSED'}
        for seq, at, kind, code, state in records:
            if not isinstance(code, str) or not (
                    code in public or diagnostics.is_known_code(code) or re.fullmatch(r'HTTP_[345][0-9]{2}', code)):
                code = 'UNKNOWN'
            states = jobs.JOB_STATES if kind == 'job.state' else jobs.ITEM_STATES
            rows.append(dict(seq=seq, at=at if type(at) in (float, int) and 0 < at < 8640000000000 else None,
                             type=kind if kind in kinds else 'other', code=code,
                             state=state if state in states else None))
        # A non-zero cursor points to the boundary event on the page just
        # visited. Zero requests the oldest page, without earlier neighbours.
        return dict(events=rows, filter=selected[0],
                    newer=more if forward else bool(anchor and rows),
                    older=bool(anchor and rows) if forward else more)

    @staticmethod
    def _add_schedule_progress(store, job, progress):
        from proxy_workbench.proxies.jobs import store as jobs_module
        if not jobs_module.schedule_deferrals(job):
            return
        execution = {}
        if job.state != 'queued':
            execution = (store.checkpoint(job.id, 'execution') or {}).get('state') or {}
            if not isinstance(execution, dict):
                return
            if job.state == 'running' and execution.get('queue_seq') != progress.get('last_seq'):
                return
        progress.update(jobs_module.schedule_deferrals(job, execution))

    @staticmethod
    def _forecast(store, job, progress):
        if job.kind != 'run':
            return None
        # The job row, event cursor and counters share the caller's read transaction.
        return store._run_eta_snapshot(job, progress=progress)

    def run_forecast(self, job_id):
        """Refresh one selected job without reloading pages of jobs and events."""
        from proxy_workbench.proxies.jobs import store as jobs_module
        if not job_id or len(job_id) > 128:
            raise ValueError
        conn = self.read_connection()
        if conn is None:
            raise ValueError
        with closing(conn):
            store = jobs_module.JobStore(conn)
            try:
                job = store.job(job_id)
                progress = store.progress(job_id).to_json()
                self._add_schedule_progress(store, job, progress)
                return dict(id=job_id, detail=progress, forecast=self._forecast(store, job, progress))
            except (jobs_module.JobError, KeyError) as exc:
                raise ValueError from exc

    def compare_run_forecasts(self, ids):
        """Read only the selected run forecasts in one desktop snapshot."""
        from proxy_workbench.proxies.jobs import store as jobs_module
        conn = self.read_connection()
        if conn is None:
            raise ValueError
        with closing(conn):
            store = jobs_module.JobStore(conn)
            visible = store.progress_many(ids)
            if len(visible) != len(ids) or any(row['kind'] != 'run' for row in visible.values()):
                raise ValueError
            store.eta_progress(visible)
            return dict(items=[dict(id=key, forecast=visible[key]['eta']) for key in ids])

    def jobs_view(self, query=None):
        """Page through recent or paused jobs without creating a database on launch."""
        from proxy_workbench.proxies.jobs import store as jobs_module
        query = query or {}
        timeline = query.get('timeline', [''])
        if len(timeline) != 1 or timeline[0] not in ('', 'recent', 'page'):
            raise ValueError('Некорректный режим просмотра событий.')
        summary = query.get('summary') == ['paused']
        if summary and timeline[0]:
            raise ValueError('Запросите журнал или сводку по отдельности.')
        state = (query.get('state') or [''])[0] or None
        if state not in (None, 'paused'):
            raise ValueError('Неизвестный фильтр заданий.')
        offset = int((query.get('offset') or ['0'])[0])
        if not 0 <= offset <= 2**31 - 1:
            raise ValueError('Некорректная страница заданий.')
        wanted = str((query.get('id') or [''])[0] or '')
        after = str((query.get('after') or ['0'])[0] or '0')
        try:
            after_seq = max(0, int(after))
        except (TypeError, ValueError):
            after_seq = 0
        body = dict(paused=0, running=False)
        if not summary:
            body.update(jobs=[], selected=wanted or None, events=[], cursor=after_seq,
                        states=jobs_state_names(), offset=0, total=0, page_size=50)
        conn = self.read_connection()
        if conn is None:
            if timeline[0] and (wanted or timeline[0] == 'page'):
                raise ValueError('Задание не найдено.')
            return body
        with closing(conn):
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job'").fetchone():
                if timeline[0] and (wanted or timeline[0] == 'page'):
                    raise ValueError('Задание не найдено.')
                return body
            if timeline == ['page']:
                return self.job_event_page(conn, wanted, query)
            counts = dict(conn.execute('SELECT state, count(*) FROM job GROUP BY state'))
            body.update(paused=counts.get('paused', 0), running=bool(counts.get('running')))
            if summary:
                return body
            store = jobs_module.JobStore(conn)
            total = counts.get(state, 0) if state else sum(counts.values())
            limit = body['page_size']
            offset = min(offset, max(0, total - 1) // limit * limit)
            body.update(offset=offset, total=total)
            for job in store.jobs(state=state, limit=limit, offset=offset, newest_first=True):
                progress = None
                try:
                    progress = store.progress(job.id).to_json()
                except (sqlite3.Error, ValueError, KeyError):
                    progress = None
                summary_row = dict(id=job.id, kind=job.kind, state=job.state,
                                   collection_id=job.collection_id, profile_id=job.profile_id,
                                   profile_revision=job.profile_revision, created_at=job.created_at,
                                   started_at=job.started_at, finished_at=job.finished_at, progress=progress)
                if progress is not None and 'quarantine_skipped' in job.scope.filters:
                    self._add_schedule_progress(store, job, progress)
                if job.cli_owned:
                    summary_row['cli_owned'] = True
                elif (job.kind == 'run' and job.state in ('paused', 'succeeded', 'partial')
                      and job.collection_id not in ('public-base', 'legacy-collected') and progress
                      and 0 < progress.get('total', 0) <= 500):
                    from proxy_workbench.proxies.health import outage_retry
                    if (outage_retry.stored_run_shape(job)
                            and not any(job.scope.filters.get(k) for k in
                                        ('source_sample', 'local_inputs', 'require_robots'))
                            and (job.private_search or not job.scope.filters.get('want'))):
                        summary_row['stored_run'] = True
                if timeline == ['']:
                    summary_row.update(idempotency_key=job.idempotency_key, scope=job.scope.to_json())
                body['jobs'].append(summary_row)
            if wanted:
                if timeline == ['recent']:
                    body['timeline'] = self.job_event_page(conn, wanted, query)
                    body['detail'] = store.progress(wanted).to_json()
                    selected_job = store.job(wanted)
                    self._add_schedule_progress(store, selected_job, body['detail'])
                    if selected_job.kind == 'run':
                        body['forecast'] = self._forecast(store, selected_job, body['detail'])
                    return body
                try:
                    body['detail'] = store.progress(wanted).to_json()
                    self._add_schedule_progress(store, store.job(wanted), body['detail'])
                except Exception:  # noqa: BLE001 - an unknown id is a message, not a crash
                    body['detail'] = None
                try:
                    body['items'] = [item.to_json() for item in store.items(wanted, limit=200)]
                except Exception:  # noqa: BLE001
                    body['items'] = []
                try:
                    body['events'] = [event.to_json() for event in store.events(wanted, after_seq=after_seq)]
                except jobs_module.JobError:
                    # The data was cleared while a page still showed this job.
                    body['selected'] = None
                if body['events']:
                    body['cursor'] = body['events'][-1]['seq']
        return body

    def job_action(self, payload):
        """Pause, resume, cancel or retry one job, with the state it reached."""
        from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs_module
        payload = payload or {}
        job_id = str(payload.get('id') or '').strip()
        action = str(payload.get('action') or '').strip()
        if action == 'recover':
            # A CLI worker can be alive even when its heartbeat is old. Use
            # the same exclusive writer lock as the background recovery path.
            try:
                from proxy_workbench.proxies.checks import engine as core
                with exclusive_lock(self.data/'workbench.lock'), core.Workbench(self.data) as workbench:
                    store = self.job_store(workbench)
                    report = store.recover()
                    return dict(action=action, recovery=report.to_json(),
                                jobs=[dict(id=item.id, kind=item.kind, state=item.state)
                                      for item in store.jobs(limit=50, newest_first=True)])
            except (RuntimeError, jobs_module.JobError) as exc:
                raise ValueError(str(exc)) from None
        if not job_id:
            raise ValueError('Укажите задание.')
        from proxy_workbench.proxies.checks import engine as core
        with core.Workbench(self.data) as workbench:
            store = self.job_store(workbench)
            try:
                if action in ('resume', 'retry') and store.job(job_id).cli_owned:
                    raise ValueError('Для продолжения повторите исходную команду run в терминале.')
                if action in ('resume', 'retry') and store.job(job_id).scope.filters.get('interactive_recheck'):
                    raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
                if action == 'pause':
                    job = store.pause(job_id, reason_code=str(payload.get('reason') or '') or None)
                elif action == 'resume':
                    job = store.resume(job_id, expected_seq=payload.get('expected_seq'))
                elif action == 'cancel':
                    job = store.cancel(job_id, reason_code=str(payload.get('reason') or '') or None)
                elif action == 'retry':
                    job = store.retry(job_id)
                else:
                    raise ValueError('Неизвестное действие с заданием: ' + (action or '—'))
                progress = store.progress(job.id).to_json()
                if action in ('resume', 'retry'):
                    jobrunner.notify_queued(workbench.db_path, job)
            except jobs_module.JobError as exc:
                raise ValueError(str(exc) or 'Задание отклонило действие.') from None
        return dict(action=action, id=job.id, state=job.state, progress=progress,
                    job=dict(id=job.id, kind=job.kind, state=job.state,
                             started_at=job.started_at, finished_at=job.finished_at))
