"""Generate an install/remove pair offline. Workbench never executes nft or asks for root."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re

from . import corporate_bundle, device_bundle, personal, route_policy, vpn_core, vpn_distribution
from .secrets import Endpoint
from .vpn_exits import Source, VpnError, from_personal


def _endpoint(raw):
    """Admit only the exact byte format of the reviewed default-route export."""
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        proxy, = doc['proxies']
        resolver, = doc['dns']['nameserver']
        match = re.fullmatch(r'https://([0-9.]{7,15})/dns-query#Personal', resolver)
        if not match:
            raise ValueError
        endpoint = Endpoint('https', proxy['server'], proxy['port'], 4)
        entry = personal.Entry(endpoint, proxy.get('username'), proxy.get('password'))
        access = from_personal(entry, source=Source.OWNER_APPROVED)
        expected = vpn_core.default_route_document([access], match[1]).to_bytes()
        if hmac.compare_digest(expected, raw):
            return endpoint
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError, personal.PersonalError):
        pass
    raise VpnError('invalid_default_tun')


def _service_files(arch, uid, profile, rules):
    if arch not in ('arm64', 'amd64'):
        raise VpnError('invalid_target')
    core = next(iter(vpn_distribution._pins('linux-' + arch).values()))
    base = '/etc/proxy-workbench'
    binary = '/usr/local/libexec/proxy-workbench/mihomo'
    # No user-supplied paths, profile text, environment, commands or secrets in units.
    # The administrator installs the exact root-owned files in these fixed locations.
    pins = f"{core.sha256}  {binary}\n{hashlib.sha256(profile).hexdigest()}  {base}/personal-default-tun.yaml\n"
    guard_pins = ''.join(f"{hashlib.sha256(data).hexdigest()}  {base}/{name}\n"
                         for name, data in rules.items())
    guard = f"""[Unit]
Description=Proxy Workbench local output guard
Before=proxy-workbench-tun.service

[Service]
Type=oneshot
RemainAfterExit=yes
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ExecStartPre=/usr/bin/sha256sum --strict --status -c {base}/guard.sha256
ExecStart=/usr/sbin/nft -n -f {base}/enable.nft
ExecStop=/usr/bin/sha256sum --strict --status -c {base}/guard.sha256
ExecStop=/usr/sbin/nft -n -f {base}/remove.nft
"""
    service = f"""[Unit]
Description=Proxy Workbench personal TUN
Requires=proxy-workbench-guard.service
After=proxy-workbench-guard.service network.target
StartLimitIntervalSec=120
StartLimitBurst=5

[Service]
Type=exec
User={uid}
Group={uid}
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_RAW
DevicePolicy=closed
DeviceAllow=/dev/net/tun rw
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ProtectKernelModules=yes
RestrictSUIDSGID=yes
RuntimeDirectory=proxy-workbench-tun
RuntimeDirectoryMode=0700
WorkingDirectory=/run/proxy-workbench-tun
Environment=HOME=/run/proxy-workbench-tun
LimitCORE=0
ExecStartPre=/usr/bin/test ! -e /sys/class/net/pwbtun0
ExecStartPre=/usr/bin/sha256sum --strict --status -c {base}/core.sha256
ExecStartPre={binary} -t -d /run/proxy-workbench-tun -f {base}/personal-default-tun.yaml
ExecStart={binary} -d /run/proxy-workbench-tun -f {base}/personal-default-tun.yaml
ExecStartPost=/usr/bin/python3 -I -S -B {base}/ready.py
TimeoutStartSec=30
TimeoutStopSec=15
Restart=on-failure
RestartSec=1s
RestartSteps=3
RestartMaxDelaySec=8s
"""
    # A running process is insufficient. Mihomo can stay alive after failure to open /dev/net/tun.
    ready = b"""import json
import subprocess
import time

def routed(family, ip):
    try:
        completed = subprocess.run(['/usr/sbin/ip', '-j', family, 'route', 'get', ip],
                                   capture_output=True, check=True, timeout=1)
        route, = json.loads(completed.stdout)
        return isinstance(route, dict) and route.get('dev') == 'pwbtun0'
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return False

deadline = time.monotonic() + 10
while time.monotonic() < deadline:
    if routed('-4', '192.0.2.1') and routed('-6', '2001:db8::1'):
        raise SystemExit(0)
    time.sleep(0.2)
raise SystemExit('TUN routes unavailable')
"""
    return {'proxy-workbench-tun.service': service.encode('ascii'),
            'proxy-workbench-guard.service': guard.encode('ascii'),
            'core.sha256': pins.encode('ascii'), 'guard.sha256': guard_pins.encode('ascii'),
            'ready.py': ready}


def plan(profile, output, uid, *, confirm_owner, confirm=None, systemd=None):
    if confirm_owner is not True:
        raise VpnError('confirmation_required')
    if type(uid) is not int or not 1 <= uid < 2**32 - 1 or uid == 65534:
        raise VpnError('invalid_core_uid')
    source = corporate_bundle.local_path(profile)
    directory = corporate_bundle.local_path(output)
    if os.path.lexists(directory):
        raise VpnError('output_exists')
    parent = directory.parent.lstat()
    vpn_distribution._safe(parent, directory=True)
    raw = device_bundle._read(source, 65536)
    exit_ = _endpoint(raw)
    # Derive a stable table name from public routing inputs, never a password.
    tag = hashlib.sha256(f'{uid}/{exit_.authority}'.encode('ascii')).hexdigest()[:20]
    table = 'pwb_' + tag
    # Output policy only. Keep the table alive when the core or device exits.
    # No flush, no forwarding/NAT, no established-connection or direct DNS exception.
    rules = (
        f'create table inet {table}\n'
        f'add chain inet {table} output {{ type filter hook output priority 0; policy drop; }}\n'
        f'add rule inet {table} output oifname "lo" counter accept\n'
        f'add rule inet {table} output oifname "pwbtun0" counter accept\n'
        f'add rule inet {table} output meta skuid {uid} ip daddr {exit_.host} tcp dport {exit_.port} counter accept\n'
        f'add rule inet {table} output counter drop\n'
    ).encode('ascii')
    files = {'enable.nft': rules, 'remove.nft': f'delete table inet {table}\n'.encode('ascii')}
    if systemd is not None:
        files.update(_service_files(systemd, uid, raw, files))
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    review = dict(ok=True, scope='linux_local_output_all_users', applied=False, core_uid=uid,
                  table=table, sha256=hashes, blocks_other_uplinks=True, requires_local_console=True)
    if systemd is not None:
        review['systemd'] = systemd
    digest = hashlib.sha256(b'pwb-linux-guard-v1')
    for data in (os.fsencode(source), os.fsencode(directory), raw, *files.values()):
        digest.update(hashlib.sha256(data).digest())
    if confirm is None:
        return dict(review, written=False, confirmation=digest.hexdigest())
    if (type(confirm) is not str or not re.fullmatch('[a-f0-9]{64}', confirm)
            or not hmac.compare_digest(confirm, digest.hexdigest())):
        raise VpnError('plan_changed')

    def check():
        if not hmac.compare_digest(raw, device_bundle._read(source, 65536)):
            raise VpnError('plan_changed')

    device_bundle._publish(directory, parent, files, check)
    return dict(review, written=True)
