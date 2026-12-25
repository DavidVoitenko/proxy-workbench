"""What the page says about the project itself: one invitation, one line after an update, the people who took part.

The invitation comes once for a data folder, only after the program has really helped several times, and any
answer ends it for good. The terminal keeps the same promise in the same file, `project-sign.json`: whoever was
asked there is not asked here. Until then the file counts how often the program has helped. After the answer the
counters are deleted. The file also names the version that this folder saw last, for the line after an update.

Nothing here opens a connection, and nothing of the file is ever sent.
"""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import re
import threading

from proxy_workbench.base import paths, project_sign
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from proxy_workbench.desktop.host import compare_versions
from proxy_workbench.desktop.profile import _write_json


STATE_NAME = 'project-sign.json'
PEOPLE = paths.PACKAGE / 'contributors.json'
#: The invitation waits for the third connection and the second day, whichever comes later. Whoever only looks
#: for proxies is asked after the second search that has found some.
CONNECTIONS, SEARCHES, DAYS = 3, 2, 2
#: Every version of this page leaves it in the data folder. The terminal does not, so its first use is no update.
_TRACE = 'gui-instance.lock'
_VERSION = re.compile(r'\d{1,9}\.\d{1,9}\.\d{1,9}')
_MARK = re.compile(r'[\w.:-]{1,64}', re.ASCII)
_LOGIN = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})')
_lock = threading.Lock()


# --- The file ---------------------------------------------------------------------

def _read(data):
    """What stands there but cannot be read may have been a "no", so it counts as one."""
    try:
        state = json.loads((Path(data) / STATE_NAME).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        return dict(mode='off')
    return state if isinstance(state, dict) else dict(mode='off')


def _save(data, state):
    """Returns whether it is on the disk. A folder that cannot be written never leads to an invitation."""
    try:
        _write_json(Path(data) / STATE_NAME, state)
    except OSError:
        return False
    return True


def _helped(state):
    """The counters, whatever somebody has done to the file."""
    row = state.get('helped')
    row = row if isinstance(row, dict) else {}
    return dict({name: row[name] if type(row.get(name)) is int and 0 <= row[name] < 1000 else 0
                 for name in ('connection', 'search', 'days')},
                **{name: row[name] if isinstance(row.get(name), str) else '' for name in ('day', 'last_connection', 'last_search')})


# --- An update ----------------------------------------------------------------------

def arrive(data):
    """Called at the start, before anything else touches the folder. Remembers the version of the program."""
    data = Path(data)
    with _lock:
        state = _read(data)
        seen = state.get('version')
        if seen == PRODUCT_VERSION:
            return
        if isinstance(seen, str) and _VERSION.fullmatch(seen):
            newer = compare_versions(PRODUCT_VERSION, seen) > 0
        else:                           # Versions before 4.0 did not write this down.
            newer = (data / _TRACE).exists()
        _save(data, dict(state, version=PRODUCT_VERSION, updated=newer))


# --- The invitation -------------------------------------------------------------------

def _over(state):
    """Asked already, here or in the terminal, or nobody may be asked here. Then nothing is counted any more."""
    return bool(state.get('thanked')) or not project_sign.invited(state=state)


def _invite(state):
    if _over(state):
        return ''
    helped = _helped(state)
    if helped['connection'] >= CONNECTIONS and helped['days'] >= DAYS:
        return 'connection'
    return 'search' if not helped['connection'] and helped['search'] >= SEARCHES else ''


def _today(data, state, today):
    """Counts the days of use up to the second one. No list of days is kept, only the last one."""
    if _over(state):
        if 'helped' in state:
            state = {name: value for name, value in state.items() if name != 'helped'}
            _save(data, state)
        return state
    helped = _helped(state)
    if helped['days'] >= DAYS or helped['day'] == today:
        return state
    state = dict(state, helped=dict(helped, day=today, days=helped['days'] + 1))
    _save(data, state)
    return state


def status(data, *, today=None):
    with _lock:
        state = _today(data, _read(data), today or date.today().isoformat())
    return dict(ok=True, version=PRODUCT_VERSION, updated=state.get('updated') is True, invite=_invite(state),
                here=people()['here'])


def worked(data, kind, mark, *, today=None):
    """The program has helped once more. `mark` tells one connection or search from the next, so a reload counts nothing."""
    with _lock:
        state = _today(data, _read(data), today or date.today().isoformat())
        helped, last = _helped(state), f'last_{kind}'
        if not _over(state) and helped[last] != mark:
            state = dict(state, helped=dict(helped, **{kind: helped[kind] + 1, last: mark}))
            _save(data, state)
    return dict(ok=True, invite=_invite(state))


def close(data, what):
    """The person has seen or answered it. It never returns."""
    with _lock:
        state = _read(data)
        if what == 'invite':
            state.pop('helped', None)
            state['thanked'] = True
        else:
            state['updated'] = False
        saved = _save(data, state)
    return dict(ok=saved)


# --- The page about the project --------------------------------------------------------

def people():
    """Names from the file that `packaging/contributors.py` makes: everybody, and those who took part in this version."""
    try:
        found = json.loads(PEOPLE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        found = {}
    names = {key: [name for name in found.get(key, ()) if isinstance(name, str) and _LOGIN.fullmatch(name)]
             for key in ('people', 'here')}
    return names if found.get('version') == PRODUCT_VERSION else dict(names, here=[])


def about():
    from proxy_workbench.unblock.sharing.share import qr_svg

    return dict(ok=True, version=PRODUCT_VERSION, url=PROJECT_URL, people=people()['people'], qr_svg=qr_svg(PROJECT_URL))


def handler(app, payload):
    """`/api/project`. Closed requests with closed answers."""
    refused = dict(ok=False, code='invalid_request')
    if not isinstance(payload, dict):
        return refused
    action, fields = payload.get('action'), set(payload) - {'action'}
    if action == 'status' and not fields:
        return status(app.data)
    if action == 'about' and not fields:
        return about()
    if action == 'worked' and fields == {'kind', 'mark'}:
        kind, mark = payload['kind'], payload['mark']
        if kind in ('connection', 'search') and isinstance(mark, str) and _MARK.fullmatch(mark):
            return worked(app.data, kind, mark)
    if action == 'close' and fields == {'what'} and payload['what'] in ('invite', 'update'):
        return close(app.data, payload['what'])
    if action == 'problem' and {'area', 'codes'} <= fields <= {'area', 'codes', 'pressed', 'lang'}:
        from proxy_workbench.reports import issue_report

        try:
            return dict(ok=True, **issue_report.problem(
                app, payload['area'], payload['codes'],
                pressed=payload.get('pressed'), lang=payload.get('lang', 'en')))
        except ValueError:
            return refused
    return refused
