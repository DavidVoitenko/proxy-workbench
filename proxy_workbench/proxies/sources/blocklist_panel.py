"""Owner-only Desktop preview of local text lists. No paths, downloads or settings writes."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import secrets
import time

from . import domain_blocklist as lists
from ..own import blocklist as gateway
from proxy_workbench.base import route_policy


_LIMIT = 3 * 1024 * 1024
_TTL = 600
_FIELDS = {
    'status': set(),
    'preview': {'sources', 'exceptions', 'plain'},
    'discard': {'ticket'},
    'check': {'ticket', 'target'},
    'export': {'ticket', 'confirm'},
    'dns-export': {'ticket', 'confirm'},
    'policy': {'ticket', 'base', 'confirm'},
    'select': {'ticket', 'digest', 'confirm'},
    'restore': {'digest', 'confirm'},
}


@dataclass(frozen=True, repr=False)
class _Draft:
    ticket: str
    deadline: float
    rules: lists.Blocklist
    digest: str
    base_digest: str | None


def _json(document):
    return json.dumps(document, separators=(',', ':'), ensure_ascii=True) + '\n'


def _compile(payload):
    sources, exceptions = payload['sources'], payload['exceptions']
    if (type(sources) is not list or type(exceptions) is not list or not sources
            or len(sources) + len(exceptions) > lists.MAX_SOURCES
            or payload['plain'] not in lists.PLAIN):
        raise lists.BlocklistError('invalid_sources')
    total = 0
    for text in sources + exceptions:
        if type(text) is not str:
            raise lists.BlocklistError('invalid_file')
        total += len(text.encode('utf-8'))
        if total > _LIMIT:
            raise lists.BlocklistError('file_too_large')
    rules, report = lists.compile_texts(sources, exceptions, plain=payload['plain'])
    document = rules.document()
    digest = hashlib.sha256(_json(document).encode('ascii')).hexdigest()
    return rules, dict(report=report, digest=digest, sample=document['block'][:10],
                       exception_sample=document['exceptions'][:10])


def _status(desk):
    return dict(**gateway.desktop_status(desk), running=desk.listener is not None)


def _handle(desk, payload):
    action = payload.get('action')
    if (type(action) is not str or action not in _FIELDS
            or set(payload) - {'action'} != _FIELDS[action]):
        raise lists.BlocklistError('invalid_request')
    if 'confirm' in payload and payload['confirm'] is not True:
        raise lists.BlocklistError('confirmation_required')
    if action == 'preview':
        # Parsing can take time. Keep it outside the gateway's admission lock.
        rules, result = _compile(payload)
    with desk.lock:
        if desk.closed:
            raise lists.BlocklistError('unavailable')
        draft = getattr(desk, '_blocklist_draft', None)
        if draft and draft.deadline <= time.monotonic():
            del desk._blocklist_draft
            draft = None
        if action == 'status':
            return _status(desk)
        if action == 'preview':
            status = _status(desk)
            base = status['base']
            ticket = secrets.token_hex(24)
            desk._blocklist_draft = _Draft(ticket, time.monotonic() + _TTL, rules, result['digest'],
                                           None if base['state'] == 'unavailable' else base.get('digest', ''))
            return dict(**result, ticket=ticket, status=status)
        if 'ticket' in payload and (draft is None or payload['ticket'] != draft.ticket):
            raise lists.BlocklistError('preview_expired')
        if action == 'discard':
            del desk._blocklist_draft
            return {}
        if action in ('select', 'restore'):
            if desk.listener is not None:
                raise lists.BlocklistError('disconnect_first')
            if action == 'select':
                if payload['digest'] != draft.digest or draft.base_digest is None or not draft.rules:
                    raise lists.BlocklistError('blocklist_changed')
                gateway.select_desktop(desk, draft.rules, draft.digest, draft.base_digest)
            else:
                gateway.restore_desktop(desk, payload['digest'])
            return _status(desk)
    if action == 'check':
        target = payload['target']
        if type(target) is not str or '/' in target:
            raise lists.BlocklistError('invalid_target')
        return dict(match=draft.rules.match(target))
    if not draft.rules:
        raise lists.BlocklistError('empty_list')
    if action == 'dns-export':
        from .filter_presets import adguard_text
        return dict(content=adguard_text(draft.rules))
    if action == 'export':
        return dict(content=_json(draft.rules.document()))
    if action == 'policy':
        base = payload['base']
        if type(base) is not str or len(base.encode('utf-8')) > route_policy.MAX_BYTES:
            raise lists.BlocklistError('invalid_base')
        document, report = lists.merge_policy(draft.rules, base)
        content = _json(document)
        if len(content) > route_policy.MAX_BYTES:
            raise lists.BlocklistError('incompatible_result')
        return dict(content=content, report=report)
    raise lists.BlocklistError('invalid_request')


def handler(app, payload) -> dict:
    if type(payload) is not dict:
        return dict(ok=False, code='invalid_request')
    try:
        return dict(ok=True, **_handle(app.personal, payload))
    except gateway.BlocklistChanged:
        return dict(ok=False, code='blocklist_changed')
    except lists.BlocklistError as error:
        return dict(ok=False, code=error.code)
    except (ValueError, TypeError, RecursionError, OverflowError, OSError):
        return dict(ok=False, code='invalid_request')
