"""Opt-in Windows WinHTTP proxy viewer, scoped setter and offline undo journal."""
from dataclasses import dataclass
import json
import re
import subprocess
import sys

from proxy_workbench.base import route_policy
from proxy_workbench.base.i18n import tr
from . import tool_files

BYPASS = '<local>;localhost;127.0.0.1;[::1]'
TIMEOUT = 15
_VALUE = re.compile(r'[\w.;:=\-\[\]/<>*]+')


class WinHTTPError(ValueError):
    pass


class WinHTTPTimeout(WinHTTPError):
    pass


class UnsupportedPlatform(WinHTTPError):
    pass


SCOPE_ROWS = (
    (
        ('Системный прокси (WinINet / настройки сети macOS)', 'System proxy (WinINet / macOS network settings)'),
        ('Браузеры, Excel и программы с системным прокси', 'Browsers, Excel and apps using the system proxy'),
        ('Не действует на терминалы PowerShell, macOS и службы Windows', 'Does not affect PowerShell, Mac terminals or Windows services'),
    ),
    (
        ('WinHTTP (netsh winhttp)', 'WinHTTP (netsh winhttp)'),
        ('Службы Windows, BITS, часть обновлений', 'Windows services, BITS and some updaters'),
        ('Не действует на браузеры и Excel. Нужны права администратора', 'Does not affect browsers or Excel. Needs administrator rights'),
    ),
    (
        ('Переменные терминала (proxy.ps1 / proxy.sh)', 'Terminal variables (proxy.ps1 / proxy.sh)'),
        ('PowerShell, терминал Mac, curl, Go, uv, pnpm, ИИ-программы', 'PowerShell, Mac terminal, curl, Go, uv, pnpm and AI tools'),
        ('Действует только в том окне терминала, где загружен файл', 'Applies only inside the terminal window that loaded the file'),
    ),
    (
        ('Файлы программ (tools on)', 'Tool settings files (tools on)'),
        ('git, npm, pip, Docker client, VS Code, Cargo, Gradle', 'git, npm, pip, Docker client, VS Code, Cargo, Gradle'),
        ('Не меняет системный прокси и WinHTTP', 'Does not change the system proxy or WinHTTP'),
    ),
)


def format_scope():
    """Return a plain table explaining what each proxy layer affects."""
    lines = [
        tr('Что на что действует:', 'What affects what:'),
        '',
    ]
    for layer, affects, limits in SCOPE_ROWS:
        lines.append(f'- {tr(*layer)}')
        lines.append(f'  {tr("Действует на:", "Affects:")} {tr(*affects)}')
        lines.append(f'  {tr("Не затрагивает:", "Scope:")} {tr(*limits)}')
    return '\n'.join(lines) + '\n'


def expected_server(port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise WinHTTPError(tr('Порт должен быть от 1 до 65535.', 'Port must be from 1 to 65535.'))
    return f'http=127.0.0.1:{port};https=127.0.0.1:{port}'


def _clean_field(value):
    value = value.strip()
    if not value:
        return None
    if '@' in value or '://' in value or not _VALUE.fullmatch(value):
        raise WinHTTPError(tr(
            'Непонятное или защищённое паролем значение WinHTTP. Файл и настройки не изменены.',
            'Unsupported or credential-bearing WinHTTP value. Nothing was changed.',
        ))
    return value


def parse_show_proxy(output):
    """Parse `netsh winhttp show proxy` output into {'direct': bool, 'server': str|None, 'bypass': str|None}."""
    if not isinstance(output, str) or not output.strip():
        raise WinHTTPError(tr('Пустой ответ netsh winhttp show proxy.', 'Empty output from netsh winhttp show proxy.'))
    lowered = output.lower()
    if 'direct access' in lowered or '(no proxy server)' in lowered or '(без прокси-сервера)' in lowered:
        return {'direct': True, 'server': None, 'bypass': None}
    server = None
    bypass = None
    for line in output.splitlines():
        if ':' not in line:
            continue
        label, _, raw_value = line.partition(':')
        key = label.strip().lower()
        val = raw_value.strip()
        if 'proxy server' in key or 'прокси-сервер' in key:
            if not val or '(none)' in val.lower() or '(нет)' in val.lower():
                server = None
            else:
                server = _clean_field(val)
        elif 'bypass list' in key or 'список обхода' in key:
            if not val or '(none)' in val.lower() or '(нет)' in val.lower():
                bypass = None
            else:
                bypass = _clean_field(val)
    if server is None:
        raise WinHTTPError(tr(
            'Не удалось разобрать ответ netsh winhttp show proxy.',
            'Could not parse netsh winhttp show proxy output.',
        ))
    return {'direct': False, 'server': server, 'bypass': bypass}


def _current_platform():
    return sys.platform


def _require_windows(platform):
    plat = _current_platform() if platform is None else platform
    if plat != 'win32':
        raise UnsupportedPlatform(tr(
            'WinHTTP есть только в Windows. На macOS и Linux используйте системный прокси или proxy.sh.',
            'WinHTTP exists only on Windows. On macOS and Linux use the system proxy or proxy.sh.',
        ))


def _load_journal(raw):
    try:
        record = json.loads(raw, object_pairs_hook=route_policy.unique_fields)
    except (ValueError, RecursionError) as exc:
        raise WinHTTPError(tr('Журнал WinHTTP повреждён.', 'WinHTTP journal is damaged.')) from exc
    if (not isinstance(record, dict) or record.get('source') not in ('gateway', 'vpn')
            or record.get('after') != dict(direct=False, server=expected_server(record.get('port')), bypass=BYPASS)):
        raise WinHTTPError(tr('Журнал WinHTTP повреждён.', 'WinHTTP journal is damaged.'))
    return record


def _run(command, *, runner=None):
    runner = subprocess.run if runner is None else runner
    try:
        done = runner(command, shell=False, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise WinHTTPTimeout(tr(
            'Команда netsh не ответила вовремя. Проверьте состояние через tools winhttp status.',
            'netsh timed out. Check the state with tools winhttp status.',
        )) from exc
    except OSError as exc:
        raise WinHTTPError(tr('Не удалось запустить netsh.', 'Could not run netsh.')) from exc
    if done.returncode != 0:
        raise WinHTTPError(tr(
            'Команда netsh завершилась с ошибкой. Для изменения WinHTTP нужны права администратора.',
            'netsh failed. Changing WinHTTP requires administrator rights.',
        ))
    return done.stdout or ''


def show_proxy(*, runner=None, platform=None):
    """Read current WinHTTP proxy settings without changing them."""
    _require_windows(platform)
    return parse_show_proxy(_run(['netsh', 'winhttp', 'show', 'proxy'], runner=runner))


def _set_command(server, bypass):
    cmd = ['netsh', 'winhttp', 'set', 'proxy', f'proxy-server={server}']
    if bypass:
        cmd.append(f'bypass-list={bypass}')
    return cmd


def _restore_command(state):
    if state['direct']:
        return ['netsh', 'winhttp', 'reset', 'proxy']
    return _set_command(state['server'], state.get('bypass'))


@dataclass
class WinHTTPPlan:
    action: str
    journal: object
    saved: tuple
    current: dict
    target: dict | None = None
    record: dict | None = None
    command: list | None = None
    already_set: bool = False
    replacing: bool = False
    left_alone: bool = False


def plan_on(folder, port, source, *, runner=None, platform=None):
    """Preview setting WinHTTP to our loopback proxy and prepare the undo journal."""
    _require_windows(platform)
    if source not in ('vpn', 'gateway'):
        raise WinHTTPError(tr('Неизвестный источник прокси.', 'Unknown proxy source.'))
    server = expected_server(port)
    target = {'direct': False, 'server': server, 'bypass': BYPASS}
    journal = folder / 'winhttp.json'
    saved = tool_files.read(journal)
    current = show_proxy(runner=runner, platform=platform)
    if saved[0] is not None:
        record = _load_journal(saved[0])
        if record.get('after') != target:
            raise WinHTTPError(tr(
                'WinHTTP уже сохранён с другой настройкой. Сначала выполните tools winhttp off.',
                'WinHTTP already has another saved setting. Run tools winhttp off first.',
            ))
        if current != target:
            raise WinHTTPError(tr(
                'WinHTTP изменён вручную. Выполните tools winhttp off, затем при желании tools winhttp on.',
                'WinHTTP was changed manually. Run tools winhttp off, then tools winhttp on if wanted.',
            ))
        return WinHTTPPlan('on', journal, saved, current, target=target, record=record, already_set=True)
    record = {'before': current, 'after': target, 'source': source, 'port': port}
    return WinHTTPPlan(
        'on', journal, saved, current, target=target, record=record,
        command=_set_command(server, BYPASS), replacing=not current['direct'],
    )


def _check_proxy(plan, expected, *, runner, platform):
    if show_proxy(runner=runner, platform=platform) != expected:
        raise WinHTTPError(tr(
            'Настройка WinHTTP отличается от ожидаемой. Проверьте её через tools winhttp status.',
            'WinHTTP differs from the expected setting. Check it with tools winhttp status.',
        ))


def apply_on(plan, *, runner=None, platform=None):
    """Keep the undo record unless a failed write left the old setting intact."""
    _require_windows(platform)
    if plan.already_set:
        return False
    _check_proxy(plan, plan.current, runner=runner, platform=platform)
    if tool_files.read(plan.journal) != plan.saved:
        raise WinHTTPError(tr('Журнал WinHTTP изменился. Повторите команду.', 'WinHTTP journal changed. Try again.'))
    encoded = json.dumps(plan.record)
    tool_files.write(plan.journal, plan.saved, encoded)
    written = tool_files.read(plan.journal)
    try:
        _run(plan.command, runner=runner)
    except WinHTTPTimeout:
        # Keep the journal: netsh may have changed WinHTTP before timing out.
        raise
    except Exception:
        try:
            if show_proxy(runner=runner, platform=platform) == plan.current:
                tool_files.write(plan.journal, written, None)
        except (OSError, ValueError):
            pass
        raise
    _check_proxy(plan, plan.target, runner=runner, platform=platform)
    return True


def plan_off(folder, *, runner=None, platform=None):
    """Preview restoring previous WinHTTP settings offline (no running proxy required)."""
    _require_windows(platform)
    journal = folder / 'winhttp.json'
    saved = tool_files.read(journal)
    if saved[0] is None:
        return None
    record = _load_journal(saved[0])
    if 'before' not in record or 'after' not in record:
        raise WinHTTPError(tr('Журнал WinHTTP повреждён.', 'WinHTTP journal is damaged.'))
    before = record['before']
    after = record['after']
    if not isinstance(before, dict) or not isinstance(before.get('direct'), bool):
        raise WinHTTPError(tr('Журнал WinHTTP повреждён.', 'WinHTTP journal is damaged.'))
    if not before['direct']:
        server = before.get('server')
        if not isinstance(server, str) or _clean_field(server) is None:
            raise WinHTTPError(tr('Журнал WinHTTP повреждён.', 'WinHTTP journal is damaged.'))
        bypass = before.get('bypass')
        if bypass is not None:
            if not isinstance(bypass, str):
                raise WinHTTPError(tr('Журнал WinHTTP повреждён.', 'WinHTTP journal is damaged.'))
            _clean_field(bypass)
    current = show_proxy(runner=runner, platform=platform)
    if current == before:
        return WinHTTPPlan('off', journal, saved, current, target=before, record=record, command=None)
    if current != after:
        return WinHTTPPlan('off', journal, saved, current, target=before, record=record, left_alone=True)
    return WinHTTPPlan('off', journal, saved, current, target=before, record=record, command=_restore_command(before))


def apply_off(plan, *, runner=None, platform=None):
    """Restore previous WinHTTP settings when unchanged, then delete the journal."""
    _require_windows(platform)
    if plan is None:
        return False
    _check_proxy(plan, plan.current, runner=runner, platform=platform)
    if tool_files.read(plan.journal) != plan.saved:
        raise WinHTTPError(tr('Журнал WinHTTP изменился. Повторите команду.', 'WinHTTP journal changed. Try again.'))
    if plan.command is not None and not plan.left_alone:
        _run(plan.command, runner=runner)
        _check_proxy(plan, plan.target, runner=runner, platform=platform)
    tool_files.write(plan.journal, plan.saved, None)
    return not plan.left_alone
