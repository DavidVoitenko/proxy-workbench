"""Local loopback HTTP endpoint for live anonymized group dashboards, widget JSON and shields.io badges."""
from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import stat
import sys
import threading
import time

from . import db, export_events, exportsvc, group_metrics, group_ports, home_metrics
from .local_network import LocalHTTPServer


HOST = '127.0.0.1'
REQUEST_TIMEOUT = 5.0
CACHE_SECONDS = 1.0
MAX_CACHE_SECONDS = 2.0
DASHBOARD_PATH = '/' + group_metrics.DASHBOARD_FILE
WIDGETS_PATH = '/widgets.json'
WIDGET_SCHEMA = 1
WIDGET_ROW_KEYS = ('state', 'working', 'assigned', 'age_seconds')
_SHIELD_PATH = re.compile(r'/shields/(g[0-9a-f]{16})\.json')
_WIDGET_PATH = re.compile(r'/widgets/(g[0-9a-f]{16})\.json')
_BAD_PATH_PARTS = ('?', '#', '..', '%', '\\', '/./')
_HEADERS = (
    ('Cache-Control', 'no-store, max-age=0'),
    ('Pragma', 'no-cache'),
    ('X-Content-Type-Options', 'nosniff'),
    ('Referrer-Policy', 'no-referrer'),
    ('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'"),
    ('Cross-Origin-Resource-Policy', 'same-origin'),
)


def valid_port(port):
    """Allow only port 0 or unprivileged ports 1024..65535."""
    if type(port) is not int or (port != 0 and not 1024 <= port <= 65535):
        raise ValueError('port must be 0 or 1024..65535')
    return port


def _widget_row(item):
    """Build one compact widget row without budgets, labels, URLs, ports, or errors."""
    working = item['working']
    age_seconds = item['working_age_seconds'] if working is not None else None
    return {
        'state': item['state'],
        'working': working,
        'assigned': item['assigned'],
        'age_seconds': age_seconds,
    }


def _render_widgets(board):
    payload = {
        'schema': WIDGET_SCHEMA,
        'groups': {name: _widget_row(item) for name, item in sorted(board['groups'].items())},
    }
    return json.dumps(payload, sort_keys=True) + '\n'


def _render_widget(item):
    return json.dumps(_widget_row(item), sort_keys=True) + '\n'


@dataclass(frozen=True)
class _CachedBoard:
    board: dict
    signature: tuple
    mono: float
    wall: float
    deadline: float | None
    gen_dir: Path | None


class _BoardCache:
    """Rate-limited, fail-closed reader for group dashboard snapshots."""

    def __init__(self, data_dir, *, key=b'', working_path=None, working_from_publication=False,
                 max_age=group_metrics.WORKING_MAX_AGE, cache_seconds=CACHE_SECONDS,
                 clock=time.time, monotonic=time.monotonic):
        self._data_dir = Path(data_dir)
        self._key = key
        self._working_path = None if working_path is None else Path(working_path)
        self._working_from_publication = bool(working_from_publication)
        self._max_age = max_age
        self._cache_seconds = float(cache_seconds)
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._cached = None

    @staticmethod
    def _stat_token(path):
        try:
            st = os.lstat(path)
        except OSError as error:
            return ('err', error.errno)
        key = (stat.S_IFMT(st.st_mode), st.st_dev, st.st_ino)
        # Directory timestamps can change merely by opening SQLite.
        return key if stat.S_ISDIR(st.st_mode) else (*key, st.st_size, st.st_mtime_ns, st.st_ctime_ns)

    def _signature(self, gen_dir=None):
        tokens = [
            self._stat_token(self._data_dir),
            self._stat_token(self._data_dir / group_ports.CONFIG),
        ]
        if self._working_path is not None:
            tokens.append(self._stat_token(self._working_path))
        if self._working_from_publication:
            exports_dir = self._data_dir / 'exports'
            tokens.extend((
                self._stat_token(exports_dir),
                self._stat_token(exports_dir / 'current.json'),
                self._stat_token(self._data_dir / 'denylist.txt'),
                self._stat_token(self._data_dir / 'gui-annotations.json'),
                self._stat_token(self._data_dir / db.DB_FILENAME),
                self._stat_token(self._data_dir / (db.DB_FILENAME + '-wal')),
                self._stat_token(self._data_dir / (db.DB_FILENAME + '-journal')),
                self._stat_token(exports_dir / 'generations'),
            ))
            if gen_dir is not None:
                tokens.append(self._stat_token(gen_dir))
                files = exportsvc._REPORT_FILES | {'status.json', 'singbox.json'}
                tokens.extend(self._stat_token(gen_dir / name) for name in sorted(files))
        return tuple(tokens)

    def _publication_meta(self):
        try:
            exports_dir = self._data_dir / 'exports'
            pointer = export_events._pointer(exports_dir)
            if pointer is None:
                return None, ()
            gen_dir = exports_dir / 'generations' / pointer['generation']
            if gen_dir.is_symlink():
                return None, ()
            deadlines = []
            expires_at = pointer.get('expires_at')
            if type(expires_at) in (int, float):
                deadlines.append(float(expires_at))
            published_at = pointer.get('published_at')
            if type(published_at) in (int, float):
                deadlines.append(float(published_at) + self._max_age)
            return gen_dir, tuple(deadlines)
        except Exception:
            return None, ()

    def get(self):
        with self._lock:
            mono = self._monotonic()
            now = self._clock()
            cached = self._cached
            if cached is not None and self._cache_seconds > 0:
                sig = self._signature(cached.gen_dir)
                if (sig == cached.signature
                        and 0 <= mono - cached.mono < self._cache_seconds
                        and cached.wall <= now
                        and (cached.deadline is None or now < cached.deadline)):
                    return cached.board

            # Fail closed: never return a previous success on refresh failure.
            self._cached = None
            gen_dir, deadlines = None, []
            if self._working_from_publication:
                gen_dir, pub_deadlines = self._publication_meta()
                deadlines.extend(pub_deadlines)
            before = self._signature(gen_dir)
            snapshot = group_metrics.read_snapshot(self._data_dir)
            data, assigned = group_metrics._collect(self._data_dir, now, self._key, snapshot=snapshot)

            if self._working_from_publication:
                from . import group_working
                groups = ({group_metrics.pseudonym(group['id'], self._key): group for group in snapshot[1]}
                          if data['groups'] else {})
                working, dropped = group_working.read(self._data_dir, groups, now, self._max_age,
                                                       deadlines=deadlines)
                board = group_metrics.dashboard(data, assigned, working, max_age=self._max_age)
                board['working_source'] = 'publication'
                if dropped:
                    board['working_dropped'][dropped] += len(data['groups'])
            elif self._working_path is not None:
                working_failed = False
                try:
                    working = group_metrics.read_working(self._working_path)
                except (OSError, ValueError):
                    working = {}
                    working_failed = True
                board = group_metrics.dashboard(data, assigned, working, max_age=self._max_age)
                if working_failed:
                    board['working_dropped']['rejected'] += len(data['groups'])
            else:
                board = group_metrics.dashboard(data, assigned, None, max_age=self._max_age)

            for item in board['groups'].values():
                if item['reset_at'] is not None:
                    deadlines.append(float(item['reset_at']))
                if item['working_checked_at'] is not None:
                    deadlines.append(float(item['working_checked_at'] + self._max_age))

            if self._signature(gen_dir) != before:
                raise ValueError('snapshot changed during read')
            deadline = min(deadlines) if deadlines else None
            if self._cache_seconds > 0 and board['snapshot'] in (group_metrics.OK, group_metrics.ABSENT):
                self._cached = _CachedBoard(
                    board=board,
                    signature=before,
                    mono=mono,
                    wall=now,
                    deadline=deadline,
                    gen_dir=gen_dir,
                )
            return board


class _Server(LocalHTTPServer):
    address_family = socket.AF_INET
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        self.interrupted = False
        self._capacity = threading.BoundedSemaphore(16)
        super().__init__(*args, **kwargs)

    def service_actions(self):
        # BaseServer calls this after accepting a request or polling an idle
        # listener. Let the interrupt escape here, outside worker startup.
        if self.interrupted:
            raise KeyboardInterrupt

    def process_request(self, request, client_address):
        if not self._capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._capacity.release()

    def handle_error(self, request, client_address):
        # Never print request errors, client addresses, or tracebacks to stderr.
        pass


def _handler(provider, *, label, request_timeout):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        server_version = 'pwb'
        sys_version = ''
        timeout = request_timeout

        def log_message(self, format, *args):
            pass

        def log_error(self, format, *args):
            pass

        def handle_expect_100(self):
            self._reply(417)
            return False

        def send_error(self, code, message=None, explain=None):
            # Never echo request lines, paths, messages, or Python version.
            if code == 501:
                self._reply(405)
                return
            self._reply(code if code in (400, 408, 414, 431, 505) else 400)

        def parse_request(self):
            raw_line = str(self.raw_requestline, 'iso-8859-1').rstrip('\r\n')
            words = raw_line.split()
            if len(words) == 2:
                # Reject HTTP/0.9 outright.
                self.request_version = 'HTTP/1.1'
                self._reply(400)
                return False
            raw_path = words[1] if len(words) == 3 else ''
            if not super().parse_request():
                return False
            if self.request_version not in ('HTTP/1.0', 'HTTP/1.1'):
                self.request_version = 'HTTP/1.1'
                self._reply(400)
                return False
            self._raw_path = raw_path
            return True

        def _reply(self, status, body=b'', content_type=None):
            if not getattr(self, 'request_version', '') or self.request_version == 'HTTP/0.9':
                self.request_version = 'HTTP/1.1'
            try:
                self.send_response_only(status)
                self.send_header('Server', 'pwb')
                self.send_header('Date', self.date_time_string())
                for name, value in _HEADERS:
                    self.send_header(name, value)
                if status == 405:
                    self.send_header('Allow', 'GET, HEAD')
                if content_type is not None:
                    self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if body and self.command != 'HEAD':
                    self.wfile.write(body)
            except OSError:
                pass
            finally:
                self.close_connection = True

        def _serve(self):
            if self.client_address[0] != HOST:
                return self._reply(403)
            hosts = self.headers.get_all('Host') or []
            if hosts != [f'{HOST}:{self.server.server_port}']:
                return self._reply(403)
            if self.headers.get_all('Origin'):
                return self._reply(403)
            fetch_site = self.headers.get('Sec-Fetch-Site')
            if fetch_site is not None and fetch_site not in ('none', 'same-origin'):
                return self._reply(403)

            raw_path = getattr(self, '_raw_path', '')
            if (not raw_path.startswith('/') or raw_path.startswith('//')
                    or any(token in raw_path for token in _BAD_PATH_PARTS)):
                return self._reply(400)

            route = None
            name = None
            if raw_path == DASHBOARD_PATH:
                route = 'dashboard'
            elif raw_path == WIDGETS_PATH:
                route = 'widgets'
            else:
                match = _SHIELD_PATH.fullmatch(raw_path)
                if match is not None:
                    route = 'shield'
                    name = match.group(1)
                else:
                    match = _WIDGET_PATH.fullmatch(raw_path)
                    if match is not None:
                        route = 'widget'
                        name = match.group(1)
                    else:
                        return self._reply(404)

            try:
                board = provider.get()
            except Exception:
                return self._reply(503)

            healthy = board['snapshot'] in (group_metrics.OK, group_metrics.ABSENT)
            if route == 'dashboard':
                body = group_metrics.render_dashboard(board).encode('utf-8')
                return self._reply(200 if healthy else 503, body, 'application/json; charset=utf-8')

            if not healthy:
                if route == 'shield':
                    body = group_metrics.render_failed_badge(label=label).encode('utf-8')
                    return self._reply(503, body, 'application/json; charset=utf-8')
                return self._reply(503)

            if route == 'widgets':
                body = _render_widgets(board).encode('utf-8')
                return self._reply(200, body, 'application/json; charset=utf-8')

            if name not in board['groups']:
                return self._reply(404)
            if route == 'shield':
                body = group_metrics.render_badge(board['groups'][name], label=label).encode('utf-8')
            else:
                body = _render_widget(board['groups'][name]).encode('utf-8')
            return self._reply(200, body, 'application/json; charset=utf-8')

        do_GET = do_HEAD = _serve

        def _refuse(self):
            self._reply(405)

        do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _refuse

    return Handler


class GroupMetricsServer:
    """Loopback-only HTTP server for anonymized group dashboard, widget JSON and shields endpoints."""

    def __init__(self, data_dir, *, port=0, key=b'', working_path=None,
                 working_from_publication=False, max_age=group_metrics.WORKING_MAX_AGE,
                 label='proxies', cache_seconds=CACHE_SECONDS, request_timeout=REQUEST_TIMEOUT,
                 clock=time.time, monotonic=time.monotonic):
        valid_port(port)
        if not 0.0 <= float(cache_seconds) <= MAX_CACHE_SECONDS:
            raise ValueError('cache_seconds must be within 0..2 seconds')
        if not math.isfinite(float(request_timeout)) or float(request_timeout) <= 0:
            raise ValueError('request_timeout must be positive')
        home_metrics._label(label)

        self._provider = _BoardCache(
            data_dir,
            key=key,
            working_path=working_path,
            working_from_publication=working_from_publication,
            max_age=max_age,
            cache_seconds=cache_seconds,
            clock=clock,
            monotonic=monotonic,
        )
        handler = _handler(self._provider, label=label, request_timeout=float(request_timeout))
        server = _Server((HOST, port), handler, bind_and_activate=False)
        try:
            if port and sys.platform == 'win32':
                server.allow_reuse_address = False
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            server.server_bind()
            server.server_activate()
        except BaseException:
            server.server_close()
            raise
        self._server = server
        self.port = server.server_port
        self.base_url = f'http://{HOST}:{self.port}'
        self.dashboard_url = f'{self.base_url}{DASHBOARD_PATH}'
        self.widgets_url = f'{self.base_url}{WIDGETS_PATH}'
        self._thread = None
        self._lifecycle = threading.Lock()
        self._closed = False

    def info(self):
        return dict(result='serving', base_url=self.base_url, dashboard=self.dashboard_url, port=self.port)

    def _run(self, interval):
        try:
            self._server.serve_forever(poll_interval=interval)
        finally:
            self._server.server_close()
            with self._lifecycle:
                self._closed = True
                self._thread = None

    def serve_forever(self, poll_interval=0.1):
        with self._lifecycle:
            if self._closed or self._thread is not None:
                return
            self._thread = threading.current_thread()
        if (threading.current_thread() is not threading.main_thread()
                or signal.getsignal(signal.SIGINT) is not signal.default_int_handler):
            return self._run(poll_interval)

        def request_stop(signum, frame):
            # A request thread may still be starting. Do not interrupt its
            # cleanup or call blocking shutdown() from the serving thread.
            self._server.interrupted = True

        previous = signal.signal(signal.SIGINT, request_stop)
        try:
            self._run(poll_interval)
        finally:
            signal.signal(signal.SIGINT, previous)

    def start(self, poll_interval=0.05):
        with self._lifecycle:
            if not self._closed and self._thread is None:
                thread = threading.Thread(target=self._run, args=(poll_interval,),
                                          name='group-metrics-http', daemon=True)
                thread.start()
                self._thread = thread
        return self

    def close(self):
        with self._lifecycle:
            if self._closed:
                return
            self._closed = True
            thread = self._thread
        # BaseServer.shutdown waits forever when serve_forever never ran.
        if thread is None:
            self._server.server_close()
        elif thread is not threading.current_thread():
            self._server.shutdown()
            thread.join(5.0)

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        self.close()
