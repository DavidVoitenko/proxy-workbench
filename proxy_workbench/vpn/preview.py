"""One-shot private desktop actions. This endpoint cannot start or install a tunnel."""
from __future__ import annotations

import base64
from contextlib import suppress
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time

from proxy_workbench.proxies.own import desk as personal
from .clients import devices as vpn_devices
from . import distribution as vpn_distribution, udp as vpn_udp
from .core import Mihomo
from .exits import VpnError
from .personal import MAX_AGE, PersonalPool, _safe_fields, _selection
from .restore import DEFAULT_CONFIRMATION_TTL, DEFAULT_RECORD_TTL, RestoreJournal
from .sharing.server import Subscriptions, normalized_policy, render_profile
from .wake import DeliveryGuard


_SCHEDULE_ACTIONS = ('exit-schedules', 'exit-schedule-review', 'exit-schedule-start')


def _evidence(value, limit):
    """Only uploaded bytes, never paths, URLs or previously computed verdicts."""
    if value is None:
        return None
    if type(value) is str and 0 < len(value) <= 4 * ((limit + 2) // 3):
        try:
            data = base64.b64decode(value, validate=True)
            if 0 < len(data) <= limit:
                return data
        except ValueError:
            pass
    raise VpnError('invalid_evidence')


def _activity(data):
    """Keep retained device history available even after the last listener closed."""
    from .sharing.grants import GrantStore, _GRANT_ID
    try:
        report = GrantStore(data, read_only=True).activity(deliveries=True)
        entries = []
        for row in reversed(report['grants']):
            if not _GRANT_ID.fullmatch(row['id']) or row['state'] not in ('active', 'revoked', 'expired', 'stale'):
                raise VpnError('store_unavailable')
            # The activity view cannot identify or revoke an access. Revocation
            # is a separate action on the full IDs of currently served grants.
            denied_at = row['last_denied_at']
            entries.append(dict(label=row['id'][-8:], state=row['state'], sent=row['sent'],
                                last_sent_at=row['last_sent_at'], denied=int(row['denied']),
                                last_denied_at=None if denied_at is None else int(denied_at),
                                last_denial=row['last_denial'],
                                history_complete=row['history_complete']))
        return dict(entries=entries, unknown_denials=report['unknown_denials'],
                    truncated=report['window']['truncated'], clock_rollback=report['clock_rollback'])
    except VpnError as error:
        if error.code == 'not_created':
            return dict(entries=[], unknown_denials=0, truncated=False, clock_rollback=False)
        raise
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        raise VpnError('store_unavailable') from None


def _local_routes():
    """Expose counts and built-in guidance only. A route table cannot certify a tunnel."""
    from . import conflicts

    def failed(reason='invalid_document'):
        return dict(version=1, verdict='invalid_input', reason=reason,
                    complete=False, can_enable_tunnel=False, findings=[])

    def valid_count(value):
        return type(value) is int and 0 <= value <= conflicts.MAX_ROUTES

    try:
        report = conflicts.analyze_local()
        if type(report) is not dict or type(report.get('version')) is not int or report['version'] != 1:
            return failed()
        verdict = report['verdict']
        if verdict == 'invalid_input':
            return failed('file_unreadable' if report.get('reason') == 'file_unreadable' else 'invalid_document')
        if (verdict not in ('conflict_signal', 'review_needed', 'incomplete') or report['complete'] is not False
                or report['os'] not in conflicts.OSES or type(report['findings']) is not list
                or len(report['findings']) > len(conflicts.FINDING_CODES)):
            return failed()
        counts = {key: report['counts'][key] for key in ('ipv4_routes', 'ipv6_routes', 'ignored_routes')}
        if not all(map(valid_count, counts.values())) or not 1 <= sum(counts.values()) <= conflicts.MAX_ROUTES:
            return failed()
        findings = []
        for item in report['findings']:
            code, count = item['code'], item['count']
            if (code not in conflicts.FINDING_CODES or item['basis'] not in ('evidence', 'assumption', 'missing')
                    or item['severity'] not in ('info', 'warning', 'conflict')
                    or (count is not None and not valid_count(count))):
                return failed()
            help_text = {lang: conflicts.guidance(code, lang, report['os']) for lang in conflicts.LANGUAGES}
            findings.append(dict(code=code, basis=item['basis'], severity=item['severity'], count=count,
                                 help=help_text))
        return dict(version=1, verdict=verdict, complete=False, can_enable_tunnel=False,
                    counts=counts, findings=findings)
    except (OSError, RuntimeError):
        return failed('file_unreadable')
    except (TypeError, ValueError, LookupError, OverflowError):
        return failed()


def _windows_status(body):
    """Keep local observations separate from profile exports and their approvals."""
    if body.get('confirm') is not True:
        raise VpnError('confirmation_required')
    if set(body) - {'action', 'confirm', 'targets'}:
        raise VpnError('invalid_request')
    if sys.platform != 'win32':
        raise VpnError('unsupported_platform')
    from .windows import status as vpn_windows_status

    targets = None
    if 'targets' in body:
        try:
            targets = vpn_windows_status.split_targets(body['targets'])
        except ValueError:
            raise VpnError('invalid_targets') from None
    code, report = vpn_windows_status._snapshot(targets) if targets else vpn_windows_status._snapshot()

    # Only fixed states and bounded counts may cross the desktop boundary.
    if type(report) is not dict or type(code) is not int or code not in (0, 1, 2):
        raise VpnError('unavailable')
    states = dict(interface=('up', 'inactive', 'missing', 'changed', 'unknown'),
                  dns=('listed', 'no_server', 'not_checked', 'changed', 'unknown'),
                  hint=('check_ip_helper', 'retry_after_transition', 'review_adapter',
                        'review_split_routes' if targets else 'review_both_routes',
                        'verify_ownership_and_traffic_separately'))
    if targets:
        checked, matched = report.get('checked'), report.get('matched')
        if (type(checked) is not int or checked != len(targets)
                or type(matched) is not int or not 0 <= matched <= checked):
            raise VpnError('unavailable')
        details = dict(checked=checked, matched=matched)
        match = matched == checked
    else:
        states['ipv4'] = states['ipv6'] = ('adapter', 'other', 'no_route', 'uncompared', 'changed', 'unknown')
        details = {}
        match = report.get('ipv4') == report.get('ipv6') == 'adapter'
    match = match and report.get('interface') == 'up'
    if (any(report.get(key) not in choices for key, choices in states.items())
            or report.get('ownership_verified') is not False or report.get('protection_verified') is not False
            or report.get('local_checks_match') is not match or (code == 0) != match
            or (report['hint'] == 'verify_ownership_and_traffic_separately') != match):
        raise VpnError('unavailable')
    return dict(local_checks_match=match, ownership_verified=False, protection_verified=False,
                **{key: report[key] for key in states}, **details)


def _direct_consent(body, *, subscription):
    required = {'approved_direct', 'confirm_direct'}
    if subscription:
        required.add('confirm_direct_subscription')
    if not required.intersection(body):
        return {}
    if (type(body.get('approved_direct')) is not list or not body['approved_direct']
            or body.get('confirm_direct') is not True
            or (subscription and body.get('confirm_direct_subscription') is not True)):
        raise VpnError('invalid_policy')
    return {key: body.pop(key) for key in required}


class Preview:
    def __init__(self, desk, *, clock=None, owner_id=None, uid_getter=None,
                 record_ttl=DEFAULT_RECORD_TTL, confirmation_ttl=DEFAULT_CONFIRMATION_TTL, tracker=None):
        self.desk = desk
        self._clock = clock
        self.lock = threading.Lock()
        # Keep capacity for revocation and ordinary control requests.
        self._profile_waits = threading.BoundedSemaphore(4)
        self._mac_check = threading.Lock()
        self.delivery = DeliveryGuard()
        if tracker is not None:
            self.delivery.attach_tracker(tracker)
        self.restore = RestoreJournal(desk, clock=clock, owner_id=owner_id, uid_getter=uid_getter,
                                      record_ttl=record_ttl, confirmation_ttl=confirmation_ttl)
        self.subscriptions = self._new_server()
        self._requirements_key = secrets.token_bytes(32)
        self._reviewed = {}
        self._router_review = None
        self._pair_review = None
        self._policy_review = None
        self._policy_started = self._now()
        self._split_review = None
        self._udp = vpn_udp.Measurements(self._now)
        self.closed = False

    def _now(self):
        return time.time() if self._clock is None else self._clock()

    def _new_server(self):
        from .sharing.share import DeviceShare
        owner = Subscriptions(self.desk, clock=self._now, permits_delivery=self.delivery.permits_delivery)
        self.share = DeviceShare(owner)
        return owner

    def attach_network_tracker(self, tracker):
        self.delivery.attach_tracker(tracker)

    def observe_network(self, event):
        return self.delivery.observe_network(event, close=self.close)

    def _requirements_revision(self, requirements):
        # Bind the order, grant identities, expiry, profile revisions and every version constraint.
        payload = json.dumps(requirements, sort_keys=True, separators=(',', ':')).encode()
        return hmac.new(self._requirements_key, payload, 'sha256').hexdigest()

    def _active_requirements(self, body):
        requirements = self.subscriptions.status().get('client_requirements')
        revision = body['requirements_revision']
        now = self._now()
        if (not requirements or type(revision) is not str or len(revision) != 64 or not revision.isascii()
                or not hmac.compare_digest(revision, self._requirements_revision(requirements))
                or not self.delivery.matches_revision(body['delivery_revision'])
                or any(row['expires_at'] <= now for row in requirements['devices'])):
            raise VpnError('preview_expired')
        return requirements

    def _devices(self, status=None, *, available=None):
        """Only decorate the authenticated owner's view, never exported profiles."""
        from .sharing.grants import GrantStore
        if status is None:
            status = self.subscriptions.status()
        if 'client_requirements' in status:
            status['requirements_revision'] = self._requirements_revision(status['client_requirements'])
        if status['served']:
            labels = GrantStore(self.desk.path.parent, read_only=True).labels()
            from .sharing import device_attention
            quiet = set()
            at = None
            with suppress(VpnError):
                summary = device_attention.report(self.desk.path.parent, now=self._now())
                quiet = {row['grant_id'] for row in summary['devices'] if row['needs_attention']}
                at = summary['at']
            for item in status['served']:
                key = item['grant']['id']
                if available is not None:
                    # A phone may request a subset, but every original grant
                    # member is required on each fetch. This is an age hint
                    # only. Never use it to authorize delivery or a new check.
                    members = _selection(item['grant']['selection'])
                    dates = [available[k][1]['checked_at'] for k in members if k in available]
                    missing = len(members) - len(dates)
                    item['exit_checks'] = dict(unavailable=missing,
                                               earliest_expiry=None if missing else int(min(dates) + MAX_AGE))
                item['device_name'] = labels.get(key, '')
                invitation = self.share.describe(key)
                if invitation:
                    item['invitation'] = invitation
                    if invitation == 'claimed':
                        item['delivery'] = self.share.delivery(key)
                        item['activation'] = self.share.activation(key)
                        gap = device_attention.invitation_gap(item, at=at)
                        if gap:
                            item['refresh_gap'] = gap
                elif key in quiet:
                    item['needs_attention'] = True
        return status

    def close(self, *, permanent=True):
        # A relock must invalidate any outstanding links, including when
        # the same file is unlocked before the next request arrives.
        with self.lock:
            if self.closed:
                return
            self._reviewed.clear()
            self._router_review = None
            self._pair_review = None
            self._policy_review = None
            self._policy_started = self._now()
            self._split_review = None
            self._udp.clear()
            try:
                from . import private_port as vpn_private_port
                vpn_private_port.interrupt(self.desk)
                if not permanent:
                    # Only grants still active in the authoritative store
                    # can be offered for review after an interruption. If the
                    # store is temporarily unreadable, fall back to in-memory
                    # served IDs so a brief hold does not erase the restore offer.
                    status = self.subscriptions.status()
                    if status['store'] == 'unavailable':
                        with self.subscriptions._lock:
                            served_ids = [item.grant_id for item in self.subscriptions._served.values()]
                    else:
                        served_ids = [entry['grant']['id'] for entry in status['served']]
                    reason = self.delivery.state()['reason'] or 'network'
                    self.restore.capture_interrupted(reason=reason, served_grant_ids=served_ids)
            finally:
                self.share.close()
                self.subscriptions.close()
            self.closed = permanent
            if permanent:
                self.restore.clear_all()
            else:
                self.subscriptions = self._new_server()

    def action(self, body):
        if type(body) is not dict:
            raise personal.PersonalError('invalid_request')
        action = body.get('action')
        if action == 'check-mac-apps':
            return self._check_mac_apps(body)
        if action in ('wait-profile', 'wait-profiles'):
            return self._wait_profile(body)
        # The visible deadline monitor polls wake-status and exit-schedules
        # while My proxies can confirm or reread a timer. Allow a short handoff
        # in either direction, before validation and without replaying a command.
        grace = 0.1 if action == 'wake-status' or action in _SCHEDULE_ACTIONS else 0
        if not self.lock.acquire(timeout=grace):
            raise personal.PersonalError('busy')
        try:
            if self.closed:
                raise VpnError('unavailable')
            return self.delivery.run(body, self._action)
        except VpnError as error:
            raise personal.PersonalError(error.code) from None
        finally:
            self.lock.release()

    def _check_mac_apps(self, body):
        """One synthetic loopback check. Keep revoke and close available while clients run."""
        fields = {'action', 'confirm', 'platform', 'version', 'cpu', 'delivery_revision'}
        if set(body) != fields or body['confirm'] is not True:
            raise personal.PersonalError('invalid_request')
        if sys.platform != 'darwin':
            raise personal.PersonalError('unavailable')
        if not self._mac_check.acquire(blocking=False):
            raise personal.PersonalError('busy')
        try:
            from .clients import app_routes_probe as vpn_app_routes_probe
            data = self.desk.path.parent

            def require_current():
                if self.closed or not self.delivery.matches_revision(body['delivery_revision']):
                    raise personal.PersonalError('preview_expired')
                installed = vpn_distribution.status(data)
                if (not installed['ok'] or installed['platform'] != body['platform']
                        or installed['version'] != body['version'] or installed.get('cpu') != body['cpu']):
                    raise personal.PersonalError('preview_expired')

            require_current()
            report = vpn_app_routes_probe.check_macos(data)
            require_current()
            if report['version'] != body['version']:
                raise personal.PersonalError('preview_expired')
            return dict(version=report['version'], process_name=report['native']['supported'],
                        launcher=report['run_mac']['supported'])
        except VpnError:
            raise personal.PersonalError('unavailable') from None
        finally:
            self._mac_check.release()

    def _wait_profile(self, body):
        # Do not park the owner's lock while a device is refreshing. In
        # particular the same owner must be able to revoke a link meanwhile.
        batch = body['action'] == 'wait-profiles'
        fields = {'action', 'devices', 'timeout'} if batch else {'action', 'id', 'revision', 'after', 'timeout'}
        dns = {}
        if batch and 'dns_revision' in body:
            fields.update(('dns_revision', 'dns_batch'))
            if body['dns_revision'] is None:
                raise personal.PersonalError('invalid_request')
            dns = dict(dns_revision=body['dns_revision'], dns_batch=body.get('dns_batch'))
        if (set(body) != fields
                or type(body['timeout']) is not int or not 0 <= body['timeout'] <= 10):
            raise personal.PersonalError('invalid_request')
        if not self._profile_waits.acquire(blocking=False):
            raise personal.PersonalError('busy')
        try:
            if self.closed or not self.delivery.permits_delivery():
                raise VpnError('unavailable')
            owner = self.subscriptions
            revision = self.delivery.state()['revision']
            if batch:
                result = owner.wait_for_profiles(body['devices'], timeout=body['timeout'], **dns)
                rows = result['devices']
            else:
                result = owner.wait_for_profile(body['id'], revision=body['revision'],
                                                after=body['after'], timeout=body['timeout'])
                rows = [result]
            if (self.closed or not self.delivery.matches_revision(revision)
                    or not self.delivery.permits_delivery()
                    or self.subscriptions is not owner and
                    any(row['result'] not in ('revoked', 'expired') for row in rows)):
                raise VpnError('preview_expired')
            return result
        except VpnError as error:
            raise personal.PersonalError(error.code) from None
        finally:
            self._profile_waits.release()

    def _cancel_unpublished(self, issued):
        grant_id = issued['grant']['id']
        with suppress(VpnError):
            self.subscriptions.revoke(grant_id)
        self.share.revoke(grant_id)
        self.restore.forget_active(grant_id)

    def _udp_action(self, pool, body):
        action = body['action']
        fields = {'action', 'selection', 'confirm'}
        document = None
        if body.get('confirm') is not True:
            raise VpnError('confirmation_required')
        if action == 'udp-export':
            fields.update(('format', 'include_credentials', 'confirm_credentials'))
            if body.get('format') not in ('links', 'base64', 'clash'):
                raise VpnError('invalid_kind')
            if body['format'] == 'clash' and 'udp_target' in body:
                fields.update(('udp_target', 'confirm_service'))
                if 'udp_local_port' in body:
                    fields.update(('udp_local_port', 'confirm_local'))
                    if body.get('confirm_local') is not True or body['udp_local_port'] is None:
                        raise VpnError('confirmation_required')
                if body.get('confirm_service') is not True:
                    raise VpnError('confirmation_required')
            elif body['format'] == 'clash':
                fields.add('destination_policy')
                document = normalized_policy('clash', body.get('destination_policy'))
                if document is None:
                    raise VpnError('invalid_policy')
        elif action == 'udp-import':
            fields.update(('document', 'confirm_measurement'))
            if body.get('confirm_measurement') is not True:
                raise VpnError('confirmation_required')
        elif action == 'udp-probe':
            fields.add('confirm_probe')
            if body.get('confirm_probe') is not True:
                raise VpnError('confirmation_required')
        if set(body) != fields:
            raise VpnError('invalid_request')
        if self.desk.running or self.desk.sync.busy:
            raise VpnError('busy')
        try:
            pool.approve(body['selection'], confirm=body['confirm'])
            if action == 'udp-export':
                kind = body['format']
                with self.desk.lock:
                    exits = tuple(self._udp.resolve(pool, pin=True))
                    service = None
                    if 'udp_target' in body:
                        service = self._udp.service(pool, body['udp_target'], exits)
                    profile = vpn_devices.render_udp_selection(
                        exits, kind, destination_policy=document, include_credentials=body['include_credentials'],
                        confirm=body['confirm_credentials'], service=service, local_port=body.get('udp_local_port'),
                        confirm_local=body.get('confirm_local', False))
                    if tuple(self._udp.resolve(pool, pin=True)) != exits:
                        raise VpnError('approval_expired')
                    if service:
                        if service != self._udp.service(pool, body['udp_target'], exits):
                            raise VpnError('approval_expired')
                        filename = 'udp-service.yaml'
                    else:
                        filename = 'udp-only.yaml' if kind == 'clash' else vpn_devices.FILENAMES[kind]
                    return dict(filename=filename, content=profile.to_bytes().decode('utf-8'))
            if len(pool._approved) != 1:
                raise VpnError('invalid_selection')
            grant, = pool._approved
            if action == 'udp-template':
                return self._udp.template(pool, grant)
            if action == 'udp-import':
                raw = _evidence(body['document'], vpn_udp.MAX_FILE)
                if raw is None:
                    raise VpnError('invalid_evidence')
                return self._udp.annotate(pool, grant, raw)
            return self._udp.probe(pool, grant, self.delivery)
        finally:
            pool.revoke()

    def _router_nodes(self, pool, body):
        """A single short-lived review under Preview.lock. Never retain the rendered file."""
        from proxy_workbench.network import router_profile
        from proxy_workbench.network.router_profile_home import desktop_checks

        pending, self._router_review = self._router_review, None
        target = body['target']
        if set(body).intersection(('apps', 'direct_apps', 'blocked_apps', 'country_routes',
                                   'destination_policy', 'device_limit_mb')):
            raise VpnError(f'{target}_policy_not_representable')
        fields = {'action', 'selection', 'confirm', 'target', 'step', 'max_exits', 'max_bytes',
                  'include_credentials', 'confirm_credentials', 'confirm_nodes_only'}
        if 'include_measurements' in body:
            if (type(body['include_measurements']) is not bool
                    or (target == 'podkop' and body['include_measurements'])):
                raise VpnError('invalid_request')
            fields.add('include_measurements')
        step = body.get('step')
        if step == 'save':
            fields.update(('preview_token', 'confirm_export'))
        if step not in ('preview', 'save') or set(body) != fields:
            raise VpnError('invalid_request')
        if body['confirm'] is not True or body['confirm_nodes_only'] is not True:
            raise VpnError('nodes_only_confirmation_required')
        if (type(body['include_credentials']) is not bool
                or body['confirm_credentials'] is not body['include_credentials']):
            raise VpnError('confirmation_required')
        if step == 'save':
            token = body['preview_token']
            if (body['confirm_export'] is not True or type(token) is not str or len(token) != 64
                    or not token.isascii() or pending is None or time.monotonic() >= pending[0]):
                raise VpnError('preview_expired')
        if self.desk.running or self.desk.sync.busy:
            raise VpnError('busy')
        try:
            approved = pool.approve(body['selection'], confirm=body['confirm'])
            with self.desk.lock:
                rendered = router_profile.export_selection(
                    pool, approved, max_exits=body['max_exits'], max_bytes=body['max_bytes'],
                    include_credentials=body['include_credentials'], confirm_credentials=body['confirm_credentials'],
                    target=target, confirm_nodes_only=body['confirm_nodes_only'])
                checks = desktop_checks(pool, rendered, include_measurements=body.get('include_measurements', False))
                # Bind even omitted rows and vault replacements. Neither the
                # approval state nor the preview response contains a password.
                grants = [(grant.identity.hex(), grant.connection) for grant in pool._approved]
                if self.desk.running or self.desk.sync.busy or len(grants) != len(approved):
                    raise VpnError('preview_expired')
                context = [self.delivery.state()['revision'], grants, approved, body['max_exits'],
                           body['max_bytes'], body['include_credentials'], checks, rendered]
                key = secrets.token_bytes(32) if step == 'preview' else pending[1]
                proof = hmac.new(key, json.dumps(context, sort_keys=True, separators=(',', ':')).encode(),
                                 'sha256').hexdigest()
                if step == 'preview':
                    self._router_review = time.monotonic() + 120, key, hashlib.sha256(proof.encode()).digest()
                    return dict(report=rendered['report'], preview_token=proof, expires_in=120)
                if time.monotonic() >= pending[0] or not hmac.compare_digest(token, proof):
                    raise VpnError('preview_expired')
                return rendered
        finally:
            pool.revoke()

    def _action(self, body):
        action = body.get('action')
        if action in _SCHEDULE_ACTIONS:
            from . import preview_schedule as vpn_preview_schedule
            return vpn_preview_schedule.action(self, body)
        if action == 'subscription-file-check':
            if set(body) != {'action', 'id', 'revision', 'number', 'sha256', 'delivery_revision'}:
                raise VpnError('invalid_request')
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            result = self.subscriptions.compare_profile(body['id'], share=self.share, revision=body['revision'],
                                                        number=body['number'], sha256=body['sha256'])
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            return result
        if action in ('subscription-region-review', 'subscription-region-follow',
                      'subscription-region-compare', 'subscription-region-advance', 'subscription-region-receipts'):
            from .sharing import region as vpn_subscription_region
            return vpn_subscription_region.action(self, body)
        if action in ('subscription-compat', 'subscription-compat-current', 'subscription-compat-releases'):
            from .sharing.compat import client_releases, compare_active
            fields = {'action', 'delivery_revision', 'requirements_revision'}
            if action == 'subscription-compat':
                fields.update(('server_json', 'clients'))
            if set(body) != fields:
                raise VpnError('invalid_request')
            requirements = self._active_requirements(body)
            if action == 'subscription-compat-current':
                return dict(current=True)
            if action == 'subscription-compat-releases':
                return dict(releases=client_releases())
            result = compare_active(requirements, body['server_json'], body['clients'], self._now())
            # Other processes can revoke a grant while the preview lock is held.
            self._active_requirements(body)
            return result
        if action in ('subscription-dns-receipts', 'subscription-dns-remaining', 'subscription-dns-forget'):
            forget = action == 'subscription-dns-forget'
            fields = {'action', 'delivery_revision'}
            if action != 'subscription-dns-receipts':
                fields.add('dns_batch')
            if forget:
                fields.add('confirm')
            if set(body) != fields:
                raise VpnError('invalid_request')
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            if forget:
                return self.subscriptions.forget_dns_receipt(body['dns_batch'], confirm=body['confirm'])
            if action == 'subscription-dns-remaining':
                result = self.subscriptions.dns_remaining(body['dns_batch'])
            else:
                result = self.subscriptions.dns_receipts()
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            return result
        if action == 'subscription-dns-review':
            if set(body) != {'action', 'delivery_revision'}:
                raise VpnError('invalid_request')
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            return self.subscriptions.review_regional_dns()
        if action == 'subscription-dns-batch':
            if set(body) - {'observe'} != {'action', 'devices', 'approval', 'confirm', 'delivery_revision'}:
                raise VpnError('invalid_request')
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            result = self.subscriptions.bind_regional_dns_batch(
                body['devices'], body['approval'], confirm=body['confirm'], observe=body.get('observe', False))
            for key in result['ids']:
                self.restore.forget_active(key)
            return result
        if action == 'subscription-dns':
            if set(body) != {'action', 'id', 'approval', 'confirm', 'delivery_revision'}:
                raise VpnError('invalid_request')
            if not self.delivery.matches_revision(body['delivery_revision']):
                raise VpnError('preview_expired')
            result = self.subscriptions.bind_regional_dns(body['id'], body['approval'], confirm=body['confirm'])
            # Restoration cannot reproduce this per-unlock DNS consent.
            self.restore.forget_active(body['id'])
            return result
        if action == 'invite-guides':
            from .sharing import invite_guides as vpn_invite_guides
            if set(body) != {'action'}:
                raise VpnError('invalid_request')
            owner = self.subscriptions
            return dict(guides=vpn_invite_guides.for_page(owner._data, owner._clock()))
        if action == 'invite-pictures':
            return self.share.pictures(body)
        if action == 'inventory' and set(body) == {'action', 'cpu_info'} and body['cpu_info'] is True:
            return vpn_distribution.cpu_inventory(self.desk.path.parent)
        if body == {'action':'inventory'}:
            return vpn_distribution.inventory(self.desk.path.parent)
        if action in ('reach-receipt', 'reach-verify'):
            from .sharing import reach_receipts as vpn_reach_receipts
            return vpn_reach_receipts.action(self, body)
        if body == {'action':'reach-status'}:
            result = self.share.check_status()
            if result['state'] == 'idle' and self.delivery.state()['reason'] in ('network', 'sleep', 'wake'):
                result['interrupted'] = True
            return result
        if action in ('reach-issue', 'reach-revoke'):
            if body.get('confirm') is not True:
                raise VpnError('confirmation_required')
            if action == 'reach-issue' and set(body) - {'confirm_variants', 'confirm_networks'} == {'action', 'confirm'}:
                if body.get('confirm_variants', True) is not True or body.get('confirm_networks', ()) is None:
                    raise VpnError('confirmation_required')
                return self.share.check_link(variants='confirm_variants' in body, networks=body.get('confirm_networks'))
            if action == 'reach-revoke' and set(body) == {'action', 'confirm', 'id'}:
                return self.share.cancel_check(body['id'])
            raise VpnError('invalid_request')
        if body == {'action':'activity'}:
            return _activity(self.desk.path.parent)
        if action == 'timezone':
            from . import leaks as vpn_leaks
            if set(body) != {'action', 'reading'} or type(body['reading']) is not dict:
                raise VpnError('invalid_evidence')
            if body['reading'].get('consent') is not True:
                raise VpnError('confirmation_required')
            return vpn_leaks.evaluate_timezone(body['reading'])
        if action == 'local-routes':
            if body.get('confirm') is not True:
                raise VpnError('confirmation_required')
            if set(body) != {'action', 'confirm'}:
                raise VpnError('invalid_request')
            return _local_routes()
        if action == 'windows-status':
            return _windows_status(body)
        if action == 'platform-evidence':
            from . import platform_evidence as vpn_platform_evidence
            if set(body) != {'action', 'document'} or body['document'] is None:
                raise VpnError('invalid_evidence')
            return vpn_platform_evidence.evaluate_json(_evidence(body['document'], vpn_platform_evidence.MAX_BYTES))
        if action == 'paired-evidence':
            from . import leaks as vpn_leaks, readiness as vpn_readiness
            names = ('before', 'after', 'policy')
            optional = {'webrtc_before', 'webrtc_after'}
            if set(body) - optional != {'action', *names} or any(body[k] is None for k in names):
                raise VpnError('invalid_evidence')
            browser = {key: _evidence(body[key], vpn_leaks.MAX_BYTES) for key in optional if key in body}
            report = vpn_leaks.evaluate_pair(*(_evidence(body[k], vpn_leaks.MAX_BYTES) for k in names), **browser)
            return dict(version=1, can_enable_tunnel=False, checks={'leaks': vpn_readiness.leak_check(report)})
        if action == 'evidence':
            from . import conflicts as vpn_conflicts, readiness as vpn_readiness
            if set(body) != {'action', 'leaks', 'conflicts'} or body['leaks'] is body['conflicts'] is None:
                raise VpnError('invalid_evidence')
            checks = vpn_readiness.evidence_checks(leaks=_evidence(body['leaks'], 64 * 1024),
                                                    conflicts=_evidence(body['conflicts'], 512 * 1024))
            for entry in checks['conflicts']['findings']:
                entry['help'] = {language: vpn_conflicts.guidance(entry['code'], language)
                                 for language in vpn_conflicts.LANGUAGES}
            return dict(version=1, can_enable_tunnel=False, checks=checks)
        pool = PersonalPool(self.desk, clock=self._now)
        data = self.desk.path.parent
        if action in ('private-port-open', 'private-port-close'):
            from . import private_port as vpn_private_port
            return vpn_private_port.action(self.desk, pool, body)
        if action in ('split-tun-export', 'default-tun-export'):
            from .clients import split_export as vpn_split_export
            return vpn_split_export.export(self, pool, body)
        if action == 'policy-export':
            from .policy.profile import export
            return export(self, pool, body)
        if action == 'two-hop-export':
            from . import two_hop as vpn_two_hop
            return vpn_two_hop.export(self, pool, body)
        if action == 'router-revoke':
            token = body.get('preview_token')
            if (set(body) != {'action', 'preview_token'} or type(token) is not str
                    or len(token) != 64 or not token.isascii()):
                raise VpnError('invalid_request')
            # A late cancellation must never clear a newer review in another window.
            digest = hashlib.sha256(token.encode()).digest()
            if self._router_review and hmac.compare_digest(self._router_review[2], digest):
                self._router_review = None
            return dict(ok=True)
        if action == 'router-export':
            if body.get('target') in ('homeproxy', 'passwall2', 'podkop'):
                return self._router_nodes(pool, body)
            self._router_review = None
        if action in ('udp-template', 'udp-import', 'udp-probe', 'udp-export'):
            return self._udp_action(pool, body)
        if action == 'rank':
            if set(body) != {'action', 'selection', 'limit'}:
                raise VpnError('invalid_request')
            if self.desk.running or self.desk.sync.busy:
                raise VpnError('busy')
            return dict(selection=pool.rank(body['selection'], limit=body['limit']))
        if body == {'action':'status'}:
            from . import private_port as vpn_private_port
            # This pool is new and unapproved. Use one eligibility snapshot
            # and expose only the protocol in addition to the chooser fields.
            with self.desk.lock:
                try:
                    available = pool._available()
                    candidates = [dict(_safe_fields(item, self._now()), scheme=item['proxy'].partition('://')[0])
                                  for _, item in available.values()]
                    self._udp.decorate(candidates, available)
                except Exception:
                    raise VpnError('unavailable') from None
            return dict(running=False, tunnel=False, core=vpn_distribution.status(data),
                        candidates=candidates, devices=self._devices(available=available),
                        **vpn_private_port.public(self.desk),
                        **({'udp_probe_ready': True} if self._udp.configured() else {}),
                        **({'share': self.share.ready} if self.share.ready != 'off' else {}),
                        udp_policy=vpn_devices.udp_policy(), restore=self.restore.summary())
        if action == 'restore-status':
            if not set(body) <= {'action', 'entry_id'}:
                raise VpnError('invalid_request')
            entry_id = body.get('entry_id')
            if entry_id is not None and type(entry_id) is not str:
                raise VpnError('unknown_restore')
            report = self.restore.report(delivery_guard=self.delivery, entry_id=entry_id)
            # The journal verifies current eligibility and consumes the token.
            # Also bind it to the subset actually offered in this review.
            for entry in report['entries']:
                key = entry['entry_id']
                if entry['can_resume']:
                    self._reviewed[key] = frozenset(_selection(entry['resumable_selection']))
                else:
                    self._reviewed.pop(key, None)
            return report
        if action == 'restore-discard':
            if not set(body) <= {'action', 'confirm', 'entry_id'}:
                raise VpnError('invalid_request')
            entry_id = body.get('entry_id')
            result = self.restore.discard(entry_id=entry_id, confirm=body.get('confirm'))
            if entry_id is None:
                self._reviewed.clear()
            else:
                self._reviewed.pop(entry_id, None)
            return result
        invite = action == 'invite'
        limit = None
        if invite:
            if body.get('confirm_share') is not True:
                raise VpnError('confirmation_required')
            if self.share.ready != 'ready':
                raise VpnError('invalid_share_settings')
            body = dict(body)
            body.pop('confirm_share')
            if 'device_limit_mb' in body:
                limit = body.pop('device_limit_mb')
                if (type(limit) is not int or not 1 <= limit <= 1_000_000 or
                        type(body.get('selection')) is not list or len(body['selection']) != 1):
                    raise VpnError('invalid_limit')
            body['action'] = action = 'issue'
        country_plan = None
        direct_subscription = False
        document = None
        if 'country_routes' in body:
            from . import country_plan as vpn_country_plan
            if (action not in ('country-export', 'router-export', 'issue', 'restore-issue', 'formats')
                    or 'destination_policy' in body or body.get('confirm') is not True):
                raise VpnError('invalid_policy')
            if self.desk.running or self.desk.sync.busy:
                raise VpnError('busy')
            body = dict(body)
            subscription = action in ('issue', 'restore-issue')
            direct = _direct_consent(body, subscription=subscription)
            if direct and (invite or action == 'router-export'):
                raise VpnError('invalid_policy')
            direct_subscription = direct.get('confirm_direct_subscription', False)
            policy, country_plan = vpn_country_plan.prepare(
                pool, body.get('selection'), body.pop('country_routes'), subscription=subscription, **direct)
            body['destination_policy'] = policy
        elif action == 'country-export':
            raise VpnError('invalid_policy')
        if 'destination_policy' in body:
            if action not in ('issue', 'restore-issue', 'export', 'country-export', 'router-export', 'formats') or body['destination_policy'] is None:
                raise VpnError('invalid_policy')
            document = normalized_policy('clash' if action in ('formats', 'router-export') else body.get('format'),
                                         body['destination_policy'])
            body = dict(body, destination_policy=document)
        if action == 'restore-issue':
            revision = self.delivery.state()['revision']
            record, selection, fmt, minutes, include_creds, confirm_creds = self.restore.prepare_issue(
                body=body, delivery_guard=self.delivery, delivery_revision=revision, country_plan=country_plan)
            reviewed = self._reviewed.pop(record.entry_id, frozenset())
            if not reviewed.issuperset(_selection(selection)):
                raise VpnError('selection_changed')
            if not self.delivery.matches_revision(revision):
                raise VpnError('preview_expired')
            issued = self.subscriptions.issue(
                selection, kind=fmt, ttl=minutes * 60, confirm=True,
                include_credentials=include_creds, confirm_credentials=confirm_creds, destination_policy=document,
                country_plan=country_plan, confirm_direct_subscription=direct_subscription)
            try:
                if not self.delivery.matches_revision(revision):
                    raise VpnError('preview_expired')
                if record.device_name:
                    from .sharing.grants import GrantStore
                    with suppress(VpnError):
                        GrantStore(data, clock=self._now).set_label(
                            issued['grant']['id'], record.device_name, confirm=True)
                self.restore.complete_issue(
                    record.entry_id, grant=issued['grant'], selection=selection,
                    fmt=fmt, minutes=minutes, include_credentials=include_creds, destination_policy=document, country_plan=country_plan)
            except Exception:
                self._cancel_unpublished(issued)
                raise
            return dict(grant=issued['grant'], url=issued['url'], restored_from=record.entry_id,
                        reused_token=False, can_enable_tunnel=False, tunnel=False,
                        routes_changed=False, auto_activated=False)
        if action == 'label':
            from .sharing.grants import GrantStore
            if set(body) != {'action', 'id', 'name', 'confirm'}:
                raise VpnError('invalid_request')
            served = self.subscriptions.status()['served']
            if not any(item['grant']['id'] == body['id'] for item in served):
                raise VpnError('unknown_grant')
            GrantStore(data, clock=self._now).set_label(body['id'], body['name'], confirm=body['confirm'])
            self.restore.track_label(body['id'], body['name'].strip(' '))
            return self._devices()
        if action == 'renew':
            body = dict(body)
            direct = _direct_consent(body, subscription=True)
            if set(body) != {'action', 'id', 'minutes', 'confirm'}:
                raise VpnError('invalid_request')
            if type(body['minutes']) is not int or not 1 <= body['minutes'] <= 1440:
                raise VpnError('invalid_lifetime')
            if self.desk.running or self.desk.sync.busy:
                raise VpnError('busy')
            devices = self._devices(self.subscriptions.renew(
                body['id'], ttl=body['minutes'] * 60, confirm=body['confirm'], **direct))
            renewed = next((item['grant'] for item in devices['served'] if item['grant']['id'] == body['id']), None)
            if renewed is not None:
                self.restore.track_renewed(body['id'], minutes=body['minutes'], expires_at=renewed['expires_at'])
            return devices
        if action in ('revoke','revoke-all'):
            if body.get('confirm') is not True:
                raise VpnError('confirmation_required')
            if action == 'revoke' and set(body) == {'action','id','confirm'}:
                self.subscriptions.revoke(body['id'])
                self.share.revoke(body['id'])
                self.restore.forget_active(body['id'])
                status = self.subscriptions.status()
                if status['store'] != 'ok':
                    self.subscriptions.stop_idle_listener()
                elif (not status['served'] and
                        (self.share.check_status()['state'] == 'idle' or not self.subscriptions.stop_idle_listener())):
                    self.share.close()
                    self.subscriptions.close()
                    self.subscriptions = self._new_server()
            elif action == 'revoke-all' and set(body) == {'action','confirm'}:
                self.share.close()
                self.subscriptions.close()
                self.restore.forget_active()
                self.subscriptions = self._new_server()
            else:
                raise VpnError('invalid_request')
            return self._devices()
        if action == 'app-export':
            from .clients import app_routes as vpn_app_routes
            # Legacy requests have no exceptions. Never drop a policy or convert
            # a process rule to an unrestricted profile for a different client.
            legacy = {'action', 'selection', 'confirm', 'apps', 'include_credentials', 'confirm_credentials'}
            extended = legacy | {'format', 'direct_apps', 'blocked_apps', 'confirm_direct'}
            if set(body) != legacy and (set(body) != extended or body['format'] != 'clash'):
                raise VpnError('invalid_request')
            if self.desk.running or self.desk.sync.busy:
                raise VpnError('busy')
            if len(_selection(body['selection'])) != 1:
                raise VpnError('invalid_selection')
            direct, blocked = body.get('direct_apps', []), body.get('blocked_apps', [])
            consent = body.get('confirm_direct', False)
            vpn_app_routes.validate_apps(body['apps'], direct, blocked, consent)
            vpn_devices._check_consent(body['include_credentials'], body['confirm_credentials'])
            apps = list(body['apps'])
            options = dict(direct_apps=list(direct), blocked_apps=list(blocked), confirm_direct=consent,
                           include_credentials=body['include_credentials'])
            try:
                pool.approve(body['selection'], confirm=body['confirm'])
                with self.desk.lock:
                    exits = tuple(pool.resolve())
                    content = vpn_app_routes.render(exits, list(apps), **options,
                                                     confirm=body['confirm_credentials']).to_bytes()
                    if (not vpn_app_routes.verify(content, exits, apps, direct_apps=direct, blocked_apps=blocked,
                                                  confirm_direct=consent, include_credentials=body['include_credentials'])
                            or tuple(pool.resolve()) != exits):
                        raise VpnError('invalid_profile')
                    return dict(filename='workbench-apps.yaml', content=content.decode('utf-8'))
            finally:
                pool.revoke()
        allowed = {'action', 'selection', 'confirm'}
        if document is not None:
            allowed.add('destination_policy')
        if action == 'formats':
            allowed.update(('include_credentials', 'confirm_credentials'))
        if action == 'router-export':
            allowed.update(('max_exits', 'max_bytes', 'include_credentials', 'confirm_credentials'))
        if action in ('export','country-export','issue'):
            allowed.update(('format', 'include_credentials', 'confirm_credentials'))
        if action == 'issue':
            allowed.add('minutes')
        if action not in ('check','readiness','export','country-export','router-export','issue','formats') or set(body) != allowed:
            raise VpnError('invalid_request')
        if action in ('export','country-export','issue') and (type(body['format']) is not str
                                            or body['format'] not in vpn_devices.RENDERERS):
            raise VpnError('invalid_request')
        if self.desk.running or self.desk.sync.busy:
            raise VpnError('busy')
        if action == 'issue':
            if type(body['minutes']) is not int or not 1 <= body['minutes'] <= 1440:
                raise VpnError('invalid_lifetime')
            revision = self.delivery.state()['revision']
            if invite and body['confirm'] is True:
                # Reject plaintext before creating a grant, listener or budget.
                # offer() checks again in case the selection changed meanwhile.
                self.share.require_https_exits(body['selection'])
            issued = self.subscriptions.issue(
                body['selection'], kind=body['format'], ttl=body['minutes'] * 60, confirm=body['confirm'],
                include_credentials=body['include_credentials'], confirm_credentials=body['confirm_credentials'],
                destination_policy=document, country_plan=country_plan,
                confirm_direct_subscription=direct_subscription)
            try:
                if not self.delivery.matches_revision(revision):
                    raise VpnError('preview_expired')
                if invite:
                    # An interrupted network grant requires a brand-new invitation.
                    # Never restore an externally reachable link via a local journal.
                    if limit is not None:
                        from .sharing.usage import DeviceUsageStore
                        DeviceUsageStore(data, clock=self._now).set_policy(
                            issued['grant']['id'], period='total', limit_bytes=limit * 1_000_000,
                            limit_source='measured', confirm=True)
                    return self.share.offer(issued, kind=body['format'], minutes=body['minutes'])
                self.restore.track_issued(
                    grant=issued['grant'], selection=body['selection'], fmt=body['format'],
                    minutes=body['minutes'], include_credentials=body['include_credentials'],
                    destination_policy=document, country_plan=country_plan)
            except Exception:
                self._cancel_unpublished(issued)
                raise
            return issued
        try:
            if action == 'check':
                # The browser can neither choose the binary nor supply a pin.
                path, pin, version = vpn_distribution.resolve_pinned(data)
            approved = pool.approve(body['selection'], confirm=body['confirm'])
            if action == 'router-export':
                from proxy_workbench.network import router_profile
                with self.desk.lock:
                    return router_profile.export_selection(
                        pool, approved, max_exits=body['max_exits'], max_bytes=body['max_bytes'],
                        include_credentials=body['include_credentials'], confirm_credentials=body['confirm_credentials'],
                        document=document, country_plan=country_plan)
            if action == 'formats':
                if country_plan is not None:
                    for kind in ('clash', 'sing-box'):
                        country_plan.render(pool, kind, document, body['include_credentials'], body['confirm_credentials'])
                return vpn_devices.compatibility(self._udp.resolve(pool), include_credentials=body['include_credentials'],
                                                 confirm=body['confirm_credentials'], recheck=lambda: self._udp.resolve(pool),
                                                 destination_policy=document)
            if action == 'readiness':
                from . import readiness as vpn_readiness
                return vpn_readiness.assess(data, exits=pool.resolve())
            if action == 'check':
                checker = Mihomo(path, pin, expected_version=version)
                result = checker.check(pool.resolve())
                # Do not publish a success after a simultaneous relock or rotation.
                pool.resolve()
                return result.public()
            kind = body['format']
            with self.desk.lock:
                if country_plan is not None:
                    content = country_plan.render(pool, kind, document, body['include_credentials'],
                                                  body['confirm_credentials'])
                else:
                    content = render_profile(pool.resolve(), kind, body['include_credentials'],
                                             body['confirm_credentials'], document)
                return dict(filename=vpn_devices.FILENAMES[kind], content=content.decode('utf-8'))
        finally:
            pool.revoke()
