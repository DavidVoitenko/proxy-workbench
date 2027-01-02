"""The commands about one site, in the finished program of each system, with a real connection.

    python packaging/ci_sites.py PROGRAM

PROGRAM is `proxy-workbench-cli.exe`, `Proxy Workbench.app/Contents/MacOS/Proxy Workbench` or an AppImage. It connects to two
VPN servers of our own on the same machine: the pinned core with throw-away passwords. The first one refuses example.com, the
second one opens it. Both open www.gstatic.com, which the program asks for comparison. Everything else is refused, so no other
site is visited. The system proxy of the machine is not touched.

Only for the machines of GitHub, which are deleted afterwards.
"""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import release_start  # noqa: E402
from release_start import CHECKED, CIPHER, Server, free_port, require, running  # noqa: E402

SITE = 'example.com'


def own_address():
    """The address of this machine in its network. A server on 127.0.0.1 is a helper, and no site is pinned to one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(('192.0.2.1', 9))         # Nothing is sent. The system only looks for the way.
        return probe.getsockname()[0]


def serve(stack, core, name, allowed):
    """One server and the key that its owner would give to a person."""
    own = Server(core)
    own.port = free_port()
    stack.enter_context(running(core, own.port, listeners=[{
        'name': name, 'type': 'shadowsocks', 'listen': '0.0.0.0', 'port': own.port, 'cipher': CIPHER, 'password': own.password}],
        rules=[*(f'DOMAIN,{host},DIRECT' for host in allowed), 'MATCH,REJECT']))
    return own.key(own_address()).replace('#Release', '#' + name)


class Program:
    def __init__(self, path, home):
        from verify_delivery import child_environment
        self.home, self.data, more = home, ['--data', str(home / 'data')], {}
        if path.suffix == '.AppImage':          # It keeps everything beside itself and takes no other folder.
            path, self.data, more = shutil.copy(path, home / path.name), [], {'APPIMAGE_EXTRACT_AND_RUN': '1'}
        self.command, self.env = str(path), child_environment(home, more)

    def start(self, *args):
        return [self.command, 'unblock', *args, *self.data]

    def __call__(self, *args, text=None, codes=(0,)):
        done = subprocess.run(self.start(*args, '--json'), input=text, capture_output=True, text=True, encoding='utf-8',
                              errors='replace', env=self.env, cwd=self.home, timeout=180)
        try:
            reply = json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            reply = None
        print('unblock', *args, '->', done.returncode, json.dumps(reply)[:600] if reply else done.stderr[-600:], flush=True)
        require(reply is not None and done.returncode in codes, f'unblock {" ".join(args)} ended with {done.returncode}')
        return reply

    def until(self, look, what, seconds=120):
        end = time.monotonic() + seconds
        while not (found := look()):
            require(time.monotonic() < end, f'It did not happen in {seconds} seconds: {what}')
            time.sleep(2)
        return found


def check(program):
    from proxy_workbench.vpn import distribution
    program = Path(program).resolve(strict=True)
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='pwb-sites-', ignore_cleanup_errors=True))).resolve()
        distribution.install(folder / 'server', download=True)
        core = distribution.resolve(folder / 'server')
        first, second = serve(stack, core, 'First', [CHECKED]), serve(stack, core, 'Second', [CHECKED, SITE])
        home = folder / 'home'
        home.mkdir()
        run = Program(program, home)
        require(run('pin', 'list')['items'] == [], 'A new folder has pins')
        require(run('slow', SITE, codes=(1,))['code'] == 'not_running', 'Without a connection it has measured something')
        run('install')
        run('add', text=first)
        log = (folder / 'up.log').open('wb')
        stack.callback(log.close)
        up = subprocess.Popen(run.start('up', '--no-system-proxy', '--strategy', 'fallback'), stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=run.env, cwd=home)

        def stop():
            if up.poll() is None:
                up.kill()
            up.wait(30)
        stack.callback(stop)

        def current():
            require(up.poll() is None, 'The connection has ended: ' + (folder / 'up.log').read_text('utf-8', 'replace')[-800:])
            session = run('status')['session']
            return session['phase'] == 'connected' and session['current']
        one = run.until(current, 'a connection')
        # Who is to blame: the site is refused by this server, and the other address answers.
        said = run('slow', SITE)
        require(said['code'] == 'site' and said['status'] == 0, f'A refused site is called {said["code"]}')
        kept = run('retry', SITE, codes=(1,))
        require(not kept['changed'] and kept['current'] == one['id'], 'Without another server something has changed')
        # With a second server one command finds it, and the site opens. In the order of the list the first one would stay.
        run('add', text=second)
        require(run.until(current, 'the connection with two servers')['id'] == one['id'], 'The server has changed by itself')
        moved = run('retry', SITE)
        two = run.until(current, 'the connection after the change')
        require(moved['changed'] and moved['current'] == two['id'] != one['id'] and two['name'] == 'Second', 'The site did not get another server')
        opened = run('check', SITE)
        require(opened['through'] and opened['checks'][0]['ok'], 'The site does not open through the second server')
        said = run('slow', SITE)
        require(said['status'] == 200 and 0 < said['bytes'] <= 512 * 1024, f'The sample was {said}')
        require(run('media', f'https://{SITE}/', codes=(0,))['checks'][0]['ok'], 'The page of a catalogue does not open')
        # A pin sends only this site through the chosen server.
        helper = run('pin', SITE, '--server', 'nobody', codes=(1,))
        require(helper['code'] == 'unknown_node', f'A server that does not exist is answered with {helper}')
        pins = run('pin', SITE, '--server', one['id'])
        require([(row['site'], row['server']) for row in pins['items']] == [(SITE, one['id'])], f'The pin is {pins}')
        run.until(lambda: not run('check', SITE, codes=(0, 1))['checks'][0]['ok'], 'the pinned site goes through the first server')
        require(run('check', CHECKED)['checks'][0]['ok'], 'Another site is hit by the pin')
        run('pin', SITE, '--answer', 'switch', '--server', two['id'])
        run.until(lambda: run('check', SITE, codes=(0, 1))['checks'][0]['ok'], 'the pinned site goes through the second server')
        require(run('pin', '--unpin', '--all')['items'] == [], 'A pin has stayed')
        # Without the pin the program has just put its servers in order again. A check in the middle of that is cancelled.
        calls = run.until(lambda: (reply := run('calls', 'telegram', codes=(0, 1))).get('apps') and reply, 'the check of calls')
        require([row['app'] for row in calls['apps']] == ['telegram'], f'The check of calls says {calls}')
        run('down')
        up.wait(60)
    print(f'::notice title=Commands about a site::{program.name} on {sys.platform}: slow, retry, check, media, pin and calls work in the finished program', flush=True)


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or len(sys.argv) != 2:
        raise SystemExit('Only for a machine of GitHub: ci_sites.py PROGRAM')
    try:
        check(sys.argv[1])
    except (release_start.StartError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f'::error title=Commands about a site::{type(error).__name__}: {str(error).splitlines()[0]}', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
