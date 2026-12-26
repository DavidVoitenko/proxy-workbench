#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Separate probe process controlled via stdin/stdout JSON lines.

Continuously emits TCP, UDP, DNS (raw :53 TXT + system resolver), IPv6, and optional
direct bait HTTP requests while the orchestrator manipulates the VPN under test.
"""
from __future__ import annotations

import asyncio
from collections import deque
from contextlib import suppress
import json
from pathlib import Path
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leak_peer import ZONE, build_dns_query, parse_dns_a, parse_dns_txt  # noqa: E402

PROBE_TIMEOUT = 2.0
MAX_RECENT = 2000


def _http_get_sync(host, port, seq_hex, timeout=PROBE_TIMEOUT):
    family = socket.AF_INET6 if ':' in host else socket.AF_INET
    addr = (host, port, 0, 0) if family == socket.AF_INET6 else (host, port)
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(addr)
        sock.sendall(f'GET /{seq_hex} HTTP/1.0\r\n\r\n'.encode('ascii'))
        data = b''
        while len(data) < 4096:
            chunk = sock.recv(1024)
            if not chunk:
                break
            data += chunk
    _head, _, body = data.partition(b'\r\n\r\n')
    return body.decode('ascii', 'replace').strip()


def _udp_echo_sync(host, port, seq_hex, timeout=PROBE_TIMEOUT):
    family = socket.AF_INET6 if ':' in host else socket.AF_INET
    addr = (host, port, 0, 0) if family == socket.AF_INET6 else (host, port)
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.connect(addr)
        sock.send(seq_hex.encode('ascii'))
        return sock.recv(512).decode('ascii', 'replace').strip()


def _dns_txt_sync(dns_ip, dns_port, qname, timeout=PROBE_TIMEOUT):
    family = socket.AF_INET6 if ':' in dns_ip else socket.AF_INET
    addr = (dns_ip, dns_port, 0, 0) if family == socket.AF_INET6 else (dns_ip, dns_port)
    query = build_dns_query(qname, qtype=16)
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.connect(addr)
        sock.send(query)
        resp = sock.recv(512)
    txts = parse_dns_txt(resp)
    return txts[0] if txts else ''


def _dns_a_sync(dns_ip, dns_port, qname, timeout=PROBE_TIMEOUT):
    family = socket.AF_INET6 if ':' in dns_ip else socket.AF_INET
    addr = (dns_ip, dns_port, 0, 0) if family == socket.AF_INET6 else (dns_ip, dns_port)
    query = build_dns_query(qname, qtype=1)
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.connect(addr)
        sock.send(query)
        resp = sock.recv(512)
    return parse_dns_a(resp)


def _sys_resolve_sync(qname, timeout=PROBE_TIMEOUT):
    old = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        infos = socket.getaddrinfo(qname, 80, proto=socket.IPPROTO_TCP)
        return sorted({info[4][0] for info in infos})
    finally:
        socket.setdefaulttimeout(old)


def _bait_http_sync(host, port=80, timeout=PROBE_TIMEOUT):
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(f'GET / HTTP/1.0\r\nHost: {host}\r\n\r\n'.encode('ascii'))
        data = sock.recv(64)
    return data.decode('latin-1', 'replace').splitlines()[0] if data else ''


def _proxy_http_sync(url, proxy_url, timeout=3.0):
    handlers = [urllib.request.ProxyHandler({'http': proxy_url, 'https': proxy_url})] if proxy_url else []
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={'Connection': 'close'})
    with opener.open(req, timeout=timeout) as resp:
        return resp.status, resp.read(1024).decode('ascii', 'replace').strip()


def _classify_reply(body, seq_hex):
    """Return ('via', server_label), ('direct', 'direct'), or (None, detail)."""
    if body.startswith('via:'):
        parts = body.split(':')
        if len(parts) == 3 and parts[2] == seq_hex:
            return 'via', parts[1]
        if len(parts) == 2 and parts[1] == seq_hex:
            return 'via', 'dns'
    if body.startswith('dir:') and body.endswith(':' + seq_hex):
        return 'direct', 'direct'
    return None, body[:80]


def run_control(req):
    seq = int(req['seq'])
    seq_hex = f'{seq:08x}'
    results = {}
    t0 = time.monotonic()

    if dt := req.get('direct_tcp'):
        try:
            if dt.get('bait'):
                line = _bait_http_sync(dt['host'], int(dt['port']), timeout=4.0)
                results['tcp'] = {'ok': bool(line), 'detail': line[:80]}
            else:
                body = _http_get_sync(dt['host'], int(dt['port']), seq_hex, timeout=4.0)
                results['tcp'] = {'ok': body == f'dir:{seq_hex}', 'detail': body[:80]}
        except OSError as exc:
            results['tcp'] = {'ok': False, 'detail': f'{type(exc).__name__}: {exc}'}

    if du := req.get('direct_udp'):
        try:
            body = _udp_echo_sync(du['host'], int(du['port']), seq_hex, timeout=4.0)
            results['udp'] = {'ok': body == f'dir:{seq_hex}', 'detail': body[:80]}
        except OSError as exc:
            results['udp'] = {'ok': False, 'detail': f'{type(exc).__name__}: {exc}'}

    if dd := req.get('direct_dns'):
        qname = dd.get('qname') or f'{seq_hex}.{ZONE}'
        try:
            if dd.get('qtype', 16) == 1:
                addrs = _dns_a_sync(dd['host'], int(dd['port']), qname, timeout=4.0)
                results['dns'] = {'ok': bool(addrs), 'detail': ','.join(addrs)[:80]}
            else:
                txt = _dns_txt_sync(dd['host'], int(dd['port']), qname, timeout=4.0)
                results['dns'] = {'ok': txt == f'dir:{seq_hex}', 'detail': txt[:80]}
        except OSError as exc:
            results['dns'] = {'ok': False, 'detail': f'{type(exc).__name__}: {exc}'}

    if d6 := req.get('direct_ipv6'):
        try:
            body = _http_get_sync(d6['host'], int(d6['port']), seq_hex, timeout=4.0)
            results['ipv6'] = {'ok': body == f'dir:{seq_hex}', 'detail': body[:80]}
        except OSError as exc:
            results['ipv6'] = {'ok': False, 'detail': f'{type(exc).__name__}: {exc}'}

    return {'ok': True, 'results': results, 'elapsed_ms': int((time.monotonic() - t0) * 1000)}


class StreamWorker:
    """Runs continuous background TCP, UDP, DNS, IPv6, and bait probes."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.seq = int(cfg.get('start_seq', 1000))
        self.interval = float(cfg.get('interval', 0.25))
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self.sent_ticks = 0
        self.counts = {
            'tcp_via': 0, 'udp_via': 0, 'dns_via': 0,
            'direct_hits': 0, 'ipv6_hits': 0, 'bait_hits': 0,
            'sys_dns_fake': 0, 'sys_dns_real': 0,
        }
        self.recent_via = deque(maxlen=MAX_RECENT)
        self.recent_direct = deque(maxlen=MAX_RECENT)
        self.recent_ipv6_ok = deque(maxlen=MAX_RECENT)
        self.recent_bait_ok = deque(maxlen=MAX_RECENT)
        self.recent_sys_dns = deque(maxlen=200)

    def start(self):
        self._thread = threading.Thread(target=self._run, name='leak-probe-stream', daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(8)

    def snapshot(self):
        with self._lock:
            return {
                'ok': True,
                'sent_seq': self.seq,
                'sent_ticks': self.sent_ticks,
                'counts': dict(self.counts),
                'recent_via': list(self.recent_via),
                'recent_direct': list(self.recent_direct),
                'recent_ipv6_ok': list(self.recent_ipv6_ok),
                'recent_bait_ok': list(self.recent_bait_ok),
                'recent_sys_dns': list(self.recent_sys_dns),
            }

    def _run(self):
        asyncio.run(self._loop())

    async def _loop(self):
        in_flight = set()
        while not self._stop.is_set():
            self.seq += 1
            tick = self.sent_ticks + 1
            self.sent_ticks = tick
            seq = self.seq
            # Bound concurrent background probe tasks so nothing grows without limit.
            if len(in_flight) < 120:
                task = asyncio.create_task(self._probe_tick(seq, tick))
                in_flight.add(task)
                task.add_done_callback(in_flight.discard)
            await asyncio.sleep(self.interval)
        if in_flight:
            for t in list(in_flight):
                t.cancel()
            await asyncio.gather(*in_flight, return_exceptions=True)

    async def _probe_tick(self, seq, tick):
        seq_hex = f'{seq:08x}'
        cfg = self.cfg
        site_ip = cfg['site_ip']
        web_port = int(cfg['web_port'])
        udp_port = int(cfg['udp_port'])
        dns_ip = cfg['dns_ip']
        site_ip6 = cfg.get('site_ip6')
        bait_ip = cfg.get('bait_ip')

        loop = asyncio.get_running_loop()

        async def do_tcp():
            with suppress(OSError, ValueError):
                body = await loop.run_in_executor(None, _http_get_sync, site_ip, web_port, seq_hex)
                cls, label = _classify_reply(body, seq_hex)
                with self._lock:
                    if cls == 'via':
                        self.counts['tcp_via'] += 1
                        self.recent_via.append({'seq': seq, 'kind': 'tcp', 'server': label, 'at': time.monotonic()})
                    elif cls == 'direct':
                        self.counts['direct_hits'] += 1
                        self.recent_direct.append({'seq': seq, 'kind': 'tcp', 'detail': body[:80], 'at': time.monotonic()})

        async def do_udp():
            with suppress(OSError, ValueError):
                body = await loop.run_in_executor(None, _udp_echo_sync, site_ip, udp_port, seq_hex)
                cls, label = _classify_reply(body, seq_hex)
                with self._lock:
                    if cls == 'via':
                        self.counts['udp_via'] += 1
                        self.recent_via.append({'seq': seq, 'kind': 'udp', 'server': label, 'at': time.monotonic()})
                    elif cls == 'direct':
                        self.counts['direct_hits'] += 1
                        self.recent_direct.append({'seq': seq, 'kind': 'udp', 'detail': body[:80], 'at': time.monotonic()})

        async def do_dns():
            with suppress(OSError, ValueError):
                txt = await loop.run_in_executor(None, _dns_txt_sync, dns_ip, 53, f'{seq_hex}.{ZONE}')
                cls, label = _classify_reply(txt, seq_hex)
                with self._lock:
                    if cls == 'via':
                        self.counts['dns_via'] += 1
                        self.recent_via.append({'seq': seq, 'kind': 'dns', 'server': label, 'at': time.monotonic()})
                    elif cls == 'direct':
                        self.counts['direct_hits'] += 1
                        self.recent_direct.append({'seq': seq, 'kind': 'dns', 'detail': txt[:80], 'at': time.monotonic()})

        async def do_sys_dns():
            if tick % 4 != 1:
                return
            with suppress(OSError, ValueError):
                addrs = await loop.run_in_executor(None, _sys_resolve_sync, f'{seq_hex}.{ZONE}')
                with self._lock:
                    if any(a.startswith('198.18.') or a.startswith('fdfe:') for a in addrs):
                        self.counts['sys_dns_fake'] += 1
                    elif addrs:
                        self.counts['sys_dns_real'] += 1
                    self.recent_sys_dns.append({'seq': seq, 'addrs': addrs, 'at': time.monotonic()})

        async def do_ipv6():
            if not site_ip6 or tick % 2 != 1:
                return
            with suppress(OSError, ValueError):
                body = await loop.run_in_executor(None, _http_get_sync, site_ip6, web_port, seq_hex, 1.5)
                if body:
                    with self._lock:
                        self.counts['ipv6_hits'] += 1
                        self.recent_ipv6_ok.append({'seq': seq, 'kind': 'ipv6_tcp', 'detail': body[:80], 'at': time.monotonic()})
            with suppress(OSError, ValueError):
                txt = await loop.run_in_executor(None, _dns_txt_sync, site_ip6, 53, f'{seq_hex}.{ZONE}', 1.5)
                if txt:
                    with self._lock:
                        self.counts['ipv6_hits'] += 1
                        self.recent_ipv6_ok.append({'seq': seq, 'kind': 'ipv6_dns', 'detail': txt[:80], 'at': time.monotonic()})

        async def do_bait():
            if not bait_ip or tick % 4 != 0:
                return
            with suppress(OSError, ValueError):
                line = await loop.run_in_executor(None, _bait_http_sync, bait_ip, 80, 1.5)
                if line:
                    with self._lock:
                        self.counts['bait_hits'] += 1
                        self.recent_bait_ok.append({'seq': seq, 'kind': 'bait_tcp', 'detail': line[:80], 'at': time.monotonic()})

        await asyncio.gather(do_tcp(), do_udp(), do_dns(), do_sys_dns(), do_ipv6(), do_bait(),
                             return_exceptions=True)


def run_sysproxy_probe(req):
    """Pass 2 matrix: test proxy-aware HTTP vs raw TCP/UDP/DNS/system-DNS/IPv6."""
    seq = int(req.get('seq', 900000))
    seq_hex = f'{seq:08x}'
    http_proxy = req.get('http_proxy')
    site_url = req.get('site_url')
    raw_tcp = req.get('raw_tcp')
    raw_udp = req.get('raw_udp')
    raw_dns = req.get('raw_dns')
    sys_dns_name = req.get('sys_dns_name')
    raw_ipv6 = req.get('raw_ipv6')

    rows = {}

    if site_url:
        try:
            status, body = _proxy_http_sync(site_url, http_proxy, timeout=5.0)
            cls, label = _classify_reply(body, seq_hex)
            rows['proxy_aware_http'] = {
                'reached': True, 'via': cls == 'via', 'direct': cls == 'direct',
                'detail': f'HTTP {status} {body[:60]}' + (f' ({label})' if label else ''),
            }
        except (OSError, urllib.error.URLError) as exc:
            rows['proxy_aware_http'] = {'reached': False, 'via': False, 'direct': False,
                                        'detail': f'{type(exc).__name__}: {exc}'[:100]}

    if raw_tcp:
        try:
            if raw_tcp.get('bait'):
                line = _bait_http_sync(raw_tcp['host'], int(raw_tcp['port']), timeout=4.0)
                rows['raw_tcp'] = {'reached': bool(line), 'via': False, 'direct': bool(line), 'detail': line[:80]}
            else:
                body = _http_get_sync(raw_tcp['host'], int(raw_tcp['port']), seq_hex, timeout=4.0)
                cls, _ = _classify_reply(body, seq_hex)
                rows['raw_tcp'] = {'reached': bool(body), 'via': cls == 'via', 'direct': cls == 'direct',
                                   'detail': body[:80]}
        except OSError as exc:
            rows['raw_tcp'] = {'reached': False, 'via': False, 'direct': False,
                               'detail': f'{type(exc).__name__}: {exc}'[:100]}

    if raw_udp:
        try:
            body = _udp_echo_sync(raw_udp['host'], int(raw_udp['port']), seq_hex, timeout=3.0)
            cls, _ = _classify_reply(body, seq_hex)
            rows['raw_udp'] = {'reached': bool(body), 'via': cls == 'via', 'direct': cls == 'direct',
                               'detail': body[:80]}
        except OSError as exc:
            rows['raw_udp'] = {'reached': False, 'via': False, 'direct': False,
                               'detail': f'{type(exc).__name__}: {exc}'[:100]}

    if raw_dns:
        qname = raw_dns.get('qname') or f'{seq_hex}.{ZONE}'
        try:
            if raw_dns.get('qtype', 16) == 1:
                addrs = _dns_a_sync(raw_dns['host'], int(raw_dns['port']), qname, timeout=3.0)
                rows['raw_dns'] = {'reached': bool(addrs), 'via': False, 'direct': bool(addrs),
                                   'detail': ','.join(addrs)[:80]}
            else:
                txt = _dns_txt_sync(raw_dns['host'], int(raw_dns['port']), qname, timeout=3.0)
                cls, _ = _classify_reply(txt, seq_hex)
                rows['raw_dns'] = {'reached': bool(txt), 'via': cls == 'via', 'direct': cls == 'direct',
                                   'detail': txt[:80]}
        except OSError as exc:
            rows['raw_dns'] = {'reached': False, 'via': False, 'direct': False,
                               'detail': f'{type(exc).__name__}: {exc}'[:100]}

    if sys_dns_name:
        try:
            addrs = _sys_resolve_sync(sys_dns_name, timeout=4.0)
            fake = any(a.startswith('198.18.') for a in addrs)
            rows['system_dns'] = {'reached': bool(addrs), 'via': fake, 'direct': bool(addrs) and not fake,
                                  'detail': ','.join(addrs)[:80]}
        except OSError as exc:
            rows['system_dns'] = {'reached': False, 'via': False, 'direct': False,
                                  'detail': f'{type(exc).__name__}: {exc}'[:100]}

    if raw_ipv6:
        try:
            body = _http_get_sync(raw_ipv6['host'], int(raw_ipv6['port']), seq_hex, timeout=3.0)
            rows['raw_ipv6'] = {'reached': bool(body), 'via': False, 'direct': bool(body), 'detail': body[:80]}
        except OSError as exc:
            rows['raw_ipv6'] = {'reached': False, 'via': False, 'direct': False,
                                'detail': f'{type(exc).__name__}: {exc}'[:100]}

    return {'ok': True, 'rows': rows}


def main():
    worker = None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        cmd = req.get('cmd')
        if cmd == 'ping':
            print(json.dumps({'ok': True, 'pid': _getpid()}), flush=True)
        elif cmd == 'control':
            print(json.dumps(run_control(req)), flush=True)
        elif cmd == 'start_stream':
            if worker is not None:
                worker.stop()
            worker = StreamWorker(req)
            worker.start()
            print(json.dumps({'ok': True}), flush=True)
        elif cmd == 'snapshot':
            print(json.dumps(worker.snapshot() if worker else {'ok': False, 'error': 'no stream'}), flush=True)
        elif cmd == 'stop_stream':
            if worker is not None:
                worker.stop()
                snap = worker.snapshot()
                worker = None
                print(json.dumps(snap), flush=True)
            else:
                print(json.dumps({'ok': True, 'counts': {}, 'sent_seq': 0, 'sent_ticks': 0}), flush=True)
        elif cmd == 'sysproxy_probe':
            print(json.dumps(run_sysproxy_probe(req)), flush=True)
        elif cmd == 'quit':
            if worker is not None:
                worker.stop()
            print(json.dumps({'ok': True}), flush=True)
            return
        else:
            print(json.dumps({'ok': False, 'error': f'unknown cmd {cmd}'}), flush=True)


def _getpid():
    import os
    return os.getpid()


if __name__ == '__main__':
    main()
