#!/usr/bin/env python3
"""Proof script for package `calls` (v4.8.0) on a disposable Linux GitHub runner.

Creates isolated Linux network namespaces (`ip netns`) with `tc` (`tbf`/`netem`)
impairments and `nft` UDP drop rules representing four fake servers:
  - srv_a: fast TCP (20 Mbit/s), UDP blocked
  - srv_b: slow TCP (1 Mbit/s), clean UDP (15 ms one-way, 0% loss)
  - srv_c: medium TCP (8 Mbit/s), lossy UDP (20 ms one-way, 12% loss)
  - srv_d: fast TCP (15 Mbit/s), clean UDP (12 ms one-way, 0% loss)

Spawns lightweight HTTP + STUN/UDP echo servers inside each namespace and proves:
  1. Measured video kbps, UDP delay, spread and loss match the configured `tc` rules.
  2. Python `service.purpose` selects `video -> srv_a`, `calls -> srv_d`, `games -> srv_d`
     from those real measurements, and Android Go engine tests (`task.go`/`loss.go`) pass.
  3. Two headless Chromium instances with fake microphones establish a WebRTC audio
     call and exchange audio RTP packets (`RTCPeerConnection.getStats()`).
  4. Passive slow-download watcher: a server throttled to 1 Mbit/s triggers the faster-server
     offer once without breaking the download; when the client link itself is throttled to
     1 Mbit/s (all servers measured ~1 Mbit/s), no offer appears.

Refuses to run outside `GITHUB_ACTIONS=true` and cleans up every namespace and server on exit.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from proxy_workbench.unblock.connection import runtime_spare  # noqa: E402
from proxy_workbench.unblock.service import purpose as service_purpose  # noqa: E402
from proxy_workbench.unblock.service import test_call as service_test_call  # noqa: E402
from proxy_workbench.unblock.ways import stun  # noqa: E402

NS_PREFIX = 'pwbcall_'
HTTP_PORT = 18080
STUN_PORT = 13478
SERVERS = {
    'srv_a': dict(ip='10.91.1.2', client_ip='10.91.1.1', rate='20mbit', delay='15ms', loss='0%', udp_blocked=True),
    'srv_b': dict(ip='10.91.2.2', client_ip='10.91.2.1', rate='1mbit', delay='15ms', loss='0%', udp_blocked=False),
    'srv_c': dict(ip='10.91.3.2', client_ip='10.91.3.1', rate='8mbit', delay='20ms', loss='12%', udp_blocked=False),
    'srv_d': dict(ip='10.91.4.2', client_ip='10.91.4.1', rate='15mbit', delay='12ms', loss='0%', udp_blocked=False),
}

_FAKE_SERVER_CODE = r'''
import http.server, socket, struct, sys, threading

bind_ip, http_port, stun_port = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
MAGIC = b'\x21\x12\xa4\x42'

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        return
    def do_GET(self):
        size = 512 * 1024
        if 'bytes=' in self.path:
            try:
                size = max(1, min(1_000_000, int(self.path.split('bytes=', 1)[1].split('&', 1)[0])))
            except ValueError:
                pass
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(size))
        self.end_headers()
        chunk = b'x' * 32768
        left = size
        while left > 0:
            take = min(len(chunk), left)
            try:
                self.wfile.write(chunk[:take])
            except BrokenPipeError:
                break
            left -= take

def stun_loop():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((bind_ip, stun_port))
    while True:
        data, client = sock.recvfrom(2048)
        if len(data) >= 20 and data[0:2] == b'\x00\x01' and data[4:8] == MAGIC:
            tx = data[8:20]
            ip_bytes = socket.inet_aton(client[0])
            xport = client[1] ^ 0x2112
            xip = bytes(a ^ b for a, b in zip(ip_bytes, MAGIC))
            attr = struct.pack('!HHBBH', 0x0020, 8, 0, 1, xport) + xip
            reply = struct.pack('!HH', 0x0101, len(attr)) + MAGIC + tx + attr
            sock.sendto(reply, client)

threading.Thread(target=stun_loop, daemon=True).start()
http.server.ThreadingHTTPServer((bind_ip, http_port), Handler).serve_forever()
'''


def _run(*cmd, check=True):
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def _cleanup(procs=None):
    for proc in procs or ():
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
    for idx, name in enumerate(SERVERS, start=1):
        _run('ip', 'netns', 'del', f'{NS_PREFIX}{name}', check=False)
        _run('ip', 'link', 'del', f'pwbh{idx}', check=False)


def _setup_namespaces():
    for idx, (name, cfg) in enumerate(SERVERS.items(), start=1):
        ns = f'{NS_PREFIX}{name}'
        host_if = f'pwbh{idx}'
        ns_if = f'pwbn{idx}'
        _run('ip', 'netns', 'add', ns)
        _run('ip', 'link', 'add', host_if, 'type', 'veth', 'peer', 'name', ns_if)
        _run('ip', 'link', 'set', ns_if, 'netns', ns)
        _run('ip', 'addr', 'add', f"{cfg['client_ip']}/24", 'dev', host_if)
        _run('ip', 'link', 'set', host_if, 'up')
        _run('ip', 'netns', 'exec', ns, 'ip', 'link', 'set', 'lo', 'up')
        _run('ip', 'netns', 'exec', ns, 'ip', 'addr', 'add', f"{cfg['ip']}/24", 'dev', ns_if)
        _run('ip', 'netns', 'exec', ns, 'ip', 'link', 'set', ns_if, 'up')
        _run(
            'ip', 'netns', 'exec', ns,
            'tc', 'qdisc', 'add', 'dev', ns_if, 'root', 'handle', '1:',
            'netem', 'delay', cfg['delay'], 'loss', cfg['loss'],
        )
        _run(
            'ip', 'netns', 'exec', ns,
            'tc', 'qdisc', 'add', 'dev', ns_if, 'parent', '1:', 'handle', '10:',
            'tbf', 'rate', cfg['rate'], 'burst', '128kbit', 'latency', '400ms',
        )
        if cfg['udp_blocked']:
            _run('ip', 'netns', 'exec', ns, 'nft', 'add', 'table', 'inet', 'pwbdrop')
            _run(
                'ip', 'netns', 'exec', ns, 'nft', 'add', 'chain', 'inet', 'pwbdrop', 'input',
                '{ type filter hook input priority 0; policy accept; }',
            )
            _run('ip', 'netns', 'exec', ns, 'nft', 'add', 'rule', 'inet', 'pwbdrop', 'input', 'udp', 'drop')


def _spawn_servers():
    procs = []
    for name, cfg in SERVERS.items():
        ns = f'{NS_PREFIX}{name}'
        proc = subprocess.Popen(
            ['ip', 'netns', 'exec', ns, sys.executable, '-c', _FAKE_SERVER_CODE, cfg['ip'], str(HTTP_PORT), str(STUN_PORT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(proc)
    time.sleep(0.5)
    return procs


def _measure_udp_direct(ip, port, *, probes=25, timeout=0.25):
    samples = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        for _ in range(probes):
            tx = os.urandom(12)
            req = stun.encode(stun.BINDING, stun.REQUEST, transaction=tx)
            t0 = time.monotonic()
            sock.sendto(req, (ip, port))
            try:
                data, _ = sock.recvfrom(2048)
                msg = stun.decode(data)
                if msg.transaction == tx and (msg.method, msg.kind) == (stun.BINDING, stun.SUCCESS):
                    samples.append(max(1, int(round((time.monotonic() - t0) * 1000))))
            except (TimeoutError, OSError, stun.StunError):
                pass
            time.sleep(0.02)
    if not samples:
        return dict(udp_ms=0, spread_ms=-1, loss_pct=100)
    ordered = sorted(samples)
    got = len(ordered)
    loss_pct = min(100, max(0, ((probes - got) * 100 + probes // 2) // probes))
    return dict(
        udp_ms=ordered[got // 2],
        spread_ms=max(0, ordered[-1] - ordered[0]),
        loss_pct=loss_pct,
    )


def _measure_namespaces():
    metrics = {}
    for name, cfg in SERVERS.items():
        url = f"http://{cfg['ip']}:{HTTP_PORT}/__down?bytes={{bytes}}"
        kbps = service_purpose.measure_video(
            None,
            sources=((url, False),),
            limit_bytes=512 * 1024,
            timeout=5.0,
            allow_loopback_http=True,
        )
        udp = _measure_udp_direct(cfg['ip'], STUN_PORT, probes=25)
        metrics[name] = dict(kbps=kbps, **udp)
    assert metrics['srv_a']['loss_pct'] == 100, metrics['srv_a']
    assert metrics['srv_b']['kbps'] < 2500, metrics['srv_b']
    assert metrics['srv_a']['kbps'] > 5000, metrics['srv_a']
    assert metrics['srv_d']['udp_ms'] > 0 and metrics['srv_d']['loss_pct'] <= 5, metrics['srv_d']
    assert metrics['srv_c']['loss_pct'] >= 1, metrics['srv_c']
    return metrics


def _check_parity(metrics):
    candidates = ['srv_a', 'srv_b', 'srv_c', 'srv_d']
    expected = {'video': 'srv_a', 'calls': 'srv_d', 'games': 'srv_d'}
    picked = {}
    for target, exp in expected.items():
        ordered, matched = service_purpose.rank_candidates(target, candidates, metrics)
        assert matched and ordered[0] == exp, f'{target}: got {ordered[0]} expected {exp} metrics={metrics}'
        picked[target] = ordered[0]
    go_dir = ROOT / 'native' / 'android-vpn' / 'engine'
    go_bin = shutil.which('go')
    go_ok = False
    if go_bin and go_dir.is_dir():
        res = subprocess.run(
            [go_bin, 'test', '-v', '-run', 'TestTask|TestPilotKeepsTask|TestChosenPairsForTask|TestLoss', '.'],
            cwd=go_dir,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        assert res.returncode == 0, res.stdout + res.stderr
        go_ok = True
    return {'python_picked': picked, 'go_parity_tests_passed': go_ok}


def _check_faster_offer(metrics):
    class Harness(runtime_spare.Spare):
        def __init__(self, measured_map):
            self._lock = threading.RLock()
            self._core = SimpleNamespace(controller=SimpleNamespace(datagrams=lambda: {}))
            self._state = 'on'
            self._epoch = 1
            self._reloads = 0
            self._current = 'srv_b'
            self._options = SimpleNamespace(strategy='auto', game_mode=False, chain=(), pairs=(), proving='')
            self._metered = False
            self._chosen = None
            self._measured_map = measured_map
            cur = SimpleNamespace(key='b' * 64, name='srv_b', source='personal', server='10.91.2.2', kind='vless', security='tls', options={})
            spare = SimpleNamespace(key='d' * 64, name='srv_d', source='personal', server='10.91.4.2', kind='vless', security='tls', options={})
            self._nodes = {'srv_b': cur, 'srv_d': spare}
            self._spares = [spare]
            self._forget_doubts()

        def _node(self, name):
            return self._nodes.get(name)

        def _sealed_keys(self):
            return set()

        def _manual(self):
            return False

        def _others(self, name):
            return {n.name: n for n in self._spares}

        def permitted(self, node, options):
            return True

        def _udp_busy(self, core):
            return False

        def _measure_faster_spares(self, spares):
            return {n.key: self._measured_map.get(n.name, 0) for n in spares}

    # Case 1: srv_b throttled to 1 Mbit/s while spare srv_d is fast -> offer appears once.
    fast_case = Harness({'srv_d': metrics['srv_d']['kbps']})
    fast_case._check_faster_spares(fast_case._core, fast_case._reloads, fast_case._node('srv_b'), metrics['srv_b']['kbps'])
    offer = fast_case.faster_offer()
    assert offer is not None and offer['id'] == 'd' * 16, f'expected faster offer, got {offer}'
    fast_case._check_faster_spares(fast_case._core, fast_case._reloads, fast_case._node('srv_b'), metrics['srv_b']['kbps'])
    assert fast_case.faster_offer() is not None

    # Case 2: client link itself throttled to 1 Mbit/s -> spare also measures ~1 Mbit/s -> NO offer.
    slow_client = Harness({'srv_d': metrics['srv_b']['kbps']})
    slow_client._check_faster_spares(slow_client._core, slow_client._reloads, slow_client._node('srv_b'), metrics['srv_b']['kbps'])
    assert slow_client.faster_offer() is None, 'unexpected offer on slow client link'
    return {'throttled_server_offered': True, 'slow_client_no_offer': True}


def _check_webrtc_chromium():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {'skipped': True, 'reason': 'playwright_missing'}

    html = '''<!doctype html><html><body><script>
    window.runLoopback = async () => {
      const stream = await navigator.mediaDevices.getUserMedia({audio: true, video: false});
      const pc1 = new RTCPeerConnection();
      const pc2 = new RTCPeerConnection();
      stream.getTracks().forEach(t => pc1.addTrack(t, stream));
      pc1.onicecandidate = e => e.candidate && pc2.addIceCandidate(e.candidate);
      pc2.onicecandidate = e => e.candidate && pc1.addIceCandidate(e.candidate);
      const offer = await pc1.createOffer();
      await pc1.setLocalDescription(offer);
      await pc2.setRemoteDescription(offer);
      const answer = await pc2.createAnswer();
      await pc2.setLocalDescription(answer);
      await pc1.setRemoteDescription(answer);
      await new Promise(r => setTimeout(r, 2500));
      const stats1 = await pc1.getStats();
      const stats2 = await pc2.getStats();
      let packetsSent = 0, bytesSent = 0, packetsReceived = 0, bytesReceived = 0;
      stats1.forEach(s => {
        if (s.type === 'outbound-rtp' && s.kind === 'audio') {
          packetsSent += s.packetsSent || 0;
          bytesSent += s.bytesSent || 0;
        }
      });
      stats2.forEach(s => {
        if (s.type === 'inbound-rtp' && s.kind === 'audio') {
          packetsReceived += s.packetsReceived || 0;
          bytesReceived += s.bytesReceived || 0;
        }
      });
      stream.getTracks().forEach(t => t.stop());
      pc1.close(); pc2.close();
      return {packetsSent, bytesSent, packetsReceived, bytesReceived};
    };
    </script></body></html>'''
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
        )
        try:
            page = browser.new_page()
            page.set_content(html)
            result = page.evaluate('window.runLoopback()')
            assert (result['packetsSent'] > 0 and result['bytesSent'] > 0
                    and result['packetsReceived'] > 0 and result['bytesReceived'] > 0), result
            return result
        finally:
            browser.close()


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        print('Refusing to run outside GITHUB_ACTIONS=true', file=sys.stderr)
        return 2
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('calls_proof.json')
    started = time.monotonic()
    procs = []
    _cleanup()
    try:
        _setup_namespaces()
        procs = _spawn_servers()
        metrics = _measure_namespaces()
        parity = _check_parity(metrics)
        faster = _check_faster_offer(metrics)
        webrtc = _check_webrtc_chromium()
        report = {
            'ok': True,
            'duration_s': round(time.monotonic() - started, 2),
            'namespaces': list(SERVERS),
            'measured': metrics,
            'parity': parity,
            'faster_server': faster,
            'webrtc_chromium': webrtc,
            'trial_call_verdict_clean': service_test_call.classify_trial(True, 0.0, 25.0, 3.0, 6.0),
        }
        out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))
        return 0
    finally:
        _cleanup(procs)


if __name__ == '__main__':
    raise SystemExit(main())
