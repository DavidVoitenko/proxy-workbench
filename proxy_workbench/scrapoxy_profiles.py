"""One loopback socket. Each approved pair owns a fixed private route and meter."""
from __future__ import annotations

import time

from . import (file_vault, gateway, personal, personal_usage, provider_budget,
               proxytool as engine, secrets as vaults, vpn_personal)
from .personal_gateway import PersonalListener, _PrivateGateway
from .traffic_budget import TrafficBudget


class _Profile:
    storage = 'file'
    accounted_bytes = 0

    def __init__(self, desk, store, line, row):
        self.line = line
        self.username = f'workbench-{line}'
        self.row = row
        self.deadline = time.monotonic() + (row['checked_at'] + vpn_personal.MAX_AGE - time.time())
        self.access = desk._access(store, row)
        self.endpoint = vaults.parse_endpoint(row['proxy'], normalizer=engine.normalize_custom)
        self.prior_hold = row.get('reserved_bytes')
        charged = max(self.prior_hold or 0, row['traffic_bytes'])
        self.budget = None
        if row['limit_mb']:
            self.budget = TrafficBudget(row['limit_mb'] * 1_000_000, used_bytes=charged)
            if self.budget.exhausted:
                raise personal.PersonalError('budget_exhausted')

    def fresh(self):
        return time.monotonic() < self.deadline and vpn_personal.observed_country(self.row) == self.row['country']

    def reserve(self, desk, shared):
        conn = desk._db['file']
        key, revision = self.access.id, self.row['revision']
        login = provider_budget.reserve_login(desk, 'file', 'scrapoxy', self.budget, key, revision)
        self.provider_budget = provider_budget.LoginReservation(None, login) if login else None
        if login:
            self.budget = login.budget
        if shared:
            self.budget = (provider_budget._PairedBudget(shared.budget, self.budget)
                           if self.budget else shared.budget)
        self.usage = personal_usage.begin(conn, 'Scrapoxy', storage='file', access_id=key, revision=revision)
        if self.row['limit_mb']:
            conn.execute('INSERT OR REPLACE INTO private_holds VALUES(?,?)',
                         (key, self.row['limit_mb'] * 1_000_000))

    def total_bytes(self):
        counts = self.route.traffic_snapshot()['total']
        return counts['bytes_up'] + counts['bytes_down']

    def finish(self, desk, conn, cancel):
        key = self.access.id
        if self.provider_budget:
            self.provider_budget.settle()
        prior = self.prior_hold
        if cancel:
            personal_usage.cancel(conn, self.usage)
        else:
            observed = self.total_bytes()
            conn.execute('INSERT INTO private_traffic(id,bytes) VALUES(?,?) '
                         'ON CONFLICT(id) DO UPDATE SET bytes=bytes+excluded.bytes', (key, observed))
            personal_usage.settle(conn, self.usage, self.route._traffic.billing_counts(), observed)
            if prior is not None:
                prior = max(prior, self.row['traffic_bytes']) + observed
        desk._settle_hold(conn, key, prior)


class _Route(_PrivateGateway):
    """Check again after queuing, immediately before reading the provider login."""

    def _read_access(self):
        try:
            self.vault.require_current(self.unlock_id)
        except (OSError, file_vault.VaultError):
            raise gateway.UpstreamError('NO_PROXIES') from None
        if not self.profile.fresh():
            raise gateway.UpstreamError('NO_PROXIES')
        return super()._read_access()


class _GroupGateway(_PrivateGateway):
    """Reuse the normal auth parser, backoff, client cap and shutdown on the shared port."""

    def __init__(self, data, bind, profiles, **options):
        super().__init__(data, bind, **options)
        # No default route or public cache. Only authenticated clients can reach a member.
        self.pool.source_rows = []
        self.profiles = {}
        for profile in profiles:
            route = _Route(data, bind, profile.endpoint, profile.access, self.vault, profile.row['expires'],
                           self.slots, traffic_budget=profile.budget, client_token=gateway.new_gateway_token())
            route.profile = profile
            route.unlock_id = self.vault.unlock_id
            profile.route = route
            self.profiles[profile.username.encode()] = profile

    def _client_authenticated(self, user, password, writer):
        profile = self.profiles.get(user)
        if profile is None or not profile.route.password_ok(password, writer) or not profile.fresh():
            return False
        # The handshake can run in a child task. The per-client object is shared
        # with its relay, never with another request or a different login.
        self._client.get().scrapoxy_route = profile.route
        return True

    async def _connect_request(self, *args, **options):
        route = self._client.get().scrapoxy_route
        if self.shutting_down or not route.profile.fresh():
            raise gateway.UpstreamError('NO_PROXIES')
        return await route._connect_request(*args, **options)

    async def relay(self, *args, **options):
        await self._client.get().scrapoxy_route.relay(*args, **options)


def _settle(desk, profiles, shared, *, cancel=False):
    conn = desk._db['file']
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        for profile in profiles:
            profile.finish(desk, conn, cancel)
        if shared:
            shared.settle()


class _Listener(PersonalListener):
    storage = 'file'

    def __init__(self, desk, profiles, shared, port, limit):
        self.scrapoxy_members = {p.access.id: p for p in profiles}
        first = profiles[0]
        super().__init__(desk.path.parent, first.endpoint, first.access, desk._file, first.row['expires'],
                         port=port, protected=True, provider_budget=shared, provider_key='scrapoxy',
                         provider_limit=limit)
        self.prior_hold = first.prior_hold
        self.accounted_bytes = 0

    def _make_gateway(self, data, bind, **options):
        return _GroupGateway(data, bind, self.scrapoxy_members.values(), **options)

    def settle(self, desk):
        _settle(desk, self.scrapoxy_members.values(), self.provider_budget)

    def info(self):
        return dict(super().info(), group_size=len(self.scrapoxy_members))


def open_profiles(desk, selected, port):
    """Caller holds the desk lock and has validated the saved group and every receipt."""
    if desk._listener_usage is not None:
        raise personal.PersonalError('device_usage_unavailable')
    rules = engine.load_local_denylist(desk.path.parent)
    if rules.error or any(rules.match(row['proxy']) for row in selected.values()):
        raise personal.PersonalError('blocked')
    limit = desk._admission_limits(list(selected.values())).get('scrapoxy')
    store = desk._store('file')
    profiles = [_Profile(desk, store, n, row) for n, row in selected.items()]
    conn = store.conn
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS private_traffic('
                     'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS private_holds('
                     'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, ceiling INTEGER NOT NULL)')
        shared = provider_budget.reserve(desk, 'file', 'scrapoxy', None)
        for profile in profiles:
            profile.reserve(desk, shared)
    desk._save_file()
    try:
        desk.listener = _Listener(desk, profiles, shared, port, limit)
    except Exception:
        _settle(desk, profiles, shared, cancel=True)
        desk._save_file()
        raise
