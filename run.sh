#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME

created_venv=0

cleanup_venv() {
    if [ "$created_venv" = 1 ] && [ -d .venv ] && [ ! -L .venv ]; then
        rm -rf -- .venv
    fi
}

trap cleanup_venv EXIT
trap 'cleanup_venv; exit 130' INT
trap 'cleanup_venv; exit 143' TERM

strip_quotes() {
    val="$1"
    cr="$(printf '\r')"
    val="${val%"$cr"}"
    case "$val" in
        \"*\") val="${val#\"}"; val="${val%\"}" ;;
        \'*\') val="${val#\'}"; val="${val%\'}" ;;
    esac
    printf '%s' "$val"
}

os_install_hint() {
    os_file="${PROXY_WORKBENCH_OS_RELEASE:-/etc/os-release}"
    [ -r "$os_file" ] || return 0
    os_id=''
    os_like=''
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            ID=*) os_id="$(strip_quotes "${line#ID=}")" ;;
            ID_LIKE=*) os_like="$(strip_quotes "${line#ID_LIKE=}")" ;;
        esac
    done < "$os_file"
    case "$os_id" in
        debian|ubuntu|linuxmint|kali|zorin|[Dd]ebian|[Uu]buntu|[Ll]inuxmint|[Kk]ali|[Zz]orin)
            printf '%s' 'sudo apt install python3 python3-venv'
            return 0
            ;;
        fedora|[Ff]edora)
            printf '%s' 'sudo dnf install python3 python3-pip'
            return 0
            ;;
        opensuse*|sles|[Oo]pen[Ss][Uu][Ss][Ee]*|[Ss][Ll][Ee][Ss])
            printf '%s' 'sudo zypper install python3 python3-pip'
            return 0
            ;;
        arch|[Aa]rch)
            printf '%s' 'sudo pacman -S python'
            return 0
            ;;
    esac
    set -f
    for token in $os_like; do
        case "$token" in
            debian|ubuntu|[Dd]ebian|[Uu]buntu)
                printf '%s' 'sudo apt install python3 python3-venv'
                return 0
                ;;
            fedora|[Ff]edora)
                printf '%s' 'sudo dnf install python3 python3-pip'
                return 0
                ;;
            suse|opensuse*|[Ss][Uu][Ss][Ee]|[Oo]pen[Ss][Uu][Ss][Ee]*)
                printf '%s' 'sudo zypper install python3 python3-pip'
                return 0
                ;;
            arch|[Aa]rch)
                printf '%s' 'sudo pacman -S python'
                return 0
                ;;
        esac
    done
    return 0
}

fail() {
    cleanup_venv
    printf '%s\n' "$1" >&2
    exit 1
}

fail_with_hint() {
    hint="$(os_install_hint)"
    if [ -n "$hint" ]; then
        fail "$1 Run: $hint"
    fi
    fail "$1"
}

[ -f requirements.txt ] || fail 'requirements.txt was not found. Run run.sh from the project root. requirements.txt не найден; запускайте launcher из корня проекта.'
if [ -e .venv ] || [ -L .venv ]; then
    [ -x .venv/bin/python ] || fail 'A working Python was not found in .venv. Rename .venv and run run.sh again. В .venv нет рабочего Python. Переименуйте .venv и повторите запуск.'
else
    command -v python3 >/dev/null 2>&1 || fail_with_hint 'Python 3.11+ is required. Install Python and add it to PATH. Python 3.11+ не найден: установите Python и повторите запуск.'
    python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
        || fail_with_hint 'Python 3.11+ is required. Требуется Python 3.11+.'
    created_venv=1
    python3 -m venv .venv || fail_with_hint 'Could not create .venv. Check folder permissions and Python installation. Не удалось создать .venv. Проверьте права на папку и установку Python.'
fi

.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || fail_with_hint 'A working Python 3.11+ is required in .venv. Rename .venv and run run.sh again. В .venv нужен рабочий Python 3.11+. Переименуйте .venv и повторите запуск.'
.venv/bin/python -c 'from source_dependencies import main; main()' \
    || fail 'Check pip in .venv and package access. For offline use check PIP_NO_INDEX and PIP_FIND_LINKS. Run run.sh again. Проверьте pip в .venv и доступ к пакетам (офлайн — PIP_NO_INDEX и PIP_FIND_LINKS). Повторите запуск.'
created_venv=0
exec .venv/bin/python -m proxy_workbench "$@"
