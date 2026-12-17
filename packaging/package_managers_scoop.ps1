# Invoked by package_managers_scoop.py with a clean process environment.
$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or $env:SCOOP -ne (Join-Path $PWD 'scoop')) {
    throw 'Expected an isolated Windows Scoop root'
}
$core = "$env:SCOOP\apps\scoop\current"
$scoop = "$core\bin\scoop.ps1"
$manifest = "$env:SCOOP\buckets\review\bucket\proxy-workbench.json"
$text = Get-Content -LiteralPath $manifest -Raw
if (-not (Test-Json -Json $text -SchemaFile "$core\schema.json")) {
    throw 'Scoop schema rejected the generated manifest'
}
$package = ConvertFrom-Json -InputObject $text
$zip = $package.architecture.'64bit'
$pin = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash

# Preserve native shim/shortcut creation, redirect its destinations and fail
# closed on a cache miss. These aliases exist only in this PowerShell process.
function Get-TemporaryMenu { Join-Path (Split-Path $env:SCOOP) 'menu' }
function Get-TemporaryPath {
    param([string]$Name, [switch]$Global)
    if ($Name -ne 'PATH') { throw 'Unexpected environment lookup' }
    $env:PATH
}
function Stop-ExternalChange { throw 'Unexpected registry change or download' }
Set-Alias -Name shortcut_folder -Value Get-TemporaryMenu -Option 'ReadOnly,AllScope'
Set-Alias -Name Get-EnvVar -Value Get-TemporaryPath -Option 'ReadOnly,AllScope'
Set-Alias -Name Set-EnvVar -Value Stop-ExternalChange -Option 'ReadOnly,AllScope'
Set-Alias -Name Start-Download -Value Stop-ExternalChange -Option 'ReadOnly,AllScope'
$env:PATH = "$env:SCOOP\shims;$env:PATH"
'{"aria2-enabled":false}' | Set-Content -LiteralPath "$env:SCOOP\config.json" -Encoding utf8
. "$core\lib\core.ps1"
$cached = cache_path 'proxy-workbench' $package.version $zip.url
Move-Item -LiteralPath '.\input.zip' -Destination $cached
if ((Get-FileHash -LiteralPath $cached -Algorithm SHA256).Hash -ne $zip.hash) {
    throw 'Portable ZIP differs from the generated manifest'
}

$app = "$env:SCOOP\apps\proxy-workbench"
$shim = "$env:SCOOP\shims\proxy-workbench"
$link = "$(Get-TemporaryMenu)\Proxy Workbench.lnk"
& $scoop install --no-update-scoop --independent --arch 64bit review/proxy-workbench
if ($LASTEXITCODE -ne 0) { throw 'Scoop install failed' }
try {
    $target = "$app\current\proxy-workbench-gui.exe"
    if (-not (Test-Path -LiteralPath $target -PathType Leaf) -or
        -not (Test-Path -LiteralPath $link -PathType Leaf) -or
        (New-Object -ComObject WScript.Shell).CreateShortcut($link).TargetPath -ne $target) {
        throw 'Missing or incorrect Scoop GUI shortcut'
    }
    if ((Get-Command proxy-workbench.exe -CommandType Application).Source -ne "$shim.exe") {
        throw 'Scoop did not expose the expected shim'
    }
    $reported = & "$shim.exe" --version
    if ($LASTEXITCODE -ne 0 -or ($reported -join "`n") -cne "Proxy Workbench $($package.version)") {
        throw 'Unexpected CLI result via Scoop shim'
    }
} finally {
    # Never allow a changed installed manifest to provide uninstall hooks.
    if ((Get-FileHash -LiteralPath "$app\$($package.version)\scoop-manifest.json" -Algorithm SHA256).Hash -ne $pin) {
        throw 'Scoop installed manifest changed'
    }
    & $scoop uninstall proxy-workbench
    if ($LASTEXITCODE -ne 0) { throw 'Scoop uninstall failed' }
    foreach ($item in @($app, "$shim.exe", "$shim.shim", $link)) {
        if (Test-Path -LiteralPath $item) { throw "Scoop left $item behind" }
    }
}
Write-Output "Scoop removed: $reported"
