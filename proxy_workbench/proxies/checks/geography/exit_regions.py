"""Offline context for a recorded exit country. Never changes a client or route."""
from functools import lru_cache
import json
from pathlib import Path
import re


FIELDS = ('exit_timezone', 'exit_language', 'exit_timezone_basis')
_DATABASE = Path(__file__).parents[3].joinpath('data') / 'exit-regions.json'


@lru_cache(maxsize=1)
def _load():
    try:
        table = json.loads(_DATABASE.read_text(encoding='utf-8'))['regions']
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return {}
    if not isinstance(table, dict):
        return {}
    valid = {}
    for code, values in table.items():
        if (not re.fullmatch('[A-Z]{2}', code) or not isinstance(values, list) or len(values) < 2
                or not all(isinstance(v, str) for v in values)
                or not re.fullmatch(r'[a-z]{2,3}-' + code, values[0])
                or not all(re.fullmatch(r'[A-Za-z]+(?:/[A-Za-z0-9_+-]+)+', v) for v in values[1:])):
            continue
        valid[code] = tuple(values)
    return valid


def describe(country, city=None):
    """Use only the exit country, never the entry address or the system locale."""
    code = country.strip().upper() if isinstance(country, str) and country.isascii() else ''
    values = _load().get(code) if len(code) == 2 else None
    if not values:
        return dict.fromkeys(FIELDS)
    language, zone = values[:2]
    basis = 'country'
    if isinstance(city, str) and city.isascii() and len(city) <= 80:
        # Only exact tzdb location names within this country are unambiguous.
        # An arbitrary nearby city does not establish a time zone.
        label = city.strip().replace(' ', '_').casefold()
        matches = [z for z in values[1:] if z.rsplit('/', 1)[-1].casefold() == label]
        if len(matches) == 1:
            zone, basis = matches[0], 'city'
    return dict(exit_timezone=zone, exit_language=language, exit_timezone_basis=basis)
