"""Offline Docker acceptance test for the home-network gateway.

Runs with ZERO internet: both Docker networks are created with `--internal`.
Packet counts are recorded directly on `outside-server` (never trusting logs).

Enable on Linux with Docker and a pinned Mihomo archive:
    PWB_GATEWAY_DOCKER=1 PWB_GATEWAY_IMAGE=proxy-workbench:ci \
      PWB_MIHOMO_ARCHIVE=/path/to/mihomo-linux-amd64-v1.19.35.gz \
      python3 -m unittest -v tests.vpn.test_container_gateway_docker
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
HOME_SUBNET = '10.88.0.0/24'
OUTSIDE_SUBNET = '198.51.100.0/24'
GW_HOME_IP = '10.88.0.2'
GW_OUT_IP = '198.51.100.2'
CONSOLE_IP = '10.88.0.50'
BLOCKED_IP = '10.88.0.60'
DIRECT_IP = '10.88.0.70'
TV_IP = '10.88.0.80'            # goes directly, but only while no server works
KID_IP = '10.88.0.90'           # in kids mode
#: The only site on the list of the test. Every name below echo.test leads to the outside server.
ADULT = 'adult.echo.test'
#: `profile.INSIDE` and its name. Written out: the computer that runs this has none of the libraries of the program.
INSIDE, INSIDE_NAME = '198.18.0.1', 'workbench-vpn.home.arpa'
OUTSIDE_IP = '198.51.100.10'
TARGET_IP = '203.0.113.10'
EXIT1_IP = '198.51.100.21'
EXIT2_IP = '198.51.100.22'
SS_PORT = 8388
TCP_ECHO_PORT = 7001
UDP_ECHO_PORT = 7002
DNS_PORT = 53
#: DNS over HTTP, which keeps its connection open like DNS over HTTPS, the kind that people have. Only the certificate is missing.
DOH_PORT = 8053
HTTP_PORT = 80


# -- pure-Python netlink helpers (no `ip` binary in python:3.12-slim) ---------

def _rtattr(kind: int, payload: bytes) -> bytes:
    raw = struct.pack('=HH', 4 + len(payload), kind) + payload
    return raw + bytes(-len(raw) % 4)


def pack_default_route(gateway_ip: str, table: int = 254) -> bytes:
    """Pack an RTM_NEWROUTE netlink message for 0.0.0.0/0 via `gateway_ip`."""
    gw = ipaddress.IPv4Address(gateway_ip).packed
    rtmsg = struct.pack('=BBBBBBBBI', socket.AF_INET, 0, 0, 0, table, 3, 0, 1, 0)
    attrs = _rtattr(5, gw)  # RTA_GATEWAY
    body = rtmsg + attrs
    # RTM_NEWROUTE = 24; NLM_F_REQUEST | NLM_F_ACK | NLM_F_REPLACE | NLM_F_CREATE
    return struct.pack('=IHHII', 16 + len(body), 24, 0x01 | 0x04 | 0x100 | 0x400, 1, 0) + body


def pack_loopback_addr(ipv4: str, prefixlen: int = 32, ifindex: int = 1) -> bytes:
    """Pack an RTM_NEWADDR netlink message assigning `ipv4/prefixlen` to loopback."""
    addr = ipaddress.IPv4Address(ipv4).packed
    ifaddrmsg = struct.pack('=BBBBI', socket.AF_INET, prefixlen, 0, 0, ifindex)
    attrs = _rtattr(2, addr) + _rtattr(1, addr)  # IFA_LOCAL, IFA_ADDRESS
    body = ifaddrmsg + attrs
    # RTM_NEWADDR = 20; NLM_F_REQUEST | NLM_F_ACK | NLM_F_REPLACE | NLM_F_CREATE
    return struct.pack('=IHHII', 16 + len(body), 20, 0x01 | 0x04 | 0x100 | 0x400, 2, 0) + body


_OUTSIDE_SERVER_SCRIPT = r'''
import base64, collections, http.server, json, os, socket, socketserver, struct, threading

TARGET = os.environ["TARGET_IP"]
COUNTERS_FILE = "/tmp/counters.json"
lock = threading.Lock()
counts = {"tcp": collections.Counter(), "udp": collections.Counter(), "dns": collections.Counter()}

def save():
    # One writer at a time: two of them took the file from each other, and the second question stayed without an answer.
    tmp = COUNTERS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: dict(v) for k, v in counts.items()}, f)
    os.replace(tmp, COUNTERS_FILE)

def bump(kind, ip):
    with lock:
        counts[kind][ip] += 1
        save()

def nl_send(msg):
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0) as s:
        s.bind((0, 0))
        s.send(msg)
        resp = s.recv(4096)
        code = struct.unpack_from("=i", resp, 16)[0]
        if code not in (0, -17):  # 0 or EEXIST
            raise OSError(-code, os.strerror(-code))

def rtattr(kind, payload):
    raw = struct.pack("=HH", 4 + len(payload), kind) + payload
    return raw + bytes(-len(raw) % 4)

addr = socket.inet_aton(TARGET)
ifindex = socket.if_nametoindex("lo")
ifaddrmsg = struct.pack("=BBBBI", socket.AF_INET, 32, 0, 0, ifindex)
body = ifaddrmsg + rtattr(2, addr) + rtattr(1, addr)
nl_send(struct.pack("=IHHII", 16 + len(body), 20, 0x01 | 0x04 | 0x100 | 0x400, 2, 0) + body)
save()

class TcpEcho(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

class TcpEchoHandler(socketserver.BaseRequestHandler):
    def handle(self):
        bump("tcp", self.client_address[0])
        data = self.request.recv(1024)
        if data:
            self.request.sendall(data)

class Http204Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def do_GET(self):
        if self.path.startswith("/generate_204"):
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()
    do_HEAD = do_GET        # The core measures a server with HEAD.

def answer(data, ip):
    if len(data) < 12:
        return b""
    tid = data[:2]
    idx = 12
    while idx < len(data) and data[idx] != 0:
        idx += 1 + data[idx]
    qend = min(len(data), idx + 5)
    question = data[12:qend]
    # Only the questions of the devices of this test count, not one of the gateway itself while it looks for a server.
    if b"\x04echo\x04test\x00" in question.lower():
        bump("dns", ip)
    # Standard response, recursion available, 1 answer (A TARGET, TTL 0 so the core does not cache it)
    # Only a question about IPv4 has an answer. With the same address twice the core opens two connections at once.
    known = question[-4:-2] == b"\x00\x01"
    header = tid + b"\x81\x80" + b"\x00\x01" + (b"\x00\x01" if known else b"\x00\x00") + b"\x00\x00\x00\x00"
    record = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x00\x00\x04" + socket.inet_aton(TARGET) if known else b""
    return header + question + record

class DohHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"       # One connection for many questions.
    def log_message(self, *_):
        pass
    def do_GET(self):
        text = self.path.partition("dns=")[2]
        body = answer(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)), self.client_address[0])
        self.send_response(200)
        self.send_header("Content-Type", "application/dns-message")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def udp_echo():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((TARGET, 7002))
        while True:
            data, src = s.recvfrom(2048)
            bump("udp", src[0])
            s.sendto(data, src)

def dns_server():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((TARGET, 53))
        while True:
            data, src = s.recvfrom(2048)
            s.sendto(answer(data, src[0]), src)

# That of HTTPServer asks the network for the name of this computer, and here nobody answers.
http.server.HTTPServer.server_bind = socketserver.TCPServer.server_bind
tcp = TcpEcho((TARGET, 7001), TcpEchoHandler)
httpd = http.server.ThreadingHTTPServer((TARGET, 80), Http204Handler)
doh = http.server.ThreadingHTTPServer((TARGET, 8053), DohHandler)
for fn in (tcp.serve_forever, httpd.serve_forever, doh.serve_forever, udp_echo, dns_server):
    threading.Thread(target=fn, daemon=True).start()

threading.Event().wait()
'''

_ROUTE_EXEC_SCRIPT = r'''
import os, socket, struct, sys

gw_ip = sys.argv[1]
cmd = sys.argv[2:]
gw = socket.inet_aton(gw_ip)
rtmsg = struct.pack("=BBBBBBBBI", socket.AF_INET, 0, 0, 0, 254, 3, 0, 1, 0)
attr = struct.pack("=HH", 8, 5) + gw
body = rtmsg + attr
msg = struct.pack("=IHHII", 16 + len(body), 24, 0x01 | 0x04 | 0x100 | 0x400, 1, 0) + body
with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0) as s:
    s.bind((0, 0))
    s.send(msg)
    resp = s.recv(4096)
    code = struct.unpack_from("=i", resp, 16)[0]
    if code not in (0, -17):
        raise OSError(-code, os.strerror(-code))
os.execvp(cmd[0], cmd)
'''

_CORE_SCRIPT = r'''
import pathlib
from proxy_workbench.vpn import distribution

data = pathlib.Path("/app/gateway")
distribution.install(data, archive=pathlib.Path("/core.gz"))
assert distribution.status(data)["ok"]
# The list for kids mode comes from the internet, and here is none. A fresh one is not asked for again.
(data / "unblock").mkdir(mode=0o700, exist_ok=True)
(data / "unblock" / "kids.txt").write_text("+.adult.echo.test\n", encoding="ascii")
'''

_NETWORK_SCRIPT = r'''
import os, pathlib, socket

print("interfaces", socket.if_nameindex(), "no programs in /tmp:", bool(os.statvfs("/tmp").f_flag & os.ST_NOEXEC))
for name in ("route", "fib_trie"):
    print(name, pathlib.Path("/proc/net", name).read_text()[:2500], sep="\n")
for name in ("ip_forward", "conf/all/rp_filter", "conf/eth0/rp_filter"):
    print(name, pathlib.Path("/proc/sys/net/ipv4", name).read_text().strip())
'''

_GATEWAY_SCRIPT = r'''
# The same program. Only its core writes down what it does: a failure on a computer of GitHub would say nothing else.
# And the resolver of the test is asked without a certificate, because nobody here could sign one.
import os, runpy, subprocess
from proxy_workbench.unblock.nodes import profile

start, build = subprocess.Popen, profile.build

def popen(command, *args, **options):
    if isinstance(command, list) and "-d" in command and command[-2:] == ["-f", "-"]:
        options.update(stdout=open("/tmp/core.log", "ab"), stderr=subprocess.STDOUT)
    return start(command, *args, **options)

def document(*args, **options):
    config = build(*args, **options)
    for name, value in config["dns"].items():
        if isinstance(value, list):
            config["dns"][name] = [item.replace("https://" + os.environ["TARGET_IP"], "http://" + os.environ["TARGET_IP"]) for item in value]
    return dict(config, **{"log-level": "debug"})

subprocess.Popen = popen
profile.build = document
runpy.run_module("proxy_workbench.container_vpn", run_name="__main__")
'''

_CORE_LOG_SCRIPT = r'''
lines = open("/tmp/core.log", encoding="utf-8", errors="replace").read().splitlines()
print(len(lines), "lines")
told = [line for line in lines if any(word in line for word in ("level=error", "level=warning", "level=fatal", "10.88.0.70", "echo.test"))]
print("\n".join([*lines[:30], "...", *told[-60:], "...", *lines[-25:]]))
'''

_REACH_SCRIPT = r'''
import socket, sys

for place in sys.argv[1:]:
    host, _, port = place.partition(":")
    try:
        socket.create_connection((host, int(port)), 3).close()
        print(place, "open")
    except OSError as error:
        print(place, type(error).__name__, error.errno)
'''

_CLIENT_PROBE_SCRIPT = r'''
import json, os, socket, struct, sys, time

mode, target, dns_ip = sys.argv[1], sys.argv[2], sys.argv[3]
timeout = float(sys.argv[4]) if len(sys.argv) > 4 else 4.0

def tcp_ok():
    with socket.create_connection((target, 7001), timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall(b"ping-tcp")
        return s.recv(64) == b"ping-tcp"

def udp_ok():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.sendto(b"ping-udp", (target, 7002))
        return s.recvfrom(64)[0] == b"ping-udp"

def dns_ok(name=os.urandom(4).hex() + ".echo.test", wanted=target):
    tid = os.urandom(2)
    q = tid + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + b"".join(
        bytes([len(part)]) + part.encode("ascii") for part in name.split(".")) + b"\x00\x00\x01\x00\x01"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.sendto(q, (dns_ip, 53))
        data = s.recvfrom(512)[0]
        return data[:2] == tid and data[-4:] == socket.inet_aton(wanted)

def site_ok(name):
    with socket.create_connection((target, 80), timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall(b"GET /generate_204 HTTP/1.1\r\nHost: " + name.encode("ascii") + b"\r\nConnection: close\r\n\r\n")
        return b" 204 " in s.recv(256)

# "site=NAME" opens that site, "name=NAME=ADDRESS" asks where the name leads.
mode, *more = mode.split("=")
fn = {"tcp": tcp_ok, "udp": udp_ok, "dns": dns_ok, "name": dns_ok, "site": site_ok}[mode]
try:
    ok = bool(fn(*more))
except OSError:
    ok = False
print(json.dumps({"ok": ok}))
'''


_PAGE_SCRIPT = r'''
import http.client, json, re, sys

gateway, inside, name = sys.argv[1:4]

def get(address, path, host):
    connection = http.client.HTTPConnection(address, 80, timeout=5)
    connection.request("GET", path, headers={"Host": host})
    reply = connection.getresponse()
    return [reply.status, reply.read().decode("utf-8", "replace")]

try:
    first = get(gateway, "/", gateway)
    named = re.findall(r'<img src="http://([^/"]+)([^"]+)"', first[1])     # As a browser does. Both are on the inner address.
    assert [host for host, _ in named] == [inside, name], named
    pictures = [get(inside, path, host)[0] for host, path in named]
    print(json.dumps({"first": first, "pictures": pictures, "then": get(gateway, "/", gateway)}))
except OSError as error:
    print(json.dumps({"error": type(error).__name__}))
'''


def _run(cmd, *, timeout=60, check=True, env=None):
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    if check and res.returncode != 0:
        raise AssertionError(f'Command failed ({res.returncode}): {cmd}\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}')
    return res


class NetlinkHelperTests(unittest.TestCase):
    """Non-Docker unit checks for the pure-Python netlink message packers."""

    def test_default_route_packet_layout(self):
        pkt = pack_default_route(OUTSIDE_IP)
        nlmsg_len, nlmsg_type, nlmsg_flags, seq, pid = struct.unpack_from('=IHHII', pkt, 0)
        self.assertEqual(nlmsg_len, len(pkt))
        self.assertEqual(nlmsg_type, 24)
        self.assertEqual(nlmsg_flags, 0x01 | 0x04 | 0x100 | 0x400)
        self.assertEqual((seq, pid), (1, 0))
        family, dst_len, _, _, table, _, _, rtype, _ = struct.unpack_from('=BBBBBBBBI', pkt, 16)
        self.assertEqual((family, dst_len, table, rtype), (socket.AF_INET, 0, 254, 1))
        self.assertEqual(pkt[-4:], socket.inet_aton(OUTSIDE_IP))

    def test_loopback_addr_packet_layout(self):
        pkt = pack_loopback_addr(TARGET_IP)
        nlmsg_len, nlmsg_type, nlmsg_flags, _, _ = struct.unpack_from('=IHHII', pkt, 0)
        self.assertEqual(nlmsg_len, len(pkt))
        self.assertEqual(nlmsg_type, 20)
        self.assertTrue(nlmsg_flags & 0x400)
        family, prefixlen, _, scope, ifindex = struct.unpack_from('=BBBBI', pkt, 16)
        self.assertEqual((family, prefixlen, scope, ifindex), (socket.AF_INET, 32, 0, 1))
        self.assertEqual(pkt[-4:], socket.inet_aton(TARGET_IP))

    def test_dns_probe_no_cache_and_send_redirects_disabled(self):
        self.assertIn(r'b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x00\x00\x04"', _OUTSIDE_SERVER_SCRIPT)
        self.assertNotIn(r'\x00\x00\x00\x3c', _OUTSIDE_SERVER_SCRIPT)
        self.assertIn('os.urandom(4).hex()', _CLIENT_PROBE_SCRIPT)
        for script in (_OUTSIDE_SERVER_SCRIPT, _CORE_SCRIPT, _GATEWAY_SCRIPT, _CLIENT_PROBE_SCRIPT, _PAGE_SCRIPT):
            compile(script, 'script', 'exec')       # A typo would otherwise be found only by a computer of GitHub.
        source = Path(__file__).read_text(encoding='utf-8')
        self.assertIn('net.ipv4.conf.all.send_redirects=0', source)
        self.assertIn('net.ipv4.conf.default.send_redirects=0', source)


@unittest.skipUnless(
    os.environ.get('PWB_GATEWAY_DOCKER') == '1' and shutil.which('docker'),
    'requires PWB_GATEWAY_DOCKER=1 and Docker on Linux',
)
class GatewayDockerAcceptance(unittest.TestCase):
    def setUp(self):
        self.image = os.environ.get('PWB_GATEWAY_IMAGE', 'proxy-workbench:ci')
        self.suffix = secrets.token_hex(4)
        self.home_net = f'pwb-gw-home-{self.suffix}'
        self.out_net = f'pwb-gw-out-{self.suffix}'
        self.volume = f'pwb-gw-data-{self.suffix}'
        self._passed = False
        self.names = {
            key: f'pwb-gw-{key}-{self.suffix}'
            for key in ('outside', 'exit1', 'exit2', 'gateway', 'console', 'blocked', 'direct', 'tv', 'kid')
        }
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pwb-gw-test-')))
        self.addCleanup(self._cleanup)
        self._prepare_mihomo()
        self.password = secrets.token_urlsafe(16)
        # A volume like in compose.gateway.yml: the container has no right to read the files of another user. The program
        # installs the core itself, from the archive in place of a download.
        _run([
            'docker', 'run', '--rm', '--user', '0:0', '--network', 'none',
            '-v', f'{self.volume}:/app/gateway', '-v', f'{self.archive}:/core.gz:ro',
            '--entrypoint', 'python', self.image, '-c', _CORE_SCRIPT,
        ])

    def _cleanup(self):
        if not self._passed:
            self._report()
        for name in reversed(list(self.names.values())):
            _run(['docker', 'rm', '-f', name], check=False, timeout=30)
        _run(['docker', 'volume', 'rm', '-f', self.volume], check=False, timeout=30)
        for net in (self.home_net, self.out_net):
            _run(['docker', 'network', 'rm', net], check=False, timeout=30)

    def _report(self):
        """What the containers saw, for a failure on a computer that nobody can look at. No key is among it."""
        for key, name in self.names.items():
            state = _run(['docker', 'inspect', '--format', '{{.State.Status}} {{.State.ExitCode}}', name], check=False)
            logs = _run(['docker', 'logs', '--tail', '60', name], check=False)
            print(f'\n--- {key}: {state.stdout.strip() or "absent"}', logs.stdout, logs.stderr, sep='\n', flush=True)
        status = _run(['docker', 'exec', self.names['gateway'], 'python', '-m', 'proxy_workbench', 'unblock', 'status', '--json'],
                      check=False)
        print('\n--- the program in the gateway', status.stdout[:6000], status.stderr[:1000], sep='\n', flush=True)
        seen = _run(['docker', 'exec', self.names['gateway'], 'python', '-m', 'proxy_workbench.vpn.container', 'devices'], check=False)
        print('\n--- the devices', seen.stdout, seen.stderr[:1000], sep='\n', flush=True)
        core = _run(['docker', 'exec', self.names['gateway'], 'python', '-c', _CORE_LOG_SCRIPT], check=False)
        print('\n--- the core in the gateway', core.stdout[-16000:], core.stderr[-600:], sep='\n', flush=True)
        print('\n--- counted outside', _run(['docker', 'exec', self.names['outside'], 'cat', '/tmp/counters.json'], check=False).stdout, flush=True)
        for key in ('exit1', 'exit2', 'gateway', 'console'):
            print(f'\n--- {key} reaches', self._reaches(key), sep='\n', flush=True)
        for key in ('gateway', 'console'):
            res = _run(['docker', 'exec', self.names[key], 'python', '-c', _NETWORK_SCRIPT], check=False)
            print(f'\n--- network of {key}', res.stdout, res.stderr, sep='\n', flush=True)

    def _reaches(self, key):
        places = [f'{TARGET_IP}:{TCP_ECHO_PORT}', f'{TARGET_IP}:{HTTP_PORT}']
        if key == 'gateway':
            places += [f'{EXIT1_IP}:{SS_PORT}', f'{EXIT2_IP}:{SS_PORT}']
        return _run(['docker', 'exec', self.names[key], 'python', '-c', _REACH_SCRIPT, *places], check=False).stdout.strip()

    def _prepare_mihomo(self):
        archive = os.environ.get('PWB_MIHOMO_ARCHIVE')
        if not archive:
            raise AssertionError('Set PWB_MIHOMO_ARCHIVE to the pinned Mihomo .gz archive')
        manifest = json.loads((ROOT / 'proxy_workbench/vpn-cores.json').read_text(encoding='utf-8'))
        arch = _run(['docker', 'image', 'inspect', '--format', '{{.Architecture}}', self.image]).stdout.strip()
        target = f'linux-{arch}'
        pin = manifest['targets'][target]
        raw = Path(archive).read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin['archive_sha256']:
            raise AssertionError(f'Mihomo archive SHA-256 mismatch for {target}')
        binary = gzip.decompress(raw)
        if hashlib.sha256(binary).hexdigest() != pin['sha256']:
            raise AssertionError(f'Mihomo binary SHA-256 mismatch for {target}')
        self.archive = Path(archive).resolve()
        self.mihomo_bin = self.tmp / 'mihomo'
        self.mihomo_bin.write_bytes(binary)
        self.mihomo_bin.chmod(0o755)

    def _write_exit_config(self, label: str) -> Path:
        path = self.tmp / f'{label}.json'
        config = {
            'mode': 'rule',
            'log-level': 'silent',
            'ipv6': False,
            'allow-lan': False,
            'listeners': [{
                'name': 'ss-in',
                'type': 'shadowsocks',
                'listen': '0.0.0.0',
                'port': SS_PORT,
                'cipher': 'aes-128-gcm',
                'password': self.password,
                'udp': True,
            }],
            'rules': ['MATCH,DIRECT'],
            # After a lookup the gateway sends the name and not the address, and a real exit finds it out. No question to the
            # name server here: those are counted outside.
            'hosts': {'+.echo.test': TARGET_IP},
        }
        path.write_text(json.dumps(config), encoding='utf-8')
        path.chmod(0o644)               # Root without its capabilities reads only what everybody may read.
        return path

    def _counters(self) -> dict[str, dict[str, int]]:
        res = _run(['docker', 'exec', self.names['outside'], 'cat', '/tmp/counters.json'])
        return json.loads(res.stdout)

    def _probe(self, container: str, mode: str, timeout: float = 4.0) -> bool:
        res = _run([
            'docker', 'exec', self.names[container], 'python', '-c', _CLIENT_PROBE_SCRIPT,
            mode, TARGET_IP, GW_HOME_IP, str(timeout),
        ], timeout=int(timeout) + 15)
        return bool(json.loads(res.stdout)['ok'])

    def _start_topology(self):
        # Zero internet: both networks are --internal.
        _run(['docker', 'network', 'create', '--internal', '--subnet', HOME_SUBNET, self.home_net])
        _run(['docker', 'network', 'create', '--internal', '--subnet', OUTSIDE_SUBNET, self.out_net])

        _run([
            'docker', 'run', '-d', '--name', self.names['outside'],
            '--network', self.out_net, '--ip', OUTSIDE_IP,
            '--user', '0:0', '--cap-drop', 'ALL', '--cap-add', 'NET_ADMIN',
            '-e', f'TARGET_IP={TARGET_IP}',
            '--entrypoint', 'python', self.image, '-c', _OUTSIDE_SERVER_SCRIPT,
        ])
        for _ in range(30):
            if _run(['docker', 'exec', self.names['outside'], 'test', '-f', '/tmp/counters.json'], check=False).returncode == 0:
                break
            time.sleep(0.2)
        else:
            raise AssertionError('outside-server did not initialize counters')

        for key, ip in (('exit1', EXIT1_IP), ('exit2', EXIT2_IP)):
            cfg = self._write_exit_config(key)
            _run([
                'docker', 'run', '-d', '--name', self.names[key],
                '--network', self.out_net, '--ip', ip,
                '--user', '0:0', '--cap-drop', 'ALL', '--cap-add', 'NET_ADMIN',
                '-v', f'{self.mihomo_bin}:/mihomo:ro',
                '-v', f'{cfg}:/config.json:ro',
                '--entrypoint', 'python', self.image, '-c', _ROUTE_EXEC_SCRIPT,
                OUTSIDE_IP, '/mihomo', '-d', '/tmp', '-f', '/config.json',
            ])

        # First the arrangement itself: else a failure of the test network looks like one of the gateway.
        for key in ('exit1', 'exit2'):
            self.assertEqual(self._reaches(key).count(' open'), 2, f'{key} does not reach the outside server')

        auth = base64.urlsafe_b64encode(f'aes-128-gcm:{self.password}'.encode()).decode().rstrip('=')
        ss_keys = f'ss://{auth}@{EXIT1_IP}:{SS_PORT}#Exit1\nss://{auth}@{EXIT2_IP}:{SS_PORT}#Exit2'
        _run([
            'docker', 'create', '--name', self.names['gateway'],
            '--network', self.home_net, '--ip', GW_HOME_IP,
            '--user', '0:0', '--read-only',
            '--cap-drop', 'ALL', '--cap-add', 'NET_ADMIN',
            '--device', '/dev/net/tun:/dev/net/tun',
            '--security-opt', 'no-new-privileges:true',
            '--sysctl', 'net.ipv4.ip_forward=1',
            '--sysctl', 'net.ipv4.ip_unprivileged_port_start=53',
            '--sysctl', 'net.ipv4.conf.all.send_redirects=0',
            '--sysctl', 'net.ipv4.conf.default.send_redirects=0',
            '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m',
            '-v', f'{self.volume}:/app/gateway',
            '-e', 'PROXY_WORKBENCH_DATA=/app/gateway',
            '-e', 'PW_VPN_MODE=gateway',
            '-e', f'PW_NET_ADDRESS={GW_HOME_IP}',
            '-e', f'PW_NET_SUBNET={HOME_SUBNET}',
            '-e', 'PW_NET_ROUTER=10.88.0.1',
            '-e', f'PW_VPN_KEY={ss_keys}',
            '-e', f'PW_VPN_DEVICES={CONSOLE_IP}',
            '-e', f'PW_VPN_DIRECT_DEVICES={DIRECT_IP}',
            '-e', f'PW_VPN_DIRECT_WHEN_DOWN={TV_IP}',
            '-e', f'PW_VPN_KIDS={KID_IP}',
            '-e', f'PW_VPN_DNS=https://{TARGET_IP}:{DOH_PORT}/dns-query',
            '-e', f'TARGET_IP={TARGET_IP}',
            '-e', f'PW_VPN_TEST_URL=http://{TARGET_IP}:{HTTP_PORT}/generate_204',
            '-e', 'PW_VPN_WHEN_DOWN=closed',
            '-e', 'PROXY_WORKBENCH_LANG=en',
            '--entrypoint', 'python', self.image, '-c', _ROUTE_EXEC_SCRIPT,
            OUTSIDE_IP, 'python', '-c', _GATEWAY_SCRIPT,
        ])
        _run(['docker', 'network', 'connect', '--ip', GW_OUT_IP, self.out_net, self.names['gateway']])
        _run(['docker', 'start', self.names['gateway']])

        for key, ip in (('console', CONSOLE_IP), ('blocked', BLOCKED_IP), ('direct', DIRECT_IP), ('tv', TV_IP), ('kid', KID_IP)):
            _run([
                'docker', 'run', '-d', '--name', self.names[key],
                '--network', self.home_net, '--ip', ip,
                '--user', '0:0', '--cap-drop', 'ALL', '--cap-add', 'NET_ADMIN',
                '--entrypoint', 'python', self.image, '-c', _ROUTE_EXEC_SCRIPT,
                GW_HOME_IP, 'python', '-c', 'import threading; threading.Event().wait()',
            ])

    def _devices(self) -> dict[str, list[str]]:
        """What `devices` prints: {address: [through the VPN, directly, refused, ...]}, with '-' for never."""
        text = _run(['docker', 'exec', self.names['gateway'], 'python', '-m', 'proxy_workbench.vpn.container', 'devices']).stdout
        print(text, flush=True)
        rows = [re.split(r'\s{3,}', line.strip()) for line in text.splitlines()]
        return {row[0]: row[1:] for row in rows if re.fullmatch(r'[\d.]+', row[0])}

    def _page(self, container: str) -> dict:
        return json.loads(_run(['docker', 'exec', self.names[container], 'python', '-c', _PAGE_SCRIPT,
                                GW_HOME_IP, INSIDE, INSIDE_NAME]).stdout)

    def _until_open(self, container: str, seconds: float) -> bool:
        """Whether TCP, UDP and names all work for this device within that time."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if all(self._probe(container, mode, timeout=2.5) for mode in ('tcp', 'udp', 'dns')):
                return True
            time.sleep(0.5)
        return False

    def _wait_healthy(self, timeout: float = 90.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            res = _run(['docker', 'exec', self.names['gateway'], 'python', '-m', 'proxy_workbench.container_health', 'vpn'],
                       check=False, timeout=15)
            if res.returncode == 0:
                return
            time.sleep(0.5)
        raise AssertionError(f'gateway did not become healthy in {timeout}s')

    def test_gateway_routes_failover_fail_closed_and_steps(self):
        self._start_topology()
        self._wait_healthy()
        # The compose files say `exec`. An older one does not, and Docker then lets no program start in /tmp.
        flag = _run(['docker', 'exec', self.names['gateway'], 'python', '-c',
                     'import os; print(bool(os.statvfs("/tmp").f_flag & os.ST_NOEXEC))']).stdout.strip()
        self.assertEqual(flag, 'True')

        # 1. Console traffic (TCP, UDP, DNS) must arrive at outside-server FROM an exit only.
        before_console = self._counters()       # The check of the arrangement has knocked there too.
        self.assertTrue(self._probe('console', 'tcp'), 'console TCP echo failed')
        self.assertTrue(self._probe('console', 'udp'), 'console UDP echo failed')
        self.assertTrue(self._probe('console', 'dns'), 'console DNS lookup failed')
        now = self._counters()
        after_console = {kind: {ip: count - before_console[kind].get(ip, 0) for ip, count in now[kind].items()} for kind in now}
        active_exit = None
        for exit_ip in (EXIT1_IP, EXIT2_IP):
            if after_console['tcp'].get(exit_ip, 0) >= 1:
                active_exit = exit_ip
                break
        self.assertIsNotNone(active_exit, f'no exit received console TCP: {after_console}')
        other_exit = EXIT2_IP if active_exit == EXIT1_IP else EXIT1_IP
        self.assertGreaterEqual(after_console['udp'].get(active_exit, 0), 1, after_console)
        self.assertGreaterEqual(after_console['dns'].get(active_exit, 0), 1, after_console)
        for kind in ('tcp', 'udp', 'dns'):
            self.assertEqual(after_console[kind].get(GW_OUT_IP, 0), 0, f'leaked via gateway: {after_console}')
            self.assertEqual(after_console[kind].get(CONSOLE_IP, 0), 0, f'leaked via console: {after_console}')

        # 2. Device outside PW_VPN_DEVICES gets nothing and outside-server sees zero new packets.
        before_blocked = self._counters()
        for mode in ('tcp', 'udp', 'dns'):
            self.assertFalse(self._probe('blocked', mode, timeout=2.0), f'blocked device succeeded for {mode}')
        after_blocked = self._counters()
        self.assertEqual(after_blocked, before_blocked, 'blocked device leaked packets to outside-server')

        # 3. PW_VPN_DIRECT_DEVICES goes directly from the gateway container IP (not exits).
        before_direct = self._counters()
        self.assertTrue(self._probe('direct', 'tcp'), 'direct device TCP echo failed')
        self.assertTrue(self._probe('direct', 'udp'), 'direct device UDP echo failed')
        after_direct = self._counters()
        self.assertGreaterEqual(after_direct['tcp'].get(GW_OUT_IP, 0) - before_direct['tcp'].get(GW_OUT_IP, 0), 1, after_direct)
        self.assertGreaterEqual(after_direct['udp'].get(GW_OUT_IP, 0) - before_direct['udp'].get(GW_OUT_IP, 0), 1, after_direct)
        gw_direct_tcp_before = after_direct['tcp'].get(GW_OUT_IP, 0)
        gw_direct_udp_before = after_direct['udp'].get(GW_OUT_IP, 0)
        gw_direct_dns_before = after_direct['dns'].get(GW_OUT_IP, 0)

        # 3a. The TV has the direct way only for the worst case. Now it goes through the VPN like the console.
        before_tv = self._counters()
        for mode in ('tcp', 'udp', 'dns'):
            self.assertTrue(self._probe('tv', mode), f'tv {mode} failed')
        after_tv = self._counters()
        for kind in ('tcp', 'udp', 'dns'):
            self.assertGreater(after_tv[kind].get(active_exit, 0), before_tv[kind].get(active_exit, 0), after_tv)
            self.assertEqual(after_tv[kind].get(GW_OUT_IP, 0), before_tv[kind].get(GW_OUT_IP, 0), f'tv went past the VPN: {after_tv}')

        # 3b. Kids mode closes the listed site for one device, and nothing else for anybody.
        self.assertFalse(self._probe('kid', f'site={ADULT}'), 'the listed site opened for the kid')
        self.assertFalse(self._probe('kid', f'site=www.{ADULT}'), 'a name below the listed site opened for the kid')
        self.assertTrue(self._probe('kid', 'site=fine.echo.test'), 'another site did not open for the kid')
        self.assertTrue(self._probe('console', f'site={ADULT}'), 'the list for the kid counted for the console')

        # 3c. The list of devices, and the page that each device can open about itself.
        devices = self._devices()
        for ip, column in ((CONSOLE_IP, 0), (TV_IP, 0), (KID_IP, 0), (DIRECT_IP, 1), (BLOCKED_IP, 2)):
            self.assertIn(ip, devices)
            self.assertRegex(devices[ip][column], 'ago', (ip, devices[ip]))
        self.assertEqual(devices[BLOCKED_IP][:2], ['-', '-'])
        self.assertEqual(devices[CONSOLE_IP][1], '-')
        self.assertEqual(devices[DIRECT_IP][0], '-')
        page = self._page('console')
        self.assertEqual(page.get('pictures'), [200, 200], page)
        self.assertIn('Checking this device', page['first'][1])
        self.assertIn('This device goes through the VPN', page['then'][1])
        self.assertIn('VPN is working', page['then'][1])
        direct_page = self._page('direct')['then'][1]
        self.assertIn('goes directly, past the VPN', direct_page)
        self.assertNotIn('VPN is working', direct_page)
        self.assertIn('error', self._page('blocked'))
        self.assertTrue(self._probe('console', f'name={INSIDE_NAME}={INSIDE}'), 'the page has no name')

        # 4. Failover: stop active exit, measure seconds until other exit carries console TCP/UDP/DNS.
        active_name = 'exit1' if active_exit == EXIT1_IP else 'exit2'
        other_name = 'exit2' if active_name == 'exit1' else 'exit1'
        t0 = time.monotonic()
        _run(['docker', 'stop', '-t', '1', self.names[active_name]], timeout=30)
        deadline = t0 + 60.0
        switched = False
        while time.monotonic() < deadline:
            if self._probe('console', 'tcp', timeout=2.5) and self._probe('console', 'udp', timeout=2.5) and self._probe('console', 'dns', timeout=2.5):
                snap = self._counters()
                if snap['tcp'].get(other_exit, 0) >= 1 and snap['udp'].get(other_exit, 0) >= 1 and snap['dns'].get(other_exit, 0) >= 1:
                    elapsed = time.monotonic() - t0
                    print(f'Gateway failover from {active_name} to {other_name} completed in {elapsed:.2f}s', flush=True)
                    switched = True
                    break
            time.sleep(0.5)
        self.assertTrue(switched, f'failover to {other_exit} did not complete: {self._counters()}')
        after_failover = self._counters()
        self.assertEqual(after_failover['tcp'].get(GW_OUT_IP, 0), gw_direct_tcp_before, 'console TCP leaked directly during failover')
        self.assertEqual(after_failover['udp'].get(GW_OUT_IP, 0), gw_direct_udp_before, 'console UDP leaked directly during failover')
        self.assertEqual(after_failover['dns'].get(GW_OUT_IP, 0), gw_direct_dns_before, 'console DNS leaked directly during failover')

        # 5. Fail closed: stop the second exit; nothing from console arrives at outside-server.
        _run(['docker', 'stop', '-t', '1', self.names[other_name]], timeout=30)
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            hc = _run(['docker', 'exec', self.names['gateway'], 'python', '-m', 'proxy_workbench.container_health', 'vpn'],
                      check=False, timeout=15)
            if hc.returncode != 0:
                break
            time.sleep(0.5)
        before_down = self._counters()
        for mode in ('tcp', 'udp', 'dns'):
            self.assertFalse(self._probe('console', mode, timeout=2.0), f'console {mode} succeeded with no exits')
        after_down = self._counters()
        self.assertEqual(after_down, before_down, 'console leaked packets with all exits stopped')

        # 5a. The TV goes directly now, and that opens nothing for the console: not even a name.
        self.assertTrue(self._until_open('tv', 60.0), f'the tv does not go directly: {self._counters()}')
        after_tv = self._counters()
        for kind in ('tcp', 'udp', 'dns'):
            self.assertGreater(after_tv[kind].get(GW_OUT_IP, 0), after_down[kind].get(GW_OUT_IP, 0), after_tv)
        for mode in ('tcp', 'udp', 'dns'):
            self.assertFalse(self._probe('console', mode, timeout=2.0), f'console {mode} succeeded beside the direct tv')
        self.assertEqual(self._counters(), after_tv, 'console leaked packets while the tv goes directly')
        self.assertIn('No server works now', self._page('console')['first'][1])

        # 5b. A server is back: both go through it, and nobody directly.
        _run(['docker', 'start', self.names[active_name]])
        self.assertTrue(self._until_open('console', 90.0), f'the console did not come back: {self._counters()}')
        before_back = self._counters()
        for mode in ('tcp', 'udp', 'dns'):
            self.assertTrue(self._probe('tv', mode), f'tv {mode} failed after the return')
        # The core keeps the connection to its resolver open. One from the direct time would carry the names of everybody.
        for _ in range(5):
            self.assertTrue(self._probe('console', 'dns'), 'console DNS failed after the return')
        after_back = self._counters()
        self.assertGreaterEqual(after_back['dns'].get(active_exit, 0) - before_back['dns'].get(active_exit, 0), 6, after_back)
        for kind in ('tcp', 'udp', 'dns'):
            self.assertGreater(after_back[kind].get(active_exit, 0), before_back[kind].get(active_exit, 0), after_back)
            self.assertEqual(after_back[kind].get(GW_OUT_IP, 0), before_back[kind].get(GW_OUT_IP, 0), f'something stayed direct: {after_back}')

        # 6. Steps command prints real numbers and all supported devices.
        steps = _run(['docker', 'exec', self.names['gateway'], 'python', '-m', 'proxy_workbench.vpn.container', 'steps']).stdout
        for marker in (GW_HOME_IP, '255.255.255.0', 'PlayStation 5', 'PlayStation 4', 'Options',
                       'Xbox', 'Switch', 'Apple TV', 'iPhone', 'Android', 'Windows', 'IPv6'):
            self.assertIn(marker, steps)
        self._passed = True


if __name__ == '__main__':
    unittest.main()
