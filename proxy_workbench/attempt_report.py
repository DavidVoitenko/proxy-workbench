"""Offline walkthrough of the exact saved measurement selected in the desktop."""
from __future__ import annotations

from contextlib import closing
import re
import sqlite3

from . import check_explanation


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
                (plan['published'] and plan['visible'] is not None and proxy not in plan['visible'])):
            raise ValueError
        # Use the same signed identity as the detail card, including the
        # publication, saved profile, row identity and raw payload digest.
        # Never pass the UI's current admission verdict or notes to the reader.
        cfg = app.profile_config(conn, plan['profile'], required=True)
        row = app._verified_detail_record(conn, plan, cfg, proxy, token)
        if not row or check_explanation._detect(row) != 'result_row':
            raise ValueError
        return row


def action(app, payload):
    """Read one signed row. The browser cannot provide samples, HTML or a file path."""
    required = {'proxy', 'detail_token', 'lang'}
    if type(payload) is not dict or payload.keys() not in (required, required | {'attempt'}):
        raise ReportError('invalid_request')
    proxy, token, language = payload['proxy'], payload['detail_token'], payload['lang']
    attempt = payload.get('attempt')
    if (type(proxy) is not str or not 1 <= len(proxy) <= 512 or not proxy.isprintable()
            or proxy != proxy.strip() or '@' in proxy
            or type(token) is not str or not re.fullmatch('[a-f0-9]{64}', token)
            or language not in ('en', 'ru')
            or 'attempt' in payload and (type(attempt) is not int or attempt < 1)):
        raise ReportError('invalid_request')
    try:
        row = _selected(app, proxy, token)
        count = len(row.get('samples', []))
        if attempt is not None and attempt > count:
            raise ReportError('invalid_request')
        # render_html uses check_evidence for recorded versus inferred stages,
        # timing provenance and missing evidence. Only its redacted view leaves here.
        document = check_explanation.render_html(row, lang=language, attempt=attempt, include_evidence=True)
    except ReportError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
            OSError, RecursionError, OverflowError):
        raise ReportError('measurement_unavailable') from None
    return dict(content=document, attempts=count)
