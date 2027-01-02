"""The devices of the home gateway: who may go directly now, which way each went, and the server for games.

Parts of `container.py`, which runs the gateway. The words for people are here, what was seen is in `unblock.service.home`.
"""
from __future__ import annotations

import ipaddress
import math
from pathlib import Path
import threading
import time

from proxy_workbench.base.i18n import tr
from proxy_workbench.unblock.nodes.model import UnblockError


class Gate:
    """The wall in its two forms, see `runtime_apart`: open for everybody of the home, or only for those who go directly.

    Called with True or False. It returns the seconds until no question for a name of the others is on its way any more.
    """

    #: The core gives up a question after five seconds, and repeats it only while there is somebody to ask.
    QUIET = 8.0

    def __init__(self, wall, everybody, few, clock=time.monotonic):
        self._wall, self._everybody, self._few, self._clock = wall, tuple(everybody), tuple(few), clock
        self._wide, self._since, self._kept, self._lock = True, None, {}, threading.Lock()

    def begin(self):
        """Closed for the others from the first moment. Nobody has asked anything yet, so there is nothing to wait for."""
        self(False)
        self._since = -math.inf

    def __call__(self, wide):
        with self._lock:
            if wide != self._wide:
                self._kept = self._refused()    # They go with the table.
                try:
                    self._wall.load(self._everybody if wide else self._few, pages=self._everybody, notes=self.tells)
                except OSError:                 # The table before it stays. The next look tries again.
                    return 0.0 if wide else math.inf
                self._wide, self._since = wide, self._clock()
            return 0.0 if wide else max(0.0, self._since + self.QUIET - self._clock())

    @property
    def tells(self):
        """Whether this kernel writes down who was refused."""
        return bool(getattr(self._wall, 'notes', False))

    def _refused(self):
        now = self._clock()
        found = {address: at for address, at in self._kept.items() if now - at < 600}
        try:
            for address, ago in (self._wall.refused() if self.tells else {}).items():
                found[address] = max(now - ago, found.get(address, now - ago))
        except OSError:
            pass
        return found

    def refused(self):
        """{address: seconds since then} of the senders that got nothing."""
        now = self._clock()
        return {address: now - at for address, at in self._refused().items()}


class Games:
    """`PW_VPN_UDP=yes`: of the servers that carry UDP the quickest one, looked for once after each change of the server."""

    SOON, LATER = 60.0, 600.0           # seconds between two searches: without UDP now, and with it

    def __init__(self, service, log, clock=time.monotonic):
        self._service, self._log, self._clock = service, log, clock
        self._job, self._settled, self._last, self._told = None, None, -math.inf, set()

    @property
    def trying(self):
        return self._job is not None and self._job.state == 'running'

    def tick(self, current, truth):
        calls = truth.get('calls')
        if self.trying:
            return
        if self._job is not None:
            job, self._job, self._last = self._job, None, self._clock()
            if job.state == 'done':
                self._settled = (getattr(job, 'result', None) or {}).get('id') or current
                delay = (truth.get('calls_loss') or {}).get('delay_ms')
                self._log(tr('Для игр выбран самый быстрый сервер с UDP', 'The quickest server with UDP is chosen for games')
                          + (tr(f': задержка {delay} мс.', f': delay {delay} ms.') if delay else '.'))
            elif job.code == 'no_calls_server':
                self._settled = current
                self._none(current)
            # Else somebody plays now, or the connection has changed: it is asked again later.
            return
        # An answer about the present server comes when the others have been measured too.
        if current == self._settled or calls is None or self._clock() < self._last + (
                self.SOON if calls == 'blocked' else self.LATER):
            return
        self._last = self._clock()
        reply = self._service.act(dict(action='calls.server', quickest=True))
        if reply.get('ok') and reply.get('job'):
            self._job = self._service.jobs.get(reply['job'])
        elif calls == 'blocked':
            self._none(current)

    def _none(self, current):
        if current not in self._told:
            self._told.add(current)
            self._log(tr('Сервер для UDP не нашёлся, но обычные соединения по TCP работают.',
                         'No server with UDP was found, but regular TCP connections still work.'))


class Lists:
    """One line in the log when a list has arrived, because the devices of the children wait for theirs."""

    def __init__(self, service, log, settings):
        self._log, self._waiting = log, []
        if settings['block_ads']:
            self._waiting.append((service.names, lambda count: tr(
                f'Список рекламы и слежки загружен: {count} имён.', f'The list of ads and trackers is here: {count} names.')))
        if settings['kid_devices']:
            self._waiting.append((service.home.names, lambda count: tr(
                f'Список сайтов для взрослых загружен: {count} имён. Детские устройства открыты.',
                f'The list of sites for adults is here: {count} names. The devices of the children are open.')))

    def tick(self):
        for row in [row for row in self._waiting if row[0].rows()]:
            self._waiting.remove(row)
            self._log(row[1](len(row[0].rows())))


# -- what a person reads ------------------------------------------------------

def ask(data):
    """What the running gateway of this container knows, or None."""
    from proxy_workbench.unblock.service.service import ask as request
    try:
        reply = request(Path(data) / 'unblock', {'action': 'home.view'}, timeout=20)
    except UnblockError:
        return None
    return reply if reply['ok'] else None


def country_name(code):
    from proxy_workbench.proxies.checks.geography import geo
    known = geo.country(code) if code else None
    return tr(known.name_ru, known.name_en) if known else code


def delay_of(view):
    """The delay of a game when it is known, else that of a page."""
    return view.get('udp_delay') or view.get('delay')


def now_text(view):
    """One line about this moment, or '' when nobody knows."""
    if view is None:
        return ''
    if view['phase'] != 'connected':
        return tr('Сейчас: рабочего сервера нет.', 'Now: no server works.')
    facts = [country_name(view['country'])] if view['country'] else []
    if delay_of(view):
        facts.append(tr(f'задержка {delay_of(view)} мс', f'delay {delay_of(view)} ms'))
    if view['udp'] in ('pass', 'blocked'):
        facts.append(tr('UDP для игр проходит', 'UDP for games gets through') if view['udp'] == 'pass' else
                     tr('UDP для игр не проходит', 'UDP for games does not get through'))
    return ', '.join([tr('Сейчас: VPN работает', 'Now: the VPN works'), *facts]) + '.'


def within(address, networks):
    return any(ipaddress.ip_address(address) in ipaddress.ip_network(item) for item in networks)


def _ago(seconds):
    if seconds is None:
        return '-'
    if seconds < 60:
        return tr(f'{seconds} с назад', f'{seconds} s ago')
    return tr(f'{seconds // 60} мин назад', f'{seconds // 60} min ago')


def _remarks(address, settings):
    if within(address, settings['direct_devices']):
        yield tr('всегда напрямую', 'always directly')
    elif settings['when_down'] == 'closed' and within(address, settings['direct_when_down']) and not (
            within(address, settings['devices'])):
        yield tr('без VPN напрямую', 'directly without a VPN')
    if within(address, settings['kid_devices']):
        yield tr('детский режим', 'kids mode')


def devices_text(view, settings, gateway):
    """The answer to "Is my console really going through the VPN?"."""
    head = (tr('Устройство', 'Device'), tr('Через VPN', 'Through the VPN'), tr('Напрямую', 'Directly'), tr('Отказано', 'Refused'))
    rows = [(row['address'], *(_ago(row[way]) for way in ('vpn', 'direct', 'refused')),
             ', '.join(_remarks(row['address'], settings))) for row in view['devices']]
    wide = [max(len(row[place]) for row in (head, *rows)) for place in range(4)]
    lines = [now_text(view)]
    if view['kids'] is not None:
        lines.append(tr(f'Детский режим: в списке {view["kids"]} сайтов.', f'Kids mode: {view["kids"]} sites are on the list.')
                     if view['kids'] else tr('Детский режим: списка сайтов ещё нет, поэтому эти устройства закрыты.',
                                             'Kids mode: the list of sites is not here yet, so these devices are closed.'))
    if view['ads'] is not None:
        lines.append(tr(f'Реклама: в списке {view["ads"]} имён.', f'Ads: {view["ads"]} names are on the list.')
                     if view['ads'] else tr('Реклама: списка ещё нет, она пока проходит.',
                                            'Ads: the list is not here yet, so they still get through.'))
    lines.append('')
    if rows:
        lines += [tr('Устройства за последние 10 минут:', 'Devices of the last 10 minutes:'), '']
        lines += ['  ' + '   '.join(text.ljust(size) for text, size in zip(row, wide)).rstrip()
                  + (f'   ({row[4]})' if row[4:] and row[4] else '') for row in (head, *rows)]
    else:
        lines.append(tr('За последние 10 минут ни одно устройство не выходило через этот компьютер.',
                        'No device has used this computer in the last 10 minutes.'))
    lines += ['', tr(
        '«Отказано»: устройства нет в PW_VPN_DEVICES, не было рабочего сервера, сервер не пропускает UDP или соединение было '
        'без шифрования, а его мог бы прочитать чужой сервер.',
        '"Refused": the device is not in PW_VPN_DEVICES, no server worked, the server does not carry UDP, or the connection was '
        'not encrypted and a server of a stranger could have read it.')]
    if not view['tells']:
        lines.append(tr('Ядро этого Linux не запоминает, кому отказал фильтр, поэтому чужих устройств в списке нет.',
                        'This Linux does not keep whom its filter has refused, so strange devices are missing here.'))
    lines += [tr('Какие сайты они открывали, не записывается.', 'Which sites they opened is not written down.'), tr(
        f'Устройства нет в списке? Откройте на нём http://{gateway}, там видно, чего не хватает.',
        f'A device is missing? Open http://{gateway} on it, the page says what is wrong.')]
    return '\n'.join(lines)


def last_seen_text(seconds):
    """Short label for when a desktop-gateway device was last seen through the VPN."""
    if seconds is None or type(seconds) is bool or not isinstance(seconds, (int, float)) or seconds < 0:
        return tr('Ещё не выходило через VPN.', 'Not seen through the VPN yet.')
    secs = int(seconds)
    if secs < 60:
        return tr(f'Последний раз через VPN: {secs} с назад.', f'Last seen through the VPN: {secs} s ago.')
    mins = secs // 60
    if mins < 60:
        return tr(f'Последний раз через VPN: {mins} мин назад.', f'Last seen through the VPN: {mins} min ago.')
    hours = mins // 60
    return tr(f'Последний раз через VPN: {hours} ч назад.', f'Last seen through the VPN: {hours} h ago.')


def desktop_summary(status):
    """Readable one-line summary of the desktop home gateway status without storing site names."""
    if not isinstance(status, dict) or not status.get('running'):
        return tr('Шлюз выключен.', 'Gateway is off.')
    seen = status.get('last_seen') or {}
    recent = min(seen.values()) if seen else None
    mode = tr('режим «Всё» (TCP и UDP)', '"Everything" mode (TCP and UDP)') if status.get('mode') == 'everything' else tr(
        'веб-шлюз (DNS, HTTP, HTTPS)', 'web gateway (DNS, HTTP, HTTPS)')
    return f'{tr("Шлюз работает", "Gateway is on")}: {mode}. {last_seen_text(recent)}'
