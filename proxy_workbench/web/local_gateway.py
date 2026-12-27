"""Gateway lifecycle, LAN consent, recovery and bindings.

Resolve the session clock and listener dependencies on gui at call time.
"""
from __future__ import annotations

from contextlib import suppress
import math
import re
import sqlite3
from urllib.parse import quote

from proxy_workbench.gateway import recovery as gateway_recovery
from proxy_workbench.base.i18n import tr, state_detail_text


# The gateway binding the user chose on the gateway page.  A user document for
# the same reason: it names a pool and a profile, it does not run anything.
GATEWAY_CONFIG_FILE = 'gui-gateway.json'


class GatewayMixin:
    @staticmethod
    def _gateway_addresses():
        from proxy_workbench.gateway import server as gateway
        # Comparing the whole mapping also detects an adapter or subnet
        # change that leaves the selected local IPv4 address untouched.
        return gateway.lan_interfaces(describe=True)

    def preview_gateway_lan(self):
        from .app import secrets, time
        from proxy_workbench.gateway.lan import Preview
        with self.mutex:
            self._gateway_preview = None
            runner = getattr(self, 'gateway', None)
            if (runner is None or runner.lan or not getattr(self, 'gateway_bind', None)
                    or getattr(runner, '_owner_stopping', False) or getattr(self, '_gateway_closing', False)):
                raise ValueError(tr('Сначала запустите локальный шлюз.', 'Start the local gateway first.'))
            addresses = self._gateway_addresses()
            if not addresses:
                raise ValueError(tr('Не найден адрес частной сети.', 'No private network address is available.'))
            grants = {host: secrets.token_urlsafe(24) for host in addresses}
            preview = Preview(grants, time.monotonic() + 60, runner, addresses, runner.port,
                              time.time(), getattr(runner, '_lan_epoch', 0))
            self._gateway_preview = preview
            runner._lan_review = (preview.deadline, addresses, self._gateway_addresses)
            choices = []
            for host, confirmation in grants.items():
                info = addresses.get(host) if isinstance(addresses, dict) else None
                choices.append(dict(address=host, adapter=info.name if info else None,
                                    network=info.network if info else None, confirmation=confirmation))
            result = dict(interfaces=choices, port=runner.port)
            if len(choices) == 1:  # Existing single-address clients.
                result.update(address=choices[0]['address'], confirmation=choices[0]['confirmation'])
            return result

    def toggle_gateway_lan(self, payload):
        from .app import time
        if not isinstance(payload, dict) or type(payload.get('enabled')) is not bool:
            raise ValueError('enabled')
        with self.mutex:
            runner = getattr(self, 'gateway', None)
            preview = getattr(self, '_gateway_preview', None)
            if not payload['enabled'] and set(payload) == {'enabled', 'cancel'}:
                # Dismissing an old dialog must never close another tab's listener.
                if preview and payload['cancel'] in preview.grants.values():
                    self._gateway_preview = None
                    preview.runner._lan_review = None
                return dict(cancelled=True)
            self._gateway_preview = None
            if preview:
                preview.runner._lan_review = None
            if payload['enabled']:
                address = payload.get('address')
                if preview and len(preview.grants) == 1 and 'address' not in payload:
                    address = next(iter(preview.grants))
                if (not preview or set(payload) - {'enabled', 'confirmation', 'address'}
                        or not isinstance(address, str) or address not in preview.grants
                        or payload.get('confirmation') != preview.grants[address]
                        or runner is not preview.runner or runner.lan or runner.port != preview.port
                        or self.gateway_bind.get('port') != preview.port
                        or getattr(runner, '_owner_stopping', False) or getattr(self, '_gateway_closing', False)
                        or preview.addresses != self._gateway_addresses()
                        or not gateway_recovery.review_current(preview, time.monotonic())):
                    raise ValueError(tr('Подтвердите доступ к текущей сети ещё раз.',
                                        'Confirm access to the current network again.'))
                self.stop_gateway()
                try:
                    self._open_gateway(preview.addresses, interface=address, review=preview)
                except (OSError, ValueError, RuntimeError):
                    if self.gateway is None:
                        self._open_gateway()
                    raise
            elif set(payload) != {'enabled'}:
                raise ValueError('enabled')
            elif runner is not None and runner.lan:
                self.stop_gateway()
                self._open_gateway()
            self.live_state.wake()
            return dict(enabled=payload['enabled'])

    def _gateway_notice(self, code, port):
        from .app import time
        self._gateway_recovery = dict(code=code, port=port, at=time.time())
        self.live_state.wake()

    def system_proxy_action(self, payload):
        return self.system_proxy.action(payload)

    def gateway_network_changed(self, watcher=None):
        self._restart_gateway('network', watcher)

    def gateway_woke(self):
        self._restart_gateway('wake')

    def _restart_gateway(self, reason, watcher=None):
        """Restart only the currently owned listener, always on loopback."""
        from .app import time
        if getattr(self, 'system_proxy', None) is not None:
            self.system_proxy.stop()
        with self.mutex:
            if watcher is not None and watcher is not getattr(self, '_gateway_watch', None):
                return
            self._gateway_preview = None
            if watcher is not None and reason == 'network':
                try:
                    from proxy_workbench.vpn.wake import interrupt
                    interrupt(self, 'network')
                except Exception:
                    # DeliveryGuard keeps delivery blocked on failure. Still
                    # revoke the independent LAN grant, without logging secrets.
                    import logging
                    logging.getLogger('proxy_workbench.gui').error('vpn_interrupt_failed')
            runner = getattr(self, 'gateway', None)
            if runner is None or getattr(self, '_gateway_closing', False):
                return
            # A native wake, a clock gap and a route change may describe the
            # same transition. A live LAN grant is always revoked first.
            # Some monotonic clocks pause during sleep. A long sleep must
            # never be mistaken for a second notification of the same wake.
            age = time.time() - getattr(self, '_gateway_restarted', -math.inf)
            recent = 0 <= age < gateway_recovery.COALESCE_SECONDS
            if recent and not runner.lan and reason != 'failure':
                return
            try:
                self.stop_gateway(recovering=True)
            except ValueError:
                self._gateway_notice('stalled', runner.port)
                return
            # Stop can arrive while shutdown is draining under this lock,
            # or have timed out earlier while the loop was unresponsive.
            if getattr(runner, '_owner_stopping', False):
                return
            if runner.lan:
                self._gateway_network_reset = True
            if reason == 'failure' and recent:
                # A replacement that failed immediately needs operator
                # attention instead of an endless restart loop.
                self._gateway_notice('failed', runner.port)
                return
            deadline = time.monotonic() + gateway_recovery.REBIND_SECONDS
            while True:
                try:
                    self._open_gateway()
                    break
                except ValueError:
                    # The bind failure already carries the attempted port. This port was ours a
                    # moment ago, and a process that is just starting can still hold a copy of it.
                    notice = getattr(self, '_gateway_recovery', None) or {}
                    if notice.get('code') != 'occupied' or time.monotonic() >= deadline:
                        return
                    time.sleep(gateway_recovery.REBIND_STEP)
            self._gateway_restarted = time.time()
            self._gateway_notice(reason, self.gateway.port)

    def _watch_gateway(self, runner, stop, addresses):
        from proxy_workbench.gateway.rotation.settings import desk
        heartbeat = gateway_recovery.Heartbeat()
        while not stop.wait(gateway_recovery.CHECK_INTERVAL):
            if addresses:
                try:
                    current = self._gateway_addresses()
                except (OSError, ValueError):
                    current = ()
                if current != addresses:
                    self.gateway_network_changed(stop)
                    continue
            result = heartbeat.check(runner)
            if result == 'failure':
                self._restart_gateway(result, stop)
            elif result == 'stalled':
                with self.mutex:
                    if not stop.is_set() and (getattr(self, '_gateway_recovery', None) or {}).get('code') != result:
                        self._gateway_notice(result, runner.port)
            with suppress(Exception):    # A failure here must not end the watch over the listener.
                desk(self).follow(runner)

    def recover_gateway(self, payload):
        """Retry the failing local port or explicitly ask the OS for a free one."""
        with self.mutex:
            notice = getattr(self, '_gateway_recovery', None) or {}
            if (not isinstance(payload, dict) or set(payload) != {'port', 'free_port'}
                    or type(payload['port']) is not int or type(payload['free_port']) is not bool
                    or notice.get('code') not in ('occupied', 'failed')
                    or payload['port'] != notice.get('port')
                    or getattr(self, 'gateway', None) is not None
                    or getattr(self, '_gateway_closing', False)):
                raise ValueError(tr('Обновите состояние шлюза.', 'Refresh the gateway status.'))
            self._open_gateway(free_port=payload['free_port'])
            return dict(port=self.gateway.port, address=self.gateway_state()['address'])

    def local_gateway_profile(self, payload):
        """Export the actual local socket only. Never copy a gateway credential."""
        with self.mutex:
            runner = getattr(self, 'gateway', None)
            if (not isinstance(payload, dict) or set(payload) != {'kind', 'port'}
                    or type(payload['port']) is not int or payload['kind'] not in ('pac', 'clash')
                    or not runner or runner.port != payload['port'] or runner.lan
                    or runner.listen_host != '127.0.0.1' or not runner.thread.is_alive()
                    or not runner.server.is_serving()
                    or getattr(self, '_gateway_closing', False)):
                raise ValueError(tr('Обновите состояние шлюза.', 'Refresh the gateway status.'))
            return dict(text=gateway_recovery.local_profile(runner.port, payload['kind']))

    def _reserved_group_ports(self):
        # Called from a group listener thread. Never wait for the UI's
        # lifecycle lock while another thread may be shutting down a listener.
        personal = getattr(self, '_personal', None)
        return {p for p in (getattr(getattr(self, 'gateway', None), 'port', None),
                            getattr(personal.listener, 'port', None) if personal is not None else None,
                            getattr(self, '_gui_port', None), getattr(self, '_api_port', None)) if p}

    def groups(self):
        from proxy_workbench.gateway.group_ports import GroupPorts, GroupPortError
        with self.mutex:
            if getattr(self, '_gateway_closing', False):
                raise GroupPortError('closed')
            if self.group_ports is None:
                self.group_ports = GroupPorts(self.data, other_ports=self._reserved_group_ports)
            return self.group_ports

    def group_network_lab(self):
        from proxy_workbench.gateway.group_network_lab import GroupNetworkLab

        with self.mutex:
            groups = self.groups()
            if self._group_lab is None:
                self._group_lab = GroupNetworkLab(groups)
            return self._group_lab

    def gateway_connections(self, payload):
        """One listener per request. Never hold a desktop lock across the loop wait."""
        if payload == {'action': 'groups'}:
            groups = self.group_ports
            return dict(groups=groups.active_groups(include_binding=True) if groups else [])
        action = payload.get('action')
        target = payload.get('gateway')
        if action not in ('list', 'applications', 'close', 'preview') or target not in ('pool', 'private', 'group'):
            raise ValueError
        fields = {'gateway', 'action'}
        if target == 'group':
            fields.add('group_id')
            group_id = payload.get('group_id')
            if not isinstance(group_id, str) or not re.fullmatch('[a-f0-9]{16}', group_id):
                raise ValueError
        if action == 'preview':
            address, binding = payload.get('target'), payload.get('binding')
            if (target != 'group' or set(payload) != fields | {'binding', 'target'}
                    or type(binding) is not str or not re.fullmatch('[a-f0-9]{32}', binding)
                    or type(address) is not str or not 1 <= len(address) <= 254 or '/' in address):
                raise ValueError
            groups = self.group_ports
            return dict(decision=groups.preview_route(group_id, binding, address) if groups else None)
        if action == 'close':
            fields.update(('id', 'confirm'))
            identity = payload.get('id')
            if (payload.get('confirm') is not True or not isinstance(identity, str)
                    or not re.fullmatch('[a-f0-9]{32}', identity)):
                raise ValueError
        if set(payload) != fields:
            raise ValueError

        if target == 'group':
            listener = self.group_ports
            args = (group_id,)
        else:
            args = ()
            if target == 'private':
                with self.personal.lock:
                    listener = self.personal.listener
            else:
                with self.mutex:
                    listener = getattr(self, 'gateway', None)
        if action == 'close':
            return dict(closed=bool(listener and listener.close_connection(*args, identity)))
        options = dict(applications=True) if action == 'applications' else {}
        result = dict(connections=listener.live_connections(*args, **options) if listener else [])
        if target == 'group':
            result['binding'] = listener.route_binding(group_id) if listener else None
        return result

    def gateway_traffic(self):
        runner = getattr(self, 'gateway', None)
        result = dict(pool=runner.gateway.traffic_snapshot(include_proxies=True) if runner else None,
                      private=None)
        with self.personal.lock:
            listener = self.personal.listener
            if listener:
                result['private'] = listener.gateway.traffic_snapshot()
        return result

    def gateway_state(self, published=None):
        """Everything the connect page needs, and nothing it must not publish.

        The QR and the copy address carry the gateway password only.  The GUI
        session token and the API token are different identities (defect 18,
        F17) and must never appear here, in a file, or in a log.
        """
        runner = getattr(self, 'gateway', None)
        if runner is None:
            return None
        snapshot = runner.server.gateway.pool.snapshot(top=5)
        host = getattr(runner, 'display_host', '127.0.0.1')
        bind_host = getattr(runner, 'host', '127.0.0.1')
        address = f'[{host}]:{runner.port}' if ':' in host else f'{host}:{runner.port}'
        token = getattr(runner, 'token', None)
        # A phone can use the QR only when the listener is reachable beyond
        # this computer.  The question is answered by the listener itself, not
        # by the address that was asked for: `--lan` with the default address
        # listens on the wildcard, so `runner.host` is still `127.0.0.1` while
        # the socket is already in the network -- and a QR that refuses to
        # appear for a listener a phone can reach is the exact lie F17 is
        # about.  `reachable_from_lan` is `bind.lan and not bind.local and
        # token`, so a passwordless LAN listener is not advertised either.
        listen_host = getattr(runner, 'listen_host', bind_host)
        mobile_ready = bool(getattr(runner.gateway, 'reachable_from_lan', False))
        copy_address = address
        if token:
            copy_address = f'http://workbench:{quote(token, safe="")}@{address}'
        published = self.export_status() if published is None else published
        binding = dict(generation=published.get('generation'),
                       published_at=published.get('published_at') or published.get('generated_at'),
                       expires_at=published.get('expires_at'),
                       state=published.get('state'), state_detail=published.get('state_detail'),
                       state_detail_label=state_detail_text(published.get('state_detail')),
                       scope=published.get('scope') or {},
                       available=published.get('available', 0))
        return dict(snapshot, address=address, copy_address=copy_address, bind_host=bind_host,
                    listen_host=listen_host, lan=bool(getattr(runner, 'lan', False)),
                    lan_reset=bool(getattr(self, '_gateway_network_reset', False)),
                    mobile_ready=mobile_ready, udp_supported=False,
                    username='workbench' if token else None,
                    password=token if token else None, proxies=snapshot['available'],
                    binding=binding, transport=['http', 'socks5'],
                    probe_note=tr('Лента и быстрый тест — это пробы Workbench, а не трафик вашего клиента.',
                                  'The live feed and the quick test are Workbench probes, not your client traffic.'),
                    disconnect_hint=tr('Отключение: уберите прокси в приложении или остановите ротирующий прокси.',
                                       'To disconnect: remove the proxy in your app, or stop the rotating proxy.'))

    def _open_gateway(self, addresses=(), *, interface=None, password=None, free_port=False, review=None):
        """Caller holds the lifecycle lock. A normal start is always local."""
        from proxy_workbench.gateway import server as gateway
        from .app import threading, time
        bind = getattr(self, 'gateway_bind', None)
        if not bind or getattr(self, '_gateway_closing', False):
            raise ValueError('Ротирующий прокси отключён при запуске приложения (--no-gateway).')
        options = {}
        if addresses:
            if interface is None and len(addresses) == 1:
                interface = next(iter(addresses))
            if interface is None:
                raise ValueError(tr('Укажите адрес адаптера через --gateway-interface.',
                                    'Choose an adapter address with --gateway-interface.'))

            def validate_scope():
                if (interface not in addresses or addresses != self._gateway_addresses()
                        or (review and not gateway_recovery.review_current(review))):
                    raise ValueError(tr('Адрес сети изменился.', 'The network address has changed.'))

            validate_scope()
            if isinstance(addresses, dict):
                options['lan_check'] = validate_scope
            password = password or gateway.new_gateway_token()
        try:
            runner = gateway.Background(self.data, bind['host'], 0 if free_port else bind['port'],
                                        token=password or self.gateway_token,
                                        binding=self.gateway_binding(), lan=bool(addresses), interface=interface,
                                        **options)
        except (OSError, ValueError, RuntimeError) as exc:
            port = bind['port']
            occupied = not free_port and gateway_recovery.port_busy(exc)
            self._gateway_notice('occupied' if occupied else 'failed', port)
            if occupied:
                raise ValueError(tr(f'Порт {port} занят. Шлюз не запущен.',
                                    f'Port {port} is in use. The gateway did not start.')) from None
            raise ValueError(tr('Не удалось запустить шлюз. Проверьте порт и адрес.',
                                'Could not start the gateway. Check the port and address.')) from None
        self._gateway_recovery = None
        self._gateway_restarted = -math.inf
        self.gateway = runner
        bind['port'] = runner.port
        if addresses:
            self._local_gateway_token, self.gateway_token = self.gateway_token, password
            self._gateway_network_reset = False
        self._gateway_watch = threading.Event()
        try:
            # Pool loading and binding can take time. Revalidate before
            # publishing the password, and retire a stale listener immediately.
            if addresses:
                try:
                    validate_scope()
                except (ValueError, OSError):
                    self.stop_gateway()
                    raise
            threading.Thread(target=self._watch_gateway, args=(runner, self._gateway_watch, addresses),
                             daemon=True, name='gateway-health').start()
            if 'lan_check' in options:
                runner._lan_tick = time.time()
                runner.gateway.lan_active = lambda: gateway_recovery.lan_current(runner)
        except RuntimeError:
            self.stop_gateway()
            self._gateway_notice('failed', bind['port'])
            raise ValueError('Не удалось запустить наблюдение за сетью.') from None
        from proxy_workbench.gateway.rotation.settings import desk
        desk(self).opened(runner)
        self.live_state.wake()

    def start_gateway(self):
        with self.mutex:
            if getattr(self, 'gateway', None) is None:
                self._open_gateway()
            return self.gateway_state()

    def stop_gateway(self, *, recovering=False):
        """A stop revokes LAN approval. Restarting never reopens a shared socket."""
        # Publish manual intent before waiting behind an in-progress recovery.
        # The marker belongs to this listener only. A new Start is independent.
        requested = None if recovering else getattr(self, 'gateway', None)
        if requested is not None:
            requested._owner_stopping = True
        with self.mutex:
            runner = getattr(self, 'gateway', None)
            if runner is None:
                if requested is not None and getattr(requested, '_closed', False):
                    return dict(stopped=True, address=None)
                raise ValueError('Ротирующий прокси не запущен.')
            if not recovering:
                runner._owner_stopping = True
            self._gateway_preview = None
            try:
                gateway_recovery.close_runner(runner)
            except Exception:
                raise ValueError('Не удалось остановить ротирующий прокси.') from None
            if getattr(self, '_gateway_watch', None) is not None:
                self._gateway_watch.set()
                self._gateway_watch = None
                if runner.lan:
                    self.gateway_token = self._local_gateway_token
            self.gateway = None
            self._gateway_recovery = None
            self.live_state.wake()
        return dict(stopped=True, address=None)

    def new_gateway_password(self):
        """Replace the saved password. A running listener starts again, so the old one stops working at once."""
        from proxy_workbench.gateway import password as gateway_password
        with self.mutex:
            if self.gateway_password_given:
                raise ValueError(tr('Пароль задан при запуске: параметром --gateway-token или переменной '
                                    'PROXY_WORKBENCH_GATEWAY_TOKEN. Измените его там.',
                                    'The password was set at the start, with --gateway-token or the variable '
                                    'PROXY_WORKBENCH_GATEWAY_TOKEN. Change it there.'))
            runner = getattr(self, 'gateway', None)
            if runner is not None and runner.lan:
                raise ValueError(tr('Сначала выключите доступ из сети. У него свой пароль.',
                                    'Turn off access from the network first. It has a password of its own.'))
            try:
                self.gateway_token = gateway_password.renew(self.data)
            except OSError:
                raise ValueError(tr('Не удалось сохранить новый пароль. Проверьте доступ к папке данных.',
                                    'Could not save the new password. Check access to the data folder.')) from None
            if runner is not None:
                self.stop_gateway()
                self.start_gateway()
        return dict(renewed=True)

    def gateway_passwords(self):
        """The password in use and, while the network has access, also the saved one."""
        return {self.gateway_token, getattr(self, '_local_gateway_token', self.gateway_token)}

    # --- gateway binding ----------------------------------------------------

    def gateway_settings(self):
        """The pool and profile the user bound the listener to."""
        stored = self.gateway_config.read() or {}
        known = {'pool_id': str(stored.get('pool_id') or ''),
                 'generation': str(stored.get('generation') or '') or None,
                 'profile_id': str(stored.get('profile_id') or '') or None,
                 'profile_revision': stored.get('profile_revision'),
                 'policy': stored.get('policy') if isinstance(stored.get('policy'), dict) else {}}
        return known

    def gateway_binding(self):
        """The `gateway.Binding` the settings describe, or None."""
        from proxy_workbench.gateway import server as gateway
        settings = self.gateway_settings()
        if not any((settings.get('pool_id'), settings.get('generation'),
                    settings.get('profile_id'), settings.get('profile_revision'))):
            return None
        revision = settings.get('profile_revision')
        try:
            revision = int(revision) if revision is not None else None
        except (TypeError, ValueError):
            revision = None
        return gateway.Binding(pool_id=settings['pool_id'] or 'default',
                               generation=settings.get('generation') or None,
                               profile_id=settings.get('profile_id') or None,
                               profile_revision=revision,
                               policy=dict(settings.get('policy') or {}))

    def gateway_options(self):
        """What the gateway page can bind to: pools, profiles, generations."""
        body = dict(bindings=self.gateway_settings(),
                    active_profile=self.active_profile_id() or None,
                    pools=[], profiles=[], generations=[])
        try:
            from proxy_workbench.proxies.checks import engine as core
            with core.Workbench(self.data) as workbench:
                body['pools'] = [{'id': item.id, 'desired': item.desired,
                                  'collection_id': item.collection_id}
                                 for item in workbench.pools().list()]
                body['profiles'] = self.profile_options(workbench.conn)
        except (OSError, ValueError, sqlite3.Error):
            pass
        status = self.export_status()
        body['generations'] = [item for item in (status.get('generation') or '',) if item]
        return body

    def gateway_configure(self, payload):
        """Bind the listener to a pool and a profile, or unbind it."""
        payload = payload or {}
        settings = self.gateway_settings()
        if payload.get('reset'):
            self.gateway_config.write({})
            settings = self.gateway_settings()
        else:
            pool_id = str(payload.get('pool_id') or '')
            if pool_id and pool_id != 'default':
                try:
                    from proxy_workbench.proxies.checks import engine as core
                    with core.Workbench(self.data) as workbench:
                        if workbench.pools().get(pool_id) is None:
                            raise ValueError('Пул не найден: ' + pool_id)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    if isinstance(exc, ValueError):
                        raise
            revision = payload.get('profile_revision')
            try:
                revision = int(revision) if revision not in (None, '', 0) else None
            except (TypeError, ValueError):
                raise ValueError('Ревозия профиля должна быть числом.') from None
            settings = {'pool_id': pool_id or 'default',
                        'generation': str(payload.get('generation') or '') or None,
                        'profile_id': str(payload.get('profile_id') or '') or None,
                        'profile_revision': revision,
                        'policy': payload.get('policy') if isinstance(payload.get('policy'), dict) else {}}
            self.gateway_config.write(settings)
        running = getattr(self, 'gateway', None)
        restarted = False
        applied = None
        if running is not None:
            bind = getattr(self, 'gateway_bind', None)
            if bind is not None:
                # The binding is applied on the live listener first.  A restart
                # used to be the only path, so an empty pool produced a 502 for
                # the client that was connected and the person had no way to
                # tell "the pool is empty" from "the gateway is broken".
                # `set_binding` reports how many rows the new binding can
                # serve right now, which is the honest answer either way.
                try:
                    applied = running.set_binding(self.gateway_binding())
                except (ValueError, OSError, RuntimeError) as exc:
                    raise ValueError('Не удалось применить привязку на живом шлюзе: %s' % exc) from None
                if not isinstance(applied, dict) or 'rows' not in applied:
                    # An older listener without the live path still gets the
                    # choice, by rebuilding it.
                    self.stop_gateway()
                    try:
                        self.start_gateway()
                    except ValueError as exc:
                        raise ValueError(str(exc)) from None
                    restarted = True
                    applied = None
        return dict(bindings=self.gateway_settings(), restarted=restarted, applied=applied,
                    rows=(applied or {}).get('rows'),
                    empty=bool(applied) and not applied.get('rows'),
                    gateway=self.gateway_state())
