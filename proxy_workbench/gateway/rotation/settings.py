"""Automatic change of the exit in the local gateway: what the owner chose and what runs now.

The choice is one small file, so it survives a restart. Logins of own proxies
stay in their store and are read when the policy is installed. Links that change
the address of a mobile proxy are passwords and live in a separate private file.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from functools import partial
import re
import threading
import time

from proxy_workbench.proxies.own import own_exits
from proxy_workbench.proxies.checks import engine as proxytool
from .automatic import TIERS, FixedPool, Policy, Rotation
from .mobile import MobileRotator
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers.portmap import load_private, save_private


CONFIG_FILE = 'gui-rotation.json'
LINKS_FILE = 'rotation-links.json'
EXTERNAL_IP = 'https://api64.ipify.org'
REFUSALS = (403, 429, 503)
DEFAULTS = dict(enabled=False, hosts=[], on_refusal=True, on_connect_error=True, interval_seconds=0, cooldown=300,
                tiers=['public'], paid_providers=[], daily_megabytes=0, daily_requests=0,
                skip_paid_media=False, media_domains=[])
#: Added in 4.4.0. The versions before refuse a file with a name that they do not know, so it stands there only when it is used.
_LATER = ('skip_paid_media', 'media_domains')
_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')


def _hosts(values):
    """`https://shop.example/page` and `shop.example` mean the same site to a person."""
    result = []
    for value in values:
        text = value.strip().lower()
        text = text.partition('://')[2] or text
        text = text.partition('/')[0]
        if text and text not in result:
            result.append(text)
    return result


def clean(value):
    """Settings with every field present, or `UnblockError`. The policy itself checks the ranges."""
    if type(value) is not dict or value.keys() - DEFAULTS.keys():
        raise UnblockError('invalid_request')
    result = {name: value.get(name, default) for name, default in DEFAULTS.items()}
    for name, default in DEFAULTS.items():
        if type(result[name]) is not type(default):
            raise UnblockError('rotation_invalid', name)
    for name in ('hosts', 'paid_providers', 'tiers', 'media_domains'):
        if len(result[name]) > 256 or any(type(item) is not str or len(item) > 254 for item in result[name]):
            raise UnblockError('rotation_invalid', name)
    result['hosts'] = _hosts(result['hosts'])
    if min(result['daily_megabytes'], result['daily_requests']) < 0:
        raise UnblockError('rotation_invalid', 'budget')
    if 'paid' in result['tiers'] and not (result['daily_megabytes'] or result['daily_requests']):
        raise UnblockError('rotation_budget')
    if result['enabled'] and not (result['on_refusal'] or result['on_connect_error'] or result['interval_seconds']):
        raise UnblockError('rotation_reason')
    built = policy(result)
    result['media_domains'] = list(built.media_domains)
    return result


def policy(settings):
    """The `rotation.Policy` of cleaned settings."""
    document = dict(hosts=settings['hosts'] or ['*'], on_status=list(REFUSALS) if settings['on_refusal'] else [],
                    on_connect_error=settings['on_connect_error'], cooldown=settings['cooldown'],
                    tiers=settings['tiers'])
    if settings['interval_seconds']:
        document['interval'] = dict(seconds=settings['interval_seconds'])
    budget = {name: settings['daily_' + name] for name in ('megabytes', 'requests') if settings['daily_' + name]}
    if budget and 'paid' in settings['tiers']:
        document['budget'] = budget
    if settings.get('skip_paid_media'):
        document['skip_paid_media'] = True
        if settings.get('media_domains'):
            document['media_domains'] = list(settings['media_domains'])
    elif settings.get('media_domains'):
        raise UnblockError('rotation_invalid', 'media_domains')
    return Policy.from_json(document)


async def external_ip(proxy):
    """The address that sites see through this exit. It proves that a mobile proxy really changed it."""
    import httpx
    from proxy_workbench.base import tls
    async with httpx.AsyncClient(proxy=proxy, verify=tls.default_context(), trust_env=False, timeout=15) as client:
        return (await client.get(EXTERNAL_IP)).text.strip()


def rotator(proxy, link, method='GET', interval=60, allow_http=False):
    return MobileRotator(link, method, interval, partial(external_ip, proxy), allow_http=allow_http)


class _Closed(FixedPool):
    """Own proxies were chosen and none can be used now. The gateway refuses and takes no stranger's instead."""

    def __init__(self, data):
        super().__init__(data, ['http://192.0.2.1:9'])      # A pool cannot be empty by itself. Nobody has this address.
        self.source_rows, self.rows = [], []


def _lately(item, days=30):
    """Whether this own proxy has passed a check in the last month."""
    return ((item.get('history') or {}).get('last_ok') or 0) > time.time() - days * 86400


def _carry(before, after):
    """A program with the login `session-NAME` keeps its address when the list of own proxies changes around it."""
    for name, pool in after.pools.items():
        old = before.pools.get(name) if before is not None else None
        if not isinstance(old, FixedPool) or not isinstance(pool, FixedPool):
            continue
        # One address can have many logins, and their numbers depend on the list. The login itself does not.
        places = {(row['proxy'].partition('#')[0], pool._logins.get(row['proxy'])): row['proxy'] for row in pool.source_rows}
        with old.lock:
            sessions = {key: (places.get((proxy.partition('#')[0], old._logins.get(proxy))), until)
                        for key, (proxy, until) in old.sessions.items()}
        pool.sessions.update({key: value for key, value in sessions.items() if value[0]})


class Desk:
    """The settings of one application and the policy inside its running gateway."""

    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        self.error = None
        self._path, self._links = app.data / CONFIG_FILE, app.data / LINKS_FILE
        self._runner = self._stamp = self._signs = None
        self._rotators = {}     # access id -> (link row, exit, MobileRotator). The pause of a provider outlives a save.

    # --- saved choice ---

    def settings(self):
        from proxy_workbench.web.documents import read_json
        if not self.chosen() and self._mine():
            return dict(DEFAULTS, enabled=True, tiers=['personal'])
        try:
            return clean(read_json(self._path, {}))
        except UnblockError:        # A damaged or newer file must not switch anything on.
            return dict(DEFAULTS)

    def chosen(self):
        """Whether the person has ever saved a choice. Until then his own proxies come first, and strangers' stay out."""
        return self._path.exists()

    def _mine(self):
        """Whether the person has own proxies: usable ones, or ones that worked lately. A bad hour or the end of a term
        must not hand his traffic to strangers at the next start of the gateway.
        """
        try:
            return bool(self._pasted()) or any(
                _lately(item) if item['status'] in own_exits.UNUSABLE else not (item.get('limit_mb') or item.get('over_limit'))
                for item in own_exits.listing(self.app.personal))
        except UnblockError as error:
            return error.code == 'own_busy'     # Somebody works with them at this moment, so there are some.
        except Exception:                       # This is asked while the listener opens, and it has to open.
            return False

    def _pasted(self):
        """(item, address with its login) of own proxies that were added on the Internet page: nobody pastes them twice."""
        from proxy_workbench.unblock.nodes.proxy_check import address
        service = getattr(getattr(self.app, '_unblock', None), 'service', None)
        found = [entry for entry, _ in service.entries() if entry.enabled and entry.node.source == 'personal'
                 and entry.node.kind in ('http', 'socks5')] if service is not None else []
        # What has failed there waits until something works again. When nothing does, this port may ask all of them.
        found = [entry for entry in found if not entry.check or entry.check['ok']] or found
        seen = service.private.get('seen', {}) if found else {}
        return [(dict(id=entry.node.key[:16], revision=entry.node.key, storage='internet', provider='',
                      country=seen.get(entry.node.key[:16])), address(entry.node).replace('socks5h:', 'socks5:', 1))
                for entry in found]

    def links(self):
        rows = load_private(self._links, {})
        return rows if type(rows) is dict else {}

    def save(self, value):
        import json
        value = clean(value)
        with self.lock:
            proxytool.atomic(self._path, json.dumps({name: item for name, item in value.items()
                                                     if name not in _LATER or item != DEFAULTS[name]}, ensure_ascii=False))
            self._stamp = None
            self.install(self._live())
            return self.status()

    # --- the running gateway ---

    def _live(self):
        runner = getattr(self.app, 'gateway', None)
        return None if runner is None or getattr(runner, '_closed', False) else runner

    def _split(self, settings):
        """Own proxies for the two private tiers. A proxy with its own traffic limit is not counted here, so not used."""
        paid = {name.casefold() for name in settings['paid_providers']}
        tiers, silent = dict(personal=[], paid=[]), []
        skipped = 0
        for item in own_exits.listing(self.app.personal):
            tier = 'paid' if (item['provider'] or '').strip().casefold() in paid else 'personal'
            if item['status'] in own_exits.UNUSABLE or item.get('limit_mb') or item.get('over_limit'):
                skipped += tier in settings['tiers']
                if tier == 'personal' and item['status'] == 'unavailable' and _lately(item) and not (
                        item.get('limit_mb') or item.get('over_limit')):
                    silent.append(dict(item, status='unchecked'))
            else:
                tiers[tier].append(item)
        if silent and not tiers['personal']:    # All of them were silent at the last check. This port may ask again.
            tiers['personal'], skipped = silent, skipped - len(silent) * ('personal' in settings['tiers'])
        return tiers, skipped

    def _fingerprint(self, settings, tiers):
        return repr((settings, [item['id'] for item, _ in self._pasted()], [(name, [(row['id'], row['revision'], row['storage']) for row in rows])
                                for name, rows in tiers.items() if name in settings['tiers']], self.links()))

    def _build(self, settings, tiers):
        pools, rotators, links = {}, {}, self.links()
        for name in ('personal', 'paid'):
            if name not in settings['tiers']:
                continue
            exits = own_exits.resolve(self.app.personal, tiers[name])[0] if tiers[name] else []
            rows = [dict(proxy=item.url, country=item.item['country'] or '') for item in exits]
            if name == 'personal':
                rows += [dict(proxy=url, country=item['country'] or '') for item, url in self._pasted()]
            if rows:
                pools[name] = FixedPool(self.app.data, rows)
            elif 'public' not in settings['tiers']:
                pools[name] = _Closed(self.app.data)
            for item in exits:
                if row := links.get(item.item['id']):
                    rotators[item.endpoint.canonical] = self._rotator(item.item['id'], item.url, row)
        return Rotation(policy(settings), pools=pools, rotators=rotators)

    def _rotator(self, name, url, row):
        known = self._rotators.get(name)
        if known is None or known[:2] != (row, url):
            known = self._rotators[name] = row, url, rotator(url, **row)
        return known[2]

    def install(self, runner):
        """Put the saved policy into a listener, or take it out. Never raises: the gateway works without it."""
        if runner is None:
            return
        with self.lock:
            settings, self.error = self.settings(), None
            try:
                if not settings['enabled']:
                    if runner.gateway.rotation is not None:
                        runner.set_rotation(None)
                    self._stamp = None
                    return
                tiers = self._split(settings)[0] if set(settings['tiers']) - {'public'} else dict(personal=[], paid=[])
                rotation = self._build(settings, tiers)
                _carry(runner.gateway.rotation, rotation)
                runner.set_rotation(rotation)
                self._runner, self._stamp = runner, self._fingerprint(settings, tiers)
                return
            except UnblockError as error:
                self.error = error.code
            except Exception:       # Its text may hold an address with a login.
                self.error = 'unavailable'
            self._refuse(settings, runner)

    def _refuse(self, settings, runner):
        """Until the chosen own proxies can be read, nothing goes out through the free ones in their place."""
        if settings['enabled'] and 'public' not in settings['tiers']:
            with suppress(Exception):
                runner.set_rotation(Rotation(policy(settings), pools={
                    name: _Closed(self.app.data) for name in settings['tiers']}))
                self._stamp = None

    def opened(self, runner):
        """A new listener. Reading own logins may wait for the password store, so it never delays the gateway."""
        settings = self.settings()
        if not settings['enabled']:
            return
        if set(settings['tiers']) == {'public'}:
            return self.install(runner)
        self._refuse(settings, runner)
        threading.Thread(target=self.install, args=(runner,), daemon=True, name='gateway-rotation').start()

    def follow(self, runner):
        """Own proxies that were added while the gateway runs take over without a look at the page.

        The watcher of the listener asks every two seconds, so nothing is read until something was written.
        """
        service = getattr(getattr(self.app, '_unblock', None), 'service', None)
        signs = [runner, service and service.entries(), *(conn.total_changes for conn in list(self.app.personal._db.values()))]
        before, self._signs = self._signs or (), signs
        if len(before) == len(signs) and all(old is new or type(new) is int and old == new for old, new in zip(before, signs)):
            return
        with self.lock:
            settings = self.settings()
            if runner is self._live() and settings['enabled'] and settings['tiers'] != ['public']:
                try:
                    stamp = self._fingerprint(settings, self._split(settings)[0])
                except UnblockError:        # Somebody works with them at this moment.
                    self._signs = None
                    return
                if runner is not self._runner or self._stamp != stamp:
                    self.install(runner)

    # --- actions of the page ---

    def status(self):
        with self.lock:
            settings, runner = self.settings(), self._live()
            providers, error = {}, None
            try:
                tiers, skipped = self._split(settings)
                rows = tiers['personal'] + tiers['paid']
                for item in rows:
                    if name := (item['provider'] or '').strip():
                        providers.setdefault(name.casefold(), name)
            except UnblockError as problem:
                tiers, skipped, rows, error = dict(personal=[], paid=[]), 0, [], problem.code
            if (runner is not None and settings['enabled'] and error is None
                    and (runner is not self._runner or self._stamp != self._fingerprint(settings, tiers))):
                self.install(runner)    # Own proxies were unlocked, added or removed since the last look.
            state = None
            if runner is not None and runner.gateway.rotation is not None:
                state = runner.gateway.rotation.snapshot()
            links, pasted = self.links(), len(self._pasted())
            return dict(
                settings=settings, chosen=self.chosen(), running=runner is not None, state=state, error=self.error or error,
                own=dict(personal=len(tiers['personal']) + pasted, pasted=pasted, paid=len(tiers['paid']), skipped=skipped,
                         providers=sorted(providers.values(), key=str.casefold),
                         exits=[dict(id=item['id'], proxy=item['proxy']) for item in rows]),
                links=[dict(id=item['id'], proxy=item['proxy'], interval=links[item['id']]['interval'],
                            wait=self._rotators[item['id']][2].wait if item['id'] in self._rotators else 0)
                       for item in rows if item['id'] in links])

    def rotate(self, host=None):
        runner = self._live()
        if runner is None:
            raise UnblockError('gateway_stopped')
        # A browser goes on using its open tunnel, so the button also ends the open connections.
        return dict(self.status(), result=runner.rotate(_hosts([host])[0] if host else None, close=True))

    def _exit(self, name):
        found, _ = own_exits.resolve(self.app.personal, own_exits.listing(self.app.personal, [name]))
        if not found:
            raise UnblockError('own_locked')
        return found[0]

    def save_link(self, name, link, method, interval, allow_http):
        exit = self._exit(name)
        row = dict(link=link.strip(), method=method, interval=interval, allow_http=allow_http)
        rotator(exit.url, **row)        # Refuses a link that cannot work before it is saved.
        with self.lock:
            save_private(self._links, dict(self.links(), **{name: row}))
            self._stamp = None
            return self.status()

    def delete_link(self, name):
        with self.lock:
            links = self.links()
            if links.pop(name, None) is not None:
                save_private(self._links, links)
            self._rotators.pop(name, None)
            self._stamp = None
            return self.status()

    def use_link(self, name):
        """Ask the provider for a new address now. Takes up to three minutes."""
        exit, row = self._exit(name), self.links().get(name)
        if row is None:
            raise UnblockError('rotation_link')
        with self.lock:
            changer = self._rotator(name, exit.url, row)
        result = asyncio.run(changer.rotate())      # Not under the lock: other actions of the page stay available.
        runner = self._live()
        if result.changed and runner is not None and runner.gateway.rotation is not None:
            runner.gateway.rotation.renewed(exit.endpoint.canonical)
        return dict(self.status(), result=result.as_dict())


_desks = threading.Lock()


def desk(app):
    with _desks:
        found = getattr(app, '_exit_rotation', None)
        if found is None:
            found = app._exit_rotation = Desk(app)
        return found


def handler(app, payload):
    """`POST /api/rotation`."""
    fields = {name: value for name, value in payload.items() if name != 'action'}
    page, action = desk(app), payload.get('action')
    known = dict(status=((), page.status), save=(('settings',), lambda settings: page.save(settings)),
                 rotate=(('host',), page.rotate), link_delete=(('id',), lambda id: page.delete_link(id)),
                 link_change=(('id',), lambda id: page.use_link(id)),
                 link_save=(('id', 'link', 'method', 'interval', 'allow_http'),
                            lambda id, link, method, interval, allow_http: page.save_link(id, link, method, interval,
                                                                                         allow_http)))
    if type(action) is not str or action not in known or fields.keys() - set(known[action][0]):
        raise UnblockError('invalid_request')
    needed, run = known[action]
    if action != 'rotate' and fields.keys() != set(needed):
        raise UnblockError('invalid_request')
    if ('id' in fields and (type(fields['id']) is not str or not _ID.fullmatch(fields['id']))
            or any(type(fields[name]) is not str for name in ('link', 'method', 'host') if name in fields)):
        raise UnblockError('invalid_request')
    return run(**fields)
