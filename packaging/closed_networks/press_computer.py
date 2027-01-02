"""Start the application of the computer without a window, press its one button through its own page, and look.

The data folder is empty. The button of the page is `auto.start` with the yes to servers of strangers.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

import measure


class Page:
    def __init__(self, port):
        self.base = f'http://127.0.0.1:{port}'
        self.headers = {'Origin': self.base, 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin',
                        'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui', 'Content-Type': 'application/json'}
        self.headers['X-Workbench-Session'] = self.send('/api/session', {})['session']

    def send(self, path, body):
        request = urllib.request.Request(self.base + path, json.dumps(body).encode(), self.headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=30) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as error:
            return json.loads(error.read() or b'{}')

    def act(self, action, **fields):
        return self.send('/api/unblock', dict(action=action, **fields))


class Program:
    """The application of the computer without a window, and its page."""

    def __init__(self, seat, data):
        self.seat, address = seat, data / 'gui-address.json'
        address.unlink(missing_ok=True)
        self.process = None
        self.log = open(seat / 'application.log', 'ab')
        try:
            self.process = subprocess.Popen([sys.executable, '-m', 'proxy_workbench', '--no-browser', '--no-tray', '--port', '0', '--data', str(data),
                                             '--api-port', '0', '--gateway-port', '0'], stdout=self.log, stderr=subprocess.STDOUT, cwd=data)
            end = time.monotonic() + 60
            while True:
                try:
                    self.page = Page(json.loads(address.read_text())['port'])
                    break
                except (OSError, ValueError, KeyError):
                    if self.process.poll() is not None or time.monotonic() > end:
                        raise SystemExit('the application does not start:\n' + (seat / 'application.log').read_text()[-3000:]) from None
                    time.sleep(.2)
        except BaseException:
            self.close()
            raise

    def close(self):
        process, self.process = self.process, None
        if process is not None:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if not self.log.closed:
            self.log.close()


def press(page, order, result):
    """The one button, and what the page shows until something is connected or the application says no."""
    strangers = order['scenario'] != 'own'
    hide = order['hide'] == 'yes'
    clock = time.monotonic()
    result['pressed'] = page.act('auto.start', allow_public=strangers, hide_address=hide, system_proxy=False, **{'async': True})
    shown, state = None, {}
    while time.monotonic() - clock < order['seconds']:
        state = page.act('state')
        session, auto = state['session'], state['auto']
        now = dict(phase=session['phase'], code=session['code'] or auto['code'], network=auto['network'],
                   component=state['core']['installed'],
                   steps={row['way']: row['state'] + (':' + row['code'] if row['code'] else '') for row in auto['steps']})
        if now != shown:
            shown = now
            result['steps_seen'].append(dict(at=round(time.monotonic() - clock, 1), **now))
            print(json.dumps(result['steps_seen'][-1]), flush=True)
        if session['phase'] == 'connected':
            break
        job = next((row for row in state['jobs'] if row['action'] == 'auto.start'), None)
        if job is None or job['state'] != 'running':
            if not auto['running'] and session['phase'] != 'connected':
                result['told_after'] = round(time.monotonic() - clock, 1)
                result['told'] = (job or {}).get('code') or auto['code'] or session['code']
                break
        time.sleep(.25)
    result.update(network=state['auto']['network'], component=state['core']['installed'],
                  way=next((row['way'] for row in state['auto']['steps'] if row['state'] == 'chosen'), None))
    if state['session']['phase'] == 'connected':
        result.update(connected=True, connected_at=time.time(), seconds=round(time.monotonic() - clock, 1),
                      server=(state['session']['current'] or {}).get('name'))
    return state


def two_days(seat, order, data, result):
    """The same press on two days. In between the laboratory changes the lists: the companies stay, the servers do not."""
    days = result['days'] = []
    for day in (1, 2):
        program, row = Program(seat, data), dict(connected=False, steps_seen=[])
        try:
            press(program.page, order, row)
            time.sleep(3)                   # What was learned is written.
            program.page.act('stop')
        finally:
            program.close()
        days.append(row)
        if day == 1:
            seat.joinpath('evening').touch()
            while not seat.joinpath('morning').exists():
                time.sleep(.2)
    result.update({key: value for key, value in days[-1].items() if key != 'steps_seen'})


def main():
    seat = Path(sys.argv[1])
    order = json.loads((seat / 'order.json').read_text())
    data = seat / 'data'
    data.mkdir()
    result, program = dict(connected=False, steps_seen=[]), None
    try:
        if order['scenario'] in ('remembers', 'forgets'):
            return two_days(seat, order, data, result)
        program = Program(seat, data)
        page = program.page
        if order['scenario'] == 'own':
            sys.path.insert(0, os.environ['PYTHONPATH'])
            from proxy_workbench.unblock.nodes.links import to_link
            from proxy_workbench.unblock.nodes.model import Node
            result['added'] = page.act('add', text=to_link(Node.build(order['own'], 'mine')))
        result['press'] = time.time()
        state = press(page, order, result)
        if state['session']['phase'] == 'connected':
            result.update(measure.look(order, f'http://127.0.0.1:{state["session"]["port"]}', 30))
            result['measured_until'] = time.time()
            state = page.act('state')
            result['way'] = next((row['way'] for row in state['auto']['steps'] if row['state'] == 'chosen'), None)
            result.update(server_after=(state['session']['current'] or {}).get('name'), phase_after=state['session']['phase'],
                          says_hidden=state['session']['address_hidden'], events=[row['code'] for row in state['events']][-12:])
        page.act('stop')
    finally:
        (seat / 'result.json').write_text(json.dumps(result))
        if program is not None:
            program.close()
        print((seat / 'application.log').read_text('utf-8', 'replace')[-3000:])


if __name__ == '__main__':
    main()
