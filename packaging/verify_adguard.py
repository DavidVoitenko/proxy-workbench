"""Opt-in local AdGuard Home acceptance using a pre-downloaded, pinned release."""
import argparse
from contextlib import contextmanager, redirect_stdout
import hashlib
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.network.dns import lab as dns_lab
from proxy_workbench.__main__ import main
from tests.support.offline_guard import offline_network


# AdguardTeam/AdGuardHome v1.0.2 checksums.txt, AdGuardHome_darwin_arm64.zip.
PIN = 'f812cfa792abbefbd66aca1296e3b971afe6e980e0628bc89a5b046d41e9ca8b'
HOST = '127.0.0.1'
RECORD = {'A': ['127.0.0.7'], 'AAAA': ['::1']}
RULES_PATH = 'data/userfilters/workbench.txt'
NAMES = ('ads', 'pixel.ads', 'deep.pixel.ads', 'exact', 'child.exact', 'next', 'otherads')
PROFILE = """(version 1)
(allow default)
(deny network*)
(allow network-bind (local ip "localhost:*"))
(allow network-inbound (local ip "localhost:*"))
(allow network-outbound (remote ip "localhost:{upstream}"))
(deny file-write*)
(allow file-write* (subpath (param "LAB")) (literal "/dev/null"))
"""


def unpack(archive, directory):
    with archive.open('rb') as stream:
        raw = stream.read(15_000_001)
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError('archive_mismatch')
    binary = directory / 'AdGuardHome'
    with ZipFile(io.BytesIO(raw)) as release, binary.open('xb') as target:
        target.write(release.read('AdGuardHome/AdGuardHome'))
    binary.chmod(0o700)
    return binary


def export(directory, revision):
    def cli(*args):
        with redirect_stdout(io.StringIO()) as output:
            if main(['domain-blocklist', *map(str, args)]):
                raise ValueError('cli_failed')
        return json.loads(output.getvalue())

    source = directory / f'{revision}.txt'
    snapshot = directory / f'{revision}.json'
    result = directory / f'{revision}.export'
    source.write_text('||ads.lab.test^\nexact.lab.test\nnext.lab.test\n', encoding='ascii')
    cli('compile', source, '--strict', '--except-name', f'{revision}.lab.test', '--output', snapshot)
    report = cli('dns-export', '--list', snapshot, '--confirm-sha256',
                 hashlib.sha256(snapshot.read_bytes()).hexdigest(), '--output', result)
    raw = result.read_bytes()
    if hashlib.sha256(raw).hexdigest() != report['sha256']:
        raise ValueError('export_mismatch')
    return result, report['sha256']


@contextmanager
def serve(directory, binary, upstream):
    address = f'{HOST}:{upstream}'
    with socket.socket() as http, socket.socket() as dns, socket.socket(type=socket.SOCK_DGRAM) as udp:
        http.bind((HOST, 0))
        dns.bind((HOST, 0))
        udp.bind(dns.getsockname())
        web_port, dns_port = http.getsockname()[1], dns.getsockname()[1]
        config = dict(schema_version=35, log=dict(enabled=True), http=dict(address=f'{HOST}:{web_port}'),
                      dns=dict(bind_hosts=[HOST], port=dns_port, ratelimit=0, cache_enabled=False,
                               upstream_dns=[address], bootstrap_dns=[address], fallback_dns=[],
                               use_private_ptr_resolvers=False, local_ptr_upstreams=[address],
                               use_hosts_file=False),
                      clients=dict(runtime_sources=dict(rdns=False, arp=False, dhcp=False, hosts=False)),
                      filtering=dict(protection_enabled=True, filtering_enabled=True,
                                     safe_fs_patterns=[str(directory / RULES_PATH)],
                                     blocking_mode='nxdomain', filters_update_interval=0),
                      filters=[], whitelist_filters=[], user_rules=[])
        path = directory / 'AdGuardHome.yaml'
        path.write_text(json.dumps(config), encoding='ascii')
    command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory),
               '-p', PROFILE.format(upstream=upstream), binary, '-c', path, '-w', directory,
               '--no-check-update']
    with subprocess.Popen(command, cwd=directory, env={'HOME': str(directory), 'TMPDIR': str(directory)},
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          umask=0o077) as child:
        try:
            deadline = time.monotonic() + 10
            while child.poll() is None and time.monotonic() < deadline:
                ports = subprocess.run(['/usr/sbin/lsof', '-nP', '-a', '-p', str(child.pid), '-iTCP', '-sTCP:LISTEN', '-Fn'],
                                       capture_output=True, timeout=2).stdout.splitlines()
                if all(f'n{HOST}:{port}'.encode() in ports for port in (web_port, dns_port)):
                    yield web_port, dns_port
                    return
                time.sleep(0.1)
            raise RuntimeError('adguard_start_failed')
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    child.kill()


def post(port, endpoint, payload):
    conn = HTTPConnection(HOST, port, timeout=5)
    try:
        conn.request('POST', '/control/filtering/' + endpoint, json.dumps(payload),
                     {'Content-Type': 'application/json'})
        response = conn.getresponse()
        data = response.read(1024)
        if response.status != 200:
            raise RuntimeError((endpoint, response.status, data))
    finally:
        conn.close()


def probe(port, blocked):
    cases = []
    for label in NAMES:
        for kind, addresses in RECORD.items():
            expectation = dict(rcode='NXDOMAIN') if label in blocked else dict(addresses=addresses)
            cases.append(dict(name=label + '.lab.test', type=kind, **expectation))
    # TCP clients let the sandbox restrict outbound UDP to the upstream fixture alone.
    report = dns_lab.run_lab(f'{HOST}:{port}', dict(version=1, cases=cases), qps=50, transport='tcp')
    if report['verdict'] != 'pass':
        raise RuntimeError([row for row in report['cases'] if not row['matched']])
    return report['summary']['matched']


def verify_import(directory, digest):
    # Check the server's own copy, independently of both its API status and the source.
    copies = list((directory / 'data/filters').glob('*.txt'))
    if len(copies) != 1 or hashlib.sha256(copies[0].read_bytes()).hexdigest() != digest:
        raise RuntimeError('import_mismatch')


def run(archive):
    if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').exists():
        raise RuntimeError('sandbox_unavailable')
    with offline_network() as problems, tempfile.TemporaryDirectory() as root:
        directory = Path(root).resolve() / 'lab'
        directory.mkdir(mode=0o700)
        binary = unpack(archive, directory)
        records = {name + '.lab.test': RECORD for name in NAMES}
        first, initial_digest = export(directory, 'next')
        update, updated_digest = export(directory, 'ads')
        rules = directory / RULES_PATH
        rules.parent.mkdir(parents=True)
        first.replace(rules)
        with dns_lab.LoopbackZone(records) as upstream, serve(directory, binary, upstream.port) as (web, dns):
            baseline = probe(dns, set())
            post(web, 'add_url', dict(name='Workbench', url=str(rules), whitelist=False))
            verify_import(directory, initial_digest)
            initial = probe(dns, {'ads', 'pixel.ads', 'deep.pixel.ads', 'exact'})
            update.replace(rules)
            post(web, 'refresh', dict(whitelist=False, force=True))
            verify_import(directory, updated_digest)
            refreshed = probe(dns, {'pixel.ads', 'deep.pixel.ads', 'exact', 'next'})
        # Both imported revisions block four names for both address families.
        if sum(upstream.queries.values()) != baseline + 2 * (len(NAMES) - 4) * len(RECORD):
            raise RuntimeError('unexpected_upstream_count')
        if problems:
            raise RuntimeError('off_loopback')
        return dict(version='v1.0.2', imported_sha256=[initial_digest, updated_digest],
                    baseline=baseline, initial=initial, refreshed=refreshed, upstream=upstream.queries)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    print(json.dumps(run(parser.parse_args().archive)))
