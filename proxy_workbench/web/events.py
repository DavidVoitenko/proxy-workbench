"""Measurement event log, retention and paging."""
from __future__ import annotations

import json
import sqlite3
import time

from proxy_workbench.proxies.checks import engine as core


EVENTS_FILE = 'gui-events.jsonl'
EVENT_RETENTION = 2000


class EventLogMixin:
    # -- real measurement events -------------------------

    def _event_seq(self, stream):
        return self.event_seq.get(stream, 0)

    def _append_events(self, records):
        """Append real events to the durable log and return them with seq."""
        if not records:
            return []
        written = []
        try:
            with self.events_path.open('a', encoding='utf-8') as handle:
                for record in records:
                    stream = record['stream']
                    self.event_seq[stream] = self._event_seq(stream) + 1
                    event = dict(record, seq=self.event_seq[stream])
                    handle.write(json.dumps(event, ensure_ascii=False) + '\n')
                    written.append(event)
        except OSError:
            return written
        self._trim_events()
        return written

    def _trim_events(self):
        try:
            if self.events_path.stat().st_size <= 512 * 1024:
                return
            with self.events_path.open('r', encoding='utf-8') as handle:
                lines = handle.readlines()
        except OSError:
            return
        kept = lines[-EVENT_RETENTION:]
        try:
            core.atomic(self.events_path, ''.join(kept))
            self.event_floor = min((json.loads(line).get('seq', 0) for line in kept
                                    if line.strip()), default=0)
        except (OSError, ValueError):
            return

    def _load_events(self):
        if getattr(self, 'events_loaded', False):
            return
        self.event_seq = {}
        self.event_floor = 0
        seen = set()
        try:
            with self.events_path.open('r', encoding='utf-8') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    stream, seq = event.get('stream'), event.get('seq')
                    if not isinstance(stream, str) or not isinstance(seq, int):
                        continue
                    self.event_seq[stream] = max(self.event_seq.get(stream, 0), seq)
                    self.event_floor = min(self.event_floor or seq, seq)
                    key = (event.get('item_id'), event.get('at'), event.get('code'))
                    if key[0] is not None:
                        seen.add(key)
        except OSError:
            pass
        self.event_seen = seen
        self.events_loaded = True

    def collect_events(self):
        """Turn finished measurements into events, once each.

        The source is the measurement store itself: one event per completed
        observation, with the proxy, the measured latency and the outcome code.
        No line of the aggregated scan log is parsed and presented as a stream
        of per-proxy checks.
        """
        self._load_events()
        plan = self.result_plan({})
        records = []
        job = dict(self.job or {})
        job_id = job.get('id') or 'none'
        if job.get('started_at') and not job.get('finished_at') and self.process is not None:
            state_key = ('job', job_id, 'running', job.get('started_at'))
            if state_key not in self.event_seen:
                self.event_seen.add(state_key)
                records.append(dict(stream='system', at=time.time(), type='job.state',
                                    job_id=job_id, item_id=None, code='OK',
                                    data=dict(state='running', action=job.get('action'))))
        conn = self.read_connection() if plan.get('profile') and plan.get('available') else None
        if conn is not None:
            try:
                # Only measurements at or after the newest one already reported
                # are new; the first call backfills the latest 200 so a large
                # database is not read end to end on every poll.
                if not self.event_backfilled:
                    self.event_backfilled = True
                    rows = conn.execute(
                        'SELECT proxy, payload FROM results WHERE profile=? '
                        "AND json_extract(payload,'$.checked_at') IS NOT NULL "
                        'ORDER BY json_extract(payload,\'$.checked_at\') DESC, proxy LIMIT 200',
                        (plan['profile'],))
                else:
                    rows = conn.execute(
                        'SELECT proxy, payload FROM results WHERE profile=? '
                        "AND json_extract(payload,'$.checked_at')>=? "
                        'ORDER BY json_extract(payload,\'$.checked_at\'), proxy',
                        (plan['profile'], self.event_mark))
                for proxy, payload in rows:
                    try:
                        body = json.loads(payload)
                    except (TypeError, ValueError):
                        continue
                    checked_at = body.get('checked_at')
                    if not isinstance(checked_at, (int, float)) or isinstance(checked_at, bool):
                        continue
                    code = self.event_code(body)
                    key = (proxy, float(checked_at), code)
                    if key in self.event_seen:
                        continue
                    self.event_seen.add(key)
                    self.event_mark = max(self.event_mark, float(checked_at))
                    records.append(dict(stream=f'job:{job_id}', at=float(checked_at),
                                        type='item.observation', job_id=job_id, item_id=proxy,
                                        code=code,
                                        data=dict(proxy=proxy, latency_ms=body.get('latency_ms'),
                                                  jitter_ms=body.get('jitter_ms'),
                                                  reliability=body.get('min_target_reliability'),
                                                  requests=body.get('requests'), successes=body.get('successes'),
                                                  error=body.get('error'))))
            except sqlite3.Error:
                pass
            finally:
                conn.close()
        if job.get('finished_at') and not job.get('state_reported'):
            self.event_seen.add(('job', job_id, 'finished', job.get('finished_at')))
            self.job['state_reported'] = True
            records.append(dict(stream='system', at=float(job['finished_at']), type='job.state',
                                job_id=job_id, item_id=None, code='OK',
                                data=dict(state='succeeded' if job.get('exit_code') in (0, 130) else 'failed',
                                          exit_code=job.get('exit_code'))))
        return self._append_events(records)

    @staticmethod
    def event_code(body):
        """The outcome of one measurement, as a stable machine code."""
        error = body.get('error')
        if isinstance(error, dict):
            error = error.get('code') or error.get('stage')
        if error:
            return str(error)[:64]
        reliability = body.get('min_target_reliability')
        if isinstance(reliability, (int, float)) and not isinstance(reliability, bool):
            return 'OK' if reliability > 0 else 'E_STATE_MEASUREMENT_FAILED'
        return 'E_STATE_NO_OBSERVATION'

    def events(self, query):
        """New events after a cursor, in cursor order."""
        self._load_events()
        stream = query.get('stream', [''])[0]
        cursor = str(query.get('after', ['0'])[0] or '0')
        try:
            limit = max(1, min(int(query.get('limit', ['200'])[0]), 1000))
        except ValueError:
            limit = 200
        after = 0
        if ':' in cursor:
            name, _, tail = cursor.rpartition(':')
            if tail.isdigit():
                stream, after = stream or name, int(tail)
            else:
                raise ValueError('Некорректный курсор событий.')
        elif cursor.isdigit():
            after = int(cursor)
        self.collect_events()
        found = []
        oldest = None
        try:
            with self.events_path.open('r', encoding='utf-8') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if stream and event.get('stream') != stream:
                        continue
                    seq = event.get('seq')
                    if not isinstance(seq, int):
                        continue
                    if oldest is None or seq < oldest:
                        oldest = seq
                    if seq > after:
                        found.append(event)
        except OSError:
            return dict(events=[], cursor=cursor, stream=stream)
        found.sort(key=lambda item: (item.get('stream', ''), item.get('seq', 0)))
        truncated = found[:limit]
        last = truncated[-1] if truncated else None
        return dict(events=truncated, stream=stream,
                    cursor=(f'{last["stream"]}:{last["seq"]}' if last else cursor),
                    oldest_seq=oldest, source='measurements', truncated=len(found) > limit)
