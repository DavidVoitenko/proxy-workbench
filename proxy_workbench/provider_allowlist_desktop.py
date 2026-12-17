"""One explicitly confirmed, finite Webshare run in the loopback owner session."""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import secrets
import threading

import httpx

from . import personal, provider_allowlist as allow, provider_sync, secrets as vaults


def _path():
    # Keep snapshots and one-shot claims together, outside Desktop backup/restore.
    return Path.home() / '.proxy-workbench-webshare' / 'home.json'


def _credential(desk, expected=None):
    with desk.lock:
        conn = desk._db.get('system')
        account = provider_sync._account(conn)
        allow._require(not desk.closed and account and not account['failure']
                       and not provider_sync._awaiting_review(conn, account)
                       and provider_sync._account_id('system', 'webshare', account['ref']),
                       'account_unavailable')
        vault = desk._vault('system')
        allow._require(vault is not None, 'vault_unavailable')
        try:
            token = vault.get(account['ref'])
        except vaults.SecretError:
            raise allow._Refused('vault_unavailable') from None
        allow._require(token.username == 'webshare' and re.fullmatch(r'[!-~]{1,1024}', token.password)
                       and token.matches(token.password), 'account_unavailable')
        binding = account['ref'], token.revision, allow._digest(token.verifier.encode())
        allow._require(expected is None or binding == expected, 'account_unavailable')
        return token.password, binding


class _DesktopPlan(allow._HomePlan):
    def __init__(self):
        path = allow.local_path(_path())
        parent = path.parent.lstat()
        allow._require(os.name != 'posix' or (parent.st_uid == os.getuid() and not parent.st_mode & 0o077),
                       'invalid_snapshot')
        super().__init__(path)
        self.stop = threading.Event()

    def before_write(self):
        _credential(self.desk, self.binding)
        self.check()
        allow._require(not self.stop.is_set(), 'paused')


class HomeMaintenance:
    def __init__(self, desk):
        self.desk = desk
        self.lock = threading.Lock()
        self.closed = self.previewing = False
        self.preview = self.active = self.worker = None
        self.last = {}
        self.retry_at = 0

    def close(self):
        with self.lock:
            self.closed = True
            self.preview = None
            if self.active:
                self.active.stop.set()
            worker = self.worker
        if worker:
            worker.join(timeout=1)

    def action(self, body):
        try:
            if type(body) is not dict:
                raise personal.PersonalError('invalid_request')
            action = body.get('action')
            if action == 'status' and len(body) == 1:
                return self._status()
            if body.get('confirm') is not True:
                raise personal.PersonalError('invalid_request')
            if action == 'preview' and set(body) == {'action', 'confirm', 'scope', 'interval'}:
                seconds = body['interval']
                if type(seconds) is int and 60 <= seconds <= 86400:
                    return self._preview(body['scope'], seconds)
            if action == 'apply' and set(body) == {'action', 'confirm', 'ticket', 'ips', 'maintain'}:
                return self._apply(body)
            if action in ('revoke', 'pause') and set(body) == {'action', 'confirm', 'scope'}:
                with self.lock:
                    home = self.active or _DesktopPlan()
                    allow._require(home.scope == body['scope'], 'snapshot_changed')
                    if action == 'revoke':
                        home.revoke()
                    else:
                        allow._require(self.active is not None, 'snapshot_changed')
                    self.preview = None
                    home.stop.set()
                return self._status()
            raise personal.PersonalError('invalid_request')
        except allow._RateLimited as exc:
            with self.lock:
                self.retry_at = math.ceil(allow.time.time() + exc.delay)
            return dict(error='rate_limited', wait_seconds=exc.delay)
        except allow._Refused as exc:
            return dict(error=str(exc))
        except personal.PersonalError:
            raise
        except Exception:
            # Never return a vault, provider or local path exception.
            return dict(error='unavailable')

    def _status(self):
        with self.lock:
            home = self.active or _DesktopPlan()
            doc = home.doc
            data = dict(scope=home.scope, plan=str(doc['plan_id']), kind=doc['proxy_type'],
                        price=str(doc['monthly_price_usd']), until=doc['expires_at'],
                        ips=list(doc['exclusive_ips']), running=bool(self.active))
            if self.last.get('scope') == home.scope:
                data.update(self.last)
            if self.active:
                if home.stop.is_set():
                    data['stopping'] = True
                return data
            try:
                home.load()
                data.update(remaining=home.remaining, record=str(home.ids[-1]))
                wait = math.ceil(max(self.retry_at, home.retry_at) - allow.time.time())
                if wait > 0:
                    data.update(blocked='rate_limited', wait_seconds=wait)
                elif data.get('error') == 'rate_limited':
                    data.pop('error')
                    data.pop('wait_seconds', None)
            except allow._Refused as exc:
                data['blocked'] = str(exc)
                if data['blocked'] == 'move_limit':
                    data.update(remaining=0, record=str(home.ids[-1]))
            return data

    def _preview(self, scope, interval):
        with self.lock:
            allow._require(not self.closed and not self.previewing and not self.active, 'busy')
            self.preview = None
            self.previewing = True
        try:
            home = _DesktopPlan()
            allow._require(home.scope == scope, 'snapshot_changed')
            with allow._watch_lock(home.source.path):
                home.load()
                wait = math.ceil(max(self.retry_at, home.retry_at) - allow.time.time())
                if wait > 0:
                    return dict(error='rate_limited', wait_seconds=wait)
                key, home.binding = _credential(self.desk)
                home.desk = self.desk
                with httpx.HTTPTransport(trust_env=False, retries=0) as wire:
                    reading = home.observe(allow._Webshare(wire, key, home.doc))
                ticket = secrets.token_hex(24)
                with self.lock:
                    allow._require(not self.closed, 'paused')
                    home.check()
                    self.preview = ticket, home, interval, reading, allow.time.monotonic() + 120
                owner = reading[1][home.ids[-1]]
                return dict(ticket=ticket, owner=owner['ip_address'], observed=reading[2],
                            remaining=home.remaining, phrases=home.phrases(interval))
        finally:
            with self.lock:
                self.previewing = False

    def _apply(self, body):
        with self.lock:
            allow._require(not self.closed and not self.active and not self.previewing, 'busy')
            allow._require(self.preview and body['ticket'] == self.preview[0], 'review_expired')
            _, home, interval, reading, deadline = self.preview
            self.preview = None
            allow._require(allow.time.monotonic() < deadline, 'review_expired')
            allow._require((body['ips'], body['maintain']) == home.phrases(interval), 'cancelled')
            home.check()
            home.unclaimed()
            self.active = home
            self.last = dict(scope=home.scope, state='checking', remaining=home.remaining,
                             record=str(home.ids[-1]), interval=interval)
            self.worker = threading.Thread(target=self._run, args=(home, interval, reading),
                                           name='webshare-home', daemon=True)
            try:
                self.worker.start()
            except RuntimeError:
                self.worker = self.active = None
                self.last = {}
                raise
            return dict(started=True)

    def _run(self, home, interval, approved):
        progress = dict(self.last)
        try:
            with allow._watch_lock(home.source.path), httpx.HTTPTransport(trust_env=False, retries=0) as wire:
                previous = None
                while home.remaining:
                    allow._require(not home.stop.is_set(), 'paused')
                    key, _ = _credential(self.desk, home.binding)
                    api = allow._Webshare(wire, key, home.doc)
                    reading = home.observe(api)
                    allow._require(not home.stop.is_set(), 'paused')
                    if approved is not None:
                        allow._require(reading == approved, 'state_changed')
                        home.enroll(reading[1])
                        approved = None
                    progress['state'] = 'monitoring'
                    previous = home.advance(api, reading, previous, progress)
                    del api, key
                    if previous is not None:
                        progress['state'] = 'pending'
                    progress.update(record=str(home.ids[-1]), remaining=home.remaining)
                    with self.lock:
                        self.last = dict(progress)
                    if home.remaining:
                        home.check()
                        home.stop.wait(min(interval, home.deadline - allow.time.monotonic()))
        except allow._RateLimited as exc:
            progress.update(error='rate_limited', wait_seconds=exc.delay)
            with self.lock:
                self.retry_at = math.ceil(allow.time.time() + exc.delay)
            if home.state.previous is not None:
                home.retry_at = self.retry_at
                try:
                    home.save()
                except Exception:
                    progress['error'] = 'invalid_home_state'
        except allow._Refused as exc:
            progress['error'] = str(exc)
        except Exception:
            progress['error'] = 'unavailable'
        finally:
            with self.lock:
                self.last = progress
                self.active = None
