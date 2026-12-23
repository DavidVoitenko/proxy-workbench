"""Opt-in progress for one ordered group of saved SSH checks."""

from __future__ import annotations

import hmac
import os
import secrets
import stat
import threading
from contextlib import ExitStack, contextmanager

from proxy_workbench.base import maintenance
from . import port_check as ssh_port_check, port_saved as ssh_port_saved
from .port import _require
from ..exits import VpnError


def _valid_outcome(value):
    # No service details, worker diagnostics or profile names in the checkpoint.
    return ssh_port_check.valid(value) or (
        type(value) is dict and set(value) == {'result'}
        and value['result'] in ('ssh_unavailable', 'ssh_closed', 'listener_unverified', 'review_changed', 'ssh_storage')
    )


class Checkpoint:
    def __init__(self, data, name, resume, profiles, *, exact=False):
        _require(ssh_port_saved.NAME.fullmatch(name))
        self.name = name
        self.mode = 'resume' if resume else 'checkpoint'
        self.path = data / f'ssh-batch-{name}.json'
        self.profiles = profiles
        self.exact = exact
        self.field = 'outcomes' if exact else 'passed'
        self.slots = [None] * len(profiles)
        self.lock = threading.Lock()
        self.blocked = None
        self.revision = None

    @contextmanager
    def exclusive(self):
        # Hold the cross-process lock from the confirmed re-read to final cleanup.
        path = self.path.with_suffix('.lock')
        with ExitStack() as stack:
            try:
                info = path.lstat()
            except FileNotFoundError:
                pass
            else:
                _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                         and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                         and (os.name == 'nt' or info.st_uid == os.getuid()), 'ssh_storage')
            try:
                stack.enter_context(maintenance.exclusive_lock(path))
            except (RuntimeError, OSError):
                raise VpnError('checkpoint_busy') from None
            yield

    def _seal(self, revision, clean, slots):
        # write_private sorts object keys, including the nested HTTPS counters.
        if self.exact:
            slots = [sorted(value.items()) if value else None for value in slots]
        values = ssh_port_saved.digest([revision, clean, slots])
        return hmac.digest(self._key, values.encode(), 'sha256').hex()

    def _load(self, request, bindings, reviews):
        """Rebind every slot, including skipped ones. Only a seal leaves memory."""
        scope = [(r.selection, r.pin) for r in reviews]
        domain = 'ssh-batch-exact-v1' if self.exact else 'ssh-batch-progress-v1'
        self._key = bytes.fromhex(ssh_port_saved.digest([domain, self.name, request, bindings, scope]))
        state = ssh_port_saved.read_private(self.path)
        if self.mode == 'checkpoint':
            _require(state is None, 'checkpoint_exists')
        else:
            _require(state is not None, 'checkpoint_missing')
            _require(set(state) == {'revision', 'clean', self.field, 'seal'}, 'checkpoint_changed')
            revision, clean, slots = state['revision'], state['clean'], state[self.field]
            _require(type(revision) is str and len(revision) == 32 and type(clean) is bool
                     and type(slots) is list and len(slots) == len(reviews)
                     and all(t is None or (_valid_outcome(t) if self.exact else
                                          type(t) is int and 0 < t < 253402300800) for t in slots)
                     and type(state['seal']) is str and state['seal'].isascii()
                     and hmac.compare_digest(state['seal'], self._seal(revision, clean, slots)),
                     'checkpoint_changed')
        return state

    def _describe(self, rows, slots, *, clean=True):
        for row, value in zip(rows, slots):
            if value is None:
                row['action'] = 'check' if clean else 'blocked'
            elif self.exact:
                row.update(action='reuse', previous=value)
            else:
                row.update(action='previously_passed', checked_at=value)

    def status(self, request, bindings, reviews):
        """Report only the validated snapshot. Never expose a revision, seal or review."""
        state = self._load(request, bindings, reviews)
        slots = state[self.field]
        remaining = slots.count(None)
        rows = [{'profile': name} for name in self.profiles]
        self._describe(rows, slots, clean=state['clean'])
        summary = {'state': 'status', 'exact': self.exact, 'profiles': rows,
                   'completed': len(slots) - remaining, 'remaining': remaining,
                   'resumable': state['clean'] and remaining > 0}
        if not summary['resumable']:
            summary['code'] = 'checkpoint_complete' if state['clean'] else 'cleanup_unconfirmed'
        return summary

    def inspect(self, request, bindings, reviews, rows):
        state = self._load(request, bindings, reviews)
        if state is not None:
            _require(state['clean'], 'cleanup_unconfirmed')
            _require(None in state[self.field], 'checkpoint_complete')
            self.slots = state[self.field]
            self.revision = state['revision']
        self._describe(rows, self.slots)
        return [self.mode, self.name, self.field, state]

    def _write(self, clean):
        revision = secrets.token_hex(16)
        state = {'revision': revision, 'clean': clean, self.field: self.slots,
                 'seal': self._seal(revision, clean, self.slots)}
        ssh_port_saved.write_private(self.path, state)
        self.revision = revision

    def _report(self, row):
        with self.lock:
            if row['result'] == 'cleanup_unconfirmed':
                self.blocked = 'cleanup_unconfirmed'
                return
            if self.exact:
                if row['result'] in ('cancelled', 'deadline'):
                    return
                value = {key: item for key, item in row.items() if key != 'profile'}
                if not _valid_outcome(value):
                    self.blocked = 'ssh_storage'
                    return
            elif row['result'] == 'passed':
                value = row['checked_at']
            else:
                return
            self.slots[self.profiles.index(row['profile'])] = value
            try:
                self._write(False)
            except VpnError:
                self.blocked = self.blocked or 'ssh_storage'

    def execute(self, reviews, measure, check_owner, *, report=None):
        # Any abrupt exit after launch leaves cleanup unconfirmed on disk.
        self._write(False)
        previous = {}
        for name, value in zip(self.profiles, self.slots):
            if value is not None:
                previous[name] = (dict(value, profile=name) if self.exact else
                                  {'profile': name, 'result': 'previously_passed', 'checked_at': value})
        pending = [r for r in reviews if r.selection[0] not in previous]

        def guard():
            check_owner()
            _require(not self.blocked, 'cancelled')

        def record(row):
            self._report(row)
            if report:
                report(row)

        if report:
            for row in previous.values():
                report(row)
        current = measure(pending, guard, record)
        if not self.blocked:
            try:
                self._write(True)
            except VpnError:
                self.blocked = 'ssh_storage'
        by_name = {**previous, **{row['profile']: row for row in current}}
        results = [by_name[name] for name in self.profiles]
        remaining = self.slots.count(None)
        ok = not self.blocked and not remaining and all(r['result'] in ('passed', 'previously_passed') for r in results)
        summary = {'state': 'finished', 'ok': ok, 'results': results, 'resumable': not self.blocked and remaining > 0}
        if self.exact:
            summary.update(exact=True, remaining=remaining)
            for row in results:
                row.update(reused=row['profile'] in previous, ready=row['result'] == 'passed')
        if self.blocked:
            summary['code'] = self.blocked
        return summary
