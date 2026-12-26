"""Private DNS and TCP echo fixture for the two-network IKEv2 check."""
from __future__ import annotations

from pathlib import Path
import select
import socket
import sys


def serve(address, gateway):
    # Only reply to the test name and to packets that have left the VPN gateway.
    question = b'\x04exit\x04test\0\x00\x01\x00\x01'
    answer = b'\xc0\x0c\x00\x01\x00\x01\0\0\0\0\0\x04' + socket.inet_aton(address)
    with socket.socket(type=socket.SOCK_DGRAM) as dns, socket.socket() as tcp:
        dns.bind((address, 53))
        tcp.bind((address, 8080))
        tcp.listen(4)
        Path('/run/ready').touch()
        while True:
            ready, _, _ = select.select([dns, tcp], [], [], 180)
            if not ready:
                return
            if dns in ready:
                packet, sender = dns.recvfrom(512)
                if sender[0] == gateway and packet[12:].startswith(question):
                    dns.sendto(packet[:2] + b'\x81\x80\0\x01\0\x01\0\0\0\0' + question + answer, sender)
            if tcp in ready:
                connection, sender = tcp.accept()
                with connection:
                    connection.settimeout(3)
                    connection.sendall(sender[0].encode('ascii'))


if __name__ == '__main__':
    serve(*sys.argv[1:])
