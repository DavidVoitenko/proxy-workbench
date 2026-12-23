"""Private desk listener setup, reservations and usage settlement."""
from __future__ import annotations

from ..checks import engine
from proxy_workbench.base import secrets as vaults


class PersonalListenerMixin:
    """Keep listener lifetime and accounting tied to the selected private access."""

    def _open_listener(self, items, body, *, port=0, upstream_dns=None, network_handoff=None,
                       udp_associate=None, pac_guard=None, protected=False, client_timeout=None, client_limit=None, via=None):
        from .desk import PersonalError, _provider_name
        from . import blocklist as personal_blocklist, usage as personal_usage
        from ..providers import budget as provider_budget
        from .gateway import MediaFilter, PersonalListener, asset_cache_from_request
        if self.listener or len(items) != 1 or body.get('confirm') is not True:
            raise PersonalError('confirmation_required')
        if self._listener_usage is not None:
            raise PersonalError('device_usage_unavailable')
        if pac_guard is not None and ('device_id' in body or 'asset_cache_origins' in body
                                      or udp_associate is not None or upstream_dns is not None
                                      or network_handoff is not None):
            raise PersonalError('invalid_request')
        if {'blocklist', 'blocklist_path', 'path', 'file'} & body.keys():
            raise PersonalError('invalid_request')
        try:
            media_filter = MediaFilter.from_request(body)
        except ValueError:
            raise PersonalError('invalid_request') from None
        try:
            domain_blocklist = personal_blocklist.from_request(body)
        except personal_blocklist.BlocklistChanged:
            raise PersonalError('blocklist_changed') from None
        item = items[0]
        if not item['auth'] or item['status'] != 'passed' or (item.get('history') or {}).get('quarantined'):
            raise PersonalError('check_first')
        listener_options = {}
        if via is not None:
            if not protected or set(body) != {'confirm'}:
                raise PersonalError('invalid_request')
            listener_options['via'] = via
        if 'backlog' in body or 'prefer_connect' in body or 'broker_limits' in body:
            backlog = body.get('backlog', 100)
            prefer_connect = body.get('prefer_connect', False)
            if (type(backlog) is not int or not 1 <= backlog <= 100 or type(prefer_connect) is not bool
                    or protected or network_handoff is not None or udp_associate is not None or pac_guard is not None
                    or 'device_id' in body or 'asset_cache_origins' in body
                    or prefer_connect and not item['proxy'].startswith(('http://', 'https://'))):
                raise PersonalError('invalid_request')
            listener_options = dict(backlog=backlog, prefer_connect=prefer_connect)
            if 'broker_limits' in body:
                from proxy_workbench.gateway.rotation.broker_limits import Limits
                try:
                    listener_options['broker_limits'] = Limits.parse(body['broker_limits'])
                except ValueError:
                    raise PersonalError('invalid_request') from None
        provider_key = _provider_name(item['provider']).casefold()
        provider_limit = self._admission_limits(items).get(provider_key)
        from proxy_workbench.base.traffic_budget import TrafficBudget
        budget = None
        enforce = body.get('hard_limit', True)
        if type(enforce) is not bool:
            raise PersonalError('invalid_request')
        if enforce and item['limit_mb']:
            charged = max(item['traffic_bytes'], item.get('reserved_bytes', 0))
            budget = TrafficBudget(item['limit_mb'] * 1_000_000, used_bytes=charged)
            if budget.exhausted:
                raise PersonalError('budget_exhausted')
        store = self._store(item['storage'])
        access = self._access(store, item)
        endpoint = vaults.parse_endpoint(item['proxy'], normalizer=engine.normalize_custom)
        try:
            asset_cache = asset_cache_from_request(body, endpoint, access, item.get('country'))
        except ValueError:
            raise PersonalError('invalid_request') from None
        rules = engine.load_local_denylist(self.path.parent)
        if rules.error or rules.match(endpoint.canonical):
            raise PersonalError('blocked')
        store.conn.execute('CREATE TABLE IF NOT EXISTS private_traffic('
                           'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)')
        store.conn.execute('CREATE TABLE IF NOT EXISTS private_holds('
                           'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, ceiling INTEGER NOT NULL)')
        with store.resolve(access.id, access_revision=item['revision']):
            pinned = None
            with store.conn:
                store.conn.execute('BEGIN IMMEDIATE')
                if 'device_id' in body:
                    from proxy_workbench.gateway import listener_usage
                    pinned = listener_usage.binding(self, body, item, store, access)
                reservation = provider_budget.reserve(
                    self, item['storage'], provider_key, budget, access_id=access.id, revision=item['revision'])
                usage_id = personal_usage.begin(
                    store.conn, item['provider'], access_id=access.id, revision=item['revision'], storage=item['storage'])
                if budget:
                    # Reservations are liabilities, not observed traffic.
                    store.conn.execute('INSERT OR REPLACE INTO private_holds VALUES(?,?)',
                                       (access.id, item['limit_mb'] * 1_000_000))
            if item['storage'] == 'file':
                self._save_file()
            try:
                if pinned is not None:
                    self._listener_usage = listener_usage.start(self.path.parent, pinned)
                self.listener = PersonalListener(self.path.parent, endpoint, access, store.vault, item['expires'], port=port,
                                                 device_limit=self._listener_usage.limit if self._listener_usage else None,
                                                 grant_guard=(self._listener_usage.guard if self._listener_usage
                                                              else pac_guard),
                                                 traffic_budget=budget, provider_budget=reservation, provider_key=provider_key,
                                                 provider_limit=provider_limit, media_filter=media_filter,
                                                 domain_blocklist=domain_blocklist, asset_cache=asset_cache,
                                                 upstream_dns=upstream_dns, **listener_options,
                                                 **({'client_timeout': client_timeout, 'client_limit': client_limit}
                                                    if client_timeout is not None or client_limit is not None else {}),
                                                 **({'protected': True} if protected else {}),
                                                 **({'udp_associate': udp_associate}
                                                    if udp_associate is not None else {}),
                                                 **({'network_handoff': network_handoff}
                                                    if network_handoff is not None else {}))
            except Exception:
                with store.conn:
                    store.conn.execute('BEGIN IMMEDIATE')
                    personal_usage.cancel(store.conn, usage_id)
                    if reservation is not None:
                        reservation.settle()
                    if budget:
                        self._settle_hold(store.conn, access.id, item.get('reserved_bytes'))
                if item['storage'] == 'file':
                    self._save_file()
                self._settle_listener_usage()
                raise
            self.listener.storage = item['storage']
            self.listener.usage_id = usage_id
            self.listener.accounted_bytes = 0
            self.listener.prior_hold = item.get('reserved_bytes')
            if self.listener.prior_hold is not None:
                self.listener.prior_hold = max(item['traffic_bytes'], self.listener.prior_hold)
        # PAC callers publish only after their readiness probe. A full
        # listing would also initialize the OS vault for a file-only job.
        if pac_guard is None and not protected:
            return self.listing()

    @staticmethod
    def _settle_hold(conn, access_id, prior):
        if prior is None:
            conn.execute('DELETE FROM private_holds WHERE id=?', (access_id,))
        else:
            conn.execute('INSERT OR REPLACE INTO private_holds VALUES(?,?)', (access_id, prior))

    def _settle_listener_usage(self):
        if self._listener_usage is not None:
            self._listener_usage.finish()
            self._listener_usage = None

    def _close_listener(self):
        from .desk import PersonalError
        listener = self.listener
        if listener is None:
            self._settle_listener_usage()
            return
        # A Windows PAC port has no stored account, usage row or budget hold.
        from proxy_workbench.network.corporate.pac_port import KerberosListener
        if isinstance(listener, KerberosListener):
            listener.close()
            if listener.thread.is_alive():
                raise PersonalError('busy')
            self.listener = None
            return
        if getattr(listener, 'scrapoxy_members', None):
            listener.close()
            if listener.thread.is_alive():
                raise PersonalError('busy')
            listener.settle(self)
            self.listener = None
            return
        udp = getattr(listener, '_udp_associate', None)
        if udp is not None:
            udp.stop()
        stopped = False
        try:
            listener.close()
            if listener.thread.is_alive():
                raise PersonalError('busy')
            stopped = True
        finally:
            conn = self._db[listener.storage]
            observed = listener.total_bytes()
            delta = max(0, observed - listener.accounted_bytes)
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('INSERT INTO private_traffic(id,bytes) VALUES(?,?) '
                             'ON CONFLICT(id) DO UPDATE SET bytes=bytes+excluded.bytes',
                             (listener.access_id, delta))
                if stopped:
                    if listener.provider_budget is not None:
                        listener.provider_budget.settle()
                    if listener.usage_id is not None or self._listener_usage is not None:
                        counts = listener.final_usage()
                        if self._listener_usage is not None:
                            self._listener_usage.capture(counts, observed)
                        if listener.usage_id is not None:
                            from . import usage as personal_usage
                            personal_usage.settle(conn, listener.usage_id, counts, observed)
                    prior = listener.prior_hold
                    self._settle_hold(conn, listener.access_id, None if prior is None else prior + observed)
            listener.accounted_bytes += delta
            if stopped:
                self.listener = None
                self._settle_listener_usage()
