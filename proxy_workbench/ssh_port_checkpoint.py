"""Opt-in progress for one ordered group of saved SSH checks."""

from __future__ import annotations

import hmac
import os
import secrets
import stat
import threading
from contextlib import ExitStack, contextmanager

from . import maintenance, ssh_port_saved
from .ssh_port import _require
from .vpn_exits import VpnError


class Checkpoint:
    def __init__(self, data, name, resume, profiles):
        _require(ssh_port_saved.NAME.fullmatch(name))
        self.name = name
        self.mode = 'resume' if resume else 'checkpoint'
        self.path = data / f'ssh-batch-{name}.json'
        self.profiles = profiles
        self.passed = [None] * len(profiles)
        self.lock = threading.Lock()
        self.blocked = None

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

    def _seal(self, revision, clean, passed):
        values = ssh_port_saved.digest([revision, clean, passed])
        return hmac.digest(self._key, values.encode(), 'sha256').hex()

    def inspect(self, request, bindings, reviews, rows):
        """Rebind every slot, including skipped ones. Only a seal leaves memory."""
        scope = [(r.selection, r.pin) for r in reviews]
        self._key = bytes.fromhex(ssh_port_saved.digest(
            ['ssh-batch-progress-v1', self.name, request, bindings, scope]))
        state = ssh_port_saved.read_private(self.path)
        if self.mode == 'checkpoint':
            _require(state is None, 'checkpoint_exists')
        else:
            _require(state is not None, 'checkpoint_missing')
            _require(set(state) == {'revision', 'clean', 'passed', 'seal'}, 'checkpoint_changed')
            revision, clean, passed = state['revision'], state['clean'], state['passed']
            _require(type(revision) is str and len(revision) == 32 and type(clean) is bool
                     and type(passed) is list and len(passed) == len(rows)
                     and all(t is None or type(t) is int and 0 < t < 253402300800 for t in passed)
                     and type(state['seal']) is str and state['seal'].isascii()
                     and hmac.compare_digest(state['seal'], self._seal(revision, clean, passed)),
                     'checkpoint_changed')
            _require(clean, 'cleanup_unconfirmed')
            _require(None in passed, 'checkpoint_complete')
            self.passed = passed
        for row, checked_at in zip(rows, self.passed):
            if checked_at is None:
                row['action'] = 'check'
            else:
                row.update(action='previously_passed', checked_at=checked_at)
        return [self.mode, self.name, state]

    def _write(self, clean):
        revision = secrets.token_hex(16)
        state = {'revision': revision, 'clean': clean, 'passed': self.passed,
                 'seal': self._seal(revision, clean, self.passed)}
        ssh_port_saved.write_private(self.path, state)

    def _report(self, row):
        with self.lock:
            if row['result'] == 'cleanup_unconfirmed':
                self.blocked = 'cleanup_unconfirmed'
            elif row['result'] == 'passed':
                self.passed[self.profiles.index(row['profile'])] = row['checked_at']
                try:
                    self._write(False)
                except VpnError:
                    self.blocked = self.blocked or 'ssh_storage'

    def execute(self, reviews, measure, check_owner, *, report=None):
        # Any abrupt exit after launch leaves cleanup unconfirmed on disk.
        self._write(False)
        previous = {name: {'profile': name, 'result': 'previously_passed', 'checked_at': at}
                    for name, at in zip(self.profiles, self.passed) if at is not None}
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
        ok = not self.blocked and None not in self.passed
        summary = {'state': 'finished', 'ok': ok, 'results': results, 'resumable': not self.blocked and not ok}
        if self.blocked:
            summary['code'] = self.blocked
        return summary
