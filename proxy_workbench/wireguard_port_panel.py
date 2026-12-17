"""One private, time-limited wireguard-port child owned by the local Desktop."""
from __future__ import annotations

from contextlib import suppress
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

from . import paths
from .vpn_exits import VpnError


def worker(argv):
    """Internal re-exec. Receive the launch and password through stdin only."""
    if sys.platform not in ('darwin', 'linux') or len(argv) != 1:
        return 2
    from . import wireguard_port, wireguard_port_guard
    try:
        owner = int(argv[0])
        if owner <= 2:
            return 2
        for fd in (0, 1, owner):
            wireguard_port_guard._check_pipe(fd)
        data, path, target, seconds, review = json.loads(sys.stdin.readline(65536))
        if select.select([owner], [], [], 0)[0]:
            return 2
        args = ['--data', data, '--conf', path, '--allow', target, '--seconds', str(seconds)]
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
    def __init__(self):
        reader, writer = os.pipe()
        self.owner = os.fdopen(writer, 'wb')
        env = {k: os.environ[k] for k in ('TMPDIR', 'HOME') if k in os.environ}
        if paths.FROZEN:
            env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
            if sys.platform == 'linux' and os.environ.get('APPDIR'):
                env['APPDIR'] = os.environ['APPDIR']
        try:
            self.process = subprocess.Popen(
                paths.worker_command('--wireguard-desktop', str(reader)),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                pass_fds=(reader,), cwd=paths.PACKAGE.parent, env=env, umask=0o077,
                start_new_session=True)
        except Exception:
            self.owner.close()
            raise
        finally:
            os.close(reader)

    def launch(self, selection, review, password):
        proc = self.process
        with proc.stdin:
            proc.stdin.write(json.dumps([*selection, review]).encode('ascii') + b'\n')
            if password:
                proc.stdin.write(password.encode('ascii') + b'\n')
        if not select.select([proc.stdout], [], [], 45)[0]:
            raise VpnError('core_timeout')
        row = json.loads(proc.stdout.readline(2048))
        if row.get('ok') is not True:
            raise VpnError(row.get('code'))
        if review is None:
            if row['state'] != 'preview' or proc.wait(5) != 0:
                raise VpnError('preview_failed')
        elif (row['state'] != 'listening' or row['host'] != '127.0.0.1' or row['username'] != 'workbench'
              or len(row['ports']) != 1 or not 1024 <= row['ports'][0] <= 65535
              or proc.poll() is not None):
            raise VpnError('listener_unverified')
        return row

    def close(self):
        self.owner.close()
        proc = self.process
        try:
            return proc.wait(14) == 0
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


class Panel:
    def __init__(self, host):
        self.host = host
        self.closed = False
        self.lock = threading.Lock()
        self.child = self.review = self.session = None

    def close(self):
        with self.host.app.mutex:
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

    def request(self, app, payload):
        action = payload.get('action')
        if self.closed or self.host.app is not app or self.host._quitting:
            raise VpnError('disabled')
        if self.child and self.child.process.poll() is not None:
            ended = self._stop()
            if not ended['ok']:
                return ended
        if action == 'status' and set(payload) == {'action'}:
            return self.session or dict(ok=True, state='closed')
        review, self.review = self.review, None
        if action == 'stop' and set(payload) == {'action', 'session'}:
            if not self.session or self.session['session'] != payload['session']:
                raise VpnError('stale_review')
            return self._stop()
        if action == 'preview' and set(payload) == {'action', 'path', 'target', 'seconds'}:
            path, target, seconds = payload['path'], payload['target'], payload['seconds']
            if (type(path) is not str or not path.startswith('/') or not path.endswith('.conf')
                    or not path.isprintable() or len(path.encode()) > 4096
                    or type(target) is not str or not target.isascii() or not target.isprintable()
                    or not 1 <= len(target) <= 280 or type(seconds) is not int or not 1 <= seconds <= 86400):
                raise VpnError('invalid_request')
            selection = (str(app.data), path, target, seconds)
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
                                core=row['core'], ignores_profile_dns=row['ignores_profile_dns'])
                self.session = dict(ok=True, state='listening', session=secrets.token_hex(16),
                                    port=row['ports'][0], expires=int(time.time()) + selection[-1])
                # Reap a timed-out child even if the user closed the tab.
                threading.Thread(target=child.process.wait, daemon=True).start()
                return dict(self.session, password=password)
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
                        'listener_unverified', 'ordinary_user_required'):
            return dict(ok=False, code=exc.code)
    except Exception:
        pass
    finally:
        panel.lock.release()
    return dict(ok=False, code='unavailable')
