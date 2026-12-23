"""Small, time-bound projections from the current check, never from a later lookup."""
from __future__ import annotations

import csv
import ipaddress
import math
from pathlib import Path
import zlib

from proxy_workbench.base.storage import db
from . import geo, geoip


_EMPTY = (None, None, None, None)


class Snapshot:
    """One reader per scan. Jobs without an actual echo do not load a country file."""

    def __init__(self, conn, country_of=None):
        self.conn = conn
        self.supported = 'exit_country_at' in db.columns(conn, 'observations')
        # A source's endpoint label must never classify an observed exit.
        self._lookup = getattr(country_of, '_exit_lookup', None)
        self._pending = self._lookup is None

    def _country(self, address):
        if self._pending:
            self._pending = False
            filename = db._database_file(self.conn)
            if filename:
                try:
                    countries = geoip.CountryDB.load_optional(geoip.default_path(Path(filename).parent))
                except (OSError, EOFError, ValueError, csv.Error, zlib.error):
                    countries = None
                if countries is not None:
                    self._lookup = countries.lookup
        if self._lookup is None:
            return None
        code = geo.normalize_code(self._lookup(address))
        return code if code != 'ZZ' else None

    def exit_fields(self, row):
        echo = row.get('anonymity')
        if (not isinstance(echo, dict) or echo.get('code') or echo.get('error')
                or echo.get('level') not in ('elite', 'anonymous', 'transparent')
                or echo.get('confirmed', True) is not True
                or row.get('last_observation_state') == 'preserved'):
            return _EMPTY
        address = echo.get('exit_ip')
        stamp = echo.get('checked_at', row.get('checked_at'))
        if (not isinstance(address, str) or not 1 <= len(address) <= 45 or '%' in address
                or type(stamp) not in (int, float) or not 0 < stamp < 253402300800
                or not math.isfinite(stamp)):
            return _EMPTY
        try:
            ip = ipaddress.ip_address(address)
            if (not ip.is_global or ip.is_multicast or ip.is_reserved
                    or (row.get('exit_ip') and ipaddress.ip_address(row['exit_ip']) != ip)):
                return _EMPTY
        except (ValueError, TypeError):
            return _EMPTY
        code = self._country(ip.compressed)
        if not code:
            return ip.compressed, None, None, None
        return ip.compressed, code, geo.SOURCE_OBSERVED_EXIT, stamp

    def record_basis(self, endpoint_id, provider):
        """Keep the ASN heuristic distinguishable from a verified network class."""
        organization = provider.get('org')
        if not isinstance(organization, str) or not organization.strip():
            return
        hosting = geoip.is_hosting(organization)
        if provider.get('hosting') is not hosting:
            return
        self.conn.execute(
            'UPDATE endpoints SET hosting=?, hosting_basis=? WHERE id=? AND '
            '(hosting IS NULL OR (hosting_basis=? AND hosting IS NOT ?))',
            (int(hosting), geo.HOSTING_BASIS_ORG_NAME, endpoint_id, geo.HOSTING_BASIS_ORG_NAME, int(hosting)))
