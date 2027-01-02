"""Desktop API key management and administration."""
from __future__ import annotations

import json
import math
import sqlite3
import threading

from proxy_workbench.base.i18n import tr
from .documents import loaded_errors


_KEY_MANAGER_LOCK = threading.Lock()


class KeyManagementMixin:
    # --- API keys -----------------------------------------------------
    #
    # `apikeys` was fully written and reachable only from the CLI: `grep` for
    # "key" in this file found nothing, so a user who launched the application
    # without arguments had no way to get the first key and `/v1` was a door
    # with no key in it (F29 asks for the manager in the GUI *and* the CLI).
    #
    # The interface is a locally trusted surface: it holds the data folder
    # lock, its session token is minted per run, and every request must come
    # from 127.0.0.1 with this run's Host and Origin.  So `bootstrap` may mint
    # the first administrator without presenting a credential, exactly as the
    # CLI does.  Every other action goes through the real permission machinery
    # of the module: the actor is either the administrator secret the user
    # pasted into the page (kept in the page's memory, never written to a file
    # or a log) or the installation's own active administrator key, and the
    # audit log names that key either way.

    def api_key_banner(self):
        """What the terminal says about the keys of `/v1`, without a secret.

        The first administrator is not minted here: a terminal line that shows
        a secret scrolls away, and the page is the place where a secret is shown
        once on purpose.  The banner only counts the keys, so a user who starts
        the application with no arguments is told that the door exists and where
        the key is.
        """
        try:
            admins = self.key_admins()
        except (ValueError, OSError, sqlite3.Error, *loaded_errors(('proxy_workbench.web.api.keys', 'ApiKeyError'))):
            return []
        if not admins:
            return [tr('Ключей API нет: выпустите первый на странице «Ключи» в интерфейсе.',
                       'No API keys yet: issue the first one on the Keys page.')]
        return [tr(f'Ключей API: {len(admins)} административных. Управление — в интерфейсе, вкладка «Ключи».',
                   f'API keys: {len(admins)} administrator key(s). Manage them on the Keys page.')]

    def keys(self):
        if self._key_manager is None:
            with _KEY_MANAGER_LOCK:
                if self._key_manager is None:
                    from .api import server as api
                    manager = api.key_manager(self.data)
                    if manager is None:
                        raise ValueError('Локальная база недоступна; ключи создать нельзя.')
                    self._key_manager = manager
        return self._key_manager

    @staticmethod
    def key_error(exc):
        """An `ApiKeyError` as a sentence the page can show verbatim."""
        detail = str(getattr(exc, 'detail', '') or '')
        action = str(getattr(exc, 'action', '') or '')
        code = str(getattr(exc, 'code', '') or '')
        text = detail or code
        return ' '.join(part for part in (text, action) if part) or 'Ключ отклонён.'

    def key_admins(self):
        """Active keys holding ``admin.keys``, oldest first.

        The same rule the CLI applies: not revoked, not disabled, not expired.
        """
        manager = self.keys()
        now = manager.now()
        found = []
        for row in manager.conn.execute(
                'SELECT id, name, permissions_json, expires_at, revoked_at, disabled_at, created_at '
                'FROM api_keys ORDER BY created_at, id').fetchall():
            if row['revoked_at'] is not None or row['disabled_at'] is not None:
                continue
            if row['expires_at'] is not None and row['expires_at'] <= now:
                continue
            try:
                granted = set(json.loads(row['permissions_json'] or '[]'))
            except (TypeError, ValueError):
                continue
            if 'admin.keys' in granted:
                found.append({'id': row['id'], 'name': row['name'],
                              'created_at': row['created_at']})
        return found

    def key_admin_actor(self, secret=None):
        from .api import keys as apikeys
        manager = self.keys()
        if secret:
            try:
                return manager.authenticate(secret, permission='admin.keys', touch=False)
            except apikeys.ApiKeyError as exc:
                raise ValueError(self.key_error(exc)) from None
        admins = self.key_admins()
        if not admins:
            raise ValueError('Административного ключа ещё нет. Выпустите его на этой странице — '
                             'управление ключами откроется сразу после этого.')
        try:
            # The oldest active administrator is the identity the interface
            # acts as; the module checks its rights and the audit log names it.
            return apikeys.Principal(manager.get_key(admins[0]['id']))
        except apikeys.ApiKeyError as exc:  # revoked between the two reads
            raise ValueError(self.key_error(exc)) from None

    def keys_view(self, payload=None):
        from .api import keys as apikeys
        from proxy_workbench.proxies.checks import engine as core
        """The keys page: every key but never a secret, plus what may be granted."""
        payload = payload or {}
        manager = self.keys()
        admins = self.key_admins()
        body = dict(keys=[], admins=[item['id'] for item in admins], bootstrapped=bool(admins),
                    permissions=sorted(apikeys.PERMISSIONS),
                    local_permissions=list(core.local_admin_permissions()),
                    read_permissions=sorted(apikeys.READ_PERMISSIONS),
                    write_permissions=sorted(apikeys.WRITE_PERMISSIONS),
                    admin_permissions=sorted(apikeys.ADMIN_PERMISSIONS),
                    api_url=getattr(self, 'api_url', None),
                    audit=[])
        if not admins and not payload.get('admin_secret'):
            body['notice'] = tr('Административного ключа ещё нет. Выпустите первый ключ — '
                                'он показывается один раз.',
                                'There is no administrator key yet. Issue the first one — '
                                'its secret is shown once.')
            return body
        actor = self.key_admin_actor(payload.get('admin_secret'))
        now = manager.now()
        body['keys'] = [info.as_dict(now) for info in manager.list_keys(actor=actor, limit=500)]
        body['actor'] = actor.key_id
        body['audit'] = manager.read_audit(actor=actor, limit=40)
        return body

    def key_bootstrap(self, payload):
        from proxy_workbench.proxies.checks import engine as core
        """Mint the first administrator through the local trusted surface."""
        payload = payload or {}
        manager = self.keys()
        name = str(payload.get('name') or 'administrator').strip()[:120] or 'administrator'
        issued = manager.bootstrap_admin(local_trusted=True, name=name,
                                         purpose=str(payload.get('purpose') or '') or None,
                                         permissions=core.local_admin_permissions(),
                                         ttl_s=self.key_ttl(payload))
        return issued.as_json()

    @staticmethod
    def key_ttl(payload):
        days = payload.get('ttl_days')
        if days in (None, '', 0):
            return None
        if isinstance(days, bool):
            raise ValueError('Срок действия должен быть числом дней.')
        try:
            value = float(days)
        except (TypeError, ValueError):
            raise ValueError('Срок действия должен быть числом дней.') from None
        if not math.isfinite(value) or value <= 0 or value > 3650:
            raise ValueError('Срок действия: от 1 до 3650 дней.')
        return value * 86400

    def key_create(self, payload):
        from .api import keys as apikeys
        """Issue a key with exactly the rights and the scope the user chose."""
        payload = payload or {}
        manager = self.keys()
        actor = self.key_admin_actor(payload.get('admin_secret'))
        name = str(payload.get('name') or '').strip()
        if not name:
            raise ValueError('Укажите название ключа.')
        granted = payload.get('permissions')
        if isinstance(granted, str):
            granted = [item.strip() for item in granted.split(',') if item.strip()]
        if not isinstance(granted, (list, tuple)):
            granted = apikeys.READ_PERMISSIONS
        unknown = sorted(set(granted) - set(apikeys.PERMISSIONS))
        if unknown:
            raise ValueError('Неизвестные права: ' + ', '.join(unknown))
        scope = payload.get('scope')
        if scope is not None and not isinstance(scope, dict):
            raise ValueError('Область ключа должна быть объектом со списками collections и pools.')
        try:
            issued = manager.create(actor=actor, name=name,
                                    purpose=str(payload.get('purpose') or '') or None,
                                    permissions=granted, scope=scope or None,
                                    ttl_s=self.key_ttl(payload))
        except apikeys.ApiKeyError as exc:
            raise ValueError(self.key_error(exc)) from None
        return issued.as_json()

    def key_action(self, payload):
        from .api import keys as apikeys
        """Rotate, disable, enable, revoke or delete one key."""
        payload = payload or {}
        manager = self.keys()
        key_id = str(payload.get('id') or '').strip()
        action = str(payload.get('action') or '').strip()
        if not key_id:
            raise ValueError('Укажите ключ.')
        actor = self.key_admin_actor(payload.get('admin_secret'))
        try:
            if action == 'rotate':
                raw_grace = payload.get('grace_s')
                if isinstance(raw_grace, bool):
                    raise ValueError('Окно ротации: от 0 до 86400 секунд.')
                try:
                    grace = float(0 if raw_grace in (None, '') else raw_grace)
                except (TypeError, ValueError):
                    raise ValueError('Окно ротации: от 0 до 86400 секунд.') from None
                if not math.isfinite(grace) or grace < 0 or grace > 86400:
                    raise ValueError('Окно ротации: от 0 до 86400 секунд.')
                return manager.rotate(key_id, actor=actor, grace_s=grace).as_json()
            if action == 'update':
                fields = {}
                if payload.get('name') is not None:
                    fields['name'] = str(payload['name']).strip()
                if payload.get('purpose') is not None:
                    fields['purpose'] = str(payload['purpose'])
                if 'ttl_days' in payload:
                    fields['ttl_s'] = self.key_ttl(payload)
                if not fields:
                    raise ValueError('Нечего менять: укажите название, описание или срок.')
                info = manager.update_metadata(key_id, actor=actor, **fields)
            elif action == 'disable':
                info = manager.disable(key_id, actor=actor)
            elif action == 'enable':
                info = manager.enable(key_id, actor=actor)
            elif action == 'revoke':
                info = manager.revoke(key_id, actor=actor)
            elif action == 'delete':
                manager.delete(key_id, actor=actor)
                return dict(id=key_id, state='deleted', deleted=True)
            else:
                raise ValueError('Неизвестное действие с ключом: ' + (action or '—'))
        except apikeys.ApiKeyError as exc:
            raise ValueError(self.key_error(exc)) from None
        return info.as_dict(manager.now())
