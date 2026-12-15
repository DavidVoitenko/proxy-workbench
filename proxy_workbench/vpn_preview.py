"""One-shot private desktop actions. This endpoint cannot start or install a tunnel."""
from __future__ import annotations

import base64
import threading

from . import personal, vpn_devices, vpn_distribution
from .vpn_core import Mihomo
from .vpn_exits import VpnError
from .vpn_personal import PersonalPool
from .vpn_subscription import Subscriptions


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
    from .vpn_grants import GrantStore, _GRANT_ID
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


class Preview:
    def __init__(self, desk):
        self.desk = desk
        self.lock = threading.Lock()
        self.subscriptions = Subscriptions(desk)
        self.closed = False

    def close(self, *, permanent=True):
        # A relock must invalidate any outstanding links, including when
        # the same file is unlocked before the next request arrives.
        with self.lock:
            if self.closed:
                return
            self.subscriptions.close()
            self.closed = permanent
            if not permanent:
                self.subscriptions = Subscriptions(self.desk)

    def action(self, body):
        if type(body) is not dict:
            raise personal.PersonalError('invalid_request')
        if not self.lock.acquire(blocking=False):
            raise personal.PersonalError('busy')
        try:
            if self.closed:
                raise VpnError('unavailable')
            return self._action(body)
        except VpnError as error:
            raise personal.PersonalError(error.code) from None
        finally:
            self.lock.release()

    def _action(self, body):
        action = body.get('action')
        if body == {'action':'activity'}:
            return _activity(self.desk.path.parent)
        if action == 'platform-evidence':
            from . import vpn_platform_evidence
            if set(body) != {'action', 'document'} or body['document'] is None:
                raise VpnError('invalid_evidence')
            return vpn_platform_evidence.evaluate_json(_evidence(body['document'], vpn_platform_evidence.MAX_BYTES))
        if action == 'evidence':
            from . import vpn_readiness
            if set(body) != {'action', 'leaks', 'conflicts'} or body['leaks'] is body['conflicts'] is None:
                raise VpnError('invalid_evidence')
            checks = vpn_readiness.evidence_checks(leaks=_evidence(body['leaks'], 64 * 1024),
                                                    conflicts=_evidence(body['conflicts'], 512 * 1024))
            return dict(version=1, can_enable_tunnel=False, checks=checks)
        pool = PersonalPool(self.desk)
        data = self.desk.path.parent
        if body == {'action':'status'}:
            return dict(running=False, tunnel=False, core=vpn_distribution.status(data),
                        candidates=pool.candidates(), devices=self.subscriptions.status())
        if action in ('revoke','revoke-all'):
            if body.get('confirm') is not True:
                raise VpnError('confirmation_required')
            if action == 'revoke' and set(body) == {'action','id','confirm'}:
                self.subscriptions.revoke(body['id'])
                if not self.subscriptions.status()['served']:
                    self.subscriptions.close()
                    self.subscriptions = Subscriptions(self.desk)
            elif action == 'revoke-all' and set(body) == {'action','confirm'}:
                self.subscriptions.close()
                self.subscriptions = Subscriptions(self.desk)
            else:
                raise VpnError('invalid_request')
            return self.subscriptions.status()
        allowed = {'action', 'selection', 'confirm'}
        if action in ('export','issue'):
            allowed.update(('format', 'include_credentials', 'confirm_credentials'))
        if action == 'issue':
            allowed.add('minutes')
        if action not in ('check','readiness','export','issue') or set(body) != allowed:
            raise VpnError('invalid_request')
        if action in ('export','issue') and (type(body['format']) is not str
                                            or body['format'] not in vpn_devices.RENDERERS):
            raise VpnError('invalid_request')
        if self.desk.running or self.desk.sync.busy:
            raise VpnError('busy')
        if action == 'issue':
            if type(body['minutes']) is not int or not 1 <= body['minutes'] <= 1440:
                raise VpnError('invalid_lifetime')
            return self.subscriptions.issue(
                body['selection'], kind=body['format'], ttl=body['minutes'] * 60, confirm=body['confirm'],
                include_credentials=body['include_credentials'], confirm_credentials=body['confirm_credentials'])
        try:
            if action == 'check':
                # The browser can neither choose the binary nor supply a pin.
                path, pin, version = vpn_distribution.resolve_pinned(data)
            pool.approve(body['selection'], confirm=body['confirm'])
            if action == 'readiness':
                from . import vpn_readiness
                return vpn_readiness.assess(data, exits=pool.resolve())
            if action == 'check':
                checker = Mihomo(path, pin, expected_version=version)
                result = checker.check(pool.resolve())
                # Do not publish a success after a simultaneous relock or rotation.
                pool.resolve()
                return result.public()
            kind = body['format']
            render = vpn_devices.RENDERERS[kind]
            with self.desk.lock:
                profile = render(pool.resolve(), include_credentials=body['include_credentials'],
                                 confirm=body['confirm_credentials'])
                return dict(filename=vpn_devices.FILENAMES[kind],
                            content=profile.to_bytes().decode('utf-8'))
        finally:
            pool.revoke()
