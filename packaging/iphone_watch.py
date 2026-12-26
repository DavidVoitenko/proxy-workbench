"""Use the published iPhone profiles inside a disposable GitHub runner container."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
import hashlib
import http.client
import json
import os
from pathlib import Path
import random
import re
import secrets
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_clients  # noqa: E402
import fresh_iphone  # noqa: E402
import fresh_quality  # noqa: E402
from proxy_workbench.unblock.connection.controller import Controller  # noqa: E402
from proxy_workbench.unblock.connection.local_ports import LOOPBACK, free_port  # noqa: E402
from proxy_workbench.unblock.nodes import opens, public_nodes  # noqa: E402
from proxy_workbench.unblock.nodes.model import UnblockError  # noqa: E402
from proxy_workbench.unblock.sharing import iphone_profiles as ip  # noqa: E402

BROWSE = 40 * 60
IDLE = 360
SLEEP = 600
OFFLINE = 30
PAGES = (
    'www.python.org', 'www.wikipedia.org', 'www.debian.org', 'www.kernel.org',
    'www.rust-lang.org', 'www.gnu.org', 'www.w3.org', 'www.ietf.org',
    'www.mozilla.org', 'www.postgresql.org',
)
BASE = public_nodes.FRESH_URL.removesuffix('fresh.txt')
TRACE = 'www.cloudflare.com'
LINK = Path('/sys/class/net/eth0')
WORDS = fresh_iphone.LABELS['en']
COUNTRIES = fresh_iphone.COUNTRY_NAMES['en']


@contextmanager
def deadline(seconds):
    # Socket timeouts alone do not stop a peer sending one byte at a time.
    def expired(*_):
        raise TimeoutError

    old = signal.signal(signal.SIGALRM, expired)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def download(name, limit):
    with deadline(25), httpx.stream('GET', BASE + name, timeout=12,
                                     headers={'Accept-Encoding': 'identity'}) as response:
        response.raise_for_status()
        data = bytearray()
        for block in response.iter_raw(32768):
            if len(data) + len(block) > limit:
                raise ValueError
            data.extend(block)
        return bytes(data)


def published(kind, country=''):
    # A branch renewal can land between the three downloads.
    for attempt in range(3):
        try:
            if kind == 'groups':
                return 'servers/iphone.en.json', download('servers/iphone.en.json', ip.MAX_PROFILE_BYTES)
            manifest = download('manifest.txt', opens.MANIFEST_MAX_BYTES)
            signature = download('manifest.sig', opens.SIG_MAX_BYTES)
            if kind == 'country' and not country:
                entries = re.findall(rb'(?m)^\w{64} (\d+) servers/([A-Z]{2})\.json$', manifest)
                codes = [cc.decode() for _, cc in sorted(entries, key=lambda row: -int(row[0]))
                         if cc.decode() in COUNTRIES]
                # Rotate through the larger pools. Keep the same country during reload.
                country = codes[int(time.time() // 86400) % min(10, len(codes))]
            name = f'servers/{country}.json' if country else 'iphone.json'
            data = download(name, ip.MAX_PROFILE_BYTES)
            if opens.verify_manifest_file(name, data, manifest, signature):
                return name, data
        except (OSError, httpx.HTTPError, ValueError):
            pass
        if attempt < 2:
            time.sleep(3)
    raise ValueError


def experiment(config):
    """Trial only. Keep manual choices and the existing upper bound on idle probes."""
    rows = {row['tag']: row for row in config['outbounds']}
    auto = rows['Auto']
    members = auto['outbounds']
    if len(members) <= 12:
        return

    def priority(tag):
        hours = re.search(r' (\d{1,6}) h\b', tag)
        latency = re.search(r' (\d{1,5}) ms\b', tag)
        return (bool(rows.get(tag, {}).get('tls', {}).get('insecure')),
                not hours or int(hours[1]) < 6, int(latency[1]) if latency else 60000)

    chosen, spare, subnets = [], [], set()
    for tag in sorted(members, key=priority):
        subnet = fresh_quality._subnet_of(rows.get(tag, {}).get('server') or tag)
        (spare if subnet in subnets else chosen).append(tag)
        subnets.add(subnet)
    auto['outbounds'] = (chosen + spare)[:12]
    period = min(36, int(auto['interval'][:-1]))
    auto.update(interval=f'{period}s', idle_timeout=f'{2 * period}s')


def prepare(data, mixed, api, secret, *, trial=False):
    if not isinstance(data, bytes) or len(data) > ip.MAX_PROFILE_BYTES:
        raise ValueError
    config = json.loads(data)
    if type(config) is not dict or set(config) - {'log', 'dns', 'inbounds', 'outbounds', 'endpoints',
                                                  'route', 'experimental'}:
        raise ValueError
    ip._assert_singbox_invariants(config)
    groups = config['outbounds']
    if not 1 <= len(groups) <= 4 * ip.SMART_MAX:
        raise ValueError
    for row in groups:
        if row['type'] == 'urltest' and row.get('url') != ip.TEST_URL:
            raise ValueError
        if 'server' in row and (not isinstance(row['server'], str) or not public_nodes.public_host(row['server'])):
            raise ValueError
    for row in config.get('endpoints', []):
        if row['type'] != 'wireguard' or row.get('system') or not all(
                public_nodes.public_host(peer['address']) for peer in row['peers']):
            raise ValueError
    rules = config['route'].get('rule_set', [])
    if rules and rules != [dict(type='remote', tag='ads', format='binary', url=ip.SMART_BASE + 'iphone.srs',
                                http_client=dict(detour='Open'), update_interval='7d')]:
        raise ValueError
    if trial:
        experiment(config)
    config['inbounds'] = [dict(type='mixed', listen=LOOPBACK, listen_port=mixed)]
    config['log'] = {'disabled': True}
    clash = dict(external_controller=f'{LOOPBACK}:{api}', secret=secret)
    if rules:
        off = WORDS['double'] + ' · ' + WORDS['off']
        if config['experimental']['clash_api']['default_mode'] != off:
            raise ValueError
        clash['default_mode'] = off
    config['experimental'] = dict(clash_api=clash)
    if rules:
        config['experimental']['cache_file'] = dict(enabled=True, cache_id='workbench-iphone')
    return config


class Client:
    def __init__(self, path):
        self.path = path
        self.mixed = free_port()
        self.api = None

    def configure(self, data, trial=False):
        port = free_port()
        while port == self.mixed:
            port = free_port()
        secret = secrets.token_hex(24)
        self.api = Controller(port, secret, timeout=2)
        self.config = prepare(data, self.mixed, port, secret, trial=trial)
        ip._atomic_write_bytes(self.path, ip._encode_singbox(self.config))

    @contextmanager
    def run(self, binary):
        proc = subprocess.Popen([binary, 'run', '-c', self.path], cwd=self.path.parent,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.proc = proc
        try:
            self.ready()
            yield
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGCONT)
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

    def ready(self):
        stop = time.monotonic() + 40
        while self.proc.poll() is None and time.monotonic() < stop:
            with suppress(UnblockError):
                self.api.version()
                return
            time.sleep(.1)
        raise RuntimeError

    def reload(self):
        # A new controller and secret prove that SIGHUP loaded the new file.
        self.proc.send_signal(signal.SIGHUP)
        self.ready()

    def page(self, host):
        try:
            with deadline(8), httpx.Client(proxy=f'http://{LOOPBACK}:{self.mixed}', timeout=7,
                                            max_redirects=3, follow_redirects=True) as browser:
                with browser.stream('GET', f'https://{host}/', headers={'Accept-Encoding': 'identity'}) as reply:
                    if reply.status_code != 200 or reply.url.scheme != 'https':
                        return False
                    chunk = next(reply.iter_raw(16384), b'')
                    return b'<html' in chunk.lower() and len(chunk) >= 512
        except (httpx.HTTPError, OSError):
            return False

    def trace(self, host=TRACE):
        # CONNECT carries the actual site's name. Only the diagnostic copy redirects
        # its destination to the same TLS-verified country service for every switch.
        with deadline(9), socket.create_connection((LOOPBACK, self.mixed), timeout=7) as conn:
            conn.sendall(f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n'.encode('ascii'))
            with conn.makefile('rb') as stream:
                if stream.readline(4096).split()[1:2] != [b'200']:
                    return '', ()
                for _ in range(32):
                    if stream.readline(4096) == b'\r\n':
                        break
                else:
                    raise ValueError
            with ssl.create_default_context().wrap_socket(conn, server_hostname=TRACE) as secure:
                chains = tuple(tag for flow in self.api.connections() for tag in flow.chain)
                secure.sendall(f'GET /cdn-cgi/trace HTTP/1.1\r\nHost: {TRACE}\r\nConnection: close\r\n\r\n'.encode())
                with http.client.HTTPResponse(secure) as reply:
                    reply.begin()
                    found = re.search(rb'(?m)^loc=([A-Z]{2})$', reply.read(4097))
                    if reply.status != 200 or not found or found[1].decode() not in COUNTRIES:
                        raise ValueError
                    return found[1].decode(), chains


@dataclass
class Stats:
    total: int = 0
    opened: int = 0
    first: float | None = None
    gap: float = 0
    changes: int = 0
    idle: int | None = None
    recovery: dict = field(default_factory=dict)
    switches: dict = field(default_factory=dict)

    def good(self):
        return (self.total > 0 and self.opened * 100 >= 95 * self.total and self.gap <= 30
                and self.idle is not None and len(self.recovery) == 3 and max(self.recovery.values()) <= 30
                and bool(self.switches) and all(self.switches.values()))

    def summary(self):
        rate = 100 * self.opened / self.total if self.total else 0
        first = f'{self.first:.1f} с' if self.first is not None else 'нет'
        traffic = f'{self.idle} Б' if self.idle is not None else 'нет данных'
        lines = [f'Открыто {self.opened} из {self.total} ({rate:.2f} %). Первая страница за {first}. '
                 f'Самый долгий сбой {self.gap:.1f} с. Смен сервера {self.changes}. '
                 f'За 6 минут без страниц передано {traffic}.']
        for name, value in self.recovery.items():
            lines.append(f'* {name} за {value:.1f} с')
        for name, value in self.switches.items():
            lines.append(f'* {name} | {value or "ошибка"}')
        return '\n'.join(lines)


def browse(client, stats, started, seed):
    rng = random.Random(seed)
    stop = time.monotonic() + BROWSE
    failed = last = None
    hosts = []
    while time.monotonic() < stop:
        if not hosts:
            hosts = list(PAGES)
            rng.shuffle(hosts)
        before = time.monotonic()
        ok = client.page(hosts.pop())
        end = time.monotonic()
        stats.total += 1
        if ok:
            stats.opened += 1
            if stats.first is None:
                stats.first = end - started
        elif failed is None:
            failed = before
        if failed is not None:
            stats.gap = max(stats.gap, end - failed)
            if ok:
                failed = None
        current = client.api.proxy('Auto' if 'rule_set' not in client.config['route'] else WORDS['fastest'])['now']
        if current:
            stats.changes += int(last is not None and current != last)
            last = current
        # Reading time is not an outage. On error try the next site promptly.
        time.sleep(max(0, min(stop - time.monotonic(), rng.uniform(5, 18) if ok else 1)))
    if failed is not None:
        stats.gap = max(stats.gap, time.monotonic() - failed)


def wire_bytes():
    return sum(int((LINK / 'statistics' / f'{side}_bytes').read_text('ascii')) for side in ('tx', 'rx'))


def recover(client, stats, label, start):
    for host in PAGES:
        if client.page(host):
            stats.recovery[label] = time.monotonic() - start
            return
        if time.monotonic() - start > 30:
            break
        time.sleep(1)
    stats.recovery[label] = float('inf')


def interrupt(client):
    # The outer workflow owns the container. No network privileges inside it.
    if not LINK.exists():
        raise RuntimeError
    print('DISCONNECT', flush=True)
    with deadline(60):
        while LINK.exists():
            time.sleep(.1)
        start = time.monotonic()
        if client.page(PAGES[0]):
            raise RuntimeError
        while not LINK.exists():
            time.sleep(.1)
        if time.monotonic() - start < OFFLINE - .5:
            raise RuntimeError


def scenarios(client, stats, kind, country, trial):
    before = wire_bytes()
    time.sleep(IDLE)
    stats.idle = wire_bytes() - before
    if stats.idle < 0:
        raise RuntimeError
    interrupt(client)
    recover(client, stats, 'После обрыва на 30 секунд', time.monotonic())
    client.proc.send_signal(signal.SIGSTOP)
    try:
        time.sleep(SLEEP)
    finally:
        client.proc.send_signal(signal.SIGCONT)
    recover(client, stats, 'После сна на 10 минут', time.monotonic())
    _, new = published(kind, country)
    client.configure(new, trial)
    start = time.monotonic()
    client.reload()
    recover(client, stats, 'После обновления', start)


def exit_check(client, host=TRACE, *, expected='', via=''):
    for _ in range(2):
        try:
            country, chain = client.trace(host)
        except (OSError, ValueError, http.client.HTTPException):
            continue
        if country and (not expected or country == expected) and (not via or via in chain):
            return country
    return ''


def closed(client, host):
    try:
        country, _ = client.trace(host)
        return not country
    except (ConnectionError, ssl.SSLError, http.client.RemoteDisconnected):
        return True


def set_choice(client, group, choice):
    client.api.select(group, choice)
    if client.api.proxy(group).get('now') != choice:
        raise ValueError


def switches(client, stats):
    cfg = client.config
    rows = {row['tag']: row for row in cfg['outbounds']}
    country = WORDS['country']
    ads = WORDS['ads']
    names = {WORDS.get(key, key): domains[0] for key, domains in ip._site_sets().items()}
    names[ads] = 'ad.doubleclick.net'
    if {r['tag'] for r in rows.values() if r['type'] == 'selector' and len(r['outbounds']) > 1} - {
            country, *names}:
        raise ValueError
    # Match the published rules on their real names. Override only the destination
    # after the match, so even a direct test sends no request to a bank or advertiser.
    for rule in cfg['route']['rules']:
        if rule.get('outbound') in names or rule.get('clash_mode'):
            rule['override_address'] = TRACE
    port = free_port()
    secret = secrets.token_hex(24)
    client.api = Controller(port, secret, timeout=2)
    cfg['experimental']['clash_api'].update(external_controller=f'{LOOPBACK}:{port}', secret=secret)
    ip._atomic_write_bytes(client.path, ip._encode_singbox(cfg))
    client.reload()

    choices = rows[country]['outbounds'][1:]
    verified = {}
    for flag in choices:
        code = ip._place(type('Flag', (), {'name': flag}))
        if code not in COUNTRIES:
            raise ValueError
        set_choice(client, country, flag)
        result = exit_check(client, expected=code, via=flag)
        stats.switches['Страна ' + code] = result
        if result:
            verified[flag] = code
    set_choice(client, country, WORDS['fastest'])
    stats.switches['Автовыбор'] = exit_check(client, via=WORDS['fastest'])
    if not verified:
        stats.switches['Выбор страны'] = ''
    for title, host in names.items():
        default = rows[title]['default']
        passed = []
        if title == ads:
            passed.append(exit_check(client, host, via=title))
            set_choice(client, title, WORDS['hide'])
            if not closed(client, host):
                passed.append('')
        else:
            if title != WORDS['banks'] and verified:
                flag = next(iter(verified))
                set_choice(client, title, flag)
                passed.append(exit_check(client, host, expected=verified[flag], via=title))
            set_choice(client, title, WORDS['direct'])
            passed.append(exit_check(client, host, via=WORDS['direct']))
        set_choice(client, title, default)
        passed.append(exit_check(client, host, via=title))
        stats.switches[title] = ' / '.join(passed) if all(passed) else ''

    def mode(value):
        label = WORDS['double'] + ' · ' + WORDS[value]
        client.api._done('PATCH', '/configs', {'mode': label})
        if client.api.settings().get('mode') != label:
            raise ValueError

    host = names[WORDS['banks']]
    set_choice(client, WORDS['banks'], WORDS['direct'])
    mode('on')
    if rows[WORDS['on']]['type'] == 'block':
        double = 'нет пары, доступ закрыт' if closed(client, host) else ''
    else:
        double = exit_check(client, host, via=WORDS['on']) if rows[WORDS['on']].get('detour') else ''
    mode('off')
    back = exit_check(client, host, via=WORDS['direct'])
    set_choice(client, WORDS['banks'], WORDS['vpn'])
    stats.switches['Двойная защита'] = double if back else ''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=('global', 'country', 'groups', 'trial'), required=True)
    parser.add_argument('--pair', type=int, choices=range(1, 4), default=1)
    args = parser.parse_args(argv)
    stats = Stats()
    phase = 'проверка sing-box'
    try:
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            binary = ci_clients.stage_sing(Path('/archive.tar.gz'), 'linux-amd64', home)
            phase = 'загрузка профиля'
            name, data = published(args.profile)
            country = Path(name).stem if args.profile == 'country' else ''
            trial = args.profile == 'trial'
            print(f'### {args.profile} {args.pair} {country} · {hashlib.sha256(data).hexdigest()[:12]}', flush=True)
            phase = 'запуск профиля'
            client = Client(home / 'profile.json')
            client.configure(data, trial)
            started = time.monotonic()
            with client.run(binary):
                phase = 'открытие страниц'
                browse(client, stats, started, args.pair)
                print(stats.summary(), flush=True)
                phase = 'восстановление соединения'
                scenarios(client, stats, args.profile, country, trial)
                phase = 'проверка выхода'
                stats.switches['Страна выхода'] = exit_check(client, expected=country)
                if args.profile == 'groups':
                    phase = 'проверка переключателей'
                    switches(client, stats)
    except Exception as exc:
        # Never pass core output, network input or an exception message to the log.
        print(f'Не удалось завершить этап «{phase}» ({type(exc).__name__}).')
        print(stats.summary())
        return 1
    print(stats.summary())
    return 0 if stats.good() else 1


if __name__ == '__main__':
    raise SystemExit(main())
