"""Service action that reports host names the program itself has contacted."""
from __future__ import annotations

from contextlib import suppress
import json
from pathlib import Path
from urllib.parse import urlsplit

from proxy_workbench.base import asked
from ...nodes.profile import Options
from ..jobs import action

_BUNDLED_HOSTS_CACHE = None


def _host_from_item(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if '://' in text:
        host = urlsplit(text).hostname
    else:
        host = text.lstrip('+.*').partition('/')[0].partition(':')[0]
    if not host:
        return None
    return asked._clean_host(host)


def _walk_hosts(value, out):
    if isinstance(value, str):
        if host := _host_from_item(value):
            out.add(host)
    elif isinstance(value, dict):
        for k, v in value.items():
            if k in ('url', 'urls', 'judge_url', 'endpoints', 'fallback_urls', 'data_urls', 'legacy_specs',
                     'target', 'targets', 'probe', 'probes', 'site', 'sites', 'must_open',
                     'domains', 'direct_domains', 'site_countries'):
                _walk_hosts(v, out)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            _walk_hosts(item, out)


def _bundled_chosen_hosts():
    global _BUNDLED_HOSTS_CACHE
    if _BUNDLED_HOSTS_CACHE is not None:
        return _BUNDLED_HOSTS_CACHE
    found = set()
    root = Path(__file__).resolve().parents[3]
    for filename in ('source-catalog.json', 'sources.json'):
        path = root / filename
        with suppress(OSError, ValueError, TypeError):
            data = json.loads(path.read_text(encoding='utf-8'))
            if filename == 'sources.json':
                _walk_hosts(data, found)
            elif isinstance(data, dict):
                for entry in data.get('sources', ()):
                    if isinstance(entry, dict):
                        for field in ('endpoints', 'fallback_urls', 'data_urls', 'legacy_specs'):
                            _walk_hosts(entry.get(field), found)
    _BUNDLED_HOSTS_CACHE = frozenset(found)
    return _BUNDLED_HOSTS_CACHE


def _chosen_hosts(service):
    found = set(_bundled_chosen_hosts())
    if service is None:
        return found
    with suppress(Exception):
        options = service.options()
        must_open = options.get('must_open')
        if isinstance(must_open, (list, tuple, set, frozenset)):
            with suppress(Exception):
                from proxy_workbench.proxies.checks import ai_services
                for item in must_open:
                    if isinstance(item, str) and (expanded := ai_services.expand(item)) is not None:
                        _walk_hosts(expanded, found)
            with suppress(Exception):
                from ..one_site import fit_more
                for item in must_open:
                    if isinstance(item, str) and (expanded := fit_more.expand(item)) is not None:
                        _walk_hosts(expanded, found)
        for key in ('must_open', 'domains', 'direct_domains'):
            _walk_hosts(options.get(key), found)
        site_countries = options.get('site_countries')
        if isinstance(site_countries, dict):
            for site in site_countries:
                if host := _host_from_item(site):
                    found.add(host)
    with suppress(Exception):
        for sub in service.store.subscriptions():
            if isinstance(sub, dict):
                _walk_hosts(sub.get('host'), found)
                _walk_hosts(sub.get('url'), found)
    data = getattr(service, 'data', None)
    if data is not None:
        folder = Path(data)
        for filename in ('gui-sources.json', 'gui-targets.json', 'gui-settings.json'):
            path = folder / filename
            with suppress(OSError, ValueError, TypeError):
                doc = json.loads(path.read_text(encoding='utf-8'))
                if filename == 'gui-sources.json':
                    _walk_hosts(doc, found)
                elif isinstance(doc, dict):
                    for key in ('targets', 'sources', 'speedtest', 'anonymity'):
                        _walk_hosts(doc.get(key), found)
    return found


def _core_check_host(service=None):
    extra = getattr(service, 'extra', None) if service is not None else None
    url = extra.get('test_url') if isinstance(extra, dict) and extra.get('test_url') else Options().test_url
    return urlsplit(url).hostname or 'www.gstatic.com'


@action('asked')
def asked_view(service):
    """Return the in-memory host list with plain reason keys and Mihomo note."""
    data = getattr(service, 'data', None) if service is not None else None
    result = asked.snapshot(data=data, chosen=_chosen_hosts(service))
    result['core_check_host'] = _core_check_host(service)
    return result
