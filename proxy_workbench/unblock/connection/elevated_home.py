"""Elevated system operations for desktop home gateway Mode 'everything' (TCP + UDP).

Designed to plug into package `helper` through its registration hook without editing
`elevated_host.py`:

    from proxy_workbench.unblock.connection import elevated_home
    home_ext = elevated_home.register(registry, folder=self._host.folder)

Until real second-device trials pass on GitHub for a given OS, `EVERYTHING_RELEASED_PLATFORMS`
does not include that platform and the UI keeps Mode 'everything' disabled with an honest
message. The native trial script sets `PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL=1` on disposable
GitHub runners.

Standard library and pure package modules only.
"""
from __future__ import annotations

from contextlib import suppress
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

from proxy_workbench.network.recovery import HomeGatewayJournal
from ..nodes.model import UnblockError


OPERATIONS = ('home.start', 'home.stop', 'home.vpn_state', 'home.status', 'home.recover')

#: Platforms where the GitHub second-device trial has passed and Mode 'everything' is released.
#: Starts empty until the coordinator verifies each OS trial.
EVERYTHING_RELEASED_PLATFORMS: frozenset[str] = frozenset()

MAC_ANCHOR = 'com.apple/proxy-workbench-home-gateway'
WINDOWS_NAT_NAME = 'pwb-home-gateway'
WINDOWS_RULE_PREFIX = 'PWB-HomeGW-'
LINUX_NFT_TABLE = 'proxy-workbench-home-gateway'

_IFACE_RE = re.compile(r'^[A-Za-z0-9_ .:-]{1,64}$')
_TUN_MAC_RE = re.compile(r'^utun\d{1,5}$')
_TUN_GENERIC_RE = re.compile(r'^(?:utun\d{1,5}|pwbopen\d{1,4}|tun\d{1,4}|wg\d{1,4})$')
_VIRTUAL_RE = re.compile(r'docker|br-|virbr|veth|vmnet|vnic|vboxnet|bridge\d{3}|lxc|lxd|podman|cni|utun|tun|tap|wg|zt|tailscale', re.I)
_PRIVATE_NETS = tuple(map(ipaddress.IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))


def platform_name(platform=None):
    target = sys.platform if platform is None else platform
    return {'darwin': 'macos', 'win32': 'windows', 'linux': 'linux'}.get(target, str(target))


def everything_released(platform=None):
    """True when Mode 'everything' is released on this platform (or explicitly in CI trial)."""
    if os.environ.get('PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL') == '1':
        return True
    name = platform_name(platform)
    return name in EVERYTHING_RELEASED_PLATFORMS


def _is_private_ipv4(text):
    try:
        ip = ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return str(ip) == text and any(ip in net for net in _PRIVATE_NETS)


def validate_request(message, *, platform=None, allow_virtual_iface=False):
    """Strictly validate a `home.start` request. No arbitrary paths or shell text allowed."""
    if type(message) is not dict:
        raise UnblockError('invalid_request')
    target_os = platform_name(platform)
    interface = message.get('interface')
    tun_interface = message.get('tun_interface')
    lan_host = message.get('lan_host')
    lan_network = message.get('lan_network')
    devices = message.get('devices')

    if type(interface) is not str or not _IFACE_RE.fullmatch(interface) or '..' in interface:
        raise UnblockError('invalid_request', 'interface')
    if not allow_virtual_iface and _VIRTUAL_RE.search(interface):
        raise UnblockError('invalid_network', 'virtual_interface')
    if type(tun_interface) is not str or not (
            _TUN_MAC_RE.fullmatch(tun_interface) if target_os == 'macos' else _TUN_GENERIC_RE.fullmatch(tun_interface)):
        raise UnblockError('invalid_request', 'tun_interface')
    if type(lan_host) is not str or not _is_private_ipv4(lan_host):
        raise UnblockError('invalid_address', 'lan_host')
    try:
        net = ipaddress.IPv4Network(str(lan_network), strict=False)
        if not 22 <= net.prefixlen <= 30 or not any(net.subnet_of(p) for p in _PRIVATE_NETS):
            raise ValueError
    except ValueError:
        raise UnblockError('invalid_network', 'lan_network') from None
    host_addr = ipaddress.IPv4Address(lan_host)
    if host_addr not in net or host_addr in (net.network_address, net.broadcast_address):
        raise UnblockError('invalid_address', 'lan_host')
    if type(devices) is not list or not 1 <= len(devices) <= 16 or len(set(devices)) != len(devices):
        raise UnblockError('invalid_device')
    taken = {net.network_address, net.broadcast_address, host_addr}
    clean_devices = []
    for item in devices:
        if type(item) is not str or not _is_private_ipv4(item):
            raise UnblockError('invalid_device', str(item))
        ip = ipaddress.IPv4Address(item)
        if ip not in net or ip in taken:
            raise UnblockError('invalid_device', item)
        taken.add(ip)
        clean_devices.append(str(ip))
    return dict(
        platform=target_os,
        interface=interface,
        tun_interface=tun_interface,
        lan_host=lan_host,
        lan_network=str(net),
        devices=tuple(clean_devices),
    )


def _default_runner(argv, *, text=None, timeout=10, env=None):
    """Execute a fixed system tool without a shell."""
    flags = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}
    if env is None:
        env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'} if os.name == 'posix' else None
    try:
        done = subprocess.run(
            argv,
            input=None if text is None else text.encode('utf-8'),
            stdin=subprocess.DEVNULL if text is None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            env=env,
            **flags,
        )
        return done.returncode, done.stdout.decode('utf-8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return -1, ''


def _complement_ipv4_ranges(network, excluded_ips):
    """Return sorted inclusive IPv4 range strings covering `network` minus `excluded_ips`."""
    net = ipaddress.IPv4Network(network, strict=False)
    start = int(net.network_address)
    end = int(net.broadcast_address)
    excluded = sorted({
        int(ipaddress.IPv4Address(ip))
        for ip in excluded_ips
        if ipaddress.IPv4Address(ip) in net
    })
    ranges = []
    cursor = start
    for ip_int in excluded:
        if ip_int > cursor:
            lo = str(ipaddress.IPv4Address(cursor))
            hi = str(ipaddress.IPv4Address(ip_int - 1))
            ranges.append(lo if lo == hi else f'{lo}-{hi}')
        cursor = ip_int + 1
    if cursor <= end:
        lo = str(ipaddress.IPv4Address(cursor))
        hi = str(ipaddress.IPv4Address(end))
        ranges.append(lo if lo == hi else f'{lo}-{hi}')
    return ranges


def _windows_powershell_path():
    return os.path.join(
        os.environ.get('SystemRoot', r'C:\Windows'),
        'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe',
    )


def _windows_powershell_env():
    """Strip PSModulePath so Windows PowerShell 5.1 works even when launched from PowerShell 7."""
    return {k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}


def _default_journal_path(folder=None):
    if folder is not None:
        return Path(folder) / 'home-gateway-journal.json'
    if sys.platform == 'darwin':
        return Path('/private/var/root/proxy-workbench-device/home-gateway-journal.json')
    if sys.platform == 'win32':
        base = os.environ.get('ProgramData', r'C:\ProgramData')
        return Path(base) / 'ProxyWorkbench' / 'home-gateway-journal.json'
    return Path('/var/lib/proxy-workbench-device/home-gateway-journal.json')


class MacHomeForwarder:
    """macOS IPv4 forwarding + PF anchor strictly limited to named LAN devices -> TUN."""

    platform = 'macos'

    def __init__(self, journal, *, runner=_default_runner):
        self.journal = journal
        self._run = runner
        self._active = None
        self._vpn_up = False
        self._token = None

    def pf_rules(self, req, *, vpn_up):
        """Generate PF anchor rules. Translation (nat) rules MUST precede filter rules on BSD/macOS PF."""
        iface, tun, net, devices = req['interface'], req['tun_interface'], req['lan_network'], req['devices']
        lines = []
        if vpn_up and devices:
            devs = ', '.join(devices)
            lines.append(f'nat on {tun} inet from {{ {devs} }} to any -> ({tun})')
        lines.append(f'block drop quick on {iface} inet6 from any to any')
        if vpn_up and devices:
            devs = ', '.join(devices)
            lines.extend([
                f'pass in quick on {iface} inet from {{ {devs} }} to any keep state',
                f'pass out quick on {tun} inet from any to any keep state',
            ])
        lines.append(f'block drop out quick on ! {tun} inet from {net} to ! {net}')
        lines.append(f'block drop quick on {iface} inet from {net} to ! {net}')
        return '\n'.join(lines) + '\n'

    def _read_forwarding(self):
        code, out = self._run(['/usr/sbin/sysctl', '-n', 'net.inet.ip.forwarding'])
        if code != 0:
            raise UnblockError('device_failed', 'sysctl read')
        return 1 if out.strip() == '1' else 0

    def _write_forwarding(self, value):
        flag = '1' if value else '0'
        code, _ = self._run(['/usr/sbin/sysctl', '-w', f'net.inet.ip.forwarding={flag}'])
        return code == 0

    def _load_anchor(self, text):
        code, _ = self._run(['/sbin/pfctl', '-a', MAC_ANCHOR, '-f', '-'], text=text)
        return code == 0

    def start(self, req):
        if self.journal.needs_recovery():
            self.recover()
        old_fwd = self._read_forwarding()
        self.journal.record_before({
            'platform': 'macos',
            'scope': self.journal.scope,
            'pid': os.getpid(),
            'started_at': time.time(),
            'interface': req['interface'],
            'tun_interface': req['tun_interface'],
            'lan_host': req['lan_host'],
            'lan_network': req['lan_network'],
            'devices': list(req['devices']),
            'previous': {
                'ip_forwarding': old_fwd,
                'pf_anchor': MAC_ANCHOR,
                'pf_token': None,
            },
        })
        try:
            if not self._load_anchor(self.pf_rules(req, vpn_up=True)):
                raise UnblockError('kill_switch_unavailable', 'pf anchor')
            code, out = self._run(['/sbin/pfctl', '-E'])
            token = None
            match = re.search(r'Token\s*:\s*(\d{1,30})', out) if code == 0 else None
            if match:
                token = match.group(1)
                self.journal.mark_active(pf_token=token)
            if old_fwd != 1 and not self._write_forwarding(1):
                raise UnblockError('device_failed', 'sysctl write')
        except BaseException:
            self.recover()
            raise
        self._active = dict(req)
        self._vpn_up = True
        self._token = token
        return dict(active=True, vpn_up=True, platform='macos')

    def set_vpn_up(self, up):
        if self._active is None:
            return dict(active=False, vpn_up=False)
        self._vpn_up = bool(up)
        if not self._load_anchor(self.pf_rules(self._active, vpn_up=self._vpn_up)):
            raise UnblockError('kill_switch_unavailable', 'pf update')
        return dict(active=True, vpn_up=self._vpn_up)

    def _apply_restore(self, record):
        prev = record.get('previous') or {}
        anchor = prev.get('pf_anchor') or MAC_ANCHOR
        errors = []
        code, _ = self._run(['/sbin/pfctl', '-a', anchor, '-F', 'all'])
        if code != 0:
            errors.append('pf flush')
        if prev.get('pf_token'):
            self._run(['/sbin/pfctl', '-X', prev['pf_token']])
        if prev.get('ip_forwarding') is not None:
            if not self._write_forwarding(int(bool(prev['ip_forwarding']))):
                errors.append('sysctl write')
        if errors:
            raise UnblockError('device_failed', 'mac restore')

    def stop(self):
        restored = self.recover()
        return dict(stopped=True, restored=restored)

    def recover(self):
        self._active = None
        self._vpn_up = False
        self._token = None
        return self.journal.restore(self._apply_restore)


class WindowsHomeForwarder:
    """Windows scoped IPv4 forwarding + NetNat + Firewall rules strictly for named devices."""

    platform = 'windows'

    def __init__(self, journal, *, runner=_default_runner):
        self.journal = journal
        self._run = runner
        self._active = None
        self._vpn_up = False

    def _ps(self, command):
        argv = [
            _windows_powershell_path(), '-NoProfile', '-NonInteractive',
            '-ExecutionPolicy', 'Bypass', '-Command', command,
        ]
        env = _windows_powershell_env()
        try:
            return self._run(argv, timeout=20, env=env)
        except TypeError:
            # Backward compatibility for simple fake runners without `env` kwarg.
            return self._run(argv, timeout=20)

    def _read_forwarding(self, iface):
        code, out = self._ps(
            f"(Get-NetIPInterface -AddressFamily IPv4 -InterfaceAlias '{iface}' -ErrorAction Stop).Forwarding")
        if code != 0:
            raise UnblockError('device_failed', 'forwarding read')
        return 'Enabled' if out.strip() == 'Enabled' else 'Disabled'

    def rule_names(self, vpn_up):
        base = f'{WINDOWS_RULE_PREFIX}BlockOther'
        return [base, f'{WINDOWS_RULE_PREFIX}BlockAll'] if not vpn_up else [base]

    def firewall_script(self, req, *, vpn_up):
        """Generate PowerShell commands for strictly scoped Windows firewall rules.

        Windows Firewall Block rules always override Allow rules, so BlockOther uses the
        complement IPv4 ranges rather than the full subnet.
        """
        iface, net, devices = req['interface'], req['lan_network'], req['devices']
        lines = [
            f"Remove-NetFirewallRule -DisplayName '{WINDOWS_RULE_PREFIX}*' -ErrorAction SilentlyContinue | Out-Null",
        ]
        if not vpn_up:
            lines.append(
                f"New-NetFirewallRule -DisplayName '{WINDOWS_RULE_PREFIX}BlockAll' -Direction Inbound "
                f"-InterfaceAlias '{iface}' -RemoteAddress '{net}' -Action Block -ErrorAction Stop | Out-Null"
            )
            return '\n'.join(lines)
        allowed = ','.join(f"'{ip}'" for ip in devices)
        lines.append(
            f"New-NetFirewallRule -DisplayName '{WINDOWS_RULE_PREFIX}AllowNamed' -Direction Inbound "
            f"-InterfaceAlias '{iface}' -RemoteAddress @({allowed}) -Action Allow -ErrorAction Stop | Out-Null"
        )
        blocked_ranges = _complement_ipv4_ranges(net, devices)
        if blocked_ranges:
            blocked = ','.join(f"'{item}'" for item in blocked_ranges)
            lines.append(
                f"New-NetFirewallRule -DisplayName '{WINDOWS_RULE_PREFIX}BlockOther' -Direction Inbound "
                f"-InterfaceAlias '{iface}' -RemoteAddress @({blocked}) -Action Block -ErrorAction Stop | Out-Null"
            )
        return '\n'.join(lines)

    def start(self, req):
        if self.journal.needs_recovery():
            self.recover()
        iface, tun = req['interface'], req['tun_interface']
        old_map = {
            iface: self._read_forwarding(iface),
            tun: self._read_forwarding(tun),
        }
        self.journal.record_before({
            'platform': 'windows',
            'scope': self.journal.scope,
            'pid': os.getpid(),
            'started_at': time.time(),
            'interface': iface,
            'tun_interface': tun,
            'lan_host': req['lan_host'],
            'lan_network': req['lan_network'],
            'devices': list(req['devices']),
            'previous': {
                'interface_forwarding': old_map,
                'nat_name': WINDOWS_NAT_NAME,
                'firewall_rules': [f'{WINDOWS_RULE_PREFIX}AllowNamed', f'{WINDOWS_RULE_PREFIX}BlockOther', f'{WINDOWS_RULE_PREFIX}BlockAll'],
            },
        })
        try:
            code, _ = self._ps(
                f"Remove-NetNat -Name '{WINDOWS_NAT_NAME}' -Confirm:$false -ErrorAction SilentlyContinue | Out-Null; "
                f"Set-NetIPInterface -AddressFamily IPv4 -InterfaceAlias '{iface}' -Forwarding Enabled -ErrorAction Stop; "
                f"Set-NetIPInterface -AddressFamily IPv4 -InterfaceAlias '{tun}' -Forwarding Enabled -ErrorAction Stop; "
                f"New-NetNat -Name '{WINDOWS_NAT_NAME}' -InternalIPInterfaceAddressPrefix '{req['lan_network']}' -ErrorAction Stop"
            )
            if code != 0:
                raise UnblockError('device_failed', 'windows forward')
            code, _ = self._ps(self.firewall_script(req, vpn_up=True))
            if code != 0:
                raise UnblockError('kill_switch_unavailable', 'windows firewall')
        except BaseException:
            self.recover()
            raise
        self._active = dict(req)
        self._vpn_up = True
        return dict(active=True, vpn_up=True, platform='windows')

    def set_vpn_up(self, up):
        if self._active is None:
            return dict(active=False, vpn_up=False)
        self._vpn_up = bool(up)
        code, _ = self._ps(self.firewall_script(self._active, vpn_up=self._vpn_up))
        if code != 0:
            raise UnblockError('kill_switch_unavailable', 'windows firewall update')
        return dict(active=True, vpn_up=self._vpn_up)

    def _apply_restore(self, record):
        prev = record.get('previous') or {}
        nat_name = prev.get('nat_name') or WINDOWS_NAT_NAME
        cmds = [
            f"Remove-NetFirewallRule -DisplayName '{WINDOWS_RULE_PREFIX}*' -ErrorAction SilentlyContinue | Out-Null",
            f"Remove-NetNat -Name '{nat_name}' -Confirm:$false -ErrorAction SilentlyContinue | Out-Null",
        ]
        for iface, old_state in (prev.get('interface_forwarding') or {}).items():
            state = 'Enabled' if old_state in (1, True, 'Enabled') else 'Disabled'
            cmds.append(
                f"Set-NetIPInterface -AddressFamily IPv4 -InterfaceAlias '{iface}' -Forwarding {state} -ErrorAction Stop"
            )
        code, _ = self._ps('; '.join(cmds))
        if code != 0:
            raise UnblockError('device_failed', 'windows restore')

    def stop(self):
        restored = self.recover()
        return dict(stopped=True, restored=restored)

    def recover(self):
        self._active = None
        self._vpn_up = False
        return self.journal.restore(self._apply_restore)


class LinuxHomeForwarder:
    """Linux IPv4 forwarding + dedicated nftables table strictly for named devices -> TUN."""

    platform = 'linux'

    def __init__(self, journal, *, runner=_default_runner):
        self.journal = journal
        self._run = runner
        self._active = None
        self._vpn_up = False

    def nft_rules(self, req, *, vpn_up):
        iface, tun, net, devices = req['interface'], req['tun_interface'], req['lan_network'], req['devices']
        devs = ', '.join(devices)
        lines = [
            f'table inet {LINUX_NFT_TABLE} {{',
            '  chain forward {',
            '    type filter hook forward priority -10; policy accept;',
            f'    iifname "{iface}" meta nfproto ipv6 drop',
        ]
        if vpn_up and devices:
            lines.extend([
                f'    iifname "{iface}" oifname "{tun}" ip saddr {{ {devs} }} accept',
                f'    iifname "{tun}" oifname "{iface}" ct state established,related ip daddr {{ {devs} }} accept',
            ])
        lines.extend([
            f'    iifname "{iface}" drop',
            '  }',
            '  chain postrouting {',
            '    type nat hook postrouting priority 100; policy accept;',
        ])
        if vpn_up and devices:
            lines.append(f'    oifname "{tun}" ip saddr {{ {devs} }} masquerade')
        lines.extend(['  }', '}'])
        return '\n'.join(lines) + '\n'

    def _read_forwarding(self):
        try:
            return 1 if Path('/proc/sys/net/ipv4/ip_forward').read_text(encoding='ascii').strip() == '1' else 0
        except OSError:
            code, out = self._run(['/usr/sbin/sysctl', '-n', 'net.ipv4.ip_forward'])
            if code != 0:
                raise UnblockError('device_failed', 'ip_forward read')
            return 1 if out.strip() == '1' else 0

    def _write_forwarding(self, value):
        code, _ = self._run(['/usr/sbin/sysctl', '-w', f'net.ipv4.ip_forward={1 if value else 0}'])
        return code == 0

    def _apply_nft(self, text):
        self._run(['/usr/sbin/nft', 'delete', 'table', 'inet', LINUX_NFT_TABLE])
        code, _ = self._run(['/usr/sbin/nft', '-f', '-'], text=text)
        return code == 0

    def start(self, req):
        if self.journal.needs_recovery():
            self.recover()
        old_fwd = self._read_forwarding()
        self.journal.record_before({
            'platform': 'linux',
            'scope': self.journal.scope,
            'pid': os.getpid(),
            'started_at': time.time(),
            'interface': req['interface'],
            'tun_interface': req['tun_interface'],
            'lan_host': req['lan_host'],
            'lan_network': req['lan_network'],
            'devices': list(req['devices']),
            'previous': {
                'ip_forwarding': old_fwd,
                'nft_table': LINUX_NFT_TABLE,
            },
        })
        try:
            if not self._apply_nft(self.nft_rules(req, vpn_up=True)):
                raise UnblockError('kill_switch_unavailable', 'nft home gateway')
            if old_fwd != 1 and not self._write_forwarding(1):
                raise UnblockError('device_failed', 'ip_forward write')
        except BaseException:
            self.recover()
            raise
        self._active = dict(req)
        self._vpn_up = True
        return dict(active=True, vpn_up=True, platform='linux')

    def set_vpn_up(self, up):
        if self._active is None:
            return dict(active=False, vpn_up=False)
        self._vpn_up = bool(up)
        if not self._apply_nft(self.nft_rules(self._active, vpn_up=self._vpn_up)):
            raise UnblockError('kill_switch_unavailable', 'nft update')
        return dict(active=True, vpn_up=self._vpn_up)

    def _apply_restore(self, record):
        prev = record.get('previous') or {}
        table = prev.get('nft_table') or LINUX_NFT_TABLE
        code, out = self._run(['/usr/sbin/nft', 'delete', 'table', 'inet', table])
        errors = []
        if code != 0 and 'no such file or directory' not in (out or '').lower():
            errors.append('nft delete')
        if prev.get('ip_forwarding') is not None:
            if not self._write_forwarding(int(bool(prev['ip_forwarding']))):
                errors.append('ip_forward write')
        if errors:
            raise UnblockError('device_failed', 'linux restore')

    def stop(self):
        restored = self.recover()
        return dict(stopped=True, restored=restored)

    def recover(self):
        self._active = None
        self._vpn_up = False
        return self.journal.restore(self._apply_restore)


def _default_forwarder(journal):
    if sys.platform == 'darwin':
        return MacHomeForwarder(journal)
    if sys.platform == 'win32':
        return WindowsHomeForwarder(journal)
    return LinuxHomeForwarder(journal)


class HomeExtension:
    """Helper-side extension registered into package `helper` via `register()`."""

    def __init__(self, folder=None, *, forwarder_factory=None, runner=None, scope='home-gateway'):
        self.journal = HomeGatewayJournal(_default_journal_path(folder), scope=scope)
        if forwarder_factory is not None:
            self.forwarder = forwarder_factory(self.journal)
        elif runner is not None:
            cls = {'darwin': MacHomeForwarder, 'win32': WindowsHomeForwarder}.get(sys.platform, LinuxHomeForwarder)
            self.forwarder = cls(self.journal, runner=runner)
        else:
            self.forwarder = _default_forwarder(self.journal)
        self._lock = threading.RLock()

    def handle(self, op, message=None):
        message = {} if message is None else message
        with self._lock:
            if op == 'home.status':
                return dict(
                    released=everything_released(),
                    platform=platform_name(),
                    active=self.forwarder._active is not None,
                    vpn_up=bool(self.forwarder._vpn_up),
                    needs_recovery=self.journal.needs_recovery(),
                    devices=list((self.forwarder._active or {}).get('devices', ())),
                )
            if op == 'home.start':
                if not everything_released():
                    raise UnblockError('device_unavailable', 'everything_not_released')
                allow_virtual = os.environ.get('PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL') == '1'
                req = validate_request(message, allow_virtual_iface=allow_virtual)
                return self.forwarder.start(req)
            if op == 'home.vpn_state':
                up = message.get('up')
                if type(up) is not bool:
                    raise UnblockError('invalid_request', 'up')
                return self.forwarder.set_vpn_up(up)
            if op == 'home.stop':
                return self.forwarder.stop()
            if op == 'home.recover':
                restored = self.forwarder.recover()
                return dict(restored=restored, needs_recovery=self.journal.needs_recovery())
            raise UnblockError('not_allowed', str(op))

    def close(self):
        """Guaranteed cleanup hook invoked when the elevated helper exits."""
        with self._lock, suppress(Exception):
            if self.forwarder._active is not None or self.journal.needs_recovery():
                self.forwarder.recover()


def register(registry, *, folder=None, forwarder_factory=None, runner=None):
    """Registration point for package `helper`.

    Accepts a dict-like operation registry mapping op name -> callable(message),
    and returns the `HomeExtension` instance so the caller can invoke `.close()` on exit.
    """
    extension = HomeExtension(folder=folder, forwarder_factory=forwarder_factory, runner=runner)
    for op in OPERATIONS:
        registry[op] = lambda msg, _op=op: extension.handle(_op, msg)
    return extension
