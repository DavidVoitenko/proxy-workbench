"""Verify the embedded Windows publisher independently of SignTool's policy check."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import zlib

# Machine-readable identity and file digest under one read lock. Never interpolate
# paths into PowerShell source or infer a publisher from localized SignTool output.
_REPORT = r"""
$ErrorActionPreference = 'Stop'
$file = [IO.File]::OpenRead($env:PWB_EXE)
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $sign = Microsoft.PowerShell.Security\Get-AuthenticodeSignature -LiteralPath $env:PWB_EXE
    if ($sign.Status.ToString() -cne 'Valid' -or $sign.SignatureType.ToString() -cne 'Authenticode') {
        throw 'Invalid embedded signature'
    }
    [Console]::WriteLine($sign.SignerCertificate.Thumbprint)
    [Console]::WriteLine([BitConverter]::ToString($sha.ComputeHash($file)).Replace('-', ''))
    [Console]::WriteLine([int]($null -ne $sign.TimeStamperCertificate))
} finally {
    $sha.Dispose()
    $file.Dispose()
}
"""


class SigningError(Exception):
    """The release cannot be attributed to the requested signing certificate."""


def thumbprint(value):
    if not isinstance(value, str) or not re.fullmatch('[a-fA-F0-9]{40}', value):
        raise SigningError('Expected a 40-digit hexadecimal Windows certificate thumbprint.')
    return value.upper()


def tools():
    # Use the same system PowerShell and machine-installed SDK as Desktop updates.
    from proxy_workbench.desktop.updates.desktop_windows import _tools
    try:
        return _tools()
    except (ImportError, OSError, ValueError):
        raise SigningError('Windows PowerShell and the Windows x64 SDK are required.') from None


def find_sdk(name):
    if name == 'signtool':
        try:
            return tools()[1]
        except SigningError:
            return None


def sdk_runner(command):
    system, tool = tools()
    return subprocess.run([str(tool), *command[1:-1], str(Path(command[-1]).absolute())],
                          cwd=str(system), env=dict(SystemRoot=str(system.parent), PATH=str(system)),
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=60)


def check_publisher(path, expected, digest, *, timestamp):
    expected = thumbprint(expected)
    system, _ = tools()
    shell = system / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    env = dict(SystemRoot=str(system.parent), PATH=str(system),
               PSModulePath=str(shell.parent / 'Modules'), PWB_EXE=str(path.absolute()))
    try:
        done = subprocess.run([str(shell), '-NoProfile', '-NonInteractive', '-Command', _REPORT],
                              cwd=str(system), env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        raise SigningError(f'{path.name}: cannot read the Authenticode publisher.') from None
    lines = done.stdout.splitlines()
    if (done.returncode or done.stderr or len(lines) != 3 or lines[0] != expected.encode('ascii')
            or lines[1] != digest.upper().encode('ascii') or lines[2] != (b'1' if timestamp else b'0')):
        raise SigningError(f'{path.name}: cannot confirm the publisher, file digest or timestamp state.')


def verify_signed_set(manifest, directory, required_publisher, *, platform=None):
    """Check all distributed executables, including both copies in the portable ZIP."""
    from package_managers import (CLI_EXE, GUI_EXE, PackageManagerError, inspect_portable_zip)

    if (platform or sys.platform) != 'win32':
        raise SigningError('Windows is required to verify Authenticode.')
    signing = manifest.get('signing')
    installer = manifest.get('installer')
    if (not isinstance(signing, dict) or type(signing.get('timestamped')) is not bool
            or not isinstance(installer, dict) or type(installer.get('built')) is not bool):
        raise SigningError('Invalid Windows signing or installer record.')
    publisher = thumbprint(signing.get('thumbprint'))
    timestamp = signing['timestamped']
    if not timestamp and manifest.get('channel') != 'local':
        raise SigningError('Only local builds can omit the timestamp.')
    if required_publisher is not None:
        if publisher != thumbprint(required_publisher) or not timestamp or not installer['built']:
            raise SigningError('A timestamped Windows release with the expected publisher and setup is required.')
    prefix = f"proxy-workbench-{manifest['version']}-windows-x64"
    archive = prefix + '-portable.zip'
    executables = [GUI_EXE, CLI_EXE]
    if installer['built']:
        executables.append(prefix + '-setup.exe')
    entries = {item['name']: item for item in manifest['artifacts']}
    if set(entries) != {*executables, archive} or entries[archive]['signature']['signed']:
        raise SigningError('Unexpected or incomplete signed Windows release.')
    records = signing.get('per_executable')
    if not isinstance(records, dict) or set(records) != set(executables):
        raise SigningError('Incomplete Windows publisher records.')
    for name in executables:
        entry = entries[name]
        signature = entry['signature']
        if (not signature['signed'] or signature.get('kind') != 'authenticode'
                or records[name] != dict(signature, sha256=entry['sha256'])):
            raise SigningError(f'{name}: missing or inconsistent Authenticode record.')
        check_publisher(Path(directory) / name, publisher, entry['sha256'], timestamp=timestamp)
    try:
        inspect_portable_zip(Path(directory) / archive,
                             {name: entries[name]['sha256'] for name in (GUI_EXE, CLI_EXE)})
    except (PackageManagerError, ValueError, EOFError, zlib.error) as exc:
        raise SigningError(f'Cannot verify signed portable ZIP: {exc}') from None


def numeric_version(version):
    core = re.match(r'^(\d+)\.(\d+)\.(\d+)', version)
    if not core or max(map(int, core.groups())) > 65535:
        raise SigningError('Invalid Windows version.')
    return (*map(int, core.groups()), 0)


def version_info(filename):
    """PyInstaller version file for the Foundation's product restrictions."""
    from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION

    numbers = numeric_version(PRODUCT_VERSION)
    strings = {'ProductName': PRODUCT_NAME, 'ProductVersion': PRODUCT_VERSION,
               'FileVersion': PRODUCT_VERSION, 'OriginalFilename': filename,
               'FileDescription': PRODUCT_NAME, 'CompanyName': PRODUCT_NAME + ' contributors'}
    fields = ', '.join(f'StringStruct({key!r}, {value!r})' for key, value in strings.items())
    return (f'VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), '
            f'kids=[StringFileInfo([StringTable("040904b0", [{fields}])]), '
            'VarFileInfo([VarStruct("Translation", [1033, 1200])])])')
