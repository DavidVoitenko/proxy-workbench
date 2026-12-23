"""Portable, inert login settings. Only an explicit local bind writes the private index."""
from __future__ import annotations

from contextlib import closing, contextmanager, ExitStack
import hmac
import os
import re
import sqlite3
import stat
import time

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import (
    budget as provider_budget, ledger as provider_ledger, sync as provider_sync,
)
from . import plan_store as store, upgrade
from .plan_store import WorkspaceStoreError as Refusal


SECTION = 'account_plans'
MAX_ACCOUNTS = 64
ALIAS = re.compile(r'login-[0-9]{3}')
CODE = re.compile(r'[0-9a-f]{12}')
FIELDS = {'id', 'source', 'interval_minutes', 'limit_mb', 'period', 'limit_bytes'}


def refuse(code):
    raise Refusal(code, section=SECTION)


def validate(rows):
    """Closed vocabulary only. No account IDs, labels, provider references or secrets."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ACCOUNTS:
        refuse('invalid_account_plans')
    seen, periods = set(), {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            refuse('invalid_account_fields')
        name, source, minutes = row['id'], row['source'], row['interval_minutes']
        if not isinstance(name, str) or not ALIAS.fullmatch(name) or name in seen:
            refuse('invalid_account_alias')
        seen.add(name)
        if (not isinstance(source, str) or source not in provider_sync.LABELS
                or type(minutes) is not int or not provider_sync.MIN_MINUTES <= minutes <= provider_sync.MAX_MINUTES):
            refuse('invalid_account_schedule')
        if periods.setdefault(source, minutes) != minutes:
            refuse('account_schedule_conflict')
        limit, period, lifetime = row['limit_bytes'], row['period'], row['limit_mb']
        if (type(lifetime) is not int or not 0 <= lifetime <= 10**12
                or (limit is None and period is not None)
                or limit is not None and (type(limit) is not int or not 0 <= limit <= provider_budget._MAX
                                          or period not in ('day', 'month'))):
            refuse('invalid_account_limit')
    return [dict(row) for row in rows]


def _file(root):
    path = root / personal.PRIVATE_DB
    try:
        info = path.lstat()
    except FileNotFoundError:
        refuse('missing_personal_store')
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or upgrade._is_reparse_point(info)
            or os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        refuse('unsafe_path')
    for suffix in ('-wal', '-shm', '-journal'):
        if os.path.lexists(str(path) + suffix):
            refuse('pending_changes')
    return path, info


@contextmanager
def _index(root, *, write=False, live=False):
    path, before = _file(root)
    mode = 'rw' if write else 'ro' if live else 'ro&immutable=1'
    try:
        with closing(sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True,
                                     isolation_level=None, timeout=1)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('PRAGMA foreign_keys=ON')
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2 << 20)
            if not write:
                conn.execute('PRAGMA query_only=ON')
                conn.execute('BEGIN')
            if (not os.path.samestat(before, path.lstat())
                    or conn.execute('PRAGMA application_id').fetchone()[0] != personal.APP_ID
                    or conn.execute('PRAGMA user_version').fetchone()[0] != 1
                    or conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') "
                                    "OR upper(sql) LIKE 'CREATE VIRTUAL TABLE%' LIMIT 1").fetchone()):
                refuse('invalid_personal_store')
            yield conn, (before.st_dev, before.st_ino)
            if not write and upgrade._stat_stamp(before) != upgrade._stat_stamp(path.lstat()):
                refuse('source_changed')
    except Refusal:
        raise
    except (sqlite3.Error, personal.PersonalError, TypeError, KeyError, ValueError, OSError,
            OverflowError, AttributeError, IndexError):
        refuse('invalid_personal_store')


def _rows(conn):
    if not provider_sync._exists(conn):
        return []
    links = provider_sync.linked(conn)
    if len(links) > MAX_ACCOUNTS:
        refuse('too_many_linked_logins')
    selected = [login for login in provider_ledger._logins(conn, 'system') if login['entry'] in links]
    if len(selected) != len(links):
        refuse('unresolved_linked_login')
    digests = [provider_ledger.limit_key(login['account_id']) for login in selected]
    limits = provider_budget._read_many(conn, digests, individual=True)
    result, codes = [], set()
    for login, digest in zip(selected, digests):
        source, owner = provider_ledger._source(conn, 'system', login['entry'])
        if source not in provider_sync.LABELS or not owner:
            refuse('unresolved_linked_login')
        account = provider_sync._account(conn, source)
        code = login['entry'][-12:]
        if code in codes or account['automatic'] not in (0, 1):
            refuse('ambiguous_linked_login')
        codes.add(code)
        cap = limits.get(digest)
        limit = cap['limit_bytes'] if cap else None
        terms = dict(source=source, interval_minutes=provider_sync._minutes(account['interval_minutes']),
                     limit_mb=login['limit_mb'], period=cap['period'] if limit is not None else None,
                     limit_bytes=limit)
        result.append((terms, code, login, owner, account, cap))
    return result


def export_templates(root, *, live=False):
    with _index(root, live=live) as (conn, _):
        rows = _rows(conn)
        if not rows:
            refuse('no_linked_logins')
        templates = validate([dict(id=f'login-{i:03d}', **row[0]) for i, row in enumerate(rows, 1)])
        mapping = [dict(id=template['id'], login_code=row[1], automatic=bool(row[4]['automatic']))
                   for template, row in zip(templates, rows)]
        return templates, mapping


def _choice(identity, model, row):
    terms, code, login, owner, account, cap = row
    return store.canonical_sha256(dict(
        kind='workspace-choice/1', identity=identity, plan=model.source_sha256, code=code,
        entry=login['entry'], login=login['account_id'], revision=login['revision'],
        owner=owner, terms=terms, automatic=account['automatic'], held=bool(cap and cap['hold'])))


def _preview(conn, root, identity, model, template, code, choice=None):
    entries = _rows(conn)
    selected = next((row for row in entries if row[1] == code), None)
    if not selected or selected[0]['source'] != template['source']:
        refuse('account_binding_mismatch')
    if choice is not None and _choice(identity, model, selected) != choice:
        refuse('source_changed')
    current, _, login, owner, account, cap = selected
    source = template['source']
    changes = {name: {'from': current[name], 'to': template[name]} for name in current
               if current[name] != template[name]}

    def conflict(reason):
        raise Refusal(reason, section=SECTION, details=dict(
            status='conflict', applied=False, template=template['id'], login_code=code, changes=changes))

    if account['automatic']:
        conflict('disable_automatic_first')
    if (cap and cap['hold'] is not None or provider_ledger._exists(conn, 'private_holds')
            and conn.execute('SELECT 1 FROM private_holds WHERE id=?', (login['entry'],)).fetchone()):
        conflict('unsettled_account')
    if current['limit_mb'] and current['limit_mb'] != template['limit_mb']:
        conflict('existing_lifetime_limit')
    if current['limit_bytes'] is not None and any(current[k] != template[k] for k in ('limit_bytes', 'period')):
        conflict('existing_periodic_limit')
    alias = template['id']
    if provider_ledger._exists(conn, 'workspace_login_link'):
        links = conn.execute('SELECT alias,login,owner FROM workspace_login_link '
                             'WHERE plan=? AND (alias=? OR login=?)',
                             (model.normalized_sha256, alias, login['account_id'])).fetchall()
        if links and [tuple(row) for row in links] != [(alias, login['account_id'], owner)]:
            conflict('account_already_bound')
        if links and current == {k: v for k, v in template.items() if k != 'id'}:
            return dict(status='noop', applied=False, template=alias, login_code=code), selected
    affected = sorted((r[2]['account_id'], r[2]['entry'], r[2]['revision']) for r in entries
                      if r[0]['source'] == source)
    binding = store.canonical_sha256(dict(
        kind='workspace-login/1', root=str(root), identity=identity, plan=model.source_sha256, owner=owner,
        login=login, alias=alias, target=template, current=current, affected=affected,
        next_sync=account['next_sync'], failure=account['failure'], rate_floor=account['rate_floor'],
        charges=[cap['used_bytes'], cap['period_start'], cap['spent_until']] if cap else None))
    return dict(status='preview', applied=False, bind_id=binding, template=alias, login_code=code,
                source=source, revision=login['revision'], interval_applies_to=len(affected),
                automatic=False, changes=changes, current=current, proposed=template), selected


def _require_plan(root, model):
    store.require_runtime_receipt(root, model)
    receipt = store._read_receipt(root)
    templates = model.normalized_doc.get(SECTION)
    if not templates or not receipt or receipt.get(SECTION) != templates:
        refuse('account_plan_mismatch')
    return templates


def _desktop_lock(stack, root, app):
    """Only the live owning desktop may bind without taking a second instance lock."""
    desk = app.personal
    if (desk.path != root / personal.PRIVATE_DB or app.instance_lock.closed
            or not os.path.samestat(os.fstat(app.instance_lock.fileno()), (root / 'gui-instance.lock').lstat())):
        refuse('account_plan_mismatch')
    if not desk.lock.acquire(blocking=False):
        refuse('busy')
    stack.callback(desk.lock.release)
    if desk.closed or desk.running or desk.sync.busy or desk.sync.preview is not None:
        refuse('busy')
    if desk.listener is not None:
        refuse('disconnect_first')


def desktop_options(app, model):
    """List only chooser metadata. Never resolve an access, label or vault secret for the UI."""
    root = upgrade.resolve_source_dir(app.data)
    with ExitStack() as stack:
        _desktop_lock(stack, root, app)
        templates = _require_plan(root, model)
        sources = {row['source'] for row in templates}
        with _index(root, live=True) as (conn, identity):
            entries = _rows(conn)
            selected = []
            if provider_ledger._exists(conn, 'workspace_login_link'):
                selected = conn.execute('SELECT alias, login, owner FROM workspace_login_link '
                                        'WHERE plan=? LIMIT ?', (model.normalized_sha256, MAX_ACCOUNTS + 1)).fetchall()
            bindings = {alias: (login, owner) for alias, login, owner in selected}
            if (not bindings.keys() <= {row['id'] for row in templates}
                    or len(bindings) != len(selected)
                    or len({login for _, login, _ in selected}) != len(selected)):
                refuse('invalid_personal_store')
            aliases = {pair: name for name, pair in bindings.items()}
            choices = []
            for entry in entries:
                terms, code, login, owner, account, _ = entry
                if terms['source'] in sources:
                    choices.append(dict(source=terms['source'], login_code=code, revision=login['revision'],
                                        automatic=bool(account['automatic']), choice=_choice(identity, model, entry),
                                        bound=aliases.get((login['account_id'], owner))))
            return dict(templates=templates, choices=choices, bound=sorted(bindings))


def bind(root, model, alias, code, confirm=None, *, desktop=None, choice=None):
    root = upgrade.resolve_source_dir(root)
    if (not isinstance(alias, str) or not ALIAS.fullmatch(alias) or not isinstance(code, str)
            or not CODE.fullmatch(code)):
        refuse('invalid_account_binding')
    templates = model.normalized_doc.get(SECTION, [])
    template = next((row for row in templates if row['id'] == alias), None)
    if template is None:
        refuse('unknown_account_alias')
    with ExitStack() as stack:
        if desktop is None:
            if not os.path.lexists(root / 'gui-instance.lock'):
                refuse('missing_desktop_lock')
            for name in upgrade._LOCK_FILES:
                upgrade._try_lock_existing(root / name, stack)
        else:
            if not isinstance(choice, str) or not re.fullmatch('[a-f0-9]{64}', choice):
                refuse('invalid_account_binding')
            _desktop_lock(stack, root, desktop)
        _require_plan(root, model)
        with _index(root, write=confirm is not None, live=desktop is not None) as (conn, identity):
            report, row = _preview(conn, root, identity, model, template, code, choice)
            if confirm is None or report['status'] == 'noop':
                return report
            if not isinstance(confirm, str) or not confirm.isascii() or not hmac.compare_digest(report['bind_id'], confirm):
                refuse('confirmation_mismatch')
            current, _, login, owner, _, _ = row
            source, minutes = template['source'], template['interval_minutes']

            def update():
                # provider_budget runs this callback under its BEGIN IMMEDIATE.
                new, latest = _preview(conn, root, identity, model, template, code, choice)
                info = (root / personal.PRIVATE_DB).lstat()
                if new != report or identity != (info.st_dev, info.st_ino) or not stat.S_ISREG(info.st_mode):
                    refuse('source_changed')
                _require_plan(root, model)
                account = latest[4]
                key = personal._provider_name(login['label']).casefold()
                if provider_ledger.identity(conn, 'system', login['entry'], login['revision'], key) != login['account_id']:
                    refuse('account_binding_mismatch')
                if current['interval_minutes'] != minutes:
                    now = time.time()
                    due = now + minutes * 60
                    limited = provider_sync._rate_deadline(account, now) is not None
                    provider_sync._save_schedule(conn, source, minutes, due if limited else None)
                    if not limited:
                        changed = conn.execute("UPDATE provider_account SET next_sync=?, "
                                               "failure=CASE WHEN failure='provider_rate' THEN '' ELSE failure END "
                                               "WHERE source=? AND automatic=0", (due, source))
                        if changed.rowcount != 1:
                            refuse('source_changed')
                changed = conn.execute('UPDATE personal SET limit_mb=? WHERE id=? AND revision=?',
                                       (template['limit_mb'], login['entry'], login['revision']))
                if changed.rowcount != 1:
                    refuse('source_changed')
                conn.execute('''CREATE TABLE IF NOT EXISTS workspace_login_link(
                    plan TEXT NOT NULL, alias TEXT NOT NULL, login TEXT NOT NULL, owner TEXT NOT NULL,
                    PRIMARY KEY(plan,alias), UNIQUE(plan,login))''')
                conn.execute('INSERT INTO workspace_login_link VALUES(?,?,?,?) '
                             'ON CONFLICT(plan,alias) DO NOTHING',
                             (model.normalized_sha256, alias, login['account_id'], owner))
                link = conn.execute('SELECT login,owner FROM workspace_login_link WHERE plan=? AND alias=?',
                                    (model.normalized_sha256, alias)).fetchone()
                if not link or tuple(link) != (login['account_id'], owner):
                    refuse('account_already_bound')

            if template['limit_bytes'] != current['limit_bytes']:
                provider_budget._edit(conn, provider_ledger.limit_key(login['account_id']), template, update_login=update)
            else:
                # Do not settle or rewrite an unchanged usage window.
                with conn:
                    conn.execute('BEGIN IMMEDIATE')
                    update()
            return dict(report, status='bound', applied=True)
