"""Apply protocol, hosting and country criteria to existing candidate and measurement rows."""
from __future__ import annotations

import csv
from functools import lru_cache
import zlib

from proxy_workbench.base import admission as core
from .geography import geoip


PROTOCOL_EXPORTS = {'http': 'http.txt', 'https': 'https.txt', 'socks4': 'socks4.txt', 'socks5': 'socks5.txt'}
PROTOCOL_ALIASES = {'socks5h': 'socks5'}


# Ready-made formats for other tools, next to the per-protocol host:port lists.
PROXYCHAINS_TYPES = {'http': 'http', 'socks4': 'socks4', 'socks5': 'socks5'}
PROTOCOLS = ('all', 'http', 'https', 'socks4', 'socks5')


def row_country(row, country_of=None):
    return row.get('country') or (country_of(row.get('proxy', '')) if country_of else None)


def country_resolver(db, geo=None, *, job_id=None):
    """Country from source metadata first, then the offline GeoIP database."""
    if job_id is None:
        meta = dict(db.execute('SELECT proxy, country FROM candidate_meta WHERE country IS NOT NULL'))
    else:
        # A late list may add only a handful of addresses. Do not copy
        # every collection's metadata at the start of every such batch.
        meta = dict(db.execute(
            'SELECT c.proxy,c.country FROM job_item j CROSS JOIN endpoints e ON e.id=j.endpoint_id '
            'CROSS JOIN candidate_meta c ON c.proxy=e.canonical WHERE j.job_id=? AND c.country IS NOT NULL',
            (job_id,)))
    cache = {}

    def country_of(proxy):
        if proxy not in cache:
            cache[proxy] = meta.get(proxy) or (geo.country_of(proxy) if geo else None)
        return cache[proxy]
    if isinstance(geo, geoip.CountryDB):
        country_of._exit_lookup = geo.lookup
    return country_of


def exit_country(row, country_of=None):
    """Country of the address the judge saw, which can differ from the proxy's own address."""
    address = (row.get('anonymity') or {}).get('exit_ip')
    if not address or not country_of:
        return None
    return country_of(f'http://[{address}]:1' if ':' in address else f'http://{address}:1')


def provider_resolver(asn_db):
    """Provider (AS number, organisation, hosting flag) of a proxy address, or None without a database."""
    if asn_db is None:
        return None
    # A tracked check now records ASN even for failed measurements. Keep
    # repeated lookups cheap without retaining the whole run in memory.
    return lru_cache(maxsize=4096)(asn_db.provider_of)


def local_provider_resolver(data):
    """Use only the optional local database, never a remote lookup."""
    from .engine import provider_resolver

    try:
        return provider_resolver(geoip.AsnDB.load_optional(geoip.asn_path(data)))
    except (OSError, EOFError, ValueError, csv.Error, zlib.error):
        return None


def is_hosting(proxy, provider_of):
    return bool(provider_of and (provider_of(proxy) or {}).get('hosting'))


def proxy_protocol(proxy):
    from .engine import PROTOCOL_ALIASES

    scheme = str(proxy).partition('://')[0]
    return PROTOCOL_ALIASES.get(scheme, scheme)


def country_criterion(countries=(), exclude=(), basis='endpoint', unknown='exclude'):
    """The one country criterion every surface filters with.

    The object is built by :mod:`proxy_workbench.proxies.checks.geography.geo` and nowhere else, so a
    country chosen by name, and the explicit "unknown" policy, mean the same
    thing in the CLI, in the GUI and in the API.  ``unknown`` defaults to
    excluding an address whose country is not known, because an unknown country
    is not evidence of the one that was asked for.
    """
    from .geography import geo
    return geo.CountryCriterion(include=tuple(countries or ()), exclude=tuple(exclude or ()),
                                basis=basis, unknown=unknown)


def filter_by_country(rows, criterion, resolver=None, now=None):
    """One country rule over a set of rows, used by GUI, API and export alike.

    ``geo.filter_rows`` is the implementation; this name is the public one and
    it is what :meth:`Workbench.filter_by_country` and the API's own filters
    call.  It is a pure function of the rows and the criterion: nothing is
    started, no address is dialled, and a row whose country is unknown is
    reported as unknown rather than quietly counted as a country.

    Without a ``resolver`` a bare :meth:`geo.Resolver` is used, which reads the
    country the row itself carries as the claim it is -- the same claim
    ``geo_country_verdict`` reads for the export.  An empty resolver is not
    "no knowledge": it refuses to *add* knowledge, and refusing to add any
    would have made every row unknown, which is why the three surfaces each
    wrote their own copy of the test instead.
    """
    from .geography import geo
    if resolver is None:
        resolver = geo.Resolver(now=now)
    return geo.filter_rows(rows, criterion, resolver=resolver, now=now)


def criterion_digest(countries=(), exclude=(), basis='endpoint', unknown='exclude'):
    """The identity of the country criterion a snapshot was filtered with.

    It travels in the status so a reader can tell two generations apart by the
    rule that selected them, not only by the rows that survived it.
    """
    from .engine import country_criterion

    return country_criterion(countries, exclude, basis, unknown).digest()


def matches_selection(row, protocol='all', max_latency=None, countries=(), country_of=None,
                      exclude_hosting=False, provider_of=None, criterion=None, exit_country_of=None):
    """Selection by protocol, maximum median latency (ms), country codes and hosting providers.

    ``criterion`` is the whole rule (``geo.CountryCriterion``): an include set,
    an "exclude these" set, which country's country is compared and what an
    unknown one does.  Without it the historical ``countries=`` shortcut is
    used, so every existing caller keeps its behaviour.
    """
    from .engine import country_criterion, geo_country_verdict, is_hosting, proxy_protocol

    if protocol not in (None, 'all') and proxy_protocol(row.get('proxy', '')) != protocol:
        return False
    if exclude_hosting and is_hosting(row.get('proxy', ''), provider_of):
        return False
    if criterion is not None and getattr(criterion, 'active', False):
        policy = core.Policy(country_criterion=criterion, country_of=country_of,
                             exit_country_of=exit_country_of)
        if core._country_criterion_reason(row, policy) is not None:
            return False
    elif countries:
        # The same criterion object the GUI and the API build; ``unknown``
        # excludes an address whose country was never established.
        verdict = geo_country_verdict(country_criterion(countries), row, country_of)
        if not verdict.matched:
            return False
    if max_latency:
        latency = row.get('latency_ms')
        if latency is None or latency > max_latency:
            return False
    return True


def geo_country_verdict(criterion, row, country_of=None, now=None):
    """Evaluate one row against the country criterion, through ``geo``.

    The row's own country and the database's answer each become a
    ``CountryFact`` with their own source, so the verdict can say which one it
    compared and whether the fact was stale -- a country is never silently
    accepted.

    The facts are read by ``geo.Resolver.from_row``, the same reader the GUI
    list and the read-only API use.  It used to build the endpoint fact here
    and nothing else, so a criterion that compares the *exit* country read
    nothing here and answered "unknown" for a row the list and the export
    agreed about -- one row, two answers, which is exactly what F08 forbids.
    """
    from .engine import time
    from .geography import geo
    moment = time.time() if now is None else now
    declared = row.get('country')
    if not declared and country_of is not None:
        # A caller that only has a resolver function and no databases still
        # gets the row's own claim; the resolver below adds nothing else.
        declared = country_of(row.get('proxy', '')) or None
        row = dict(row, country=declared)
    endpoint, exit_fact, _provider = geo.Resolver(now=moment).from_row(row or {})
    return geo.evaluate(criterion, endpoint=endpoint, exit=exit_fact, now=moment)
