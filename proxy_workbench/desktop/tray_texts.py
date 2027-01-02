"""What the menu of the computer says, in the language that the person has chosen on the page."""
from __future__ import annotations

import ast
import base64
from functools import lru_cache
import json
from pathlib import Path
import re
import zlib

#: All languages of the page. `LANGS` in `frontend/app/language-and-api.js` is the other list, and a test compares them.
LANGUAGES = frozenset('en ru uk de es fr pt it pl tr zh ja fa ar hi id vi ko ur bn uz kk az my'.split())
_PACKS = Path(__file__).parents[1].joinpath('ui') / 'i18n'
_COUNTRIES = Path(__file__).parents[1].joinpath('tray') / 'countries.json'
_MOST = 8 * 1024 * 1024
_FIELD = re.compile(r"""^\s*(\w+): '([^'\\]*)',?$""", re.M)
_ENTRY = re.compile(r"""^\s*'tray\.(\w+)':\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", re.M)

#: Russian and English. The page has the same texts under `tray.*`, and its packs have them in 22 more languages.
TEXTS = dict(
    unreadable=('фон: ошибка чтения состояния', 'background: the state could not be read'),
    stopping=('останавливается…', 'stopping…'),
    scanning=('проверка прокси', 'checking proxies'),
    collecting=('сбор источников', 'collecting sources'),
    exporting=('экспорт', 'exporting'),
    starting=('запуск', 'starting'),
    waiting=('ожидание', 'waiting'),
    failed=('последняя проверка завершилась ошибкой', 'the last check ended with an error'),
    ready=('готов: {count} прокси', 'ready: {count} proxies'),
    idle=('готов, проверок ещё не было', 'ready, no check has run yet'),
    internetOn=('Интернет: подключено', 'Internet: connected'),
    internetOnIn=('Подключено: {country}', 'Connected: {country}'),
    internetOnUnknown=('Подключено, страна не проверена', 'Connected, country not checked yet'),
    internetOther=('Другой сервер', 'Another server'),
    internetMoving=('Ищем другой сервер…', 'Finding another server…'),
    tipOn=('Подключено', 'Connected'),
    tipOff=('Отключено', 'Off'),
    tipLost=('Связь пропала', 'Connection lost'),
    internetStarting=('Интернет: подключение…', 'Internet: connecting…'),
    internetSearching=('Интернет: ищем сервер…', 'Internet: looking for a server…'),
    internetLost=('Интернет: связь пропала, восстанавливаем…', 'Internet: connection lost, restoring…'),
    internetStopping=('Интернет: отключение…', 'Internet: disconnecting…'),
    internetFailed=('Не удалось подключиться. Причина указана в приложении.', 'Could not connect. The app tells why.'),
    internetConnect=('Интернет: подключить', 'Internet: connect'),
    internetDisconnect=('Интернет: отключить', 'Internet: disconnect'),
    noticeClosed=('Подключение пропало. Интернет закрыт, ищем другой сервер.',
                  'Connection lost. The internet is closed while we look for another server.'),
    noticeOpen=('Подключение пропало. Сайты видят ваш адрес.', 'Connection lost. Sites can see your address.'),
    noticeLost=('Подключение пропало. Ищем другой сервер.', 'Connection lost. Looking for another server.'),
    noticeSeen=('Сайты видят ваш адрес. Откройте приложение.', 'Sites can see your address. Open the app.'),
    noticeBack=('Снова подключено.', 'Connected again.'),
    noticePartly=('Защищён только браузер. Для всех программ откройте приложение и включите «Весь компьютер».',
                  'Only the browser is protected. For all programs, open the app and turn on “Entire computer”.'),
    noticeStrange=('Незнакомая сеть. VPN включился сам.',
                   'Unfamiliar network. The VPN has turned itself on.'),
    noticeStrangePartly=('Незнакомая сеть. VPN включился сам, но только для браузера. Для всех программ откройте приложение.',
                         'Unfamiliar network. The VPN has turned itself on, for the browser only. For all programs, open the app.'),
    noticeStrangeAsk=('Незнакомая сеть. Откройте приложение и включите VPN.',
                      'Unfamiliar network. Open the app and turn the VPN on.'),
    noticeStrangeFailed=('Незнакомая сеть, а VPN сам не включился. Откройте приложение.',
                         'Unfamiliar network, and the VPN did not turn itself on. Open the app.'),
    noticeHome=('Вы в своей сети. VPN выключился сам.',
                'You are in your own network. The VPN has turned itself off.'),
    noticePauseOver=('Пауза закончилась. VPN снова включён.', 'The pause is over. The VPN is on again.'),
    noticePauseFailed=('Пауза закончилась, а VPN не включился. Откройте приложение.',
                       'The pause is over, but the VPN did not come back. Open the app.'),
    noticePreviousGone=('Прежний сервер не отвечает или не подходит. Подключение осталось как было.',
                        'The previous server does not answer or does not fit. The connection stays as it was.'),
    noticeTurnedOff=('VPN отключился, как вы просили.', 'The VPN has turned itself off, as you asked.'),
    pause=('Пауза', 'Pause'),
    pause5=('5 минут', '5 minutes'),
    pause15=('15 минут', '15 minutes'),
    pause60=('1 час', '1 hour'),
    pausedUntil=('Пауза до {time}. Сайты видят ваш адрес.', 'Paused until {time}. Sites can see your address.'),
    tipPaused=('Пауза до {time}', 'Paused until {time}'),
    resume=('Включить сейчас', 'Turn on now'),
    offHour=('Отключить через час', 'Turn off in an hour'),
    offAt=('Отключится в {time}', 'Turns off at {time}'),
    offCancel=('Отменить отключение', 'Cancel auto turn off'),
    previous=('Вернуть прежний сервер', 'Return to the previous server'),
    country=('Страна', 'Country'),
    countryFastest=('Самая быстрая', 'The fastest one'),
    countryAll=('Все страны…', 'All countries…'),
    countryForget=('Стереть последние страны', 'Clear the last countries'),
    systemProxyPersonal=('Системный прокси включён · личный шлюз', 'System proxy is on · personal gateway'),
    systemProxyShared=('Системный прокси включён · общий шлюз', 'System proxy is on · shared gateway'),
    port=('порт {port}', 'port {port}'),
    systemProxyOff=('Отключить системный прокси', 'Turn off system proxy'),
    systemProxyStarting=('Включение системного прокси…', 'Turning on system proxy…'),
    systemProxyStopping=('Отключение системного прокси…', 'Turning off system proxy…'),
    systemProxyRecovery=('Восстановите настройки системного прокси в интерфейсе.', 'Restore system proxy settings in the interface.'),
    systemProxyError=('Ошибка системного прокси. Откройте интерфейс.', 'System proxy error. Open the interface.'),
    lan=('Доступ из сети включён', 'LAN access is on'),
    pool=('в пуле: {count}', 'in the pool: {count}'),
    used=('занято {count}', '{count} in use'),
    expired=('просрочено {count}', '{count} expired'),
    slept=('сон {seconds} с', 'slept {seconds} s'),
    network=('сеть сменилась', 'the network changed'),
    secrets=('хранилище секретов недоступно', 'the secret store is unavailable'),
    version=('Доступна версия {version}', 'Version {version} available'),
    update=('Обновить до {version}', 'Update to {version}'),
    open=('Открыть интерфейс', 'Open the interface'),
    gatewayPause=('Приостановить шлюз', 'Pause gateway'),
    gatewayStart=('Запустить локальный шлюз', 'Start local gateway'),
    checkPause=('Пауза проверки', 'Pause the check'),
    checkStart=('Запустить проверку', 'Start the check'),
    login=('Запускать при входе', 'Start at login'),
    project=('О проекте на GitHub', 'About the project on GitHub'),
    about=('Proxy Workbench: бесплатный VPN и бесплатные прокси с открытым кодом',
           'Proxy Workbench: free VPN and free proxies, open source'),
    quit=('Выход', 'Quit'),
    gatewayError=('Ошибка шлюза. Откройте интерфейс.', 'Gateway error. Open the interface.'),
    gatewayOn=('Шлюз работает', 'Gateway running'),
    proxy=('Прокси', 'Proxy'),
    proxiesFew=('Работают {count} из {total} ваших прокси. Откройте приложение.', '{count} of your {total} proxies work. Open the app.'),
    proxiesBack=('Ваши прокси снова работают: {count} из {total}.', 'Your proxies work again: {count} of {total}.'),
)


def _inflated(text):
    """What a compressed file of the page holds. The files are our own, the limit is for a damaged one."""
    inflater = zlib.decompressobj(-15)
    raw = inflater.decompress(base64.b64decode(text, validate=True), _MOST)
    if inflater.unconsumed_tail:
        raise ValueError('too long')
    return raw.decode('utf-8')


def _keys(groups):
    """The keys of 'prefix leaf leaf…' groups in their order."""
    for group in groups.split('\x7f'):
        prefix, *leaves = group.split(' ')
        for leaf in leaves:
            yield f'{prefix}.{leaf}' if prefix else leaf


def _packed(source):
    """The texts of a compressed pack, see `packaging/i18n_split.py`: the keys of one format stand in a file of their own."""
    fields = dict(_FIELD.findall(source))
    data = json.loads(_inflated(fields['data']))
    if fields['format'] == 'shared':
        shared = dict(_FIELD.findall((_PACKS / 'keys.js').read_text('utf-8')))
        if shared['id'] != fields['keys']:
            raise ValueError('other keys')
        pairs = [*zip(_keys(_inflated(shared['data'])), data[0].split('\x7f')), *(
            zip(_keys(data[1]), data[2].split('\x7f')) if data[1] else ())]
    else:
        pairs = zip(_keys(data[0]), data[1].split('\x7f'))
    return {key.removeprefix('tray.'): text for key, text in pairs if key.startswith('tray.') and text}


@lru_cache(maxsize=None)
def _pack(language):
    try:
        source = (_PACKS / f'{language}.js').read_text('utf-8')
        if '__PW_LANGS_PACKED' in source:
            return _packed(source)
        return {key: ast.literal_eval(text) for key, text in _ENTRY.findall(source)}
    except (OSError, ValueError, SyntaxError, KeyError, IndexError, TypeError, zlib.error):
        return {}


@lru_cache(maxsize=None)
def _countries():
    try:
        found = json.loads(_COUNTRIES.read_text('utf-8'))
        codes = found['codes'].split()
        return {language: dict(zip(codes, names.split('|'))) for language, names in found['names'].items()}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def country_name(code, language):
    """A country as the page calls it, or its code. The menu has no browser that could tell."""
    from proxy_workbench.proxies.checks.geography.geo import country
    if language not in ('ru', 'en') and (name := _countries().get(language, {}).get(code)):
        return name
    place = country(code)
    return (place.name_ru if language == 'ru' else place.name_en) if place else code


def words(language):
    """`say(key, **values)` for one language. What a pack lacks is said in English."""
    def say(key, **values):
        russian, english = TEXTS[key]
        text = russian if language == 'ru' else english if language == 'en' else _pack(language).get(key, english)
        try:
            return text.format(**values)
        except (KeyError, IndexError, ValueError):      # A translation with another placeholder.
            return english.format(**values)
    say.language = language
    return say
