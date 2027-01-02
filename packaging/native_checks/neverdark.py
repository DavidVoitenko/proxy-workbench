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
LIMIT = 3300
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
            for name in [name for name, pid in left.items() if parts.never_ran(pid)]:
                parts.kill(left.pop(name))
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


class Moment:
    """One case from its beginning to an ordinary end. `row` is what was measured, with the faults in words."""

    def __init__(self, bench, case):
        self.bench, self.case, self.program = bench, case, bench.program
        self.faults, self.row = [], dict(case=case.name)
        self.alive = 'program' not in case.victims or case.act == 'asleep'
        self.silent = case.victims == ('servers',)
        # Nobody is left who could give the proxy settings back.
        self.lasting = not self.alive and 'watcher' in case.victims

    def play(self):
        case, bench = self.case, self.bench
        bench.settle(case.promise, case.act)
        with parts.Watch(bench.word, self.program, True) as self.watch:
            time.sleep(1.2)
            self.strike()
            self.by_itself()
            if self.silent or case.victims == ('server',):
                self.servers_back()
            if not self.alive:
                self.next_start()
            self.truth()
            self.ordinary_end()
        row = dict(self.row, faults=self.faults, **(dict(log=bench.told()) if self.faults else {}))
        return {key: round(value, 2) if type(value) is float else value for key, value in row.items()
                if value not in ([], None) or key == 'faults'}

    def strike(self):
        case, bench = self.case, self.bench
        self.pressed = time.monotonic()
        if case.act not in STANDING:
            bench.press(case.act)
            if case.act == 'returning':         # It was killed once and is back. The promise counts from here on.
                self.pressed = time.monotonic()
            time.sleep(case.after)
        there = self.program.parts()
        if bench.browser and 'port core' in there:
            there['core'] = there.pop('port core')
        victims = [there[name] for name in case.victims if name in there]
        missing = {name for name in case.victims if name not in there and not name.startswith(('server', 'network'))}
        self.row['missing'] = sorted(missing)
        # The card has ended without the person. Its return needs a question of the system, and until then a promise keeps
        # the browser closed, as the guide about the connection says.
        self.cut = case.promise and self.alive and bool({'administrator', 'second'} & {*case.victims} - missing)
        self.hit = time.monotonic()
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
        self.over = time.monotonic() if case.act in ('asleep', 'unplugged') else self.hit

    def view(self):
        return self.program.view() or {}

    def refused(self):
        """The attempt has failed, the window says why, and the next one is a press of the person: it asks for a password."""
        view = self.view()
        return self.case.act == 'connecting' and bool(view.get('code')) and view['phase'] in ('stopped', 'blocked')

    def closed(self):
        """Whether nothing may open now: without a server somebody was promised that nothing goes past one."""
        return self.case.promise and self.alive and (self.silent or self.cut or self.refused())

    def settled(self, way):
        """Whether the window says what pages meet, and that is an end and not a step on the way."""
        if not self.alive:
            return way != DARK
        view, closed = self.view(), self.closed()
        return parts.FITS.get(view.get('sites')) == way and (way != DARK or closed) and view['phase'] in (
            'connected', 'stopped', 'paused', *(('reconnecting', 'blocked') if self.silent or closed else ()))

    def by_itself(self):
        """Nobody does anything now."""
        case, watch, row = self.case, self.watch, self.row
        calm = quiet(watch, self.over, 3, AGAIN, self.settled)
        row['back'], still = parts.back_after(watch.since(self.hit), self.over), self.lasting and watch.now() == DARK
        if row['back'] is None and not self.closed() and not still:
            self.faults.append(f'no internet after {AGAIN:g} s')
        elif row['back'] is not None and row['back'] > (SILENT if self.silent else BACK):
            self.faults.append(f'no internet for {row["back"]:.1f} s')
        if not calm and not still:
            self.faults.append(f'never settles: pages meet {watch.now()}, the window says {self.view().get("sites")}')
        if case.promise and case.act not in ('disconnecting', 'pausing'):
            self.promise(self.pressed if case.act in ('connecting', 'returning') else 0, watch.pages[-1][1] if self.alive else self.hit)
        row['story'], row['words'] = parts.spans_of(watch.pages), words(watch.claims)
        # Nobody has asked for an end, and a server works: then the connection has to be there, not only the internet.
        stays = self.alive and not self.silent and not {'administrator', 'second'} & {*case.victims} and case.act not in (
            'disconnecting', 'pausing')
        if stays and self.view().get('phase') != 'connected' and not self.refused():
            self.faults.append(f'the connection is gone: {self.view().get("phase")} {self.view().get("code")}')

    def promise(self, since, until):
        """Nothing goes past the server from the word of the window on. The end of the card leaves a moment, see `HOLE`."""
        claims = [item for item in self.watch.claims if item[0] >= since]
        lost = parts.leaks(self.watch.pages, parts.promised(claims, until))
        if self.cut and lost and lost[-1][0] - self.hit <= HOLE:
            self.row['hole'], lost = lost[-1][0] - self.hit, []
        self.row['leaks'] = self.row.get('leaks', 0) + len(lost)
        if lost:
            self.faults.append(f'{len(lost)} pages past the server within {lost[-1][0] - lost[0][0]:.1f} s, '
                               f'{lost[0][0] - self.hit:+.1f} s from the hit')

    def servers_back(self):
        for server in self.bench.servers:
            if server._child is None:
                server.start()
        if self.silent:
            since = time.monotonic()
            if not quiet(self.watch, since, 1, 2 * AGAIN, lambda way: way == SERVER):
                self.faults.append('the servers are back, the connection is not')
            self.row['servers_back'] = parts.back_after(self.watch.since(since), since)

    def next_start(self):
        """The person opens the application again. It comes back as he had left it, and says what is true."""
        watch, row, since = self.watch, self.row, time.monotonic()
        row['start'] = self.program.begin()

        def returned(way):
            state = self.program.state() or dict(session={}, returning=True)
            view = state['session']
            # As long as it says that it is coming back, it has not come back.
            return not (state.get('restoring') or state.get('returning')) and way != DARK and (
                parts.FITS.get(view.get('sites')) == way) and view['phase'] in ('connected', 'stopped', 'paused')
        calm = quiet(watch, time.monotonic(), 2, 2 * AGAIN, returned)
        row['again'], row['then'] = parts.back_after(watch.since(since), since), self.view().get('phase')
        if not calm:
            self.faults.append(f'after the next start pages meet {watch.now()}, the window says {self.view().get("sites")}')
        elif row['again'] - row['start'] > BACK:
            self.faults.append(f'no internet for {row["again"]:.1f} s after the next start')
        if self.case.promise and self.case.act not in ('disconnecting', 'pausing'):
            self.promise(since, watch.pages[-1][1])

    def truth(self):
        claims = self.watch.claims
        if self.case.act == 'unplugged':
            claims = parts.no_network(claims, self.hit, self.over + (self.row['back'] or 0) + 1)
        self.row['untrue'], said, truth = parts.untrue(self.watch.pages, claims)
        if self.row['untrue'] > BEHIND:
            self.faults.append(f'for {self.row["untrue"]:.1f} s the window says {said} and pages meet {truth}')

    def ordinary_end(self):
        if self.view().get('phase') != 'stopped':
            since = time.monotonic()
            self.bench.stop()
            if not quiet(self.watch, since, 1.5, 20, lambda way: way == OPEN):
                self.faults.append(f'after the ordinary end pages meet {self.watch.now()}')
            self.row['end'] = parts.back_after(self.watch.since(since), since)
        if left := self.bench.restored():
            self.faults.append('left behind: ' + left)
            if sys.platform == 'linux':         # Or every case after this one would begin with a dead proxy.
                base.output('gsettings', 'reset-recursively', 'org.gnome.system.proxy')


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
                    rows.append(Moment(bench, case).play())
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
    report(f'{"Browser" if browser else "Whole computer"}, {sys.platform}', rows)
    require(not faults, 'faults_found', '\n'.join(faults))
    return dict(ok=True, way='browser' if browser else 'computer', cases=len(rows), slowest={
        key: max((row[key] for row in rows if type(row.get(key)) in (int, float)), default=None)
        for key in ('back', 'again', 'untrue', 'end', 'servers_back')}, leaks=sum(row.get('leaks', 0) for row in rows))


def report(title, rows):
    """A table for the page of the run."""
    if not (place := os.environ.get('GITHUB_STEP_SUMMARY')):
        return
    lines = [f'### {title}: {len(rows)} moments', '',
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
