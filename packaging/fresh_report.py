"""Publish daily measurements only. Never copy input rows or server identities."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fresh_opens import SERVICE_IDS, fresh_history, fresh_servers, sanitize_opens  # noqa: E402

fresh_life = fresh_servers.fresh_life
DAYS = 400
MAX_BYTES = 1_000_000


def read(path: Path) -> dict:
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_BYTES:
            doc = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(doc, dict) and type(doc.get('schema', 1)) is int and doc.get('schema', 1) == 1:
                return doc
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def stamp(value, now: datetime, days: int = 1) -> str:
    if not isinstance(value, str) or len(value) != 20 or value[10] != 'T' or not value.endswith('Z'):
        return ''
    when = fresh_history.parse_utc(value)
    if when and now - timedelta(days=days) < when <= now and fresh_history.format_utc(when) == value:
        return value
    return ''


def count(value, limit=1_000_000):
    return type(value) is int and 0 <= value <= limit


def life(path: Path, servers: dict, now: datetime) -> dict:
    checked = stamp(read(path).get('updated_at'), now)
    if not checked or servers.get('checked_at', checked) != checked:
        return {}
    ts = int(datetime.fromisoformat(checked).timestamp())
    entries = fresh_life.load_life(path, now_ts=ts)
    hours = [fresh_life.life_hours(e.checks, e.since, ts) for e in entries.values()
             if not e.misses and 0 < e.since <= ts]
    if not hours or len(hours) > fresh_life.MAX_ENTRIES:
        return {}
    return {'sample': len(hours), 'median_h': statistics.median(hours),
            **{f'over_{h}h': sum(age > h for age in hours) for h in (3, 24, 72)}}


def countries(doc: dict, now: datetime) -> dict:
    if not stamp(doc.get('checked_at'), now):
        return {}
    clean = sanitize_opens(doc)
    if not clean:
        return {}
    result = {}
    for service in SERVICE_IDS:
        cells = [row[service] for row in clean['countries'].values() if service in row]
        if cells:
            result[service] = sum(cell['opened'] > 0 for cell in cells)
    return result


def connection(part, checked_at, now: datetime) -> dict:
    checked = stamp(checked_at, now, 2)
    if not checked or not isinstance(part, dict):
        return {}
    total, opened = part.get('total'), part.get('opened_any')
    if not count(total) or not total or not count(opened, total):
        return {}
    return {'checked_at': checked, 'total': total, 'opened_any': opened,
            'per_100': round(100 * opened / total)}


def previous(row: dict, now: datetime) -> dict:
    """Rebuild earlier measurements from known fields, including the last batch for deduplication."""
    clean = {}
    for name in ('servers', 'proxies'):
        if count(row.get(name), 12_000):
            clean[name] = row[name]
    tested = row.get('tested')
    last = stamp(row.get('proxy_checked_at'), now, DAYS)
    if last and last[:10] == row['t'][:10] and count(tested) and tested and count(row.get('forged'), tested):
        clean.update(tested=tested, forged=row['forged'], proxy_checked_at=last)
    ages = row.get('life')
    if isinstance(ages, dict):
        names = ('sample', 'over_3h', 'over_24h', 'over_72h')
        values = [ages.get(k) for k in names]
        median = ages.get('median_h')
        if (all(count(n, fresh_life.MAX_ENTRIES) for n in values) and values[0]
                and values == sorted(values, reverse=True)
                and type(median) in (float, int) and 0 <= median <= 300_000):
            clean['life'] = {**dict(zip(names, values)), 'median_h': median}
    opened = row.get('opens')
    if isinstance(opened, dict):
        services = {s: opened[s] for s in SERVICE_IDS if count(opened.get(s), 250)}
        if services:
            clean['opens'] = services
    check = row.get('connect')
    if isinstance(check, dict):
        result = connection(check, check.get('checked_at'), datetime.fromisoformat(row['t']))
        if result:
            clean['connect'] = result
    return clean


def build_report(out: Path, prev: Path, new: Path, live: Path, now: datetime) -> list[dict]:
    today = fresh_history.format_utc(now)
    cutoff = (now - timedelta(days=DAYS - 1)).date().isoformat()
    days, sizes = {}, {}
    for path, found in ((prev / 'report.json', days), (out / 'history.json', sizes)):
        rows = read(path).get('rows')
        if not isinstance(rows, list):
            continue
        for row in rows:
            t = stamp(row.get('t'), now, DAYS) if isinstance(row, dict) else ''
            if not t or t[:10] < cutoff:
                continue
            if found is sizes:
                row = {k: row.get(k) for k in ('t', 'servers', 'proxies')}
            clean = previous(row, now)
            if clean and t >= found.get(t[:10], {}).get('t', ''):
                found[t[:10]] = {'t': t, **clean}
    # History has just the sizes of the two published lists. They fill gaps, for example before the first report, and
    # never replace a day: a run that began before midnight leaves a newer row there for the day that is over.
    for day, row in sizes.items():
        if day != today[:10]:
            days[day] = {**row, **days.get(day, {})}

    servers = read(out / 'fresh.json')
    proxies = read(out / 'proxies.json') or servers.get('proxies')
    if not isinstance(proxies, dict):
        proxies = {}
    # The published list may be carried forward. Never count the same probe twice.
    batch = read(new / 'proxy-check.json') or proxies
    checked = stamp(batch.get('checked_at'), now)
    tested = batch.get('tested')
    if checked and count(tested, 10_000) and tested and count(batch.get('forged'), tested):
        day = days.setdefault(checked[:10], {'t': checked})
        if checked > day.get('proxy_checked_at', '') and count(day.get('tested', 0) + tested):
            day.update(tested=day.get('tested', 0) + tested, forged=day.get('forged', 0) + batch['forged'],
                       proxy_checked_at=checked, t=max(checked, day['t']))

    current = {'t': today}
    daily = days.get(today[:10], {})
    for key in ('tested', 'forged', 'proxy_checked_at'):
        if key in daily:
            current[key] = daily[key]
    for name, summary in (('servers', servers), ('proxies', proxies)):
        if stamp(summary.get('checked_at'), now) and count(summary.get('published'), 12_000):
            current[name] = summary['published']
    nightly = read(live)
    parts = nightly.get('parts')
    connect = parts.get('connect') if isinstance(parts, dict) else None
    for name, result in (
        ('life', life(out / 'life.json', servers, now)),
        ('opens', countries(read(out / 'opens.json'), now)),
        ('connect', connection(connect, nightly.get('checked_at'), now)),
    ):
        if result:
            current[name] = result
    days[today[:10]] = current
    return [days[day] for day in sorted(days)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('out-dir', 'prev-dir', 'new-dir', 'live'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args(argv)
    rows = build_report(args.out_dir, args.prev_dir, args.new_dir, args.live, datetime.now(timezone.utc))
    fresh_servers._atomic_write(args.out_dir / 'report.json', fresh_history.format_history(rows))


if __name__ == '__main__':
    main()
