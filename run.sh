#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

[ -f requirements.txt ] || fail 'requirements.txt не найден; запускайте launcher из корня проекта.'
if [ -e .venv ]; then
    [ -x .venv/bin/python ] || fail 'В .venv нет рабочего Python. Переименуйте .venv и повторите запуск.'
else
    command -v python3 >/dev/null 2>&1 || fail 'Python 3.11+ не найден: установите Python и повторите запуск.'
    python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
        || fail 'Требуется Python 3.11+.'
    python3 -m venv .venv || fail 'Не удалось создать .venv. Проверьте права на папку и установку Python.'
fi

.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || fail 'В .venv нужен рабочий Python 3.11+. Переименуйте .venv и повторите запуск.'
.venv/bin/python -c 'from source_dependencies import main; main()' \
    || fail 'Проверьте pip в .venv и доступ к пакетам (офлайн — PIP_NO_INDEX и PIP_FIND_LINKS). Повторите запуск.'
exec .venv/bin/python -m proxy_workbench "$@"
