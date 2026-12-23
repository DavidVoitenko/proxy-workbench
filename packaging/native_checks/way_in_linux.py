"""The administrator of a Linux server and the closed kill switch, on a real kernel.

Another computer with a public address is a network namespace behind a pair of cards. It connects to a port of this
machine like a client of SSH. A part of `device_vpn.py`, which brings the session.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time


SPACE, HERE_CARD, THERE_CARD = 'pwb-away', 'pwbaway0', 'pwbaway1'
#: Addresses for examples and an unassigned network: nobody is asked, and for the filter they are public.
ADDRESSES = (('203.0.113.1', '203.0.113.9', 24), ('2a00:5057::1', '2a00:5057::9', 64))
_DIAL = ('import socket, sys; sock = socket.create_connection((sys.argv[1], int(sys.argv[2])), 4); '
         'sock.sendall(b"x"); print(sock.recv(16).decode())')


def _ip(*words, needed=True):
    done = subprocess.run(['ip', *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
    if needed and done.returncode:
        raise RuntimeError(f'ip {" ".join(words)}: {done.stdout.decode("utf-8", "replace")}')
    return not done.returncode


@contextmanager
def somebody_away():
    """Gives the pairs of addresses (this machine, the other one) that work here."""
    inside = 'netns', 'exec', SPACE, 'ip'
    try:
        _ip('netns', 'add', SPACE)
        _ip('link', 'add', HERE_CARD, 'type', 'veth', 'peer', 'name', THERE_CARD, 'netns', SPACE)
        _ip('link', 'set', HERE_CARD, 'up')
        _ip(*inside, 'link', 'set', THERE_CARD, 'up')
        found = []
        for here, there, size in ADDRESSES:
            six = ':' in here
            if six and not Path('/proc/net/if_inet6').exists():
                continue
            more = ('nodad',) if six else ()
            if _ip('addr', 'add', f'{here}/{size}', 'dev', HERE_CARD, *more, needed=not six) and (
                    _ip(*inside, 'addr', 'add', f'{there}/{size}', 'dev', THERE_CARD, *more, needed=not six)):
                found.append((here, there))
        yield found
    finally:
        _ip('link', 'del', HERE_CARD, needed=False)
        _ip('netns', 'del', SPACE, needed=False)


@contextmanager
def listener(address):
    """A port of this machine that answers every connection, like a server of SSH."""
    with socket.create_server((address, 0), family=socket.AF_INET6 if ':' in address else socket.AF_INET) as sock:
        def serve():
            with suppress(OSError):
                while True:
                    client, _ = sock.accept()
                    with client, suppress(OSError):
                        client.settimeout(5)
                        client.sendall(client.recv(16) + b'-answer')
        threading.Thread(target=serve, daemon=True).start()
        yield sock.getsockname()[1]


def comes_in(address, port):
    """Whether the other computer gets an answer from this port."""
    done = subprocess.run(['ip', 'netns', 'exec', SPACE, sys.executable, '-I', '-c', _DIAL, address, str(port)], timeout=20,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return done.stdout.strip() == b'x-answer'


def goes_out(here, there, port):
    """Whether a connection that begins at this very port of this machine reaches the other computer."""
    server = subprocess.Popen(['ip', 'netns', 'exec', SPACE, sys.executable, '-I', '-m', 'http.server', '8080', '--bind', there],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        with socket.socket(socket.AF_INET6 if ':' in here else socket.AF_INET) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.settimeout(3)
            with suppress(OSError):
                sock.bind((here, port))
                sock.connect((there, 8080))
                return True
        return False
    finally:
        server.terminate()
        server.wait(10)
