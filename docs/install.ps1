# Windows PowerShell 5.1 and later. Keep the call on the last line.
# Only ASCII in this file. The website names no charset, and 5.1 then misreads Russian letters and a byte order mark.
# So the Russian text of a message, always the second one, has its letters as \uXXXX.
function Install-ProxyWorkbench {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $speaksRussian = (Get-UICulture).TwoLetterISOLanguageName -eq 'ru'
    # A name is the same in any case here, so no parameter may be called like a variable outside.
    function Message($InEnglish, $InRussian, $First, $Second) {
        $text = $InEnglish
        if ($speaksRussian) { $text = [regex]::Unescape($InRussian) }
        return $text -f $First, $Second
    }

    $unsupported = Message 'There is no matching installer for this system.' '\u0414\u043b\u044f \u044d\u0442\u043e\u0439 \u0441\u0438\u0441\u0442\u0435\u043c\u044b \u043d\u0435\u0442 \u043f\u043e\u0434\u0445\u043e\u0434\u044f\u0449\u0435\u0433\u043e \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u0449\u0438\u043a\u0430.'
    $arch = $env:PROCESSOR_ARCHITEW6432
    if (!$arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    if ($env:OS -ne 'Windows_NT') { throw $unsupported }
    # Windows 11 on Arm has a setup of its own since 4.8.0. For an older version it takes the x64 one, which runs there too.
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
    $suffixes = @('windows-x64-setup.exe')
    if ($arch -eq 'ARM64') { $suffixes = @('windows-arm64-setup.exe') + $suffixes }
    if ($remove) {
        Message 'Give the settings of Windows back, then remove {0}. Data stays in {1}.' '\u0412\u043e\u0437\u0432\u0440\u0430\u0442 \u043d\u0430\u0441\u0442\u0440\u043e\u0435\u043a Windows, \u0437\u0430\u0442\u0435\u043c \u0443\u0434\u0430\u043b\u0435\u043d\u0438\u0435 {0}. \u0414\u0430\u043d\u043d\u044b\u0435 \u043e\u0441\u0442\u0430\u043d\u0443\u0442\u0441\u044f \u0432 {1}.' $folder $data
    } else {
        $label = '*'
        if ($env:PW_VERSION) {
            if ($version -cnotmatch "\A$number\z") {
                throw (Message 'Use a version like 4.2.0.' '\u0423\u043a\u0430\u0436\u0438\u0442\u0435 \u0432\u0435\u0440\u0441\u0438\u044e, \u043d\u0430\u043f\u0440\u0438\u043c\u0435\u0440 4.2.0.')
            }
            $source = "$releases/download/v$version"
            $label = $version
            if ([version]($version -creplace '[a-z].*', '') -lt [version]'4.8.0') { $suffixes = @($suffixes[-1]) }
        }
        $plan = "$source/proxy-workbench-$label-$($suffixes[0])"
        Message 'Check SHA256SUMS for {0} and run setup for {1}.' '\u0421\u0432\u0435\u0440\u043a\u0430 \u0441 SHA256SUMS \u0434\u043b\u044f {0} \u0438 \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043a\u0430 \u0432 {1}.' $plan $folder
    }
    if ($env:PW_DRY_RUN -eq '1') { return }

    function Check-Installation {
        if (Get-Process -Name 'proxy-workbench-gui','proxy-workbench-cli','proxy-workbench' -ErrorAction SilentlyContinue) {
            throw (Message 'Quit Proxy Workbench first.' '\u0421\u043d\u0430\u0447\u0430\u043b\u0430 \u0437\u0430\u043a\u0440\u043e\u0439\u0442\u0435 Proxy Workbench.')
        }
        # Trust only the per-user Inno registration and fixed paths, never a command from the registry.
        $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
        $conflict = Message 'Check the existing files in {0} first.' '\u0421\u043d\u0430\u0447\u0430\u043b\u0430 \u043f\u0440\u043e\u0432\u0435\u0440\u044c\u0442\u0435 \u0444\u0430\u0439\u043b\u044b \u0432 \u043f\u0430\u043f\u043a\u0435 {0}.' $folder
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
            if ($item.Name -like 'mihomo-*' -and $item.Name -notmatch '^mihomo-(LICENSE\.txt|SOURCE\.txt|windows-(amd64|arm64)-v[0-9.]+\.zip)$') {
                throw $conflict
            }
        }
        foreach ($name in 'proxy-workbench-gui.exe','proxy-workbench-cli.exe') {
            $program = Get-Item -LiteralPath (Join-Path $folder $name)
            if (([string]$program.VersionInfo.ProductName).Trim() -ne 'Proxy Workbench') { throw $conflict }
        }
        if (!(Test-Path -LiteralPath $uninstaller -PathType Leaf)) { throw $conflict }
    }

    $uninstaller = Join-Path $folder 'unins000.exe'
    Check-Installation
    $work = $null
    try {
        if ($remove) {
            # The silent uninstaller does this too, but it goes on without a word when it fails.
            $back = Start-Process -FilePath (Join-Path $folder 'proxy-workbench-cli.exe') -ArgumentList 'unblock undo --yes' -WindowStyle Hidden -Wait -PassThru
            if ($back.ExitCode -ne 0) {
                throw (Message 'The app stays, because it could not give all settings of Windows back. Open it, choose Internet, All ways and settings, Remove everything from this computer, and press Put everything back. Then run this command again. More: https://proxyworkbench.com/start/remove-the-app.html' '\u041f\u0440\u043e\u0433\u0440\u0430\u043c\u043c\u0430 \u043e\u0441\u0442\u0430\u043b\u0430\u0441\u044c \u043d\u0430 \u043c\u0435\u0441\u0442\u0435: \u043e\u043d\u0430 \u043d\u0435 \u0441\u043c\u043e\u0433\u043b\u0430 \u0432\u0435\u0440\u043d\u0443\u0442\u044c \u0432\u0441\u0435 \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438 Windows. \u041e\u0442\u043a\u0440\u043e\u0439\u0442\u0435 \u0435\u0451, \u0432\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u00ab\u0418\u043d\u0442\u0435\u0440\u043d\u0435\u0442\u00bb, \u00ab\u0412\u0441\u0435 \u0441\u043f\u043e\u0441\u043e\u0431\u044b \u0438 \u043d\u0430\u0441\u0442\u0440\u043e\u0439\u043a\u0438\u00bb, \u00ab\u0423\u0431\u0440\u0430\u0442\u044c \u0432\u0441\u0451 \u0441 \u044d\u0442\u043e\u0433\u043e \u043a\u043e\u043c\u043f\u044c\u044e\u0442\u0435\u0440\u0430\u00bb \u0438 \u043d\u0430\u0436\u043c\u0438\u0442\u0435 \u00ab\u0412\u0435\u0440\u043d\u0443\u0442\u044c \u0432\u0441\u0451 \u043a\u0430\u043a \u0431\u044b\u043b\u043e\u00bb. \u0417\u0430\u0442\u0435\u043c \u043f\u043e\u0432\u0442\u043e\u0440\u0438\u0442\u0435 \u043a\u043e\u043c\u0430\u043d\u0434\u0443. \u041f\u043e\u0434\u0440\u043e\u0431\u043d\u0435\u0435: https://proxyworkbench.com/start/remove-the-app.ru.html')
            }
            # Silent removal keeps saved data without offering to erase it.
            $program = $uninstaller
            $options = '/SILENT /NORESTART'
        } else {
            $path = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
            $work = (New-Item -ItemType Directory -Path $path).FullName
            $index = Join-Path $work 'SHA256SUMS'
            $failure = Message 'Cannot download this release from GitHub.' '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0441\u043a\u0430\u0447\u0430\u0442\u044c \u0432\u044b\u043f\u0443\u0441\u043a \u0441 GitHub.'
            try {
                Invoke-WebRequest -UseBasicParsing -Uri "$source/SHA256SUMS" -OutFile $index
            } catch { throw $failure }
            $list = [IO.File]::ReadAllText($index)
            foreach ($suffix in $suffixes) {
                $entries = [regex]::Matches($list, "(?m)^([a-fA-F0-9]{64})  proxy-workbench-($number)-$([regex]::Escape($suffix))\r?$")
                if ($entries.Count) { break }
            }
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
                throw (Message 'The checksum does not match. Nothing was installed.' '\u041a\u043e\u043d\u0442\u0440\u043e\u043b\u044c\u043d\u0430\u044f \u0441\u0443\u043c\u043c\u0430 \u043d\u0435 \u0441\u043e\u0432\u043f\u0430\u043b\u0430. \u041f\u0440\u043e\u0433\u0440\u0430\u043c\u043c\u0430 \u043d\u0435 \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0430.')
            }
            # Inno Setup fills both fields up with spaces.
            $info = (Get-Item -LiteralPath $program).VersionInfo
            if (([string]$info.ProductName).Trim() -ne 'Proxy Workbench' -or
                ([string]$info.ProductVersion).Trim() -cne $selected) { throw $unsupported }
            Check-Installation
            $options = '/SILENT /NORESTART /NOCLOSEAPPLICATIONS /MERGETASKS=!addtopath,!desktopicon /DIR="' + $folder + '"'
        }
        $process = Start-Process -FilePath $program -ArgumentList $options -Wait -PassThru
        if ($process.ExitCode -ne 0) {
            throw (Message 'The installer did not finish.' '\u0423\u0441\u0442\u0430\u043d\u043e\u0432\u0449\u0438\u043a \u043d\u0435 \u0437\u0430\u0432\u0435\u0440\u0448\u0438\u043b \u0440\u0430\u0431\u043e\u0442\u0443.')
        }
    } finally {
        if ($work) { Remove-Item -LiteralPath $work -Recurse -Force }
    }
}
Install-ProxyWorkbench
