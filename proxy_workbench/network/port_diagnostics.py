"""Compare requested loopback ports with local Workbench settings, without probing."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re
import stat

from proxy_workbench.base.i18n import tr
from proxy_workbench.base.route_policy import unique_fields


_FLAGS = {'api_port': '--api-port', 'gateway_port': '--gateway-port', 'gui_port': '--port'}
_GROUP_LIMIT = 8 * 1024 * 1024


def _fixed(value):
    return type(value) is int and 1 <= value <= 65535


def _gui(doc):
    # The marker survives exit. Even a well-formed launch ID proves no ownership.
    instance = doc.get('instance')
    if not (_fixed(doc.get('port')) and isinstance(instance, str) and re.fullmatch('[a-f0-9]{32}', instance)):
        raise ValueError
    return doc['port']


def _gateway(doc):
    port = doc.get('listen_port')
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError
    return port


def _groups(doc):
    # Extract only the port column. Importing the group manager would pull
    # in the GUI, checker and optional dependencies on the doctor path.
    if type(doc.get('schema')) is not int or doc['schema'] != 1 or not isinstance(doc.get('groups'), list):
        raise ValueError
    counts = Counter()
    for entry in doc['groups']:
        if not isinstance(entry, dict) or not _fixed(entry.get('port')):
            raise ValueError
        counts[entry['port']] += 1
    return counts


def _read(path, extract, limit=64 * 1024):
    """Read only a bounded regular file. Never include input or errors in output."""
    try:
        if not stat.S_ISDIR(path.parent.lstat().st_mode):
            return 'unsafe', None
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            return 'unsafe', None
        if before.st_size > limit:
            return 'too_large', None
        flags = (os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
                 | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            current = os.fstat(stream.fileno())
            if not stat.S_ISREG(current.st_mode) or not os.path.samestat(before, current):
                return 'unsafe', None
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            return 'too_large', None
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if not isinstance(doc, dict):
            raise ValueError
        return 'ok', extract(doc)
    except FileNotFoundError:
        return 'missing', None
    except OSError:
        return 'unreadable', None
    except (ValueError, RecursionError):
        return 'invalid', None


def _describe(number, roles, count, gui, gateway):
    flags = ', '.join(_FLAGS[role] for role in roles)
    detail = [tr(f'Для {flags} выбран порт {number}.', f'Port {number} was selected for {flags}.')]
    if count:
        detail.append(tr(f'Совпадений в настройках групп — {count}.', f'Matching saved group entries — {count}.'))
    if gui:
        detail.append(tr('Номер совпадает с последним сохранённым портом интерфейса.',
                         'The last recorded GUI port matches.'))
    if gateway:
        detail.append(tr('Номер совпадает с сохранённой настройкой шлюза.',
                         'The saved gateway port also matches.'))
    detail.append(tr('Владелец порта не установлен.', 'Port ownership is unverified.'))

    if count:
        action = tr(f'Назначьте разные порты в разделе «Ротирующий шлюз → Порты групп» и в {flags}.',
                    f'Use distinct ports in Rotating Gateway → Group ports and for {flags}.')
    elif len(roles) > 1:
        action = tr(f'Укажите разные номера для {flags}.', f'Choose different ports for {flags}.')
    elif roles == ['gui_port']:
        action = tr('Проверьте, открыт ли интерфейс. Для автоматического выбора укажите --port 0.',
                    'Check whether the GUI is open. Use --port 0 for automatic selection.')
    elif gui:
        action = tr(f'Проверьте, открыт ли интерфейс. Задайте другой номер в {flags} или используйте --port 0.',
                    f'Check whether the GUI is open. Change {flags} or use --port 0 for the GUI.')
    elif gateway and roles != ['gateway_port']:
        action = tr(f'Сверьте порт шлюза с {flags}. Если нужны обе службы, укажите разные порты.',
                    f'Compare the gateway port with {flags}. Select different ports if you need both services.')
    else:
        action = tr(f'Если привязка не удалась, проверьте настройки и выберите другой порт для {flags}.',
                    f'If binding failed, review your settings and choose a different port for {flags}.')
    return ' '.join(detail), action


def inspect(data: Path, *, port, api_port, gateway_port):
    """Describe only requested, fixed port numbers. None excludes a role, zero is dynamic."""
    requested, dynamic, invalid = {}, [], []
    for role, number in (('api_port', api_port), ('gateway_port', gateway_port), ('gui_port', port)):
        if number is None:
            continue
        if _fixed(number):
            requested.setdefault(number, []).append(role)
        elif type(number) is int and number == 0:
            dynamic.append(role)
        else:
            invalid.append(role)

    folder = Path(data)
    gui_status, gui = _read(folder / 'gui-address.json', _gui)
    gateway_status, gateway = _read(folder / 'api-gateway-config.json', _gateway)
    group_status, groups = _read(folder / 'group-ports.json', _groups, _GROUP_LIMIT)
    groups = groups or Counter()
    ports = []
    for number, roles in requested.items():
        count = groups[number]
        detail, action = _describe(number, roles, count, number == gui, number == gateway)
        ports.append(dict(port=number, requested_by=roles, group_count=count, gui_marker=number == gui,
                          gateway_config=number == gateway, conflict=len(roles) > 1 or count > 0,
                          owner_verified=False, detail=detail, action=action))
    return dict(owner_verified=False, ports=ports, conflicts=sum(row['conflict'] for row in ports),
                group_count=sum(groups.values()), duplicate_group_ports=sum(n > 1 for n in groups.values()),
                dynamic=dynamic, invalid=invalid,
                sources=dict(gui=gui_status, gateway=gateway_status, groups=group_status))
