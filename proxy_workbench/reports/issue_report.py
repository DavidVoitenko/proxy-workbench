"""Small local issue drafts. Untrusted diagnostic text never enters the response."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import platform
import re
import sqlite3
import sys
from urllib.parse import quote, urlencode

from proxy_workbench.base import branding, diagnostics
from proxy_workbench.proxies.sources import catalog as source_catalog
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION, PROJECT_URL


_SCOPES = ('published', 'local', 'none', 'ambiguous', 'broken')
_STATES = ('complete', 'partial', 'stale', 'empty', 'error', 'stopped', 'interrupted')
_REASONS = ('complete', 'stopped', 'want_reached', 'want_short_endpoint', 'want_short_ip',
            'want_short_exit', 'want_unreachable_endpoint', 'want_unreachable_ip', 'want_unreachable_exit',
            'recheck_passing', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE', 'RATE_LIMITED',
            'DEADLINE_EXCEEDED', 'E_LIMIT_BUDGET', 'E_LIMIT_BODY', 'E_DATA_WRITE', 'E_STATE_NO_OBSERVATION')


def _count(value):
    return type(value) is int and 0 <= value <= 1_000_000_000


def _diagnostic_lines(app):
    # Reuse the same bounded sample as How it works. Avoid state() (raw log),
    # bundle examples, identifying environment details and active probes.
    _, coverage, _, funnel, _, losses = app._diagnostic_report(sample=0)
    lines = []
    scope = coverage.get('diagnostic_scope')
    if scope in _SCOPES:
        lines.append(f'Diagnostic scope: {scope}')
    for name in ('sampled', 'rows_total', 'skipped_invalid'):
        if _count(coverage.get(name)):
            lines.append(f'{name}: {coverage[name]}')
    if coverage.get('truncated') is True:
        lines.append('Sample truncated')
    if funnel.set_state in _STATES:
        lines.append(f'State: {funnel.set_state}')
    reason = funnel.stop_reason
    if reason in _REASONS or diagnostics.is_known_code(reason):
        lines.append(f'Stop: {reason}')
    for name in ('checked', 'passed', 'pending', 'exported'):
        if _count(funnel.totals.get(name)):
            lines.append(f'{name}: {funnel.totals[name]}')
    for loss in losses[:5]:
        code, count = loss.get('code'), loss.get('count')
        if diagnostics.is_known_code(code) and _count(count) and count:
            lines.append(f'{diagnostics.code_stage(code)} / {code}: {count}')
    return lines


def preview(app):
    """Build a bounded read-only summary, including when a local database is damaged."""
    system = {'darwin': 'macOS', 'win32': 'Windows', 'linux': 'Linux'}.get(sys.platform, 'Other')
    runtime = '.'.join(map(str, sys.version_info[:3]))
    lines = [f'{PRODUCT_NAME} {PRODUCT_VERSION}', f'OS: {system}', f'Python: {runtime}']
    try:
        diagnostic = _diagnostic_lines(app)
    except (sqlite3.Error, OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        diagnostic = []
    lines.extend(diagnostic or ['Diagnostics unavailable'])
    return {'summary': '\n'.join(lines)}


#: The place on the page where it did not work. Of these the title of the form is made.
_AREAS = {'main': 'Connection', 'check': 'Connection check', 'help': 'Help', 'search': 'Search for proxies', 'general': 'General', **{name: name for name in (
    'ai', 'cloud', 'countries', 'desync', 'devices', 'dns', 'entry', 'entry-help', 'gateway', 'handoff', 'import',
    'invite', 'ip', 'jobs', 'keys', 'mine-proxy', 'mobile', 'modem', 'must', 'own', 'phone', 'private', 'proxies', 'psiphon',
    'public', 'receive', 'report', 'request', 'reserve', 'results', 'routes', 'settings', 'tg', 'tor', 'tunnel', 'tunnel-plan', 'turn',
    'volunteer', 'warp', 'why')}}
_PRESSED = {
    'connect': 'Connect',
    'check': 'Connection check',
    'help': 'Help menu',
    'search': 'Find proxies',
    'why': 'Why a site does not open',
    'about': 'About the project',
    'page': 'App',
}
_LISTS = ('import', 'jobs', 'results', 'search')        # Here the counts of the last search say something.
_CODE = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,63}')
_URL_RE = re.compile(r'(?:https?|wss?|socks[45][ah]?|vless|vmess|trojan|ss|ssr|hysteria2?|hy2|tuic|anytls|tg|wireguard)://\S+', re.I)
_IPV4_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b')
_IPV6_RE = re.compile(r'\b(?:[0-9a-f]{0,4}:){2,}[0-9a-f]{0,4}\b', re.I)
_EMAIL_RE = re.compile(r'\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b', re.I)
_PATH_RE = re.compile(r'(?:/Users/|/home/|/private/|/tmp/|/var/|[A-Za-z]:\\)\S+')
_DOMAIN_RE = re.compile(r'\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|org|net|io|ru|me|dev|app|info|biz|test|example|invalid|local|onion|xyz|co|de|fr|uk|us|ir|cn|ua|kz|by|uz)\b', re.I)
_SECRET_RE = re.compile(r'\b(?:sk-|ghp_|gho_|github_pat_|AIza)[A-Za-z0-9_-]{8,}\b|\b[A-Za-z0-9+/_-]{32,}={0,2}\b')
_ALLOWED_WAYS = ('own', 'without_server', 'public', 'warp', 'proxies', 'reserve', 'tor')
_ALLOWED_STEP_STATES = ('trying', 'chosen', 'failed', 'skipped')
_ALLOWED_NET_STATES = ('ok', 'offline', 'sign_in', 'clock', 'whitelist_only', 'limited', 'ordinary')
_ALLOWED_SPEED = ('4k', 'hd', 'web', 'slow', 'failed')
_ALLOWED_ADDRESS = ('clean', 'listed', 'unknown', 'failed')
_ALLOWED_LEAKS = ('ok', 'partly', 'leak', 'past', 'open', 'unknown', 'failed')
_ALLOWED_DIAG_CODES = (
    'ok', 'dns_poisoned', 'ip_blocked', 'sni_blocked', 'throttled', 'tls_intercepted', 'block_page',
    'quic_blocked', 'whitelist_only', 'site_refused', 'site_rate_limited', 'offline', 'unknown',
)
_PACKAGE = Path(__file__).resolve().parents[1]
_APP_JS = _PACKAGE / 'ui' / 'app.js'
_UNBLOCK_JS = _PACKAGE / 'ui' / 'unblock.js'

#: Plain sentences for closed codes outside diagnostics.CODES.
_EXTRA_CODES = {
    # issue_report._REASONS
    'complete': ('The run finished.', 'Запуск завершился.'),
    'stopped': ('The run was stopped.', 'Запуск был остановлен.'),
    'want_reached': ('The goal was reached.', 'Цель достигнута.'),
    'want_short_endpoint': ('Fewer endpoints than requested were found.', 'Нашлось меньше адресов, чем нужно.'),
    'want_short_ip': ('Fewer distinct addresses than requested were found.', 'Нашлось меньше разных адресов, чем нужно.'),
    'want_short_exit': ('Fewer exits than requested were found.', 'Нашлось меньше выходов, чем нужно.'),
    'want_unreachable_endpoint': ('Not enough endpoints could be reached.', 'Не удалось достучаться до нужного числа адресов.'),
    'want_unreachable_ip': ('Not enough distinct addresses could be reached.', 'Не удалось достучаться до нужного числа разных адресов.'),
    'want_unreachable_exit': ('Not enough exits could be reached.', 'Не удалось достучаться до нужного числа выходов.'),
    'recheck_passing': ('Rechecking passing proxies.', 'Идёт повторная проверка рабочих прокси.'),
    'LOCAL_NETWORK_UNAVAILABLE': ('This device has no network connection.', 'На этом устройстве нет сети.'),
    'TARGET_UNAVAILABLE': ('The checked site did not answer.', 'Проверяемый сайт не ответил.'),
    'RATE_LIMITED': ('The service asked to wait before trying again.', 'Сервис попросил подождать перед повтором.'),
    'DEADLINE_EXCEEDED': ('The time limit ran out.', 'Время ожидания вышло.'),
    'E_DATA_WRITE': ('Could not save local data on this device.', 'Не удалось сохранить локальные данные на этом устройстве.'),
    'E_LIMIT_BODY': ('The response was larger than allowed.', 'Ответ оказался больше допустимого размера.'),
    'E_STATE_NO_OBSERVATION': ('No measurement was recorded.', 'Замер не был записан.'),
    # diagnose.CODES
    'ok': ('The site opens normally.', 'Сайт открывается обычно.'),
    'dns_poisoned': ('The network gave a wrong address for the site.', 'Сеть вернула неверный адрес сайта.'),
    'ip_blocked': ('The address of the site is blocked.', 'Адрес сайта заблокирован.'),
    'sni_blocked': ('The network blocks this site by its name.', 'Сеть блокирует этот сайт по имени.'),
    'throttled': ('The network slows this connection down.', 'Сеть замедляет это соединение.'),
    'tls_intercepted': ('The network replaces the site certificate.', 'Сеть подменяет сертификат сайта.'),
    'block_page': ('The network shows a block page instead of the site.', 'Сеть показывает страницу блокировки вместо сайта.'),
    'quic_blocked': ('Fast UDP connections are blocked in this network.', 'Быстрые соединения UDP в этой сети заблокированы.'),
    'whitelist_only': ('Only approved sites open in this network.', 'В этой сети открываются только разрешённые сайты.'),
    'site_refused': ('The site refused the connection.', 'Сайт отказал в подключении.'),
    'site_rate_limited': ('The site asked to slow down.', 'Сайт попросил подождать.'),
    'offline': ('There is no internet connection.', 'Нет подключения к интернету.'),
    'unknown': ('The cause could not be determined.', 'Причину не удалось определить.'),
    # Extra session, check and report codes
    'unknown_error': ('An unexpected error happened.', 'Произошла непредвиденная ошибка.'),
    'search_failed': ('The proxy search failed.', 'Поиск прокси завершился с ошибкой.'),
    'core_failed': ('The connection engine stopped with an error.', 'Движок подключения остановился с ошибкой.'),
    'no_working_nodes': ('No server worked right now.', 'Ни один сервер сейчас не сработал.'),
    'sites_not_open': ('Connected, but the chosen sites did not open.', 'Подключение есть, но нужные сайты не открылись.'),
    'check_failed': ('The connection check failed.', 'Проверка подключения не удалась.'),
    'not_ready': ('The connection is still changing. Wait a moment.', 'Подключение ещё меняется. Подождите немного.'),
    'speed_slow': ('The connection speed is slow.', 'Скорость подключения низкая.'),
    'address_listed': ('This exit address is listed on blocklists.', 'Этот адрес выхода найден в списках блокировок.'),
    'leaks_leak': ('Part of the traffic may bypass the connection.', 'Часть трафика может идти мимо подключения.'),
    'leaks_past': ('The browser does not use this connection.', 'Браузер не использует это подключение.'),
    'no_pair': ('No pair of servers worked together.', 'Не нашлось подходящей пары серверов.'),
    'no_pair_closed': ('No pair of servers worked with address hiding kept on.', 'Не нашлось пары серверов с сохранением скрытия адреса.'),
    'sign_in_first': ('This network asks you to sign in first.', 'Эта сеть сначала просит войти на её странице.'),
    'clock_wrong': ('The device date or time looks wrong.', 'Похоже, на устройстве неверная дата или время.'),
    'download_failed': ('A required file could not be downloaded.', 'Не удалось скачать нужный файл.'),
    'download_timeout': ('Downloading a required file timed out.', 'Загрузка нужного файла не уложилась во время.'),
    'already_open': ('The site already opens without a server.', 'Сайт уже открывается без сервера.'),
    'unrestored': ('The previous network settings were not restored.', 'Прежние сетевые настройки не были возвращены.'),
    'server_forged': ('The server certificate did not match.', 'Сертификат сервера не совпал.'),
}
#: One of the forms in .github/ISSUE_TEMPLATE. Its fields are filled by their `id`.
FORM = 'bug_report.yml'


@lru_cache(maxsize=1)
def _unblock_code_map():
    """Map every closed code in ui/unblock.js `groups` to its `workspace.unblock.err.<key>` id."""
    try:
        js = _UNBLOCK_JS.read_text(encoding='utf-8')
    except OSError:
        return {}
    block = re.search(r'const groups = \{(.+?)\n  \};', js, re.S)
    if not block:
        return {}
    mapping = {}
    for key, raw in re.findall(r'([a-zA-Z0-9_]+):\s*((?:"[^"]*"|\'[^\']*\'|\s|\+)+)', block.group(1)):
        for part in re.findall(r'[\'"]([^\'"]+)[\'"]', raw):
            for code in part.split():
                mapping.setdefault(code, key)
    # Extra precise mappings declared right below `groups` in unblock.js.
    mapping.setdefault('whitelist_unclear', 'nothingWorked')
    mapping.setdefault('public_sources_unavailable', 'noProxies')
    mapping.setdefault('domains_required', 'badSite')
    mapping.setdefault('tor_bootstrap_timeout', 'tor')
    mapping.setdefault('plan_not_found', 'noKeys')
    return mapping


@lru_cache(maxsize=2)
def _unblock_sentences(lang):
    """Read `workspace.unblock.err.*` strings from the shipped `ui/app.js` en/ru catalogs."""
    if lang not in ('en', 'ru'):
        return {}
    try:
        text = _APP_JS.read_text(encoding='utf-8')
    except OSError:
        return {}
    _, sep, rest = text.partition('const messages = {')
    if not sep:
        return {}
    messages = rest.split('\n};', 1)[0]
    match = re.search(rf'^  {lang}: \{{\n(.*?)^  \}},?$', messages, re.M | re.S)
    if not match:
        return {}
    return dict(re.findall(r"'workspace\.unblock\.err\.([A-Za-z0-9_]+)':\s*\"((?:\\.|[^\"\\])*)\"", match.group(1)))


def _clean_sentence(text):
    return text.replace('\\"', '"').replace('—', '-').replace('–', '-').strip()


def explain_code(code, lang='en'):
    """Plain short sentence for one closed error code, without em dashes."""
    language = 'ru' if lang == 'ru' else 'en'
    if isinstance(code, str) and diagnostics.is_known_code(code):
        return _clean_sentence(diagnostics.code_title(code, language))
    if isinstance(code, str) and code in _EXTRA_CODES:
        return _EXTRA_CODES[code][1 if language == 'ru' else 0]
    key = _unblock_code_map().get(code)
    if key:
        sentence = _unblock_sentences(language).get(key) or _unblock_sentences('en').get(key)
        if sentence:
            return _clean_sentence(sentence)
    return 'Произошла непредвиденная ошибка.' if language == 'ru' else 'An unexpected error happened.'


def _sanitize_line(text):
    """Defense-in-depth scrubbing: no URLs, IPs, emails, file paths, domains or long secrets."""
    line = ' '.join(str(text).splitlines()).strip()
    line = _URL_RE.sub('[link]', line)
    line = _PATH_RE.sub('[path]', line)
    line = _EMAIL_RE.sub('[email]', line)
    line = _IPV4_RE.sub('[ip]', line)
    line = _IPV6_RE.sub('[ip]', line)
    line = _SECRET_RE.sub('[secret]', line)
    line = _DOMAIN_RE.sub('[site]', line)
    return diagnostics.redact_value(line)


def _unblock_summary(app, area, lang='en'):
    """Closed facts from the active unblock service: network kind, ways tried and check verdicts."""
    service = getattr(app, '_unblock', None)
    if service is None or not callable(getattr(service, 'limits', None)):
        return []
    lines = []
    # Network kind: only closed labels, never SSID, operator, country or IP.
    net_parts = []
    try:
        limits = service.limits()
    except Exception:
        limits = None
    if limits is True:
        net_parts.append('approved sites only')
    elif limits is False:
        net_parts.append('ordinary')
    try:
        recent = service.recent()
    except Exception:
        recent = None
    recent_code = getattr(recent, 'code', None)
    if isinstance(recent_code, str) and recent_code in _ALLOWED_DIAG_CODES:
        net_parts.append(recent_code)
    auto = getattr(service, '_auto', None)
    auto_net = getattr(auto, 'network', None)
    if isinstance(auto_net, str) and auto_net in _ALLOWED_NET_STATES and auto_net not in net_parts:
        net_parts.append(auto_net)
    if net_parts:
        lines.append('Network: ' + ', '.join(net_parts))
    else:
        lines.append('Network: unknown')

    # Ways tried: closed way names and closed states only.
    tried = []
    steps = getattr(auto, 'steps', None)
    if isinstance(steps, (list, tuple)):
        for row in steps:
            if not isinstance(row, dict):
                continue
            way, state = row.get('way'), row.get('state')
            if isinstance(way, str) and way in _ALLOWED_WAYS and isinstance(state, str) and state in _ALLOWED_STEP_STATES:
                entry = f'{way} ({state})'
                if entry not in tried:
                    tried.append(entry)
    try:
        raw_tries = service.tries() if callable(getattr(service, 'tries', None)) else ()
    except Exception:
        raw_tries = ()
    if isinstance(raw_tries, (list, tuple)) and raw_tries:
        try:
            from proxy_workbench.unblock.diagnosis import field_report
            grouped = {}
            for item in raw_tries:
                method = getattr(item, 'method', None)
                if isinstance(method, str) and method in field_report.METHODS:
                    grouped.setdefault(method, []).append(item)
            for method in field_report.METHODS:
                if method in grouped:
                    verdict = field_report._line(method, grouped[method]).result
                    if verdict in field_report.RESULTS:
                        entry = f'{method} ({verdict})'
                        if entry not in tried:
                            tried.append(entry)
        except Exception:
            pass
    if tried:
        lines.append('Tried: ' + ', '.join(tried[:20]))

    # Connection check: closed verdicts only (never IP, provider, country or resolver names).
    if area == 'check':
        try:
            from proxy_workbench.unblock.service import check as service_check
            desk = service_check._desks.get(service)
            now = getattr(desk, 'line', None)
        except Exception:
            now = None
        if isinstance(now, dict):
            verdicts = []
            speed = now.get('speed')
            if isinstance(speed, dict):
                sv = 'failed' if speed.get('state') == 'failed' else speed.get('good')
                if isinstance(sv, str) and sv in _ALLOWED_SPEED:
                    verdicts.append(f'speed={sv}')
            address = now.get('address')
            if isinstance(address, dict):
                av = 'failed' if address.get('state') == 'failed' else address.get('verdict')
                if isinstance(av, str) and av in _ALLOWED_ADDRESS:
                    verdicts.append(f'address={av}')
            leaks = now.get('leaks')
            if isinstance(leaks, dict):
                lv = 'failed' if leaks.get('state') == 'failed' else leaks.get('verdict')
                if isinstance(lv, str) and lv in _ALLOWED_LEAKS:
                    verdicts.append(f'leaks={lv}')
            if verdicts:
                lines.append('Check: ' + ', '.join(verdicts))
    return lines


_SHORT_SYSTEM = {'darwin': 'macOS', 'win32': 'Windows', 'linux': 'Linux'}


def _system():
    """The system in the words of the form."""
    arm = platform.machine().lower() in ('arm64', 'aarch64')
    return {'darwin': 'macOS Apple Silicon' if arm else 'macOS Intel', 'win32': 'Windows ARM64' if arm else 'Windows x64',
            'linux': 'Linux'}.get(sys.platform, 'Other / Другое')


def problem(app, area, codes, *, pressed=None, lang='en'):
    """The text for one failure and the address of the GitHub form with the same text filled in.

    Everything comes from closed lists: the version, the system, the place on the page, what was pressed,
    codes of errors with plain sentences, the network kind and which ways were tried. The page shows every
    word first and sends nothing by itself.
    """
    if (not isinstance(area, str) or not isinstance(codes, list) or len(codes) > 6
            or not all(isinstance(code, str) and _CODE.fullmatch(code) for code in codes)):
        raise ValueError
    if pressed is not None and (not isinstance(pressed, str) or pressed not in _PRESSED):
        raise ValueError
    language = 'ru' if lang == 'ru' else 'en'
    place = _AREAS.get(area, 'Page')
    system = _system()
    lines = [f'{PRODUCT_NAME} {PRODUCT_VERSION}', f'System: {system}', f'Python: {platform.python_version()}',
             f'Place: {place}']
    if pressed is not None:
        lines.append(f'Pressed: {_PRESSED[pressed]}')
    if codes:
        sentences = []
        for code in codes:
            sentence = explain_code(code, language)
            if sentence and sentence not in sentences:
                sentences.append(sentence)
        code_line = f'Code: {", ".join(codes)}'
        if sentences:
            code_line += f' ({" ".join(sentences)})'
        lines.append(code_line)
    lines += _unblock_summary(app, area, language)
    if area in _LISTS:
        try:
            lines += _diagnostic_lines(app)
        except (sqlite3.Error, OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            pass
    text = '\n'.join(_sanitize_line(line) for line in lines)
    short_os = _SHORT_SYSTEM.get(sys.platform)
    subject = f'{PRODUCT_NAME} {PRODUCT_VERSION}, {short_os}' if short_os else f'{PRODUCT_NAME} {PRODUCT_VERSION}'
    fields = dict(template=FORM, version=PRODUCT_VERSION, system=system, logs=text)
    if codes:
        fields['title'] = f'{place}: {codes[0]}'
    return dict(text=text, subject=subject, url=f'{PROJECT_URL}/issues/new?{urlencode(fields, quote_via=quote)}',
                contacts=branding.contacts())


def _proposal_key(url):
    """Local comparison only. The regular preview checks DNS and redirects."""
    from proxy_workbench.proxies.checks import engine as proxytool

    if (not isinstance(url, str) or not 1 <= len(url) <= 4096 or url != url.strip()
            or '?' in url or '#' in url or '@' in url):
        raise ValueError
    parsed, host, port = proxytool._parse_source_url(url)
    if proxytool._is_blocked_source_hostname(host):
        raise ValueError
    address = proxytool._source_ip_literal(host)
    if address is not None:
        if proxytool._is_blocked_source_ip(address) or (address.version == 4 and str(address) != host):
            raise ValueError
        host = str(address)
    elif '.' not in host or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                                    for label in host.split('.')):
        raise ValueError
    return parsed.scheme, host, port, parsed.path or '/'


def _duplicate_id(catalog, key):
    for source in catalog['sources']:
        identifier = source.get('id')
        if not isinstance(identifier, str) or not source_catalog.ID_RE.fullmatch(identifier):
            continue
        # A normalized record includes both primary and fallback endpoints.
        urls = [endpoint.get('url') for endpoint in source.get('endpoints', [])]
        urls.extend(source_catalog._canonical_legacy(spec)[1] for spec in source.get('legacy_specs', []))
        for url in urls:
            try:
                if key == _proposal_key(url):
                    return identifier
            except ValueError:
                continue
    return None


def source_proposal(app, payload):
    """Only an explicit preview may contact the submitted public list."""
    if (type(payload) is not dict or set(payload) != {'url', 'kind', 'action'}
            or payload['action'] not in ('lookup', 'preview')
            or payload['kind'] not in source_catalog.USER_SOURCE_FORMATS):
        raise ValueError
    url, kind = payload['url'], payload['kind']
    key = _proposal_key(url)
    duplicate = _duplicate_id(app.source_document(), key)
    if duplicate or payload['action'] == 'lookup':
        return {'duplicate_id': duplicate, 'preview': None}

    from proxy_workbench.proxies.sources.proposal_sample import Review

    request = {'url': url, 'kind': kind, 'allow_private': False}
    samples = getattr(app, 'proposal_samples', None)
    result = app.preview_source(request, proposal=True) if samples else app.preview_source(request)
    if result.get('error') in ('SOURCE_PRIVATE_DESTINATION', 'SOURCE_URL_INVALID'):
        raise ValueError
    # Never include a path, URL, sample, diagnostic, local ID, error string
    # or reject reason. Even the reported format may be arbitrary input.
    outcome = result.get('outcome')
    if outcome not in ('available', 'empty', 'partial', 'limit_exceeded', 'timeout', 'rate_limited',
                       'invalid_json', 'html_placeholder', 'unavailable'):
        outcome = 'unavailable'
    preview = {'kind': kind, 'outcome': outcome, 'truncated': result.get('truncated') is True,
               'proxies_checked': 0}
    for field in ('recognized', 'accepted', 'rejected', 'duplicate', 'unique'):
        if _count(result.get(field)):
            preview[field] = result[field]
    reply = {'duplicate_id': None, 'preview': preview}
    # Keep local selection controls outside the public draft projection.
    review = result.get('review')
    if samples and isinstance(review, Review):
        reply['review'] = {key: review[key] for key in ('ticket', 'collections', 'profiles', 'sampled')}
    return reply
