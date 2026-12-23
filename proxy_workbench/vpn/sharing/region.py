"""Owner opt-in for signed restrictions and measured, same-machine DNS updates."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
import hashlib
import hmac
import json
import os
import re

from proxy_workbench.sites.regions import options as region_options, presets as region_presets
from ..clients import devices as vpn_devices
from . import grants as vpn_grants, dns as vpn_subscription_dns
from ..exits import VpnError


@dataclass(frozen=True, repr=False)
class RestrictedProfile:
    """Keep distinct approved login identities until the final render, never in the cache."""
    exits: list
    policy: dict


@dataclass(repr=False)
class RuleFloor:
    """Shared by the approved group, including devices that skip a refresh."""
    rules: dict


@dataclass(frozen=True, repr=False)
class Follow:
    country: str
    publisher: str
    provisioned: bool
    revision: int
    digest: str
    # None identifies a local grant that already has per-client DNS consent.
    floor: RuleFloor | None
    # Activated invitations already require HTTPS for every member. A local
    # rules grant instead binds the source schemes reviewed by its owner.
    local_protocols: tuple[str, ...] | None = None

    @property
    def mode(self):
        return 'dns' if self.floor is None else 'rules'

    @property
    def exit_protocols(self):
        return ('https',) if self.local_protocols is None else self.local_protocols


def _below_floor(revision, digest, floor):
    return floor is not None and (revision < floor[0] or revision == floor[0] and digest != floor[1])


def _installed(owner, key, provisioned, *, observe):
    """Observe on delivery or enrollment only. A comparison cannot move the floor."""
    data = owner._desk.path.parent
    if region_options._publisher(data, '' if provisioned else key) != key:
        raise VpnError('plan_changed')
    folder = region_presets._directory(data)
    path = region_presets._latest(folder)
    if path is None:
        raise VpnError('plan_changed')
    raw, release = region_presets._stored_release(path, key)
    revision, digest = release['revision'], hashlib.sha256(raw).hexdigest()
    if path != region_presets._latest(folder) or _below_floor(revision, digest, owner._region_floor):
        raise VpnError('plan_changed')
    if observe:
        owner._region_floor = revision, digest
    region_presets._current(release, region_presets._clock(None))
    return revision, digest, release['countries']


def _read(owner, key, country, provisioned):
    revision, digest, countries = _installed(owner, key, provisioned, observe=True)
    if country not in countries:
        raise VpnError('plan_changed')
    return revision, digest, countries[country]


def _restrict(document, item, floor=None):
    """Only turn existing exact-host allows into rejects. Never change their order."""
    rules = item.get('subscription_rules')
    if (not document or not rules or len(document['rules']) != rules['count']
            or floor and region_presets._relaxes_rules(floor.rules, rules)):
        raise VpnError('invalid_policy')
    narrowed = [dict(row) for row in document['rules']]
    for position in rules['block']:
        if narrowed[position - 1]['action'] != 'allow':
            raise VpnError('invalid_policy')
        narrowed[position - 1]['action'] = 'block'
    if rules.get('allowed_ports') == []:
        # Empty port matchers can mean "any" to clients. Send only rejections.
        for row in narrowed:
            row['action'] = 'block'
    return dict(schema=1, rules=narrowed)


def _local_protocols(owner, device):
    """Read the exact approved accesses without looking up any login or password."""
    members = owner._pool._available(set(device.identities))
    if not members or {k: entry.identity.hex() for k, (entry, _) in members.items()} != device.identities:
        raise VpnError('selection_changed')
    return sorted({row['proxy'].partition('://')[0] for _, row in members.values()})


def _protocol_problem(rules, protocols):
    if 'allowed_protocols' in rules and not set(protocols).issubset(rules['allowed_protocols']):
        return 'protocols'
    # The existing port matcher and independent byte verifier require HTTPS.
    if rules.get('allowed_ports') and set(protocols) != {'https'}:
        return 'port_https'
    return None


def _impact(preview, served, grant, item, key, pinned):
    """Regional changes only. Do not fetch a profile, resolve exits or advance a floor."""
    owner, follow = preview.subscriptions, served.region_updates
    if key != follow.publisher or follow.provisioned and not pinned:
        return dict(status='paused', reason='publisher')
    if item is None:
        return dict(status='paused', reason='country')
    try:
        served.check_members(vpn_grants._keys(grant['selection']))
        policy = served.checked_policy(vpn_grants._checked_policy(grant))
    except VpnError:
        return dict(status='paused', reason='access')
    shared = served.grant_id in owner._https_only
    if follow.mode == 'dns':
        if shared or not served.regional_dns:
            return dict(status='paused', reason='access')
        approved = served.regional_dns.measured
        ref = item.get('dns_lab')
        if not ref or ref['profile'] != approved.profile:
            return dict(status='paused', reason='profile')
        return dict(status='measure', transport=ref['transport'])
    if (shared != (follow.local_protocols is None) or shared and not preview.share.accepts(served.grant_id)
            or served.regional_dns or served.binding):
        return dict(status='paused', reason='access')
    rules, accepted = item.get('subscription_rules'), follow.floor.rules
    try:
        _restrict(policy, item, follow.floor)
    except VpnError:
        relaxed = rules and region_presets._relaxes_rules(accepted, rules)
        return dict(status='paused', reason='relaxed' if relaxed else 'incompatible')
    problem = _protocol_problem(rules, follow.exit_protocols)
    if problem:
        return dict(status='paused', reason=problem)
    added = sorted(set(rules['block']).difference(accepted['block']))
    changed = {field: rules[field] for field in ('allowed_ports', 'allowed_protocols')
               if rules.get(field) != accepted.get(field)}
    return dict(status='restrict', added=added, **changed) if added or changed else dict(status='unchanged')


@contextmanager
def package_impact(preview, payload, key, digest, plan):
    """Under the Desktop, listener and desk locks. Read grants without touching clocks or logs."""
    owner = preview.subscriptions
    data = owner._desk.path.parent
    pinned = os.path.lexists(data / region_options.PUBLIC_KEY)
    region_options._publisher(data, key)
    devices = [s for s in owner._served.values() if s.region_updates]
    rows, state = [], []
    try:
        with ExitStack() as stack:
            if devices:
                if owner._closed or owner._desk.closed or not owner._permits_delivery():
                    raise VpnError('not_active')
                conn = stack.enter_context(owner._store._transaction(write=False))
                now, rolled = owner._store._tick(conn, write=False)
                if rolled:
                    raise VpnError('not_active')
                for served in devices:
                    grant = conn.execute('SELECT * FROM grants WHERE id=?', (served.grant_id,)).fetchone()
                    if not grant or grant['state'] != 'active' or now >= grant['expires_at']:
                        continue
                    follow = served.region_updates
                    item = payload['countries'].get(follow.country)
                    details = _impact(preview, served, grant, item, key, pinned)
                    if follow.mode == 'rules' and ('allowed_protocols' in follow.floor.rules
                                                   or item and 'allowed_protocols' in item.get('subscription_rules', {})):
                        details['exit_protocols'] = list(follow.exit_protocols)
                        if follow.local_protocols is not None:
                            details['local'] = True
                    rows.append(dict(id_suffix=served.grant_id[-8:], format=served.kind, mode=follow.mode,
                                     country=follow.country, revision=follow.revision, **details))
                    state.append([served.grant_id, served.refresh.revision, grant['expires_at'], grant['renewals'],
                                  follow.digest, follow.floor and follow.floor.rules])
            # A hidden newer release cannot be replaced with a lower revision.
            floor = owner._region_floor
            if _below_floor(payload['revision'], digest, floor):
                raise region_presets.PresetError('revision_not_newer')
            if rows and not owner._permits_delivery():
                raise VpnError('not_active')
            scope = json.dumps([pinned, floor, state, rows], sort_keys=True, separators=(',', ':')).encode()
            yield rows, hmac.digest(owner._approval_key, plan + b'\0' + scope, 'sha256').hex()
    except VpnError:
        raise region_presets.PresetError('plan_changed') from None


def _candidate(preview, served, follow, item):
    owner = preview.subscriptions
    if served is None or served.region_updates is not None:
        raise VpnError('not_active')
    if served.kind not in ('clash', 'sing-box') or served.country_plan or served.binding:
        raise VpnError('invalid_kind')
    key = served.grant_id
    grant = owner._store._active_grant(key)
    served.check_members(vpn_grants._keys(grant['selection']))
    policy = served.checked_policy(vpn_grants._checked_policy(grant))
    details = dict(id=key, format=served.kind, credentials=served.credentials, revision=served.refresh.revision,
                   expires_at=grant['expires_at'], renewals=grant['renewals'])
    if not served.regional_dns:
        if key in owner._https_only:
            report = owner._refresh_reports.get(key)
            if report is None or not preview.share.accepts(key):
                raise VpnError('not_active')
            # A Mihomo provider refreshes exits only. Its startup rules would stay stale.
            if any(report.transfers.get(k, {}).get('full') for k in ('startup', 'page_startup')):
                raise VpnError('invalid_kind')
            owner._shared_members(served)
            protocols = ['https']
        else:
            # Legacy packages cannot enroll a local link in signed site rules.
            if 'allowed_protocols' not in item.get('subscription_rules', {}):
                raise VpnError('not_active')
            protocols = _local_protocols(owner, served)
            details['local'] = True
        _restrict(policy, item)
        rules = item['subscription_rules']
        details.update(mode='rules', rules=rules)
        if 'allowed_protocols' in rules:
            details['exit_protocols'] = protocols
            problem = _protocol_problem(rules, protocols)
            if problem:
                details.update(status='paused', reason=problem)
    else:
        if key in owner._https_only:
            raise VpnError('not_active')
        measured = served.regional_dns.measured
        if ((measured.public_key, measured.country, measured.revision, measured.release_sha256)
                != (follow.publisher, follow.country, follow.revision, follow.digest)):
            raise VpnError('plan_changed')
        vpn_subscription_dns.check_current(owner._desk, measured)
        details.update(mode='dns', profile=measured.profile, transport=measured.transport,
                       ca_sha256=measured.ca_sha256, binding_sha256=measured.binding_sha256,
                       client_version=served.regional_dns.sing_box_version)
    return details, grant


def _next_dns(owner, binding, revision, digest):
    approved = binding.measured
    current = getattr(owner._desk, '_dns_measured', None)
    if (current is None or current.revision != revision or current.release_sha256 != digest
            or current.revision == approved.revision and current != approved
            or any(getattr(current, field) != getattr(approved, field) for field in
                   ('unlock', 'account', 'public_key', 'country', 'profile', 'ca_sha256'))):
        raise VpnError('invalid_lab_profile')
    return replace(binding, measured=current)


def _active_followers(owner, served):
    """A read-only snapshot, including other active members of shared restriction sets."""
    with owner._store._transaction(write=False) as conn:
        now, rolled = owner._store._tick(conn, write=False)
        if rolled:
            raise VpnError('not_active')
        return {row['id']: row for row in conn.execute(
            "SELECT * FROM grants WHERE state='active' AND expires_at>?", (now,)) if row['id'] in served}


def _comparison(preview, device, grant, item, key, pinned, revision, digest, available):
    owner, follow = preview.subscriptions, device.region_updates
    if _below_floor(revision, digest, (follow.revision, follow.digest)):
        raise VpnError('plan_changed')
    row = dict(id=device.grant_id, format=device.kind, credentials=device.credentials, mode=follow.mode,
               country=follow.country, revision=follow.revision)
    binding = device.regional_dns
    if follow.mode == 'rules':
        row.update(accepted=list(follow.floor.rules['block']), rules=item and item.get('subscription_rules'))
        if 'allowed_ports' in follow.floor.rules:
            row['accepted_ports'] = list(follow.floor.rules['allowed_ports'])
        if 'allowed_protocols' in follow.floor.rules:
            row['accepted_protocols'] = list(follow.floor.rules['allowed_protocols'])
        if 'accepted_protocols' in row or 'allowed_protocols' in (row['rules'] or {}):
            row['exit_protocols'] = list(follow.exit_protocols)
    elif binding:
        approved = binding.measured
        row.update(profile=approved.profile, transport=approved.transport, client_version=binding.sing_box_version,
                   dns_lab=item and item.get('dns_lab'), ca_sha256=approved.ca_sha256)
    impact = _impact(preview, device, grant, item, key, pinned)
    if impact['status'] == 'paused':
        return dict(row, **impact), None
    if any(available.get(member) != proof for member, proof in device.identities.items()):
        return dict(row, status='paused', reason='access'), None
    if device.client and device.client.status(device.kind) not in ('off', 'compatible'):
        return dict(row, status='paused', reason='core_' + device.client.status(device.kind)), None
    if follow.mode == 'rules':
        try:
            if follow.local_protocols is None:
                owner._shared_members(device)
            elif tuple(_local_protocols(owner, device)) != follow.local_protocols:
                raise VpnError('selection_changed')
        except VpnError:
            return dict(row, status='paused', reason='access'), None
        row['added'] = impact.get('added', [])
        for field in ('allowed_ports', 'allowed_protocols'):
            if field in impact:
                row[field] = impact[field]
    else:
        try:
            binding = _next_dns(owner, binding, revision, digest)
            vpn_subscription_dns.check_current(owner._desk, binding.measured)
        except VpnError:
            return dict(row, status='paused', reason='measure'), None
        row['binding_sha256'] = binding.measured.binding_sha256
    row['status'] = 'current' if follow.revision == revision else 'ready'
    return row, binding


def _advance(preview, body, ids, key, pinned, applying):
    """Under listener, desk and publication locks. No profile, login or DNS request."""
    owner, country = preview.subscriptions, body['country']
    revision, digest, countries = _installed(owner, key, pinned, observe=False)
    if (revision, digest) != (body['revision'], body['digest']) or country not in countries:
        raise VpnError('plan_changed')
    served = {s.grant_id: s for s in owner._served.values() if s.region_updates}
    grants = _active_followers(owner, served)
    if any(k not in grants for k in ids):
        raise VpnError('plan_changed')
    # A GET shares a monotonic floor with the original group. Never
    # tighten another active link implicitly during an explicit owner action.
    omitted = [served[k].region_updates.floor for k in grants.keys() - set(ids)]
    available = owner._pool.candidates().identities
    rows, state, staged = [], [], []
    measured = None
    for k in ids:
        device, grant = served[k], grants[k]
        follow = device.region_updates
        if follow.country != country and follow.country in countries:
            raise VpnError('invalid_request')
        item = countries.get(follow.country)
        row, binding = _comparison(preview, device, grant, item, key, pinned, revision, digest, available)
        if binding:
            measured = binding.measured
        if ((row.get('added') or 'allowed_ports' in row or 'allowed_protocols' in row)
                and any(follow.floor is floor for floor in omitted)):
            row.update(status='paused', reason='group')
        rows.append(row)
        state.append([grant['expires_at'], grant['renewals'], follow.digest, device.refresh.revision,
                      device.client_summary()])
        if row['status'] == 'ready':
            staged.append((device, replace(follow, revision=revision, digest=digest), binding,
                           replace(device.refresh, revision=device.refresh.revision + 1)))
    ready = bool(staged) and all(row['status'] != 'paused' for row in rows)
    plan = dict(country=country, revision=revision, digest=digest, devices=rows, can_advance=ready,
                publisher_sha256=hashlib.sha256(bytes.fromhex(key)).hexdigest())
    if not ready:
        if applying:
            raise VpnError('plan_changed')
        return plan
    scope = json.dumps([body['delivery_revision'], pinned, owner._region_floor, state, plan],
                       sort_keys=True, separators=(',', ':')).encode()
    proof = hmac.digest(owner._approval_key, b'region-advance-v1\0' + scope, 'sha256').hex()
    if not applying:
        return dict(plan, preview_sha256=proof)
    if (type(body['preview_sha256']) is not str or not body['preview_sha256'].isascii()
            or not hmac.compare_digest(proof, body['preview_sha256'])):
        raise VpnError('plan_changed')
    if (_installed(owner, key, pinned, observe=False)[:2] != (revision, digest)
            or os.path.lexists(owner._desk.path.parent / region_options.PUBLIC_KEY) != pinned):
        raise VpnError('plan_changed')
    if measured is not None:
        vpn_subscription_dns.check_current(owner._desk, measured)
    current = _active_followers(owner, served)
    if (any(current.get(k) != grants[k] for k in ids) or not owner._permits_delivery()
            or not preview.delivery.matches_revision(body['delivery_revision'])):
        raise VpnError('plan_changed')
    # No fallible checks left. Mutate only the selected in-memory approvals,
    # leaving already-current members and actual delivery records untouched.
    owner._region_floor = revision, digest
    for device, follow, binding, refresh in staged:
        if follow.mode == 'rules':
            follow.floor.rules = countries[country]['subscription_rules']
        device.region_updates, device.regional_dns, device.refresh = follow, binding, refresh
        device.receipt = device.sealed = None
    return dict(country=country, revision=revision, ids=ids, advanced=[s.grant_id for s, *_ in staged])


def _receipts(preview, body, ids, key, pinned):
    """Read the selected rules approvals under the same locks as comparison.

    The signed revision and the per-link profile revision are different
    counters. Both must match before a completed write can count.
    """
    from .server import _profile_grants, ended_reason

    owner, country = preview.subscriptions, body['country']
    revision, digest, countries = _installed(owner, key, pinned, observe=False)
    if (revision, digest) != (body['revision'], body['digest']) or country not in countries:
        raise VpnError('plan_changed')
    reports = {k: owner._refresh_reports.get(k) or owner._dns_reports.get(k) for k in ids}
    if any(not report or report.rules_scope != (country, key) for report in reports.values()):
        raise VpnError('invalid_request')
    served = {s.grant_id: s for s in owner._served.values() if s.grant_id in reports}
    grants = _active_followers(owner, served)
    available = owner._pool.candidates().identities
    rows = []
    for k, report in reports.items():
        row = dict(id_suffix=k[-8:], format=report.kind, status='paused', reason='access',
                   revision=None, result='waiting', attempt=None, full=None)
        rows.append(row)
        if k not in grants:
            continue
        device = served[k]
        comparison, _ = _comparison(preview, device, grants[k], countries[country], key, pinned,
                                    revision, digest, available)
        row.update(status=comparison['status'], reason=comparison.get('reason'), revision=comparison['revision'])
        status = report.profile_status(device)
        if report.profile_digest == digest and status['result'] != 'waiting':
            row['result'] = status['result']
            row['attempt'] = dict(number=status['number'], at=report.transfers['profile']['at'])
        if row['status'] == 'current' and status['full']:
            row['full'] = dict(number=status['full']['number'], at=status['full']['at'])

    # An external grant change or expiry during the review takes precedence.
    if _installed(owner, key, pinned, observe=False)[:2] != (revision, digest):
        raise VpnError('plan_changed')
    current, now, rolled = _profile_grants(owner._store, ids)
    if rolled or not owner._permits_delivery() or not preview.delivery.matches_revision(body['delivery_revision']):
        raise VpnError('preview_expired')
    for k, row in zip(ids, rows):
        grant = current.get(k)
        if grant and grant['state'] == 'active' and now < grant['expires_at']:
            if k not in grants or grant['expires_at'] != grants[k]['expires_at']:
                raise VpnError('plan_changed')
            continue
        end = 'expired' if grant and grant['state'] == 'active' else ended_reason(grant)
        if end not in ('revoked', 'expired'):
            raise VpnError('plan_changed')
        row.update(status=end, reason=None, revision=None, result='waiting', attempt=None, full=None)
    return dict(country=country, revision=revision, digest=digest, devices=rows,
                publisher_sha256=hashlib.sha256(bytes.fromhex(key)).hexdigest())


def action(preview, body):
    """Authenticated Desktop control. Review and commit exactly one ordered group."""
    applying = body['action'] in ('subscription-region-follow', 'subscription-region-advance')
    advancing = body['action'] in ('subscription-region-compare', 'subscription-region-advance')
    fields = {'action', 'ids', 'country', 'public_key', 'revision', 'digest', 'delivery_revision'}
    if applying:
        fields.update(('preview_sha256', 'confirm'))
        if body.get('confirm') is not True:
            raise VpnError('confirmation_required')
    if (set(body) != fields or type(body['ids']) is not list or not 1 <= len(body['ids']) <= vpn_grants.MAX_ACTIVE
            or type(body['country']) is not str or not re.fullmatch('[A-Z]{2}', body['country'])
            or type(body['revision']) is not int or type(body['digest']) is not str
            or not re.fullmatch('[0-9a-f]{64}', body['digest'])):
        raise VpnError('invalid_request')
    ids = [vpn_grants._grant_id(k) for k in body['ids']]
    if len(set(ids)) != len(ids):
        raise VpnError('invalid_request')
    owner = preview.subscriptions
    with owner._lock, owner._desk.lock, ExitStack() as publication:
        if (owner._closed or owner._desk.closed or not owner._permits_delivery()
                or not preview.delivery.matches_revision(body['delivery_revision'])):
            raise VpnError('preview_expired')
        try:
            dns = any(s.grant_id in ids and s.regional_dns for s in owner._served.values())
            vpn_subscription_dns.lock_publication(owner._desk, publication, desktop_dns=dns)
            data = owner._desk.path.parent
            key = region_options._publisher(data, body['public_key'])
            pinned = os.path.lexists(data / region_options.PUBLIC_KEY)
            if body['action'] == 'subscription-region-receipts':
                return _receipts(preview, body, ids, key, pinned)
            if advancing:
                return _advance(preview, body, ids, key, pinned, applying)
            country = body['country']
            revision, digest, item = _read(owner, key, country, pinned)
            if revision != body['revision'] or digest != body['digest']:
                raise VpnError('plan_changed')
            follow = Follow(country, key, pinned, revision, digest, None)
            served = {s.grant_id: s for s in owner._served.values()}
            planned = [_candidate(preview, served.get(k), follow, item) for k in ids]
            available = owner._pool.candidates().identities
            if any(available.get(member) != identity for k in ids for member, identity in served[k].identities.items()):
                raise VpnError('selection_changed')
            rows = [details for details, _ in planned]
            policies = {served[d['id']].policy_digest for d in rows if d['mode'] == 'rules'}
            if len(policies) > 1:
                raise VpnError('invalid_policy')
            plan = dict(country=country, revision=revision, digest=digest, devices=rows,
                        publisher_sha256=hashlib.sha256(bytes.fromhex(key)).hexdigest())
            if any(row.get('status') == 'paused' for row in rows):
                if applying:
                    raise VpnError('invalid_policy')
                return dict(plan, can_follow=False)
            scope = json.dumps([body['delivery_revision'], pinned, plan], sort_keys=True, separators=(',', ':'))
            proof = hmac.digest(owner._approval_key, b'region-follow-v1\0' + scope.encode(), 'sha256').hex()
            if applying and (type(body['preview_sha256']) is not str or not body['preview_sha256'].isascii()
                             or not hmac.compare_digest(proof, body['preview_sha256'])):
                raise VpnError('plan_changed')
            # A local CLI can revoke a grant during a multi-device review.
            with owner._store._transaction(write=False) as conn:
                now, rolled = owner._store._tick(conn, write=False)
                for details, grant in planned:
                    current = conn.execute('SELECT * FROM grants WHERE id=?', (details['id'],)).fetchone()
                    if rolled or current != grant or now >= grant['expires_at']:
                        raise VpnError('not_active')
                if (_read(owner, key, country, pinned)[:2] != (revision, digest)
                        or not owner._permits_delivery() or not preview.delivery.matches_revision(body['delivery_revision'])):
                    raise VpnError('preview_expired')
        except VpnError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise VpnError('plan_changed') from None
        if not applying:
            return dict(plan, preview_sha256=proof)
        rules = replace(follow, floor=RuleFloor(item['subscription_rules'])) if policies else None
        for details in rows:
            device = served[details['id']]
            if details.get('local'):
                device.region_updates = replace(rules, local_protocols=tuple(details['exit_protocols']))
                # The interruption journal has no signed-policy binding.
                preview.restore.forget_active(device.grant_id)
            else:
                device.region_updates = rules if details['mode'] == 'rules' else follow
            if details['mode'] == 'rules':
                reports = owner._dns_reports if details.get('local') else owner._refresh_reports
                owner._track(reports, device).rules_scope = (country, key)
            device.refresh = replace(device.refresh, revision=device.refresh.revision + 1)
            device.receipt = device.sealed = None
        return dict(ids=ids, country=country, revision=revision)


def render(owner, served, body, publication, direct=None):
    """Rebuild the approved representation on each GET, including conditional reads."""
    follow = served.region_updates
    vpn_subscription_dns.lock_publication(owner._desk, publication, desktop_dns=follow.mode == 'dns')
    revision, digest, item = _read(owner, follow.publisher, follow.country, follow.provisioned)
    if _below_floor(revision, digest, (follow.revision, follow.digest)):
        raise VpnError('plan_changed')
    binding = served.regional_dns
    if follow.mode == 'dns':
        if served.grant_id in owner._https_only or not binding:
            raise VpnError('not_active')
        binding = _next_dns(owner, binding, revision, digest)
        body = vpn_subscription_dns.render_locked(owner._desk, binding, body, credentials=served.credentials)
    else:
        if ((served.grant_id in owner._https_only) != (follow.local_protocols is None) or binding or served.binding
                or not isinstance(body, RestrictedProfile)):
            raise VpnError('not_active')
        if direct:
            # Even a rejected narrowing may target a release newer than
            # the last prepared profile. Never move the full-write receipt.
            direct.profile_digest = digest
        document = _restrict(body.policy, item, follow.floor)
        rules = item['subscription_rules']
        # Use the approved input schemes before SOCKS5H is serialized as SOCKS5.
        # Never filter a mixed selection or accept a renderer's reduced list.
        exits = tuple(body.exits)
        protocols = tuple(sorted({e.entry.endpoint.scheme for e in exits}))
        if protocols != follow.exit_protocols:
            raise VpnError('selection_changed')
        if _protocol_problem(rules, protocols):
            return None, replace(follow, revision=revision, digest=digest), None, item
        ports = rules.get('allowed_ports')
        options = dict(allowed_ports=tuple(ports)) if ports else {}
        body = owner._render(exits, served.kind, served.credentials, document, **options)
        if served.client and served.kind == 'sing-box' and not vpn_devices._structure_ok(
                json.loads(body), served.client.version):
            raise VpnError('incompatible_target')
    return body, replace(follow, revision=revision, digest=digest), binding, item


def commit(owner, served, candidate):
    """Called after the final grant check and before any response or refresh receipt."""
    body, follow, binding, item = candidate
    if _read(owner, follow.publisher, follow.country, follow.provisioned)[:2] != (follow.revision, follow.digest):
        raise VpnError('plan_changed')
    if binding:
        vpn_subscription_dns.check_current(owner._desk, binding.measured)
    else:
        follow.floor.rules = item['subscription_rules']
        if body is None:
            # A signed narrowing can stop delivery outright. Preserve that floor
            # for skipped devices without claiming a profile was prepared.
            served.receipt = served.sealed = None
            raise VpnError('invalid_policy')
    if served.region_updates.revision != follow.revision:
        served.refresh = replace(served.refresh, revision=served.refresh.revision + 1)
        served.receipt = served.sealed = None
        served.regional_dns = binding
        served.region_updates = follow
    return body, served.refresh
