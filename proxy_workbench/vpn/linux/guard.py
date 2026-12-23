"""Generate an install/remove pair offline. Workbench never executes nft or asks for root."""
from __future__ import annotations

import hashlib
import hmac
import os
import re

from proxy_workbench.base import local_files as corporate_bundle
from ..devices import bundle as device_bundle
from .. import distribution as vpn_distribution
from ..exits import VpnError


def _endpoint(raw, *, ipv6_tcp=False):
    from ..clients.profile_review import approved_default
    access, _ = approved_default(raw, target='linux', ipv6_tcp=ipv6_tcp)
    return access.entry.endpoint


# Ordering alone lets a network manager start after a failed firewall job.
# Enabling the guard also makes these managers require its successful start.
_MANAGERS = 'systemd-networkd.service NetworkManager.service networking.service'


SYSTEMD_ARCHES = ('arm64', 'amd64', 'amd64-compatible')
SERVICE_BINARY = '/usr/local/libexec/proxy-workbench/mihomo'


def core_pin(arch):
    if arch not in SYSTEMD_ARCHES:
        raise VpnError('invalid_target')
    target = 'linux-' + arch
    pin = next(iter(vpn_distribution._pins(target).values()))
    if pin.target != target:
        raise VpnError('invalid_manifest')
    return pin


def _service_files(core, uid, profile, rules, *, always_on, home=None, resume=False, pause_on_portal=False):
    base = '/etc/proxy-workbench'
    binary = SERVICE_BINARY
    # No user-supplied paths, profile text, environment, commands or secrets in units.
    # The administrator installs the exact root-owned files in these fixed locations.
    pins = f"{core.sha256}  {binary}\n{hashlib.sha256(profile).hexdigest()}  {base}/personal-default-tun.yaml\n"
    guard_pins = ''.join(f"{hashlib.sha256(data).hexdigest()}  {base}/{name}\n"
                         for name, data in rules.items())
    early = f"""DefaultDependencies=no
After=local-fs.target systemd-modules-load.service nftables.service
Wants=network-pre.target
Before=network-pre.target
Before={_MANAGERS}
""" if always_on else ''
    guard = f"""[Unit]
Description=Proxy Workbench local output guard
Before=proxy-workbench-tun.service
{early}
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
    if always_on:
        guard += f"""
[Install]
WantedBy=multi-user.target
RequiredBy={_MANAGERS}
"""
    command = f'{binary} -d /run/proxy-workbench-tun -f {base}/personal-default-tun.yaml'
    restart = """Restart=on-failure
RestartSec=1s
RestartSteps=3
RestartMaxDelaySec=8s"""
    if resume:
        command = f'/usr/bin/python3 -I -S -B {base}/resume.py'
        # An automatic systemd restart would discard the supervisor's
        # invocation binding, outage deadline and retry budget.
        restart = 'Restart=no\nNotifyAccess=main'
    # Reject a different build's checklist even if someone also copied its matching binary.
    architecture = variant_check = ''
    if core.target == 'linux-amd64-compatible':
        architecture = 'AssertArchitecture=x86-64\n'
        variant_check = f'ExecStartPre=/usr/bin/grep -Fxq "{core.sha256}  {binary}" {base}/core.sha256\n'
    service = f"""[Unit]
Description=Proxy Workbench personal TUN
{architecture}Requires=proxy-workbench-guard.service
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
{variant_check}ExecStartPre=/usr/bin/sha256sum --strict --status -c {base}/core.sha256
ExecStartPre={binary} -t -d /run/proxy-workbench-tun -f {base}/personal-default-tun.yaml
ExecStart={command}
ExecStartPost=/usr/bin/python3 -I -S -B {base}/ready.py
ExecStartPost=-/usr/bin/echo PWB1 ready
ExecStopPost=-/usr/bin/echo PWB1 stopped ${{SERVICE_RESULT}} ${{EXIT_CODE}} ${{EXIT_STATUS}}
TimeoutStartSec=30
TimeoutStopSec=15
{restart}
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
    files = {'proxy-workbench-tun.service': service.encode('ascii'),
            'proxy-workbench-guard.service': guard.encode('ascii'),
            'core.sha256': pins.encode('ascii'), 'guard.sha256': guard_pins.encode('ascii'),
            'ready.py': ready}

    if resume:
        from . import resume as vpn_linux_resume
        files['resume.py'] = vpn_linux_resume.render(rules, home=home, pause_on_portal=pause_on_portal)
        for name in ('ready.py', 'resume.py'):
            digest = hashlib.sha256(files[name]).hexdigest()
            files['core.sha256'] += f"{digest}  {base}/{name}\n".encode('ascii')

    if home is not None:
        link, gateway, peers = home
        # The LAN grant belongs to the reviewed service pair. Keep the
        # forwarding drop chain installed even if the TUN disappears.
        service = service.replace('[Unit]\n', '[Unit]\nWants=proxy-workbench-home.service\n', 1)
        guard = guard.replace('ExecStop=/usr/sbin/nft', (
            f'ExecStop=/usr/bin/grep -qx 0 /proc/sys/net/ipv4/conf/{link}/forwarding\n'
            'ExecStop=/usr/sbin/nft'))
        files['proxy-workbench-tun.service'] = service.encode('ascii')
        files['proxy-workbench-guard.service'] = guard.encode('ascii')
        files['proxy-workbench-home.service'] = f"""[Unit]
Description=Forward the approved dedicated LAN to the personal TUN
BindsTo=proxy-workbench-tun.service proxy-workbench-guard.service
PartOf=proxy-workbench-tun.service
After=proxy-workbench-tun.service proxy-workbench-guard.service

[Service]
Type=oneshot
RemainAfterExit=yes
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ExecStartPre=/usr/bin/grep -qx 0 /proc/sys/net/ipv4/ip_forward
ExecStartPre=/usr/bin/grep -qx 0 /proc/sys/net/ipv4/conf/{link}/forwarding
ExecStartPre=/usr/bin/sha256sum --strict --status -c {base}/home.sha256
ExecStart=/usr/bin/python3 -I -S -B {base}/home-ready.py start
ExecStop=/usr/bin/sha256sum --strict --status -c {base}/home.sha256
ExecStop=/usr/bin/python3 -I -S -B {base}/home-ready.py stop
TimeoutStartSec=15
TimeoutStopSec=10
""".encode('ascii')
        from . import firewall as vpn_linux_firewall
        table, lines = vpn_linux_firewall._approved_rules(
            rules['enable.nft'].decode('ascii'), rules['remove.nft'].decode('ascii'))
        expected = hashlib.sha256('\n'.join(lines).encode('ascii')).hexdigest()
        files['home-ready.py'] = f"""import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

link = {link!r}
gateway = {gateway!r}
lan_flag = Path('/proc/sys/net/ipv4/conf') / link / 'forwarding'
tun_flag = Path('/proc/sys/net/ipv4/conf/pwbtun0/forwarding')
def set_flag(path, value):
    path.write_text(value)
    if path.read_text().strip() != value:
        raise SystemExit('Forwarding state unknown')

if sys.argv[1:] == ['stop']:
    for path in (lan_flag, tun_flag):
        if path.exists():
            set_flag(path, '0')
    raise SystemExit(0)
if sys.argv[1:] != ['start'] or Path('/proc/sys/net/ipv4/ip_forward').read_text().strip() != '0':
    raise SystemExit('Expected a dedicated gateway with global forwarding off')

def query(*args):
    output = subprocess.check_output(['/usr/sbin/ip', '-j', *args], timeout=2)
    row, = json.loads(output)
    return row

lan = query('addr', 'show', 'dev', link)
if 'UP' not in lan['flags'] or 'LOOPBACK' in lan['flags'] or lan.get('link_type') != 'ether':
    raise SystemExit('Dedicated Ethernet link required')
local, = [item for item in lan['addr_info'] if item['family'] == 'inet']
if local['local'] + '/' + str(local['prefixlen']) != gateway:
    raise SystemExit('Gateway address changed')
for client in {tuple(ip for ip, _ in peers)!r}:
    route = query('-4', 'route', 'get', client)
    if route.get('dev') != link or 'gateway' in route:
        raise SystemExit('Unexpected return path')
raw = subprocess.check_output(['/usr/sbin/nft', '-n', 'list', 'table', 'inet', {table!r}], timeout=3).decode('ascii')
lines = [re.sub(r'counter packets [0-9]+ bytes [0-9]+ ', 'counter ', line.strip())
         for line in raw.splitlines() if line.strip()]
if hashlib.sha256('\\n'.join(lines).encode('ascii')).hexdigest() != {expected!r}:
    raise SystemExit('Forwarding guard changed')
if any(p.read_text().strip() != '0' for p in (lan_flag, tun_flag)):
    raise SystemExit('Existing forwarding setting')
try:
    set_flag(tun_flag, '1')
    set_flag(lan_flag, '1')
except BaseException:
    for path in (lan_flag, tun_flag):
        if path.exists():
            set_flag(path, '0')
    raise
""".encode('ascii')
        if resume:
            from . import home_resume as vpn_linux_home_resume
            files['home-ready.py'] = vpn_linux_home_resume.lock_start_stop(files['home-ready.py'])
        digest = hashlib.sha256(files['home-ready.py']).hexdigest()
        files['home.sha256'] = f"{digest}  {base}/home-ready.py\n".encode('ascii')
    return files


def plan(profile, output, uid, *, confirm_owner, confirm=None, systemd=None,
         always_on=False, confirm_network_loss=False, home_link=None,
         home_address=None, home_clients=None, confirm_home=False,
         resume_on_network_change=False, confirm_resume=False, confirm_home_resume=False,
         pause_on_portal=False, confirm_ipv6=False):
    if confirm_owner is not True:
        raise VpnError('confirmation_required')
    if type(confirm_ipv6) is not bool or confirm_ipv6 and confirm_home:
        raise VpnError('invalid_arguments')
    if type(always_on) is not bool or (always_on and systemd is None):
        raise VpnError('invalid_arguments')
    if always_on and confirm_network_loss is not True:
        raise VpnError('network_loss_confirmation_required')
    if not always_on and confirm_network_loss is not False:
        raise VpnError('invalid_arguments')
    if type(uid) is not int or not 1 <= uid < 2**32 - 1 or uid == 65534:
        raise VpnError('invalid_core_uid')
    home = None
    if any(v is not None for v in (home_link, home_address, home_clients)) or confirm_home is not False:
        from . import firewall
        if not always_on or confirm_home is not True:
            raise VpnError('home_confirmation_required')
        try:
            home = firewall.home_selection(home_link, home_address, home_clients)
        except (ValueError, TypeError):
            raise VpnError('invalid_home_selection') from None
    if type(resume_on_network_change) is not bool or type(confirm_resume) is not bool:
        raise VpnError('invalid_arguments')
    if type(pause_on_portal) is not bool or (pause_on_portal and (not resume_on_network_change or home)):
        raise VpnError('invalid_arguments')
    if resume_on_network_change and not confirm_resume:
        raise VpnError('resume_confirmation_required')
    if confirm_resume and (not resume_on_network_change or systemd is None):
        raise VpnError('invalid_arguments')
    if confirm_home_resume is not (home is not None and resume_on_network_change):
        raise VpnError('invalid_arguments')
    source = corporate_bundle.local_path(profile)
    directory = corporate_bundle.local_path(output)
    if os.path.lexists(directory):
        raise VpnError('output_exists')
    parent = directory.parent.lstat()
    vpn_distribution._safe(parent, directory=True)
    raw = device_bundle._read(source, 65536)
    exit_ = _endpoint(raw, ipv6_tcp=confirm_ipv6)
    # Derive a stable table name from public routing inputs, never a password.
    tag = hashlib.sha256(f'{uid}/{exit_.authority}'.encode('ascii')).hexdigest()[:20]
    table = 'pwb_' + tag
    # Output policy only. Keep the table alive when the core or device exits.
    # No flush, NAT, established-connection or direct DNS exception. Forwarding is opt-in.
    rules = (
        f'create table inet {table}\n'
        f'add chain inet {table} output {{ type filter hook output priority 0; policy drop; }}\n'
        f'add rule inet {table} output oifname "lo" counter accept\n'
        f'add rule inet {table} output oifname "pwbtun0" counter accept\n'
        f'add rule inet {table} output meta skuid {uid} ip daddr {exit_.host} tcp dport {exit_.port} counter accept\n'
        f'add rule inet {table} output counter drop\n'
    ).encode('ascii')
    if home is not None:
        commands, _ = firewall.home_rules(table, home)
        rules += commands.encode('ascii')
    files = {'enable.nft': rules, 'remove.nft': f'delete table inet {table}\n'.encode('ascii')}
    if systemd is not None:
        core = core_pin(systemd)
        files.update(_service_files(core, uid, raw, files, always_on=always_on, home=home,
                                    resume=resume_on_network_change, pause_on_portal=pause_on_portal))
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    review = dict(ok=True, scope='linux_local_output_all_users', applied=False, core_uid=uid,
                  table=table, sha256=hashes, blocks_other_uplinks=True, requires_local_console=True)
    if confirm_ipv6:
        review.update(ipv6_tcp='via_approved_https', direct_ipv6=False, udp='blocked_except_intercepted_dns')
    if systemd is not None:
        review['systemd'] = systemd
        if systemd == 'amd64-compatible':
            review['service_binary'] = dict(platform='linux-amd64', cpu='compatible', version=core.version,
                                            archive=core.archive, archive_sha256=core.archive_sha256,
                                            size=core.size, sha256=core.sha256)
    if always_on:
        review.update(always_on=True, core_autostart=False, network_managers=_MANAGERS.split(),
                      warning='Enabling this guard can disconnect all users and block network access on every boot.')
    if home is not None:
        review.update(scope='linux_home_gateway', devices=len(home[2]), gateway=home[1],
                      link=home[0], forwarding='ipv4_tcp_dns_only', other_forwarding='blocked',
                      warning='Dedicated LAN only. Installing this guard can disconnect all users and other routers.')
    if resume_on_network_change:
        review.update(resume_on_network_change=True, core_autostart=False, recovery_attempts=3,
                      recovery_window_seconds=120,
                      recovery_warning='Allow the running service to reconnect after sleep or an uplink change under the same guard.')
    if pause_on_portal:
        review.update(pause_on_portal=True, portal_source='NetworkManager', portal_direct_access=False,
                      portal_warning='The firewall can block connectivity checks. Without a full cached result '
                                     'the tunnel will stay closed and recovery can expire.')
    if confirm_home_resume:
        review.update(home_resume=True, same_uplink_only=True,
                      recovery_warning='Allow the running service to restore active sharing on the same LAN and uplink only.')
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
