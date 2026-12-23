"""Owner Desktop only. A fixed local profile names one pinned SSH service."""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import select
import signal
import stat
import sys
import threading
import time
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from proxy_workbench.base.storage import backup_guard
from . import port as ssh_port, port_saved as ssh_port_saved
from ..wireguard import nm as wireguard_nm, port_guard as wireguard_port_guard, port_panel as wireguard_port_panel
from ..exits import VpnError

_NAME = ssh_port_saved.NAME
_FIELDS = {'server', 'ssh_port', 'user', 'allow', 'seconds'}


def _root():
    import pwd

    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    info = home.lstat()
    if (not home.is_absolute() or home.resolve(strict=True) != home or info.st_uid != os.getuid()
            or info.st_mode & 0o022):
        raise VpnError('private_directory_required')
    return home / '.proxy-workbench-ssh'


def _directory(folder):
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700 or folder.resolve(strict=True) != folder):
        raise VpnError('private_directory_required')
    return wireguard_nm._stamp(info)


def _session():
    if sys.platform == 'win32':
        from .port_windows import session
        return session()
    return nullcontext()


def _profiles():
    with _session() as windows:
        root = windows.profile_root() if windows else _root()
        try:
            (windows.directory if windows else _directory)(root)
        except FileNotFoundError:
            return []
        names = []
        for path in root.iterdir():
            if _NAME.fullmatch(path.name):
                try:
                    # Release per-profile handles before visiting the next name.
                    with _session() as entry:
                        (entry.directory if entry else _directory)(path)
                except (OSError, VpnError):
                    continue
                names.append(path.name)
        return sorted(names)


def _profile(name, windows):
    """Read only the fixed profile fields. Each command builds its own SSH review."""
    if type(name) is not str or not _NAME.fullmatch(name):
        raise VpnError('invalid_request')
    root = windows.profile_root() if windows else _root()
    directory = windows.directory if windows else _directory
    root_stamp = directory(root)
    if not any(path.name == name for path in root.iterdir()):
        raise VpnError('invalid_request')
    folder = root / name
    # Bind the directory as well. In particular OpenSSH must not discover an
    # unreviewed certificate or public key beside the dedicated identity.
    folders = ((str(root), root_stamp), (str(folder), directory(folder)))
    if {entry.name for entry in folder.iterdir()} != {'profile.json', 'identity', 'host.pub'}:
        raise VpnError('invalid_profile')
    path = folder / 'profile.json'
    read = windows.read if windows else ssh_port._input
    data, stamp = read(str(path), private=True)
    spec = json.loads(data.decode('utf-8'), object_pairs_hook=backup_guard.unique_members)
    if (type(spec) is not dict or set(spec) != _FIELDS
            or any(type(spec[k]) is not int for k in ('ssh_port', 'seconds'))
            or any(type(spec[k]) is not str or not spec[k].isascii() or not spec[k].isprintable()
                   or len(spec[k]) > 280 for k in ('server', 'user', 'allow'))):
        raise VpnError('invalid_profile')
    spec.update(identity=str(folder / 'identity'), server_key=str(folder / 'host.pub'))
    return spec, (*folders, (str(path), stamp))


def _read(name, ticket=None, *, windows=None, review_seed=None, connect_attempts=1):
    spec, stamps = _profile(name, windows)
    args = argparse.Namespace(**spec, port=0, confirm=ticket, confirm_owner=ticket is not None, password_stdin=True)
    plan = ssh_port._plan(args, windows, review_seed=review_seed, connect_attempts=connect_attempts)
    plan['stamps'] += stamps
    if not ssh_port._same(plan):
        raise VpnError('review_changed')
    return args, plan


def _changed(name, saved):
    # Opening My proxies must not read any private keys or start SSH.
    try:
        with _session() as windows:
            root = windows.profile_root() if windows else _root()
            directory = windows.directory if windows else _directory
            directory(root)
            folder = root / name
            directory(folder)
            files = ('identity', 'host.pub', 'profile.json')
            if {entry.name for entry in folder.iterdir()} != set(files):
                return True
            return ssh_port_saved.digest([wireguard_nm._stamp((folder / f).lstat()) for f in files]) != saved['files']
    except (OSError, VpnError):
        return True


def worker(argv):
    """Private re-exec. Receive the selection and password through stdin only."""
    if sys.platform == 'win32':
        from .port_desktop_windows import worker as run
        return run(argv)
    if sys.platform not in ('darwin', 'linux') or len(argv) != 1:
        return 2
    try:
        owner = int(argv[0])
        if owner <= 2:
            return 2
        for fd in (0, 1, owner):
            wireguard_port_guard._check_pipe(fd)
        name, stamps, ticket = json.loads(sys.stdin.readline(4096))
        if not isinstance(ticket, str):
            return 2
        args, plan = _read(name, ticket)
        if ([list(stamp) for _, stamp in plan['stamps']] != stamps or select.select([owner], [], [], 0)[0]):
            return 2

        checks = plan['checks'] = threading.Event()

        def watch():
            # EOF includes a hard exit of Desktop. If normal CLI teardown
            # stalls, exiting also closes the pipe to the SSH supervisor.
            # The only command is one byte. No target, port or credentials
            # from a caller can override the worker's own reviewed session.
            try:
                while os.read(owner, 1) == b'?':
                    checks.set()
            finally:
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(12)
                os._exit(2)

        threading.Thread(target=watch, daemon=True).start()
        ssh_port._start(args, plan)
        return 0
    except Exception:  # noqa: BLE001 - keep private worker errors off the pipe
        return 2


class _Child(wireguard_port_panel._Child):
    worker_flag = '--ssh-desktop'
    closed_event: ClassVar = {'state': 'closed'}
    count = 1

    https = None
    record = None
    storage_error = False

    def _rows(self):
        return super()._events()

    def _events(self):
        for row in self._rows():
            if row is not None and row.get('state') == 'https':
                from .port_check import valid

                if (self.https != {'result': 'checking'} or set(row) != {'state', 'check'}
                        or not valid(row['check'])):
                    raise VpnError('listener_unverified')
                if self.record:
                    self.check_owner()
                    try:
                        self.record(row['check'])
                        self.storage_error = False
                    except VpnError:
                        self.storage_error = True
                self.https = row['check']
                yield None
            else:
                yield row

    def check(self):
        if self.https == {'result': 'checking'}:
            return
        self.https = {'result': 'checking'}
        try:
            self.owner.write(b'?')
            self.owner.flush()
        except (OSError, ValueError):
            self.failed = True
            raise VpnError('ssh_unavailable') from None

    def _send(self, review, password):
        name, stamps, _ = review.selection
        with self.process.stdin as pipe:
            pipe.write(json.dumps([name, stamps, review.token]).encode('ascii') + b'\n')
            pipe.write(password.encode('ascii') + b'\n')

    def launch(self, review, password, check_owner, *, monitor=True):
        seconds = review.selection[-1]
        self._send(review, password)
        self.events = self._events()
        deadline = time.monotonic() + 35
        for row in self.events:
            check_owner()
            if time.monotonic() >= deadline:
                raise VpnError('ssh_unavailable')
            if row is not None:
                break
        if row == self.closed_event:
            # The worker already finished teardown. Closing its owner pipe
            # during interpreter shutdown could turn a clean exit into SIGTERM.
            self.process.wait(timeout=2)
            raise VpnError('ssh_unavailable')
        port = row.get('port')
        if (type(port) is not int or not 1024 <= port <= 65535 or type(row.get('seconds')) is not int
                or row != {'state': 'listening', 'host': '127.0.0.1', 'username': 'workbench', 'port': port,
                           'seconds': seconds, 'delivery': 'unverified'}
                or self.process.poll() is not None):
            raise VpnError('listener_unverified')
        self.check_owner = check_owner
        self.deadline = time.monotonic() + seconds
        if monitor:
            self.watch(check_owner)
        return port


@dataclass(frozen=True, repr=False)
class _Review(wireguard_port_panel._Review):
    check_https: bool
    receipt: str | None = None


class _Batch(threading.Thread):
    """Report only closed checks. Keep tickets and worker arguments off the status path."""

    def __init__(self, reviews, bookmarks, pending, check_owner, lease):
        _, deadline, checkpoint, estimates, retry = pending.selection
        super().__init__(target=self._check, args=(reviews, bookmarks, check_owner, checkpoint, lease, retry),
                         daemon=True)
        self.progress = {checkpoint.mode: checkpoint.name} if checkpoint else {}
        self.revision = None
        self.deadline = deadline
        self.retried = retry.selected if retry else ()
        self.session = secrets.token_hex(16)
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.gateway, self.generation = pending.gateway, pending.generation
        # Only the reviewed bindings and a short estimate survive the workers.
        # Never reuse a worker ticket or expose pricing in passive status.
        self.pins = {r.selection[0]: r.binding for r in reviews}
        self.estimates = estimates
        self.results = dict.fromkeys(self.pins)
        self.completed = False

    def _record(self, row):
        with self.lock:
            self.results[row['profile']] = row

    def _check(self, reviews, bookmarks, check_owner, checkpoint, lease, retry):
        from .port_batch import measure_all

        def guard():
            if self.cancel.is_set():
                raise VpnError('cancelled')
            check_owner()

        def measure(pending, check, report):
            carried = []
            if retry:
                # Checkpoints have already accounted for previous passes.
                # Keep unselected failures in the report without launching them.
                for review in pending:
                    name = review.selection[0]
                    if name not in retry.selected:
                        row = retry.previous[name]
                        if row['result'] == 'passed':
                            row = {'profile': name, 'result': 'previously_passed', 'checked_at': row['checked_at']}
                        report(row)
                        carried.append(row)
                pending = [r for r in pending if r.selection[0] in retry.selected]
            return carried + measure_all(pending, bookmarks, self.deadline, check, report)

        try:
            with lease:
                if checkpoint:
                    summary = checkpoint.execute(reviews, measure, guard, report=self._record)
                    with self.lock:
                        self.revision = checkpoint.revision
                        self.progress['resumable'] = summary['resumable']
                        if 'code' in summary:
                            self.progress['code'] = summary['code']
                else:
                    measure(reviews, guard, self._record)
            self.completed = True
        except Exception as exc:  # noqa: BLE001 - never publish local worker diagnostics
            # A failed initial dirty write prevents every launch. Unexpected
            # interruptions after that point leave cleanup unconfirmed.
            storage = isinstance(exc, VpnError) and exc.code == 'ssh_storage'
            with self.lock:
                if checkpoint:
                    self.progress.update(resumable=False, code='ssh_storage' if storage else 'cleanup_unconfirmed')
                for name, result in self.results.items():
                    if result is None:
                        self.results[name] = {'profile': name, 'result': 'not_started' if storage else 'cleanup_unconfirmed'}

    def _closed(self):
        return (not self.is_alive() and self.completed and not self.cancel.is_set()
                and not self.progress.get('code')
                and all(r and r['result'] not in ('cancelled', 'deadline', 'not_started', 'cleanup_unconfirmed',
                                                  'ssh_storage', 'review_changed') for r in self.results.values()))

    def _retryable(self):
        if not self._closed():
            return []
        return [name for name, row in self.results.items() if row['result'] == 'connect_timeout']

    def retry(self, session, profiles):
        from .port_batch import Retry

        if (session != self.session or type(profiles) is not list or not 1 <= len(profiles) <= len(self.pins)
                or profiles != [name for name in self._retryable() if name in profiles]):
            raise VpnError('stale_review')
        return Retry(self.session, tuple(profiles), self.pins, self.results, self.revision)

    def _ready(self, name):
        # A named batch can still have unrelated failures after a selective
        # retry. In that case only a new pass can authorize a port review.
        return (self._closed() and (not self.progress.get('resumable') or name in self.retried)
                and self.results[name]['result'] in ('passed', 'previously_passed'))

    def receipt(self, selection, pin, plan):
        name = selection[0]
        row = self.results[name]
        if not self._ready(name):
            raise VpnError('stale_review')
        binding = ssh_port_saved.digest([selection, pin, plan['checkpoint_binding']])
        if not secrets.compare_digest(self.pins[name], binding):
            raise VpnError('review_changed')
        info = {'result': row['result'], 'checked_at': row['checked_at'],
                'name': self.progress.get('resume') or self.progress.get('checkpoint')}
        if self.estimates:
            info['estimate'] = self.estimates[name]
        return info, ssh_port_saved.digest([self.session, binding, info])

    def status(self):
        with self.lock:
            state = 'stopping' if self.cancel.is_set() else 'running'
            live = self.is_alive()
            connect = [] if live else [name for name in self.results if self._ready(name)]
            return {'state': state if live else 'finished', 'session': self.session,
                    'can_connect': bool(connect), 'connectable': connect,
                    'retryable': [] if live else self._retryable(),
                    'retried': list(self.retried), 'total': len(self.results),
                    'results': [r for r in self.results.values() if r], **self.progress}


def _batch_quote(payload):
    if 'quote_base64' not in payload:
        return None
    from .port_cost import MAX_QUOTE_BYTES

    value = payload['quote_base64']
    if type(value) is not str or not 0 < len(value) <= 4 * ((MAX_QUOTE_BYTES + 2) // 3):
        raise VpnError('invalid_quote')
    try:
        return base64.b64decode(value, validate=True)
    except ValueError:
        raise VpnError('invalid_quote') from None


def _refusal(row):
    return {'ok': False, 'code': 'review_changed', **row}


class Panel(wireguard_port_panel.Panel):
    """Share the Desktop shutdown lock, child ownership and cleanup protocol."""

    def __init__(self, host):
        super().__init__(host)
        self._server = host.server
        self.save_review = self.batch_review = self.batch = None

    def close(self):
        super().close()
        self.batch_review = None
        if self.batch:
            self.batch.cancel.set()
            self.batch.join()

    @property
    def bookmarks(self):
        return ssh_port_saved.Bookmarks(self._server.app.data)

    def _owner(self, app, review=None):
        with app.mutex:
            if (self.closed or self.host.app is not app or self.host._quitting
                    or getattr(app, '_ssh_port', None) is not self
                    or self.host.server is not self._server or self._server.app is not app
                    or self._server.server_address[0] != '127.0.0.1' or self._server.server_port != app._gui_port):
                raise VpnError('disabled')
            gateway, generation = wireguard_port_panel._local(app)
            if review and (gateway is not review.gateway or generation != review.generation):
                raise VpnError('stale_review')
            return gateway, generation

    def _batch_request(self, app, payload, pending, gateway, generation):
        from . import port_batch as ssh_port_batch

        bookmarks = self.bookmarks
        retry = None
        if payload['action'] == 'batch-retry-preview':
            if set(payload) != {'action', 'session', 'profiles'} or not self.batch:
                raise VpnError('stale_review')
            self._owner(app, self.batch)
            retry = self.batch.retry(payload['session'], payload['profiles'])
            names, deadline = list(retry.pins), self.batch.deadline
            estimates = self.batch.estimates
            checkpoint = None
            if retry.revision:
                from .port_checkpoint import Checkpoint

                progress = self.batch.progress
                name = progress.get('resume') or progress['checkpoint']
                checkpoint = Checkpoint(bookmarks.path.parent, name, True, names)
        elif payload['action'] == 'batch-preview':
            fields = {'action', 'profiles', 'deadline'}
            extra = set(payload) - fields - {'quote_base64'}
            if (not fields <= payload.keys() or extra not in (set(), {'checkpoint'}, {'resume'})
                    or not ssh_port_batch.valid_selection(payload['profiles'], payload['deadline'])):
                raise VpnError('invalid_request')
            names, deadline = list(payload['profiles']), payload['deadline']
            checkpoint = None
            if extra:
                from .port_checkpoint import Checkpoint

                name = payload[extra.pop()]
                if type(name) is not str or not _NAME.fullmatch(name):
                    raise VpnError('invalid_request')
                checkpoint = Checkpoint(bookmarks.path.parent, name, 'resume' in payload, names)
            self.batch = None
            estimates = {}
        if payload['action'] != 'batch-apply':
            row = ssh_port_batch.review(names, deadline, bookmarks, checkpoint=checkpoint,
                                        quote=_batch_quote(payload), retry=retry)
            if row['state'] == 'refused':
                return _refusal(row)
            if retry:
                row['retry_session'] = retry.session
                if estimates:
                    for profile in row['profiles']:
                        profile['estimate'] = estimates[profile['profile']]
            for item in row.get('monthly_cost', {}).get('items', []):
                estimate = {k: item[k] for k in ('provider', 'currency', 'count', 'monthly_total')}
                estimates.update(dict.fromkeys(item['profiles'], estimate))
            pending = wireguard_port_panel._Review(
                (names, deadline, checkpoint, estimates, retry), row.pop('confirm'), secrets.token_urlsafe(32),
                time.monotonic() + 60, gateway, generation)
            self._owner(app, pending)
            self.batch_review = pending
            return dict(ok=True, confirmation=pending.handle, **row)

        handle = payload.get('confirmation')
        if (set(payload) - {'quote_base64'} != {'action', 'confirmation', 'confirm'}
                or not pending or payload['confirm'] is not True
                or type(handle) is not str or not handle.isascii()
                or not secrets.compare_digest(pending.handle, handle) or time.monotonic() >= pending.expires):
            raise VpnError('stale_review')
        self._owner(app, pending)
        names, deadline, checkpoint, _, retry = pending.selection
        if retry:
            if not self.batch or 'quote_base64' in payload:
                raise VpnError('stale_review')
            self.batch.retry(retry.session, list(retry.selected))
        # Hand the file lock to the worker only after a successful start.
        # Refusals and startup failures release it here.
        with ExitStack() as cleanup:
            lease = ExitStack()
            cleanup.callback(lease.close)
            if checkpoint:
                lease.enter_context(checkpoint.exclusive())
            reviews = ssh_port_batch.review(names, deadline, bookmarks, pending.token, checkpoint=checkpoint,
                                            quote=_batch_quote(payload), retry=retry)
            if isinstance(reviews, dict):
                return _refusal(reviews)
            self._owner(app, pending)
            batch = _Batch(reviews, bookmarks, pending, lambda: self._owner(app, pending), lease)
            batch.start()
            cleanup.pop_all()
            self.batch = batch
        return {'ok': True, 'batch': batch.status()}

    def request(self, app, payload):
        if self.child and (self.child.failed or self.child.process.poll() is not None):
            ended = self._stop()
            if not ended['ok']:
                return ended
        if payload == {'action': 'saved'}:
            status = self.request(app, {'action': 'status'})
            if not status['ok']:
                return status
            self._owner(app)
            saved = []
            try:
                for name, row in self.bookmarks.read().items():
                    changed = _changed(name, row)
                    saved.append({'profile': name, 'changed': changed, 'https': None if changed else row['https']})
            except VpnError:
                return dict(status, storage_error=True, saved=[])
            return dict(status, saved=saved, storage_error=bool(self.child and self.child.storage_error))
        if payload == {'action': 'status'} or (
                payload.get('action') == 'check' and set(payload) == {'action', 'session'}):
            checking = payload['action'] == 'check'
            if checking and (not self.session or payload['session'] != self.session['session']):
                raise VpnError('stale_review')
            if not self.session:
                if self.batch:
                    return dict(self._status(), batch=self.batch.status())
                return self._status()
            child = self.child
            try:
                child.check_owner()
                if time.monotonic() >= child.deadline or time.time() >= self.session['expires']:
                    return self._stop()
                if checking:
                    child.check()
                result = child.https
                child.check_owner()
                if child.failed or child.process.poll() is not None or child.owner.closed:
                    return self._stop()
                return dict(self.session, https=result) if result else self._status()
            except (OSError, VpnError):
                return self._stop()
        review, self.review = self.review, None
        save_review, self.save_review = self.save_review, None
        pending, self.batch_review = self.batch_review, None
        action = payload.get('action')
        if action == 'batch-stop' and set(payload) == {'action', 'session'}:
            if not self.batch or payload['session'] != self.batch.session:
                raise VpnError('stale_review')
            self.batch.cancel.set()
            return {'ok': True, 'batch': self.batch.status()}
        if self.batch and self.batch.is_alive():
            raise VpnError('busy')
        if action == 'stop' and set(payload) == {'action', 'session'}:
            if not self.session or self.session['session'] != payload['session']:
                raise VpnError('stale_review')
            return self._stop()
        if self.child:
            raise VpnError('busy')
        gateway, generation = self._owner(app)
        if action in ('batch-preview', 'batch-retry-preview', 'batch-apply'):
            return self._batch_request(app, payload, pending, gateway, generation)
        if payload == {'action': 'list'}:
            return {'ok': True, 'profiles': _profiles()}
        if action == 'forget' and set(payload) == {'action', 'profile'}:
            self.bookmarks.forget(payload['profile'])
            self.batch = None
            return self.request(app, {'action': 'saved'})
        check_https = payload.get('check_https', False)
        if type(check_https) is not bool:
            raise VpnError('invalid_request')
        fields = set(payload) - {'check_https'}
        from_batch = action == 'batch-connect-preview'
        if from_batch and fields != {'action', 'profile', 'session'}:
            raise VpnError('invalid_request')
        if from_batch or (action in ('preview', 'save-preview') and fields == {'action', 'profile'}):
            name = payload['profile']
            if from_batch:
                if (not self.batch or payload['session'] != self.batch.session or type(name) is not str
                        or name not in self.batch.results):
                    raise VpnError('stale_review')
                self._owner(app, self.batch)
            with _session() as windows:
                args, plan = _read(name, windows=windows)
            selection = (name, [list(stamp) for _, stamp in plan['stamps']], args.seconds)
            changed = False
            receipt = proof = None
            if from_batch or action == 'save-preview':
                current = self.bookmarks.read().get(name)
                pin = ssh_port_saved.binding(args, plan)
                changed = bool(current and current != dict(pin, https=current['https']))
                if from_batch:
                    if not current or changed:
                        raise VpnError('review_changed')
                    receipt, proof = self.batch.receipt(selection, pin, plan)
                self.save_review = pin
            if not from_batch:
                self.batch = None
            pending = _Review(
                selection, plan['review'], secrets.token_urlsafe(32), time.monotonic() + 60,
                gateway, generation, check_https, proof)
            self._owner(app, pending)
            self.review = pending
            return {
                'ok': True, 'state': 'preview', 'profile': name, 'server': args.server, 'ssh_port': args.ssh_port,
                'user': args.user, 'allow': args.allow, 'seconds': args.seconds, 'fingerprint': plan['fingerprint'],
                'confirmation': self.review.handle, 'expires_in': 60,
                'saving': self.save_review is not None, 'changed': changed, 'check_https': check_https,
                **({'receipt': receipt} if receipt else {}),
            }
        if action != 'apply' or fields != {'action', 'confirmation', 'confirm'}:
            raise VpnError('invalid_request')
        handle = payload['confirmation']
        if (not review or check_https != review.check_https or payload['confirm'] is not True
                or type(handle) is not str or not handle.isascii()
                or not secrets.compare_digest(review.handle, handle) or time.monotonic() >= review.expires):
            raise VpnError('stale_review')
        self._owner(app, review)
        name, stamps, seconds = review.selection
        with _session() as windows:
            args, plan = _read(name, review.token, windows=windows)
        if save_review and ssh_port_saved.binding(args, plan) != save_review:
            raise VpnError('review_changed')
        if [list(stamp) for _, stamp in plan['stamps']] != stamps:
            raise VpnError('review_changed')

        def verify_bookmark():
            current = self.bookmarks.read().get(name)
            if not current or current != dict(save_review, https=current['https']):
                raise VpnError('review_changed')

        if review.receipt:
            if not self.batch:
                raise VpnError('stale_review')
            self._owner(app, self.batch)
            _, proof = self.batch.receipt(review.selection, save_review, plan)
            if not secrets.compare_digest(proof, review.receipt):
                raise VpnError('review_changed')
            verify_bookmark()
            self.batch = None

        def check_owner():
            self._owner(app, review)
            # The Windows worker independently pins and rechecks its handles
            # for the whole session. Desktop's preview handles are closed.
            if windows is None and not ssh_port._same(plan):
                raise VpnError('review_changed')

        password = secrets.token_urlsafe(24)
        with app.mutex:
            check_owner()
            if windows is not None:
                from .port_desktop_windows import WindowsChild
                self.child = child = WindowsChild()
            else:
                self.child = child = _Child()
        try:
            port = child.launch(review, password, check_owner)
            if save_review:
                check_owner()
                if review.receipt:
                    verify_bookmark()
                else:
                    self.bookmarks.save(name, save_review)
                bookmarks = self.bookmarks
                child.record = lambda result: bookmarks.save(name, save_review, result)
            with app.mutex:
                check_owner()
                if child.failed or child.process.poll() is not None or child.owner.closed:
                    raise VpnError('ssh_unavailable')
                # Queue the same fixed check as the manual button only after
                # verifying the listener and installing the bookmark recorder.
                if review.check_https:
                    child.check()
                self.session = {
                    'ok': True, 'state': 'listening', 'session': secrets.token_hex(16),
                    'profile': name, 'port': port, 'expires': int(time.time()) + seconds,
                    'bookmarked': save_review is not None,
                }
                reply = dict(self.session, password=password)
                if review.check_https:
                    reply['https'] = child.https
                return reply
        except (BrokenPipeError, EOFError):
            raise VpnError('ssh_unavailable') from None
        finally:
            if not self.session:
                self._stop()


def handler(app, payload):
    panel = app._ssh_port
    if not panel.lock.acquire(blocking=False):
        return {'ok': False, 'code': 'busy'}
    try:
        row = panel.request(app, payload)
        if sys.platform == 'win32':
            return dict(row, windows=True)
        return row
    except VpnError as exc:
        if exc.code.startswith('invalid_quote'):
            return {'ok': False, 'code': 'invalid_quote'}
        if exc.code in ('invalid_request', 'quote_profiles', 'disabled', 'stale_review', 'busy', 'lan_enabled',
                        'review_changed', 'review_expired', 'cleanup_unconfirmed', 'listener_unverified', 'ordinary_user_required',
                        'openssh_required', 'ssh_unavailable', 'ssh_storage', 'checkpoint_busy',
                        'checkpoint_missing', 'checkpoint_exists', 'checkpoint_changed', 'checkpoint_complete'):
            return {'ok': False, 'code': exc.code}
    except Exception:  # noqa: BLE001 - never expose local exceptions in owner HTTP
        return {'ok': False, 'code': 'unavailable'}
    finally:
        panel.lock.release()
    return {'ok': False, 'code': 'unavailable'}
