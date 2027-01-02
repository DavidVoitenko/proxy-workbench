"""Which kinds of servers does the filter let through? Without any application: the bare core with one server at a time."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import measure


def main():
    seat = Path(sys.argv[1])
    order = json.loads((seat / 'order.json').read_text())
    rows = json.loads((seat / 'servers.json').read_text())
    home = seat / 'home'
    home.mkdir()
    home.joinpath('config.json').write_text(json.dumps({
        'mode': 'rule', 'log-level': 'warning', 'ipv6': False,
        'proxies': [dict(row['options'], name=f'P{index}') for index, row in enumerate(rows)],
        'listeners': [dict(name=f'L{index}', type='mixed', listen='127.0.0.1', port=21000 + index, proxy=f'P{index}') for index in range(len(rows))],
        'rules': ['MATCH,REJECT']}))
    with open(seat / 'core.log', 'wb') as log:
        core = subprocess.Popen([os.environ['LAB_CORE'], '-d', str(home), '-f', str(home / 'config.json')], stdout=log, stderr=subprocess.STDOUT)
    time.sleep(2)

    def one(index):
        proxy, site = f'http://127.0.0.1:{21000 + index}', order['sites'][0]
        small = measure.ask(f'https://{site}/generate_204', proxy, 12)
        page = measure.ask(f'https://{site}/', proxy, 12) if small['status'] == 204 else dict(whole=False)
        time.sleep(6 if page['whole'] else 0)           # Some filters end a connection only after seconds.
        big = measure.ask(f'https://{site}/big', proxy, 25) if small['status'] == 204 else dict(bytes=0)
        return rows[index]['label'], dict(answers=small['status'] == 204, page=page['whole'], big=big['bytes'] == 1 << 20, big_bytes=big['bytes'])

    try:
        with ThreadPoolExecutor(6) as pool:
            found = dict(pool.map(one, range(len(rows))))
    finally:
        core.terminate()
        try:
            core.wait(timeout=10)
        except subprocess.TimeoutExpired:
            core.kill()
            core.wait(timeout=10)
    print((seat / 'core.log').read_text('utf-8', 'replace')[-4000:])
    (seat / 'result.json').write_text(json.dumps(dict(connected=False, kinds=found)))


if __name__ == '__main__':
    main()
