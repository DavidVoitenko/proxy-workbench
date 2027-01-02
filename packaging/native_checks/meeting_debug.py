"""Temporary: what the program of a guest hears from its core on the first connection."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import friend_router_linux as router_check
import meeting_linux as m


def hear(core, rows, begun):
    def run():
        try:
            connection = core.controller._open('GET', '/logs?level=debug', None, 10)
            connection.sock.settimeout(None)
            answer = connection.getresponse()
            while line := answer.readline(65536):
                rows.append((round(time.monotonic() - begun, 2), json.loads(line).get('payload', '')[:400]))
        except Exception as exc:
            rows.append(('end', repr(exc)))
    threading.Thread(target=run, daemon=True).start()


def look(data, link, kind):
    from proxy_workbench.unblock.connection.controller import Core, Cores
    from proxy_workbench.unblock.nodes import links, profile
    from proxy_workbench.unblock.nodes.model import UnblockError
    names, page = Path('/etc/resolv.conf').read_text().split()[1], 'http://site.example.org/'
    node, rows, told = links.parse_link(link), [], []
    if kind == 'raw':
        config = {'mode': 'rule', 'ipv6': True, 'proxies': [node.outbound('Home')], 'rules': ['MATCH,Home']}
    else:
        config = profile.build([node], profile.Options(test_url=page, direct_dns=(names,)), mixed_port=7891)
        config.pop('mixed-port')
        print(json.dumps({key: config[key] for key in ('dns', 'rules', 'proxy-groups')}), flush=True)
    config['log-level'] = 'debug'
    name = config['proxies'][0]['name']
    with Cores(data) as cores:
        core = Core(cores)
        try:
            begun = time.monotonic()
            hear(core, rows, begun)
            time.sleep(.3)
            core.controller.load(json.dumps(config).encode())
            for _ in range(5):
                at = time.monotonic()
                try:
                    told.append((round(at - begun, 2), core.controller.delay(name, page, 5.0, '200-399'), round(time.monotonic() - at, 2)))
                except UnblockError as exc:
                    told.append((round(at - begun, 2), exc.code, round(time.monotonic() - at, 2)))
                time.sleep(.2)
        finally:
            core.close()
    print(kind, told)
    for row in rows:
        print('   ', *row)


def session(data, link):
    from proxy_workbench.unblock.connection.runtime import Session
    from proxy_workbench.unblock.nodes import links
    from proxy_workbench.unblock.nodes.profile import Options
    names, page = Path('/etc/resolv.conf').read_text().split()[1], 'http://site.example.org/'
    it, begun = Session(Path(data), kill_switch=True, transferable=False), time.monotonic()
    shown = it.start([links.parse_link(link)], Options(test_url=page, direct_dns=(names,)))
    for _ in range(40):
        row = (round(time.monotonic() - begun, 1), shown['state'], shown['code'], [(n.get('ok'), n.get('code'), n.get('delay')) for n in shown['nodes']])
        print('session', *row, flush=True)
        if shown['state'] == 'on':
            break
        time.sleep(1)
        shown = it.state()
    print([(e.get('event'), e.get('code')) for e in shown['events']])
    it.stop()


if __name__ == '__main__':
    if sys.argv[1] == '--look':
        look(*sys.argv[2:])
    elif sys.argv[1] == '--session':
        session(*sys.argv[2:])
    elif sys.argv[1] in m.ROLES:
        m.ROLES[sys.argv[1]](*sys.argv[2:])
    else:
        here, data, folder = Path(__file__).resolve(), Path(sys.argv[1]).resolve(), tempfile.mkdtemp()
        m.run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-keyout',
              f'{folder}/key', '-out', f'{folder}/cert', '-days', '2', '-subj', '/CN=meet.example.org', '-addext', 'subjectAltName=DNS:meet.example.org')
        try:
            for network in ({}, dict(six=True)):
                with m.Stage(here, data, folder, **network) as stage:
                    first = stage.tell('start')
                    print(network, {key: first[key] for key in first if key != 'link'}, flush=True)
                    for what in (('--look', str(data), first['link'], 'raw'), ('--look', str(data), first['link'], 'program'), ('--session', str(data), first['link'])):
                        done = stage.role(m.AWAY, *what, stderr=subprocess.STDOUT)
                        try:
                            print(done.communicate(timeout=90)[0][-9000:], flush=True)
                        except subprocess.TimeoutExpired:
                            done.kill()
                            print('took too long', done.communicate()[0][-5000:], flush=True)
        finally:
            m.remove()
