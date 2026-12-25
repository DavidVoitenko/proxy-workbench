#!/bin/sh
# Keep the call last. A broken pipe must not start an incomplete installer.
install_proxy_workbench() (
    set -eu
    umask 077
    lang=${LC_ALL:-${LC_MESSAGES:-${LANG:-en}}}
    export LC_ALL=C
    say() {
        case $lang in
            ru*) printf '%s\n' "$2" ;;
            *) printf '%s\n' "$1" ;;
        esac
    }
    fail() { say "$1" "$2" >&2; exit 1; }
    unsupported() {
        fail 'There is no matching file for this system and processor.' \
             'Для этой системы и процессора нет подходящего файла.'
    }
    foreign() {
        fail "A file in $folder or the menu is not from this installer or has changed. Check it first." \
             "Файл в папке $folder или ярлык в меню изменён либо создан другой программой. Сначала проверьте его."
    }
    stopped() {
        if pgrep -x 'proxy-workbench|Proxy Workbench' >/dev/null; then
            fail 'Quit Proxy Workbench first, including its tray icon.' \
                 'Сначала закройте Proxy Workbench, в том числе через значок у часов.'
        elif [ "$?" -ne 1 ]; then
            fail 'Cannot check if Proxy Workbench is running.' 'Не удалось проверить, закрыта ли программа.'
        fi
    }
    fetch() {
        curl -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 20 "$@"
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
    check_files() {
        for path in "$target" "$receipt" "$menu"; do
            [ ! -L "$path" ] || foreign
        done
        if exists "$receipt"; then
            [ -f "$receipt" ] || foreign
            if [ "$system" = Linux ]; then
                [ -f "$target" ] && [ -f "$menu" ] && cmp -s "$menu" "$stage/menu" || foreign
            else
                [ -d "$target" ] || foreign
            fi
            current=$(fingerprint "$target") || foreign
            printf 'Proxy Workbench %s\n' "$current" | cmp -s - "$receipt" || foreign
        elif exists "$target" || exists "$menu"; then
            foreign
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
    valid_version() {
        case "$1" in *[!0-9.abrc]*|'') return 1 ;; esac
        printf '%s\n' "$1" | grep -Eq '^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}((a|b|rc)[0-9]{1,9})?$'
    }
    if [ "$remove" = 1 ]; then
        say "Remove $target. Data stays in $data." "Удаление $target. Данные останутся в $data."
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
    if [ "$remove" = 1 ] && [ ! -d "$folder" ]; then exit 0; fi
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
            stopped
            if [ -n "$menu" ]; then rm "$menu"; fi
            mv "$target" "$stage/removed"
            rm "$receipt"
        fi
        exit 0
    fi

    # Resolve latest once from the index. Pin the download even if another release appears.
    fetch "$source/SHA256SUMS" -o "$stage/sums" ||
        fail 'Cannot download the release checksums from GitHub.' 'Не удалось скачать контрольные суммы выпуска с GitHub.'
    entry=$(awk -v suffix="-$suffix" '
        { sub(/\r$/, "") }
        NF == 2 && $2 ~ /^proxy-workbench-/ && substr($2, length($2)-length(suffix)+1) == suffix {
            sub(/^proxy-workbench-/, "", $2)
            print tolower($1), substr($2, 1, length($2)-length(suffix))
        }' "$stage/sums")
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
        # ELF64 little endian, type 2 AppImage, and the expected machine at byte 18.
        header=$(od -An -tx1 -N20 "$stage/file" | tr -d '[:space:]')
        case "$header" in 7f454c46020101??414902??????????????"$elf") ;; *) unsupported ;; esac
        chmod 700 "$stage/file"
        new=$stage/file
        signature=$actual
    else
        ditto -x -k "$stage/file" "$stage/unpacked" || unsupported
        new="$stage/unpacked/Proxy Workbench.app"
        exe="$new/Contents/MacOS/Proxy Workbench"
        [ -d "$new" ] && [ ! -L "$new" ] && [ -x "$exe" ] && [ ! -L "$exe" ] || unsupported
        identifier=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$new/Contents/Info.plist") || unsupported
        [ "$identifier" = org.proxyworkbench.app ] || unsupported
        case "$(file -b "$exe")" in *Mach-O*"$arch"*) ;; *) unsupported ;; esac
        signature=$(fingerprint "$new")
    fi
    printf 'Proxy Workbench %s\n' "$signature" > "$stage/receipt"
    check_files
    stopped
    if exists "$receipt"; then
        mv "$target" "$stage/old"
    elif [ -n "$menu" ]; then
        mkdir -p "${menu%/*}"
        (set -C; cat "$stage/menu" > "$menu")
    fi
    if ! mv "$new" "$target"; then
        if [ -n "$menu" ] && ! exists "$stage/old" && cmp -s "$menu" "$stage/menu"; then rm "$menu"; fi
        exit 1
    fi
    mv "$stage/receipt" "$receipt"
    say "Installed $target." "Программа установлена в $target."
    if [ "$system" = Darwin ]; then
        say 'On first open, macOS may say Apple cannot verify the app. See https://proxyworkbench.com/download-warnings.html' \
            'При первом запуске macOS может сообщить, что Apple не удалось проверить программу. См. https://proxyworkbench.com/download-warnings.ru.html'
    fi
)
install_proxy_workbench "$@"
