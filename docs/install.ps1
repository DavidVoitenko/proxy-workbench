# Windows PowerShell 5.1 and later. Keep the call on the last line.
function Install-ProxyWorkbench {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $russian = (Get-UICulture).TwoLetterISOLanguageName -eq 'ru'
    function Message($English, $Russian) {
        if ($russian) { return $Russian }
        return $English
    }

    $unsupported = Message 'There is no matching installer for this system.' 'Для этой системы нет подходящего установщика.'
    $arch = $env:PROCESSOR_ARCHITEW6432
    if (!$arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    if ($env:OS -ne 'Windows_NT') { throw $unsupported }
    # The per-user setup also supports x64 emulation on Windows 11 Arm.
    if ($arch -eq 'ARM64') {
        $windows = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        if ([int]$windows.CurrentBuildNumber -lt 22000) { throw $unsupported }
    } elseif ($arch -ne 'AMD64') { throw $unsupported }

    $remove = $env:PW_UNINSTALL -eq '1'
    $folder = Join-Path $env:LOCALAPPDATA 'Programs\Proxy Workbench'
    $data = Join-Path $env:LOCALAPPDATA 'proxy-workbench'
    $releases = 'https://github.com/DavidVoitenko/proxy-workbench/releases'
    $source = "$releases/latest/download"
    $version = $env:PW_VERSION -creplace '^v', ''
    $number = '[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}(?:(?:a|b|rc)[0-9]{1,9})?'
    $suffix = 'windows-x64-setup.exe'
    if ($remove) {
        Message "Remove $folder. Data stays in $data." "Удаление $folder. Данные останутся в $data."
    } else {
        $label = '*'
        if ($env:PW_VERSION) {
            if ($version -cnotmatch "\A$number\z") {
                throw (Message 'Use a version like 4.2.0.' 'Укажите версию, например 4.2.0.')
            }
            $source = "$releases/download/v$version"
            $label = $version
        }
        $plan = "$source/proxy-workbench-$label-$suffix"
        Message "Check SHA256SUMS for $plan and run setup for $folder." "Сверка с SHA256SUMS для $plan и установка в $folder."
    }
    if ($env:PW_DRY_RUN -eq '1') { return }

    function Check-Installation {
        if (Get-Process -Name 'proxy-workbench-gui','proxy-workbench-cli','proxy-workbench' -ErrorAction SilentlyContinue) {
            throw (Message 'Quit Proxy Workbench first.' 'Сначала закройте Proxy Workbench.')
        }
        # Trust only the per-user Inno registration and fixed paths, never a command from the registry.
        $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
        $conflict = Message "Check the existing files in $folder first." "Сначала проверьте файлы в папке $folder."
        if (!(Test-Path -LiteralPath $key)) {
            if ($remove -or (Test-Path -LiteralPath $folder)) { throw $conflict }
            return
        }
        $app = Get-ItemProperty -LiteralPath $key
        if ($app.Publisher -ne 'Proxy Workbench contributors' -or
            ([string]$app.InstallLocation).TrimEnd('\') -ne $folder -or
            ([string]$app.UninstallString).Trim('"') -ne $uninstaller) { throw $conflict }
        $items = @(Get-Item -LiteralPath $folder -Force) + @(Get-ChildItem -LiteralPath $folder -Force)
        foreach ($item in $items) {
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw $conflict }
            if ($item.Name -like 'mihomo-*' -and $item.Name -notmatch '^mihomo-(LICENSE\.txt|SOURCE\.txt|windows-amd64-v[0-9.]+\.zip)$') {
                throw $conflict
            }
        }
        foreach ($name in 'proxy-workbench-gui.exe','proxy-workbench-cli.exe') {
            $program = Get-Item -LiteralPath (Join-Path $folder $name)
            if ($program.VersionInfo.ProductName -ne 'Proxy Workbench') { throw $conflict }
        }
        if (!(Test-Path -LiteralPath $uninstaller -PathType Leaf)) { throw $conflict }
    }

    $uninstaller = Join-Path $folder 'unins000.exe'
    Check-Installation
    $work = $null
    try {
        if ($remove) {
            # Silent removal keeps saved data without offering to erase it.
            $program = $uninstaller
            $options = '/SILENT /NORESTART'
        } else {
            $path = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
            $work = (New-Item -ItemType Directory -Path $path).FullName
            $index = Join-Path $work 'SHA256SUMS'
            $failure = Message 'Cannot download this release from GitHub.' 'Не удалось скачать выпуск с GitHub.'
            try {
                Invoke-WebRequest -UseBasicParsing -Uri "$source/SHA256SUMS" -OutFile $index
            } catch { throw $failure }
            $pattern = "(?m)^([a-fA-F0-9]{64})  proxy-workbench-($number)-$([regex]::Escape($suffix))\r?$"
            $entries = [regex]::Matches([IO.File]::ReadAllText($index), $pattern)
            if ($entries.Count -ne 1) { throw $unsupported }
            $expected = $entries[0].Groups[1].Value
            $selected = $entries[0].Groups[2].Value
            if ($version -and $selected -cne $version) { throw $unsupported }
            $asset = "proxy-workbench-$selected-$suffix"
            $program = Join-Path $work $asset
            try {
                Invoke-WebRequest -UseBasicParsing -Uri "$releases/download/v$selected/$asset" -OutFile $program
            } catch { throw $failure }
            $actual = (Get-FileHash -LiteralPath $program -Algorithm SHA256).Hash
            if ($actual -ne $expected) {
                throw (Message 'The checksum does not match. Nothing was installed.' 'Контрольная сумма не совпала. Программа не установлена.')
            }
            $info = (Get-Item -LiteralPath $program).VersionInfo
            if ($info.ProductName -ne 'Proxy Workbench' -or $info.ProductVersion -cne $selected) { throw $unsupported }
            Check-Installation
            $options = '/SILENT /NORESTART /NOCLOSEAPPLICATIONS /MERGETASKS=!addtopath,!desktopicon /DIR="' + $folder + '"'
        }
        $process = Start-Process -FilePath $program -ArgumentList $options -Wait -PassThru
        if ($process.ExitCode -ne 0) {
            throw (Message 'The installer did not finish.' 'Установщик не завершил работу.')
        }
    } finally {
        if ($work) { Remove-Item -LiteralPath $work -Recurse -Force }
    }
}
Install-ProxyWorkbench
