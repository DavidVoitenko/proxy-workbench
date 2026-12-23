# SPDX-License-Identifier: AGPL-3.0-only
# Run from a trusted checkout in an ordinary 64-bit Windows PowerShell session.
param(
    [string]$Arch,
    [string]$Kit,
    [string]$Approval,
    [string]$ServiceSha256,
    [string]$ChecksumsSha256,
    [switch]$ConfirmIPv6
)

$ErrorActionPreference = 'Stop'
# The helper uses exit 2 for reported refusals, independently of user preferences.
$PSNativeCommandUseErrorActionPreference = $false

function Stop-Preflight([string]$Code) {
    Write-Output "preflight=blocked reason=$Code"
    exit 2
}

if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or
    [Environment]::OSVersion.Version.Major -lt 10 -or -not [Environment]::Is64BitProcess) {
    Stop-Preflight 'windows_64bit_required'
}
if ($args.Count -ne 0 -or $Arch -cnotin @('amd64', 'arm64', 'amd64-compatible') -or -not $Kit -or -not $Approval -or
    $ServiceSha256 -cnotmatch '\A[0-9a-fA-F]{64}\z' -or $ChecksumsSha256 -cnotmatch '\A[0-9a-fA-F]{64}\z') {
    Stop-Preflight 'invalid_arguments'
}

try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Stop-Preflight 'ordinary_user_required'
    }
    # Use the same trusted local Python environment as the offline kit verifier.
    $helper = Join-Path $PSScriptRoot 'preflight.py'
    $python = (Get-Command -Name python.exe -CommandType Application -ErrorAction Stop |
        Select-Object -First 1).Source
    $helperArgs = @($Arch, $Kit, $Approval, $ServiceSha256, $ChecksumsSha256)
    if ($ConfirmIPv6) { $helperArgs += '--confirm-ipv6' }
    $result = & $python -I -B $helper @helperArgs 2>$null
    if ($LASTEXITCODE -eq 2 -and $result -is [string] -and $result -cmatch '\A[a-z0-9_]{3,64}\z') {
        Stop-Preflight $result
    }
    if ($LASTEXITCODE -ne 0 -or $result -isnot [string] -or $result -cne 'verified') {
        Stop-Preflight 'verifier_unavailable'
    }
} catch {
    Stop-Preflight 'verifier_unavailable'
}

try {
    if ((Get-Service -Name BFE -ErrorAction Stop).Status -ne 'Running') {
        Stop-Preflight 'base_filtering_engine_stopped'
    }
} catch {
    Stop-Preflight 'base_filtering_engine_unknown'
}
try {
    $root = [Environment]::GetFolderPath('ProgramFiles')
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($root))
    if ($drive.DriveType -ne 'Fixed') { Stop-Preflight 'fixed_disk_required' }
    if ([IO.Directory]::GetFileSystemEntries($root, 'ProxyWorkbenchTunnel').Length -ne 0) {
        Stop-Preflight 'installation_path_exists'
    }
} catch {
    Stop-Preflight 'program_files_unknown'
}
try {
    if ([Diagnostics.Process]::GetProcessesByName('mihomo').Length -ne 0) {
        Stop-Preflight 'mihomo_running'
    }
} catch {
    Stop-Preflight 'process_query_failed'
}

$native = if ($Arch -ceq 'amd64-compatible') { 'amd64' } else { $Arch }
Write-Output "preflight=ok windows=$native service=$native mihomo=$Arch embedded_wintun=$native installed=false"
exit 0
