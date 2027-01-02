#!/usr/bin/env python3
"""The laboratory of closed networks: a person's machine, a filter in the middle and an open side, in network
namespaces of one Linux computer. The real programs run in it, and nothing leaves the computer.

    sudo python packaging/closed_networks/lab.py --work /tmp/lab --core FILE --archives DIR --run computer:names-and-freeze:all

The report says what happened against an imitation. It proves nothing about any real network.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import places                                                   # noqa: E402
import servers                                                  # noqa: E402


PROFILES = ('open', 'names-and-freeze', 'names-and-freeze-mobile', 'reassembling', 'reassembling-hard', 'entropy-and-poison')
#: For the memory of hosting companies alone. It is no imitation of a whole network, so it is in no table.
MEMORY = 'one-hosting'
SCENARIOS = {
    'all': 'the lists open and hold living servers',
    'packed': 'the lists open and hold only dead servers; those in the package live',
    'closed': 'the hosts of the lists and of the component are closed; the servers in the package live',
    'own': 'one own server, no consent to strangers',
    'none': 'no server answers at all',
    'strict': 'the same as all, with "Always hide my address" in a network of approved sites, where nobody tells the own address',
}
#: The second day in the same network: other servers of the same hosting companies, with the memory of the first and without.
DAYS = ('remembers', 'forgets')
USER, BROWSER = 1001, 1002           # The application, and whoever opens pages on the phone. Android keeps them apart too.


def run(*command, **options):
    return subprocess.run(list(map(str, command)), check=True, **options)


def ip(*command, **options):
    return run('ip', *command, **options)


def inside(name, *command):
    return ['ip', 'netns', 'exec', name, *map(str, command)]


class Lab:
    def __init__(self, work, core, archives, tools):
        self.work, self.core, self.archives, self.tools = work, core, archives, tools
        self.processes = {}
        self.servers = servers.make(core)
        self.crowd, self.many = servers.crowd(core)
        self.etc = work / 'etc'

    # The network ----------------------------------------------------------------

    def build(self):
        for name in ('person', 'filter', 'world', 'servers'):
            subprocess.run(['ip', 'netns', 'del', name], capture_output=True)
            ip('netns', 'add', name)
            ip('-n', name, 'link', 'set', 'lo', 'up')
            for key in ('ip_forward', 'conf.all.rp_filter', 'conf.default.rp_filter', 'ip_nonlocal_bind'):
                run(*inside(name, 'sysctl', '-qw', f'net.ipv4.{key}={int("rp" not in key and name != "person")}'))
            run(*inside(name, 'sysctl', '-qw', 'net.ipv6.conf.all.disable_ipv6=1'))
        for left, a, first, right, b, second, size in (
                ('person', 'p0', places.PERSON, 'filter', 'f-p', places.PERSON_ROUTER, 24),
                ('filter', 'f-w', '10.99.0.1', 'world', 'w-f', '10.99.0.2', 30),
                ('servers', 's-w', places.EXIT, 'world', 'w-s', places.EXIT_ROUTER, 30)):
            ip('link', 'add', a, 'netns', left, 'type', 'veth', 'peer', 'name', b, 'netns', right)
            for name, device, address in ((left, a, first), (right, b, second)):
                ip('-n', name, 'addr', 'add', f'{address}/{size}', 'dev', device)
                ip('-n', name, 'link', 'set', device, 'up')
                run(*inside(name, 'ethtool', '-K', device, 'tso', 'off', 'gso', 'off', 'gro', 'off', 'tx', 'off'),
                    stdout=subprocess.DEVNULL)
        ip('-n', 'person', 'route', 'add', 'default', 'via', places.PERSON_ROUTER)
        # The phone: everything of other applications goes into the device of its VPN, and its own core goes outside.
        ip('-n', 'person', 'tuntap', 'add', 'dev', 'phone0', 'mode', 'tun', 'user', USER)
        ip('-n', 'person', 'addr', 'add', '198.18.0.1/30', 'dev', 'phone0')
        ip('-n', 'person', 'link', 'set', 'phone0', 'mtu', 1280, 'up')
        ip('-n', 'person', 'route', 'add', 'default', 'dev', 'phone0', 'table', 200)
        ip('-n', 'person', 'rule', 'add', 'uidrange', f'{BROWSER}-{BROWSER}', 'lookup', 200, 'pref', 50)
        # All packets of the person pass one TUN device, where the filter reads them.
        ip('-n', 'filter', 'tuntap', 'add', 'dev', 'dpi0', 'mode', 'tun')
        ip('-n', 'filter', 'link', 'set', 'dpi0', 'up', 'txqueuelen', 5000)
        ip('-n', 'filter', 'route', 'add', 'default', 'dev', 'dpi0', 'table', 100)
        ip('-n', 'filter', 'route', 'add', 'default', 'via', '10.99.0.2')
        for device in ('f-p', 'f-w'):
            ip('-n', 'filter', 'rule', 'add', 'iif', device, 'lookup', 100, 'pref', 10)
        # The open side has every address of the internet, and the servers have their networks.
        ip('-n', 'world', 'route', 'add', f'{places.PERSON_ROUTER.rpartition(".")[0]}.0/24', 'via', '10.99.0.1')
        for prefix in places.CLASSES.values():
            ip('-n', 'world', 'route', 'add', f'{prefix}0/24', 'via', places.EXIT)
        ip('-n', 'world', 'route', 'add', 'blackhole', f'{places.SILENT}0/24')
        ip('-n', 'world', 'route', 'add', 'local', 'default', 'dev', 'lo', 'table', 'main')
        # An ordinary home line: 30 Mbit/s, and a sixteenth of a second there and back.
        run(*inside('world', 'tc', 'qdisc', 'add', 'dev', 'w-f', 'root', 'netem', 'delay', '60ms', 'rate', '30mbit', 'limit', 5000))
        ip('-n', 'servers', 'route', 'add', 'default', 'via', places.EXIT_ROUTER)
        for server in self.servers:
            ip('-n', 'servers', 'addr', 'add', f'{self._at(server)}/32', 'dev', 'lo')
        for prefix in (servers.CLOSED_NET, servers.CUT_NET):
            ip('-n', 'world', 'route', 'add', f'{prefix}0/24', 'via', places.EXIT)
        for prefix in (servers.CLOSED_NET, servers.CUT_NET, servers.GOOD_NET):      # One server for hundreds of addresses.
            ip('-n', 'servers', 'route', 'add', 'local', f'{prefix}0/24', 'dev', 'lo')
        run(*inside('servers', 'iptables', '-t', 'nat', '-A', 'POSTROUTING', '-s', '10.66.0.0/16', '-j', 'MASQUERADE'))

    @staticmethod
    def _at(server):
        return server.listener['listen'] if server.listener else server.options['server']

    # The open side --------------------------------------------------------------

    def authority(self):
        """An authority for certificates, trusted only inside the namespaces: `ip netns exec` puts these files over /etc."""
        def openssl(*command):
            run('openssl', *command, cwd=self.work, stderr=subprocess.DEVNULL)

        curve = ('-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes')
        openssl('req', '-x509', *curve, '-keyout', 'ca.key', '-out', 'ca.crt', '-days', 30, '-subj', '/CN=Closed networks laboratory',
                '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
        hosts = sorted({name for server in self.servers for name, _ in server.names})
        openssl('req', *curve, '-keyout', 'server.key', '-out', 'server.csr', '-subj', '/CN=lab')
        (self.work / 'server.ext').write_text('subjectAltName=' + ','.join(f'DNS:{name}' for name in hosts) + '\nextendedKeyUsage=serverAuth\n')
        openssl('x509', '-req', '-in', 'server.csr', '-CA', 'ca.crt', '-CAkey', 'ca.key', '-days', 30, '-out', 'server.crt', '-extfile', 'server.ext')
        for name in ('person', 'servers', 'world'):
            folder = Path('/etc/netns') / name
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            folder.joinpath('resolv.conf').write_text(f'nameserver {places.RESOLVER}\noptions timeout:3 attempts:2\n')
            shutil.copytree('/etc/ssl', folder / 'ssl', symlinks=True)
            bundle = folder / 'ssl/certs/ca-certificates.crt'
            text = Path('/etc/ssl/certs/ca-certificates.crt').read_text() + (self.work / 'ca.crt').read_text()
            bundle.unlink()
            bundle.write_text(text)
            shutil.copyfile(self.work / 'ca.crt', folder / 'ssl/certs/closed-networks.pem')
            digest = subprocess.run(['openssl', 'x509', '-hash', '-noout', '-in', self.work / 'ca.crt'], check=True, capture_output=True, text=True).stdout.strip()
            folder.joinpath(f'ssl/certs/{digest}.0').symlink_to('closed-networks.pem')
        # The application judges sites by the roots of certifi alone. This file covers them in its mount namespace only.
        import certifi
        self.roots = Path(certifi.where())
        (self.work / 'roots.pem').write_text(self.roots.read_text() + (self.work / 'ca.crt').read_text())

    def content(self, scenario, day=1):
        """The lists as their hosts give them, and the servers inside the package. Written before each run."""
        from proxy_workbench.unblock.nodes.links import to_link
        from proxy_workbench.unblock.nodes.model import Node
        from proxy_workbench.unblock.nodes import public_nodes
        import base64
        folder = self.work / 'lists'
        folder.mkdir(exist_ok=True)
        alive = [row for row in self.servers if row.kind not in servers.PLAIN and row.listed]
        files, own = {}, []
        if scenario in DAYS:
            # Only our own list says where a server stands, and it is the only one that opens on these days.
            own = [Node.build(row, places.titled(row), 'public') for row in servers.many(self.many, day)]
        fresh = folder / 'fresh.txt'
        fresh.write_text(''.join(to_link(node) + '\n' for node in own), 'utf-8')
        for url in (public_nodes.FRESH.url, *public_nodes.FRESH.mirrors):
            # A mirror has to prove a list of ours with a signature, and the laboratory has no key of the project.
            for copy in (url, *places.copies(url)):
                files[copy.removeprefix('https://')] = str(fresh if own and copy == public_nodes.FRESH.url else folder / 'absent')
        files['proxyworkbench.com/*'] = str(folder / 'absent')
        for number, source in enumerate(places.catalog()):
            limited = source.get('purpose') == 'whitelist'
            living = [row for row in alive if row.limited == limited]
            if scenario not in ('all', 'strict'):
                living = []
            elif not limited:                       # Each list has some of them, and together they have all.
                living = living[number % 3::3]
            rows = list(servers.dead(40, number))
            for index, row in enumerate(living):
                rows.insert(3 + index * 5, row.options)
            nodes = [Node.build(row, f'{source["id"]} {index}', 'public') for index, row in enumerate(rows)]
            if source['format'] == 'clash':
                text = json.dumps({'proxies': [dict(node.options, name=node.name) for node in nodes]})
            else:
                text = '\n'.join(map(to_link, nodes)) + '\n'
                if source['format'] == 'base64':
                    text = base64.b64encode(text.encode()).decode()
            path = folder / f'{source["id"]}.txt'
            path.write_text(text, 'utf-8')
            for url in (source['url'], *source.get('mirrors', ())):
                for copy in (url, *places.copies(url)):
                    files[copy.removeprefix('https://')] = str(path if scenario not in DAYS else folder / 'absent')
        for kind in servers.PLAIN:
            rows = [f'{places.REFUSING}{index + 2}:{3000 + index}' for index in range(200)]
            if scenario in ('all', 'strict'):
                rows[20:20] = [f'{row.options["server"]}:{row.options["port"]}' for row in self.servers if row.kind == kind]
            folder.joinpath(f'proxies-{kind}.txt').write_text('\n'.join(rows) + '\n')
        for url, kind in places.proxy_feeds().items():
            files.setdefault(url.partition('://')[2].partition('?')[0], str(folder / f'proxies-{kind}.txt'))
        for archive in self.archives.glob('mihomo-*.gz'):
            version = archive.name.rpartition('-')[2].removesuffix('.gz')
            number = 1000 + len(files)
            files[f'github.com/MetaCubeX/mihomo/releases/download/{version}/{archive.name}'] = (
                f'-> https://release-assets.githubusercontent.com/github-production-release-asset/{number}/lab?sig=1')
            files[f'release-assets.githubusercontent.com/github-production-release-asset/{number}/lab'] = str(archive)
            copy = f'/project/mihomo.mirror/{version}/{archive.name}'
            files[f'downloads.sourceforge.net{copy}'] = f'-> https://lab.dl.sourceforge.net{copy}'
            files[f'lab.dl.sourceforge.net{copy}'] = str(archive)
        self.work.joinpath('files.json').write_text(json.dumps(files, indent=1))
        self.work.joinpath('names.json').write_text(json.dumps(places.names(
            name for server in self.servers for name in server.names), indent=1))
        packed = list(servers.dead(6 if scenario in DAYS else 60, 'packed'))
        if scenario in ('all', 'packed', 'closed', 'strict'):
            for index, row in enumerate(alive):
                packed.insert(2 + index * 3, dict(row.options, limited=row.limited))
        return [dict(name=f'LAB · {index}', limited=row.pop('limited', False), options=row)
                for index, row in enumerate(map(dict, packed))]

    def second_day(self, scenario):
        """The servers that worked yesterday are gone, as those of public lists do. The list has others."""
        for row in servers.many(self.many, 1):
            if row['server'].startswith(servers.GOOD_NET):
                ip('-n', 'world', 'route', 'replace', 'blackhole', f'{row["server"]}/32')    # On the way there: at home an address always answers.
        self.content(scenario, day=2)
        self.open_side(scenario)

    def first_day(self):
        for row in servers.many(self.many, 1):
            if row['server'].startswith(servers.GOOD_NET):
                subprocess.run(['ip', '-n', 'world', 'route', 'del', 'blackhole', f'{row["server"]}/32'], capture_output=True)

    def start(self, name, command, log, **options):
        self.stop(name)
        with open(self.work / log, 'wb') as out:
            self.processes[name] = subprocess.Popen(list(map(str, command)), stdout=out, stderr=subprocess.STDOUT, **options)
        return self.processes[name]

    def stop(self, name):
        process = self.processes.pop(name, None)
        if process is not None:
            process.terminate()
            try:
                process.wait(8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def _ready(self, log, word='ready', seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if word in (self.work / log).read_text('utf-8', 'replace'):
                return
            time.sleep(.1)
        raise SystemExit(f'{log} does not start:\n' + (self.work / log).read_text('utf-8', 'replace')[-3000:])

    def open_side(self, scenario):
        self.start('world', inside('world', self.tools / 'world', '-dir', self.work, '-log', self.work / 'requests.jsonl'), 'world.log')
        self._ready('world.log')
        if scenario == 'none':
            self.stop('servers')
            return
        if 'servers' in self.processes:
            return
        home = self.work / 'core'
        home.mkdir(exist_ok=True)
        home.joinpath('config.json').write_text(servers.configuration(self.servers, self.crowd))
        for name in ('server.crt', 'server.key'):
            shutil.copyfile(self.work / name, home / name)
        self.start('servers', inside('servers', self.core, '-d', home, '-f', home / 'config.json'), 'servers.log')
        for server in self.servers:
            if tunnel := getattr(server, 'tunnel', None):
                self._tunnel(tunnel)
        time.sleep(1.5)

    def _tunnel(self, tunnel):
        import base64
        import socket
        device = f'wg{tunnel["number"]}'
        self.start(device, inside('servers', self.tools / 'amneziawg-go', '-f', device), f'{device}.log', env=dict(os.environ, LOG_LEVEL='verbose'))
        for _ in range(100):
            path = next((item for item in (Path('/var/run/amneziawg') / f'{device}.sock', Path('/var/run/wireguard') / f'{device}.sock') if item.exists()), None)
            if path:
                break
            time.sleep(.1)
        else:
            raise SystemExit(f'{device} does not start: ' + (self.work / f'{device}.log').read_text())
        words = lambda key: base64.b64decode(key).hex()         # noqa: E731
        lines = ['set=1', f'private_key={words(tunnel["private"])}', f'listen_port={51820 + tunnel["number"]}',
                 *(f'{key}={value}' for key, value in (tunnel['mask'] or {}).items()), 'replace_peers=true',
                 f'public_key={words(tunnel["peer"])}', f'allowed_ip=10.66.{tunnel["number"]}.2/32']
        with socket.socket(socket.AF_UNIX) as link:
            link.connect(str(path))
            link.sendall(('\n'.join(lines) + '\n\n').encode())
            if 'errno=0' not in (answer := link.recv(4096).decode()):
                raise SystemExit(f'{device}: {answer}')
        # It answers from the first address of its machine. This rule gives the replies the address that was asked.
        run(*inside('servers', 'iptables', '-t', 'nat', '-A', 'PREROUTING', '-p', 'udp', '-d', tunnel['listen'], '--dport', 51820 + tunnel['number'],
                    '-j', 'DNAT', '--to-destination', places.EXIT))
        ip('-n', 'servers', 'addr', 'add', f'10.66.{tunnel["number"]}.1/24', 'dev', device)
        ip('-n', 'servers', 'link', 'set', device, 'mtu', 1280, 'up')

    def preflight(self):
        """Does the bare road work at all? Printed for whoever has to repair the laboratory."""
        self.content('all')
        self.open_side('all')
        self.filter('open', 'all')
        for command in (['curl', '-sS', '-m', '8', '-o', '/dev/null', '-w', '%{http_code} %{remote_ip} %{time_total} s\\n', 'https://www.wikipedia.org/'],
                        ['curl', '-sS', '-m', '8', 'https://1.1.1.1/cdn-cgi/trace'],
                        ['curl', '-sSL', '-m', '20', '-o', '/dev/null', '-w', '%{http_code} %{size_download} %{time_total} s\\n',
                         *(f'https://github.com/MetaCubeX/mihomo/releases/download/{item.name.rpartition("-")[2].removesuffix(".gz")}/{item.name}'
                           for item in list(self.archives.glob('mihomo-*.gz'))[:1])],
                        ['curl', '-sS', '-m', '8', '-o', '/dev/null', '-w', '%{http_code} %{size_download}\\n', places.catalog()[0]['url']]):
            done = subprocess.run(inside('person', *command), capture_output=True, text=True)
            print('  ', command[-1], '->', (done.stdout + done.stderr).strip().replace('\n', ' '), flush=True)
        print('   servers:', (self.work / 'servers.log').read_text('utf-8', 'replace')[-1500:], flush=True)

    def _tunnels(self):
        """What the WireGuard servers have seen, without their keys."""
        import socket
        found = {}
        for path in (*Path('/var/run/amneziawg').glob('*.sock'), *Path('/var/run/wireguard').glob('*.sock')):
            with suppress(OSError), socket.socket(socket.AF_UNIX) as link:
                link.connect(str(path))
                link.sendall(b'get=1\n\n')
                found[path.stem] = [line for line in link.recv(65536).decode().splitlines() if 'key' not in line]
        return found

    # The filter -----------------------------------------------------------------

    def filter(self, profile, scenario):
        settings = json.loads((HERE / f'profiles/{profile}.json').read_text('utf-8'))['settings']
        groups = {'HOSTING': places.HOSTING, 'CDN': places.CDN, 'DNS_NETS': places.DNS_NETS, 'RESOLVER_NET': (f'{places.RESOLVER}/32',)}
        if scenario == 'closed':
            hosts = [name.removeprefix('*.') for name in places.LIST_HOSTS]
            settings['blocked_names'] = [*settings.get('blocked_names', ()), *hosts]
            settings['approved_names'] = [name for name in settings.get('approved_names', ()) if name not in hosts]
            settings['blocked_nets'] = [*settings.get('blocked_nets', ()), *(
                f'{address}/32' for addresses in places.LIST_HOSTS.values() for address in addresses)]
        for key, value in settings.items():
            if key.endswith('_nets'):
                settings[key] = [net for item in value for net in groups.get(item, (item,))]
        settings.update(id=profile, person=[f'{places.PERSON}/32'], resolvers=[f'{places.RESOLVER}/32'])
        self.work.joinpath('profile.json').write_text(json.dumps(settings, indent=1))
        self.start('filter', inside('filter', self.tools / 'filter', '-profile', self.work / 'profile.json', '-tun', 'dpi0',
                                    '-names', self.work / 'names.json', '-log', self.work / 'decisions.jsonl'), 'filter.log')
        self._ready('filter.log')

    # One press ------------------------------------------------------------------

    def press(self, app, profile, scenario, seconds):
        self.first_day()
        packed = self.content(scenario)
        self.open_side(scenario)
        self.filter(profile, scenario)
        seat = self.work / 'seat'
        shutil.rmtree(seat, ignore_errors=True)
        seat.mkdir()
        own = next(row for row in self.servers if row.kind == 'vless-reality' and row.place == 'rare')
        # Everywhere else the strictest press is made: what it opens, the ordinary one opens too. Where only approved sites open,
        # nobody tells the program the own address, and then the promise refuses every server.
        limited = json.loads((HERE / f'profiles/{profile}.json').read_text('utf-8'))['settings'].get('approved_only', False)
        hide = scenario == 'strict' or scenario != 'none' and not limited
        order = dict(app=app, scenario=scenario, hide='yes' if hide else 'no', seconds=seconds, own=own.options, sites=['www.youtube.com', 'telegram.org', 'www.bbc.com', 'www.wikipedia.org'],
                     person=places.PERSON, exit=places.EXIT, trace='https://1.1.1.1/cdn-cgi/trace')
        seat.joinpath('order.json').write_text(json.dumps(order))
        environment = dict(PATH=os.environ['PATH'], HOME=str(seat), LANG='C.UTF-8', PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1',
                           PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring',
                           LD_LIBRARY_PATH=os.environ.get('LD_LIBRARY_PATH', ''))
        if app.startswith('computer'):
            copy = seat / 'app'
            shutil.copytree(HERE.parents[1] / 'proxy_workbench', copy / 'proxy_workbench', ignore=shutil.ignore_patterns('__pycache__'))
            copy.joinpath('proxy_workbench/unblock/seed_servers.json').write_text(json.dumps(
                dict(schema=1, date=time.strftime('%Y-%m-%d'), tested=True, lists=[], nodes=packed)))
            if app == 'computer-with-core':         # As packaging/pack_core.py does it.
                copy.joinpath('proxy_workbench/core').mkdir(exist_ok=True)
                for archive in self.archives.glob('mihomo-*.gz'):
                    shutil.copyfile(archive, copy / 'proxy_workbench/core' / archive.name)
            if scenario == 'forgets':       # The same program without this one thing.
                with copy.joinpath('proxy_workbench/unblock/diagnosis/passing.py').open('a') as module:
                    module.write('\n\nPassing.hosted = lambda self, *rows, **more: None\n')
            environment['PYTHONPATH'] = str(copy)
            command = [sys.executable, HERE / 'press_computer.py', seat]
        elif app == 'phone':
            command = [sys.executable, HERE / 'press_phone.py', seat]
            from proxy_workbench.unblock.nodes.links import to_link
            from proxy_workbench.unblock.nodes.model import Node
            seat.joinpath('own.txt').write_text(to_link(Node.build(own.options, 'mine')))
            seat.joinpath('seed_servers.json').write_text(json.dumps(dict(schema=1, date=time.strftime('%Y-%m-%d'), nodes=packed)))
            seat.joinpath('resolv.conf').write_text('nameserver 198.18.0.2\noptions timeout:5 attempts:2\n')
            shutil.copyfile(HERE / 'measure.py', seat / 'measure.py')
            environment['LAB_PHONE'] = str(self.tools / 'phone')
        elif app == 'kinds':
            command = [sys.executable, HERE / 'press_kinds.py', seat]
            seat.joinpath('servers.json').write_text(json.dumps([dict(label=row.label, options=row.options) for row in self.servers]))
            environment['LAB_CORE'] = str(self.core)
        else:
            raise SystemExit(f'unknown application {app}')
        run('chown', '-R', f'{USER}:{USER}', seat)
        seat.chmod(0o777)
        started = time.time()
        log = self.work / 'press.log'
        with log.open('wb') as out:
            process = subprocess.Popen(inside('person', 'sh', '-c', 'mount --bind "$1" "$2" && shift 2 && exec "$@"', 'sh', self.work / 'roots.pem', self.roots,
                                              'setpriv', f'--reuid={USER}', f'--regid={USER}', '--clear-groups', *command),
                                       env=environment, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            end = time.monotonic() + (seconds + 90) * (1 + (scenario in DAYS)) + 60 * (app == 'phone')
            browser = None
            while process.poll() is None and time.monotonic() < end:
                if seat.joinpath('evening').exists() and not seat.joinpath('morning').exists():
                    self.second_day(scenario)
                    seat.joinpath('morning').touch()
                if browser is None and seat.joinpath('connected.json').exists():
                    seat.joinpath('connected.at').write_text(json.dumps(dict(connected_at=time.time())))
                    browser = subprocess.Popen(inside('person', 'unshare', '-m', 'sh', '-c', 'mount --bind "$1/resolv.conf" /etc/resolv.conf && exec setpriv '
                                                      f'--reuid={BROWSER} --regid={BROWSER} --clear-groups "$2" "$1/measure.py" "$1"', 'sh', seat, sys.executable),
                                               env=environment, stdout=out, stderr=subprocess.STDOUT)
                time.sleep(.1)
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            time.sleep(1)
            subprocess.run(['bash', '-c', 'ip netns pids person | xargs -r kill -9'], capture_output=True)
            with suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)
            if browser is not None:
                with suppress(subprocess.TimeoutExpired):
                    browser.wait(timeout=10)
        time.sleep(.5)
        result = dict(app=app, profile=profile, scenario=scenario, hide=hide)
        try:
            result.update(json.loads(seat.joinpath('result.json').read_text('utf-8')))
        except (OSError, ValueError):
            result.update(connected=False, error='no result: ' + log.read_text('utf-8', 'replace')[-2000:])
        result['started'] = started
        if app == 'kinds':
            result['tunnels'] = self._tunnels()
        self.examine(result)
        return result

    def examine(self, result):
        """What the filter and the sites have seen of this press."""
        def rows(name):
            try:
                lines = (self.work / name).read_text('utf-8').splitlines()
            except OSError:
                return []
            found = []
            for line in lines:
                with suppress(ValueError):
                    found.append(json.loads(line))
            return found

        decisions, seen = rows('decisions.jsonl'), rows('requests.jsonl')
        counts = {}
        for row in decisions:
            key = row['event'] + (':' + row['why'] if row.get('why') else '')
            counts[key] = counts.get(key, 0) + 1
        result['decisions'] = counts
        first, last = result.get('connected_at'), result.get('measured_until')
        if not first or not last:           # The two days look only at how soon something works.
            return
        own = {self._at(server): server.label for server in self.servers}
        used, openly, tests = {}, {}, 0
        dead = places.SILENT, places.REFUSING       # Spare servers are looked for beside the connection.
        for row in decisions:
            if not first <= row['t'] <= last or row['event'] not in ('open', 'dns'):
                continue
            if row.get('to', '').startswith(dead):
                tests += row['event'] == 'open'
                continue
            if label := own.get(row['to']):
                used[label] = used.get(label, 0) + 1
            else:
                what = f'dns {row["name"]}' if row['event'] == 'dns' else f'{row["proto"]} {row["to"]}:{row["port"]}'
                openly[what] = openly.get(what, 0) + 1
        result['servers_used'], result['dead_tested_meanwhile'] = used, tests
        result['openly'] = dict(sorted(openly.items(), key=lambda item: -item[1])[:40])
        result['sites_saw_person'] = sorted({f'{row["host"]}{row["path"]}'[:80] for row in seen
                                             if first <= row['t'] <= last and row['from'] == places.PERSON
                                             and not row.get('to', '').startswith(dead)})[:40]

    def close(self):
        for name in list(self.processes):
            self.stop(name)
        for name in ('person', 'filter', 'world', 'servers'):
            subprocess.run(['ip', 'netns', 'del', name], capture_output=True)


def main():
    import report
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--core', type=Path, required=True, help='Mihomo, for the servers')
    parser.add_argument('--archives', type=Path, required=True, help='folder with the pinned archives of the component')
    parser.add_argument('--tools', type=Path, required=True, help='folder with filter, world and amneziawg-go')
    parser.add_argument('--seconds', type=int, default=90)
    parser.add_argument('--out', type=Path, default=Path('results'))
    parser.add_argument('--run', action='append', required=True, metavar='APP:PROFILE:SCENARIO')
    parser.add_argument('--before', type=Path, default=report.LAST, help='the last table. What passed there gets a second try')
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    before = report.last(args.before)
    lab = Lab(args.work.resolve(), args.core.resolve(), args.archives.resolve(), args.tools.resolve())
    try:
        lab.authority()
        lab.build()
        lab.preflight()
        for order in args.run:
            app, profile, scenario = order.split(':')
            print(f'== {order}', flush=True)
            began = time.time()
            try:
                result = lab.press(app, profile, scenario, args.seconds)
                if report.lost(report.summary([result]), before):
                    print('   passed the last time, so once more', flush=True)
                    again = lab.press(app, profile, scenario, args.seconds)
                    result = dict(again if not report.lost(report.summary([again]), before) else result, repeated=True)
            except Exception:                   # One broken press must not take the others with it.
                result = dict(app=app, profile=profile, scenario=scenario, connected=False, error=traceback.format_exc()[-3000:])
            name, times = order.replace(':', '--'), 1
            while args.out.joinpath(f'{name}.json').exists():      # The same order once more.
                times += 1
                name = f'{order.replace(":", "--")}--{times}'
            args.out.joinpath(f'{name}.json').write_text(json.dumps(result, indent=1, ensure_ascii=False))
            for log in ('press.log', 'decisions.jsonl', 'requests.jsonl', 'servers.log', 'filter.log', 'world.log', 'wg0.log', 'wg1.log'):
                with suppress(OSError):
                    shutil.copyfile(args.work / log, args.out / f'{name}--{log}')
            print(json.dumps({key: value for key, value in result.items() if key not in ('steps_seen',)}, ensure_ascii=False)[:3500], flush=True)
            print(f'   {time.time() - began:.0f} s', flush=True)
    finally:
        lab.close()


if __name__ == '__main__':
    main()
