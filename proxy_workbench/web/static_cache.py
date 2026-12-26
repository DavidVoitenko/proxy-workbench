"""Revalidate public UI assets without retaining their bodies in memory."""
import hashlib
import os
import stat
import threading


MAX_ASSET_BYTES = 16 * 1024 * 1024
MAX_TAGS = 256


def _stamp(info):
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ASSET_BYTES:
        raise OSError('Invalid UI asset')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def read_asset(path):
    with path.open('rb') as handle:
        before = _stamp(os.fstat(handle.fileno()))
        content = handle.read(before[2] + 1)
        if len(content) != before[2] or before != _stamp(os.fstat(handle.fileno())):
            raise OSError('UI asset changed during read')
    return content, before


class StaticTags:
    def __init__(self):
        self._tags = {}
        self._lock = threading.Lock()

    def read(self, source, substitutions, matches):
        # A replacement may have the same size and timestamp as its predecessor.
        stamp = _stamp(source.stat())
        with self._lock:
            known = self._tags.get(source)
        if known and known[:2] == (stamp, substitutions) and matches(known[2]):
            return None, known[2]

        content, stamp = read_asset(source)
        for old, new in substitutions:
            content = content.replace(old.encode(), new.encode())
        tag = hashlib.sha1(content).hexdigest()[:24]
        with self._lock:
            if source not in self._tags and len(self._tags) >= MAX_TAGS:
                del self._tags[next(iter(self._tags))]
            self._tags[source] = stamp, substitutions, tag
        return content, tag
