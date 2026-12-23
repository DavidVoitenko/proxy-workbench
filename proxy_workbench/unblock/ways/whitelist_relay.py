"""Two hops for a network that opens only approved addresses.

The entry is a server the person rents inside the country, at a provider whose
subnets are approved. The exit is their server abroad. Three ways to join them:

reality  The entry runs VLESS with Reality under an approved name and may dial only
         the exit. The client keeps both nodes and dials the exit through the
         entry (`dialer-proxy`), so the entry never sees names, traffic or keys.
mihomo   The entry copies TCP or UDP to the exit with Mihomo `tunnels`. The client
         has one node: the exit at the address of the entry. It suits a phone and
         a link. The network then sees the TLS name of the exit.
dnat     The same with two nftables rules and no program at all. IPv4 only.

Everything here is pure. `render` gives the files and `commands` the steps for the
entry; running them is up to the person or the caller.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
import json
import shlex

from proxy_workbench.vpn import distribution as vpn_distribution
from ..servers import server as _server
from ..nodes.model import Node, UnblockError, host as _host, port as _port
from .whitelist import Lists, Scan, address_evidence, name_evidence, networks, with_name


MODES = ('reality', 'mihomo', 'dnat')
ARCHITECTURES = ('amd64', 'arm64')

SERVICE = 'proxy-workbench-relay'
ACCOUNT = 'pwb-relay'
FOLDER = f'/etc/{SERVICE}'
CONFIG = f'{FOLDER}/config.yaml'
RULES = f'{FOLDER}/relay.nft'
LIMITS = f'{FOLDER}/limits.nft'
CHECKSUM = f'{FOLDER}/core.sha256'
PROGRAMS = f'/usr/local/lib/{SERVICE}'
STATE = f'/var/lib/{SERVICE}'
UNIT = f'/etc/systemd/system/{SERVICE}.service'
STAGING = f'/root/{SERVICE}'
TABLE = SERVICE.replace('-', '_')

_CORE_UNIT = f'''[Unit]
Description=Proxy Workbench relay
After=network-online.target nss-lookup.target nftables.service
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User={ACCOUNT}
Group={ACCOUNT}
StateDirectory={SERVICE}
StateDirectoryMode=0700
UMask=0077
%LIMITS%ExecStart=%CORE% -d {STATE} -f {CONFIG}
Restart=always
RestartSec=3
LimitNOFILE=1048576
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
ProtectClock=yes
ProtectControlGroups=yes
ProtectKernelLogs=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
PrivateDevices=yes
PrivateTmp=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK AF_UNIX
SystemCallArchitectures=native

[Install]
WantedBy=multi-user.target
'''

# The account exists before the rules name it, and without them the core does not start.
_LIMITS_LINES = f'''ExecStartPre=+/usr/sbin/nft -f {LIMITS}
ExecStopPost=-+/usr/sbin/nft delete table inet {TABLE}
'''

# Debian's nftables.service begins with `flush ruleset`, so these rules load after it.
_RULES_UNIT = f'''[Unit]
Description=Proxy Workbench relay rules
After=network-pre.target nftables.service ufw.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStartPre=/usr/sbin/sysctl -w net.ipv4.ip_forward=1
ExecStart=/usr/sbin/nft -f {RULES}
ExecStop=-/usr/sbin/nft delete table ip {TABLE}
CapabilityBoundingSet=CAP_NET_ADMIN
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
'''


@dataclass(frozen=True)
class RelayPlan:
    """The chosen join. Holds the keys of the entry and of the exit: store it as a secret."""

    mode: str
    address: str
    port: int
    exit: Node
    entry: _server.Plan | None = field(default=None, repr=False)
    warnings: tuple = ()

    @property
    def networks(self):
        """What the exit needs: 'tcp', 'udp' or both."""
        return networks(self.exit)

    @property
    def name(self):
        """The TLS name that the network of the client sees, None when there is none."""
        if self.entry:
            return self.entry.cover
        return None if self.exit.security == 'none' else through(self.exit, self.address, self.port).sni

    @property
    def open_ports(self):
        """What the entry listens on, as (protocol, port)."""
        return tuple((item, self.port) for item in (('tcp',) if self.mode == 'reality' else self.networks))

    def public(self):
        return dict(mode=self.mode, address=self.address, port=self.port, exit=self.exit.public(),
                    name=self.name,
                    open_ports=[f'{number}/{item}' for item, number in self.open_ports],
                    warnings=list(self.warnings))

    def to_dict(self):
        return dict(schema=1, mode=self.mode, address=self.address, port=self.port, warnings=list(self.warnings),
                    exit=dict(name=self.exit.name, source=self.exit.source, options=self.exit.outbound()),
                    entry=self.entry.to_dict() if self.entry else None)

    @classmethod
    def from_dict(cls, value):
        try:
            row = value['exit']
            options = {key: item for key, item in row['options'].items() if key != 'name'}
            exit_node = Node.build(options, row['name'], row['source'])
            entry = _server.Plan.from_dict(value['entry']) if value['entry'] else None
            plan = cls(value['mode'], _host(value['address']), _port(value['port']), exit_node, entry,
                       tuple(str(item) for item in value['warnings']))
            if (value['schema'] != 1 or (plan.mode == 'reality') != (entry is not None)
                    or entry and (entry.address, entry.port) != (plan.address, plan.port)):
                raise ValueError
            _check(plan.mode, plan.address, exit_node)
            return plan
        except (KeyError, TypeError, ValueError, AttributeError, UnblockError):
            raise UnblockError('invalid_plan') from None


@dataclass(frozen=True)
class File:
    """One file for the entry. `data` may hold keys: send it as a file, never as an argument."""

    name: str                           # in the staging folder
    path: str                           # its place on the server
    mode: str
    group: str
    data: bytes = field(repr=False)


@dataclass(frozen=True)
class Step:
    """One command for root on the entry. `may_fail`: a refusal here is an ordinary answer.

    Phases: 'inspect' changes nothing, then 'install', 'check', 'start' and
    'verify'. 'ufw' is only for a server where ufw is active. 'remove' takes back
    what the other phases added.
    """

    phase: str
    argv: tuple
    may_fail: bool = False


# --- the plan -----------------------------------------------------------------------------------

def _literal(text):
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def _download(node):
    """The separate settings XHTTP may have for the other direction. They can name another endpoint."""
    return node.transport == 'xhttp' and (node.options.get('xhttp-opts') or {}).get('download-settings') or {}


def _one_endpoint(node):
    """The node with the one address and port that the client really dials."""
    # A relay carries one port, not a range. A new `port` also takes `port-range` away.
    node = node.replace(port=node.port, ports=None, hop_interval=None)
    if node.kind == 'tuic' and node.options.get('ip'):
        # The core dials `ip` and takes only the TLS name from `server`.
        node = node.replace(server=node.options['ip'], sni=node.sni or node.server, ip=None)
    return node


def _check(mode, address, node):
    if mode not in MODES:
        raise UnblockError('invalid_mode')
    node = _one_endpoint(node)
    if address == node.server:
        raise UnblockError('same_server')
    entry, target = _literal(address), _literal(node.server)
    if any(item is not None and not item.is_global for item in (entry, target)) or node.server == 'localhost':
        raise UnblockError('public_address_required')
    if mode == 'dnat' and (target is None or target.version != 4 or entry is not None and entry.version != 4):
        raise UnblockError('dnat_needs_ipv4')       # mode 'mihomo' takes names and IPv6
    if mode == 'reality' and target is None and 'udp' in networks(node):
        # For UDP the client resolves the name and asks the entry for an address it cannot recognise.
        raise UnblockError('address_required')
    if mode != 'reality' and node.kind == 'socks5' and node.security != 'none':
        raise UnblockError('exit_name_cannot_move')
    if (node.options.get('realm-opts') or {}).get('enable'):
        raise UnblockError('exit_has_second_address')           # a third server tells the address each time
    download = _download(node)
    if download and (download.get('server', node.server) != node.server or download.get('port', node.port) != node.port
                     or (download.get('alpn', node.options.get('alpn')) == ['h3']) != (networks(node) == ('udp',))):
        raise UnblockError('exit_has_second_address')


def _open_text(node):
    """Whether the provider of the entry could read what goes to this exit."""
    options = node.options
    if node.security != 'none':
        return False
    if node.kind == 'vless':
        return options.get('encryption') in (None, '', 'none')
    return node.kind in ('socks5', 'http') or (options.get('cipher') in ('none', 'zero', 'plain', 'dummy')
                                               and not options.get('protocol', '').startswith('auth_chain'))


def _warnings(plan, lists, scan):
    result = []
    if _literal(plan.address):
        code = address_evidence(plan.address, lists, scan).code
        result += {'passed_here': [], 'no_answer_here': ['entry_no_answer_here'], 'withdrawn': ['entry_withdrawn'],
                   'unlisted': ['entry_not_listed']}.get(code, ['entry_not_tried_here'])
    else:
        result.append('entry_not_tried_here')
    name = plan.name
    if name is None:
        result.append('no_tls_name')
    elif _literal(name) or '.' not in name.strip('.'):
        result.append('name_not_listed')
    else:
        code = name_evidence(name, lists, scan, plan.address).code
        result += {'passed_here': [], 'no_answer_here': ['name_no_answer_here'],
                   'unlisted': ['name_not_listed']}.get(code, ['name_not_tried_here'])
    if plan.port != 443:
        result.append('port_not_443')
    if any(protocol == 'udp' for protocol, _ in plan.open_ports):
        result.append('udp_often_closed')
    if _open_text(plan.exit):
        result.append('exit_not_encrypted')
    return tuple(result)


def relay_plan(entry_address, exit_node, mode='reality', *, port=443, sni=None, users=1, lists=None, scan=None,
               now=None) -> RelayPlan:
    """Join an entry inside the country and an exit abroad. Nothing is contacted.

    `sni` is the approved name that the 'reality' entry borrows; without it the
    first name that passed at this address in `scan` is used. In the other modes the
    network sees the name of the exit, so that one has to be approved.
    `warnings` say what is only on a list or not known at all, see `_warnings`.
    """
    address, port = _host(entry_address), _port(port)
    _check(mode, address, exit_node)
    exit_node, lists = _one_endpoint(exit_node), Lists() if lists is None else lists
    entry = None
    if mode == 'reality':
        scans = (scan,) if isinstance(scan, Scan) else tuple(scan or ())
        passed = [name for item in scans if item.kind == 'sni' and item.address == address for name in item.passed]
        if sni is None and not passed:
            raise UnblockError('name_required')
        entry = _server.create_plan(address, port=port, cover=sni or passed[0], users=users, hysteria=False, now=now)
    elif sni is not None:
        raise UnblockError('name_belongs_to_exit')
    plan = RelayPlan(mode, address, port, exit_node, entry)
    return RelayPlan(mode, address, port, exit_node, entry, _warnings(plan, lists, scan))


def through(node, address, port):
    """The node at another address. Names the core would derive from `server` are written out first."""
    changes, name = {}, node.sni or node.server
    if node.transport in ('ws', 'http') and node.kind in ('vless', 'vmess', 'trojan'):
        key = f'{node.transport}-opts'
        opts = dict(node.options.get(key) or {})
        headers = dict(opts.get('headers') or {})
        sent = next((value for label, value in headers.items() if label.lower() == 'host' and value), None)
        if sent is None:
            # Trojan sends its TLS name here, the other two send the address.
            sent = name if node.kind == 'trojan' else node.server
            opts['headers'] = dict(headers, Host=sent if node.transport == 'ws' else [sent])
            changes[key] = opts
        elif node.transport == 'ws' and node.kind != 'trojan' and not node.sni:
            name = sent                             # the core takes the TLS name from this Host
    if node.kind == 'ssr' and node.options.get('obfs', 'plain') != 'plain' and not node.options.get('obfs-param'):
        changes['obfs-param'] = node.server
    if download := _download(node):
        # An address in it repeats the one that changes, see `_check`.
        changes['xhttp-opts'] = dict(node.options['xhttp-opts'], **{'download-settings': {
            key: value for key, value in download.items() if key not in ('server', 'port')}})
    # gRPC and XHTTP put the same field into their requests, also without TLS.
    if (node.security != 'none' or node.transport in ('grpc', 'xhttp')) and not node.sni:
        if node.kind == 'socks5':
            raise UnblockError('exit_name_cannot_move')
        node = with_name(node, name)
    return node.replace(server=address, port=port, ip_version=None, **changes)


def client_nodes(plan, user=None):
    """What the client imports. In 'reality' mode: the entry, then the exit to dial through it."""
    if plan.mode == 'reality':
        return [*_server.client_nodes(plan.entry, user), plan.exit]
    return [through(plan.exit, plan.address, plan.port).replace(name=f'{plan.exit.name} via {plan.address}'[:128])]


def chain(plan, user=None):
    """`profile.Options.chain` for these nodes, or an empty tuple when one node is enough."""
    if plan.mode != 'reality':
        return ()
    entry, *_, last = client_nodes(plan, user)
    return entry.key, last.key


# --- the entry ----------------------------------------------------------------------------------

def _authority(host, port):
    return f'[{host}]:{port}' if ':' in host else f'{host}:{port}'


def _only_exit(plan):
    """Rules that turn the entry into a door to one endpoint, not an open proxy."""
    server = plan.exit.server
    address = _literal(server)
    target = (f'DOMAIN,{server}' if address is None
              else f'IP-CIDR{"6" if address.version == 6 else ""},{server}/{address.max_prefixlen},no-resolve')
    return [*(f'AND,((NETWORK,{item.upper()}),({target}),(DST-PORT,{plan.exit.port})),DIRECT'
              for item in plan.networks), 'MATCH,REJECT']


def _config(plan):
    if plan.mode == 'reality':
        value = json.loads(_server.render_server(plan.entry)['config.yaml'])
        value['rules'] = _only_exit(plan)
    else:
        listen = '::' if ':' in plan.address else '0.0.0.0'
        value = {
            'mode': 'rule', 'allow-lan': False, 'ipv6': True, 'log-level': 'error', 'find-process-mode': 'off',
            'geo-auto-update': False, 'profile': {'store-selected': False, 'store-fake-ip': False},
            'tunnels': [{'network': list(plan.networks), 'address': _authority(listen, plan.port),
                         'target': _authority(plan.exit.server, plan.exit.port), 'proxy': 'DIRECT'}],
            'rules': ['MATCH,REJECT'],
        }
    return json.dumps(value, ensure_ascii=False, indent=1).encode() + b'\n'


def _limits(plan):
    """Hold the core to the exit for UDP too, or None when TCP is enough.

    Its own `rules` judge only the first packet of a UDP session. The next ones may go
    anywhere, the services on this server and in its provider's network included.
    """
    if plan.mode != 'reality' or 'udp' not in plan.networks:
        return None
    server, family = plan.exit.server, 'ip6' if ':' in plan.exit.server else 'ip'
    return (f'table inet {TABLE}\ndelete table inet {TABLE}\ntable inet {TABLE} {{\n\tchain output {{\n'
            '\t\ttype filter hook output priority -10; policy accept;\n\t\tudp dport 53 accept\n'
            f'\t\t{family} daddr {server} udp dport {plan.exit.port} accept\n'
            f'\t\tmeta skuid "{ACCOUNT}" meta l4proto udp drop\n\t}}\n}}\n').encode()


def _rules(plan):
    target, number = plan.exit.server, plan.exit.port
    into = [f'fib daddr type local {item} dport {plan.port} dnat to {target}:{number}' for item in plan.networks]
    back = [f'ct status dnat ip daddr {target} {item} dport {number} masquerade' for item in plan.networks]
    # Both directions: without this the smaller MTU of some clouds stalls large TLS records.
    size = [f'ct status dnat ip {side} {target} tcp flags & (syn | rst) == syn tcp option maxseg size set rt mtu'
            for side in ('daddr', 'saddr')] if 'tcp' in plan.networks else []
    chains = (('prerouting', 'nat', -100, into), ('forward', 'filter', -150, size),
              ('postrouting', 'nat', 100, back))
    body = ''.join(f'\tchain {name} {{\n\t\ttype {kind} hook {name} priority {priority}; policy accept;\n'
                   + ''.join(f'\t\t{line}\n' for line in lines) + '\t}\n'
                   for name, kind, priority, lines in chains if lines)
    # Declared, deleted and declared again: a repeated load replaces only this table.
    return f'table ip {TABLE}\ndelete table ip {TABLE}\ntable ip {TABLE} {{\n{body}}}\n'.encode()


@dataclass(frozen=True)
class Core:
    """The pinned Mihomo release for the entry. The archive may also be uploaded instead of downloaded."""

    path: str
    archive: str
    url: str
    sha256: str


def core(arch='amd64') -> Core:
    if arch not in ARCHITECTURES:
        raise UnblockError('invalid_architecture')
    version = _server.core_version()
    pin = vpn_distribution._pins(f'linux-{arch}')[version]
    path = f'{PROGRAMS}/mihomo-linux-{arch}-{version}'
    return Core(path, f'{path}.gz', f'https://github.com/MetaCubeX/mihomo/releases/download/{version}/{pin.archive}',
                pin.archive_sha256)


def render(plan, arch='amd64'):
    """Files for the entry, unit last. `config.yaml` holds keys in 'reality' mode."""
    unit = f'{SERVICE}.service'
    if plan.mode == 'dnat':
        return (File('relay.nft', RULES, '0644', 'root', _rules(plan)),
                File(unit, UNIT, '0644', 'root', _RULES_UNIT.encode()))
    program, limits = core(arch), _limits(plan)
    text = _CORE_UNIT.replace('%CORE%', program.path).replace('%LIMITS%', _LIMITS_LINES if limits else '')
    return (File('core.sha256', CHECKSUM, '0644', 'root', f'{program.sha256}  {program.archive}\n'.encode()),
            File('config.yaml', CONFIG, '0640', ACCOUNT, _config(plan)),
            *([File('limits.nft', LIMITS, '0644', 'root', limits)] if limits else []),
            File(unit, UNIT, '0644', 'root', text.encode()))


def _ufw(plan):
    rules = [('allow', f'{number}/{item}') for item, number in plan.open_ports]
    if plan.mode == 'dnat':
        # Forwarded packets do not reach the input chain, and ufw drops them by default.
        rules += [('route', 'allow', 'proto', item, 'to', plan.exit.server, 'port', str(plan.exit.port))
                  for item in plan.networks]
    return rules


def commands(plan, *, arch='amd64', staging=STAGING):
    """Steps for root on Debian or Ubuntu after the files of `render` are in `staging`.

    No secret appears in an argument. Read the answers of 'inspect' first: the
    port has to be free, and the 'ufw' steps are only for an active ufw.
    'remove' leaves the system packages, and in mode 'dnat' `net.ipv4.ip_forward`
    until the next restart: another program may need it by then.
    """
    files, steps = render(plan, arch), []
    limited = any(item.path == LIMITS for item in files)

    def add(phase, *argv, may_fail=False):
        steps.append(Step(phase, argv, may_fail))

    for protocol, number in plan.open_ports:
        add('inspect', 'ss', '-Hln', '--' + protocol, 'sport', '=', f':{number}')
    add('inspect', 'systemctl', 'is-active', 'ufw', may_fail=True)
    if plan.mode == 'dnat':
        add('inspect', 'sysctl', 'net.ipv4.ip_forward', may_fail=True)     # comes with procps below
    # A new server often has no package lists yet and is still updating itself.
    add('install', 'apt-get', 'update', may_fail=True)
    add('install', 'apt-get', 'install', '--yes', '-o', 'DPkg::Lock::Timeout=300', *(
        ['nftables', 'procps'] if plan.mode == 'dnat' else ['ca-certificates', 'curl', *['nftables'] * limited]))
    if plan.mode == 'dnat':
        add('install', 'install', '-d', '-m', '0755', FOLDER)
    else:
        program = core(arch)
        add('install', 'useradd', '--system', '--user-group', '--no-create-home', '--home-dir', '/nonexistent',
            '--shell', '/usr/sbin/nologin', ACCOUNT, may_fail=True)
        add('install', 'install', '-d', '-m', '0755', PROGRAMS)
        add('install', 'install', '-d', '-m', '0750', '-o', 'root', '-g', ACCOUNT, FOLDER)
        add('install', 'install', '-d', '-m', '0700', '-o', ACCOUNT, '-g', ACCOUNT, STATE)
        add('install', 'curl', '--fail', '--location', '--proto', '=https', '--output', program.archive, program.url)
    for item in files:
        add('install', 'install', '-m', item.mode, '-o', 'root', '-g', item.group, f'{staging}/{item.name}', item.path)
    if plan.mode == 'dnat':
        add('check', 'nft', '--check', '--file', RULES)
    else:
        add('check', 'sha256sum', '--check', '--strict', CHECKSUM)
        add('check', 'gzip', '--decompress', '--force', program.archive)
        add('check', 'chmod', '0755', program.path)
        add('check', 'runuser', '-u', ACCOUNT, '--', program.path, '-t', '-d', STATE, '-f', CONFIG)
        if limited:
            add('check', 'nft', '--check', '--file', LIMITS)
    add('check', 'systemd-analyze', 'verify', UNIT)
    # Before the reload systemd still knows how to undo the rules of the previous unit.
    add('start', 'systemctl', 'stop', SERVICE, may_fail=True)
    add('start', 'systemctl', 'daemon-reload')
    add('start', 'systemctl', 'enable', SERVICE)
    add('start', 'systemctl', 'restart', SERVICE)
    for rule in _ufw(plan):
        add('ufw', 'ufw', *rule)
    add('verify', 'systemctl', 'is-active', SERVICE)
    if plan.mode == 'dnat':
        add('verify', 'nft', 'list', 'table', 'ip', TABLE)
        add('verify', 'sysctl', 'net.ipv4.ip_forward')
    else:
        for protocol, number in plan.open_ports:
            add('verify', 'ss', '-Hln', '--' + protocol, 'sport', '=', f':{number}')
        if limited:
            add('verify', 'nft', 'list', 'table', 'inet', TABLE)
    add('remove', 'systemctl', 'disable', '--now', SERVICE, may_fail=True)
    for rule in _ufw(plan):
        undo = ('route', 'delete', *rule[1:]) if rule[0] == 'route' else ('delete', *rule)
        add('remove', 'ufw', *undo, may_fail=True)
    # Every name this module writes: the server may have had another mode before.
    add('remove', 'rm', '-f', UNIT, CONFIG, RULES, LIMITS, CHECKSUM,
        *([] if plan.mode == 'dnat' else [program.path, program.archive]))
    add('remove', 'systemctl', 'daemon-reload')
    add('remove', 'rmdir', FOLDER, *([] if plan.mode == 'dnat' else [PROGRAMS]), may_fail=True)
    if plan.mode != 'dnat':
        add('remove', 'rm', '-rf', STATE)
        add('remove', 'userdel', ACCOUNT, may_fail=True)
    return tuple(steps)


def script(steps, *phases):
    """The chosen phases as text to read and paste into a root shell."""
    lines = ['set -eu']
    for phase in phases:
        lines += [f'# {phase}', *(shlex.join(step.argv) + (' || true' if step.may_fail else '')
                                  for step in steps if step.phase == phase)]
    return '\n'.join(lines) + '\n'
