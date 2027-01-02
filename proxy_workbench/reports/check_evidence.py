"""Detailed offline evidence report and synthetic calibration for check_explanation (roadmap N38).

This module extends :mod:`proxy_workbench.reports.check_explanation` only when explicitly
requested (``--evidence`` / ``include_evidence=True``) and provides a separate
in-memory synthetic calibration entry point (``calibrate()`` / ``python -m
proxy_workbench.check_evidence``).

Hard guarantees:
* Zero network sockets, zero external URLs, zero circumvention/masking advice.
* Closed vocabularies only: raw IPs, logins, passwords, URLs, raw headers,
  ``detail`` strings, digests, DNSBL names and unrecognized codes never leave
  this module.
* Never fabricates unrecorded stages, timestamps or durations.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
import ipaddress
import json
import sys

from proxy_workbench.base import diagnostics, i18n
from proxy_workbench.proxies.checks import probes

SCHEMA = 'proxy-workbench/check-evidence'
COMPARE_SCHEMA = 'proxy-workbench/check-evidence-comparison'
CALIBRATION_SCHEMA = 'proxy-workbench/check-evidence-calibration'
VERSION = 1

ANONYMITY_LEVELS = ('transparent', 'anonymous', 'elite', 'unknown')
IP_LEAK_SIGNALS = ('real_ip',)
PROXY_HEADER_SIGNALS = (
    'via', 'x-forwarded-for', 'x-forwarded', 'forwarded-for', 'forwarded',
    'x-real-ip', 'client-ip', 'x-client-ip', 'x-originating-ip', 'x-proxy-id',
    'proxy-connection', 'x-bluecoat-via',
)
JUDGE_DIAGNOSTIC_SIGNALS = (
    'empty_body', 'body_too_large', 'challenge_page',
    'no_baseline', 'judge_unverified', 'no_echo_address',
)
RECOGNIZED_SIGNALS = IP_LEAK_SIGNALS + PROXY_HEADER_SIGNALS + JUDGE_DIAGNOSTIC_SIGNALS
SIGNAL_CATEGORIES = ('ip_leak', 'proxy_header_marker', 'judge_diagnostic')

_IP_LEAK_SET = frozenset(IP_LEAK_SIGNALS)
_PROXY_HEADER_SET = frozenset(PROXY_HEADER_SIGNALS)
_JUDGE_DIAGNOSTIC_SET = frozenset(JUDGE_DIAGNOSTIC_SIGNALS)
_RECOGNIZED_SET = frozenset(RECOGNIZED_SIGNALS)

ANONYMITY_STATUSES = ('evaluated', 'not_recorded', 'corrupted')
ANONYMITY_BASES = (
    'not_measured',
    'corrupted_record',
    'client_ip_leaked',
    'proxy_headers_detected',
    'clean_judge_echo',
    'elite_without_echo_address',
    'judge_request_failed',
    'judge_challenge',
    'judge_unverified',
    'judge_invalid_echo',
    'unknown_without_reason',
    'unsubstantiated_level',
    'contradictory_evidence',
)

RESPONSE_ORIGINS = (
    'site_via_tls',
    'proxy',
    'proxy_or_site_plain_http',
    'unknown_scheme_response',
    'no_response',
)
JUDGE_RESPONSE_ORIGINS = (
    'not_recorded',
    'no_judge_response',
    'proxy',
    'unverified_judge_channel',
    'unknown',
)
STAGE_PROVENANCES = ('recorded_mark', 'protocol_order', 'unrecorded')
TIMING_SOURCES = (
    'stage_measured',
    'attempt_total_only',
    'collapsed_transport_mark',
    'shared_target_withheld',
    'none',
)
TRUSTED_MARKS = (
    'ok', 'status', 'proxy_status', 'socks5_rep', 'error_stage', 'error_code', 'outcome',
    'bytes', 'total_ms', 'connect_ms', 'handshake_ms', 'ttfb_ms',
    'transfer_ms', 'budget_limited', 'reference_status', 'reference', 'reference_length',
    'exact_length', 'target_scheme', 'row_error', 'reputation',
)
FAILURE_LAYERS = ('none', 'transport', 'service', 'local', 'mixed', 'undetermined')
FAILURE_ATTRIBUTIONS = (
    'none',
    'proxy_transport',
    'local_network',
    'transport_unknown',
    'service_verified_tls',
    'service_or_proxy_unverified',
    'local_policy',
    'unknown',
)

WARNING_CODES = (
    'no_network_control',
    'no_per_stage_timings',
    'collapsed_transport_timings',
    'shared_target_timings_withheld',
    'no_timings_recorded',
    'plain_http_origin_unverified',
    'target_scheme_missing',
    'proxy_scheme_missing',
    'unrecognized_error_code',
    'conflicting_attempt_markers',
    'no_attempts_recorded',
    'no_reference_integrity',
    'reference_integrity_unverified',
    'anonymity_not_measured',
    'anonymity_record_corrupted',
    'anonymity_unrecognized_signals',
    'anonymity_inconsistent',
    'anonymity_exit_address_missing',
    'judge_origin_unverified',
    'proxy_reason_not_stored',
    'wire_headers_not_stored',
    'legacy_row_fields_missing',
    'evidence_level_below_transfer',
    'dns_stage_unobservable',
    'attempts_truncated',
    'missing_attempt_details',
)

_TRANSPORT_ERROR_CODES = frozenset({
    'UNREACHABLE', 'TCP_TIMEOUT', 'CONNECT_TIMEOUT', 'DNS_ERROR', 'DNS_TIMEOUT',
    'HANDSHAKE_ERROR', 'HANDSHAKE_TIMEOUT', 'HANDSHAKE_PROTOCOL', 'TLS_ERROR',
    'TLS_CERT_INVALID', 'TLS_CERT_FORGED', 'TIMEOUT', 'READ_TIMEOUT', 'WHOLE_PROBE_TIMEOUT',
    'DEVICE_NETWORK_DOWN', 'LOCAL_NETWORK_UNAVAILABLE', 'E_PROBE_CONNECT',
    'ConnectError', 'ConnectTimeout', 'ReadTimeout', 'WriteTimeout', 'PoolTimeout',
    'ProxyError', 'SSLError', 'RemoteProtocolError', 'ReadError', 'WriteError',
    'CloseError', 'NetworkError', 'TransportError', 'ConnectionError', 'OSError',
})
_NON_TRANSFER_MODES = frozenset({'collect_only', 'tcp', 'handshake'})


def _ce():
    from . import check_explanation
    return check_explanation


def _t(ru, en, lang):
    if lang is None:
        return i18n.tr(ru, en)
    return ru if lang == 'ru' else en


def _signal_category(name):
    if name in _IP_LEAK_SET:
        return 'ip_leak'
    if name in _PROXY_HEADER_SET:
        return 'proxy_header_marker'
    return 'judge_diagnostic'


def _valid_ip(value):
    if not isinstance(value, str) or not value or len(value) > 45 or '%' in value:
        return False
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _add_warning(bucket, code):
    if code in WARNING_CODES:
        bucket.add(code)


def _ordered_warnings(bucket, lang):
    return [
        {
            'code': code,
            'severity': _WARNING_SEVERITIES[code],
            'message': _t(*_WARNING_MESSAGES[code], lang),
        }
        for code in WARNING_CODES if code in bucket
    ]


_WARNING_SEVERITIES = {
    'no_network_control': 'info',
    'no_per_stage_timings': 'info',
    'collapsed_transport_timings': 'info',
    'shared_target_timings_withheld': 'info',
    'no_timings_recorded': 'warning',
    'plain_http_origin_unverified': 'warning',
    'target_scheme_missing': 'warning',
    'proxy_scheme_missing': 'info',
    'unrecognized_error_code': 'warning',
    'conflicting_attempt_markers': 'warning',
    'no_attempts_recorded': 'warning',
    'no_reference_integrity': 'info',
    'reference_integrity_unverified': 'warning',
    'anonymity_not_measured': 'info',
    'anonymity_record_corrupted': 'warning',
    'anonymity_unrecognized_signals': 'warning',
    'anonymity_inconsistent': 'warning',
    'anonymity_exit_address_missing': 'warning',
    'judge_origin_unverified': 'info',
    'proxy_reason_not_stored': 'info',
    'wire_headers_not_stored': 'info',
    'legacy_row_fields_missing': 'info',
    'evidence_level_below_transfer': 'warning',
    'dns_stage_unobservable': 'info',
    'attempts_truncated': 'info',
    'missing_attempt_details': 'warning',
}

_WARNING_MESSAGES = {
    'no_network_control': (
        'В отчёте не записана контрольная проверка сети этого устройства.',
        'The report does not record a network control check for this device.',
    ),
    'no_per_stage_timings': (
        'Для попыток записано только общее время без разбивки по отдельным этапам.',
        'Only total attempt durations were recorded, without per-stage timings.',
    ),
    'collapsed_transport_timings': (
        'Встроенный транспорт записал одну отметку времени в connect, handshake и первый байт; раздельные этапы не показаны.',
        'The built-in transport stamped one moment into connect, handshake and first byte; separate stage timings are withheld.',
    ),
    'shared_target_timings_withheld': (
        'Временные метки цели не отнесены к отдельной попытке, так как к этой цели было несколько попыток.',
        'Per-target timings were withheld because multiple attempts shared the same target.',
    ),
    'no_timings_recorded': (
        'В отчёте нет ни одной валидной временной метки для попыток.',
        'The report contains no valid attempt timing measurements.',
    ),
    'plain_http_origin_unverified': (
        'Ответ получен по незашифрованному HTTP: без TLS нельзя доказать, сформировал ли его сайт или прокси.',
        'The response arrived over plain HTTP: without TLS it cannot be proven whether the site or the proxy produced it.',
    ),
    'target_scheme_missing': (
        'Схема целевого URL не распознана или отсутствует; наличие TLS-туннеля для попытки не подтверждено.',
        'The target URL scheme is missing or unrecognized; whether a TLS tunnel was used cannot be verified.',
    ),
    'proxy_scheme_missing': (
        'Схема прокси не распознана или отсутствует в отчёте.',
        'The proxy scheme is missing or unrecognized in the report.',
    ),
    'unrecognized_error_code': (
        'Обнаружен неизвестный или устаревший код ошибки: исходная строка подавлена и заменена на null.',
        'An unrecognized or legacy error value was found: the raw string was suppressed and replaced with null.',
    ),
    'conflicting_attempt_markers': (
        'В сохранённой попытке обнаружены противоречивые метки статуса, ошибки или эталона.',
        'Conflicting status, error or reference markers were found in a saved attempt.',
    ),
    'no_attempts_recorded': (
        'В отчёте не сохранено ни одной попытки HTTP-проверки.',
        'No HTTP check attempts are recorded in the report.',
    ),
    'no_reference_integrity': (
        'Ни в одной попытке не записана сверка тела ответа с эталоном.',
        'No reference integrity check was recorded for any attempt.',
    ),
    'reference_integrity_unverified': (
        'Сверка с эталоном для части попыток осталась неподтверждённой или опиралась только на длину.',
        'Reference integrity remained unverified or relied on length alone for some attempts.',
    ),
    'anonymity_not_measured': (
        'Оценка анонимности через эхо-проверку в этом отчёте не проводилась или не сохранена.',
        'An anonymity echo evaluation was not run or not saved in this report.',
    ),
    'anonymity_record_corrupted': (
        'Блок анонимности повреждён или содержит некорректные поля; сохранённый уровень не подтверждён.',
        'The anonymity record is corrupted or malformed; the stored level is not substantiated.',
    ),
    'anonymity_unrecognized_signals': (
        'Часть сохранённых сигналов анонимности не входит в закрытый список и была отброшена без вывода.',
        'Some stored anonymity signals are outside the closed allowlist and were dropped without echoing.',
    ),
    'anonymity_inconsistent': (
        'Сохранённый уровень анонимности противоречит сохранённым сигналам или ошибкам эхо-проверки.',
        'The stored anonymity level contradicts the recorded signals or judge error markers.',
    ),
    'anonymity_exit_address_missing': (
        'Для уровня elite не сохранён факт подтверждённого выходного адреса или флаг подтверждения.',
        'The elite verdict has no recorded exit address confirmation flag in the saved report.',
    ),
    'judge_origin_unverified': (
        'По сохранённому блоку анонимности нельзя подтвердить схему канала к judge и подлинность источника ответа.',
        'The saved anonymity record does not store the judge scheme or transport proof of the responder.',
    ),
    'proxy_reason_not_stored': (
        'Текст причины отказа прокси на CONNECT не сохраняется; причина внутри туннеля может быть на стороне прокси или цели.',
        'The proxy reason phrase on CONNECT refusal is not stored; the underlying cause may be the proxy or target.',
    ),
    'wire_headers_not_stored': (
        'Сырые HTTP-заголовки запроса и ответа не сохраняются в отчёте проверки.',
        'Raw HTTP request and response headers are not stored in the check report.',
    ),
    'legacy_row_fields_missing': (
        'В отчёте отсутствуют отдельные поля современного формата (режим, уровень доказательства, цели или outcome).',
        'Some modern row fields (mode, evidence level, probe targets or outcome) are missing in this report.',
    ),
    'evidence_level_below_transfer': (
        'Заявленный режим или уровень доказательства ниже полной передачи данных (transfer_ok).',
        'The recorded mode or evidence level is below full payload transfer (transfer_ok).',
    ),
    'dns_stage_unobservable': (
        'Разрешение имён не имеет отдельной отметки и осталось ненаблюдаемым за общей ошибкой соединения.',
        'Name resolution has no separate mark and remained unobservable behind a generic connect failure.',
    ),
    'missing_attempt_details': (
        'Для части попыток нет отдельных записей. Сводные статусы и время не перенесены в эти попытки.',
        'Some attempts lack individual records. Aggregate status and timing were not assigned to those attempts.',
    ),
    'attempts_truncated': (
        'В вывод трассировки включена только выбранная или ограниченная часть попыток отчёта.',
        'Only a selected or bounded subset of the report attempts is included in the trace output.',
    ),
}


# --- anonymity explanation ---------------------------------------------------

def _judge_error_classification(code):
    if code is None:
        return 'undetermined', 'unknown'
    if code in ('HTTP_407', 'AUTH_FAILED'):
        return 'transport', 'proxy'
    if code.startswith('HTTP_') or code == 'BODY_TOO_LARGE':
        return 'service', 'unverified_judge_channel'
    ce = _ce()
    if code in ce._BUDGET_CODES:
        return 'local', 'no_judge_response'
    mapped = diagnostics.classification(ce._HELP_ALIASES.get(code, code))[1]
    if code in _TRANSPORT_ERROR_CODES or mapped in _TRANSPORT_ERROR_CODES:
        return 'transport', 'no_judge_response'
    return 'undetermined', 'unknown'


def _anonymity_text(basis, level, signals, exit_ip_recorded, judge_code, judge_error, lang):
    header_list = ', '.join(s for s in signals if s in _PROXY_HEADER_SET)
    if basis == 'not_measured':
        return _t(
            'В отчёте нет сохранённой оценки анонимности.',
            'The report contains no saved anonymity assessment.',
            lang,
        )
    if basis == 'corrupted_record':
        return _t(
            'Блок anonymity повреждён или имеет недопустимый формат; уровень анонимности не подтверждён.',
            'The anonymity block is corrupted or malformed; the anonymity level is not confirmed.',
            lang,
        )
    if basis == 'client_ip_leaked':
        return _t(
            'Уровень transparent: в ответе judge зафиксирован сигнал утечки адреса устройства (real_ip).',
            'Level transparent: the judge echo recorded a client address leak signal (real_ip).',
            lang,
        )
    if basis == 'proxy_headers_detected':
        return _t(
            f'Уровень anonymous: утечка адреса устройства не зафиксирована, но обнаружены маркеры прокси-заголовков ({header_list}).',
            f'Level anonymous: no device address leak was recorded, but proxy header markers were detected ({header_list}).',
            lang,
        )
    if basis == 'clean_judge_echo':
        if exit_ip_recorded:
            return _t(
                'Уровень elite подтверждён чистым ответом judge: отсутствуют сигналы real_ip и маркеры прокси-заголовков, факт выходного адреса зафиксирован.',
                'Level elite is supported by a clean judge echo: no real_ip or proxy header markers were recorded and an exit address was recorded.',
                lang,
            )
        return _t(
            'Уровень elite имеет флаг подтверждения без сигналов утечки и прокси-заголовков, но выходной адрес отдельно не отмечен.',
            'Level elite carries a confirmation flag with no leak or proxy header markers, though no exit address was recorded.',
            lang,
        )
    if basis == 'elite_without_echo_address':
        return _t(
            'Уровень elite сохранён без сигналов утечки и без отметки подтверждённого выходного адреса (устаревший или неполный отчёт).',
            'Level elite is saved with no leak signals but lacks a confirmed exit address marker (legacy or incomplete record).',
            lang,
        )
    if basis == 'judge_challenge':
        return _t(
            'Уровень unknown: ответ judge похож на страницу проверки (challenge_page / JUDGE_CHALLENGE), поэтому анонимность не определена.',
            'Level unknown: the judge response matched a challenge page (challenge_page / JUDGE_CHALLENGE), so anonymity could not be determined.',
            lang,
        )
    if basis == 'judge_unverified':
        return _t(
            'Уровень unknown: базовая прямая проверка judge не подтверждена (no_baseline / judge_unverified).',
            'Level unknown: the direct judge baseline was not verified (no_baseline / judge_unverified).',
            lang,
        )
    if basis == 'judge_invalid_echo':
        return _t(
            'Уровень unknown: ответ judge не годится для вывода (пустое тело, превышение размера или нет выходного адреса).',
            'Level unknown: the judge echo is insufficient for a verdict (empty body, oversized reply or missing echo address).',
            lang,
        )
    if basis == 'judge_request_failed':
        marker = judge_error or judge_code
        if marker in ('HTTP_407', 'AUTH_FAILED'):
            return _t(
                'Уровень unknown: обращение к judge отклонил прокси на этапе авторизации/туннеля (407 / AUTH_FAILED).',
                'Level unknown: the judge request was rejected by the proxy at authentication/tunnel setup (407 / AUTH_FAILED).',
                lang,
            )
        if marker:
            return _t(
                f'Уровень unknown: запрос к judge завершился ошибкой [{marker}].',
                f'Level unknown: the judge request failed with [{marker}].',
                lang,
            )
        return _t(
            'Уровень unknown: запрос к judge завершился нераспознанной ошибкой.',
            'Level unknown: the judge request failed with an unrecognized error.',
            lang,
        )
    if basis == 'contradictory_evidence':
        return _t(
            f'Сохранённый уровень {level} противоречит записанным сигналам или коду ошибки judge.',
            f'The stored level {level} contradicts the recorded judge signals or error code.',
            lang,
        )
    if basis == 'unsubstantiated_level':
        return _t(
            f'Сохранённый уровень {level} не подкреплён ожидаемыми сигналами в закрытом списке.',
            f'The stored level {level} is not backed by the expected signals in the closed allowlist.',
            lang,
        )
    return _t(
        'Уровень unknown сохранён без кода ошибки и диагностических сигналов.',
        'Level unknown is recorded without an error code or diagnostic signals.',
        lang,
    )


def _analyze_anonymity(report, source, known, lang, warnings):
    ce = _ce()
    if source != 'result_row' or report.get('anonymity') is None:
        _add_warning(warnings, 'anonymity_not_measured')
        return {
            'status': 'not_recorded',
            'level': None,
            'basis': 'not_measured',
            'confirmed': False,
            'consistent': True,
            'response_origin': 'not_recorded',
            'judge_failure_layer': 'none',
            'signals': [],
            'signal_details': [],
            'unrecognized_signals_count': 0,
            'exit_ip_recorded': False,
            'judge_code': None,
            'judge_error': None,
            'judge_code_recognized': True,
            'checked_at': None,
            'ms': None,
            'explanation': _anonymity_text('not_measured', None, (), False, None, None, lang),
        }
    anon = report.get('anonymity')
    if not isinstance(anon, Mapping):
        _add_warning(warnings, 'anonymity_record_corrupted')
        return {
            'status': 'corrupted',
            'level': 'unknown',
            'basis': 'corrupted_record',
            'confirmed': False,
            'consistent': False,
            'response_origin': 'unknown',
            'judge_failure_layer': 'undetermined',
            'signals': [],
            'signal_details': [],
            'unrecognized_signals_count': 0,
            'exit_ip_recorded': False,
            'judge_code': None,
            'judge_error': None,
            'judge_code_recognized': True,
            'checked_at': None,
            'ms': None,
            'explanation': _anonymity_text('corrupted_record', 'unknown', (), False, None, None, lang),
        }

    _add_warning(warnings, 'wire_headers_not_stored')
    corrupted = False
    raw_level = anon.get('level')
    level = raw_level if isinstance(raw_level, str) and raw_level in ANONYMITY_LEVELS else None
    if level is None:
        corrupted = True
        level = 'unknown'

    raw_signals = anon.get('signals', ())
    recognized_set = set()
    unrecognized_count = 0
    if not isinstance(raw_signals, (list, tuple)) or ('signals' not in anon and level != 'unknown'):
        corrupted = True
        raw_signals = ()
    for item in raw_signals:
        if isinstance(item, str) and item in _RECOGNIZED_SET:
            recognized_set.add(item)
        else:
            unrecognized_count += 1
    if unrecognized_count:
        _add_warning(warnings, 'anonymity_unrecognized_signals')

    signals = [name for name in RECOGNIZED_SIGNALS if name in recognized_set]
    signal_details = [{'signal': name, 'category': _signal_category(name)} for name in signals]

    exit_ip_recorded = False
    if 'exit_ip' in anon and anon['exit_ip'] not in (None, ''):
        if _valid_ip(anon['exit_ip']):
            exit_ip_recorded = True
        else:
            corrupted = True

    confirmed_flag = anon.get('confirmed')
    if 'confirmed' in anon and confirmed_flag is not None and type(confirmed_flag) is not bool:
        corrupted = True
        confirmed_flag = None

    raw_code = anon.get('code')
    raw_error = anon.get('error')
    judge_code = ce._safe_code(raw_code, known)
    judge_error = ce._safe_code(raw_error, known)
    judge_code_recognized = True
    if (raw_code is not None and raw_code != '' and judge_code is None) or (
            raw_error is not None and raw_error != '' and judge_error is None):
        judge_code_recognized = False
        _add_warning(warnings, 'unrecognized_error_code')
    has_raw_error = raw_error not in (None, '')
    has_raw_code = raw_code not in (None, '')

    checked_at = ce._timestamp(anon.get('checked_at'))
    ms = ce._ms(anon.get('ms'))

    has_ip_leak = any(s in _IP_LEAK_SET for s in signals)
    has_proxy_headers = any(s in _PROXY_HEADER_SET for s in signals)
    has_diag = any(s in _JUDGE_DIAGNOSTIC_SET for s in signals)

    if corrupted:
        _add_warning(warnings, 'anonymity_record_corrupted')
        return {
            'status': 'corrupted',
            'level': 'unknown',
            'basis': 'corrupted_record',
            'confirmed': False,
            'consistent': False,
            'response_origin': 'unknown',
            'judge_failure_layer': 'undetermined',
            'signals': signals,
            'signal_details': signal_details,
            'unrecognized_signals_count': unrecognized_count,
            'exit_ip_recorded': exit_ip_recorded,
            'judge_code': judge_code,
            'judge_error': judge_error,
            'judge_code_recognized': judge_code_recognized,
            'checked_at': checked_at,
            'ms': ms,
            'explanation': _anonymity_text('corrupted_record', 'unknown', signals, exit_ip_recorded,
                                           judge_code, judge_error, lang),
        }

    confirmed = False
    consistent = True
    response_origin = 'unverified_judge_channel'
    failure_layer = 'none'

    if (level != 'unknown' and (confirmed_flag is False or unrecognized_count)
            or level == 'unknown' and confirmed_flag is True):
        basis, consistent = 'contradictory_evidence', False
        failure_layer = 'undetermined'
        _add_warning(warnings, 'anonymity_inconsistent')
        _add_warning(warnings, 'judge_origin_unverified')
    elif level == 'transparent':
        if has_raw_error or has_raw_code or has_diag:
            basis, consistent = 'contradictory_evidence', False
            _add_warning(warnings, 'anonymity_inconsistent')
        elif not has_ip_leak:
            basis, consistent = 'unsubstantiated_level', False
            _add_warning(warnings, 'anonymity_inconsistent')
        else:
            basis, confirmed = 'client_ip_leaked', True
        _add_warning(warnings, 'judge_origin_unverified')
    elif level == 'anonymous':
        if has_raw_error or has_raw_code or has_ip_leak or has_diag:
            basis, consistent = 'contradictory_evidence', False
            _add_warning(warnings, 'anonymity_inconsistent')
        elif not has_proxy_headers:
            basis, consistent = 'unsubstantiated_level', False
            _add_warning(warnings, 'anonymity_inconsistent')
        else:
            basis, confirmed = 'proxy_headers_detected', True
        _add_warning(warnings, 'judge_origin_unverified')
    elif level == 'elite':
        if has_raw_error or has_raw_code or has_ip_leak or has_proxy_headers or has_diag:
            basis, consistent = 'contradictory_evidence', False
            _add_warning(warnings, 'anonymity_inconsistent')
        elif exit_ip_recorded or confirmed_flag is True:
            basis, confirmed = 'clean_judge_echo', True
        else:
            basis, confirmed = 'elite_without_echo_address', False
            _add_warning(warnings, 'anonymity_exit_address_missing')
        _add_warning(warnings, 'judge_origin_unverified')
    else:  # level == 'unknown'
        if has_ip_leak or has_proxy_headers:
            basis, consistent = 'contradictory_evidence', False
            failure_layer = 'undetermined'
            _add_warning(warnings, 'anonymity_inconsistent')
            _add_warning(warnings, 'judge_origin_unverified')
        elif has_raw_error:
            basis = 'judge_request_failed'
            failure_layer, response_origin = _judge_error_classification(judge_error)
            if response_origin == 'unverified_judge_channel':
                _add_warning(warnings, 'judge_origin_unverified')
        elif judge_code == 'JUDGE_CHALLENGE' or 'challenge_page' in signals:
            basis = 'judge_challenge'
            failure_layer, response_origin = 'service', 'unverified_judge_channel'
            _add_warning(warnings, 'judge_origin_unverified')
        elif judge_code == 'JUDGE_UNVERIFIED' or 'no_baseline' in signals or 'judge_unverified' in signals:
            basis = 'judge_unverified'
            failure_layer, response_origin = 'undetermined', 'unverified_judge_channel'
            _add_warning(warnings, 'judge_origin_unverified')
        elif judge_code == 'JUDGE_INVALID' or any(
                s in signals for s in ('empty_body', 'body_too_large', 'no_echo_address')):
            basis = 'judge_invalid_echo'
            failure_layer, response_origin = 'service', 'unverified_judge_channel'
            _add_warning(warnings, 'judge_origin_unverified')
        elif has_raw_code:
            basis = 'judge_request_failed'
            failure_layer, response_origin = _judge_error_classification(judge_code)
            if response_origin == 'unverified_judge_channel':
                _add_warning(warnings, 'judge_origin_unverified')
        else:
            basis = 'unknown_without_reason'
            failure_layer, response_origin = 'undetermined', 'unknown'

    return {
        'status': 'evaluated',
        'level': level,
        'basis': basis,
        'confirmed': confirmed,
        'consistent': consistent,
        'response_origin': response_origin,
        'judge_failure_layer': failure_layer,
        'signals': signals,
        'signal_details': signal_details,
        'unrecognized_signals_count': unrecognized_count,
        'exit_ip_recorded': exit_ip_recorded,
        'judge_code': judge_code,
        'judge_error': judge_error,
        'judge_code_recognized': judge_code_recognized,
        'checked_at': checked_at,
        'ms': ms,
        'explanation': _anonymity_text(basis, level, signals, exit_ip_recorded,
                                       judge_code, judge_error, lang),
    }


# --- stage provenance, response origin & failure separation ------------------

_RESPONSE_ORIGIN_TEXT = {
    'site_via_tls': (
        'Сайт (ответ получен внутри проверенного TLS-туннеля)',
        'The site (response received inside a verified TLS tunnel)',
    ),
    'proxy': (
        'Прокси (ответ сформирован прокси на этапе CONNECT или входа)',
        'The proxy (response generated by the proxy during CONNECT or authentication)',
    ),
    'proxy_or_site_plain_http': (
        'Прокси или сайт (незашифрованный HTTP без TLS-туннеля)',
        'The proxy or the site (plain HTTP without a TLS tunnel)',
    ),
    'unknown_scheme_response': (
        'Нельзя однозначно определить источник ответа',
        'The response origin cannot be determined',
    ),
    'no_response': (
        'HTTP-ответ на запрос к цели не записан',
        'No HTTP response to the target request was recorded',
    ),
}

_ATTRIBUTION_TEXT = {
    'none': ('Ошибок нет', 'No failure'),
    'proxy_transport': (
        'Транспорт прокси (TCP, авторизация, рукопожатие или отказ CONNECT)',
        'Proxy transport (TCP, authentication, handshake or CONNECT refusal)',
    ),
    'local_network': (
        'Локальная сеть или DNS этого устройства',
        'Local device network or DNS resolution',
    ),
    'transport_unknown': (
        'Транспортная ошибка на неуточнённом участке (TLS, таймаут, обрыв или отказ туннеля)',
        'Transport failure at an unlocalized hop (TLS, timeout, cut transfer or tunnel refusal)',
    ),
    'service_verified_tls': (
        'Целевой сервис (подтверждено ответом внутри TLS-туннеля)',
        'Target service (confirmed by a response inside a TLS tunnel)',
    ),
    'service_or_proxy_unverified': (
        'Сервис или прокси (ответ без TLS либо задержка)',
        'Service or proxy (plain-HTTP/unverified response or latency rule)',
    ),
    'local_policy': (
        'Локальные лимиты или отбор (бюджет запуска или репутация)',
        'Local limits or screening (run budget or reputation filter)',
    ),
    'unknown': (
        'Причина и сторона отказа не подтверждены сохранёнными метками',
        'Failure layer and attribution cannot be established from saved marks',
    ),
}


def _response_origin(entry):
    if ((entry['proxy_status'] is not None and not _ce()._accepted_connect(entry['proxy_status']))
            or (entry['kind'] == 'proxy_auth' and entry['status'] == 407)):
        return 'proxy'
    if entry['status'] is not None:
        if entry['target_scheme'] == 'https':
            return 'site_via_tls'
        if entry['target_scheme'] == 'http':
            return 'proxy_or_site_plain_http'
        return 'unknown_scheme_response'
    return 'no_response'


def _attempt_domain(entry):
    kind = entry['kind']
    owner = entry['owner']
    scheme = entry['target_scheme']
    if kind == 'passed':
        return 'none', 'none'
    if kind in ('proxy_auth', 'tcp', 'handshake'):
        return 'transport', 'proxy_transport'
    if kind == 'proxy_rejected':
        return 'transport', ('proxy_transport' if owner == 'proxy' else 'transport_unknown')
    if kind in ('dns', 'device_network'):
        return 'transport', 'local_network'
    if kind in ('tls', 'protocol', 'timeout', 'incomplete'):
        return 'transport', 'transport_unknown'
    if kind == 'rate_limit' and entry['proxy_status'] == 429:
        return 'transport', 'proxy_transport'
    if kind in ('rate_limit', 'target_unavailable', 'blocked', 'size_rule', 'format', 'http_status'):
        # An accepted CONNECT is not the service's HTTP status.
        if entry['status'] is None:
            return 'undetermined', 'unknown'
        return 'service', ('service_verified_tls' if scheme == 'https' else 'service_or_proxy_unverified')
    if kind == 'latency':
        return 'service', 'service_or_proxy_unverified'
    if kind in ('budget', 'reputation'):
        return 'local', 'local_policy'
    return 'undetermined', 'unknown'


def _raw_entries(report, source):
    ce = _ce()
    if source in ('plan_outcome', 'direct_test'):
        yield from ce._plan_inputs(report, direct=source == 'direct_test')
    else:
        for sample, details, single in ce._row_inputs(report):
            yield sample, details, single, ce._target_timings(details, ce._ms(sample.get('ms')), single)


def _stage_marks_and_provenance(stage_entry, raw, entry, timings, distinct, shared_withheld):
    ce = _ce()
    name = stage_entry['stage']
    status = stage_entry['status']
    has_elapsed = stage_entry['elapsed_ms'] is not None
    has_duration = stage_entry['duration_ms'] is not None
    status_code = ce._status(raw.get('status'))
    proxy_status = entry['proxy_status']
    raw_stage = raw.get('error_stage') if isinstance(raw.get('error_stage'), str) and raw.get('error_stage') else None
    has_code = entry['code'] is not None and bool(raw.get('error') or raw.get('error_code'))
    has_outcome = isinstance(raw.get('outcome'), str) and bool(raw.get('outcome'))
    bytes_val = ce._count(raw.get('bytes'))
    has_bytes = bytes_val is not None
    collapsed = (
        timings.get('ttfb_ms') is not None
        and timings.get('connect_ms') is not None
        and timings.get('handshake_ms') is not None
        and not distinct
    )

    if has_duration:
        timing_source = 'stage_measured'
    elif has_elapsed:
        if name == 'response' and timings.get('ttfb_ms') is not None and stage_entry['elapsed_ms'] == timings['ttfb_ms']:
            timing_source = 'stage_measured'
        else:
            timing_source = 'attempt_total_only'
    elif status in ('skipped', 'not_reached', 'unknown'):
        timing_source = 'none'
    elif shared_withheld and name in ('connect', 'handshake', 'response', 'transfer'):
        timing_source = 'shared_target_withheld'
    elif collapsed and name in ('connect', 'handshake'):
        timing_source = 'collapsed_transport_mark'
    else:
        timing_source = 'none'

    marks = []
    if status == 'unknown':
        provenance = 'unrecorded'
    elif status == 'skipped':
        if name == 'tls' and entry['target_scheme'] == 'http':
            provenance = 'recorded_mark'
            marks.append('target_scheme')
        else:
            provenance = 'protocol_order'
    elif status == 'not_reached':
        provenance = 'protocol_order'
    elif status in ('failed', 'stopped'):
        if name == 'dns':
            if raw_stage == 'dns':
                marks.append('error_stage')
            if has_code:
                marks.append('error_code')
        elif name == 'connect':
            if raw_stage in ('tcp', 'device_network'):
                marks.append('error_stage')
            if has_code:
                marks.append('error_code')
            if timing_source == 'stage_measured':
                marks.append('connect_ms')
        elif name == 'handshake':
            if proxy_status is not None:
                marks.append('proxy_status')
            if 'socks5_rep' in raw:
                marks.append('socks5_rep')
            if raw_stage in ('handshake', 'auth'):
                marks.append('error_stage')
            if has_code:
                marks.append('error_code')
            if has_outcome and raw.get('outcome') in ('proxy_auth', 'proxy_rejected'):
                marks.append('outcome')
            if timing_source == 'stage_measured':
                marks.append('handshake_ms')
        elif name == 'tls':
            if raw_stage == 'tls':
                marks.append('error_stage')
            if has_code:
                marks.append('error_code')
        elif name == 'response':
            if status_code is not None:
                marks.append('status')
            if raw_stage in ('target', 'rate_limit'):
                marks.append('error_stage')
            if has_code:
                marks.append('error_code')
            if has_outcome:
                marks.append('outcome')
            if timing_source == 'stage_measured':
                marks.append('ttfb_ms')
        elif name == 'transfer':
            if raw.get('budget_limited') is True:
                marks.append('budget_limited')
            if status_code is not None and entry['kind'] == 'incomplete':
                marks.append('status')
            if has_bytes:
                marks.append('bytes')
            if has_code:
                marks.append('error_code')
            if has_outcome:
                marks.append('outcome')
            if timing_source == 'stage_measured':
                marks.append('transfer_ms')
        elif name == 'checks':
            if raw.get('ok') is False:
                marks.append('ok')
            if raw_stage in ('assertion', 'assert', 'target'):
                marks.append('error_stage')
            if has_code:
                marks.append('error_code')
            if has_outcome:
                marks.append('outcome')
            for ref_key in ('reference_status', 'reference', 'reference_length', 'exact_length'):
                if ref_key in raw:
                    marks.append(ref_key)
        if timing_source == 'attempt_total_only' and timings.get('total_ms') is not None:
            marks.append('total_ms')
        provenance = 'recorded_mark' if marks else 'protocol_order'
    else:  # status == 'passed'
        if name == 'connect' and timing_source == 'stage_measured':
            marks.append('connect_ms')
        elif name == 'handshake':
            if ce._accepted_connect(proxy_status):
                marks.append('proxy_status')
            if timing_source == 'stage_measured':
                marks.append('handshake_ms')
        elif name == 'response':
            if status_code is not None:
                marks.append('status')
            if timing_source == 'stage_measured':
                marks.append('ttfb_ms')
        elif name == 'transfer':
            if timing_source == 'stage_measured':
                marks.append('transfer_ms')
            if has_bytes:
                marks.append('bytes')
        elif name == 'checks':
            if raw.get('ok') is True:
                marks.append('ok')
            for ref_key in ('reference_status', 'reference', 'reference_length', 'exact_length'):
                if ref_key in raw:
                    marks.append(ref_key)
            if timing_source == 'attempt_total_only' and timings.get('total_ms') is not None:
                marks.append('total_ms')
        provenance = 'recorded_mark' if marks else 'protocol_order'

    # Keep only canonical TRUSTED_MARKS order and deduplicate.
    mark_set = set(marks)
    ordered_marks = [m for m in TRUSTED_MARKS if m in mark_set]
    return {
        'stage': name,
        'status': status,
        'provenance': provenance,
        'marks': ordered_marks,
        'timing_source': timing_source,
        'elapsed_ms': stage_entry['elapsed_ms'],
        'duration_ms': stage_entry['duration_ms'],
    }


_REFERENCE_REASONS = {
    'length_and_sha256': ('Длина и SHA-256 декодированного ответа совпали с эталоном.',
                          'The decoded response matched the reference in both length and SHA-256.'),
    'length_or_sha256': ('Отличается длина ответа или SHA-256. Отдельных результатов сверки нет.',
                         'The length or SHA-256 differed. The report does not distinguish which.'),
    'conflict': ('Метки попытки противоречат друг другу или повреждены. Результат сверки неизвестен.',
                 'The attempt markers conflict or are invalid. The comparison result is unknown.'),
    'read_failed': ('Ошибка чтения помешала сверке. Отличие тела ответа не установлено.',
                    'A read error prevented verification. No body difference was established.'),
    'decode_failed': ('Не удалось декодировать тело ответа. Сравнить его с эталоном не удалось.',
                      'The body could not be decoded for comparison with the reference.'),
    'no_usable_response': ('Сверка пропущена. Нет пригодного для сравнения ответа сервиса.',
                           'Comparison skipped. No usable service response was available.'),
    'budget': ('Лимит запуска прервал передачу. Сверка с эталоном не завершена.',
               'The run limit interrupted the transfer before comparison could finish.'),
    'unverified': ('Результат сверки не подтверждён. Точная причина не записана.',
                   'The comparison is unverified. The specific reason was not recorded.'),
}


def _reference_evidence(raw, entry, conflict, lang):
    """Explain only the selected attempt's comparison, independently of HTTP admission."""
    ce = _ce()
    result = entry.get('integrity')
    if 'reference_status' in raw:
        result = raw['reference_status']
    if result is None and 'reference_status' not in raw:
        return {'integrity': None}
    if conflict:
        result, basis = 'unverified', 'conflict'
    elif result == 'unverified':
        if entry['kind'] == 'incomplete' and ce._decode_failed(raw):
            basis = 'decode_failed'
        elif entry['kind'] == 'incomplete' and entry['code'] == 'ReadError':
            basis = 'read_failed'
        elif entry['kind'] == 'budget' and raw.get('budget_limited') is True:
            basis = 'budget'
        elif entry['kind'] in ('target_unavailable', 'rate_limit', 'proxy_auth', 'proxy_rejected',
                               'blocked', 'dns', 'device_network', 'tcp', 'tls', 'timeout', 'http_status'):
            basis = 'no_usable_response'
        else:
            basis = 'unverified'
    elif 'reference_status' in raw:
        basis = 'length_and_sha256' if result == 'matched' else 'length_or_sha256'
    else:
        basis = result
    names = _REFERENCE_REASONS if basis in _REFERENCE_REASONS else ce._INTEGRITY_NAMES
    reason = _t(*names[basis], lang)
    if result in ('longer', 'shorter') and 'reference_length' in raw:
        reason += _t(' Сверка SHA-256 не подтверждена.', ' SHA-256 was not verified.', lang)
    if result in ('longer', 'shorter', 'hash_mismatch', 'changed'):
        reason += _t(' По этому отличию нельзя установить причину или виновника.',
                     ' This difference alone cannot establish the cause or who was responsible.', lang)
    return {'integrity': result, 'integrity_basis': basis, 'integrity_reason': reason}


# Static field definitions are deliberately separate from observations.
_PROTOCOL_REFERENCE = {
    'socks5': (
        ('Выбор метода. VER 0x05 обозначает SOCKS5. METHOD 0x00 — без авторизации, '
         '0x02 — логин и пароль, 0xFF — нет подходящего метода.',
         'Method selection. VER 0x05 means SOCKS5. METHOD 0x00 means no authentication, '
         '0x02 means username and password, 0xFF means no acceptable method.'),
        ('При METHOD 0x02 ответ авторизации содержит VER 0x01 и STATUS. Ноль означает успех.',
         'With METHOD 0x02 the authentication reply contains VER 0x01 and STATUS. Zero indicates success.'),
        ('В запросе CMD 0x01 означает CONNECT. Во втором байте ответа REP 0x00 означает успех, '
         'ненулевой REP — отказ. ATYP задаёт тип адреса.',
         'CMD 0x01 requests CONNECT. In the reply the second byte is REP. Zero indicates success, '
         'a nonzero value indicates failure. ATYP identifies the address type.'),
    ),
    'http_connect': (
        ('HTTP CONNECT запрашивает туннель. Ответ прокси 2xx открывает туннель, 407 требует авторизации. '
         'Последующий статус сайта относится к другому запросу.',
         'HTTP CONNECT requests a tunnel. A 2xx proxy reply opens it, 407 requests proxy authentication. '
         'A later site status belongs to a separate request.'),
    ),
}


def _handshake(entry, proxy_scheme, conflict, lang):
    """Interpret one attempt's normalized fields, never free-form messages or packets."""
    ce = _ce()
    socks = proxy_scheme in ('socks5', 'socks5h')
    status, code = entry['proxy_status'], entry['code']
    if not socks and not (proxy_scheme in ('http', 'https') and (
            entry['target_scheme'] == 'https' or status is not None or code == 'CONNECT_REFUSED')):
        return None
    state = next(s['status'] for s in entry['stages'] if s['stage'] == 'handshake')
    protocol = 'socks5' if socks else 'http_connect'
    missing = ['VER', 'METHOD', 'STATUS', 'REP', 'ATYP'] if socks else ['proxy_status']
    result = dict(protocol=protocol, provenance='unrecorded', step='unknown',
                  reply_byte=None, proxy_status=None, unrecorded_fields=missing)
    if conflict:
        reason = _t('Метки противоречат друг другу. Ход рукопожатия неизвестен.',
                    'Conflicting markers leave the handshake unknown.', lang)
    elif state == 'not_reached':
        result.update(step='not_reached', provenance='protocol_order')
        reason = _t('Проверка остановилась до рукопожатия.', 'The check stopped before negotiation.', lang)
    elif not socks and status is not None and 200 <= status <= 599:
        result.update(step='connect_reply', provenance='recorded_mark', proxy_status=status, unrecorded_fields=[])
        reason = _t(f'Прокси ответил HTTP {status} на CONNECT.', f'The proxy replied HTTP {status} to CONNECT.', lang)
        reason += _t(' Туннель открыт.', ' The tunnel opened.', lang) if status < 300 else _t(
            ' Туннель не открыт.', ' The tunnel did not open.', lang)
    elif state == 'failed' and code in ce._TUNNEL_CODES:
        result.update(step='negotiation', provenance='recorded_mark')
        if code in ce._SOCKS_REPLIES:
            result.update(step='connect_reply', reply_byte=int(code[-1]))
            missing.remove('REP')
        elif code == 'SOCKS5_AUTH':
            result['step'] = 'method_or_auth'
        elif code in ('SOCKS5_BAD_REPLY', 'CONNECT_REFUSED'):
            result['step'] = 'connect_reply'
        reason = ce._special_reason(entry, lang)
    elif socks and state == 'failed' and code == 'AUTH_FAILED' and entry['status'] is None:
        result.update(step='authentication', provenance='recorded_mark')
        reason = _t('Сохранён отказ авторизации SOCKS5. Точный байт ответа не записан.',
                    'A SOCKS5 authentication rejection was recorded. The reply byte was not saved.', lang)
    elif state == 'failed' and entry['kind'] in ('handshake', 'proxy_auth', 'protocol'):
        result.update(step='negotiation', provenance='recorded_mark')
        reason = _t('Сбой отнесён к рукопожатию. Отдельный ответ прокси не подтверждён.',
                    'Negotiation failed. No separate proxy reply is confirmed.', lang)
    elif state == 'passed' and (entry['status'] is not None or entry['kind'] == 'tls'):
        result.update(step='tunnel_inferred', provenance='protocol_order')
        reason = _t('Открытие туннеля следует из следующего этапа. Отдельный ответ прокси не записан.',
                    'The next stage implies a tunnel was established. No separate proxy reply was recorded.', lang)
    else:
        reason = _t('Нельзя подтвердить ход рукопожатия.', 'Handshake progress cannot be confirmed.', lang)
    result['explanation'] = reason
    return result


def handshake_text(info, lang):
    name = 'SOCKS5' if info['protocol'] == 'socks5' else 'HTTP CONNECT'
    text = f"{name} · {_t(*_PROVENANCE_NAMES[info['provenance']], lang)}. {info['explanation']}"
    if info['unrecorded_fields']:
        text += _t(' Нет данных о полях ', ' No recorded value for ', lang) + ', '.join(info['unrecorded_fields']) + '.'
    return text


def _protocol_reference(shown, lang):
    protocols = {item['handshake']['protocol'] for item in shown if item.get('handshake')}
    return [dict(protocol=key, reference_only=True,
                 title=_t('Справка по протоколу. Не данные проверки.', 'Protocol reference only. No captured data.', lang),
                 fields=[_t(*text, lang) for text in fields])
            for key, fields in _PROTOCOL_REFERENCE.items() if key in protocols]


def _trace_attempts(report, source, entries, warnings, lang):
    ce = _ce()
    raw_items = _raw_entries(report, source)
    proxy_scheme = ce._scheme(report.get('proxy' if source == 'result_row' else 'endpoint'), ce._PROXY_SCHEMES)
    traced = []
    any_timing = False
    any_per_stage = False
    any_http_response = False

    for entry, (raw, target_meta, single, timings) in zip(entries, raw_items):
        origin = _response_origin(entry)
        layer, attribution = _attempt_domain(entry)
        if origin != 'no_response' or ce._accepted_connect(entry['proxy_status']):
            any_http_response = True
        if origin == 'proxy_or_site_plain_http':
            _add_warning(warnings, 'plain_http_origin_unverified')
        if entry['target_scheme'] is None:
            _add_warning(warnings, 'target_scheme_missing')
        if not entry['code_recognized']:
            _add_warning(warnings, 'unrecognized_error_code')
        if timings.get('invalid_timing'):
            _add_warning(warnings, 'conflicting_attempt_markers')
        conflict = ce._has_conflicting_markers(raw, entry, proxy_scheme)
        if conflict:
            _add_warning(warnings, 'conflicting_attempt_markers')
            layer, attribution, origin = 'undetermined', 'unknown', 'unknown_scheme_response'
        if entry['kind'] == 'proxy_rejected':
            _add_warning(warnings, 'proxy_reason_not_stored')
        if entry['stages'][0]['status'] == 'unknown':
            _add_warning(warnings, 'dns_stage_unobservable')

        shared_withheld = False
        if not single and isinstance(target_meta, Mapping):
            if source in ('plan_outcome', 'direct_test') or any(ce._ms(target_meta.get(k)) is not None for k in (
                    'ttfb_ms', 'transfer_ms', 'connect_ms', 'handshake_ms')):
                shared_withheld = True
                _add_warning(warnings, 'shared_target_timings_withheld')

        ttfb = timings.get('ttfb_ms')
        conn = timings.get('connect_ms')
        hs = timings.get('handshake_ms')
        distinct = ttfb is not None and conn is not None and hs is not None and conn <= hs < ttfb
        if ttfb is not None and conn is not None and hs is not None and not distinct:
            _add_warning(warnings, 'collapsed_transport_timings')

        if source == 'result_row' and (
                not isinstance(raw.get('outcome'), str) or not raw.get('outcome')
                or type(raw.get('target')) is not int or type(raw.get('attempt')) is not int):
            _add_warning(warnings, 'legacy_row_fields_missing')

        stages = [
            _stage_marks_and_provenance(stage_entry, raw, entry, timings, distinct, shared_withheld)
            for stage_entry in entry['stages']
        ]
        per_stage_measured = any(s['timing_source'] == 'stage_measured' for s in stages)
        # A total can be present without a known stage to assign it to.
        if entry['total_ms'] is not None or per_stage_measured:
            any_timing = True
        if per_stage_measured:
            any_per_stage = True

        traced.append({
            'index': entry['index'],
            'target': entry['target'],
            'attempt': entry['attempt'],
            'target_scheme': entry['target_scheme'],
            'result': entry['result'],
            'kind': entry['kind'],
            'verdict': entry['verdict'],
            'owner': entry['owner'],
            'response_origin': origin,
            'handshake': _handshake(entry, proxy_scheme, conflict, lang),
            'failure_layer': layer,
            'failure_attribution': attribution,
            **_reference_evidence(raw, entry, conflict, lang),
            'per_stage_timing': per_stage_measured,
            'stages': stages,
        })

    if entries:
        if not any_timing:
            _add_warning(warnings, 'no_timings_recorded')
        elif not any_per_stage:
            _add_warning(warnings, 'no_per_stage_timings')
        if any_http_response:
            _add_warning(warnings, 'wire_headers_not_stored')
        integrities = [e['integrity'] for e in traced if e['integrity'] is not None]
        if not integrities:
            _add_warning(warnings, 'no_reference_integrity')
        elif any(val in ('unverified', 'length_matched') for val in integrities):
            _add_warning(warnings, 'reference_integrity_unverified')

    return traced


def _pre_attempt_trace(explanation, report, warnings):
    ce = _ce()
    stage_only = explanation.get('stages_without_attempts')
    if not stage_only:
        return []
    raw_err = report.get('error_code') or report.get('error') or report.get('code')
    if raw_err is not None and raw_err != '' and ce._safe_code(raw_err, ce._known_codes()) is None:
        _add_warning(warnings, 'unrecognized_error_code')
    if any(st['status'] == 'unknown' for st in stage_only[:1]):
        _add_warning(warnings, 'dns_stage_unobservable')
    traced = []
    for st in stage_only:
        marks = []
        if st['status'] == 'failed':
            marks = ['row_error']
            provenance = 'recorded_mark'
        elif st['status'] == 'unknown':
            provenance = 'unrecorded'
        else:
            provenance = 'protocol_order'
        traced.append({
            'stage': st['stage'],
            'status': st['status'],
            'provenance': provenance,
            'marks': marks,
            'timing_source': 'none',
            'elapsed_ms': None,
            'duration_ms': None,
        })
    return traced


def _build_failure_separation(explanation, traced_all, lang):
    verdict = explanation['verdict']
    kind = explanation['kind']
    decisive_idx = explanation.get('decisive_attempt')
    counts = {layer: 0 for layer in ('none', 'transport', 'service', 'local', 'undetermined')}
    for item in traced_all:
        counts[item['failure_layer']] += 1

    has_transport = counts['transport'] > 0
    has_service = counts['service'] > 0
    mixed = has_transport and has_service

    if verdict == 'positive':
        decisive_layer = 'none'
        decisive_attribution = 'none'
        origins = {item['response_origin'] for item in traced_all if item['verdict'] == 'positive'}
        decisive_origin = next(iter(origins)) if len(origins) == 1 else 'unknown_scheme_response'
        overall_layer = 'none'
    elif decisive_idx is not None:
        decisive = next(item for item in traced_all if item['index'] == decisive_idx)
        decisive_layer = decisive['failure_layer']
        decisive_attribution = decisive['failure_attribution']
        decisive_origin = decisive['response_origin']
        overall_layer = 'mixed' if mixed else decisive_layer
    else:
        # No attempts or special row-level verdict (latency / budget / reputation / tcp / no_failure).
        if kind == 'tcp':
            decisive_layer, decisive_attribution, decisive_origin = 'transport', 'proxy_transport', 'no_response'
        elif kind in ('device_network', 'dns'):
            decisive_layer, decisive_attribution, decisive_origin = 'transport', 'local_network', 'no_response'
        elif kind in ('budget', 'reputation'):
            decisive_layer, decisive_attribution, decisive_origin = 'local', 'local_policy', 'no_response'
        elif kind == 'latency':
            decisive_layer, decisive_attribution = 'service', 'service_or_proxy_unverified'
            decisive_origin = 'unknown_scheme_response'
        else:
            decisive_layer, decisive_attribution, decisive_origin = 'undetermined', 'unknown', 'no_response'
        overall_layer = 'mixed' if mixed else decisive_layer

    transport_confirmed = decisive_layer == 'transport' or has_transport
    service_via_tls = decisive_attribution == 'service_verified_tls'

    if overall_layer == 'none':
        summary = _t(
            'Отказов транспорта или сервиса в решающем итоге не зафиксировано.',
            'No transport or service failure was recorded in the decisive verdict.',
            lang,
        )
    elif overall_layer == 'mixed':
        summary = _t(
            f'Зафиксированы отказы разных уровней (транспорт: {counts["transport"]}, сервис: {counts["service"]}); решающий отказ: {decisive_layer}.',
            f'Failures occurred across multiple layers (transport: {counts["transport"]}, service: {counts["service"]}); decisive layer: {decisive_layer}.',
            lang,
        )
    elif decisive_layer == 'transport':
        summary = _t(
            f'Отказ зафиксирован на транспортном уровне ({_t(*_ATTRIBUTION_TEXT[decisive_attribution], lang)}).',
            f'Failure occurred at the transport layer ({_t(*_ATTRIBUTION_TEXT[decisive_attribution], lang)}).',
            lang,
        )
    elif decisive_layer == 'service':
        summary = _t(
            f'Транспорт до HTTP-ответа сработал, отказ относится к уровню сервиса ({_t(*_ATTRIBUTION_TEXT[decisive_attribution], lang)}).',
            f'Transport succeeded up to an HTTP reply; failure is at the service layer ({_t(*_ATTRIBUTION_TEXT[decisive_attribution], lang)}).',
            lang,
        )
    elif decisive_layer == 'local':
        summary = _t(
            'Остановка вызвана локальным лимитом или проверкой репутации до/во время запуска.',
            'The check was stopped by local limits or reputation screening.',
            lang,
        )
    else:
        summary = _t(
            'Сохранённых меток недостаточно, чтобы отделить отказ транспорта от отказа сервиса.',
            'Saved marks are insufficient to separate a transport failure from a service failure.',
            lang,
        )

    return {
        'overall_layer': overall_layer,
        'decisive_layer': decisive_layer,
        'decisive_attribution': decisive_attribution,
        'decisive_attribution_text': _t(*_ATTRIBUTION_TEXT[decisive_attribution], lang),
        'decisive_response_origin': decisive_origin,
        'decisive_response_origin_text': _t(*_RESPONSE_ORIGIN_TEXT[decisive_origin], lang),
        'transport_confirmed': transport_confirmed,
        'has_transport_failures': has_transport,
        'has_service_failures': has_service,
        'mixed_failure_layers': mixed,
        'service_attributed_via_tls': service_via_tls,
        'attempt_layers': counts,
        'summary': summary,
    }


def analyze(report, explanation, *, lang=None, attempt=None, _all=False):
    """Build detailed offline evidence diagnostics for an already validated report."""
    ce = _ce()
    lang = lang or explanation.get('lang') or i18n.LANG
    source = explanation['source_format']
    if source == 'direct_test' and 'items' in report:
        report = ce._direct_plan(report)
    known = ce._known_codes()
    warnings = set()
    _add_warning(warnings, 'no_network_control')

    if explanation.get('proxy_scheme') is None:
        _add_warning(warnings, 'proxy_scheme_missing')

    if source == 'result_row':
        if (report.get('mode') not in probes.MODES
                or report.get('evidence') not in probes.EVIDENCE
                or (report.get('samples') and not isinstance(report.get('probe_targets'), list))):
            _add_warning(warnings, 'legacy_row_fields_missing')
        raw_row_code = report.get('code') or report.get('error_code') or report.get('error')
        if raw_row_code is not None and raw_row_code != '' and ce._safe_code(raw_row_code, known) is None:
            _add_warning(warnings, 'unrecognized_error_code')

    mode = explanation.get('mode')
    ev = explanation.get('evidence')
    if mode in _NON_TRANSFER_MODES or (
            explanation['verdict'] == 'positive' and ev in ('collected', 'tcp_open', 'handshake_ok')) or (
            source == 'plan_outcome' and explanation['verdict'] == 'positive' and ev != 'transfer_ok'):
        _add_warning(warnings, 'evidence_level_below_transfer')

    if source == 'direct_test' and any(t['recorded'] < t['attempts'] for t in explanation['target_results']):
        _add_warning(warnings, 'missing_attempt_details')
    if explanation['attempts_total'] == 0:
        _add_warning(warnings, 'no_attempts_recorded')

    all_entries = ce._all_attempts(report, source, known)
    traced_all = _trace_attempts(report, source, all_entries, warnings, lang)
    pre_attempt_stages = _pre_attempt_trace(explanation, report, warnings) if not traced_all else None

    if _all:
        shown_traced = traced_all
    elif attempt is not None:
        shown_traced = [traced_all[attempt - 1]]
        if explanation['attempts_total'] > 1:
            _add_warning(warnings, 'attempts_truncated')
    else:
        shown_traced = traced_all[:ce.MAX_ATTEMPTS_SHOWN]
        if explanation['attempts_shown'] < explanation['attempts_total']:
            _add_warning(warnings, 'attempts_truncated')

    anonymity_report = _analyze_anonymity(report, source, known, lang, warnings)
    separation = _build_failure_separation(explanation, traced_all, lang)

    return {
        'schema': SCHEMA,
        'version': VERSION,
        'lang': lang,
        'network_used': False,
        'anonymity': anonymity_report,
        'failure_separation': separation,
        'protocol_reference': _protocol_reference(shown_traced, lang),
        'stage_trace': {
            'attempts_total': len(traced_all),
            'attempts_shown': len(shown_traced),
            'attempts': shown_traced,
            'stages_without_attempts': pre_attempt_stages,
        },
        'missing_evidence': _ordered_warnings(warnings, lang),
    }


def _pair_trace(number, pair_info, before_item, after_item):
    stages = []
    for index, name in enumerate(_ce().STAGES):
        b_stage = before_item['stages'][index] if before_item else None
        a_stage = after_item['stages'][index] if after_item else None
        stages.append({
            'stage': name,
            'before_status': b_stage['status'] if b_stage else None,
            'after_status': a_stage['status'] if a_stage else None,
            'before_provenance': b_stage['provenance'] if b_stage else None,
            'after_provenance': a_stage['provenance'] if a_stage else None,
            'before_timing_source': b_stage['timing_source'] if b_stage else None,
            'after_timing_source': a_stage['timing_source'] if a_stage else None,
            'before_marks': b_stage['marks'] if b_stage else [],
            'after_marks': a_stage['marks'] if a_stage else [],
            'provenance_changed': (b_stage['provenance'] if b_stage else None) != (a_stage['provenance'] if a_stage else None),
            'timing_source_changed': (b_stage['timing_source'] if b_stage else None) != (a_stage['timing_source'] if a_stage else None),
        })
    return {
        'pair': number,
        'before_index': pair_info['before_index'],
        'after_index': pair_info['after_index'],
        'comparable': pair_info['comparable'],
        'handshake_before': before_item.get('handshake') if before_item else None,
        'handshake_after': after_item.get('handshake') if after_item else None,
        'integrity_before': before_item['integrity'] if before_item else None,
        'integrity_after': after_item['integrity'] if after_item else None,
        'integrity_basis_before': before_item.get('integrity_basis') if before_item else None,
        'integrity_basis_after': after_item.get('integrity_basis') if after_item else None,
        'response_origin_before': before_item['response_origin'] if before_item else None,
        'response_origin_after': after_item['response_origin'] if after_item else None,
        'failure_layer_before': before_item['failure_layer'] if before_item else None,
        'failure_layer_after': after_item['failure_layer'] if after_item else None,
        'failure_attribution_before': before_item['failure_attribution'] if before_item else None,
        'failure_attribution_after': after_item['failure_attribution'] if after_item else None,
        'per_stage_timing_before': before_item['per_stage_timing'] if before_item else None,
        'per_stage_timing_after': after_item['per_stage_timing'] if after_item else None,
        'stages': stages,
    }


def compare_evidence(before, after, comparison, *, lang=None, attempt=None):
    """Compare detailed evidence diagnostics across two already validated reports."""
    ce = _ce()
    lang = lang or comparison.get('lang') or i18n.LANG
    before_exp = ce.explain(before, lang=lang)
    after_exp = ce.explain(after, lang=lang)
    # Full traces are computed without truncation so pair indices always align.
    before_full = analyze(before, before_exp, lang=lang, _all=True)
    after_full = analyze(after, after_exp, lang=lang, _all=True)
    for report, shown, full in ((before, before_exp, before_full), (after, after_exp, after_full)):
        # `explain` keeps only the first attempts, the full traces need the records of all.
        attempts = ce._all_attempts(report, shown['source_format'], ce._known_codes())
        ce._observations(report, dict(shown, attempts=attempts, evidence_report=full), lang)

    before_by_idx = {item['index']: item for item in before_full['stage_trace']['attempts']}
    after_by_idx = {item['index']: item for item in after_full['stage_trace']['attempts']}

    pair_traces = [
        _pair_trace(
            pair['pair'],
            pair,
            before_by_idx.get(pair['before_index']),
            after_by_idx.get(pair['after_index']),
        )
        for pair in comparison['pairs']
    ]

    b_anon, a_anon = before_full['anonymity'], after_full['anonymity']
    b_sigs, a_sigs = set(b_anon['signals']), set(a_anon['signals'])
    b_sep, a_sep = before_full['failure_separation'], after_full['failure_separation']
    b_warn = {w['code'] for w in before_full['missing_evidence']}
    a_warn = {w['code'] for w in after_full['missing_evidence']}

    return {
        'schema': COMPARE_SCHEMA,
        'version': VERSION,
        'lang': lang,
        'network_used': False,
        'anonymity': {
            'before': b_anon,
            'after': a_anon,
            'level_changed': b_anon['level'] != a_anon['level'],
            'basis_changed': b_anon['basis'] != a_anon['basis'],
            'signals_added': [s for s in RECOGNIZED_SIGNALS if s in (a_sigs - b_sigs)],
            'signals_removed': [s for s in RECOGNIZED_SIGNALS if s in (b_sigs - a_sigs)],
        },
        'failure_separation': {
            'before': b_sep,
            'after': a_sep,
            'layer_changed': b_sep['overall_layer'] != a_sep['overall_layer'],
            'attribution_changed': b_sep['decisive_attribution'] != a_sep['decisive_attribution'],
            'response_origin_changed': b_sep['decisive_response_origin'] != a_sep['decisive_response_origin'],
        },
        'stage_trace': {
            'pairs_total': comparison['pairs_total'],
            'pairs_shown': len(pair_traces),
            'pairs': pair_traces,
        },
        'missing_evidence': {
            'before_codes': [c for c in WARNING_CODES if c in b_warn],
            'after_codes': [c for c in WARNING_CODES if c in a_warn],
            'added': [c for c in WARNING_CODES if c in (a_warn - b_warn)],
            'resolved': [c for c in WARNING_CODES if c in (b_warn - a_warn)],
            'persistent': [c for c in WARNING_CODES if c in (a_warn & b_warn)],
        },
    }


# --- text rendering ----------------------------------------------------------

_PROVENANCE_NAMES = {
    'recorded_mark': ('метка отчёта', 'recorded mark'),
    'protocol_order': ('порядок протокола', 'protocol order'),
    'unrecorded': ('не зафиксирован', 'unrecorded'),
}
_TIMING_SOURCE_NAMES = {
    'stage_measured': ('измерено на этапе', 'stage measured'),
    'attempt_total_only': ('только общее время попытки', 'attempt total only'),
    'collapsed_transport_mark': ('общая отметка транспорта скрыта', 'collapsed transport mark withheld'),
    'shared_target_withheld': ('время цели скрыто (несколько попыток)', 'shared target timing withheld'),
    'none': ('нет данных', 'none'),
}
_LAYER_NAMES = {
    'none': ('нет отказа', 'none'),
    'transport': ('транспорт', 'transport'),
    'service': ('сервис', 'service'),
    'local': ('локальные лимиты', 'local policy'),
    'mixed': ('смешанный (транспорт и сервис)', 'mixed (transport and service)'),
    'undetermined': ('не определён', 'undetermined'),
}


def render(evidence_report, lang=None):
    lang = lang or evidence_report.get('lang')
    ce = _ce()
    anon = evidence_report['anonymity']
    sep = evidence_report['failure_separation']
    trace = evidence_report['stage_trace']

    lines = [_t('Доказательная диагностика проверки (сеть не используется)',
                'Evidence diagnostics (no network used)', lang)]
    lines.append(_t('Анонимность:', 'Anonymity:', lang) + f' {anon["level"] or "—"} [{anon["basis"]}]')
    lines.append('  ' + anon['explanation'])
    if anon['signals']:
        lines.append(_t('  Сигналы (закрытый список): ', '  Signals (closed allowlist): ', lang)
                     + ', '.join(anon['signals']))
    if anon['unrecognized_signals_count']:
        lines.append(_t(f'  Нераспознанных сигналов подавлено: {anon["unrecognized_signals_count"]}',
                        f'  Unrecognized signals suppressed: {anon["unrecognized_signals_count"]}', lang))

    lines.append(_t('Разделение отказа сервиса и транспорта: ',
                    'Service vs transport failure separation: ', lang)
                 + _t(*_LAYER_NAMES[sep['overall_layer']], lang))
    lines.append('  ' + sep['summary'])
    lines.append(_t('  Источник ответа: ', '  Response origin: ', lang) + sep['decisive_response_origin_text'])
    lines.append(_t('  Атрибуция: ', '  Attribution: ', lang) + sep['decisive_attribution_text'])

    if trace['stages_without_attempts']:
        lines.append(_t('Трассировка без попыток:', 'Pre-attempt stage trace:', lang))
        for idx, st in enumerate(trace['stages_without_attempts'], 1):
            marks = ', '.join(st['marks']) if st['marks'] else '—'
            lines.append(
                f'  {idx}. {_t(*ce._STAGE_NAMES[st["stage"]], lang)}: '
                f'{_t(*ce._STATE_NAMES[st["status"]], lang)} · '
                f'{_t(*_PROVENANCE_NAMES[st["provenance"]], lang)} [{marks}]'
            )

    for item in trace['attempts']:
        lines.append(
            _t(f'Трассировка попытки {item["index"]}', f'Attempt {item["index"]} trace', lang)
            + f' · {_t(*_LAYER_NAMES[item["failure_layer"]], lang)}'
            + f' · {_t(*_RESPONSE_ORIGIN_TEXT[item["response_origin"]], lang)}'
        )
        if item.get('handshake'):
            lines.append('  ' + handshake_text(item['handshake'], lang))
        if item.get('integrity_reason'):
            lines.append(_t('  Сверка с эталоном. ', '  Reference comparison. ', lang) + item['integrity_reason'])
        for idx, st in enumerate(item['stages'], 1):
            marks = ', '.join(st['marks']) if st['marks'] else '—'
            lines.append(
                f'  {idx}. {_t(*ce._STAGE_NAMES[st["stage"]], lang)}: '
                f'{_t(*ce._STATE_NAMES[st["status"]], lang)} · '
                f'{_t(*_PROVENANCE_NAMES[st["provenance"]], lang)} · '
                f'{_t(*_TIMING_SOURCE_NAMES[st["timing_source"]], lang)} [{marks}]'
            )

    for reference in evidence_report.get('protocol_reference', []):
        lines.append(reference['title'])
        lines.extend('  - ' + line for line in reference['fields'])

    if evidence_report['missing_evidence']:
        lines.append(_t('Предупреждения об отсутствующих доказательствах:',
                        'Missing-evidence warnings:', lang))
        for item in evidence_report['missing_evidence']:
            lines.append(f'  - [{item["code"]}] {item["message"]}')

    return '\n'.join(lines)


def render_comparison(evidence_comparison, lang=None):
    lang = lang or evidence_comparison.get('lang')
    anon = evidence_comparison['anonymity']
    sep = evidence_comparison['failure_separation']
    trace = evidence_comparison['stage_trace']
    warn = evidence_comparison['missing_evidence']

    lines = [_t('Сравнение доказательств и анонимности (сеть не используется)',
                'Evidence and anonymity comparison (no network used)', lang)]
    lines.append(
        _t('Анонимность: ', 'Anonymity: ', lang)
        + f'{anon["before"]["level"] or "—"} [{anon["before"]["basis"]}] → '
        + f'{anon["after"]["level"] or "—"} [{anon["after"]["basis"]}]'
    )
    if anon['signals_added']:
        lines.append(_t('  Добавлены сигналы: ', '  Signals added: ', lang) + ', '.join(anon['signals_added']))
    if anon['signals_removed']:
        lines.append(_t('  Сняты сигналы: ', '  Signals removed: ', lang) + ', '.join(anon['signals_removed']))

    lines.append(
        _t('Уровень отказа: ', 'Failure layer: ', lang)
        + f'{_t(*_LAYER_NAMES[sep["before"]["overall_layer"]], lang)} → '
        + f'{_t(*_LAYER_NAMES[sep["after"]["overall_layer"]], lang)}'
    )
    lines.append(
        _t('Источник ответа: ', 'Response origin: ', lang)
        + f'{sep["before"]["decisive_response_origin"]} → {sep["after"]["decisive_response_origin"]}'
    )

    for pair in trace['pairs']:
        lines.append(
            _t(f'Пара трассировки {pair["pair"]}: ', f'Trace pair {pair["pair"]}: ', lang)
            + f'{pair["failure_layer_before"] or "—"} → {pair["failure_layer_after"] or "—"}'
            + f' ({pair["response_origin_before"] or "—"} → {pair["response_origin_after"] or "—"})'
        )

        for side, label in (('before', _t('Первая', 'First', lang)), ('after', _t('Вторая', 'Second', lang))):
            if info := pair.get('handshake_' + side):
                lines.append('  ' + label + ' · ' + handshake_text(info, lang))

    lines.append(
        _t(f'Предупреждения (было → стало): {len(warn["before_codes"])} → {len(warn["after_codes"])}',
           f'Warnings (before → after): {len(warn["before_codes"])} → {len(warn["after_codes"])}', lang)
    )
    if warn['added']:
        lines.append(_t('  Новые: ', '  Added: ', lang) + ', '.join(warn['added']))
    if warn['resolved']:
        lines.append(_t('  Снятые: ', '  Resolved: ', lang) + ', '.join(warn['resolved']))

    return '\n'.join(lines)


# --- separate safe synthetic calibration -------------------------------------

_CALIBRATION_PRIVACY_SENTINELS = (
    '198.51.100.42',
    '203.0.113.77',
    'synth-user',
    'synth-pass',
    'synth.invalid',
    'X-Custom-Secret',
    'Bearer synth-token',
    'secret-detail-text',
)


def _synth_row(samples, *, proxy='http://synth-user:synth-pass@203.0.113.77:8080',
               urls=('https://synth.invalid/health?token=synth-token',), **extra):
    targets = [
        {
            'target_id': f'synth-target-{i}',
            'ok': False,
            'code': None,
            'stage': None,
            'status': None,
            'bytes': 0,
            'attempts': sum(1 for s in samples if s.get('target') == i),
            'url': url,
            'ttfb_ms': None,
            'transfer_ms': None,
            'total_ms': None,
            'connect_ms': None,
            'handshake_ms': None,
            'detail': 'secret-detail-text X-Custom-Secret: Bearer synth-token',
        }
        for i, url in enumerate(urls)
    ]
    row = {
        'proxy': proxy,
        'reliability': 0.0,
        'min_target_reliability': 0.0,
        'latency_ms': None,
        'jitter_ms': None,
        'score': 0.0,
        'successes': sum(1 for s in samples if s.get('ok')),
        'requests': len(samples),
        'checked_at': 1765800000.0,
        'samples': samples,
        'mode': 'basic',
        'evidence': 'transfer_ok' if any(s.get('ok') for s in samples) else 'none',
        'is_working': bool(samples) and all(s.get('ok') for s in samples),
        'probe_targets': targets,
    }
    row.update(extra)
    return row


def _check_privacy(payload, text):
    blob = json.dumps(payload, ensure_ascii=False) + '\n' + text
    return not any(marker in blob for marker in _CALIBRATION_PRIVACY_SENTINELS)


def calibrate(*, lang=None):
    """Run in-memory synthetic calibration across anonymity, stage marks, separation and corruption."""
    ce = _ce()
    lang = lang or i18n.LANG
    cases = []

    def record_case(name, passed, detail_ru, detail_en):
        cases.append({
            'case': name,
            'passed': bool(passed),
            'detail': _t(detail_ru, detail_en, lang),
        })

    # 1. Transparent anonymity from synthetic echo.
    echo_t = probes.classify_echo('{"origin": "198.51.100.42"}', {'198.51.100.42'})
    row_t = _synth_row(
        [{'ok': True, 'status': 200, 'ms': 45.0, 'bytes': 24, 'error': None, 'target': 0, 'attempt': 1, 'outcome': 'passed'}],
        anonymity={'level': echo_t.level, 'signals': list(echo_t.signals), 'exit_ip': echo_t.exit_ip, 'confirmed': echo_t.confirmed},
    )
    exp_t = ce.explain(row_t, lang=lang, include_evidence=True)
    ev_t = exp_t['evidence_report']
    record_case(
        'synthetic_transparent_echo',
        (ev_t['anonymity']['level'] == 'transparent'
         and ev_t['anonymity']['basis'] == 'client_ip_leaked'
         and ev_t['anonymity']['signals'] == ['real_ip']
         and ev_t['anonymity']['exit_ip_recorded'] is True
         and _check_privacy(exp_t, ce.render(exp_t, lang))),
        'Прозрачный эхо-ответ корректно распознан без утечки адреса.',
        'Transparent echo detected accurately without leaking the IP address.',
    )

    # 2. Anonymous echo with proxy header markers.
    echo_a = probes.classify_echo('{"origin": "203.0.113.77", "headers": {"Via": "1.1 proxy", "X-Forwarded-For": "198.51.100.99"}}', {'198.51.100.42'})
    row_a = _synth_row(
        [{'ok': True, 'status': 200, 'ms': 55.0, 'bytes': 40, 'error': None, 'target': 0, 'attempt': 1, 'outcome': 'passed'}],
        anonymity={'level': echo_a.level, 'signals': list(echo_a.signals), 'exit_ip': echo_a.exit_ip, 'confirmed': echo_a.confirmed},
    )
    exp_a = ce.explain(row_a, lang=lang, include_evidence=True)
    ev_a = exp_a['evidence_report']
    record_case(
        'synthetic_anonymous_headers',
        (ev_a['anonymity']['level'] == 'anonymous'
         and ev_a['anonymity']['basis'] == 'proxy_headers_detected'
         and ev_a['anonymity']['signals'] == ['via', 'x-forwarded-for']
         and _check_privacy(exp_a, ce.render(exp_a, lang))),
        'Заголовки-маркеры прокси распознаны по закрытому списку.',
        'Proxy header markers recognized strictly from the closed allowlist.',
    )

    # 3. Verified elite echo.
    echo_e = probes.classify_echo('{"origin": "203.0.113.77"}', {'198.51.100.42'})
    row_e = _synth_row(
        [{'ok': True, 'status': 200, 'ms': 60.0, 'bytes': 22, 'error': None, 'target': 0, 'attempt': 1, 'outcome': 'passed'}],
        anonymity={'level': echo_e.level, 'signals': list(echo_e.signals), 'exit_ip': echo_e.exit_ip, 'confirmed': echo_e.confirmed},
    )
    exp_e = ce.explain(row_e, lang=lang, include_evidence=True)
    ev_e = exp_e['evidence_report']
    record_case(
        'synthetic_elite_echo',
        (ev_e['anonymity']['level'] == 'elite'
         and ev_e['anonymity']['basis'] == 'clean_judge_echo'
         and ev_e['anonymity']['confirmed'] is True
         and _check_privacy(exp_e, ce.render(exp_e, lang))),
        'Уровень elite подтверждён чистым ответом эхо-проверки и наличием выходного адреса.',
        'Elite level confirmed by a clean echo reply and recorded exit address.',
    )

    # 4. Judge challenge stays unknown without masking advice.
    echo_c = probes.classify_echo('<html>Checking your browser... captcha</html>', {'198.51.100.42'})
    row_c = _synth_row(
        [{'ok': True, 'status': 200, 'ms': 50.0, 'bytes': 16, 'error': None, 'target': 0, 'attempt': 1, 'outcome': 'passed'}],
        anonymity={'level': echo_c.level, 'signals': list(echo_c.signals), 'code': echo_c.code, 'confirmed': echo_c.confirmed},
    )
    exp_c = ce.explain(row_c, lang=lang, include_evidence=True)
    ev_c = exp_c['evidence_report']
    record_case(
        'synthetic_judge_challenge',
        (ev_c['anonymity']['level'] == 'unknown'
         and ev_c['anonymity']['basis'] == 'judge_challenge'
         and _check_privacy(exp_c, ce.render(exp_c, lang))),
        'Страница проверки на judge оставлена в статусе unknown.',
        'Judge challenge response remained unknown with explicit diagnostic basis.',
    )

    # 5. Proxy transport failure (CONNECT 407) vs service failure (HTTPS 503).
    row_proxy_fail = _synth_row(
        [{'ok': False, 'status': None, 'proxy_status': 407, 'ms': 30.0, 'bytes': 0,
          'error': 'HTTP_407', 'error_code': 'AUTH_FAILED', 'error_stage': 'auth',
          'target': 0, 'attempt': 1, 'outcome': 'proxy_auth'}],
    )
    exp_pf = ce.explain(row_proxy_fail, lang=lang, include_evidence=True)
    sep_pf = exp_pf['evidence_report']['failure_separation']

    row_svc_fail = _synth_row(
        [{'ok': False, 'status': 503, 'ms': 80.0, 'bytes': 0,
          'error': 'HTTP_503', 'error_code': 'HTTP_5XX', 'error_stage': 'target',
          'target': 0, 'attempt': 1, 'outcome': 'http_5xx'}],
    )
    exp_sf = ce.explain(row_svc_fail, lang=lang, include_evidence=True)
    sep_sf = exp_sf['evidence_report']['failure_separation']
    record_case(
        'synthetic_transport_vs_service_separation',
        (sep_pf['decisive_layer'] == 'transport'
         and sep_pf['decisive_attribution'] == 'proxy_transport'
         and sep_pf['decisive_response_origin'] == 'proxy'
         and sep_sf['decisive_layer'] == 'service'
         and sep_sf['decisive_attribution'] == 'service_verified_tls'
         and sep_sf['decisive_response_origin'] == 'site_via_tls'),
        'Отказ прокси-транспорта (407) и отказ сервиса в TLS (503) разделены корректно.',
        'Proxy transport rejection (407) and TLS service error (503) separated accurately.',
    )

    # 6. Distinct vs collapsed stage timings in PlanOutcome.
    plan_distinct = {
        'endpoint': 'socks5://synth-user:synth-pass@203.0.113.77:1080',
        'ok': True,
        'mode': 'basic',
        'evidence': 'transfer_ok',
        'duration_ms': 120.0,
        'finished_at': 1765800000.0,
        'targets': [{
            'target_id': '0', 'ok': True, 'status': 200, 'bytes': 16,
            'url': 'https://synth.invalid/', 'connect_ms': 20.0, 'handshake_ms': 50.0,
            'ttfb_ms': 90.0, 'transfer_ms': 30.0, 'total_ms': 120.0,
        }],
    }
    exp_pd = ce.explain(plan_distinct, lang=lang, include_evidence=True)
    pd_stages = {s['stage']: s for s in exp_pd['evidence_report']['stage_trace']['attempts'][0]['stages']}
    record_case(
        'synthetic_stage_timing_provenance',
        (pd_stages['connect']['timing_source'] == 'stage_measured'
         and pd_stages['handshake']['timing_source'] == 'stage_measured'
         and pd_stages['dns']['provenance'] == 'protocol_order'),
        'Раздельные временные отметки этапов и порядок протокола различены.',
        'Distinct per-stage timings and protocol-order stages are distinguished.',
    )

    # 7. Corrupted and unrecognized signals are suppressed cleanly.
    row_bad = _synth_row(
        [{'ok': False, 'status': None, 'ms': 15.0, 'bytes': 0, 'error': 'X-Custom-Secret',
          'error_code': 'Bearer synth-token', 'target': 0, 'attempt': 1}],
        anonymity={'level': 'elite', 'signals': ['real_ip', 'X-Custom-Secret'], 'exit_ip': 'not-an-ip'},
    )
    exp_bad = ce.explain(row_bad, lang=lang, include_evidence=True)
    ev_bad = exp_bad['evidence_report']
    warn_bad = {w['code'] for w in ev_bad['missing_evidence']}
    record_case(
        'synthetic_corrupted_and_secret_suppression',
        (ev_bad['anonymity']['status'] == 'corrupted'
         and ev_bad['anonymity']['unrecognized_signals_count'] == 1
         and {'anonymity_record_corrupted', 'anonymity_unrecognized_signals', 'unrecognized_error_code'} <= warn_bad
         and _check_privacy(exp_bad, ce.render(exp_bad, lang))),
        'Повреждённые и нераспознанные данные подавлены и помечены предупреждениями.',
        'Corrupted and unrecognized fields were suppressed and flagged with warnings.',
    )

    # 8. Comparison with --evidence tracks anonymity and failure layer transition.
    cmp_res = ce.compare(row_proxy_fail, row_e, lang=lang, include_evidence=True)
    ev_cmp = cmp_res['evidence_comparison']
    record_case(
        'synthetic_evidence_comparison',
        (ev_cmp['anonymity']['level_changed'] is True
         and ev_cmp['failure_separation']['layer_changed'] is True
         and _check_privacy(cmp_res, ce.render_comparison(cmp_res, lang))),
        'Сравнение двух проверок фиксирует переход уровня отказа и анонимности.',
        'Evidence comparison tracks failure layer and anonymity transitions cleanly.',
    )

    passed_count = sum(1 for c in cases if c['passed'])
    return {
        'schema': CALIBRATION_SCHEMA,
        'version': VERSION,
        'lang': lang,
        'synthetic': True,
        'real_check': False,
        'network_used': False,
        'cases_total': len(cases),
        'cases_passed': passed_count,
        'all_passed': passed_count == len(cases),
        'cases': cases,
    }


def render_calibration(report, lang=None):
    lang = lang or report.get('lang')
    status = _t('пройдена', 'passed', lang) if report['all_passed'] else _t('ошибка', 'failed', lang)
    lines = [
        _t(f'Синтетическая калибровка диагностики (не реальная проверка, сеть не используется): {status} ({report["cases_passed"]}/{report["cases_total"]})',
           f'Synthetic evidence calibration (not a real check, no network used): {status} ({report["cases_passed"]}/{report["cases_total"]})',
           lang),
    ]
    for item in report['cases']:
        mark = 'PASS' if item['passed'] else 'FAIL'
        lines.append(f'  [{mark}] {item["case"]}: {item["detail"]}')
    return '\n'.join(lines)


def main(argv=None):
    i18n.utf8_output()
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.check_evidence',
        description=_t('Безопасная синтетическая калибровка диагностики доказательств (без сети).',
                       'Safe synthetic calibration for evidence diagnostics (no network used).', None),
    )
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--lang', choices=('ru', 'en'))
    args = parser.parse_args(argv)
    lang = args.lang or i18n.LANG
    report = calibrate(lang=lang)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_calibration(report, lang))
    return 0 if report['all_passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
