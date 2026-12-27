"""Revalidate public UI assets without retaining their bodies in memory."""
import hashlib
import os
import stat
import threading


MAX_ASSET_BYTES = 16 * 1024 * 1024
MAX_TAGS = 256
MAX_PAGES = 16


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


def _read_named(path):
    """The content and the stamp of its name, or no stamp when the file changed meanwhile.

    Windows can describe one file differently by its name and by an open handle. The next look goes by name.
    """
    before = _stamp(path.stat())
    content, _ = read_asset(path)
    return content, before if _stamp(path.stat()) == before else None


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

        content, stamp = _read_named(source)
        for old, new in substitutions:
            content = content.replace(old.encode(), new.encode())
        tag = hashlib.sha1(content).hexdigest()[:24]
        if stamp is None:
            return content, tag
        with self._lock:
            if source not in self._tags and len(self._tags) >= MAX_TAGS:
                del self._tags[next(iter(self._tags))]
            self._tags[source] = stamp, substitutions, tag
        return content, tag


class PageCache:
    """Bounded cache of rendered index.html variants keyed by file stamp and flags."""

    def __init__(self):
        self._pages = {}
        self._lock = threading.Lock()

    def render(self, index_path, key_parts, builder):
        stamp = _stamp(index_path.stat())
        key = (stamp, *key_parts)
        with self._lock:
            cached = self._pages.get(key)
        if cached is not None:
            return cached
        content, stamp = _read_named(index_path)
        rendered = builder(content.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')).encode('utf-8')
        if stamp is None:
            return rendered
        key = (stamp, *key_parts)
        with self._lock:
            if key not in self._pages and len(self._pages) >= MAX_PAGES:
                del self._pages[next(iter(self._pages))]
            self._pages[key] = rendered
        return rendered
