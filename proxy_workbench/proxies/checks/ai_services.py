"""AI services: which address belongs to one, and what its answer means.

The definitions live in the service catalog (`data/service_sets.json`, presets with `access`), so the proxy check
and the connection ask the same questions. Such a service may open its page and still refuse the country, or
answer every ordinary program with a check of the browser, so an ordinary visit says little about it.
Nothing here signs in, uses a key or passes a check for people.
"""
from __future__ import annotations

from functools import lru_cache
import re
from urllib.parse import urlsplit

from . import service_catalog as servicecatalog


#: The set of the catalog, and the short name for all services of it.
ALL = 'ai'
#: Where the country of an exit is read: the public answer of the preset `cloudflare-trace`.
TRACE = 'cloudflare-trace'

#: What a person has to know before trusting the result: (Russian, English).
NOTES = {
    'address': ('Приложение старается держать один адрес: при его смене такие сервисы завершают сеанс или просят войти снова.',
                'The app tries to keep one address: when it changes, such services end the session or ask you to sign in again.'),
    'terms': ('Адрес в поддерживаемой стране не меняет условий сервиса: он может ограничить аккаунт.',
              'An address in a supported country does not change the terms of the service: it may limit an account.'),
    'free': ('Бесплатные адреса эти сервисы часто блокируют. Свой ключ или сервер надёжнее.',
             'These services often block free addresses. A key or a server of your own is more reliable.'),
}


@lru_cache(maxsize=1)
def catalog():
    return servicecatalog.load_catalog()


@lru_cache(maxsize=1)
def services():
    """The presets of the set, the required ones first."""
    return tuple(preset for preset in catalog().presets_of_set(ALL) if preset.access)


@lru_cache(maxsize=1)
def _names():
    found = {}
    for preset in services():
        for name in (preset.preset_id, preset.access.name, *preset.aliases):
            found.setdefault(' '.join(name.casefold().split()), preset.access.site)
    return found


@lru_cache(maxsize=1)
def _hosts():
    return {prefix + host: preset for preset in services() for host in preset.access.hosts for prefix in ('', 'www.')}


def service(site):
    """The preset of a site such as `chat.openai.com`, or None."""
    return _hosts().get(site)


def hosts(site):
    """Every address of the service of this site: its own and those that its rule asks. Empty for other sites."""
    preset = service(site)
    return preset and (*preset.access.hosts, *(urlsplit(probe.url).hostname for probe in preset.probes)) or ()


def chosen(sites):
    return [preset for preset in map(service, sites) if preset is not None]


def expand(name):
    """Sites for a short name: `ai` is all services and `chatgpt` is one. None when it is not a short name."""
    name = ' '.join(name.casefold().split())
    if name == ALL:
        return [preset.access.site for preset in services()]
    return [_names()[name]] if name in _names() else None


def targets(names):
    """What the proxy check asks: ids of presets and sets of the catalog, and the short names of AI services."""
    wanted = []
    for name in names:
        if name in catalog().set_index:
            wanted += catalog().service_set(name).preset_ids
        else:
            short = expand(name) if name not in catalog().preset_index else None
            wanted += [service(site).preset_id for site in short] if short else [name]
    return servicecatalog.build_targets(servicecatalog.select_presets(catalog(), wanted))


def country_place(presets, country):
    """0 for an exit in a country where all of them may be used, 1 when it is not known, 2 when one leaves it out."""
    if not country:
        return 1
    return 2 if any(country.upper() in preset.access.outside for preset in presets) else 0


def verdict(preset, probe, status, text, *, challenge=False):
    """None when the service answered this probe as it does where it works, else a code.

    `text` is what `pattern(preset, probe)` found: the expected words or the words of a refusal.
    """
    text = (text or '').casefold()
    for refusal in preset.access.refusals:
        if refusal.marker == text:
            return refusal.code
    if text in _COUNTRY:
        return 'site_country'
    if status in probe.statuses and (probe.contains is None or probe.contains.casefold() == text):
        return None
    if challenge:
        return 'site_captcha'
    if status == 429:
        return 'site_rate_limited'
    if status in (401, 403, 451):
        return 'site_refused'
    return 'site_error' if status >= 500 else 'site_unclear'


#: Cloudflare, error 1009: the owner of the site has banned the country of this address.
_COUNTRY = ('has banned the country or region your ip address is in',)


def pattern(preset, index):
    """One expression for everything that matters in the answer to a probe. A refusal wins over the expected words."""
    refusals = '|'.join(re.escape(text) for text in (*(item.marker for item in preset.access.refusals), *_COUNTRY))
    expected = preset.probes[index].contains
    return re.compile(f'(?is)^(?=.*?({refusals}))' + (f'|({re.escape(expected)})' if expected else ''))
