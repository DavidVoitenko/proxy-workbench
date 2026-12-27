"""Loopback-only sockets for the Python test process, including worker threads."""
from contextlib import ExitStack, contextmanager
import ipaddress
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import traceback
from types import SimpleNamespace
from unittest.mock import patch


_checks = []
_installed = False


def _socket_audit(event, args):
    """Cover cached socket callables and C-level socket methods as well."""
    if not _checks or not event.startswith('socket.'):
        return
    if event in ('socket.connect', 'socket.bind', 'socket.sendto', 'socket.sendmsg'):
        sock, address = args
        if sock.family in (socket.AF_INET, socket.AF_INET6) and address:
            _checks[-1](address[0], event)
    elif event in ('socket.gethostbyaddr', 'socket.gethostbyname', 'socket.getaddrinfo') and args[0] is not None:
        _checks[-1](args[0], event)
    elif event == 'socket.getnameinfo':
        _checks[-1](args[0][0], event)


class Attempts(list):
    current = 'discovery'

    def start(self, test):
        self.current = test.id()
        os.environ['WORKBENCH_TEST_OFFLINE_CASE'] = self.current

    def record(self, operation):
        self.append(f'{self.current} ({operation})')
        # The test may be innocent: a thread of an earlier one can still be at work. Name the code.
        frames = [f'{Path(frame.filename).name}:{frame.lineno}' for frame in traceback.extract_stack()
                  if 'proxy_workbench' in Path(frame.filename).parts[-3:-1]]
        print(f'offline guard: {self[-1]} in {threading.current_thread().name}: {" < ".join(frames[-4:][::-1])}',
              file=sys.stderr, flush=True)

    def collect_children(self):
        if self.log.exists():
            self.extend(f'Python subprocess ({line})' for line in self.log.read_text(encoding='utf-8').splitlines())


@contextmanager
def guard_sockets(record, *, no_route=False):
    """Reject before any implicit hostname resolution. Keep evidence even if caught.

    With `no_route` a UDP socket finds no way outside, as on a machine without a network. An application asks that
    at its start and sends nothing.
    """
    global _installed

    def reject(operation):
        record(operation)
        raise AssertionError(f'Offline test attempted external {operation}')

    def local(host, operation, family=socket.AF_INET):
        if isinstance(host, bytes):
            host = host.decode('ascii', 'replace')
        if isinstance(host, str) and host.lower() in ('localhost', 'localhost.'):
            return '::1' if family == socket.AF_INET6 else '127.0.0.1'
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            reject(operation)
        if not address.is_loopback:
            reject(operation)
        return str(address).partition('%')[0]

    lookup = socket.getaddrinfo

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        if host is not None:
            if host in ('0.0.0.0', '::') and flags & socket.AI_PASSIVE:
                host = '::1' if host == '::' else '127.0.0.1'
            else:
                host = local(host, 'getaddrinfo', family)
            flags |= socket.AI_NUMERICHOST
        return lookup(host, port, family, type, proto, flags)

    def host_entry(host):
        return 'localhost', [], [local(host, 'name lookup')]

    def getnameinfo(address, flags):
        host = local(address[0], 'getnameinfo')
        return (host if flags & socket.NI_NUMERICHOST else 'localhost', str(address[1]))

    def guarded(name, method):
        # The C socket methods can resolve names *before* a socket audit event.
        def call(sock, *args):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                if name == 'sendmsg' and (len(args) < 4 or args[3] is None):
                    return method(sock, *args)
                address = args[-1]
                host = address[0]
                if no_route and name == 'connect' and sock.type == socket.SOCK_DGRAM and host not in ('127.0.0.1', '::1', 'localhost'):
                    raise OSError('Offline fixture has no default route')
                if name == 'bind' and host in ('', '0.0.0.0', '::'):
                    # Configuration still requests the wildcard. The test
                    # listener must never be exposed to other machines.
                    host = 'localhost'
                host = local(host, name, sock.family)
                args = (*args[:-1], (host, *address[1:]))
            return method(sock, *args)
        return call

    with ExitStack() as stack:
        # Audit hooks cannot be removed. Install once and only enforce while
        # a guard is active, including nested guard self-tests.
        if not _installed:
            sys.addaudithook(_socket_audit)
            _installed = True
        _checks.append(local)
        stack.callback(_checks.pop)
        for name in ('connect', 'connect_ex', 'bind', 'sendto', 'sendmsg'):
            if hasattr(socket.socket, name):
                stack.enter_context(patch.object(socket.socket, name, guarded(name, getattr(socket.socket, name))))
        stack.enter_context(patch.multiple(socket, getaddrinfo=getaddrinfo, gethostbyaddr=host_entry,
                                          gethostbyname_ex=host_entry, getnameinfo=getnameinfo,
                                          gethostbyname=lambda host: local(host, 'gethostbyname')))
        if sys.platform == 'win32':
            # Proactor TCP and UDP calls can go directly to Windows overlapped I/O.
            from asyncio.windows_events import IocpProactor
            connect, sendto = IocpProactor.connect, IocpProactor.sendto

            def checked_connect(proactor, conn, address):
                host = local(address[0], 'connect', conn.family)
                return connect(proactor, conn, (host, *address[1:]))

            def checked_sendto(proactor, conn, buf, flags=0, addr=None):
                if addr is not None:
                    host = local(addr[0], 'sendto', conn.family)
                    addr = (host, *addr[1:])
                return sendto(proactor, conn, buf, flags, addr)

            stack.enter_context(patch.multiple(IocpProactor, connect=checked_connect, sendto=checked_sendto))
        yield


@contextmanager
def offline_network():
    attempts = Attempts()
    with ExitStack() as stack:
        stack.enter_context(guard_sockets(attempts.record))
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        attempts.log = Path(directory) / 'child-attempts.txt'
        support = Path(__file__).resolve().parents[1] / 'fixtures' / 'offline'
        pythonpath = os.pathsep.join(filter(None, (str(support), os.environ.get('PYTHONPATH'))))
        stack.enter_context(patch.dict(os.environ, PYTHONPATH=pythonpath,
                                       WORKBENCH_TEST_OFFLINE_CASE='discovery',
                                       WORKBENCH_TEST_OFFLINE_LOG=str(attempts.log)))
        # Simulate a machine without a default route. The route discovery tests
        # can still supply their own UDP socket implementations on this module.
        from proxy_workbench.base import local_network
        from proxy_workbench.network import pace
        # Many imitated connections to public addresses make the account of this process ask the router and other
        # addresses how the line is, in threads that outlive the test. This home has no router and nobody to ask.
        stack.enter_context(patch.object(pace, 'surroundings', lambda: (None, False)))
        # An already running watcher may still have the previous gateway cached.
        stack.enter_context(patch.object(pace, 'answer_time', lambda gateway, timeout=.7: None))
        stack.enter_context(patch.object(pace.CURRENT, '_witnesses', lambda timeout=1.2: None))
        routes = SimpleNamespace(**vars(socket))

        def no_route(*args, **kwargs):
            raise OSError('Offline fixture has no default route')

        routes.socket = no_route
        stack.enter_context(patch.object(local_network, 'socket', routes))
        yield attempts
