"""Turn encrypted DNS on and off for real, on a disposable GitHub machine only.

Plain DNS leaving the machine is blocked first, and a control lookup must fail.
Every later answer therefore proves that the system uses the encrypted
resolver. The check covers the lasting method of the system, a local session
through the pinned core and the death of either process of that session.

A detached process puts the original DNS settings back when the check gives no
sign of life for ten minutes, without using any code under test. macOS installs a profile only by hand, so
there the local session is checked and the profile is only validated.

    sudo -E python packaging/native_checks/system_dns.py       # Linux and macOS
    python packaging/native_checks/system_dns.py               # Windows, already elevated
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

RESCUE_SECONDS = 600                       # Without a sign of life. The whole check takes longer on Windows.
LATE = 'the rescue process put the settings back too early, so the check proves nothing'
RULE = 'pwb-dns-check'
ANCHOR = 'com.apple/pwb-dns-check'          # The stock /etc/pf.conf evaluates com.apple/*.
WINDOWS, MAC, LINUX = sys.platform == 'win32', sys.platform == 'darwin', sys.platform.startswith('linux')
DROP_INS = tuple(f'/{base}/systemd/resolved.conf.d/90-proxy-workbench.conf' for base in ('etc', 'run'))
#: Each name is looked up once, so no cache can answer.
FRESH = iter(('www.iana.org', 'www.rfc-editor.org', 'www.kernel.org', 'www.python.org', 'www.debian.org', 'www.gnu.org',
              'www.ietf.org', 'www.freebsd.org', 'www.openssl.org', 'curl.se', 'www.sqlite.org', 'nginx.org', 'go.dev',
              'www.postgresql.org', 'www.apache.org', 'www.w3.org', 'www.icann.org', 'www.ripe.net', 'git-scm.com'))


ALIVE = []                                  # The file that shows the rescue process that the check goes on.


def beat():
    for path in ALIVE:
        path.touch()


class CheckError(Exception):
    """A failed expectation. The settings are restored before it is reported."""


def require(condition, message):
    if not condition:
        raise CheckError(message)


def run(*argv, text=None, ok=True, env=None):
    beat()
    done = subprocess.run(argv, input=text, capture_output=True, text=True, timeout=90, env=env)
    require(done.returncode == 0 or not ok, f'{Path(argv[0]).name} failed: {done.stderr[-300:]}')
    return done.stdout


def powershell(script, ok=True):
    # A workflow step runs under PowerShell 7. Its module path, inherited through Python,
    # would keep Windows PowerShell from loading its own modules.
    env = {name: value for name, value in os.environ.items() if name.upper() != 'PSMODULEPATH'}
    return run('powershell.exe', '-NoProfile', '-NonInteractive', '-Command', '$ErrorActionPreference="Stop";' + script,
               ok=ok, env=env)


# The original settings, read and restored without the code under test --------

def snapshot():
    if MAC:
        names = [line for line in run('networksetup', '-listallnetworkservices').splitlines()[1:] if line[:1] != '*']
        return {name: run('networksetup', '-getdnsservers', name) for name in names}
    if LINUX:
        return {path: Path(path).read_text('utf-8') if Path(path).exists() else None for path in DROP_INS}
    return json.loads(powershell(
        "$k='HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip';"
        "$r=@{}; Get-NetAdapter | ForEach-Object { $i=$_.InterfaceGuid; foreach ($f in '','6') {"
        "$p=Get-ItemProperty \"$k$f\\Parameters\\Interfaces\\$i\" -ErrorAction SilentlyContinue;"
        "$r[\"$i$f\"]=[string]$p.NameServer } };"
        "Get-DnsClientDohServerAddress | ForEach-Object { $r[$_.ServerAddress]="
        "\"$($_.DohTemplate) $($_.AllowFallbackToUdp) $($_.AutoUpgrade)\" }; $r | ConvertTo-Json"))


def rescue(before):
    """Best effort on every part, because this runs when something already went wrong."""
    unblock()
    if MAC:
        for name, text in before.items():
            found = re.findall(r'^[0-9A-Fa-f:.]+$', text, re.M)
            run('networksetup', '-setdnsservers', name, *(found or ['Empty']), ok=False)
    elif LINUX:
        for path in DROP_INS:
            Path(path).unlink(missing_ok=True)
        run('systemctl', 'restart', 'systemd-resolved', ok=False)
    else:
        powershell('Get-NetAdapter | Set-DnsClientServerAddress -ResetServerAddresses; Clear-DnsClientCache', ok=False)


def rescue_late(saved):
    """Wait until the check has been silent for too long. `saved` lies beside its sign of life."""
    before, alive = json.loads(saved.read_text('utf-8')), saved.with_name('alive')
    with contextlib.suppress(FileNotFoundError):
        while time.time() - alive.stat().st_mtime < RESCUE_SECONDS:
            time.sleep(1)
    rescue(before)


def block():
    if MAC:
        run('pfctl', '-a', ANCHOR, '-f', '-',
            text='block return out quick on ! lo0 proto { tcp udp } from any to any port 53\n')
        run('pfctl', '-e', ok=False)
    elif LINUX:
        for tool in ('iptables', 'ip6tables'):
            for kind in ('udp', 'tcp'):
                run(tool, '-I', 'OUTPUT', '!', '-o', 'lo', '-p', kind, '--dport', '53', '-m', 'comment', '--comment',
                    RULE, '-j', 'REJECT', ok=tool == 'iptables')
    else:
        powershell('Set-NetFirewallProfile -All -Enabled True;' + ';'.join(
            f"New-NetFirewallRule -DisplayName {RULE} -Direction Outbound -Action Block -Protocol {kind} -RemotePort 53"
            ' | Out-Null' for kind in ('UDP', 'TCP')))


def unblock():
    if MAC:
        run('pfctl', '-a', ANCHOR, '-F', 'rules', ok=False)
    elif LINUX:
        for tool in ('iptables', 'ip6tables'):
            for kind in ('udp', 'tcp'):
                run(tool, '-D', 'OUTPUT', '!', '-o', 'lo', '-p', kind, '--dport', '53', '-m', 'comment', '--comment',
                    RULE, '-j', 'REJECT', ok=False)
    else:
        powershell(f'Remove-NetFirewallRule -DisplayName {RULE} -ErrorAction SilentlyContinue', ok=False)


def resolves(seconds=12):
    """Look up a name that nothing on this machine has asked for yet."""
    beat()
    name, found = next(FRESH), []

    def look():
        with contextlib.suppress(OSError):
            found.extend(socket.getaddrinfo(name, 443, socket.AF_INET, socket.SOCK_STREAM))
    thread = threading.Thread(target=look, daemon=True)
    thread.start()
    thread.join(seconds)
    return bool(found)


def core_running():
    text = run('tasklist') if WINDOWS else run('ps', '-axo', 'comm')
    return 'mihomo' in text.lower()


def until(condition, message, seconds=60):
    deadline = time.monotonic() + seconds
    while not condition():
        require(time.monotonic() < deadline, message)
        time.sleep(0.5)


# Scenarios --------------------------------------------------------------------

def lasting(apply, method, choice):
    switch = apply.Switch()
    plan = switch.preview(choice, method)
    require(switch.apply(plan, confirmed=True) == 'on' and switch.status()['state'] == 'on', f'{method}: not on')
    require(resolves(), f'{method}: no answers while plain DNS is blocked')
    require(switch.restore(confirmed=True)['kept'] == [], f'{method}: something was left behind')


def session(apply, choice, data):
    switch, stop, seen = apply.Switch(), threading.Event(), []

    def active():
        seen.append((switch.status()['state'], resolves()))
        stop.set()
    switch.run(switch.preview(choice, 'local'), data, stop, confirmed=True, on_active=active)
    require(seen == [('on', True)], f'local session: {seen}')


def crash(choice, data, before, victim):
    """Kill one process of a session. The other one must put the settings back and stop the core."""
    child = subprocess.Popen([sys.executable, __file__, '--session', choice.resolver.id, choice.protocol, str(data)],
                             stdout=subprocess.PIPE, text=True)
    try:
        word, _, helper = child.stdout.readline().strip().partition(' ')
        require(word == 'active', f'{victim} killed: the session did not start')
        require(snapshot() != before and core_running(), f'{victim} killed: the session changed nothing')
        os.kill(child.pid if victim == 'owner' else int(helper), signal.SIGTERM if WINDOWS else signal.SIGKILL)
        until(lambda: snapshot() == before, f'{victim} killed: the settings did not come back')
        until(lambda: not core_running(), f'{victim} killed: the core is still running')
        child.wait(30)
    finally:
        if child.poll() is None:
            child.kill()


def hold(resolver, protocol, data):
    from proxy_workbench.network.dns import system as dns, system_apply as apply
    switch, choice, helpers = apply.Switch(), dns.Choice.of(dns.load().resolvers[resolver], protocol), []
    start = switch._start_guard

    def keep(*args):
        helpers.append(start(*args))
        return helpers[-1]
    switch._start_guard = keep
    switch.run(switch.preview(choice, 'local'), data, threading.Event(), confirmed=True,
               on_active=lambda: print('active', helpers[0]._child.pid, flush=True))


def check():
    from proxy_workbench.network.dns import system as dns, system_apply as apply
    from proxy_workbench.vpn import distribution as vpn_distribution
    results, before = [], snapshot()
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder).resolve()
        saved = folder / 'before.json'
        saved.write_text(json.dumps(before), 'utf-8')
        ALIVE[:] = [folder / 'alive']
        beat()
        vpn_distribution.install(folder / 'data', download=True)
        picked = asyncio.run(dns.pick('default', ipv6=False))
        print(json.dumps({'picked': picked.public()}), flush=True)
        doh = picked.best('doh')
        require(doh is not None, 'no DoH resolver works from this machine')
        options = (dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if WINDOWS
                   else dict(start_new_session=True))
        beat()
        guard = subprocess.Popen([sys.executable, __file__, '--rescue', str(saved)], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        time.sleep(1)
        require(guard.poll() is None, 'the rescue process did not start')
        try:
            block()
            require(not resolves(6), 'control: plain DNS still works, so nothing below would prove encryption')
            for method, backend in apply.native().items():
                began = time.monotonic()
                if method == 'profile':
                    path = folder / 'check.mobileconfig'
                    path.write_bytes(dns.profile(doh))
                    run('plutil', '-lint', str(path))
                elif method == 'local':
                    session(apply, doh, folder / 'data')
                    require(snapshot() == before, 'local session: the settings differ')
                    for victim in ('owner', 'helper'):
                        crash(doh, folder / 'data', before, victim)
                else:
                    choice = picked.best(*backend.protocols)
                    require(choice is not None, f'{method}: no resolver for {backend.protocols}')
                    for _ in range(3 if LINUX else 1):      # systemd limits the starts of a service in ten seconds.
                        lasting(apply, method, choice)
                        require(snapshot() == before, f'{method}: the settings differ')
                require(guard.poll() is None, LATE)
                results.append({'method': method, 'kind': backend.kind, 'ok': True,
                                'seconds': round(time.monotonic() - began)})
                print(json.dumps(results[-1]), flush=True)
            unblock()
            require(resolves(), 'the original DNS does not answer after the check')
        finally:
            try:
                late = guard.poll() is not None
                with contextlib.suppress(OSError, subprocess.SubprocessError):
                    guard.kill()
                    guard.wait(15)
                if late:
                    print(LATE, file=sys.stderr)
                rescue(before)
            finally:
                ALIVE.clear()
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--session', nargs=3)
    parser.add_argument('--rescue', type=Path)
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        print('This check changes system DNS. It runs only on a disposable GitHub-hosted machine.', file=sys.stderr)
        return 2
    if args.rescue:
        rescue_late(args.rescue)
        return 0
    if args.session:
        hold(*args.session)
        return 0
    try:
        results = check()
    except CheckError as error:
        print(f'FAILED: {error}', file=sys.stderr)
        return 1
    print(json.dumps({'ok': True, 'checked': results}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
