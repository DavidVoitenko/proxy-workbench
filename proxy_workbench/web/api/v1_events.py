"""Bounded stream history, event framing and live reauthorization for /v1 subscriptions."""
from __future__ import annotations

import json
import math
import re
import threading
from collections import OrderedDict
from typing import Iterable, Mapping

from .v1_contract import Call, Response, decode_cursor, encode_cursor
from .v1_errors import ApiError, field_error
from proxy_workbench.base.i18n import tr


class EventHistory:
    """Keep the most recently issued cursors across at most 64 streams."""

    def __init__(self, maximum):
        self.maximum = maximum
        self._streams = OrderedDict()
        self._recent = OrderedDict()
        self._lock = threading.Lock()

    def record(self, stream_id, seq):
        with self._lock:
            # The limit is shared. Evicting only from the current stream
            # used to discard a new job's first cursor on a full history.
            stream_id = self._streams.setdefault(stream_id, stream_id)
            self._streams.move_to_end(stream_id)
            if len(self._streams) > 64:
                dropped, _ = self._streams.popitem(last=False)
                for key in [key for key in self._recent if key[0] == dropped]:
                    del self._recent[key]
            cursor = (stream_id, seq)
            self._recent[cursor] = None
            self._recent.move_to_end(cursor)
            if len(self._recent) > self.maximum:
                self._recent.popitem(last=False)

    def known(self, stream_id, seq):
        """None when unknown, True when retained, False when the history evicted it."""
        with self._lock:
            if stream_id not in self._streams:
                return None
            return (stream_id, seq) in self._recent


class EventStream:
    """Server-sent events of one stream, normalized to the documented frame."""

    def __init__(self, stream_id, events, clock, history=None, cursor_seq=0,
                 on_close=None):
        self.stream_id = stream_id
        self.events = events
        self.clock = clock
        self.history = history
        self.cursor_seq = cursor_seq
        self._on_close = on_close
        self._close_lock = threading.Lock()
        self._closed = False

    def close(self):
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        try:
            close = getattr(self.events, 'close', None)
            if close is not None:
                close()
        finally:
            if self._on_close is not None:
                self._on_close()

    def __iter__(self):
        last = self.cursor_seq
        try:
            for raw in self.events:
                if not isinstance(raw, dict) or 'seq' not in raw or 'type' not in raw:
                    yield self._frame({'seq': last + 1, 'type': 'error',
                                       'code': 'E_VALIDATION_FIELD',
                                       '_no_cursor': True,
                                       'data': {'reason': 'event needs seq and type'}})
                    return
                try:
                    seq = int(raw['seq'])
                except (TypeError, ValueError, OverflowError):
                    yield self._frame({'seq': last + 1, 'type': 'error',
                                       'code': 'E_VALIDATION_FIELD',
                                       '_no_cursor': True,
                                       'data': {'reason': 'event seq must be an integer'}})
                    return
                if seq <= last:
                    yield self._frame({'seq': last + 1, 'type': 'error',
                                       'code': 'E_CONFLICT_REVISION',
                                       '_no_cursor': True,
                                       'data': {'reason': 'seq must increase', 'seq': seq,
                                                'last_seq': last}})
                    return
                if self.history is not None and not raw.get('_no_cursor'):
                    self.history.record(self.stream_id, seq)
                last = seq
                yield self._frame(raw)
        finally:
            self.close()

    def _frame(self, raw):
        try:
            at = float(raw.get('at') or self.clock())
            if not math.isfinite(at):
                raise ValueError('nonfinite timestamp')
        except (TypeError, ValueError, OverflowError):
            at = self.clock()
        event = {'stream': self.stream_id, 'seq': int(raw.get('seq') or 0),
                 'at': at,
                 'type': re.sub(r'[\x00-\x1f\x7f]', '', str(raw.get('type') or 'unknown')),
                 'job_id': raw.get('job_id'), 'item_id': raw.get('item_id'),
                 'code': raw.get('code'), 'data': raw.get('data') or {}}
        payload = json.dumps(event, ensure_ascii=False, sort_keys=True, default=str)
        cursor = '' if raw.get('_no_cursor') else \
            f'id: {encode_cursor(self.stream_id, event["seq"])}\n'
        return (cursor + f'event: {event["type"]}\n'
                f'data: {payload}\n\n')


class EventStreamMixin:
    """Resume a named event stream and recheck its grants during delivery."""

    def _stream(self, request, route, params, principal):
        from .v1 import parse_query_fields
        query = parse_query_fields(route.query, request.query)
        # The job route names its stream by the job; the system route is the
        # ``system`` stream unless the caller picks one.  It used to default to
        # ``job:system``, a name no service answer carries, so a cursor the
        # server itself had handed out could never be used to resume.
        stream_id = query.get('stream') or (f"job:{params['id']}" if 'id' in params else 'system')
        if route.operation == 'jobs.results':
            stream_id = f"results:{params['id']}"
        if re.search(r'[\x00-\x1f\x7f]', stream_id):
            raise field_error('stream', tr('недопустимые символы в имени потока',
                                           'invalid characters in stream name'))
        seq = 0
        cursor = query.get('cursor')
        if cursor:
            try:
                cursor_stream, seq, _ = decode_cursor(cursor)
            except OverflowError:
                raise field_error('cursor', tr('нечитаемый курсор', 'unreadable cursor')) from None
            if cursor_stream != stream_id or (cursor_stream.startswith('results:') and route.operation != 'jobs.results'):
                raise field_error('cursor', tr('курсор другого потока', 'cursor of another stream'),
                                  action=tr('начните подписку заново', 'restart the subscription'))
            query['cursor_stream'] = cursor_stream
            query['cursor_seq'] = seq

        def verify_history():
            if cursor and self.history.known(stream_id, seq) is False:
                raise ApiError('E_CONFLICT_REVISION', status=409,
                               details={'stream': stream_id, 'cursor_seq': seq,
                                        'max_event_history': self.config.max_event_history},
                               action=tr('события вытеснены ограниченной историей: перечитайте '
                                         'состояние ресурса',
                                         'events were evicted by the bounded history: '
                                         're-read the resource state'))

        if route.operation != 'jobs.results':
            verify_history()
        call = Call(operation=route.operation, principal=principal, params=params,
                    query=query, path=request.path, method=request.method,
                    deadline_s=self.config.sse_reverify_s)
        # A subscription is held, not answered: the key's own slot belongs to
        # the stream and is given back when the last event is written (or the
        # client goes away), exactly as a lease is.
        key_slot = self.key_quota.acquire(principal)
        try:
            source = self.service.invoke(route.operation, call)
            # jobs.results checks permissions and the job's collection
            # before returning its lazy reader. Never disclose a hidden
            # stream's history or start iterating a refused request.
            if route.operation == 'jobs.results':
                verify_history()
        except ApiError:
            self.key_quota.release(key_slot)
            raise
        except Exception as exc:
            self.key_quota.release(key_slot)
            raise ApiError('E_SERVICE_UNAVAILABLE',
                           status=503 if isinstance(exc, NotImplementedError) else 500,
                           details={'reason': type(exc).__name__}) from exc
        # a service may return (stream_id, events) when it chose the stream itself,
        # or the same page object every listing returns: ``{"items": [...],
        # "stream_id": ...}``.  The page used to be iterated as it stood, which
        # walks the *keys* of a dict, so every event stream answered one
        # ``error`` frame ("event needs seq and type") and nothing else.
        try:
            if isinstance(source, tuple) and len(source) == 2:
                declared, events = source
            elif isinstance(source, Mapping) and isinstance(source.get('items'), list):
                declared, events = source.get('stream_id') or stream_id, source['items']
            else:
                declared, events = stream_id, source
            if not isinstance(events, Iterable) or isinstance(events, (str, bytes, Mapping)):
                raise ApiError('E_SERVICE_UNAVAILABLE', status=503,
                               details={'reason': 'events are not iterable'})
            limit = int(query.get('limit') or self.config.max_limit)

            def close_stream():
                try:
                    close = getattr(events, 'close', None)
                    if close is not None:
                        close()
                finally:
                    self.key_quota.release(key_slot)

            declared_stream = re.sub(r'[\x00-\x1f\x7f]', '', str(declared or stream_id))
            stream = EventStream(declared_stream,
                                 self._guarded(events, limit, request, cursor_seq=seq), self.clock,
                                 self.history, cursor_seq=seq,
                                 on_close=close_stream)
        except Exception:
            self.key_quota.release(key_slot)
            raise
        return Response(200, b'', 'text/event-stream; charset=utf-8',
                        (('Cache-Control', 'no-store'), ('X-Accel-Buffering', 'no'),
                         ('X-Workbench-Stream', stream.stream_id),
                         *self._cors_headers(request)), stream=stream)

    def _guarded(self, events, limit, request, *, cursor_seq=0):
        """Bound the stream and re-check the key on a timer while it is open.

        The stream owns and releases the key's concurrency slot when it closes.
        """
        last = cursor_seq
        checked_at = self.clock()
        for index, event in enumerate(events):
            if index >= limit:
                yield {'seq': last + 1, 'type': 'stream.closed', 'code': 'E_LIMIT_BUDGET',
                       '_no_cursor': True, 'data': {'reason': 'limit reached'}}
                return
            now = self.clock()
            if now - checked_at >= max(self.config.sse_reverify_s, 0.0):
                try:
                    self._recheck(request)
                except ApiError as exc:
                    yield {'seq': last + 1, 'type': 'session.closed', 'code': exc.code,
                           '_no_cursor': True, 'data': {'reason': exc.message}}
                    return
                checked_at = now
            if isinstance(event, dict):
                try:
                    last = max(last, int(event.get('seq') or 0))
                except (TypeError, ValueError, OverflowError):
                    pass
            yield event

    def _recheck(self, request):
        """A key that expired or was revoked closes the open stream, per policy."""
        secret = self._presented_secret(request, None)
        if not secret:
            raise ApiError('E_AUTH_MISSING')
        principal = self.keys.verify(secret)
        if principal is None:
            raise ApiError('E_AUTH_INVALID', status=401)
        principal.check_time(self.clock())
