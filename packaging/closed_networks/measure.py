"""What a person sees after the button: do the pages open, does a big one arrive whole, whose address do the sites see."""
from __future__ import annotations

import subprocess
import time


def ask(url, proxy=None, seconds=15):
    """(status, bytes, seconds, body) of one request by curl, through the local port of the application or directly."""
    command = ['curl', '-q', '-sS', '--max-time', str(seconds), '-w', '\n%{http_code} %{size_download} %{time_total}', '-o', '-', url]
    if proxy:
        command += ['--proxy', proxy]
    else:
        command += ['--noproxy', '*']
    done = subprocess.run(command, capture_output=True)
    body, _, last = done.stdout.rpartition(b'\n')
    status, size, took = (last.decode('ascii', 'replace').split() + ['0'] * 3)[:3]
    return dict(status=int(status or 0), bytes=int(size or 0), seconds=round(float(took or 0), 2), whole=done.returncode == 0,
                body=body[:400].decode('utf-8', 'replace'))


def look(order, proxy, seconds):
    """Several rounds, because a connection may open once and freeze then."""
    found, end, rounds = {}, time.monotonic() + seconds, 0
    pages = {site: [] for site in order['sites']}
    while time.monotonic() < end or not rounds:
        rounds += 1
        for site in pages:
            reply = ask(f'https://{site}/', proxy)
            pages[site].append(reply['status'] == 200 and reply['whole'])
        if rounds >= 3:
            break
    big = ask(f'https://{order["sites"][0]}/big', proxy, 40)
    long = ask(f'https://{order["sites"][1]}/long', proxy, 25)
    trace = ask(order['trace'], proxy)
    address = next((line[3:] for line in trace['body'].splitlines() if line.startswith('ip=')), None)
    found.update(pages={site: f'{sum(rows)}/{len(rows)}' for site, rows in pages.items()},
                 pages_open=all(all(rows) for rows in pages.values()),
                 big_whole=big['whole'] and big['bytes'] == 1 << 20, big_bytes=big['bytes'], big_seconds=big['seconds'],
                 long_whole=long['whole'] and long['bytes'] == 100 * 4096, long_seconds=long['seconds'],
                 address=address, address_hidden=address is not None and address != order['person'])
    return found


def main():
    """As a user of the phone: no proxy is set, and whatever is sent goes into the tunnel by itself."""
    import json
    from pathlib import Path
    import sys
    seat = Path(sys.argv[1])
    found = look(json.loads((seat / 'order.json').read_text()), None, 30)
    part = seat / 'measured.part'
    part.write_text(json.dumps(dict(found, measured_until=time.time())))
    part.rename(seat / 'measured.json')


if __name__ == '__main__':
    main()
