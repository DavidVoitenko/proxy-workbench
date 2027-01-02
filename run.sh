#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

# The one command that brings a fitting Python to this system. Without an answer the sentence before it has to do.
advise() {
    [ -r /etc/os-release ] || return 0
    # The system writes this file for shells. In a shell of its own it changes nothing here.
    hint=$(
        set +eu
        . /etc/os-release
        case " $ID $ID_LIKE " in
            (*' debian '*|*' ubuntu '*)
                # Ubuntu 22.04 and the systems made from it bring Python 3.10 and have a newer one beside it.
                if [ "$UBUNTU_CODENAME" = jammy ]; then echo 'sudo apt install python3.11-venv'; else echo 'sudo apt install python3-venv'; fi ;;
            (*' rhel '*) echo 'sudo dnf install python3.12' ;;
            (*' fedora '*) echo 'sudo dnf install python3' ;;
            (*' suse '*|*' opensuse '*)
                case "$VERSION_ID" in (15*) echo 'sudo zypper install python311' ;; (*) echo 'sudo zypper install python3' ;; esac ;;
            (*' arch '*) echo 'sudo pacman -S python' ;;
        esac
    ) 2>/dev/null || return 0
    [ -z "$hint" ] || printf '%s\n    %s\n' 'Run this command and start run.sh again. Выполните эту команду и запустите run.sh снова:' "$hint" >&2
}

# A half-made `.venv` of this very start goes away again, so that the next one begins anew. One from before never does.
made=
undo() {
    [ -z "$made" ] || rm -rf .venv
}
trap undo EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

[ -f requirements.txt ] || fail 'requirements.txt was not found. Run run.sh from the project root. requirements.txt не найден; запускайте launcher из корня проекта.'
if [ -e .venv ] || [ -L .venv ]; then
    [ -x .venv/bin/python ] || fail 'A working Python was not found in .venv. Rename .venv and run run.sh again. В .venv нет рабочего Python. Переименуйте .venv и повторите запуск.'
else
    python=
    for name in python3 python3.14 python3.13 python3.12 python3.11; do
        if "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
            python=$name
            break
        fi
    done
    if [ -z "$python" ]; then
        advise
        fail 'Python 3.11+ is required. Install Python and add it to PATH. Python 3.11+ не найден: установите Python и повторите запуск.'
    fi
    made=yes
    if ! "$python" -m venv .venv; then
        advise
        fail 'Could not create .venv. Check folder permissions and Python installation. Не удалось создать .venv. Проверьте права на папку и установку Python.'
    fi
fi

.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || fail 'A working Python 3.11+ is required in .venv. Rename .venv and run run.sh again. В .venv нужен рабочий Python 3.11+. Переименуйте .venv и повторите запуск.'
.venv/bin/python -c 'from source_dependencies import main; main()' \
    || fail 'Check pip in .venv and package access. For offline use check PIP_NO_INDEX and PIP_FIND_LINKS. Run run.sh again. Проверьте pip в .venv и доступ к пакетам (офлайн — PIP_NO_INDEX и PIP_FIND_LINKS). Повторите запуск.'
made=
exec .venv/bin/python -m proxy_workbench "$@"
