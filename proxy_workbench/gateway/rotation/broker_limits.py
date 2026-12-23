"""Opt-in quality limits for one private listener. Never choose a second account."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Limits:
    min_req_proxy: int
    max_error_rate: float
    max_resp_time: float
    http_allowed_codes: frozenset[int]
    max_tries: int

    @classmethod
    def parse(cls, values):
        if (type(values) is not dict or not values
                or values.keys() - {'min_req_proxy', 'max_error_rate', 'max_resp_time',
                                    'http_allowed_codes', 'max_tries'}):
            raise ValueError('invalid_limits')
        minimum = values.get('min_req_proxy', 5)
        rate = values.get('max_error_rate', 0.5)
        seconds = values.get('max_resp_time', 8)
        codes = values.get('http_allowed_codes', ())
        tries = values.get('max_tries', 1)
        if (type(minimum) is not int or not 1 <= minimum <= 1_000_000
                or type(rate) not in (int, float) or not 0 <= rate <= 1
                or type(seconds) not in (int, float) or not 0 < seconds <= 86400
                or type(tries) is not int or not 1 <= tries <= 3
                or type(codes) not in (list, tuple) or len(codes) > 400
                or not codes and 'http_allowed_codes' in values
                or any(type(code) is not int or not 200 <= code <= 599 for code in codes)
                or len(codes) != len(set(codes))):
            raise ValueError('invalid_limits')
        return cls(minimum, rate, seconds, frozenset(codes), tries)


class Quality:
    """Single writer on the listener loop. The stop decision is irreversible."""

    def __init__(self, limits):
        self.limits = limits
        self.requests = self.errors = 0
        self.seconds = 0.0
        self.stopped = None

    def accepts(self, status):
        codes = self.limits.http_allowed_codes
        return not codes or status in codes

    def record(self, ok, elapsed):
        if self.stopped:
            return
        self.requests += 1
        self.errors += int(not ok)
        self.seconds += elapsed
        if self.requests >= self.limits.min_req_proxy:
            if self.errors / self.requests > self.limits.max_error_rate:
                self.stopped = 'error_rate'
            elif not math.isfinite(self.seconds) or self.seconds / self.requests > self.limits.max_resp_time:
                self.stopped = 'response_time'

    def snapshot(self):
        return dict(requests=self.requests, errors=self.errors, stopped=self.stopped)
