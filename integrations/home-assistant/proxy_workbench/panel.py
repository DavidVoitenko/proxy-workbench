"""Home Assistant Ingress panel. No browser-controlled upstream requests."""
from contextlib import closing, suppress
from dataclasses import dataclass, field
import http.client
from http.server import BaseHTTPRequestHandler
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
from socketserver import TCPServer
import ssl
import stat
import threading
import time


SUPERVISOR = '172.30.32.2'
PRIVATE = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
TIMEOUT = 3
MAX_BYTES = 64 * 1024


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _read(path, limit):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError
        data = stream.read(limit + 1)
        if not data or len(data) > limit:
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
    settings = json.loads(_read(options, 4096), object_pairs_hook=_unique)
    if type(settings) is not dict or set(settings) != {'workbench_ipv4', 'port', 'minimum'}:
        raise ValueError
    host, port, minimum = (settings[k] for k in ('workbench_ipv4', 'port', 'minimum'))
    if (type(host) is not str or host == SUPERVISOR or not any(ipaddress.IPv4Address(host) in n for n in PRIVATE)
            or type(port) is not int or not 1 <= port <= 65535
            or type(minimum) is not int or not 1 <= minimum <= 1_000_000):
        raise ValueError
    key = _read(config / 'workbench.key', 4098).decode('ascii').removesuffix('\n').removesuffix('\r')
    if not re.fullmatch(r'[!-~]{1,4096}', key):
        raise ValueError
    try:
        ca = _read(config / 'workbench-ca.pem', MAX_BYTES).decode('ascii')
    except FileNotFoundError:
        ca = None
    return Workbench(host, port, minimum, key, ssl.create_default_context(cadata=ca))


def _abort(sock):
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def _get(target, path):
    if path not in ('/v1/health', '/v1/queue'):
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


def overview(target):
    """Project only fixed local labels and checked integers, including on upstream failure."""
    if target is None:
        return 'Проверьте настройки и файл ключа', []
    try:
        health = _get(target, '/v1/health')
        state, reader = health.get('state'), health.get('reader_state')
        available = _count(health.get('available'))
        if state == 'error' and reader == 'broken':
            return 'Ошибка чтения публикации', []
        if state != 'ok' or reader not in ('ok', 'missing', 'legacy'):
            raise ValueError
        if reader == 'missing':
            return 'Публикации пока нет', []
    except PermissionError:
        return 'Доступ к API отклонён', []
    except ssl.SSLError:
        return 'Проверьте HTTPS и сертификат', []
    except (OSError, http.client.HTTPException):
        return 'Сервис недоступен', []
    except (ValueError, RecursionError):
        return 'Некорректный ответ API', []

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
    return message, metrics


def render(target):
    message, metrics = overview(target)
    rows = ''.join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in metrics)
    stamp = time.strftime('%H:%M:%S', time.gmtime())
    return f"""<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="30"><title>Proxy Workbench</title>
<style>
:root {{color-scheme:light dark;font:100%/1.5 system-ui,sans-serif}}
body {{max-width:48rem;margin:auto;padding:clamp(1rem,5vw,3rem)}}
h1 {{font-size:1.55rem}} h2 {{font-size:1.1rem}} dl div {{display:flex;align-items:center;
justify-content:space-between;padding:.55rem 0;border-bottom:1px solid #8886}}
dd {{font-weight:600;font-variant-numeric:tabular-nums}} dl div:first-child dd {{font-size:2rem}}
footer {{margin-top:2rem;font-size:.9rem}}
</style><main><h1>Proxy Workbench</h1><h2 role="status">{message}</h2><dl>{rows}</dl>
<footer>Обновлено в {stamp} UTC · Обновление каждые 30 секунд</footer></main></html>""".encode()


class Ingress(TCPServer):
    # No HTTPServer reverse lookup of the container's host name at startup.
    allow_reuse_address = True

    def verify_request(self, request, client_address):
        request.settimeout(TIMEOUT)
        return client_address[0] == SUPERVISOR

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

    def do_GET(self):
        if self.path != '/':
            self.send_error(404)
            return
        if self.server.page is None or time.monotonic() >= self.server.refresh_at:
            self.server.page = render(self.server.target)
            self.server.refresh_at = time.monotonic() + 10
        body = self.server.page
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'")
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def server(target, bind=('0.0.0.0', 8099)):
    httpd = Ingress(bind, Handler)
    httpd.target = target
    httpd.page = None
    httpd.refresh_at = 0
    return httpd


if __name__ == '__main__':
    try:
        target = configure()
    except (OSError, ValueError, RecursionError):
        target = None
    with server(target) as service:
        service.serve_forever()
