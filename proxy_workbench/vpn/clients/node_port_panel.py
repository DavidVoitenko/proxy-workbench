"""One local owner and one checked personal node port, bound to the reviewed network."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import secrets
import threading
import time
from types import SimpleNamespace

from . import node_port
from .. import core as vpn_core
from ..wireguard import port_panel as wireguard_port_panel
from .node_port_resume import CHECKPOINT_NAME
from ..exits import VpnError


def _error(exc):
    allowed = {'not_installed', 'binary_mismatch', 'review_changed', 'review_expired', 'invalid_row',
               'quic_last_required', 'single_target_required', 'invalid_node_list', 'invalid_target', 'private_conf_required', 'disabled', 'lan_enabled',
               'duplicate_node_file', 'invalid_request', 'busy', 'invalid_passphrase', 'invalid_android_selection', 'incompatible_android_pool',
               'cleanup_unconfirmed', 'stale_review', 'listener_unverified',
               'profile_changed', 'local_policy', 'invalid_destination', 'route_conflict', 'invalid_tun_selection',
               'invalid_subscription', 'invalid_node_sources', 'subscription_changed', 'subscription_failed',
               'resume_changed', 'confirmation_used', 'row_not_passed',
               'checkpoint_exists', 'checkpoint_missing', 'checkpoint_changed', 'invalid_checkpoint',
               'network_changed', 'network_unavailable'}
    code = getattr(exc, 'code', None)
    return dict(ok=False, state='error', code=code if code in allowed else 'unavailable')


def _mixed_sources(body):
    """Use the CLI's source order. Only explicit [path] and [path, host, pin] entries are accepted."""
    sources = body['sources']
    if (type(sources) is not list or not 2 <= len(sources) <= node_port.vpn_nodes.MAX_NODES
            or any(type(item) is not list or len(item) not in (1, 3)
                   or any(type(value) is not str for value in item) for item in sources)):
        raise VpnError('invalid_node_sources')
    remote = sum(len(item) == 3 for item in sources)
    if not 1 <= remote < len(sources) or remote > 4:
        raise VpnError('invalid_node_sources')
    return tuple(tuple(item) if len(item) == 3 else (item[0], None, None) for item in sources)


class _Batch:
    """Last reviewed selection, in RAM only. Browser rows carry no paths or logins."""

    def __init__(self, source, binding, total, subscription=False, add_conf=(), mixed=False, named=False):
        self.id = secrets.token_hex(16)
        self.source = source
        self.add_conf = add_conf
        self.binding = binding
        self.total = total
        self.subscription = subscription
        self.mixed = mixed
        self.named = named
        self.checkpoint = self.marker = None
        self.receipt = self.expires = self.partial = None
        self.rows = []
        self.interrupted = False
        self.stale = False
        self.spent = False

    def bind_checkpoint(self, series):
        self.checkpoint = series.checkpoint
        self.marker = series._marker(self.checkpoint.saved[0])
        self.receipt = self.checkpoint.name
        self.expires = series.issued + 300

    def valid(self, app):
        if not self.stale:
            try:
                owner, epoch = wireguard_port_panel._local(app)
                if self.checkpoint:
                    self.checkpoint.check()
                self.stale = (self.marker is not None and os.path.lexists(self.marker)
                              or self.expires is not None and time.time() >= self.expires
                              or owner is not self.binding[0] or epoch != self.binding[1]
                              or node_port._source_stamp(Path(self.source[0]), self.add_conf) != self.source[1])
            except (OSError, ValueError):
                self.stale = True
        return not self.stale

    def view(self, app):
        valid = self.valid(app)
        refused = any(r['result'] == 'target_refused' for r in self.rows)
        guarded = self.named or self.subscription or self.expires is not None
        can_select = (valid and not self.spent and not refused and (not guarded or bool(self.receipt))
                      and any(r['result'] == 'passed' for r in self.rows)
                      and (not self.named or len(self.rows) == self.total))
        return dict(batch=self.id, total=self.total, rows=list(self.rows), stale=not valid,
                    **({'named': True} if self.named else {}),
                    **({'subscription': True} if self.subscription else {}),
                    can_select=can_select,
                    **({'mixed': True} if self.mixed else {}),
                    **(dict(partial=self.partial, expires_at=self.expires) if valid and self.partial else {}),
                    **({'files': len(self.add_conf) + 1} if self.add_conf else {}),
                    interrupted=self.interrupted, resume=valid and self.interrupted
                    and (self.receipt is not None or not self.named and not self.subscription and self.expires is None)
                    and len(self.rows) < self.total and not refused)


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

    def _preview(self, args, result, binding):
        rows = result.get('rows', [])
        if args.panel_restore:
            # Only the signed prefix, after all pinned lists have been verified,
            # can rebuild a batch lost when the previous Desktop owner quit.
            args.completed = result.get('completed', [])
            args.resume_after = len(args.completed)
        args.reviewed_total = len(rows) + args.resume_after
        if result['state'] == 'restored':
            self._begin_batch(args, binding)
            self.batch.bind_checkpoint(args.series)
            self.status = dict(ok=True, state='restored')
            return dict(self.status)
        args.confirm = result['confirm']
        args.confirm_owner = args.confirm_credentials = False
        handle = secrets.token_hex(32)
        self.review = (handle, args, *binding, time.monotonic() + 60)
        extra = {}
        if result.get('prepare_next'):
            extra.update(prepare_next=True, requests=result['requests'])
        if args.named:
            extra.update(named=True, expires_at=result['expires_at'])
        if args.resume and (args.named or args.direct_gets):
            extra.update(completed=result.get('completed', []))
        if 'partial' in result:
            extra.update(partial=result['partial'], expires_at=result['expires_at'])
        if args.direct_gets:
            extra.update(subscription=True, fetch_only=result['state'] == 'subscription_preview',
                         direct_gets=args.direct_gets,
                         check_only=args.serve is None and args.android_pool is None and args.tun is None,
                         expires_at=result['expires_at'])
            if args.mixed:
                extra.update(mixed=True)
            if args.android_pool is not None:
                extra.update(pool_rows=result['pool_rows'])
            if args.tun is not None:
                extra.update(selected_check=result['selected_check'])
        if args.panel_row:
            extra.update(selection='checked_row', selected_check=result.get('selected_check', args.panel_row),
                         seconds=args.seconds)
            if args.verify_port:
                extra['verify_port'] = True
        if result.get('selection') == 'first_reachable':
            args.candidates = [dict(item) for item in rows]
            extra.update({key: result[key] for key in ('selection', 'max_tcp_checks', 'seconds', 'protocols')})
        if rows and (args.named or args.direct_gets or args.panel_row or 'selection' in result or args.add_conf
                     or args.android_pool is not None or ',' in args.target):
            extra.update(requests=result['requests'] + int(args.verify_port))
        if args.android_pool is not None:
            extra.update(client='android', destination_rules_included=False,
                         encrypted=result['encrypted'], filename=result['filename'])
        if args.tun is not None:
            extra.update(route=result['route'], platform=result['platform'])
        return dict(ok=True, state='preview', rows=rows, core=result['core'], confirmation=handle, **extra)

    def _run(self, app, args, binding, session, fetching):
        ordered = isinstance(args.serve, tuple)

        def cancelled():
            return self._cancelled(app, binding)

        def emit(**row):
            with self.lock:
                if row['state'] == 'claimed':
                    # A mixed continuation spends its receipt only at the first
                    # new probe. A cancelled GET must preserve the prior batch.
                    if not self.closed:
                        self._begin_batch(args, binding)
                    return
                if row['state'] == 'progress':
                    # Selection emits progress only for HEAD. Wait for the complete
                    # ordered report, including TCP failures, before recording it.
                    if self.batch is not None and not ordered:
                        record = dict(row['measurement'], checked_at=int(time.time()))
                        self.batch.rows.append(record)
                        self.batch.partial = None
                        self.batch.receipt = None
                        if not cancelled():
                            self.status.update(rows=list(self.batch.rows), total=self.batch.total)
                    return
                if (self.batch is not None and (args.direct_gets or args.resumable) and not args.serve
                        and row['state'] in ('checked', 'interrupted')):
                    if row.get('expires_at'):
                        self.batch.receipt = row.get('checked_receipt') or row.get('resume')
                        self.batch.expires = row['expires_at']
                        self.batch.partial = row.get('partial')
                        if args.named:
                            self.batch.bind_checkpoint(args.series)
                    if row['state'] == 'interrupted':
                        return
                if cancelled():
                    return
                selection = {}
                if 'port_check' in row:
                    selection['port_check'] = row['port_check']
                if ordered and row['state'] in ('checked', 'listening'):
                    self.batch.rows = [dict(item, checked_at=int(time.time())) for item in row['rows']]
                    selection = dict(selection='first_reachable', skipped=row['skipped'],
                                     untried=args.candidates[len(row['rows']):])
                if row['state'] == 'checked':
                    if args.direct_gets or args.resumable:
                        # Only the owner process keeps the CLI's one-use receipts.
                        row = dict(state='checked', ok=row['ok'], skipped=row['skipped'])
                    row.update(rows=list(self.batch.rows), total=self.batch.total, **selection)
                    if not ordered:
                        row['ok'] = (row['ok'] and len(self.batch.rows) == self.batch.total
                                     and all(r['result'] == 'passed' for r in self.batch.rows))
                if row['state'] == 'listening':
                    if ordered:
                        selection.update(active_row=row['active_row'], protocols=row['protocols'], seconds=row['seconds'])
                    elif args.panel_row:
                        selection.update(selection='checked_row', active_row=args.serve, seconds=row['seconds'], untried=[])
                    if args.direct_gets:
                        selection.update(subscription=True, seconds=row['seconds'])
                        if args.mixed:
                            selection.update(mixed=True)
                        if not ordered:
                            selection.update(active_row=args.serve, untried=[])
                    self.status = dict(ok=True, state='listening', session=session, port=row['ports'][0],
                                       expires=int(time.time()) + row['seconds'], rows=row['rows'], **selection)
                else:
                    self.status = row

        failure = None
        result = {}
        try:
            node_port._execute(args, emit=result.update if fetching else emit,
                               cancelled=cancelled, password=self.password)
            if fetching and result.get('state') not in ('preview', 'restored'):
                raise VpnError('subscription_failed')
        except Exception as exc:
            failure = _error(exc)
        finally:
            with self.lock:
                batch = self.batch
                if batch and (failure or cancelled()):
                    if not fetching and not args.serve:
                        batch.interrupted = len(batch.rows) < batch.total
                    if (failure and (not fetching and not args.serve or args.mixed and (args.resume or args.from_check))
                            and failure['code'] in ('review_changed', 'profile_changed', 'local_policy',
                                                    'resume_changed', 'subscription_changed', 'network_changed',
                                                    'confirmation_used', 'review_expired')):
                        batch.stale = True
                if failure and failure['code'] == 'cleanup_unconfirmed':
                    self.status = failure
                elif cancelled():
                    self.status = dict(ok=True, state='closed')
                elif failure:
                    self.status = failure
                elif fetching:
                    # Keep the next review out of shared status. The initiating
                    # tab can claim it once, even if another tab polls first.
                    preview = self._preview(args, result, binding)
                    if preview['state'] == 'preview':
                        args.pending = (self.claim, session, preview)
                        self.status = dict(ok=True, state='closed')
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
                pending = getattr(self.review[1], 'pending', None) if self.review else None
                if (pending and type(claim) is str and claim.isascii()
                        and secrets.compare_digest(claim, pending[0])):
                    self.review[1].pending = None
                    if time.monotonic() >= self.review[4] or self._cancelled(app, self.review[2:4]):
                        self.review = None
                        raise VpnError('stale_review')
                    return pending[2]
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
            if action == 'discard' and set(body) == {'action', 'confirmation'}:
                if self.review and body['confirmation'] == self.review[0]:
                    self.review = None
                return dict(ok=True, state='closed')
            # A delayed duplicate GET approval must not consume the next
            # review, which may already be waiting for its tab to claim it.
            if (self.review and action == 'subscription_fetch'
                    and self.review[1].direct_gets and body.get('confirmation') != self.review[0]):
                raise VpnError('stale_review')
            review, self.review = self.review, None
            if action == 'stop' and set(body) == {'action', 'session'}:
                pending = getattr(review[1], 'pending', None) if review else None
                if pending and body['session'] == pending[1]:
                    return dict(self.status)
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
            fields = {'action', 'path', 'target'}
            add_conf = ()
            if 'add_conf' in body:
                extra = body['add_conf']
                if (action not in ('preview', 'resume', 'from_row', 'tun_preview', 'android_preview')
                        or type(extra) is not list or not 1 <= len(extra) < node_port.vpn_nodes.MAX_NODES):
                    raise VpnError('invalid_request')
                add_conf = tuple(extra)
                fields.add('add_conf')
            tun = action == 'tun_preview'
            android = action == 'android_preview'
            mixed = 'sources' in body
            subscription = action == 'subscription_preview' or (android and mixed) or (
                action in ('resume', 'from_row', 'tun_preview') and (mixed or 'subscription_host' in body))
            add_subscription = ()
            if mixed:
                if not subscription or add_conf or 'add_subscription' in body:
                    raise VpnError('invalid_request')
                fields = {'action', 'sources', 'target'}
            elif subscription:
                fields.update(('subscription_host', 'fetch_sha256'))
            if 'add_subscription' in body:
                extra = body['add_subscription']
                if (not subscription or type(extra) is not list or not 1 <= len(extra) <= 3
                        or any(type(group) is not list or len(group) != 3
                               or any(type(value) is not str for value in group) for group in extra)):
                    raise VpnError('invalid_subscription')
                add_subscription = tuple(map(tuple, extra))
                fields.add('add_subscription')
            if 'encrypt_android_pool' in body:
                if not android or body['encrypt_android_pool'] is not True:
                    raise VpnError('invalid_request')
                fields.add('encrypt_android_pool')
            named = 'checkpoint' in body or 'resume' in body
            if 'prepare_next' in body:
                if (action not in ('preview', 'resume') or body['prepare_next'] is not True
                        or subscription or add_conf or body.get('serve') != 0):
                    raise VpnError('invalid_request')
                fields.add('prepare_next')
            if 'verify_port' in body:
                if action != 'from_row' or body['verify_port'] is not True:
                    raise VpnError('invalid_request')
                fields.add('verify_port')
            if named:
                name = body.get('checkpoint', body.get('resume'))
                if (action not in ('preview', 'subscription_preview') or body.get('serve') != 0
                        or type(name) is not str or not CHECKPOINT_NAME.fullmatch(name)):
                    raise VpnError('invalid_checkpoint')
                fields.add('checkpoint' if 'checkpoint' in body else 'resume')
            check_fields = fields | {'serve', 'seconds'}
            if ((android and set(body) == fields | {'rows', 'batch'})
                    or (tun and set(body) == fields | {'row', 'batch', 'route_ip', 'platform'})
                    or (action in ('preview', 'subscription_preview') and set(body) == check_fields)
                    or (action in ('resume', 'from_row') and set(body) == check_fields | {'batch'})):
                target = body['target']
                if mixed:
                    sources = _mixed_sources(body)
                    path, host, digest = sources[0]
                    additional = sources[1:]
                    direct_gets = sum(item[1] is not None for item in sources)
                else:
                    path = body['path']
                    host, digest = body.get('subscription_host'), body.get('fetch_sha256')
                    additional = add_subscription or add_conf
                    direct_gets = 1 + len(add_subscription) if subscription else 0
                if android:
                    numbers = node_port.android_pool.numbers(body['rows'])
                    row, seconds = 0, None
                else:
                    row, seconds = (body['row'], None) if tun else (body['serve'], body['seconds'])
                ordered = action == 'preview' and type(row) is str
                if subscription:
                    if not mixed and (add_conf or type(host) is not str or type(digest) is not str):
                        raise VpnError('invalid_subscription')
                    if tun:
                        if type(row) is not int or not 1 <= row <= node_port.vpn_nodes.MAX_NODES:
                            raise VpnError('invalid_row')
                    elif type(row) is str:
                        row = node_port._serve_rows(row)
                        ordered = isinstance(row, tuple)
                    elif type(row) is not int or row != 0:
                        raise VpnError('invalid_subscription')
                    if mixed and (ordered or (action in ('from_row', 'tun_preview')) != bool(row)):
                        raise VpnError('invalid_row')
                elif ordered:
                    row = node_port._serve_rows(row)
                    if not isinstance(row, tuple):
                        raise VpnError('invalid_row')
                extra_paths = tuple(item[0] for item in additional) if subscription else add_conf
                if (any(type(p) is not str or not os.path.isabs(p) or not p.endswith('.conf')
                        or len(p) > 4096 for p in (path, *extra_paths))
                        or type(target) is not str or len(target) > 2031
                        or (not ordered and (type(row) is not int or not 0 <= row <= 8))
                        or (not tun and not android and (type(seconds) is not int or not 1 <= seconds <= 86400))):
                    raise VpnError('invalid_request')
                args = SimpleNamespace(conf=path, add_conf=add_conf, target=target, data=str(app.data),
                                       serve=None if tun else row or None,
                                       seconds=seconds if row else None, port=None, confirm=None,
                                       confirm_owner=False, password_stdin=False,
                                       route_ip=body.get('route_ip'), platform=body.get('platform'),
                                       tun=row if tun else None, output=None, confirm_route=False, confirm_credentials=False,
                                       fetch_sha256=digest, subscription_host=host, additional=additional,
                                       direct_gets=direct_gets, mixed=mixed, resumable=mixed and action == 'subscription_preview',
                                       named=named, checkpoint=body.get('checkpoint'), panel_restore='resume' in body,
                                       restore_completed='resume' in body, panel_row=None, verify_port='verify_port' in body,
                                       prepare_next='prepare_next' in body,
                                       resume=body.get('resume'), from_check=None,
                                       android_pool=body.get('rows') if android else None,
                                       encrypt_android_pool='encrypt_android_pool' in body,
                                       confirm_device_pool=False)
                args.panel_source = None
                args.panel_paths = extra_paths
                args.resume_after = 0
                if named:
                    args.resumable = True
                elif not subscription and action == 'preview' and not row and (add_conf or ',' in target):
                    args.panel_epoch = generation
                    args.resumable = True
                if action not in ('preview', 'subscription_preview'):
                    batch = self.batch
                    if (not batch or batch.subscription != subscription or batch.mixed != mixed
                            or body['batch'] != batch.id):
                        raise VpnError('stale_review')
                    snapshot = batch.view(app)
                    if snapshot['stale'] or batch.spent:
                        raise VpnError('stale_review')
                    if action == 'from_row':
                        if not snapshot['can_select']:
                            raise VpnError('stale_review')
                        args.panel_row = next((r for r in batch.rows if r['row'] == row and r['result'] == 'passed'), None)
                        if not args.panel_row:
                            raise VpnError('row_not_passed' if subscription else 'stale_review')
                    if batch.named:
                        if not batch.checkpoint or action != 'resume' and not snapshot['can_select']:
                            raise VpnError('stale_review')
                        args.named = True
                        args.resumable = action == 'resume'
                        args.panel_saved = batch.checkpoint.saved
                        if not subscription and (android or tun):
                            args.panel_export = batch.receipt
                    if android:
                        passed = {item['row'] for item in batch.rows
                                  if item['protocol'] == 'trojan' and item['result'] == 'passed'}
                        if not passed.issuperset(numbers):
                            raise VpnError('invalid_android_selection' if mixed else 'stale_review')
                    if subscription:
                        if not batch.receipt:
                            raise VpnError('stale_review')
                        if action == 'resume' and row == 0 and batch.interrupted:
                            args.resume = batch.receipt
                            args.resume_after = len(batch.rows)
                        elif android or tun or (action == 'from_row' and type(row) is int and row):
                            args.from_check = batch.receipt
                        else:
                            raise VpnError('invalid_row')
                    elif batch.add_conf != add_conf or batch.expires is not None and not batch.receipt:
                        raise VpnError('stale_review')
                    elif action == 'resume':
                        if row or not snapshot['resume']:
                            raise VpnError('stale_review')
                        args.resume_after = len(batch.rows)
                        if batch.receipt:
                            if not batch.named:
                                args.panel_epoch = generation
                            args.resumable = True
                            args.resume = batch.receipt
                    elif tun and not any(r['row'] == row and r['result'] == 'passed' for r in batch.rows):
                        raise VpnError('stale_review')
                    elif action == 'from_row' and batch.receipt:
                        if not batch.named:
                            args.panel_epoch = generation
                        args.from_check = batch.receipt
                    args.panel_source = batch.source
                result = {}
                node_port._execute(args, emit=result.update, cancelled=lambda: False)
                return self._preview(args, result, (gateway, generation))
            android = action == 'android_download'
            download = android or action == 'tun_download'
            fetching = action == 'subscription_fetch'
            subscription = fetching or action in ('subscription_open', 'subscription_check')
            approvals = {'confirm'}
            if subscription:
                approvals.add('confirm_credentials')
            if download:
                approvals.update(('confirm_device_pool' if android else 'confirm_route', 'confirm_credentials'))
            encrypted = android and review is not None and review[1].encrypt_android_pool
            if encrypted:
                approvals.add('confirm_encryption')
            required = {'action', 'confirmation'} | approvals
            if encrypted:
                required.add('passphrase')
            if (not (action == 'apply' or download or subscription)
                    or set(body) != required
                    or any(body[key] is not True for key in approvals)):
                raise VpnError('invalid_request')
            if (not review or type(body['confirmation']) is not str or not body['confirmation'].isascii()
                    or not secrets.compare_digest(body['confirmation'], review[0]) or gateway is not review[2]
                    or generation != review[3] or time.monotonic() >= review[4]):
                raise VpnError('stale_review')
            args = review[1]
            if getattr(args, 'pending', None):
                raise VpnError('invalid_request')
            if args.confirm.startswith('ng1.'):
                expected = 'subscription_fetch'
            elif args.android_pool is not None:
                expected = 'android_download'
            elif args.tun is not None:
                expected = 'tun_download'
            elif args.direct_gets:
                expected = 'subscription_open' if args.serve else 'subscription_check'
            else:
                expected = 'apply'
            if action != expected:
                raise VpnError('invalid_request')
            # The phrase belongs to this one POST, never to review, batch or port state.
            passphrase = body.get('passphrase')
            if encrypted:
                node_port.android_pool.validate_passphrase(passphrase)
            args.confirm_owner = True
            args.confirm_credentials = subscription
            args.restore_completed = args.panel_restore and fetching
            self.stop.clear()
            session = secrets.token_hex(16)
            binding = (gateway, generation)
            if not download:
                return self._start(app, args, binding, session, fetching)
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

        def observe(**event):
            # Only a new probe spends a subscription or named check. A cancelled download
            # before this point can still be reviewed with fresh approvals.
            if event['state'] == 'claimed':
                with self.lock:
                    if self.batch:
                        self.batch.receipt = None
                        self.batch.stale = True

        try:
            profile = node_port._execute(args, emit=observe, cancelled=cancelled, password=passphrase)
            with self.lock:
                # Subscription and named exports retire their batch at the first probe.
                # Unnamed local Android checks still need a valid batch here.
                if cancelled() or (android and not args.mixed and not args.named and not self.batch.valid(app)):
                    raise VpnError('stale_review')
                if args.named or args.direct_gets:
                    args.series.check()
                if not isinstance(profile, vpn_core.PrivateConfig):
                    return dict(ok=False, state='android_failed' if android else 'tun_failed')
                data = profile.to_bytes()
                if encrypted:
                    if not data.startswith(node_port.android_pool.MAGIC):
                        raise VpnError('review_changed')
                    return dict(ok=True, state='android_exported', encrypted=True,
                                profile_base64=base64.b64encode(data).decode('ascii'))
                return dict(ok=True, state='android_exported' if android else 'exported',
                            profile=data.decode('utf-8'))
        except VpnError as exc:
            if exc.code == 'cleanup_unconfirmed':
                previous = _error(exc)
            raise
        finally:
            with self.lock:
                self.status = previous
                self.job = None

    def _begin_batch(self, args, binding):
        if not args.panel_restore and (args.resume_after or args.resume):
            self.batch.interrupted = False
            if args.named:
                self.batch.checkpoint = self.batch.marker = None
            if args.direct_gets or args.named:
                self.batch.receipt = self.batch.partial = None
        else:
            self.batch = _Batch(args.panel_source, binding, args.reviewed_total, named=args.named,
                                subscription=bool(args.direct_gets), mixed=args.mixed, add_conf=args.panel_paths)
            self.batch.spent = bool(args.panel_row)
            if args.panel_restore:
                self.batch.rows = list(args.completed)
            if args.resumable and not args.direct_gets:
                self.batch.expires = args.series.issued + 300

    def _start(self, app, args, binding, session, fetching):
        self.password = secrets.token_urlsafe(32) if args.serve and not fetching else None
        self.claim = secrets.token_hex(32) if fetching or args.serve else None
        self.binding = binding
        if fetching:
            self.status = dict(ok=True, state='fetching', session=session)
        else:
            if not (args.mixed and (args.resume or args.from_check)):
                self._begin_batch(args, binding)
            previous = args.completed if args.panel_restore else self.batch.rows if args.resume_after else []
            self.status = dict(ok=True, state='checking', session=session,
                               total=args.reviewed_total, rows=list(previous))
        self.job = threading.Thread(target=self._run, args=(app, args, self.binding, session, fetching),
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
