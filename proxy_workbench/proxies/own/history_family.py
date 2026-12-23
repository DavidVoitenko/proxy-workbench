"""Compare live or saved family checks for each selected private access."""
from __future__ import annotations

from collections import Counter
import re
import time

from proxy_workbench.base import local_network
from . import check_ipv6 as personal_check_ipv6, history, profiles as personal_profiles
from .desk import PersonalError
from ..checks.engine import _parse_source_url, _source_ip_literal


_WINDOWS = {'24h': history.DAY, '7d': history.WEEK}
_MAX_GAP = 3600
# The separate IPv6 echo has its own slot. Never store it as an IPv4 measurement.
ECHO_SIDE = 0
HISTORY_FILTERS = ('all', 'both', 'exit', 'site', 'ipv4', 'missing', 'exit-unknown', 'site-unknown', 'apart')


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
            from . import pair as personal_pair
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


def _coverage(versions):
    if not versions:
        return 'neither'
    if len(versions) == 2:
        return 'both'
    return 'ipv4_only' if 4 in versions else 'ipv6_only'


def compare(row, network, started, now):
    """Match only the same attempt's exit and target. Unknown is never a negative."""
    cells = {}
    mismatches = []
    observed = set()
    passed = set()
    sides = row['ipv4'], row['ipv6']
    fresh = now - _MAX_GAP <= started <= now and all(
        side['result'] == 'missing' or started <= side['checked_at'] <= now for side in sides)
    usable = fresh and network == 'same'
    for version, side in zip((4, 6), sides):
        success = usable and side['result'] == 'passed'
        if success:
            passed.add(version)
        exit_family = side.get('exit_family') if success else None
        cells[f'target_ipv{version}'] = {
            f'exit_ipv{v}': (exit_family == v if exit_family else None) for v in (4, 6)}
        if exit_family:
            observed.add(exit_family)
            if exit_family != version:
                mismatches.append(version)
    targets = exits = 'unknown'
    if usable and all(side['result'] in ('passed', 'site_failure') for side in sides):
        targets = _coverage(passed)
        if observed and all(row[f'ipv{v}']['exit_family'] for v in passed):
            exits = _coverage(observed)
    row['comparison'] = dict(matrix=cells, targets=targets, exits=exits,
                             mismatches=mismatches, network=network, fresh=fresh)


def site_matches(rows, field, started, now, *, sequential=False):
    """Same-run observations only. A site's body never supplies exit evidence."""
    matches = dict(exit_ipv4=[], exit_ipv6=[], target_ipv6=[], both_ipv6=[])
    incomplete = False
    for row in rows:
        echo, site = row['echo'], row['ipv6']
        peer = echo.setdefault('exit_family', None)
        if echo['result'] != 'passed' or echo.get('status') != 'passed':
            peer = None
        site['target_family'] = 6 if site['result'] == site.get('status') == 'passed' else None
        row['fresh'] = now - _MAX_GAP <= started <= now and all(
            side['result'] == 'missing' or started <= side['checked_at'] <= now for side in (site, echo))
        # Only a recorded echo recheck can follow the saved site response.
        if sequential and echo['result'] != 'missing' and site['result'] != 'missing':
            last, first = (echo, site) if row.pop('_echo_after_site', False) else (site, echo)
            if last['checked_at'] < first['checked_at']:
                row['fresh'] = False
        if row['network'] != 'same' or not row['fresh']:
            incomplete = True
            continue
        if peer:
            matches[f'exit_ipv{peer}'].append(row[field])
        if site['target_family']:
            matches['target_ipv6'].append(row[field])
            if peer == 6:
                matches['both_ipv6'].append(row[field])
        if not peer or site['result'] not in ('passed', 'site_failure'):
            incomplete = True
    return matches, incomplete


def matching_rows(rows, field):
    """Filter by both families in the same response, preserving selection order."""
    matches = {key: dict(exit_ipv4=[], exit_ipv6=[]) for key in ('target_ipv4', 'target_ipv6')}
    for row in rows:
        for target, exits in row['comparison']['matrix'].items():
            for family, observed in exits.items():
                if observed:
                    matches[target][family].append(row[field])
    return matches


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


def ipv6_history_profile(spec):
    """Entries have already passed saved-profile validation, including any domain pin."""
    if 'ipv6_pin' in spec:
        return True
    parsed, host, _ = _parse_source_url(spec['target'])
    if parsed.scheme != 'https' or ':' not in host:
        return False
    try:
        personal_check_ipv6.public_address(host, 6)
    except ValueError:
        return False
    return True


def _ipv6_profile(entries, code):
    # Session and file copies of the same rules share one history identity.
    matches = {entry['id']: entry['spec'] for entry in entries if entry['id'].startswith(code)}
    if not matches:
        raise PersonalError('profile_not_found')
    if len(matches) != 1:
        raise PersonalError('ambiguous_profile')
    key, spec = next(iter(matches.items()))
    if not ipv6_history_profile(spec):
        raise PersonalError('invalid_target')
    return key


def _history_side(summary, key, since, now):
    # Keep an older check's time visible without using it as current evidence.
    side = _attempt(summary, key, 6, now - history.WEEK, now)
    at = side['checked_at']
    side['fresh'] = None if at is None else since <= at <= now
    if side['fresh'] is False:
        return dict(result='stale', exit_family=None, checked_at=at, fresh=False)
    return side


def site_exit_report(connections, items, site_code, echo_code, window, require, *, position_key='file_row'):
    """Compare the latest observations for one access revision, without assuming a shared route."""
    entries = personal_profiles.entries(connections)
    target = _ipv6_profile(entries, site_code)
    echo = _ipv6_profile(entries, echo_code) if echo_code else target
    now = time.time()
    since = now - _WINDOWS[window]
    counts = dict.fromkeys(HISTORY_FILTERS, 0)
    rows = []
    for position, item in enumerate(items, 1):
        if item['status'] in ('delete_pending', 'unavailable'):
            continue
        summary = item.get('history')
        if not summary or summary['revision'] != item['revision']:
            raise PersonalError('check_selection_changed')
        site = _history_side(summary, target, since, now)
        peer = _history_side(summary, echo, since, now)
        del site['exit_family']
        site['target_family'] = 6 if site['result'] == 'passed' else None
        gap = None
        if site['fresh'] and peer['fresh']:
            gap = abs(site['checked_at'] - peer['checked_at'])
        flags = ['all']
        if site['target_family'] == 6:
            flags.append('site')
        elif site['result'] not in ('site_failure', 'proxy_failure'):
            flags.append('site-unknown')
        flags.append({6: 'exit', 4: 'ipv4'}.get(peer['exit_family'], 'exit-unknown'))
        if 'missing' in (site['result'], peer['result']):
            flags.append('missing')
        if gap is not None and gap > _MAX_GAP:
            flags.append('apart')
        elif gap is not None and 'site' in flags and 'exit' in flags:
            flags.append('both')
        for flag in flags:
            counts[flag] += 1
        if require in flags:
            cut = summary['trimmed_at']
            rows.append({position_key: position, 'site': site, 'echo': peer, 'gap_s': gap,
                         'matches': flags[1:], 'truncated': cut is not None and cut >= since})
    return dict(as_of=now, window=window, require=require, same_profile=target == echo,
                max_gap_s=_MAX_GAP, counts=counts, rows=rows)


def desktop_history(desk, body):
    """Bind the displayed selection to full profile IDs and current access revisions."""
    from proxy_workbench.base.file_vault import VaultError

    fields = {'ids', 'expected_accesses', 'site_profile', 'echo_profile', 'window', 'require'}
    if (set(body) != fields or type(body['window']) is not str or body['window'] not in _WINDOWS
            or body['require'] not in HISTORY_FILTERS
            or any(type(body[key]) is not str or not re.fullmatch('[a-f0-9]{24}', body[key])
                   for key in ('site_profile', 'echo_profile'))):
        raise PersonalError('invalid_request')
    try:
        items = desk._selected(body)
        report = site_exit_report(desk._db, items, body['site_profile'], body['echo_profile'],
                                  body['window'], body['require'], position_key='position')
        # A profile can live in the file even when every selected access is in memory.
        if desk._file is not None:
            desk._file.require_current(desk._file.unlock_id)
        return report
    except VaultError:
        raise PersonalError('vault_changed') from None
    except PersonalError as exc:
        if exc.code in ('profile_not_found', 'invalid_target', 'invalid_selection'):
            raise PersonalError('ipv6_history_changed') from None
        raise


def save_attempt(conn, item, run, started, code, version, status, ms, size, *, echo=None, binding=None,
                 recheck=False, targets=None, socket_path=None, address=None, resumed=False):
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
        stamp = time.time()
        if recheck:
            updated = conn.execute('''UPDATE private_family_checks SET stamp=?,status=?,ms=?,size=?
                WHERE id=? AND revision=? AND run=? AND started=? AND code=? AND version=?''',
                (stamp, status, ms, size, item['id'], item['revision'], run, started, code, version))
            if updated.rowcount != 1:
                raise PersonalError('family_stale')
        else:
            conn.execute('INSERT INTO private_family_checks VALUES(?,?,?,?,?,?,?,?,?,?)',
                         (item['id'], item['revision'], run, started, code, version, stamp, status, ms, size))
        if binding:
            binding.save(conn, (item['id'], run), version, stamp)
        if echo is not None:
            # Keep the original table readable and writable by older versions.
            conn.execute("""CREATE TABLE IF NOT EXISTS private_family_echo(
                id TEXT NOT NULL, run TEXT NOT NULL, version INTEGER NOT NULL,
                family INTEGER, route BLOB, PRIMARY KEY(id,run,version),
                FOREIGN KEY(id,run,version) REFERENCES private_family_checks(id,run,version)
                ON DELETE CASCADE)""")
            conn.execute('INSERT OR REPLACE INTO private_family_echo VALUES(?,?,?,?,?)', (item['id'], run, version, *echo))
            if binding:
                from . import pair_resume as personal_pair_resume
                personal_pair_resume.record(conn, (item['id'], run), address, socket_path, echo[1], resumed)
            if binding and targets and socket_path and echo[1] != b'':
                _link_previous(conn, item, run, started, targets, socket_path)
        conn.execute("""DELETE FROM private_family_checks WHERE id=? AND
                        (revision!=? OR started<? OR run IN
                         (SELECT DISTINCT run FROM private_family_checks WHERE id=?
                          ORDER BY started DESC,run LIMIT -1 OFFSET 8))""",
                     (item['id'], item['revision'], started - history.WEEK, item['id']))


def _link_tag(conn, item, current, previous, *, targets=None, socket_path=None):
    """Bind the two private records without storing a reusable network fingerprint."""
    from .pair_recheck import Binding
    fields = []
    for run in (current, previous):
        row = conn.execute("""SELECT targets,route,address,path,last_side,stamp
                              FROM private_family_binding WHERE id=? AND run=?""",
                           (item['id'], run)).fetchone()
        if not row or not all(type(tag) is bytes and len(tag) == 32 for tag in row[:4]):
            return None
        if targets is not None:
            # Both run-specific tags must match the actual current destinations and tunnel.
            if (row[0] != Binding.create(run, targets, item, row[1]).targets
                    or row[2] != personal_check_ipv6.route_tag(run, ('address', socket_path[1][0]))
                    or row[3] != personal_check_ipv6.route_tag(run, ('path', socket_path))):
                return None
        sides = conn.execute("""SELECT c.version,c.started,c.stamp,c.code,c.status,e.family,e.route
                                FROM private_family_checks c LEFT JOIN private_family_echo e
                                USING(id,run,version) WHERE c.id=? AND c.run=? AND c.revision=?
                                ORDER BY c.version""", (item['id'], run, item['revision'])).fetchall()
        # A missing socket observation cannot qualify its side. Preserve the
        # other side's proof, but reject a detected path change for the whole run.
        if not any(side[6] == row[1] for side in sides) or any(side[6] not in (None, row[1]) for side in sides):
            return None
        fields.append((tuple(row), list(map(tuple, sides))))
    scope = ('previous', previous, item['storage'], item['id'], item['revision'], item['proxy'], item['auth'], fields)
    return personal_check_ipv6.route_tag(current, scope)


def _link_previous(conn, item, run, started, targets, socket_path):
    """Compare while this run's exact URLs, pins and socket path are still in memory."""
    prior = conn.execute("""SELECT run FROM private_family_checks
                            WHERE id=? AND revision=? AND version=? AND started<?
                            ORDER BY started DESC LIMIT 1""",
                         (item['id'], item['revision'], ECHO_SIDE, started)).fetchone()
    if not prior:
        return
    proof = _link_tag(conn, item, run, prior[0], targets=targets, socket_path=socket_path)
    if proof:
        conn.execute("""CREATE TABLE IF NOT EXISTS private_family_links(
            id TEXT NOT NULL, run TEXT NOT NULL, first INTEGER NOT NULL CHECK(first=0),
            proof BLOB NOT NULL, PRIMARY KEY(id,run),
            FOREIGN KEY(id,run,first) REFERENCES private_family_checks(id,run,version)
            ON DELETE CASCADE)""")
        conn.execute('INSERT OR REPLACE INTO private_family_links VALUES(?,?,0,?)',
                     (item['id'], run, proof))


def start_dual(connections, items, run, started, fingerprint, echo):
    """Remember selection before dispatch. A stopped queue can skip an entire access."""
    for storage in {item['storage'] for item in items}:
        conn = connections[storage]
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("""CREATE TABLE IF NOT EXISTS private_dual_starts(
                id TEXT NOT NULL REFERENCES personal(id) ON DELETE CASCADE, revision INTEGER NOT NULL,
                run TEXT NOT NULL, started REAL NOT NULL, fingerprint BLOB NOT NULL, echo INTEGER NOT NULL,
                PRIMARY KEY(id,run))""")
            for item in items:
                if item['storage'] != storage:
                    continue
                conn.execute('INSERT INTO private_dual_starts VALUES(?,?,?,?,?,?)',
                             (item['id'], item['revision'], run, started, fingerprint, echo))
                # Keep one extra start to detect a tie for the second slot.
                conn.execute("""DELETE FROM private_dual_starts WHERE id=? AND
                                (revision!=? OR started<? OR run IN
                                 (SELECT run FROM private_dual_starts WHERE id=?
                                  ORDER BY started DESC,run LIMIT -1 OFFSET 3))""",
                             (item['id'], item['revision'], started - history.WEEK, item['id']))


def consecutive_dual(connections, items, runs):
    """Qualify the last two starts per revision, including skipped and partial pairs."""
    by_id = {run['run']: run for run in runs if not run.get('site_echo')}
    if len(by_id) < 2:
        return
    now = time.time()
    for index, item in enumerate(items):
        conn = connections[item['storage']]
        if conn.execute("""SELECT count(*) FROM sqlite_master WHERE type='table'
                           AND name IN ('private_dual_starts','private_family_checks')""").fetchone()[0] != 2:
            continue
        # Include measurements made by older clients too. A short display code
        # cannot establish that two runs used exactly the same HTTPS service.
        recent = conn.execute("""WITH all_starts AS (
            SELECT run,started FROM private_dual_starts WHERE id=?1 AND revision=?2
            UNION SELECT run,started FROM private_family_checks WHERE id=?1 AND revision=?2 AND version=4)
            SELECT a.run,a.started,d.fingerprint,d.echo FROM all_starts a
            LEFT JOIN private_dual_starts d ON d.id=?1 AND d.revision=?2 AND d.run=a.run AND d.started=a.started
            ORDER BY a.started DESC LIMIT 3""", (item['id'], item['revision'])).fetchall()
        if len(recent) < 2 or len(recent) == 3 and recent[1][1] == recent[2][1]:
            continue
        current, previous = (by_id.get(row[0]) for row in recent[:2])
        _, started, fingerprint, echo = recent[0]
        if (not current or not previous or started <= recent[1][1] or started > now
                or recent[1][1] < now - _MAX_GAP or type(fingerprint) is not bytes or len(fingerprint) != 32
                or echo not in (0, 1) or recent[1][2:] != (fingerprint, echo)):
            continue
        for entry, record in zip((current, previous), recent[:2], strict=True):
            row = entry['rows'][index]
            if (entry['started'] != record[1] or entry['code'] != fingerprint.hex()[:12]
                    or bool(entry.get('target_echo')) != echo or row['verdict'] != 'both_passed'
                    or not record[1] <= row['ipv4']['checked_at'] <= row['ipv6']['checked_at'] <= now
                    or entry is previous and row['ipv6']['checked_at'] >= started):
                break
            if echo:
                matrix = row['comparison']['matrix']
                if not (matrix['target_ipv4']['exit_ipv4'] and matrix['target_ipv6']['exit_ipv6']):
                    break
        else:
            yield index, current, previous, fingerprint.hex()


def _site_starts(conn, item):
    """Include starts stopped before dispatch as well as measurements from older clients."""
    from .recovery import _has
    params = item['id'], item['revision']
    starts = {}
    if _has(conn, 'private_family_checks'):
        for run, started in conn.execute("""SELECT run,started FROM private_family_checks
                                            WHERE id=? AND revision=? AND version=?""", (*params, ECHO_SIDE)):
            starts[run, started] = None
    if _has(conn, 'private_family_resume'):
        for run, started, pause in conn.execute("""SELECT run,started,retry_at FROM private_family_resume
                                                  WHERE id=? AND revision=?""", params):
            starts[run, started] = pause
    if any(not history._number(started) or pause is not None and not history._number(pause)
           for (_, started), pause in starts.items()):
        raise PersonalError('invalid_record')
    return sorted(((run, started, pause) for (run, started), pause in starts.items()),
                  key=lambda row: row[1], reverse=True)[:3]


def _pair_issue(conn, item, index, recent, current, previous, now):
    from .recovery import _has
    if len(recent) < 2:
        return 'missing'
    latest, earlier = recent[:2]
    if (len(recent) == 3 and earlier[1] == recent[2][1]
            or not now - _MAX_GAP <= earlier[1] < latest[1] <= now):
        return 'times'
    if (latest[2] or 0) > now or (earlier[2] or 0) > latest[1]:
        return 'pause'
    if any(not entry or entry['rows'][index]['echo']['result'] == 'missing' for entry in (current, previous)):
        return 'missing'
    if (current['started'] != latest[1] or previous['started'] != earlier[1]
            or not all(entry['rows'][index]['fresh'] for entry in (current, previous))
            or any(previous['rows'][index][slot]['checked_at'] is not None
                   and previous['rows'][index][slot]['checked_at'] >= latest[1] for slot in ('echo', 'ipv6'))):
        return 'times'
    if (current['code'] != previous['code'] or not _has(conn, 'private_family_links')
            or not _has(conn, 'private_family_binding') or not _has(conn, 'private_family_echo')):
        return 'unverified'
    link = conn.execute('SELECT proof FROM private_family_links WHERE id=? AND run=?',
                        (item['id'], current['run'])).fetchone()
    if not link or not link[0] or link[0] != _link_tag(conn, item, current['run'], previous['run']):
        return 'unverified'
    return None


def _site_pairs(connections, items, runs):
    by_id = {run['run']: run for run in runs if run.get('site_echo')}
    now = time.time()
    for index, item in enumerate(items):
        conn = connections[item['storage']]
        recent = _site_starts(conn, item)
        current = by_id.get(recent[0][0]) if recent else None
        previous = by_id.get(recent[1][0]) if len(recent) > 1 else None
        issue = _pair_issue(conn, item, index, recent, current, previous, now)
        yield index, current, previous, issue


def consecutive(connections, items, runs):
    """Only whole-run network proofs qualify for the existing two-run export."""
    if sum(bool(run.get('site_echo')) for run in runs) < 2:
        return
    for index, current, previous, issue in _site_pairs(connections, items, runs):
        if not issue and all(run['rows'][index]['network'] == 'same' for run in (current, previous)):
            yield index, current, previous


def site_changes(connections, items, runs, rules, evidence):
    """Read-only comparison for the selected rows, using the CLI's outcome vocabulary."""
    from proxy_workbench.sites.ipv6_pair_export import _change, _observation
    counts = dict(exit=Counter(), site=Counter())
    rows = []
    for index, current, previous, issue in _site_pairs(connections, items, runs):
        item = items[index]
        if rules.error or rules.invalid:
            issue = 'policy'
        elif rules.match(item['proxy']):
            issue = 'local_denied'
        elif item['status'] in ('expired', 'delete_pending', 'unavailable'):
            issue = 'unavailable'
        row = dict(position=index + 1, started=current and current['started'],
                   previous_started=previous and previous['started'])
        for key, slot in (('exit', 'echo'), ('site', 'ipv6')):
            reason = issue
            values = []
            for run in (previous, current):
                if not run:
                    values.append('missing')
                    continue
                side = run['rows'][index][slot]
                values.append(_observation(key, side))
                verified = evidence.get((run['run'], item['id']))
                if side['result'] != 'missing' and (not verified or slot not in verified[1]):
                    reason = reason or 'network'
            before, after = values
            change = _change(key, before, after, reason)
            row[key] = dict(previous=before, current=after, change=change, reason=reason)
            counts[key][change] += 1
        rows.append(row)
    return dict(counts=counts, rows=rows)


def paired_runs(connections, items, *, evidence=None, destinations_only=False):
    """Scope every read to selected revisions. Never fill gaps from another run."""
    import re
    from .pair_recheck import Binding
    now = time.time()
    bound = set()
    runs = {}
    for position, item in enumerate(items, 1):
        conn = connections[item['storage']]
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_family_checks'").fetchone():
            continue
        has_echo = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_family_echo'").fetchone()
        if has_echo and conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_family_binding'").fetchone():
            bound.add(position)
        for run, started, code, version, stamp, status, ms, size in conn.execute(
                """SELECT run,started,code,version,stamp,status,ms,size FROM private_family_checks
                   WHERE id=? AND revision=? AND started BETWEEN ? AND ? AND stamp<=?
                   ORDER BY started DESC LIMIT 16""", (item['id'], item['revision'], now - history.WEEK, now, now)):
            if (version not in (ECHO_SIDE, 4, 6) or status not in history.STATUSES | {'interrupted'}
                    or not history._number(started) or not history._number(stamp)
                    or ms is not None and not history._number(ms) or type(size) is not int or size < 0
                    or not re.fullmatch('[a-f0-9]{32}', run) or not re.fullmatch('[a-f0-9]{12}', code)):
                raise PersonalError('invalid_record')
            entry = runs.setdefault(run, dict(run=run, started=started, code=code, rows={}))
            if entry['started'] != started or entry['code'] != code:
                raise PersonalError('invalid_record')
            row = entry['rows'].setdefault(position, dict(position=position))
            echo = has_echo and conn.execute(
                'SELECT family,route FROM private_family_echo WHERE id=? AND run=? AND version=?',
                (item['id'], run, version)).fetchone()
            observed = None
            if echo:
                observed, tag = echo
                if (observed is not None and (observed not in (4, 6) or status != 'passed')
                        or tag is not None and (type(tag) is not bytes or len(tag) not in (0, 32))):
                    raise PersonalError('invalid_record')
                entry['target_echo'] = True
                row.setdefault('_tags', {})[version] = tag
            if version == ECHO_SIDE:
                entry['site_echo'] = True
            side = 'echo' if version == ECHO_SIDE else f'ipv{version}'
            row[side] = dict(outcome(status, stamp, observed), ms=ms, body_bytes=size)
    if destinations_only:
        # A file reader has no access to the original Desktop session's route key.
        # Leave *all* starts in the database for consecutive_dual's gap check.
        runs = {key: run for key, run in runs.items() if not run.get('target_echo') and not run.get('site_echo')}
    routes = local_network.route_addresses() if any(run.get('target_echo') for run in runs.values()) else None
    for entry in runs.values():
        rows = entry['rows']
        if entry.get('target_echo'):
            current = personal_check_ipv6.route_tag(entry['run'], routes)
        separate = entry.get('site_echo')
        sides = ('echo' if separate else 'ipv4', 'ipv6')
        for position in range(1, len(items) + 1):
            row = rows.setdefault(position, dict(position=position))
            if separate and ('ipv4' in row or not entry.get('target_echo')
                             or row.get('ipv6', {}).get('exit_family') is not None):
                raise PersonalError('invalid_record')
            for side in sides:
                row.setdefault(side, dict(result='missing', checked_at=None, exit_family=None))
            if not separate:
                row['verdict'] = verdict(row['ipv4'], row['ipv6'])
            if entry.get('target_echo'):
                by_side = row.pop('_tags', {})
                tags = by_side.values()
                measured = sum(row[side]['result'] != 'missing' for side in sides)
                if b'' in tags:
                    network = 'changed'
                elif not tags or len(tags) != measured or any(tag != current for tag in tags):
                    network = 'unverified'
                else:
                    network = 'same'
                if separate:
                    row['network'] = network
                    if position in bound and by_side:
                        item = items[position - 1]
                        key = entry['run'], item['id']
                        saved = connections[item['storage']].execute(
                            '''SELECT targets,route,address,path,last_side,stamp FROM private_family_binding
                               WHERE run=? AND id=?''', key).fetchone()
                        if saved:
                            *fields, last, stamp = saved
                            if last not in (ECHO_SIDE, 6) or row['echo' if last == ECHO_SIDE else 'ipv6']['checked_at'] != stamp:
                                row['network'] = 'unverified'
                                continue
                            if last == ECHO_SIDE and row['ipv6']['result'] != 'missing':
                                row['_echo_after_site'] = True
                            if (evidence is not None and fields[1] == current and len(tags) == measured
                                    and all(tag in (None, current) for tag in tags)):
                                verified = {name for name, v in zip(sides, (ECHO_SIDE, 6)) if by_side.get(v) == current}
                                evidence[key] = Binding(*fields), verified
                else:
                    compare(row, network, entry['started'], now)
        entry['rows'] = [rows[i] for i in sorted(rows)]
        if separate:
            entry['matching_positions'], _ = site_matches(
                entry['rows'], 'position', entry['started'], now, sequential=True)
            del entry['target_echo']
            continue
        entry['counts'] = dict(Counter(row['verdict'] for row in rows.values()))
        if entry.get('target_echo'):
            entry['matching_positions'] = matching_rows(entry['rows'], 'position')
    return dict(runs=sorted(runs.values(), key=lambda entry: entry['started'], reverse=True))
