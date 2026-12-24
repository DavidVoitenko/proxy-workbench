"""Plan a personal proxy that uses a whole IPv6 prefix of the owner's Linux server.

`plan()` only returns text: the files, the installation script and its rollback.
Nothing here connects to the server or runs a command. `client_entry()` and
`client_node()` describe the finished proxy for this application.

Two ways a provider delivers a prefix:
routed   packets for the whole prefix already arrive at the server. One local
         route is enough.
on-link  the provider's router asks for every address by neighbour discovery.
         `ndppd` answers for a block without the gateway and the server's own
         address, so neither of them is taken over.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
import os
from pathlib import Path
import re
import secrets
import shlex
from urllib.parse import quote

from . import ipv6_prefix_server as server
from proxy_workbench.base import project_sign
from proxy_workbench.base.held import patiently
from proxy_workbench.unblock.nodes.model import Node, UnblockError, host as valid_host, port as valid_port


NAME = 'pwb-ipv6-prefix'
ACCOUNT = 'pwb-ipv6'
CONFIG = f'/etc/{NAME}'
PROGRAM = f'/usr/local/lib/{NAME}/server.py'
SERVICE = f'{NAME}.service'
NDP_SERVICE = f'{NAME}-ndp.service'
UNITS = '/etc/systemd/system'
SYSCTL = f'/etc/sysctl.d/60-{NAME}.conf'
NONLOCAL_BIND = '/proc/sys/net/ipv6/ip_nonlocal_bind'
CERTIFICATE, KEY = f'{CONFIG}/tls.crt', f'{CONFIG}/tls.key'
_END = 'PWB_END_OF_FILE'

SCHEMES = ('socks5h', 'socks5', 'http')
_INTERFACE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}')


@dataclass(frozen=True)
class File:
    """One file on the server."""

    path: str
    text: str = field(repr=False)
    mode: str = '0644'
    owner: str = 'root:root'


@dataclass(frozen=True)
class Plan:
    """Everything needed to install, use and remove the proxy. Holds the proxy password."""

    prefix: ipaddress.IPv6Network
    pool: ipaddress.IPv6Network         # Addresses the proxy really uses, a part of `prefix`.
    interface: str
    on_link: bool
    listen: tuple
    port: int
    user: str
    password: str = field(repr=False)
    mode: str
    ttl: int
    ipv4: str
    tls: bool
    warnings: tuple
    network: tuple                      # Commands that change the server's network.
    undo_network: tuple
    files: tuple = field(repr=False)
    install_script: str = field(repr=False)
    rollback_script: str = field(repr=False)

    def public(self):
        """Safe for the interface and reports. No login, password or file text."""
        return dict(prefix=str(self.prefix), pool=str(self.pool), interface=self.interface, on_link=self.on_link,
                    listen=list(self.listen), port=self.port, mode=self.mode, ttl=self.ttl, ipv4=self.ipv4,
                    tls=self.tls, warnings=list(self.warnings), network=list(self.network),
                    undo_network=list(self.undo_network), files=[item.path for item in self.files])


def _address(value, code):
    if value is None:
        return None
    try:
        return ipaddress.IPv6Address(str(value).partition('%')[0])
    except ValueError:
        raise UnblockError(code) from None


def _prefix(value):
    """The network and the server address when it was copied from `ip -6 address`."""
    try:
        given = ipaddress.IPv6Interface(str(value).strip())
    except ValueError:
        raise UnblockError('invalid_prefix') from None
    if not 16 <= given.network.prefixlen <= 112:
        raise UnblockError('invalid_prefix_length')
    if not server.public(given.network.network_address):
        raise UnblockError('prefix_not_public')
    return given.network, given.ip if given.ip != given.network.network_address else None


def _listen(value):
    rows = [value] if isinstance(value, str) else value
    if not isinstance(rows, (list, tuple)) or not 0 < len(rows) <= 8:
        raise UnblockError('invalid_listen')
    found = []
    for row in rows:
        try:
            address = ipaddress.ip_address(row if isinstance(row, str) else '')
        except ValueError:
            raise UnblockError('invalid_listen') from None
        # A zone such as %eth0 would also be read as a specifier by systemd.
        if address.is_multicast or address.is_link_local or getattr(address, 'ipv4_mapped', None):
            raise UnblockError('invalid_listen')
        found.append(str(address))
    return tuple(dict.fromkeys(found))


def free_block(prefix, reserved):
    """The largest and highest block of the prefix without the reserved addresses."""
    level = [prefix]
    while level and level[0].prefixlen <= 120:
        free = [block for block in level if not any(address in block for address in reserved)]
        if free:
            return free[-1]
        level = [half for block in level for half in block.subnets()]
    raise UnblockError('no_free_block')


def _ndppd(interface, pool):
    # `static` answers at once. The rule covers only the block that belongs to the proxy.
    return f"""# Proxy Workbench: answers neighbour discovery for the proxy's own addresses.
route-ttl 30000
proxy {interface} {{
  router yes
  timeout 500
  ttl 30000
  rule {pool} {{
    static
  }}
}}
"""


_NDP_UNIT = f"""[Unit]
Description=Neighbour discovery for the personal IPv6 prefix proxy (Proxy Workbench)
Wants=network-online.target
After=network-online.target
PartOf={SERVICE}

[Service]
ExecStart=/usr/sbin/ndppd -c {CONFIG}/ndppd.conf
Restart=always
RestartSec=2
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_RAW CAP_NET_ADMIN
RestrictAddressFamilies=AF_PACKET AF_INET6 AF_INET AF_NETLINK AF_UNIX
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ProtectKernelModules=yes
"""


def _unit(command, network, undo, *, on_link, low_port, files_limit):
    # Not Requires: a restart of ndppd after a crash would then end every connection and session.
    needs = f'Wants={NDP_SERVICE}\nAfter={NDP_SERVICE}\n' if on_link else ''
    capability = 'CAP_NET_BIND_SERVICE' if low_port else ''
    ambient = 'AmbientCapabilities=CAP_NET_BIND_SERVICE\n' if low_port else ''
    # `+` runs only the route command as root. The proxy itself has no capabilities.
    return f"""[Unit]
Description=Personal IPv6 prefix proxy (Proxy Workbench)
{project_sign.unit()}Wants=network-online.target
After=network-online.target
{needs}
[Service]
Type=notify
User={ACCOUNT}
Group={ACCOUNT}
ExecStartPre=+/sbin/{network}
ExecStart={command}
ExecStopPost=-+/sbin/{undo}
Restart=on-failure
RestartSec=3
TimeoutStopSec=10
UMask=0077
LimitCORE=0
LimitNOFILE={files_limit}
NoNewPrivileges=yes
CapabilityBoundingSet={capability}
{ambient}RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK AF_UNIX
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native

[Install]
WantedBy=multi-user.target
"""


def _program():
    try:
        return Path(server.__file__).with_name('ipv6_prefix_server.py').read_text(encoding='utf-8')
    except (OSError, TypeError, UnicodeError):
        raise UnblockError('server_file_missing') from None     # A frozen build without the data file.


_HEAD = """#!/bin/sh
# Proxy Workbench: {title}
# Read this file, then run it as root on your own Linux server.
set -eu
umask 077
if [ "$(uname -s)" != Linux ] || [ "$(id -u)" != 0 ]; then
  echo 'Run this script as root on the Linux server.' >&2
  exit 77
fi
"""

_PUT = """
put() {
  cat > "$1.new"
  chown "$3" "$1.new"
  chmod "$2" "$1.new"
  mv -f "$1.new" "$1"
}
"""


def _heredoc(item):
    if any(line == _END for line in item.text.split('\n')) or not item.text.endswith('\n'):
        raise UnblockError('invalid_field')
    return f"put {shlex.quote(item.path)} {item.mode} {item.owner} <<'{_END}'\n{item.text}{_END}\n"


# The kernel setting belongs to `nonlocal_bind` only. The first installation kept its old value.
_RESTORE_BIND = f"""if [ -s {CONFIG}/nonlocal_bind.before ]; then
  cat {CONFIG}/nonlocal_bind.before > {NONLOCAL_BIND}
fi
rm -f {SYSCTL} {CONFIG}/nonlocal_bind.before
"""

# ndppd turns this interface flag on and leaves it on when it is killed.
_RESTORE_MULTICAST = f"""if [ -s {CONFIG}/allmulticast.before ]; then
  read -r device state < {CONFIG}/allmulticast.before
  ip link set dev "$device" allmulticast "$state" 2>/dev/null || true
fi
rm -f {CONFIG}/allmulticast.before
"""


def _keep_multicast(interface):
    return f"""state=off
case $(ip link show dev {interface}) in *,ALLMULTI*) state=on ;; esac
echo {interface} "$state" > {CONFIG}/allmulticast.before
"""


def _foreign_gateway(pool):
    """Stop before ndppd would answer for the router, when the owner did not name it."""
    return f"""for router in $(ip -6 route show default | sed -n 's/.* via \\([0-9a-f:.]*\\) .*/\\1/p'); do
  /usr/bin/python3 -I -c 'import ipaddress, sys
sys.exit(ipaddress.ip_address(sys.argv[1]) in ipaddress.ip_network(sys.argv[2]))' "$router" {pool} || {{
    echo "The router $router is inside the block of the proxy. Make the plan again with this gateway." >&2
    exit 65
  }}
done
"""


def _install(interface, pool, files, *, on_link, tls, nonlocal_bind):
    # Exactly the programs the unit starts, not another copy from PATH.
    tools = ['/usr/bin/python3', '/sbin/ip', 'systemctl', 'useradd'] + (['openssl'] if tls else [])
    parts = [_HEAD.format(title='install the personal IPv6 prefix proxy'), f"""
for tool in {' '.join(tools)}; do
  command -v "$tool" >/dev/null || {{ echo "$tool is required." >&2; exit 69; }}
done
/usr/bin/python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' || {{
  echo '/usr/bin/python3 must be Python 3.8 or later.' >&2
  exit 69
}}
ip link show dev {shlex.quote(interface)} >/dev/null || exit 66
"""]
    if on_link:
        parts.append(_foreign_gateway(pool))
        parts.append("""if [ ! -x /usr/sbin/ndppd ] && command -v apt-get >/dev/null; then
  apt-get update -q </dev/null || true
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ndppd </dev/null
fi
[ -x /usr/sbin/ndppd ] || { echo 'Install ndppd first.' >&2; exit 69; }
""")
    parts.append(f"""
# The previous version removes its own route before the unit is replaced.
systemctl stop {SERVICE} {NDP_SERVICE} 2>/dev/null || true
id -u {ACCOUNT} >/dev/null 2>&1 || useradd --system --user-group --no-create-home --home-dir /nonexistent \\
  --shell /usr/sbin/nologin {ACCOUNT}
install -d -m 0755 -o root -g root {os.path.dirname(PROGRAM)}
install -d -m 0750 -o root -g {ACCOUNT} {CONFIG}
{_RESTORE_MULTICAST}{_keep_multicast(interface) if on_link else ''}{_PUT}""")
    parts.extend(_heredoc(item) for item in files)
    if not on_link:
        parts.append(f'rm -f {UNITS}/{NDP_SERVICE} {CONFIG}/ndppd.conf\n')
    if tls:
        parts.append(f"""if [ ! -s {CERTIFICATE} ] || [ ! -s {KEY} ]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj /CN=localhost \\
    -keyout {KEY} -out {CERTIFICATE} 2>/dev/null || {{ echo 'openssl did not make a certificate.' >&2; exit 1; }}
fi
chown root:{ACCOUNT} {KEY} {CERTIFICATE}
chmod 0640 {KEY} {CERTIFICATE}
""")
    if nonlocal_bind:
        parts.append(f"""[ -s {CONFIG}/nonlocal_bind.before ] || cat {NONLOCAL_BIND} > {CONFIG}/nonlocal_bind.before
sysctl -q -p {SYSCTL}
""")
    else:
        parts.append(_RESTORE_BIND)
    parts.append(f"""
systemctl daemon-reload
systemctl enable {SERVICE}
systemctl restart {SERVICE} || {{ journalctl --no-pager -n 20 -u {SERVICE} >&2; exit 1; }}
echo 'The proxy is running.'
""")
    if tls:
        parts.append(f'openssl x509 -in {CERTIFICATE} -noout -fingerprint -sha256\n')
    return ''.join(parts)


def _rollback(undo):
    """Idempotent. Covers every option, so it also removes an interrupted or older installation."""
    config = ' '.join(f'{CONFIG}/{name}' for name in ('auth', 'ndppd.conf', 'tls.key', 'tls.crt'))
    return _HEAD.format(title='remove the personal IPv6 prefix proxy') + f"""
systemctl disable --now {SERVICE} 2>/dev/null || true
systemctl stop {NDP_SERVICE} 2>/dev/null || true
{undo} 2>/dev/null || true
{_RESTORE_MULTICAST}{_RESTORE_BIND}rm -f {UNITS}/{SERVICE} {UNITS}/{NDP_SERVICE}
rm -f {config}
rm -f {CONFIG}/*.new {PROGRAM} {PROGRAM}.new
rmdir {CONFIG} {os.path.dirname(PROGRAM)} 2>/dev/null || true
systemctl daemon-reload
systemctl reset-failed {SERVICE} {NDP_SERVICE} 2>/dev/null || true
if id -u {ACCOUNT} >/dev/null 2>&1; then
  userdel {ACCOUNT}
fi
groupdel {ACCOUNT} 2>/dev/null || true
echo 'The proxy is removed. The ndppd package, if it was installed, stays.'
"""


def plan(prefix, interface, *, address=None, gateway=None, on_link=None, listen='127.0.0.1', port=1080,
         user='pwb', password=None, mode='random', rotate_size=16, ttl=600, ipv4='off', tls=False,
         nonlocal_bind=False, max_connections=256):
    """Files, installation and rollback for one server. Changes nothing itself.

    `prefix` may be the server's own address with a length, as `ip -6 address` prints it.
    `on_link` left as None means neighbour discovery for /64 and longer: harmless when the
    provider routes the prefix, necessary when it does not. `listen` stays on loopback, for
    an SSH tunnel, unless the owner names another address. `nonlocal_bind` is for other
    programs on the server that should use the prefix too; the proxy does not need it.
    """
    network, own = _prefix(prefix)
    if type(interface) is not str or not _INTERFACE.fullmatch(interface) or interface == 'lo':
        raise UnblockError('invalid_interface')
    address = _address(address, 'invalid_address') or own
    gateway = _address(gateway, 'invalid_gateway')
    listen, port = _listen(listen), valid_port(port)
    password = secrets.token_urlsafe(24) if password is None else password
    if not server.valid_user(user):
        raise UnblockError('invalid_user')
    if not server.valid_password(password):
        raise UnblockError('weak_password')
    if mode not in server.MODES or ipv4 not in server.IPV4:
        raise UnblockError('invalid_mode')
    for value, low, high in ((rotate_size, 1, 4096), (ttl, 0, server.MAX_TTL), (max_connections, 1, 10000)):
        if type(value) is not int or not low <= value <= high:
            raise UnblockError('invalid_limit')

    on_link = network.prefixlen >= 64 if on_link is None else bool(on_link)
    reserved = [item for item in (address, gateway) if item is not None and item in network]
    # On a shared link the block must also leave out the lowest addresses, where routers live.
    pool = free_block(network, reserved + [network.network_address]) if on_link else network

    route = f'ip -6 route replace local {pool} dev lo'
    undo = f'ip -6 route del local {pool} dev lo'
    options = ['--prefix', str(pool), '--auth-file', f'{CONFIG}/auth', '--mode', mode, '--ttl', str(ttl),
               '--ipv4', ipv4, '--max-connections', str(max_connections)]
    if mode == 'rotate':
        options += ['--rotate-size', str(rotate_size)]
    for row in listen:
        options += ['--listen', f'[{row}]:{port}' if ':' in row else f'{row}:{port}']
    for item in reserved:
        if item in pool:
            options += ['--exclude', str(item)]
    if tls:
        options += ['--tls-cert', CERTIFICATE, '--tls-key', KEY]
    command = shlex.join(['/usr/bin/python3', '-I', '-S', '-B', PROGRAM, *options])

    files = [File(PROGRAM, _program()),
             File(f'{CONFIG}/auth', f'{user}:{password}\n', '0640', f'root:{ACCOUNT}'),
             File(f'{UNITS}/{SERVICE}', _unit(command, route, undo, on_link=on_link, low_port=port < 1024,
                                              files_limit=max_connections * 4 + 256))]
    if on_link:
        files += [File(f'{CONFIG}/ndppd.conf', _ndppd(interface, pool)),
                  File(f'{UNITS}/{NDP_SERVICE}', _NDP_UNIT.replace('Wants=', project_sign.unit() + 'Wants=', 1))]
    changes, restore = [route], [undo]
    if nonlocal_bind:
        files.append(File(SYSCTL, 'net.ipv6.ip_nonlocal_bind = 1\n'))
        changes.append('sysctl -w net.ipv6.ip_nonlocal_bind=1')
        restore.append(f'cat {CONFIG}/nonlocal_bind.before > {NONLOCAL_BIND}')

    warnings = []
    if not all(ipaddress.ip_address(row).is_loopback for row in listen):
        warnings += ['open_firewall_port'] + ([] if tls else ['cleartext_password'])
    if on_link:
        warnings.append('own_link_prefix_only')     # Neighbours in a shared /64 would lose their addresses.
    if ipv4 == 'direct':
        warnings.append('server_ipv4_visible')
    install = _install(interface, pool, files, on_link=on_link, tls=tls, nonlocal_bind=nonlocal_bind)
    return Plan(network, pool, interface, on_link, listen, port, user, password, mode, ttl, ipv4, bool(tls),
                tuple(warnings), tuple(changes), tuple(restore), tuple(files), install, _rollback(undo))


def save(plan, folder):
    """Write `install.sh` and `rollback.sh` for the owner's eyes only. Returns both paths."""
    folder, result = Path(folder), []
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name, text in (('install.sh', plan.install_script), ('rollback.sh', plan.rollback_script)):
            path = folder / name
            temporary = folder / f'.{name}.{secrets.token_hex(6)}.new'
            try:
                handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
                with os.fdopen(handle, 'wb') as stream:
                    stream.write(text.encode('utf-8'))
                patiently(lambda: os.replace(temporary, path))
            finally:
                patiently(lambda: temporary.unlink(missing_ok=True))
            result.append(path)
    except OSError:
        raise UnblockError('save_failed') from None
    return tuple(result)


def _login(plan, session, ttl):
    try:
        return server.login(plan.user, session, ttl)
    except ValueError:
        raise UnblockError('invalid_session') from None


def client_entry(plan, address, *, port=None, scheme='socks5h', session=None, ttl=None):
    """One line for "My proxies". It contains the password.

    `address` and `port` are where this computer reaches the proxy: the server itself or
    the local end of an SSH tunnel. With `socks5h` and `http` the server resolves names,
    so a site is reached over IPv6 even when this computer has none. A TLS listener takes
    `https` and needs a trusted certificate; `client_node` can pin a self-signed one.
    """
    if scheme not in (('https',) if plan.tls else SCHEMES):
        raise UnblockError('invalid_scheme')
    address, port = valid_host(address), valid_port(plan.port if port is None else port)
    login = quote(_login(plan, session, ttl), safe='')
    where = f'[{address}]' if ':' in address else address
    return f"{scheme}://{login}:{quote(plan.password, safe='')}@{where}:{port}"


def client_node(plan, address, *, port=None, kind='socks5', session=None, ttl=None, fingerprint=None, name=''):
    """The same proxy as a node for a route profile. `fingerprint` is printed by the install script."""
    if kind not in ('socks5', 'http'):
        raise UnblockError('invalid_scheme')
    options = dict(type=kind, server=address, port=plan.port if port is None else port,
                   username=_login(plan, session, ttl), password=plan.password)
    if plan.tls:
        options['tls'] = True
        if fingerprint is not None:
            digest = str(fingerprint).rpartition('=')[2].strip().replace(':', '').lower()
            if not re.fullmatch(r'[0-9a-f]{64}', digest):
                raise UnblockError('invalid_fingerprint')
            options['fingerprint'] = digest
    return Node.build(options, name or f'IPv6 {plan.prefix}')
