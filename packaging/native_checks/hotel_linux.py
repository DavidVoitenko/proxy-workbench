"""Native Linux proof for hotel Wi-Fi sign-in gate in isolated network namespaces.

Creates two namespaces (``pwb-hotel-client`` and ``pwb-hotel-net``) joined by a veth pair:
* Inside ``pwb-hotel-net`` runs a fake captive portal server (302 -> /login -> 204 after login)
  and an independent unrelated-site spy server with a hit counter.
* Inside ``pwb-hotel-client`` runs ``SignInGate``: proves only the check address and the
  portal page pass, unrelated sites receive 403 Forbidden (spy counter == 0), submitting login
  triggers automatic HTTP 204 detection, gate shutdown, and VPN resume callback.

Real namespace mode refuses to run outside a disposable GitHub-hosted Linux runner as root.
Use ``--local-fake`` to run the same loopback proof safely on any developer machine.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from proxy_workbench.unblock.service import sign_in
from proxy_workbench.unblock.service.service import Service


NS_CLIENT = 'pwb-hotel-client'
NS_NET = 'pwb-hotel-net'
VETH_CLIENT = 'pwbh0'
VETH_NET = 'pwbh1'
CLIENT_IP = '198.51.100.1'
NET_IP = '198.51.100.2'


def _require_ci_linux() -> None:
    if (
        sys.platform != 'linux'
        or os.geteuid() != 0
        or os.environ.get('GITHUB_ACTIONS') != 'true'
        or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'
    ):
        raise SystemExit('Refusing to modify network namespaces outside a disposable GitHub-hosted Linux runner.')


def _ip(*args: str, check: bool = True) -> bool:
    done = subprocess.run(['ip', *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
    if check and done.returncode != 0:
        raise RuntimeError(f'ip {" ".join(args)} failed: {done.stdout.decode("utf-8", "replace")}')
    return done.returncode == 0


@contextmanager
def _namespaces():
    try:
        _ip('netns', 'add', NS_CLIENT)
        _ip('netns', 'add', NS_NET)
        _ip('link', 'add', VETH_CLIENT, 'type', 'veth', 'peer', 'name', VETH_NET)
        _ip('link', 'set', VETH_CLIENT, 'netns', NS_CLIENT)
        _ip('link', 'set', VETH_NET, 'netns', NS_NET)
        _ip('netns', 'exec', NS_CLIENT, 'ip', 'link', 'set', 'lo', 'up')
        _ip('netns', 'exec', NS_CLIENT, 'ip', 'link', 'set', VETH_CLIENT, 'up')
        _ip('netns', 'exec', NS_CLIENT, 'ip', 'addr', 'add', f'{CLIENT_IP}/24', 'dev', VETH_CLIENT)
        _ip('netns', 'exec', NS_NET, 'ip', 'link', 'set', 'lo', 'up')
        _ip('netns', 'exec', NS_NET, 'ip', 'link', 'set', VETH_NET, 'up')
        _ip('netns', 'exec', NS_NET, 'ip', 'addr', 'add', f'{NET_IP}/24', 'dev', VETH_NET)
        yield
    finally:
        _ip('netns', 'del', NS_CLIENT, check=False)
        _ip('netns', 'del', NS_NET, check=False)


async def _proxy_get(proxy_port: int, raw: bytes) -> bytes:
    reader, writer = await asyncio.open_connection('127.0.0.1', proxy_port)
    try:
        writer.write(raw)
        await writer.drain()
        return await asyncio.wait_for(reader.read(8192), timeout=5.0)
    finally:
        writer.close()


async def _run_local_fake() -> dict:
    logged_in = False
    spy_hits = 0
    resumed = False

    async def hotel(reader, writer):
        nonlocal logged_in
        head = await reader.readuntil(b'\r\n\r\n')
        path = head.decode('latin-1').split('\r\n', 1)[0].split(' ')[1]
        if path == '/generate_204':
            if logged_in:
                writer.write(b'HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n')
            else:
                loc = f'http://portal.hotel.test:{hotel_port}/login'
                writer.write(f'HTTP/1.1 302 Found\r\nLocation: {loc}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'.encode())
        elif path == '/login':
            body = b'<html>Harbor Guest Wi-Fi</html>'
            writer.write(
                b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: '
                + str(len(body)).encode()
                + b'\r\nConnection: close\r\n\r\n'
                + body
            )
        elif path == '/accept':
            logged_in = True
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
        else:
            writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        await writer.drain()
        writer.close()

    async def spy(reader, writer):
        nonlocal spy_hits
        spy_hits += 1
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 3\r\nConnection: close\r\n\r\nspy')
        await writer.drain()
        writer.close()

    hotel_srv = await asyncio.start_server(hotel, '127.0.0.1', 0)
    spy_srv = await asyncio.start_server(spy, '127.0.0.1', 0)
    hotel_port = hotel_srv.sockets[0].getsockname()[1]
    spy_port = spy_srv.sockets[0].getsockname()[1]

    with tempfile.TemporaryDirectory() as tmp:
        service = Service(Path(tmp)).open()
        try:
            async def dial(host: str, port: int):
                if host in ('check.hotel.test', 'portal.hotel.test') and port == hotel_port:
                    return await asyncio.open_connection('127.0.0.1', hotel_port)
                if host == 'outside.hotel.test' and port == spy_port:
                    return await asyncio.open_connection('127.0.0.1', spy_port)
                raise OSError('unexpected destination')

            def on_resume():
                nonlocal resumed
                resumed = True

            sess = sign_in.get_session(service)
            state = await sess.start(
                check_url=f'http://check.hotel.test:{hotel_port}/generate_204',
                max_seconds=10.0,
                poll_seconds=0.1,
                launch_browser=False,
                gate_kwargs=dict(
                    allow_host_filter=lambda h: h in ('check.hotel.test', 'portal.hotel.test', 'outside.hotel.test'),
                    upstream_connect=dial,
                    use_outside=False,
                ),
                on_resume=on_resume,
            )
            proxy_port = state['port']
            portal_resp = await _proxy_get(
                proxy_port,
                f'GET http://portal.hotel.test:{hotel_port}/login HTTP/1.1\r\nHost: portal.hotel.test:{hotel_port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            blocked_resp = await _proxy_get(
                proxy_port,
                f'GET http://outside.hotel.test:{spy_port}/leak HTTP/1.1\r\nHost: outside.hotel.test:{spy_port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            await _proxy_get(
                proxy_port,
                f'GET http://portal.hotel.test:{hotel_port}/accept HTTP/1.1\r\nHost: portal.hotel.test:{hotel_port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            for _ in range(40):
                if sess.state == 'signed_in':
                    break
                await asyncio.sleep(0.05)

            ok = (
                b'200 OK' in portal_resp
                and b'403 Forbidden' in blocked_resp
                and spy_hits == 0
                and sess.state == 'signed_in'
                and resumed is True
            )
            return dict(
                ok=ok,
                mode='local-fake',
                portal_allowed=b'200 OK' in portal_resp,
                outside_blocked=b'403 Forbidden' in blocked_resp,
                spy_hits=spy_hits,
                signed_in=sess.state == 'signed_in',
                resumed=resumed,
            )
        finally:
            await sign_in.get_session(service).stop()
            service.close()
            hotel_srv.close()
            spy_srv.close()


def _run_namespace_proof() -> dict:
    _require_ci_linux()
    with _namespaces():
        # Launch fake hotel + spy server inside NS_NET, then run client proof inside NS_CLIENT.
        server_code = f"""
import asyncio, json, sys
from pathlib import Path

logged_in = False
spy_hits = 0

async def hotel(r, w):
    global logged_in
    head = await r.readuntil(b'\\r\\n\\r\\n')
    path = head.decode('latin-1').split('\\r\\n', 1)[0].split(' ')[1]
    if path == '/generate_204':
        if logged_in:
            w.write(b'HTTP/1.1 204 No Content\\r\\nConnection: close\\r\\n\\r\\n')
        else:
            w.write(b'HTTP/1.1 302 Found\\r\\nLocation: http://{NET_IP}:18080/login\\r\\nContent-Length: 0\\r\\nConnection: close\\r\\n\\r\\n')
    elif path == '/login':
        w.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 22\\r\\nConnection: close\\r\\n\\r\\n<html>Fake Hotel</html>')
    elif path == '/accept':
        logged_in = True
        w.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\nConnection: close\\r\\n\\r\\nok')
    elif path == '/stats':
        body = json.dumps({{'spy_hits': spy_hits}}).encode()
        w.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: ' + str(len(body)).encode() + b'\\r\\nConnection: close\\r\\n\\r\\n' + body)
    else:
        w.write(b'HTTP/1.1 404 Not Found\\r\\nContent-Length: 0\\r\\nConnection: close\\r\\n\\r\\n')
    await w.drain()
    w.close()

async def spy(r, w):
    global spy_hits
    spy_hits += 1
    w.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 3\\r\\nConnection: close\\r\\n\\r\\nspy')
    await w.drain()
    w.close()

async def main():
    s1 = await asyncio.start_server(hotel, '{NET_IP}', 18080)
    s2 = await asyncio.start_server(spy, '{NET_IP}', 18081)
    async with s1, s2:
        await asyncio.sleep(30)

asyncio.run(main())
"""
        net_proc = subprocess.Popen(
            ['ip', 'netns', 'exec', NS_NET, sys.executable, '-I', '-c', server_code],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            client_code = f"""
import asyncio, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from proxy_workbench.unblock.service import sign_in
from proxy_workbench.unblock.service.service import Service

async def req(port, raw):
    r, w = await asyncio.open_connection('127.0.0.1', port)
    w.write(raw); await w.drain()
    out = await asyncio.wait_for(r.read(4096), timeout=5.0)
    w.close(); return out

async def main():
    await asyncio.sleep(0.5)
    resumed = False
    with tempfile.TemporaryDirectory() as tmp:
        svc = Service(Path(tmp)).open()
        try:
            def on_resume():
                nonlocal resumed
                resumed = True
            sess = sign_in.get_session(svc)
            st = await sess.start(
                check_url='http://{NET_IP}:18080/generate_204',
                max_seconds=10.0,
                poll_seconds=0.1,
                launch_browser=False,
                gate_kwargs=dict(allow_host_filter=lambda h: h == '{NET_IP}', use_outside=False),
                on_resume=on_resume,
            )
            # Only portal port 18080 is learned; spy port 18081 must be blocked.
            p_resp = await req(st['port'], b'GET http://{NET_IP}:18080/login HTTP/1.1\\r\\nHost: {NET_IP}:18080\\r\\nConnection: close\\r\\n\\r\\n')
            s_resp = await req(st['port'], b'GET http://{NET_IP}:18081/leak HTTP/1.1\\r\\nHost: {NET_IP}:18081\\r\\nConnection: close\\r\\n\\r\\n')
            await req(st['port'], b'GET http://{NET_IP}:18080/accept HTTP/1.1\\r\\nHost: {NET_IP}:18080\\r\\nConnection: close\\r\\n\\r\\n')
            for _ in range(40):
                if sess.state == 'signed_in': break
                await asyncio.sleep(0.05)
            # Read spy counter directly from hotel stats endpoint.
            r, w = await asyncio.open_connection('{NET_IP}', 18080)
            w.write(b'GET /stats HTTP/1.1\\r\\nHost: {NET_IP}\\r\\nConnection: close\\r\\n\\r\\n'); await w.drain()
            raw = await r.read(4096); w.close()
            stats = json.loads(raw.split(b'\\r\\n\\r\\n', 1)[1].decode())
            print(json.dumps({{
                'ok': b'200 OK' in p_resp and b'403 Forbidden' in s_resp and stats['spy_hits'] == 0 and sess.state == 'signed_in' and resumed,
                'mode': 'netns',
                'portal_allowed': b'200 OK' in p_resp,
                'outside_blocked': b'403 Forbidden' in s_resp,
                'spy_hits': stats['spy_hits'],
                'signed_in': sess.state == 'signed_in',
                'resumed': resumed,
            }}))
        finally:
            await sign_in.get_session(svc).stop()
            svc.close()

asyncio.run(main())
"""
            done = subprocess.run(
                ['ip', 'netns', 'exec', NS_CLIENT, sys.executable, '-c', client_code],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                text=True,
            )
            if done.returncode != 0:
                raise RuntimeError(done.stderr or done.stdout)
            return json.loads(done.stdout.strip().splitlines()[-1])
        finally:
            net_proc.terminate()
            net_proc.wait(timeout=5)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-fake', action='store_true', help='Run loopback fake-hotel proof without namespaces')
    args = parser.parse_args(argv)
    result = asyncio.run(_run_local_fake()) if args.local_fake else _run_namespace_proof()
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get('ok') else 2


if __name__ == '__main__':
    raise SystemExit(main())
