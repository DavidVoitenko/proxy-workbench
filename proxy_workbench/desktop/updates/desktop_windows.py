"""Verify signed Windows builds and preserve the previous GUI before setup."""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path
from subprocess import DEVNULL, SubprocessError, run

from .. import host as desktop
from proxy_workbench.vpn import distribution as vpn_distribution, local_routes as vpn_local_routes
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION

_HOST = 'windows_signed_app_required'
_SETUP = 'windows_signature_failed'
_TOOL = 'windows_tool_unavailable'

# SignTool verifies policy but does not return a machine-readable identity.
# Use the system cmdlet for the embedded signer. Hold both files open for read
# sharing only and hash both files while the signatures are checked.
_REPORT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
function Fingerprint($path) {
    $sign = Microsoft.PowerShell.Security\Get-AuthenticodeSignature -LiteralPath $path
    if ($sign.Status.ToString() -cne 'Valid' -or $sign.SignatureType.ToString() -cne 'Authenticode') {
        throw 'signature'
    }
    return [BitConverter]::ToString($sha.ComputeHash($sign.SignerCertificate.RawData)).Replace('-', '')
}
$exe = [Diagnostics.Process]::GetProcessById([int]$env:PWB_PID).MainModule.FileName
if (![string]::Equals($exe, $env:PWB_APP, [StringComparison]::OrdinalIgnoreCase)) { exit 10 }
$app = [IO.File]::OpenRead($exe)
$setup = $null
if ($env:PWB_SETUP) { $setup = [IO.File]::OpenRead($env:PWB_SETUP) }
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $appHash = [BitConverter]::ToString($sha.ComputeHash($app)).Replace('-', '')
    if ($appHash -cne $env:PWB_APP_SHA256) { exit 10 }
    $publisher = Fingerprint $exe
    if (!$env:PWB_SETUP) {
        [Console]::WriteLine($publisher)
        return
    }
    $signer = Fingerprint $env:PWB_SETUP
    $info = [Diagnostics.FileVersionInfo]::GetVersionInfo($env:PWB_SETUP)
    $hash = [BitConverter]::ToString($sha.ComputeHash($setup)).Replace('-', '')
    [Console]::WriteLine($publisher)
    [Console]::WriteLine($signer)
    [Console]::WriteLine($hash)
    [Console]::WriteLine($info.ProductName)
    [Console]::WriteLine($info.ProductVersion)
    if ($info.FileDescription -and $info.FileDescription.StartsWith('Proxy Workbench GUI SHA256 ', [StringComparison]::Ordinal)) {
        [Console]::WriteLine($info.FileDescription)
    }
    if ($env:PWB_INSTALLED) {
        [Console]::WriteLine((Fingerprint $env:PWB_INSTALLED))
    }
} finally {
    $sha.Dispose()
    if ($setup) { $setup.Dispose() }
    $app.Dispose()
}
"""


def _tools():
    """Only use the machine-installed x64 SDK and Windows PowerShell, never PATH."""
    import winreg

    system = vpn_local_routes._windows_directory()
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows Kits\Installed Roots') as key:
        root, kind = winreg.QueryValueEx(key, 'KitsRoot10')
    if kind != winreg.REG_SZ or not Path(root).is_absolute() or not re.fullmatch('[a-zA-Z]:', Path(root).drive):
        raise OSError
    sdk = vpn_distribution._local(Path(root) / 'bin')
    for version in sorted(sdk.iterdir(), reverse=True):
        if re.fullmatch(r'10\.0\.[0-9]+\.[0-9]+', version.name):
            tool = vpn_distribution._local(version / 'x64' / 'signtool.exe')
            if tool.is_file():
                return system, tool
    raise OSError


def verify_setup(package, candidate, recheck, *, with_gui=False, installed=None):
    """Pin the signer to the running, independently trusted frozen GUI."""
    if (sys.platform != 'win32' or not package.name.endswith('-windows-x64-setup.exe')
            or package.name != check._target(candidate.version)
            or desktop.compare_versions(candidate.version, PRODUCT_VERSION) <= 0):
        raise check.Refusal('unsupported_desktop_target')
    return _verify(recheck, package, candidate, with_gui=with_gui, installed=installed)


def verify_running(recheck, *, with_pin=False):
    """The one-file GUI embeds PRODUCT_VERSION in the signed executable."""
    if sys.platform != 'win32':
        raise check.Refusal(_HOST)
    publisher, pin = _verify(recheck)
    return (publisher, pin) if with_pin else publisher


def recheck_running(pin):
    """Match the GUI authenticated at startup without contacting certificate services again."""
    host, original, digest = pin
    if (sys.platform != 'win32' or not desktop.frozen()
            or vpn_distribution._local(Path(sys.executable)) != host):
        raise check.Refusal(_HOST)
    check._artifact_digest(host, original, digest)


def preserve_gui(pin, destination, recheck, *, retry=False):
    """Keep the signed one-file GUI independent of the installer's target and the live data."""
    from proxy_workbench.workspace import transfer

    host, original, digest = pin
    recheck()
    recheck_running(pin)
    folder = transfer._local_path(destination.parent)
    if retry:
        # The retry hint is written only after the approved copy was verified.
        # Reopen it under pins and verify again. Never repair a damaged copy.
        vpn_distribution._safe(transfer._local_path(destination).lstat())
    else:
        try:
            folder.mkdir(mode=0o700)
        except FileExistsError:
            raise check.Refusal('output_exists') from None
    directory = folder.lstat()
    vpn_distribution._safe(directory, directory=True)
    if not retry:
        content, info = transfer._read_regular_file(host, original[2])
        if check._file_stamp(info) != original or hashlib.sha256(content).hexdigest() != digest:
            raise check.Refusal('changed_during_check')
        # A crash while writing leaves only an incomplete staging file, never a partial .exe.
        transfer._publish_file(destination, content, directory, recheck)
        del content

    def verify():
        recheck()
        if (not os.path.samestat(directory, transfer._local_path(folder).lstat())
                or list(folder.iterdir()) != [destination]):
            raise check.Refusal('changed_during_check')
        vpn_distribution._safe(destination.lstat())
        check._artifact_digest(destination, check._stamp(destination), digest)
        recheck()

    return verify


def _verify(recheck, package=None, candidate=None, *, with_gui=False, installed=None):
    host = Path(sys.executable)
    if not desktop.frozen() or not host.is_absolute() or host.name.lower() != 'proxy-workbench-gui.exe':
        raise check.Refusal(_HOST)
    try:
        host = vpn_distribution._local(host)
        original = check._stamp(host)
        digest = check._artifact_digest(host, original)
    except (OSError, check.Refusal, vpn_distribution.VpnError):
        raise check.Refusal(_HOST) from None
    try:
        if package is not None:
            package = vpn_distribution._local(package)
    except vpn_distribution.VpnError:
        raise check.Refusal('local_file_required') from None
    try:
        system, tool = _tools()
    except (OSError, ValueError, ImportError):
        raise check.Refusal(_TOOL) from None
    shell = system / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    env = {'SystemRoot': str(system.parent), 'PATH': str(system), 'PSModulePath': str(shell.parent / 'Modules')}

    def probe(argv, **extra):
        recheck()
        check._require_unchanged(host, original)
        try:
            done = run(argv, stdin=DEVNULL, capture_output=True, timeout=60, cwd=str(system), check=False,
                       env=dict(env, **extra), creationflags=0x08000000)
        except (OSError, SubprocessError):
            raise check.Refusal(_TOOL) from None
        recheck()
        check._require_unchanged(host, original)
        return done

    def sdk(command):
        return probe([str(tool), *command[1:]])

    paths = [(host, _HOST)]
    if package is not None:
        paths.append((package, _SETUP))
    if installed is not None:
        paths.append((installed, _SETUP))
    for path, error in paths:
        result = desktop.signature_of(path, platform='win32', finder=lambda _: tool, runner=sdk)
        if not result.signed or result.kind != 'authenticode':
            raise check.Refusal(error)

    report = probe([str(shell), '-NoProfile', '-NonInteractive', '-Command', _REPORT],
                   PWB_PID=str(os.getpid()), PWB_APP=str(host), PWB_APP_SHA256=digest.upper(),
                   PWB_SETUP=str(package) if package is not None else '',
                   PWB_INSTALLED=str(installed) if installed is not None else '')
    if report.returncode == 10:
        raise check.Refusal(_HOST)
    # Inno Setup fills the names of its own file up with spaces to a fixed length.
    lines = [line.rstrip(b' ') for line in report.stdout.splitlines()]
    if package is None:
        if report.returncode or report.stderr or len(lines) != 1 or not re.fullmatch(rb'[A-F0-9]{64}', lines[0]):
            raise check.Refusal(_HOST)
        check._artifact_digest(host, original, digest)
        return lines[0].decode('ascii').lower(), (host, original, digest)
    if installed is not None and (len(lines) != 7 or lines.pop() != lines[0]):
        raise check.Refusal(_SETUP)
    gui = None
    if len(lines) == 6:
        marker = re.fullmatch(rb'Proxy Workbench GUI SHA256 ([a-fA-F0-9]{64})', lines.pop())
        if not marker:
            raise check.Refusal(_SETUP)
        gui = marker.group(1).decode('ascii').lower()
    if (report.returncode or report.stderr or len(lines) != 5
            or not re.fullmatch(rb'[A-F0-9]{64}', lines[0]) or lines[0] != lines[1]):
        raise check.Refusal(_SETUP)
    if lines[2].lower() != candidate.sha256.encode('ascii'):
        raise check.Refusal('changed_during_check')
    if lines[3:] != [PRODUCT_NAME.encode('ascii'), candidate.version.encode('ascii')]:
        raise check.Refusal('windows_product_mismatch')
    check._artifact_digest(host, original, digest)
    result = lines[0].decode('ascii').lower(), (host, original, digest)
    return (*result, gui) if with_gui else result


def watch_setup():
    from .desktop_restart import watch
    return watch()
