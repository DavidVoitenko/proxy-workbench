"""What the menu of the computer says, in the language that the person has chosen on the page."""
from __future__ import annotations

import ast
from functools import lru_cache
from pathlib import Path
import re

LANGUAGES = frozenset('en ru uk de es fr pt it pl tr zh ja'.split())
_PACKS = Path(__file__).parents[1].joinpath('ui') / 'i18n'
_ENTRY = re.compile(r"""^\s*'tray\.(\w+)':\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", re.M)

#: Russian and English. The page has the same texts under `tray.*`, and its packs have them in ten more languages.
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


@lru_cache(maxsize=None)
def _pack(language):
    try:
        return {key: ast.literal_eval(text) for key, text in _ENTRY.findall((_PACKS / f'{language}.js').read_text('utf-8'))}
    except (OSError, ValueError, SyntaxError):
        return {}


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
