"""A trial: do two networks without an open port meet through a meeting point of the pinned core?"""
import http.server
import ipaddress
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
sys.path.insert(0, str(ROOT))

SPACES = NET, CARRIER, RH, RG, HOME, GUEST = 'mnet', 'mcarrier', 'mrouterh', 'mrouterg', 'mhome', 'mguest'
SITE, SECOND = '9.9.9.1', '8.20.30.1'
FIREWALL = '''table inet nat {{
 chain input {{ type filter hook input priority 0; policy drop; ct state established,related accept; iifname "lan0" accept; iifname "lo" accept; }}
 chain forward {{ type filter hook forward priority 0; policy drop; ct state established,related accept; iifname "lan0" accept; }}
 chain post {{ type nat hook postrouting priority 100; oifname "wan0" ip saddr {inside} masquerade {how}; }}
}}'''


def run(*command, check=True, **options):
    result = subprocess.run(command, capture_output=True, text=True, timeout=60, **options)
    if check and result.returncode:
        raise RuntimeError(f'{command} failed: {result.stdout[-1500:]}{result.stderr[-1500:]}')
    return result.stdout


def within(space, *command, **options):
    return run('ip', 'netns', 'exec', space, *command, **options)


def wire(outer, near, address, inner, far, inside):
    run('ip', '-n', outer, 'link', 'add', near, 'type', 'veth', 'peer', 'name', far, 'netns', inner)
    for space, name, value in ((outer, near, address), (inner, far, inside)):
        run('ip', '-n', space, 'link', 'set', name, 'up')
        if value:
            run('ip', '-n', space, 'address', 'add', value, 'dev', name)


def router(space, inside, how):
    within(space, 'sysctl', '-qw', 'net.ipv4.ip_forward=1')
    within(space, 'nft', '-f', '-', input=FIREWALL.format(inside=inside, how=how))


def destroy():
    for space in SPACES:
        for number in run('ip', 'netns', 'pids', space, check=False).split():
            os.kill(int(number), signal.SIGKILL)
        run('ip', 'netns', 'del', space, check=False)
        shutil.rmtree(Path('/etc/netns', space), ignore_errors=True)


def build(certificate, *, home='', guest='', carrier=None):
    destroy()
    for space in SPACES:
        run('ip', 'netns', 'add', space)
        run('ip', '-n', space, 'link', 'set', 'lo', 'up')
        folder = Path('/etc/netns', space)
        (folder / 'ssl/certs').mkdir(parents=True)
        shutil.copy(certificate, folder / 'ssl/certs/ca-certificates.crt')
        (folder / 'hosts').write_text(f'127.0.0.1 localhost\n{SITE} meet.example stun1.example site.example\n{SECOND} stun2.example\n')
        (folder / 'resolv.conf').write_text(f'nameserver {SITE}\n')
    within(NET, 'sysctl', '-qw', 'net.ipv4.ip_forward=1')
    if carrier is None:
        wire(NET, 'h0', SITE + '/24', RH, 'wan0', '9.9.9.7/24')
        run('ip', '-n', RH, 'route', 'add', 'default', 'via', SITE)
    else:
        wire(NET, 'h0', SITE + '/24', CARRIER, 'wan0', '9.9.9.7/24')
        wire(CARRIER, 'lan0', '100.64.0.1/10', RH, 'wan0', '100.64.0.2/10')
        run('ip', '-n', CARRIER, 'route', 'add', 'default', 'via', SITE)
        run('ip', '-n', RH, 'route', 'add', 'default', 'via', '100.64.0.1')
        router(CARRIER, '100.64.0.0/10', carrier)
    wire(NET, 'g0', SECOND + '/24', RG, 'wan0', '8.20.30.7/24')
    run('ip', '-n', RG, 'route', 'add', 'default', 'via', SECOND)
    wire(RH, 'lan0', '192.168.77.1/24', HOME, 'eth0', '192.168.77.2/24')
    wire(RG, 'lan0', '192.168.88.1/24', GUEST, 'eth0', '192.168.88.2/24')
    run('ip', '-n', HOME, 'route', 'add', 'default', 'via', '192.168.77.1')
    run('ip', '-n', GUEST, 'route', 'add', 'default', 'via', '192.168.88.1')
    router(RH, '192.168.77.0/24', home)
    router(RG, '192.168.88.0/24', guest)


def stun(address):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((address, 3478))
    while True:
        data, peer = sock.recvfrom(1500)
        if len(data) >= 20 and data[:2] == b'\0\1':
            body = b'\0\1' + struct.pack('!H', peer[1] ^ 0x2112) + bytes(
                a ^ b for a, b in zip(ipaddress.ip_address(peer[0]).packed, b'\x21\x12\xa4\x42'))
            sock.sendto(b'\1\1' + struct.pack('!H', len(body) + 4) + data[4:20] + b'\0\x20' + struct.pack('!H', len(body)) + body, peer)


NAMES = {'meet.example': SITE, 'stun1.example': SITE, 'stun2.example': SECOND, 'site.example': SITE}


def names():
    """The pinned core does not read /etc/hosts without a DNS part of its own, so the network needs a name server."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((SITE, 53))
    while True:
        data, peer = sock.recvfrom(1500)
        parts, at = [], 12
        while data[at]:
            parts.append(data[at + 1:at + 1 + data[at]].decode())
            at += 1 + data[at]
        question, kind = data[12:at + 5], struct.unpack_from('!H', data, at + 1)[0]
        address = NAMES.get('.'.join(parts).lower())
        answer = address and kind == 1
        sock.sendto(data[:2] + b'\x81\x80' + struct.pack('!4H', 1, int(bool(answer)), 0, 0) + question + (
            b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + socket.inet_aton(address) if answer else b''), peer)


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.client_address[0].encode())

    def log_message(self, *args):
        pass


def core(space, folder, name, document, binary):
    place = Path(folder, name)
    shutil.rmtree(place, ignore_errors=True)
    place.mkdir()
    (place / 'config.yaml').write_text(json.dumps(document))
    log = open(Path(folder, name + '.log'), 'w')
    return subprocess.Popen(['ip', 'netns', 'exec', space, str(binary), '-d', str(place)], stdout=log, stderr=log)


def main(data):
    from proxy_workbench.unblock.servers import server
    from proxy_workbench.unblock.nodes.model import Node
    from proxy_workbench.unblock.nodes import links
    from proxy_workbench.vpn import distribution

    binary = distribution.resolve(Path(data).resolve())
    folder = tempfile.mkdtemp()
    run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-keyout',
        f'{folder}/key', '-out', f'{folder}/cert', '-days', '2', '-subj', '/CN=meet.example', '-addext',
        'subjectAltName=DNS:meet.example')
    plan = server.create_plan('meet.example', cover='cover.example', users=['one'])
    base = {'mode': 'rule', 'log-level': 'debug', 'ipv6': True, 'allow-lan': False, 'dns': {'enable': False}}
    realm = {'enable': True, 'server-url': 'https://meet.example', 'token': 'public', 'realm-id': 'home-' + 'a' * 20,
             'stun-servers': ['stun1.example:3478', 'stun2.example:3478']}
    config = json.loads(server.render_server(plan)['config.yaml'])
    listener = next(row for row in config['listeners'] if row['type'] == 'hysteria2')
    listener.update(listen='::', port=8443, **{'realm-opts': {**realm, 'proxy': 'DIRECT'}})
    config.update(base, listeners=[listener], proxies=[], rules=['MATCH,DIRECT'])
    meeting = {**base, 'rules': ['MATCH,REJECT'], 'listeners': [{
        'name': 'meet', 'type': 'hysteria2-realm', 'listen': '0.0.0.0', 'port': 443, 'token': 'public',
        'certificate': Path(folder, 'cert').read_text(), 'private-key': Path(folder, 'key').read_text()}]}
    row = plan.users[0]
    node = Node.build({'type': 'hysteria2', 'server': 'meet.example', 'port': 443, 'udp': True, 'password': row.password,
                       'obfs': 'salamander', 'obfs-password': plan.obfs_password, 'sni': plan.certificate_name,
                       'alpn': ['h3'], 'fingerprint': plan.fingerprint, 'realm-opts': realm}, 'Home')
    link = links.to_link(node)
    print('link', len(link), link[:60], flush=True)
    guest = {**base, 'mixed-port': 7890, 'rules': ['MATCH,Home'], 'proxies': [links.parse_link(link).outbound('Home')]}

    def visit(limit=15):
        return within(GUEST, 'curl', '-s', '-m', str(limit), '-x', 'socks5h://127.0.0.1:7890', 'http://9.9.9.1/', check=False)

    results, spec = {}, {
        'ordinary': {}, 'double router': {'carrier': ''}, 'random home': {'home': 'fully-random'},
        'random guest': {'guest': 'fully-random'}, 'random both': {'home': 'fully-random', 'guest': 'fully-random'},
        'random carrier': {'carrier': 'fully-random'}}
    for name, how in spec.items():
        build(f'{folder}/cert', **how)
        net = subprocess.Popen(['ip', 'netns', 'exec', NET, sys.executable, __file__, '--net'], stdout=subprocess.PIPE, text=True)
        assert net.stdout.readline() == 'ready\n'
        children = [core(NET, folder, 'meet', meeting, binary)]
        time.sleep(1.5)
        children.append(core(HOME, folder, 'home', config, binary))
        time.sleep(3)
        children.append(core(GUEST, folder, 'guest', guest, binary))
        time.sleep(1.5)
        begun = time.monotonic()
        answers = []
        while not (answers and answers[-1]) and time.monotonic() - begun < 45:
            answers.append(visit())
            time.sleep(.5)
        results[name] = dict(answers=answers, seconds=round(time.monotonic() - begun, 1))
        print(name, results[name], flush=True)
        for log in ('meet', 'home', 'guest'):
            print('---', log)
            print(Path(folder, log + '.log').read_text()[-(3000 if not answers[-1] else 1500):], flush=True)
        if name in ('ordinary', 'double router') and answers[-1]:
            space = RH if name == 'ordinary' else CARRIER
            run('ip', '-n', space, 'address', 'flush', 'dev', 'wan0')
            run('ip', '-n', space, 'address', 'add', '9.9.9.8/24', 'dev', 'wan0')
            run('ip', '-n', space, 'route', 'replace', 'default', 'via', SITE)
            begun, answer = time.monotonic(), ''
            while not answer and time.monotonic() - begun < 200:
                answer = visit(5)
            results[name + ', address changed'] = dict(answer=answer, seconds=round(time.monotonic() - begun, 1))
            print(name, 'changed', results[name + ', address changed'], flush=True)
            for log in ('meet', 'home', 'guest'):
                print('---', log)
                print(Path(folder, log + '.log').read_text()[-3000:], flush=True)
        for child in children:
            child.kill()
        net.kill()
    destroy()
    print(json.dumps(results, indent=1))
    lost = [name for name in ('ordinary', 'double router') if not results[name]['answers'][-1]]
    if lost:
        raise SystemExit(f'These networks did not meet: {lost}')


if __name__ == '__main__':
    if sys.argv[1:] == ['--net']:
        for address in (SITE, SECOND):
            threading.Thread(target=stun, args=(address,), daemon=True).start()
        threading.Thread(target=names, daemon=True).start()
        server = http.server.ThreadingHTTPServer((SITE, 80), Page)
        print('ready', flush=True)
        server.serve_forever()
    else:
        if os.environ.get('GITHUB_ACTIONS') != 'true':
            raise SystemExit('Only for a disposable GitHub machine.')
        main(sys.argv[1])
