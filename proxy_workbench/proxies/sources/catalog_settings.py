"""Resolve saved selections, catalog records and flat source lists into collection plans.

This module handles source identity and URL syntax. The collector owns DNS and
destination checks, network access and storage of observations.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit

from . import catalog as source_catalog, management as source_management


#: The four formats the source catalog knows and the flat ``--sources`` list
#: could not name.  ``source_spec`` accepted nine shapes; 31 catalog entries use
#: one of these four, so ``collect`` could not reach them at all.  They are read
#: by ``source_adapters`` with the profile the catalog carries, never by a
#: second parser here.
CATALOG_ADAPTER_KINDS = ('json-records', 'fields', 'page-json', 'html-table')
#: ``line`` is both: the catalog's own name for a plain list of addresses, and
#: the streaming reader this tree has always used.  It was missing from the
#: accepted kinds, and 77 of the 150 catalog records -- including four of the
#: eight in the ``quick`` set -- name it, so every one of them was dropped from
#: every selection before the collector was ever asked for it.
LINE_KIND = 'line'
SOURCE_KINDS = ('http', 'https', 'socks4', 'socks5', 'socks5h', 'auto', 'text', 'geonode',
                'http-fields', LINE_KIND) + CATALOG_ADAPTER_KINDS


def source_key(entry):
    """Stable short id of a sources.json entry, so reports never contain URLs."""
    return hashlib.sha256(str(entry).strip().encode()).hexdigest()[:16]


class SourcePlan:
    """One remote source: what it is, how its body is read, where it came from.

    ``kind`` is either a flat-list kind (``http``, ``auto``, ``text``,
    ``geonode``) or one of :data:`CATALOG_ADAPTER_KINDS`.  A catalog kind
    carries the adapter profile the catalog record holds, so the catalog's own
    knowledge of the format -- not a guess made at the fetch site -- decides how
    the body is parsed.
    """

    __slots__ = ('source_id', 'url', 'kind', 'profile', 'family_id', 'publisher_id',
                 'dataset_group', 'name', 'protocol', 'custom', 'legacy_specs', 'fallbacks')

    def __init__(self, source_id, url, kind='http', profile=None, *, family_id=None,
                 publisher_id=None, dataset_group=None, name=None, protocol='http', custom=False,
                 legacy_specs=(), fallbacks=()):
        self.source_id = str(source_id)
        self.url = str(url)
        self.kind = str(kind)
        self.profile = profile
        self.family_id = family_id
        self.publisher_id = publisher_id
        self.dataset_group = dataset_group
        self.name = name or self.source_id
        self.protocol = protocol
        self.custom = bool(custom)
        #: The flat specs this record used to be addressed by.  A membership
        #: row written under their hash belongs to this source, not to a
        #: stranger that happens to share its URL.
        self.legacy_specs = tuple(legacy_specs or ())
        #: Other URLs the same publisher serves the same list from.  They are
        #: the same source: a fallback that answered is not a second source,
        #: and the provenance must not split into two.
        self.fallbacks = tuple(fallbacks or ())

    @property
    def identity(self):
        return {'source_id': self.source_id, 'name': self.name, 'kind': self.kind,
                'family_id': self.family_id, 'publisher_id': self.publisher_id,
                'dataset_group': self.dataset_group, 'custom': self.custom}

    def as_dict(self):
        return dict(self.identity, url=self.url)

    def __repr__(self):
        return f'SourcePlan(id={self.source_id!r}, kind={self.kind!r})'


def sources_catalog(data_dir=None, path=None):
    """The accepted source catalog, or the bundled one.

    ``source_catalog.load_catalog`` validates and refuses a manifest that
    promises what it does not carry, so a hand-edited file cannot push an
    unparseable source into the collector.
    """
    if path is not None:
        return source_catalog.load_catalog(path)
    if data_dir is not None:
        candidate = Path(data_dir) / 'source-catalog.json'
        if candidate.is_file():
            try:
                accepted = source_catalog.load_catalog(candidate)
                bundled = source_catalog.load_bundled()
                return accepted if accepted['revision'] >= bundled['revision'] else bundled
            except (ValueError, OSError):
                pass
    return source_catalog.load_bundled()


def _source_settings_path(data_dir):
    return Path(data_dir) / 'gui-settings.json'


def _source_settings(data_dir):
    """The stored settings, or an empty document when there are none yet.

    Read without ``gui`` so a headless collection never needs the interface;
    a document that is not an object is refused instead of being replaced,
    because silently overwriting a user's settings is worse than a collection
    that cannot start.
    """
    path = _source_settings_path(data_dir)
    try:
        raw = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as exc:
        raise ValueError(f'Не удалось прочитать {path}: {exc}') from None
    try:
        stored = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        raise ValueError(f'Файл {path} повреждён; исправьте его перед продолжением.') from None
    if not isinstance(stored, dict):
        raise ValueError(f'Файл {path} должен содержать объект настроек.')
    return stored


def write_source_settings(data_dir, settings):
    """Persist through the GUI validator using the accepted local catalog."""
    return source_management.write_settings(data_dir, settings)


def source_selection_view(data_dir=None, catalog=None, *, query='', db=None, now=None, redact=True):
    """One catalog view for the CLI and the API, built by ``source_management``.

    The CLI, the GUI and ``/v1/sources`` all answer from this, so a source's
    support status, dataset group, access kind and runtime state are the same
    numbers everywhere.
    """
    catalog = catalog if catalog is not None else sources_catalog(data_dir)
    settings = source_catalog_for(data_dir) if data_dir is not None else {}
    runtime = source_management.runtime_snapshot(db, now=now) if db is not None else None
    return source_management.build_view(catalog, settings, runtime=runtime, query=query,
                                        redact=redact, now=now, db=db)


def source_catalog_for(data_dir):
    """The migrated settings document the catalog selection lives in."""
    catalog = sources_catalog(data_dir)
    if not _source_settings_path(data_dir).exists():
        return source_catalog.default_settings(catalog)
    return source_catalog.migrate_settings(_source_settings(data_dir), catalog)


def catalog_source_plans(settings, catalog=None, *, include_disabled=False):
    """The user's selection, resolved into fetchable plans.

    ``source_catalog.migrate_settings`` first, so a tree that still holds the
    old flat URL list keeps every URL and every *pause* -- a source that was in
    the list and switched off used to come back switched on, which silently put
    a disabled list back into the run.
    """
    if catalog is None:
        catalog = sources_catalog()
    settings = source_catalog.migrate_settings(settings, catalog)
    selection = settings.get('source_selection', {}) if isinstance(settings, dict) else {}
    effective = settings
    if include_disabled:
        effective = dict(settings, source_selection=dict(selection, download_disabled_ids=[]))
    plans = [plan for item in source_catalog.materialize_selection(effective, catalog)
             if (plan := source_plan_of(item)) is not None]
    return plans, settings


def resolve_collect_sources(args, *, bundled_sources_path, write_source_settings,
                            data=None, catalog=None):
    """What ``collect`` and ``run`` actually fetch.

    Three rules, in this order:

    1. ``--no-sources`` fetches nothing.
    2. An explicit ``--sources FILE`` is authoritative, whatever the file holds.
       A user who names a list gets that list, never the catalog's opinion.
    3. Otherwise the user's *selection* is what is fetched, each source as a
       catalog record so it is read with its own adapter, limits and
       provenance. A fresh installation selects all supported proxy lists;
       saved custom selections and pauses are preserved.

    Rule 3 is the one that was missing.  ``--sources`` defaults to the bundled
    list of 55 URLs, so the flat list was never empty, so the selection was
    never consulted: a source switched on in the catalog screen and nothing
    else was silently never downloaded.  The migration written back here is
    idempotent, which is what turns an old flat-URL tree into a selection once
    and keeps every existing URL and every existing pause.
    """
    data = getattr(args, 'data', None) if data is None else data
    catalog = catalog if catalog is not None else sources_catalog(data)
    explicit = getattr(args, 'sources', None)
    if getattr(args, 'no_sources', False):
        return []
    if getattr(args, 'source_bundle', None) is not None:
        from . import bundle as source_bundle
        return source_bundle.load_bundle(args.source_bundle, options=args)[0]
    # A CLI filename is authoritative, even if it is the catalog file or
    # a symlink to it. Older programmatic callers pass the bundled path
    # to mean the saved selection without the CLI's explicit-file flag.
    if explicit is not None and (getattr(args, '_sources_explicit', False)
                                 or Path(explicit).resolve() != bundled_sources_path().resolve()):
        return read_sources_file(explicit)
    # The effective settings document: the stored one, or the defaults for an
    # install that has never saved any. ``read_settings`` migrates on the way.
    # Comparing a restart cursor is a read, not a settings edit. Running
    # a real collection still migrates the persisted selection as before.
    persist = getattr(args, 'persist_selection', True)
    if data is None:
        settings = source_catalog.default_settings(catalog)
    elif persist:
        settings = source_management.read_settings(data)
    else:
        settings = source_management.read_settings(data, persist_migration=False)
    selection = settings.get('source_selection') if isinstance(settings, dict) else None
    if not isinstance(selection, dict):
        if settings is None and data is not None and _source_settings_path(data).exists():
            raise ValueError('Не удалось прочитать настройки источников.')
        return read_sources_file(explicit or bundled_sources_path())
    _plans, migrated = catalog_source_plans(settings, catalog)
    if data is not None and persist:
        write_source_settings(data, migrated)
    return source_catalog.materialize_selection(migrated, catalog)


def read_sources_file(path):
    """The collector's ``--sources`` file, as a de-duplicated list of specs."""
    return list(dict.fromkeys(json.loads(Path(path).read_text(encoding='utf-8'))))


def source_plan_of(item, source_id=None, spec=None):
    """Turn one catalog record into a :class:`SourcePlan`, or ``None``."""
    if isinstance(spec, str) and isinstance(item, dict):
        item = source_catalog._plan_with_spec(source_id or item.get('id'), item, spec) or item
    elif isinstance(spec, dict) and spec.get('endpoints'):
        item = spec
    if not isinstance(item, dict):
        return None
    source_id = source_id or item.get('id')
    endpoints = item.get('endpoints') or []
    if not endpoints or not isinstance(endpoints[0], dict):
        return None
    url = endpoints[0].get('url') or ''
    if not url:
        return None
    fallbacks = tuple(str(point.get('url')) for point in endpoints[1:]
                      if isinstance(point, dict) and point.get('url'))
    adapter = item.get('adapter') or {}
    kind = str(adapter.get('kind') or 'line')
    if kind not in SOURCE_KINDS:
        return None
    profile = None
    if kind in CATALOG_ADAPTER_KINDS or kind == LINE_KIND:
        profile = {'kind': kind, 'profile': str(adapter.get('profile') or 'generic-v1'),
                   'config': dict(adapter.get('config') or {})}
    return SourcePlan(
        source_id, url, kind, profile,
        family_id=item.get('family_id'), publisher_id=(item.get('publisher') or {}).get('id'),
        dataset_group=source_catalog.dataset_group_of(item), name=item.get('name'),
        custom=bool(item.get('custom')),
        legacy_specs=tuple(item.get('legacy_specs') or ()),
        fallbacks=fallbacks)


def _dedupe_sources(values):
    """Drop a repeated source without asking a catalog record to be hashable.

    ``dict.fromkeys`` is the obvious way to de-duplicate a source list and it
    works only while every entry is a string.  A catalog record is a dict, and
    one dict in the list raised ``TypeError: unhashable type: 'dict'`` before a
    single byte was fetched, so the whole catalog half of the collector was
    unreachable through its own documented entry point.  Identity is decided by
    the same three things :func:`plan_of_legacy_spec` derives -- the id, the
    URL and the adapter -- so a record and the plain string that names the same
    list collapse into one fetch instead of two.
    """
    result, seen = [], set()
    for value in values:
        if isinstance(value, str):
            key = (value.strip(),)
        elif isinstance(value, SourcePlan):
            key = (value.source_id, value.url, value.kind)
        elif isinstance(value, dict):
            adapter = value.get('adapter') if isinstance(value.get('adapter'), dict) else {}
            url = ''
            endpoints = value.get('endpoints')
            if isinstance(endpoints, list) and endpoints and isinstance(endpoints[0], dict):
                url = str(endpoints[0].get('url') or '')
            key = (str(value.get('id') or ''), url, str(adapter.get('kind') or ''))
        else:
            key = (str(value),)
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def plan_of_legacy_spec(value, url, kind, catalog=None):
    """A flat ``kind URL`` string resolved against the catalog, or ``None``.

    Two things a flat spec must not lose on its way into the collector:

    * the *identity*.  ``source_key`` is a hash of the spec text, so the same
      list collected from ``sources.json`` and from the catalog screen would be
      two different sources with two disjoint sets of counters, and every
      per-source view would show each of them half-empty.  A spec the catalog
      owns is therefore fetched under the catalog's own id, and the membership
      rows a previous flat run already wrote under the hash are re-stated under
      the catalog id before the network is touched (see
      :func:`adopt_legacy_membership`).
    * the *format*.  A spec that names one of the four catalog formats and
      carries no profile is still that format: ``source_adapters`` ships a
      documented ``generic-v1`` profile for every one of them, and refusing it
      made ``source add --source-format json-records`` produce a source the
      collector then declined to read.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    catalog = catalog if catalog is not None else sources_catalog()
    aliases = _legacy_aliases(catalog)
    source_id = aliases.get(text) or aliases.get(kind + ' ' + url)
    if source_id is not None:
        item = source_catalog.source_by_id(catalog, source_id)
        if item is not None:
            plan = source_plan_of(item, spec=text)
            if plan is not None:
                return plan
    if kind not in CATALOG_ADAPTER_KINDS:
        return None
    # A registered format with no profile of its own: the kind's documented
    # generic profile, never a second parser guessed at the fetch site.  The id
    # is the catalog's own ``custom-`` form of the spec, so the same URL named
    # once as a string and once through the catalog is one source, and any
    # membership an older flat run wrote under the spec hash is adopted by
    # :func:`adopt_legacy_membership`.
    custom = source_catalog.custom_id(text)
    return SourcePlan(custom, url, kind,
                      {'kind': kind, 'profile': 'generic-v1', 'config': {}},
                      family_id=custom, publisher_id='local',
                      name=kind, custom=True, legacy_specs=(text,))


def _legacy_aliases(catalog):
    """``{flat spec: catalog id}``, built once per catalog object.

    The map walks all 150 records; rebuilding it per source turned one run into
    ``len(sources) x len(catalog)`` work.  ``source_catalog`` owns the cache so
    the settings reader and the collector share one map instead of two.
    """
    return source_catalog.legacy_aliases(catalog)


def _parse_source_url(value):
    """Parse and syntactically validate an HTTP(S) source URL."""
    if not isinstance(value, str):
        raise ValueError('нужен HTTP/HTTPS URL')
    raw = value.strip()
    if not raw or '\\' in raw or any(ord(char) < 0x20 or ord(char) == 0x7f or char.isspace() for char in raw):
        raise ValueError('некорректный URL')
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
        username = parsed.username
        password = parsed.password
    except (TypeError, ValueError):
        raise ValueError('некорректный URL или порт') from None
    if parsed.scheme not in ('http', 'https') or not hostname or username is not None or password is not None:
        raise ValueError('нужен HTTP/HTTPS URL без логина и пароля')
    if '#' in raw or parsed.fragment:
        raise ValueError('fragment в URL источника запрещен')

    # urlsplit accepts an empty explicit port (for example ``host:``); reject it
    # instead of silently treating it as the scheme default.
    authority = parsed.netloc.rsplit('@', 1)[-1]
    if authority.startswith('['):
        closing = authority.find(']')
        suffix = authority[closing + 1:] if closing >= 0 else ''
        if closing < 0 or suffix == ':' or (suffix and not suffix.startswith(':')):
            raise ValueError('некорректный порт')
    elif authority.count(':') == 1 and authority.endswith(':'):
        raise ValueError('некорректный порт')

    if hostname.startswith('.') or '..' in hostname:
        raise ValueError('некорректный hostname')
    host = hostname[:-1].lower() if hostname.endswith('.') else hostname.lower()
    if not host or '%' in host:
        raise ValueError('некорректный hostname')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if any(char in host for char in '[]:'):
            raise ValueError('некорректный hostname') from None
        try:
            host = host.encode('idna').decode('ascii').lower()
        except (UnicodeError, ValueError):
            raise ValueError('некорректный hostname') from None
    if not host or len(host) > 253:
        raise ValueError('слишком длинный hostname')
    effective_port = port if port is not None else (443 if parsed.scheme == 'https' else 80)
    if not 1 <= effective_port <= 65535:
        raise ValueError('некорректный порт')
    return parsed, host, effective_port


def source_spec(value):
    """One flat-list source: a ``(kind, url)`` pair.

    The shape is unchanged -- callers across the tree unpack two values -- and a
    :class:`SourcePlan` passes through, so a caller that already resolved the
    catalog does not have to render it back to a string the catalog cannot
    express.  :func:`source_plan_of` is the companion for callers that need the
    identity the plan carries.
    """
    if isinstance(value, SourcePlan):
        return (value.kind, value.url)
    if isinstance(value, dict):
        plan = source_plan_of(value)
        if plan is None:
            raise ValueError('Некорректная запись источника.')
        return (plan.kind, plan.url)
    if not isinstance(value, str):
        raise ValueError('Источник должен быть строкой URL или «socks4 URL» / «socks5 URL» / «geonode URL».')
    parts = value.strip().split(None, 1)
    kind, url = (parts if len(parts) == 2 else ('http', parts[0] if parts else ''))
    if kind not in SOURCE_KINDS:
        raise ValueError('Неизвестный формат источника.')
    try:
        _parse_source_url(url)
    except ValueError as exc:
        raise ValueError(f'Источник: {exc}.') from None
    # A catalog kind named as a bare string carries no adapter profile, so it
    # is accepted here (settings validation and the migration round-trip both
    # go through this function) and refused at the one place that would have to
    # guess the format: the fetch.  A settings document that could not be
    # validated would be far worse than a source that says what it needs.
    return kind, url


def _collection_specs(urls, plans):
    specs = []
    for value in _dedupe_sources(list(urls or ()) + list(plans or ())):
        kind, url = source_spec(value)
        if isinstance(value, SourcePlan):
            plan = value
        elif isinstance(value, dict):
            plan = source_plan_of(value)
        else:
            plan = plan_of_legacy_spec(value, url, kind)
            if plan is None:
                plan = SourcePlan(source_key(value), url, kind, custom=True, legacy_specs=(value,))
        specs.append((kind, url, plan))
    return specs


def _feed_digest(plan, denylist):
    # A stable catalog ID can acquire a different URL, mirror or parser.
    # Include the effective local rules, never persist the plan itself.
    fields = {name: getattr(plan, name) for name in SourcePlan.__slots__}
    encoded = json.dumps([denylist.digest, fields], sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(encoded.encode()).hexdigest()
