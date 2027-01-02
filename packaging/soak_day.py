"""A day without slowing down: 24 hours of local work in parts that hand their folder over.

    python packaging/soak_day.py part --home FOLDER --minutes 288 --of 5 --out part-1.jsonl
    python packaging/soak_day.py report part-*.jsonl --out REPORT

A job on GitHub may last six hours, so a day is five parts. Each one goes on with the databases, journals and lists of
the part before it, as a computer does after a restart of the program. The report joins them, draws a graph and ends
with 1 when something grew over its limit.
"""
from __future__ import annotations

import argparse
import csv
import gc
import html
import json
import platform
from pathlib import Path
import secrets
import statistics
import sys
import threading
import time
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import soak_resources                                                       # noqa: E402
from tests.support import soak_day                                          # noqa: E402
from tests.support.offline_guard import offline_network                     # noqa: E402

MIB = 1024 * 1024
# From the second sixth of a part to its last one, and rising in at least three of the four steps between them.
IN_A_PART = dict(rss_kib=16 * 1024, threads=3, files=5, sockets=5, children=1)
BETWEEN_PARTS = dict(IN_A_PART)         # The end of the last part against the end of the first one.
SLOWER, SLOWER_MS = 2, 20               # A time that has doubled and is longer by so many milliseconds.
JOURNALS = int(2.5 * MIB)               # The journal of the program and the log of the page, at any moment.
WAL = 40 * MIB                          # SQLite merges it into the database at 32 MiB. More: something keeps it from that.
BYTES_PER_CHECK = 4000                  # The history keeps every check, so only the price of one can be too high.
PORT_FAILURES = .02
PASSED = 'Nothing grew over its limit.'
SHORT = 'The folder was handed over. The parts are too short to say anything about growth.'
HANDLES = ('threads', 'files', 'sockets', 'children')


def part(home, minutes, of, out):
    before = soak_day.read_state(home)
    number, run = before['part'] + 1, before.get('run') or secrets.token_hex(8)
    checks = before.get('checks', 0)
    if number > of:
        raise SystemExit(f'all {of} parts are done')
    meter, stop, broken = soak_day.Meter(), threading.Event(), []
    with offline_network() as attempts, open(out, 'w', encoding='utf-8') as stream:
        def write(**row):
            line = json.dumps(row)
            print(line, flush=True)
            stream.write(line + '\n')
            stream.flush()

        def measure(start):
            try:
                for minute in range(1, minutes + 1):
                    due = start + minute * 60
                    if stop.wait(max(0, due - time.monotonic())):
                        return
                    if time.monotonic() - due >= 60:
                        raise RuntimeError('missed a minute')
                    write(minute=minute, cpu_seconds=round(time.process_time(), 2), **soak_resources.process_snapshot(),
                          **soak_day.sizes(home), **meter.minute())
            except Exception as exc:
                broken.append(exc)

        soak_resources.warm_up()
        idle = soak_resources.process_snapshot()
        write(run=run, part=number, of=of, minutes=minutes, checks=checks, system=platform.platform(terse=True),
              before=idle)
        sampler = threading.Thread(target=measure, args=(time.monotonic(),), name='soak-measure', daemon=True)
        sampler.start()
        def rss_mib():                  # Without a helper process for every job. It would be counted as a child.
            return round(soak_resources.process_snapshot()['rss_kib'] / 1024, 2)

        try:
            with patch.object(soak_day.soak_api, 'rss_mib', rss_mib):
                after = soak_day.run(home, minutes * 60 + 5, meter.note)
            sampler.join(120)
        finally:
            stop.set()
        if broken:
            raise broken[0]
        attempts.collect_children()
        if attempts:
            raise RuntimeError('external network attempt')
        gc.collect()
        state = dict(after, run=run)
        (home / soak_day.STATE).write_text(json.dumps(state), 'utf-8')
        write(done=True, checks=after['checks'], after=soak_resources.process_snapshot())


def load(path):
    rows = [json.loads(line) for line in Path(path).read_text('utf-8').splitlines() if line.strip()]
    if not rows or type(rows[0]) is not dict or 'part' not in rows[0]:
        return dict(head=None, rows=[], tail=None)
    head, *middle = rows
    tail = middle.pop() if middle and middle[-1].get('done') else None
    return dict(head=head, rows=middle, tail=tail)


def late(rows, name):
    values = [row[name] for row in rows[-max(1, len(rows) // 6):] if row[name] is not None]
    return statistics.median(values) if values else None


def slower(old, new):
    return old is not None and new is not None and new >= SLOWER * old and new - old >= SLOWER_MS


def judge(parts):
    """What is wrong, in one line each. Nothing means that the day has passed."""
    if not parts or any(item['head'] is None for item in parts):
        return ['the parts do not belong to one complete run']
    parts = sorted(parts, key=lambda item: item['head']['part'])
    heads = [item['head'] for item in parts]
    of, minutes = heads[0]['of'], heads[0]['minutes']
    if ([head['part'] for head in heads] != list(range(1, of + 1)) or len({head['run'] for head in heads}) != 1
            or any(head['of'] != of or head['minutes'] != minutes for head in heads)):
        return ['the parts do not belong to one complete run']
    found, checks = [], 0
    for item, head in zip(parts, heads):
        name, rows, tail = f'part {head["part"]}', item['rows'], item['tail']
        if tail is None or [row['minute'] for row in rows] != list(range(1, minutes + 1)):
            return [f'{name} is not complete']
        if head['checks'] != checks:
            found.append(f'{name} did not get the folder of the part before it')
        checks = tail['checks']
        if max(row['journal_bytes'] for row in rows) > JOURNALS:
            found.append(f'{name}: the journals are larger than {JOURNALS / MIB:.1f} MiB')
        if max(row['wal_bytes'] for row in rows) > WAL:
            found.append(f'{name}: the changes of a database are not merged any more, their log is larger than {WAL // MIB} MiB')
        for handle in HANDLES:
            if tail['after'][handle] > head['before'][handle] + 1:
                found.append(f'{name}: {handle} stay open after the end: '
                             f'{head["before"][handle]} before, {tail["after"][handle]} after')
        failed, done = rows[-1].get('port_failed', 0), rows[-1].get('port_connections', 0)
        if failed > PORT_FAILURES * (failed + done):
            found.append(f'{name}: {failed} of {failed + done} connections through the proxy port failed')
        for field in soak_day.TIMES:
            silent = sum(row[field] is None for row in rows)
            if silent > max(1, minutes // 20):
                found.append(f'{name}: nothing measured for {field} in {silent} of {minutes} minutes')
        if minutes >= soak_resources.MINUTES:
            for field, blocks in soak_resources.growth(rows, IN_A_PART, minutes).items():
                found.append(f'{name}: {field} grows: ' + ' '.join(f'{value:.0f}' for value in blocks))
            for field in soak_day.TIMES:
                block = minutes // 6
                blocks = [statistics.median([row[field] for row in rows[at:at + block] if row[field] is not None] or [0])
                          for at in range(block, 6 * block, block)]
                if slower(blocks[0], blocks[-1]) and sum(b > a for a, b in zip(blocks, blocks[1:])) >= 3:
                    found.append(f'{name}: {field} gets slower: ' + ' '.join(f'{value:.0f}' for value in blocks))
    first, last = parts[0]['rows'], parts[-1]['rows']
    if of > 1 and minutes >= soak_resources.MINUTES:
        for field, limit in BETWEEN_PARTS.items():
            if late(last, field) - late(first, field) >= limit:
                found.append(f'{field} is higher at the end of the day: {late(first, field):.0f}, then {late(last, field):.0f}')
        for field in soak_day.TIMES:
            if slower(late(first, field), late(last, field)):
                found.append(f'{field} is longer at the end of the day: {late(first, field):.0f}, then {late(last, field):.0f} ms')
    if (price := bytes_per_check(parts)) is not None and price > BYTES_PER_CHECK:
        found.append(f'one check costs {price:.0f} bytes in the databases, the limit is {BYTES_PER_CHECK}')
    return found


def bytes_per_check(parts):
    """The price of a check after the first sixth, when the databases have their usual tables and side files."""
    rows = joined(parts)
    start = rows[len(rows) // 6]
    more = rows[-1]['all_checks'] - start['all_checks']
    # Changes reach the databases in steps of 32 MiB, so a few minutes say nothing about the price.
    return (rows[-1]['database_bytes'] - start['database_bytes']) / more if more >= 50_000 else None


def joined(parts):
    """All minutes of the day in one list, with the hour of the day and the checks since its beginning."""
    rows, at = [], 0
    for item in sorted(parts, key=lambda item: item['head']['part']):
        cpu = 0
        for row in item['rows']:
            rows.append(dict(row, part=item['head']['part'], hour=round((at + row['minute']) / 60, 4),
                             all_checks=item['head']['checks'] + row.get('checks', 0),
                             cpu_per_minute=round(row['cpu_seconds'] - cpu, 2)))
            cpu = row['cpu_seconds']
        at += item['head']['minutes']
    return rows


PANELS = (('Memory, MiB', 'rss_kib', 1 / 1024), ('Threads', 'threads', 1), ('Open files', 'files', 1),
          ('Open sockets', 'sockets', 1), ('Databases, MiB', 'database_bytes', 1 / MIB),
          ('Changes not merged yet, MiB', 'wal_bytes', 1 / MIB), ('Journals, KiB', 'journal_bytes', 1 / 1024), ('One job of 24 checks, ms', 'job_ms', 1),
          ('Answer of the page, ms', 'page_ms', 1), ('New connection through the port, ms', 'port_ms', 1),
          ('Sleep, return and new server, ms', 'desktop_ms', 1), ('Processor, seconds per minute', 'cpu_per_minute', 1))
WIDE, HIGH, LEFT, TOP, PLOT_W, PLOT_H = 440, 170, 58, 34, 350, 100


def ceiling(value):
    """A round number just above, for the top of an axis."""
    if value <= 0:
        return 1
    step = 1
    while step * 10 <= value:
        step *= 10
    while step > value:
        step /= 10
    return next(step * factor for factor in (1, 1.5, 2, 3, 4, 5, 6, 8, 10) if step * factor >= value)


def peaks(rows, field, step):
    """The highest minute of every `step`. A saw of 1,440 minutes in 350 pixels is only a filled box."""
    groups = {}
    for row in rows:
        if row.get(field) is not None:
            groups.setdefault((row['part'], (row['minute'] - 1) // step), []).append(row)
    return [max(group, key=lambda row: row[field]) for group in groups.values()]


def graph(parts, verdict):
    """Small multiples: one measurement in each, the same day on every axis. Dashed: the folder is handed over."""
    rows = joined(parts)
    day, step = max(rows[-1]['hour'], 1 / 60), max(1, len(rows) // 144)
    points_are = f' Each point is the highest of {step} minutes.' if step > 1 else ''
    lines = (len(PANELS) + 1) // 2
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {2 * WIDE} {lines * HIGH + 64}" '
           'font-family="system-ui, sans-serif" font-size="12">',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<text x="16" y="28" font-size="17" font-weight="600" fill="#191919">{day:.1f} hours of local work, '
           f'{rows[-1]["all_checks"]:,} checks: {"over the limit" if verdict else "passed" if long_enough(parts) else "a short trial"}</text>',
           '<text x="16" y="48" fill="#666666">Hours on every axis. Dashed: the next part goes on with '
           f'the same folder.{points_are}</text>']
    borders = [b['hour'] for a, b in zip(rows, rows[1:]) if b['part'] != a['part']]
    for index, (title, field, scale) in enumerate(PANELS):
        left, top = index % 2 * WIDE + LEFT, 64 + index // 2 * HIGH + TOP
        points = [(row['hour'], row[field] * scale) for row in rows if row.get(field) is not None]
        peak = max((value for _, value in points), default=0)
        high = ceiling(peak)
        across, up = (lambda hour: left + PLOT_W * hour / day), (lambda value: top + PLOT_H * (1 - value / high))
        out.append(f'<g><text x="{left}" y="{top - 14}" font-weight="600" fill="#191919">{html.escape(title)}</text>')
        for share in (0, .5, 1):
            out.append(f'<path d="M{left} {up(high * share):.1f}h{PLOT_W}" stroke="#e7e7e7"/>'
                       f'<text x="{left - 6}" y="{up(high * share) + 4:.1f}" text-anchor="end" fill="#666666">{high * share:g}</text>')
        for hour in (0, day / 2, day):
            out.append(f'<text x="{across(hour):.1f}" y="{top + PLOT_H + 16}" text-anchor="middle" fill="#666666">{hour:.3g}</text>')
        for border in borders:
            out.append(f'<path d="M{across(border):.1f} {top}v{PLOT_H}" stroke="#666666" stroke-dasharray="3 4" opacity=".5"/>')
        # A new part is a new process, so the line does not join them.
        path, before = [], None
        for row in peaks(rows, field, step):
            path.append(f'{"L" if before == row["part"] else "M"}{across(row["hour"]):.1f} {up(row[field] * scale):.1f}')
            before = row['part']
        out.append(f'<path d="{"".join(path)}" fill="none" stroke="#257de0" stroke-width="2" stroke-linejoin="round">'
                   f'<title>{html.escape(title)}: highest {peak:.4g}, last {points[-1][1] if points else 0:.4g}</title></path></g>')
    return '\n'.join([*out, '</svg>', ''])


SHOWN = ('rss_kib', 'files', 'page_ms', 'job_ms')     # On the page of the run. The others are in day.svg and day.csv.


def charts(parts):
    """The same day as Mermaid charts: the page of a run on GitHub draws them, but shows no picture of an artifact."""
    rows = joined(parts)
    step, out = max(1, len(rows) // 96), []
    for title, field, scale in PANELS:
        values = [round(row[field] * scale, 2) for row in peaks(rows, field, step)]
        if field in SHOWN and len(values) > 1:
            out += ['```mermaid', 'xychart-beta', f'    title "{title}"', f'    x-axis "Hours" 0 --> {rows[-1]["hour"]:g}',
                    f'    y-axis 0 --> {ceiling(max(values))}', f'    line {values}', '```', '']
    return out


def table(parts, verdict):
    lines = ['| Part | Minutes | Checks | Memory, MiB | Threads | Files | Sockets | Databases, MiB | Journals, KiB | Job, ms | Page, ms |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for item in sorted(parts, key=lambda item: item['head']['part']):
        rows = item['rows']
        early = rows[len(rows) // 6:len(rows) // 3] or rows

        def pair(field, scale=1):
            old, new = (statistics.median([row[field] for row in some if row[field] is not None] or [0]) for some in (
                early, rows[-max(1, len(rows) // 6):]))
            return f'{old * scale:.4g} → {new * scale:.4g}'
        lines.append(f'| {item["head"]["part"]} | {len(rows)} | {rows[-1].get("checks", 0):,} | {pair("rss_kib", 1 / 1024)} | '
                     f'{pair("threads")} | {pair("files")} | {pair("sockets")} | {pair("database_bytes", 1 / MIB)} | '
                     f'{pair("journal_bytes", 1 / 1024)} | {pair("job_ms")} | {pair("page_ms")} |')
    price = bytes_per_check(parts)
    return '\n'.join([
        '## A day without slowing down', '', html.escape(parts[0]['head'].get('system', '')), '', *lines, '', 'Each pair is the second and the last sixth of a part.',
        '' if price is None else f'\nOne check costs {price:.0f} bytes in the databases.', '',
        *([f'- **{html.escape(row)}**' for row in verdict] or [PASSED if long_enough(parts) else SHORT]), '', *charts(parts)])


def long_enough(parts):
    return parts[0]['head']['minutes'] >= soak_resources.MINUTES


def report(files, out):
    out.mkdir(parents=True, exist_ok=True)
    parts = [load(path) for path in files]
    verdict = judge(parts)
    if all(item['head'] is not None and item['rows'] for item in parts):
        (out / 'day.svg').write_text(graph(parts, verdict), 'utf-8')
        (out / 'day.md').write_text(table(parts, verdict), 'utf-8')
        rows = joined(parts)
        with open(out / 'day.csv', 'w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, list(dict.fromkeys(name for row in rows for name in row)))
            writer.writeheader()
            writer.writerows(rows)
    else:
        lines = ['## A day without slowing down', '', *(f'- **{html.escape(row)}**' for row in verdict), '']
        (out / 'day.md').write_text('\n'.join(lines), 'utf-8')
    print('\n'.join(verdict) or (PASSED if long_enough(parts) else SHORT), flush=True)
    return int(bool(verdict))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('part')
    one.add_argument('--home', type=Path, required=True)
    one.add_argument('--minutes', type=int, default=288)
    one.add_argument('--of', type=int, default=5)
    one.add_argument('--out', type=Path, required=True)
    whole = commands.add_parser('report')
    whole.add_argument('files', type=Path, nargs='+')
    whole.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == 'report':
        return report(args.files, args.out)
    if not 1 <= args.minutes <= 300 or args.of < 1:
        parser.error('a part lasts from 1 to 300 minutes')
    args.home.mkdir(parents=True, exist_ok=True, mode=0o700)
    part(args.home, args.minutes, args.of, args.out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
