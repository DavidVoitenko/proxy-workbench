"""One loopback socket. Each approved pair owns a fixed private route and meter."""
from __future__ import annotations

from collections import Counter
import secrets
import threading
import time

from proxy_workbench.base import file_vault, secrets as vaults
from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import desk as personal, usage as personal_usage
from proxy_workbench.proxies.providers import budget as provider_budget
from proxy_workbench.proxies.checks import engine
from proxy_workbench.vpn import personal as vpn_personal
from proxy_workbench.proxies.own.gateway import PersonalListener, _PrivateGateway
from proxy_workbench.base.traffic_budget import TrafficBudget


class _Profile:
    storage = 'file'
    accounted_bytes = 0

    def __init__(self, desk, store, line, row, *, no_login=False):
        self.line = line
        self.username = f'workbench-{line}'
        self.row = row
        self.publish(row)
        self.access = desk._access(store, row)
        if no_login != (self.access.mode == vaults.MODE_NONE) or no_login == row['auth']:
            raise personal.PersonalError('scrapoxy_stale')
        self.no_login = no_login
        self.endpoint = vaults.parse_endpoint(row['proxy'], normalizer=engine.normalize_custom)
        self.prior_hold = row.get('reserved_bytes')
        charged = max(self.prior_hold or 0, row['traffic_bytes'])
        self.budget = None
        if row['limit_mb']:
            self.budget = TrafficBudget(row['limit_mb'] * 1_000_000, used_bytes=charged)
            if self.budget.exhausted:
                raise personal.PersonalError('budget_exhausted')

    def publish(self, row):
        # The gateway thread reads one snapshot. Never change the approved country,
        # account or budget when replacing an observation.
        code = vpn_personal.observed_country(row)
        until = row['checked_at'] + vpn_personal.MAX_AGE if code else 0
        state = 'failed'
        if code:
            state = 'fresh' if code == self.row['country'] else 'changed'
        self.evidence = state, row, time.monotonic() + (until - time.time())

    def status(self):
        state, row, deadline = self.evidence
        if state == 'fresh' and (time.monotonic() >= deadline or
                                  vpn_personal.observed_country(row) != self.row['country']):
            state = 'stale'
        result = dict(line=self.line, state=state)
        if state == 'fresh':
            result['until'] = row['checked_at'] + vpn_personal.MAX_AGE
        if state == 'changed':
            result['country'] = row['country']
        return result

    def fresh(self):
        return self.status()['state'] == 'fresh'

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
        if self.profile.no_login:
            access = self.access
            if (access.mode != vaults.MODE_NONE or access.secret_ref is not None
                    or access.access_revision != self.profile.row['revision']):
                raise gateway.UpstreamError('NO_PROXIES')
            with vaults.ResolvedAccess(access, vaults.MODE_NONE, '', '') as resolved:
                return vaults.transport_credentials(access, resolved, scheme=self.endpoint.scheme)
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
        evidence = route.profile.evidence
        lease, stream = await route._connect_request(*args, **options)
        # A check may have started while waiting for the upstream CONNECT reply.
        if self.shutting_down or evidence is not route.profile.evidence or not route.profile.fresh():
            route._discard(lease, stream)
            raise gateway.UpstreamError('NO_PROXIES')
        return lease, stream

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
        self.check_stop = None
        self.scrapoxy_members = {p.access.id: p for p in profiles}
        first = profiles[0]
        super().__init__(desk.path.parent, first.endpoint, first.access, desk._file, first.row['expires'],
                         port=port, protected=True, provider_budget=shared, provider_key='scrapoxy',
                         provider_limit=limit)
        self.prior_hold = first.prior_hold
        self.accounted_bytes = 0

    def _make_gateway(self, data, bind, **options):
        return _GroupGateway(data, bind, self.scrapoxy_members.values(), **options)

    def close(self):
        if self.check_stop is not None:
            self.check_stop.set()
        super().close()

    def settle(self, desk):
        _settle(desk, self.scrapoxy_members.values(), self.provider_budget)

    def info(self):
        return dict(super().info(), group_size=len(self.scrapoxy_members))


def open_profiles(desk, selected, port, *, no_login=frozenset()):
    """Caller holds the desk lock and has validated the saved group and every receipt."""
    if desk._listener_usage is not None:
        raise personal.PersonalError('device_usage_unavailable')
    rules = engine.load_local_denylist(desk.path.parent)
    if rules.error or any(rules.match(row['proxy']) for row in selected.values()):
        raise personal.PersonalError('blocked')
    limit = desk._admission_limits(list(selected.values())).get('scrapoxy')
    store = desk._store('file')
    profiles = [_Profile(desk, store, n, row, no_login=n in no_login) for n, row in selected.items()]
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


def live(desk, body):
    """Owner requests only, independent of the two-minute import preview."""
    listener = desk.listener
    recheck = body['action'] == 'recheck-group-port'
    fields = {'action', 'binding'}
    if recheck:
        fields.update(('line', 'country', 'profile', 'confirm'))
    if body.keys() != fields or (recheck and (type(body['line']) is not int or type(body['profile']) is not str)):
        raise personal.PersonalError('invalid_request')
    if (desk.closed or not isinstance(listener, _Listener) or not listener.thread.is_alive()
            or body['binding'] != listener.scrapoxy_binding):
        raise personal.PersonalError('scrapoxy_stale')
    members = listener.scrapoxy_members.values()
    if recheck:
        if body['confirm'] is not True:
            raise personal.PersonalError('confirmation_required')
        if desk.running or desk.sync.busy:
            raise personal.PersonalError('busy')
        member = next((p for p in members if p.line == body['line']), None)
        saved = listener.check_profiles.get(body['profile'])
        if not member or body['country'] != member.row['country'] or not saved:
            raise personal.PersonalError('scrapoxy_stale')
        _recheck(desk, listener, member, saved)
    return dict(rows=[p.status() for p in members])


def _recheck(desk, listener, member, saved):
    from proxy_workbench.proxies.own import profiles as personal_profiles, recovery as personal_recovery
    from . import saved as scrapoxy_saved

    scrapoxy_saved.current(desk)
    profile = {key: value for key, value in saved.items() if key != 'token'}
    if (profile not in personal_profiles.entries(desk._db) or
            profile['spec'].keys() - {'target', 'expected_status', 'contains', 'interval_min', 'exit_lookup',
                                      'ipv6_pin'}):
        raise personal.PersonalError('scrapoxy_stale')
    task, config, minutes = personal_profiles.validate(profile['spec'])
    selection = dict(ids=[member.access.id], expected_accesses=[['file', member.row['revision']]])
    items = desk._selected(selection)
    row, = items
    if row['provider'] != 'Scrapoxy' or row.get('managed') or row['status'] in ('expired', 'delete_pending'):
        raise personal.PersonalError('scrapoxy_stale')
    if row['over_limit'] or member.budget and member.budget.exhausted:
        raise personal.PersonalError('budget_exhausted')
    personal_recovery.check_delay(desk, items, config)
    if not any(personal_profiles.eligible(items, task, minutes, False, time.time())):
        raise personal.PersonalError('interval_active')
    rules = engine.load_local_denylist(desk.path.parent)
    if rules.error:
        raise personal.PersonalError('invalid_denylist')
    # Standard private checks prohibit active accounts. This narrower admission
    # accepts just one pinned member and pauses it before starting the same worker.
    desk._refresh_listener_limit()
    queue = personal._CheckQueue(items, desk._admission_limits(items), listener.slots, manual=True)
    queue.remaining = personal_recovery.Remaining(items, task, config, minutes, False)
    queue.network = personal_recovery.NetworkWindow(items, task, resuming=False)
    queue.scheduled = queue.batch = None

    def measure():
        try:
            desk._worker(items, config, rules)
            with desk.lock:
                if desk.listener is not listener or desk.closed:
                    return
                if desk.progress.get('retry_at'):
                    personal_recovery.record_delay(desk, 'file', secrets.token_bytes(16), config,
                                                   desk.progress['retry_at'])
                if (desk.stop.is_set() or desk.progress.get('error') or desk.progress['checked'] != 1
                        or queue.remaining.pending):
                    return
                scrapoxy_saved.current(desk)
                latest, = desk._selected(selection)
                if (latest['checked_at'] > (row['checked_at'] or 0) and
                        (latest.get('history') or {}).get('quarantined') is False):
                    member.publish(latest)
        except Exception:
            # Never log transport details or restore a previous pass after an error.
            with desk.lock:
                desk.progress['error'] = 'unavailable'
        finally:
            with desk.lock:
                if member.evidence[0] == 'pending':
                    member.evidence = 'failed', None, None
                listener.check_stop = None

    desk.stop.clear()
    desk.progress = dict(checked=0, total=1, skipped=0)
    desk.outcomes = Counter()
    desk._check_queue = queue
    listener.check_stop = desk.stop
    member.evidence = 'pending', None, None
    desk.worker = threading.Thread(target=measure, daemon=True, name='scrapoxy-exit-check')
    try:
        desk.worker.start()
    except RuntimeError:
        desk.worker = desk._check_queue = listener.check_stop = None
        member.evidence = 'failed', None, None
        raise personal.PersonalError('unavailable') from None
