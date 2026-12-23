"""Reuse unchanged, verified portions of a consecutive published ranking.

The index contains only a digest and row count per decoder block. References
to public rows and candidate bits survive only for the current reload. Any
non-streaming decode discards this provisional state before starting over.
"""
from __future__ import annotations

import hashlib

from . import stability as api_stability

# Bound the index itself, even when processing unusual multi-gigabyte rankings.
_MAX_BLOCKS = 8192
_SCOPE = ('kind', 'legacy', 'collection_id', 'profile', 'profile_revision',
          'network_id', 'request_profile_digest')


def same_scope(before, after):
    """Match the inputs of the stability projection without coercing booleans."""
    for field in _SCOPE:
        a, b = before.get(field), after.get(field)
        if type(a) is not type(b) or a != b:
            return False
    return True


class RankedChunks:
    """One read. A changed chunk takes the ordinary decoder and projection."""

    # Keep scattered updates from invalidating dozens of unchanged rows.
    block_size = 16 * 1024

    def __init__(self, previous, rows, status, candidates):
        self.previous = previous
        self.rows = rows
        self.status = status
        self.candidates = candidates
        self.index = {}
        self.spans = []
        self.pending = None

    def begin(self, status):
        """Only verified, current-format publications can supply or use the index."""
        if status.kind != 'published' or status.legacy or not status.generation:
            self.discard()
            return False
        if not same_scope(self.status, status.as_dict()):
            self.done()
        return True

    def lookup(self, start, block):
        """The normal parser has already checked framing on both sides of this block."""
        if len(self.index) >= _MAX_BLOCKS:
            self.done()
            return None
        digest = hashlib.sha256(block).digest()
        self.pending = digest
        old = self.previous.get(start)
        if old is None or old[0] != digest:
            if self.rows and not self.spans and len(self.index) >= 3:
                # The first four blocks are unrelated. Release the previous
                # publication at once instead of retaining a moving window
                # of old dictionaries through a complete replacement.
                self.done()
            return None
        stop = start + old[1]
        if stop > len(self.rows) or stop > len(self.candidates):
            return None
        self.spans.append((start, stop))
        return self.rows[start:stop]

    def record(self, start, size):
        if self.pending is not None:
            self.index[start] = self.pending, size
            self.pending = None
        if start < len(self.rows):
            # Do not keep a second publication's worth of dictionaries while
            # decoding. The caller detached this list from the old view.
            length = min(size, len(self.rows) - start)
            self.rows[start:start+length] = [None] * length

    def done(self):
        self.previous = {}
        self.rows = ()

    def discard(self):
        self.done()
        self.spans.clear()
        self.index.clear()
        self.pending = None

    def projection(self, rows, status):
        """Use prior candidate bits only for matching blocks in the same scope."""
        if not self.spans:
            return api_stability.candidates(rows, status), None
        reused = bytearray(len(rows))
        flags = bytearray()
        first = 0
        for start, end in self.spans:
            if first < start:
                flags.extend(api_stability.candidates(rows[first:start], status))
            flags.extend(self.candidates[start:end])
            reused[start:end] = b'\x01' * (end - start)
            first = end
        if first < len(rows):
            flags.extend(api_stability.candidates(rows[first:], status))
        return bytes(flags), reused
