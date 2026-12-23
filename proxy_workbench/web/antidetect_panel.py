"""Proxies for an antidetect browser, from the results, the owner's proxies or the group ports.

`file` prepares the text of the browser's import window. `send` writes the same
rows through the browser's API: first `check` says what would change, then the
owner confirms exactly that. Logins never appear in a reply, only in the file.
"""
from __future__ import annotations

import asyncio
import threading

from proxy_workbench.proxies.export import antidetect, antidetect_push
from proxy_workbench.proxies.own import own_exits
from proxy_workbench.base import secrets as vaults
from proxy_workbench.unblock.nodes.model import UnblockError


SOURCES = ('results', 'personal', 'groups')
MAX_REPORT = 200


def published(app, limit, proxies=None):
    """Working addresses of the results in their order, or exactly the chosen ones."""
    view = app.export_reader._view()
    known = {row['proxy']: row for row in view.fresh}
    names = list(known)[:limit] if proxies is None else proxies
    return [endpoint_row(name, (known.get(name) or {}).get('country')) for name in names]


def endpoint_row(proxy, country='', username='', password='', label=''):
    try:
        endpoint = vaults.parse_endpoint(proxy)
    except vaults.SecretError:
        raise UnblockError('invalid_server') from None
    scheme = {'socks5h': 'socks5', 'socks4a': 'socks4'}.get(endpoint.scheme, endpoint.scheme)
    return dict(scheme=scheme, host=endpoint.host, port=endpoint.port, username=username, password=password,
                country=country or '', label=label)


def own(desk, ids=None):
    """Rows with logins, and the addresses whose login cannot be read now."""
    found, refused = own_exits.resolve(desk, own_exits.listing(desk, ids))
    return ([endpoint_row(item.endpoint.canonical, item.item['country'], item.username, item.password,
                          item.item['note'] or item.item['provider'] or '') for item in found],
            [dict(address=item['proxy'], reason='expired' if item['status'] == 'expired' else 'own_locked')
             for item in refused])


def _names(value, high=antidetect.MAX_ROWS):
    if value is not None and (type(value) is not list or not value or len(value) > high
                              or any(type(item) is not str or len(item) > 300 for item in value)):
        raise UnblockError('invalid_request')
    return value


def collect(app, body):
    """Rows of the chosen source, and own rows that cannot be used."""
    source, chosen, limit = body.get('source'), _names(body.get('chosen')), body.get('limit', 100)
    if source not in SOURCES or type(limit) is not int or not 1 <= limit <= antidetect.MAX_ROWS:
        raise UnblockError('invalid_request')
    rows, refused = [], []
    if source == 'results':
        rows = published(app, limit, chosen)
    elif source == 'personal':
        rows, refused = own(app.personal, chosen)
    else:
        from proxy_workbench.gateway.group_ports import GroupPortError
        try:
            rows = antidetect.group_rows(app.groups().status(), scheme=body.get('type') or 'socks5', ids=chosen)
        except GroupPortError as error:
            raise UnblockError(error.code) from None
    if not rows and not refused:
        raise UnblockError('no_groups' if source == 'groups' else 'no_rows')
    return rows, refused


def _described(rows, refused, reasons, omitted=()):
    """Every row without its login, and why it is left out."""
    missing, result = {}, []
    for item in omitted:
        missing.setdefault(item['index'], []).append(item['field'])
    for index, value in enumerate(rows):
        try:
            row = antidetect.Row.of(value)
            public = dict(address=row.address, scheme=row.scheme, country=row.country,
                          account=bool(row.username or row.password))
        except UnblockError:
            public = dict(address='', scheme=str(value.get('scheme') if type(value) is dict else ''), country='',
                          account=False)
        result.append(dict(public, reason=reasons.get(index), missing=missing.get(index, [])))
    return result + [dict(item, scheme='', country='', account=False, missing=[]) for item in refused]


def text_file(app, body, *, save):
    """The import text for one browser. A file with logins needs a separate confirmation."""
    rows, refused = collect(app, body)
    logins = body.get('logins', True)
    if type(logins) is not bool:
        raise UnblockError('invalid_request')
    kind = body.get('type') or None
    fmt = antidetect.FORMATS.get(body.get('browser')) if type(body.get('browser')) is str else None
    if fmt is None:
        raise UnblockError('unknown_format')
    made = antidetect.export(rows, fmt, include_credentials=logins, names=body.get('prefix') or None, scheme=kind)
    skipped = {item['index']: item['reason'] for item in made.skipped}
    reply = dict(made.public(), rows=_described(rows, refused, skipped, made.omitted),
                 logins=logins and any(isinstance(row, antidetect.Row) and row.username or
                                       type(row) is dict and row['username']
                                       for index, row in enumerate(rows) if index not in skipped))
    del reply['skipped'], reply['omitted']
    if save:
        if reply['logins'] and body.get('confirm') is not True:
            raise UnblockError('confirm_required')
        if not made.lines:
            raise UnblockError('no_rows')
        reply['files'] = [part.decode() for part in made.parts]
    return reply


class _Sending:
    """One confirmed transfer. It can take minutes, so the page asks for its state."""

    def __init__(self, work):
        self.items, self.state, self.code = [], 'running', None
        self._work, self._loop, self._task = work, None, None
        self._ready = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name='antidetect-send')
        self.thread.start()

    def _run(self):
        async def main():
            self._loop, self._task = asyncio.get_running_loop(), asyncio.current_task()
            self._ready.set()
            await self._work(self.items.append)
        state = 'failed'
        try:
            asyncio.run(main())
            state = 'done'
        except UnblockError as error:
            self.code = error.code
        except (asyncio.CancelledError, KeyboardInterrupt):
            state = 'cancelled'
        except Exception:
            self.code = 'unavailable'       # The text of an exception may quote a login.
        self.state = state

    def cancel(self):
        if self._ready.wait(5) and self.state == 'running':
            try:
                self._loop.call_soon_threadsafe(self._task.cancel)
            except RuntimeError:
                pass    # It ended this very moment.

    def public(self):
        items = list(self.items)
        counts = {}
        for item in items:
            counts[item['status']] = counts.get(item['status'], 0) + 1
        troubles = [item for item in items if item['status'] not in ('created', 'exists')
                    or item.get('reason') == 'password_hidden']
        return dict(state=self.state, code=self.code, counts=counts, rows=[
            dict(address=_address(item), status=item['status'], reason=item['reason']) for item in troubles[:MAX_REPORT]])


def _address(item):
    host = item.get('host') or ''
    return f'[{host}]:{item["port"]}' if ':' in host else f'{host}:{item["port"]}' if host else ''


def _service(body):
    values = dict(key=body.get('key') or None, address=body.get('address') or None)
    if any(value is not None and type(value) is not str for value in values.values()):
        raise UnblockError('invalid_request')
    if type(body.get('prefix') or '') is not str or type(body.get('browser')) is not str:
        raise UnblockError('invalid_request')
    return dict(values, names=body.get('prefix') or None)


def check(app, body):
    """Read the browser's list and describe the change. Nothing is written there."""
    rows, refused = collect(app, body)
    found = asyncio.run(antidetect_push.preview(rows, body['browser'], **_service(body))).public()
    reasons = {item['index']: item['reason'] or 'exists' for item in found['items'] if item['action'] != 'create'}
    return dict(create=found['create'], cloud=found['cloud'], confirm=found['confirm'],
                rows=_described(rows, refused, reasons))


def send(app, body):
    running = getattr(app, '_antidetect_sending', None)
    if running is not None and running.state == 'running':
        raise UnblockError('already_running')
    rows, _ = collect(app, body)
    options, confirm = _service(body), body.get('confirm')
    app._antidetect_sending = _Sending(lambda report: antidetect_push.push(
        rows, body['browser'], confirm=confirm, on_result=report, **options))
    return app._antidetect_sending.public()


_FIELDS = {'source', 'chosen', 'limit', 'type', 'browser', 'prefix'}


def handler(app, payload):
    """`POST /api/antidetect`."""
    body = dict(payload)
    action = body.pop('action', None)
    allowed = dict(options=set(), preview=_FIELDS | {'logins'}, file=_FIELDS | {'logins', 'confirm'},
                   check=_FIELDS | {'key', 'address'}, send=_FIELDS | {'key', 'address', 'confirm'},
                   state=set(), cancel=set())
    if type(action) is not str or action not in allowed or body.keys() - allowed[action]:
        raise UnblockError('invalid_request')
    if action == 'options':
        return dict(formats=[item.public() for item in antidetect.FORMATS.values()],
                    services=[item.public() for item in antidetect_push.SERVICES.values()])
    if action in ('preview', 'file'):
        return text_file(app, body, save=action == 'file')
    if action == 'check':
        _service(body)
        return check(app, body)
    if action == 'send':
        return send(app, body)
    running = getattr(app, '_antidetect_sending', None)
    if running is None:
        return dict(state='idle')
    if action == 'cancel':
        running.cancel()
    return running.public()
