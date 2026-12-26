"""Offline observations on macOS and Linux. Only edit the active service or the user's desktop."""
from __future__ import annotations

import heapq
import json
import os
import plistlib
import re
import stat
import time
from xml.parsers.expat import ExpatError

from proxy_workbench.network import system_proxy_gnome as gnome
from proxy_workbench.network import system_proxy_networksetup as setup
from proxy_workbench.network.dns.system_apply import MacServices, NetworkManager

from .findings import ERRORS, VPN, label, local_dns
from .host import run

_WRITES = re.compile(r'networksetup\b.*proxy|scutil\b.*proxy|gsettings\b.*proxy|dconf\b.*proxy|ProxyEnable|AutoConfigURL', re.I)


def _listeners(host, report, mac):
    lines = (host.read('/usr/sbin/netstat', '-an', '-p', 'tcp') + '\n' +
             host.read('/usr/sbin/netstat', '-an', '-p', 'udp')) if mac else host.linux('ss', '-H', '-lntu')
    ports = set()
    dns = False
    idx = 3 if mac else 4
    for line in lines.splitlines():
        fields = line.split()
        if len(fields) <= idx or not fields[0].startswith(('tcp', 'udp')):
            continue
        port_text = fields[idx].rsplit('.' if mac else ':', 1)[-1]
        if not port_text.isdigit():
            continue
        port = int(port_text)
        if fields[0].startswith('tcp') and 'LISTEN' in fields:
            ports.add(port)
        elif fields[0].startswith('udp') and port == 53:
            dns = True
    report.listeners, report.dns_listener = ports, dns


def _services(host, report, mac):
    lines = (host.read('/bin/launchctl', 'list') if mac else
             host.linux('systemctl', 'list-units', '--type=service', '--all', '--no-pager', '--no-legend', '--plain'))
    found = False
    for line in lines.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        name = label(parts[2] if mac else parts[0])
        if VPN.search(name):
            on = parts[0].isdigit() if mac else parts[2] == 'active'
            report.add('service', 'active' if on else 'off', name, owner=name)
            found = True
    if not found:
        report.add('service', 'off')


def _routes(host, report, mac):
    if mac:
        rows = host.read('/usr/sbin/netstat', '-rn', '-f', 'inet') + '\n' + host.read(
            '/usr/sbin/netstat', '-rn', '-f', 'inet6')
        names = [parts[3] for line in rows.splitlines()
                 if line.startswith(('default ', '0/1 ', '128.0/1 ', '::/1 ', '8000::/1 '))
                 and len(parts := line.split()) >= 4]
    else:
        rows = host.linux('ip', '-o', '-4', 'route', 'show', 'table', 'all') + '\n' + host.linux(
            'ip', '-o', '-6', 'route', 'show', 'table', 'all')
        names = re.findall(r'^(?:default|0\.0\.0\.0/1|128\.0\.0\.0/1|::/1|8000::/1) .*?\bdev (\S+)', rows, re.M)
    for name in dict.fromkeys(names):
        report.add('route', 'active', label(name), owner=name)
    if not names:
        report.add('route', 'missing')


def _adapters(host, report, mac):
    raw = host.read('/sbin/ifconfig', '-a') if mac else host.linux('ip', '-o', 'link', 'show')
    names = re.findall(r'^(?:\d+: )?([^:\s]+): (?:flags=\d+)?<([^>]+)>', raw, re.M)
    if not names:
        raise ValueError
    seen = False
    for name, flags in names:
        if VPN.search(name):
            report.add('adapter', 'active' if 'UP' in flags.split(',') else 'off', label(name), owner=name)
            seen = True
    if not seen:
        report.add('adapter', 'off')


def _mac_policy(host):
    status = host.read('/usr/bin/profiles', 'status', '-type', 'enrollment')
    if not re.search(r'^MDM enrollment:\s*No\s*$', status, re.M | re.I) or re.search(r':\s*Yes', status, re.I):
        return 'managed'
    profiles = host.read('/usr/bin/profiles', 'list', '-type', 'configuration')
    if not re.match(r'There are no (?:configuration )?profiles installed\b', profiles, re.I):
        return 'managed'
    # Unlike `profiles list`, system_profiler also reports device profiles to an ordinary user.
    data = json.loads(host.read('/usr/sbin/system_profiler', 'SPConfigurationProfileDataType', '-json'))
    if type(data) is not dict or type(data.get('SPConfigurationProfileDataType')) is not list:
        raise ValueError
    return '' if not data['SPConfigurationProfileDataType'] else 'managed'


def _mac_switch(host, report, name, device, option):
    is_pac = option == 'autoproxyurl'
    result = host.read(setup.TOOL, '-get' + option, name)
    fields = dict(line.split(': ', 1) for line in result.splitlines() if ': ' in line)
    if fields['Enabled'] not in ('Yes', 'No'):
        raise ValueError
    on = fields['Enabled'] == 'Yes'
    raw = fields.get('URL', '') if is_pac else fields.get('Server', '') + ':' + fields.get('Port', '')
    safe = raw not in ('', '(null)', ':0') and (is_pac or fields.get('Authenticated Proxy Enabled') == '0')

    def write(value):
        if type(value) is not bool or host.read(setup.TOOL, '-get' + option, name) != result:
            raise ValueError
        switch = '-setautoproxystate' if is_pac else '-set' + option + 'state'
        report.before_write()
        host.read(setup.TOOL, switch, name, 'on' if value else 'off')

    detail = name + {'webproxy': ' HTTP', 'securewebproxy': ' HTTPS', 'socksfirewallproxy': ' SOCKS',
                     'autoproxyurl': ''}[option]
    report.proxy('pac' if is_pac else 'proxy', raw, on, name=name, detail=detail, scope=[device, option, raw],
                 value=on, target=False, write=write if safe else None, allowed=on)


def _mac_dns(host, report, name, device):
    backend = MacServices(host.execute)
    before = backend.read([name])

    def write(values):
        if (type(values) is not list or len(values) > 16 or
                not all(type(ip) is str and local_dns(ip) for ip in values) or backend.read([name]) != before):
            raise ValueError
        report.before_write()
        backend.write(before, {name: values})

    report.dns(name, before[name], scope=device, value=before[name], target=[], write=write)


def _mac(host, report):
    try:
        report.blocked = _mac_policy(host)
    except ERRORS:
        report.blocked = 'unknown'
    rows = setup._ROW.findall(host.read(setup.TOOL, '-listnetworkserviceorder'))
    active = {r['detail'] for r in report.rows if r['kind'] == 'route'}
    found = False
    for number, name, device in rows[:32]:
        if (number == '*' or device not in active or not re.fullmatch(r'en\d+', device)
                or not label(name) or name.startswith('-') or name != name.strip()
                or sum(other.casefold() == name.casefold() for _, other, _ in rows) != 1):
            continue
        found = True
        for option in ('webproxy', 'securewebproxy', 'socksfirewallproxy', 'autoproxyurl'):
            report.check('pac' if option == 'autoproxyurl' else 'proxy',
                         lambda: _mac_switch(host, report, name, device, option))
        report.check('dns', lambda: _mac_dns(host, report, name, device))
    if not found:
        report.add('proxy', 'unknown')
        report.add('pac', 'unknown')


def _mac_live(host, report):
    raw = host.read('/usr/sbin/scutil', '--proxy')
    flags = dict(re.findall(r'^\s*(\w+)\s+:\s+(.+)$', raw, re.M))
    has_proxy = any(r['kind'] == 'proxy' and r['state'] != 'unknown' for r in report.rows)
    has_active_proxy = any(r['kind'] == 'proxy' and r['state'] not in ('unknown', 'off') for r in report.rows)
    if not has_active_proxy:
        for scheme in ('HTTP', 'HTTPS', 'SOCKS'):
            active = flags.get(scheme + 'Enable') == '1'
            if has_proxy and not active:
                continue
            server, port = flags.get(scheme + 'Proxy', ''), flags.get(scheme + 'Port', '')
            report.proxy('proxy', server + ':' + port, active, detail=scheme)
    if flags.get('ProxyAutoDiscoveryEnable') == '1' or (
            flags.get('ProxyAutoConfigEnable') == '1'
            and not any(r['kind'] == 'pac' and r['state'] not in ('unknown', 'off') for r in report.rows)):
        report.add('pac', 'active', 'WPAD / PAC')


def _linux_proxy(host, report):
    schema = 'org.gnome.system.proxy'

    def settings():
        # Never ask for authentication fields.
        def get(suffix, key):
            return host.linux('gsettings', 'get', schema + suffix, key).strip("'")
        addresses = []
        for scheme in ('.http', '.https', '.socks', '.ftp'):
            server = get(scheme, 'host')
            if server:
                port = get(scheme, 'port').split()[-1]
                addresses.append((scheme, server, port))
        return get('', 'mode'), addresses, get('', 'autoconfig-url')

    mode, servers, pac = settings()
    if mode not in ('auto', 'manual', 'none'):
        raise ValueError
    if host.linux('gsettings', 'writable', schema, 'mode') != 'true':
        report.blocked = 'managed'
    scope = 'gnome'
    if host.runner is run:
        try:
            scope = gnome._desktop_scope()
        except gnome.ProxyError:
            scope = None

    def write(value):
        if (value not in ('none', 'auto', 'manual') or settings() != (mode, servers, pac) or
                host.linux('gsettings', 'writable', schema, 'mode') != 'true'):
            raise ValueError
        report.before_write()
        host.linux('gsettings', 'set', schema, 'mode', value)

    # The same mode switch controls manual proxy and PAC. Only one can be active.
    manual = ';'.join(f'{server}:{port}' for _, server, port in servers)
    for kind, active, address in (('proxy', 'manual', manual), ('pac', 'auto', pac)):
        report.proxy(kind, address, mode == active, value=mode, target='none', scope=[scope, servers, pac],
                     write=write if scope and address else None, allowed=mode == active)


def _nm_profile(backend, user, ident, device, report):
    # A shared or administrator-owned connection is for inspection only.
    def read():
        result = backend._nmcli('-g', 'connection.permissions,ipv4.method,ipv4.ignore-auto-dns,ipv4.dns',
                                'connection', 'show', 'uuid', ident)
        if not result:
            raise ValueError
        lines = result.splitlines()
        if len(lines) == 3 and result.endswith('\n'):
            lines.append('')
        if len(lines) != 4:
            raise ValueError
        rights, method, ignore, dns = lines
        if method not in ('auto', 'dhcp') or ignore not in ('yes', 'no'):
            raise ValueError
        addresses = backend._clean('ipv4.dns', dns)
        return rights, method, ignore, addresses

    rights, method, ignore, addresses = read()
    ips = addresses.split(',') if addresses else []
    if rights.rstrip(':') != 'user:' + user or not user:
        if ips:
            report.dns(device, ips)
        return

    def write(value):
        if (type(value) is not list or len(value) != 2 or value[0] not in ('yes', 'no') or type(value[1]) is not str
                or value[1] and not all(local_dns(ip) and ':' not in ip for ip in value[1].split(','))
                or backend._active().get(ident) != device or read() != (rights, method, ignore, addresses)):
            raise ValueError
        keys = [ident + '/ipv4.ignore-auto-dns', ident + '/ipv4.dns']
        report.before_write()
        backend.write(dict(zip(keys, (ignore, addresses))), dict(zip(keys, value)))

    report.dns(device, ips, scope=[ident, rights, method], value=[ignore, addresses], target=['no', ''], write=write)


def _linux_dns(host, report):
    from proxy_workbench.network.dns import system

    tool = system.tool if host.runner is run else lambda name: '/usr/bin/' + name
    backend = NetworkManager(host.execute, tool=tool)
    try:
        active = backend._active()
    except ERRORS:
        return
    if not active:
        return
    user = host.linux('id', '-un')
    for ident, device in list(active.items())[:12]:
        if re.fullmatch('[0-9a-fA-F-]{36}', ident) and label(device) and not device.startswith('-'):
            report.check('dns', lambda: _nm_profile(backend, user, ident, device, report))


def _dns(host, report, mac):
    if mac:
        raw = host.read('/usr/sbin/scutil', '--dns')
        ips = re.findall(r'nameserver\[\d+\]\s+:\s+(\S+)', raw)
    else:
        try:
            raw = host.linux('resolvectl', 'dns')
            ips = [ip.split('#')[0] for line in raw.splitlines() for ip in line.partition(':')[2].split()]
        except ERRORS:
            raw = host.linux('cat', '/etc/resolv.conf')
            ips = re.findall(r'^\s*nameserver\s+(\S+)', raw, re.M)
    values = list(dict.fromkeys(ips))
    if values:
        report.dns('', values[:16])
    else:
        report.add('dns', 'missing')


def _read_startup_file(path):
    info = path.lstat()
    reparse = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or getattr(info, 'st_file_attributes', 0) & reparse or info.st_size > 32768):
        return None
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(info, opened):
            return None
        raw = stream.read(32769)
    return raw if len(raw) <= 32768 else None


def _startup(host, report, mac):
    folder = host.home / ('Library/LaunchAgents' if mac else '.config/autostart')
    try:
        info = folder.lstat()
    except OSError:
        return
    if not stat.S_ISDIR(info.st_mode):
        return
    suffix = '.plist' if mac else '.desktop'

    def candidates(files):
        for entry in files:
            if host.stopped() or time.monotonic() >= host.deadline:
                return
            if entry.name.endswith(suffix):
                yield entry.name

    # Keep the same alphabetical sample without loading an entire directory.
    with os.scandir(folder) as files:
        entries = heapq.nsmallest(64, candidates(files))
    for filename in entries:
        if host.stopped() or time.monotonic() >= host.deadline:
            return
        path = folder / filename
        try:
            raw = _read_startup_file(path)
            if raw is None:
                continue
            if mac:
                data = plistlib.loads(raw)
                if type(data) is not dict or data.get('Disabled') is True:
                    continue
                name = str(data.get('Label') or path.stem)
                parts = []
                if type(data.get('Program')) is str:
                    parts.append(data['Program'])
                if type(data.get('ProgramArguments')) is list:
                    parts.extend(item for item in data['ProgramArguments'] if type(item) is str)
                cmd = ' '.join(parts)
            else:
                text = raw.decode('utf-8', 'replace')
                if re.search(r'^\s*(?:Hidden\s*=\s*true|X-GNOME-Autostart-enabled\s*=\s*false)\s*$', text, re.M | re.I):
                    continue
                name_match = re.search(r'^\s*Name\s*=\s*(.+?)\s*$', text, re.M)
                exec_match = re.search(r'^\s*Exec\s*=\s*(.+?)\s*$', text, re.M)
                name = name_match[1] if name_match else path.stem
                cmd = exec_match[1] if exec_match else ''
            combined = name + ' ' + cmd
            if VPN.search(combined) or _WRITES.search(cmd):
                report.add('startup', 'writer' if _WRITES.search(cmd) else 'suspect', label(name), owner=combined)
        except (*ERRORS, ExpatError):
            continue


def inspect(host, report):
    mac = host.platform == 'darwin'
    try:
        _listeners(host, report, mac)
    except ERRORS:
        pass
    report.check('route', lambda: _routes(host, report, mac))
    report.check('adapter', lambda: _adapters(host, report, mac))
    report.check('service', lambda: _services(host, report, mac))
    try:
        _startup(host, report, mac)
    except ERRORS:
        pass
    if mac:
        report.check('proxy', lambda: _mac(host, report))
        report.check('proxy', lambda: _mac_live(host, report))
    else:
        report.check('proxy', lambda: _linux_proxy(host, report))
        report.check('dns', lambda: _linux_dns(host, report))
        if not any(r['kind'] == 'pac' for r in report.rows):
            report.add('pac', 'unknown')
    report.check('dns', lambda: _dns(host, report, mac))
