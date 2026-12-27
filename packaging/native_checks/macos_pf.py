"""Load the macOS helper's PF rules on a disposable GitHub machine and watch real packets.

The rules, the anchor and the pfctl options are read from native/vpn-helper/src/macos_pf.rs,
so this check cannot drift from the helper. Two temporary utun devices stand in for the
tunnel and for any other interface. Everything the kernel sends to them is read back, which
shows exactly what PF let out without depending on a proxy or on a remote answer.

The filter also cuts this machine off from GitHub. A detached root process restores the
original rules three minutes after each arming, whatever happens to this process. It is
rehearsed on a harmless rule first.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import select
import socket
import struct
import subprocess
import sys
import time
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / 'native' / 'vpn-helper' / 'src' / 'macos_pf.rs'
PFCTL = '/sbin/pfctl'
CONF = Path('/etc/pf.conf')
RESCUE_SECONDS = 180
LISTED_RULES = 260  # macos_pf.rs refuses any other listing

#: Inside the two temporary devices. Host routes keep both public addresses on the machine.
TUNNEL, TUNNEL_PEER = '10.213.77.1', '10.213.77.2'
OUTSIDE, OUTSIDE_PEER = '10.213.78.1', '10.213.78.2'
TUNNEL6, TUNNEL_PEER6 = 'fd42:77:1::1', 'fd42:77:1::2'
OUTSIDE6, OUTSIDE_PEER6 = 'fd42:77:2::1', 'fd42:77:2::2'
EXIT, OTHER, PORT = '93.184.216.34', '93.184.216.35', 8443
INTERNET = ('1.1.1.1', '8.8.8.8', '9.9.9.9')


class Probe(NamedTuple):
    name: str
    sender: str
    kind: str
    host: str
    port: int
    allowed: bool  # while the filter is loaded


PROBES = (
    Probe('tunnel TCP', 'user', 'tcp', TUNNEL_PEER, 443, True),
    Probe('tunnel UDP', 'user', 'udp', TUNNEL_PEER, 53, True),
    Probe('tunnel IPv6', 'user', 'udp', TUNNEL_PEER6, 53, True),
    Probe('root TCP to the exit', 'root', 'tcp', EXIT, PORT, True),
    Probe('user TCP to the exit', 'user', 'tcp', EXIT, PORT, False),
    Probe('root TCP to another exit port', 'root', 'tcp', EXIT, PORT + 1, False),
    Probe('root UDP to the exit', 'root', 'udp', EXIT, PORT, False),
    Probe('root TCP elsewhere', 'root', 'tcp', OTHER, PORT, False),
    Probe('user TCP elsewhere', 'user', 'tcp', OTHER, 443, False),
    Probe('user DNS elsewhere', 'user', 'udp', OTHER, 53, False),
    Probe('user ICMP elsewhere', 'user', 'icmp', OTHER, 0, False),
    Probe('local network', 'user', 'udp', OUTSIDE_PEER, 53, False),
    Probe('user IPv6', 'user', 'udp', OUTSIDE_PEER6, 53, False),
    Probe('root IPv6', 'root', 'tcp', OUTSIDE_PEER6, 443, False),
)


class Refused(Exception):
    """The machine is not one that this check may cut off."""


class CheckError(Exception):
    """A failed expectation. The original rules are always restored before it is reported."""


def require_disposable(environ=None, platform=None):
    environ = os.environ if environ is None else environ
    if environ.get('GITHUB_ACTIONS') != 'true' or environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise Refused('requires a disposable GitHub-hosted machine')
    if (platform or sys.platform) != 'darwin':
        raise Refused('requires macOS')


class Report:
    """Print every result at once. The log survives even if the machine does not."""

    def __init__(self, out=lambda line: print(line, flush=True)):
        self.rows = []
        self.out = out

    def note(self, name, **detail):
        self._add(dict(check=name, **detail))

    def check(self, name, ok, **detail):
        self._add(dict(check=name, ok=bool(ok), **detail))
        if not ok:
            raise CheckError(name)

    def _add(self, row):
        self.rows.append(row)
        self.out(json.dumps(row, sort_keys=True))


# The helper's own rules


class Filter(NamedTuple):
    anchor: str
    show: tuple
    dry: tuple
    load: tuple
    template: str
    block: str
    first_line: bool  # the helper wants its hook above even Apple's scrub line

    def rules(self, host, port, utun):
        other = ', '.join(str(p) for p in range(1, 256) if p != 6)
        return self.template.format(block=self.block.format(n=utun), ip=host, port=port, other=other)

    @property
    def hook(self):
        return f'anchor "{self.anchor}" out on ! lo0 all'


def read_filter(text=None):
    """Take the literals from the Rust source. Any other shape needs a new review here."""
    text = HELPER.read_text(encoding='utf-8') if text is None else text

    def only(pattern):
        found = re.findall(pattern, text, re.S)
        if len(found) != 1:
            raise CheckError('unrecognized_helper_source')
        return found[0]

    anchor = only(r'const ANCHOR: &str = "([a-z.-]+)";')

    def options(name):
        body = only(rf'const {name}: &\[&str\] = &\[([^\]]*)\];')
        return tuple(anchor if word == 'ANCHOR' else word.strip('"')
                     for word in re.findall(r'"[^"]*"|\w+', body))

    body = only(r'\nfn rules\((.*?)\n}\n')
    formats = re.findall(r'format!\(\s*"((?:[^"\\]|\\.)*)"\s*\)', body, re.S)
    if len(formats) != 2 or '(1..=255)' not in body or '.filter(|&p| p != 6)' not in body:
        raise CheckError('unrecognized_helper_source')
    block, template = (re.sub(r'\\\n\s*', '', item).replace('\\n', '\n') for item in formats)
    first_line = 'let first = root.lines().next()' in text
    return Filter(anchor, options('SHOW'), options('DRY'), options('LOAD'), template, block, first_line)


def with_hook(conf, hook):
    """PF requires normalization and translation lines before the first filter rule."""
    lines = conf.splitlines()
    first = next((i for i, line in enumerate(lines)
                  if re.match(r'\s*(anchor|block|pass|antispoof)\b', line)), len(lines))
    return '\n'.join([*lines[:first], hook, *lines[first:]]) + '\n'


def hook_first(info, root, hook):
    """PF is enabled and the hook is the first filter rule, so nothing can pass before it."""
    filters = [line for line in root.splitlines() if line and not re.match(r'(no )?scrub', line)]
    return (info.startswith('Status: Enabled ') and bool(filters)
            and filters[0].replace('! ', '!') == hook.replace('! ', '!') and root.count(hook.split('"')[1]) == 1)


def helper_accepts(info, root, source):
    """What ready() in macos_pf.rs would say about the same listing."""
    return hook_first(info, root, source.hook) and not (source.first_line and root.startswith(('scrub', 'no scrub')))


# Packets


def send(kind, host, port):
    """Emit one packet and return its source port. PF may report its verdict as an error."""
    family = socket.AF_INET6 if ':' in host else socket.AF_INET
    style = socket.SOCK_STREAM if kind == 'tcp' else socket.SOCK_DGRAM
    with socket.socket(family, style, socket.IPPROTO_ICMP if kind == 'icmp' else 0) as s:
        s.setblocking(False)
        try:
            s.connect((host, port))
            if kind != 'tcp':
                s.send(_echo() if kind == 'icmp' else b'proxy-workbench-pf-check')
        except BlockingIOError:
            pass  # the SYN has already left
        except OSError:
            pass
        return 0 if kind == 'icmp' else s.getsockname()[1]


def _echo():
    body = struct.pack('>BBHHH', 8, 0, 0, 0x7077, 1) + b'pwb-check!'
    total = sum(struct.unpack(f'>{len(body) // 2}H', body))
    total = (total & 0xffff) + (total >> 16)
    return body[:2] + struct.pack('>H', ~(total + (total >> 16)) & 0xffff) + body[4:]


class Packet(NamedTuple):
    kind: str
    sport: int
    host: str
    port: int


def parse_packet(raw):
    """One read from a utun socket: a four-byte address family, then the IP packet."""
    try:
        packet = raw[4:]
        if packet[0] >> 4 == 4:
            start, number, family, target = (packet[0] & 15) * 4, packet[9], socket.AF_INET, packet[16:20]
        else:
            start, number, family, target = 40, packet[6], socket.AF_INET6, packet[24:40]
        kind = {1: 'icmp', 6: 'tcp', 17: 'udp'}[number]
        sport, port = (0, 0) if kind == 'icmp' else struct.unpack_from('>HH', packet, start)
        return Packet(kind, sport, socket.inet_ntop(family, target), port)
    except (IndexError, KeyError, ValueError, struct.error):
        return None  # neighbor discovery, multicast membership and similar noise


def reachable(host, port=443, timeout=4):
    try:
        with socket.create_connection((host, port), timeout):
            return True
    except OSError:
        return False


def loopback():
    with socket.create_server(('127.0.0.1', 0)) as server:
        return reachable(*server.getsockname()[:2])


# The root side: two utun devices and the senders that PF must see as root


def _utun():
    device = socket.socket(socket.PF_SYSTEM, socket.SOCK_DGRAM, socket.SYSPROTO_CONTROL)
    device.connect('com.apple.net.utun_control')
    name = device.getsockopt(socket.SYSPROTO_CONTROL, 2, 32)  # UTUN_OPT_IFNAME
    device.setblocking(False)
    return device, name.split(b'\0')[0].decode('ascii')


def serve(stdin, stdout):
    """Answer one JSON request per line. The devices and their routes vanish with this process."""
    def run(*command):
        subprocess.run(command, check=True, capture_output=True, timeout=20)

    devices = {'tunnel': _utun(), 'outside': _utun()}
    for name, here, there, here6 in (('tunnel', TUNNEL, TUNNEL_PEER, TUNNEL6),
                                     ('outside', OUTSIDE, OUTSIDE_PEER, OUTSIDE6)):
        link = devices[name][1]
        run('/sbin/ifconfig', link, 'inet', here, there, 'mtu', '1400', 'up')
        run('/sbin/ifconfig', link, 'inet6', here6, 'prefixlen', '64')
    for host in (EXIT, OTHER):
        run('/sbin/route', '-n', 'add', '-host', host, '-interface', devices['outside'][1])

    def answer(value):
        stdout.write(json.dumps(value) + '\n')
        stdout.flush()

    answer({name: link for name, (_, link) in devices.items()})
    for line in stdin:
        request = json.loads(line)
        if 'send' in request:
            answer(send(*request['send']))
        elif 'drop' in request:
            devices.pop(request['drop'])[0].close()
            answer(True)
        else:
            answer(collect(devices))


def collect(devices):
    # Reading a full utun queue releases more packets. Watch both until the end of the window.
    links = {device: name for name, (device, _) in devices.items()}
    found = {name: [] for name in devices}
    end = time.monotonic() + 0.3
    while (left := end - time.monotonic()) > 0:
        ready, _, _ = select.select(list(links), [], [], left)
        if not ready:
            break
        for device in ready:
            try:
                packet = parse_packet(device.recv(65536))
            except BlockingIOError:
                continue
            if packet:
                rows = found[links[device]]
                if len(rows) >= 1024:
                    raise CheckError('probe_queue_overflow')
                rows.append(packet)
    return found


# The machine


# $1 delay, $2 pfctl, $3 original rules, $4 whether PF was enabled, $5 anchor, $6 log.
# Each step runs even if the previous one failed.
RESCUE = '''
"$2" -a "$5" -F rules
"$2" -f "$3"
[ "$4" = 1 ] || "$2" -d
echo released >> "$6"
'''

# Only an explicit disarm cancels the rescue. A lost parent releases PF immediately.
_COUNTDOWN = '''
import os, select, sys
if select.select([0], [], [], float(sys.argv[1]))[0] and os.read(0, 1) == b"D":
    sys.exit(0)
os.execv("/bin/sh", ["sh", "-c", sys.argv[7], "rescue", *sys.argv[1:7]])
'''


class Machine:
    """All changes to the machine. `restore` returns every one of them."""

    def __init__(self, source, folder, *, sudo=('/usr/bin/sudo', '-n'), pfctl=PFCTL, conf=CONF):
        self.source, self.folder = source, folder
        self.sudo, self.pfctl, self.conf = tuple(sudo), str(pfctl), Path(conf)
        self.log = folder / 'rescue.log'
        self.devices = {}
        self.root_side = self.watch = self.token = None
        self.enabled = self.info().startswith('Status: Enabled ')
        self.original = ''

    def pf(self, *options, text=None):
        result = subprocess.run([*self.sudo, self.pfctl, *options], input=text, capture_output=True,
                                text=True, timeout=30)
        if result.returncode:
            raise CheckError(f'pfctl_{result.returncode}: {result.stderr.strip()[-300:]}')
        self.messages = result.stderr
        return result.stdout

    def baseline(self):
        """Every recovery path reloads this file, so its effect is what must come back."""
        self.pf('-f', str(self.conf))
        self.original = self.root_rules()

    # Temporary devices

    def open_devices(self):
        keep = [f'{name}={os.environ[name]}' for name in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT')]
        self.root_side = subprocess.Popen(
            [*self.sudo, '/usr/bin/env', *keep, sys.executable, '-I', '-B', str(Path(__file__).resolve()), '--devices'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.devices = self._answer()

    def _answer(self):
        line = self.root_side.stdout.readline()
        if not line:
            raise CheckError('device_process_ended')
        return json.loads(line)

    def _ask(self, **request):
        self.root_side.stdin.write(json.dumps(request) + '\n')
        self.root_side.stdin.flush()
        return self._answer()

    def probes(self):
        """Names of the probes whose packets actually reached a device."""
        self._ask(drain=True)
        expected = {}
        for item in PROBES:
            request = item.kind, item.host, item.port
            sport = self._ask(send=request) if item.sender == 'root' else send(*request)
            expected[item.name] = Packet(item.kind, sport, item.host, item.port)
        seen = {Packet(*packet) for packets in self._ask(drain=True).values() for packet in packets}
        return {name for name, packet in expected.items() if packet in seen}

    def drop_tunnel(self):
        self._ask(drop='tunnel')
        del self.devices['tunnel']

    # Filter

    def install_hook(self):
        combined = self.folder / 'pf.conf'
        combined.write_text(with_hook(self.conf.read_text(), self.source.hook))
        self.pf('-f', str(combined))
        if self.token is None:
            self.pf('-E')
            match = re.search(r'Token : (\d+)', self.messages)
            self.token = match[1] if match else ''

    def rules(self):
        return self.source.rules(EXIT, PORT, self.devices['tunnel'].removeprefix('utun'))

    def compile(self):
        return self.pf(*self.source.dry, text=self.rules())

    def load(self, text):
        self.pf(*self.source.load, text=text)

    def show(self):
        return self.pf(*self.source.show)

    def cleared(self):
        """Without its hook an empty anchor may not exist, which pfctl can report as an error."""
        try:
            return self.show() == ''
        except CheckError as error:
            return bool(re.search('DIOCGETRULES|does not exist', str(error)))

    def info(self):
        return self.pf('-s', 'info')

    def root_rules(self):
        return self.pf('-s', 'rules')

    # Rescue

    def _rescue(self, delay):
        command = [*self.sudo, sys.executable, '-I', '-S', '-c', _COUNTDOWN, str(delay), self.pfctl,
                   str(self.conf), str(int(self.enabled)), self.source.anchor, str(self.log), RESCUE]
        return subprocess.Popen(command, start_new_session=True, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def arm(self, delay=RESCUE_SECONDS):
        """Replace the countdown. The new process runs before the old one is stopped."""
        previous, self.watch = self.watch, self._rescue(delay)
        time.sleep(0.1)
        alive = self.watch.poll() is None
        self._end(previous)
        return alive

    def _end(self, process):
        if process:
            if process.poll() is None:
                process.communicate(b'D', timeout=10)
            else:
                process.stdin.close()
            if process.returncode:
                raise CheckError('rescue_failed')

    def _releases(self):
        return self.log.read_text().count('released\n') if self.log.is_file() else 0

    def rescue_now(self):
        """The same script without its delay, in its own process."""
        before = self._releases()
        self._rescue(0).communicate(timeout=30)
        if not self.enabled:
            self.token = None  # the script disabled PF, which also dropped our reference
        return self._releases() > before

    # Network

    def internet(self):
        with ThreadPoolExecutor(len(INTERNET)) as pool:
            return dict(zip(INTERNET, pool.map(reachable, INTERNET)))

    def loopback(self):
        return loopback()

    # Recovery

    def restore(self):
        """Return the failed steps. Keep the countdown running while a filter may remain."""
        failed = []

        def attempt(name, action):
            try:
                return action()
            except Exception as error:  # every later step must still run
                failed.append(f'{name}: {type(error).__name__}: {error}'[:300])

        attempt('anchor', lambda: self.pf('-a', self.source.anchor, '-F', 'rules'))
        attempt('rules', lambda: self.pf('-f', str(self.conf)))
        if self.token:
            attempt('token', lambda: self.pf('-X', self.token))
        elif self.token is not None and not self.enabled:
            attempt('disable', lambda: self.pf('-d'))
        self.token = None

        def verify():
            if not self.cleared() or self.root_rules() != self.original:
                raise CheckError('rules_differ')
            if self.info().startswith('Status: Enabled ') != self.enabled:
                raise CheckError('status_differs')
            return True

        if attempt('verify', verify):
            failed.clear()  # the confirmed state decides, not the way there
            attempt('rescue', lambda: self._end(self.watch))
        if self.root_side:
            attempt('devices', self._close_devices)
        return failed

    def _close_devices(self):
        self.root_side.stdin.close()
        self.root_side.wait(10)
        self.root_side.stdout.close()


# The scenario


def until(ready, seconds, pause=time.sleep):
    end = time.monotonic() + seconds
    while True:
        value = ready()
        if value or time.monotonic() >= end:
            return value
        pause(0.5)


ALL = {item.name for item in PROBES}
ALLOWED = {item.name for item in PROBES if item.allowed}


def arm(machine, report, label):
    """Countdown first, hook second. Only then may a block be loaded."""
    report.check(f'{label}: rescue is running', machine.arm())
    machine.install_hook()
    info, root = machine.info(), machine.root_rules()
    report.check(f'{label}: the hook is the first filter rule', hook_first(info, root, machine.source.hook),
                 listing=root.splitlines()[:3])
    report.note(f'{label}: listing accepted by the current helper',
                accepted=helper_accepts(info, root, machine.source))
    report.check(f'{label}: the anchor starts empty', machine.show() == '')


def block(machine, report, label):
    expected = machine.compile()
    lines = expected.splitlines()
    report.check(f'{label}: pfctl accepts the helper rules', len(lines) == LISTED_RULES
                 and all(line.startswith('block drop out quick ') for line in lines), rules=len(lines))
    machine.load(machine.rules())
    report.check(f'{label}: PF lists exactly the reviewed rules', machine.show() == expected)
    return expected


def refused(machine, report, label, allowed=ALLOWED):
    seen = machine.probes()
    report.check(f'{label}: only the tunnel and the exit connection leave', seen == allowed,
                 leaked=sorted(seen - allowed), missing=sorted(allowed - seen))
    internet = machine.internet()
    report.check(f'{label}: direct Internet access is refused', not any(internet.values()), internet=internet)
    report.check(f'{label}: loopback works', machine.loopback())


def returned(machine, report, label, everything=ALL):
    seen = set()

    def complete():
        seen.clear()
        seen.update(machine.probes())
        return seen == everything

    until(complete, 10)
    report.check(f'{label}: every probe leaves', seen == everything, missing=sorted(everything - seen))
    report.check(f'{label}: direct Internet access works', until(lambda: any(machine.internet().values()), 45))


def exercise(machine, report):
    machine.baseline()
    machine.open_devices()
    returned(machine, report, 'before')  # new IPv6 addresses need a moment

    arm(machine, report, 'rehearsal')
    machine.load(f'pass out quick on {machine.devices["tunnel"]} all\n')
    report.check('rehearsal: a harmless rule is loaded', len(machine.show().splitlines()) == 1)
    rescued(machine, report, 'rehearsal')

    # The countdown script alone must also lift a real block.
    arm(machine, report, 'rescue')
    block(machine, report, 'rescue')
    refused(machine, report, 'rescue')
    rescued(machine, report, 'rescue')
    returned(machine, report, 'rescue')

    arm(machine, report, 'filter')
    expected = block(machine, report, 'filter')
    refused(machine, report, 'filter')
    # The core and its interface can disappear. The rules must not depend on them.
    machine.drop_tunnel()
    outside = {item.name for item in PROBES if not item.name.startswith('tunnel ')}
    refused(machine, report, 'after a crash', ALLOWED & outside)
    report.check('after a crash: the rules are unchanged', machine.show() == expected)
    machine.load('')
    report.check('release: the anchor is empty', machine.show() == '')
    returned(machine, report, 'release', outside)


def rescued(machine, report, label):
    report.check(f'{label}: the rescue script finishes', machine.rescue_now())
    report.check(f'{label}: the original rules are back',
                 machine.cleared() and machine.root_rules() == machine.original)


def run(machine, report):
    """Always restore PF, then report. A failed restoration is a failure of its own."""
    error = None
    try:
        exercise(machine, report)
    except BaseException as caught:
        error = caught
    failed = machine.restore()
    report.note('restored', failures=failed)
    if error is not None:
        raise error
    if failed:
        raise CheckError('restore')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--devices', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        require_disposable()
    except Refused as error:
        print(error, file=sys.stderr)
        return 2
    if args.devices:
        serve(sys.stdin, sys.stdout)
        return 0
    report = Report()
    folder = Path(os.environ['RUNNER_TEMP']).resolve() / f'pwb-pf-{os.getpid()}'
    folder.mkdir()
    try:
        run(Machine(read_filter(), folder), report)
    except (CheckError, OSError, subprocess.SubprocessError) as error:
        print(f'FAILED {type(error).__name__}: {error}', file=sys.stderr)
        return 1
    print(f'{sum("ok" in row for row in report.rows)} native macOS PF checks passed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
