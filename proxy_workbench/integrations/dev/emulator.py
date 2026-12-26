"""Configure only Android emulators (never physical phones) to use the host proxy."""
from dataclasses import dataclass
import json
import re
import shutil
import subprocess

from proxy_workbench.base import route_policy
from proxy_workbench.base.i18n import tr
from . import tool_files

EMULATOR_SERIAL = re.compile(r'^emulator-\d{4,5}$')
EMULATOR_HOST = '10.0.2.2'
TIMEOUT = 15
_PROXY_VALUE = re.compile(r'^[\w.\[\]:\-]+$')


class EmulatorError(ValueError):
    pass


class EmulatorTimeout(EmulatorError):
    pass


def launch_hint(port, avd='YOUR_AVD'):
    """One-shot emulator launch command; disappears when the emulator closes."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise EmulatorError(tr('Порт должен быть от 1 до 65535.', 'Port must be from 1 to 65535.'))
    return f'emulator -avd {avd} -http-proxy http://127.0.0.1:{port}'


def _validate_serial(serial):
    if not isinstance(serial, str) or not EMULATOR_SERIAL.fullmatch(serial):
        raise EmulatorError(tr(
            'Поддерживаются только эмуляторы вида emulator-5554. Настоящие телефоны здесь не меняются.',
            'Only emulators like emulator-5554 are allowed. Physical phones are never changed here.',
        ))
    return serial


def _load_journal(raw):
    try:
        record = json.loads(raw, object_pairs_hook=route_policy.unique_fields)
    except (ValueError, RecursionError) as exc:
        raise EmulatorError(tr('Журнал эмулятора повреждён.', 'Emulator journal is damaged.')) from exc
    if (not isinstance(record, dict) or record.get('source') not in ('gateway', 'vpn')
            or type(record.get('port')) is not int or not 1 <= record['port'] <= 65535
            or record.get('after') != f"{EMULATOR_HOST}:{record['port']}"):
        raise EmulatorError(tr('Журнал эмулятора повреждён.', 'Emulator journal is damaged.'))
    return record


def _run_adb(args, *, runner=None):
    runner = subprocess.run if runner is None else runner
    try:
        done = runner(['adb', *args], shell=False, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise EmulatorTimeout(tr(
            'Команда adb не ответила вовремя. Проверьте состояние через tools emulator status.',
            'adb timed out. Check the state with tools emulator status.',
        )) from exc
    except OSError as exc:
        raise EmulatorError(tr('Не удалось запустить adb.', 'Could not run adb.')) from exc
    if done.returncode != 0:
        raise EmulatorError(tr('Команда adb завершилась с ошибкой.', 'adb returned an error.'))
    return (done.stdout or '').strip()


def list_emulators(*, runner=None, which=None):
    """Return sorted serials of running Android emulators in state `device`."""
    which = shutil.which if which is None else which
    if not which('adb'):
        raise EmulatorError(tr('adb не найден в PATH.', 'adb was not found in PATH.'))
    output = _run_adb(['devices'], runner=runner)
    found = []
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == 'device' and EMULATOR_SERIAL.fullmatch(parts[0]):
            found.append(parts[0])
    return sorted(found)


def choose_emulator(serial=None, *, runner=None, which=None):
    if serial is not None:
        return _validate_serial(serial)
    found = list_emulators(runner=runner, which=which)
    if not found:
        raise EmulatorError(tr('Не найден запущенный эмулятор Android.', 'No running Android emulator found.'))
    if len(found) > 1:
        raise EmulatorError(tr(
            f'Запущено несколько эмуляторов ({", ".join(found)}). Укажите один через --serial.',
            f'Several emulators are running ({", ".join(found)}). Choose one with --serial.',
        ))
    return found[0]


def get_proxy(serial, *, runner=None):
    serial = _validate_serial(serial)
    raw = _run_adb(['-s', serial, 'shell', 'settings', 'get', 'global', 'http_proxy'], runner=runner)
    if not raw or raw.lower() == 'null' or raw == ':0':
        return None
    if '@' in raw or not _PROXY_VALUE.fullmatch(raw):
        raise EmulatorError(tr(
            'Непонятное или защищённое паролем значение http_proxy на эмуляторе.',
            'Unsupported or credential-bearing http_proxy value on the emulator.',
        ))
    return raw


@dataclass
class EmulatorPlan:
    action: str
    serial: str
    journal: object
    saved: tuple
    current: str | None
    target: str | None
    record: dict
    already_set: bool = False
    left_alone: bool = False


def _journal_path(folder, serial):
    return folder / f'emulator-{serial}.json'


def plan_on(folder, serial, port, source, *, runner=None):
    serial = _validate_serial(serial)
    if type(port) is not int or not 1 <= port <= 65535:
        raise EmulatorError(tr('Порт должен быть от 1 до 65535.', 'Port must be from 1 to 65535.'))
    if source not in ('vpn', 'gateway'):
        raise EmulatorError(tr('Неизвестный источник прокси.', 'Unknown proxy source.'))
    target = f'{EMULATOR_HOST}:{port}'
    journal = _journal_path(folder, serial)
    saved = tool_files.read(journal)
    current = get_proxy(serial, runner=runner)
    if saved[0] is not None:
        record = _load_journal(saved[0])
        if record.get('serial') != serial:
            raise EmulatorError(tr('Журнал эмулятора повреждён.', 'Emulator journal is damaged.'))
        if record.get('after') != target:
            raise EmulatorError(tr(
                'Для этого эмулятора уже сохранён другой порт. Сначала выполните tools emulator off.',
                'Another port is saved for this emulator. Run tools emulator off first.',
            ))
        if current != target:
            raise EmulatorError(tr(
                'Настройка эмулятора изменена вручную. Выполните tools emulator off, затем повторите.',
                'The emulator setting was changed manually. Run tools emulator off, then retry.',
            ))
        return EmulatorPlan('on', serial, journal, saved, current, target, record, already_set=True)
    record = {'serial': serial, 'before': current, 'after': target, 'source': source, 'port': port}
    return EmulatorPlan('on', serial, journal, saved, current, target, record)


def _check_proxy(plan, expected, *, runner):
    if get_proxy(plan.serial, runner=runner) != expected:
        raise EmulatorError(tr(
            'Настройка эмулятора отличается от ожидаемой. Проверьте её через tools emulator status.',
            'Emulator proxy differs from the expected setting. Check it with tools emulator status.',
        ))


def apply_on(plan, *, runner=None):
    if plan.already_set:
        return False
    _check_proxy(plan, plan.current, runner=runner)
    if tool_files.read(plan.journal) != plan.saved:
        raise EmulatorError(tr('Журнал эмулятора изменился. Повторите команду.', 'Emulator journal changed. Try again.'))
    tool_files.write(plan.journal, plan.saved, json.dumps(plan.record))
    written = tool_files.read(plan.journal)
    try:
        _run_adb(['-s', plan.serial, 'shell', 'settings', 'put', 'global', 'http_proxy', plan.target], runner=runner)
    except EmulatorTimeout:
        # Keep the journal: adb may have updated the emulator before timing out.
        raise
    except Exception:
        try:
            if get_proxy(plan.serial, runner=runner) == plan.current:
                tool_files.write(plan.journal, written, None)
        except (OSError, ValueError):
            pass
        raise
    _check_proxy(plan, plan.target, runner=runner)
    return True


def plan_off(folder, serial, *, runner=None):
    serial = _validate_serial(serial)
    journal = _journal_path(folder, serial)
    saved = tool_files.read(journal)
    if saved[0] is None:
        return None
    record = _load_journal(saved[0])
    if record.get('serial') != serial or 'before' not in record or 'after' not in record:
        raise EmulatorError(tr('Журнал эмулятора повреждён.', 'Emulator journal is damaged.'))
    before = record['before']
    if before is not None and (not isinstance(before, str) or '@' in before or not _PROXY_VALUE.fullmatch(before)):
        raise EmulatorError(tr('Прежнее значение эмулятора небезопасно для автоматического возврата.',
                               'Previous emulator value cannot be restored safely.'))
    current = get_proxy(serial, runner=runner)
    if current == before:
        return EmulatorPlan('off', serial, journal, saved, current, before, record, already_set=True)
    if current != record['after']:
        return EmulatorPlan('off', serial, journal, saved, current, before, record, left_alone=True)
    return EmulatorPlan('off', serial, journal, saved, current, before, record)


def apply_off(plan, *, runner=None):
    if plan is None:
        return False
    _check_proxy(plan, plan.current, runner=runner)
    if tool_files.read(plan.journal) != plan.saved:
        raise EmulatorError(tr('Журнал эмулятора изменился. Повторите команду.', 'Emulator journal changed. Try again.'))
    if not plan.left_alone and not plan.already_set:
        if plan.target is None:
            _run_adb(['-s', plan.serial, 'shell', 'settings', 'delete', 'global', 'http_proxy'], runner=runner)
            _run_adb(['-s', plan.serial, 'shell', 'settings', 'put', 'global', 'http_proxy', ':0'], runner=runner)
        else:
            _run_adb(['-s', plan.serial, 'shell', 'settings', 'put', 'global', 'http_proxy', plan.target], runner=runner)
        _check_proxy(plan, plan.target, runner=runner)
    tool_files.write(plan.journal, plan.saved, None)
    return not plan.left_alone and not plan.already_set
