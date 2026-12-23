"""One manually approved, in-memory pool over the existing personal desk."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re
import time
import weakref

from proxy_workbench.base import admission as core, secrets as vaults
from proxy_workbench.proxies.export import formats
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.proxies.checks import engine as proxytool
from .exits import Exit, Source, VpnError, from_personal
from proxy_workbench.proxies.own.trial_exit_quality import ExitQuality


MAX_SELECTION = 30
MAX_AGE = core.DEFAULT_MAX_AGE_SECONDS
_STORES = ('session', 'system', 'file')
_FIELDS = ('id', 'revision', 'storage')
_ID = re.compile('acc_[0-9a-f]{24}')


def _key(row):
    return tuple(row[name] for name in _FIELDS)


def _selection(rows):
    if type(rows) is not list or not 1 <= len(rows) <= MAX_SELECTION:
        raise VpnError('invalid_selection')
    keys = []
    for row in rows:
        if (type(row) is not dict or row.keys() != set(_FIELDS)
                or type(row['id']) is not str or not _ID.fullmatch(row['id'])
                or type(row['revision']) is not int or row['revision'] < 1
                or type(row['storage']) is not str or row['storage'] not in _STORES):
            raise VpnError('invalid_selection')
        keys.append(_key(row))
    if len(set(keys)) != len(keys):
        raise VpnError('invalid_selection')
    return keys


def observed_country(item, *, now=None):
    """The latest unambiguous HTTPS exit, corroborated by both local indexes."""
    now = time.time() if now is None else now
    if type(item) is not dict or item.get('status') != 'passed':
        return None
    history, stamp, code = item.get('history'), item.get('checked_at'), item.get('country')
    if (type(history) is not dict or type(item.get('revision')) is not int
            or item['revision'] < 1 or type(history.get('revision')) is not int
            or history['revision'] != item['revision'] or history.get('last_ok') != stamp
            or type(stamp) not in (int, float) or not 0 < stamp <= now or now - stamp >= MAX_AGE
            or type(code) is not str or code == 'ZZ' or not re.fullmatch('[A-Z]{2}', code)
            or history.get('country_evidence') != dict(status='confirmed', primary=code, secondary=code)):
        return None
    sites = history.get('sites')
    if not isinstance(sites, list) or not sites or not isinstance(sites[0], dict):
        return None
    site = sites[0]
    if (site.get('checked_at') != stamp or site.get('status') != 'passed'
            or not isinstance(site.get('origin'), str) or not site['origin'].startswith('https://')
            or site.get('exit_family') not in (4, 6) or site['exit_family'] != history.get('exit_family')
            or type(site.get('profile_id')) is not str or not re.fullmatch('[a-f0-9]{24}', site['profile_id'])
            or (len(sites) > 1 and (type(sites[1]) is not dict or sites[1].get('checked_at') == stamp))):
        return None
    return code


def observed_ipv6(item, *, now):
    """Bind both sides of one recent, successful HTTPS check to the current access."""
    history, at = item.get('history'), item.get('checked_at')
    if (item.get('status') != 'passed' or not item.get('proxy', '').startswith('https://')
            or type(history) is not dict or type(item.get('revision')) is not int
            or type(history.get('revision')) is not int or history['revision'] != item['revision']
            or history.get('quarantined') is not False or history.get('last_ok') != at
            or type(at) not in (int, float) or not 0 < at <= now or now - at >= MAX_AGE
            or history.get('exit_family') != 6):
        return None
    sites = history.get('sites')
    if type(sites) is not list or not sites or type(sites[0]) is not dict:
        return None
    site = sites[0]
    profile = site.get('profile_id')
    if (type(profile) is not str or not re.fullmatch('[a-f0-9]{24}', profile)
            or site.get('checked_at') != at or site.get('last_ok') != at
            or type(site.get('origin')) is not str or not site['origin'].startswith('https://')
            or any(type(other) is not dict or type(other.get('checked_at')) not in (int, float)
                   or other['checked_at'] >= at for other in sites[1:])
            or not personal_history.matches_ipv6(
                site, 'last_24h', now, target=True, exit_required=True)):
        return None
    return profile


def _safe_fields(item, now=None):
    # A provider is optional user-entered metadata. Suppress address, URL,
    # credential and token-like syntax rather than copying the whole record.
    label = item['provider']
    _, host, _ = formats.split(item['proxy'])
    if (not isinstance(label, str) or not re.fullmatch(r'[\w ()-]{1,80}', label)
            or host.casefold() in label.casefold() or re.search(r'(?:sec_|[a-z0-9_-]{32})', label, re.I)):
        label = ''
    country, latency = item['country'], item['latency_ms']
    if not isinstance(country, str) or not re.fullmatch('[A-Z]{2}', country):
        country = None
    if type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0:
        latency = None
    row = dict(id=item['id'], revision=item['revision'], storage=item['storage'], provider=label,
               country=country, latency_ms=latency, checked_at=item['checked_at'])
    verified = observed_country(item, now=now)
    if verified:
        row['verified_country'] = verified
    if observed_ipv6(item, now=time.time() if now is None else now):
        row['verified_ipv6'] = True
    # Only the last observed exit for this exact revision can inform the
    # chooser. These labels never widen the approval or enter client profiles.
    history = item.get('history') or {}
    quality = history.get('exit_quality')
    if (history.get('revision') == item['revision'] and history.get('last_ok') == item['checked_at']
            and type(quality) is dict and quality.keys() == {'network', 'denylist'}):
        try:
            row['exit_quality'] = ExitQuality.parse((quality['network'], quality['denylist']))._asdict()
        except ValueError:
            pass
    return row


@dataclass(frozen=True, slots=True)
class _Grant:
    key: tuple
    vault: weakref.ReferenceType
    connection: int
    identity: bytes

    @classmethod
    def capture(cls, item, store, access):
        # Also bind the endpoint and opaque vault reference, without retaining
        # an Access, a secret handle, credentials, or the unlocked vault.
        identity = hashlib.sha256(repr(access.as_row()).encode() +
                                  getattr(store.vault, 'unlock_id', b'')).digest()
        return cls(_key(item), weakref.ref(store.vault), id(store.conn), identity)


class _Candidates(list):
    """JSON shows only the usual chooser rows. Retain private identity proofs
    for the local grant store, independent of mutable labels or check times.
    """
    __slots__ = ('identities',)

    def __init__(self, available, now=None):
        super().__init__(_safe_fields(item, now) for _, item in available.values())
        self.identities = {key: grant.identity.hex() for key, (grant, _) in available.items()}


class PersonalPool:
    """Revalidate the complete selection under the desk lock before each use."""

    def __init__(self, desk: personal.PersonalDesk, *, clock=time.time):
        self._desk = desk
        self._clock = clock
        self._approved = ()

    def _available(self, selected=None):
        return self._eligible_items(self._desk._items(), selected)

    def _eligible_items(self, items, selected):
        """Use one desk-locked snapshot for the chooser and local schedule review."""
        desk = self._desk
        now = self._clock()
        rules = proxytool.load_local_denylist(desk.path.parent)
        if desk.closed or type(now) not in (int, float) or not math.isfinite(now) or rules.error:
            raise VpnError('unavailable')
        available = {}
        for item in items:
            if selected is not None and _key(item) not in selected:
                continue
            stamp = item['checked_at']
            history = item.get('history') or {}
            if (item['status'] != 'passed' or item['over_limit'] or history.get('quarantined') is not False
                    or history.get('revision') != item['revision']
                    or type(stamp) not in (float, int) or not 0 < stamp <= now or now - stamp >= MAX_AGE
                    or type(item['id']) is not str or not _ID.fullmatch(item['id'])
                    or type(item['revision']) is not int or item['revision'] < 1
                    or item['storage'] not in _STORES or rules.match(item['proxy'])
                    or not item['proxy'].startswith(('http://', 'https://', 'socks5://', 'socks5h://'))):
                continue
            try:
                store = desk._store(item['storage'])
                access = desk._access(store, item)
                if (store.vault.locked or getattr(store.vault, 'expired', False)
                        or (access.rotated_at is not None and stamp < access.rotated_at)):
                    continue
                # OS state() retrieves a password. Do not query keychain
                # entries just to populate the chooser.
                if isinstance(store.vault, vaults.MemoryVault) and not store.usable(access):
                    continue
            except (personal.PersonalError, vaults.SecretError):
                continue
            grant = _Grant.capture(item, store, access)
            available[grant.key] = (grant, item)
        return available

    def candidates(self) -> list[dict]:
        with self._desk.lock:
            try:
                available = self._available()
                if any(grant.key not in available or available[grant.key][0] != grant for grant in self._approved):
                    self._approved = ()
                return _Candidates(available, self._clock())
            except Exception:
                self._approved = ()
                raise VpnError('unavailable') from None

    def rank(self, selection, *, limit) -> list[dict]:
        """Narrow a choice using comparable results. Never grant, revoke or read passwords."""
        if type(limit) is not int or not 1 <= limit <= MAX_SELECTION:
            raise VpnError('invalid_selection')
        keys = _selection(selection)
        with self._desk.lock:
            available = self._available(set(keys))
            if len(available) != len(keys):
                raise VpnError('selection_changed')
            scores, profile = {}, None
            for key in keys:
                item = available[key][1]
                history = item.get('history') or {}
                sites = history.get('sites')
                if (not sites or sites[0].get('checked_at') != item['checked_at']
                        or (len(sites) > 1 and sites[1]['checked_at'] == item['checked_at'])):
                    raise VpnError('incomparable_checks')
                site = sites[0]
                stamp = site.get('profile_id')
                if (site.get('status') != 'passed' or type(stamp) is not str
                        or not re.fullmatch('[a-f0-9]{24}', stamp) or (profile and stamp != profile)):
                    raise VpnError('incomparable_checks')
                profile = stamp
                rate, latency = site.get('success_rate'), site.get('avg_latency_ms')
                if (type(rate) not in (int, float) or not 0 < rate <= 1
                        or type(site.get('checks')) is not int or site['checks'] <= 0):
                    raise VpnError('incomparable_checks')
                if type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0:
                    latency = float('inf')
                scores[key] = (-rate, latency, -site['checks'], -item['checked_at'])
            # Preserve the owner's order for a complete tie.
            best = sorted(keys, key=scores.__getitem__)[:limit]
            return [dict(zip(_FIELDS, key)) for key in best]

    def approve(self, selection, *, confirm) -> list[dict]:
        with self._desk.lock:
            self._approved = ()
            if confirm is not True:
                raise VpnError('confirmation_required')
            keys = _selection(selection)
            try:
                available = self._available(set(keys))
            except Exception:
                raise VpnError('unavailable') from None
            if any(key not in available for key in keys):
                raise VpnError('invalid_selection')
            self._approved = tuple(available[key][0] for key in keys)
            return [dict(zip(_FIELDS, key)) for key in keys]

    def resolve(self) -> list[Exit]:
        """Only for the private core call. Never serialize the returned entries."""
        return self._resolve(with_countries=False)[0]

    def resolve_countries(self) -> tuple[list[Exit], list[str]]:
        """Resolve the same private selection together with ordered, verified exit codes."""
        return self._resolve(with_countries=True)

    def _resolve(self, *, with_countries):
        with self._desk.lock:
            if not self._approved:
                raise VpnError('approval_required')
            try:
                approval = self._approved
                selected = {item.key for item in approval}

                def snapshot():
                    available = self._available(selected)
                    if self._approved is not approval or any(available[g.key][0] != g for g in approval):
                        raise VpnError('approval_expired')
                    items = [available[g.key][1] for g in approval]
                    observations = []
                    if with_countries:
                        now = self._clock()
                        for item in items:
                            code = observed_country(item, now=now)
                            if code is None:
                                raise VpnError('country_unverified')
                            site = item['history']['sites'][0]
                            observations.append((code, item['checked_at'], site['profile_id'], site['exit_family']))
                    return items, observations

                items, before = snapshot()
                exits = []
                for approved, item in zip(approval, items, strict=True):
                    if self._approved is not approval:
                        raise VpnError('approval_expired')
                    store = self._desk._store(item['storage'])
                    endpoint = personal.parse_entry(item['proxy']).endpoint
                    with store.resolve(item['id'], access_revision=item['revision']) as resolved:
                        if _Grant.capture(item, store, resolved.access) != approved:
                            raise VpnError('approval_expired')
                        user, password = resolved.auth if item['auth'] else (None, None)
                        exits.append(from_personal(personal.Entry(endpoint, user, password),
                                                   source=Source.OWNER_APPROVED))
                # An external password prompt can outlast the approval, a
                # vault session, or the selected account. Recheck the whole
                # group before releasing even the first credential.
                _, after = snapshot()
                if len({item.id for item in exits}) != len(exits):
                    raise VpnError('approval_expired')
                if before != after:
                    raise VpnError('country_unverified')
                return exits, [row[0] for row in before]
            except Exception as exc:
                if with_countries and isinstance(exc, VpnError) and exc.code == 'country_unverified':
                    raise VpnError('country_unverified') from None
                # Reject the entire pool. Never substitute another access on
                # the same endpoint or return the already resolved prefix.
                self._approved = ()
                raise VpnError('approval_expired') from None

    def subscription_metadata(self, identities):
        """Recheck the exact selected identities and expose only complete local totals."""
        from datetime import date, datetime, timedelta
        from proxy_workbench.proxies.providers import budget as provider_budget

        with self._desk.lock:
            available = self._available(set(identities))
            if not identities or any(key not in available or available[key][0].identity.hex() != proof
                                     for key, proof in identities.items()):
                raise VpnError('denied')
            rows = [available[key][1] for key in identities]
            paid_until = None
            if all(item['expires'] for item in rows):
                # My proxies treats the expiry day as inclusive in local time.
                try:
                    last_day = min(date.fromisoformat(item['expires']) for item in rows)
                    end = datetime.combine(last_day + timedelta(days=1), datetime.min.time())
                    paid_until = int(end.timestamp())
                except (ValueError, OverflowError, OSError):
                    pass

            def remaining():
                # The shared period balance is a ceiling across a provider's
                # accounts in this store. Never add it once per login.
                groups = {}
                for item in rows:
                    limit, used = item['limit_mb'], item['traffic_bytes']
                    if (type(limit) is not int or not 0 <= limit <= 10**12
                            or type(used) is not int or used < 0 or 'reserved_bytes' in item):
                        return None
                    listener = self._desk.listener
                    if listener and listener.access_id == item['id'] and listener.prior_hold is not None:
                        return None
                    label = personal._provider_name(item['provider']).casefold()
                    balances = groups.setdefault((item['storage'], label), [])
                    balances.append(limit * 1_000_000 - used if limit else None)
                total = 0
                for (storage, label), balances in groups.items():
                    shared = None
                    if label:
                        query = dict(storage=storage, provider=label)
                        shared = provider_budget.action(self._desk, query)['budget']
                    if shared and shared.get('unconfirmed'):
                        return None
                    cap = shared['remaining_bytes'] if shared else None
                    if None in balances:
                        if cap is None:
                            return None
                        total += cap
                    else:
                        local = sum(balances)
                        total += min(local, cap) if cap is not None else local
                return total

            try:
                balance = remaining()
            except (personal.PersonalError, ValueError, OverflowError, OSError):
                balance = None
            return dict(paid_until=paid_until, gateway_remaining_bytes=balance)

    def resolve_grant(self, store, token: str, *, expected_id=None) -> list[Exit]:
        """Resolve exactly one device request, isolated from manual approvals."""
        request = PersonalPool(self._desk, clock=self._clock)
        with self._desk.lock:
            try:
                grant = store.authorize(token, available=request.candidates())
                # Raw exits carry no access rules. Only a scoped renderer may
                # redeem a grant that requires a destination policy.
                if grant.destination_restricted or (expected_id is not None and grant.grant_id != expected_id):
                    raise VpnError('denied')
                rows = grant.rows()
                request.approve(rows, confirm=True)
                exits = request.resolve()
                # Another process can revoke a token while a vault prompt is
                # open. Check the same grant without charging a second use.
                if not store._still_active(grant):
                    raise VpnError('denied')
                return exits
            except Exception:
                raise VpnError('denied') from None
            finally:
                request.revoke()

    def revoke(self) -> None:
        with self._desk.lock:
            self._approved = ()
