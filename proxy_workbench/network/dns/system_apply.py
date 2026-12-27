"""Turn encrypted DNS on for the whole computer with one command, and undo it.

    python -m proxy_workbench.system_dns_apply on --region RU
    python -m proxy_workbench.system_dns_apply status
    python -m proxy_workbench.system_dns_apply off

`native` hands the resolver to the system: DoH in Windows 11 and Server 2022,
DoT in systemd-resolved. `connection` is DoT for NetworkManager's own
connections. `profile` is a macOS profile that the user approves in System
Settings. `local` points the system at 127.0.0.1, where the pinned core
forwards to DoH, DoT or DoQ: it lasts while the application runs.

The previous settings are saved before the first change. A change that leaves
the computer without DNS answers is undone at once, and a local session has a
helper process that restores the settings if the application dies.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import stat
import sys
import tempfile
import threading
import time

from proxy_workbench.base import paths
from . import system as dns
from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.held import patiently
from proxy_workbench.base.maintenance import exclusive_lock
from ..system_proxy import _encode
from proxy_workbench.unblock.nodes.model import UnblockError


_HERE = '127.0.0.1'
_MAX_JOURNAL = 64 * 1024


class Backend:
    """One way to change the system. Values are flat, so each one can be compared and put back alone."""
    kind, interactive, admin = '', False, True
    watch = 15                                  # Seconds between two looks at the settings of a session.

    def problem(self):
        """Why this method cannot be used here, as a code."""
        return None

    def missed(self, keys):
        """Connections in use now that the saved change does not cover. They still ask in plain text."""
        return set()


# macOS ----------------------------------------------------------------------

class MacProfile(Backend):
    """The user confirms this method in System Settings. An application cannot do it for them."""
    kind, protocols, admin, interactive, port = 'profile', ('doh', 'dot'), False, True, None

    def __init__(self, runner=dns.run):
        self.run = runner

    def installed(self):
        # Unlike `profiles list`, this also shows device profiles to a normal user.
        done = self.run(['/usr/sbin/system_profiler', 'SPConfigurationProfileDataType', '-json'])
        if done.code or 'SPConfigurationProfileDataType' not in done.out:
            raise UnblockError('read_failed')
        return f'"{dns.PROFILE_ID}"' in done.out

    def commands(self, before, after):
        return ('open encrypted-dns.mobileconfig',)

    def open(self, path):
        if self.run(['/usr/bin/open', str(path)]).code:
            raise UnblockError('write_failed')

    def settings(self):
        self.open('x-apple.systempreferences:com.apple.Profiles-Settings.extension')


class MacServices(Backend):
    """DNS servers of every enabled hardware network service. VPN services keep their own."""
    kind, protocols, port = 'services', dns.PROTOCOLS, 53
    _TOOL = '/usr/sbin/networksetup'

    def __init__(self, runner=dns.run):
        self.run = runner

    def _services(self):
        done = self.run([self._TOOL, '-listnetworkserviceorder'])
        rows = re.findall(r'^\((\d+|\*)\) (.+)\n\(Hardware Port: .*, Device: (.*)\)$', done.out, re.M)
        return [name for number, name, device in rows if number != '*' and device]

    def read(self, keys=None):
        fields = {}
        for name in self._services() if keys is None else keys:
            done = self.run([self._TOOL, '-getdnsservers', name])
            if done.code:
                if keys is not None and 'not a recognized network service' in done.out:
                    continue                    # Removed since. There is nothing left to restore.
                raise UnblockError('read_failed')
            lines = done.out.split('\n')
            try:
                fields[name] = [] if lines[0].startswith("There aren't any DNS Servers") else [
                    str(ipaddress.ip_address(line.strip())) for line in lines if line.strip()]
            except ValueError:
                raise UnblockError('read_failed') from None
        if keys is None and not fields:
            raise UnblockError('no_network')
        return fields

    def missed(self, keys):
        return set(self._services()) - set(keys)

    def target(self, before, choice, port):
        return {name: [_HERE] for name in before}

    def _changes(self, before, after):
        return [[self._TOOL, '-setdnsservers', name, *(value or ['Empty'])]
                for name, value in after.items() if before[name] != value]

    def commands(self, before, after):
        return tuple(' '.join(f'"{part}"' if ' ' in part else part for part in argv)
                     for argv in self._changes(before, after))

    def write(self, before, after):
        for argv in self._changes(before, after):
            done = self.run(argv)
            if done.code or '** Error' in done.out:
                raise UnblockError('admin_required' if 'admin' in done.out.lower() else 'write_failed')


# Linux ----------------------------------------------------------------------

class Resolved(Backend):
    """One drop-in file for systemd-resolved. A local session keeps it in /run, so a reboot clears it."""

    def __init__(self, runner=dns.run, *, local=False, root='/', tool=dns.tool):
        self.run, self.local, self.tool, self.kind = runner, local, tool, 'resolved' + '-local' * local
        self.protocols, self.port = (dns.PROTOCOLS, 0) if local else (('dot',), None)
        self.path = Path(root) / ('run' if local else 'etc') / 'systemd/resolved.conf.d/90-proxy-workbench.conf'

    def read(self, keys=None):
        try:
            info = self.path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > 16384:
                raise UnblockError('unsupported_settings')
            return {'file': self.path.read_text('utf-8')}
        except FileNotFoundError:
            return {'file': None}
        except (OSError, UnicodeError):
            raise UnblockError('read_failed') from None

    def target(self, before, choice, port):
        servers = f'{_HERE}:{port}' if self.local else ' '.join(f'{ip}#{choice.host}' for ip in choice.addresses)
        # An empty DNS= drops servers from other files. `~.` prefers these
        # servers over the ones that each network hands out.
        return {'file': '# Created by Proxy Workbench. It is removed when encrypted DNS is turned off.\n[Resolve]\n'
                        f'DNS=\nDNS={servers}\nFallbackDNS=\nDomains=~.\nDNSOverTLS={"no" if self.local else "yes"}\n'}

    def _elevated(self, name, *rest):
        path = self.tool(name)
        if path is None:
            raise UnblockError('system_tool_missing')
        if dns.is_admin():
            return [path, *rest]
        # systemctl asks polkit by itself and may reuse the recent consent.
        helper = None if name == 'systemctl' else self.tool('pkexec')
        if helper is None and name != 'systemctl':
            raise UnblockError('admin_required')
        return [helper, path, *rest] if helper else [path, *rest]

    def commands(self, before, after):
        first = f'rm {self.path}' if after['file'] is None else f'install {self.path}\n{after["file"]}'
        return first, 'systemctl restart systemd-resolved'

    def write(self, before, after):
        with tempfile.TemporaryDirectory(prefix='pwb-dns-') as folder:
            if after['file'] is None:
                argv = self._elevated('rm', '-f', str(self.path))
            else:
                source = Path(folder) / 'dropin.conf'
                source.write_text(after['file'], 'utf-8')
                argv = self._elevated('install', '-D', '-m', '0644', '-o', 'root', '-g', 'root',
                                      str(source), str(self.path))
            # systemd refuses a sixth start within ten seconds and leaves the
            # computer without DNS, so clear its counter of starts first.
            restart = [self._elevated('systemctl', verb, 'systemd-resolved') for verb in ('reset-failed', 'restart')]
            for step in (argv, *restart):
                done = self.run(step, timeout=180)
                if done.code:
                    declined = {126: 'cancelled_by_user', 127: 'admin_required'}
                    raise UnblockError(declined.get(done.code, 'write_failed'))


class NetworkManager(Backend):
    """DNS of the active wired, Wi-Fi and mobile connections, changed through nmcli and polkit."""
    admin = False
    _TYPES = ('802-3-ethernet', '802-11-wireless', 'gsm')
    _FIELDS = ('ipv4.dns', 'ipv4.ignore-auto-dns', 'ipv6.dns', 'ipv6.ignore-auto-dns', 'connection.dns-over-tls')

    def __init__(self, runner=dns.run, *, local=False, tool=dns.tool):
        self.run, self.local, self.tool, self.kind = runner, local, tool, 'networkmanager' + '-local' * local
        self.protocols, self.port = (dns.PROTOCOLS, 53) if local else (('dot',), None)

    def _nmcli(self, *rest, code='read_failed'):
        path = self.tool('nmcli')
        if path is None:
            raise UnblockError('system_tool_missing')
        done = self.run([path, '-t', '-e', 'no', *rest], timeout=120)
        if done.code == 10 and code == 'read_failed':
            return None                         # The connection was deleted.
        if done.code:
            denied = re.search('not authorized|insufficient privileges|permission denied', done.err, re.I)
            raise UnblockError('admin_required' if denied else code)
        return done.out

    def _active(self):
        listing = self._nmcli('-f', 'UUID,TYPE,DEVICE', 'connection', 'show', '--active')
        if listing is None:
            raise UnblockError('read_failed')
        rows = (line.split(':', 2) for line in listing.splitlines())
        return {row[0]: row[2] for row in rows if len(row) == 3 and row[1] in self._TYPES and row[2]}

    def missed(self, keys):
        return set(self._active()) - {key.partition('/')[0] for key in keys}

    @staticmethod
    def _clean(name, value):
        value = value.strip()
        if name.endswith('.dns'):
            return ','.join(re.split(r'[\s,;]+', value)) if value else ''
        # nmcli prints enumerations as '-1 (default)' or as a word.
        words = {'default': '-1', 'no': '0', 'opportunistic': '1', 'yes': '2'}
        return words.get(value, value.split(' ')[0]) if name == 'connection.dns-over-tls' else value

    def read(self, keys=None):
        wanted = [f'{item}/{name}' for item in self._active() for name in self._FIELDS] if keys is None else keys
        fields, deleted = {}, set()
        for key in wanted:
            item, _, name = key.partition('/')
            if item in deleted:
                continue
            value = self._nmcli('-g', name, 'connection', 'show', 'uuid', item)
            if value is None:
                if keys is None:
                    raise UnblockError('read_failed')
                deleted.add(item)
            else:
                fields[key] = self._clean(name, value)
        # A profile can disappear halfway through a read. Never restore half of it.
        if deleted:
            return {key: value for key, value in fields.items() if key.partition('/')[0] not in deleted}
        if keys is None:
            if not fields:
                raise UnblockError('no_network')
            # NetworkManager refuses DNS servers in every other mode, such as 'disabled', 'link-local' and 'shared'.
            for item in {key.partition('/')[0] for key in fields}:
                for family in ('ipv4', 'ipv6'):
                    method = self._nmcli('-g', family + '.method', 'connection', 'show', 'uuid', item)
                    if method is None:
                        raise UnblockError('read_failed')
                    if method.strip() not in ('auto', 'dhcp', 'manual'):
                        fields.pop(f'{item}/{family}.dns'), fields.pop(f'{item}/{family}.ignore-auto-dns')
        return fields

    def target(self, before, choice, port):
        every = dns.Choice.of(choice.resolver, choice.protocol)

        def servers(version):
            return ','.join(f'{ip}#{choice.host}' for ip in choice.family(version) or every.family(version))
        values = {'ipv4.dns': _HERE if self.local else servers(4), 'ipv6.dns': '' if self.local else servers(6),
                  'ipv4.ignore-auto-dns': 'yes', 'ipv6.ignore-auto-dns': 'yes',
                  'connection.dns-over-tls': '0' if self.local else '2'}
        return {key: values[key.partition('/')[2]] for key in before}

    def _changes(self, before, after):
        changes = {}
        for key, value in after.items():
            if before[key] != value:
                item, _, name = key.partition('/')
                changes.setdefault(item, []).extend((name, value))
        return changes

    def commands(self, before, after):
        return tuple(f'nmcli connection modify uuid {item} ' + ' '.join(value or '""' for value in values)
                     for item, values in self._changes(before, after).items())

    def write(self, before, after):
        changes = self._changes(before, after)
        for item, values in changes.items():
            self._nmcli('connection', 'modify', 'uuid', item, *values, code='write_failed')
        active = self._active()
        for item in changes:
            if item in active:                  # Apply without dropping the link.
                self._nmcli('device', 'reapply', active[item], code='write_failed')


# Windows --------------------------------------------------------------------

_PS_HEAD = r'''
$root = @{ v4 = 'HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\'
           v6 = 'HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters\Interfaces\' }
$native = [bool](Get-Command Add-DnsClientDohServerAddress -ErrorAction SilentlyContinue)
function Value($path, $name) {
  $item = Get-ItemProperty -LiteralPath $path -ErrorAction SilentlyContinue
  if ($item -and $item.PSObject.Properties[$name]) { $item.$name } else { $null }
}
'''
_PS_READ = _PS_HEAD + r'''
$ids = @($want.interfaces)
if (-not $ids.Count) {
  $ids = @(Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' -and
      ($_.IPv4DefaultGateway -or $_.IPv6DefaultGateway) -and
      (6, 71, 243, 244) -contains $_.NetAdapter.InterfaceType } | ForEach-Object { $_.NetAdapter.InterfaceGuid })
}
$nics = @(foreach ($id in $ids) {
  $nic = Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceGuid -eq $id } | Select-Object -First 1
  $used = @(if ($nic) { (Get-DnsClientServerAddress -InterfaceIndex $nic.ifIndex).ServerAddresses })
  @{ id = $id; v4 = [string](Value ($root.v4 + $id) 'NameServer'); v6 = [string](Value ($root.v6 + $id) 'NameServer')
     used = $used; name = $(if ($nic) { [string]$nic.Name } else { '' }) }
})
$doh = @(if ($native) { foreach ($a in @($want.doh)) {
  $e = Get-DnsClientDohServerAddress -ServerAddress $a -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($e) { @{ address = $a; template = [string]$e.DohTemplate; fallback = [bool]$e.AllowFallbackToUdp
               upgrade = [bool]$e.AutoUpgrade } } } })
$policy = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient'
@{ native = $native; interfaces = $nics; doh = $doh; policy = [int](Value $policy 'DoHPolicy')
   managed = [bool](Value $policy 'NameServer') } | ConvertTo-Json -Depth 5 -Compress
'''
_PS_WRITE = _PS_HEAD + r'''
function Set-Table { foreach ($d in @($want.doh)) {
  $old = Get-DnsClientDohServerAddress -ServerAddress $d.address -ErrorAction SilentlyContinue
  if ($null -eq $d.entry) { if ($old) { Remove-DnsClientDohServerAddress -ServerAddress $d.address -Confirm:$false } }
  else {
    $a = @{ ServerAddress = $d.address; DohTemplate = $d.entry.template
            AllowFallbackToUdp = [bool]$d.entry.fallback; AutoUpgrade = [bool]$d.entry.upgrade }
    if ($old) { Set-DnsClientDohServerAddress @a } else { Add-DnsClientDohServerAddress @a | Out-Null }
  }
} }
function Set-Servers { foreach ($i in @($want.interfaces)) {
  $nic = Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceGuid -eq $i.id } | Select-Object -First 1
  if ($nic) {
    $servers = @(($i.v4, $i.v6) | Where-Object { $_ } | ForEach-Object { $_ -split ',' })
    if (-not ($i.v4 -and $i.v6)) { Set-DnsClientServerAddress -InterfaceIndex $nic.ifIndex -ResetServerAddresses }
    if ($servers.Count) { Set-DnsClientServerAddress -InterfaceIndex $nic.ifIndex -ServerAddresses $servers }
  } else { foreach ($f in 'v4', 'v6') { if (Test-Path -LiteralPath ($root.$f + $i.id)) {
    Set-ItemProperty -LiteralPath ($root.$f + $i.id) -Name NameServer -Value ([string]$i.$f) } } }
} }
if ($want.restoring) { Set-Servers; Set-Table } else { Set-Table; Set-Servers }
Clear-DnsClientCache
'{}'
'''


class Windows(Backend):
    """DNS servers of the connected adapters, and the system table that upgrades them to DoH."""
    watch = 60                                  # Each look starts PowerShell.

    def __init__(self, runner=dns.run, *, local=False):
        self.run, self.local, self.kind = runner, local, 'windows' + '-local' * local
        self.protocols, self.port = (dns.PROTOCOLS, 53) if local else (('doh',), None)

    def _shell(self, script, body):
        done = dns.powershell(self.run, script, body)
        try:
            if done.code:
                raise ValueError
            return json.loads(done.out)
        except ValueError:
            raise UnblockError('read_failed' if script is _PS_READ else 'write_failed') from None

    def problem(self):
        state = self._shell(_PS_READ, {'interfaces': [], 'doh': []})
        if state['managed'] or state['policy'] == 1 and not self.local:
            return 'managed_settings'
        return None if state['native'] or self.local else 'doh_unsupported'

    def missed(self, keys):
        state = self._shell(_PS_READ, {'interfaces': [], 'doh': []})
        return {item['id'] for item in state['interfaces']} - {key[3:] for key in keys if key[0] == 'v'}

    def read(self, keys=None, *, choice=None):
        keys = list(keys or ())
        table = [key[4:] for key in keys if key.startswith('doh:')]
        if choice is not None and not self.local:
            table = list(dns.Choice.of(choice.resolver, 'doh').addresses)
        names = list(dict.fromkeys(key[3:] for key in keys if key[:3] in ('v4:', 'v6:')))
        state = self._shell(_PS_READ, {'interfaces': names, 'doh': table})
        self.used = {item['id']: item['used'] for item in state['interfaces']}
        self.names = {item['id']: item['name'] for item in state['interfaces']}
        fields = {}
        for item in state['interfaces']:
            for family in ('v4', 'v6'):
                fields[f'{family}:{item["id"]}'] = ','.join(part for part in re.split('[ ,]+', item[family]) if part)
        entries = {item['address']: item for item in state['doh']}
        for address in table:
            entry = entries.get(address)
            fields['doh:' + address] = entry and {name: entry[name] for name in ('template', 'fallback', 'upgrade')}
        if not keys and not state['interfaces']:
            raise UnblockError('no_network')
        return fields

    def target(self, before, choice, port):
        every, after = dns.Choice.of(choice.resolver, choice.protocol), {}
        for key, value in before.items():
            kind, _, name = key.partition(':')
            if kind == 'doh':
                after[key] = dict(template=choice.resolver.doh, fallback=False, upgrade=True)
            elif kind == 'v4':
                after[key] = _HERE if self.local else ','.join(choice.family(4) or every.family(4))
            else:
                # A router can announce its own IPv6 DNS server, which would
                # stay in plain text next to the encrypted one. Replace it.
                live = value or any(':' in item and not item.lower().startswith('fec0:') for item in self.used[name])
                after[key] = '' if not live else '::1' if self.local else ','.join(choice.family(6) or every.family(6))
        # Only the addresses in use belong in the system table.
        chosen = {ip for key, value in after.items() if key[0] == 'v' for ip in value.split(',')}
        for key in [key for key in after if key.startswith('doh:') and key[4:] not in chosen]:
            del after[key], before[key]
        return after

    def commands(self, before, after):
        table, servers = [], {}
        for key, value in after.items():
            kind, _, name = key.partition(':')
            if kind == 'doh' and before[key] != value:
                table.append(f'{"Set" if before[key] else "Add"}-DnsClientDohServerAddress -ServerAddress {name} '
                             f'-DohTemplate {value["template"]} -AllowFallbackToUdp $False -AutoUpgrade $True')
            elif kind != 'doh' and value:
                servers.setdefault(name, []).append(value)
        return (*table, *(f'Set-DnsClientServerAddress -InterfaceAlias "{self.names[name]}" -ServerAddresses '
                          + ','.join(values) for name, values in servers.items()))

    def write(self, before, after, *, restoring=False):
        if not dns.is_admin():
            raise UnblockError('admin_required')
        rows = {}
        for key, value in after.items():
            if key[0] == 'v':
                rows.setdefault(key[3:], {'id': key[3:]})[key[:2]] = value
        table = [{'address': key[4:], 'entry': value} for key, value in after.items() if key.startswith('doh:')]
        self._shell(_PS_WRITE, {'restoring': restoring, 'interfaces': list(rows.values()), 'doh': table})
        if not restoring:
            # Windows 11 can keep separate DNS servers for one Wi-Fi network,
            # and those win over the adapter's own.
            self.read(list(after))
            wanted = {ip for row in rows.values() for family in ('v4', 'v6') for ip in row[family].split(',') if ip}
            for used in self.used.values():
                if {ip for ip in used if not ip.lower().startswith('fec0:')} - wanted:
                    raise UnblockError('not_applied')


# Selection ------------------------------------------------------------------

def _resolved_in_use(runner, tool, etc):
    systemctl = tool('systemctl')
    if systemctl is None or runner([systemctl, 'is-active', '--quiet', 'systemd-resolved']).code:
        return False
    try:
        # The file can also list the servers themselves. Programs then ask them
        # directly and in plain text, whatever systemd-resolved does.
        # /etc/resolv.conf is usually a symlink to the resolver's current stub file.
        with os.fdopen(os.open(etc, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0)), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return False
            data = stream.read(65537)
        if len(data) > 65536:
            return False
        text = data.decode('utf-8', 'replace')
        return set(re.findall(r'^\s*nameserver\s+(\S+)', text, re.M)) == {'127.0.0.53'}
    except OSError:
        return False


def native(platform=None, runner=dns.run, tool=dns.tool, etc='/etc/resolv.conf'):
    """The methods this computer offers, best first."""
    platform = platform or sys.platform
    if platform == 'darwin':
        return {'profile': MacProfile(runner), 'local': MacServices(runner)}
    if platform == 'win32':
        return {'native': Windows(runner), 'local': Windows(runner, local=True)}
    if not platform.startswith('linux'):
        return {}
    managed = tool('nmcli') is not None and not runner([tool('nmcli'), '-t', 'general', 'status']).code
    if _resolved_in_use(runner, tool, etc):
        methods = {'native': Resolved(runner, tool=tool), 'local': Resolved(runner, local=True, tool=tool)}
        return methods | ({'connection': NetworkManager(runner, tool=tool)} if managed else {})
    return {'local': NetworkManager(runner, local=True, tool=tool)} if managed else {}


def _saved(record, backends):
    """The writer of a recovery record, even if the system now prefers another one."""
    linux = {item.kind: item for kind in (Resolved, NetworkManager) for item in (kind(), kind(local=True))}
    current = backends.get(record['method'])
    if current is not None and current.kind == record['kind']:
        return current
    if not sys.platform.startswith('linux') or record['kind'] not in linux:
        raise UnblockError('invalid_recovery_journal')
    return linux[record['kind']]


def suggest(picked, backends):
    """The best method that has a working resolver on this network."""
    code = 'dns_method_unavailable'
    for method, backend in backends.items():
        problem, choice = backend.problem(), picked.best(*backend.protocols)
        if problem is None and choice is not None:
            return method, choice
        code = problem or 'no_working_resolver'
    raise UnblockError(code)


# Session --------------------------------------------------------------------

@dataclass(frozen=True)
class Plan:
    """What would change. `apply` refuses it if the settings have changed since."""
    method: str
    choice: dns.Choice
    before: dict = field(repr=False)
    after: dict = field(repr=False)
    port: int | None
    commands: tuple[str, ...]
    admin: bool

    def public(self):
        notes = {'profile': ('confirm_in_settings',), 'local': ('lasts_while_running',),
                 'native': ('stays_after_restart',), 'connection': ('stays_after_restart', 'this_connection_only')}
        return dict(method=self.method, choice=self.choice.public(), port=self.port, admin=self.admin,
                    commands=list(self.commands), notes=list(notes[self.method]))


def admin_dir():
    base = '/Library/Application Support/Proxy Workbench' if sys.platform == 'darwin' else '/var/lib/proxy-workbench'
    return Path(base) / 'system-dns'


def default_dir():
    # `sudo` keeps the user's home on macOS. Root must not trust files there.
    if os.name == 'posix' and dns.is_admin():
        return admin_dir()
    return Path.home() / '.proxy-workbench' / 'system-dns'


class Switch:
    """Preview, apply and restore, with a recovery record written before the first change."""

    def __init__(self, directory=None, backends=None, *, check=dns.system_answers, guard=None, tick=1.0):
        self.directory = Path(directory or default_dir()).absolute()
        self.backends = native() if backends is None else backends
        self.journal = self.directory / dns.JOURNAL
        self.check, self.tick, self._start_guard = check, tick, guard or _guard

    @contextmanager
    def _locked(self):
        lock = self.directory / 'system-dns.lock'
        if any(item.is_symlink() for item in (self.directory, lock, self.journal)):
            raise UnblockError('unsafe_storage')
        # Root's folder is visible, so an ordinary `status` can point to it.
        mode = 0o755 if os.name == 'posix' and dns.is_admin() else 0o700
        self.directory.mkdir(mode=mode, parents=True, exist_ok=True)
        info = self.directory.stat()
        if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
            raise UnblockError('unsafe_storage')
        if mode == 0o755 and info.st_mode & 0o777 != mode:
            self.directory.chmod(mode)              # Installing the core first creates it closed.
        entered = False
        try:
            with exclusive_lock(lock):
                entered = True
                yield
        except RuntimeError as error:
            # The lock helper wraps a file error from the body the same way.
            if isinstance(error.__cause__, OSError):
                raise UnblockError('storage_error' if entered else 'in_use') from None
            raise

    def _load(self):
        try:
            def _once():
                info = self.journal.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_JOURNAL
                        or os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
                    raise ValueError
                return self.journal.read_bytes()
            raw = patiently(_once)
            body = json.loads(raw.partition(b'\n')[2])
            if (_encode(body) != raw or body['version'] != 1 or not {'method', 'kind', 'choice'} <= body.keys()
                    or body['state'] not in ('applying', 'active', 'restoring')
                    or body['before'].keys() != body['after'].keys()):
                raise ValueError
            return body
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise UnblockError('invalid_recovery_journal') from None

    def _save(self, record):
        handle, name = tempfile.mkstemp(prefix='.system-dns-', dir=self.directory)       # 0600
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(_encode(record))
                stream.flush()
                _durable_file(stream.fileno())
            patiently(lambda: os.replace(name, self.journal))
            _sync_directory(self.directory)
        except OSError:
            with suppress(OSError):
                patiently(lambda: os.unlink(name))
            raise UnblockError('journal_write_failed') from None

    def _retire(self):
        patiently(lambda: self.journal.unlink(missing_ok=True))
        _sync_directory(self.directory)

    def _retire_profile(self):
        self._retire()
        (self.directory / 'encrypted-dns.mobileconfig').unlink(missing_ok=True)

    def _backend(self, method):
        try:
            return self.backends[method]
        except KeyError:
            raise UnblockError('dns_method_unavailable') from None

    @staticmethod
    def _read(backend, choice=None):
        return backend.read(choice=choice) if isinstance(backend, Windows) else backend.read()

    def preview(self, choice, method, *, port=None):
        """Read the current settings and describe the change. Nothing is written."""
        backend = self._backend(method)
        if choice.protocol not in backend.protocols:
            raise UnblockError('protocol_not_offered')
        problem = backend.problem()
        if problem:
            raise UnblockError(problem)
        if backend.interactive:
            return Plan(method, choice, {}, {}, None, backend.commands({}, {}), False)
        if port is None:
            port = dns.free_port() if backend.port == 0 else backend.port
        if method == 'local':
            dns.check_port(port)
        before = self._read(backend, choice)
        after = backend.target(before, choice, port)
        return Plan(method, choice, before, after, port, backend.commands(before, after),
                    backend.admin and not dns.is_admin())

    def _begin(self, plan, confirmed):
        if confirmed is not True:
            raise UnblockError('confirmation_required')
        backend, last = self._backend(plan.method), self._load()
        # A profile that is still waiting for the user may be opened again.
        if last is not None and not (backend.interactive and last['method'] == plan.method and not backend.installed()):
            raise UnblockError('already_on')
        if not backend.interactive:
            now = self._read(backend, plan.choice)
            if {key: now.get(key) for key in plan.before} != plan.before:
                raise UnblockError('stale_preview')
            if plan.before == plan.after:
                raise UnblockError('nothing_to_change')
        return backend, dict(version=1, method=plan.method, kind=backend.kind, state='applying', before=plan.before,
                             after=plan.after, choice=plan.choice.public(), port=plan.port)

    def _activate(self, backend, record):
        self._save(record)
        backend.write(record['before'], record['after'])
        if backend.read(list(record['after'])) != record['after']:
            raise UnblockError('not_applied')
        if not self.check():
            raise UnblockError('no_answers')
        record['state'] = 'active'
        self._save(record)

    def apply(self, plan, *, confirmed=False):
        """Make a lasting change. Returns 'on', or 'waiting_for_user' for a macOS profile."""
        if plan.method == 'local':
            raise UnblockError('session_required')
        with self._locked():
            if confirmed is True and self._keep(plan):
                return 'on'
            backend, record = self._begin(plan, confirmed)
            if backend.interactive:
                path = self.directory / 'encrypted-dns.mobileconfig'
                path.write_bytes(dns.profile(plan.choice))
                self._save(dict(record, state='active'))
                try:
                    backend.open(path)
                except UnblockError:
                    self._retire()                  # The user has seen nothing to confirm.
                    raise
                return 'waiting_for_user'
            try:
                self._activate(backend, record)
            except BaseException:
                self._revert(record)
                raise
            return 'on'

    def _keep(self, plan):
        """Whether the plan only takes back a removal that the user has not finished."""
        backend, last = self._backend(plan.method), self._load()
        if (not backend.interactive or last is None or last['state'] != 'restoring' or last['method'] != plan.method
                or last['choice'] != plan.choice.public() or not backend.installed()):
            return False
        self._save(dict(last, state='active'))
        return True

    def run(self, plan, data, stop, *, confirmed=False, on_active=None):
        """Hold a local session until `stop` is set, then restore the settings."""
        if plan.method != 'local':
            raise UnblockError('invalid_dns_options')
        with self._locked():
            backend, record = self._begin(plan, confirmed)
            if stop.is_set():
                return
            guard, restored = self._start_guard(self.directory, plan.choice, data, plan.port), False
            try:
                try:
                    self._activate(backend, record)
                    if on_active is not None:
                        on_active()
                    turn = read_misses = 0
                    while not stop.wait(self.tick):
                        turn += 1
                        if not guard.alive:
                            raise UnblockError('resolver_failed')
                        if turn % backend.watch == 0 or read_misses:
                            try:
                                current = backend.read(list(record['after']))
                                read_misses = 0
                            except UnblockError as error:
                                if error.code not in ('read_failed', 'system_timeout') or read_misses >= 2:
                                    raise
                                read_misses += 1
                                continue
                            if current != record['after']:
                                raise UnblockError('settings_changed')
                finally:
                    self._revert(record)
                    restored = True
            finally:
                if not guard.close(restored=restored):
                    self._end_leftover()

    def _end_leftover(self):
        with suppress(UnblockError):
            dns.end_leftover(self.directory / dns.FOLDER)

    def _revert(self, record, force=False):
        """Put back every value that is still ours. Later changes by someone else stay."""
        if self._load() is None:
            return {'restored': [], 'kept': []}
        backend = _saved(record, self.backends)
        before, after = record['before'], record['after']
        force = force or record['state'] != 'active'      # A half-finished write is ours too.
        now = backend.read(list(before))
        kept = [key for key in now if not force and now[key] not in (before[key], after[key])]
        wanted = {key: now[key] if key in kept else before[key] for key in now}
        if now != wanted:
            self._save(dict(record, state='restoring', before={**before, **wanted}))
            options = {'restoring': True} if isinstance(backend, Windows) else {}
            backend.write(now, wanted, **options)
            if backend.read(list(wanted)) != wanted:
                raise UnblockError('restore_failed')
        self._retire()
        return {'restored': [key for key in now if now[key] != wanted[key]], 'kept': kept}

    def restore(self, *, confirmed=False, force=False):
        """Undo the last change, also after a crash. Returns the resulting state."""
        if confirmed is not True:
            raise UnblockError('confirmation_required')
        with self._locked():
            record = self._load()
            if record is None:
                raise UnblockError('nothing_to_restore')
            backend = _saved(record, self.backends)
            if backend.interactive:
                if backend.installed():
                    self._save(dict(record, state='restoring'))     # Only the user can remove a profile.
                    backend.settings()
                    return dict(state='waiting_for_user', restored=[], kept=[])
                self._retire_profile()
                return dict(state='off', restored=['profile'], kept=[])
            result = self._revert(record, force)
            if record['method'] == 'local':
                self._end_leftover()
            return dict(state='off', **result)

    def status(self):
        """'off', 'on', 'partial', 'changed', 'waiting_for_user', 'working' or 'recovery'. Changes no settings.

        `removing` says what `waiting_for_user` waits for: the profile has to be removed, not installed.
        """
        record = self._load()
        if record is None:
            return dict(state='off', method=None, choice=None)
        backend, state = _saved(record, self.backends), 'on'
        if backend.interactive:
            removing, installed = record['state'] == 'restoring', backend.installed()
            if removing and not installed:          # The user has removed it, so nothing of ours is left.
                with suppress(UnblockError), self._locked():
                    self._retire_profile()
                return dict(state='off', method=None, choice=None)
            state = 'on' if installed and not removing else 'waiting_for_user'
            return dict(state=state, method=record['method'], choice=record['choice'], removing=removing)
        elif record['state'] != 'active' or record['method'] == 'local' and not self._busy():
            state = 'working' if self._busy() else 'recovery'
        elif backend.read(list(record['after'])) != record['after']:
            state = 'changed'
        elif backend.missed(record['after']):
            state = 'partial'
        return dict(state=state, method=record['method'], choice=record['choice'])

    def _busy(self):
        try:
            with self._locked():
                return False
        except UnblockError as error:
            return error.code == 'in_use'


# Helper process ---------------------------------------------------------------

def _guard_command():
    return [sys.executable, '--system-dns-guard'] if paths.FROZEN else [
        sys.executable, '-m', 'proxy_workbench.system_dns_apply', '_guard']


def _guard(directory, choice, data, port):
    return dns.Guard(directory, choice, data, port, _guard_command())


def _recover(directory):
    # The dead owner's lock can outlive its pipe by a moment.
    switch = Switch(directory)
    for _ in range(50):
        try:
            return switch.restore(confirmed=True)
        except UnblockError as error:
            if error.code != 'in_use':
                raise
            time.sleep(0.1)
    raise UnblockError('in_use')


# Command line -----------------------------------------------------------------

def _parser():
    parser = argparse.ArgumentParser(prog='python -m proxy_workbench.system_dns_apply',
                                     description=__doc__.partition('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    test, choose = ('pick', 'preview', 'on', 'profile'), ('preview', 'on', 'profile')
    options = (
        ('--json', ('list', *test, 'off', 'status'), dict(action='store_true')),
        ('--region', ('list', *test), dict(default='default', help='two-letter country code, for example RU')),
        ('--filtering', ('list', *test), dict(choices=dns.FILTERING, action='append', help='may be repeated')),
        ('--protocol', test, dict(choices=dns.PROTOCOLS, action='append', help='may be repeated')),
        ('--data', test, dict(type=Path, help='folder with the installed VPN core')),
        ('--resolver', choose, dict(help='an id from `list`; without it the first working one is used')),
        ('--method', ('preview', 'on'), dict(choices=('native', 'connection', 'profile', 'local'))),
        ('--output', ('profile',), dict(type=Path, required=True)),
        ('--yes', ('on', 'off'), dict(action='store_true', help='do not ask for confirmation')),
        ('--force', ('off',), dict(action='store_true', help='also overwrite values changed by someone else')))
    for name in ('list', *test, 'off', 'status'):
        item = commands.add_parser(name)
        for flag, users, settings in options:
            if name in users:
                item.add_argument(flag, **settings)
    return parser


async def _choose(args, backends):
    """Test the country's resolvers, or only the named one."""
    catalog, filtering = dns.load(), tuple(args.filtering or ('none', 'malware'))
    protocols = tuple(dict.fromkeys(item for backend in backends.values() for item in backend.protocols
                                    if item in (args.protocol or ('doh', 'dot'))))
    if args.resolver:
        if args.resolver not in catalog.resolvers:
            raise UnblockError('unknown_resolver')
        entry = catalog.resolvers[args.resolver]
        catalog = dns.Catalog(catalog.checked, {entry.id: entry}, {'default': (entry.id,)}, catalog.known,
                              catalog.sensitive)
        filtering = dns.FILTERING
    picked = await dns.pick(args.region, dns.Prober(args.data), protocols=protocols, filtering=filtering,
                            catalog=catalog)
    return suggest(picked, backends)


def _agreed(args, question):
    if args.yes or args.json:
        return args.yes
    try:
        return input(question + ' [y/N] ').strip().lower() in ('y', 'yes')
    except EOFError:
        return False


def _session(switch, plan, args):
    stop = threading.Event()
    shown = '{"state": "on"}' if args.json else 'Encrypted DNS is on. Press Ctrl+C to turn it off.'
    for name in ('SIGINT', 'SIGTERM', 'SIGHUP', 'SIGBREAK'):
        if hasattr(signal, name):
            # The handler interrupts the wait on this event, whose lock is not reentrant.
            signal.signal(getattr(signal, name), lambda *_: threading.Thread(target=stop.set, daemon=True).start())
    switch.run(plan, args.data, stop, confirmed=True, on_active=lambda: print(shown, flush=True))


def _execute(args):
    if args.command == 'list':
        rows = [item.public() for item in dns.load().ordered(args.region, filtering=args.filtering or dns.FILTERING)]
        return rows, [f'{item["id"]:20} {item["country"]} {item["filtering"]:8} {",".join(item["protocols"])}'
                      for item in rows]
    # The core must belong to the account that runs it, so root has its own copy.
    root = os.name == 'posix' and dns.is_admin()
    args.data = getattr(args, 'data', None) or (admin_dir() if root else paths.default_data())
    if args.command == 'pick':
        protocols, filtering = args.protocol or ('doh', 'dot'), args.filtering or ('none', 'malware')
        picked = asyncio.run(dns.pick(args.region, dns.Prober(args.data), protocols=protocols, filtering=filtering))
        text = [f'{item.endpoint.resolver.id:20} {item.endpoint.protocol} {item.endpoint.address:26} {item.code}'
                f'{"" if item.latency_ms is None else f" {item.latency_ms} ms"}' for item in picked.results]
        return picked.public(), text
    if args.command == 'profile':
        _, choice = asyncio.run(_choose(args, {'profile': MacProfile()}))
        args.output.write_bytes(dns.profile(choice))
        return choice.public(), [f'{choice.resolver.name}: {args.output}']
    switch = Switch()
    if args.command == 'status':
        state = switch.status()
        if state['state'] == 'off' and os.name == 'posix' and (admin_dir() / switch.journal.name).exists():
            state = dict(state, state='admin_required')         # Turned on with sudo, so ask with sudo.
        return state, [state['state']]
    if args.command == 'off':
        if not _agreed(args, 'Restore the previous DNS settings?'):
            raise UnblockError('confirmation_required')
        state = switch.restore(confirmed=True, force=args.force)
        return state, [state['state'], *(f'left as is: {item}' for item in state['kept'])]
    backends = switch.backends
    if args.method:
        backends = {args.method: switch._backend(args.method)}
    method, choice = asyncio.run(_choose(args, backends))
    plan = switch.preview(choice, method)
    text = [f'{choice.resolver.name}, {choice.protocol.upper()}, method: {method}', *plan.commands]
    if args.command == 'preview':
        return plan.public(), text
    if not args.json:
        print('\n'.join(text))
    if not _agreed(args, 'Apply this change?'):
        raise UnblockError('confirmation_required')
    if method == 'local':
        _session(switch, plan, args)
        return dict(state='off'), ['The previous DNS settings are back.']
    state = switch.apply(plan, confirmed=True)
    return dict(state=state), [state]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ['_guard']:
        return dns.guard_main(_recover)
    args = _parser().parse_args(argv)
    try:
        body, text = _execute(args)
    except (UnblockError, OSError) as error:
        code = getattr(error, 'code', 'storage_error')
        print(json.dumps({'ok': False, 'code': code}) if args.json else code,
              file=sys.stdout if args.json else sys.stderr)
        return 1
    print(json.dumps(body, ensure_ascii=False) if args.json else '\n'.join(text))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
