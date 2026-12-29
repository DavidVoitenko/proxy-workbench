"""Start the finished files of a release before anybody can download them.

    python packaging/release_start.py core PROGRAM                 the network component in a desktop package
    python packaging/release_start.py container IMAGE              compose.vpn.yml with this image
    python packaging/release_start.py android APK SERIAL VERSION   the signed package on an emulator

Every test of version 4.6.0 was green. Still its container could not connect on Intel and AMD, and nobody had started the
signed Android package. The tests look at the source. This looks at what people download.

The VPN server is one of our own on the same machine: the pinned core with a throw-away password. It opens two names. One
is its page, which exists nowhere else, so whoever reads it has come through this server. The other one is the address with
which the program itself checks every server, www.gstatic.com. The rest is refused. The key goes in the way a person gives
one, so neither the image nor the app needs a switch for this check.

Only for the machines of GitHub, which are deleted afterwards.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
import dataclasses
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

#: No such site exists. The name below it is on the list of the Android app of sites that always go through the server.
NAME = 'release-start.medium.com'
#: What the program asks to learn whether a server works.
CHECKED = 'www.gstatic.com'
CIPHER = 'aes-128-gcm'
APP, MAIN = 'org.proxyworkbench.vpn', 'org.proxyworkbench.vpn.MainActivity'


class StartError(Exception):
    """A finished file does not do what people download it for."""


def require(ok, message):
    if not ok:
        raise StartError(message)


def free_port(address='127.0.0.1'):
    with socket.socket() as sock:
        sock.bind((address, 0))
        return sock.getsockname()[1]


@contextmanager
def page():
    """A page on this computer with a text that nobody can guess. Yields its port, its text and the requests so far."""
    text, seen = secrets.token_hex(16), []

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.send_header('Content-Length', str(len(text)))
            self.end_headers()
            self.wfile.write(text.encode('ascii'))

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_port, text, seen
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def running(core, port, **config):
    """The core with this configuration until the end of the block. It has to open its port within 30 seconds."""
    config = {'mode': 'rule', 'log-level': 'warning', 'ipv6': False, 'allow-lan': False, 'find-process-mode': 'off',
              'dns': {'enable': False}, 'hosts': {NAME: '127.0.0.1'}, **config}
    with tempfile.TemporaryDirectory(prefix='pwb-start-', ignore_cleanup_errors=True) as folder:
        path, log = Path(folder, 'config.json'), Path(folder, 'core.log')
        path.write_text(json.dumps(config), encoding='utf-8')
        with log.open('wb') as output:
            process = subprocess.Popen([str(core), '-d', folder, '-f', str(path)], cwd=folder, stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    socket.create_connection(('127.0.0.1', port), timeout=1).close()
                    break
                except OSError:
                    if process.poll() is not None or time.monotonic() >= deadline:
                        raise StartError(f'The core does not start (exit code {process.poll()}):\n'
                                         + log.read_text(encoding='utf-8', errors='replace')[-2000:]) from None
                    time.sleep(.2)
            yield lambda: log.read_text(encoding='utf-8', errors='replace')
            require(process.poll() is None, 'The core has ended by itself')
        finally:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(10)


def exercise(core, version):
    """The core says its version, starts with a configuration of its own on loopback and carries one page."""
    said = subprocess.run([str(core), '-v'], capture_output=True, text=True, timeout=60).stdout
    require(version in said.split(), f'The core does not say that it is {version}: {said[:200]!r}')
    with page() as (site, text, _):
        port = free_port()
        with running(core, port, **{'mixed-port': port, 'bind-address': '127.0.0.1',
                                    'rules': [f'DOMAIN,{NAME},DIRECT', 'MATCH,REJECT']}):
            through = urllib.request.build_opener(urllib.request.ProxyHandler({'http': f'http://127.0.0.1:{port}'}))
            with through.open(f'http://{NAME}:{site}/', timeout=15) as reply:
                require(reply.read(100) == text.encode('ascii'), 'The core has brought another page')
    print(f'The core {version} starts and carries a page: {Path(core).name}', flush=True)


def packed_core(program):
    """Let the finished desktop program take its network component out of the package, and start that."""
    from proxy_workbench.vpn import distribution
    from verify_delivery import child_environment

    program = Path(program).resolve(strict=True)
    pin = next(iter(distribution._pins(distribution._target()).values()))
    package = program.parents[2] if program.parent.name == 'MacOS' else program.parent
    # Without it the program would download the component here and the check would still be green.
    require(any(package.rglob(pin.archive)), f'{pin.archive} is not in the package')
    with tempfile.TemporaryDirectory(prefix='pwb-package-', ignore_cleanup_errors=True) as folder:
        home = Path(folder).resolve()
        done = subprocess.run([str(program), 'vpn', '--data', str(home / 'data'), '--download'], cwd=home,
                              env=child_environment(home), capture_output=True, timeout=240)
        try:
            answer = json.loads(done.stdout)
        except ValueError:
            answer = {}
        require(done.returncode == 0 and answer.get('ok') is True,
                f'The program does not take its component: {answer or done.stderr[-800:]!r}')
        core, = (home / 'data' / 'vpn-core').glob('mihomo-*')
        exercise(core, answer['version'])


class Server:
    """The VPN server of these checks. `key` is what its owner would give to a person."""

    def __init__(self, core, address='127.0.0.1'):
        self.core, self.address, self.password = core, address, secrets.token_urlsafe(24)

    def key(self, host):
        user = base64.urlsafe_b64encode(f'{CIPHER}:{self.password}'.encode('ascii')).decode('ascii').rstrip('=')
        return f'ss://{user}@{host}:{self.port}#Release'

    @contextmanager
    def open(self):
        with page() as (site, self.text, self.seen):
            self.page, self.port = f'http://{NAME}:{site}/', free_port(self.address)
            with running(self.core, self.port, **{
                    'log-level': 'info', 'listeners': [{'name': 'release', 'type': 'shadowsocks', 'listen': self.address, 'port': self.port,
                                   'cipher': CIPHER, 'password': self.password, 'udp': True}],
                    'rules': [f'DOMAIN,{NAME},DIRECT', f'DOMAIN,{CHECKED},DIRECT', 'MATCH,REJECT']}) as self.log:
                yield self


@contextmanager
def server(address='127.0.0.1'):
    from proxy_workbench.vpn import distribution

    with tempfile.TemporaryDirectory(prefix='pwb-server-') as folder:
        data = Path(folder).resolve()
        distribution.install(data, download=True)
        with Server(distribution.resolve(data), address).open() as ready:
            yield ready


def container(image, compose=ROOT / 'compose.vpn.yml'):
    """Start compose.vpn.yml as a person does, with a key, and open the page through its port with the password only."""
    import live_check

    host = subprocess.run(['docker', 'network', 'inspect', '--format', '{{(index .IPAM.Config 0).Gateway}}', 'bridge'],
                          check=True, capture_output=True, text=True, timeout=30).stdout.strip()
    with server('0.0.0.0') as own:
        def prober(port, _, **login):
            reply = live_check.probe_via_proxy(port, own.page, **login)
            return dataclasses.replace(reply, ok=reply.ok and own.text in reply.body)

        result = live_check.run_docker(image, compose_file=compose, key=own.key(host), healthy_timeout=150,
                                       prober=prober, direct_ip=lambda: None)
        print(json.dumps(result, indent=2, sort_keys=True), flush=True)
        require(result['ok'], f'The container does not connect: {result["defect"]}')
        require(own.seen, 'The container did not use the server of its key')
    print(f'The container of {image} connects and carries a page', flush=True)


def _request(address):
    """Shell words with which the phone itself asks for a page. The images of Android have no curl, but each one has nc."""
    page = urlsplit(address)
    # nc would end together with its input, so the input stays open while the answer is on its way.
    return (rf"(printf 'GET / HTTP/1.0\r\nHost: {page.hostname}\r\n\r\n'; sleep 3) | "
            f'timeout 12 nc -w 10 {page.hostname} {page.port or 80}')


def _android(remote, device, apk, version, own):
    device.adb('install', '-r', str(apk))
    about = device.shell('dumpsys', 'package', APP)
    require(f'versionName={version}' in about.split(), f'The package does not say that it is {version}')
    # The question of Android itself. Its window is not ours, and it differs from phone to phone.
    device.shell('appops', 'set', APP, 'ACTIVATE_VPN', 'allow')
    if int(device.shell('getprop', 'ro.build.version.sdk')) >= 33:
        device.shell('pm', 'grant', APP, 'android.permission.POST_NOTIFICATIONS')
    device.adb('logcat', '-c')
    # 10.0.2.2 is the loopback address of the machine as an emulator sees it.
    device.shell('am', 'start', '-W', '-a', 'android.intent.action.VIEW', '-d', shlex.quote(own.key('10.0.2.2')),
                 '-n', f'{APP}/{MAIN}')
    button = remote.words('values')['review_add']
    deadline = time.monotonic() + 60
    while True:
        shown = [node for node in device.nodes() if button in (node.get('text'), node.get('content-desc'))]
        if shown:
            break
        require(time.monotonic() < deadline, f'The app does not offer {button!r} for a key')
        time.sleep(1)
    left, top, right, bottom = map(int, re.findall(r'\d+', shown[0].get('bounds')))
    device.shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
    ask = _request(own.page) + ' 2>/dev/null || true'
    deadline = time.monotonic() + 90
    while own.text not in device.shell(ask):
        require(time.monotonic() < deadline, 'No page comes through the VPN of the app')
        time.sleep(2)
    # Android 10 does not write here whose VPN it is, but nobody else has one on a fresh emulator.
    require(re.search(r'NetworkAgentInfo\{.*\bVPN\b.*InterfaceName: tun', device.shell('dumpsys', 'connectivity')),
            'Android knows nothing of the VPN of the app')
    log = device.adb('logcat', '-d')
    wrong = [line for line in log.splitlines() if remote.BROKEN.search(line) and ('proxyworkbench' in line or 'libowned' in line)]
    require(not wrong, '\n'.join(wrong[:20]))


def android(apk, serial, version):
    """Install the signed package, give it a key as another app does, connect and open the page from the phone."""
    sys.path.insert(0, str(ROOT / 'native/android-vpn/tests/device'))
    import remote

    device = remote.Device(serial)
    require('1' in (device.shell('getprop', 'ro.boot.qemu'), device.shell('getprop', 'ro.kernel.qemu')), 'Only for an emulator')
    with server() as own:
        for attempt in (1, 2):
            try:
                _android(remote, device, apk, version, own)
                break
            except (StartError, SystemExit, subprocess.SubprocessError) as error:       # remote.py ends with sys.exit
                print(f'Attempt {attempt}: {error}', flush=True)
                _tell(device, own)
                if attempt == 2:
                    raise StartError('The signed Android package does not connect in an emulator') from None
                device.adb('uninstall', APP, check=False)
    print(f'The signed Android package {version} connects and carries a page', flush=True)


def _tell(device, own):
    """What the server, Android and the page of the app said, for a machine that nobody can look at later. No key is in it."""
    print('The server said:\n' + '\n'.join(own.log().splitlines()[-40:]), flush=True)
    for look in (lambda: device.shell(_request(own.page) + ' 2>&1 | head -20', check=False),
                 lambda: device.shell("dumpsys connectivity | grep -E 'VPN|tun' | cut -c 1-300 | head -12", check=False),
                 lambda: '\n'.join([line[:300] for line in device.adb('logcat', '-d', check=False).splitlines()
                                    if re.search(r'proxyworkbench|libowned|AndroidRuntime|DEBUG', line)
                                    and 'AccessibilityNodeInfoDumper' not in line][-50:]),
                 lambda: str([node.get('text') for node in device.nodes() if node.get('text')])):
        try:
            print('---', look(), sep='\n', flush=True)
        except (SystemExit, subprocess.SubprocessError) as error:
            print(f'The emulator does not answer: {error}', flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    what = parser.add_subparsers(dest='what', required=True)
    what.add_parser('core').add_argument('program', type=Path)
    item = what.add_parser('container')
    item.add_argument('image')
    item.add_argument('--compose', type=Path, default=ROOT / 'compose.vpn.yml')
    item = what.add_parser('android')
    item.add_argument('apk', type=Path)
    item.add_argument('serial')
    item.add_argument('version')
    args = parser.parse_args(argv)
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        parser.error('Only for a machine of GitHub')
    try:
        if args.what == 'core':
            packed_core(args.program)
        elif args.what == 'container':
            container(args.image, args.compose)
        else:
            android(args.apk, args.serial, args.version)
    except (StartError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr, flush=True)
        print(f'::error title=The finished file does not start::{str(error).splitlines()[0]}', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
