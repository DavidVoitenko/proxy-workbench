"""One private, time-limited wireguard-port child owned by the local Desktop."""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import json
import os
import secrets
import select
import signal
import subprocess
import sys
import threading
import time

from proxy_workbench.base import paths
from . import schedule as wireguard_schedule
from ..exits import VpnError


def worker(argv):
    """Internal re-exec. Receive the launch and password through stdin only."""
    if sys.platform not in ('darwin', 'linux') or len(argv) != 1:
        return 2
    from . import port as wireguard_port, port_guard as wireguard_port_guard
    try:
        owner = int(argv[0])
        if owner <= 2:
            return 2
        for fd in (0, 1, owner):
            wireguard_port_guard._check_pipe(fd)
        data, profiles, target, seconds, review = json.loads(sys.stdin.readline(262144))
        if (not isinstance(profiles, list) or not 1 <= len(profiles) <= 8
                or any((at is None) != (len(profiles) == 1) for _, at in profiles)
                or select.select([owner], [], [], 0)[0]):
            return 2
        args = ['--data', data, '--allow', target, '--seconds', str(seconds)]
        for path, at in profiles:
            args.extend(['--conf', path])
            if at is not None:
                args.extend(['--at', at])
        if review is not None:
            args.extend(['--confirm', review, '--password-stdin'])

            def watch():
                # Even if Desktop is killed, stop the CLI. Its existing supervisor
                # also observes EOF if the CLI itself cannot unwind normally.
                select.select([owner], [], [])
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(12)
                os._exit(2)

            threading.Thread(target=watch, daemon=True).start()
        return wireguard_port.main(args)
    except (ValueError, OSError, TypeError):
        return 2


class _Child:
    worker_flag = '--wireguard-desktop'
    closed_event = {'ok': True, 'state': 'closed'}

    def __init__(self):
        self.current = self.monitor = None
        self.failed = False
        reader, writer = os.pipe()
        self.owner = os.fdopen(writer, 'wb')
        env = {k: os.environ[k] for k in ('TMPDIR', 'HOME') if k in os.environ}
        if paths.FROZEN:
            env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
            if sys.platform == 'linux' and os.environ.get('APPDIR'):
                env['APPDIR'] = os.environ['APPDIR']
        try:
            self.process = subprocess.Popen(
                paths.worker_command(self.worker_flag, str(reader)),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                pass_fds=(reader,), cwd=paths.PACKAGE.parent, env=env, umask=0o077,
                start_new_session=True)
        except Exception:
            self.owner.close()
            raise
        finally:
            os.close(reader)

    def _events(self):
        # Keep a partial line across reads. The worker can emit a switch in the
        # same write window as listening, before the first status request.
        pending = b''
        while True:
            if not select.select([self.process.stdout], [], [], .5)[0]:
                yield None
                continue
            block = os.read(self.process.stdout.fileno(), 2048)
            if not block:
                raise EOFError
            *lines, pending = (pending + block).split(b'\n')
            if len(pending) > 2048:
                raise ValueError
            for line in lines:
                if len(line) > 2048:
                    raise ValueError
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError
                yield row

    def _number(self, row):
        value = row.get('current')
        if type(value) is not int or not 1 <= value <= self.count:
            raise VpnError('selector_unverified')
        return value

    def launch(self, selection, review, password):
        proc = self.process
        with proc.stdin:
            proc.stdin.write(json.dumps([*selection, review]).encode('ascii') + b'\n')
            if password:
                proc.stdin.write(password.encode('ascii') + b'\n')
        self.events = self._events()
        deadline = time.monotonic() + 45
        for row in self.events:
            if row is not None:
                break
            if time.monotonic() >= deadline:
                raise VpnError('core_timeout')
        if row.get('ok') is not True:
            raise VpnError(row.get('code'))
        profiles = selection[1]
        self.count = len(profiles)
        if self.count > 1:
            self.current = self._number(row)
            if review is None and row.get('starts_utc') != [at for _, at in profiles]:
                raise VpnError('review_changed')
        if review is None:
            if row['state'] != 'preview' or proc.wait(5) != 0:
                raise VpnError('preview_failed')
        elif (row['state'] != 'listening' or row['host'] != '127.0.0.1' or row['username'] != 'workbench'
              or len(row['ports']) != 1 or not 1024 <= row['ports'][0] <= 65535
              or proc.poll() is not None):
            raise VpnError('listener_unverified')
        return row

    def watch(self, check_owner):
        def read():
            try:
                for row in self.events:
                    if row == self.closed_event:
                        break
                    check_owner()
                    if row is None:
                        continue
                    if (self.count < 2 or set(row) != {'ok', 'state', 'current', 'delivery'}
                            or row['ok'] is not True or row['state'] != 'switched'
                            or row['delivery'] != 'unverified' or row['current'] == self.current):
                        raise VpnError('selector_unverified')
                    self.current = self._number(row)
            except Exception:
                self.failed = True
                self.owner.close()
            finally:
                self.process.wait()
                self.owner.close()

        self.monitor = threading.Thread(target=read, daemon=True)
        self.monitor.start()

    def close(self):
        self.owner.close()
        proc = self.process
        try:
            clean = proc.wait(14) == 0
            if self.monitor:
                self.monitor.join(2)
                clean = clean and not self.monitor.is_alive() and not self.failed
            return clean
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(3)
            return False
        finally:
            proc.stdout.close()


@dataclass(frozen=True, repr=False)
class _Review:
    selection: tuple
    token: str
    handle: str
    expires: float
    gateway: object
    generation: int


def _local(app):
    gateway = getattr(app, 'gateway', None)
    if gateway is not None and (getattr(gateway, 'lan', None) is not False
                                or not ipaddress.ip_address(gateway.listen_host).is_loopback):
        raise VpnError('lan_enabled')
    if getattr(app, '_host_vpn_sleeping', False) or getattr(app, '_host_vpn_closed', False):
        raise VpnError('stale_review')
    return gateway, getattr(app, '_host_vpn_generation', 0)


def _profiles(payload):
    if set(payload) == {'action', 'path', 'target', 'seconds'}:
        profiles = ((payload['path'], None),)
    elif set(payload) == {'action', 'schedule', 'target', 'seconds'}:
        rows = payload['schedule']
        if (type(rows) is not list or not 2 <= len(rows) <= 8
                or any(type(row) is not dict or set(row) != {'path', 'at'} or type(row['at']) is not str
                       for row in rows)):
            raise VpnError('invalid_schedule')
        profiles = tuple((row['path'], row['at']) for row in rows)
        wireguard_schedule.slots([at for _, at in profiles], len(profiles))
    else:
        raise VpnError('invalid_request')
    for path, _ in profiles:
        if (type(path) is not str or not path.startswith('/') or not path.endswith('.conf')
                or not path.isprintable() or len(path.encode()) > 4096):
            raise VpnError('invalid_request')
    return profiles


class Panel:
    def __init__(self, host):
        self.host = host
        # Shutdown belongs to the original app even if Desktop has detached it.
        self._app_mutex = host.app.mutex
        self.closed = False
        self.lock = threading.Lock()
        self.child = self.review = self.session = None

    def close(self):
        with self._app_mutex:
            self.closed = True
            if self.child:
                self.child.owner.close()
        with self.lock:
            self.review = None
            self._stop()

    def _stop(self):
        child = self.child
        self.session = None
        if child:
            clean = child.close()
            self.child = None
            if not clean:
                return dict(ok=False, code='cleanup_unconfirmed')
        return dict(ok=True, state='closed')

    def _status(self):
        if not self.session:
            return dict(ok=True, state='closed')
        if self.child.count > 1:
            return dict(self.session, current=self.child.current, profiles=self.child.count)
        return self.session

    def request(self, app, payload):
        action = payload.get('action')
        if self.closed or self.host.app is not app or self.host._quitting:
            raise VpnError('disabled')
        if self.child and (self.child.failed or self.child.process.poll() is not None):
            ended = self._stop()
            if not ended['ok']:
                return ended
        if action == 'status' and set(payload) == {'action'}:
            return self._status()
        review, self.review = self.review, None
        if action == 'stop' and set(payload) == {'action', 'session'}:
            if not self.session or self.session['session'] != payload['session']:
                raise VpnError('stale_review')
            return self._stop()
        if action == 'preview':
            profiles = _profiles(payload)
            target, seconds = payload['target'], payload['seconds']
            if (type(target) is not str or not target.isascii() or not target.isprintable()
                    or not 1 <= len(target) <= 280 or type(seconds) is not int or not 1 <= seconds <= 86400):
                raise VpnError('invalid_request')
            selection = (str(app.data), profiles, target, seconds)
            token = password = None
        elif action == 'apply' and set(payload) == {'action', 'confirmation', 'confirm'}:
            value = payload['confirmation']
            if (not review or payload['confirm'] is not True or type(value) is not str or not value.isascii()
                    or not secrets.compare_digest(review.handle, value) or time.monotonic() >= review.expires):
                raise VpnError('stale_review')
            selection, token, password = review.selection, review.token, secrets.token_urlsafe(24)
        else:
            raise VpnError('invalid_request')

        with app.mutex:
            gateway, generation = _local(app)
            if self.closed or self.host._quitting or self.child:
                raise VpnError('busy')
            if token and (gateway is not review.gateway or generation != review.generation):
                raise VpnError('stale_review')
            self.child = child = _Child()
        try:
            row = child.launch(selection, token, password)
            with app.mutex:
                current, revision = _local(app)
                if self.closed or self.host._quitting or gateway is not current or revision != generation:
                    raise VpnError('stale_review')
                if token is None:
                    self.review = _Review(selection, row['confirm'], secrets.token_urlsafe(32),
                                          time.monotonic() + 60, gateway, generation)
                    return dict(ok=True, state='preview', confirmation=self.review.handle, expires_in=60,
                                core=row['core'], ignores_profile_dns=row['ignores_profile_dns'],
                                **({'current': child.current} if child.count > 1 else {}))

                def check_owner():
                    with app.mutex:
                        owner, epoch = _local(app)
                        if (self.host.app is not app or self.host._quitting or self.closed
                                or getattr(app, '_wireguard_port', None) is not self
                                or owner is not gateway or epoch != generation):
                            raise VpnError('stale_review')

                child.watch(check_owner)
                self.session = dict(ok=True, state='listening', session=secrets.token_hex(16),
                                    port=row['ports'][0], expires=int(time.time()) + selection[-1])
                return dict(self._status(), password=password)
        finally:
            if not self.session:
                self._stop()


def handler(app, payload):
    panel = app._wireguard_port
    if not panel.lock.acquire(blocking=False):
        return dict(ok=False, code='busy')
    try:
        return panel.request(app, payload)
    except VpnError as exc:
        # Private paths, command output and arbitrary details never enter a response.
        if exc.code in ('invalid_request', 'disabled', 'stale_review', 'busy', 'lan_enabled',
                        'invalid_destination', 'not_installed', 'binary_mismatch', 'review_changed',
                        'review_expired', 'destination_outside_profile', 'numeric_peer_required',
                        'unsupported_interface', 'private_conf_required', 'cleanup_unconfirmed',
                        'listener_unverified', 'ordinary_user_required', 'invalid_schedule',
                        'duplicate_profile', 'selector_unverified', 'switch_unconfirmed'):
            return dict(ok=False, code=exc.code)
    except Exception:
        pass
    finally:
        panel.lock.release()
    return dict(ok=False, code='unavailable')
