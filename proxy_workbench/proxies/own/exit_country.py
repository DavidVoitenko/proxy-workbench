"""Private HTTPS echo country evidence. Never retain the observed address."""
from __future__ import annotations

import os
from typing import NamedTuple

from ..checks.geography import geo, geoip
from proxy_workbench.network import facts as network_facts


ENV_NAME = 'PROXY_WORKBENCH_EXIT_COUNTRY_CSV'
STATES = ('confirmed', 'conflict', 'single', 'missing', 'error')


class Evidence(NamedTuple):
    status: str
    primary: str | None
    secondary: str | None

    @property
    def country(self):
        return self.primary if self.status in ('confirmed', 'single') else None

    def tie_key(self):
        """Show the least conclusive result when observations have no temporal order."""
        priority = ('confirmed', 'single', 'missing', 'error', 'conflict')
        return priority.index(self.status), self.primary or '', self.secondary or ''

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, (tuple, list)) or len(raw) != 3:
            raise ValueError('invalid_history')
        status, first, second = raw
        for code in (first, second):
            if code is not None and (not isinstance(code, str) or not geoip.COUNTRY_CODE.fullmatch(code)
                                     or code == 'ZZ'):
                raise ValueError('invalid_history')
        if (status not in STATES
                or (status == 'single' and (not first or second))
                or (status == 'confirmed' and (not first or first != second))
                or (status == 'conflict' and (not first or not second or first == second))
                or (status in ('missing', 'error') and first and second)):
            raise ValueError('invalid_history')
        return cls(status, first, second)


def _source(value, *, secondary=False):
    """Pin each regular file before reading either index."""
    try:
        path = network_facts._path(value, absolute=secondary)
        if not path.name.endswith(('.csv', '.csv.gz')):
            return None, 'error'
        try:
            path.lstat()
        except FileNotFoundError:
            return None, 'missing'
        return path, network_facts._stamp(path, limit=geoip.MAX_DOWNLOAD_BYTES)
    except (ValueError, OSError):
        return None, 'error'


def _load(source):
    from proxy_workbench.sites.regions import run as region_run
    path, stamp = source
    if path is None:
        return None, stamp
    try:
        database = region_run.load_country_db(path)
        # CountryDB uses binary search and cannot disambiguate overlapping rows.
        for starts, ends in ((database.v4_first, database.v4_last), (database.v6_first, database.v6_last)):
            if any(starts[i] <= ends[i - 1] for i in range(1, len(starts))):
                return None, 'error'
        return database, None
    except (ValueError, OSError):
        return None, 'error'


class ExitCountries:
    """One offline snapshot for the batch, used only inside the echo observer."""

    def __init__(self, data):
        primary = geoip.default_path(data)
        extra = os.environ.get(ENV_NAME)
        first = _source(primary)
        second = _source(extra, secondary=True) if extra else None
        self.primary, self.problem = _load(first)
        self.secondary = None
        if second:
            self.secondary, problem = _load(second)
            if problem == 'error' or not self.problem:
                self.problem = problem
            if _source(extra, secondary=True) != second:
                self.secondary, self.problem = None, 'error'
            # Reordered or recompressed copies cannot corroborate themselves.
            if self.primary and self.secondary and all(
                    getattr(self.primary, name) == getattr(self.secondary, name)
                    for name in ('v4_first', 'v4_last', 'v4_code', 'v6_first', 'v6_last', 'v6_code')):
                self.secondary, self.problem = None, 'error'
        if _source(primary) != first:
            self.primary, self.problem = None, 'error'

    def lookup(self, address):
        first = self.primary.lookup(address) if self.primary else None
        second = self.secondary.lookup(address) if self.secondary else None
        if self.problem:
            return Evidence(self.problem, first, second)
        if not first or (self.secondary and not second):
            return Evidence('missing', first, second)
        if not self.secondary:
            return Evidence('single', first, None)
        merged = geo.merge_facts([geo.CountryFact.of(code, geo.SOURCE_OBSERVED_EXIT)
                                  for code in (first, second)])
        return Evidence('conflict' if merged.conflict else 'confirmed', first, second)
