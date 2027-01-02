"""One reviewed, temporary CONNECT port in the Desktop group manager."""
from __future__ import annotations

import asyncio
from concurrent.futures import Future
import hashlib
import ipaddress
import json
import re
import secrets
import threading
from urllib.parse import urlsplit

from proxy_workbench.gateway import server as gateway
from . import route_pac
from proxy_workbench.base import route_policy
from proxy_workbench.base.browser_origin import public_ipv4
from proxy_workbench.gateway.group_ports import HOST, GroupPortError

_MAX_CLIENTS = 32
_MAX_HEAD = 16384
_IDLE = 90      # seconds without a byte in either direction
_FAILURE = b'HTTP/1.1 %s\r\nConnection: close\r\nContent-Length: 0\r\n\r\n'


def _pins(rules, addresses):
    """The JSON and PAC approvals alone can never authorize a socket dial."""
    required = {name: mode for name, mode, _ in rules if mode in ('direct', 'local-direct')}
    try:
        if type(addresses) is not dict or set(addresses) != set(required):
            raise ValueError
        pins = {}
        for name, mode in required.items():
            value = addresses[name]
            if type(value) is not str or len(value) > 21:
                raise ValueError
            addr, _, number = value.partition(':')
            ip = ipaddress.IPv4Address(addr)
            if not re.fullmatch('[1-9][0-9]{0,4}', number) or int(number) > 65535:
                raise ValueError
            if mode == 'direct':
                public_ipv4(addr)
            elif (not route_pac._local_device(ip)
                  or isinstance(route_policy._host(name), ipaddress.IPv4Address) and name != addr):
                raise ValueError
            pins[name] = (addr, int(number))
        return pins
    except ValueError:
        raise ValueError('address_approval_required') from None


def _destination(head):
    lines = head[:-4].split(b'\r\n')
    method, target, version = lines[0].split(b' ')
    if (method != b'CONNECT' or version not in (b'HTTP/1.1', b'HTTP/1.0')
            or not re.fullmatch(rb'[^:]+:[1-9][0-9]{0,4}', target)):
        raise ValueError
    authority = target.decode('ascii')
    host, port = route_policy._authority(authority, 443)
    fields = []
    for line in lines[1:]:
        name, _ = gateway._http_field(line)
        if name in (b'content-length', b'transfer-encoding', b'trailer', b'upgrade', b'expect'):
            raise ValueError
        fields.append((name, line))
    route_policy.http_target(authority, fields, str(host), port, 443)
    return str(host), port


def _target_port(target):
    if '://' in target:
        url = urlsplit(target)
        return route_policy._authority(url.netloc, 443 if url.scheme == 'https' else 80)[1]
    if target.count(':') > 1 and not target.startswith('['):
        return 443
    return route_policy._authority(target, 443)[1]


def review(manager, payload, result, plan):
    rules, ports, _, _ = plan
    if not ports:
        raise ValueError('group_approval_required')
    pins = _pins(rules, payload['approved_address'])
    if payload['own_targets'] is not True:
        raise ValueError('owner_approval_required')
    auth = ['connect-v1', result['confirm'], payload['id'], pins]
    result['confirm'] = hashlib.sha256(json.dumps(auth, sort_keys=True).encode()).hexdigest()
    if payload['action'] == 'router-start' and payload['confirm'] != result['confirm']:
        raise ValueError('confirmation_mismatch')
    router = Router(manager, plan, pins)
    target = payload['target']
    result['decision'] = router.decide(str(route_policy._target(target)), _target_port(target))
    router.verify()
    if payload['action'] == 'router-start':
        if manager._router is not None:
            raise ValueError('router_active')
        manager._router = router
        try:
            router.start()
            router.verify()
            result['router'] = router.status()
        except (ValueError, RuntimeError, OSError):
            manager._stop_router()
            raise GroupPortError('port_unavailable') from None
    return result


class Router:
    def __init__(self, manager, plan, pins):
        self.manager = manager
        self.rules, self.ports, self.groups, self.compiled = plan
        self.pins = pins
        self.bindings = {key: manager._current_binding(key) for key in self.ports}
        self.session = secrets.token_hex(16)
        self.port = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._worker, name='pwb-client-routes', daemon=True)
        self._ready = Future()

    def verify(self):
        if self._stop.is_set():
            raise ValueError('group_not_running_or_mismatch')
        # A manager-owned checkpoint may update the traffic counters, but
        # only a stopped group can change its settings. Reject external edits.
        self.manager._check_config()
        for key, binding in self.bindings.items():
            if (not binding or self.manager._current_binding(key) is not binding
                    or self.manager._listeners.get(key) is not binding.listener
                    or binding.group_id != key or binding.port != self.ports[key]):
                raise ValueError('group_not_running_or_mismatch')

    def decide(self, host, port):
        decision = route_pac._decision(host, self.rules, self.ports, self.groups, self.compiled)
        if decision.get('group_policy', {}).get('action') == 'block':
            decision.update(action='block', reason='group_refusal')
        elif decision['action'] == 'direct' and (host not in self.pins or port != self.pins[host][1]):
            decision.update(action='block', reason='unapproved_port')
        return decision

    def status(self):
        return dict(host=HOST, port=self.port, session=self.session, rule_count=len(self.rules))

    async def _owned(self, binding, local):
        # Run on the selected group's own loop. Verify the exact TCP pair
        # before disclosing even the requested name to the local peer.
        listener = binding.listener
        for _ in range(50):
            for writer in listener.gateway.connections.values():
                if (not writer.is_closing() and writer.get_extra_info('peername') == local
                        and writer.get_extra_info('sockname') == (HOST, binding.port)):
                    return True
            await asyncio.sleep(.01)
        return False

    async def _establish(self, reader, writer):
        try:
            async with asyncio.timeout(5):
                host, port = _destination(await gateway.read_head(reader))
        except (ValueError, gateway.UpstreamError):
            writer.write(_FAILURE % b'400 Bad Request')
            return
        decision = self.decide(host, port)
        if decision['action'] not in ('direct', 'group'):
            writer.write(_FAILURE % b'403 Forbidden')
            return
        self.verify()
        binding = self.bindings[decision['group']] if decision['action'] == 'group' else None
        address = (HOST, binding.port) if binding else self.pins[host]
        upstream, remote = await asyncio.open_connection(*address, limit=_MAX_HEAD)
        try:
            if binding:
                owned = asyncio.run_coroutine_threadsafe(
                    self._owned(binding, remote.get_extra_info('sockname')), binding.listener.loop)
                if not await asyncio.wrap_future(owned):
                    raise ValueError
                self.verify()
                authority = f'{host}:{port}'.encode('ascii')
                remote.write(b'CONNECT ' + authority + b' HTTP/1.1\r\nHost: ' + authority + b'\r\n\r\n')
                await remote.drain()
                status = gateway.http_status(await gateway.read_head(upstream))
                if status != 200:
                    writer.write(_FAILURE % (b'403 Forbidden' if status == 403 else b'502 Bad Gateway'))
                    remote.close()
                    return
            self.verify()
            return upstream, remote
        except BaseException:
            gateway._abort_writer(remote)
            raise

    async def _handle(self, reader, writer):
        try:
            try:
                async with asyncio.timeout(30):
                    stream = await self._establish(reader, writer)
            except (OSError, RuntimeError, ValueError, gateway.UpstreamError):
                writer.write(_FAILURE % b'502 Bad Gateway')
                return
            if not stream:
                return
            upstream, remote = stream
            try:
                writer.write(b'HTTP/1.1 200 Connection established\r\n\r\n')
                async with asyncio.timeout(3600):
                    async with asyncio.TaskGroup() as tasks:
                        moved = {}      # Shared: the client of a long download is silent.
                        tasks.create_task(gateway.pipe(reader, remote, _IDLE, state=moved))
                        tasks.create_task(gateway.pipe(upstream, writer, _IDLE, state=moved))
            finally:
                await self._close(remote)
        except* OSError:
            pass
        finally:
            await self._close(writer)

    async def _close(self, writer):
        if self._stop.is_set() or asyncio.current_task().cancelling():
            gateway._abort_writer(writer)
        else:
            await gateway._close_client(writer, .5)

    async def _serve(self):
        clients = set()

        def accept(reader, writer):
            if self._stop.is_set() or len(clients) >= _MAX_CLIENTS:
                writer.close()
                return
            task = asyncio.create_task(self._handle(reader, writer))
            clients.add(task)
            task.add_done_callback(clients.discard)

        server = await asyncio.start_server(accept, HOST, 0, limit=_MAX_HEAD, start_serving=False,
                                            backlog=_MAX_CLIENTS, reuse_address=False)
        try:
            port = server.sockets[0].getsockname()[1]
            if port in self.manager._reserved_ports():
                raise OSError
            self.port = port
            self.verify()
            await server.start_serving()
            self._ready.set_result(True)
            while not self._stop.is_set():
                self.verify()
                await asyncio.sleep(.1)
        finally:
            self._stop.set()
            loop = asyncio.get_running_loop()
            if server.is_serving() and isinstance(loop, asyncio.SelectorEventLoop):
                for sock in server.sockets:
                    loop.remove_reader(sock.fileno())
                await asyncio.sleep(0)
            server.close()
            for task in clients:
                task.cancel()
            await asyncio.gather(*clients, return_exceptions=True)
            await server.wait_closed()

    def _worker(self):
        try:
            asyncio.run(self._serve())
        except (OSError, RuntimeError, ValueError):
            pass
        finally:
            self._stop.set()
            if not self._ready.done():
                self._ready.set_result(False)

    def start(self):
        self._thread.start()
        if not self._ready.result(timeout=3):
            raise OSError

    def stopped(self):
        return self._stop.is_set() or not self._thread.is_alive()

    def close(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=3)
            if self._thread.is_alive():
                raise GroupPortError('stop_failed')
