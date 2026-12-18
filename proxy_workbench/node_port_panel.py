"""One local owner and one checked personal node port, bound to the reviewed network."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import threading
import time
from types import SimpleNamespace

from . import node_port, vpn_core, wireguard_port_panel
from .vpn_exits import VpnError


def _error(exc):
    allowed = {'not_installed', 'binary_mismatch', 'review_changed', 'review_expired', 'invalid_row',
               'quic_last_required', 'single_target_required', 'invalid_node_list', 'invalid_target', 'private_conf_required', 'disabled', 'lan_enabled',
               'invalid_request', 'busy', 'invalid_android_selection', 'incompatible_android_pool', 'cleanup_unconfirmed', 'stale_review', 'listener_unverified',
               'profile_changed', 'local_policy', 'invalid_destination', 'route_conflict'}
    code = getattr(exc, 'code', None)
    return dict(ok=False, state='error', code=code if code in allowed else 'unavailable')


class _Batch:
    """Last reviewed selection, in RAM only. Browser rows carry no paths or logins."""

    def __init__(self, source, binding, total):
        self.id = secrets.token_hex(16)
        self.source = source
        self.binding = binding
        self.total = total
        self.rows = []
        self.interrupted = False
        self.stale = False

    def valid(self, app):
        if not self.stale:
            try:
                owner, epoch = wireguard_port_panel._local(app)
                self.stale = (owner is not self.binding[0] or epoch != self.binding[1]
                              or node_port._private(Path(self.source[0]))[1] != self.source[1])
            except (OSError, ValueError):
                self.stale = True
        return not self.stale

    def view(self, app):
        valid = self.valid(app)
        return dict(batch=self.id, total=self.total, rows=list(self.rows), stale=not valid,
                    interrupted=self.interrupted, resume=valid and self.interrupted
                    and len(self.rows) < self.total and not any(
                        r['result'] == 'target_refused' for r in self.rows))


class Panel:
    def __init__(self, host):
        self.host = host
        self.lock = threading.RLock()
        self.closed = False
        self.batch = None
        self.stop = threading.Event()
        self.job = self.review = self.password = self.claim = self.binding = None
        self.status = dict(state='closed', ok=True)

    def close(self):
        with self.lock:
            self.closed = True
            self.batch = None
            self.stop.set()
            self.password = self.review = self.claim = None
            thread = self.job
        if thread:
            thread.join(15)

    def _current(self, app):
        if (self.closed or self.host.app is not app or self.host._quitting
                or getattr(app, '_node_port', None) is not self):
            raise VpnError('disabled')
        return wireguard_port_panel._local(app)

    def _cancelled(self, app, binding):
        if self.stop.is_set():
            return True
        try:
            current, revision = self._current(app)
            return current is not binding[0] or revision != binding[1]
        except VpnError:
            return True

    def _run(self, app, args, binding, session):
        ordered = isinstance(args.serve, tuple)

        def cancelled():
            return self._cancelled(app, binding)

        def emit(**row):
            with self.lock:
                if row['state'] == 'progress':
                    # Selection emits progress only for HEAD. Wait for the complete
                    # ordered report, including TCP failures, before recording it.
                    if self.batch is not None and not ordered:
                        record = dict(row['measurement'], checked_at=int(time.time()))
                        self.batch.rows.append(record)
                        if not cancelled():
                            self.status.update(rows=list(self.batch.rows), total=self.batch.total)
                    return
                if cancelled():
                    return
                selection = {}
                if ordered and row['state'] in ('checked', 'listening'):
                    self.batch.rows = [dict(item, checked_at=int(time.time())) for item in row['rows']]
                    selection = dict(selection='first_reachable', skipped=row['skipped'],
                                     untried=args.candidates[len(row['rows']):])
                if row['state'] == 'checked':
                    row.update(rows=list(self.batch.rows), total=self.batch.total, **selection)
                    if not ordered:
                        row['ok'] = all(r['result'] == 'passed' for r in self.batch.rows)
                if row['state'] == 'listening':
                    if selection:
                        selection.update(active_row=row['active_row'], protocols=row['protocols'], seconds=row['seconds'])
                    self.status = dict(ok=True, state='listening', session=session, port=row['ports'][0],
                                       expires=int(time.time()) + row['seconds'], rows=row['rows'], **selection)
                else:
                    self.status = row

        failure = None
        try:
            node_port._execute(args, emit=emit, cancelled=cancelled, password=self.password)
        except Exception as exc:
            failure = _error(exc)
        finally:
            with self.lock:
                batch = self.batch
                if batch and not args.serve and (failure or cancelled()):
                    batch.interrupted = len(batch.rows) < batch.total
                    if failure and failure['code'] in ('review_changed', 'profile_changed', 'local_policy'):
                        batch.stale = True
                if failure and failure['code'] == 'cleanup_unconfirmed':
                    self.status = failure
                elif cancelled():
                    self.status = dict(ok=True, state='closed')
                elif failure:
                    self.status = failure
                self.password = self.claim = self.job = self.binding = None

    def request(self, app, body):
        action = body.get('action')
        with self.lock:
            if self.closed or self.host.app is not app or self.host._quitting:
                raise VpnError('disabled')
            if action == 'results' and set(body) == {'action'}:
                return dict(ok=True, results=self.batch.view(app) if self.batch else None)
            if action == 'status' and set(body) in ({'action'}, {'action', 'claim'}):
                claim = body.get('claim')
                if self.status['state'] == 'listening':
                    try:
                        gateway, revision = self._current(app)
                        if gateway is not self.binding[0] or revision != self.binding[1]:
                            self.stop.set()
                    except VpnError:
                        self.stop.set()
                    if self.stop.is_set():
                        self.password = self.claim = None
                        return dict(ok=True, state='stopping', session=self.status['session'])
                if (self.status['state'] == 'listening' and self.claim and type(claim) is str
                        and claim.isascii() and secrets.compare_digest(claim, self.claim) and not self.stop.is_set()):
                    password, self.password, self.claim = self.password, None, None
                    return dict(self.status, password=password)
                return dict(self.status)
            review, self.review = self.review, None
            if action == 'stop' and set(body) == {'action', 'session'}:
                if not self.job or body['session'] != self.status.get('session') or not body['session']:
                    raise VpnError('stale_review')
                self.stop.set()
                self.claim = None
                self.status = dict(ok=True, state='stopping', session=body['session'])
                return dict(self.status)
            if self.job:
                raise VpnError('busy')
            if self.status.get('code') == 'cleanup_unconfirmed':
                raise VpnError('cleanup_unconfirmed')
            if action == 'clear' and set(body) == {'action', 'batch'}:
                if not self.batch or body['batch'] != self.batch.id:
                    raise VpnError('stale_review')
                self.batch = None
                self.status = dict(state='closed', ok=True)
                return dict(self.status)
            gateway, generation = self._current(app)
            fields = {'action', 'path', 'target', 'serve', 'seconds'}
            tun = action == 'tun_preview'
            android = action == 'android_preview'
            if ((android and set(body) == {'action', 'path', 'target', 'rows', 'batch'})
                    or (tun and set(body) == {'action', 'path', 'target', 'row', 'batch', 'route_ip', 'platform'})
                    or (action == 'preview' and set(body) == fields)
                    or (action in ('resume', 'from_row') and set(body) == fields | {'batch'})):
                path, target = body['path'], body['target']
                if android:
                    numbers = node_port.android_pool.numbers(body['rows'])
                    row, seconds = 0, None
                else:
                    row, seconds = (body['row'], None) if tun else (body['serve'], body['seconds'])
                ordered = action == 'preview' and type(row) is str
                if ordered:
                    row = node_port._serve_rows(row)
                    if not isinstance(row, tuple):
                        raise VpnError('invalid_row')
                if (type(path) is not str or not os.path.isabs(path) or not path.endswith('.conf')
                        or len(path) > 4096 or type(target) is not str or len(target) > 2031
                        or (not ordered and (type(row) is not int or not 0 <= row <= 8))
                        or (not tun and not android and (type(seconds) is not int or not 1 <= seconds <= 86400))):
                    raise VpnError('invalid_request')
                args = SimpleNamespace(conf=path, target=target, data=str(app.data),
                                       serve=None if tun else row or None,
                                       seconds=seconds if row else None, port=None, confirm=None,
                                       confirm_owner=False, password_stdin=False,
                                       route_ip=body.get('route_ip'), platform=body.get('platform'),
                                       tun=row if tun else None, output=None, confirm_route=False, confirm_credentials=False,
                                       fetch_sha256=None, android_pool=body.get('rows') if android else None,
                                       confirm_device_pool=False)
                args.panel_source = None
                args.resume_after = 0
                if action != 'preview':
                    batch = self.batch
                    if not batch or body['batch'] != batch.id or not batch.valid(app):
                        raise VpnError('stale_review')
                    if android:
                        passed = {item['row'] for item in batch.rows
                                  if item['protocol'] == 'trojan' and item['result'] == 'passed'}
                        if not passed.issuperset(numbers):
                            raise VpnError('stale_review')
                    elif action == 'resume':
                        if row or not batch.view(app)['resume']:
                            raise VpnError('stale_review')
                        args.resume_after = len(batch.rows)
                    elif not any(r['row'] == row and r['result'] == 'passed' for r in batch.rows):
                        raise VpnError('stale_review')
                    args.panel_source = batch.source
                result = {}
                node_port._execute(args, emit=result.update, cancelled=lambda: False)
                args.reviewed_total = len(result['rows']) + args.resume_after
                selection = {}
                if ordered:
                    args.candidates = [dict(item) for item in result['rows']]
                    selection = {key: result[key] for key in ('selection', 'max_tcp_checks', 'seconds', 'protocols')}
                args.confirm = result['confirm']
                handle = secrets.token_hex(32)
                self.review = (handle, args, gateway, generation, time.monotonic() + 60)
                return dict(ok=True, state='preview', rows=result['rows'], core=result['core'], confirmation=handle,
                            **selection,
                            **(dict(requests=result['requests']) if ordered or android or ',' in target else {}),
                            **(dict(client='android', destination_rules_included=False) if android else {}),
                            **(dict(route=result['route'], platform=result['platform']) if tun else {}))
            android = action == 'android_download'
            download = android or action == 'tun_download'
            approvals = {'confirm'}
            if download:
                approvals.update(('confirm_device_pool' if android else 'confirm_route', 'confirm_credentials'))
            if (action not in ('apply', 'tun_download', 'android_download')
                    or set(body) != {'action', 'confirmation'} | approvals
                    or any(body[key] is not True for key in approvals)):
                raise VpnError('invalid_request')
            if (not review or type(body['confirmation']) is not str or not body['confirmation'].isascii()
                    or not secrets.compare_digest(body['confirmation'], review[0]) or gateway is not review[2]
                    or generation != review[3] or time.monotonic() >= review[4]):
                raise VpnError('stale_review')
            args = review[1]
            if android != (args.android_pool is not None) or (action == 'tun_download') != (args.tun is not None):
                raise VpnError('invalid_request')
            args.confirm_owner = True
            self.stop.clear()
            session = secrets.token_hex(16)
            binding = (gateway, generation)
            if not download:
                return self._start(app, args, binding, session)
            if not self.batch or not self.batch.valid(app) or self.batch.source != args.panel_source:
                raise VpnError('stale_review')
            args.confirm_route = not android
            args.confirm_device_pool = android
            args.confirm_credentials = True
            previous = self.status
            self.status = dict(ok=True, state='checking', session=session, total=args.reviewed_total, rows=[])
            self.job = threading.current_thread()

        # Reserve the panel, but let Desktop shutdown and stop interrupt the check.
        # Only this POST receives the profile. Never attach it to shared state.
        def cancelled():
            return self._cancelled(app, binding)

        try:
            profile = node_port._execute(args, emit=lambda **event: None, cancelled=cancelled)
            with self.lock:
                if cancelled():
                    raise VpnError('stale_review')
                if not isinstance(profile, vpn_core.PrivateConfig):
                    return dict(ok=False, state='android_failed' if android else 'tun_failed')
                return dict(ok=True, state='android_exported' if android else 'exported',
                            profile=profile.to_bytes().decode('utf-8'))
        except VpnError as exc:
            if exc.code == 'cleanup_unconfirmed':
                previous = _error(exc)
            raise
        finally:
            with self.lock:
                self.status = previous
                self.job = None

    def _start(self, app, args, binding, session):
        self.password = secrets.token_urlsafe(32) if args.serve else None
        self.claim = secrets.token_hex(32) if args.serve else None
        self.binding = binding
        if args.resume_after:
            self.batch.interrupted = False
        else:
            self.batch = _Batch(args.panel_source, self.binding, args.reviewed_total)
        self.status = dict(ok=True, state='checking', session=session,
                           total=self.batch.total, rows=list(self.batch.rows))
        self.job = threading.Thread(target=self._run, args=(app, args, self.binding, session),
                                    daemon=True, name='personal-node')
        try:
            self.job.start()
        except RuntimeError:
            self.password = self.claim = self.job = None
            self.status = _error(None)
            raise
        return dict(self.status, **({'claim':self.claim} if self.claim else {}))


def handler(app, payload):
    try:
        return app._node_port.request(app, payload)
    except Exception as exc:
        return _error(exc)
