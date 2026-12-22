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


def main():
    seat = Path(sys.argv[1])
    order = json.loads((seat / 'order.json').read_text())
    data = seat / 'data'
    data.mkdir()
    log = open(seat / 'application.log', 'wb')
    program = subprocess.Popen([sys.executable, '-m', 'proxy_workbench', '--no-browser', '--no-tray', '--port', '0', '--data', str(data),
                                '--api-port', '0', '--gateway-port', '0'], stdout=log, stderr=subprocess.STDOUT, cwd=data)
    result = dict(connected=False, steps_seen=[])
    try:
        end = time.monotonic() + 60
        while True:
            try:
                page = Page(json.loads((data / 'gui-address.json').read_text())['port'])
                break
            except (OSError, ValueError, KeyError):
                if program.poll() is not None or time.monotonic() > end:
                    raise SystemExit('the application does not start:\n' + (seat / 'application.log').read_text()[-3000:])
                time.sleep(.2)
        strangers = order['scenario'] != 'own'
        hide = order['scenario'] != 'none'
        if not strangers:
            sys.path.insert(0, os.environ['PYTHONPATH'])
            from proxy_workbench.unblock.links import to_link
            from proxy_workbench.unblock.model import Node
            result['added'] = page.act('add', text=to_link(Node.build(order['own'], 'mine')))
        pressed = time.time()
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
            result.update(measure.look(order, f'http://127.0.0.1:{state["session"]["port"]}', 30))
            result['measured_until'] = time.time()
            state = page.act('state')
            result['way'] = next((row['way'] for row in state['auto']['steps'] if row['state'] == 'chosen'), None)
            result.update(server_after=(state['session']['current'] or {}).get('name'), phase_after=state['session']['phase'],
                          says_hidden=state['session']['address_hidden'], events=[row['code'] for row in state['events']][-12:])
        result['press'] = pressed
        page.act('stop')
    finally:
        (seat / 'result.json').write_text(json.dumps(result))
        program.send_signal(signal.SIGTERM)
        try:
            program.wait(10)
        except subprocess.TimeoutExpired:
            program.kill()
        print((seat / 'application.log').read_text('utf-8', 'replace')[-3000:])


if __name__ == '__main__':
    main()
