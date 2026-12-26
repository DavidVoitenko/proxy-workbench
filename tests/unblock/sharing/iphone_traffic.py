"""Manual loopback measurement. Run with Go and sing-box 1.14 available.

python -m tests.unblock.sharing.iphone_traffic
One real second represents 120 seconds of the check timers. The HTTPS
exchange, Shadowsocks traffic and group membership are not simulated.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from . import test_iphone_smart as local

ip = local.ip
SCALE = 120


def measure(case, meter, smart, watching, baseline):
    nodes = [local._node('ss', i, name=('🇩🇪' if i % 2 else '🇪🇸') + f' {i}') for i in range(1, 49)]
    if smart:
        pool = ip.smart_pool(nodes, sing_box=True)
        config = json.loads(ip.smart_profile(pool, local.WORDS, country_names=local.NAMES, sing_box=True))
    else:
        config = ip.build_singbox_profile(nodes).config

    peer, api, mixed = local._port(), local._port(), local._port()
    proc = subprocess.Popen([meter, str(peer)], stdout=subprocess.PIPE, text=True)
    case.addCleanup(proc.stdout.close)
    reader = None

    def finish():
        case.stop(proc)
        if reader is not None:
            reader.join(6)

    case.addCleanup(finish)
    url, port = proc.stdout.readline().split()
    cert = []
    for line in proc.stdout:
        cert.append(line.strip())
        if line.startswith('-----END'):
            break
    sizes = []

    def record():
        for line in proc.stdout:
            up, down = map(int, line.split())
            # The /watch response is larger than a probe.
            if down < 16384:
                sizes.append(up + down)

    reader = threading.Thread(target=record)
    reader.start()
    media = case.serve(b'x' * 32768).server_address[1]
    health = int(url.rsplit(':', 1)[1])
    service = dict(inbounds=[dict(type='shadowsocks', method='aes-128-gcm', password='pw',
                                  listen=local.LOCAL, listen_port=peer)],
                   outbounds=[dict(type='direct', tag='local'), dict(type='block', tag='closed')],
                   route=dict(final='closed', rules=[dict(ip_cidr='127.0.0.1/32', port=[health, media],
                                                         outbound='local')]),
                   experimental=dict(clash_api=dict(external_controller=f'{local.LOCAL}:{api}')))
    case.start(service, api, 'peer')
    api = local._port()
    for out in config['outbounds']:
        if out['type'] == 'urltest':
            out['url'] = url + '/generate_204'
            if baseline:
                out['idle_timeout'] = '1800s'
            for key in ('interval', 'idle_timeout'):
                out[key] = f"{round(int(out[key][:-1]) * 1000 / SCALE)}ms"
        elif out['type'] == 'shadowsocks':
            out.update(server=local.LOCAL, server_port=int(port))
    # No TUN, system proxy, remote rule downloads or DNS. Only numeric loopback endpoints.
    client = dict(inbounds=[dict(type='mixed', listen=local.LOCAL, listen_port=mixed)],
                  outbounds=[o for o in config['outbounds'] if o['type'] in ('urltest', 'shadowsocks')
                             or o['tag'] in ('Open', 'Country')],
                  certificate=dict(certificate=cert), route=dict(final='Open'),
                  experimental=dict(clash_api=dict(external_controller=f'{local.LOCAL}:{api}')))
    case.start(client, api, 'client')
    stop = time.monotonic() + 3600 / SCALE
    while True:
        status, body = local._http(mixed, f'http://{local.LOCAL}:{media}/watch')
        case.assertEqual((status, len(body)), (200, 32768))
        left = stop - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(left, .3) if watching else left)
        if time.monotonic() >= stop:
            break
    samples = sizes.copy()
    case.assertTrue(samples and min(samples) > 2000, (len(samples), samples[:5]))
    if not baseline and not watching:
        case.assertLessEqual(sum(samples), 3_000_000)
    print('groups' if smart else 'ordinary', 'viewing' if watching else 'idle',
          len(samples), 'probes', sum(samples), 'bytes/hour', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', action='store_true', help='use the former 30-minute idle timeout')
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        meter = Path(work).resolve() / 'meter'
        subprocess.run(['go', 'build', '-p=1', '-o', meter, Path(__file__).with_name('iphone_probe.go')],
                       check=True, timeout=120)
        for smart in (False, True):
            for watching in (False, True):
                case = local.Loopback()
                try:
                    case.folder = Path(case.enterContext(tempfile.TemporaryDirectory())).resolve()
                    measure(case, meter, smart, watching, options.baseline)
                finally:
                    case.doCleanups()


if __name__ == '__main__':
    main()
