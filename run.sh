#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

[ -f requirements.txt ] || fail 'requirements.txt was not found. Run run.sh from the project root. requirements.txt не найден; запускайте launcher из корня проекта.'
if [ -e .venv ]; then
    [ -x .venv/bin/python ] || fail 'A working Python was not found in .venv. Rename .venv and run run.sh again. В .venv нет рабочего Python. Переименуйте .venv и повторите запуск.'
else
    command -v python3 >/dev/null 2>&1 || fail 'Python 3.11+ is required. Install Python and add it to PATH. Python 3.11+ не найден: установите Python и повторите запуск.'
    python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
        || fail 'Python 3.11+ is required. Требуется Python 3.11+.'
    python3 -m venv .venv || fail 'Could not create .venv. Check folder permissions and Python installation. Не удалось создать .venv. Проверьте права на папку и установку Python.'
fi

.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
    || fail 'A working Python 3.11+ is required in .venv. Rename .venv and run run.sh again. В .venv нужен рабочий Python 3.11+. Переименуйте .venv и повторите запуск.'
.venv/bin/python -c 'from source_dependencies import main; main()' \
    || fail 'Check pip in .venv and package access. For offline use check PIP_NO_INDEX and PIP_FIND_LINKS. Run run.sh again. Проверьте pip в .venv и доступ к пакетам (офлайн — PIP_NO_INDEX и PIP_FIND_LINKS). Повторите запуск.'
exec .venv/bin/python -m proxy_workbench "$@"
