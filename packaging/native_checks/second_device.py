"""A second device for a machine that has none: packets of a neighbour that exists only in this file.

On macOS a pair of virtual Ethernet cards is made. The system owns one end, and this file reads and writes whole frames at
the other through BPF, so for the system a stranger with an Ethernet address of its own is there. On Windows an adapter of
Wintun takes that place: what is written into it arrives in the system as from a cable. Both sides speak only IPv4, UDP and
as much TCP as one clean connection needs. Nothing here is a part of the program.
"""
from __future__ import annotations

from contextlib import suppress
import ctypes as c
import os
import queue
import random
import re
import select
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time


OWN, NAMED, OTHER = '192.168.211.1', '192.168.211.20', '192.168.211.21'
NETWORK, PREFIX = '192.168.211.0/24', 24
_FIN, _SYN, _RST, _PSH, _ACK = 1, 2, 4, 8, 16


def _sum(data):
    if len(data) % 2:
        data += b'\0'
    total = sum(struct.unpack(f'!{len(data) // 2}H', data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


def packet(source, target, kind, body, ttl=64):
    head = struct.pack('!BBHHHBBH4s4s', 0x45, 0, 20 + len(body), random.randrange(65536), 0, ttl, kind, 0,
                       socket.inet_aton(source), socket.inet_aton(target))
    return head[:10] + struct.pack('!H', _sum(head)) + head[12:] + body


def _with_sum(source, target, kind, body, place):
    pseudo = socket.inet_aton(source) + socket.inet_aton(target) + struct.pack('!BBH', 0, kind, len(body))
    return body[:place] + struct.pack('!H', _sum(pseudo + body) or 0xFFFF) + body[place + 2:]


# -- the cable ---------------------------------------------------------------

class MacCable:
    """`feth0` belongs to the system, `feth1` to this file."""

    def __init__(self, system='feth0', here='feth1'):
        self._names, self._arrived = (system, here), []
        for name in self._names:
            self._run('/sbin/ifconfig', name, 'create')
        self._run('/sbin/ifconfig', system, 'peer', here)
        self._run('/sbin/ifconfig', system, 'inet', f'{OWN}/{PREFIX}', 'up')
        self._run('/sbin/ifconfig', here, 'up')
        self.card = system
        self._system, self._here = map(self._hardware, self._names)
        self._bpf, self._size = self._open(here)
        time.sleep(1)

    @staticmethod
    def _run(*argv):
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
        if done.returncode:
            raise OSError(f'{argv}: {done.stdout.decode()}')
        return done.stdout.decode()

    def _hardware(self, name):
        return bytes.fromhex(re.search(r'ether ([0-9a-f:]{17})', self._run('/sbin/ifconfig', name))[1].replace(':', ''))

    @staticmethod
    def _open(name):
        import fcntl
        for number in range(64):
            with suppress(OSError):
                handle = os.open(f'/dev/bpf{number}', os.O_RDWR)
                break
        else:
            raise OSError('no bpf')
        fcntl.ioctl(handle, 0xC0044266, struct.pack('=I', 1 << 17))             # BIOCSBLEN
        fcntl.ioctl(handle, 0x8020426C, name.encode().ljust(32, b'\0'))         # BIOCSETIF
        for code, value in ((0x80044270, 1), (0x80044275, 1), (0x80044277, 0)):  # IMMEDIATE, HDRCMPLT, SEESENT
            fcntl.ioctl(handle, code, struct.pack('=I', value))
        return handle, struct.unpack('=I', fcntl.ioctl(handle, 0x40044266, bytes(4)))[0]

    def send(self, data):
        os.write(self._bpf, self._system + self._here + b'\x08\x00' + data)

    def receive(self, seconds):
        while not self._arrived:
            if not select.select([self._bpf], [], [], seconds)[0]:
                return None
            raw = os.read(self._bpf, self._size)
            while len(raw) >= 18:
                size, _, head = struct.unpack_from('=IIH', raw, 8)
                self._frame(raw[head:head + size])
                raw = raw[head + size + 3 & ~3:]
        return self._arrived.pop(0)

    def _frame(self, frame):
        kind = frame[12:14]
        if kind == b'\x08\x06' and frame[20:22] == b'\0\x01':                   # Who has this address?
            asked = socket.inet_ntoa(frame[38:42])
            if asked in (NAMED, OTHER):
                os.write(self._bpf, frame[6:12] + self._here + b'\x08\x06\0\x01\x08\0\x06\x04\0\x02' + self._here
                         + frame[38:42] + frame[22:28] + frame[28:32])
        elif kind == b'\x08\0' and frame[:6] == self._here:
            self._arrived.append(frame[14:])

    def close(self):
        os.close(self._bpf)
        for name in self._names:
            with suppress(OSError):
                self._run('/sbin/ifconfig', name, 'destroy')


class WindowsCable:
    """An adapter of Wintun. The library is the one inside the pinned core."""

    def __init__(self, library, name='pwbhome0'):
        api, pointer, word = c.WinDLL(str(library), use_last_error=True), c.c_void_p, c.c_uint32
        for function, result, *arguments in (
                ('WintunCreateAdapter', pointer, c.c_wchar_p, c.c_wchar_p, pointer), ('WintunCloseAdapter', None, pointer),
                ('WintunStartSession', pointer, pointer, word), ('WintunEndSession', None, pointer),
                ('WintunGetReadWaitEvent', pointer, pointer), ('WintunReceivePacket', pointer, pointer, pointer),
                ('WintunReleaseReceivePacket', None, pointer, pointer), ('WintunAllocateSendPacket', pointer, pointer, word),
                ('WintunSendPacket', None, pointer, pointer)):
            found = getattr(api, function)
            found.restype, found.argtypes = result, arguments
        self._api, self.card = api, name
        self._adapter = self._must(api.WintunCreateAdapter(name, 'PwbHomeCheck', None))
        self._session = self._must(api.WintunStartSession(self._adapter, 0x400000))
        self._event = api.WintunGetReadWaitEvent(self._session)
        self._wait = c.WinDLL('kernel32').WaitForSingleObject
        self._wait.argtypes = [pointer, word]
        from system_dns import powershell
        powershell(f"New-NetIPAddress -InterfaceAlias '{name}' -IPAddress {OWN} -PrefixLength {PREFIX} | Out-Null; "
                   f"Set-NetIPInterface -InterfaceAlias '{name}' -AddressFamily IPv4 -NlMtuBytes 1500 -DadTransmits 0")
        time.sleep(4)                               # The system looks for another owner of the address first.

    @staticmethod
    def _must(value):
        if not value:
            raise c.WinError(c.get_last_error())
        return value

    def send(self, data):
        place = self._must(self._api.WintunAllocateSendPacket(self._session, len(data)))
        c.memmove(place, data, len(data))
        self._api.WintunSendPacket(self._session, place)

    def receive(self, seconds):
        size, deadline = c.c_uint32(), time.monotonic() + seconds
        while True:
            place = self._api.WintunReceivePacket(self._session, c.byref(size))
            if place:
                data = c.string_at(place, size.value)
                self._api.WintunReleaseReceivePacket(self._session, place)
                if data[0] >> 4 == 4:
                    return data
                continue
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            self._wait(self._event, int(left * 1000) + 1)

    def close(self):
        self._api.WintunEndSession(self._session)
        self._api.WintunCloseAdapter(self._adapter)


# -- the devices -------------------------------------------------------------

class Neighbours:
    """Everybody at the other end of the cable. One thread reads and gives each packet to the one that waits for it."""

    def __init__(self, cable):
        self.cable, self._waiting, self._over = cable, {}, threading.Event()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        while not self._over.is_set():
            data = self.cable.receive(.2)
            if data is None or len(data) < 28 or data[9] not in (6, 17):
                continue
            size, body = struct.unpack_from('!H', data, 2)[0], data[(data[0] & 15) * 4:]
            body = body[:size - (data[0] & 15) * 4]
            box = self._waiting.get((socket.inet_ntoa(data[16:20]), data[9], struct.unpack_from('!H', body, 2)[0]))
            if box is not None:
                box.put((socket.inet_ntoa(data[12:16]), struct.unpack_from('!H', body)[0], body))

    def port(self, address, kind):
        while True:
            key = address, kind, random.randrange(20000, 60000)
            if key not in self._waiting:
                self._waiting[key] = queue.Queue()
                return key, self._waiting[key]

    def leave(self, key):
        self._waiting.pop(key, None)

    def close(self):
        self._over.set()
        self._reader.join(3)
        self.cable.close()


class Device:
    """A TV or a console: an address, this computer as the gateway and a name server."""

    def __init__(self, neighbours, address, dns='1.1.1.1'):
        self._all, self.address, self.dns = neighbours, address, dns

    def shout(self, target, port, data, source=50000):
        """One packet of UDP that waits for nothing."""
        body = struct.pack('!HHHH', source, port, 8 + len(data), 0) + data
        self._all.cable.send(packet(self.address, target, 17, _with_sum(self.address, target, 17, body, 6)))

    def ask(self, target, port, data, seconds=6, every=1.0):
        """The answer to a packet of UDP, or None."""
        key, box = self._all.port(self.address, 17)
        try:
            deadline = time.monotonic() + seconds
            while (left := deadline - time.monotonic()) > 0:
                self.shout(target, port, data, key[2])
                with suppress(queue.Empty):
                    while True:
                        sender, number, body = box.get(timeout=min(every, max(left, .01)))
                        if (sender, number) == (target, port):
                            return body[8:]
            return None
        finally:
            self._all.leave(key)

    def find(self, name, seconds=6):
        """The address of a name, or None."""
        number = random.randrange(65536)
        question = b''.join(bytes([len(part)]) + part.encode() for part in name.split('.')) + b'\0\0\x01\0\x01'
        answer = self.ask(self.dns, 53, struct.pack('!6H', number, 0x100, 1, 0, 0, 0) + question, seconds)
        if not answer or answer[:2] != struct.pack('!H', number) or struct.unpack_from('!H', answer, 6)[0] == 0:
            return None
        return socket.inet_ntoa(answer[-4:])

    def connect(self, target, port, seconds=8):
        return Stream(self._all, self.address, target, port, seconds)

    def page(self, host, target=None, seconds=8):
        """The body of a page over HTTP, or None when nobody answers."""
        with suppress(OSError):
            stream = self.connect(target or self.find(host) or '', 80, seconds)
            try:
                stream.send(f'GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
                return stream.read(seconds).partition(b'\r\n\r\n')[2]
            finally:
                stream.close()
        return None

    def sealed(self, host, root, target, seconds=8):
        """The same over HTTPS with a check of the certificate."""
        into, out = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = ssl.create_default_context(cadata=root).wrap_bio(into, out, server_hostname=host)
        with suppress(OSError):
            stream, asked, found = self.connect(target, 443, seconds), False, b''
            try:
                while True:
                    try:
                        if not asked:
                            tls.do_handshake()
                            tls.write(f'GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
                            asked = True
                        found += tls.read(65536)
                        if not found or found.endswith(b'\n\n'):
                            return found.partition(b'\r\n\r\n')[2]
                    except ssl.SSLWantReadError:
                        stream.send(out.read())
                        part = stream.part(seconds)
                        if not part:
                            return found.partition(b'\r\n\r\n')[2] or None
                        into.write(part)
            finally:
                stream.close()
        return None


class Stream:
    """One connection of TCP over a cable that loses nothing. What goes missing behind it is sent again."""

    def __init__(self, neighbours, address, target, port, seconds):
        self._all, self._ends = neighbours, (address, target, port)
        self._key, self._box = neighbours.port(address, 6)
        self._next, self._expected, self._over = random.randrange(1 << 32), 0, False
        try:
            socket.inet_aton(target)
            for _ in range(max(1, int(seconds))):
                self._put(_SYN, options=b'\x02\x04' + struct.pack('!H', 1400))
                with suppress(queue.Empty):
                    while True:
                        number, answered, flags, _ = self._take(1)
                        if flags & _RST:
                            raise ConnectionRefusedError
                        if flags & (_SYN | _ACK) == _SYN | _ACK and answered == self._next + 1 & 0xFFFFFFFF:
                            self._next, self._expected = answered, number + 1 & 0xFFFFFFFF
                            return self._put(_ACK)
            raise TimeoutError
        except BaseException:
            neighbours.leave(self._key)
            raise

    def _put(self, flags, data=b'', options=b''):
        address, target, port = self._ends
        body = struct.pack('!HHIIBBHHH', self._key[2], port, self._next, self._expected if flags & _ACK else 0,
                           (20 + len(options)) // 4 << 4, flags, 65000, 0, 0) + options + data
        self._all.cable.send(packet(address, target, 6, _with_sum(address, target, 6, body, 16)))

    def _take(self, seconds):
        """(number, acknowledged, flags, data) of the next segment from the other end. Raises `queue.Empty`."""
        deadline = time.monotonic() + seconds
        while True:
            sender, port, body = self._box.get(timeout=max(deadline - time.monotonic(), .001))
            if (sender, port) == self._ends[1:]:
                number, answered, size, flags = struct.unpack_from('!IIBB', body, 4)
                return number, answered, flags, body[(size >> 4) * 4:]

    def send(self, data):
        for place in range(0, len(data), 1300):
            part = data[place:place + 1300]
            for _ in range(8):
                self._put(_ACK | _PSH, part)
                if self._acknowledged(len(part)):
                    break
            else:
                raise TimeoutError

    def _acknowledged(self, size):
        wanted = self._next + size & 0xFFFFFFFF
        with suppress(queue.Empty):
            while True:
                row = self._take(1)
                if row[2] & _RST:
                    raise ConnectionResetError
                if row[3] or row[2] & _FIN:
                    self._box.put((*self._ends[1:], b'\0' * 4 + struct.pack('!IIBB', row[0], row[1], 5 << 4, row[2])
                                   + bytes(6) + row[3]))      # It is read later.
                if row[1] == wanted:
                    self._next = wanted
                    return True
        return False

    def part(self, seconds):
        """The next bytes, or nothing at the end."""
        while not self._over:
            try:
                number, _, flags, data = self._take(seconds)
            except queue.Empty:
                raise TimeoutError from None
            if flags & _RST:
                raise ConnectionResetError
            if number != self._expected:
                if data:
                    self._put(_ACK)
                continue
            self._expected = self._expected + len(data) + bool(flags & _FIN) & 0xFFFFFFFF
            self._over = bool(flags & _FIN)
            if data or self._over:
                self._put(_ACK)
            if data:
                return data
        return b''

    def read(self, seconds):
        found = b''
        while part := self.part(seconds):
            found += part
        return found

    def close(self):
        with suppress(OSError):
            self._put(_ACK | _RST)
        self._all.leave(self._key)


def cable(library=None):
    return MacCable() if sys.platform == 'darwin' else WindowsCable(library)
