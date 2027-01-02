"""A pause of the VPN on a real system: what a program reaches before it, during it and after it.

    sudo -E python packaging/native_checks/pause.py            # Linux and macOS, a disposable GitHub machine
    python packaging/native_checks/pause.py                    # Windows, already elevated
    ... pause.py --real                                        # one pause of five minutes by the real clock as well

The service of the application, its session, the administrator's process and the pinned core are the real ones. The VPN
server is a second core on 127.0.0.1, and behind it answers a service at an address that exists nowhere else, see
`device_vpn.py`. So there are two questions with one answer each: does a program reach that service (then it goes through
the server), and does it reach the internet itself (then it goes directly, and sites see the address of this machine).
The server lets nothing else through. Except for `--real` the clock of the pause is moved forward by the check.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager, suppress
import faulthandler
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn as base                                       # noqa: E402
import split_tun                                                # noqa: E402
from split_tun import CheckFailed, disposable, require, wait    # noqa: E402

LIMIT = 900


class Desk:
    """The service of the application over one data folder. `skew` moves the clock of its pause."""

    def __init__(self, data, rows):
        self.data, self.rows, self.skew, self.service, self.before = data, rows, 0.0, None, 0
        self.open()

    def open(self):
        from proxy_workbench.unblock.service import service as module
        found = module.Service(self.data, extra=dict(test_url=base.TEST_URL, bypass_addresses=('198.51.100.77',)))
        found.application, found.returns = SimpleNamespace(language=lambda: 'en'), (0, 1, 2)
        found.pause._wall = lambda: time.time() + self.skew
        # These servers stand on this very computer, which a VPN for the whole computer refuses otherwise.
        found.connection._fits = lambda node, settings: True
        self.service = found
        if not found.entries():
            found.save_nodes(self.rows)
        found.open()

    def act(self, action, **fields):
        reply = self.service.act(dict(action=action, **fields))
        require(reply['ok'], 'refused', f'{action}: {reply}')
        return reply

    def view(self):
        return self.service.connection.view()

    def phase(self, wanted, seconds=40):
        try:
            return wait(lambda: self.view()['phase'] == wanted and self.view(), 'wrong_phase', seconds)
        except CheckFailed as exc:
            exc.detail = f'wanted {wanted}: {json.dumps(dict(view=self.view(), events=list(self.service._events)[-8:]), default=str)}'
            raise

    def connect(self, **options):
        self.act('start', **dict(dict(system_proxy=False, device=False, mode='all'), **options))
        return self.phase('connected', 90)

    def rest(self, minutes=5, **fields):
        self.act('pause.start', minutes=minutes, **fields)
        self.phase('paused')
        session = self.service.connection.session
        wait(lambda: session.loaded.paused, 'document_not_paused', 15)

    def over(self, seconds=3601):
        self.skew += seconds
        return self.phase('connected')

    def close(self):
        if self.service is not None:
            self.service.close()


def through_port(port, host, number=80):
    """A connection of a program that uses our proxy, as a browser does."""
    sock = socket.create_connection((base.LOCAL, port), 10)
    sock.settimeout(10)
    sock.sendall(f'CONNECT {host}:{number} HTTP/1.1\r\nHost: {host}:{number}\r\n\r\n'.encode())
    answer = sock.recv(4096)
    if b' 200 ' not in answer.split(b'\r\n', 1)[0]:
        sock.close()
        raise OSError(answer[:80])
    return sock


def port_reaches_outside(port):
    with suppress(OSError), through_port(port, base.PUBLIC[0]) as sock:
        sock.sendall(b'GET / HTTP/1.0\r\nHost: 1.1.1.1\r\n\r\n')
        return bool(sock.recv(16))
    return False


def port_reaches_service(port, exit_, root):
    """Whether the service behind the server answers through our port."""
    path = '/' + str(time.monotonic_ns())
    with suppress(OSError), through_port(port, base.SERVICE, 443) as sock:
        status, body = split_tun.fetch(sock, base.SERVICE, root, path)
        return status.startswith('HTTP/1.1 200') and body == exit_.answer(path)
    return False


def computer_reaches_service(exit_, root, name):
    try:
        base.reply(base.TARGET, exit_, root, name)
        return True
    except CheckFailed:
        return False


def check_browser(desk, server, exit_, root, real):
    """Programs that use our port. On Windows the settings of the system lead there as well."""
    whole = sys.platform == 'win32'
    desk.connect(system_proxy=whole)
    port = desk.view()['port']

    def go(way, code):
        """`way` is 'server', 'direct' or 'closed'."""
        for _ in range(3):                      # Right after a change the core may still be opening its first connection.
            seen = port_reaches_service(port, exit_, root), port_reaches_outside(port)
            if seen == (way == 'server', way == 'direct'):
                return
            time.sleep(1)
        raise CheckFailed(code, f'service {seen[0]}, internet {seen[1]}')

    def settings():
        return base.powershell(
            "$k = Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings'; \"$($k.ProxyEnable) $($k.ProxyServer)\"")
    go('server', 'port_not_through_the_server')
    led = settings() if whole else ''
    if whole:
        require(str(port) in led, 'system_proxy_not_set', led)
    session = desk.service.connection.session
    desk.rest()
    go('direct', 'pause_is_not_direct')
    require(not whole or settings() == led, 'system_proxy_changed_in_the_pause')
    require(desk.view()['sites'] == 'direct' and desk.view()['address_hidden'] is None, 'page_hides_the_truth', str(desk.view()))
    base.say('pause: programs go directly, and the settings of the system stay')
    desk.over()
    go('server', 'port_not_through_the_server_after')
    require(desk.service.connection.session is session, 'another_session')
    base.say('after the pause: through the same server, in the same session')
    desk.rest(15)
    from proxy_workbench.unblock.service import wake
    wake.on_platform_event(desk.service, 'wake', source='check', slept_s=60)
    time.sleep(4)
    go('direct', 'wake_ended_the_pause')
    desk.act('pause.resume')
    desk.phase('connected')
    go('server', 'not_back_at_once')
    base.say('a wake in the middle changes nothing, and "Turn on now" works')
    desk.rest(60)
    desk.close()
    desk.open()
    desk.phase('paused')
    require(base.reaches_outside(), 'no_internet_in_the_pause_after_a_restart')
    desk.over()
    port = desk.view()['port']
    go('server', 'not_back_after_a_restart')
    base.say('a restart of the application in the middle: it waits and connects')
    desk.act('save_options', kill_switch=True)
    refused = desk.service.act(dict(action='pause.start', minutes=5))
    require(refused.get('code') == 'shows_address', 'nobody_was_asked', str(refused))
    go('server', 'refused_pause_changed_the_way')
    desk.rest(5, agree=True)
    go('direct', 'agreed_pause_is_not_direct')
    server.stop()
    time.sleep(3)
    go('direct', 'pause_depends_on_the_server')
    desk.skew += 3601
    desk.phase('blocked', 60)
    go('closed', 'open_after_the_pause_with_a_dead_server')
    base.say('"stay offline": asked first, and with a dead server the internet is closed after the pause')
    server.start()
    desk.phase('connected', 90)
    desk.act('save_options', kill_switch=False)
    if real:
        from proxy_workbench.unblock.service.controls import pause
        skew, desk.skew = desk.skew, 0.0
        began = time.monotonic()
        desk.rest(5)
        for _ in range(28):
            time.sleep(10)
            require(desk.view()['phase'] == 'paused' and port_reaches_outside(port), 'real_pause_ended_early', f'{time.monotonic() - began:.0f} s')
        desk.phase('connected', 40)
        lasted = time.monotonic() - began
        # Two clocks: the pause goes by the one of the computer, which steps by 16 ms on Windows.
        require(299.5 <= lasted < 315, 'real_pause_has_a_wrong_length', f'{lasted:.3f} s')
        go('server', 'not_back_after_the_real_pause')
        desk.skew = skew
        require(pause.MINUTES == (5, 15, 60), 'other_lengths')
        base.say(f'five minutes by the real clock: {lasted:.1f} s')
    desk.act('pause.later')
    desk.skew += 3601
    desk.phase('stopped')
    require(not whole or settings() != led, 'system_proxy_left_behind')
    require(base.reaches_outside(), 'network_lost')
    base.say('off after an hour')


def check_computer(desk, server, exit_, root, before):
    """Every program, without any setting of its own. The administrator is asked once."""
    # The lock that comes along with the card, as long as the person has said nothing about "stay offline".
    private = desk.service.private
    private.set(options={name: value for name, value in private.get('options', {}).items() if name != 'kill_switch'})
    desk.connect(device=True)
    name = desk.view()['current']['name']
    require(desk.service.connection.session.closes, 'card_without_its_lock')
    require(computer_reaches_service(exit_, root, name) and not base.reaches_outside(), 'computer_not_through_the_server')
    core = base.core_pid()
    desk.rest()
    wait(lambda: base.reaches_outside(), 'computer_not_direct_in_the_pause', 20)
    require(not computer_reaches_service(exit_, root, name), 'computer_through_the_server_in_the_pause')
    address = base.first_address('github.com')
    require(address and base.reaches_outside(address), 'names_do_not_work_in_the_pause', str(address))
    require(base.core_pid() == core, 'another_process_of_the_administrator')
    require(base.observe() != before, 'the_card_is_gone')
    base.say('entire computer: every program goes directly, names work, the same process of the administrator')
    base.kill(core)
    wait(lambda: [row for row in base.processes() if 'elevated_host' not in row] and base.core_pid() != core, 'core_not_restarted', 40)
    wait(lambda: base.reaches_outside(), 'closed_after_a_crash_in_the_pause', 40)
    require(desk.view()['phase'] == 'paused', 'crash_ended_the_pause')
    base.say('the core was killed in the pause: a new one goes on with it')
    desk.over()
    wait(lambda: computer_reaches_service(exit_, root, desk.view()['current']['name']), 'computer_not_back', 30)
    require(not base.reaches_outside(), 'computer_still_direct_after_the_pause')
    base.say('after the pause: through the server, without a second question of the system')
    desk.rest(60)
    wait(lambda: base.reaches_outside(), 'second_pause_not_direct', 20)
    server.stop()
    desk.skew += 3601
    wait(lambda: desk.view()['phase'] != 'paused', 'pause_never_ends', 20)
    time.sleep(6)
    require(not base.reaches_outside(), 'leak_after_the_pause_with_a_dead_server')
    base.say('a dead server after the pause: nothing leaves')
    server.start()
    desk.phase('connected', 90)
    desk.act('stop')
    desk.phase('stopped')
    base.restored(before, 'not_restored_after_the_end')
    require(base.reaches_outside(), 'network_lost')


@contextmanager
def told(desk, server):
    try:
        yield
    except CheckFailed as exc:
        service = desk.service
        exc.detail += '\n' + json.dumps(dict(view=service.connection.view(), events=list(service._events)[-12:], pause=service.pause.view(),
                                             processes=base.processes()), default=str, indent=1) + '\nserver: ' + server.log()
        raise


def run(archive=None, real=False):
    from proxy_workbench.unblock.connection import elevated
    faulthandler.dump_traceback_later(LIMIT - 30)
    require(elevated.administrator(), 'administrator_required')
    with tempfile.TemporaryDirectory(prefix='pwb-pause-') as work, ExitStack() as stack:
        data, (binary, _, version) = split_tun.prepare_core(work, archive)
        authority = split_tun.Authority(work, (base.SERVICE,))
        stack.enter_context(base.names_like_networkmanager())
        before = base.observe()
        require(base.reaches_outside(), 'machine_without_network')
        exit_ = stack.enter_context(base.Exit(authority.server, ('ss', 'socks5', 'http')))
        server = base.Server(binary, exit_, work)
        stack.callback(server.stop)
        server.start()
        stack.enter_context(base.limited(LIMIT))
        desk = Desk(data, base.nodes(server, exit_)[:1])
        stack.callback(desk.close)
        with told(desk, server):
            check_browser(desk, server, exit_, authority.root, real)
            check_computer(desk, server, exit_, authority.root, before)
        desk.close()
        base.restored(before, 'not_restored_at_the_end')
    return dict(ok=True, platform=elevated.PLATFORM, version=version, real_clock=real, restored=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    parser.add_argument('--real', action='store_true', help='also wait for a pause of five minutes')
    args = parser.parse_args(argv)

    def action():
        disposable(base.PLATFORMS)
        return run(args.archive, args.real)

    return split_tun.finish('Pause of the VPN', action)


if __name__ == '__main__':
    raise SystemExit(main())
