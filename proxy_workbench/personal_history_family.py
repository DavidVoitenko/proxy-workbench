"""Compare live or saved family checks for each selected private access."""
from __future__ import annotations

from collections import Counter
import time

from . import personal_history as history, personal_profiles
from .personal import PersonalError
from .proxytool import _parse_source_url, _source_ip_literal


_WINDOWS = {'24h': history.DAY, '7d': history.WEEK}
_MAX_GAP = 3600


def _profiles(connections, keys):
    """Match the exact saved rules, allowing only target addresses to differ."""
    if any(type(key) is not str for key in keys) or keys[0] == keys[1]:
        raise PersonalError('invalid_family_pair')
    saved = {entry['id']: entry['spec'] for entry in personal_profiles.entries(connections)}
    comparable = []
    for family, key in zip((4, 6), keys):
        spec = saved.get(key)
        if not spec:
            raise PersonalError('check_profile_changed')
        _, config, _ = personal_profiles.validate(spec)
        rule = config['targets'][0]
        parsed, host, port = _parse_source_url(rule['url'])
        # A validated domain pin binds this exact profile to a single public address.
        ip = _source_ip_literal(rule['ipv6_pin']['address'] if 'ipv6_pin' in rule else host)
        ip = getattr(ip, 'ipv4_mapped', None) or ip
        if parsed.scheme != 'https' or not ip or ip.version != family:
            raise PersonalError('invalid_family_pair')
        # Paired file URLs are bound to their own origin. Compare their
        # paths and fingerprints without changing either ownership binding.
        criteria = dict(rule)
        del criteria['url']
        criteria.pop('ipv6_pin', None)
        if 'reference_pair' in criteria:
            from . import personal_pair
            criteria['reference_pair'] = personal_pair.identity(rule['url'], criteria['reference_pair'])
        comparable.append((port, parsed.path or '/', parsed.query, criteria))
    if comparable[0] != comparable[1]:
        raise PersonalError('invalid_family_pair')


def _attempt(summary, key, family, since, now):
    site = next((s for s in summary['sites'] if s['profile_id'] == key), None)
    if not site or not since <= site['checked_at'] <= now:
        return dict(result='missing', checked_at=None, exit_family=None)
    at = site['checked_at']
    trimmed = summary['trimmed_at']
    if ((trimmed is not None and at <= trimmed)
            or (site['target_family'] or site.get('attempted_family')) != family):
        return dict(result='ambiguous', checked_at=at, exit_family=None)
    return outcome(site['status'], at, site['exit_family'])


def outcome(status, at, exit_family=None):
    if status == 'passed':
        result = 'passed'
    elif status in history.PROXY_FAILURES:
        result = 'proxy_failure'
    elif status in history.SITE_FAILURES:
        result = 'site_failure'
    else:
        result = 'inconclusive'
    return dict(result=result, checked_at=at, exit_family=exit_family, status=status)


def verdict(v4, v6):
    left, right = v4['result'], v6['result']
    if left == right == 'missing':
        return 'no_checks'
    if 'missing' in (left, right):
        return 'only_ipv4_checked' if right == 'missing' else 'only_ipv6_checked'
    if abs(v4['checked_at'] - v6['checked_at']) > _MAX_GAP:
        return 'apart'
    if {left, right} & {'ambiguous', 'inconclusive'}:
        return 'uncertain'
    if left == right == 'passed':
        return 'both_passed'
    if left == 'passed':
        return 'ipv6_failed'
    if right == 'passed':
        return 'ipv4_failed'
    return 'both_failed'


def report(connections, items, body):
    """Called under the desk lock after _selected pins store and revision."""
    if (set(body) != {'ids', 'expected_accesses', 'ipv4_profile', 'ipv6_profile', 'window'}
            or type(body['window']) is not str or body['window'] not in _WINDOWS):
        raise PersonalError('invalid_selection')
    keys = body['ipv4_profile'], body['ipv6_profile']
    _profiles(connections, keys)
    now = time.time()
    since = now - _WINDOWS[body['window']]
    rows = []
    for position, item in enumerate(items, 1):
        summary = item.get('history')
        if not summary or summary['revision'] != item['revision']:
            raise PersonalError('check_selection_changed')
        v4, v6 = (_attempt(summary, key, family, since, now) for key, family in zip(keys, (4, 6)))
        cut = summary['trimmed_at']
        rows.append(dict(position=position, ipv4=v4, ipv6=v6, verdict=verdict(v4, v6),
                         truncated=cut is not None and cut >= since))
    return dict(as_of=now, window=body['window'], max_gap_s=_MAX_GAP,
                counts=dict(Counter(row['verdict'] for row in rows)), rows=rows)


def save_attempt(conn, item, run, started, code, version, status, ms, size):
    """Keep the two sides together, even across cancellation or a later partial run.

    These are paired diagnostics, not two independent votes on access stability.
    Never put pins or the URL in the private index.
    """
    with conn:
        conn.execute('BEGIN IMMEDIATE')
        if not conn.execute("""SELECT 1 FROM personal p JOIN accesses a ON a.id=p.id
                               WHERE p.id=? AND p.revision=? AND a.access_revision=p.revision
                               AND p.status!='delete_pending'""", (item['id'], item['revision'])).fetchone():
            raise PersonalError('check_selection_changed')
        conn.execute("""CREATE TABLE IF NOT EXISTS private_family_checks(
            id TEXT NOT NULL REFERENCES personal(id) ON DELETE CASCADE, revision INTEGER NOT NULL,
            run TEXT NOT NULL, started REAL NOT NULL, code TEXT NOT NULL, version INTEGER NOT NULL,
            stamp REAL NOT NULL, status TEXT NOT NULL, ms REAL, size INTEGER NOT NULL,
            PRIMARY KEY(id,run,version))""")
        conn.execute('INSERT INTO private_family_checks VALUES(?,?,?,?,?,?,?,?,?,?)',
                     (item['id'], item['revision'], run, started, code, version, time.time(), status, ms, size))
        conn.execute("""DELETE FROM private_family_checks WHERE id=? AND
                        (revision!=? OR started<? OR run IN
                         (SELECT DISTINCT run FROM private_family_checks WHERE id=?
                          ORDER BY started DESC,run LIMIT -1 OFFSET 8))""",
                     (item['id'], item['revision'], started - history.WEEK, item['id']))


def paired_runs(connections, items):
    """Scope every read to selected revisions. Never fill gaps from another run."""
    import re
    now = time.time()
    runs = {}
    for position, item in enumerate(items, 1):
        conn = connections[item['storage']]
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_family_checks'").fetchone():
            continue
        for run, started, code, version, stamp, status, ms, size in conn.execute(
                """SELECT run,started,code,version,stamp,status,ms,size FROM private_family_checks
                   WHERE id=? AND revision=? AND started BETWEEN ? AND ? AND stamp<=?
                   ORDER BY started DESC LIMIT 16""", (item['id'], item['revision'], now - history.WEEK, now, now)):
            if (version not in (4, 6) or status not in history.STATUSES | {'interrupted'}
                    or not history._number(started) or not history._number(stamp)
                    or ms is not None and not history._number(ms) or type(size) is not int or size < 0
                    or not re.fullmatch('[a-f0-9]{32}', run) or not re.fullmatch('[a-f0-9]{12}', code)):
                raise PersonalError('invalid_record')
            entry = runs.setdefault(run, dict(run=run, started=started, code=code, rows={}))
            if entry['started'] != started or entry['code'] != code:
                raise PersonalError('invalid_record')
            row = entry['rows'].setdefault(position, dict(position=position))
            row[f'ipv{version}'] = dict(outcome(status, stamp), ms=ms, body_bytes=size)
    for entry in runs.values():
        rows = entry['rows']
        for position in range(1, len(items) + 1):
            row = rows.setdefault(position, dict(position=position))
            for side in ('ipv4', 'ipv6'):
                row.setdefault(side, dict(result='missing', checked_at=None, exit_family=None))
            row['verdict'] = verdict(row['ipv4'], row['ipv6'])
        entry['rows'] = [rows[i] for i in sorted(rows)]
        entry['counts'] = dict(Counter(row['verdict'] for row in rows.values()))
    return dict(runs=sorted(runs.values(), key=lambda entry: entry['started'], reverse=True))
