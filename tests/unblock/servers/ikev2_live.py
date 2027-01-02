"""Real strongSwan peers on a disposable GitHub runner. No host network or host volumes."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from datetime import datetime, timezone
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from cryptography import x509

from proxy_workbench.unblock.servers import ikev2, ikev2_install
from proxy_workbench.unblock.sharing import ikev2_profile


SERVER = '192.0.2.10'
EXIT = '198.51.100.10'
DESTINATION = '198.51.100.20'
BASE = 'pwb-ikev2-base'
CLIENT = 'pwb-ikev2-peer'
GATEWAY = 'pwb-ikev2-gateway'


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def docker(*args, data=None, timeout=30, required=True):
    done = subprocess.run(['docker', *args], input=data, capture_output=True, timeout=timeout)
    if required and done.returncode:
        # Never echo VICI output, request bodies, passwords or credentials into CI logs.
        raise RuntimeError(f'docker {" ".join(args[:4])} exited with {done.returncode}')
    return done


def inside(name, *args, **options):
    return docker('exec', '-i', name, *args, **options)


def wait_for(predicate, reason, seconds=20):
    end = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() >= end:
            raise TimeoutError(reason)
        time.sleep(0.25)


def build(tag, recipe):
    subprocess.run(['docker', 'build', '-t', tag, '-'], input=recipe.encode(), timeout=240, check=True)


def setup(stack):
    build(BASE, """FROM debian:bookworm-slim
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    python3 nftables iptables iproute2 systemd systemd-sysv ca-certificates
ENV container=docker
""")
    build(CLIENT, f"""FROM {BASE}
RUN apt-get install -y --no-install-recommends {' '.join(ikev2.PACKAGES)}
""")
    for network, subnet in (('outside', '192.0.2.0/24'), ('origin', '198.51.100.0/24')):
        flags = ['--internal'] if network == 'origin' else []
        docker('network', 'create', *flags, '--subnet', subnet, network)
        stack.callback(docker, 'network', 'rm', network, required=False)
    # PID 1 needs a writable, private cgroup hierarchy for the real Debian systemd unit.
    docker('run', '-d', '--name', GATEWAY, '--network', 'outside', '--ip', SERVER,
           '--privileged', '--cgroupns=private', '--tmpfs', '/run', '--sysctl', 'net.ipv4.ip_forward=0',
           BASE, '/sbin/init')
    stack.callback(docker, 'rm', '-f', GATEWAY, required=False)
    docker('network', 'connect', '--ip', EXIT, 'origin', GATEWAY)
    wait_for(lambda: inside(GATEWAY, 'systemctl', 'is-active', 'basic.target', required=False).returncode == 0,
             'systemd did not start')
    # ufw and Docker leave a server in this state: nothing is forwarded without a rule in this chain.
    inside(GATEWAY, 'iptables', '-P', 'FORWARD', 'DROP')
    print('Debian systemd ready in a separate network namespace, forwarding refused like by ufw')
    fixture = Path(__file__).with_name('ikev2_origin.py').read_text(encoding='ascii')
    docker('run', '-d', '--name', 'echo', '--network', 'origin', '--ip', DESTINATION,
           BASE, 'python3', '-c', fixture, DESTINATION, EXIT)
    stack.callback(docker, 'rm', '-f', 'echo', required=False)
    wait_for(lambda: inside('echo', 'test', '-f', '/run/ready', required=False).returncode == 0,
             'DNS and TCP fixture unavailable')


def worker_command(access, folder, size):
    # Only replace the SSH transport. Keep production stdin framing, preview and rollback.
    return ['docker', 'exec', '-i', GATEWAY, '/usr/bin/python3', '-I', '-u', '-c',
            f'import sys;exec(sys.stdin.buffer.read({size}))']


def client_config(ike, *, x25519=False):
    ike_sa = ike['IKESecurityAssociationParameters']
    child_sa = ike['ChildSecurityAssociationParameters']
    group = {20: 'ecp384', 31: 'curve25519'}
    cipher = {'AES-256-GCM': 'aes256gcm16'}
    prf = {'SHA2-384': 'prfsha384'}
    proposal = '-'.join([cipher[ike_sa['EncryptionAlgorithm']], prf[ike_sa['IntegrityAlgorithm']],
                         group[ike_sa['DiffieHellmanGroup']]])
    esp = '-'.join([cipher[child_sa['EncryptionAlgorithm']], group[child_sa['DiffieHellmanGroup']]])
    if x25519:
        # Offer only the other group to exercise the server's second proposal on Linux.
        proposal = proposal.replace('ecp384', 'curve25519')
        esp = esp.replace('ecp384', 'curve25519')
    check(ike['EnablePFS'] == 1 and ike['ExtendedAuthEnabled'] == 1, 'profile must enable PFS and EAP')
    return f"""connections {{
  peer {{
    version = 2
    remote_addrs = {ike['RemoteAddress']}
    proposals = {proposal}
    vips = 0.0.0.0
    encap = yes
    local {{
      auth = eap-mschapv2
      id = {ike['LocalIdentifier']}
      eap_id = {ike['AuthName']}
    }}
    remote {{
      auth = pubkey
      id = {ike['RemoteIdentifier']}
    }}
    children {{
      vpn {{
        remote_ts = 0.0.0.0/0
        esp_proposals = {esp}
      }}
    }}
  }}
}}
secrets {{
  eap-device {{
    id = {ike['AuthName']}
    secret = "{ike['AuthPassword']}"
  }}
}}
""".encode()


def client(stack, plan, name, address, *, device=None, x25519=False):
    profile = ikev2_profile.build_profile(plan, device or name)
    ikev2_profile.validate_profile(profile)
    ca, vpn = plistlib.loads(profile)['PayloadContent']
    docker('run', '-d', '--name', name, '--network', 'outside', '--ip', address,
           '--cap-add', 'NET_ADMIN', CLIENT, 'sleep', 'infinity')
    stack.callback(docker, 'rm', '-f', name, required=False)
    for path, data in (
        ('/etc/swanctl/x509ca/profile.der', ca['PayloadContent']),
        ('/etc/swanctl/conf.d/profile.conf', client_config(vpn['IKEv2'], x25519=x25519)),
        ('/etc/strongswan.d/charon/resolve.conf', b'resolve {\n load = yes\n file = /run/profile.dns\n}\n'),
    ):
        inside(name, 'sh', '-ec', f'umask 077; cat > {path}', data=data)
    docker('exec', '-d', name, '/usr/sbin/charon-systemd')
    wait_for(lambda: inside(name, 'swanctl', '--stats', required=False).returncode == 0,
             'client VICI socket unavailable')
    inside(name, 'swanctl', '--load-all', '--noprompt')


def connect(name, group=b'ECP_384', *, revoked=False):
    done = inside(name, 'swanctl', '--initiate', '--child', 'vpn', '--timeout', '15', required=False)
    log = done.stdout + done.stderr
    if revoked:
        check(done.returncode and (b'AUTH_FAILED' in log or b'EAP_FAILURE' in log),
              'expected an explicit authentication failure')
        check(not inside(name, 'swanctl', '--list-sas').stdout.strip(), 'revoked device connected')
        return
    if done.returncode:
        stats = inside(GATEWAY, 'swanctl', '--stats').stdout
        print('EAP plugins', re.findall(rb'\beap-[a-z0-9-]+\b', stats))
        for reason in (b'AUTH_FAILED', b'EAP_FAILURE', b'NO_PROP', b'no trusted', b'no issuer',
                       b'not supported', b'not found', b'no shared key', b'giving up', b'timed out',
                       b'constraint check failed', b'failed to install', b'authentication of'):
            if reason in log:
                print('client event:', reason.decode())
        raise RuntimeError('IKEv2 initiation failed')
    sas = inside(name, 'swanctl', '--list-sas').stdout
    check(b'ESTABLISHED' in sas and b'INSTALLED' in sas, 'missing IKE or CHILD SA')
    check(b'AES_GCM_16-256/PRF_HMAC_SHA2_384/' + group in sas, 'unexpected negotiated IKE proposal')
    check(b'ESP' in sas and sas.count(b'AES_GCM_16-256') >= 2, 'unexpected negotiated ESP proposal')
    print(name, 'IKE and ESP established with AES-256-GCM, SHA-384 PRF and', group.decode())


def check_pfs(name, group=b'ECP_384'):
    # The first CHILD inherits IKE key material. Only a rekey exercises its own DH proposal.
    def installed_child():
        sas = inside(name, 'swanctl', '--list-sas').stdout
        return re.search(rb'vpn: #(\d+), [^\n]*INSTALLED[^\n]*', sas)

    before = installed_child()
    check(before is not None, 'no installed CHILD before rekey')
    inside(name, 'swanctl', '--rekey', '--child', 'vpn')

    def replaced():
        after = installed_child()
        return after and before.group(1) != after.group(1)

    wait_for(replaced, 'no new CHILD after rekey')
    check(b'AES_GCM_16-256/' + group in installed_child().group(), 'wrong ESP suite after rekey')
    print(name, 'rekeyed CHILD with PFS and', group.decode())


def hold_packages(seconds):
    # What unattended-upgrades does on a server that was rented a minute ago.
    docker('exec', '-d', GATEWAY, 'python3', '-c', f'''
import fcntl, time
with open("/var/lib/dpkg/lock-frontend", "w") as lock:
    fcntl.lockf(lock, fcntl.LOCK_EX)
    time.sleep({seconds})
''')
    time.sleep(1)


def restart_server():
    docker('restart', '--time', '5', GATEWAY, timeout=60)
    wait_for(lambda: inside(GATEWAY, 'systemctl', 'is-system-running', required=False).stdout.strip()
             in (b'running', b'degraded'), 'the server did not come back', 40)
    inside(GATEWAY, 'iptables', '-P', 'FORWARD', 'DROP')


def check_exit(name):
    # Docker bind-mounts resolv.conf, so let the resolve plugin write a regular file first.
    received = inside(name, 'cat', '/run/profile.dns').stdout.decode('ascii')
    check(re.findall(r'^nameserver\s+(\S+)', received, re.M) == [DESTINATION], 'wrong DNS from IKE')
    inside(name, 'sh', '-ec', 'cat /run/profile.dns > /etc/resolv.conf')
    probe = """
import socket
address = socket.getaddrinfo('exit.test.', 8080, socket.AF_INET, socket.SOCK_STREAM)[0][4]
with socket.create_connection(address, timeout=4) as connection:
    with connection.makefile() as response:
        print(address[0], connection.getsockname()[0], response.read(64))
"""
    target, source, seen = inside(name, 'python3', '-c', probe, timeout=16).stdout.decode().split()
    check(target == DESTINATION and seen == EXIT and source.startswith('10.66.0.'), 'wrong TCP or DNS path')
    print(name, 'received DNS, resolved exit.test and reached the private probe through VPN NAT')


async def exercise(stack):
    access = SimpleNamespace(server=SERVER, port=22, user='root', fingerprint='docker')
    plan = ikev2.create_plan(SERVER, dns=[DESTINATION], devices=('phone', 'tablet'),
                             now=int(time.time()) - 800 * 86400)
    review = await ikev2_install.preview(access, plan)
    check(set(review.packages) == set(ikev2.PACKAGES), 'need a fresh installation')
    check(any(row['action'] == 'enable_forwarding' for row in review.changes), 'expected forwarding off')
    hold_packages(15)
    result = await ikev2_install.install(access, plan, confirm=review.confirm)
    check(result['state'] == 'installed' and 'firewall_failed' not in result['warnings'], 'installation failed')
    state = await ikev2_install.status(access, plan)
    check(all(state[k] for k in ('active', 'installed', 'listening', 'current', 'firewall')), 'server status')
    check(not (await ikev2_install.preview(access, plan)).changes, 'installation was not idempotent')
    print('Installer, ports, firewall and repeat preview OK')
    check(ikev2.SERVICE.encode() in inside(GATEWAY, 'swanctl', '--list-conns').stdout, 'connection missing')
    client(stack, plan, 'phone', '192.0.2.21')
    connect('phone')
    check_exit('phone')
    check_pfs('phone')
    check_exit('phone')
    restart_server()
    state = await ikev2_install.status(access, plan)
    check(all(state[k] for k in ('active', 'listening', 'current', 'firewall')), 'server status after a restart')
    inside('phone', 'swanctl', '--terminate', '--force', '--ike', 'peer', '--timeout', '5', required=False)
    connect('phone')
    check_exit('phone')
    print('The server was restarted, the phone reached the probe again')
    client(stack, plan, 'tablet', '192.0.2.22')
    connect('tablet')
    check((await ikev2_install.status(access, plan))['active_sessions'] == 2, 'missing sessions')
    plan, device = ikev2.revoke_device(plan, 'phone')
    # A lost phone: it is out of reach and confirms nothing.
    docker('network', 'disconnect', 'outside', 'phone')
    started = time.monotonic()
    result = await ikev2_install.sync(access, plan, terminate=(device.username,))
    check(time.monotonic() - started < 30, 'revocation waited for the lost phone')
    docker('network', 'connect', '--ip', '192.0.2.21', 'outside', 'phone')
    inside('phone', 'swanctl', '--terminate', '--force', '--ike', 'peer', '--timeout', '5', required=False)
    check(len(result['terminated']) == 1, 'revocation did not terminate one session')
    check((await ikev2_install.status(access, plan))['active_sessions'] == 1, 'wrong remaining session count')
    check_exit('tablet')
    connect('phone', revoked=True)
    print('Revoked profile refused, second device still connected')

    renewed = ikev2.renew_certificate(plan)
    old, new = (x509.load_pem_x509_certificate(p.server_certificate.encode()) for p in (plan, renewed))
    now = datetime.now(timezone.utc)
    check(0 < (old.not_valid_after_utc - now).days < 30, 'expected a certificate near expiry')
    check(new.not_valid_before_utc <= now < new.not_valid_after_utc and
          800 < (new.not_valid_after_utc - now).days <= 825, 'renewed certificate lifetime')
    check(old.serial_number != new.serial_number and plan.ca_fingerprint == renewed.ca_fingerprint,
          'renewal must keep the original trust anchor')
    check(not (await ikev2_install.status(access, renewed))['current'], 'pending certificate reported as installed')
    inside('tablet', 'swanctl', '--terminate', '--ike', 'peer', '--timeout', '10')
    await ikev2_install.sync(access, renewed)
    check((await ikev2_install.status(access, renewed))['current'], 'wrong deployed certificate')
    check(not (await ikev2_install.status(access, plan))['current'], 'old certificate still reported as current')
    loaded = inside(GATEWAY, 'swanctl', '--list-certs', '--type', 'x509', '--pem').stdout
    check(renewed.server_certificate.encode().strip() in loaded and plan.server_certificate.encode().strip()
          not in loaded, 'server did not load the renewed certificate')
    connect('tablet')
    check_exit('tablet')
    print('Certificate renewed, status matches the new certificate, original profile reconnected')
    inside('tablet', 'swanctl', '--terminate', '--ike', 'peer', '--timeout', '10')
    client(stack, plan, 'alternative', '192.0.2.23', device='tablet', x25519=True)
    connect('alternative', b'CURVE_25519')
    check_pfs('alternative', b'CURVE_25519')
    check_exit('alternative')

    check((await ikev2_install.uninstall(access))['state'] == 'removed', 'removal')
    state = await ikev2_install.status(access, renewed)
    check(not any(state[k] for k in ('installed', 'active', 'listening', 'cert_present')), 'incomplete removal')
    check(inside(GATEWAY, 'cat', '/proc/sys/net/ipv4/ip_forward').stdout.strip() == b'0', 'forwarding left enabled')
    check(ikev2.TABLE.encode() not in inside(GATEWAY, 'nft', 'list', 'tables').stdout, 'firewall rules left')
    print('Service, certificate, forwarding and NAT removed')


def main():
    if (sys.platform != 'linux' or os.environ.get('GITHUB_ACTIONS') != 'true'
            or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'
            or os.environ.get('GITHUB_REF') != 'refs/heads/ci/ikev2live'):
        raise SystemExit('Only for the disposable GitHub IKEv2 workflow')
    with ExitStack() as stack, patch.object(ikev2_install.base_install, '_command', worker_command):
        setup(stack)
        asyncio.run(exercise(stack))


if __name__ == '__main__':
    main()
