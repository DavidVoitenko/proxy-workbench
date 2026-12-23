"""Loopback-only stand-in for the Windows probe. Reads a temporary config on stdin."""
from contextlib import ExitStack
import json
from pathlib import Path
import runpy
import socket
import sys
import time


def serve(stack, mode):
    config = json.load(sys.stdin.buffer)
    control = int(config['external-controller'].split(':')[1])
    password = config['authentication'][0].split(':')[1].encode()

    def listen(port):
        sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
        sock.settimeout(15)
        sock.bind(('127.0.0.1', port))
        sock.listen()
        return sock

    controller = listen(control)
    mixed = listen(config['mixed-port'])
    for auth in (False, True):
        with controller.accept()[0] as client, client.makefile('rb') as stream:
            client.settimeout(5)
            if stream.readline(512) != b'GET /version HTTP/1.1\r\n':
                raise ValueError
            headers = []
            for _ in range(20):
                header = stream.readline(512)
                if header == b'\r\n':
                    break
                headers.append(header)
            else:
                raise ValueError
            bearer = b'Authorization: Bearer ' + config['secret'].encode() + b'\r\n'
            if (bearer in headers) != auth:
                raise ValueError
            if not auth:
                if mode == 'rebind':
                    mixed.close()
                    time.sleep(.1)
                    mixed = listen(config['mixed-port'])
                elif mode == 'extra':
                    listen(0)
                Path('stage').write_bytes(b'anonymous')
            else:
                Path('stage').write_bytes(b'bearer')
            body = b'{"version":"v1.19.35"}' if auth else b''
            status = b'200 OK' if auth else b'401 Unauthorized'
            client.sendall(b'HTTP/1.1 ' + status + b'\r\nConnection: close\r\nContent-Length: '
                           + str(len(body)).encode() + b'\r\n\r\n' + body)

    for valid in (False, True):
        with mixed.accept()[0] as client, client.makefile('rb') as stream:
            client.settimeout(5)
            if stream.read(4) != b'\x05\x02\x00\x02':
                raise ValueError
            client.sendall(b'\x05\x02')
            if stream.read(11) != b'\x01\x09workbench':
                raise ValueError
            expected = password if valid else b'invalid'
            if stream.read(1) != bytes([len(expected)]) or stream.read(len(expected)) != expected:
                raise ValueError
            if valid:
                Path('stage').write_bytes(b'password')
            client.sendall(b'\x01\x00' if valid else b'\x01\x01')
    time.sleep(15)  # Keep both listeners alive until the parent stops us.


if __name__ == '__main__':
    guard = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'support/offline_guard.py'))
    with guard['guard_sockets'](lambda operation: sys.exit(2)), ExitStack() as stack:
        serve(stack, sys.argv[1])
