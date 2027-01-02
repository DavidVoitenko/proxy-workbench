"""Offline walkthrough of one saved check of the built-in HTTP client (roadmap N38).

Input: saved engine JSON, including optional structural observations:

* a result row, as stored in ``results.payload`` by ``proxytool.check_proxy``
  (``proxy``, ``samples[]``, ``probe_targets[]``, ``is_working``, ``code``,
  ``stage``, ``error``...), or a JSON array holding exactly one such row;
* a ``probes.PlanOutcome.to_public()`` object (``endpoint``, ``ok``,
  ``evidence``, ``targets[]``), or a completed one-endpoint ``test --json`` report.

Output: ordered stages of every attempt with their status and the durations
that were actually recorded, a verdict (positive, negative or undetermined)
and who the failure belongs to (proxy, network, site). Nothing is measured
again and no socket is opened.

Privacy: only fixed tokens, numbers and translated text leave this module.
The proxy address, target URLs, target names, headers, bodies, ``detail``
strings, reputation records and credentials are never copied to the output;
only the proxy scheme and the target scheme are derived from them.

Integration interface:
    explain(report, *, lang=None, attempt=None, include_evidence=False) -> dict
    render(explanation, lang=None) -> str                 # plain text for a terminal
    render_html(report, *, lang=None, attempt=None, include_evidence=False) -> str
    compare(before, after, *, lang=None, attempt=None, include_evidence=False) -> dict
    render_comparison(comparison, lang=None) -> str
    render_comparison_html(before, after, *, lang=None, attempt=None, include_evidence=False) -> str
    load_report(path) -> dict                             # raises ReportFormatError
    main(argv=None) -> int                                # 0 explained, 2 bad input
CLI: python -m proxy_workbench.check_explanation REPORT.json [--json | --html FILE] [--lang ru|en] [--attempt N]
                                                 [--compare SECOND.json] [--evidence]
     One of REPORT and SECOND may be ``-`` for stdin.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
import datetime as _dt
from html import escape
import json
import os
import re as re
import sys

from proxy_workbench.base import diagnostics, i18n, project_sign
from proxy_workbench.proxies.checks import probes, wire_report as wire_report
from proxy_workbench.proxies.checks.check_attempts import (
    ReportFormatError, STAGES,
    _LATENCY_CODES, _PROXY_SCHEMES, _SOCKS_REPLIES, _TUNNEL_CODES, _UNAVAILABLE_CODES,
    _accepted_connect, _all_attempts, _deciding_failures, _detect, _direct_plan,
    _direct_results, _has_conflicting_markers, _known_codes, _ms, _no_attempts,
    _safe_code, _scheme, _stages, _status,
    # Preserve the original imports used by evidence, local history and other readers.
    ATTEMPT_KINDS as ATTEMPT_KINDS,
    OWNERS as OWNERS,
    STAGE_STATES as STAGE_STATES,
    VERDICTS as VERDICTS,
    attempt_summary as attempt_summary,
    _ASSERTION_CODES as _ASSERTION_CODES,
    _BUDGET_CODES as _BUDGET_CODES,
    _ENGINE_VALUES as _ENGINE_VALUES,
    _HELP_ALIASES as _HELP_ALIASES,
    _HTTP_CODE as _HTTP_CODE,
    _NETWORK_CODES as _NETWORK_CODES,
    _PROXY_HANDSHAKE as _PROXY_HANDSHAKE,
    _STAGE_MAP as _STAGE_MAP,
    _TARGET_SCHEMES as _TARGET_SCHEMES,
    _attempt as _attempt,
    _classify as _classify,
    _count as _count,
    _decode_failed as _decode_failed,
    _integrity as _integrity,
    _legacy_gateway_hash_error as _legacy_gateway_hash_error,
    _origin as _origin,
    _plan_attempts as _plan_attempts,
    _plan_inputs as _plan_inputs,
    _row_attempt as _row_attempt,
    _row_attempts as _row_attempts,
    _row_inputs as _row_inputs,
    _target_timings as _target_timings,
)

SCHEMA = 'proxy-workbench/check-explanation'
VERSION = 1
MAX_REPORT_BYTES = 8 * 1024 * 1024
MAX_ATTEMPTS_SHOWN = 32


def _t(ru, en, lang):
    if lang is None:
        return i18n.tr(ru, en)
    return ru if lang == 'ru' else en


# --- reading -----------------------------------------------------------------

def _timestamp(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not 0 < value < 253402300799:
        return None
    return _dt.datetime.fromtimestamp(value, _dt.timezone.utc).replace(microsecond=0).isoformat()


def _reject_constant(_name):
    raise ReportFormatError('invalid_json')


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ReportFormatError('invalid_json')
    return data


def parse_report(raw):
    """Decode bytes into a report object. Never echoes the content."""
    if len(raw) > MAX_REPORT_BYTES:
        raise ReportFormatError('too_large')
    try:
        data = json.loads(raw.decode('utf-8'), parse_constant=_reject_constant, object_pairs_hook=_unique_fields)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, ReportFormatError):
            raise
        raise ReportFormatError('invalid_json') from None
    if isinstance(data, list):
        if len(data) != 1:
            raise ReportFormatError('not_single_check')
        data = data[0]
    if not isinstance(data, dict):
        raise ReportFormatError('unsupported_format')
    _detect(data)
    return data


def load_report(path):
    if path == '-':
        raw = sys.stdin.buffer.read(MAX_REPORT_BYTES + 1)
    else:
        try:
            with open(path, 'rb') as handle:
                raw = handle.read(MAX_REPORT_BYTES + 1)
        except OSError:
            raise ReportFormatError('unreadable') from None
    return parse_report(raw)


# --- explaining a saved check -------------------------------------------------

def _text(kind, owner, verdict, lang, *, passed=0, failed=0, total=0, help_code=None):
    """Reason and owner sentences. Every sentence restates a recorded fact."""
    reasons = {
        'passed': (f'Все требования выполнены: ответ получен, правила проверки пройдены '
                   f'(успешных попыток {passed} из {total}).',
                   f'All requirements were met: a response arrived and passed the rules '
                   f'({passed} of {total} attempts succeeded).'),
        'proxy_auth': ('Прокси не принял авторизацию. Ответ сайта не получен.',
                       'Proxy authentication failed. No site response was received.'),
        'proxy_rejected': ('Прокси отказал в установке туннеля. Причина отказа не сохраняется, '
                           'поэтому неизвестно, виноват ли прокси или недоступный для него сайт.',
                           'The proxy refused to open the tunnel. Its reason is not stored, so it is '
                           'unknown whether the proxy or a site it could not reach is at fault.'),
        'rate_limit': ('Получен ответ 429: запросы ограничены по частоте. Это не доказывает, '
                       'что прокси неисправен; повторите позже.',
                       'A 429 answer arrived: requests are rate limited. This does not prove that '
                       'the proxy is broken; retry later.'),
        'target_unavailable': ('Проверка не подтвердила доступность сервиса. Причина неизвестна.',
                               'The check could not confirm service availability. The cause is unknown.'),
        'blocked': ('Ответ получен, но доступ запрещён (403) или требуется проверка «я не робот».',
                    'A response arrived, but access was denied (403) or a human verification '
                    'was required.'),
        'size_rule': ('Ответ получен, но его размер больше лимита цели.',
                      'A response arrived, but it is larger than the target limit.'),
        'format': ('Ответ получен полностью, но не прошёл правила формата или содержимого '
                   '(тип, JSON, подстрока, хеш или размер).',
                   'The response arrived in full but failed the format or content rules '
                   '(type, JSON, substring, hash or size).'),
        'http_status': ('Получен HTTP-статус, которого цель не ожидает.',
                        'An HTTP status arrived that the target does not accept.'),
        'incomplete': ('Статус ответа получен, но передача оборвалась до конца. Обрыв мог произойти '
                       'у прокси, в сети или у сайта, сохранённых данных недостаточно.',
                       'A status line arrived, but the transfer broke off before the end. The proxy, '
                       'the network or the site may have cut it; the saved data cannot tell.'),
        'dns': ('Имя не разрешилось в адрес на этом устройстве. Работа прокси этой попыткой '
                'не подтверждена и не опровергнута.',
                'A name did not resolve to an address on this device. This attempt neither confirms '
                'nor refutes that the proxy works.'),
        'device_network': ('Локальное сетевое подключение недоступно. Работу прокси оценить нельзя.',
                           'The local network connection was unavailable. The proxy could not be assessed.'),
        'tcp': ('Не удалось установить TCP-соединение с прокси (отказ, сброс или нет ответа). '
                'Контрольная проверка сети в отчёте не записана.',
                'No TCP connection to the proxy could be made (refused, reset or no answer). '
                'The report records no network control check.'),
        'handshake': ('TCP-соединение установлено, но рукопожатие с прокси не удалось.',
                      'A TCP connection was made, but the proxy handshake failed.'),
        'protocol': ('Соединение закрылось с ошибкой протокола до получения ответа. '
                     'Сохранённых данных недостаточно, чтобы назвать виновника.',
                     'The connection closed with a protocol error before a response. '
                     'The saved data is not enough to name a culprit.'),
        'tls': ('Не удалось установить TLS-соединение. Причина сбоя не установлена.',
                'TLS negotiation failed. The cause is unknown.'),
        'timeout': ('Ответ не пришёл за отведённое время. Медленным мог быть прокси или сайт.',
                    'No response arrived in time. Either the proxy or the site may have been slow.'),
        'budget': ('Проверку остановил лимит этого запуска (байты, запросы или время). '
                   'О прокси вывод не сделан.',
                   'A limit of this run (bytes, requests or time) stopped the check. '
                   'No conclusion about the proxy was drawn.'),
        'latency': ('Ответ получен, но медленнее заданного порога задержки.',
                    'A response arrived, but slower than the latency threshold.'),
        'reputation': ('Адрес не проверялся: его исключила проверка репутации до запросов.',
                       'The address was not tested: the reputation screen excluded it before any request.'),
        'no_observation': ('Нет записей о попытках. Этап сбоя определить нельзя.',
                           'No attempts were recorded. The failure stage is unknown.'),
        'no_failure': ('Проверка не засчитана, но неуспешных попыток в отчёте нет '
                       '(например, не выполнено подтверждение).',
                       'The check did not pass, but the report holds no failed attempt '
                       '(for example, a confirmation was not run).'),
        'other': ('Попытка не удалась, но сохранённый код не позволяет назвать причину.',
                  'The attempt failed, but the saved code does not identify the cause.'),
    }
    owners = {
        'proxy': ('Прокси', 'The proxy'),
        'network': ('Сеть этого устройства', 'The network of this device'),
        'site': ('Сайт (ответ пришёл через проверенный TLS-туннель)',
                 'The site (the answer came through a verified TLS tunnel)'),
        'proxy_or_site': ('Прокси или сайт: без TLS нельзя доказать, кто сформировал ответ',
                          'The proxy or the site: without TLS it cannot be proven who produced the answer'),
        'local': ('Настройки или лимиты этой проверки', 'Settings or limits of this check'),
        'unknown': ('Не определено', 'Undetermined'),
    }
    verdicts = {'positive': ('положительный', 'positive'), 'negative': ('отрицательный', 'negative'),
                'undetermined': ('не определён', 'undetermined')}
    reason = _t(*reasons.get(kind, reasons['other']), lang)
    if kind == 'tls' and owner == 'proxy_or_site':
        owners[owner] = ('Прокси или сайт. Источник ошибки сертификата неизвестен.',
                         'Proxy or site. The source of the certificate error is unknown.')
    if kind == 'rate_limit' and owner == 'proxy':
        reason = _t('Прокси ответил HTTP 429 на CONNECT. Ограничение сработало до открытия туннеля.',
                    'The proxy returned HTTP 429 to CONNECT. Rate limiting occurred before the tunnel opened.', lang)
    if kind == 'rate_limit' and owner == 'unknown':
        reason = _t('Записано ограничение частоты запросов. Отдельный статус ответа сервиса не записан.',
                    'A rate limit was reported. No separate service status was recorded.', lang)
    if kind == 'dns' and help_code == 'DNS_TIMEOUT':
        reason = _t('Время ожидания ответа DNS истекло. Подключение к прокси не проверено.',
                    'DNS resolution timed out. The proxy connection was not tested.', lang)
    if help_code in _UNAVAILABLE_CODES.values():
        status = help_code[5:]
        if kind == 'proxy_rejected':
            reason = _t(f'Прокси ответил HTTP {status} на запрос CONNECT. Клиент не получил ответа сайта.',
                        f'The proxy replied HTTP {status} to CONNECT. The client received no site response.', lang)
        elif kind == 'target_unavailable' and owner == 'unknown':
            reason = _t(f'Код ошибки указывает на HTTP {status}. Отдельный статус ответа сервиса не записан.',
                        f'The error code indicates HTTP {status}. No separate service status was recorded.', lang)
        elif kind == 'target_unavailable':
            reason = _t(f'Получен ответ HTTP {status}. По одной попытке нельзя определить причину сбоя.',
                        f'The request returned HTTP {status}. One attempt cannot establish the cause.', lang)
    if verdict == 'positive' and failed:
        reason += ' ' + _t(f'Неуспешных попыток: {failed}; итог учитывает порог успешности.',
                           f'Failed attempts: {failed}; the verdict follows the success threshold.', lang)
    return reason, (_t(*owners[owner], lang) if owner else None), _t(*verdicts[verdict], lang)


def _target_lines(explanation, lang):
    for target in explanation.get('target_results', ()):
        number, count, recorded = target['target'] + 1, target['attempts'], target['recorded']
        if not count:
            yield _t(f'Цель {number} · попыток нет', f'Target {number} · no attempts', lang)
            continue
        status = (_t('пройдена', 'passed', lang) if target['ok'] else _t('не пройдена', 'failed', lang))
        if target['successes'] is not None:
            status += _t(f" · успешных {target['successes']}", f" · successes {target['successes']}", lang)
        yield _t(f'Цель {number} · {status} · записей о попытках {recorded} из {count}',
                 f'Target {number} · {status} · individual records {recorded} of {count}', lang)


def _special_reason(item, lang):
    if item['kind'] == 'timeout' and item.get('owner') == 'unknown':
        return _t('Истекло время ожидания. Ответ не записан, точный этап неизвестен.',
                  'The deadline expired. No response was recorded and the exact stage is unknown.', lang)
    if item['kind'] == 'protocol' and item['code'] in _TUNNEL_CODES:
        code = item['code']
        if code in _SOCKS_REPLIES:
            rep = f'0x{int(code[-1]):02X}'
            return _t(f'Прокси сообщил об отказе SOCKS5 CONNECT (REP={rep}, {_SOCKS_REPLIES[code][0]}).',
                      f'The proxy reported a SOCKS5 CONNECT refusal (REP={rep}, {_SOCKS_REPLIES[code][1]}).', lang)
        if code == 'SOCKS5_AUTH':
            return _t('Сбой выбора метода SOCKS5 или авторизации. Точный шаг не записан.',
                      'SOCKS5 method selection or authentication failed. The exact step was not recorded.', lang)
        if code == 'SOCKS5_BAD_REPLY':
            return _t('Ответ SOCKS5 не прошёл проверку формата. Код REP не подтверждён.',
                      'The SOCKS5 reply failed validation. Its REP code is unconfirmed.', lang)
        return _t('HTTP CONNECT не удался. Статус ответа не записан.',
                  'HTTP CONNECT failed. No response status was recorded.', lang)
    if item['code'] == 'REFERENCE_UNVERIFIED' and item['kind'] == 'other':
        return _t('Сверку с эталоном завершить не удалось. Отличие тела ответа не подтверждено.',
                  'Reference verification could not finish. A difference in the response body was not established.', lang)
    if item['kind'] == 'incomplete' and item['code'] == 'DecodingError':
        return _t('Получен HTTP-статус. Клиенту не удалось декодировать тело ответа.',
                  'An HTTP status arrived. The client could not decode the response body.', lang)
    if item['kind'] == 'incomplete' and item['code'] == 'ReadError':
        return _t('Получен HTTP-статус. При чтении тела ответа произошла ошибка.',
                  'An HTTP status arrived. Reading the response body failed.', lang)
    return None


def explain(report, *, lang=None, attempt=None, include_evidence=False):
    """Explain one saved check. ``attempt`` (1-based) narrows the walkthrough."""
    if not isinstance(report, Mapping):
        raise ReportFormatError('unsupported_format')
    report = dict(report)
    source = _detect(report)
    if source == 'direct_test':
        report = _direct_plan(report)
    known = _known_codes()
    attempts = _all_attempts(report, source, known)
    if source in ('plan_outcome', 'direct_test'):
        working = report.get('ok') is True
        row_code = _safe_code(report.get('code'), known)
        proxy_scheme = _scheme(report.get('endpoint'), _PROXY_SCHEMES)
        checked = _timestamp(report.get('finished_at'))
        duration = _ms(report.get('duration_ms'))
    else:
        if isinstance(report.get('is_working'), bool):
            working = report['is_working']
        else:
            working = bool(attempts) and all(item['result'] == 'passed' for item in attempts)
        row_code = _safe_code(report.get('code'), known) or _safe_code(report.get('error_code'), known)
        proxy_scheme = _scheme(report.get('proxy'), _PROXY_SCHEMES)
        checked = _timestamp(report.get('checked_at'))
        duration = None
    passed = sum(item['verdict'] == 'positive' for item in attempts)
    failed = [item for item in attempts if item['result'] == 'failed']
    decisive = None
    if working and attempts and not passed:
        kind, owner, verdict, help_code = 'other', 'unknown', 'undetermined', None
    elif working:
        kind, owner, verdict, help_code = 'passed', None, 'positive', None
    elif row_code in _LATENCY_CODES:
        kind, owner, verdict, help_code = 'latency', 'proxy_or_site', 'negative', None
    elif not attempts:
        kind, owner, verdict, help_code = _no_attempts(report, known)
    elif failed and (eligible := _deciding_failures(report, attempts, failed, source)):
        matching = [item for item in eligible if row_code and item['code'] == row_code]
        negative = [item for item in eligible if item['verdict'] == 'negative']
        decisive = (matching or negative or eligible)[-1]
        kind, owner, verdict, help_code = (decisive['kind'], decisive['owner'], decisive['verdict'],
                                           decisive['help_code'])
    else:
        kind, owner, verdict, help_code = 'no_failure', 'unknown', 'undetermined', None
    reason, owner_text, verdict_text = _text(kind, owner, verdict, lang, help_code=help_code, passed=passed,
                                             failed=len(failed), total=len(attempts))
    if working and attempts and not passed:
        reason = _t('Итог не подтверждён сохранёнными попытками.',
                    'The saved attempts do not substantiate the reported success.', lang)
    elif working and not attempts:
        reason = _t('Отмечен положительный итог. Данных об HTTP-попытках нет.',
                    'The report records a positive verdict without HTTP attempt data.', lang)
    if decisive:
        reason = _special_reason(decisive, lang) or reason
    elif kind == 'no_failure' and failed:
        reason = _t('Сохранённые ошибки относятся к целям, прошедшим проверку. Причина общего отказа неизвестна.',
                    'The saved failures belong to targets that passed. The overall failure remains unexplained.', lang)
    if kind == 'tls' and decisive:
        if _accepted_connect(decisive['proxy_status']):
            reason = _t('Прокси принял CONNECT. Затем произошла ошибка TLS. HTTP-ответ сайта не записан.',
                        'The proxy accepted CONNECT. TLS then failed. No site HTTP response was recorded.', lang)
        elif proxy_scheme == 'https' and decisive['target_scheme'] == 'http':
            reason = _t('Ошибка TLS при подключении к HTTPS-прокси. Запрос к сайту не отправлен.',
                        'TLS to the HTTPS proxy failed before the site request was sent.', lang)
        elif proxy_scheme == 'https' and decisive['target_scheme'] == 'https':
            reason = _t('Ошибка TLS. Неизвестно, на каком участке произошёл сбой и был ли открыт туннель CONNECT.',
                        'TLS failed. The report does not identify the TLS hop or establish whether CONNECT succeeded.', lang)
        elif proxy_scheme == 'http' and decisive['target_scheme'] == 'https':
            reason = _t('Ошибка TLS после CONNECT. Порядок протокола указывает на открытие туннеля. '
                        'Отдельной записи об ответе на CONNECT нет.',
                        'TLS failed after CONNECT. Protocol order implies the tunnel opened. '
                        'No separate CONNECT reply was recorded.', lang)
    action = title = None
    # The generic 5xx catalogue action assigns blame to the target, even
    # when only the proxy replied. A single attempt cannot establish that.
    if help_code and help_code not in _UNAVAILABLE_CODES.values():
        help_entry = diagnostics.help_for(help_code, lang=lang or i18n.LANG)
        if help_entry.known:
            title = help_entry.title
            if not include_evidence:
                action = help_entry.action
    if attempt is not None:
        if type(attempt) is not int or not 1 <= attempt <= len(attempts):
            raise ReportFormatError('attempt_out_of_range')
        shown = [attempts[attempt - 1]]
    else:
        shown = attempts[:MAX_ATTEMPTS_SHOWN]
    stage_only = None
    if not attempts and row_code is None:
        row_code = _safe_code(report.get('error'), known)
    if not attempts and kind in ('tcp', 'dns'):
        stage_only = _stages(kind, 'dns' if kind == 'dns' else 'connect', None, help_code, {})
    result = {
        'schema': SCHEMA, 'version': VERSION, 'lang': lang or i18n.LANG,
        'network_used': False, 'source_format': source,
        'proxy_scheme': proxy_scheme, 'checked_at': checked, 'duration_ms': duration,
        'mode': report.get('mode') if report.get('mode') in probes.MODES else None,
        'evidence': report.get('evidence') if report.get('evidence') in probes.EVIDENCE else None,
        'verdict': verdict, 'verdict_text': verdict_text, 'kind': kind,
        'owner': owner, 'owner_text': owner_text,
        'code': decisive['code'] if decisive else row_code, 'title': title,
        'reason': reason, 'action': action,
        'decisive_attempt': decisive['index'] if decisive else None,
        'attempts_total': len(attempts), 'attempts_passed': passed, 'attempts_shown': len(shown),
        'attempts': shown, 'stages_without_attempts': stage_only,
    }
    if source == 'direct_test':
        result['target_results'] = _direct_results(report, attempts)
    if include_evidence:
        from . import check_evidence
        result['evidence_report'] = check_evidence.analyze(report, result, lang=lang, attempt=attempt)
        if source == 'result_row':
            _observations(report, result, result['lang'])
    return result


def _observations(report, result, lang):
    evidence = result['evidence_report']
    judge = evidence['anonymity']
    if judge['status'] == 'evaluated':
        obs = report['anonymity'].get('observation')
        if type(obs) is dict and type(obs.get('baseline')) is bool:
            fields = {'baseline': obs['baseline']}
            if status := _status(obs.get('status')):
                fields['status'] = status
                if type(obs.get('bytes')) is int and 0 <= obs['bytes'] <= 262144:
                    fields['bytes'] = obs['bytes']
            judge['observation'] = fields
            if judge['level'] != 'unknown' and (not fields['baseline'] or
                                                 'status' in fields and not 200 <= fields['status'] < 300):
                judge.update(basis='contradictory_evidence', confirmed=False, consistent=False,
                             explanation=_t('Данные судьи противоречат оценке. Уровень не подтверждён.',
                                            'The judge observations conflict with the rating. It is unconfirmed.', lang))
    for item, observed in zip(result['attempts'], evidence['stage_trace']['attempts']):
        wire, hs = item.get('wire'), observed['handshake']
        if not wire or not hs or wire.get('conflict'):
            continue
        hs['observed'] = wire
        if 'hello' in wire:
            fields = {'VER'}
            if 'selection' in wire:
                fields.add('METHOD')
            if 'reply' in wire:
                rep = wire['reply'][1]
                fields.add('REP')
                meaning = (_SOCKS_REPLIES[f'SOCKS5_REJECTED_{rep}'] if rep else
                           ('запрос на туннель принят', 'tunnel request accepted'))
                hs.update(step='connect_reply', reply_byte=rep, provenance='recorded_mark',
                          explanation=f'REP 0x{rep:02X} · ' + _t(*meaning, lang))
            hs['unrecorded_fields'] = [key for key in hs['unrecorded_fields'] if key not in fields]
        if 'status' in wire or 'reply' in wire:
            stage = next(s for s in observed['stages'] if s['stage'] == 'handshake')
            stage['provenance'] = 'recorded_mark'
            if 'status' in wire and 'proxy_status' not in stage['marks']:
                stage['marks'].append('proxy_status')


# --- text --------------------------------------------------------------------

_STAGE_NAMES = {
    'dns': ('Разрешение имён (если требовалось)', 'Name resolution (if needed)'),
    'connect': ('TCP-подключение к прокси', 'TCP connection to the proxy'),
    'handshake': ('Рукопожатие с прокси (вход, CONNECT или SOCKS)', 'Proxy handshake (login, CONNECT or SOCKS)'),
    'tls': ('Установка TLS-соединения', 'TLS negotiation'),
    'response': ('Ответ сайта (статус HTTP)', 'Site response (HTTP status)'),
    'transfer': ('Передача тела ответа', 'Response body transfer'),
    'checks': ('Правила проверки ответа', 'Response rules'),
}
_STATE_NAMES = {
    'passed': ('пройден', 'passed'), 'failed': ('ошибка', 'failed'), 'stopped': ('остановлен', 'stopped'),
    'skipped': ('не требуется', 'not needed'), 'not_reached': ('не начат', 'not reached'),
    'unknown': ('нет данных', 'no data'),
}
_INTEGRITY_NAMES = {
    'matched': ('SHA-256 совпал с эталоном.', 'SHA-256 matched the reference.'),
    'length_matched': ('Длина совпала. Совпадение содержимого не подтверждено.',
                       'Length matched. Content equality is unverified.'),
    'hash_mismatch': ('SHA-256 отличается от эталона.', 'SHA-256 differed from the reference.'),
    'longer': ('Ответ длиннее эталона.', 'The response was longer than the reference.'),
    'shorter': ('Ответ короче эталона.', 'The response was shorter than the reference.'),
    'unverified': ('Недостаточно данных для сверки с эталоном.', 'Insufficient evidence to compare the reference.'),
}


def _stage_lines(stages, lang, indent):
    lines = []
    for number, stage in enumerate(stages, 1):
        timing = []
        if stage['duration_ms'] is not None:
            timing.append(_t(f'{stage["duration_ms"]:g} мс', f'{stage["duration_ms"]:g} ms', lang))
        if stage['elapsed_ms'] is not None:
            timing.append(_t(f'к {stage["elapsed_ms"]:g} мс от начала',
                             f'at {stage["elapsed_ms"]:g} ms from start', lang))
        suffix = f' ({"; ".join(timing)})' if timing else ''
        lines.append(f'{indent}{number}. {_t(*_STAGE_NAMES[stage["stage"]], lang)}: '
                     f'{_t(*_STATE_NAMES[stage["status"]], lang)}{suffix}')
    return lines


def _attempt_heading(item, decisive, lang):
    head = _t(f'Попытка {item["index"]}', f'Attempt {item["index"]}', lang)
    if item['target'] is not None:
        head += _t(f' · цель {item["target"] + 1}', f' · target {item["target"] + 1}', lang)
    if item.get('attempt') is not None and item.get('attempts_recorded'):
        head += _t(f' · раунд {item["attempt"]}', f' · round {item["attempt"]}', lang)
    if item['target_scheme']:
        head += f' ({item["target_scheme"]})'
    if item['status'] is not None:
        head += f' · HTTP {item["status"]}'
    if item['proxy_status'] is not None:
        head += _t(f' · ответ прокси {item["proxy_status"]}', f' · proxy answer {item["proxy_status"]}', lang)
    if item['total_ms'] is not None:
        head += _t(f' · {item["total_ms"]:g} мс', f' · {item["total_ms"]:g} ms', lang)
    if item['result'] == 'passed' and item['verdict'] != 'positive':
        head += ' · ' + _t('успех не подтверждён', 'success unverified', lang)
    else:
        head += ' · ' + (_t('успешно', 'passed', lang) if item['result'] == 'passed'
                         else _t('не пройдена', 'failed', lang))
    if item['code']:
        head += f' [{item["code"]}]'
    elif not item['code_recognized']:
        head += _t(' [код не распознан]', ' [unrecognized code]', lang)
    if item['index'] == decisive:
        head += _t(' ← определила итог', ' ← decided the result', lang)
    return head


def _check_facts(e, lang):
    facts = []
    if e['proxy_scheme']:
        facts.append(_t(f'схема прокси {e["proxy_scheme"]}', f'proxy scheme {e["proxy_scheme"]}', lang))
    if e['checked_at']:
        facts.append(_t(f'проверено {e["checked_at"]}', f'checked {e["checked_at"]}', lang))
    if e['duration_ms'] is not None:
        facts.append(_t(f'длительность {e["duration_ms"]:g} мс', f'duration {e["duration_ms"]:g} ms', lang))
    return ' · '.join(facts)


def _wire_lines(item, lang, *, include_method=True):
    wire = item.get('wire')
    method = item.get('sent_method') if include_method else None
    if (not wire and not method) or (wire and wire.get('conflict')):
        return []
    wire = wire or {}
    sent = _t('Клиент отправил', 'Client sent', lang)
    received = _t('Прокси ответил', 'Proxy replied', lang)
    lines = [_t('Записанные поля этой попытки', 'Recorded fields of this attempt', lang)]
    if wire.get('connect'):
        lines.append(sent + ' · CONNECT')
        if 'status' in wire:
            lines.append(received + ' · ' + wire.get('version', 'HTTP') + ' ' + str(wire['status']))
    for key, direction, names in (('hello', sent, 'VER NMETHODS METHODS'), ('selection', received, 'VER METHOD'),
                                  ('command', sent, 'VER CMD'), ('reply', received, 'VER REP')):
        if key in wire:
            octets = ' '.join(f'0x{value:02X}' for value in wire[key])
            lines.append(f'{direction} · {names} = {octets}')
    if method:
        lines.append(_t('Отправлены заголовки запроса к сервису', 'Service request headers sent', lang) + ' · ' + method)
    return lines


def _judge_observation(anon, lang):
    obs = anon.get('observation')
    if not obs:
        return ''
    parts = [_t('Прямой ответ для сравнения получен.', 'Direct baseline available.', lang)
             if obs['baseline'] else _t('Нет прямого ответа для сравнения.', 'No direct baseline.', lang)]
    if 'status' in obs:
        parts.append(_t('Ответ судьи', 'Judge reply', lang) + f" · HTTP {obs['status']}")
    if 'bytes' in obs:
        parts.append(_t('Счётчик прочитанных байтов', 'Bytes read', lang) + f" · {obs['bytes']}")
    return ' · '.join(parts)


def render(explanation, lang=None):
    lang = lang or explanation.get('lang')
    e = explanation
    lines = [_t('Разбор проверки по сохранённому отчёту (сеть не используется)',
                'Check walkthrough from a saved report (no network used)', lang)]
    facts = _check_facts(e, lang)
    if facts:
        lines.append(facts)
    headline = _t(f'Итог: {e["verdict_text"]}', f'Result: {e["verdict_text"]}', lang)
    if e['title']:
        headline += f' — {e["title"]}'
    if e['code']:
        headline += f' [{e["code"]}]'
    lines += [headline, _t('Почему: ', 'Why: ', lang) + e['reason']]
    if e['owner_text']:
        label = (_t('Кто ответил: ', 'Responder: ', lang) if e['kind'] in ('proxy_rejected', 'target_unavailable', 'rate_limit')
                 else _t('Чья ошибка: ', 'Whose failure: ', lang))
        lines.append(label + e['owner_text'])
    if e['action']:
        lines.append(_t('Что сделать: ', 'What to do: ', lang) + e['action'])
    lines.append(_t(f'Попытки: {e["attempts_total"]}, успешных {e["attempts_passed"]}',
                    f'Attempts: {e["attempts_total"]}, passed {e["attempts_passed"]}', lang))
    lines.extend(_target_lines(e, lang))
    if e['stages_without_attempts']:
        lines += _stage_lines(e['stages_without_attempts'], lang, '  ')
    for item in e['attempts']:
        head = _attempt_heading(item, e['decisive_attempt'], lang)
        lines.append(head)
        if 'evidence_report' in e:
            lines.extend('  ' + line for line in _wire_lines(item, lang))
        if 'integrity' in item:
            message = _t(*_INTEGRITY_NAMES[item['integrity']], lang)
            if item['integrity'] in ('longer', 'shorter', 'hash_mismatch'):
                message += _t(' Причина различия неизвестна.', ' The cause of the difference is unknown.', lang)
            lines.append('  ' + message)
        lines += _stage_lines(item['stages'], lang, '  ')
    if e['attempts_shown'] < e['attempts_total']:
        lines.append(_t(f'Показаны первые {e["attempts_shown"]}; выберите попытку через --attempt N.',
                        f'First {e["attempts_shown"]} shown; pick one with --attempt N.', lang))
    if 'evidence_report' in e:
        from . import check_evidence
        lines.append('')
        lines.append(check_evidence.render(e['evidence_report'], lang))
        if observation := _judge_observation(e['evidence_report']['anonymity'], lang):
            lines.append(observation)
    return '\n'.join(lines)


# --- offline print view -------------------------------------------------------

_PRINT_CSS = """
body { max-width: 64rem; margin: auto; padding: 1.25rem; font: 1rem/1.45 system-ui, sans-serif }
h1, h2, caption { line-height: 1.25; break-after: avoid }
h1 { font-size: 1.65em }
h2 { font-size: 1.18em; margin: 0 0 .6em }
section { margin-top: 1.6em; border-top: 2px solid; padding-top: .8em }
p { margin: .45em 0 }
table { width: 100%; border-collapse: collapse; font-size: .9em; font-variant-numeric: tabular-nums }
caption { padding: .6em 0; text-align: left; font-weight: bold }
th, td { padding: .45em; text-align: left; vertical-align: top; border-bottom: 1px solid #888 }
tr, li { break-inside: avoid }
main { overflow-wrap: anywhere }
@page { margin: 14mm }
@media print {
  body { max-width: none; padding: 0; font-size: 10pt }
  section { break-inside: avoid }
  thead { display: table-header-group }
  .comparison { line-height: 1.22 }
  .comparison section { margin-top: .8em; padding-top: .45em }
  .comparison p { margin: .25em 0 }
  .comparison table { table-layout: fixed }
  .comparison th, .comparison td { padding: .3em }
  .comparison th:first-child { width: 23% }
  .comparison th:nth-child(2), .comparison th:nth-child(3) { width: 21% }
  .comparison .time { white-space: nowrap }
}
"""


def _html_stages(stages, lang, details):
    from . import check_evidence as evidence
    columns = [('Этап', 'Stage'), ('Статус', 'Status'), ('Основание', 'Basis'),
               ('От начала', 'Elapsed'), ('Длительность', 'Duration'), ('Источник времени', 'Timing source')]
    title = _t('Последовательность этапов', 'Stage timeline', lang)
    rows = [f'<table><caption>{title}</caption><thead><tr>']
    rows.extend(f'<th scope="col">{_t(*pair, lang)}</th>' for pair in columns)
    rows.append('</tr></thead><tbody>')
    for number, stage in enumerate(stages, 1):
        name = _t(*_STAGE_NAMES[stage['stage']], lang)
        status = _t(*_STATE_NAMES[stage['status']], lang)
        basis = _t(*evidence._PROVENANCE_NAMES[stage['provenance']], lang)
        if details and stage['marks']:
            basis += ' (' + ', '.join(stage['marks']) + ')'
        timing = _t(*evidence._TIMING_SOURCE_NAMES[stage['timing_source']], lang)
        elapsed = _ms_text(stage['elapsed_ms'], lang)
        duration = _ms_text(stage['duration_ms'], lang)
        rows.append(f'<tr><th scope="row">{number}. {escape(name)}</th><td>{escape(status)}</td>'
                    f'<td>{escape(basis)}</td><td>{elapsed}</td><td>{duration}</td><td>{escape(timing)}</td></tr>')
    rows.append('</tbody></table>')
    return ''.join(rows)


def _html_header(title, lang, *, comparison=False):
    main = '<main class="comparison">' if comparison else '<main>'
    return [
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>{title}</title><style>{_PRINT_CSS}</style></head><body>{main}<h1>{title}</h1>',
        '<p>' + _t('Разбор выполнен без сети и повторных запросов.',
                    'Prepared offline without repeating requests.', lang) + '</p>',
    ]


def _exchange(report, explanation, item, observed):
    """Keep the request's evidence separate from a CONNECT reply or a target summary."""
    method = None
    conflict = False
    if explanation['source_format'] == 'result_row':
        sample = report['samples'][item['index'] - 1]
        if sample.get('method') in probes.METHODS:
            method = sample['method']
        conflict = _has_conflicting_markers(sample, item, explanation['proxy_scheme'])
    response = next(stage for stage in observed['stages'] if stage['stage'] == 'response')
    if not conflict and item.get('sent_method'):
        sent = 'sentHeaders'
    elif (conflict or response['status'] == 'unknown'
            or item['status'] is not None and observed['response_origin'] == 'proxy'):
        sent = 'sendUnknown'
    elif item['status'] is not None and response['status'] != 'not_reached':
        sent = 'sendInferred'
    elif response['status'] == 'not_reached':
        sent = 'sendStopped'
    else:
        sent = 'sendUnknown'
    return dict(method=method, sent=sent, conflict=conflict)


def _html_exchange(report, explanation, item, observed, lang):
    exchange = _exchange(report, explanation, item, observed)
    method = exchange['method'] or _t('метод не записан', 'method not recorded', lang)
    sent = {
        'sentHeaders': ('Клиент отправил заголовки запроса.', 'The client sent the request headers.'),
        'sendUnknown': ('Отправка не подтверждена.', 'Transmission is unconfirmed.'),
        'sendInferred': ('Об отправке можно судить по статусу HTTP.', 'The HTTP status implies a request was sent.'),
        'sendStopped': ('Проверка остановилась до запроса к сервису.', 'The check stopped before the service request.'),
    }
    request = _t('Запрос к сервису', 'Service request', lang)
    facts = [request, method, _t(*sent[exchange['sent']], lang)]
    if item['bytes'] is not None and item['status'] is not None:
        facts.append(_t(f"Счётчик прочитанных байтов {item['bytes']}. Полный размер может быть больше.",
                        f"Bytes read {item['bytes']}. The full body may be larger.", lang))
    return '<p>' + escape(' · '.join(facts)) + '</p>'


def _html_judge(anon, lang):
    # The terminal explanation for this one basis lists header names.
    # Even those allowlisted names stay out of shared HTML.
    text = anon['explanation']
    if anon['basis'] == 'proxy_headers_detected':
        text = _t('Уровень anonymous. Обнаружены признаки прокси в заголовках. Утечка адреса не зафиксирована.',
                  'Level anonymous. Proxy header markers were detected without a recorded device address leak.', lang)
    title = _t('Анонимность · отдельный замер для всей проверки',
               'Anonymity · separate measurement for the whole check', lang)
    details = _judge_observation(anon, lang)
    if details:
        text = details + ' · ' + text
    return f'<section><h2>{title}</h2><p>{escape(text)}</p></section>'


def render_html(report, *, lang=None, attempt=None, include_evidence=False):
    """Build the print view from a decoded report. Only explain() projections reach markup."""
    from . import check_evidence as evidence
    lang = lang if lang in ('ru', 'en') else i18n.LANG
    e = explain(report, lang=lang, attempt=attempt, include_evidence=True)
    analysis = e['evidence_report']
    trace = analysis['stage_trace']
    title = _t('Разбор сохранённой проверки', 'Saved check walkthrough', lang)
    scope = _t('Итог всей проверки', 'Overall check result', lang)
    total, passed, shown = e['attempts_total'], e['attempts_passed'], e['attempts_shown']
    counts = _t(f'Успешных попыток {passed} из {total}. Показано {shown}.',
                f'{passed} of {total} attempts passed. Showing {shown}.', lang)
    lines = _html_header(title, lang) + [
        f'<section><h2>{scope} · {escape(e["verdict_text"])}</h2><p>{escape(e["reason"])}</p>',
        f'<p>{counts}</p>',
    ]
    lines.extend('<p>' + escape(line) + '</p>' for line in _target_lines(e, lang))
    if facts := _check_facts(e, lang):
        lines.append(f'<p>{escape(facts)}</p>')
    if e['decisive_attempt'] is not None:
        index = e['decisive_attempt']
        lines.append('<p>' + _t(f'Итог определила попытка {index}.', f'Attempt {index} decided the result.', lang) + '</p>')
    if include_evidence:
        lines.append('<p>' + escape(analysis['failure_separation']['summary']) + '</p>')
    if trace['attempts'] or trace['stages_without_attempts']:
        lines.append('<p>' + _t('Прочерк означает, что отдельного замера нет.',
                               'A dash means no separate measurement is available.', lang) + '</p>')
    lines.append('</section>')
    if trace['stages_without_attempts']:
        lines.append('<section><h2>' + _t('До HTTP-запроса', 'Before the HTTP request', lang) + '</h2>')
        lines.append(_html_stages(trace['stages_without_attempts'], lang, include_evidence))
        lines.append('</section>')
    for item, observed in zip(e['attempts'], trace['attempts']):
        heading = _attempt_heading(item, None, lang)
        lines.append(f'<section><h2>{escape(heading)}</h2>')
        if include_evidence:
            lines.extend('<p>' + escape(line) + '</p>' for line in _wire_lines(item, lang, include_method=False))
            lines.append(_html_exchange(report, e, item, observed, lang))
        origin = _t(*evidence._RESPONSE_ORIGIN_TEXT[observed['response_origin']], lang)
        lines.append(f'<p>{escape(origin)}</p>')
        if item['index'] != e['decisive_attempt'] and item['result'] == 'failed':
            reason = _special_reason(item, lang) or _text(item['kind'], item['owner'], item['verdict'],
                                                         lang, help_code=item['help_code'])[0]
            lines.append(f'<p>{escape(reason)}</p>')
        if include_evidence and observed.get('handshake'):
            lines.append('<p>' + escape(evidence.handshake_text(observed['handshake'], lang)) + '</p>')
        if observed.get('integrity_reason'):
            lines.append('<p>' + escape(observed['integrity_reason']) + '</p>')
        lines.append(_html_stages(observed['stages'], lang, include_evidence))
        lines.append('</section>')
    if include_evidence:
        lines.append(_html_judge(analysis['anonymity'], lang))
        for reference in analysis['protocol_reference']:
            lines.append('<section><h2>' + escape(reference['title']) + '</h2><ul>')
            if reference['protocol'] == 'http_connect':
                lines.append('<li>' + _t('В HTTP/1.1 слово CONNECT занимает первые семь байтов запроса. '
                                         'После версии в строке ответа идут пробел и три цифры статуса.',
                                         'In HTTP/1.1 the first seven request bytes spell CONNECT. '
                                         'The reply version is followed by a space and three status digits.', lang)
                             + ' CONNECT = 43 4F 4E 4E 45 43 54 (hex).</li>')
            elif reference['protocol'] == 'socks5':
                lines.append('<li>VER NMETHODS METHODS → VER METHOD. '
                             'VER CMD RSV ATYP → VER REP RSV ATYP.</li>')
            lines.extend('<li>' + escape(field) + '</li>' for field in reference['fields'])
            lines.append('</ul></section>')
    if include_evidence and analysis['missing_evidence']:
        lines.append('<section><h2>' + _t('Ограничения всей проверки', 'Limits of the full check', lang) + '</h2><ul>')
        lines.extend('<li>' + escape(warning['message']) + '</li>' for warning in analysis['missing_evidence'])
        lines.append('</ul></section>')
    lines.append(project_sign.footer(lang, link=False) + '</main></body></html>')
    return '\n'.join(lines)


def _write_html(path, document):
    def exclusive(name, flags):
        nofollow = getattr(os, 'O_NOFOLLOW', 0)
        if not nofollow:
            # Windows lacks O_NOFOLLOW; refuse existing entries including dangling symlinks.
            try:
                os.lstat(name)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError
        return os.open(name, flags | nofollow, 0o600)

    try:
        with open(path, 'x', encoding='utf-8', opener=exclusive) as handle:
            handle.write(document)
    except FileExistsError:
        raise ReportFormatError('html_exists') from None
    except (OSError, ValueError):
        raise ReportFormatError('html_unwritable') from None


# --- comparison of two saved checks ------------------------------------------

COMPARE_SCHEMA = 'proxy-workbench/check-comparison'
# Places where two checks stop being comparable. Fixed tokens only.
MISMATCHES = ('source_format', 'proxy_scheme', 'mode', 'targets', 'target_scheme', 'attempt_missing',
              'positions_only', 'profile_changed', 'target_changed', 'missing_attempt_details')
_SUMMARY_KEYS = ('source_format', 'proxy_scheme', 'checked_at', 'duration_ms', 'mode', 'evidence', 'verdict',
                 'verdict_text', 'kind', 'owner', 'code', 'reason', 'attempts_total', 'attempts_passed')


def _delta(before, after):
    return round(after - before, 2) if before is not None and after is not None else None


def _targets_count(report, source):
    items = report.get('probe_targets' if source == 'result_row' else 'targets')
    return len(items) if isinstance(items, list) else 0


def _keyed(attempts):
    """Pair attempts by (target, attempt number); fall back to the position."""
    keyed = {}
    for item in attempts:
        key = (item['target'], item['attempt']) if item['target'] is not None else ('n', item['index'])
        if key in keyed:
            key = ('n', item['index'])
        keyed[key] = item
    return keyed


def _pair(number, before, after, *, limit=None):
    side = before or after
    entry = {'pair': number, 'target': side['target'], 'attempt': side['attempt'],
             'before_index': before['index'] if before else None,
             'after_index': after['index'] if after else None}
    for key in ('target_scheme', 'result', 'kind', 'verdict', 'owner', 'code', 'status', 'proxy_status',
                'total_ms', 'integrity'):
        entry[f'{key}_before'] = before.get(key) if before else None
        entry[f'{key}_after'] = after.get(key) if after else None
    entry['total_delta_ms'] = _delta(entry['total_ms_before'], entry['total_ms_after'])
    if before is None or after is None:
        entry['comparable'], entry['mismatch'] = False, 'attempt_missing'
    elif before['target_scheme'] != after['target_scheme']:
        entry['comparable'], entry['mismatch'] = False, 'target_scheme'
    elif limit:
        entry['comparable'], entry['mismatch'] = False, limit
    else:
        entry['comparable'], entry['mismatch'] = True, None
    if not entry['comparable']:
        entry['total_delta_ms'] = None
    stages, first = [], None
    for index, name in enumerate(STAGES):
        old = before['stages'][index] if before else None
        new = after['stages'][index] if after else None
        stage = {'stage': name, 'before': old['status'] if old else None, 'after': new['status'] if new else None}
        for key in ('elapsed_ms', 'duration_ms'):
            stage[f'{key[:-3]}_before_ms'] = old[key] if old else None
            stage[f'{key[:-3]}_after_ms'] = new[key] if new else None
        stage['elapsed_delta_ms'] = _delta(stage['elapsed_before_ms'], stage['elapsed_after_ms'])
        stage['duration_delta_ms'] = _delta(stage['duration_before_ms'], stage['duration_after_ms'])
        if not entry['comparable']:
            stage['elapsed_delta_ms'] = stage['duration_delta_ms'] = None
        stage['changed'] = before is not None and after is not None and stage['before'] != stage['after']
        if stage['changed'] and first is None:
            first = name
        stages.append(stage)
    entry['stages'], entry['first_changed_stage'] = stages, first if entry['comparable'] else None
    entry['changed'] = before is not None and after is not None and (first is not None or any(
        entry[f'{key}_before'] != entry[f'{key}_after']
        for key in ('result', 'kind', 'code', 'status', 'proxy_status', 'target_scheme', 'integrity')))
    return entry


def _incomplete(before, after, lang):
    """Undetermined attempts grouped by cause: the reasons a check stayed incomplete."""
    counts = {}
    for slot, attempts in ((0, before), (1, after)):
        for item in attempts:
            if item['result'] == 'failed' and item['verdict'] == 'undetermined':
                counts.setdefault((item['kind'], _special_reason(item, lang)), [0, 0])[slot] += 1
    return [{'kind': kind, 'before': pair[0], 'after': pair[1],
             'reason': reason or _text(kind, None, 'undetermined', lang)[0]}
            for (kind, reason), pair in counts.items()]


def _recorded_replies(full):
    """Count what each run recorded, without depending on target order or display limits."""
    counts = {}
    for side, entries in zip(('before', 'after'), full):
        for item in entries:
            if item['kind'] == 'other':
                continue
            if item['proxy_status'] is not None and not _accepted_connect(item['proxy_status']):
                key = ('connect', item['proxy_status'])
            elif item['kind'] == 'protocol' and item['code'] in _SOCKS_REPLIES:
                key = ('socks5', int(item['code'][-1]))
            elif item['status'] is not None:
                key = ('http', item['status'])
            elif item['kind'] == 'timeout':
                key = ('timeout', None)
            else:
                continue
            counts.setdefault(key, dict(kind=key[0], status=key[1], before=0, after=0))[side] += 1
    return [counts[key] for key in sorted(counts)]


def _reply_label(row, lang):
    if row['kind'] == 'connect':
        return f"CONNECT · HTTP {row['status']}"
    if row['kind'] == 'socks5':
        return f"SOCKS5 · REP 0x{row['status']:02X}"
    if row['kind'] == 'http':
        return _t('Ответ на запрос', 'Request response', lang) + f" · HTTP {row['status']}"
    return _t('Тайм-аут без статуса', 'Timeout without status', lang)


def _target_differs(before, after, source, index):
    # Compare locally. Even a digest of a private URL must not leave the reader.
    key = 'probe_targets' if source == 'result_row' else 'targets'
    targets = [report.get(key, []) for report in (before, after)]
    if index is None or any(index >= len(items) for items in targets):
        return False
    urls = [items[index].get('url') for items in targets]
    return all(isinstance(url, str) and url for url in urls) and urls[0] != urls[1]


def compare(before, after, *, lang=None, attempt=None, include_evidence=False):
    """Compare two saved checks in the order given. ``attempt`` (1-based) narrows to one pair."""
    for report in (before, after):
        if not isinstance(report, Mapping):
            raise ReportFormatError('unsupported_format')
    before, after = dict(before), dict(after)
    known = _known_codes()
    sides, full = [], []
    for report in (before, after):
        body = explain(report, lang=lang)
        source = body['source_format']
        if source == 'direct_test':
            report = _direct_plan(report)
        summary = {key: body[key] for key in _SUMMARY_KEYS}
        summary['incomplete'] = body['verdict'] == 'undetermined'
        summary['targets'] = _targets_count(report, source)
        sides.append(summary)
        entries = _all_attempts(report, source, known)
        if source == 'direct_test':
            summary['target_results'] = body['target_results']
            if 'direct_samples' not in report:
                # A sole measurement is round 1. Skips and pooled summaries
                # do not provide individual observations for pairing.
                entries = [item for item in entries if item['attempts_recorded'] == 1]
                for item in entries:
                    item['attempt'] = 1
                summary['attempts_total'] = len(entries)
                summary['attempts_passed'] = sum(item['verdict'] == 'positive' for item in entries)
        if source == 'result_row':
            for raw, item in zip(report.get('samples', []), entries):
                if 'reference_status' in raw:
                    item['integrity'] = ('unverified' if _has_conflicting_markers(raw, item, body['proxy_scheme'])
                                         else raw['reference_status'])
        full.append(entries)
    mismatches = [{'where': key, 'pair': None, 'before': sides[0][key], 'after': sides[1][key]}
                  for key in ('source_format', 'proxy_scheme', 'mode', 'targets') if sides[0][key] != sides[1][key]]
    direct = any(side['source_format'] == 'direct_test' for side in sides)
    profile_changed = any(before.get(key) != after.get(key) for key in ('profile_id', 'profile_revision'))
    limit = 'positions_only' if direct else ('profile_changed' if profile_changed else None)
    if limit:
        mismatches.append(dict(where=limit, pair=None, before=None, after=None))
    if any(t['recorded'] < t['attempts'] for side in sides for t in side.get('target_results', ())):
        mismatches.append(dict(where='missing_attempt_details', pair=None, before=None, after=None))
    old, new = _keyed(full[0]), _keyed(full[1])
    keys = list(old) + [key for key in new if key not in old]
    if all(side['source_format'] == 'direct_test' for side in sides):
        keys.sort(key=lambda slot: (slot[1], slot[0]))
    pairs = []
    for number, key in enumerate(keys, 1):
        left, right = old.get(key), new.get(key)
        reason = limit
        if (not reason and left and right and sides[0]['source_format'] == sides[1]['source_format']
                and _target_differs(before, after, sides[0]['source_format'], left['target'])):
            reason = 'target_changed'
        item = _pair(number, left, right, limit=reason)
        pairs.append(item)
        if item['mismatch'] and item['mismatch'] != limit:
            mismatches.append({'where': item['mismatch'], 'pair': item['pair'],
                               'before': item['target_scheme_before'] if item['mismatch'] == 'target_scheme'
                               else item['before_index'],
                               'after': item['target_scheme_after'] if item['mismatch'] == 'target_scheme'
                               else item['after_index']})
    first = next(({'pair': item['pair'], 'stage': item['first_changed_stage']}
                  for item in pairs if item['first_changed_stage']), None)
    if attempt is not None:
        if type(attempt) is not int or not 1 <= attempt <= len(pairs):
            raise ReportFormatError('attempt_out_of_range')
        shown = [pairs[attempt - 1]]
    else:
        shown = pairs[:MAX_ATTEMPTS_SHOWN]
    result = {
        'schema': COMPARE_SCHEMA, 'version': VERSION, 'lang': lang or i18n.LANG, 'network_used': False,
        'before': sides[0], 'after': sides[1],
        'verdict_changed': sides[0]['verdict'] != sides[1]['verdict'],
        'duration_delta_ms': _delta(sides[0]['duration_ms'], sides[1]['duration_ms']),
        'comparable': not mismatches, 'mismatches': mismatches, 'first_divergence': first,
        'incomplete_reasons': _incomplete(full[0], full[1], lang),
        'pairs_total': len(pairs), 'pairs_changed': sum(item['changed'] for item in pairs),
        'pairs_shown': len(shown), 'pairs': shown,
    }
    if direct:
        result['recorded_replies'] = _recorded_replies(full)
    if include_evidence:
        from . import check_evidence
        result['evidence_comparison'] = check_evidence.compare_evidence(
            before, after, result, lang=lang, attempt=attempt)
    return result


_MISMATCH_NAMES = {
    'source_format': ('разный формат отчёта', 'different report formats'),
    'proxy_scheme': ('разная схема прокси', 'different proxy schemes'),
    'mode': ('разный режим проверки', 'different check modes'),
    'targets': ('разное число целей', 'different numbers of targets'),
    'target_scheme': ('разная схема цели', 'different target schemes'),
    'attempt_missing': ('попытка есть только в одной проверке', 'the attempt exists in only one check'),
    'positions_only': ('В test --json нет идентификаторов целей и профиля. Совпадают только номера позиций. '
                       'Порядок целей и одинаковые условия подтвердить нельзя.',
                       'test --json omits target and profile identities. Positions alone cannot confirm '
                       'matching targets, ordering or conditions.'),
    'profile_changed': ('Профиль или его версия различаются.', 'The profile or revision differs.'),
    'target_changed': ('По этому номеру записаны разные цели.', 'The same position names different targets.'),
    'missing_attempt_details': ('Часть попыток доступна только в сводке.', 'Some attempts have summary data only.'),
}


def _ms_text(value, lang, signed=False):
    if value is None:
        return '—'
    text = f'{value:+g}' if signed else f'{value:g}'
    return _t(f'{text} мс', f'{text} ms', lang)


def _change(before, after, names, lang):
    def name(value):
        return _t(*names[value], lang) if value in names else ('—' if value is None else str(value))
    return name(before) if before == after else f'{name(before)} → {name(after)}'


def _side_line(label, side, lang):
    parts = [label]
    if side['checked_at']:
        parts.append(_t(f'проверено {side["checked_at"]}', f'checked {side["checked_at"]}', lang))
    verdict = _t(f'итог {side["verdict_text"]}', f'result {side["verdict_text"]}', lang)
    if side['code']:
        verdict += f' [{side["code"]}]'
    parts.append(verdict)
    parts.append(_t(f'попыток {side["attempts_total"]}, успешных {side["attempts_passed"]}',
                    f'attempts {side["attempts_total"]}, passed {side["attempts_passed"]}', lang))
    if side['duration_ms'] is not None:
        parts.append(_t(f'длительность {side["duration_ms"]:g} мс', f'duration {side["duration_ms"]:g} ms', lang))
    return ' · '.join(parts)


def render_comparison(comparison, lang=None):
    lang = lang or comparison.get('lang')
    c = comparison
    before, after = c['before'], c['after']
    lines = [_t('Сравнение двух сохранённых проверок (сеть не используется)',
                'Comparison of two saved checks (no network used)', lang),
             _side_line(_t('Первая', 'First', lang), before, lang),
             _side_line(_t('Вторая', 'Second', lang), after, lang)]
    if c['verdict_changed']:
        lines.append(_t(f'Итог изменился: {before["verdict_text"]} → {after["verdict_text"]}',
                        f'Result changed: {before["verdict_text"]} → {after["verdict_text"]}', lang))
    else:
        lines.append(_t(f'Итог не изменился: {after["verdict_text"]}',
                        f'Result unchanged: {after["verdict_text"]}', lang))
    lines.append(_t('Почему (первая): ', 'Why (first): ', lang) + before['reason'])
    lines.append(_t('Почему (вторая): ', 'Why (second): ', lang) + after['reason'])
    if c['duration_delta_ms'] is not None:
        lines.append(_t('Изменение длительности: ', 'Duration change: ', lang)
                     + _ms_text(c['duration_delta_ms'], lang, signed=True))
    if c['comparable']:
        lines.append(_t('Сопоставимость: полная', 'Comparability: full', lang))
    else:
        lines.append(_t('Сопоставимость нарушена:', 'Comparability broken:', lang))
        for item in c['mismatches']:
            where = _t(f'пара {item["pair"]}: ', f'pair {item["pair"]}: ', lang) if item['pair'] else ''
            values = ''
            if item['where'] in ('mode', 'targets', 'source_format', 'proxy_scheme', 'target_scheme'):
                values = f' ({_change(item["before"], item["after"], {}, lang)})'
            lines.append(f'  - {where}{_t(*_MISMATCH_NAMES[item["where"]], lang)}{values}')
    if c.get('recorded_replies'):
        lines.append(_t('Записанные ответы и тайм-ауты по всем целям (первая → вторая)',
                        'Recorded replies and timeouts across all targets (first → second)', lang))
        for row in c['recorded_replies']:
            lines.append(f"  {_reply_label(row, lang)} · {row['before']} → {row['after']}")
    if c['first_divergence']:
        first = c['first_divergence']
        stage = _t(*_STAGE_NAMES[first['stage']], lang)
        lines.append(_t(f'Первое расхождение: пара {first["pair"]}, этап «{stage}»',
                        f'First divergence: pair {first["pair"]}, stage "{stage}"', lang))
    if c['incomplete_reasons']:
        lines.append(_t('Причины неполной проверки (попыток: первая → вторая):',
                        'Reasons the check was incomplete (attempts: first → second):', lang))
        for item in c['incomplete_reasons']:
            lines.append(f'  - {item["before"]} → {item["after"]}: {item["reason"]}')
    lines.append(_t(f'Пары попыток: {c["pairs_total"]}, изменились {c["pairs_changed"]}',
                    f'Attempt pairs: {c["pairs_total"]}, changed {c["pairs_changed"]}', lang))
    results = {'passed': ('успешно', 'passed'), 'failed': ('не пройдена', 'failed')}
    for item in c['pairs']:
        head = _t(f'Пара {item["pair"]}', f'Pair {item["pair"]}', lang)
        if item['target'] is not None:
            head += _t(f' · цель {item["target"] + 1}', f' · target {item["target"] + 1}', lang)
        if item['attempt'] is not None:
            head += _t(f' · попытка {item["attempt"]}', f' · attempt {item["attempt"]}', lang)
        scheme = _change(item['target_scheme_before'], item['target_scheme_after'], {}, lang)
        if scheme != '—':
            head += f' ({scheme})'
        head += ' · ' + _change(item['result_before'], item['result_after'], results, lang)
        for key, label in (('status', 'HTTP'), ('proxy_status', 'CONNECT')):
            if item[key + '_before'] != item[key + '_after']:
                head += f" · {label} " + _change(item[key + '_before'], item[key + '_after'], {}, lang)
        codes = _change(item['code_before'], item['code_after'], {}, lang)
        if codes != '—':
            head += f' [{codes}]'
        if item['total_ms_before'] is not None or item['total_ms_after'] is not None:
            head += (f' · {_ms_text(item["total_ms_before"], lang)} → {_ms_text(item["total_ms_after"], lang)}')
            if item['total_delta_ms'] is not None:
                head += f' ({_ms_text(item["total_delta_ms"], lang, signed=True)})'
        if not item['comparable']:
            head += _t(' · несопоставима', ' · not comparable', lang)
        lines.append(head)
        if item.get('integrity_before') != item.get('integrity_after'):
            labels = {**_INTEGRITY_NAMES, 'changed': ('Ответ отличается от эталона.', 'Response differs from reference.')}
            lines.append('  ' + _change(item['integrity_before'], item['integrity_after'], labels, lang))
        for number, stage in enumerate(item['stages'], 1):
            text = (f'  {number}. {_t(*_STAGE_NAMES[stage["stage"]], lang)}: '
                    f'{_change(stage["before"], stage["after"], _STATE_NAMES, lang)}')
            timing = []
            for key, ru, en in (('elapsed', 'к ', 'at '), ('duration', '', '')):
                old, new = stage[f'{key}_before_ms'], stage[f'{key}_after_ms']
                if old is None and new is None:
                    continue
                part = _t(ru, en, lang) + f'{_ms_text(old, lang)} → {_ms_text(new, lang)}'
                if stage[f'{key}_delta_ms'] is not None:
                    part += f', {_ms_text(stage[f"{key}_delta_ms"], lang, signed=True)}'
                timing.append(part)
            if timing:
                text += f' ({"; ".join(timing)})'
            lines.append(text)
    if c['pairs_shown'] < c['pairs_total']:
        lines.append(_t(f'Показаны первые {c["pairs_shown"]}; выберите пару через --attempt N.',
                        f'First {c["pairs_shown"]} shown; pick a pair with --attempt N.', lang))
    if 'evidence_comparison' in c:
        from . import check_evidence
        lines.append('')
        lines.append(check_evidence.render_comparison(c['evidence_comparison'], lang))
    return '\n'.join(lines)


def _html_comparison_stages(pair, trace, comparable, lang, details):
    from . import check_evidence as evidence
    columns = [('Этап', 'Stage'), ('Первая', 'First'), ('Вторая', 'Second'),
               ('От начала', 'Elapsed'), ('Длительность', 'Duration')]
    title = _t('Сравнение этапов', 'Stage comparison', lang)
    rows = [f'<table><caption>{title}</caption><thead><tr>']
    rows.extend(f'<th scope="col">{_t(*column, lang)}</th>' for column in columns)
    rows.append('</tr></thead><tbody>')
    for number, (stage, marks) in enumerate(zip(pair['stages'], trace['stages']), 1):
        name = _t(*_STAGE_NAMES[stage['stage']], lang)
        rows.append(f'<tr><th scope="row">{number}. {escape(name)}</th>')
        for side in ('before', 'after'):
            if stage[side] is None:
                rows.append('<td>—</td>')
                continue
            status = _t(*_STATE_NAMES[stage[side]], lang)
            basis = _t(*evidence._PROVENANCE_NAMES[marks[side + '_provenance']], lang)
            fields = [status, basis]
            timing = marks[side + '_timing_source']
            if (details and timing != 'none') or timing == 'attempt_total_only':
                fields.append(_t(*evidence._TIMING_SOURCE_NAMES[timing], lang))
            rows.append('<td>' + '<br>'.join(escape(field) for field in fields) + '</td>')
        for key in ('elapsed', 'duration'):
            old, new = stage[key + '_before_ms'], stage[key + '_after_ms']
            delta = stage[key + '_delta_ms']
            values = '—'
            if old is not None or new is not None:
                values = ' → '.join(f'<span class="time">{_ms_text(value, lang)}</span>' for value in (old, new))
            # An attempt total is not an independent stage measurement.
            if comparable and delta is not None and not marks['timing_source_changed']:
                values += f'<br><span class="time">Δ {_ms_text(delta, lang, signed=True)}</span>'
            rows.append(f'<td>{values}</td>')
        rows.append('</tr>')
    rows.append('</tbody></table>')
    return ''.join(rows)


def _html_pair_side(pair, trace, side, label, lang, details):
    from . import check_evidence as evidence
    if pair[side + '_index'] is None:
        return f'<p><strong>{label}</strong> · ' + _t('Нет записи об этой попытке', 'Attempt missing from report', lang) + '</p>'
    item = {key: pair[key + '_' + side] for key in ('kind', 'code', 'result', 'verdict', 'owner', 'status',
                                                    'proxy_status', 'target_scheme', 'total_ms')}
    item.update(target=None, index=pair[side + '_index'], code_recognized=True)
    facts = [_attempt_heading(item, None, lang)]
    if item['result'] == 'failed':
        reason = _special_reason(item, lang)
        if not reason and item['kind'] != 'other':
            reason = _text(item['kind'], item['owner'], item['verdict'], lang, help_code=item['code'])[0]
        if reason:
            facts.append(reason)
    basis = trace['integrity_basis_' + side]
    if basis is not None:
        names = evidence._REFERENCE_REASONS if basis in evidence._REFERENCE_REASONS else _INTEGRITY_NAMES
        facts.append(_t(*names[basis], lang))
    if details:
        facts.append(_t(*evidence._RESPONSE_ORIGIN_TEXT[trace['response_origin_' + side]], lang))
        info = trace.get('handshake_' + side)
        if info and info['provenance'] == 'recorded_mark' and item['code'] not in _TUNNEL_CODES:
            facts.append(evidence.handshake_text(info, lang))
    return f'<p><strong>{label}</strong> · ' + ' · '.join(escape(fact) for fact in facts) + '</p>'


def render_comparison_html(before, after, *, lang=None, attempt=None, include_evidence=False):
    """Printable comparison of two decoded reports. Render only sanitized projections."""
    lang = lang if lang in ('ru', 'en') else i18n.LANG
    c = compare(before, after, lang=lang, attempt=attempt, include_evidence=True)
    evidence = c['evidence_comparison']
    lines = _html_header(_t('Сравнение сохранённых проверок', 'Saved check comparison', lang), lang, comparison=True)
    labels = [('before', _t('Первая', 'First', lang)), ('after', _t('Вторая', 'Second', lang))]
    heading = (_t('Итог изменился', 'Result changed', lang) if c['verdict_changed']
               else _t('Итог не изменился', 'Result unchanged', lang))
    lines.append(f'<section><h2>{heading}</h2>')
    for side, label in labels:
        lines.append('<p><strong>' + escape(_side_line(label, c[side], lang)) + '</strong></p>')
        lines.append('<p>' + escape(c[side]['reason']) + '</p>')
        lines.extend('<p>' + escape(text) + '</p>' for text in _target_lines(c[side], lang))
        if include_evidence:
            lines.append('<p>' + escape(evidence['failure_separation'][side]['summary']) + '</p>')
    if c['comparable'] and c['duration_delta_ms'] is not None:
        lines.append('<p>' + _t('Изменение длительности ', 'Duration change ', lang)
                     + _ms_text(c['duration_delta_ms'], lang, signed=True) + '</p>')
    total, shown, changed = c['pairs_total'], c['pairs_shown'], c['pairs_changed']
    if 'recorded_replies' in c:
        summary = _t(f'Показано позиций {shown} из {total}. Разные результаты в {changed} позициях с двумя записями.',
                     f'Showing {shown} of {total} positions. Differing results at {changed} positions with both records.', lang)
    else:
        summary = _t(f'Всего пар {total}. Показано {shown}. Пар с изменениями помимо времени {changed}.',
                     f'Showing {shown} of {total} pairs. Pairs with changes other than timing: {changed}.', lang)
    lines.append('<p>' + summary + '</p>')
    if shown < total:
        lines.append('<p>' + _t('Чтобы увидеть другую позицию, укажите её номер через --attempt N.',
                                'Use --attempt N to display another position.', lang) + '</p>')
    mismatches = {m['where'] for m in c['mismatches']}
    if mismatches:
        lines.append('<p><strong>' + _t('Ограничения сравнения', 'Comparison limits', lang) + '</strong></p><ul>')
        lines.extend('<li>' + _t(*_MISMATCH_NAMES[key], lang) + '</li>' for key in MISMATCHES if key in mismatches)
        lines.append('</ul>')
    if total and 'recorded_replies' not in c:
        lines.append('<p>' + _t('Время указано для первой и второй проверок. Δ — вторая минус первая. '
                                'Прочерк означает отсутствие данных. Сравнение идёт по номерам целей и попыток.',
                                'Times are shown in first → second order. Δ is second minus first. A dash means no data. '
                                'Pairing uses target and attempt numbers.', lang) + '</p>')
    lines.append('</section>')
    common = not any(m['pair'] is None for m in c['mismatches'])
    if c.get('recorded_replies'):
        title = _t('Записанные ответы и тайм-ауты по всем целям', 'Recorded replies and timeouts across all targets', lang)
        lines.append(f'<section><h2>{title}</h2>')
        lines.append('<p>' + _t('Учитываются только отдельные записи. Для HTTP-ответов источник не подтверждён.',
                                'Counts use individual records only. HTTP response origin is unverified.', lang) + '</p>')
        lines.append('<table><thead><tr><th scope="col">' + _t('Наблюдение', 'Observation', lang) + '</th>')
        lines.extend(f'<th scope="col">{label}</th>' for _, label in labels)
        lines.append('</tr></thead><tbody>')
        for row in c['recorded_replies']:
            lines.append(f'<tr><th scope="row">{escape(_reply_label(row, lang))}</th>'
                         f'<td>{row["before"]}</td><td>{row["after"]}</td></tr>')
        lines.append('</tbody></table></section>')
    for pair, trace in zip(c['pairs'], evidence['stage_trace']['pairs']):
        number = pair['pair']
        heading = (_t(f'Позиция {number}', f'Position {number}', lang) if 'recorded_replies' in c
                   else _t(f'Пара {number}', f'Pair {number}', lang))
        if pair['target'] is not None:
            heading += _t(f' · цель {pair["target"] + 1}', f' · target {pair["target"] + 1}', lang)
        if pair['attempt'] is not None:
            heading += _t(f' · раунд {pair["attempt"]}', f' · round {pair["attempt"]}', lang)
        lines.append(f'<section><h2>{heading}</h2>')
        for side, label in labels:
            lines.append(_html_pair_side(pair, trace, side, label, lang, include_evidence))
        comparable = common and pair['comparable']
        if not comparable:
            lines.append('<p>' + _t('Сопоставимость не подтверждена. Разница времени не показана.',
                                    'Comparability is unconfirmed. Timing differences are withheld.', lang) + '</p>')
        elif pair['first_changed_stage']:
            stage = _t(*_STAGE_NAMES[pair['first_changed_stage']], lang)
            lines.append('<p>' + _t(f'Первое различие статусов на этапе «{stage}».',
                                    f'First status difference at “{stage}”.', lang) + '</p>')
        if comparable and pair['total_delta_ms'] is not None:
            lines.append('<p>' + _t('Изменение времени попытки ', 'Attempt time change ', lang)
                         + _ms_text(pair['total_delta_ms'], lang, signed=True) + '</p>')
        lines.append(_html_comparison_stages(pair, trace, comparable, lang, include_evidence))
        lines.append('</section>')
    lines.append(project_sign.footer(lang, link=False) + '</main></body></html>')
    return '\n'.join(lines)


_ERRORS = {
    'html_conflict': ('Для --html нужен новый файл без --json.',
                      'Use --html with a new file and without --json.'),
    'html_exists': ('Файл уже существует. Выберите новое имя.', 'The file already exists. Choose a new name.'),
    'html_unwritable': ('Не удалось записать HTML-отчёт.', 'Could not write the HTML report.'),
    'unreadable': ('Не удалось прочитать файл отчёта.', 'Could not read the report file.'),
    'too_large': ('Файл отчёта больше 8 МиБ.', 'The report file is larger than 8 MiB.'),
    'invalid_json': ('Файл отчёта не является корректным JSON в UTF-8.',
                     'The report file is not valid UTF-8 JSON.'),
    'not_single_check': ('В массиве должна быть ровно одна проверка.',
                         'The array must hold exactly one check.'),
    'unsupported_format': ('Это не отчёт одной проверки: нужна строка результата или PlanOutcome.',
                           'This is not a single-check report: expected a result row or a PlanOutcome.'),
    'invalid_samples': ('Поле samples должно быть списком.', 'The samples field must be a list.'),
    'invalid_sample': ('Каждая попытка должна быть объектом с логическим полем ok.',
                       'Each attempt must be an object with a boolean ok field.'),
    'invalid_target': ('Каждая цель должна быть объектом с логическим полем ok.',
                       'Each target must be an object with a boolean ok field.'),
    'invalid_verdict': ('Поле ok должно быть логическим.', 'The ok field must be a boolean.'),
    'attempt_out_of_range': ('Такой попытки нет в отчёте.', 'The report has no such attempt.'),
    'stdin_twice': ('Стандартный ввод можно указать только для одного отчёта.',
                    'Standard input can be used for only one report.'),
}


def error_message(code, lang=None):
    return _t(*_ERRORS.get(code, _ERRORS['unsupported_format']), lang)


def main(argv=None):
    i18n.utf8_output()
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.check_explanation',
        description=_t('Объяснить одну сохранённую проверку без сетевых обращений.',
                       'Explain one saved check without network access.', None))
    parser.add_argument('report', help=_t('JSON-файл отчёта или - для stdin', 'report JSON file or - for stdin', None))
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--html', metavar='FILE', help=_t(
        'сохранить печатный отчёт в новый HTML-файл без --json',
        'save a printable report to a new HTML file without --json', None))
    parser.add_argument('--lang', choices=('ru', 'en'))
    parser.add_argument('--attempt', type=int)
    parser.add_argument('--compare', metavar='PATH',
                        help=_t('второй сохранённый отчёт того же формата для сравнения',
                                'a second saved report of the same format to compare with', None))
    parser.add_argument('--evidence', action='store_true',
                        help=_t('добавить подробную диагностику доказательств, анонимности и стадий',
                                'include detailed evidence, anonymity and stage-mark diagnostics', None))
    args = parser.parse_args(argv)
    lang = args.lang or i18n.LANG
    schema, failed_input = (COMPARE_SCHEMA if args.compare is not None else SCHEMA), 'report'
    try:
        if args.html is not None and (args.json or args.html in ('', '-')):
            raise ReportFormatError('html_conflict')
        if args.compare == '-' and args.report == '-':
            failed_input = 'compare'
            raise ReportFormatError('stdin_twice')
        first = load_report(args.report)
        if args.compare is not None:
            failed_input = 'compare'
            second = load_report(args.compare)
            failed_input = None
        if args.html is not None:
            options = dict(lang=lang, attempt=args.attempt, include_evidence=args.evidence)
            document = (render_html(first, **options) if args.compare is None
                        else render_comparison_html(first, second, **options))
            _write_html(args.html, document)
            print(_t('HTML-отчёт сохранён.', 'HTML report saved.', lang))
            return 0
        if args.compare is None:
            result = explain(first, lang=lang, attempt=args.attempt, include_evidence=args.evidence)
        else:
            result = compare(first, second, lang=lang, attempt=args.attempt, include_evidence=args.evidence)
    except ReportFormatError as exc:
        message = error_message(exc.code, lang)
        if failed_input == 'compare':
            message = _t('Второй отчёт (--compare): ', 'Second report (--compare): ', lang) + message
        if args.json:
            body = {'schema': schema, 'version': VERSION, 'error': exc.code, 'message': message}
            if args.compare is not None and failed_input:
                body['input'] = failed_input
            print(json.dumps(body, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.compare is None:
        print(render(result, lang))
    else:
        print(render_comparison(result, lang))
    return 0


if __name__ == '__main__':
    sys.exit(main())
