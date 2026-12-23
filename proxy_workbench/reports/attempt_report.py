"""Offline walkthrough of the exact saved measurement selected in the desktop."""
from __future__ import annotations

from contextlib import closing
import json
import re
import sqlite3

from . import check_explanation
from proxy_workbench.proxies.checks import probes
from proxy_workbench.web.result_pages import in_results


class ReportError(ValueError):
    """Only fixed refusal codes cross the desktop boundary."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _selected(app, proxy, token):
    conn = app.read_connection()
    if conn is None:
        raise ValueError
    with closing(conn):
        plan = app.result_plan({}, conn=conn)
        if (not plan['available'] or not plan['profile'] or
                (plan['published'] and not in_results(conn, plan, [proxy]))):
            raise ValueError
        # Use the same signed identity as the detail card, including the
        # publication, saved profile, row identity and raw payload digest.
        # Never pass the UI's current admission verdict or notes to the reader.
        cfg = app.profile_config(conn, plan['profile'], required=True)
        row = app._verified_detail_record(conn, plan, cfg, proxy, token)
        if not row or check_explanation._detect(row) != 'result_row':
            raise ValueError
        return row, cfg


def _profile_method(row, cfg, target):
    """Context only. A matching profile does not establish a method on the wire."""
    saved, configured = row.get('probe_targets', []), cfg.get('targets')
    if (target is None or not isinstance(configured, list)
            or target >= len(saved) or target >= len(configured)):
        return None
    entry, url = configured[target], saved[target].get('url')
    if (not isinstance(entry, dict) or not isinstance(url, str) or not url
            or entry.get('url') != url or entry.get('method') not in probes.METHODS):
        return None
    return entry['method']


def _lesson(row, cfg, attempt):
    """Language-neutral, closed projection for the desktop and its print copy."""
    e = check_explanation.explain(row, lang='en', attempt=attempt, include_evidence=True)
    evidence = e['evidence_report']
    trace = evidence['stage_trace']
    result = {k: e[k] for k in ('verdict', 'kind', 'code', 'checked_at', 'proxy_scheme', 'decisive_attempt',
                                'attempts_total', 'attempts_passed', 'attempts_shown')}
    judge = evidence['anonymity']
    result['judge'] = {k: judge[k] for k in ('level', 'basis', 'exit_ip_recorded', 'judge_code', 'judge_error')}
    if 'observation' in judge:
        result['judge']['observation'] = judge['observation']
    result['judge']['categories'] = sorted({s['category'] for s in judge['signal_details']})
    result['warnings'] = [w['code'] for w in evidence['missing_evidence']]
    result['layer'] = evidence['failure_separation']['decisive_layer']
    result['preflight'] = trace['stages_without_attempts']
    result['attempts'] = []
    for item, observed in zip(e['attempts'], trace['attempts']):
        step = {k: item[k] for k in ('index', 'target', 'attempt', 'target_scheme', 'verdict', 'kind',
                                      'code', 'status', 'proxy_status', 'bytes', 'total_ms')}
        step.update(check_explanation._exchange(row, e, item, observed))
        if 'wire' in item:
            step['wire'] = item['wire']
        if step['method'] is None:
            step['profile_method'] = _profile_method(row, cfg, step['target'])
        step.update(stages=observed['stages'], origin=observed['response_origin'],
                    integrity=observed.get('integrity_basis'), layer=observed['failure_layer'])
        hs = observed['handshake']
        if hs:
            step['handshake'] = {k: hs[k] for k in ('protocol', 'provenance', 'step', 'reply_byte',
                                                     'proxy_status', 'unrecorded_fields')}
        result['attempts'].append(step)
    return result


def private_action(desk, body):
    """Resolve the current access and its exact visible observation under the desk lock."""
    from proxy_workbench.proxies.own import history as personal_history
    from proxy_workbench.proxies.checks import wire_report
    from proxy_workbench.proxies.own.desk import PersonalError

    if (type(body) is not dict or set(body) != {'ids', 'expected_accesses', 'profile_id', 'checked_at'}
            or type(body['ids']) is not list or len(body['ids']) != 1
            or type(body['profile_id']) is not str or not re.fullmatch('[a-f0-9]{24}', body['profile_id'])
            or not personal_history._number(body['checked_at'])):
        raise PersonalError('invalid_request')
    item, = desk._selected(body)
    task, stamp = body['profile_id'], body['checked_at']
    if not any(site['profile_id'] == task and site['checked_at'] == stamp and site.get('has_lesson')
               for site in (item.get('history') or {}).get('sites', ())):
        raise PersonalError('check_selection_changed')
    saved = desk._db[item['storage']].execute("""
        SELECT l.sample,h.events FROM personal_lessons l
        JOIN personal_history h ON h.id=l.id AND h.revision=l.revision
        JOIN personal p ON p.id=l.id AND p.revision=l.revision
        JOIN accesses a ON a.id=l.id AND a.access_revision=l.revision
        WHERE l.id=? AND l.revision=? AND l.task=? AND l.checked_at=? AND p.status!='delete_pending'
          AND length(l.sample)<=512 AND (h.trimmed_at IS NULL OR h.trimmed_at<l.checked_at)
        """, (item['id'], item['revision'], task, stamp)).fetchone()
    if not saved:
        raise PersonalError('check_selection_changed')
    try:
        event, = (e for e in personal_history._events(saved[1]) if e.task == task and e.at == stamp)
        scheme = item['proxy'].partition(':')[0]
        target_scheme = event.origin.partition(':')[0]
        raw = json.loads(saved[0], object_pairs_hook=check_explanation._unique_fields)
        sample = wire_report.private_sample(raw, scheme, target_scheme)
        if not sample or sample['ok'] != (event.status == 'passed'):
            raise ValueError
        sample.update(bytes=event.traffic, ms=event.latency)
        # The reader needs only the two schemes. Keep both authorities out.
        row = dict(proxy=scheme + '://', probe_targets=[dict(url=target_scheme + '://')],
                   checked_at=stamp, samples=[sample], is_working=sample['ok'])
        return dict(lesson=_lesson(row, {}, 1), attempts=1)
    except (ValueError, KeyError, TypeError, IndexError, RecursionError, OverflowError):
        raise PersonalError('unavailable') from None


def action(app, payload):
    """Read one signed row. The browser cannot provide samples, HTML or a file path."""
    # Keep the original localized HTML contract for existing clients.
    lesson = type(payload) is dict and payload.get('format') == 'lesson'
    required = {'proxy', 'detail_token', 'format' if lesson else 'lang'}
    if type(payload) is not dict or payload.keys() not in (required, required | {'attempt'}):
        raise ReportError('invalid_request')
    proxy, token, language = payload['proxy'], payload['detail_token'], payload.get('lang')
    attempt = payload.get('attempt')
    if (type(proxy) is not str or not 1 <= len(proxy) <= 512 or not proxy.isprintable()
            or proxy != proxy.strip() or '@' in proxy
            or type(token) is not str or not re.fullmatch('[a-f0-9]{64}', token)
            or (not lesson and language not in ('en', 'ru'))
            or 'attempt' in payload and (type(attempt) is not int or attempt < 1)):
        raise ReportError('invalid_request')
    try:
        row, cfg = _selected(app, proxy, token)
        count = len(row.get('samples', []))
        if attempt is not None and attempt > count:
            raise ReportError('invalid_request')
        if lesson:
            return dict(lesson=_lesson(row, cfg, attempt), attempts=count)
        # render_html uses check_evidence for recorded versus inferred stages,
        # timing provenance and missing evidence. Only its redacted view leaves here.
        document = check_explanation.render_html(row, lang=language, attempt=attempt, include_evidence=True)
    except ReportError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
            OSError, RecursionError, OverflowError):
        raise ReportError('measurement_unavailable') from None
    return dict(content=document, attempts=count)
