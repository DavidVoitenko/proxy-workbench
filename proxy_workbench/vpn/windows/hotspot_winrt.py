"""One fixed Windows PowerShell program. Only the start request carries the temporary password, on stdin."""
from __future__ import annotations

import base64
import json
import subprocess
import threading

from proxy_workbench.unblock.connection import elevated_windows as win
from proxy_workbench.unblock.nodes.profile import DEVICE, INSIDE


_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$want = [Console]::In.ReadLine() | ConvertFrom-Json
function Reply($value) {
    [Console]::WriteLine(($value | ConvertTo-Json -Compress -Depth 3))
    exit 0
}
function Fail($why) { Reply @{problem=$why} }
function Id($nic) { ([guid]$nic.InterfaceGuid).ToString() }
function Digest([string]$text) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $raw = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))
        [BitConverter]::ToString($raw).Replace('-','').ToLowerInvariant()
    } finally { $sha.Dispose() }
}
function Sharing {
    $sharing = New-Object -ComObject HNetCfg.HNetShare
    foreach ($connection in $sharing.EnumEveryConnection) {
        $settings = $sharing.INetSharingConfigurationForINetConnection.Invoke($connection)
        if ($settings.SharingEnabled) {
            $info = $sharing.NetConnectionProps.Invoke($connection)
            @{guid=([guid]$info.Guid).ToString(); kind=[int]$settings.SharingConnectionType}
        }
    }
}
function AwaitResult($operation) {
    $result = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]
    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    $task = $method.MakeGenericMethod($result).Invoke($null, @($operation))
    if (!$task.Wait(8500)) { $operation.Cancel(); Fail 'timeout' }
    if ($task.Result.Status.ToString() -ne 'Success') { Fail 'failed' }
}
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $network = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]
    $tether = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]
    $config = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringSessionAccessPointConfiguration,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]
} catch { Fail 'unsupported' }

$cards = @(Get-NetAdapter -IncludeHidden | Select-Object -First 257)
if ($cards.Count -gt 256) { Fail 'adapter' }
$vpn = @($cards | Where-Object {
    $_.Name -ceq '@DEVICE@' -and !$_.HardwareInterface -and $_.Status -eq 'Up'
})
$profiles = @($network::GetConnectionProfiles() | Where-Object { $_.NetworkAdapter })
$profile = @($profiles | Where-Object {
    $vpn.Count -eq 1 -and $_.NetworkAdapter.NetworkAdapterId -eq [guid]$vpn[0].InterfaceGuid
})
if ($want.op -eq 'stop') {
    # The VPN may have gone away. No other profile is ever used to start sharing.
    if ($profile.Count -ne 1) { $profile = $profiles }
    if (!$profile.Count) { Fail 'adapter' }
    $manager = $tether::CreateFromConnectionProfile($profile[0])
    if ($manager.TetheringOperationalState.ToString() -eq 'On') {
        if ((Digest $manager.GetCurrentAccessPointConfiguration().Ssid) -ne $want.owner) { Fail 'changed' }
        AwaitResult ($manager.StopTetheringAsync())
    }
    if ($manager.TetheringOperationalState.ToString() -ne 'Off' -or @(Sharing).Count -ne 0) { Fail 'changed' }
    Reply @{off=$true; before=(Digest $manager.GetCurrentAccessPointConfiguration().Ssid)}
}
if ($profile.Count -ne 1 -or $vpn.Count -ne 1 -or
    !(Get-NetIPAddress -InterfaceIndex $vpn[0].ifIndex -AddressFamily IPv4 | Where-Object { $_.IPAddress -eq '@INSIDE@' })) {
    Fail 'vpn'
}
$wifi = @($cards | Where-Object {
    !$_.HardwareInterface -and ($_.ComponentID -match 'vwifimp_wfd$' -or
        $_.PnPDeviceID -match '\\vwifimp_wfd\\' -or $_.InterfaceDescription -like 'Microsoft Wi-Fi Direct Virtual Adapter*')
})
if (!$wifi.Count -or $wifi.Count -gt 8) { Fail 'adapter' }
if ($tether::GetTetheringCapabilityFromConnectionProfile($profile[0]).ToString() -ne 'Enabled') { Fail 'adapter' }
$manager = $tether::CreateFromConnectionProfile($profile[0])
if ($want.op -in 'probe','start') {
    if ($manager.TetheringOperationalState.ToString() -ne 'Off' -or @(Sharing).Count -ne 0 -or
        @($wifi | Where-Object { $_.Status -eq 'Up' }).Count) { Fail 'busy' }
    $before = Digest $manager.GetCurrentAccessPointConfiguration().Ssid
    $links = @($wifi | ForEach-Object { [uint64]$_.NetLuid } | Sort-Object -Unique)
    if ($want.op -eq 'probe') {
        Reply @{off=$true; before=$before; vpn=[uint64]$vpn[0].NetLuid; guid=(Id $vpn[0]); wifi=$links}
    }
    if ($before -ne $want.before -or ($links -join ',') -ne ($want.wifi -join ',')) { Fail 'changed' }
}
if ((Id $vpn[0]) -ne $want.guid -or [uint64]$vpn[0].NetLuid -ne $want.vpn) { Fail 'changed' }
if ($want.op -eq 'start') {
    $temporary = $config::new()
    $temporary.Ssid = $want.ssid
    $temporary.Passphrase = $want.password
    $temporary.AuthenticationKind = 'Wpa2'
    AwaitResult ($manager.StartTetheringAsync($temporary))
}
if ($manager.TetheringOperationalState.ToString() -ne 'On' -or
    (Digest $manager.GetCurrentAccessPointConfiguration().Ssid) -ne $want.owner) { Fail 'changed' }
$shares = @(Sharing)
$public = @($shares | Where-Object { $_.kind -eq 0 })
$private = @($shares | Where-Object { $_.kind -eq 1 })
if ($shares.Count -ne 2 -or $public.Count -ne 1 -or $private.Count -ne 1 -or
    $public[0].guid -ne $want.guid) { Fail 'changed' }
$down = @($wifi | Where-Object { (Id $_) -eq $private[0].guid })
if ($down.Count -ne 1) { Fail 'changed' }
Reply @{public=$public[0].guid; private=[uint64]$down[0].NetLuid; owner=$want.owner}
'''.replace('@DEVICE@', DEVICE).replace('@INSIDE@', INSIDE)


def run(op, **fields):
    root = win.system() / 'System32'
    ps = root / 'WindowsPowerShell' / 'v1.0'
    env = dict(win._environment(), PSModulePath=str(ps / 'Modules'))
    command = [str(ps / 'powershell.exe'), '-NoProfile', '-NoLogo', '-NonInteractive', '-EncodedCommand',
               base64.b64encode(_SCRIPT.encode('utf-16le')).decode('ascii')]
    data = json.dumps(dict(op=op, **fields)).encode('ascii') + b'\n'
    if len(data) > 2048:
        raise ValueError
    with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as child:
        timer = threading.Timer(16, child.kill)
        timer.start()
        try:
            with child.stdin:
                child.stdin.write(data)
            out = child.stdout.read(2049)
            if len(out) > 2048 or child.wait(timeout=2):
                raise ValueError
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()
            timer.join()
    return json.loads(out.decode('ascii'))
