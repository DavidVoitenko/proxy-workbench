"""Lazy result-page views over a published order and its numeric columns.

The API chooses the authorized order. These sequences retain positions only
and can be shared across cursor reads of that same immutable row snapshot.
"""
from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from collections import OrderedDict
from collections.abc import Sequence
from itertools import compress, islice
import math


# At most 3 * 8 * 16 KiB of bitmap payload per indexed order.
_MAX_MASKS_PER_COLUMN = 8


class _LatencyBound(Sequence):
    """Rows with a numeric column at or below a bound, in indexed order.

    Counting and slicing walk a float column and the row tuple in C; only the
    rows of the requested page are touched.  The rows and the order are those
    the per-row filter keeps from the same index.
    """

    def __init__(self, rows, latencies, bound, *, ordered=False):
        self._rows, self._latencies, self._bound = rows, latencies, bound
        # An ascending column gives a prefix of matching rows, so
        # even a deep cursor needs neither a recount nor a scan to its offset.
        self._ordered = ordered
        self._length = bisect_right(latencies, bound) if ordered else None

    def __iter__(self):
        if self._ordered:
            return islice(self._rows, self._length)
        return compress(self._rows, map(self._bound.__ge__, self._latencies))

    def __len__(self):
        if self._length is None:
            self._length = sum(map(self._bound.__ge__, self._latencies))
        return self._length

    def __getitem__(self, index):
        if isinstance(index, slice):
            start, stop, step = index.indices(len(self))
            if step < 1:
                return list(self)[index]
            if self._ordered:
                return list(self._rows[start:stop:step])
            return list(islice(iter(self), start, max(start, stop), step))
        size = len(self)
        position = index + size if index < 0 else index
        if not 0 <= position < size:
            raise IndexError(index)
        return self._rows[position] if self._ordered else next(islice(iter(self), position, None))


class _ThresholdMask:
    """Recent measurement intervals, protected by the view's rank lock.

    Store only observed values bracketing each bound. Any limit in this
    interval selects the same rows, including ties and missing values (+inf).
    """

    def __init__(self, *, ordered=False):
        self.ordered = ordered
        self.recent = []

    @classmethod
    def latency_page(cls, view, rows, column, bound):
        """One unordered latency column per window, independent of caller scope.

        A new country union can replace the column even within a window.
        Compare by identity so equal-sized partitions never share positions.
        """
        with view._rank_lock:
            cached = view._latency_masks
            if cached is None or cached[0] is not column:
                cached = view._latency_masks = column, cls()
            mask = cached[1].match(column, bound)
        return _MaskedRows(rows, mask, None)

    def match(self, column, bound):
        if self.ordered:
            return (1 << bisect_right(column, bound)) - 1
        for index, (lower, upper, mask) in enumerate(self.recent):
            if lower <= bound < upper:
                if index:
                    self.recent.insert(0, self.recent.pop(index))
                return mask
        lower, upper = -math.inf, math.inf
        # Pack the binary digits in C. Row zero is the least significant bit.
        digits = bytearray(b'0') * len(column)
        for i, value in enumerate(column):
            if value <= bound:
                digits[i] = 49  # ASCII '1'
                if value > lower:
                    lower = value
            elif value < upper:
                upper = value
        digits.reverse()
        mask = int(digits, 2)
        self.recent.insert(0, (lower, upper, mask))
        if len(self.recent) > _MAX_MASKS_PER_COLUMN:
            self.recent.pop()
        return mask


class _AgePrefix:
    """Recent expired prefixes by position count, never by request time."""

    def __init__(self, column, expired=0):
        self.order = array('I', sorted(range(len(column)), key=column.__getitem__))
        self.recent = OrderedDict()
        if expired:
            # All positions below the first cutoff form a strict prefix,
            # including ties. Only the count, never the cutoff, is retained.
            self.recent[expired.bit_count()] = expired

    def expired(self, column, cutoff):
        count = bisect_left(self.order, cutoff, key=column.__getitem__)
        if not count:
            return 0
        if count in self.recent:
            self.recent.move_to_end(count)
            return self.recent[count]
        # A moving clock can advance several different age limits between
        # polls. Start at the closest prefix, including the two endpoints.
        nearest = min((0, len(column), *self.recent), key=lambda prior: abs(prior - count))
        if nearest == len(column):
            mask = (1 << nearest) - 1
        else:
            mask = self.recent.get(nearest, 0)
        start, end = sorted((count, nearest))
        changes = bytearray((len(column) + 7) // 8)
        for position in self.order[start:end]:
            changes[position >> 3] |= 1 << (position & 7)
        mask ^= int.from_bytes(changes, 'little')
        self.recent[count] = mask
        if len(self.recent) > _MAX_MASKS_PER_COLUMN:
            self.recent.popitem(last=False)
        return mask


class _MaskedRows(Sequence):
    """One request's matches. Skip blocks by population count on deep pages."""

    def __init__(self, rows, mask, groups):
        self.rows, self.mask, self.groups = rows, mask, groups

    def __len__(self):
        return self.mask.bit_count()

    def __iter__(self):
        # A full pass (e.g. stable_only) must not seek afresh for every
        # position. compress stops at the last set bit. Only zero must be
        # translated, as the byte for '1' is already truthy.
        digits = format(self.mask, 'b')[::-1].encode('ascii')
        return compress(self.rows, digits.replace(b'0', b'\0'))

    def __getitem__(self, index):
        if not isinstance(index, slice):
            position = index + len(self) if index < 0 else index
            if not 0 <= position < len(self):
                raise IndexError(index)
            return self[position:position + 1][0]
        start, stop, step = index.indices(len(self))
        if step != 1:
            return self[:][index]
        if start >= stop:
            return []
        remaining = stop - start
        items = []
        data = self.mask.to_bytes((self.mask.bit_length() + 7) // 8, 'little')
        for offset in range(0, len(data), 128):
            block = int.from_bytes(data[offset:offset + 128], 'little')
            count = block.bit_count()
            if start >= count:
                start -= count
                continue
            while start:
                block &= block - 1
                start -= 1
            while block:
                items.append(self.rows[offset * 8 + (block & -block).bit_length() - 1])
                remaining -= 1
                if not remaining:
                    return items
                block &= block - 1
        return items


class _AgeBound(Sequence):
    """Scan only numeric columns. Fetch row objects when a page requests them.

    Positions live for one request and fit in 32 bits under _MAX_CHECKED_AT_ROWS.
    Each optional pair is a measurement column and its inclusive upper bound.
    """

    def __init__(self, rows, checked, cutoff, first=None, second=None):
        self._rows = rows
        if second is not None:
            values, bound = first
            other, maximum = second
            indices = (i for i, stamp in enumerate(checked)
                       if stamp >= cutoff and values[i] <= bound and other[i] <= maximum)
        elif first is not None:
            values, bound = first
            indices = (i for i, stamp in enumerate(checked) if stamp >= cutoff and values[i] <= bound)
        else:
            indices = (i for i, stamp in enumerate(checked) if stamp >= cutoff)
        self._positions = array('I', indices)

    def __len__(self):
        return len(self._positions)

    def __iter__(self):
        return map(self._rows.__getitem__, self._positions)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self._rows[i] for i in self._positions[index]]
        return self._rows[self._positions[index]]


def _age_cutoff(clock, max_age):
    """Smallest float ``checked_at`` with ``clock - checked_at <= max_age``, or ``None``."""
    try:
        now = float(clock)
        age = float(max_age)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (math.isfinite(now) and math.isfinite(age)):
        return None
    cutoff = now - age
    if not math.isfinite(cutoff):
        return None
    if now - cutoff > age:
        cutoff = math.nextafter(cutoff, math.inf)
    else:
        previous = math.nextafter(cutoff, -math.inf)
        if now - previous <= age:
            cutoff = previous
    if not (math.isfinite(cutoff) and now - cutoff <= age
            and now - math.nextafter(cutoff, -math.inf) > age):
        return None
    return cutoff
