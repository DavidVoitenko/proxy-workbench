"""Home Assistant Ingress panel. No browser-controlled upstream requests."""
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass, field
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
from socketserver import TCPServer
import ssl
import stat
import sys
import tempfile
import threading
import time


SUPERVISOR = '172.30.32.2'
SUPERVISOR_PORT = 80
INGRESS_PORT = 8099
INGRESS_PATH = re.compile(r'/api/hassio_ingress/[A-Za-z0-9_-]{1,512}={0,2}/?')
POLL_SECONDS = 60
CACHE_SECONDS = 10
PRIVATE = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
TIMEOUT = 3
MAX_BYTES = 64 * 1024
JOB = re.compile(r'job-[0-9a-f]{16}')
POOL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
STATES = ('created', 'queued', 'running', 'paused', 'succeeded', 'partial', 'failed', 'cancelled', 'timed_out')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _read(path, limit):
    before = os.lstat(path)
    if (not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit
            or getattr(before, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError
    flags = (os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0)
             | getattr(os, 'O_BINARY', 0))
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if (not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened)
                or getattr(opened, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError
        data = stream.read(limit + 1)
        final, after = os.fstat(stream.fileno()), os.lstat(path)
        if (len(data) != before.st_size or not os.path.samestat(before, after)
                or getattr(after, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or before.st_ctime_ns != after.st_ctime_ns or opened.st_ctime_ns != final.st_ctime_ns
                or any(info.st_mtime_ns != before.st_mtime_ns or info.st_size != before.st_size
                       for info in (opened, final, after))):
            raise ValueError
        return data


@dataclass(frozen=True)
class Workbench:
    host: str = field(repr=False)
    port: int
    minimum: int
    key: str = field(repr=False)
    tls: ssl.SSLContext = field(repr=False)


def configure(options=Path('/data/options.json'), config=Path('/config')):
    return _target(json.loads(_read(options, 4096), object_pairs_hook=_unique), config)


class SetupError(ValueError):
    """Only fixed local hints may be shown in Ingress."""


def _target(settings, config):
    if type(settings) is not dict or set(settings) != {'workbench_ipv4', 'port', 'minimum'}:
        raise ValueError
    host, port, minimum = (settings[k] for k in ('workbench_ipv4', 'port', 'minimum'))
    if (type(host) is not str or host == SUPERVISOR or not any(ipaddress.IPv4Address(host) in n for n in PRIVATE)
            or type(port) is not int or not 1 <= port <= 65535
            or type(minimum) is not int or not 1 <= minimum <= 1_000_000):
        raise ValueError
    try:
        key = _read(config / 'workbench.key', 4098).decode('ascii').removesuffix('\n').removesuffix('\r')
        if not re.fullmatch(r'[!-~]{1,4096}', key):
            raise ValueError
    except (OSError, ValueError):
        raise SetupError('Проверьте workbench.key') from None
    try:
        try:
            ca = _read(config / 'workbench-ca.pem', MAX_BYTES).decode('ascii')
        except FileNotFoundError:
            ca = None
        tls = ssl.create_default_context(cadata=ca)
    except (OSError, ValueError):
        raise SetupError('Проверьте workbench-ca.pem') from None
    return Workbench(host, port, minimum, key, tls)


def _abort(sock):
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def _get(target, path):
    if (path not in ('/v1/health', '/v1/queue')
            and not re.fullmatch(r'/v1/jobs/progress\?ids=job-[0-9a-f]{16}(?:,job-[0-9a-f]{16}){0,49}', path)
            and not re.fullmatch(r'/v1/pools/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/status', path)):
        raise ValueError
    with closing(http.client.HTTPSConnection(target.host, target.port, context=target.tls, timeout=TIMEOUT)) as conn:
        conn.connect()
        deadline = threading.Timer(TIMEOUT, _abort, args=(conn.sock,))
        deadline.start()
        try:
            conn.request('GET', path, headers={'Authorization': 'Bearer ' + target.key,
                                               'Accept': 'application/json', 'Connection': 'close'})
            with conn.getresponse() as response:
                if response.status in (401, 403):
                    raise PermissionError
                if response.status != 200:
                    raise OSError
                lengths = response.headers.get_all('Content-Length', [])
                if (len(lengths) != 1 or not re.fullmatch('[0-9]{1,5}', lengths[0])
                        or not 0 < int(lengths[0]) <= MAX_BYTES or 'Transfer-Encoding' in response.headers
                        or response.headers.get_content_type() != 'application/json'):
                    raise ValueError
                raw = response.read(int(lengths[0]))
                if len(raw) != int(lengths[0]):
                    raise ValueError
                data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
                if type(data) is not dict or 'error' in data:
                    raise ValueError
                return data
        finally:
            deadline.cancel()


def _count(value):
    if type(value) is not int or not 0 <= value < 2**53:
        raise ValueError
    return value


def overview(target, problem=None):
    """None for metrics marks a failed API request. Empty means a valid response without numbers."""
    if target is None:
        return 'Проверьте настройки и файл ключа', [], [
            ('Настройки', problem or 'Проверьте адрес, порт и минимум'), ('API', 'Не проверен')]
    checks = [('Настройки HTTPS', 'Приняты')]
    try:
        health = _get(target, '/v1/health')
        state, reader = health.get('state'), health.get('reader_state')
        available = _count(health.get('available'))
        if state == 'error' and reader == 'broken':
            return 'Ошибка чтения публикации', [], checks + [('API', 'Доступен')]
        if state != 'ok' or reader not in ('ok', 'missing', 'legacy'):
            raise ValueError
        if reader == 'missing':
            return 'Публикации пока нет', [], checks + [('API', 'Доступен')]
    except PermissionError:
        return 'Доступ к API отклонён', None, checks + [('API', 'Проверьте ключ и read.status')]
    except ssl.SSLError:
        return 'Проверьте HTTPS и сертификат', None, checks + [('API', 'Ошибка TLS')]
    except (OSError, http.client.HTTPException):
        return 'Сервис недоступен', None, checks + [('API', 'Не удалось подключиться')]
    except (ValueError, RecursionError):
        return 'Некорректный ответ API', None, checks + [('API', 'Проверьте версию и порт')]

    deficit = max(0, target.minimum - available)
    message = 'Ниже минимума' if deficit else 'Минимум достигнут'
    if reader == 'legacy':
        message += ' · Прежний формат публикации'
    metrics = [('Доступно сейчас', available), ('Минимум', target.minimum), ('Не хватает', deficit)]
    try:
        queue = _get(target, '/v1/queue')
        depth, capacity = _count(queue.get('depth')), _count(queue.get('capacity'))
        if not capacity:
            raise ValueError
        parts = []
        if 'paused' in queue or 'queued' in queue:
            parts = [(label, _count(queue.get(key))) for key, label in (
                ('queued', 'Ожидают'), ('running', 'Выполняются'), ('paused', 'На паузе'))]
            if sum(count for _, count in parts) != depth:
                raise ValueError
        metrics.extend([('Занято мест в очереди', depth), ('Вместимость', capacity), *parts])
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        metrics.append(('Очередь', 'Нет данных'))
    return message, metrics, checks + [('API', 'Доступен')]


def _selection(data, ids):
    """Reconcile the selected queues. Finished items include failures and blocked work."""
    rows = data.get('items')
    if (not isinstance(rows, list) or len(rows) != len(ids)
            or _count(data.get('requested')) != len(ids)):
        raise ValueError
    states = dict.fromkeys(STATES, 0)
    totals = dict(total=0, finished=0, unfinished=0)
    hidden = 0
    for wanted, row in zip(ids, rows):
        if type(row) is not dict or row.get('id') != wanted or type(row.get('status')) is not int:
            raise ValueError
        if row['status'] == 404 and row.get('code') == 'E_STATE_NOT_FOUND':
            hidden += 1
            continue
        progress = row.get('progress')
        if row['status'] != 200 or row.get('state') not in STATES or type(progress) is not dict:
            raise ValueError
        states[row['state']] += 1
        for name in totals:
            totals[name] += _count(progress.get(name))
        if progress['finished'] + progress['unfinished'] != progress['total']:
            raise ValueError
    if (_count(data.get('visible')) != len(ids) - hidden or type(data.get('totals')) is not dict
            or any(_count(data['totals'].get(k)) != v for k, v in totals.items())):
        raise ValueError
    return dict(**totals, hidden=hidden, queued=states['queued'] + states['created'],
                running=states['running'], paused=states['paused'], succeeded=states['succeeded'],
                stopped=sum(states[s] for s in ('failed', 'timed_out', 'partial', 'cancelled')))


def _personal_pool(data, expected):
    if data.get('pool_id') != expected or data.get('collection_kind') != 'private':
        raise ValueError
    values = {k: _count(data.get(k)) for k in ('desired', 'served', 'shortfall', 'minimum')}
    if (values['minimum'] > values['desired']
            or values['shortfall'] != max(0, values['desired'] - values['served'])):
        raise ValueError
    return values


def _event_token():
    token = os.environ.get('SUPERVISOR_TOKEN', '')
    if os.environ.get('WORKBENCH_CORE_EVENTS') == '1' and re.fullmatch(r'[!-~]{1,8192}', token):
        return token
    return None


def _event(state, at, metrics):
    """Optional internal Core event. Workbench credentials never go to Supervisor."""
    token = _event_token()
    if not token:
        raise PermissionError
    body = json.dumps(dict(state=state, sampled_at=at, **metrics)).encode('ascii')
    with closing(http.client.HTTPConnection(SUPERVISOR, SUPERVISOR_PORT, timeout=TIMEOUT)) as conn:
        conn.request('POST', '/core/api/events/proxy_workbench_attention', body=body, headers={
            'Host': 'supervisor', 'Authorization': 'Bearer ' + token,
            'Content-Type': 'application/json', 'Connection': 'close'})
        with conn.getresponse() as response:
            if not 200 <= response.status < 300:
                raise OSError


_METRICS = (
    ('queued', 'Ожидают запуска'), ('running', 'Выполняются'), ('paused', 'На паузе'),
    ('succeeded', 'Завершились успешно'), ('stopped', 'Остановлены или завершены с проблемой'),
    ('hidden', 'Недоступны'), ('total', 'Элементов в очередях'), ('finished', 'Обработано элементов'),
    ('unfinished', 'Осталось элементов'), ('served', 'В работе в личном пуле'),
    ('minimum', 'Минимум пула'), ('desired', 'Цель пула'), ('shortfall', 'Нужно пополнить'),
)
_EVENT_STATES = ('ok', 'attention', 'unavailable', 'stale')
_ERRORS = (OSError, http.client.HTTPException, ValueError, RecursionError, TypeError)


class Watch:
    """One bounded reader per app, independent of whether the Ingress tab is open."""

    def __init__(self, target, settings, path=Path('/data/workbench-watch.json')):
        if type(settings) is not dict or set(settings) - {'jobs', 'pool', 'stale_seconds', 'events'}:
            raise ValueError
        ids, pool = settings.get('jobs'), settings.get('pool')
        stale, events = settings.get('stale_seconds', 180), settings.get('events', False)
        if (type(ids) is not list or not 1 <= len(ids) <= 50
                or not all(type(name) is str and JOB.fullmatch(name) for name in ids)
                or len(set(ids)) != len(ids) or type(pool) is not str or not POOL.fullmatch(pool)
                or type(stale) is not int or not 90 <= stale <= 3600 or type(events) is not bool):
            raise ValueError
        self.target, self.path, self.ids, self.pool = target, path, ids, pool
        self.stale, self.events = stale, events
        self.lock = threading.Lock()
        binding = json.dumps([target.host, target.port, ids, pool, stale, events]).encode('ascii')
        self.signing = hmac.digest(target.key.encode('ascii'), b'pwb-ha-v1\0' + binding, 'sha256')
        self.at, self.metrics, self.sent = 0, {}, None
        self.available = self.storage_error = False
        self.event_error = False
        self.checked = 0
        self.jobs_status = self.pool_status = None
        self._restore()

    def _proof(self, data):
        return hmac.new(self.signing, json.dumps(data, sort_keys=True).encode('ascii'), hashlib.sha256).hexdigest()

    def _restore(self):
        try:
            record = json.loads(_read(self.path, 4096), object_pairs_hook=_unique)
            if type(record) is not dict:
                return
            proof = record.pop('proof', None)
            if type(proof) is not str or not hmac.compare_digest(self._proof(record), proof):
                return
            at = _count(record.get('at'))
            metrics, sent = record.get('metrics'), record.get('sent')
            if (at > time.time() or not isinstance(metrics, dict) or sent not in (*_EVENT_STATES, None)
                    or (metrics and set(metrics) != {k for k, _ in _METRICS})):
                return
            self.at, self.metrics, self.sent = at, {k: _count(n) for k, n in metrics.items()}, sent
        except _ERRORS:
            return

    def _save(self):
        record = dict(at=self.at, metrics=self.metrics, sent=self.sent)
        record['proof'] = self._proof(record)
        with tempfile.NamedTemporaryFile('w', encoding='ascii', dir=self.path.parent, delete=False) as handle:
            temp = Path(handle.name)
            try:
                json.dump(record, handle)
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                os.replace(temp, self.path)
            finally:
                temp.unlink(missing_ok=True)

    def _state(self, now):
        if self.at and not 0 <= now - self.at < self.stale:
            return 'stale'
        if not self.available or not self.metrics:
            return 'unavailable'
        if any(self.metrics[k] for k in ('hidden', 'paused', 'stopped', 'shortfall')):
            return 'attention'
        return 'ok'

    def poll(self):
        try:
            batch = _get(self.target, '/v1/jobs/progress?ids=' + ','.join(self.ids))
            jobs = _selection(batch, self.ids)
        except _ERRORS:
            jobs = None
        try:
            pool = _personal_pool(_get(self.target, '/v1/pools/' + self.pool + '/status'), self.pool)
        except _ERRORS:
            pool = None
        metrics = {**jobs, **pool} if jobs is not None and pool is not None else None
        now = int(time.time())
        with self.lock:
            self.checked = now
            self.jobs_status = 'Проверьте задания и jobs.read'
            if jobs is not None:
                self.jobs_status = 'Не все задания видны' if jobs['hidden'] else 'Доступны'
            self.pool_status = 'Доступен' if pool is not None else 'Проверьте пул и pools.read'
            self.available = metrics is not None
            if self.available:
                self.metrics, self.at = metrics, now
            state = self._state(now)
        # A healthy initial sample is a baseline. Repeat a failed notification
        # on the next poll only if its condition still holds.
        event_error = False
        if self.events and state != self.sent:
            if state == 'ok' and self.sent is None:
                self.sent = state
            else:
                try:
                    _event(state, self.at or None, metrics or {})
                    self.sent = state
                except _ERRORS:
                    event_error = True
        self.event_error = event_error
        try:
            self._save()
            self.storage_error = False
        except OSError:
            self.storage_error = True

    def run(self, stop):
        while not stop.is_set():
            self.poll()
            stop.wait(POLL_SECONDS)

    def display(self):
        with self.lock:
            now = time.time()
            state = self._state(now)
            at, metrics = self.at, self.metrics.copy()
            if not self.checked:
                jobs = pool = 'Ожидается первый опрос'
            elif not 0 <= now - self.checked < self.stale:
                jobs = pool = 'Проверка устарела'
            else:
                jobs, pool = self.jobs_status, self.pool_status
        label = {'ok': 'Нехватки нет', 'attention': 'Требуется внимание',
                 'unavailable': 'Нет новых данных', 'stale': 'Данные устарели'}[state]
        date = time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(at)) if at else 'Нет данных'
        rows = [('Последний полный запрос', date), ('Выбрано заданий', len(self.ids))]
        if state in ('ok', 'attention'):
            rows.extend((title, metrics[key]) for key, title in _METRICS)
        events = 'Выключены'
        if self.events:
            if not _event_token():
                events = 'Нет разрешения или токена Supervisor'
            elif self.event_error:
                events = 'Ошибка отправки в Core'
            else:
                events = 'Разрешены приложением'
        if self.storage_error:
            rows.append(('Сохранение состояния', 'Недоступно'))
        return label, rows, [('Наблюдение', 'Настройки приняты'), ('Задания', jobs),
                             ('Личный пул', pool), ('События', events)]


def local_snapshot(minimum, path=Path('/config/snapshot.json')):
    checks = [('Настройки снимка', 'Приняты')]
    try:
        data = json.loads(_read(path, 1024), object_pairs_hook=_unique)
        if (type(data) is not dict or set(data) != {'status', 'sampled_at', 'available', 'depth', 'capacity'}
                or data['status'] != 'snapshot'):
            raise ValueError
        sampled, available, depth, capacity = (
            _count(data[k]) for k in ('sampled_at', 'available', 'depth', 'capacity'))
        if not capacity or depth > capacity or not 0 < sampled <= time.time():
            raise ValueError
        stamp = time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(sampled))
        rows = [('Время снимка', stamp)]
        if time.time() - sampled > 3600:
            return 'Снимок устарел. Замените snapshot.json', rows, checks + [('Снимок', 'Устарел')]
        return 'Снимок LXC · без подключения к API', rows + [
            ('Доступно на момент снимка', available), ('Минимум', minimum),
            ('Не хватало', max(0, minimum - available)),
            ('Занято мест в очереди', depth), ('Вместимость', capacity)], checks + [('Снимок', 'Актуален')]
    except FileNotFoundError:
        return ('Добавьте snapshot.json в папку приложения или укажите IPv4 и настройте HTTPS',
                [], checks + [('Снимок', 'Нет файла')])
    except (OSError, ValueError, RecursionError):
        return 'Проверьте snapshot.json и время на устройствах', [], checks + [('Снимок', 'Ошибка чтения')]


def _rows(metrics):
    return ''.join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in metrics)


def render(summary, stamp, watch, last_success=None):
    message, metrics, checks = summary
    recovery = ''
    if metrics is None:
        last = last_success + ' UTC' if last_success else 'Пока нет'
        recovery = (f'<p>Последний успешный ответ API после запуска · {last}</p>'
                    '<p>Проверьте доступность Workbench и строку «API» ниже. '
                    'Панель повторит запрос через 30 секунд. После восстановления связи '
                    'перезапуск не нужен.</p><a href="?retry=1">Проверить API снова</a>')
    extra = ''
    if watch:
        label, readings, watch_checks = watch.display()
        extra = f'<h2>Выбранные задания и личный пул</h2><p role="status">{label}</p><dl>{_rows(readings)}</dl>'
    else:
        status = 'Проверьте watch.json' if watch is False else 'Выключено'
        watch_checks = [('Наблюдение', status), ('События', 'Выключены')]
    diagnostics = _rows([('Панель', 'Работает'), *checks, *watch_checks])
    return f"""<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="30"><title>Proxy Workbench</title>
<style>
:root {{color-scheme:light dark;font:100%/1.5 system-ui,sans-serif}}
body {{max-width:48rem;margin:auto;padding:clamp(1rem,5vw,3rem)}}
h1 {{font-size:1.55rem}} h2 {{font-size:1.1rem}} dl div {{display:flex;align-items:baseline;
justify-content:space-between;gap:.5rem 1rem;flex-wrap:wrap;padding:.55rem 0;border-bottom:1px solid #8886}}
dd {{margin:0;text-align:end;font-weight:600;font-variant-numeric:tabular-nums}}
dl div:first-child dd {{font-size:1.15rem}}
a {{color:#0b57d0;text-underline-offset:.15em}}
@media (prefers-color-scheme:dark) {{a {{color:#8ab4f8}}}}
footer {{margin-top:2rem;font-size:.9rem}}
</style><main><h1>Proxy Workbench</h1><h2 role="status">{message}</h2>{recovery}<dl>{_rows(metrics or [])}</dl>
{extra}<h2>Проверка установки</h2><dl>{diagnostics}</dl>
<footer>Сводка сервиса · {stamp} UTC · Обновление панели каждые 30 секунд</footer></main></html>""".encode()


class Ingress(TCPServer):
    # No HTTPServer reverse lookup of the container's host name at startup.
    allow_reuse_address = True

    def verify_request(self, request, client_address):
        request.settimeout(TIMEOUT)
        return client_address[0] in (SUPERVISOR, '127.0.0.1')

    def handle_error(self, request, client_address):
        # Never log a traceback containing the request or upstream data.
        pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.send_response(code)
        self.send_header('Content-Length', '0')
        self.end_headers()

    def _panel_route(self):
        # Supervisor normally strips the prefix. Never trust a forwarded
        # address, echo the session path, or accept a prefix from the URL alone.
        if self.requestline.split()[1] != self.path:
            return None
        headers = self.headers.get_all('X-Ingress-Path', [])
        path = self.path
        if headers:
            if len(headers) != 1 or not INGRESS_PATH.fullmatch(headers[0]):
                return None
            prefix = headers[0].rstrip('/')
            if path.startswith((prefix + '/', prefix + '?')) or path == prefix:
                path = path[len(prefix):]
                if not path.startswith('/'):
                    path = '/' + path
        return path if path in ('/', '/?retry=1') else None

    def do_GET(self):
        # Container liveness is independent of files, upstream services and credentials.
        if self.path == '/healthz' and self.requestline.split()[1] == self.path:
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', '3')
            self.end_headers()
            self.wfile.write(b'ok\n')
            return
        if self.client_address[0] != SUPERVISOR:
            self.close_connection = True
            return
        route = self._panel_route()
        if route is None:
            self.send_error(404)
            return
        # Only the on-demand requests share a cache. A completed background poll
        # (including an outage) must be visible even on an immediate reload.
        app = self.server
        # Permit one early retry per failed cache window. Repeated clicks
        # cannot cause an unbounded burst of outbound TLS requests.
        now = time.monotonic()
        early = (route == '/?retry=1' and app.summary is not None and app.summary[1] is None
                 and app.retry_at <= now < app.refresh_at)
        if app.minimum is not None or app.summary is None or now >= app.refresh_at or early:
            app.summary = (overview(app.target, app.problem) if app.minimum is None
                           else local_snapshot(app.minimum, app.snapshot))
            app.stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())
            if app.target is not None and app.summary[1] is not None:
                app.last_success = app.stamp
            app.refresh_at = time.monotonic() + CACHE_SECONDS
            app.retry_at = app.refresh_at if early else 0
        body = render(app.summary, app.stamp, app.watch, app.last_success)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'")
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def server(target, bind=('0.0.0.0', INGRESS_PORT)):
    httpd = Ingress(bind, Handler)
    httpd.target = target
    httpd.problem = None
    httpd.minimum = None
    httpd.watch = None
    httpd.summary = None
    httpd.last_success = None
    httpd.refresh_at = httpd.retry_at = 0
    return httpd


@contextmanager
def application(data=Path('/data'), config=Path('/config'), bind=('0.0.0.0', INGRESS_PORT)):
    target = minimum = problem = None
    try:
        options = json.loads(_read(data / 'options.json', 4096), object_pairs_hook=_unique)
        if (type(options) is dict and set(options) == {'port', 'minimum'}
                and type(options['port']) is int and 1 <= options['port'] <= 65535
                and type(options['minimum']) is int and 1 <= options['minimum'] <= 1_000_000):
            minimum = options['minimum']
        else:
            target = _target(options, config)
    except SetupError as exc:
        problem = str(exc)
    except _ERRORS:
        problem = 'Проверьте адрес, порт и минимум'
    with server(target, bind) as service:
        service.minimum = minimum
        service.problem = problem
        service.snapshot = config / 'snapshot.json'
        if target is not None:
            try:
                settings = json.loads(_read(config / 'watch.json', 8192), object_pairs_hook=_unique)
                service.watch = Watch(target, settings, data / 'workbench-watch.json')
            except FileNotFoundError:
                pass
            except _ERRORS:
                service.watch = False
        if not service.watch:
            yield service
            return
        stop = threading.Event()
        worker = threading.Thread(target=service.watch.run, args=(stop,), name='workbench-watch', daemon=True)
        worker.start()
        try:
            yield service
        finally:
            stop.set()
            worker.join()


def healthcheck():
    # Allow for an in-flight overview on the single-threaded Ingress listener.
    try:
        with closing(http.client.HTTPConnection('127.0.0.1', INGRESS_PORT, timeout=18)) as client:
            client.request('GET', '/healthz')
            with client.getresponse() as response:
                return response.status == 200 and response.read(4) == b'ok\n'
    except (OSError, http.client.HTTPException):
        return False


def serve(app):
    # Supervisor stops the container with SIGTERM, including during updates.
    # shutdown() would deadlock in the serving thread. Finish the current
    # request and let application() close the socket and stop the watcher.
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    app.timeout = 0.5
    while not stopping:
        app.handle_request()


if __name__ == '__main__':
    if sys.argv[1:] == ['--healthcheck']:
        raise SystemExit(0 if healthcheck() else 1)
    with application() as app:
        serve(app)
