"""Settings validation, migration and confirmed transfers.

GUI and CLI writers share the validator and atomic write hook in gui.
"""
from __future__ import annotations

import argparse
import copy
import hmac
import json
import math
import re
from pathlib import Path

from proxy_workbench.base.branding import REQUEST_PROFILES
from proxy_workbench.base.maintenance import exclusive_lock
from .documents import atomic_write


def defaults():
    from proxy_workbench.proxies.sources import catalog as source_catalog
    selection = source_catalog.default_settings()
    return dict(settings_version=3, targets=[dict(name='example.com', url='https://example.com/', statuses=[200],
                             contains='Example Domain', headers={}, method='GET')],
                sources=selection['sources'], source_selection=selection['source_selection'],
                use_sources=True,
                proxies='', attempts=3, timeout=8, workers=128, rate=100,
                max_bytes=1048576, source_timeout=60, min_success=2/3, top=0, sort='recommended',
                request_profile='workbench', denylist='',
                reputation=dict(local_enabled=True, dnsbl_enabled=False, dnsbl_zones=[],
                                timeout=2.5, strict=False),
                anonymity=dict(judge_url=''), min_anonymity='any',
                connect_timeout=4, fail_fast=True, check_certificates=True, protocol='all', max_latency=0, countries='', want=0,
                detect_protocols=False, watch=0, prefilter=512, exclude_hosting=False, speedtest=dict(url='', max_bytes=5_000_000),
                collection='')


def _valid_target_list(targets):
    return isinstance(targets, list) and 1 <= len(targets) <= 20


def validate(settings):
    # The first screen asks for the settings. These modules stand below the scanner and load in a fraction of its time.
    from proxy_workbench.proxies.checks import anonymity, probe_config
    from proxy_workbench.proxies.checks.candidate_selection import PROTOCOLS
    from proxy_workbench.proxies.checks.geography import geoip
    from proxy_workbench.proxies.checks.reputation import normalize_zones
    from proxy_workbench.proxies.export.selection import SORTS
    from proxy_workbench.proxies.sources import catalog as source_catalog
    from proxy_workbench.proxies.sources.catalog_settings import source_spec
    from proxy_workbench.proxies.sources.collection_inputs import normalize_custom, normalize_custom_list
    from .app import defaults
    if not isinstance(settings, dict):
        raise ValueError('Ожидаются настройки проверки.')
    # A document written before the source catalog carries a flat list of URLs
    # and no selection.  It is migrated here, on the one path every reader and
    # every writer already goes through, so an old install is upgraded the
    # first time anything reads its settings and never loses a URL or a pause
    # doing it.  ``migrate_settings`` is idempotent, so a document that is
    # already v3 is returned untouched.
    if settings.get('settings_version') in (1, 2) or 'source_selection' not in settings \
            or source_catalog.is_unchanged_default(settings):
        settings = source_catalog.migrate_settings(settings)
    clean = defaults()
    clean.update({k: settings[k] for k in clean if k in settings})
    if clean['settings_version'] not in (1, 2, 3):
        raise ValueError('Неизвестная версия настроек.')
    clean['settings_version'] = 3
    # Version 3 carries the source-catalog selection made in the Sources tab;
    # it is produced by source_catalog.migrate_settings and must survive a
    # round-trip through validate, or every catalog write would silently lose
    # the user's selection.
    selection = settings.get('source_selection')
    if not isinstance(selection, dict) or not isinstance(selection.get('selected_ids'), list) \
            or not isinstance(selection.get('download_disabled_ids', []), list):
        raise ValueError('source_selection: повреждённые поля.')
    selection = dict(selection, schema_version=1, custom_sources=list(selection.get('custom_sources') or []))
    selection['selected_ids'] = list(dict.fromkeys(selection['selected_ids']))
    selection['download_disabled_ids'] = [value for value in dict.fromkeys(selection.get('download_disabled_ids') or [])
                                           if value in set(selection['selected_ids'])]
    clean['source_selection'] = selection
    if not isinstance(clean['sources'], list):
        raise ValueError('Источники должны быть списком URL (до 5000).')
    if not isinstance(clean['request_profile'], str) or clean['request_profile'] not in REQUEST_PROFILES:
        raise ValueError('Неизвестный request-профиль.')
    if not isinstance(clean['denylist'], str) or len(clean['denylist']) > 2_000_000:
        raise ValueError('Список denylist слишком большой: максимум 2 МБ.')
    for line in clean['denylist'].splitlines():
        value = line.strip()
        if value and not value.startswith('#') and ('@' in value or
                ('://' in value and normalize_custom(value) is None)):
            raise ValueError('Denylist не должен содержать логин или пароль.')
    incoming_rep = settings.get('reputation', {})
    if not isinstance(incoming_rep, dict):
        raise ValueError('Настройки чистоты должны быть объектом.')
    reputation = defaults()['reputation']
    reputation.update({k: incoming_rep[k] for k in reputation if k in incoming_rep})
    for key in ('local_enabled', 'dnsbl_enabled', 'strict'):
        if type(reputation[key]) is not bool:
            raise ValueError('Настройки чистоты должны быть логическими.')
    if not isinstance(reputation['dnsbl_zones'], list):
        raise ValueError('DNSBL-зоны должны быть списком.')
    reputation['dnsbl_zones'] = normalize_zones(reputation['dnsbl_zones'])
    if reputation['dnsbl_enabled'] and not reputation['dnsbl_zones']:
        reputation['dnsbl_enabled'] = False
    try:
        reputation['timeout'] = float(reputation['timeout'])
    except (TypeError, ValueError):
        raise ValueError('Таймаут DNSBL должен быть числом.') from None
    if not math.isfinite(reputation['timeout']) or not .1 <= reputation['timeout'] <= 30:
        raise ValueError('Таймаут DNSBL должен быть от 0.1 до 30 секунд.')
    clean['reputation'] = reputation
    for key, low, high, integer in [('attempts', 1, 100, True), ('timeout', .1, 300, False),
            ('workers', 1, 2048, True), ('rate', 0, 10000, False), ('max_bytes', 1, 100_000_000, True),
            ('source_timeout', 1, 3600, False), ('top', 0, 1_000_000_000, True), ('min_success', 0, 1, False),
            ('connect_timeout', .1, 300, False), ('max_latency', 0, 600_000, False), ('want', 0, 1_000_000_000, True),
            ('watch', 0, 1440, False), ('prefilter', 0, 5000, True)]:
        value = clean[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high or (integer and int(value) != value):
            raise ValueError(f'Недопустимое значение: {key}.')
        clean[key] = int(value) if integer else value
    if (clean['sort'] not in SORTS or clean['protocol'] not in PROTOCOLS
            or type(clean['use_sources']) is not bool or type(clean['fail_fast']) is not bool
            or type(clean['check_certificates']) is not bool
            or type(clean['detect_protocols']) is not bool or type(clean['exclude_hosting']) is not bool):
        raise ValueError('Неверный режим сортировки или источников.')
    if not isinstance(clean['proxies'], str) or len(clean['proxies']) > 20_000_000:
        raise ValueError('Список прокси слишком большой: максимум 20 МБ.')
    # Normalize the user import before it can be persisted or exported.  This
    # rejects URL credentials while retaining private/hostname entries for
    # explicitly local user setups; the public collector still applies its
    # separate global-IP policy during collection.
    clean['proxies'] = normalize_custom_list(clean['proxies'])
    if not isinstance(clean['sources'], list) or len(clean['sources']) > 5000:
        raise ValueError('Источники должны быть списком URL (до 5000).')
    for url in clean['sources']:
        source_spec(url)
    clean['sources'] = list(dict.fromkeys(clean['sources']))
    targets = clean['targets']
    if not _valid_target_list(targets):
        raise ValueError('Добавьте от 1 до 20 сервисов.')
    # Use the exact same normalization/validation as the scanner without writing a file.
    args = argparse.Namespace(config=None, url=None, attempts=clean['attempts'],
                              timeout=clean['timeout'], max_bytes=clean['max_bytes'],
                              request_profile=clean['request_profile'])
    normalized = probe_config.validate_targets(copy.deepcopy(targets), args, request_profile=clean['request_profile'])
    for t in normalized['targets']:
        name = t.get('name', '')
        if not isinstance(name, str) or len(name) > 160:
            raise ValueError('Название сервиса: максимум 160 символов.')
    clean['targets'] = normalized['targets']
    judge = clean['anonymity']
    if not isinstance(judge, dict):
        raise ValueError('Настройки анонимности должны быть объектом.')
    judge_url = judge.get('judge_url') or ''
    if not isinstance(judge_url, str):
        raise ValueError('anonymity.judge_url: ожидается http(s) URL')
    judge_url = judge_url.strip()
    anonymity.validate_judge({'judge_url': judge_url})
    clean['anonymity'] = dict(judge_url=judge_url)
    anonymity.validate_min_level(clean['min_anonymity'])
    speedtest = clean['speedtest']
    if not isinstance(speedtest, dict) or not isinstance(speedtest.get('url', ''), str):
        raise ValueError('speedtest.url: ожидается http(s) URL')
    speed_timeout = speedtest.get('timeout_s')
    speedtest = dict(url=speedtest.get('url', '').strip(), max_bytes=speedtest.get('max_bytes', probe_config.SPEEDTEST_BYTES))
    if speed_timeout is not None:
        from proxy_workbench.proxies.checks import probes
        speedtest['timeout_s'] = probes.validate_speed_timeout(speed_timeout)
    probe_config.validate_speedtest(speedtest if speedtest['url'] else None)
    if type(speedtest['max_bytes']) is not int:
        raise ValueError('speedtest.max_bytes: от 10000 до 200000000')
    clean['speedtest'] = speedtest
    if not isinstance(clean['countries'], str) or len(clean['countries']) > 1000:
        raise ValueError('Страны: используйте двухбуквенные ISO-коды, например DE,NL.')
    clean['countries'] = ','.join(geoip.parse_countries(clean['countries']))
    # F02: the scope of a check is one collection id, or empty for the public
    # base.  Existence is decided by the local database when it is used; here
    # only the shape is checked, so a stored setting survives a data folder
    # that has not been opened yet.
    if not isinstance(clean['collection'], str) or len(clean['collection']) > 128 \
            or (clean['collection'] and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',
                                                         clean['collection'])):
        raise ValueError('Коллекция: ожидается идентификатор коллекции.')
    return clean


def _settings_lock(data):
    # Serialize JSON writers across the CLI and GUI. Background database jobs
    # frequently hold workbench.lock, even when the settings are idle.
    return exclusive_lock(Path(data) / 'gui-settings.lock', blocking=True)


def _write_imported_settings(data, settings, sync_denylist, previous_denylist):
    """Publish the settings document last and undo the side file on failure."""
    from .app import _write_settings
    denylist = data / 'denylist.txt'
    if sync_denylist:
        atomic_write(denylist, settings['denylist'])
    try:
        _write_settings(data, settings)
    except OSError:
        if sync_denylist:
            if previous_denylist is None:
                denylist.unlink(missing_ok=True)
            else:
                atomic_write(denylist, previous_denylist)
        raise


def save_settings(data, payload):
    """The one writer of ``gui-settings.json``: validate, then atomic replace.

    The GUI and the CLI both go through it (directly or through
    ``source_management.write_settings``), so a selection changed from the
    terminal is validated exactly like one changed in the browser and a crash
    cannot leave a half-written selection behind.
    """
    from .app import _write_settings, validate
    if isinstance(payload, dict) and payload.get('sources_edited') is True:
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.sources import catalog as source_catalog
        payload = source_catalog.reconcile_source_text(payload, core.sources_catalog(data))
    settings = validate(payload)
    with _settings_lock(data):
        _write_settings(data, settings)
    return settings


INVALID_SETTINGS_FILE = 'Некорректный файл настроек.'


class SettingsImportChanged(ValueError):
    def __init__(self):
        super().__init__('Настройки изменились. Повторите предпросмотр.')


def _settings_changes(before, after):
    """Report normalized changes without returning addresses or free text."""
    def summary(field, value):
        if field == 'speedtest.timeout_s' and value is None:
            return 'value', None
        if field == 'source_selection':
            return 'redacted', None
        if isinstance(value, (list, dict)):
            return 'count', len(value)
        if field in ('proxies', 'denylist'):
            return 'count', sum(bool(line.strip()) and not line.strip().startswith('#')
                                for line in value.splitlines())
        if (field in ('request_profile', 'sort', 'protocol', 'min_anonymity', 'countries', 'collection')
                or field.endswith('.method') or type(value) in (int, float, bool)):
            return 'value', value
        return 'presence', bool(value)

    changes = []
    target_keys = ('name', 'url', 'method', 'statuses', 'contains', 'sha256', 'headers')

    def compare(field, old, new):
        if old == new:
            return
        if field in ('reputation', 'anonymity', 'speedtest'):
            for key in dict.fromkeys((*new, *old)):
                compare(f'{field}.{key}', old.get(key), new.get(key))
            return
        if field == 'targets' and len(old) == len(new):
            extra = False
            for number, (left, right) in enumerate(zip(old, new), 1):
                for key in target_keys:
                    compare(f'targets.{number}.{key}', left.get(key), right.get(key))
                # Preserve the signal for additional metadata without echoing
                # arbitrary field names from the imported file.
                if ({k: v for k, v in left.items() if k not in target_keys}
                        != {k: v for k, v in right.items() if k not in target_keys}):
                    extra = True
            if not extra:
                return
        kind, previous = summary(field, old)
        _, proposed = summary(field, new)
        changes.append(dict(field=field, kind=kind, before=previous, after=proposed))

    for field in before:
        compare(field, before[field], after[field])
    return changes


class SettingsMixin:
    def _read_settings(self):
        from proxy_workbench.proxies.sources import catalog as source_catalog
        from .app import defaults, validate
        settings_path = self.data/'gui-settings.json'
        try:
            stored = json.loads(settings_path.read_text(encoding='utf-8')) if settings_path.exists() else None
        except FileNotFoundError:
            stored = None
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise ValueError('Файл gui-settings.json повреждён или недоступен; исправьте его перед продолжением.') from None
        if stored is None:
            stored = defaults()
            try:
                stored['denylist'] = (self.data/'denylist.txt').read_text(encoding='utf-8')
            except FileNotFoundError:
                pass
            except (OSError, UnicodeError):
                raise ValueError('Не удалось прочитать data/denylist.txt. Исправьте файл перед сохранением.') from None
        elif not isinstance(stored, dict):
            raise ValueError('Файл gui-settings.json должен содержать объект настроек.')
        elif 'denylist' not in stored:
            try:
                stored['denylist'] = (self.data/'denylist.txt').read_text(encoding='utf-8')
            except FileNotFoundError:
                stored['denylist'] = ''
            except (OSError, UnicodeError):
                raise ValueError('Не удалось прочитать data/denylist.txt. Исправьте файл перед сохранением.') from None
        legacy = isinstance(stored, dict) and (stored.get('settings_version') in (1, 2)
                  or source_catalog.is_unchanged_default(stored))
        return validate(stored), legacy

    def settings(self):
        from .app import _write_settings
        result, legacy = self._read_settings()
        if legacy:
            with _settings_lock(self.data):
                result, legacy = self._read_settings()
                if legacy:
                    _write_settings(self.data, result)
        return result

    def _prepare_settings(self, payload):
        from proxy_workbench.proxies.sources import catalog as source_catalog
        from .app import validate
        if isinstance(payload, dict) and 'denylist' not in payload:
            payload = dict(payload)
            payload['denylist'] = self._read_settings()[0]['denylist']
        if isinstance(payload, dict) and payload.get('sources_edited') is True:
            payload = source_catalog.reconcile_source_text(payload, self.source_document())
        return validate(payload)

    def save(self, payload):
        from .app import _write_settings
        settings = self._prepare_settings(payload)
        with self.mutex, _settings_lock(self.data):
            _write_settings(self.data, settings)
            atomic_write(self.data/'denylist.txt', settings['denylist'])
        return settings

    def export_settings(self, payload):
        """Validate a settings backup without persisting the submitted form."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект настроек.')
        return self._prepare_settings(payload)

    def _import_candidate(self, current, incoming):
        from proxy_workbench.proxies.checks import engine as core
        from proxy_workbench.proxies.sources import catalog as source_catalog
        supported = current.keys() - {'settings_version'}
        if not isinstance(incoming, dict) or supported.isdisjoint(incoming):
            raise ValueError(INVALID_SETTINGS_FILE)
        version = incoming.get('settings_version', 3)
        if type(version) is not int or version not in (1, 2, 3):
            raise ValueError(INVALID_SETTINGS_FILE)
        merged = {**current, **incoming, 'settings_version': 3}
        if 'sources' not in incoming:
            merged.pop('sources_edited', None)
        for key in ('reputation', 'anonymity', 'speedtest'):
            if key in incoming:
                merged[key] = {**current[key], **incoming[key]}
        # A complete legacy speed test has an automatic timeout. Restoring
        # it must not inherit a custom deadline from the current settings.
        speed = incoming.get('speedtest') or {}
        if 'url' in speed and 'max_bytes' in speed and 'timeout_s' not in speed:
            merged['speedtest'].pop('timeout_s', None)

        # The legacy URL list and a modern catalog selection describe the same
        # field. Migrate a flat list on its own so the current selection cannot
        # override it. A file omitting both inherits both without migration.
        if 'sources' in incoming:
            disabled = incoming.get('download_disabled_ids', [])
            if not isinstance(disabled, list) or any(not isinstance(value, str) for value in disabled):
                raise ValueError(INVALID_SETTINGS_FILE)
            sources = incoming['sources']
            if isinstance(sources, dict):
                sources = sources.get('sources')
            if not isinstance(sources, list) or len(sources) > 5000:
                raise ValueError(INVALID_SETTINGS_FILE)
            for spec in sources:
                core.source_spec(spec)
            merged['sources'] = sources
        if 'source_selection' in incoming:
            selection = incoming['source_selection']
            if not isinstance(selection, dict) or not selection:
                raise ValueError(INVALID_SETTINGS_FILE)
            if 'sources' not in incoming:
                selection = {**current['source_selection'], **selection}
                incoming = dict(incoming, source_selection=selection)
            if 'selected_ids' not in selection:
                raise ValueError(INVALID_SETTINGS_FILE)
        if 'sources' in incoming or 'source_selection' in incoming:
            migrated = source_catalog.migrate_settings(incoming, self.source_document())
            if version < 3 or 'source_selection' not in incoming or 'sources' not in incoming:
                merged['source_selection'] = migrated['source_selection']
                merged['sources'] = migrated['sources']
        return self._prepare_settings(merged)

    def _settings_import_state(self):
        current, _legacy = self._read_settings()
        try:
            side = (self.data / 'denylist.txt').read_text(encoding='utf-8')
        except FileNotFoundError:
            side = None
        return current, side

    def _settings_import_token(self, current, side, candidate, sync_denylist):
        # Bind the confirmation to both normalized documents and the actual
        # denylist used by the worker without retaining files or pending plans.
        state = json.dumps([current, side, candidate, sync_denylist], sort_keys=True,
                           ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        return hmac.digest(self.settings_import_key, state.encode(), 'sha256').hex()

    def settings_import(self, payload, *, apply=False):
        if not isinstance(payload, dict):
            raise ValueError(INVALID_SETTINGS_FILE)
        incoming = payload.get('settings')
        current, side = self._settings_import_state()
        try:
            candidate = self._import_candidate(current, incoming)
            sync_denylist = 'denylist' in incoming and candidate['denylist'] != (side or '')
            token = self._settings_import_token(current, side, candidate, sync_denylist)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError, OverflowError):
            raise ValueError(INVALID_SETTINGS_FILE) from None

        changes = _settings_changes(current, candidate)
        if sync_denylist and candidate['denylist'] == current['denylist']:
            changes.extend(_settings_changes({'denylist': side or ''}, candidate))
        if not apply:
            return dict(changes=changes, preview_token=token)

        expected = payload.get('preview_token')
        if not isinstance(expected, str) or not expected.isascii() or not hmac.compare_digest(expected, token):
            raise SettingsImportChanged()
        if not changes:
            return current

        try:
            with self.mutex, _settings_lock(self.data):
                if self._settings_import_state() != (current, side):
                    raise SettingsImportChanged()
                _write_imported_settings(self.data, candidate, sync_denylist, side)
        except OSError:
            raise ValueError('Не удалось записать настройки. Проверьте доступ к папке data.') from None
        return candidate
