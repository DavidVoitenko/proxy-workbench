"""Fixed, foreground-only Linux worker for the approved SSH session.

The interpreter gets this exact program as its command. Session values
and the pinned release archive travel on standard input, never in argv.
The worker has no facility to select a command, installation path or URL.
"""

# Upstream release asset digests for the standard Linux builds.
VERSION = '1.14.9'
ARCHIVES = {
    'arm64': (29467651, '4b5430e10694163a03abe0781213a4e1d9120394c21b65edcd6337d1b3a0d505'),
    'amd64': (32066841, '24cadd90f6907ea0c5786a7dd61a3bfc1aa6b6fd0c4455fcf8737b57f6018f33'),
}

PROGRAM = f'VERSION = {VERSION!r}\nARCHIVES = {ARCHIVES!r}\n' + r'''
import contextlib
import ctypes
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import platform
import select
import signal
import socket
import ssl
import stat
import subprocess
import sys
import tarfile
import tempfile
import time


def require(ok):
    if not ok:
        raise ValueError()


def owned(path, directory=False):
    info = path.lstat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o7077)
    if directory:
        require(stat.S_ISDIR(info.st_mode))
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 65536)


def install(arch, binary):
    size, digest = ARCHIVES[arch]
    raw = sys.stdin.buffer.read(size)
    require(len(raw) == size and hashlib.sha256(raw).hexdigest() == digest)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tar:
        member = tar.getmember('sing-box-' + VERSION + '-linux-' + arch + '/sing-box')
        require(member.isfile() and 0 < member.size <= 128 * 1024**2)
        with tar.extractfile(member) as source, binary.open('xb') as dest:
            while True:
                chunk = source.read(512 * 1024)
                if not chunk:
                    break
                dest.write(chunk)
            require(dest.tell() == member.size)
    binary.chmod(0o700)


def terminate_on_disconnect():
    # The core should also die if the supervisor is killed abruptly.
    parent = os.getppid()
    if parent == 1 or ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        os._exit(125)


def listening(child, address, port):
    root = Path('/proc') / str(child.pid)
    sockets = set()
    for item in (root / 'fd').iterdir():
        with contextlib.suppress(FileNotFoundError):
            sockets.add(os.readlink(item))
    expected = socket.inet_aton(address)[::-1].hex().upper() + (':%04X' % port)
    for kind, state in (('tcp', '0A'), ('udp', '07')):
        rows = [line.split() for line in (root / 'net' / kind).read_text().splitlines()[1:]]
        if not any(row[1] == expected and row[3] == state and 'socket:[' + row[9] + ']' in sockets
                   for row in rows):
            return False
    return True


def reply(sock, context, settings):
    with sock:
        sock.settimeout(2)
        with context.wrap_socket(sock, server_side=True) as stream:
            head = b''
            deadline = time.monotonic() + 2
            while len(head) < 8192 and b'\r\n\r\n' not in head:
                if time.monotonic() >= deadline:
                    return
                more = stream.recv(8192 - len(head))
                if not more:
                    return
                head += more
            lines = head.split(b'\r\n')
            expected = ('GET ' + settings['path'] + ' HTTP/1.1').encode()
            hosts = [v.split(b':',1)[1].strip() for v in lines[1:] if v.lower().startswith(b'host:')]
            if (not head.endswith(b'\r\n\r\n') or not hmac.compare_digest(lines[0], expected)
                    or hosts != [settings['authority'].encode()]):
                stream.sendall(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                return
            body = settings['body'].encode('ascii')
            stream.sendall(b'HTTP/1.1 200 OK\r\nCache-Control: no-store\r\nContent-Type: text/plain\r\n'
                           b'Connection: close\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)


def stop(*_):
    raise TimeoutError()


def config(root, value):
    # The proxy can carry TCP only to the exact approved service. Unknown
    # names, IP literals, other ports and UDP relay requests are rejected.
    base = dict(listen=value['server'], listen_port=value['port'])
    tls = dict(enabled=True, certificate_path=str(root / 'fullchain.pem'),
               key_path=str(root / 'key.pem'), alpn=['h3'])
    return dict(log=dict(disabled=True), inbounds=[
        dict(type='hysteria2', tag='quic', tls=tls, users=[dict(password=value['quic'])], **base),
        dict(type='shadowsocks', tag='tcp', method='2022-blake3-aes-256-gcm',
             network='tcp', password=value['tcp'], **base),
    ], outbounds=[dict(type='direct', tag='service')], route=dict(rules=[
        dict(domain=[value['site']], network='tcp', port=443, action='route', outbound='service',
             override_address=value['destination'], override_port=443),
        dict(action='reject'),
    ]))


def serve(folder, root, settings):
    binary = folder / 'sing-box'
    install(settings['arch'], binary)
    name, port = settings['server'], settings['port']
    profile = folder / 'server.json'
    profile.write_text(json.dumps(config(root, settings)))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(str(root / 'fullchain.pem'), str(root / 'key.pem'), password='')
    env = dict(HOME=str(folder), TMPDIR=str(folder), PATH='/usr/bin:/bin')
    flags = dict(cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL)
    subprocess.run([binary, 'check', '-c', profile], check=True, timeout=8, **flags)
    with socket.socket() as listener:
        listener.bind((name, settings['https_port']))
        listener.listen(8)
        listener.settimeout(1)
        child = subprocess.Popen([binary, 'run', '-c', profile], preexec_fn=terminate_on_disconnect, **flags)
        try:
            due = time.monotonic() + 10
            while not listening(child, name, port):
                require(child.poll() is None and time.monotonic() < due)
                if select.select([0], [], [], .05)[0]:
                    return
            signal.alarm(settings['seconds'] + 4)
            due = time.monotonic() + settings['seconds']
            print('ready', flush=True)
            while time.monotonic() < due:
                require(child.poll() is None)
                ready = select.select([0, listener], [], [], min(.3, max(0, due - time.monotonic())))[0]
                if 0 in ready:
                    break
                if listener in ready:
                    with contextlib.suppress(OSError):
                        reply(listener.accept()[0], tls, settings)
        finally:
            signal.alarm(0)
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(3)


def main():
    require(sys.platform == 'linux' and os.getuid() == os.geteuid() != 0)
    os.umask(0o077)
    for sig in (signal.SIGALRM, signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, stop)
    signal.alarm(120)
    root = Path.home() / '.proxy-workbench-host'
    require(root.resolve(strict=True) == root)
    owned(root, True)
    for filename in ('fullchain.pem', 'key.pem'):
        owned(root / filename)
    arch = {'aarch64':'arm64', 'x86_64':'amd64'}[platform.machine()]
    settings = json.loads(sys.stdin.buffer.readline(16384))
    require(arch == settings['arch'] and 30 <= settings['seconds'] <= 3600)
    with tempfile.TemporaryDirectory(prefix='session-', dir=root) as name:
        serve(Path(name), root, settings)
    print('closed', flush=True)


try:
    main()
except Exception:
    sys.exit(1)
'''
