"""What does not follow the connection: programs that go online directly, and ads and trackers that go nowhere.

Both are choices of the person that last, so they do not belong to one connection: `given` puts them into the options of
each, and `follow` gives a change to the one that runs. The list of names is downloaded only after the person has
switched it on. It is a public one, and nothing about the person goes with the question.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from functools import lru_cache
import os
from pathlib import Path
import re
import tempfile
import time

from .model import UnblockError
from .service_jobs import blocking, code_of, job


MOST = 50                           # programs
FRESH = 7 * 24 * 3600               # the list of names is asked for again after a week
LATER = 6 * 3600                    # and after a failure not at once
_LARGEST = 16 * 1024 * 1024
#: The application and the checks of a connection need these, whatever a list says.
NEEDED = ('github.com', 'api.github.com', 'raw.githubusercontent.com', 'release-assets.githubusercontent.com',
          'objects.githubusercontent.com', 'adguardteam.github.io', 'www.gstatic.com', 'www.google.com',
          'speed.cloudflare.com', 'one.one.one.one', 'dns.google', 'dns.quad9.net', 'bash.ws')


# Programs without the VPN -------------------------------------------------------

@lru_cache(maxsize=1)
def told_apart():
    """Whether the core can tell the programs of this computer apart. macOS 27 no longer lets it."""
    from .elevated import sees_programs
    return sees_programs()


def clean_programs(paths):
    """Whole paths, each once. The system calls a program by the file behind a link."""
    result = {}
    for path in paths:
        path = path.strip()
        if not path or ',' in path or not path.isprintable() or not os.path.isabs(path):
            raise UnblockError('invalid_app')
        path = path.rstrip('/') if path.endswith('.app/') else os.path.realpath(path) if os.path.islink(path) else path
        result.setdefault(os.path.normcase(path), path)
    if len(result) > MOST:
        raise UnblockError('too_many_entries')
    return list(result.values())


def waits(options):
    """Why the listed programs go through the connection all the same, or None."""
    if not told_apart():
        return 'system'
    if options.get('shield', 'one') != 'one':   # Two servers or Tor on purpose: nothing may weaken that in silence.
        return 'shield'
    return 'hide' if options['hide_address'] else 'chain' if options['chain'] else None


def programs(options):
    return [dict(path=path, name=re.split(r'[\\/]', path)[-1].removesuffix('.app'), found=os.path.exists(path))
            for path in options['direct_apps']]


# Countries that the automatic choice leaves out ----------------------------------

def clean_countries(codes):
    from .service_countries import clean
    return sorted({code for code in map(clean, codes) if code})


def one_wish(options, changes):
    """A country cannot be chosen and left out at once: the last word of the person counts."""
    if changes.get('country') in options['avoid_countries'] and 'avoid_countries' not in changes:
        return dict(changes, avoid_countries=[code for code in options['avoid_countries'] if code != changes['country']])
    if options['country'] in changes.get('avoid_countries', ()) and not changes.get('country'):
        return dict(changes, country='')
    return changes


def allowed(service, nodes, settings=None):
    """Without the servers of the countries to avoid. One with an unknown place may be tried, and what the person
    has picked by hand stays: a server, or two in a row."""
    away = service.options()['avoid_countries']
    if not away or settings and settings.get('chain'):
        return nodes
    from .service_countries import of
    chosen = service.private.get('selected')
    return [node for node in nodes if node.key[:16] == chosen or of(service, node) not in away]


def avoided(service, ident, country):
    """Whether sites see this server in a country that the person does not want."""
    return country in service.options()['avoid_countries'] and ident != service.private.get('selected')


# Ads and trackers ---------------------------------------------------------------

class Names:
    """The downloaded list in the folder of the service: patterns of the core, one a line."""

    def __init__(self, folder):
        self.path = Path(folder) / 'ads.txt'
        self._seen, self._rows, self.retry = None, (), 0.0

    def _stamp(self):
        try:
            info = self.path.stat()
            return info.st_mtime_ns, info.st_size
        except OSError:
            return None

    def rows(self):
        """Empty without a list, and also when somebody has damaged it."""
        if self._seen != (stamp := self._stamp()):
            rows = ()
            if stamp is not None:
                with suppress(OSError, ValueError, UnblockError):
                    if stamp[1] <= _LARGEST:
                        rows = checked(self.path.read_text('ascii').split())
            self._seen, self._rows = stamp, rows
        return self._rows

    def age(self):
        stamp = self._stamp()
        return None if stamp is None else time.time() - stamp[0] / 1e9

    def save(self, rows):
        """Whole or not at all."""
        name = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.ads')
            with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as stream:
                stream.write('\n'.join(rows) + '\n')
            os.replace(name, self.path)
        except OSError:
            with suppress(OSError, TypeError):
                os.unlink(name)
            raise UnblockError('storage_failed') from None


def checked(rows):
    """The same check as for a connection, before a list is used or saved."""
    from .profile import Options
    if type(rows) is not list or not rows:
        raise UnblockError('source_empty')
    return Options(refused_domains=rows).refused_domains


def compiled(raw):
    """Patterns of the core for a published list. `*.name` there does not cover the name itself."""
    from .. import domain_blocklist as lists
    try:
        found, _ = lists.compile_texts([raw.decode('utf-8-sig')])
    except (ValueError, RecursionError):
        raise UnblockError('source_invalid') from None
    rows = found.patterns()
    alone = {row for row in rows if not row.startswith('*.')}
    below = {row[2:] for row in rows if row.startswith('*.')}
    return checked([('+.' + name if name in below else name) for name in sorted(alone)]
                   + ['.' + name for name in sorted(below - alone)])


async def load(service):
    """Download the list through the connection when there is one. The old one stays until the new one is whole."""
    from ..filter_presets import catalog
    raw = await service.fetch()(catalog()['unified']['url'])
    rows = await blocking(compiled, raw)
    await blocking(service.names.save, rows)
    return len(rows)


@job('ads.block', key='ads', enabled=bool)
async def ads_block(service, job, enabled):
    """The switch. It is on only when there is a list, because "on" without one would be a lie."""
    if enabled and not (await blocking(service.names.rows) and service.names.age() < FRESH):
        try:
            await load(service)
        except UnblockError:
            if not await blocking(service.names.rows):
                raise
    await blocking(service.save_options, dict(block_ads=enabled))
    return dict(names=len(await blocking(service.names.rows)) if enabled else 0)


# The connection -----------------------------------------------------------------

def given(service):
    """The part of `profile.Options` that comes from here."""
    from ..ai_services import services
    options, result = service.options(), {}
    if options['direct_apps'] and waits(options) is None:
        result['direct_apps'] = tuple(options['direct_apps'])
    if options['block_ads'] and (rows := service.names.rows()):
        listed = [*options['must_open'], *options['domains'], *options['direct_domains'],
                  *(preset.access.site for preset in services())]
        result.update(refused_domains=rows, needed_domains=_names([*NEEDED, *listed]))
    return result


def _names(values):
    from .profile import targets
    return targets(tuple(values))[0]


async def follow(service):
    """Once a second: a changed choice reaches a running connection, and an old list is renewed."""
    options, names, connection = service.options(), service.names, service.connection
    if options['block_ads'] and connection.view()['phase'] == 'connected' and time.monotonic() >= names.retry:
        age = names.age()
        if age is None or age >= FRESH:
            names.retry = time.monotonic() + LATER
            service.loop.submit(_renew(service))
    if connection.steady() and (wanted := await blocking(given, service)) != connection.extras:
        connection.extras = wanted              # Once: what the core refuses now it would refuse again.
        service.loop.submit(connection.replace())


async def _renew(service):
    """In silence: with the old list everything goes on as before."""
    try:
        await load(service)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        code_of(exc, 'ads.renew')


def view(service):
    """For the page. A path belongs to the person, and only this computer sees the page."""
    options = service.options()
    return dict(programs=programs(options), waits=waits(options), names=len(service.names.rows()) if options['block_ads'] else 0)
