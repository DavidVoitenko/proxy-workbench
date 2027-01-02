"""A computer that loses its power, sleeps or changes its network at every moment of a connection. A virtual one.

    python packaging/native_checks/neverdark_power_linux.py browser
    python packaging/native_checks/neverdark_power_linux.py computer --only '^power'

Nobody can pull the plug of a machine of GitHub, or let it sleep. So this starts a whole Ubuntu with the settings of a
desktop inside of it: NetworkManager, systemd-resolved, the system bus, polkit, two network cards. The application runs
there as an ordinary user, and the whole-computer mode asks polkit for its rights like on any desktop.

* `power`: the machine is reset without a word, as by a power cut. What the disk has not got yet is lost. Then it starts
  again, first without the application and then with it.
* `sleep`: a real suspend to memory, also with another network at the end of it.
* `network`: the card loses its link, the computer moves to another network, or the router answers no question for names.

Our VPN servers, their exit and a page that stands for the internet itself run on the host. What is measured is the same
as in `neverdark.py`.
"""
from __future__ import annotations

import argparse
from collections import deque
from contextlib import ExitStack, suppress
from dataclasses import dataclass
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn as base                       # noqa: E402
import neverdark as moments                     # noqa: E402
import neverdark_parts as parts                 # noqa: E402
import split_tun                                # noqa: E402
from neverdark_parts import DARK, OPEN, SERVER  # noqa: E402
from split_tun import CheckFailed, disposable, require, wait    # noqa: E402

IMAGE = 'https://cloud-images.ubuntu.com/minimal/releases/noble/release/ubuntu-24.04-minimal-cloudimg-amd64.img'
#: Addresses that exist only on the host: our servers, and a page that stands for the internet itself.
NEAR, WORLD, NAME = '93.184.216.34', '93.184.216.40', 'vpn.pwb-check.test'
PERSON, HOME = 'person', '/home/person'
PACKAGES = ('network-manager', 'dbus-user-session', 'gsettings-desktop-schemas', 'dconf-gsettings-backend', 'dconf-service',
            'libglib2.0-bin', 'polkitd', 'pkexec', 'iproute2', 'nftables', 'procps')
LIMIT = 3000


@dataclass(frozen=True)
class Case:
    what: str                                   # power, sleep or network
    act: str                                    # the moment, as in `neverdark.py`
    browser: bool
    promise: bool = False
    after: float = 0.0
    how: str = ''

    @property
    def name(self):
        return ' '.join(filter(None, (self.what, self.how, 'browser' if self.browser else 'computer', self.act, (
            f'+{self.after:g}s' if self.act not in ('connected', 'stopped') else ''), 'promised' if self.promise else '')))


def cases():
    found = []
    for browser in (True, False):
        for promise in (False, True):
            found += [Case('power', 'connected', browser, promise)]
            found += [Case('power', 'connecting', browser, promise, after) for after in (.3, .8, 1.5, 2.5)]
            found += [Case('power', 'changing', browser, promise, .1)]
            found += [Case('power', 'disconnecting', browser, promise, after) for after in (.05, .4)]
            found += [Case('sleep', 'connected', browser, promise, how=how) for how in ('same', 'other')]
            found += [Case('network', 'connected', browser, promise, how=how) for how in ('link', 'other', 'names', 'away')]
            found += [Case('network', 'connecting', browser, promise, 1.0, how='link')]
    return found


# -- inside of the virtual computer ------------------------------------------

def agent(data, world):
    """Runs inside. Reads one command in a line and answers it; every page and every word of the window is a line too."""
    lock, program = threading.Lock(), parts.Program(data, dict(world, ask='/usr/bin/pkexec'), Path(HOME) / 'program.log')

    def say(**row):
        with lock:
            print(json.dumps(row, default=str), flush=True)

    class Tell(list):
        """The end of each measurement is the moment when its line leaves."""

        def __init__(self, kind):
            super().__init__()
            self.kind = kind

        def append(self, row):
            say(**{self.kind: [row[1] - row[0], *row[2:]]})

    def machine():
        # NetworkManager gives a card another number each time it comes back.
        return dict(proxy=parts.system_proxy(), saved=base.output('gsettings', 'list-recursively', 'org.gnome.system.proxy'),
                    links=sorted(os.listdir('/sys/class/net')), rules=base.output('ip', 'rule'),
                    routes=sorted(re.sub(r' metric \d+', '', base.output('ip', 'route')).split('\n')),
                    names=base.output('resolvectl', 'dns'))

    with parts.Watch(world['word'], program, True, public=world['public']) as watch:
        watch.pages, watch.claims = Tell('page'), Tell('claim')
        say(ready=True)
        for line in sys.stdin:
            order = json.loads(line)
            try:
                answer = {'begin': lambda: program.begin(90), 'ask': lambda: program.ask(order['action'], **order['fields']),
                          'state': program.state, 'machine': machine, 'parts': program.parts, 'quit': program.quit,
                          'tail': program.tail}[order['do']]()
                say(reply=order['number'], answer=answer)
            except Exception as exc:            # The host decides what that means.
                say(reply=order['number'], error=f'{type(exc).__name__} {exc} {getattr(exc, "detail", "")}'[:2000])
    return 0


# -- the host ----------------------------------------------------------------

class Virtual:
    """One computer with a disk of its own, two network cards and a third one for this check alone."""

    def __init__(self, work):
        self.work, self.child, self.port, self._qmp = Path(work), None, base.free_port(), None
        self.key = self.work / 'key'
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(self.key)], check=True)

    def prepare(self):
        image, disk = self.work / 'image.img', self.work / 'disk.qcow2'
        subprocess.run(['curl', '-fsSL', '--retry', '5', '-o', str(image), IMAGE], check=True, timeout=400)
        subprocess.run(['qemu-img', 'create', '-q', '-f', 'qcow2', '-F', 'qcow2', '-b', str(image), str(disk), '12G'], check=True)
        public = self.key.with_suffix('.pub').read_text().strip()
        rule = ('polkit.addRule(function(action, subject) { if (action.id == "org.freedesktop.policykit.exec" && '
                f'subject.user == "{PERSON}") return polkit.Result.YES; }});\n')
        (self.work / 'meta-data').write_text('instance-id: neverdark\nlocal-hostname: neverdark\n')
        (self.work / 'user-data').write_text('#cloud-config\n' + json.dumps(dict(
            users=[dict(name=PERSON, shell='/bin/bash', sudo='ALL=(ALL) NOPASSWD:ALL', ssh_authorized_keys=[public])],
            package_update=True, packages=[*PACKAGES],
            write_files=[dict(path='/etc/polkit-1/rules.d/49-check.rules', content=rule)],
            runcmd=[['loginctl', 'enable-linger', PERSON]])))
        (self.work / 'network-config').write_text(json.dumps(dict(version=2, ethernets=dict(
            net0=dict(match=dict(macaddress='52:54:00:00:00:01'), **{'set-name': 'net0'}, dhcp4=True),
            net1=dict(match=dict(macaddress='52:54:00:00:00:02'), **{'set-name': 'net1'}, dhcp4=True, optional=True),
            side=dict(match=dict(macaddress='52:54:00:00:00:09'), **{'set-name': 'side'}, addresses=['10.0.9.15/24'],
                      optional=True)))))
        subprocess.run(['cloud-localds', '-N', str(self.work / 'network-config'), str(self.work / 'seed.img'),
                        str(self.work / 'user-data'), str(self.work / 'meta-data')], check=True)

    def start(self):
        cards = []
        for name, net, mac, more in (('net0', '10.0.2.0/24', '01', ''), ('net1', '10.0.3.0/24', '02', ''),
                                     ('side', '10.0.9.0/24', '09', f',restrict=on,hostfwd=tcp:127.0.0.1:{self.port}-10.0.9.15:22')):
            cards += ['-netdev', f'user,id={name},net={net},ipv6=off{more}', '-device',
                      f'virtio-net-pci,netdev={name},id=card-{name},mac=52:54:00:00:00:{mac}']
        control = self.work / 'qmp'
        with (self.work / 'serial.log').open('ab') as log:
            self.child = subprocess.Popen([
                'qemu-system-x86_64', '-machine', 'q35,accel=kvm', '-cpu', 'host', '-smp', '2', '-m', '3072', '-display', 'none',
                '-global', 'ICH9-LPC.disable_s3=0', '-serial', f'file:{self.work / "console.log"}',
                '-qmp', f'unix:{control},server=on,wait=off', '-drive', f'file={self.work / "disk.qcow2"},if=virtio,cache=writeback',
                '-drive', f'file={self.work / "seed.img"},if=virtio,format=raw', *cards], stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        wait(control.exists, 'virtual_computer_did_not_start', 20)
        self._qmp = socket.socket(socket.AF_UNIX)
        self._qmp.settimeout(20)
        self._qmp.connect(str(control))
        self._lines = self._qmp.makefile('r')
        self._lines.readline()
        self.tell('qmp_capabilities')

    def tell(self, order, **arguments):
        self._qmp.sendall(json.dumps(dict(execute=order, arguments=arguments)).encode() + b'\n')
        while True:
            row = json.loads(self._lines.readline())
            if 'error' in row:
                raise CheckFailed('virtual_computer_refused', str(row))
            if 'return' in row:
                return row['return']

    def sleep(self):
        """Suspend to memory, as when the lid is closed. A card that is still coming back from the last time refuses at first."""
        for _ in range(4):
            with suppress(subprocess.SubprocessError):      # It falls asleep before it can answer.
                self.run('sudo systemctl suspend --no-block', 10, False)
            with suppress(CheckFailed):
                return wait(lambda: self.tell('query-status')['status'] == 'suspended', 'awake', 12)
        raise CheckFailed('did_not_fall_asleep', self.run(
            'sudo journalctl -b --no-pager | grep -iE "suspend|sleep|PM:|freez" | grep -v sudo | tail -40; systemctl list-jobs', 20, False))

    def link(self, name, up):
        self.tell('set_link', name=f'card-{name}', up=up)

    def ssh(self, *command):
        return ['ssh', '-q', '-i', str(self.key), '-p', str(self.port), '-o', 'StrictHostKeyChecking=no', '-o',
                'UserKnownHostsFile=/dev/null', '-o', 'ConnectTimeout=3', '-o', 'ServerAliveInterval=5', '-o',
                'ServerAliveCountMax=24', f'{PERSON}@127.0.0.1', *command]

    def run(self, command, seconds=60, check=True, **more):
        done = subprocess.run(self.ssh(command), capture_output=True, text=True, timeout=seconds, **more)
        require(not check or not done.returncode, 'inside_failed', f'{command}: {done.stdout[-800:]} {done.stderr[-800:]}')
        return done.stdout

    def up(self, seconds=180, before=None):
        """Wait until somebody can log in. `before` is the boot that is over. Returns the present one."""
        def booted():
            with suppress(subprocess.SubprocessError):
                found = self.run('cat /proc/sys/kernel/random/boot_id', 8, False).strip()
                return found != before and found
        return wait(booted, 'virtual_computer_does_not_come_up', seconds, .3)

    def close(self):
        if self.child is not None:
            self.child.kill()
            self.child.wait(10)
        if self._qmp is not None:
            self._lines.close()
            self._qmp.close()


class Inside:
    """The agent inside of the virtual computer, as if it were the program and the watch of `neverdark.py`."""

    def __init__(self, virtual, world):
        command = (f'XDG_CURRENT_DESKTOP=GNOME DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus GITHUB_ACTIONS=true '
                   f'RUNNER_ENVIRONMENT=github-hosted PYTHONUTF8=1 PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring '
                   f'/opt/pwb/bin/python -B /opt/repo/packaging/native_checks/neverdark_power_linux.py --agent {HOME}/data '
                   f'--world {shlex.quote(json.dumps(world))}')
        self.pages, self.claims, self.answers, self._number, self._ready = [], [], {}, 0, threading.Event()
        self._heard, self._errors = threading.Condition(), deque(maxlen=40)
        self.child = subprocess.Popen(virtual.ssh(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True)
        for target in (self._read, lambda: self._errors.extend(self.child.stderr)):
            threading.Thread(target=target, daemon=True).start()
        if not self._ready.wait(40):
            raise CheckFailed('agent_did_not_start', self.complaints())

    def complaints(self):
        return ''.join(self._errors)[-2000:]

    def _read(self):
        for line in self.child.stdout:
            now, row = time.monotonic(), json.loads(line)
            if 'page' in row:
                took, way, proxy = row['page']
                self.pages.append((now - took, now, way, proxy))
            elif 'claim' in row:
                took, *rest = row['claim']
                self.claims.append((now - took, now, *rest))
            elif 'ready' in row:
                self._ready.set()
            else:
                with self._heard:
                    self.answers[row['reply']] = row
                    self._heard.notify_all()

    def do(self, order, seconds=60, **fields):
        self._number += 1
        number = self._number
        self.child.stdin.write(json.dumps(dict(fields, do=order, number=number)) + '\n')
        self.child.stdin.flush()
        with self._heard:
            require(self._heard.wait_for(lambda: number in self.answers, seconds), 'agent_silent', order)
        row = self.answers.pop(number)
        require('error' not in row, 'inside_failed', f'{order} {fields}: {row.get("error")}')
        return row['answer']

    def ask(self, action, **fields):
        return self.do('ask', action=action, fields=fields)

    def view(self):
        """The last word of the window, as (sites, phase, code)."""
        last = self.claims[-1] if self.claims else None
        return last and dict(sites=last[2], phase=last[3], code=last[4])

    now, since = parts.Watch.now, parts.Watch.since

    def phase(self, wanted, seconds=60):
        try:
            wait(lambda: (view := self.view()) and view['phase'] == wanted, f'not_{wanted}', seconds, .05)
        except CheckFailed as exc:
            exc.detail += self.told()
            raise

    def told(self):
        with suppress(Exception):
            state = self.do('state', 20) or {}
            return json.dumps(dict(session=state.get('session'), events=(state.get('events') or [])[-12:],
                                   recovery=state.get('recovery'), parts=self.do('parts', 20), machine=self.do('machine', 20)))[:6000]
        return 'nobody answers'

    def end(self):
        with suppress(Exception):
            self.do('quit', 40)
        self.child.kill()
        self.child.wait(10)


class World(http.server.BaseHTTPRequestHandler):
    """The internet itself, as the virtual computer meets it past our servers."""

    def do_GET(self):
        body = b'the internet itself'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        with suppress(OSError):
            self.wfile.write(body)

    def log_message(self, *_):
        pass


class Bench:
    """The virtual computer with the application on it, and everything that it meets outside."""

    def __init__(self, stack, work):
        for address in (NEAR, WORLD):
            base.output('sudo', 'ip', 'address', 'add', f'{address}/32', 'dev', 'lo')
        subprocess.run(['sudo', 'tee', '-a', '/etc/hosts'], input=f'{NEAR} {NAME}\n'.encode(), stdout=subprocess.DEVNULL, check=True)
        base.output('sudo', 'sysctl', '-w', 'net.ipv4.ip_unprivileged_port_start=80')
        page = http.server.ThreadingHTTPServer((WORLD, 80), World)
        threading.Thread(target=page.serve_forever, daemon=True).start()
        stack.callback(page.shutdown)
        require(parts.look(secrets.token_hex(16), public=WORLD) == OPEN, 'page_unreachable_on_the_host')
        data, (binary, _, self.version) = split_tun.prepare_core(work)
        exit_ = stack.enter_context(parts.Exit(secrets.token_hex(16), ('first', 'second')))
        self.servers = [parts.Far(binary, work, exit_, 'first', NEAR), parts.Far(binary, work, exit_, 'second', NAME)]
        for server in self.servers:
            stack.callback(server.stop)
            server.start()
        self.world = dict(test_url=f'http://{parts.PAGE}/generate_204', word=exit_.word, public=WORLD)
        self.virtual, self.inside, self.wishes = Virtual(work), None, None
        self.virtual.prepare()
        stack.callback(self.virtual.close)
        self.virtual.start()
        boot = self.virtual.up()
        self.virtual.run('cloud-init status --wait --long || true', 600)
        # From the next start on NetworkManager has the cards, as on a desktop.
        self.virtual.run('sudo sh -c "sed -i \'s/^network:/network:\\n  renderer: NetworkManager/\' /etc/netplan/50-cloud-init.yaml && '
                         'touch /etc/cloud/cloud-init.disabled && systemctl disable systemd-networkd systemd-networkd-wait-online.service '
                         'NetworkManager-wait-online.service; systemctl enable NetworkManager; rm -f /usr/lib/NetworkManager/conf.d/'
                         '10-globally-managed-devices.conf; sync; cat /etc/netplan/50-cloud-init.yaml"')
        self._carry(ROOT, '/opt/repo', ('proxy_workbench', 'packaging/native_checks', 'source_dependencies.py'))
        self._carry(Path('/opt/pwb'), '/opt/pwb', ('.',))
        self._carry(data, HOME + '/data', ('.',))
        self.virtual.run(f'sudo chown -R root:root /opt/repo /opt/pwb; sudo chown -R {PERSON}:{PERSON} {HOME}; '
                         f'chmod 700 {HOME}/data; sync')
        self.virtual.link('net1', False)
        self.virtual.tell('system_reset')
        self.boot = self.virtual.up(before=boot)
        self.enter()
        try:
            wait(lambda: self.inside.now() == OPEN, 'virtual_computer_without_network', 40)
        except CheckFailed as exc:
            exc.detail = f'{self.inside.pages[-5:]} {self.inside.claims[-2:]} {self.inside.complaints()}\n' + self.virtual.run(
                f'ip address; ip route; nmcli device; curl -m 5 -sv http://{WORLD}/ 2>&1; ls -l /run/user/*; ps -axf -o pid,user,command; '
                'time timeout 5 gsettings list-recursively org.gnome.system.proxy', 40, False)
            raise
        self.before = self.inside.do('machine')
        print('inside:', json.dumps(self.before), file=sys.stderr, flush=True)
        self.inside.do('begin', 120)
        self.inside.ask('add', text='\n'.join(server.key for server in self.servers))

    def _carry(self, folder, place, names):
        make = f'sudo mkdir -p {place} && sudo tar -x -C {place}'
        pack = subprocess.Popen(['tar', '-c', '--exclude=__pycache__', '-C', str(folder), *names], stdout=subprocess.PIPE)
        subprocess.run(self.virtual.ssh(make), stdin=pack.stdout, check=True, timeout=300)
        pack.stdout.close()
        require(pack.wait(10) == 0, 'not_carried', str(folder))

    def enter(self):
        self.inside, self.slept = Inside(self.virtual, self.world), False

    def again(self):
        """The same computer after a restart, in its first network."""
        with suppress(Exception):
            self.inside.child.kill()
        for name, up in (('net0', True), ('net1', False)):
            self.virtual.link(name, up)
        self.virtual.tell('system_reset')
        self.boot = self.virtual.up(before=self.boot)
        self.enter()

    def options(self, case):
        return dict(device=not case.browser, system_proxy=case.browser, kill_switch=case.promise, mode='all', auto=False)

    def settle(self, case):
        inside, on = self.inside, case.act != 'connecting'
        if inside.view() is None or inside.view()['phase'] is None:
            inside.do('begin', 120)
            wait(lambda: inside.view() and inside.view()['phase'], 'window_silent', 20)
        if inside.view()['phase'] != 'stopped' and (self.wishes != self.options(case) or not on):
            inside.ask('stop')
            inside.phase('stopped')
        self.wishes = self.options(case)
        inside.ask('save_options', **self.wishes)
        if on and inside.view()['phase'] != 'connected':
            inside.ask('start', **self.wishes)
            inside.phase('connected')
        wait(lambda: inside.now() == (SERVER if on else OPEN), 'not_settled', 20)

    def press(self, case):
        inside = self.inside
        if case.act == 'connecting':
            inside.ask('start', **self.wishes)
        elif case.act == 'disconnecting':
            inside.ask('stop')
        elif case.act == 'changing':
            state = inside.do('state')
            inside.ask('select', id=next(row['id'] for row in state['nodes'] if row['id'] != state['session']['current']['id']))

    def differs(self):
        """What is not as it was before the first connection, or None."""
        end = time.monotonic() + 20
        while True:
            now = self.inside.do('machine')
            seen = {key: (self.before[key], now[key]) for key in now if now[key] != self.before[key]}
            left = {name: pid for name, pid in self.inside.do('parts').items() if name not in ('program', 'port core')}
            if left:
                seen['left'] = left
            if not seen or time.monotonic() > end:
                return json.dumps(seen)[:1500] if seen else None
            time.sleep(.5)


def fits(view, way):
    return bool(view) and parts.FITS.get(view['sites']) == way


def play(bench, case):
    faults, row = [], dict(case=case.name)
    bench.settle(case)
    inside, virtual = bench.inside, bench.virtual
    time.sleep(1)
    pressed = time.monotonic()
    if case.act != 'connected':
        bench.press(case)
        time.sleep(case.after)
    if case.what == 'power' and case.act == 'connected':
        virtual.run('sync', 20)                 # The worst case: everything that the connection has changed is on the disk.
    hit = time.monotonic()
    if case.what == 'power':
        virtual.tell('system_reset')
        story = parts.spans_of([item for item in inside.pages if item[0] > pressed - 1])
        inside.child.kill()
        bench.boot = virtual.up(before=bench.boot)
        row['boot'] = time.monotonic() - hit
        bench.enter()
        inside = bench.inside
        # Without the application. The network card needs some seconds after the start of a computer, like everywhere.
        at = time.monotonic()
        row['alone'] = 'open' if moments.quiet(inside, at, 2, 15, lambda way: way == OPEN) else inside.now()
        row['proxy_left'] = inside.pages[-1][3] if inside.pages else None
        since = time.monotonic()
        row['start'] = inside.do('begin', 120)
        done = moments.quiet(inside, since, 3, 60, lambda way: way != DARK and fits(inside.view(), way) and inside.view()['phase'] in (
            'connected', 'stopped'))
        row['again'] = parts.back_after(inside.since(since), since)
        row['then'] = (inside.view() or {}).get('phase')
        if not done or row['again'] is None or row['again'] - row['start'] > moments.BACK:
            faults.append(f'after the power cut pages meet {inside.now()}, the window says {inside.view()}')
        row['story'] = story + ' | ' + parts.spans_of(inside.pages)
    else:
        if case.what == 'sleep':
            virtual.sleep()
            bench.slept = True
            time.sleep(25)
            virtual.tell('system_wakeup')
            if case.how == 'other':             # The lid opens somewhere else. A card that sleeps would not see the change.
                time.sleep(1)
                virtual.link('net0', False)
                virtual.link('net1', True)
        elif case.how == 'link':
            virtual.link('net0', False)
            time.sleep(12)
            virtual.link('net0', True)
        elif case.how == 'other':
            virtual.link('net1', True)
            virtual.link('net0', False)
        elif case.how == 'away':                # The link is there, and nothing answers any more: a router that hangs.
            base.output('sudo', 'iptables', '-I', 'OUTPUT', '-d', NEAR, '-j', 'DROP')
            base.output('sudo', 'iptables', '-I', 'OUTPUT', '-d', WORLD, '-j', 'DROP')
            time.sleep(15)
            base.output('sudo', 'iptables', '-D', 'OUTPUT', '-d', NEAR, '-j', 'DROP')
            base.output('sudo', 'iptables', '-D', 'OUTPUT', '-d', WORLD, '-j', 'DROP')
        elif case.how == 'names':
            virtual.run('sudo nmcli connection modify netplan-net0 ipv4.dns 10.0.2.99 ipv4.ignore-auto-dns yes && '
                        'sudo nmcli device reapply net0', 20)
        over = time.monotonic()
        done = moments.quiet(inside, over, 3, 60, lambda way: way == SERVER and fits(inside.view(), way) and (
            inside.view()['phase'] == 'connected'))
        row['back'] = parts.back_after(inside.since(over), over)
        if not done or row['back'] is None:
            faults.append(f'pages meet {inside.now()}, the window says {inside.view()}')
        elif row['back'] > 25:
            faults.append(f'no internet for {row["back"]:.1f} s')
        row['story'] = parts.spans_of([item for item in inside.pages if item[0] > pressed - 1])
    since = pressed - 1 if case.what != 'power' else 0
    if case.promise:
        claims = [item for item in inside.claims if item[0] >= (pressed if case.act == 'connecting' and since else since)]
        lost = parts.leaks(inside.pages, parts.promised(claims, inside.pages[-1][1]))
        row['leaks'] = len(lost)
        if lost:
            faults.append(f'{len(lost)} pages past the server, {lost[0][0] - hit:+.1f} s from the hit')
    pages, claims = ([item for item in rows if item[0] >= since] for rows in (inside.pages, inside.claims))
    row['words'] = moments.words(claims)
    if case.what != 'power':
        claims = parts.no_network(claims, hit, over + (row['back'] or 0) + 1)
    row['untrue'], said, truth = parts.untrue(pages, claims)
    if row['untrue'] > moments.BEHIND:
        faults.append(f'for {row["untrue"]:.1f} s the window says {said} and pages meet {truth}')
    if faults:
        row['log'] = inside.told()
    # -- the ordinary end, in the first network
    if case.how == 'other':
        virtual.link('net0', True)
        virtual.link('net1', False)
    if case.how == 'names':
        virtual.run('sudo nmcli connection modify netplan-net0 ipv4.dns "" ipv4.ignore-auto-dns no && sudo nmcli device reapply net0', 20)
    if (inside.view() or {}).get('phase') != 'stopped':
        inside.ask('stop')
        inside.phase('stopped')
    if not moments.quiet(inside, time.monotonic(), 1.5, 25, lambda way: way == OPEN):
        faults.append(f'after the ordinary end pages meet {inside.now()}')
    if left := bench.differs():
        faults.append('left behind: ' + left)
    row['faults'] = faults
    return {key: round(value, 2) if type(value) is float else value for key, value in row.items() if value not in ([], None)
            or key == 'faults'}


def run(way, only):
    for tool in ('qemu-system-x86_64', 'cloud-localds', 'ssh'):
        require(shutil.which(tool), 'tool_missing', tool)
    rows = []
    with tempfile.TemporaryDirectory(prefix='pwb-power-', ignore_cleanup_errors=True) as work, ExitStack() as stack:
        try:
            bench = Bench(stack, work)
        except BaseException:
            for name in ('console.log', 'serial.log'):
                with suppress(OSError):
                    print((Path(work) / name).read_bytes()[-5000:].decode('utf-8', 'replace'), file=sys.stderr, flush=True)
            raise
        end = time.monotonic() + LIMIT
        for case in cases():
            if way and case.browser != (way == 'browser') or only and not re.search(only, case.name) or time.monotonic() > end:
                continue
            try:
                if case.what == 'sleep' and bench.slept:
                    bench.again()               # This virtual machine falls asleep once after each start.
                rows.append(play(bench, case))
            except (CheckFailed, OSError, subprocess.SubprocessError) as exc:
                rows.append(dict(case=case.name, faults=[f'{getattr(exc, "code", exc)} {getattr(exc, "detail", "")}'[:3000]]))
                with suppress(Exception):       # A fresh computer for the next one.
                    bench.again()
            print(('ok     ' if not rows[-1]['faults'] else 'FAULT  ') + json.dumps(rows[-1]), file=sys.stderr, flush=True)
        with suppress(Exception):
            print(bench.inside.do('tail', 20), file=sys.stderr, flush=True)
            bench.inside.end()
    require(rows, 'no_case_chosen')
    moments.report('Power, sleep and network of a virtual computer', rows)
    faults = [f'{row["case"]}: {fault}' for row in rows for fault in row['faults']]
    require(not faults, 'faults_found', '\n'.join(faults))
    return dict(ok=True, cases=len(rows), leaks=sum(row.get('leaks', 0) for row in rows), slowest={
        key: max((row[key] for row in rows if type(row.get(key)) in (int, float)), default=None) for key in ('back', 'again', 'untrue')})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('way', nargs='?', choices=('browser', 'computer'), help='both when it is left out')
    parser.add_argument('--only', help='a regular expression for the names of the moments')
    parser.add_argument('--list', action='store_true', help='name the moments and change nothing')
    parser.add_argument('--agent', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--world', type=json.loads, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.list:
        print('\n'.join(case.name for case in cases()))
        return 0

    def action():
        disposable(('linux',))
        return run(args.way, args.only)

    if args.agent:
        disposable(('linux',))
        return agent(args.agent, args.world)
    return split_tun.finish('Power, sleep and network of a virtual computer', action)


if __name__ == '__main__':
    raise SystemExit(main())
