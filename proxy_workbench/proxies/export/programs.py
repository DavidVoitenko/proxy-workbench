"""Program exports derived on demand from a ranked selection."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields

from . import formats


@dataclass(frozen=True)
class ProgramSpec:
    key: str
    title: str
    filename: str
    content_type: str
    schemes: tuple[str, ...]
    limit: int
    verification: str
    renderer_name: str
    description_en: str
    description_ru: str
    listen: str = ''


_TEXT = 'text/plain; charset=utf-8'
_JSON = 'application/json; charset=utf-8'
_LIMIT = formats.CLASH_LIMIT

PROGRAM_SPECS = (
    ProgramSpec('3proxy', '3proxy', '3proxy.cfg', _TEXT, formats.HTTP_SOCKS, formats.THREEPROXY_LIMIT,
                'real', 'threeproxy', 'One group of weighted parents.', 'Одна группа прокси с весами.', 'http://127.0.0.1:3128'),
    ProgramSpec('squid', 'Squid', 'squid.conf', _TEXT, ('http',), _LIMIT, 'real', 'squid',
                'Local HTTP proxy with rotating peers.', 'Локальный HTTP-прокси с чередованием серверов.', 'http://127.0.0.1:3128'),
    ProgramSpec('nginx', 'nginx stream', 'nginx-stream.conf', _TEXT, formats.ALL_SCHEMES, _LIMIT,
                'real', 'nginx_stream', 'Local ports for the stream module, one for each kind of proxy.',
                'Местные порты для модуля stream, свой для каждого вида прокси.'),
    ProgramSpec('glider', 'Glider', 'glider.conf', _TEXT, formats.HTTP_SOCKS, _LIMIT, 'real', 'glider',
                'Round-robin forwarding on port 3128.', 'Поочерёдная пересылка через прокси на порту 3128.', 'http://127.0.0.1:3128'),
    ProgramSpec('xray', 'Xray-core', 'xray.json', _JSON, formats.HTTP_SOCKS5, _LIMIT, 'real', 'xray',
                'Local SOCKS listener with load balancing.', 'Локальный SOCKS-прокси с балансировкой нагрузки.', 'socks5://127.0.0.1:1080'),
    ProgramSpec('proxychains', 'ProxyChains', 'proxychains.conf', _TEXT, formats.HTTP_SOCKS, _LIMIT,
                'real', 'proxychains_conf', 'One proxy per connection.', 'Один прокси на соединение.'),
    ProgramSpec('surge', 'Surge', 'surge.conf', _TEXT, formats.WEB_SOCKS5, _LIMIT, 'form_only', 'surge',
                'Automatic selection by URL test.', 'Автоматический выбор по проверке URL.'),
    ProgramSpec('quantumult', 'Quantumult X', 'quantumult.conf', _TEXT, formats.HTTP_SOCKS5, _LIMIT,
                'form_only', 'quantumult', 'Local servers and a selection policy.', 'Локальные серверы и правило выбора.'),
    ProgramSpec('playwright', 'Playwright', 'playwright.json', _JSON, formats.WEB_SOCKS5, _LIMIT, 'real',
                'playwright', 'Browser proxy settings as JSON.', 'Настройки прокси для браузера в JSON.'),
    ProgramSpec('prometheus', 'Prometheus', 'prometheus-sd.json', _JSON, formats.ALL_SCHEMES, _LIMIT,
                'real', 'prometheus_sd', 'File discovery targets with labels.', 'Список целей с метками для file_sd.'),
    ProgramSpec('zeroomega', 'ZeroOmega', 'zeroomega.bak', _JSON, formats.HTTP_SOCKS, _LIMIT, 'real', 'zeroomega',
                'One fixed browser profile per proxy.', 'Отдельный профиль браузера для каждого прокси.'),
    ProgramSpec('curl', 'curl', 'proxies-curl.sh', 'text/x-shellscript; charset=utf-8', formats.HTTP_SOCKS,
                _LIMIT, 'real', 'curl_script', 'Test proxies with curl.', 'Скрипт проверки прокси через curl.'),
    ProgramSpec('telegram', 'Telegram', 'telegram-socks.txt', _TEXT, formats.SOCKS5, _LIMIT, 'text', 'telegram_links',
                'SOCKS5 setup links.', 'Ссылки для настройки SOCKS5.'),
    ProgramSpec('markdown', 'Markdown', 'proxies.md', 'text/markdown; charset=utf-8', formats.ALL_SCHEMES,
                _LIMIT, 'text', 'markdown_table', 'Table of proxy addresses.', 'Таблица адресов прокси.'),
)
PROGRAM_MAP = {spec.key: spec for spec in PROGRAM_SPECS}
PROGRAM_ALIASES = {'threeproxy': '3proxy', 'nginx_stream': 'nginx', 'prometheus_sd': 'prometheus'}
PROGRAM_FORMAT_KEYS = (*PROGRAM_MAP, *PROGRAM_ALIASES)
PROGRAM_FILENAMES = {spec.filename: spec.key for spec in PROGRAM_SPECS}
CORE_FORMAT_KEYS = ('json', 'txt', 'csv', 'pac', 'clash', 'singbox')
EXPORT_FORMAT_KEYS = (*CORE_FORMAT_KEYS, *PROGRAM_FORMAT_KEYS)


@dataclass(frozen=True)
class ProgramExport:
    key: str
    title: str
    filename: str
    content_type: str
    content: str
    total: int
    included: int
    skipped: int
    skipped_reasons: dict[str, int]
    skipped_by_protocol: dict[str, int]
    fail_closed: bool
    verification: str
    listen: tuple[str, ...]
    summary_en: str
    summary_ru: str

    def meta(self) -> dict:
        return {field.name: getattr(self, field.name) for field in fields(self) if field.name != 'content'}


def resolve_program(key) -> ProgramSpec | None:
    return PROGRAM_MAP.get(PROGRAM_ALIASES.get(key, key))


def list_programs() -> list[dict]:
    return [asdict(spec) for spec in PROGRAM_SPECS]


def render_program(key, rows, *, limit=None) -> ProgramExport:
    spec = resolve_program(key)
    if spec is None:
        raise ValueError('Unknown program export format')
    cap = spec.limit if limit is None else max(0, min(int(limit), spec.limit))
    stats = formats.ProgramStats()
    content = getattr(formats, spec.renderer_name)(rows, limit=cap, _stats=stats)
    reasons = stats.skipped_reasons
    included, skipped = stats.included, sum(reasons.values())
    total = included + skipped
    listen = (spec.listen,) if spec.listen else ()
    if spec.key == 'nginx':
        listen = tuple(f'{scheme}://127.0.0.1:{port}' for scheme, port in formats.NGINX_PORTS.items()
                       if scheme in stats.schemes)
    listen = listen if included else ()
    return ProgramExport(spec.key, spec.title, spec.filename, spec.content_type, content, total, included, skipped,
                         reasons, stats.skipped_by_protocol, not included, spec.verification, listen,
                         *_summaries(spec, stats, total, skipped, listen))


_REASONS = {
    'unsupported_protocol': ('the program does not take this kind of proxy', 'программа не принимает такой вид прокси'),
    'needs_login': ('a password is needed, and the file carries none', 'нужен пароль, а в файл он не пишется'),
    'host_name': ('a name instead of an IP address, one dead name would stop the program',
                  'имя вместо IP-адреса, одно неработающее имя остановило бы программу'),
    'invalid_address': ('not a valid address', 'неверный адрес'),
    'duplicate': ('repeated', 'повторы'),
    'limit': ('over the limit of the file', 'сверх предела файла'),
}


def _summaries(spec, stats, total, skipped, listen):
    """The same facts as the window shows, for the command line and the API. Only reasons that happened."""
    kinds = ', '.join(f'{name} × {count}' for name, count in sorted(stats.skipped_by_protocol.items()))
    en, ru = [], []
    for reason, (english, russian) in _REASONS.items():
        count = stats.skipped_reasons[reason]
        if count:
            detail = f' ({kinds})' if reason == 'unsupported_protocol' else ''
            en.append(f'{english}{detail}: {count}')
            ru.append(f'{russian}{detail}: {count}')
    texts = [f'{spec.title}: {stats.included} of {total} proxies are in the file, {skipped} are not.',
             f'{spec.title}: в файл вошло {stats.included} из {total} прокси, не вошло {skipped}.']
    for index, found in enumerate((en, ru)):
        if found:
            texts[index] += ' ' + '; '.join(found)[:1].upper() + '; '.join(found)[1:] + '.'
    if not stats.included:
        texts[0] += ' No proxy fits, so the file stays closed and never lets anything out directly.'
        texts[1] += ' Ни один прокси не подошёл, поэтому файл ничего не пропускает и не выпускает напрямую.'
    elif listen:
        texts[0] += f' Start the program with this file and use {" or ".join(listen)}.'
        texts[1] += f' Запустите программу с этим файлом и укажите {" или ".join(listen)}.'
    if spec.verification == 'form_only':
        texts[0] += ' This file is checked by its form only, without starting the program.'
        texts[1] += ' Этот файл проверен только по форме, без запуска программы.'
    return texts


def render_program_by_filename(filename, rows, *, limit=None) -> ProgramExport | None:
    key = PROGRAM_FILENAMES.get(filename)
    return render_program(key, rows, limit=limit) if key else None
