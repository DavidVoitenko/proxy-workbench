"""Private, bounded closure receipts for one saved host."""
from __future__ import annotations

from contextlib import contextmanager
import hmac
import json
import os
import re
import stat

from proxy_workbench.base import local_files as corporate_bundle
from . import port_saved as ssh_port_saved
from .. import distribution as vpn_distribution
from .port import _require
from ..exits import VpnError
from ..wireguard.nm import _stamp


def _private(info):
    _require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
             and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1, 'ssh_storage')


class Journal:
    def __init__(self, data, name, profile):
        self.name = name
        self.path = vpn_distribution._local(data) / f'ssh-host-{name}.json'
        self.scope = ('ssh-host-journal-v1', os.getuid(), str(self.path), profile)
        self.parent = self.path.parent.lstat()
        self.lock = None
        self.stamp = self._stamp()
        self.review = (*self.scope, self.parent.st_dev, self.parent.st_ino, self.stamp)

    @contextmanager
    def exclusive(self):
        """Lock a stable sibling after approval. Each commit replaces the journal."""
        import fcntl

        with corporate_bundle._directory(self.path.parent) as directory:
            self.directory = directory
            _require(os.path.samestat(self.parent, os.fstat(directory)), 'review_changed')
            flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
            try:
                fd = os.open(self.path.with_suffix('.lock').name, flags, 0o600, dir_fd=directory)
            except OSError:
                raise VpnError('ssh_storage') from None
            try:
                self.lock = os.fstat(fd)
                _private(self.lock)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise VpnError('journal_busy') from None
                self.check()
                yield
            finally:
                os.close(fd)
                self.lock = None

    def _stamp(self):
        parent = vpn_distribution._local(self.path.parent).lstat()
        _require(os.path.samestat(parent, self.parent) and not parent.st_mode & 0o022
                 and parent.st_uid == os.getuid(), 'ssh_storage')
        if self.lock:
            _require(os.path.samestat(self.lock, self.path.with_suffix('.lock').lstat()), 'review_changed')
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return None
        _private(info)
        return _stamp(info)

    def _read(self):
        return ssh_port_saved.read_private(self.path)

    def check(self):
        _require(self.stamp == self._stamp(), 'review_changed')

    def _seal(self, entries):
        return hmac.digest(self.key, json.dumps([self.scope, entries]).encode(), 'sha256').hex()

    def load(self, key, receipt_for, checking):
        self.key = key
        self.entries = []
        state = self._read()
        self.check()
        if state is None:
            _require(not checking, 'journal_missing')
            return
        _require(set(state) == {'entries', 'seal'} and type(state['entries']) is list
                 and 1 <= len(state['entries']) <= 8 and type(state['seal']) is str
                 and state['seal'].isascii() and hmac.compare_digest(state['seal'], self._seal(state['entries'])),
                 'journal_changed')
        seen = set()
        for item in state['entries']:
            _require(type(item) is list and len(item) == 2 and type(item[0]) is str
                     and item[1] in ('unconfirmed', 'closed'), 'journal_changed')
            match = re.fullmatch(r'hc1\.([a-f0-9]{32})\.[a-f0-9]{64}', item[0])
            _require(match and match[1] not in seen and hmac.compare_digest(item[0], receipt_for(match[1])),
                     'journal_changed')
            seen.add(match[1])
            self.entries.append(item)
        _require(checking or len(self.entries) < 8, 'journal_full')

    def rows(self):
        return [dict(row=i, session=receipt.split('.')[1], state=state)
                for i, (receipt, state) in enumerate(self.entries, 1)]

    def save(self):
        _require(self.lock, 'ssh_storage')
        self.check()
        state = dict(entries=self.entries, seal=self._seal(self.entries))
        self._write(state)
        self.stamp = self._stamp()
        _require(self._read() == state, 'ssh_storage')
        self.check()

    def _write(self, state):
        ssh_port_saved.write_private(self.path, state)
        try:
            os.fsync(self.directory)
        except OSError:
            raise VpnError('ssh_storage') from None

    def reserve(self, receipt):
        _require(all(previous != receipt for previous, _ in self.entries), 'journal_changed')
        self.entries.append([receipt, 'unconfirmed'])
        self.save()

    def close_row(self, number):
        self.entries[number - 1][1] = 'closed'
        self.save()
