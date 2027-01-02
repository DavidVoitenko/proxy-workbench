"""Loopback verification of generated proxy configurations. Run with --help for modes."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import configparser
import contextlib
from contextlib import asynccontextmanager, closing
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
HOST = '127.0.0.1'
TEST_HOST = 'workbench.test'
END = b'\r\n\r\n'


def check(condition, message):
    if not condition:
        raise AssertionError(message)


class LocalServer:
    def __init__(self):
        self.handlers = set()

    async def __aenter__(self):
        self.server = await asyncio.start_server(self._accept, HOST, 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.ports.add(self.port)
        self.url = f'http://{HOST}:{self.port}'
        return self

    async def _accept(self, reader, writer):
        task = asyncio.current_task()
        self.handlers.add(task)
        try:
            async with asyncio.timeout(10):
                await self.handle(reader, writer)
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
            pass  # Clients also open idle sockets and abort probes.
        finally:
            writer.close()
            self.handlers.discard(task)

    async def __aexit__(self, *exc):
        self.ports.discard(self.port)
        self.server.close()
        for task in self.handlers:
            task.cancel()
        await asyncio.gather(*self.handlers, return_exceptions=True)
        await asyncio.wait_for(self.server.wait_closed(), 3)


class FakeTarget(LocalServer):
    ports = set()

    def __init__(self):
        super().__init__()
        self.requests = self.direct = self.encrypted = 0
        self.via_proxy = Counter()

    async def handle(self, reader, writer):
        lead = await reader.readexactly(1)
        if lead == b'\x16':  # The first byte of TLS. A client that opens a tunnel has come this far, there is no certificate.
            self.encrypted += 1
            return
        head = lead + await reader.readuntil(END)
        via = next((line.split(b':', 1)[1].strip().decode('ascii') for line in head.splitlines()
                    if line.lower().startswith(b'x-via-proxy:')), None)
        self.requests += 1
        if via is None:
            self.direct += 1
        else:
            self.via_proxy[via] += 1
        body = json.dumps({'via': via}).encode()
        writer.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nCache-Control: no-store\r\n'
                     b'Content-Type: application/json\r\nContent-Length: %d\r\n\r\n%s' % (len(body), body))
        await writer.drain()


async def relay(reader, writer):
    while chunk := await reader.read(16384):
        writer.write(chunk)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def socks_address(reader):
    kind = await reader.readexactly(1)
    if kind == b'\x03':
        length = (await reader.readexactly(1))[0]
        return (await reader.readexactly(length)).decode('ascii')
    if kind not in (b'\x01', b'\x04'):
        raise ValueError('unknown address type')
    return str(ipaddress.ip_address(await reader.readexactly(4 if kind == b'\x01' else 16)))


class FakeProxy(LocalServer):
    """Only registered test targets can be reached. Never resolve an arbitrary host."""
    ports = set()

    def __init__(self, name, *, tag_http_tunnels=False):
        super().__init__()
        self.name = name
        self.tag_http_tunnels = tag_http_tunnels
        self.connections = self.chaining_attempts = 0
        self.destinations = []

    async def handle(self, reader, writer):
        self.connections += 1
        lead = await reader.readexactly(1)
        head = None
        if lead == b'\x05':
            count = (await reader.readexactly(1))[0]
            if 0 not in await reader.readexactly(count):
                writer.write(b'\x05\xff')
                return
            writer.write(b'\x05\x00')
            if await reader.readexactly(3) != b'\x05\x01\x00':
                return
            host = await socks_address(reader)
            port = int.from_bytes(await reader.readexactly(2), 'big')
            ok = b'\x05\x00\x00\x01' + bytes(6)
            refused = b'\x05\x02' + ok[2:]
        elif lead == b'\x04':
            command, port, address = struct.unpack('!BH4s', await reader.readexactly(7))
            if command != 1:
                return
            await reader.readuntil(b'\0')
            host = str(ipaddress.ip_address(address))
            if address[:3] == bytes(3) and address[3]:
                host = (await reader.readuntil(b'\0'))[:-1].decode('ascii')
            ok, refused = b'\x00Z' + bytes(6), b'\x00[' + bytes(6)
        else:
            request = lead + await reader.readuntil(END)
            method, uri, version = request.split(b'\r\n', 1)[0].split()
            if method == b'CONNECT':
                target = urlsplit(b'//' + uri)
                ok = b'HTTP/1.1 200 Connection Established' + END
            else:
                target = urlsplit(uri)
                path = (target.path or b'/') + (b'?' + target.query if target.query else b'')
                head = b' '.join((method, path, version)) + b'\r\n' + request.split(b'\r\n', 1)[1]
                ok = b''
            host = (target.hostname or b'').decode('ascii')
            port = target.port or 80
            refused = b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0' + END

        self.destinations.append((host, port))
        if port in self.ports:
            self.chaining_attempts += 1
        if host not in (HOST, '::1', 'localhost', TEST_HOST) or port not in FakeTarget.ports:
            writer.write(refused)
            await writer.drain()
            return
        upstream, output = await asyncio.open_connection(HOST, port)
        try:
            writer.write(ok)
            await writer.drain()
            # Raw tunnels are transparent. For the known HTTP-only binary probes,
            # tag the first GET at the proxy so a direct connection stays untagged.
            if head is None and self.tag_http_tunnels:
                head = await reader.readuntil(END)
            if head is not None:
                lines = [line for line in head[:-4].split(b'\r\n')
                         if line.partition(b':')[0].lower() not in
                         (b'proxy-authorization', b'proxy-connection', b'x-via-proxy', b'connection')]
                output.write(b'\r\n'.join(lines + [b'Connection: close', b'X-Via-Proxy: ' + self.name.encode()]) + END)
                await output.drain()
            upload = asyncio.create_task(relay(reader, output))
            try:
                await relay(upstream, writer)
            finally:
                upload.cancel()
                await asyncio.gather(upload, return_exceptions=True)
        finally:
            output.close()


async def request(port, target, *, socks=False, path='/', tunnel=False):
    """One page through a local port. ``socks`` is False, 4 or 5, ``tunnel`` asks with CONNECT as browsers do for HTTPS."""
    async with asyncio.timeout(6):
        reader, writer = await asyncio.open_connection(HOST, port)
        try:
            if tunnel:
                place = f'{HOST}:{target.port}'
                writer.write(f'CONNECT {place} HTTP/1.1\r\nHost: {place}'.encode() + END)
                answer = await reader.readuntil(END)
                if not re.match(rb'HTTP/1\.[01] 200 ', answer):
                    return answer
            elif socks == 4:
                writer.write(b'\x04\x01' + struct.pack('!H', target.port) + socket.inet_aton(HOST) + b'\0')
                if (await reader.readexactly(8))[1] != 90:
                    return b''
            elif socks:
                writer.write(b'\x05\x01\x00')
                if await reader.readexactly(2) != b'\x05\x00':
                    return b''
                writer.write(b'\x05\x01\x00\x01' + socket.inet_aton(HOST) + struct.pack('!H', target.port))
                if await reader.readexactly(3) != b'\x05\x00\x00':
                    return b''
                await socks_address(reader)
                await reader.readexactly(2)
            uri = path if socks or tunnel else target.url + path
            writer.write(f'GET {uri} HTTP/1.1\r\nHost: {HOST}:{target.port}\r\nConnection: close\r\n\r\n'.encode())
            await writer.drain()
            return await reader.read()
        finally:
            writer.close()


def render(fmt, rows):
    from proxy_workbench.proxies.export.programs import render_program

    return render_program(fmt, rows).content.encode('utf-8')


def forms():
    rows = [{'proxy': 'http://192.0.2.1:8001'}, {'proxy': 'socks5://192.0.2.2:8002'}]
    for fmt in ('surge', 'quantumult'):
        for selected in (rows, []):
            text = render(fmt, selected).decode()
            config = configparser.ConfigParser(allow_no_value=True, interpolation=None, delimiters=('=',))
            config.read_string(text)
            if fmt == 'surge':
                check(config.sections() == ['Proxy', 'Proxy Group', 'Rule'], 'Surge sections')
                check(len(config['Proxy']) == len(selected), 'Surge proxy count')
                check(('final,auto' if selected else 'final,reject') in config['Rule'], 'Surge final rule')
                if selected:
                    check('url-test' in config['Proxy Group']['auto'], 'Surge selection group')
            else:
                expected = ['server_local', 'policy', 'filter_local'] if selected else ['server_local', 'filter_local']
                check(config.sections() == expected, 'Quantumult X sections')
                check(len(config['server_local']) == len(selected), 'Quantumult X server count')
                check(('final, auto' if selected else 'final, reject') in config['filter_local'], 'Quantumult X rule')
                if selected:
                    check(config['policy']['static'] == 'auto, p1, p2', 'Quantumult X selection policy')
            if not selected:
                check(not re.search(r'\bdirect\b', text, re.I), f'{fmt} falls back to DIRECT')
    print('Surge and Quantumult X: checked by form only (no Linux binary exists).')


def parity(home):
    import httpx
    from proxy_workbench.proxies.checks import engine
    from proxy_workbench.proxies.export import programs, service
    from proxy_workbench.web.api import server as api
    from tests.support import web_support as web, workbench_support as fixtures

    with closing(engine.open_db(home / 'proxies.sqlite3')) as db:
        profile = fixtures.store_profile(db, web.profile_id(), web.PROFILE_CONFIG)
        for i, scheme in enumerate(('http', 'socks5', 'socks4'), 1):
            proxy = f'{scheme}://192.0.2.{i}:800{i}'
            fixtures.add_candidate(db, proxy)
            fixtures.store_result(db, (profile, proxy, web.measurement(proxy, latency=i * 10, age=1)))
        db.commit()
        engine.export(db, profile, home / 'exports', active_profile_path=home / 'last-profile.txt')
        # A fresh identity restricted to this temporary database. No user configuration.
        issued = api.apikeys.ApiKeyManager(db).bootstrap_admin(
            local_trusted=True, name='test-export', permissions=engine.local_admin_permissions())
    rows = service.load_snapshot(home / 'exports', now=time.time()).rows
    check(len(rows) == 3, 'expected three published measurements')
    gui_errors = []
    with closing(web.ServerFixture(home)) as gui, api.make_api_server(home, port=0) as api_server:
        thread = threading.Thread(target=api_server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f'http://{HOST}:{api_server.server_port}', timeout=10) as client:
                for fmt in programs.PROGRAM_FORMAT_KEYS:
                    reference = programs.render_program(fmt, rows)
                    expected = reference.content.encode()
                    legacy = client.get('/proxies', params={'format': fmt}).raise_for_status()
                    check(int(legacy.headers['X-Export-Skipped']) == reference.skipped, f'{fmt} skipped count')
                    check(legacy.content == expected, f'{fmt} legacy API differs')
                    headers = {'Authorization': f'Bearer {issued.secret}'}
                    created = client.post('/v1/exports', json={'kind': 'published', 'format': fmt},
                                          headers={**headers, 'Idempotency-Key': f'export-{fmt}'})
                    artifact = created.raise_for_status().json()
                    artifact_id = artifact['artifact_id']
                    artifact_file = artifact['file']
                    check(artifact_file == reference.filename, f'{fmt} artifact filename')
                    path = f'/v1/exports/{artifact_id}/download/{artifact_file}'
                    downloaded = client.get(path, headers=headers).raise_for_status()
                    check(downloaded.content == expected, f'{fmt} artifact differs')
                    cli = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'get', '--data', str(home),
                                          '--format', fmt], cwd=ROOT, capture_output=True, timeout=30, check=True)
                    check(cli.stdout == expected, f'{fmt} CLI differs')
                    download = gui.client.get(f'/api/download/program/{fmt}')
                    if download.status_code != 200 or download.content != expected:
                        gui_errors.append(f'{fmt} (HTTP {download.status_code})')
                    else:
                        print(f'{fmt} parity OK, {reference.skipped} skipped')
        finally:
            api_server.shutdown()
            thread.join(3)
    check(not gui_errors, 'GUI downloads differ: ' + ', '.join(gui_errors))


def available(name, present, required):
    if present:
        return True
    check(not required, f'missing dependency: {name}')
    print(f'SKIP {name} (not installed)')
    return False


async def run_process(command, *, timeout=25, **kwargs):
    proc = await asyncio.create_subprocess_exec(*command, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE, **kwargs)
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout)
        return proc.returncode, stdout, stderr
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def gateway_clients(home, required):
    from proxy_workbench.gateway import server
    from tests.support.gateway_support import write_export

    class ObservedGateway(server.Gateway):
        # Record decisions without retaining any client credentials.
        accepted = rejected = False

        def _client_authenticated(self, user, password, writer):
            allowed = super()._client_authenticated(user, password, writer)
            if user == b'workbench' and password:
                if allowed:
                    self.accepted = True
                else:
                    self.rejected = True
            return allowed

    examples = ROOT / 'examples' / 'gateway-clients'
    commands = {}
    if available('java', shutil.which('java'), required):
        commands['java'] = ['java', examples / 'GatewayClient.java']
    if available('dotnet', shutil.which('dotnet'), required):
        project = home / 'Gateway.csproj'
        project.write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                           '<OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework>'
                           '</PropertyGroup></Project>')
        shutil.copyfile(examples / 'GatewayClient.cs', home / 'Program.cs')
        code, *output = await run_process(['dotnet', 'build', project, '-p:NuGetAudit=false'], timeout=120)
        check(code == 0, 'dotnet build failed: ' + b''.join(output)[-1000:].decode(errors='replace'))
        commands['dotnet'] = ['dotnet', home / 'bin/Debug/net8.0/Gateway.dll']
    php = shutil.which('php')
    has_curl = php and (await run_process([php, '-r', 'exit((int)!extension_loaded("curl"));']))[0] == 0
    if available('PHP with curl', has_curl, required):
        commands['php'] = [php, examples / 'gateway_client.php']
    node = shutil.which('node')
    if node:
        for directory in (examples, Path(os.environ.get('RUNNER_TEMP', home))):
            if (await run_process([node, '-e', 'require.resolve("puppeteer")'], cwd=directory))[0] == 0:
                script = examples / 'puppeteer.mjs'
                if directory != examples:
                    # ESM resolves dependencies from the script's ancestors.
                    script = Path(shutil.copy(script, home))
                commands['puppeteer'] = [node, script]
                break
    available('Node with Puppeteer', 'puppeteer' in commands, required)

    async with FakeTarget() as target, FakeProxy('p1') as proxy:
        write_export(home, [proxy.url])
        pool = server.Pool(home)
        pool.refresh()
        for name, command in commands.items():
            for scheme, correct in (('http', True), ('http', False), ('https', True), ('https', False)):
                # Isolate each runtime from the gateway's per-client failure backoff.
                gateway = ObservedGateway(pool, private=True, token='right-pw-test', attempts=1)
                listener = await asyncio.start_server(gateway.handle, HOST, 0)
                port = listener.sockets[0].getsockname()[1]
                before = proxy.connections, target.requests, target.encrypted
                inherit = ('PATH', 'HOME', 'TMPDIR', 'DOTNET_ROOT', 'DOTNET_CLI_TELEMETRY_OPTOUT',
                           'PUPPETEER_CACHE_DIR', 'PUPPETEER_EXECUTABLE_PATH', 'SystemRoot',
                           'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY',
                           'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy')
                env = {key: os.environ[key] for key in inherit if key in os.environ}
                env.update(PROXY_WORKBENCH_GATEWAY=f'http://{HOST}:{port}',
                           PROXY_WORKBENCH_GATEWAY_TOKEN='right-pw-test' if correct else 'wrong-pw-test',
                           PROXY_WORKBENCH_TEST_URL=f'{scheme}://{HOST}:{target.port}/gateway')
                try:
                    code, stdout, stderr = await run_process(command, env=env, timeout=35)
                finally:
                    listener.close()
                    await gateway.shutdown(0)
                    await asyncio.wait_for(listener.wait_closed(), 3)
                after = proxy.connections, target.requests, target.encrypted
                label = f'{name}, {scheme}, {"right" if correct else "wrong"} password (exit {code}, {before} {after}): ' \
                        + stderr[-800:].decode(errors='replace')
                if not correct:
                    check(code != 0 and gateway.rejected and not gateway.accepted and before == after, label)
                elif scheme == 'http':
                    check(code == 0 and b'HTTP 200' in stdout and gateway.accepted and after[0] > before[0]
                          and after[1] > before[1], label)
                else:
                    # The password opened the tunnel, and a page without a certificate is still refused.
                    check(code != 0 and gateway.accepted and after[0] > before[0] and after[2] > before[2], label)
                check(target.direct == proxy.chaining_attempts == 0, f'{name} bypassed the gateway')
            print(f'{name} gateway authentication OK, page and tunnel, right and wrong password')


@asynccontextmanager
async def running(command, port, directory):
    # Refuse to test an unrelated service already bound to this config's port.
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((HOST, port))
    with (directory / 'process.log').open('w+b') as log:
        proc = await asyncio.create_subprocess_exec(*command, cwd=directory, stdout=log, stderr=log)
        try:
            async with asyncio.timeout(10):
                while True:
                    check(proc.returncode is None, f'{command[0]} exited during startup')
                    try:
                        _, writer = await asyncio.open_connection(HOST, port)
                    except OSError:
                        await asyncio.sleep(.05)
                    else:
                        writer.close()
                        break
            yield
            check(proc.returncode is None, f'{command[0]} stopped while handling requests')
        except Exception:
            log.seek(0)
            print(log.read()[-1500:].decode(errors='replace'), file=sys.stderr)
            raise
        finally:
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 4)
                except TimeoutError:
                    proc.kill()
                    await proc.wait()


def server_command(fmt, config):
    directory = config.parent
    if fmt == '3proxy':
        return ['3proxy', config]
    if fmt == 'squid':
        wrapper = directory / 'squid-wrapper.conf'
        wrapper.write_text(f'pid_filename none\ncache_log {directory}/cache.log\naccess_log none\n'
                           f'cache_store_log none\ncoredump_dir {directory}\nshutdown_lifetime 0 seconds\n'
                           f'include {config}\n')
        return ['squid', '-N', '-f', wrapper]
    if fmt == 'nginx':
        wrapper = directory / 'nginx.conf'
        module = Path('/usr/lib/nginx/modules/ngx_stream_module.so')
        load = f'load_module {module};\n' if module.is_file() else ''
        wrapper.write_text(load + f'daemon off;\nmaster_process off;\npid {directory}/nginx.pid;\n'
                           f'error_log stderr;\nevents {{}}\ninclude {config};\n')
        return ['nginx', '-p', str(directory) + '/', '-e', 'stderr', '-c', wrapper]
    if fmt == 'glider':
        return ['glider', '-config', config]
    if fmt == 'xray':
        return ['xray', 'run', '-c', config]
    raise ValueError(fmt)


def verify_routes(label, target, proxies, count=None):
    """Every request took exactly one proxy, every proxy had its turn, and nothing went out directly."""
    check(not any(proxy.chaining_attempts for proxy in proxies),
          f'{label} chained proxies: {[proxy.destinations for proxy in proxies]}, target {target.port}')
    check(not target.direct, f'{label} sent {target.direct} requests directly')
    if proxies:
        check(all(target.via_proxy[proxy.name] for proxy in proxies), f'{label} missing route: {target.via_proxy}')
    else:
        check(not target.requests, f'{label} reached the target with an empty config')
    if count is not None:
        check(target.requests == count, f'{label} expected {count} requests, got {target.requests}')
    print(f'{label} OK, via={dict(target.via_proxy)}, direct=0, chains=0')


GONE = {'proxy': 'http://gone.invalid:8080'}  # A name that no longer exists, as free lists are full of them.


def configure(fmt, rows, config):
    result = render(fmt, rows)
    config.write_bytes(result)
    if fmt == 'prometheus':
        config.with_name('prometheus.yml').write_text(
            f'scrape_configs:\n  - job_name: test\n    file_sd_configs:\n      - files: ["{config}"]\n')


async def check_discovery(rows, config):
    configure('prometheus', rows, config)
    code, _, error = await run_process(['promtool', 'check', 'config', config.with_name('prometheus.yml')])
    check(code == 0, error.decode(errors='replace'))
    entries = json.loads(config.read_bytes())
    check([item for group in entries for item in group['targets']] ==
          [row['proxy'].partition('://')[2] for row in rows], 'wrong discovery targets')
    print(f'promtool OK, {len(entries)} targets')


async def check_proxychains(target, config, rounds, per_run):
    for index in range(rounds):
        # round_robin_chain starts again in each process, so one process opens a connection for each proxy.
        urls = [f'{target.url}/{index}/{i}' for i in range(max(per_run, 1))]
        code, output, _ = await run_process(['proxychains4', '-f', config, 'curl', '-q', '-fsS',
                                             '--max-time', '6', '--fail-early', *urls])
        if per_run:
            check(code == 0 and output.count(b'"via"') == per_run, 'proxychains requests failed')
        else:
            check(code != 0, 'proxychains accepted an empty export')


async def check_ports(fmt, target, listen, rounds, *, closed=False, some=False):
    """Ask each local port the file opens. HTTP ports are asked for a page and for a tunnel."""
    done = 0
    for address in listen:
        parts = urlsplit(address)
        socks = {'socks5': 5, 'socks4': 4}.get(parts.scheme, False)
        for tunnel in ((False,) if socks else (False, True)):
            for i in range(rounds):
                try:
                    reply = await request(parts.port, target, socks=socks, tunnel=tunnel, path=f'/request-{i}')
                except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError, TimeoutError):
                    if not closed and not some:
                        raise
                    reply = b''
                good = re.match(rb'HTTP/1\.[01] 200 ', reply) and b'"via"' in reply
                if closed:
                    check(not reply or re.match(rb'HTTP/1\.[01] [45]\d\d', reply),
                          f'{fmt} returned success with an empty config')
                elif not some:
                    check(good, f'{fmt} request {i + 1} at {address} failed: {reply[:60]!r}')
                done += bool(good)
    return done


async def check_binary(fmt, case, config):
    """One program with one list: two HTTP proxies, one of every kind it takes, a dead name, or nothing."""
    from proxy_workbench.proxies.export import formats, programs

    kinds = {'http': ('http', 'http'), 'gone': ('http', 'http'), 'empty': (),
             'kinds': [kind for kind in programs.resolve_program(fmt).schemes if kind not in ('https', 'socks5h')]}[case]
    async with contextlib.AsyncExitStack() as stack:
        target = await stack.enter_async_context(FakeTarget())
        proxies = [await stack.enter_async_context(FakeProxy(f'p{i}', tag_http_tunnels=True))
                   for i in range(1, len(kinds) + 1)]
        rows = [{'proxy': f'{kind}://{HOST}:{proxy.port}'} for kind, proxy in zip(kinds, proxies)]
        label = f'{fmt} {case}'
        if fmt == 'prometheus':
            return await check_discovery(rows + [GONE] * (case == 'gone'), config)
        result = programs.render_program(fmt, rows + [GONE] * (case == 'gone'))
        numbers = result.skipped_reasons['host_name']
        check(numbers == (case == 'gone' and fmt in ('3proxy', 'nginx', 'proxychains')), f'{label}: names {numbers}')
        config.write_bytes(result.content.encode())
        if fmt == 'proxychains':
            await check_proxychains(target, config, 3, len(rows))
            return verify_routes(label, target, proxies, 3 * len(rows))
        listen = result.listen or (('socks5://127.0.0.1:1080',) if fmt == 'xray' else
                                   (f'http://127.0.0.1:{formats.NGINX_PORTS["http"]}',))
        rounds = 1 if case == 'empty' else 12
        some = case == 'gone' and not numbers
        command = server_command(fmt, config)
        async with running(command, urlsplit(listen[0]).port, config.parent):
            done = await check_ports(fmt, target, listen, rounds, closed=case == 'empty', some=some)
        if some:
            # These programs keep the name. It may cost a request, and never stops the program.
            check(done and not target.direct, f'{label} did not work at all')
            return print(f'{label} OK, {done} requests arrived, via={dict(target.via_proxy)}, direct=0')
        verify_routes(label, target, proxies, done)


async def binaries(home, required):
    from proxy_workbench.proxies.export.programs import resolve_program

    for fmt in ('3proxy', 'squid', 'nginx', 'glider', 'xray', 'proxychains', 'prometheus'):
        binary = {'proxychains': 'proxychains4', 'prometheus': 'promtool'}.get(fmt, fmt)
        if not available(binary, shutil.which(binary), required):
            continue
        if fmt == 'proxychains' and not available('curl', shutil.which('curl'), required):
            continue
        for case in ('http', 'kinds', 'gone', 'empty'):
            with tempfile.TemporaryDirectory(dir=home) as directory:
                await check_binary(fmt, case, Path(directory) / resolve_program(fmt).filename)


async def curl_script(home, required):
    """The script asks one page through each proxy. The fake proxies write down the question and refuse it."""
    if not available('curl', shutil.which('curl') and shutil.which('sh'), required):
        return
    async with FakeProxy('p1') as p1, FakeProxy('p2') as p2, FakeProxy('p3') as p3:
        script = home / 'proxies-curl.sh'
        kinds = (('http', p1), ('socks5h', p2), ('socks4', p3))
        script.write_bytes(render('curl', [{'proxy': f'{kind}://{HOST}:{proxy.port}'} for kind, proxy in kinds[:2]]))
        code, output, _ = await run_process(['sh', script])
        check(output.decode().splitlines() == [f'000 {kind}://{HOST}:{proxy.port}' for kind, proxy in kinds[:2]],
              f'curl script: {output!r}')
        for proxy in (p1, p2):
            check(proxy.destinations == [('example.com', 443)], f'curl script asked {proxy.destinations}')
        script.write_bytes(render('curl', []))
        code, output, _ = await run_process(['sh', script])
        check(code == 1 and not output, 'an empty curl script must stop with an error')
    print('curl script OK, each line used its own proxy')


def chromium_check(fmt, config, names, target_port, extension, required):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return available('playwright', False, required)
    with sync_playwright() as pw:
        chrome = fmt == 'playwright' and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
        if not chrome and not available('Chromium', Path(pw.chromium.executable_path).is_file(), required):
            return False
        # A non-loopback hostname avoids Chromium's implicit localhost exclusion.
        # If the browser goes direct, it still reaches our target and is counted.
        args = [f'--host-resolver-rules=MAP {TEST_HOST} {HOST}, MAP * ~NOTFOUND, EXCLUDE {HOST}']

        def visit(page, name):
            address = f'http://{TEST_HOST}:{target_port}/{name}'
            if name == 'blocked':
                try:
                    page.goto(address, timeout=12000)
                except Error as error:
                    return check('ERR_PROXY_CONNECTION_FAILED' in str(error), f'{fmt}: {error}')
                raise AssertionError(f'{fmt} opened a page without a proxy')
            response = page.goto(address, timeout=12000)
            check(response and response.status == 200 and response.json() == {'via': name},
                  f'{fmt} failed to use {name}')

        if fmt == 'playwright':
            entries = json.loads(config.read_bytes())
            check(len(entries) == len(names), 'wrong number of Playwright proxies')
            for name, entry in zip(names, entries):
                browser = pw.chromium.launch(headless=True, channel='chrome' if chrome else None,
                                             proxy=entry, args=args)
                try:
                    visit(browser.new_page(), name)
                finally:
                    browser.close()
        else:
            args.extend([f'--disable-extensions-except={extension}', f'--load-extension={extension}'])
            context = pw.chromium.launch_persistent_context(str(config.parent / 'profile'), headless=True,
                                                            channel='chromium', args=args)
            try:
                worker = next(iter(context.service_workers), None) or context.wait_for_event('serviceworker',
                                                                                           timeout=15000)
                options = context.new_page()
                options.goto(f'chrome-extension://{urlsplit(worker.url).netloc}/options.html', timeout=15000)

                def invoke(method, *arguments):
                    # The same extension messages used by ZeroOmega's restore and profile UI.
                    return options.evaluate("""async request => {
                        const reply = await chrome.runtime.sendMessage(request);
                        if (!reply || reply.error) throw Error(request.method + ' failed');
                        return reply.result;
                    }""", {'method': method, 'args': list(arguments)})

                invoke('reset', config.read_text(encoding='utf-8'))
                restored = invoke('getAll')
                for name in names:
                    check(restored['+' + name]['name'] == name, f'ZeroOmega missing {name}')
                    invoke('applyProfile', name)
                    visit(context.new_page(), name)
            finally:
                context.close()
    return True


async def browsers(fmt, home, extension, required):
    if fmt == 'zeroomega':
        if not available('unpacked ZeroOmega', extension and (extension / 'manifest.json').is_file(), required):
            return
        extension = extension.resolve()
    kinds = ('http', 'socks5') if fmt == 'playwright' else ('http', 'socks5', 'socks4')
    for case in (kinds, ()):
        async with contextlib.AsyncExitStack() as stack:
            target = await stack.enter_async_context(FakeTarget())
            proxies = [await stack.enter_async_context(FakeProxy(f'p{i}', tag_http_tunnels=True))
                       for i in range(1, len(case) + 1)]
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=home)))
            config = folder / ('playwright.json' if fmt == 'playwright' else 'zeroomega.bak')
            config.write_bytes(render(fmt, [{'proxy': f'{kind}://{HOST}:{proxy.port}'}
                                            for kind, proxy in zip(case, proxies)]))
            names = [proxy.name for proxy in proxies] or ['blocked']
            if not await asyncio.to_thread(chromium_check, fmt, config, names, target.port, extension, required):
                return
            verify_routes(f'{fmt} {"kinds" if case else "empty"}', target, proxies)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--forms', action='store_true', help='check Surge and Quantumult X structure')
    parser.add_argument('--parity', action='store_true', help='compare GUI, CLI and both APIs with the renderer')
    parser.add_argument('--binaries', action='store_true', help='run installed proxy programs and promtool')
    parser.add_argument('--playwright', action='store_true', help='use Chromium with the exported proxies')
    parser.add_argument('--zeroomega', action='store_true', help='restore and apply both extension profiles')
    parser.add_argument('--zeroomega-dir', type=Path, help='unpacked ZeroOmega directory')
    parser.add_argument('--gateway-clients', action='store_true', help='exercise gateway clients with both passwords')
    parser.add_argument('--require-all', action='store_true', help='fail if any requested dependency is missing')
    args = parser.parse_args()
    if not any((args.forms, args.parity, args.binaries, args.playwright, args.zeroomega, args.gateway_clients)):
        parser.error('choose at least one check')
    if args.forms:
        forms()
    if args.parity:
        with tempfile.TemporaryDirectory() as directory:
            parity(Path(directory))
    if args.binaries:
        with tempfile.TemporaryDirectory() as directory:
            await curl_script(Path(directory), args.require_all)
            await binaries(Path(directory), args.require_all)
    for fmt in ('playwright', 'zeroomega'):
        if getattr(args, fmt):
            with tempfile.TemporaryDirectory() as directory:
                await browsers(fmt, Path(directory), args.zeroomega_dir, args.require_all)
    if args.gateway_clients:
        with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP')) as directory:
            await gateway_clients(Path(directory), args.require_all)


if __name__ == '__main__':
    asyncio.run(main())
