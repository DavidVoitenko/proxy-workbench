#!/bin/sh
# Keep the call last. A broken pipe must not start an incomplete installer.
install_proxy_workbench() (
    set -eu
    umask 077
    lang=${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}
    case $lang in ru*) lang=ru ;; *) lang=en ;; esac
    export LC_ALL=C PROXY_WORKBENCH_LANG="$lang"
    say() { if [ "$lang" = ru ]; then printf '%s\n' "$2"; else printf '%s\n' "$1"; fi; }
    fail() { say "$1" "$2" >&2; exit 1; }
    unsupported() {
        fail 'There is no matching file for this system and processor.' \
             'Для этой системы и процессора нет подходящего файла.'
    }
    foreign() {
        fail "A file in $folder or the menu is not from this installer or has changed. Check it first." \
             "Файл в папке $folder или ярлык в меню изменён либо создан другой программой. Сначала проверьте его."
    }
    # After we have started the app ourselves, the part that mounts an AppImage lives on for a moment.
    patience=1
    stopped() {
        while :; do
            state=0
            pgrep -x 'proxy-workbench|Proxy Workbench' >/dev/null || state=$?
            case $state in
                0) ;;
                1) return 0 ;;
                *) fail 'Cannot check if Proxy Workbench is running.' 'Не удалось проверить, закрыта ли программа.' ;;
            esac
            patience=$((patience - 1))
            [ "$patience" -gt 0 ] ||
                fail 'Quit Proxy Workbench first, including its tray icon.' \
                     'Сначала закройте Proxy Workbench, в том числе через значок у часов.'
            sleep 1
        done
    }
    fetch() {
        case "$1" in */SHA256SUMS) limit=1048576 ;; *) limit=536870912 ;; esac
        curl -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 20 \
            --max-time 600 --max-filesize "$limit" "$@" && [ "$(wc -c < "$3")" -le "$limit" ]
    }
    hash() {
        if command -v sha256sum >/dev/null; then
            result=$(sha256sum < "$1") || return 1
        else
            result=$(shasum -a 256 < "$1") || return 1
        fi
        printf '%s\n' "${result%% *}"
    }
    fingerprint() (
        if [ "$system" = Linux ]; then
            hash "$1"
        else
            # Include added files, empty folders and symlink targets in the receipt.
            cd "$1" || exit 1
            find . -print > "$stage/tree" || exit 1
            find . -type f -exec shasum -a 256 {} + >> "$stage/tree" || exit 1
            find . -type l -exec stat -f '%N -> %Y' {} + >> "$stage/tree" || exit 1
            sort "$stage/tree" > "$stage/sorted" || exit 1
            hash "$stage/sorted"
        fi
    )
    exists() { [ -e "$1" ] || [ -L "$1" ]; }
    valid_version() {
        case "$1" in *[!0-9.abrc]*|'') return 1 ;; esac
        printf '%s\n' "$1" | grep -Eq '^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}((a|b|rc)[0-9]{1,9})?$'
    }
    # The checksum and the version of our file in a SHA256SUMS.
    listed() {
        awk -v suffix="-$suffix" '
            { sub(/\r$/, "") }
            NF == 2 && $2 ~ /^proxy-workbench-/ && substr($2, length($2)-length(suffix)+1) == suffix {
                sub(/^proxy-workbench-/, "", $2)
                print tolower($1), substr($2, 1, length($2)-length(suffix))
            }' "$1"
    }
    is_appimage() {
        # ELF64 little endian, type 2 AppImage, and the expected machine at byte 18.
        case "$(od -An -tx1 -N20 "$1" | tr -d '[:space:]')" in
            7f454c46020101??414902??????????????"$elf") ;;
            *) return 1 ;;
        esac
    }
    is_bundle() {
        [ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$1/Contents/Info.plist" 2>/dev/null)" = org.proxyworkbench.app ]
    }
    # The program inside of a bundle, or the AppImage itself.
    program() { if [ "$system" = Darwin ]; then printf '%s\n' "$1/Contents/MacOS/Proxy Workbench"; else printf '%s\n' "$1"; fi; }
    # The rest of this script may still wait on the standard input, so the app must not read it.
    run() { "$@" </dev/null; }
    # The version that a program gives itself, nothing if it does not start. Its complaints are in $stage/why.
    version_of() {
        limit=''
        if command -v timeout >/dev/null; then limit='timeout 120'; fi
        run $limit "$(program "$1")" --version > "$stage/said" 2> "$stage/why" || return 0
        sed -n 's/^Proxy Workbench //p' "$stage/said"
    }
    cannot_start() {
        if [ "$system" = Darwin ]; then
            message=$(say 'The new app could not start. Nothing was replaced. If Apple cannot verify it, check the DMG and follow the steps in Privacy & Security. Stop if macOS reports malware or damage. https://proxyworkbench.com/download-warnings.html' \
                          'Новая программа не запустилась. Ничего не заменено. Если Apple не удалось её проверить, сверьте DMG и пройдите шаги в разделе «Конфиденциальность и безопасность». При сообщении об угрозе или повреждении остановитесь. https://proxyworkbench.com/download-warnings.ru.html')
            printf '%s\n' "$message" >&2
            /usr/bin/osascript -e 'on run argv' \
                -e 'display alert "Proxy Workbench" message (item 1 of argv) as warning giving up after 90' \
                -e 'end run' "$message" </dev/null >/dev/null 2>&1 || :
            exit 1
        fi
        if [ "$system" = Linux ] && command -v getconf >/dev/null; then
            [ "$(getconf LONG_BIT 2>/dev/null || :)" != 32 ] ||
                fail 'Nothing was installed. This Linux is 32-bit, and the app needs a 64-bit one. Install the 64-bit edition of your system.' \
                     'Программа не установлена. Этот Linux 32-битный, а программе нужен 64-битный. Установите 64-битный вариант системы.'
            case "$(getconf GNU_LIBC_VERSION 2>/dev/null || :)" in
                glibc*) ;;
                *) fail 'Nothing was installed. The app needs a Linux with the library glibc, such as Debian, Ubuntu or Fedora. Yours, like Alpine, has another one. The Docker image works here: https://proxyworkbench.com/download.html#docker' \
                        'Программа не установлена. Ей нужен Linux с библиотекой glibc, например Debian, Ubuntu или Fedora. В вашем, как в Alpine, другая библиотека. Здесь подойдёт образ Docker: https://proxyworkbench.com/download.ru.html#docker' ;;
            esac
        fi
        if grep -Eq 'FUSE|fusermount' "$stage/why"; then
            fail 'Nothing was installed. This Linux cannot open an AppImage, because FUSE is missing. Install the package fuse3, for example with "sudo apt install fuse3", and run this command again.' \
                 'Программа не установлена. Этот Linux не может открыть AppImage: нет FUSE. Установите пакет fuse3, например командой «sudo apt install fuse3», и повторите установку.'
        fi
        if grep -q 'GLIBC_' "$stage/why"; then
            fail 'Nothing was installed. This Linux is too old for the app. Update the system and run this command again.' \
                 'Программа не установлена. Этот Linux слишком старый для неё. Обновите систему и повторите установку.'
        fi
        tail -n 3 "$stage/why" >&2
        fail 'Nothing was installed. The app does not start on this system.' \
             'Программа не установлена. Она не запускается в этой системе.'
    }
    # The app replaces itself with a newer release, and the receipt still names the file of this script. Such a file
    # is ours too: GitHub lists its checksum, and on a Mac the signature covers every file of the bundle.
    accepted=''
    ours() {
        if [ "$1" = "$accepted" ] || printf 'Proxy Workbench %s\n' "$1" | cmp -s - "$receipt"; then return 0; fi
        if [ "$system" = Linux ]; then
            is_appimage "$target" || return 1
            patience=10
            found=$(version_of "$target")
            valid_version "$found" || return 1
            fetch "$releases/download/v$found/SHA256SUMS" -o "$stage/known" ||
                fail 'The app has updated itself, and GitHub does not answer to check that. Nothing was changed. Try again later.' \
                     'Программа обновилась сама, а GitHub не отвечает, и проверить её файл нельзя. Ничего не изменено. Попробуйте позже.'
            [ "$(listed "$stage/known")" = "$1 $found" ] || return 1
        else
            is_bundle "$target" && codesign --verify --deep --strict "$target" 2>/dev/null || return 1
        fi
        accepted=$1
    }
    check_files() {
        for path in "$target" "$receipt" "$menu"; do
            [ ! -L "$path" ] || foreign
        done
        if exists "$receipt"; then
            [ -f "$receipt" ] || foreign
            # A person may have deleted the program or the menu entry by hand.
            if [ -n "$menu" ] && exists "$menu"; then cmp -s "$menu" "$stage/menu" || foreign; fi
            exists "$target" || return 0
            if [ "$system" = Linux ]; then [ -f "$target" ] || foreign; else [ -d "$target" ] || foreign; fi
            current=$(fingerprint "$target") || foreign
            ours "$current" || foreign
        elif exists "$target" || exists "$menu"; then
            foreign
        fi
    }
    # Once the program is gone, nothing else gives the settings back, and a proxy that is left on leaves no internet.
    put_back() {
        # An AppImage that was never opened has changed nothing, and asking it would create its folder.
        if [ "$system" = Linux ] && [ ! -d "$data" ]; then return 0; fi
        patience=10
        run "$(program "$target")" unblock undo --yes ||
            fail 'The app stays, because it could not give all settings of the system back. Open it, choose Internet, All ways and settings, Remove everything from this computer, and press Put everything back. Then run this command again. More: https://proxyworkbench.com/start/remove-the-app.html' \
                 'Программа осталась на месте: она не смогла вернуть все настройки системы. Откройте её, выберите «Интернет», «Все способы и настройки», «Убрать всё с этого компьютера» и нажмите «Вернуть всё как было». Затем повторите команду. Подробнее: https://proxyworkbench.com/start/remove-the-app.ru.html'
    }

    # A copy that somebody has dragged out of a DMG. Two copies share one icon and one name, and any of them may open.
    system_copy='/Applications/Proxy Workbench.app'
    other_copy() { [ "$system" = Darwin ] && [ -d "$system_copy" ] && [ ! -L "$system_copy" ] && [ "$target" != "$system_copy" ] && is_bundle "$system_copy"; }
    not_ours() {
        if other_copy; then
            say 'The copy in /Applications did not come from this command and stays. Before you delete it, open it, choose Internet, All ways and settings, Remove everything from this computer, and press Put everything back. More: https://proxyworkbench.com/start/remove-the-app.html' \
                'Копия в /Applications поставлена не этой командой и остаётся на месте. Прежде чем удалить её, откройте её, выберите «Интернет», «Все способы и настройки», «Убрать всё с этого компьютера» и нажмите «Вернуть всё как было». Подробнее: https://proxyworkbench.com/start/remove-the-app.ru.html'
        else
            say 'This command has installed nothing here.' 'Этой командой здесь ничего не установлено.'
        fi
    }

    remove=0
    if [ "$#" -gt 0 ]; then
        [ "$#" -eq 1 ] && [ "$1" = --uninstall ] ||
            fail 'Use --uninstall to remove the app.' 'Для удаления укажите --uninstall.'
        remove=1
    fi
    case ${HOME:-} in
        /*) ;;
        *) fail 'Cannot find your home folder.' 'Не найдена домашняя папка.' ;;
    esac
    system=$(uname -s)
    machine=$(uname -m)
    menu=''
    case "$system" in
        Darwin)
            # A terminal running under Rosetta reports x86_64.
            if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || :)" = 1 ]; then machine=arm64; fi
            folder=$HOME/Applications
            target="$folder/Proxy Workbench.app"
            data="$HOME/Library/Application Support/proxy-workbench"
            ;;
        Linux)
            folder=$HOME/.local/bin
            target=$folder/proxy-workbench
            data=$target.profile/data
            menu=${XDG_DATA_HOME:-$HOME/.local/share}/applications/proxy-workbench.desktop
            case "$menu" in /*) ;; *) unsupported ;; esac
            ;;
        *) unsupported ;;
    esac
    receipt=$folder/.proxy-workbench-install
    case "$machine" in
        x86_64|amd64) arch=x86_64; elf=3e00 ;;
        arm64|aarch64) arch=arm64; elf=b700 ;;
        *) unsupported ;;
    esac
    case "$system" in
        Darwin) suffix="macos-$arch.zip" ;;
        Linux) suffix="linux-$arch.AppImage" ;;
    esac

    releases=https://github.com/DavidVoitenko/proxy-workbench/releases
    version=${PW_VERSION:-}
    if [ "$remove" = 1 ]; then
        say "Give the settings of the system back, then remove $target. Data stays in $data." \
            "Возврат настроек системы, затем удаление $target. Данные останутся в $data."
    else
        if [ -n "$version" ]; then
            version=${version#v}
            valid_version "$version" || fail 'Use a version like 4.2.0.' 'Укажите версию, например 4.2.0.'
            source=$releases/download/v$version
        else
            source=$releases/latest/download
        fi
        say "Check SHA256SUMS for $source/proxy-workbench-${version:-*}-$suffix and install to $target." \
            "Сверка с SHA256SUMS для $source/proxy-workbench-${version:-*}-$suffix и установка в $target."
    fi
    if [ -n "$menu" ]; then say "Menu entry: $menu" "Ярлык в меню: $menu"; fi
    if [ "${PW_DRY_RUN:-}" = 1 ]; then exit 0; fi
    stopped
    if [ "$system" = Darwin ] && [ -L "$folder" ]; then foreign; fi
    if [ "$remove" = 1 ] && [ ! -d "$folder" ]; then not_ours; exit 0; fi
    mkdir -p "$folder"
    stage=$(mktemp -d "$folder/.pw-install.XXXXXXXX")
    cleanup() {
        # An interrupted swap must not throw away the previous copy.
        if exists "$stage/old" && ! exists "$target"; then
            mv "$stage/old" "$target" || return 1
        fi
        rm -rf "$stage"
    }
    trap cleanup EXIT
    trap 'exit 1' HUP INT TERM
    if [ "$system" = Linux ]; then
        # Desktop entries unescape backslashes twice and expand percent fields.
        case "$target" in *[[:cntrl:]]*) unsupported ;; esac
        escaped=$(printf '%s\n' "$target" | sed 's/\\/\\\\\\\\/g; s/["$`]/\\\\&/g; s/%/%%/g')
        printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Proxy Workbench' \
            "Exec=\"$escaped\"" 'Icon=network-vpn' 'Categories=Network;' 'Terminal=false' > "$stage/menu"
    fi
    check_files
    if [ "$remove" = 1 ]; then
        if exists "$receipt"; then
            if exists "$target"; then
                put_back
                stopped
                mv "$target" "$stage/removed"
            else
                say 'The app itself was already deleted. No internet since then? See https://proxyworkbench.com/start/remove-the-app.html' \
                    'Сама программа уже удалена. С тех пор нет интернета? См. https://proxyworkbench.com/start/remove-the-app.ru.html'
            fi
            if [ -n "$menu" ]; then rm -f "$menu"; fi
            # The previous version, which an update of the app keeps until its next start.
            rm -rf "$folder/.${target##*/}.update"
            rm "$receipt"
            if other_copy; then not_ours; fi
        else
            not_ours
        fi
        exit 0
    fi

    # Resolve latest once from the index. Pin the download even if another release appears.
    fetch "$source/SHA256SUMS" -o "$stage/sums" ||
        fail 'Cannot download the release checksums from GitHub.' 'Не удалось скачать контрольные суммы выпуска с GitHub.'
    entry=$(listed "$stage/sums")
    expected=${entry%% *}
    selected=${entry#* }
    valid_version "$selected" && [ "${version:-$selected}" = "$selected" ] || unsupported
    case "$expected" in *[!a-f0-9]*) unsupported ;; esac
    [ "${#expected}" = 64 ] || unsupported
    asset=proxy-workbench-$selected-$suffix
    fetch "$releases/download/v$selected/$asset" -o "$stage/file" ||
        fail 'Download failed. Try again.' 'Не удалось скачать файл целиком. Попробуйте ещё раз.'
    actual=$(hash "$stage/file") || fail 'Cannot check SHA-256.' 'Не удалось проверить SHA-256.'
    [ "$actual" = "$expected" ] ||
        fail 'The checksum does not match. Nothing was installed.' 'Контрольная сумма не совпала. Программа не установлена.'

    if [ "$system" = Linux ]; then
        is_appimage "$stage/file" || unsupported
        chmod 700 "$stage/file"
        new=$stage/file
        signature=$actual
    else
        # Only the verified release goes into a fresh private folder. Leave existing files untouched.
        ditto --noqtn -x -k "$stage/file" "$stage/unpacked" || unsupported
        new="$stage/unpacked/Proxy Workbench.app"
        exe=$(program "$new")
        [ -d "$new" ] && [ ! -L "$new" ] && [ -x "$exe" ] && [ ! -L "$exe" ] || unsupported
        [ ! -L "$new/Contents" ] && [ ! -L "$new/Contents/MacOS" ] && [ ! -L "$new/Contents/Info.plist" ] || unsupported
        is_bundle "$new" || unsupported
        case "$(file -b "$exe")" in *Mach-O*"$arch"*) ;; *) unsupported ;; esac
        signature=$(fingerprint "$new")
    fi
    # A menu entry shows no reason when a program does not start, so find out before anything is replaced.
    [ "$(version_of "$new")" = "$selected" ] || cannot_start
    printf 'Proxy Workbench %s\n' "$signature" > "$stage/receipt"
    check_files
    stopped
    if exists "$target"; then mv "$target" "$stage/old"; fi
    entered=0
    if [ -n "$menu" ] && ! exists "$menu"; then
        mkdir -p "${menu%/*}"
        (set -C; cat "$stage/menu" > "$menu")
        entered=1
    fi
    if ! mv "$new" "$target"; then
        if [ "$entered" = 1 ] && cmp -s "$menu" "$stage/menu"; then rm "$menu"; fi
        exit 1
    fi
    mv "$stage/receipt" "$receipt"
    say "Installed $target." "Программа установлена в $target."
    if [ "$system" = Darwin ]; then
        say 'Open Proxy Workbench in your Applications folder. If macOS blocks it, see https://proxyworkbench.com/download-warnings.html' \
            'Откройте Proxy Workbench в своей папке «Программы». Если macOS не пускает, см. https://proxyworkbench.com/download-warnings.ru.html'
        if other_copy; then
            say 'There is a second copy in /Applications. Your servers and settings are the same for both. Move that copy to the Trash, or the older one may open.' \
                'В /Applications лежит ещё одна копия. Серверы и настройки у них общие. Переместите ту копию в Корзину, иначе может открыться старая.'
        fi
    fi
)
install_proxy_workbench "$@"
