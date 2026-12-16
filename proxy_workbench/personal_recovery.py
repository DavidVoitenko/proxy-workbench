"""A manual check's unfinished work, kept only while its desk is open."""
from __future__ import annotations

import math
import secrets
import time

from .personal import PersonalError


class Remaining:
    """All calls are under the PersonalDesk lock. No URL, passwords or bodies are retained."""

    def __init__(self, items, task, config, minutes, retry, *, original=None):
        self.token = secrets.token_hex(16)
        self.spec = task, config['exit_lookup'], minutes
        self.retry = retry
        self.pending = {row['id']: self.identity(row) for row in items}
        self.total = len(items) if original is None else original.total
        self.retry_at = None
        self.until = None

    @staticmethod
    def identity(row):
        return row['storage'], row['revision'], row['checked_at']

    def finished(self, row):
        self.pending.pop(row['id'], None)

    def settle(self, progress):
        when = progress.get('retry_at')
        if type(when) in (float, int) and math.isfinite(when) and when > time.time():
            self.retry_at = when
            self.until = time.monotonic() + (when - time.time())

    def waiting(self):
        return self.until is not None and (time.monotonic() < self.until or time.time() < self.retry_at)

    def summary(self):
        result = dict(token=self.token, pending=len(self.pending), total=self.total, retry=self.retry)
        if self.waiting():
            result['retry_at'] = max(self.retry_at, time.time() + self.until - time.monotonic())
        return result

    def select(self, desk, body):
        from . import personal_profiles
        if self.waiting():
            raise PersonalError('check_cooldown')
        if (body.get('confirm') is not True or body.get('retry_quarantined', False) is not self.retry or
                set(body) - {'token', 'confirm', 'retry_quarantined', 'target', 'expected_status',
                             'reference', 'contains', 'interval_min', 'exit_lookup'}):
            raise PersonalError('invalid_request')
        try:
            task, config, minutes = personal_profiles.validate(body)
        except (ValueError, KeyError, TypeError):
            raise PersonalError('invalid_target') from None
        if (task, config['exit_lookup'], minutes) != self.spec:
            raise PersonalError('check_profile_changed')
        # An interrupted check never expands to newly imported, replaced or moved accounts.
        # Another run or a provider edit can invalidate an old selection between clicks.
        records = {}
        wanted = tuple(self.pending)
        for row in desk._items(access_ids=wanted if len(wanted) <= 500 else None):
            key = row['id']
            if key not in self.pending:
                continue
            if (key in records or self.identity(row) != self.pending[key] or
                    row['status'] in ('expired', 'delete_pending')):
                raise PersonalError('check_selection_changed')
            records[key] = row
        if len(records) != len(wanted):
            raise PersonalError('check_selection_changed')
        if desk.listener and desk.listener.access_id in records:
            raise PersonalError('disconnect_first')
        return [records[key] for key in wanted]
