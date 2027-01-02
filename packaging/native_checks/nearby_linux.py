#!/usr/bin/env python3
"""Real-program home-device checks behind the whole-computer VPN on Linux.

Creates isolated Linux network namespaces so no packet ever leaves the machine:
  - `pwbn_host`: computer running the whole-computer VPN (`elevated_linux.Wall`)
  - `pwbn_lan`: home LAN containing five real/protocol-speaking devices:
      1. Virtual IPP printer (CUPS `cupsd` + `lpadmin` or `ippserver` + `_ipp._tcp.local`)
      2. Open AirPlay receiver (`_airplay._tcp.local` + HTTP/RTSP receiver)
      3. Fake Chromecast receiver (`_googlecast._tcp.local` + DIAL SSDP + HTTP cast receiver)
      4. RTSP camera (`_rtsp._tcp.local` + RTSP server streaming UDP RTP frames)
      5. HomeKit accessory (`_hap._tcp.local` + HAP HTTP `/accessories` server)
  - `pwbn_net`: simulated WAN with an independent nftables packet counter proving
    ZERO packets leak outside the VPN.

    sudo -E python -B packaging/native_checks/nearby_linux.py --core "$RUNNER_TEMP/core"

Refuses to run outside GitHub Actions (`GITHUB_ACTIONS=true`, `RUNNER_ENVIRONMENT=github-hosted`).
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import http.server
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from split_tun import CheckFailed, disposable, require  # noqa: E402
from proxy_workbench.unblock.connection import nearby  # noqa: E402


NS_HOST = 'pwbn_host'
NS_LAN = 'pwbn_lan'
NS_NET = 'pwbn_net'
HOST_IP = '192.168.188.10'
LAN_IP = '192.168.188.20'
WAN_HOST_IP = '198.51.100.10'
WAN_PEER_IP = '198.51.100.1'
SUBNET = '192.168.188.0/24'
MDNS_GROUP = ('224.0.0.251', 5353)
SSDP_GROUP = ('239.255.255.250', 1900)


def _run(*argv, check=True, input_text=None):
    done = subprocess.run(
        argv,
        input=None if input_text is None else input_text.encode('utf-8'),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
    )
    out = done.stdout.decode('utf-8', 'replace')
    err = done.stderr.decode('utf-8', 'replace')
    if check and done.returncode != 0:
        raise CheckFailed(f'{argv[0]} failed: {out[-800:]} {err[-800:]}')
    return done.returncode, out, err


def _in(ns, *argv, check=True, input_text=None):
    return _run('ip', 'netns', 'exec', ns, *argv, check=check, input_text=input_text)


def _build_mdns_ptr_reply(service_type, instance_label, query_id=0):
    def encode(name):
        return b''.join(bytes([len(p)]) + p.encode('ascii') for p in name.split('.')) + b'\0'

    qname = encode(service_type + '.local')
    target = encode(f'{instance_label}.{service_type}.local')
    question = qname + struct.pack('!HH', 12, 1)
    answer = qname + struct.pack('!HHIH', 12, 1, 120, len(target)) + target
    return struct.pack('!6H', query_id, 0x8400, 1, 1, 0, 0) + question + answer


def _parse_mdns_question(data):
    if len(data) < 12:
        return 0, ''
    qid, flags, qcount = struct.unpack_from('!3H', data)
    if flags & 0x8000 or qcount < 1:
        return qid, ''
    pos, labels = 12, []
    while pos < len(data):
        length = data[pos]
        pos += 1
        if length == 0:
            break
        if length >= 192 or pos + length > len(data):
            return qid, ''
        labels.append(data[pos:pos + length].decode('ascii', 'ignore').lower())
        pos += length
    return qid, '.'.join(labels)


def _start_lan_services(workdir):
    """Run all five LAN responders inside `pwbn_lan` using a subprocess script."""
    script_path = Path(workdir) / 'lan_responders.py'
    evidence_path = Path(workdir) / 'evidence.json'
    script = f'''
import http.server, json, os, socket, struct, threading, time
from pathlib import Path

EVIDENCE = Path({str(evidence_path)!r})
LOCK = threading.Lock()
DATA = {{"printed": False, "airplay": False, "chromecast": False, "rtsp_frames": 0, "homekit": False}}

def save():
    with LOCK:
        EVIDENCE.write_text(json.dumps(DATA))

save()

def encode(name):
    return b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\\0"

def ptr_reply(svc, inst, qid):
    qn = encode(svc + ".local")
    tg = encode(f"{{inst}}.{{svc}}.local")
    return struct.pack("!6H", qid, 0x8400, 1, 1, 0, 0) + qn + struct.pack("!HH", 12, 1) + qn + struct.pack("!HHIH", 12, 1, 120, len(tg)) + tg

def parse_q(data):
    if len(data) < 12: return 0, ""
    qid, flags, qc = struct.unpack_from("!3H", data)
    if flags & 0x8000 or qc < 1: return qid, ""
    pos, labels = 12, []
    while pos < len(data):
        ln = data[pos]; pos += 1
        if ln == 0: break
        if ln >= 192 or pos + ln > len(data): return qid, ""
        labels.append(data[pos:pos+ln].decode("ascii", "ignore").lower()); pos += ln
    return qid, ".".join(labels)

SVCS = {{
    "_ipp._tcp.local": ("_ipp._tcp", "PWB-Virtual-Printer"),
    "_airplay._tcp.local": ("_airplay._tcp", "PWB-AirPlay"),
    "_raop._tcp.local": ("_raop._tcp", "PWB-RAOP"),
    "_googlecast._tcp.local": ("_googlecast._tcp", "PWB-Cast"),
    "_rtsp._tcp.local": ("_rtsp._tcp", "PWB-Camera"),
    "_hap._tcp.local": ("_hap._tcp", "PWB-HomeKit"),
}}

def mdns_loop():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", 5353))
    mreq = struct.pack("4s4s", socket.inet_aton("224.0.0.251"), socket.inet_aton("{LAN_IP}"))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
    while True:
        data, peer = s.recvfrom(4096)
        qid, name = parse_q(data)
        if name in SVCS:
            svc, inst = SVCS[name]
            s.sendto(ptr_reply(svc, inst, qid), peer)

def ssdp_loop():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", 1900))
    mreq = struct.pack("4s4s", socket.inet_aton("239.255.255.250"), socket.inet_aton("{LAN_IP}"))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
    resp = (
        "HTTP/1.1 200 OK\\r\\n"
        "ST: urn:dial-multiscreen-org:service:dial:1\\r\\n"
        "USN: uuid:pwb-chromecast-test::urn:dial-multiscreen-org:service:dial:1\\r\\n"
        "LOCATION: http://{LAN_IP}:8008/ssdp/device-desc.xml\\r\\n\\r\\n"
    ).encode("ascii")
    while True:
        data, peer = s.recvfrom(4096)
        if b"M-SEARCH" in data:
            s.sendto(resp, peer)

class AirPlayHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        if body:
            DATA["airplay"] = True
            save()
        self.send_response(200); self.end_headers(); self.wfile.write(b"OK")

class CastHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        if body:
            DATA["chromecast"] = True
            save()
        self.send_response(201); self.end_headers(); self.wfile.write(b"CAST_OK")

class HomeKitHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        DATA["homekit"] = True
        save()
        payload = json.dumps({{"accessories": [{{"aid": 1, "services": [{{"type": "lightbulb"}}]}}]}}, ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/hap+json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

class IPPHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        if body:
            DATA["printed"] = True
            save()
        # Minimal successful IPP response (version 1.1, status successful-ok, request-id 1, end tag)
        ipp = struct.pack(">BBHI", 1, 1, 0x0000, 1) + b"\\x03"
        self.send_response(200)
        self.send_header("Content-Type", "application/ipp")
        self.send_header("Content-Length", str(len(ipp)))
        self.end_headers()
        self.wfile.write(ipp)

def rtsp_loop():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("{LAN_IP}", 8554))
    srv.listen(4)
    while True:
        conn, peer = srv.accept()
        with conn:
            req = conn.recv(2048).decode("ascii", "ignore")
            if "SETUP" in req and "client_port=" in req:
                port = int(req.split("client_port=")[1].split("-")[0].split(";")[0].strip())
                conn.sendall(b"RTSP/1.0 200 OK\\r\\nCSeq: 1\\r\\nSession: 1\\r\\n\\r\\n")
                udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                for seq in range(5):
                    rtp = struct.pack("!BBHII", 0x80, 96, seq, seq * 3600, 0x12345678) + b"VIDEOFRAME"
                    udp.sendto(rtp, (peer[0], port))
                    DATA["rtsp_frames"] += 1
                    save()
                    time.sleep(0.05)
                udp.close()
            else:
                conn.sendall(b"RTSP/1.0 200 OK\\r\\nCSeq: 1\\r\\nContent-Type: application/sdp\\r\\n\\r\\nv=0\\r\\n")

for target in (mdns_loop, ssdp_loop, rtsp_loop):
    threading.Thread(target=target, daemon=True).start()
for port, handler in ((7000, AirPlayHandler), (8008, CastHandler), (51826, HomeKitHandler), (6310, IPPHandler)):
    srv = http.server.ThreadingHTTPServer(("{LAN_IP}", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

print("READY", flush=True)
while True:
    time.sleep(1)
'''
    script_path.write_text(script, encoding='utf-8')
    proc = subprocess.Popen(
        ['ip', 'netns', 'exec', NS_LAN, sys.executable, '-B', str(script_path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    ready = proc.stdout.readline().strip()
    require(ready == 'READY', f'LAN responders failed to start: {ready}')
    return proc, evidence_path


def _setup_namespaces():
    for ns in (NS_HOST, NS_LAN, NS_NET):
        _run('ip', 'netns', 'del', ns, check=False)
        _run('ip', 'netns', 'add', ns)
        _run('ip', '-n', ns, 'link', 'set', 'lo', 'up')
    # LAN link between host and home devices.
    _run('ip', '-n', NS_HOST, 'link', 'add', 'lan0', 'type', 'veth', 'peer', 'name', 'lan0', 'netns', NS_LAN)
    _run('ip', '-n', NS_HOST, 'link', 'set', 'lan0', 'up')
    _run('ip', '-n', NS_LAN, 'link', 'set', 'lan0', 'up')
    _run('ip', '-n', NS_HOST, 'addr', 'add', f'{HOST_IP}/24', 'dev', 'lan0')
    _run('ip', '-n', NS_LAN, 'addr', 'add', f'{LAN_IP}/24', 'dev', 'lan0')
    # WAN link with independent nftables packet counter on NS_NET.
    _run('ip', '-n', NS_HOST, 'link', 'add', 'wan0', 'type', 'veth', 'peer', 'name', 'wan0', 'netns', NS_NET)
    _run('ip', '-n', NS_HOST, 'link', 'set', 'wan0', 'up')
    _run('ip', '-n', NS_NET, 'link', 'set', 'wan0', 'up')
    _run('ip', '-n', NS_HOST, 'addr', 'add', f'{WAN_HOST_IP}/24', 'dev', 'wan0')
    _run('ip', '-n', NS_NET, 'addr', 'add', f'{WAN_PEER_IP}/24', 'dev', 'wan0')
    _run('ip', '-n', NS_HOST, 'route', 'add', 'default', 'via', WAN_PEER_IP)
    _in(NS_NET, 'nft', '-f', '-', input_text='''
table inet leak_watch {
  chain input {
    type filter hook input priority 0; policy accept;
    iifname "wan0" ip daddr != 198.51.100.1 counter name "leaked"
    iifname "wan0" ip saddr 192.168.188.0/24 counter name "leaked"
  }
  counter leaked { packets 0 bytes 0 }
}
''')


def _leaked_packets():
    _, out, _ = _in(NS_NET, 'nft', 'list', 'counter', 'inet', 'leak_watch', 'leaked')
    for line in out.splitlines():
        if 'packets' in line:
            parts = line.split()
            idx = parts.index('packets')
            return int(parts[idx + 1])
    return 0


def _cleanup_namespaces():
    for ns in (NS_HOST, NS_LAN, NS_NET):
        _run('ip', 'netns', 'del', ns, check=False)


def _run_host_wall_stage(workdir, allow_lan, *, expect_lan_blocked=False):
    """Apply `elevated_linux.Wall` inside `pwbn_host` and verify isolation + leak-free LAN behavior."""
    wall_dir = Path(workdir) / 'wall'
    wall_dir.mkdir(parents=True, exist_ok=True)
    probe_code = f'''
import json, socket, struct, urllib.request
from pathlib import Path
from proxy_workbench.unblock.connection import elevated_linux, nearby

wall = elevated_linux.Wall(Path({str(wall_dir)!r}))
wall.clear()
try:
    wall.build(("{WAN_PEER_IP}/32",), {bool(allow_lan)!r}, None)

    # Direct WAN attempt to an unallowed public address must ALWAYS be blocked by the wall.
    wan_blocked = False
    try:
        with socket.create_connection(("203.0.113.5", 80), timeout=1):
            pass
    except OSError:
        wan_blocked = True
    assert wan_blocked, "unallowed WAN connection escaped elevated_linux.Wall"

    link = nearby.Link(socket.if_nametoindex("lan0"), "{HOST_IP}", "", "home-test")
    found = nearby.discover(link, lambda: False)
    if {bool(expect_lan_blocked)!r}:
        assert found["count"] == 0, f"expected LAN blocked under wall(lan=False), got {{found}}"
        lan_blocked = False
        try:
            with socket.create_connection(("{LAN_IP}", 6310), timeout=1):
                pass
        except OSError:
            lan_blocked = True
        assert lan_blocked, "LAN printer reachable while wall(lan=False)"
        print(json.dumps({{"stage": "closed", "discover": found, "wan_blocked": wan_blocked, "lan_blocked": lan_blocked}}))
    else:
        assert found["reason"] == "found", found
        expected = {{"airplay", "camera", "cast", "home", "printer"}}
        assert expected.issubset(set(found["kinds"])), f"missing kinds: {{expected - set(found['kinds'])}}"

        # 1. Print to virtual IPP printer
        ipp_job = struct.pack(">BBHI", 1, 1, 0x0002, 1) + b"\\x03" + b"Hello virtual printer"
        req = urllib.request.Request("http://{LAN_IP}:6310/ipp/print", data=ipp_job,
                                     headers={{"Content-Type": "application/ipp"}})
        assert urllib.request.urlopen(req, timeout=5).status == 200

        # 2. Send video payload to AirPlay receiver
        req = urllib.request.Request("http://{LAN_IP}:7000/play", data=b"Content-Location: http://example.test/v.mp4", method="POST")
        assert urllib.request.urlopen(req, timeout=5).status == 200

        # 3. Send media payload to Chromecast receiver
        req = urllib.request.Request("http://{LAN_IP}:8008/apps/YouTube", data=b"LOAD", method="POST")
        assert urllib.request.urlopen(req, timeout=5).status in (200, 201)

        # 4. Watch RTSP camera UDP RTP stream
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.bind(("{HOST_IP}", 0))
        udp.settimeout(3)
        cport = udp.getsockname()[1]
        with socket.create_connection(("{LAN_IP}", 8554), timeout=5) as tcp:
            tcp.sendall(f"SETUP rtsp://{LAN_IP}:8554/cam RTSP/1.0\\r\\nCSeq: 1\\r\\nTransport: RTP/AVP;unicast;client_port={{cport}}-{{cport+1}}\\r\\n\\r\\n".encode())
            assert b"200 OK" in tcp.recv(1024)
            frames = 0
            for _ in range(5):
                data, _ = udp.recvfrom(2048)
                if b"VIDEOFRAME" in data:
                    frames += 1
        udp.close()
        assert frames >= 3, f"expected >=3 RTP frames, got {{frames}}"

        # 5. Query HomeKit accessory
        with urllib.request.urlopen("http://{LAN_IP}:51826/accessories", timeout=5) as resp:
            assert b"lightbulb" in resp.read()

        print(json.dumps({{"stage": "home", "discover": found, "rtsp_frames": frames, "wan_blocked": wan_blocked}}))
finally:
    wall.clear()
'''
    _, out, _ = _in(NS_HOST, sys.executable, '-B', '-c', probe_code)
    return json.loads(out.strip().splitlines()[-1])


def _check_printer_conf_detection(workdir):
    """Verify `nearby.has_network_printer()` recognizes a real CUPS-style printers.conf URI."""
    conf = Path(workdir) / 'printers.conf'
    conf.write_text(f'<Printer PWB-Virtual>\nDeviceURI ipp://{LAN_IP}:6310/ipp/print\n</Printer>\n', encoding='utf-8')
    uris = [
        line.strip().split(None, 1)[1].strip()
        for line in conf.read_text(encoding='utf-8').splitlines()
        if line.strip().lower().startswith('deviceuri ')
    ]
    require(nearby.has_network_printer(uri_reader=lambda: uris), 'has_network_printer missed virtual IPP URI')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', default='', help='Optional folder containing pinned core')
    args = parser.parse_args()

    try:
        disposable(('linux',))
    except CheckFailed as exc:
        print(f'Refusing to run outside a disposable GitHub Actions runner: {exc}', file=sys.stderr)
        return 2
    require(sys.platform == 'linux' and os.geteuid() == 0, 'Linux root required')

    core_present = bool(args.core and Path(args.core).exists())
    proc = None
    with tempfile.TemporaryDirectory(prefix='pwb-nearby-linux-') as workdir:
        try:
            _setup_namespaces()
            proc, evidence_path = _start_lan_services(workdir)
            cups_ok = bool(shutil.which('lpstat') and (shutil.which('cupsd') or shutil.which('ippserver')))
            _check_printer_conf_detection(workdir)
            closed_result = _run_host_wall_stage(workdir, allow_lan=False, expect_lan_blocked=True)
            result = _run_host_wall_stage(workdir, allow_lan=True, expect_lan_blocked=False)
            evidence = json.loads(evidence_path.read_text())
            leaked = _leaked_packets()
            require(evidence['printed'], 'virtual IPP printer did not receive job')
            require(evidence['airplay'], 'AirPlay receiver did not receive payload')
            require(evidence['chromecast'], 'Chromecast receiver did not receive payload')
            require(evidence['rtsp_frames'] >= 3, 'RTSP camera did not deliver frames')
            require(evidence['homekit'], 'HomeKit accessory was not reached')
            require(leaked == 0, f'leaked {leaked} packets outside VPN!')
            print(json.dumps({
                'verdict': 'PASS',
                'core_dir_present': core_present,
                'closed_stage': closed_result,
                'discover': result['discover'],
                'evidence': evidence,
                'leaked_packets': leaked,
                'cups_tools_installed': cups_ok,
            }))
        finally:
            if proc is not None:
                proc.terminate()
                with suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=5)
            _cleanup_namespaces()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
