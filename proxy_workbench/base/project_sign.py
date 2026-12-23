"""One quiet sign that leads to the project: its words, its address and its switch.

Files with comments, reports and pages that other people open ask here for the same short text. It is a
constant: it says what the program is and where it lives, never who made the file, when or on which computer.
Formats without comments and plain lists of proxies stay clean.

The switch is one for all of them. `auto` shows the sign only on a computer whose clock names a place where
such programs are nothing special. Where the internet is heavily filtered, where the law restricts VPN programs,
and where the clock tells no place at all, nobody carries a sign that he did not choose. `on` and `off` are the
person's own decision. The page saves it as `project-sign.json` in the data folder, and PROXY_WORKBENCH_SIGN=on
or =off decides for one process, for example in a container.
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
import re
import sys

from .branding import PRODUCT_NAME, PRODUCT_VERSION, PROJECT_URL
from .i18n import tr
from proxy_workbench.desktop.tray_texts import LANGUAGES, TEXTS, words


STATE_NAME = 'project-sign.json'
ENV = 'PROXY_WORKBENCH_SIGN'
MODES = ('auto', 'on', 'off')
ADDRESS = PROJECT_URL.removeprefix('https://')
#: The one wording, for files. It lives with the words of the menu, so the packs of the page translate it.
#: English and ASCII here: some readers of PAC files know nothing else.
LINE = f'{TEXTS["about"][1]}. {PROJECT_URL}'

#: The clocks of places where the internet is heavily filtered or VPN programs are restricted by law, as the systems
#: name them. Windows gives some of them one name with their neighbours, who then have to turn the sign on as well.
_RESTRICTED = frozenset("""
Asia/Shanghai Asia/Urumqi Asia/Chongqing Asia/Harbin Asia/Kashgar PRC
Asia/Tehran Iran Asia/Yangon Asia/Rangoon Europe/Minsk Asia/Ashgabat Asia/Ashkhabad Asia/Pyongyang
Asia/Baghdad Asia/Muscat Asia/Dubai Asia/Karachi
Europe/Moscow W-SU Europe/Kaliningrad Europe/Simferopol Europe/Kirov Europe/Volgograd Europe/Astrakhan
Europe/Saratov Europe/Ulyanovsk Europe/Samara Asia/Yekaterinburg Asia/Omsk Asia/Novosibirsk Asia/Barnaul
Asia/Tomsk Asia/Novokuznetsk Asia/Krasnoyarsk Asia/Irkutsk Asia/Chita Asia/Yakutsk Asia/Khandyga
Asia/Vladivostok Asia/Ust-Nera Asia/Magadan Asia/Sakhalin Asia/Srednekolymsk Asia/Kamchatka Asia/Anadyr
Europe/Istanbul Asia/Istanbul Turkey Africa/Cairo Egypt America/Havana Cuba America/Caracas Asia/Damascus
Asia/Riyadh Asia/Bahrain Asia/Aden Asia/Baku Asia/Dushanbe Asia/Tashkent Asia/Samarkand Asia/Ho_Chi_Minh Asia/Saigon
Asia/Almaty Asia/Qyzylorda Asia/Qostanay Asia/Aqtobe Asia/Aqtau Asia/Atyrau Asia/Oral
Africa/Addis_Ababa Africa/Asmara Africa/Asmera Africa/Kampala Africa/Dar_es_Salaam
""".split()) | frozenset(name + ' Standard Time' for name in (
    'China', 'Iran', 'Myanmar', 'Belarus', 'West Asia', 'North Korea', 'Arabic', 'Arabian', 'Pakistan', 'Russian',
    'Kaliningrad', 'Volgograd', 'Astrakhan', 'Saratov', 'Ekaterinburg', 'Omsk', 'N. Central Asia', 'Altai', 'Tomsk',
    'North Asia', 'North Asia East', 'Transbaikal', 'Yakutsk', 'Vladivostok', 'Sakhalin', 'Magadan',
    'Turkey', 'Egypt', 'Cuba', 'Venezuela', 'Syria', 'Arab', 'Azerbaijan', 'Central Asia', 'Qyzylorda', 'SE Asia',
    'E. Africa',
)) | {'Russia Time Zone 3', 'Russia Time Zone 10', 'Russia Time Zone 11'}

#: A clock that tells no place: UTC of a server or a container, a bare offset, a file without a name.
_NOWHERE = re.compile(r'|Etc/.*|/.*|.*\d.*|UTC|UCT|GMT|Greenwich|Universal|Zulu|Factory|localtime')

_folder = None


# --- The switch ------------------------------------------------------------------

def use(data):
    """The data folder of this process. The page and the terminal name it at the start."""
    global _folder
    _folder = Path(data) if data else None


def _path(data=None):
    if data or _folder:
        return Path(data or _folder) / STATE_NAME
    from . import paths
    return paths.default_data() / STATE_NAME


def _read(data=None):
    try:
        state = json.loads(_path(data).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except Exception:       # Never stops a file or a page. The choice may have been "off", so it counts as "off".
        return dict(mode='off')
    return state if isinstance(state, dict) else dict(mode='off')


def _write(data, **changes):
    from proxy_workbench.desktop.profile import _write_json
    _write_json(_path(data), {**_read(data), **changes})


def _clock():
    """The name of the time zone of this computer. Asks nobody."""
    try:
        if sys.platform == 'win32':
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r'SYSTEM\CurrentControlSet\Control\TimeZoneInformation') as key:
                return str(winreg.QueryValueEx(key, 'TimeZoneKeyName')[0]).partition('\0')[0]
        name = os.environ.get('TZ', '').lstrip(':')
        if not name or name.startswith('/'):
            name = os.path.realpath(name or '/etc/localtime')
            if 'zoneinfo/' not in name:     # Some systems copy the file, and its name stands beside it.
                name = Path('/etc/timezone').read_text(encoding='ascii').strip()
        return name.rpartition('zoneinfo/')[2].removeprefix('posix/').removeprefix('right/')
    except (OSError, ValueError):
        return ''


def _place():
    """What the clock tells about the place: `restricted`, `unknown` or `open`."""
    name = _clock()
    return 'restricted' if name in _RESTRICTED else 'unknown' if _NOWHERE.fullmatch(name) else 'open'


def mode(data=None) -> str:
    """The choice that counts: of this process, else the saved one, else `auto`."""
    return _chosen(_read(data))


def _chosen(state):
    return next((value for value in (os.environ.get(ENV, '').strip().lower(), state.get('mode')) if value in MODES), 'auto')


def shown(data=None) -> bool:
    """Whether what leaves this computer carries the sign."""
    chosen = mode(data)
    return _place() == 'open' if chosen == 'auto' else chosen == 'on'


def invited(data=None, state=None) -> bool:
    """Whether the person at this computer may be asked for a star. Nobody else sees that, so UTC is no obstacle.

    The one rule for the terminal and for the page: a star is public, and where such programs are restricted nobody
    is asked for one. `state` is the file when somebody has read it already.
    """
    chosen = mode(data) if state is None else _chosen(state)
    return _place() != 'restricted' if chosen == 'auto' else chosen == 'on'


# --- The sign --------------------------------------------------------------------

def comment(mark='#', *, end='\n') -> str:
    """The sign as one comment of a generated file, or nothing."""
    return f'{mark} {LINE}{end}' if shown() else ''


def field() -> dict:
    """The sign as a field for formats that ignore names beginning with `x-` and have no room for a comment."""
    return {'x-project': LINE} if shown() else {}


def unit() -> str:
    """For a systemd unit: `systemctl status` shows it as the documentation of the service."""
    return f'Documentation={PROJECT_URL}\n' if shown() else ''


def card():
    """For a page that builds itself in the language of its reader: the address and the words, or None."""
    return dict(url=PROJECT_URL, text={language: words(language)('about') for language in LANGUAGES}) if shown() else None


def footer(language='', *, link=True) -> str:
    """The sign at the end of a page, or nothing. The link tells GitHub nothing about the page.

    Without a language it has English and Russian, and the style of the page hides the other one. Saved reports
    promise to hold no links at all, so they name the address as text."""
    if not shown():
        return ''
    say = ''.join(f'<span lang="{name}">{html.escape(words(name)("about"))}</span>' for name in ('en', 'ru')
                  if language in ('', name))
    place = f'<a href="{PROJECT_URL}" target="_blank" rel="noopener noreferrer">{ADDRESS}</a>' if link else ADDRESS
    return f'<footer><small>{say}<br>{place}</small></footer>\n'


def sign(page, language='', *, link=True):
    """The page with the sign after its text."""
    end = '</main>' if '</main>' in page else '</body>'
    return (footer(language, link=link) + end).join(page.rsplit(end, 1))


def help_line() -> str:
    """The last line of --help."""
    return tr('Исходный код, новости и помощь: ', 'Source code, news and help: ') + PROJECT_URL


def banner():
    """The first line in the log of a container: what runs there and where it comes from."""
    if os.environ.get('PROXY_WORKBENCH_CONTAINER') and mode() != 'off':
        print(f'{PRODUCT_NAME} {PRODUCT_VERSION} · {PROJECT_URL}', file=sys.stderr, flush=True)


def thank(data, *, stream=None) -> bool:
    """The only invitation of the terminal: once for a data folder, after a result and only to a person who reads it.

    The page of the application keeps the same mark in the same file, so nobody is asked in both places."""
    stream = sys.stdout if stream is None else stream
    try:
        if (not stream.isatty() or not sys.stderr.isatty() or os.environ.get('CI') or os.environ.get('TERM') == 'dumb'
                or not invited(data) or _read(data).get('thanked')):
            return False
        _write(data, thanked=True)      # First, so that a folder that cannot be written never repeats the line.
        print(tr('\nПомогло? Поставьте звезду на GitHub: так программу найдут другие. Звёзды видны всем.\n',
                 '\nDid it help? Star it on GitHub: that is how others find it. Stars are public.\n') + PROJECT_URL,
              file=stream, flush=True)
    except (OSError, ValueError, AttributeError, RuntimeError):
        return False
    return True


# --- The page of the application ---------------------------------------------------

def handler(app, payload):
    """`/api/project-sign`: read the switch or save it."""
    if not isinstance(payload, dict) or payload.get('action') not in ('status', 'save'):
        return dict(ok=False, code='invalid_settings')
    if payload['action'] == 'save':
        if set(payload) != {'action', 'shown'} or type(payload['shown']) is not bool:
            return dict(ok=False, code='invalid_settings')
        try:
            _write(app.data, mode='on' if payload['shown'] else 'off')
        except OSError:
            return dict(ok=False, code='save_failed')
    elif set(payload) != {'action'}:
        return dict(ok=False, code='invalid_settings')
    fixed = os.environ.get(ENV, '').strip().lower() in MODES
    return dict(ok=True, shown=shown(app.data), fixed=fixed, url=PROJECT_URL)
