"""A random number for one subscription, only on an explicit request and with consent."""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
import re
import secrets
import sys

import httpx

from proxy_workbench.base import paths
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.maintenance import DataBusy, exclusive_lock
from ..servers.portmap import load_private, save_private
from . import public_nodes
from .model import UnblockError
from .store import MAX_SUBSCRIPTIONS, Store


_HEADERS = ('x-hwid', 'x-device-id', 'x-hardware-id', 'hwid', 'device-id')
_NOTICE = 4096
_HEADER_PATTERN = r'x[-_]hwid|x[-_]device[-_]id|x[-_]hardware[-_]id|device[-_]id|hwid'
_REQUEST = re.compile(
    rf'(?<![a-z0-9])(?:(?:missing|required|provide|send)[\W_]+(?:the[\W_]+)?(?P<before>{_HEADER_PATTERN})'
    rf'|(?P<after>{_HEADER_PATTERN})[\W_]+(?:header[\W_]+)?(?:is[\W_]+)?(?:required|missing|not[\W_]+provided))(?![a-z0-9])')


def _normalize_header(name):
    normalized = name.replace('_', '-')
    return normalized if normalized in _HEADERS else None


def requested(headers, body=b'', *, after_sent=False):
    """Return only a known header name. No server values are copied into a request."""
    lowered = {str(key).lower(): str(value) for key, value in headers.items()}
    for name in _HEADERS:
        if not after_sent and lowered.get(name + '-required', '').strip().lower() in ('1', 'true', 'yes', 'required'):
            return name
        if lowered.get(name, '').strip().lower() in ('missing', 'required'):
            return name
    if lowered.get('x-hwid-error', '').strip().lower() in ('missing', 'required', 'hwid_required', 'missing_hwid'):
        return 'x-hwid'
    if len(body) <= _NOTICE and b'://' not in body:
        text = body.decode('utf-8', 'replace').lower()
        if match := _REQUEST.search(text):
            return _normalize_header(match['before'] or match['after'])
    return None


class _Download(public_nodes._Fetcher):
    """Use the regular HTTPS limits, error handling and log suppression, over the active port only."""

    def __init__(self, port, url, accepted, *, allow_private=False, verify=None):
        if type(port) is not int or not 1 <= port <= 65535:
            raise UnblockError('disconnected')
        super().__init__(f'http://127.0.0.1:{port}', allow_private, public_nodes.MAX_BYTES,
                         public_nodes.FETCH_TIMEOUT, verify, public_nodes.USER_AGENT)
        self.url, self.accepted, self.wanted = url, accepted, None

    async def _request(self, client, url, headers, extensions, body, timeout=None):
        if str(url) != self.url:
            raise UnblockError('source_redirects')
        if self.accepted:
            name, number = self.accepted
            headers = {**headers, name: number}

        async def challenge(response):
            if response.status_code not in (200, 400, 401, 403, 422, 428):
                return
            self.wanted = requested(response.headers, after_sent=bool(self.accepted and response.status_code == 200))
            if not self.wanted and response.status_code != 200:
                buf = bytearray()
                try:
                    await public_nodes._read(response, _NOTICE, buf)
                except UnblockError:
                    pass
                if len(buf) <= _NOTICE:
                    self.wanted = requested({}, bytes(buf))
            if self.wanted:
                raise UnblockError('subscription_device_required')

        client.event_hooks['response'].append(challenge)
        try:
            raw = await super()._request(client, url, headers, extensions, body, timeout)
        finally:
            client.event_hooks['response'].remove(challenge)
        if not isinstance(raw, public_nodes.Fetched):
            # Even another path on this host can belong to another subscription.
            raise UnblockError('source_redirects')
        self.wanted = requested({}, raw)
        if self.wanted:
            raise UnblockError('subscription_device_required')
        return raw


def _scope(ident, url):
    return hashlib.sha256(f'{ident}\0{url}'.encode()).hexdigest()


class Devices:
    """Consent and random numbers stay out of nodes.json, exports, and the public subscription summary."""

    def __init__(self, store):
        self.store = store
        self.path = store.folder / 'subscription-devices.json'

    def _load(self):
        data = load_private(self.path, {})
        if type(data) is not dict or len(data) > MAX_SUBSCRIPTIONS:
            raise UnblockError('storage_failed')
        for key, row in data.items():
            if (not re.fullmatch('[a-f0-9]{64}', key) or type(row) is not list or len(row) != 2
                    or row[0] not in _HEADERS or type(row[1]) is not str or not re.fullmatch('[a-f0-9]{32}', row[1])):
                raise UnblockError('storage_failed')
        return data

    def state(self, ident):
        """Safe status without the random value or subscription URL."""
        url = self.store.secret_url(ident)
        row = self._load().get(_scope(ident, url))
        if row is None:
            return dict(saved=False, header=None)
        return dict(saved=True, header=row[0])

    def _save(self, ident, url, action, header=None):
        try:
            with exclusive_lock(self.path.with_suffix('.lock')):
                if self.store.secret_url(ident) != url:
                    raise UnblockError('unknown_id')
                live = {_scope(row['id'], self.store.secret_url(row['id'])) for row in self.store.subscriptions()}
                data = {key: value for key, value in self._load().items() if key in live}
                key = _scope(ident, url)
                if action == 'forget':
                    if key not in data and not self.path.exists():
                        return
                    data.pop(key, None)
                elif action == 'rotate':
                    if key not in data:
                        raise UnblockError('subscription_device_required')
                    old = data[key][1]
                    fresh = secrets.token_hex(16)
                    while fresh == old:
                        fresh = secrets.token_hex(16)
                    data[key] = [data[key][0], fresh]
                elif action == 'allow' and header in _HEADERS:
                    data.setdefault(key, [header, secrets.token_hex(16)])
                else:
                    raise UnblockError('invalid_request')
                save_private(self.path, data, owner_only=True)
        except (OSError, DataBusy):
            raise UnblockError('storage_failed') from None

    def forget(self, ident):
        self._save(ident, self.store.secret_url(ident), 'forget')

    def rotate(self, ident):
        self._save(ident, self.store.secret_url(ident), 'rotate')

    async def refresh(self, ident, *, connected_port, confirm, allow_private=False, verify=None):
        """Prompt outside the fetch timeout and retry at most once, only for this exact saved URL."""
        url = self.store.secret_url(ident)
        for attempt in range(2):
            if not any(row['id'] == ident and row['enabled'] is True for row in self.store.subscriptions()):
                raise UnblockError('unknown_id')
            port = await asyncio.to_thread(connected_port)
            accepted = self._load().get(_scope(ident, url))
            if attempt and not accepted:
                raise UnblockError('confirm_required')
            fetch = _Download(port, url, accepted, allow_private=allow_private, verify=verify)
            result, = await self.store.refresh(fetch, only=ident)
            if result.code != 'subscription_device_required' or accepted or attempt or not fetch.wanted:
                return result
            if confirm(httpx.URL(url).raw_host.decode('ascii'), fetch.wanted) is not True:
                return result
            self._save(ident, url, 'allow', fetch.wanted)


def _port(folder):
    from ..service.service import ask
    state = ask(folder, {'action': 'state'}, timeout=5)
    session = state.get('session')
    if (state.get('ok') is not True or type(session) is not dict or session.get('phase') != 'connected'
            or session.get('stopping') is not False or session.get('way') not in ('key', 'public', 'chain', 'double', 'sealed')
            or session.get('mode') != 'all'):
        raise UnblockError('disconnected')
    return session.get('port')


def _confirm(host, header):
    from ..terminal.shared import Failed, agree
    from argparse import Namespace
    question = tr(f'{host} просит номер устройства ({header}). Сохранить и отправить случайный номер только для этой подписки?',
                  f'{host} requests a device ID ({header}). Save and send a random number only for this subscription?')
    try:
        agree(Namespace(json=False), question)
    except (EOFError, Failed):
        return False
    return True


def main(argv=None):
    from ..terminal.shared import Parser
    parser = Parser(description=tr('Случайный номер для одной подписки.', 'Random device ID for one subscription.'))
    parser.add_argument('action', choices=('refresh', 'rotate', 'forget'))
    parser.add_argument('id', help=tr('Номер подписки из unblock list', 'Subscription ID from unblock list'))
    parser.add_argument('--data', type=Path, help=tr('Папка данных', 'Data folder'))
    args = parser.parse_args(argv)
    store = Store((args.data or paths.default_data()).expanduser().resolve())
    devices = Devices(store)
    try:
        if args.action == 'forget':
            devices.forget(args.id)
            print(tr('Номер и согласие удалены.', 'Device ID and consent removed.'))
        elif args.action == 'rotate':
            devices.rotate(args.id)
            print(tr('Номер изменён. Обновите подписку.', 'Device ID changed. Refresh the subscription.'))
        else:
            row = asyncio.run(devices.refresh(args.id, connected_port=lambda: _port(store.folder), confirm=_confirm))
            if row.code:
                raise UnblockError(row.code)
            print(tr(f'Подписка обновлена. Серверов {row.total}.', f'Subscription updated. Servers found {row.total}.'))
    except UnblockError as exc:
        print(tr('Не удалось выполнить команду.', 'Could not complete the command.'), exc.code, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
