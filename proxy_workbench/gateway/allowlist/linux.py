"""Private Linux CI listener. The helper is run by absolute path with -I -S."""
from __future__ import annotations

from contextlib import contextmanager
import os
import signal
import socket
import stat
import subprocess
import sys


def _isolate():
    # Only the single-threaded helper changes namespaces. Never use preexec_fn
    # or switch a thread of the gateway process into the child's network.
    import ctypes
    import fcntl
    from pathlib import Path
    import struct

    uid, gid = os.geteuid(), os.getegid()
    if not uid or uid != os.getuid() or gid != os.getgid():
        raise OSError
    libc = ctypes.CDLL(None)
    old_net = os.stat('/proc/self/ns/net')
    # CLONE_NEWUSER | CLONE_NEWPID | CLONE_NEWNET (also on Python 3.11).
    if libc.unshare(0x10000000 | 0x20000000 | 0x40000000):
        raise OSError
    if os.path.samestat(old_net, os.stat('/proc/self/ns/net')):
        raise OSError
    Path('/proc/self/setgroups').write_text('deny')
    Path('/proc/self/uid_map').write_text(f'{uid} {uid} 1\n')
    Path('/proc/self/gid_map').write_text(f'{gid} {gid} 1\n')
    if (os.geteuid(), os.getegid()) != (uid, gid) or socket.if_nameindex() != [(1, 'lo')]:
        raise OSError
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        # SIOCSIFFLAGS, IFF_UP. This is the new namespace's only interface.
        fcntl.ioctl(sock, 0x8914, struct.pack('16sH22x', b'lo', 1))
    # PR_SET_NO_NEW_PRIVS and PR_SET_PDEATHSIG. Arm the latter again
    # after fork because the kernel clears it in the new PID namespace.
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(1, signal.SIGKILL, 0, 0, 0):
        raise OSError
    return libc


def _helper(control, port, program):
    libc = _isolate()
    pid = os.fork()
    if pid:
        control.close()
        status = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        return status if status >= 0 else 128 - status
    if os.getpid() != 1 or libc.prctl(1, signal.SIGKILL, 0, 0, 0):
        raise OSError
    # This process is namespace init. Its exit also retires detached children.
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', port))
        socket.send_fds(control, [b'bound'], [listener.fileno()])
    if control.recv(8) != b'run':
        raise OSError
    child = subprocess.Popen(program, close_fds=True)
    control.sendall(b'started')
    control.close()
    while True:
        pid, status = os.wait()
        if pid == child.pid:
            child.returncode = os.waitstatus_to_exitcode(status)
            return child.returncode if child.returncode >= 0 else 128 - child.returncode


if __name__ == '__main__':
    try:
        with socket.socket(fileno=int(sys.argv[1])) as channel:
            result = _helper(channel, int(sys.argv[2]), sys.argv[3:])
    except Exception:
        # The controller distinguishes failures by handshake stage. Never
        # print arguments, environment, paths or interpreter tracebacks.
        result = 2
    raise SystemExit(result)


def _start(control, proc, timeout):
    from ..group_plan import PlanError

    try:
        control.settimeout(timeout)
        control.sendall(b'run')
        status = proc.wait(timeout)
        if control.recv(16) != b'started' or status < 0:
            raise PlanError('launch_failed')
        return status
    except subprocess.TimeoutExpired:
        return 124
    except OSError:
        raise PlanError('launch_failed') from None


@contextmanager
def isolated(program, port, env):
    """Pass only a bound socket to Workbench. Gate exec on listener readiness."""
    from ..group_plan import PlanError

    try:
        if sys.platform != 'linux' or getattr(sys, 'frozen', False) or not os.geteuid():
            raise OSError
        if any(stat.S_ISSOCK(os.fstat(fd).st_mode) for fd in (0, 1, 2)):
            raise OSError
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with parent, child:
            command = [sys.executable, '-I', '-S', '-B', os.path.abspath(__file__),
                       str(child.fileno()), str(port), *program]
            with subprocess.Popen(command, env=env, pass_fds=(child.fileno(),)) as proc:
                child.close()
                try:
                    parent.settimeout(10)
                    marker, fds, flags, _ = socket.recv_fds(parent, 32, 1)
                    if len(fds) != 1:
                        for fd in fds:
                            os.close(fd)
                        raise OSError
                    with socket.socket(fileno=fds[0]) as listener:
                        listener.set_inheritable(False)
                        if (marker != b'bound' or flags or listener.type != socket.SOCK_STREAM
                                or listener.getsockname() != ('127.0.0.1', port)):
                            raise OSError
                        yield listener, lambda timeout: _start(parent, proc, timeout)
                finally:
                    if proc.poll() is None:
                        proc.kill()
    except OSError:
        raise PlanError('isolation_unavailable') from None
