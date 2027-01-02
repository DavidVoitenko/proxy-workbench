"""Nobody stays without internet, and nothing goes past the server unseen, whatever dies and whenever.

    python packaging/native_checks/neverdark.py browser      # the system proxy, as an ordinary user
    python packaging/native_checks/neverdark.py computer     # the whole computer through the VPN
    ... --only 'connecting.*program'                         # some of the moments

Runs only on a disposable GitHub machine: it changes the real proxy settings, routes and DNS, and it kills.

The application is the real one, in a process of its own, with its own core, its process for the proxy settings and its
administrator's process. The VPN servers are ours, on the same machine, and behind them stands an exit that answers every
page with a word of this run. So one page tells three things apart: our server, the internet itself, and nothing at all.
A page is opened five times a second from outside, and the window is asked as often what it says.

At each moment of a connection (connecting, connected, changing the server, pausing, disconnecting, coming back after a
crash) something dies: the application, its core, the process that gives the proxy settings back, the administrator's
process, the server, or all at once. Then four questions are answered with measured seconds:

1. Do pages open again by themselves?
2. Has anything gone past the server while the person was promised that nothing does?
3. Has the window said something else than what pages met?
4. After the next start and an ordinary end: is every setting of the computer as it was before?
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, suppress
from dataclasses import dataclass
import faulthandler
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn as base                       # noqa: E402
import neverdark_parts as parts                 # noqa: E402
import split_tun                                # noqa: E402
from neverdark_parts import DARK, OPEN, PAGE, PUBLIC, SERVER    # noqa: E402
from split_tun import CheckFailed, disposable, require, wait    # noqa: E402

PLATFORMS = 'darwin', 'linux', 'win32'
LIMIT = 2400
#: Seconds. What is longer is a fault. Until pages open again, and until they do when every server has fallen silent and
#: nobody has asked for a closed internet: each of them gets its time to answer. Until everything is calm. For which the
#: window may be behind: a silent server looks like a slow one for some seconds. And between the end of the card, which only
#: a fault ends, and the moment when the browser at least is closed.
BACK, SILENT, AGAIN, BEHIND, HOLE = 10.0, 25.0, 40.0, 7.0, 3.0
#: Nobody presses anything when these begin.
STANDING = 'connected', 'asleep', 'unplugged'


@dataclass(frozen=True)
class Case:
    """One moment and who dies in it. `after` counts from the press, in seconds."""
    act: str
    victims: tuple
    promise: bool = False
    after: float = 0.0

    @property
    def name(self):
        return ' '.join(filter(None, (
            self.act, f'+{self.after:g}s' if self.act not in STANDING else '', 'without ' + '+'.join(self.victims) if self.victims
            else 'the card', 'promised' if self.promise else '')))


def cases(browser):
    """From the most ordinary moment to the rarest one."""
    inner = ('program', 'core', 'watcher') if browser else ('program', 'core', 'administrator', 'second')
    everybody = ('program', 'core', 'watcher') if browser else ('program', 'core', 'administrator')
    early = (.1, .4, .8, 1.3, 2.0) if browser else (.3, 1.0, 1.8, 2.6, 3.5)
    found = []
    for promise in (False, True):
        found += [Case('connected', (one,), promise) for one in inner]
        found += [Case('connected', everybody, promise), Case('connected', ('server',), promise),
                  Case('connected', ('servers',), promise), Case('asleep', everybody, promise)]
        found += [Case('connecting', (one,), promise, after) for one in (inner[0], *inner[1:3]) for after in early]
        found += [Case('changing', (one,), promise, after) for one in inner[:2] for after in (.02, .3)]
        found += [Case('pausing', (one,), promise, after) for one in inner[:2] for after in (.1, 2.0)]
        found += [Case('disconnecting', (one,), promise, after) for one in inner[:3] for after in (.02, .2, .6)]
        found += [Case('returning', ('program',), promise, after) for after in (.5, 2.0)]
        if not browser:                         # Nobody dies: only the card goes, or comes back.
            found += [Case(act, (), promise, 1.0) for act in ('leaving', 'entering')]
        if sys.platform != 'linux':             # There `neverdark_power_linux.py` does more of it with a virtual computer.
            found += [Case('unplugged', ('network',), promise)]
    return found


class Bench:
    """The machine, our far side and the application on it."""

    def __init__(self, stack, work, browser, archive=None):
        self.browser, self.work = browser, Path(work)
        data, (binary, _, self.version) = split_tun.prepare_core(work, archive)
        exit_ = stack.enter_context(parts.Exit(secrets.token_hex(16), ('first', 'second')))
        self.word, address = exit_.word, base.source(PUBLIC)
        self.servers = [parts.Far(binary, work, exit_, label, address) for label in exit_.labels]
        for server in self.servers:
            stack.callback(server.stop)
            server.start()
        self.program = parts.Program(data, dict(test_url=f'http://{PAGE}/generate_204', ask='/usr/bin/sudo'),
                                     self.work / 'program.log')
        stack.callback(self._sweep)
        self.wishes, self.known, self.before = None, False, self.machine()

    def _sweep(self):
        found = self.program.parts()
        parts.freeze(found.values(), False)
        self.program.quit()
        parts.kill(*self.program.parts().values())

    def machine(self):
        """Every setting that has to come back."""
        seen = dict(proxy=parts.system_proxy())
        if sys.platform == 'darwin':
            # A proxy that is off and one that is not there are the same for everybody.
            seen.update(saved=re.sub(r'\n +HTTPS?Enable : 0', '', base.output('/usr/sbin/scutil', '--proxy')))
        elif sys.platform == 'linux':
            seen.update(saved=base.output('gsettings', 'list-recursively', 'org.gnome.system.proxy'))
        else:
            from system_proxy_windows import Windows
            seen.update(saved=Windows.saved())
        return seen if self.browser else {**seen, **base.observe()}

    def options(self, promise):
        return dict(device=not self.browser, system_proxy=self.browser, kill_switch=promise, mode='all', auto=False)

    def settle(self, promise, act):
        """The application runs with these wishes and is connected, or not yet. Nothing of the case before is left."""
        if self.program.pid() is None:
            self.program.begin()
        for server in self.servers:
            if server._child is None:
                server.start()
        if not self.known:
            self.program.ask('add', text='\n'.join(server.key for server in self.servers))
            self.known = True
        wishes, self.promise = self.options(promise), promise
        if act == 'entering':
            wishes.update(device=False, system_proxy=True)
        phase = self.program.view()['phase']
        if phase != 'stopped' and (self.wishes != wishes or act == 'connecting' or phase != 'connected'):
            self.stop()
        if self.wishes != wishes:
            self.program.ask('save_options', **wishes)
            self.wishes = wishes
        if act != 'connecting' and self.program.view()['phase'] != 'connected':
            self.program.ask('start', **wishes)
            self.phase('connected', 60)

    def phase(self, wanted, seconds):
        try:
            return wait(lambda: (view := self.program.view()) and view['phase'] == wanted and view, f'not_{wanted}', seconds, .05)
        except CheckFailed as exc:
            exc.detail += '\n' + self.told()
            raise

    def stop(self):
        self.program.ask('stop')
        self.phase('stopped', 40)

    def told(self):
        """What the window says, for the log of a fault."""
        state = self.program.state() or {}
        return json.dumps(dict(session=state.get('session'), events=(state.get('events') or [])[-12:], recovery=state.get('recovery'),
                               parts=self.program.parts(), proxy=parts.system_proxy()), default=str)

    def press(self, act):
        """What the person does when it happens."""
        if act == 'connecting':
            self.program.ask('start', **self.options(self.promise))
        elif act == 'disconnecting':
            self.program.ask('stop')
        elif act == 'pausing':
            self.program.ask('pause.start', minutes=5, agree=True)
        elif act == 'changing':
            view = self.program.view()
            rows = [row['id'] for row in self.program.state()['nodes']]
            self.program.ask('select', id=next(row for row in rows if row != view['current']['id']))
        elif act in ('leaving', 'entering'):
            self.program.ask('start', **dict(self.options(self.promise), device=act == 'entering', system_proxy=act == 'leaving'))
            self.wishes = None
        elif act == 'returning':
            parts.kill(self.program.pid())
            self.program.child.wait(10)
            self.program.begin()

    def pauses(self):
        from proxy_workbench.unblock.service import actions, jobs      # noqa: F401  (the first one registers them)
        return 'pause.start' in jobs.ACTIONS

    def restored(self):
        """Nothing of a connection runs, and every setting is what it was. Returns what is not, or None."""
        end, seen = time.monotonic() + 20, None
        while time.monotonic() < end:
            # One core of the local port is always kept ready for the next press.
            left = {name: pid for name, pid in self.program.parts().items() if name not in ('program', 'port core')}
            now = self.machine()
            seen = {key: (self.before[key], now[key]) for key in now if now[key] != self.before[key]}
            if left:
                seen['left'] = left
            if not seen:
                return None
            time.sleep(.5)
        return json.dumps(seen, default=str)[:1500]


def quiet(watch, since, least, most, done):
    """Wait until pages have met the same for a while and `done` agrees. False after `most` seconds."""
    while (gone := time.monotonic() - since) < most:
        if gone >= least and (way := watch.now(5)) is not None and done(way):
            return True
        time.sleep(.1)
    return False


def play(bench, case):
    """One case from its beginning to an ordinary end. Returns the measured row with the faults in words."""
    program, faults, row = bench.program, [], dict(case=case.name)
    bench.settle(case.promise, case.act)
    alive = not {'program'} & {*case.victims} or case.act == 'asleep'
    with parts.Watch(bench.word, program, True) as watch:
        time.sleep(1.2)
        pressed = time.monotonic()
        if case.act not in STANDING:
            bench.press(case.act)
            time.sleep(case.after)
        there = program.parts()
        if bench.browser and 'port core' in there:
            there['core'] = there.pop('port core')
        victims = [there[name] for name in case.victims if name in there]
        row['missing'] = [name for name in case.victims if name not in there and not name.startswith(('server', 'network'))]
        hit = time.monotonic()
        if case.act == 'asleep':
            parts.freeze(victims)
            time.sleep(20)
            parts.freeze(victims, False)
        elif case.act == 'unplugged':
            parts.unplug(12)
        else:
            parts.kill(*victims)
        for server in bench.servers[:{('server',): 1, ('servers',): 2}.get(case.victims, 0)]:
            server.stop()
        over = time.monotonic() if case.act in ('asleep', 'unplugged') else hit
        silent = case.victims == ('servers',)
        # The card has ended without the person. Its return needs a question of the system, and until then a promise keeps
        # the browser closed, as the guide about the connection says.
        cut = case.promise and alive and bool({'administrator', 'second'} & {*case.victims} - {*row['missing']})

        # -- by itself
        def settled(way):
            if not alive:
                return way != DARK
            view = program.view()
            return view is not None and parts.FITS.get(view['sites']) == way and (
                way != DARK or ends_dark) and view['phase'] in ('connected', 'stopped', 'paused', *(
                    ('reconnecting', 'blocked') if silent or cut else ()))
        ends_dark = silent and case.promise or cut      # No server at all and the word that nothing goes past one.
        calm = quiet(watch, over, 3, AGAIN, settled)
        found = watch.since(hit)
        row['back'] = parts.back_after(found, over)
        lasting = not alive and 'watcher' in case.victims       # Nobody is left who could give the settings back.
        if row['back'] is None and not ends_dark and not (lasting and watch.now() == DARK):
            faults.append(f'no internet after {AGAIN:g} s')
        elif row['back'] is not None and row['back'] > (SILENT if silent else BACK):
            faults.append(f'no internet for {row["back"]:.1f} s')
        if not calm and not (lasting and watch.now() == DARK):
            faults.append(f'never settles: pages meet {watch.now()}, the window says {(program.view() or {}).get("sites")}')
        until = watch.pages[-1][1] if alive else hit
        if case.promise and case.act not in ('disconnecting', 'pausing'):
            lost = parts.leaks(watch.pages, parts.promised([item for item in watch.claims if item[0] >= (
                pressed if case.act == 'connecting' else 0)], until))
            if cut and lost and lost[-1][0] - hit <= HOLE:
                row['hole'], lost = lost[-1][0] - hit, []
            row['leaks'] = len(lost)
            if lost:
                faults.append(f'{len(lost)} pages past the server within {lost[-1][0] - lost[0][0]:.1f} s, '
                              f'{lost[0][0] - hit:+.1f} s from the hit')
        row['story'] = parts.spans_of(watch.pages)
        row['words'] = words(watch.claims)

        # Nobody has asked for an end, and a server works: then the connection has to be there, not only the internet.
        stays = alive and not silent and not {'administrator', 'second'} & {*case.victims} and case.act not in (
            'disconnecting', 'pausing')
        view = program.view() or {}
        if stays and view.get('phase') != 'connected' and not (case.act == 'connecting' and view.get('code')):  # An honest "no".
            faults.append(f'the connection is gone: {view.get("phase")} {view.get("code")}')

        # -- the next start
        if silent or case.victims == ('server',):
            for server in bench.servers:
                if server._child is None:
                    server.start()
            if silent:
                since = time.monotonic()
                if not quiet(watch, since, 1, 2 * AGAIN, lambda way: way == SERVER):
                    faults.append('the servers are back, the connection is not')
                row['servers_back'] = parts.back_after(watch.since(since), since)
        if not alive:
            since = time.monotonic()
            row['start'] = program.begin()

            def returned(way):
                view = program.view()
                return view is not None and way != DARK and parts.FITS.get(view['sites']) == way and view['phase'] in (
                    'connected', 'stopped', 'paused')
            if not quiet(watch, time.monotonic(), 2, 2 * AGAIN, returned):
                faults.append(f'after the next start pages meet {watch.now()}, the window says {(program.view() or {}).get("sites")}')
            row['again'] = parts.back_after(watch.since(since), since)
            row['then'] = (program.view() or {}).get('phase')
            if case.promise and case.act != 'disconnecting' and case.act != 'pausing':
                lost = parts.leaks(watch.pages, parts.promised([item for item in watch.claims if item[0] >= since],
                                                               watch.pages[-1][1]))
                if lost:
                    faults.append(f'{len(lost)} pages past the server after the next start')
        # Without any network there is no way to be right about. The window says that there is none.
        row['untrue'], said, truth = parts.untrue([page for page in watch.pages if case.act != 'unplugged' or not (
            hit - 1 < page[0] < over + 3)], watch.claims)
        if row['untrue'] > BEHIND:
            faults.append(f'for {row["untrue"]:.1f} s the window says {said} and pages meet {truth}')

        # -- the ordinary end
        if (program.view() or {}).get('phase') != 'stopped':
            since = time.monotonic()
            bench.stop()
            if not quiet(watch, since, 1.5, 20, lambda way: way == OPEN):
                faults.append(f'after the ordinary end pages meet {watch.now()}')
            row['end'] = parts.back_after(watch.since(since), since)
        if left := bench.restored():
            faults.append('left behind: ' + left)
        if faults:
            row['log'] = bench.told()
    row['faults'] = faults
    return {key: round(value, 2) if type(value) is float else value for key, value in row.items() if value not in ([], None)
            or key == 'faults'}


def words(claims):
    """What the window said, each change once."""
    found = []
    for _, _, sites, phase, code in claims:
        text = f'{phase}/{sites}' + (f'/{code}' if code else '') if phase else 'silent'
        if not found or found[-1] != text:
            found.append(text)
    return ' '.join(found)


def run(browser, only, archive=None):
    faulthandler.dump_traceback_later(600, repeat=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix='pwb-neverdark-', ignore_cleanup_errors=True) as work, ExitStack() as stack:
        stack.enter_context(base.limited(LIMIT))
        bench = Bench(stack, work, browser, archive)
        require(parts.look(bench.word) == OPEN, 'machine_without_network')
        try:
            for case in cases(browser):
                if only and not re.search(only, case.name) or case.act == 'pausing' and not bench.pauses():
                    continue
                try:
                    rows.append(play(bench, case))
                except CheckFailed as exc:
                    rows.append(dict(case=case.name, faults=[f'{exc.code} {exc.detail}'[:3000]], log=bench.told()))
                    bench._sweep()
                print(('ok     ' if not rows[-1]['faults'] else 'FAULT  ') + json.dumps(rows[-1]), file=sys.stderr, flush=True)
            # The very end: the application has closed like every day, and there is nothing left of it at all.
            bench.program.quit()
            wait(lambda: not bench.program.parts(), 'processes_left', 20)
            require(not (left := bench.restored()), 'left_at_the_end', str(left))
        finally:
            with suppress(OSError):
                print(bench.program.tail(60000), file=sys.stderr, flush=True)
    require(rows, 'no_case_chosen')
    faults = [f'{row["case"]}: {fault}' for row in rows for fault in row['faults']]
    report(browser, rows)
    require(not faults, 'faults_found', '\n'.join(faults))
    return dict(ok=True, way='browser' if browser else 'computer', cases=len(rows), slowest={
        key: max((row[key] for row in rows if type(row.get(key)) in (int, float)), default=None)
        for key in ('back', 'again', 'untrue', 'end', 'servers_back')}, leaks=sum(row.get('leaks', 0) for row in rows))


def report(browser, rows):
    """A table for the page of the run."""
    if not (place := os.environ.get('GITHUB_STEP_SUMMARY')):
        return
    lines = [f'### {"Browser" if browser else "Whole computer"}, {sys.platform}: {len(rows)} moments', '',
             '| Who dies, and when | Pages open again, s | After the next start, s | Window behind, s | Past the server | |',
             '| --- | ---: | ---: | ---: | ---: | --- |']
    lines += ['| {} | {} | {} | {} | {} | {} |'.format(
        row['case'], row.get('back', ''), row.get('again', ''), row.get('untrue', ''), row.get('leaks', ''),
        '<br>'.join(row['faults'])[:400].replace('|', '/').replace('\n', ' ')) for row in rows]
    with open(place, 'a', encoding='utf-8') as out:
        out.write('\n'.join([*lines, '', '']))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('way', nargs='?', choices=('browser', 'computer'))
    parser.add_argument('--only', help='a regular expression for the names of the moments')
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    parser.add_argument('--list', action='store_true', help='name the moments and change nothing')
    parser.add_argument('--program', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--world', type=json.loads, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.program:
        disposable(PLATFORMS)
        return parts.program(args.program, args.world)
    if not args.way:
        parser.error('browser or computer')
    if args.list:
        print('\n'.join(case.name for case in cases(args.way == 'browser')))
        return 0

    def action():
        disposable(PLATFORMS)
        return run(args.way == 'browser', args.only, args.archive)

    return split_tun.finish('Nobody stays without internet: ' + args.way, action)


if __name__ == '__main__':
    raise SystemExit(main())
