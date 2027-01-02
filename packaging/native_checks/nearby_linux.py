"""Things at home while the whole computer is behind the VPN, with the programs that people use, on a disposable GitHub machine.

    sudo -E python packaging/native_checks/nearby_linux.py

Two network namespaces are two ends of one cable. In the first one is the computer: CUPS, Avahi, ffmpeg, a sender for AirPlay
and one for Chromecast, and the product's own `Session` with the pinned core and the real firewall. In the second one is the
home: a printer (`ippeveprinter` of CUPS), an AirPlay receiver (shairport-sync), a camera (the RTSP server of GStreamer), a
HomeKit lamp (HAP-python), all announced by Avahi, and a receiver that speaks the protocol of Chromecast and is written here.

The same errands are run without the VPN, in the usual mode, with the kill switch, after "I'm home" and with closed local
access. A sheet counts as printed when the printer has it. Everything that leaves the computer is read at the other end of
the cable: a packet to an address outside the home is a leak in every mode.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager, suppress
import faulthandler
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn as whole                                          # noqa: E402
import split_tun                                                    # noqa: E402
from split_tun import CheckFailed, disposable, require, wait        # noqa: E402

COMPUTER, HOME = '192.168.188.10', '192.168.188.20'
HERE, THERE = 'pwbcomputer', 'pwbhome'
PRINTER, RAOP, CAMERA, LAMP, CAST = 8631, 5000, 8554, 51826, 8009
say = whole.say


def run(*argv, seconds=60, check=True, **more):
    done = subprocess.run([str(item) for item in argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=seconds, **more)
    text = done.stdout.decode('utf-8', 'replace')
    if check and done.returncode:
        raise CheckFailed('command_failed', f'{argv}: {text[-1500:]}')
    return text


def start(log, *argv, **more):
    return subprocess.Popen([str(item) for item in argv], stdin=subprocess.DEVNULL, stdout=log, stderr=log, **more)


def own_system(name, work):
    """A system bus, an Avahi and a name of this end. `ip netns exec` has given it a view of the mounts of its own."""
    run('hostname', f'{name}.local')
    run('mount', '-t', 'tmpfs', 'tmpfs', '/run')
    for place in ('/run/dbus', '/run/avahi-daemon', '/run/cups', '/run/lock'):
        os.makedirs(place, exist_ok=True)
    address = HOME if name == 'pwbhome' else COMPUTER
    Path('/run/hosts').write_text(f'127.0.0.1 localhost\n{address} {name} {name}.local\n::1 {name} {name}.local\n')      # Programs ask for their own name.
    run('mount', '--bind', '/run/hosts', '/etc/hosts')
    Path('/run/systemd/resolve').mkdir(parents=True)        # /etc/resolv.conf is a link to this place.
    Path('/run/systemd/resolve/stub-resolv.conf').write_text('nameserver 192.168.188.1\n')
    run('dbus-daemon', '--system', '--fork')
    conf = Path(f'/run/{name}.conf')
    conf.write_text(f'[server]\nhost-name={name}\nuse-ipv6=no\nallow-interfaces=cable0\n[publish]\npublish-workstation=no\n[rlimits]\n')
    start((Path(work) / f'{name}.avahi.log').open('ab'), 'avahi-daemon', '--no-drop-root', '--no-chroot', '--no-rlimits', '-f', conf)
    wait(lambda: not run('avahi-browse', '--all', '--terminate', check=False).startswith('Failed'), 'avahi_not_started', 20, .5)


# ---------------------------------------------------------------- the home

def _cast_words():
    """The messages of the protocol, as the library of the sender has them. Their place in it has changed once."""
    from importlib import import_module
    import pychromecast
    root = Path(pychromecast.__file__).parent
    found = sorted(root.rglob('*cast_channel*pb2*.py'))
    require(found, 'no_messages_of_chromecast', str(sorted(item.name for item in root.rglob('*.py'))))
    return import_module('.'.join(('pychromecast', *found[0].relative_to(root).with_suffix('').parts)))


class Cast(threading.Thread):
    """A receiver in the protocol of Chromecast: messages of protobuf with a length in front, over TLS."""

    def __init__(self, tls, notes):
        super().__init__(daemon=True)
        self.tls, self.notes = tls, notes
        self.door = socket.create_server((HOME, CAST))

    def run(self):
        while True:
            sock, _ = self.door.accept()
            threading.Thread(target=self._talk, args=(sock,), daemon=True).start()

    def _talk(self, sock):
        words = _cast_words()
        app = [dict(appId='CC1AD845', displayName='Default Media Receiver', sessionId='s', transportId='t', statusText='',
                    namespaces=[dict(name='urn:x-cast:com.google.cast.media')])]
        with suppress(OSError, ssl.SSLError), self.tls.wrap_socket(sock, server_side=True) as sock:
            running, playing = [], []
            while head := self._exactly(sock, 4):
                message = words.CastMessage()
                message.ParseFromString(self._exactly(sock, struct.unpack('!I', head)[0]))
                asked = json.loads(message.payload_utf8 or '{}')
                kind, answer = asked.get('type'), None
                if kind == 'PING':
                    answer = dict(type='PONG')
                elif kind == 'LAUNCH' or kind == 'GET_STATUS' and message.namespace.endswith('receiver'):
                    running = app if kind == 'LAUNCH' else running
                    answer = dict(type='RECEIVER_STATUS', status=dict(applications=running, volume=dict(level=1, muted=False)))
                elif kind in ('LOAD', 'GET_STATUS'):
                    if kind == 'LOAD':
                        self.notes['cast'] = asked['media']['contentId']
                        playing = [dict(mediaSessionId=1, playerState='PLAYING', currentTime=0, supportedMediaCommands=15,
                                        playbackRate=1, media=asked['media'], volume=dict(level=1, muted=False))]
                    answer = dict(type='MEDIA_STATUS', status=playing)
                if answer is not None:
                    reply = words.CastMessage(protocol_version=0, source_id=message.destination_id,
                                              destination_id=message.source_id, namespace=message.namespace, payload_type=0,
                                              payload_utf8=json.dumps(dict(answer, requestId=asked.get('requestId', 0))))
                    raw = reply.SerializeToString()
                    sock.sendall(struct.pack('!I', len(raw)) + raw)

    @staticmethod
    def _exactly(sock, size):
        data = b''
        while len(data) < size:
            part = sock.recv(size - len(data))
            if not part:
                return b''
            data += part
        return data


def local(name):
    from proxy_workbench.unblock.nodes import profile
    return '.' not in name or any(name == item or name.endswith('.' + item) for item in profile.LOCAL_NAMES)


class Cable(threading.Thread):
    """Everything that the computer sends, read at the other end. The home, its groups and its questions for neighbours may."""

    def __init__(self, notes):
        super().__init__(daemon=True)
        self.notes = notes
        self.sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.ntohs(3))
        self.sock.bind(('cable0', 0))

    def run(self):
        import ipaddress
        home = ipaddress.ip_network('192.168.188.0/24')
        while True:
            data, (_, protocol, kind, *_) = self.sock.recvfrom(65535)
            if kind == 4 or protocol not in (0x0800, 0x86DD):       # Its own packets, and ARP.
                continue
            target = ipaddress.ip_address(data[16:20] if protocol == 0x0800 else data[24:40])
            number = (data[0] & 15) * 4 if protocol == 0x0800 else 40
            port = struct.unpack_from('!H', data, number + 2)[0] if data[9 if protocol == 0x0800 else 6] in (6, 17) else 0
            asked = self._asked(data[number + 8:]) if port == 53 else ''
            near = target in home or target.is_multicast or target.is_link_local or str(target) == '255.255.255.255'
            self.notes['seen'] = self.notes.get('seen', 0) + 1
            # Names of the home belong to the router of the home. Any other name tells it what the person opens.
            if not near or port == 53 and not local(asked):
                self.notes.setdefault('leaks', []).append(f'{target} port {port} {asked}')
            elif port == 53:
                self.notes.setdefault('home names', []).append(asked)

    @staticmethod
    def _asked(data):
        parts, place = [], 12
        while place < len(data) and 0 < data[place] < 64:
            parts.append(data[place + 1:place + 1 + data[place]].decode('ascii', 'replace'))
            place += 1 + data[place]
        return '.'.join(parts).lower()


def speaker(sound, log, notes):
    """The receiver of AirPlay leaves after each guest here, so it is started again."""
    while True:
        notes['speaker'] = time.time()
        subprocess.run(['shairport-sync', '-vvv', '-a', 'PWB Speaker', '-p', str(RAOP), '-o', 'stdout'], stdin=subprocess.DEVNULL,
                       stdout=sound.open('ab'), stderr=log)
        time.sleep(.5)


def home(work):
    """The second namespace. Writes what its devices have got into `notes.json` until it is ended."""
    own_system('pwbhome', work)
    work = Path(work)
    notes, spool, sound = {}, work / 'sheets', work / 'sound'
    spool.mkdir()
    log = (work / 'home.log').open('ab')
    Cable(notes).start()
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(work / 'cast.pem')
    Cast(tls, notes).start()
    start(log, 'ippeveprinter', '-vv', '-d', spool, '-k', '-p', PRINTER, '-f', 'application/pdf,text/plain,image/urf,image/pwg-raster',
          'PWB Printer')
    threading.Thread(target=speaker, args=(sound, log, notes), daemon=True).start()
    start(log, '/usr/bin/python3', '-B', Path(__file__).resolve(), '--camera', work)
    start(log, sys.executable, '-B', Path(__file__).resolve(), '--lamp', work)
    start(log, 'avahi-publish', '-s', 'PWB Cast', '_googlecast._tcp', CAST, 'id=' + '0' * 32, 'md=Chromecast', 'fn=PWB Cast', 'ca=4101')
    start(log, 'avahi-publish', '-s', 'PWB Camera', '_rtsp._tcp', CAMERA)
    print('home', flush=True)
    while True:
        time.sleep(.2)
        notes['sheets'] = sorted(item.name for item in spool.rglob('*') if item.is_file() and item.stat().st_size)
        notes['sound'] = sound.stat().st_size
        place = work / 'notes.new'
        place.write_text(json.dumps(notes))
        place.replace(work / 'notes.json')


def camera(_work):
    """With the Python of the system: GStreamer has its module there."""
    import gi
    gi.require_version('Gst', '1.0')
    gi.require_version('GstRtspServer', '1.0')
    from gi.repository import GLib, Gst, GstRtspServer
    Gst.init(None)
    server, factory = GstRtspServer.RTSPServer(), GstRtspServer.RTSPMediaFactory()
    server.set_address(HOME)
    server.set_service(str(CAMERA))
    factory.set_launch('( videotestsrc is-live=true ! video/x-raw,width=320,height=240,framerate=25/1 ! vp8enc deadline=1 '
                       '! rtpvp8pay name=pay0 pt=96 )')
    server.get_mount_points().add_factory('/film', factory)
    server.attach(None)
    GLib.MainLoop().run()


def lamp(work):
    from pyhap.accessory import Accessory
    from pyhap.accessory_driver import AccessoryDriver
    from pyhap.const import CATEGORY_LIGHTBULB

    class Lamp(Accessory):
        category = CATEGORY_LIGHTBULB

        def __init__(self, *args, **more):
            super().__init__(*args, **more)
            self.add_preload_service('Lightbulb').configure_char('On', setter_callback=lambda value: None)

    driver = AccessoryDriver(address=HOME, port=LAMP, persist_file=str(Path(work) / 'lamp.json'))
    driver.add_accessory(accessory=Lamp(driver, 'PWB Lamp'))
    driver.start()


# ---------------------------------------------------------------- the computer

class Errands:
    """Each one is a program that a person would use, and its success is seen by the device at home."""

    def __init__(self, work):
        self.work, self.number, self.patient, self.tries = Path(work), 0, True, []

    def notes(self):
        with suppress(OSError, ValueError):
            return json.loads((self.work / 'notes.json').read_text())
        return {}

    def _grows(self, key, act, seconds=15):
        before = self.notes().get(key) or 0
        size = len(before) if isinstance(before, list) else before
        act()
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            now = self.notes().get(key) or 0
            if (len(now) if isinstance(now, list) else now) > size:
                return True
            time.sleep(.2)
        return False

    def print_by_address(self):
        return self._print('by_address')

    def print_by_name(self):
        return self._print('by_name')

    def _print(self, queue):
        self.number += 1
        sheet = self.work / f'sheet-{self.number}.txt'
        sheet.write_text(f'A sheet for home {self.number}\n')
        done = self._grows('sheets', lambda: run('lp', '-d', queue, sheet, check=False, seconds=20), 25)
        run('cancel', '-a', queue, check=False, seconds=20)
        run('cupsenable', queue, check=False, seconds=20)
        return done

    def find_printer(self):
        return 'PWB' in run('ippfind', '-T', '4', '_ipp._tcp', '--print-name', check=False, seconds=20)

    def airplay(self):
        """This receiver and this sender do not always agree at once, with the VPN or without it. One sound of four is enough."""
        self.tries = [self._tone() for _ in range(4)] if self.patient else [self._tone()]
        return any(self.tries)

    def _tone(self):
        """A short tone over AirPlay, and the receiver has to get some sound."""
        def send():
            text = run(sys.executable, '-B', Path(__file__).resolve(), '--airplay', self.work / 'tone.wav', check=False, seconds=60)
            (self.work / 'airplay.log').write_text(text)
        for _ in range(40):                     # It may be starting again, and a knock at its door would be a guest as well.
            if time.time() - self.notes().get('speaker', 0) > 3:
                break
            time.sleep(.2)
        return self._grows('sound', send, 5)

    def cast(self):
        address = f'http://{COMPUTER}:8000/{secrets.token_hex(4)}.mp4'
        text = run(sys.executable, '-B', Path(__file__).resolve(), '--cast', address, check=False, seconds=45)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.notes().get('cast') == address:
                return True
            time.sleep(.2)
        (self.work / 'cast.log').write_text(text)
        return False

    def camera_udp(self):
        return self._watch('udp')

    def camera_tcp(self):
        return self._watch('tcp')

    def _watch(self, kind):
        text = run('ffmpeg', '-hide_banner', '-rtsp_transport', kind, '-timeout', '6000000', '-i',
                   f'rtsp://{HOME}:{CAMERA}/film', '-t', '1', '-f', 'null', '-', check=False, seconds=40)
        found = re.findall(r'frame=\s*(\d+)', text)
        return bool(found) and int(found[-1]) > 5

    def lamp(self):
        """The first step of pairing: the lamp answers with its salt and its key."""
        from http.client import HTTPConnection
        with suppress(OSError):
            connection = HTTPConnection(HOME, LAMP, timeout=5)
            connection.request('POST', '/pair-setup', b'\x00\x01\x00\x06\x01\x01', {'Content-Type': 'application/pairing+tlv8'})
            answer = connection.getresponse().read()
            return len(answer) > 300 and b'\x06\x01\x02' in answer
        return False

    def look(self):
        """What the card "Can I see my home devices?" finds."""
        from proxy_workbench.unblock.connection import nearby
        found = nearby.discover(nearby.Link(socket.if_nametoindex('cable0'), COMPUTER, '', 'home'), lambda: False)
        self.found = found
        return {'printer', 'airplay', 'camera', 'home', 'cast'} <= set(found['kinds'])

    ALL = ('print_by_address', 'print_by_name', 'find_printer', 'airplay', 'cast', 'camera_udp', 'camera_tcp', 'lamp', 'look')

    def all(self):
        return {name: getattr(self, name)() for name in self.ALL}


def send_airplay(tone):
    """pyatv as the sender. The card "Can I see my home devices?" finds the receiver, here only the sound counts."""
    import asyncio
    import pyatv
    from pyatv.conf import AppleTV, ManualService
    from pyatv.const import Protocol

    async def send():
        speaker = AppleTV(HOME, 'PWB Speaker')
        speaker.add_service(ManualService('pwb', Protocol.RAOP, RAOP, dict(
            txtvers='1', ch='2', cn='0,1', et='0,1', sr='44100', ss='16', tp='UDP', vn='65537', pw='false', md='0,1,2')))
        found = await pyatv.connect(speaker, asyncio.get_running_loop())
        try:
            await found.stream.stream_file(tone)
        finally:
            await asyncio.gather(*found.close())

    asyncio.run(send())
    return 0


def send_cast(address):
    """The real library of Home Assistant and others as the sender."""
    import uuid
    import pychromecast
    cast = pychromecast.get_chromecast_from_host((HOME, CAST, uuid.UUID(int=0), 'Chromecast', 'PWB Cast'), tries=1, timeout=6)
    cast.wait(timeout=8)
    cast.media_controller.play_media(address, 'video/mp4')
    cast.media_controller.block_until_active(8)
    cast.disconnect()
    return 0


def printers(work):
    """CUPS of this end with two queues to the same printer: by its address, and by the name that it announces."""
    conf = Path(work) / 'cups'
    for place in ('requests/tmp', 'cache'):
        os.makedirs(Path(work) / place, exist_ok=True)
        shutil.chown(Path(work) / place, 'root', 'lp')
        os.chmod(Path(work) / place, 0o1770)
    shutil.copytree('/etc/cups', conf, symlinks=True)
    (conf / 'cupsd.conf').write_text('LogLevel info\nListen /run/cups/cups.sock\nBrowsing Off\nDefaultAuthType None\n'
                                     '<Location />\nOrder allow,deny\nAllow all\n</Location>\n'
                                     '<Policy default>\n<Limit All>\nOrder deny,allow\n</Limit>\n</Policy>\n')
    (conf / 'cups-files.conf').write_text(f'ServerRoot {conf}\nAccessLog {work}/access.log\nErrorLog {work}/cups.log\n'
                                          f'RequestRoot {work}/requests\nTempDir {work}/requests/tmp\nStateDir /run/cups\n'
                                          f'CacheDir {work}/cache\nSystemGroup root\nFileDevice Yes\n')
    log = (Path(work) / 'cupsd.log').open('ab')
    start(log, 'cupsd', '-f', '-c', conf / 'cupsd.conf', '-s', conf / 'cups-files.conf')
    wait(lambda: Path('/run/cups/cups.sock').exists(), 'cups_not_started', 20)
    run('lpadmin', '-p', 'by_address', '-E', '-v', f'ipp://{HOME}:{PRINTER}/ipp/print', '-m', 'everywhere')
    run('lpadmin', '-p', 'by_name', '-E', '-v', 'dnssd://PWB%20Printer._ipp._tcp.local/', '-m', 'everywhere')
    return run('lpstat', '-v')


def answers(port):
    with suppress(OSError), socket.create_connection((HOME, port), 1):
        return True
    return False


def computer(work):
    """The first namespace: all errands in every mode of the whole-computer VPN."""
    from proxy_workbench.unblock.connection import home_printer
    import home_gateway
    faulthandler.dump_traceback_later(240, repeat=True)
    own_system('pwbcomputer', work)
    work, table, problems = Path(work), {}, []
    errands = Errands(work)
    for name, port in dict(printer=PRINTER, camera=CAMERA, lamp=LAMP, cast=CAST).items():
        wait(lambda: errands.notes() and answers(port), f'no_{name}_at_home', 40, .5)
    with ExitStack() as stack:
        data = work / 'data'
        say(printers(work))
        require(home_printer.found(), 'printer_not_noticed')
        exit_ = home_gateway.Exit(split_tun.Authority(work, (whole.SERVICE,)))
        stack.callback(exit_.shutdown)
        rows = home_gateway.nodes(exit_.port, exit_.password)
        table['without the VPN'] = errands.all()
        say(json.dumps(table['without the VPN']))
        say(f'sounds without the VPN: {errands.tries}')
        broken = [name for name, done in table['without the VPN'].items() if not done]
        for title, switch, options in (
                ('usual', False, {}), ('usual, kill switch', True, {}),
                ("I'm home", True, dict(nearby=True, direct_private=True)),
                ('closed', True, dict(nearby=True, direct_private=False))):
            with whole.session(data, kill_switch=switch) as found:
                whole.begin(found, rows, **options)
                with suppress(OSError), socket.create_connection((whole.TARGET, 80), 5) as sock:
                    sock.sendall(f'GET / HTTP/1.1\r\nHost: {whole.TARGET}\r\nConnection: close\r\n\r\n'.encode())
                    require(home_gateway.ANSWER in sock.recv(4096) + sock.recv(4096), 'not_behind_the_vpn', title)
                time.sleep(1)                   # What the programs have asked the router before the VPN was on is over.
                before, errands.patient = errands.notes(), title != 'closed'
                table[title] = errands.all()
                time.sleep(1)
                after = errands.notes()
                say(f'{title}: {json.dumps(table[title])} {errands.found}, '
                    f'{after["seen"] - before["seen"]} packets of the computer on the cable, names asked of the router: '
                    f'{sorted(set(after.get("home names", [])[len(before.get("home names", [])):]))}')
                say(f'sounds: {errands.tries}')
                require(after['seen'] > before['seen'] or title == 'closed', 'counter_is_broken')
                if not table[title]['airplay'] and title != 'closed':
                    say((work / 'airplay.log').read_text()[-300:] + '\n'.join(
                        row for row in (work / 'home.log').read_text('utf-8', 'replace').splitlines() if '.c:' in row)[-3500:])
            if left := after.get('leaks', [])[len(before.get('leaks', [])):]:
                problems.append(f'{title}: {left[:8]}')
            if title == 'closed' and after['seen'] != before['seen']:
                problems.append(f'closed: {after["seen"] - before["seen"]} packets have reached the home')
    say('leaks: ' + json.dumps(problems))
    if broken:                                  # The other errands have told their part all the same.
        say(_tail(work))
    print(json.dumps(dict(table=table, leaks=problems, broken=broken, packets=errands.notes().get('seen'))), flush=True)
    return 0


def _tail(work):
    return json.dumps(Errands(work).notes(), indent=1) + ''.join(f'\n--- {name}\n' + (Path(work) / name).read_text('utf-8', 'replace')[-2500:]
                   for name in ('home.log', 'pwbhome.avahi.log', 'pwbcomputer.avahi.log', 'cups.log', 'cast.log', 'airplay.log') if (Path(work) / name).exists())


# ---------------------------------------------------------------- both ends

@contextmanager
def cable():
    for name in (HERE, THERE):
        run('ip', 'netns', 'add', name)
    try:
        run('ip', '-n', HERE, 'link', 'add', 'cable0', 'type', 'veth', 'peer', 'name', 'cable0', 'netns', THERE)
        for name, address in ((HERE, COMPUTER), (THERE, HOME)):
            for words in (('link', 'set', 'lo', 'up'), ('link', 'set', 'cable0', 'up'), ('addr', 'add', f'{address}/24', 'brd', '+', 'dev', 'cable0')):
                run('ip', '-n', name, *words)
        # The router is at the other end as well. It only listens: what reaches it has left the home.
        run('ip', '-n', THERE, 'addr', 'add', '192.168.188.1/24', 'dev', 'cable0')
        run('ip', '-n', HERE, 'route', 'add', 'default', 'via', '192.168.188.1')
        yield
    finally:
        for name in (HERE, THERE):
            for pid in run('ip', 'netns', 'pids', name, check=False).split():
                with suppress(OSError, ValueError):
                    os.kill(int(pid), signal.SIGKILL)
            run('ip', 'netns', 'del', name, check=False)


def material(work):
    """A tone and a certificate for the receiver."""
    run('ffmpeg', '-hide_banner', '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100', '-t', '3', '-ac', '2', work / 'tone.wav')
    run('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=cast', '-days', '2', '-keyout', work / 'key.pem', '-out', work / 'crt.pem')
    (work / 'cast.pem').write_text((work / 'crt.pem').read_text() + (work / 'key.pem').read_text())


#: What has to be so: everything at home works with the VPN on, and nothing of it once the local access is closed. Avahi goes on
#: telling names that it has heard before, so an old name of the printer says nothing. That no packet leaves is counted apart.
WANTED = {mode: {name: mode != 'closed' for name in Errands.ALL if (mode, name) != ('closed', 'find_printer')}
          for mode in ('usual', 'usual, kill switch', "I'm home", 'closed')}


def all_of_it():
    from proxy_workbench.vpn import distribution as vpn_distribution
    require(os.geteuid() == 0, 'administrator_required')
    with tempfile.TemporaryDirectory(prefix='pwb-nearby-', dir='/var/lib', ignore_cleanup_errors=True) as work:
        work = Path(work)
        os.chmod(work, 0o755)
        # The machine has its own CUPS, Avahi and receiver by now, and they would answer in the place of ours.
        run('systemctl', 'stop', 'cups.socket', 'cups.path', 'cups', 'cups-browsed', 'avahi-daemon.socket', 'avahi-daemon', 'shairport-sync', check=False)
        run('aa-teardown', check=False)
        material(work)
        # The namespaces have no internet, so the core is fetched before.
        vpn_distribution.install(work / 'data', download=True)
        with cable():
            me = (sys.executable, '-B', str(Path(__file__).resolve()))
            there = subprocess.Popen(['ip', 'netns', 'exec', THERE, 'unshare', '--uts', *me, '--home', str(work)], stdin=subprocess.DEVNULL)
            try:
                done = subprocess.run(['ip', 'netns', 'exec', HERE, 'unshare', '--uts', *me, '--computer', str(work)], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, timeout=1500)
            finally:
                there.kill()
                there.wait(10)
        text = done.stdout.decode('utf-8', 'replace').strip().splitlines()
        require(done.returncode == 0 and text, 'computer_failed', _tail(work))
        report = json.loads(text[-1])
    say(json.dumps(report, indent=1))
    require(not report['leaks'], 'packets_past_the_vpn', json.dumps(report['leaks'], indent=1))
    require(not report['broken'], 'check_is_broken', str(report['broken']))
    wrong = {f'{mode}: {name}': report['table'][mode][name] for mode, rows in WANTED.items() for name, value in rows.items()
             if report['table'][mode][name] != value}
    require(not wrong, 'another_result', json.dumps(wrong, indent=1))
    return dict(ok=True, **report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('home', 'computer', 'camera', 'lamp', 'cast', 'airplay'):
        parser.add_argument('--' + name, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    for name, work in (('home', home), ('computer', computer), ('camera', camera), ('lamp', lamp), ('cast', send_cast), ('airplay', send_airplay)):
        if value := getattr(args, name):
            try:
                disposable(('linux',))
            except CheckFailed:
                return 2
            try:
                return work(value)
            except CheckFailed as exc:
                print(exc.code, exc.detail, file=sys.stderr, flush=True)
                return 1

    def action():
        disposable(('linux',))
        return all_of_it()

    return split_tun.finish('Things at home behind the VPN', action)


if __name__ == '__main__':
    raise SystemExit(main())
