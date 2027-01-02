#!/usr/bin/env python3
"""Do the profiles for iPhone still work in the newest sing-box, and in the next one?

    gh api --paginate 'repos/SagerNet/sing-box/releases?per_page=100' > releases.json
    python packaging/client_apps/iphone.py --releases releases.json --published FOLDER --work FOLDER

The app of an iPhone is a wrapper of the sing-box core and renews itself. When a new version refuses a word of our
profile, it stops for everybody at once, and nobody here has touched anything. So a job takes the oldest version that we
promise, the newest stable one and the newest trial every day, and lets each of them read

* every profile as it is published now (`FOLDER` is a copy of the branch `servers`),
* the same profiles as the present source builds them from the present lists,
* a profile for an own server of every kind, in the words of that version,

and opens a page through a server on this very computer. A refusal is red, and so is a warning: sing-box announces a year
before what it is going to drop. The iPhone app itself runs nowhere here. What Apple's side does is not tested.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]

from proxy_workbench.unblock.nodes import profile, profile_singbox          # noqa: E402
from proxy_workbench.unblock.nodes.model import Node                        # noqa: E402

#: The first version that our profiles promise. It gets no more updates, so its last release is written down here.
OLDEST = ('1.12.25', 'a1ec76e2b6b139eb747a1b1ebee7d14b8d4be5a833596cad8070a31ef960301f')
#: The profiles with groups for countries and sites say in the guide that they need this version.
GROUPS = re.compile(r'servers/iphone(?:\.[a-zA-Z-]+)?\.json')
GROUPS_NEED = (1, 14)
ADDRESS = 'https://github.com/SagerNet/sing-box/releases/download/v{version}/sing-box-{version}-linux-amd64.tar.gz'
_WARNING = re.compile(r'deprecated|will be removed|legacy', re.I)
UUID = '11111111-2222-4333-8444-555555555555'


def release(version):
    """(1, 15, 0, 0, 7) of 1.15.0-beta.7. A finished version comes after all its trials."""
    found = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?', version)
    if not found:
        return None
    stage = {'alpha': 0, 'beta': 1, 'rc': 2, None: 3}[found[4]]
    return *map(int, found.groups()[:3]), stage, int(found[5] or 0)


def newest(releases):
    """{'stable': (version, SHA-256), 'next': ...}. The digests are those that GitHub tells about the files."""
    found = {}
    for row in releases:
        number = release(row.get('tag_name') or '')
        if number is None or row.get('draft'):
            continue
        version = row['tag_name'].removeprefix('v')
        name = ADDRESS.format(version=version).rpartition('/')[2]
        digest = next((asset.get('digest') or '' for asset in row.get('assets', ()) if asset.get('name') == name), '')
        if not re.fullmatch('sha256:[0-9a-f]{64}', digest):
            continue
        kind = 'stable' if number[3] == 3 and not row.get('prerelease') else 'next'
        if kind not in found or number > found[kind][0]:
            found[kind] = number, version, digest.removeprefix('sha256:')
    if 'stable' not in found:
        raise SystemExit('no stable sing-box among the releases')
    if 'next' in found and found['next'][0] < found['stable'][0]:
        del found['next']               # The trial has become the stable one, and there is no newer.
    return {kind: row[1:] for kind, row in found.items()}


def fetch(version, digest, folder):
    program = folder / f'sing-box-{version}'
    if program.exists():
        return program
    archive = folder / f'{version}.tar.gz'
    subprocess.run(['curl', '-q', '-fsSL', '--proto', '=https', '--retry', '4', '-o', archive, ADDRESS.format(version=version)], check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise SystemExit(f'SHA-256 mismatch: sing-box {version}')
    with tarfile.open(archive) as package:
        member = package.getmember(f'sing-box-{version}-linux-amd64/sing-box')
        if not member.isfile():
            raise SystemExit(f'no program in sing-box {version}')
        program.write_bytes(package.extractfile(member).read())
    program.chmod(0o700)
    return program


def check(program, config, folder):
    """What this version says about a profile: '' when it takes it without a word."""
    path = folder / 'check.json'
    path.write_text(config if type(config) is str else json.dumps(config), 'utf-8')
    done = subprocess.run([program, 'check', '--disable-color', '-c', path], capture_output=True, text=True, timeout=60)
    said = [line for line in (done.stdout + done.stderr).splitlines() if done.returncode or _WARNING.search(line)]
    return ' | '.join(said)[:400] or ('' if not done.returncode else f'ended with {done.returncode}')


def own_nodes():
    """An own server of every kind that the profile knows, at addresses of documentation."""
    at = dict(server='203.0.113.5', port=443, udp=True)
    tls = dict(tls=True, servername='cover.example', **{'client-fingerprint': 'chrome'})
    key = 'jNXHt1yRo0vDuchQlIP6Z0ZvjT3KtzVI-T4E7RoLJS0'
    wide = {'type': 'wireguard', 'private-key': 'eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=',
            'public-key': 'Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=', 'ip': '10.9.0.2', 'allowed-ips': ['0.0.0.0/0', '::/0']}
    rows = [
        dict(at, type='vless', uuid=UUID, network='tcp', flow='xtls-rprx-vision', **tls, **{'reality-opts': {'public-key': key, 'short-id': 'ab'}}),
        dict(at, type='vless', uuid=UUID, network='ws', **tls, **{'ws-opts': {'path': '/a', 'headers': {'Host': 'cover.example'}}}),
        dict(at, type='vmess', uuid=UUID, alterId=0, cipher='auto', network='grpc', **tls, **{'grpc-opts': {'grpc-service-name': 'a'}}),
        dict(at, type='trojan', password='x', sni='cover.example'),
        dict(at, type='ss', cipher='2022-blake3-aes-128-gcm', password='AAAAAAAAAAAAAAAAAAAAAA=='),
        {k: v for k, v in dict(at, type='hysteria2', password='x', sni='cover.example', obfs='salamander', **{'obfs-password': 'y'}).items() if k != 'udp'},
        {k: v for k, v in dict(at, type='tuic', uuid=UUID, password='x', sni='cover.example').items() if k != 'udp'},
        dict(at, type='anytls', password='x', sni='cover.example'),
        dict(at, **wide),
    ]
    return [Node.build(row, f'{row["type"]} {index}') for index, row in enumerate(rows)]


def built(version):
    """{name: profile} in the words of this version: the usual one, and one that divides the TLS handshake."""
    nodes, found = own_nodes(), {}
    for name, options in (('own servers', profile.Options()), ('own servers, by country and site', profile.Options(direct_countries=('de',)))):
        found[name] = profile_singbox.build(nodes, options, version=version)
    for method in ('tcp', 'record'):
        # Without a server: the profile goes past the VPN and only divides the first bytes.
        found[f'without a server, {method}'] = profile_singbox.build([], profile.Options(
            mode='blocked', fragment=method, desync_port=1), version=version)
    return found


def published(folder):
    """{name: text} of every sing-box profile in a copy of the branch."""
    paths = [folder / 'iphone.json', *sorted((folder / 'servers').glob('*.json'))]
    found = {}
    for path in paths:
        if path.is_file():
            text = path.read_text('utf-8')
            if '"outbounds"' in text:
                found[path.relative_to(folder).as_posix()] = text
    return found


# --- A page through a server on this computer -----------------------------------


class _Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204 if self.path.endswith('generate_204') else 200)
        body = b'' if self.path.endswith('generate_204') else b'through the server'
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def _free():
    with socket.create_server(('127.0.0.1', 0)) as door:
        return door.getsockname()[1]


def _certificate(folder):
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-keyout', 'k.pem', '-out', 'c.pem', '-subj', '/CN=page.example',
                    '-addext', 'subjectAltName=DNS:page.example,DNS:www.gstatic.com'], cwd=folder, check=True, capture_output=True)
    return folder / 'c.pem', folder / 'k.pem'


def opens(program, version, folder):
    """'' when a page opens through a server of the same version, with our profile and without a TUN device."""
    certificate, key = _certificate(folder)
    page = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Page)
    serving_page = False
    running = []
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
        page.socket = context.wrap_socket(page.socket, server_side=True)
        threading.Thread(target=page.serve_forever, daemon=True).start()
        serving_page = True
        door, entry = _free(), _free()
        secret = 'AAAAAAAAAAAAAAAAAAAAAA=='
        serving = {'log': {'level': 'warn'}, 'inbounds': [dict(type='shadowsocks', tag='in', listen='127.0.0.1', listen_port=entry,
                                                               method='2022-blake3-aes-128-gcm', password=secret)],
                   'outbounds': [dict(type='direct', tag='out')],
                   # Every name of the internet leads to the page here, so nothing leaves the computer.
                   'route': {'rules': [dict(inbound='in', action='route', outbound='out', override_address='127.0.0.1', override_port=page.server_port)]}}
        node = Node.build(dict(type='ss', server='203.0.113.5', port=443, cipher='2022-blake3-aes-128-gcm', password=secret, udp=True), 'mine')
        client = profile_singbox.build([node], profile.Options(), version=version).config
        client['inbounds'] = [dict(type='mixed', tag='door', listen='127.0.0.1', listen_port=door)]
        client['route'].pop('auto_detect_interface', None)
        for item in client['outbounds']:
            if item.get('server') == '203.0.113.5':
                item.update(server='127.0.0.1', server_port=entry)
        for name, config in (('server', serving), ('client', client)):
            (folder / f'{name}.json').write_text(json.dumps(config))
            with open(folder / f'{name}.log', 'wb') as log:
                running.append(subprocess.Popen([program, 'run', '--disable-color', '-c', folder / f'{name}.json', '-D', folder], stdout=log, stderr=subprocess.STDOUT))
        answer = ''
        for _ in range(20):
            done = subprocess.run(['curl', '-q', '-sS', '--noproxy', '', '--cacert', certificate, '--max-time', '5',
                                   '--proxy', f'socks5h://127.0.0.1:{door}', 'https://page.example/'], capture_output=True, text=True)
            answer = done.stdout or done.stderr.strip()
            if done.stdout == 'through the server':
                return ''
            time.sleep(.5)
        logs = ' | '.join((folder / f'{name}.log').read_text('utf-8', 'replace').strip()[-300:] for name in ('server', 'client'))
        return f'no page: {answer[:200]} | {logs}'
    finally:
        for process in running:
            process.kill()
            with suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)
        if serving_page:
            page.shutdown()
        page.server_close()


# --- All together ----------------------------------------------------------------


def reads(name, version):
    """Whether this profile is meant for this version at all."""
    return not GROUPS.fullmatch(name.replace('\\', '/')) or release(version)[:2] >= GROUPS_NEED


def look(program, version, sets, folder):
    """[(profile, what is wrong)] of one version."""
    found, asked = [], 0
    for origin, texts in sets.items():
        for name, text in texts.items():
            if not reads(name, version):
                continue
            asked += 1
            if wrong := check(program, text, folder):
                found.append((f'{origin}: {name}', wrong))
    for name, rendered in built(version).items():
        asked += 1
        if wrong := check(program, rendered.config, folder):
            found.append((f'by version: {name}', wrong))
    if release(version)[:2] >= (1, 15):
        # These words are announced as going. When nothing is said about them, this job would miss the next ones too.
        asked += 1
        if not check(program, built(None)['without a server, tcp'].config, folder):
            found.append(('control', 'the old words gave no warning, so this job sees none'))
    if wrong := opens(program, version, folder):
        found.append(('a page through a server', wrong))
    return found, asked + 1


def rebuilt(folder, work):
    """The profiles that the present source makes from the published lists."""
    import fresh_iphone
    for name in ('reliable.txt', 'fresh.txt'):
        (work / name).write_bytes((folder / name).read_bytes())
    (work / 'servers').mkdir()
    for path in (folder / 'servers').glob('??.txt'):
        (work / 'servers' / path.name).write_bytes(path.read_bytes())
    fresh_iphone.build(work)
    return published(work)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--releases', type=Path, required=True, help='the answer of GitHub about the releases of sing-box')
    parser.add_argument('--published', type=Path, required=True, help='a copy of the branch servers')
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args(argv)
    args.work.mkdir(parents=True, exist_ok=True)
    text = args.releases.read_text('utf-8')
    rows, decoder, at = [], json.JSONDecoder(), 0
    while at < len(text.rstrip()):          # `gh api --paginate` writes one list after the other.
        part, at = decoder.raw_decode(text, at)
        rows += part
        while at < len(text) and text[at].isspace():
            at += 1
    versions = {'oldest': OLDEST, **newest(rows)}
    with tempfile.TemporaryDirectory(dir=args.work) as folder:
        sets = {'published': published(args.published), 'built now': rebuilt(args.published, Path(folder))}
    if not all(sets.values()):
        raise SystemExit('no profiles to look at')
    bad = 0
    print('| sing-box | Profiles | Result |\n|---|---|---|')
    for kind, (version, digest) in versions.items():
        with tempfile.TemporaryDirectory(dir=args.work) as folder:
            found, asked = look(fetch(version, digest, args.work), version, sets, Path(folder))
        bad += len(found)
        print(f'| {version} ({kind}) | {asked} | {f"{len(found)} with a refusal or a warning" if found else "all taken, a page opens"} |', flush=True)
        for name, wrong in found[:20]:
            with suppress(BrokenPipeError):
                print(f'::error title=sing-box {version}::{name}: {wrong}', file=sys.stderr, flush=True)
    return int(bad > 0)


if __name__ == '__main__':
    os.umask(0o077)
    raise SystemExit(main())
