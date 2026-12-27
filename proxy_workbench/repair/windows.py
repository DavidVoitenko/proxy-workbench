"""Static PowerShell inventory. Command lines are classified on the computer and never returned."""
from __future__ import annotations

import json
import re

from proxy_workbench.network import system_proxy_windows as win
from proxy_workbench.network.dns import system
from proxy_workbench.unblock.nodes.model import UnblockError

from . import antivirus
from .findings import VPN, label, local_dns

_SCAN = antivirus.WINDOWS + r'''
function TryRead([scriptblock]$read) {
  try { & $read } catch { $null }
}
$settings = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
$vpn = 'vpn|wireguard|tailscale|warp|cloudflare|clash|mihomo|sing-box|v2ray|xray|hiddify|amnezia|mullvad|outline|psiphon|shadowsocks|proxifier|proxy|wintun|forticlient|anyconnect'
$writes = 'ProxyEnable|ProxyServer|AutoConfigURL|winhttp\s+set\s+proxy|Set-ItemProperty.*Internet Settings|reg(?:\.exe)?\s+add.*Internet Settings'
function Candidate($name, $cmd) {
  if (($name -match $vpn) -or ($cmd -match $vpn) -or ($cmd -match $writes)) {
    $brand = [regex]::Match($cmd, $vpn, 'IgnoreCase').Value
    @{ name = [string]$name; brand = $brand; writes = [bool]($cmd -match $writes) }
  }
}
$managed = TryRead {
  $policy = (Get-CimInstance Win32_ComputerSystem).PartOfDomain
  if ($null -eq $policy) { throw 'unknown' }
  foreach ($hive in 'HKLM:', 'HKCU:') {
    foreach ($p in '\Software\Policies\Microsoft\Windows\CurrentVersion\Internet Settings',
        '\Software\Policies\Microsoft\Internet Explorer\Control Panel',
        '\Software\Policies\Microsoft\Windows NT\DNSClient', '\Software\Policies\Microsoft\Windows\Windows Subsystem for Linux') {
      if (Test-Path -LiteralPath ($hive+$p)) { $policy = $true }
    }
  }
  $mdm = 'HKLM:\SOFTWARE\Microsoft\Provisioning\OMADM\Accounts'
  if ((Test-Path $mdm) -and @(Get-ChildItem $mdm).Count) { $policy = $true }
  [bool]$policy
}
$proxy = TryRead {
  $s = Get-ItemProperty -LiteralPath $settings
  @{ on = [bool]$s.ProxyEnable; server = [string]$s.ProxyServer; pac = [bool]$s.AutoConfigURL
     detect = [bool]$s.AutoDetect; scope = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value }
}
$nic = TryRead { @{ items = @(Get-NetAdapter -IncludeHidden | Select-Object -First 100 | ForEach-Object {
  @{name=[string]$_.Name; description=[string]$_.InterfaceDescription; on=($_.Status -eq 'Up')}
}) } }
$routes = TryRead { @{ items = @(Get-NetRoute | Where-Object { $_.DestinationPrefix -in '0.0.0.0/0','::/0' } |
  Select-Object -First 32 |
  ForEach-Object { @{name=[string]$_.InterfaceAlias; on=($_.State -ne 'Dead')} }) } }
$dns = TryRead { @{ items = @(Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' } |
  Select-Object -First 24 | ForEach-Object {
    $id = ([guid]$_.NetAdapter.InterfaceGuid).ToString('B')
    $ips = @((Get-DnsClientServerAddress -InterfaceIndex $_.InterfaceIndex).ServerAddresses | Where-Object { $_ })
    $path = 'HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\'+$id
    $v4 = [string](Get-ItemProperty -LiteralPath $path -ErrorAction SilentlyContinue).NameServer
    $v6 = [string](Get-ItemProperty -LiteralPath ($path.Replace('Tcpip','Tcpip6')) -ErrorAction SilentlyContinue).NameServer
    @{name=[string]$_.InterfaceAlias; guid=$id; ips=$ips; static=$v4; hardware=($_.NetAdapter.HardwareInterface -and !$v6)}
  }) } }
$rules = TryRead { @(Get-DnsClientNrptPolicy -Effective).Count }
$startup = TryRead { @{ items = @(Get-CimInstance Win32_StartupCommand |
  ForEach-Object { Candidate $_.Name $_.Command } | Select-Object -First 32) } }
$tasks = TryRead { @{ items = @(Get-ScheduledTask | Where-Object { $_.State -ne 'Disabled' } |
  ForEach-Object { $n = $_.TaskName; foreach ($a in $_.Actions) { Candidate $n ($a.Execute+' '+$a.Arguments) } } |
  Select-Object -First 32) } }
$services = TryRead { @{ items = @(Get-Service | Where-Object { ($_.Name+' '+$_.DisplayName) -match $vpn } |
  Select-Object -First 32 | ForEach-Object { @{ name=[string]$_.DisplayName; on=($_.Status -eq 'Running') } }) } }
$wsl = TryRead { [bool](@(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' -ErrorAction SilentlyContinue |
  Where-Object { $_.GetValue('Version') -eq 2 }).Count) }
$winhttp = TryRead {
  $text = (& "$env:SystemRoot\System32\netsh.exe" winhttp show proxy) -join ' '
  if ($LASTEXITCODE -eq 0) { [regex]::Match($text,'[a-zA-Z0-9._\-\[\]:]+:\d{1,5}').Value }
}
@{ antivirus=@($av); managed=$managed; proxy=$proxy; adapter=$nic; route=$routes; dns=$dns; nrpt=$rules; startup=$startup; task=$tasks
   service=$services; wsl=$wsl; build=[int][Environment]::OSVersion.Version.Build; winhttp=$winhttp
   ports=TryRead { @{ items=@(Get-NetTCPConnection -State Listen | Select-Object -First 2048 -ExpandProperty LocalPort) } }
   resolver=TryRead { [bool](@(Get-NetUDPEndpoint | Where-Object { $_.LocalPort -eq 53 }).Count) }
} | ConvertTo-Json -Depth 6 -Compress
'''

_DNS = r'''
$nic = @(Get-NetAdapter | Where-Object { $_.HardwareInterface -and $_.InterfaceGuid -eq $want.guid -and $_.Status -eq 'Up' })
if ($nic.Count -ne 1) { throw 'changed' }
$path = 'HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\'+$want.guid
$current = [string](Get-ItemProperty -LiteralPath $path).NameServer
$v6 = [string](Get-ItemProperty -LiteralPath ($path.Replace('Tcpip','Tcpip6')) -ErrorAction SilentlyContinue).NameServer
if ($v6 -or $current -ne $want.before) { throw 'changed' }
if ($want.after) {
  Set-DnsClientServerAddress -InterfaceIndex $nic[0].ifIndex -ServerAddresses @($want.after)
} else {
  Set-DnsClientServerAddress -InterfaceIndex $nic[0].ifIndex -ResetServerAddresses
}
'''


def _toggle(proxy, value, before_write):
    # Reuse the WinINet adapter's transacted comparison. Only flip the enable bit.
    try:
        if type(value) is not bool or value == proxy['on']:
            raise ValueError
        native = win._Native()
        with native.transaction(write=True) as tx:
            current, active = win._views(tx)
            if (not win._supported(current) or current.scope != 'windows:' + proxy['scope'] + ':default-lan'
                    or current.fields.get('ProxyEnable') != int(proxy['on'])
                    or current.fields.get('ProxyServer') != proxy['server']
                    or active != win._active(current.fields)):
                raise ValueError
            after = dict(current.fields, ProxyEnable=int(value))
            before_write()
            if not win.Operations._publish(tx, current, active, after):
                raise ValueError
        native.notify()
    except (OSError, ValueError, win.ProxyError):
        raise UnblockError('settings_changed') from None


def _flag(value):
    if type(value) is not bool:
        raise ValueError
    return value


def _items(data, name):
    items = data[name]['items']
    if type(items) is not list:
        raise ValueError
    return items


def _dns(host, report, row):
    name, guid, ips, old = row['name'], row['guid'], row['ips'], row['static']
    if type(ips) is not list or type(old) is not str:
        raise ValueError
    if (row['hardware'] is True and re.fullmatch(r'\{[\da-fA-F]{8}(?:-[\da-fA-F]{4}){3}-[\da-fA-F]{12}\}', guid)
            and (not old or ips == [old] and local_dns(old)) and ':' not in old):
        def write(value):
            if type(value) is not str or value and not (local_dns(value) and ':' not in value):
                raise ValueError
            if system.powershell(host.execute, _DNS, dict(guid=guid, before=old, after=value)).code:
                raise UnblockError('write_failed')
        report.dns(name, ips, scope=guid, value=old, target='', write=write, eligible=bool(old))
    else:
        report.dns(name, ips)


def inspect(host, report):
    done = system.powershell(host.execute, _SCAN, {})
    if done.code:
        raise ValueError
    data = json.loads(done.out)
    if type(data) is not dict:
        raise ValueError
    report.antivirus = antivirus.products(data.get('antivirus'))
    if data.get('managed') is not False or type(data.get('nrpt')) is not int or data['nrpt'] != 0:
        report.blocked = 'managed' if data.get('managed') or data.get('nrpt') else 'unknown'
    ports = (data.get('ports') or {}).get('items')
    if type(ports) is list and len(ports) < 2048 and all(type(p) is int for p in ports):
        report.listeners = set(ports)
    if type(data.get('resolver')) is bool:
        report.dns_listener = data['resolver']

    def proxy():
        item = data['proxy']
        on, server = _flag(item['on']), item['server']
        pac = _flag(item['pac']) or _flag(item['detect'])
        report.add('pac', 'active' if pac else 'off')
        if type(server) is not str or len(server) > 1024:
            raise ValueError
        try:
            win.Windows.validate(dict(ProxyEnable=int(on), ProxyServer=server))
            safe = bool(server and not pac and type(item['scope']) is str and re.fullmatch(r'S-1-[0-9-]{1,158}', item['scope']))
        except win.ProxyError:
            safe = False
        report.proxy('proxy', server, on, allowed=on, value=on, target=False, scope=[item['scope'], server],
                     write=(lambda value: _toggle(item, value, report.before_write)) if safe else None)
    report.check('proxy', proxy)
    http = data.get('winhttp')
    if type(http) is str:
        report.proxy('winhttp', http, bool(http))
    else:
        report.add('winhttp', 'unknown')
    rules = data.get('nrpt')
    report.add('nrpt', 'unknown' if type(rules) is not int else 'active' if rules else 'off',
               str(rules) if type(rules) is int else '')

    def group(kind):
        rows = _items(data, kind)
        seen = False
        for row in rows[:100]:
            name = label(row['name'])
            owner = name + ' ' + label(row.get('description', row.get('brand', '')))
            if kind == 'adapter' and not VPN.search(owner):
                continue
            if kind == 'dns':
                _dns(host, report, row)
            elif kind in ('startup', 'task'):
                report.add(kind, 'writer' if _flag(row['writes']) else 'suspect', name, owner=owner)
            else:
                report.add(kind, 'active' if _flag(row['on']) else 'off', name, owner=owner)
            seen = True
        if not seen:
            report.add(kind, 'missing' if kind in ('route', 'dns') else 'off')

    for kind in ('dns', 'route', 'adapter', 'service', 'startup', 'task'):
        report.check(kind, lambda: group(kind))
    if data.get('wsl') is True and type(data.get('build')) is int and data['build'] >= 22621:
        from .profiles import wsl
        report.check('wsl', lambda: wsl(host, report))
    else:
        report.add('wsl', 'off' if data.get('wsl') is False else 'unknown')
