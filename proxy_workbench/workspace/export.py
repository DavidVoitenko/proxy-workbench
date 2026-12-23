"""Export portable settings from a stopped workspace or the desktop owner's live snapshot."""
from __future__ import annotations

from contextlib import closing
from decimal import Decimal
import hashlib
import hmac
import json
import os
import sqlite3
import stat

from proxy_workbench.base.storage import db
from proxy_workbench.gateway import group_plan, group_ports
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles
from proxy_workbench.base import route_policy
from proxy_workbench.proxies.jobs import schedule as scheduler
from proxy_workbench.proxies.checks import service_catalog as servicecatalog
from proxy_workbench.proxies.sources import catalog as source_catalog
from . import plan, plan_store as store
from . import upgrade
from .plan_store import WorkspaceStoreError as Refusal


def _read_json(root, stamps, name):
    raw, _ = upgrade._read_regular_file_checked(root / name, stamps[name], upgrade._MAX_JSON_BYTES)
    return json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields,
                      parse_constant=plan._no_constant)


def _sources(root, stamps, catalog):
    if 'gui-settings.json' not in stamps:
        return {'use_sources': False, 'catalog_ids': [], 'disabled_ids': []}
    settings = _read_json(root, stamps, 'gui-settings.json')
    if not isinstance(settings, dict):
        raise Refusal('invalid_settings', section='sources')
    selection = settings.get('source_selection')
    if selection is None:
        selection = source_catalog.migrate_settings(settings, catalog, upgrade_defaults=False)['source_selection']
    if not isinstance(selection, dict) or selection.get('schema_version', 1) != 1:
        raise Refusal('invalid_settings', section='sources')
    # Never substitute a catalog endpoint for a private URL or a format override.
    if selection.get('custom_sources'):
        raise Refusal('custom_sources_not_portable', section='sources')
    for sid, spec in selection.get('specs', {}).items():
        record = source_catalog.source_by_id(catalog, sid)
        if not record or spec not in source_catalog._materialization_spec(record):
            raise Refusal('source_override_not_portable', section='sources')
    return dict(catalog_revision=selection.get('catalog_revision', catalog['revision']),
                use_sources=settings.get('use_sources', False),
                catalog_ids=selection['selected_ids'], disabled_ids=selection.get('download_disabled_ids', []))


def _groups(root, stamps):
    if group_ports.CONFIG not in stamps:
        return []
    doc = _read_json(root, stamps, group_ports.CONFIG)
    if (type(doc.get('schema')) is not int or doc['schema'] != 1 or not isinstance(doc.get('groups'), list)
            or doc.get('reserved', []) != [] or len(doc['groups']) > plan.MAX_GROUPS):
        raise Refusal('groups_not_portable', section='groups')
    groups = []
    for item in doc['groups']:
        group_ports._validate(item)
        group_ports._validate_window(item)
        # Dropping a selection or a target restriction would widen the route.
        if item['selection'] is not None or item.get('target_id'):
            raise Refusal('group_binding_not_portable', section='groups')
        group = {name: item[name] for name in ('id', *group_plan.SAFE_FIELDS)}
        if 'route_policy' in item:
            group['destinations'] = route_policy.Policy(item['route_policy']).document()
        groups.append(group)
    return groups


def _profiles(conn, catalog, aliases):
    library = profiles.ProfileStore(conn)
    records = library.list()
    if len(records) > plan.MAX_PROFILES:
        raise Refusal('too_many_profiles', section='profiles')
    result, refs = [], {}
    for index, record in enumerate(records, 1):
        # Only the named head is installable. An older pinned revision must
        # stay unresolved, even if a newer profile has the same display name.
        entry_id = f'workspace-profile-{index}'
        logical_id = aliases.get(record.profile_id, entry_id)
        document = profiles.export_profile(library, record.profile_id, revision=record.revision, at=0.0)
        entry = profile_gallery.entry_from_export(
            document, entry_id=entry_id, title=f'Workspace profile {index}',
            summary='Saved service checks', maintainer='Local operator', catalog=catalog)
        if entry.entry_class != 'service' or entry.digest != record.digest:
            raise Refusal('profile_not_portable', section='profiles')
        result.append(dict(id=logical_id, entry=entry.as_dict(), is_default=record.is_default))
        refs[record.profile_id, record.revision] = logical_id
    return result, refs


def _database(root, catalog, aliases, summary, *, live=False):
    path = root / db.DB_FILENAME
    # Immutable readers can miss committed WAL records in a running desktop.
    reader = (sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1, isolation_level=None)
              if live else store._connect_immutable_ro(path))
    with closing(reader) as conn:
        if live:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('PRAGMA query_only=ON')
            conn.create_function('endpoint_id', 1, db.endpoint_id, deterministic=True)
            conn.execute('BEGIN')
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, upgrade._MAX_JSON_BYTES)
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise Refusal('unsupported_database', section='database')
        for table in ('profiles', 'pools', 'schedules', 'collections'):
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                raise Refusal('unsupported_database', section='database')
        if (conn.execute('SELECT count(*) FROM pools').fetchone()[0] > plan.MAX_POOLS
                or conn.execute('SELECT count(*) FROM schedules').fetchone()[0] > plan.MAX_SCHEDULES):
            raise Refusal('too_large', section='database')
        available = {r[0] for r in conn.execute(
            "SELECT id FROM collections WHERE archived_at IS NULL AND kind='public' AND id IN (?,?)",
            (db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID))}
        profile_rows, refs = _profiles(conn, catalog, aliases)
        pool_store = pools.PoolStore(conn)
        pool_store.require_schema()
        pool_rows = []
        for pool in pool_store.list():
            ref = refs.get((pool.profile_id, pool.profile_revision))
            if ref is None or pool.collection_id not in available:
                raise Refusal('pool_binding_not_portable', section='pools')
            pool_rows.append(dict(id=pool.id, profile=ref, collection_id=pool.collection_id,
                                  desired=pool.desired, minimum=pool.minimum, reserve=pool.reserve,
                                  policy=pool.policy.to_dict()))
        schedule_rows = []
        for spec in scheduler.SqliteScheduleStore(conn).load_specs():
            if ((spec.collection_id is not None and spec.collection_id not in available)
                    or (not spec.pool_id and not spec.collection_id and db.PUBLIC_COLLECTION_ID not in available)):
                raise Refusal('schedule_binding_not_portable', section='schedules')
            row = spec.to_dict()
            row.pop('revision')
            if row['interval_minutes'] is None:
                del row['interval_minutes']
            summary['schedules_disabled'] += int(spec.enabled)
            row['enabled'] = False
            channels = spec.notifications
            summary['notification_settings_removed'] += int(
                channels.os_notifications or channels.email is not None or channels.webhook is not None)
            row['notifications'] = {'in_app': channels.in_app, 'os_notifications': False}
            schedule_rows.append(row)
        summary['unnamed_profiles_excluded'] = conn.execute(
            'SELECT count(*) FROM profiles WHERE name IS NULL').fetchone()[0]
        if conn.execute('SELECT 1 FROM profiles WHERE name IS NULL AND is_default=1 LIMIT 1').fetchone():
            raise Refusal('default_profile_not_portable', section='profiles')
    return profile_rows, pool_rows, schedule_rows


def _yaml_lines(value, indent=''):
    """Only block mappings, sequences and JSON-quoted strings. No implicit scalars."""
    pairs = ((json.dumps(k, ensure_ascii=False) + ':', v) for k, v in value.items()) if isinstance(
        value, dict) else (('-', item) for item in value)
    for key, child in pairs:
        if isinstance(child, (dict, list)) and child:
            yield indent + key
            yield from _yaml_lines(child, indent + '  ')
        else:
            if type(child) is float:
                scalar = format(Decimal(str(child)), 'f')
                if '.' not in scalar:
                    scalar += '.0'
            else:
                scalar = json.dumps(child, ensure_ascii=False, allow_nan=False)
            yield indent + key + ' ' + scalar


def _declaration(root, stamps, yaml, *, live=False, include_accounts=False):
    if db.DB_FILENAME not in stamps:
        raise Refusal('missing_database', section='database')
    aliases = {}
    templates = []
    if store.STATE_FILENAME in stamps:
        receipt = store._read_receipt(root)
        if not upgrade._validate_receipt_structure(receipt, plan._SHA256_RE, plan._LOGICAL_ID_RE):
            raise Refusal('damaged_manifest')
        templates = receipt.get('account_plans', [])
        for logical, ref in receipt['profile_refs'].items():
            if ref['profile_id'] in aliases:
                raise Refusal('ambiguous_profile', section='profiles')
            aliases[ref['profile_id']] = logical
    catalog, services = source_catalog.load_bundled(), servicecatalog.load_catalog()
    summary = dict(schedules_disabled=0, notification_settings_removed=0)
    profile_rows, pool_rows, schedule_rows = _database(root, services, aliases, summary, live=live)
    doc = dict(schema=plan.SCHEMA, sources=_sources(root, stamps, catalog), profiles=profile_rows,
               pools=pool_rows, schedules=schedule_rows, groups=_groups(root, stamps))
    if include_accounts:
        from . import accounts as workspace_accounts
        templates, mapping = workspace_accounts.export_templates(root, live=live)
        # Local hints are for the owner's preview only.
        summary['local_logins'] = mapping
    if templates:
        summary['account_plans'] = templates
        doc['account_plans'] = templates
    # Screen the exact bytes that check/plan/apply will read, including keys
    # and labels. Do not copy raw files, account stores or SQL rows to output.
    text = '\n'.join(_yaml_lines(doc)) if yaml else json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)
    raw = (text + '\n').encode('utf-8')
    if len(raw) > plan.MAX_BYTES:
        raise Refusal('file_too_large')
    parsed = plan._loads_raw(raw, yaml=yaml)
    if parsed != doc:
        raise Refusal('export_encoding_failed')
    model, errors, warnings = plan._evaluate_document(
        parsed, raw, source_catalog_doc=catalog, svc_catalog=services, do_roundtrip=False,
        source_format='yaml' if yaml else 'json')
    if errors or model is None:
        raise Refusal(errors[0]['code'], section=errors[0].get('section'))
    summary.update(profiles=len(model.profiles), pools=len(model.pools), schedules=len(model.schedules),
                   groups=len(model.groups), groups_with_limits=sum(g['limit_bytes'] is not None for g in model.groups),
                   groups_with_rules=sum('route_policy' in g for g in model.groups),
                   sources=len(model.sources['selected_ids']), disabled_sources=len(model.sources['disabled_ids']),
                   warnings=[w['code'] for w in warnings])
    return raw, summary


def _desktop_stamps(root):
    # Only the managed inputs can enter a declaration. Do not enumerate private stores.
    stamps = {}
    for name in (*store.MANAGED_FILES_BASE, store.GROUP_PORTS_FILENAME,
                 *store._DB_SIDECARS, db.DB_FILENAME + '-journal'):
        try:
            info = (root / name).lstat()
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or upgrade._is_reparse_point(info)
                or os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o022)):
            raise Refusal('unsafe_path')
        # WAL and shared memory are managed by SQLite. Ignore changes to
        # runtime counters, but pin the database file identity across the read.
        if name == db.DB_FILENAME:
            stamps[name] = (info.st_dev, info.st_ino)
        elif name not in store._DB_SIDECARS and name != db.DB_FILENAME + '-journal':
            stamps[name] = upgrade._stat_stamp(info)
    return stamps


def desktop_declaration(data, *, yaml=False, include_accounts=False):
    """Return a screened declaration in memory. The desktop never accepts an input path."""
    root = upgrade.resolve_source_dir(data)
    before = root.lstat()
    stamps = _desktop_stamps(root)
    raw, summary = _declaration(root, stamps, yaml, live=True, include_accounts=include_accounts)
    plan.load_plan_bytes(raw, yaml=yaml)
    if not os.path.samestat(before, root.lstat()) or stamps != _desktop_stamps(root):
        raise Refusal('source_changed')
    return raw, summary


def export_plan(data, output, *, yaml=False, confirm=None, include_accounts=False):
    """Bind the preview to the chosen source, exact output bytes and new destination."""
    source = upgrade.resolve_source_dir(data)
    target = upgrade.resolve_target_dir_for_upgrade(output, source)
    if (target.suffix.lower() not in (('.yaml', '.yml') if yaml else ('.json', '.yaml', '.yml'))
            or any(part.lower() in plan._SCRIPT_SUFFIXES | plan._ARCHIVE_SUFFIXES for part in target.suffixes)
            or ':' in target.name):
        raise Refusal('invalid_output')
    if os.path.lexists(target):
        raise Refusal('target_conflict')
    parent = target.parent.lstat()
    with upgrade._stopped_source_guard(source) as (snapshot, unchanged):
        try:
            raw, summary = _declaration(source, snapshot['stamps'], yaml, include_accounts=include_accounts)
        except Refusal:
            raise
        except (sqlite3.Error, db.DbError, profiles.ProfileError, profile_gallery.GalleryError,
                pools.PoolError, scheduler.ScheduleError, group_ports.GroupPortError, ValueError,
                KeyError, TypeError, RecursionError, OverflowError, AttributeError, IndexError):
            raise Refusal('configuration_not_portable') from None
        export_id = store.canonical_sha256(dict(
            operation='workspace-export-v1', source=str(source), destination=str(target),
            source_stamp=upgrade._stat_stamp(snapshot['dir_stat']),
            parent=[parent.st_dev, parent.st_ino], yaml=yaml, summary=summary,
            sha256=hashlib.sha256(raw).hexdigest()))
        report = dict(status='preview', written=False, export_id=export_id, summary=summary,
                      format='yaml' if yaml else 'json', bytes=len(raw))
        unchanged()
        if confirm is None:
            return report
        if not isinstance(confirm, str) or not confirm.isascii() or not hmac.compare_digest(confirm, export_id):
            raise Refusal('confirmation_mismatch')
        with store._open_directory_fd(target.parent) as parent_fd:
            current = os.fstat(parent_fd) if parent_fd is not None else target.parent.lstat()
            if not os.path.samestat(parent, current) or not store._is_private_parent(current):
                raise Refusal('target_conflict')
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
            try:
                fd = os.open(target.name if parent_fd is not None else target, flags, 0o600, dir_fd=parent_fd)
            except FileExistsError:
                raise Refusal('target_conflict') from None
            with os.fdopen(fd, 'wb') as stream:
                if stream.write(raw) != len(raw):
                    raise Refusal('storage_failed')
                stream.flush()
                os.fsync(stream.fileno())
        return dict(report, status='exported', written=True)
